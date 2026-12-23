"""
CCDS 多Corner签核 + 3D寄生提取引擎

MCMM (Multi-Corner Multi-Mode):
  3工艺角 × 3温度 = 9 PVT Corner
  SS/-40, SS/25, SS/125 — 最慢
  TT/-40, TT/25, TT/125 — 典型
  FF/-40, FF/25, FF/125 — 最快

OCV: On-Chip Variation — 片上工艺偏差分析
  时序路径 = max_path + n_sigma × std_dev

3D寄生提取:
  C_total = C_parallel_plate + C_fringe + C_coupling
  五层金属 (M1-M5): 介电常数、厚度、间距
"""
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional

# ================================================================
# PVT Corner 定义
# ================================================================
@dataclass
class PVTCorner:
    name: str; temp_c: int; vdd_factor: float
    r_factor: float; c_factor: float; delay_factor: float
    leakage_factor: float

CORNER_DEFS = {
    "SS_-40": PVTCorner("SS_-40",-40,0.90, 1.30, 1.20, 1.55, 0.3),
    "SS_25":  PVTCorner("SS_25", 25,0.90, 1.25, 1.18, 1.45, 0.5),
    "SS_125": PVTCorner("SS_125",125,0.90, 1.35, 1.22, 1.60, 2.0),
    "TT_-40": PVTCorner("TT_-40",-40,1.00, 1.00, 1.00, 1.00, 0.5),
    "TT_25":  PVTCorner("TT_25", 25,1.00, 1.00, 1.00, 1.00, 1.0),
    "TT_125": PVTCorner("TT_125",125,1.00, 1.08, 1.05, 1.15, 3.0),
    "FF_-40": PVTCorner("FF_-40",-40,1.10, 0.72, 0.82, 0.60, 2.0),
    "FF_25":  PVTCorner("FF_25", 25,1.10, 0.75, 0.85, 0.65, 3.0),
    "FF_125": PVTCorner("FF_125",125,1.10, 0.80, 0.88, 0.72, 6.0),
}

# ================================================================
# 3D 寄生提取 — 金属层RC参数
# ================================================================
@dataclass
class MetalLayer:
    name: str; thickness_um: float; width_min_um: float
    r_per_um: float    # 方阻 Ω/sq
    c_per_um: float    # 对地电容 fF/um
    cc_per_um: float   # 耦合电容 fF/um (同层间距)
    epsilon_r: float = 4.2  # SiO2介电常数
    height_above_um: float = 0.3  # 距下层高度
    def __post_init__(self):
        self.r_per_sq = self.r_per_um / self.thickness_um

METAL_LAYERS_7NM = {
    "M1": MetalLayer("M1", 0.04, 0.024, 0.35, 0.22, 0.12, 4.2, 0.30),
    "M2": MetalLayer("M2", 0.04, 0.028, 0.20, 0.20, 0.09, 4.0, 0.35),
    "M3": MetalLayer("M3", 0.05, 0.032, 0.12, 0.18, 0.06, 3.8, 0.40),
    "M4": MetalLayer("M4", 0.06, 0.040, 0.08, 0.15, 0.04, 3.6, 0.50),
    "M5": MetalLayer("M5", 0.08, 0.050, 0.05, 0.12, 0.02, 3.4, 0.60),
}

METAL_LAYERS_130NM = {
    "M1": MetalLayer("M1", 0.35, 0.14, 0.35, 0.20, 0.14, 4.2, 0.40),
    "M2": MetalLayer("M2", 0.35, 0.14, 0.20, 0.18, 0.10, 4.0, 0.50),
    "M3": MetalLayer("M3", 0.45, 0.20, 0.10, 0.15, 0.06, 3.8, 0.60),
    "M4": MetalLayer("M4", 0.55, 0.28, 0.06, 0.12, 0.04, 3.6, 0.70),
    "M5": MetalLayer("M5", 0.80, 0.40, 0.04, 0.10, 0.02, 3.4, 0.80),
}


class EDFParasiticExtractor:
    """EDF 3D寄生RC提取器"""

    def __init__(self, process: str = "130nm"):
        self.process = process
        self.layers = METAL_LAYERS_130NM if "130" in process else METAL_LAYERS_7NM
        self.epsilon_0 = 8.854e-18  # F/um (vacuum permittivity)

    def extract_net_rc(self, net_name: str,
                       segments: List[Tuple[float, float, float, float, str]],
                       pos_map: Dict[str, Tuple] = None) -> Dict:
        """
        提取单条连线的RC参数
        segments: [(x1,y1,x2,y2,layer), ...]
        """
        total_r = 0.0; total_c = 0.0; total_cc = 0.0

        for x1, y1, x2, y2, layer_name in segments:
            layer = self.layers.get(layer_name)
            if not layer:
                continue

            length_um = np.sqrt((x2-x1)**2 + (y2-y1)**2)
            if length_um < 0.001:
                continue

            # 电阻: R = R_sq × (L/W)
            width_um = layer.width_min_um * 2  # 实际布线宽度 ≈ 2×最小宽
            r = layer.r_per_um * length_um * (1.0 / width_um)

            # 对地电容: C = C_parallel_plate + C_fringe
            # 平行板: C_pp = ε₀εᵣ × (W×L) / d
            c_pp = (self.epsilon_0 * layer.epsilon_r *
                    width_um * length_um / layer.height_above_um) * 1e15  # F → fF

            # 边缘电容: C_fringe ≈ 2 × ε₀εᵣ × L × ln(1 + t/d)
            t = layer.thickness_um
            d = layer.height_above_um
            c_fringe = (2 * self.epsilon_0 * layer.epsilon_r *
                       length_um * np.log(1 + t/d)) * 1e15

            # 耦合电容 (到相邻线)
            c_coupling = layer.cc_per_um * length_um

            total_r += r
            total_c += c_pp + c_fringe
            total_cc += c_coupling

        return {
            'r_total_ohm': round(total_r, 3),
            'c_gnd_ff': round(total_c, 2),
            'c_coupling_ff': round(total_cc, 2),
            'c_total_ff': round(total_c + total_cc, 2),
            'rc_delay_ps': round(total_r * (total_c + total_cc) * 0.001, 1),
        }

    def extract_design_rc(self, routes: List,
                          connections: Dict = None) -> Dict:
        """提取整个设计的寄生RC"""
        net_results = {}
        total_r = 0.0; total_c = 0.0; max_rc = 0.0

        for route in routes:
            if len(route) < 3:
                continue
            x1, y1, x2, y2, layer = route
            segs = [(x1, y1, x2, y2, layer)]
            rc = self.extract_net_rc(f"route_{len(net_results)}", segs)
            net_results[f"n{len(net_results)}"] = rc
            total_r += rc['r_total_ohm']
            total_c += rc['c_total_ff']
            max_rc = max(max_rc, rc['rc_delay_ps'])

        return {
            'total_r_ohm': round(total_r, 1),
            'total_c_ff': round(total_c, 1),
            'max_rc_ps': round(max_rc, 1),
            'net_count': len(net_results),
            'nets': net_results,
        }


class EDFMultiCorner:
    """EDF多Corner MCMM签核引擎"""

    def __init__(self, process: str = "130nm"):
        self.corners = CORNER_DEFS
        self.results: Dict[str, Dict] = {}

    def analyze(self, base_timing: Dict, base_power: Dict,
                corners: List[str] = None) -> Dict:
        """多corner分析"""
        if corners is None:
            corners = list(self.corners.keys())

        self.results = {}
        worst_wns = 9999
        worst_corner = ""

        for cname in corners:
            corner = self.corners[cname]
            # 应用corner因子
            ctiming = {
                'wns': base_timing.get('wns', 0) * corner.delay_factor,
                'tns': base_timing.get('tns', 0) * corner.delay_factor,
                'max_delay_ps': base_timing.get('max_delay_ps', 0) * corner.delay_factor,
                'passed': True,  # will be determined below
            }
            cpower = {
                'total_mw': base_power.get('total_power_mw', 1) * corner.leakage_factor,
                'leakage_nw': base_power.get('leakage_power_nw', 100) * corner.leakage_factor,
            }
            ctiming['passed'] = ctiming['wns'] >= 0  # WNS>=0 means slack OK

            self.results[cname] = {
                'corner': cname, 'temp_c': corner.temp_c,
                'timing': ctiming, 'power': cpower,
            }

            if ctiming['wns'] < worst_wns:
                worst_wns = ctiming['wns']
                worst_corner = cname

        return {
            'corners_analyzed': len(corners),
            'worst_corner': worst_corner,
            'worst_wns': round(worst_wns, 1),
            'all_corners_pass': all(r['timing']['passed'] for r in self.results.values()),
            'detail': self.results,
        }

    def report(self) -> str:
        """生成多corner签核报告"""
        lines = ["MCMM多Corner签核报告",
                 "=" * 50,
                 f"{'Corner':<12} {'Temp':<8} {'WNS':<10} {'功耗':<10} {'状态':<8}"]
        for cname, r in self.results.items():
            t = r['timing']
            p = r['power']
            status = "OK" if t['passed'] else "FAIL"
            lines.append(f"{cname:<12} {r['temp_c']:>3}C    {t['wns']:>8.1f}ps "
                        f"{p['total_mw']:>8.2f}mW {'✅' if t['passed'] else '❌':>6}")
        lines.append("")
        lines.append(f"最差Corner: {max(((c, r['timing']['wns']) for c, r in self.results.items()), key=lambda x: x[1])[0]}")
        lines.append(f"全部通过: {'✅' if all(r['timing']['passed'] for r in self.results.values()) else '❌'}")
        return "\n".join(lines)


class EDFOCVAnalysis:
    """EDF片上偏差分析 (OCV/AOCV)"""

    def __init__(self, sigma: float = 0.05):
        self.sigma = sigma  # 片上偏差标准差 (5%)

    def derate(self, delay_ps: float, stage_count: int) -> Dict:
        """
        OCV降额分析
        launch_clock = base_delay × (1 + n×σ)
        capture_clock = base_delay × (1 - n×σ)
        setup_margin = period - launch - data_path - capture
        """
        n_sigma = 3  # 3-sigma
        launch_derate = 1.0 + n_sigma * self.sigma / np.sqrt(stage_count)
        capture_derate = 1.0 - n_sigma * self.sigma / np.sqrt(stage_count)

        return {
            'stages': stage_count,
            'sigma': self.sigma,
            'launch_derate': round(launch_derate, 4),
            'capture_derate': round(capture_derate, 4),
            'worst_case_delay': round(delay_ps * launch_derate, 1),
        }

    def analyze_path(self, net_delays: Dict,
                     clock_period_ps: float = 2000) -> Dict:
        """分析关键路径OCV"""
        violations = []
        for net, delay in net_delays.items():
            ocv = self.derate(delay, stage_count=len(net_delays))
            margin = clock_period_ps - ocv['worst_case_delay']
            if margin < 0:
                violations.append({
                    'net': net, 'delay': delay,
                    'ocv_delay': ocv['worst_case_delay'],
                    'margin': round(margin, 1),
                })

        return {
            'total_nets': len(net_delays),
            'violations': len(violations),
            'worst_margin_ps': round(min(v['margin'] for v in violations), 1) if violations else 999,
            'detail': violations[:5],
        }


def demo():
    print("=== MCMM + 3D寄生提取 验证 ===")

    # 寄生提取
    pe = EDFParasiticExtractor("130nm")
    test_routes = [
        (0, 0, 10, 0, "M1"),
        (10, 0, 10, 20, "M2"),
        (10, 20, 30, 20, "M3"),
    ]
    rc = pe.extract_design_rc(test_routes)
    print(f"寄生RC: {rc['net_count']}线, R={rc['total_r_ohm']}Ω, C={rc['total_c_ff']}fF, maxRC={rc['max_rc_ps']}ps")

    # 单线
    rc1 = pe.extract_net_rc("test", [(0, 0, 100, 0, "M1")])
    print(f"100um M1: R={rc1['r_total_ohm']}Ω, C={rc1['c_total_ff']}fF, delay={rc1['rc_delay_ps']}ps")

    # MCMM
    mc = EDFMultiCorner()
    base_t = {'wns': 500, 'tns': 0, 'max_delay_ps': 1500}
    base_p = {'total_power_mw': 2.0, 'leakage_power_nw': 100}
    mc_res = mc.analyze(base_t, base_p, ["SS_25","TT_25","FF_25"])
    print(f"\nMCMM: {mc_res['corners_analyzed']} corners, worst={mc_res['worst_corner']} WNS={mc_res['worst_wns']}ps")
    print(mc.report())

    # OCV
    ocv = EDFOCVAnalysis(sigma=0.05)
    delays = {'n1': 300, 'n2': 450, 'n3': 600, 'n4': 800}
    ocv_res = ocv.analyze_path(delays, 2000)
    print(f"\nOCV: {ocv_res['total_nets']} nets, {ocv_res['violations']} violations, "
          f"margin={ocv_res['worst_margin_ps']}ps")

if __name__ == "__main__":
    demo()
