"""
CCDS ASAP7 7nm FinFET PDK适配器

ASAP7是Arizona State University开发的7nm FinFET预测性PDK。
虽然不是生产PDK，但工艺假设基于已发表的FinFET数据，
可用于验证EDF理论在先进节点上的可行性。

关键参数:
  工艺节点: 7nm FinFET
  标准单元轨道: 7.5-track (HD) / 6-track (UHD)
  电源电压: 0.7V
  鳍片间距: 27nm
  栅极长度: 21nm (effective)
  金属层: 最多4层 (M1-M4)
  接触孔: 18nm

参考文献:
  ASAP7 PDK: Clark et al., "ASAP7: A 7-nm finFET predictive process design kit"
  Microelectronics Journal, 2016
"""
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
from enum import IntEnum
import math


# ================================================================
# ASAP7 GDS层号定义
# ================================================================
class ASAP7Layer(IntEnum):
    """ASAP7 7nm FinFET GDS层号"""
    # 阱
    NWELL = 1
    PWELL = 2
    # Fin (鳍片层 - FinFET特有!)
    FIN = 10          # 鳍片定义层
    FINCUT = 11       # 鳍片切割
    # 有源区
    ACTIVE = 20       # RX/有源区
    # 栅极
    GATE = 30         # 多晶硅栅 (PC)
    GATECUT = 31      # 栅极切割
    # 轻掺杂
    LISD = 40         # N型LDD
    # 接触
    CONTACT = 50      # CO (LI等效)
    # 金属
    M1 = 60           # 金属1 (最细层, 36nm pitch)
    V1 = 61           # 通孔1
    M2 = 62           # 金属2 (48nm pitch)
    V2 = 63           # 通孔2
    M3 = 64           # 金属3 (64nm pitch)
    V3 = 65           # 通孔3
    M4 = 66           # 金属4 (顶层, 厚金属)

# 导出简写
ASAP7_FIN = 10
ASAP7_GATE = 30
ASAP7_M1 = 60
ASAP7_M2 = 62
ASAP7_M3 = 64
ASAP7_CONTACT = 50
ASAP7_ACTIVE = 20


# ================================================================
# 7nm FinFET设计规则
# ================================================================
@dataclass
class ASAP7DesignRules:
    """ASAP7 7nm FinFET 设计规则"""

    # FinFET特有规则
    fin_pitch: float = 0.027           # 鳍片间距 27nm
    fin_width: float = 0.007           # 鳍片宽度 7nm
    fin_height: float = 0.032          # 鳍片高度 32nm
    min_fins_per_transistor: int = 1   # 最小鳍数
    max_fins_per_transistor: int = 8   # 最大鳍数 (驱动强度控制)
    fin_direction: str = "vertical"    # 鳍片方向 (固定)

    # 栅极
    gate_length: float = 0.021         # 有效栅长 21nm
    gate_pitch: float = 0.054          # 多晶硅间距 54nm (CPP)
    gate_extension: float = 0.018      # 栅极超出有源区

    # 有源区
    active_width_min: float = 0.042    # 最小有源区宽度

    # 接触
    contact_size: float = 0.018        # 接触孔 18nm
    contact_pitch: float = 0.054       # 接触孔间距

    # 金属层 (最细层)
    m1_pitch: float = 0.036            # M1间距 36nm
    m1_width: float = 0.018            # M1宽度 18nm
    m2_pitch: float = 0.048            # M2间距 48nm
    m3_pitch: float = 0.064            # M3间距 64nm

    # 标准单元
    track_height_7_5: float = 0.240    # 7.5-track单元高度 (um)
    track_height_6: float = 0.200      # 6-track单元高度 (um)
    tap_cell_pitch: float = 1.5        # tap cell间距 (um)

    # 电源
    supply_voltage: float = 0.70       # Vdd (V)
    power_rail_m1: float = 0.036       # 电源轨宽度 (M1)

    # 扩散各向异性 (EDF特有)
    fin_diffusion_parallel: float = 1.0    # 沿鳍片方向扩散系数
    fin_diffusion_perpendicular: float = 0.05  # 垂直于鳍片方向扩散系数 (FinFET约束!)

    def get_anisotropy_tensor(self) -> np.ndarray:
        """获取FinFET各向异性扩散张量"""
        if self.fin_direction == "vertical":
            return np.array([[1.0, 0.0], [0.0, 0.05]])
        else:
            return np.array([[0.05, 0.0], [0.0, 1.0]])

    def max_fins_for_drive(self, drive_strength: int) -> int:
        """根据驱动强度确定鳍数"""
        return min(drive_strength, self.max_fins_per_transistor)

    def check_fin_pitch(self, spacing: float) -> Tuple[bool, str]:
        if spacing < self.fin_pitch:
            return False, f"鳍片间距{spacing:.3f}um < 最小{self.fin_pitch:.3f}um"
        return True, "OK"

    def check_gate_pitch(self, spacing: float) -> Tuple[bool, str]:
        if spacing < self.gate_pitch:
            return False, f"栅极间距{spacing:.3f}um < 最小{self.gate_pitch:.3f}um"
        return True, "OK"


class ASAP7StdCell:
    """ASAP7 7nm FinFET 标准单元生成器"""

    def __init__(self, rules: ASAP7DesignRules = None,
                 track_type: str = "7.5T"):
        self.rules = rules or ASAP7DesignRules()
        self.track_type = track_type
        self.height = (self.rules.track_height_7_5 if track_type == "7.5T"
                      else self.rules.track_height_6)

    def generate_inv_finfet(self, name: str = "INVx1_ASAP7",
                            fins_p: int = 1, fins_n: int = 1) -> Dict:
        """
        生成FinFET反相器

        FinFET版图结构 (俯视图):
          ┌──────────────────────────────┐
          │  FIN (垂直鳍片)               │
          │  ┃┃┃  PMOS                  │
          │  ━━  GATE (水平栅极)          │
          │  ┃    NMOS                  │
          └──────────────────────────────┘

        垂直鳍片 + 水平栅极 = FinFET三栅结构
        """
        fp = self.rules.fin_pitch
        cpp = self.rules.gate_pitch
        w = cpp * 3  # 3 CPP宽
        h = self.height

        layers = {}

        # FIN (鳍片层) - FinFET最独特的层
        fin_x_start = w * 0.25
        fin_positions = []  # PMOS鳍片在上半部
        for i in range(fins_p):
            x = fin_x_start + i * fp
            layers.setdefault(ASAP7_FIN, []).append(
                (x, h*0.55, x + self.rules.fin_width, h*0.85))
            fin_positions.append(x)

        for i in range(fins_n):
            x = fin_x_start + i * fp
            layers.setdefault(ASAP7_FIN, []).append(
                (x, h*0.15, x + self.rules.fin_width, h*0.45))

        # GATE (栅极 - 横跨所有鳍片)
        gate_x = w * 0.45
        layers[ASAP7_GATE] = [
            (gate_x, h*0.10, gate_x + self.rules.gate_length, h*0.90)]

        # ACTIVE (有源区)
        layers[ASAP7_ACTIVE] = [
            (w*0.15, h*0.12, w*0.85, h*0.88)]

        # CONTACT
        layers[ASAP7_CONTACT] = [
            (w*0.55, h*0.60, w*0.70, h*0.75),  # PMOS漏极接触
            (w*0.55, h*0.25, w*0.70, h*0.40),  # NMOS漏极接触
        ]

        # M1
        m1_w = self.rules.m1_width
        layers[ASAP7_M1] = [
            (0, h - m1_w, w, h),     # VDD
            (0, 0, w, m1_w),          # VSS
            (w*0.55, h*0.40, w*0.75, h*0.60),  # 输出Y
        ]

        ports = {
            'A': {'x': gate_x, 'y': h*0.50, 'layer': ASAP7_M1},
            'Y': {'x': w*0.65, 'y': h*0.50, 'layer': ASAP7_M1},
        }

        return {
            'name': name, 'width': w, 'height': h,
            'layers': layers, 'ports': ports,
            'process': 'ASAP7_7nm_FinFET',
            'num_fins': fins_p + fins_n,
        }

    def generate_nand2_finfet(self, name: str = "NAND2x1_ASAP7") -> Dict:
        """生成FinFET NAND2"""
        return self.generate_inv_finfet(name, fins_p=2, fins_n=2)

    def generate_nor2_finfet(self, name: str = "NOR2x1_ASAP7") -> Dict:
        """生成FinFET NOR2"""
        return self.generate_inv_finfet(name, fins_p=2, fins_n=2)

    def generate_dff_finfet(self, name: str = "DFFx1_ASAP7") -> Dict:
        """生成FinFET DFF (简化master-slave)"""
        cpp = self.rules.gate_pitch
        w = cpp * 8
        h = self.height

        layers = {}
        # 多个鳍片
        for i in range(4):
            x = w * 0.15 + i * self.rules.fin_pitch
            layers.setdefault(ASAP7_FIN, []).extend([
                (x, h*0.55, x + 0.007, h*0.85),
                (x, h*0.15, x + 0.007, h*0.45),
            ])
        # 栅极
        for gx in [w*0.2, w*0.4, w*0.6, w*0.8]:
            layers.setdefault(ASAP7_GATE, []).append(
                (gx, h*0.10, gx + 0.018, h*0.90))
        layers[ASAP7_ACTIVE] = [(w*0.1, h*0.10, w*0.9, h*0.90)]
        layers[ASAP7_M1] = [
            (0, h - 0.018, w, h), (0, 0, w, 0.018),
            (w*0.70, h*0.40, w*0.85, h*0.60),
        ]

        return {
            'name': name, 'width': w, 'height': h,
            'layers': layers,
            'ports': {
                'D': {'x': w*0.12, 'y': h*0.50, 'layer': ASAP7_M1},
                'CLK': {'x': w*0.38, 'y': h*0.50, 'layer': ASAP7_M1},
                'Q': {'x': w*0.78, 'y': h*0.50, 'layer': ASAP7_M1},
            },
            'process': 'ASAP7_7nm_FinFET',
        }


class ASAP7DRC:
    """ASAP7 7nm DRC检查"""

    def __init__(self, rules: ASAP7DesignRules = None):
        self.rules = rules or ASAP7DesignRules()
        self.violations: List[str] = []

    def check(self, layout: Dict) -> List[str]:
        self.violations = []

        for layer, shapes in layout.get('layers', {}).items():
            if layer != ASAP7_FIN:
                continue
            # 检查鳍片间距
            fin_x_positions = sorted([s[0] for s in shapes])
            for i in range(1, len(fin_x_positions)):
                spacing = fin_x_positions[i] - fin_x_positions[i-1]
                ok, msg = self.rules.check_fin_pitch(spacing)
                if not ok:
                    self.violations.append(msg)

        return self.violations

    @property
    def is_clean(self) -> bool:
        return len(self.violations) == 0


def demo():
    """演示: ASAP7 FinFET标准单元"""
    print("=" * 60)
    print("  CCDS ASAP7 7nm FinFET PDK — 演示")
    print("=" * 60)

    rules = ASAP7DesignRules()
    cell_lib = ASAP7StdCell(rules)

    # INV
    inv = cell_lib.generate_inv_finfet("INVx1_ASAP7", fins_p=1, fins_n=1)
    print(f"\n[FinFET INV] {inv['width']*1000:.0f}nm x {inv['height']*1000:.0f}nm")
    print(f"  鳍片: {inv['num_fins']}个")
    print(f"  鳍片间距: {rules.fin_pitch*1000:.0f}nm")
    print(f"  栅长: {rules.gate_length*1000:.0f}nm")
    print(f"  扩散各向异性: ||={rules.fin_diffusion_parallel}, "
          f"⊥={rules.fin_diffusion_perpendicular}")

    # NAND2
    nand = cell_lib.generate_nand2_finfet()
    print(f"\n[FinFET NAND2] {nand['width']*1000:.0f}nm x {nand['height']*1000:.0f}nm")

    # DFF
    dff = cell_lib.generate_dff_finfet()
    print(f"\n[FinFET DFF] {dff['width']*1000:.0f}nm x {dff['height']*1000:.0f}nm")

    # DRC
    drc = ASAP7DRC(rules)
    drc.check(inv)
    print(f"\n[DRC] {'PASS' if drc.is_clean else 'FAIL: '+str(len(drc.violations))+' violations'}")
    for v in drc.violations[:3]:
        print(f"  {v}")

    print(f"\n{'-'*40}")
    print(f"  7nm FinFET扩散张量 (EDF):")
    D = rules.get_anisotropy_tensor()
    print(f"  D_||     = {D[0,0]:.2f} (沿鳍片方向)")
    print(f"  D_perp   = {D[1,1]:.2f} (垂直鳍片方向)")
    print(f"  anisotropy ratio = {D[0,0]/D[1,1]:.0f}:1")
    print("  这意味着EDF场沿鳍片方向扩散快20倍，")
    print("  自然驱动布局对齐到FinFET网格。")

    return inv, rules


if __name__ == "__main__":
    demo()
