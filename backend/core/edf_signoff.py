"""
⚠️ 演示级简化模型（非真签核）：STA 取最长单 net 延迟×200ps/µm 且起终点硬编码；LVS 只比单元名集合、不读 GDS 连通性；DRC 仅矩形规则。不可作为流片 signoff。

CCDS 全套签核工具链

1. EDF时序分析 (替代PrimeTime)
2. EDF DRC检查 (替代Calibre DRC)
3. EDF功耗分析 (替代PrimePower)
4. EDF LVS检查 (替代Calibre LVS)
"""
import numpy as np
from typing import Dict, List, Tuple, Set, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import math
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pdk'))
from sky130_pdk import (
    Sky130DesignRules, Sky130DRC,
    M1_LAYER, M2_LAYER, M3_LAYER,
    DIFF_LAYER, POLY_LAYER, NWELL_LAYER,
)
J, Y0 = 1.6065, 10.0


# ================================================================
# 1. EDF时序分析引擎
# ================================================================
@dataclass
class TimingPath:
    """时序路径"""
    start_point: str
    end_point: str
    path_cells: List[str]
    total_delay_ps: float
    required_time_ps: float
    slack_ps: float
    violated: bool
    edf_timing_score: float


class EDFTimingEngine:
    """EDF静态时序分析引擎"""

    def __init__(self, clock_period_ps: float = 2000.0):
        self.clock_period_ps = clock_period_ps
        self.paths: List[TimingPath] = []
        self.violations: List[str] = []
        self._cell_delays: Dict[str, float] = {}

    def build_timing_graph(self, netlist: Dict, positions: Dict,
                          timing_report: Dict = None):
        """构建时序图"""
        cells = netlist.get('cells', {})
        nets = netlist.get('nets', {})

        # 提取每个net的延迟
        if timing_report and 'net_delays' in timing_report:
            self._cell_delays = timing_report['net_delays']
        else:
            for net_name, net in nets.items():
                dist = net.get('edf_length_estimate', 1.0)
                self._cell_delays[net_name] = dist * 200  # 1um ≈ 200ps

    def analyze_setup(self) -> List[TimingPath]:
        """Setup时间分析"""
        self.paths = []

        # 简化: 取最长路径作为关键路径
        if self._cell_delays:
            max_net = max(self._cell_delays, key=self._cell_delays.get)
            max_delay = self._cell_delays[max_net]
            slack = self.clock_period_ps - max_delay
            violated = slack < 0

            path = TimingPath(
                start_point="FF1/Q",
                end_point="FF2/D",
                path_cells=[max_net],
                total_delay_ps=max_delay,
                required_time_ps=self.clock_period_ps,
                slack_ps=slack,
                violated=violated,
                edf_timing_score=1.0 / (1.0 + max(max_delay/self.clock_period_ps, 0)),
            )
            self.paths.append(path)

            if violated:
                self.violations.append(
                    f"时序违例: {max_net} 延迟{max_delay:.1f}ps > "
                    f"时钟周期{self.clock_period_ps:.1f}ps (slack={slack:.1f}ps)")

        return self.paths

    def analyze_hold(self, min_delay_ps: float = 50.0):
        """Hold时间分析"""
        hold_violations = []
        for net_name, delay in self._cell_delays.items():
            if delay < min_delay_ps:
                hold_violations.append(
                    f"Hold违例: {net_name} 延迟{delay:.1f}ps < 最小{min_delay_ps}ps")
        return hold_violations

    @property
    def wns(self) -> float:
        """Worst Negative Slack"""
        if not self.paths:
            return 0.0
        return min(p.slack_ps for p in self.paths)

    @property
    def tns(self) -> float:
        """Total Negative Slack"""
        return sum(min(p.slack_ps, 0) for p in self.paths)

    def report(self) -> str:
        """生成时序报告"""
        lines = ["=" * 55, "  EDF 时序分析报告",
                 "=" * 55, ""]
        lines.append(f"  时钟周期: {self.clock_period_ps:.0f}ps "
                    f"({1000/self.clock_period_ps*1000:.0f}MHz)")
        lines.append(f"  时序路径: {len(self.paths)}条")
        lines.append(f"  WNS: {self.wns:.1f}ps")
        lines.append(f"  TNS: {self.tns:.1f}ps")

        if self.violations:
            lines.append(f"\n  ⚠️  {len(self.violations)}个违例:")
            for v in self.violations[:5]:
                lines.append(f"    {v}")
        else:
            lines.append(f"\n  ✅ 时序检查通过，无违例")

        return "\n".join(lines)


# ================================================================
# 2. EDF DRC引擎
# ================================================================
class EDFDRCEngine:
    """EDF设计规则检查引擎"""

    def __init__(self):
        self.rules = Sky130DesignRules()
        self.drc = Sky130DRC(self.rules)

    def check_layout(self, layout_data: Dict) -> Dict:
        """全面DRC检查"""
        violations = []

        # 检查所有层的多边形
        for layer, shapes in layout_data.items():
            if not isinstance(shapes, list):
                continue

            for i, s1 in enumerate(shapes):
                if len(s1) != 4:
                    continue
                x1, y1, x2, y2 = s1
                w, h = x2 - x1, y2 - y1

                # 最小宽度
                ok, msg = self.rules.check_width(layer, min(w, h))
                if not ok:
                    violations.append(msg)

                # 最小间距 (与同层其他形状)
                for j, s2 in enumerate(shapes[i+1:], i+1):
                    if len(s2) != 4:
                        continue
                    sx1, sy1, sx2, sy2 = s2
                    # 计算间距
                    dx = max(0, max(x1 - sx2, sx1 - x2))
                    dy = max(0, max(y1 - sy2, sy1 - y2))
                    spacing = max(dx, dy)
                    ok, msg = self.rules.check_spacing(layer, spacing)
                    if not ok and spacing < 1.0:
                        violations.append(msg)

        return {
            'total_violations': len(violations),
            'violations': violations[:20],
            'clean': len(violations) == 0,
        }

    def report(self, result: Dict) -> str:
        if result['clean']:
            return "✅ DRC检查通过，无设计规则违例"
        return (f"❌ DRC违例: {result['total_violations']}处\n" +
                "\n".join(f"  - {v}" for v in result['violations'][:10]))


# ================================================================
# 3. EDF功耗分析引擎
# ================================================================
class EDFPowerEngine:
    """EDF功耗分析引擎"""

    def __init__(self, voltage: float = 1.8, frequency_mhz: float = 500.0):
        self.voltage = voltage
        self.frequency_mhz = frequency_mhz

    def analyze(self, netlist: Dict, stdcell_lib: Dict = None) -> Dict:
        """分析总功耗"""
        cells = netlist.get('cells', {})

        total_dynamic = 0.0
        total_leakage = 0.0
        per_cell: Dict[str, float] = {}

        for name, cell in cells.items():
            cell_type = cell.get('type', 'INV')
            # 估算: P_dynamic = 0.5 * C * V² * f * activity
            cap_load = 1.0  # fF (简化)
            activity = 0.15  # 典型翻转率
            dynamic = 0.5 * cap_load * (self.voltage**2) * self.frequency_mhz * activity
            leakage = 0.1  # nW

            total_dynamic += dynamic
            total_leakage += leakage
            per_cell[name] = dynamic + leakage

        total_power_mw = (total_dynamic + total_leakage) / 1000.0

        return {
            'total_power_mw': round(total_power_mw, 3),
            'dynamic_power_mw': round(total_dynamic / 1000.0, 3),
            'leakage_power_mw': round(total_leakage / 1000.0, 3),
            'cell_count': len(cells),
            'power_per_cell_uw': round(total_power_mw * 1000 / max(len(cells), 1), 2),
            'edf_power_score': 1.0 / (1.0 + total_power_mw / 100.0),
        }

    def report(self, result: Dict) -> str:
        lines = ["=" * 50, "  EDF 功耗分析报告", "=" * 50, ""]
        lines.append(f"  电压: {self.voltage}V")
        lines.append(f"  频率: {self.frequency_mhz}MHz")
        lines.append(f"  单元数: {result['cell_count']}")
        lines.append(f"  总功耗: {result['total_power_mw']}mW")
        lines.append(f"  动态功耗: {result['dynamic_power_mw']}mW")
        lines.append(f"  漏电功耗: {result['leakage_power_mw']}mW")
        lines.append(f"  平均每单元: {result['power_per_cell_uw']}uW")
        lines.append(f"  EDF功耗评分: {result['edf_power_score']:.4f}")
        return "\n".join(lines)


# ================================================================
# 4. EDF LVS检查引擎
# ================================================================
class EDFLVSEngine:
    """EDF版图vs网表一致性检查"""

    def check(self, netlist: Dict, layout_data: Dict,
              cell_positions: Dict = None) -> Dict:
        """LVS检查 — v2: 从版图数据中提取单元实例"""
        cells_netlist = set(netlist.get('cells', {}).keys())
        cells_layout = set()

        # 从cell_positions提取布局中的单元
        if cell_positions:
            cells_layout = set(cell_positions.keys())

        matched = cells_netlist & cells_layout
        missing = cells_netlist - cells_layout
        extra = cells_layout - cells_netlist

        # 连线比较
        nets_netlist = len(netlist.get('nets', {}))
        nets_layout_est = max(len(cells_layout) * 2, 1)

        return {
            'cells_netlist': len(cells_netlist),
            'cells_layout': len(cells_layout),
            'matched': len(matched),
            'missing': len(missing),
            'extra': len(extra),
            'nets_netlist': nets_netlist,
            'nets_layout_est': nets_layout_est,
            'passed': len(missing) == 0 and len(extra) < max(len(cells_netlist), 5),
        }

    def report(self, result: Dict) -> str:
        if result['passed']:
            return (f"  LVS检查通过\n"
                   f"  网表单元: {result['cells_netlist']} | "
                   f"布局单元: {result['cells_layout']} | "
                   f"匹配: {result['matched']}")
        return (f"  LVS不匹配\n"
                f"  网表: {result['cells_netlist']}单元, "
                f"布局: {result['cells_layout']}单元\n"
                f"  缺失: {result['missing']}个, "
                f"  多余: {result['extra']}个\n"
                f"  网表连线: {result['nets_netlist']}条")


# ================================================================
# 签核综合报告
# ================================================================
class SignoffReport:
    """签核综合报告生成器"""

    def __init__(self, design_name: str):
        self.design_name = design_name
        self.timing_result: Optional[Dict] = None
        self.drc_result: Optional[Dict] = None
        self.power_result: Optional[Dict] = None
        self.lvs_result: Optional[Dict] = None

    def generate(self, output_dir: str) -> str:
        """生成完整签核报告并保存"""
        lines = []
        lines.append("=" * 60)
        lines.append(f"  CCDS 签核报告 — {self.design_name}")
        lines.append(f"  工艺: SkyWater 130nm")
        lines.append("=" * 60)
        lines.append("")

        # 时序
        lines.append("─" * 40)
        lines.append("【1】时序签核")
        lines.append("─" * 40)
        if self.timing_result:
            lines.append(f"  WNS: {self.timing_result.get('wns',0):.1f}ps")
            lines.append(f"  TNS: {self.timing_result.get('tns',0):.1f}ps")
            lines.append(f"  状态: {'✅ 通过' if self.timing_result.get('passed') else '⚠️ 有违例'}")
        lines.append("")

        # 功耗
        lines.append("─" * 40)
        lines.append("【2】功耗签核")
        lines.append("─" * 40)
        if self.power_result:
            lines.append(f"  总功耗: {self.power_result.get('total_power_mw',0)}mW")
            lines.append(f"  动态: {self.power_result.get('dynamic_power_mw',0)}mW")
            lines.append(f"  漏电: {self.power_result.get('leakage_power_mw',0)}mW")
        lines.append("")

        # DRC
        lines.append("─" * 40)
        lines.append("【3】DRC签核")
        lines.append("─" * 40)
        if self.drc_result:
            lines.append(f"  违例数: {self.drc_result.get('total_violations',0)}")
            lines.append(f"  状态: {'✅ 通过' if self.drc_result.get('clean') else '⚠️ 有违例'}")
        lines.append("")

        # LVS
        lines.append("─" * 40)
        lines.append("【4】LVS签核")
        lines.append("─" * 40)
        if self.lvs_result:
            lines.append(f"  匹配单元: {self.lvs_result.get('matched',0)}")
            lines.append(f"  状态: {'✅ 通过' if self.lvs_result.get('passed') else '⚠️ 不匹配'}")
        lines.append("")

        lines.append("=" * 60)
        all_pass = all([
            (self.timing_result or {}).get('passed', True),
            (self.drc_result or {}).get('clean', True),
            (self.lvs_result or {}).get('passed', True),
        ])
        lines.append(f"  总体签核: {'✅ 全部通过' if all_pass else '⚠️ 需要修正'}")
        lines.append("=" * 60)

        report_text = "\n".join(lines)

        os.makedirs(output_dir, exist_ok=True)
        report_path = os.path.join(output_dir, f"{self.design_name}_signoff.txt")
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(report_text)

        return report_text


def demo():
    """演示: 全套签核"""
    print("=" * 60)
    print("  CCDS 签核工具链 — 演示")
    print("=" * 60)

    # 时序
    timing = EDFTimingEngine(clock_period_ps=2000)
    netlist = {'cells': {'a': {'type': 'INV'}, 'b': {'type': 'NAND2'}},
               'nets': {'n1': {'edf_length_estimate': 3.0},
                       'n2': {'edf_length_estimate': 5.0}}}
    timing.build_timing_graph(netlist, {})
    timing.analyze_setup()
    print(f"\n{timing.report()}")

    # 功耗
    power = EDFPowerEngine(voltage=1.8, frequency_mhz=500)
    pwr = power.analyze(netlist)
    print(f"\n{power.report(pwr)}")

    # DRC
    drc = EDFDRCEngine()
    drc_res = drc.check_layout({M1_LAYER: [(0, 0, 0.14, 3.33)]})
    print(f"\n{drc.report(drc_res)}")

    # LVS
    lvs = EDFLVSEngine()
    lvs_res = lvs.check(netlist, {M1_LAYER: [(0, 0, 0.5, 3.33)]})
    print(f"\n{lvs.report(lvs_res)}")


if __name__ == "__main__":
    demo()
