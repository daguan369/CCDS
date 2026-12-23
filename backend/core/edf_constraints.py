"""
CCDS EDF约束系统 — 替代SDC (Synopsys Design Constraints)

基于存在度的时序约束、面积约束、功耗约束。
传统SDC使用Tcl格式，EDF约束系统使用Python原生定义。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set
from enum import Enum
import numpy as np


class ConstraintType(Enum):
    CLOCK = "clock"
    INPUT_DELAY = "input_delay"
    OUTPUT_DELAY = "output_delay"
    FALSE_PATH = "false_path"
    MULTICYCLE_PATH = "multicycle_path"
    MAX_AREA = "max_area"
    MAX_POWER = "max_power"
    MAX_TRANSITION = "max_transition"
    MAX_FANOUT = "max_fanout"
    MAX_CAPACITANCE = "max_capacitance"
    CLOCK_GROUP = "clock_group"
    CLOCK_UNCERTAINTY = "clock_uncertainty"


@dataclass
class EDFClock:
    """EDF时钟定义"""
    name: str
    period_ns: float
    waveform: Tuple[float, float] = (0.0, 0.5)  # 上升/下降时间比例
    # 存在度参数
    edf_jitter: float = 0.01  # 时钟抖动 (ns)
    edf_skew: float = 0.02    # 时钟偏移 (ns)
    # 生成的时钟
    generated: bool = False
    master_clock: str = ""
    divide_by: int = 1

    @property
    def frequency_mhz(self) -> float:
        return 1000.0 / self.period_ns

    @property
    def edf_duty_cycle(self) -> float:
        """EDF占空比 = 高电平时间/周期"""
        return abs(self.waveform[1] - self.waveform[0])


class EDFConstraint:
    """单个EDF约束"""

    def __init__(self, ctype: ConstraintType, **kwargs):
        self.ctype = ctype
        self.params = kwargs

    def to_edf(self) -> float:
        """将约束转化为EDF惩罚项"""
        if self.ctype == ConstraintType.CLOCK:
            period = self.params.get('period_ns', 1.0)
            return 1.0 / max(period, 0.1)

        elif self.ctype == ConstraintType.MAX_AREA:
            return 1.0 / max(self.params.get('area_um2', 100), 1)

        elif self.ctype == ConstraintType.MAX_POWER:
            return 1.0 / max(self.params.get('power_mw', 100), 1)

        elif self.ctype == ConstraintType.MAX_FANOUT:
            return 1.0 / max(self.params.get('max_fanout', 16), 1)

        return 0.0

    def __repr__(self):
        return f"EDFConstraint({self.ctype.value}: {self.params})"


class EDFConstraintSystem:
    """EDF约束系统 — 替代SDC"""

    def __init__(self, design_name: str = "CCDS"):
        self.design_name = design_name
        self.clocks: Dict[str, EDFClock] = {}
        self.constraints: List[EDFConstraint] = []
        self.false_paths: List[Tuple[str, str]] = []
        self.multicycle_paths: List[Tuple[str, str, int]] = []
        self.input_delays: Dict[str, float] = {}
        self.output_delays: Dict[str, float] = {}

    # ================================================================
    # 约束定义API (类SDC语法, 但Python原生)
    # ================================================================

    def create_clock(self, name: str, period_ns: float,
                    port: str = "",
                    waveform: Tuple[float, float] = (0, 0.5)) -> EDFClock:
        """定义时钟"""
        clock = EDFClock(
            name=name, period_ns=period_ns,
            waveform=waveform)
        self.clocks[name] = clock
        self.constraints.append(EDFConstraint(
            ConstraintType.CLOCK, name=name,
            period_ns=period_ns, port=port,
            waveform=waveform))
        return clock

    def create_generated_clock(self, name: str, master: str,
                              divide_by: int = 1) -> EDFClock:
        """定义生成时钟"""
        if master not in self.clocks:
            raise ValueError(f"Master clock '{master}' not defined")

        master_clock = self.clocks[master]
        clock = EDFClock(
            name=name,
            period_ns=master_clock.period_ns * divide_by,
            waveform=master_clock.waveform,
            generated=True,
            master_clock=master,
            divide_by=divide_by)
        self.clocks[name] = clock
        return clock

    def set_input_delay(self, delay_ns: float,
                       clock_name: str = "",
                       ports: List[str] = None):
        """设置输入延迟"""
        for port in (ports or ["*"]):
            self.input_delays[port] = delay_ns
        self.constraints.append(EDFConstraint(
            ConstraintType.INPUT_DELAY,
            delay_ns=delay_ns, clock=clock_name, ports=ports or ["*"]))

    def set_output_delay(self, delay_ns: float,
                        clock_name: str = "",
                        ports: List[str] = None):
        """设置输出延迟"""
        for port in (ports or ["*"]):
            self.output_delays[port] = delay_ns
        self.constraints.append(EDFConstraint(
            ConstraintType.OUTPUT_DELAY,
            delay_ns=delay_ns, clock=clock_name, ports=ports or ["*"]))

    def set_false_path(self, from_cell: str, to_cell: str):
        """设置伪路径"""
        self.false_paths.append((from_cell, to_cell))
        self.constraints.append(EDFConstraint(
            ConstraintType.FALSE_PATH,
            from_cell=from_cell, to_cell=to_cell))

    def set_multicycle_path(self, from_cell: str, to_cell: str,
                           setup: int = 2):
        """设置多周期路径"""
        self.multicycle_paths.append((from_cell, to_cell, setup))
        self.constraints.append(EDFConstraint(
            ConstraintType.MULTICYCLE_PATH,
            from_cell=from_cell, to_cell=to_cell,
            setup=setup))

    def set_max_area(self, area_um2: float):
        """设置最大面积约束"""
        self.constraints.append(EDFConstraint(
            ConstraintType.MAX_AREA, area_um2=area_um2))

    def set_max_power(self, power_mw: float):
        """设置最大功耗约束"""
        self.constraints.append(EDFConstraint(
            ConstraintType.MAX_POWER, power_mw=power_mw))

    def set_max_fanout(self, max_fanout: int = 16):
        """设置最大扇出约束"""
        self.constraints.append(EDFConstraint(
            ConstraintType.MAX_FANOUT, max_fanout=max_fanout))

    # ================================================================
    # EDF评估
    # ================================================================

    def compute_edf_penalty(self) -> float:
        """计算约束EDF惩罚总和"""
        return sum(c.to_edf() for c in self.constraints)

    def check_violations(self) -> List[str]:
        """检查约束违例"""
        violations = []
        # 简化: 报告当前约束状态
        if not self.clocks:
            violations.append("WARNING: 未定义时钟")
        if len(self.false_paths) > 0:
            violations.append(f"INFO: {len(self.false_paths)}条伪路径已设置")
        if len(self.multicycle_paths) > 0:
            violations.append(f"INFO: {len(self.multicycle_paths)}条多周期路径")
        return violations

    def get_timing_budget(self) -> Dict:
        """获取时序预算摘要"""
        if not self.clocks:
            return {"error": "未定义时钟"}

        result = {}
        for name, clock in self.clocks.items():
            result[f"clock_{name}"] = {
                "period_ns": clock.period_ns,
                "frequency_mhz": clock.frequency_mhz,
                "setup_budget_ns": round(
                    clock.period_ns - clock.edf_jitter - clock.edf_skew, 3),
            }
        return result

    def to_edf_matrix(self, netlist_size: int) -> np.ndarray:
        """将约束转化为EDF连接矩阵修正

        - 伪路径: 移除连接矩阵中的对应边
        - 多周期路径: 降低对应边的权重
        - 关键路径: 提升对应边的权重
        """
        C_mod = np.ones(netlist_size) * 0.5

        # 伪路径 → 权重为0
        for from_cell, to_cell in self.false_paths:
            # 在实际实现中, 需要将名称映射到矩阵索引
            pass

        # 多周期 → 权重降低
        for from_cell, to_cell, setup in self.multicycle_paths:
            pass

        return C_mod

    def report(self) -> str:
        """生成约束报告"""
        lines = [f"=== EDF约束报告: {self.design_name} ===", ""]

        lines.append(f"时钟 ({len(self.clocks)}个):")
        for name, clock in self.clocks.items():
            lines.append(f"  {name}: {clock.period_ns}ns "
                        f"({clock.frequency_mhz:.0f}MHz)")
        lines.append("")

        lines.append(f"时序约束:")
        lines.append(f"  输入延迟: {len(self.input_delays)}个")
        lines.append(f"  输出延迟: {len(self.output_delays)}个")
        lines.append(f"  伪路径:   {len(self.false_paths)}条")
        lines.append(f"  多周期:   {len(self.multicycle_paths)}条")
        lines.append("")

        violations = self.check_violations()
        lines.append(f"违例检查: {len(violations)}项")
        for v in violations:
            lines.append(f"  {v}")

        return "\n".join(lines)


def demo():
    """演示: EDF约束系统"""
    print("=" * 50)
    print("  EDF约束系统 — 演示")
    print("=" * 50)

    cs = EDFConstraintSystem("AI_ACCELERATOR")

    # 定义时钟
    cs.create_clock("sys_clk", period_ns=2.0, port="clk",
                   waveform=(0, 0.5))  # 500MHz
    cs.create_generated_clock("div2_clk", master="sys_clk",
                             divide_by=2)  # 250MHz

    # 时序约束
    cs.set_input_delay(0.5, clock_name="sys_clk")
    cs.set_output_delay(0.3, clock_name="sys_clk")
    cs.set_false_path("test_reg", "output_port")
    cs.set_multicycle_path("slow_path_src", "slow_path_dst", setup=2)

    # 物理约束
    cs.set_max_area(1000.0)
    cs.set_max_power(500.0)
    cs.set_max_fanout(32)

    print(cs.report())
    print(f"\n  EDF惩罚: {cs.compute_edf_penalty():.4f}")
    print(f"  时序预算: {cs.get_timing_budget()}")


if __name__ == "__main__":
    demo()
