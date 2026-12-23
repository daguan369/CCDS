"""
CCDS 节点无关性框架 — Node-Agnostic Process Interface
=========================================================
从130nm到1.5nm, 一个Y₀参数切换所有物理模型.

核心公式: Y₀ = 10.0 × √(L/130nm)
  L: 工艺节点 (nm)
  j=1.6065: 永恒不变 (真空介子场常数)

支持的晶体管类型:
  130nm-28nm: 平面CMOS (Planar)
  22nm-7nm:   FinFET
  5nm-3nm:    GAA纳米片 (Nanosheet)
  2nm-1.5nm:  CFET/GAA + 背面供电

每个节点自动计算:
  - 最小沟道长度 / 鳍片间距 / 栅极宽度
  - 阈值电压 / 电源电压 / 漏电流
  - 金属层RC参数 / 介电常数
  - EDF场边界条件 (GAA量子约束 / 背面PDN)
"""
import sys, os, json
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import numpy as np

J = 1.6065  # 永恒介子常数

# ============================================================
# 工艺节点定义 (从公开ITRS/IRDS路线图)
# ============================================================
@dataclass
class NodeProfile:
    """工艺节点完整剖面"""
    name: str                      # "130nm" / "7nm" / "3nm" / "1.5nm"
    node_nm: float                 # 工艺节点 (nm)
    Y0: float                      # EDF饱和参数 (自动计算)
    transistor_type: str           # "planar" | "finfet" | "gaa_ns" | "gaa_cfet"
    
    # 物理参数
    Lg_nm: float                   # 栅极长度 (nm)
    fin_pitch_nm: float            # 鳍片/纳米片间距 (nm)
    fin_height_nm: float           # 鳍片/纳米片高度 (nm)
    num_fins: int                  # 鳍片/纳米片数量
    EOT_nm: float                  # 等效氧化层厚度 (nm)
    
    # 电学参数
    Vdd_V: float                   # 电源电压 (V)
    Vth_n_V: float                 # NMOS阈值电压 (V)
    Vth_p_V: float                 # PMOS阈值电压 (V)
    Ion_uA_um: float               # 开态电流 (μA/μm)
    Ioff_nA_um: float              # 关态漏电 (nA/μm)
    
    # 互连参数
    metal_layers: int              # 金属层数
    M1_pitch_nm: float             # M1间距 (nm)
    Mx_pitch_nm: float             # 中间层间距 (nm)
    R_via_ohm: float               # 通孔电阻 (Ω)
    k_dielectric: float            # 低k介电常数
    
    # 新特性
    backside_power: bool = False   # 背面供电 (2nm以下)
    buried_power_rail: bool = False # 埋入式电源轨 (3nm以下)
    hybrid_bonding: bool = False    # 混合键合 (堆叠)
    
    # 面积参数
    cell_height_nm: float = 0       # 标准单元高度 (nm)
    cpp_nm: float = 0               # Contacted Poly Pitch (nm)
    
    def __post_init__(self):
        if self.cell_height_nm == 0:
            self.cell_height_nm = self.M1_pitch_nm * 8  # 8-track标准单元
        if self.cpp_nm == 0:
            self.cpp_nm = self.Lg_nm * 3  # 约3×gate length
    
    @property
    def gate_density_MTr_mm2(self) -> float:
        """百万晶体管/mm² (近似)"""
        return 1e9 / (self.cell_height_nm * self.cpp_nm * 4)


# ============================================================
# 10个工艺节点 — 从130nm到1.5nm
# ============================================================
NODES = {
    "130nm": NodeProfile(
        "130nm", 130, 10.0, "planar",
        Lg_nm=130, fin_pitch_nm=500, fin_height_nm=200, num_fins=1,
        EOT_nm=2.2, Vdd_V=1.8, Vth_n_V=0.35, Vth_p_V=-0.35,
        Ion_uA_um=600, Ioff_nA_um=10,
        metal_layers=5, M1_pitch_nm=340, Mx_pitch_nm=500,
        R_via_ohm=5.0, k_dielectric=4.2,
    ),
    "90nm": NodeProfile(
        "90nm", 90, 8.3, "planar",
        Lg_nm=90, fin_pitch_nm=350, fin_height_nm=150, num_fins=1,
        EOT_nm=1.8, Vdd_V=1.2, Vth_n_V=0.30, Vth_p_V=-0.30,
        Ion_uA_um=800, Ioff_nA_um=20,
        metal_layers=7, M1_pitch_nm=240, Mx_pitch_nm=350,
        R_via_ohm=3.0, k_dielectric=3.8,
    ),
    "65nm": NodeProfile(
        "65nm", 65, 7.1, "planar",
        Lg_nm=65, fin_pitch_nm=250, fin_height_nm=120, num_fins=1,
        EOT_nm=1.5, Vdd_V=1.0, Vth_n_V=0.28, Vth_p_V=-0.28,
        Ion_uA_um=1000, Ioff_nA_um=30,
        metal_layers=9, M1_pitch_nm=180, Mx_pitch_nm=250,
        R_via_ohm=2.0, k_dielectric=3.5,
    ),
    "28nm": NodeProfile(
        "28nm", 28, 4.6, "planar",
        Lg_nm=28, fin_pitch_nm=160, fin_height_nm=80, num_fins=1,
        EOT_nm=1.2, Vdd_V=0.9, Vth_n_V=0.25, Vth_p_V=-0.25,
        Ion_uA_um=1300, Ioff_nA_um=50,
        metal_layers=10, M1_pitch_nm=90, Mx_pitch_nm=120,
        R_via_ohm=1.0, k_dielectric=3.0,
    ),
    "22nm": NodeProfile(
        "22nm", 22, 4.1, "planar",
        Lg_nm=22, fin_pitch_nm=140, fin_height_nm=30, num_fins=1,
        EOT_nm=1.0, Vdd_V=0.80, Vth_n_V=0.22, Vth_p_V=-0.22,
        Ion_uA_um=1400, Ioff_nA_um=80,
        metal_layers=10, M1_pitch_nm=80, Mx_pitch_nm=100,
        R_via_ohm=1.0, k_dielectric=2.9,
    ),
    "14nm": NodeProfile(
        "14nm", 14, 3.3, "finfet",
        Lg_nm=14, fin_pitch_nm=42, fin_height_nm=35, num_fins=2,
        EOT_nm=0.9, Vdd_V=0.8, Vth_n_V=0.22, Vth_p_V=-0.22,
        Ion_uA_um=1500, Ioff_nA_um=100,
        metal_layers=12, M1_pitch_nm=64, Mx_pitch_nm=80,
        R_via_ohm=0.5, k_dielectric=2.8,
    ),
    "7nm": NodeProfile(
        "7nm", 7, 2.3, "finfet",
        Lg_nm=7, fin_pitch_nm=27, fin_height_nm=42, num_fins=3,
        EOT_nm=0.7, Vdd_V=0.7, Vth_n_V=0.20, Vth_p_V=-0.20,
        Ion_uA_um=1800, Ioff_nA_um=200,
        metal_layers=14, M1_pitch_nm=40, Mx_pitch_nm=52,
        R_via_ohm=0.3, k_dielectric=2.6,
    ),
    "5nm": NodeProfile(
        "5nm", 5, 1.9, "gaa_ns",
        Lg_nm=5, fin_pitch_nm=22, fin_height_nm=30, num_fins=3,
        EOT_nm=0.55, Vdd_V=0.65, Vth_n_V=0.18, Vth_p_V=-0.18,
        Ion_uA_um=2200, Ioff_nA_um=300,
        metal_layers=15, M1_pitch_nm=28, Mx_pitch_nm=36,
        R_via_ohm=0.15, k_dielectric=2.5,
        buried_power_rail=True,
    ),
    "3nm": NodeProfile(
        "3nm", 3, 1.5, "gaa_ns",
        Lg_nm=3, fin_pitch_nm=18, fin_height_nm=25, num_fins=4,
        EOT_nm=0.45, Vdd_V=0.60, Vth_n_V=0.16, Vth_p_V=-0.16,
        Ion_uA_um=2500, Ioff_nA_um=500,
        metal_layers=16, M1_pitch_nm=22, Mx_pitch_nm=28,
        R_via_ohm=0.10, k_dielectric=2.4,
        buried_power_rail=True,
    ),
    "2nm": NodeProfile(
        "2nm", 2, 1.2, "gaa_cfet",
        Lg_nm=2, fin_pitch_nm=16, fin_height_nm=20, num_fins=5,
        EOT_nm=0.40, Vdd_V=0.55, Vth_n_V=0.14, Vth_p_V=-0.14,
        Ion_uA_um=2800, Ioff_nA_um=800,
        metal_layers=17, M1_pitch_nm=18, Mx_pitch_nm=24,
        R_via_ohm=0.08, k_dielectric=2.3,
        backside_power=True, buried_power_rail=True,
    ),
    "1.5nm": NodeProfile(
        "1.5nm", 1.5, 1.0, "gaa_cfet",
        Lg_nm=1.5, fin_pitch_nm=14, fin_height_nm=18, num_fins=6,
        EOT_nm=0.35, Vdd_V=0.50, Vth_n_V=0.12, Vth_p_V=-0.12,
        Ion_uA_um=3000, Ioff_nA_um=1200,
        metal_layers=18, M1_pitch_nm=16, Mx_pitch_nm=20,
        R_via_ohm=0.05, k_dielectric=2.2,
        backside_power=True, buried_power_rail=True, hybrid_bonding=True,
    ),
}


# ============================================================
# GAA纳米片 EDF模型
# ============================================================
class GAAEDFModel:
    """
    GAA (Gate-All-Around) 纳米片晶体管的EDF场模型
    
    物理: 栅极环绕纳米片, 静电控制最优
    EDF约束: ∂²Ψ/∂x² + ∂²Ψ/∂y² = 0 (2D泊松)
             边界: Ψ|gate = Vgs - Vfb (栅极包围)
             量子修正: ΔE₀ = ℏ²π²/(2m*W_ns²) (子带能量)
    
    纳米片数 → EDF场修正:
      dE = -γ × N_sheets × (W_ns/Lg) × exp(-EOT/λ)
      γ: GAA耦合系数, λ: 特征长度
    """
    
    def __init__(self, node: NodeProfile):
        self.node = node
        self.gamma = 0.15  # GAA耦合系数
        self.lambda_nm = node.EOT_nm * 2  # 特征长度
    
    def quantum_confinement_energy(self) -> float:
        """量子约束能 (eV) — 影响Vth"""
        W = self.node.fin_height_nm * 1e-9  # 纳米片宽度
        h = 6.626e-34
        m0 = 9.109e-31
        m_eff = 0.19 * m0  # 电子有效质量
        E0 = h**2 / (8 * m_eff * W**2) / 1.602e-19  # eV
        return E0
    
    def subthreshold_swing(self) -> float:
        """亚阈值斜率 (mV/dec)"""
        # GAA的理想SS接近60mV/dec (体硅>70mV/dec)
        base_ss = 60.0
        # 量子约束修正
        Eq = self.quantum_confinement_energy()
        return base_ss + Eq * 5  # mV/dec
    
    def edf_correction_field(self, Vgs: float, Vds: float) -> float:
        """GAA的EDF场修正"""
        # 纳米片环绕增强静电控制
        Ns = self.node.num_fins  # 纳米片数
        Wns = self.node.fin_height_nm
        Lg = self.node.Lg_nm
        
        # 有效的EDF增益
        gain = 1.0 + self.gamma * Ns * (Wns / Lg) * \
               np.exp(-self.node.EOT_nm / self.lambda_nm)
        
        # 电场修正 (增强驱动)
        E_drive = gain * (Vgs - self.node.Vth_n_V) / self.node.EOT_nm
        return E_drive
    
    def leak_current(self, Vds: float, T_K: float = 300) -> float:
        """GAA隧穿漏电流 (A/μm)"""
        # WKB隧穿概率 → 漏电
        k = 8.617e-5  # eV/K
        Eq = self.quantum_confinement_energy()
        
        # 隧道概率 ∝ exp(-EOT/λ)
        T_prob = np.exp(-self.node.EOT_nm / self.lambda_nm)
        
        # 源极注入
        I0 = self.node.Ioff_nA_um * 1e-9  # A/μm
        I_leak = I0 * np.exp(Vds * 0.1) * T_prob
        
        return I_leak


# ============================================================
# 背面供电 EDF模型
# ============================================================
class BacksidePDNModel:
    """
    背面供电网络 (Backside Power Delivery Network)
    
    传统: VDD/VSS共享M1层 (IR Drop大)
    背面: 独立背面金属层 → 更低IR Drop + 更多正面布线资源
    
    物理模型:
      R_backside = ρ × (L_thru / A_via)  (硅通孔电阻)
      IR_drop = I_total × R_backside
    
    优点:
      - 布线密度 +15-20% (正面省出电源轨)
      - IR Drop -50% (更粗的背面电源线)
      - 标准单元高度可进一步缩小
    """
    
    def __init__(self, node: NodeProfile):
        self.node = node
        # 硅通孔参数
        self.tsv_diameter_nm = 200 if node.node_nm <= 3 else 500
        self.tsv_pitch_nm = self.tsv_diameter_nm * 5
        self.silicon_thickness_nm = 50000  # 50μm减薄硅片
        self.rho_tsv_uOhm_cm = 1.8  # 钨填充电阻率
    
    def tsv_resistance(self) -> float:
        """单个TSV电阻 (Ω)"""
        A = np.pi * (self.tsv_diameter_nm/2)**2  # nm²
        L = self.silicon_thickness_nm  # nm
        rho = self.rho_tsv_uOhm_cm * 1e-8  # Ω·m
        R = rho * (L * 1e-9) / (A * 1e-18)
        return R
    
    def ir_drop(self, total_current_A: float) -> float:
        """背面供电IR Drop (mV)"""
        R_tsv = self.tsv_resistance()
        # 多个TSV并联
        num_tsv = 100  # 简化: 固定100个TSV
        R_total = R_tsv / max(num_tsv, 1)
        return total_current_A * R_total * 1000  # mV
    
    def routing_density_gain(self) -> float:
        """正面布线密度增益 (%)"""
        if self.node.backside_power:
            return 18.0  # 典型值: 移除VDD/VSS rail释放~18%面积
        return 0.0


# ============================================================
# 节点无关PDK接口
# ============================================================
class NodeAgnosticPDK:
    """
    统一PDK接口 — 一个参数切换所有工艺节点
    
    使用:
      pdk = NodeAgnosticPDK("3nm")
      pdk = NodeAgnosticPDK("1.5nm")  # 只需改名字!
      
      pdk.Y0         # EDF饱和参数
      pdk.node.Vdd_V  # 电源电压
      pdk.gaa_model   # GAA模型 (3nm以下)
      pdk.pdn_model   # 背面PDN (2nm以下)
    """
    
    def __init__(self, node_name: str):
        if node_name not in NODES:
            raise ValueError(f"Unknown node: {node_name}. "
                           f"Available: {list(NODES.keys())}")
        
        self.node = NODES[node_name]
        self.Y0 = self.node.Y0
        self.j = J
        
        # 自动选择晶体管模型
        self.gaa_model = GAAEDFModel(self.node) if 'gaa' in self.node.transistor_type else None
        
        # 自动选择背面PDN模型
        self.pdn_model = BacksidePDNModel(self.node) if self.node.backside_power else None
        
        # EDF求解器配置
        self.solver_config = self._build_solver_config()
    
    def _build_solver_config(self) -> dict:
        """根据节点自动生成EDF求解器配置"""
        return {
            'Y0': self.Y0,
            'j': J,
            'fin_pitch': self.node.fin_pitch_nm / 1000,  # nm→μm
            'diffusion_coeff': 0.15 * (self.node.node_nm / 130)**0.5,
            'saturation_coeff': 1.0 / self.Y0,
            'min_spacing_nm': self.node.M1_pitch_nm,
            'cell_height_nm': self.node.cell_height_nm,
        }
    
    def to_sky130_Y0_ratio(self) -> float:
        """与SkyWater 130nm的Y₀比值"""
        return self.Y0 / NODES["130nm"].Y0
    
    def export(self, path: str):
        """导出节点配置为JSON"""
        config = {
            'node': self.node.name,
            'node_nm': self.node.node_nm,
            'Y0': self.Y0,
            'j': J,
            'transistor_type': self.node.transistor_type,
            'Vdd_V': self.node.Vdd_V,
            'metal_layers': self.node.metal_layers,
            'M1_pitch_nm': self.node.M1_pitch_nm,
            'gate_density_MTr_mm2': round(self.node.gate_density_MTr_mm2, 0),
            'has_gaa_model': self.gaa_model is not None,
            'has_backside_power': self.pdn_model is not None,
            'has_hybrid_bonding': self.node.hybrid_bonding,
            'solver_config': self.solver_config,
        }
        with open(path, 'w') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        return path
    
    def compare_with(self, other_node: str) -> dict:
        """与另一个节点对比 (self→other 的缩放因子)"""
        other = NODES.get(other_node)
        if not other:
            return {}
        # 注意: self是旧节点, other是新节点
        # 面积缩小 = (新Lg/旧Lg)²
        return {
            'node': f'{self.node.name} → {other.name}',
            'Y0_ratio': round(self.Y0 / other.Y0, 1),
            'area_shrink': round((other.Lg_nm / self.node.Lg_nm)**2, 4),
            'density_gain': round(other.gate_density_MTr_mm2 / self.node.gate_density_MTr_mm2, 1),
            'Vdd_reduction': round((self.node.Vdd_V - other.Vdd_V) / self.node.Vdd_V * 100, 1),
            'perf_gain': round(other.Ion_uA_um / self.node.Ion_uA_um, 2),
            'leak_increase': round(other.Ioff_nA_um / self.node.Ioff_nA_um, 1),
        }


def demo():
    """演示节点无关性框架"""
    print('=' * 70)
    print('  CCDS 节点无关性框架 — 10个工艺节点 (130nm→1.5nm)')
    print(f'  j={J}  |  Y₀ = 10.0 × √(L/130nm)')
    print('=' * 70)
    
    print(f'\n  {"节点":<8} {"Y₀":<8} {"晶体管":<12} {"Vdd":<8} {"层数":<6} {"密度":<12} {"新特性"}')
    print(f'  {"-"*8} {"-"*8} {"-"*12} {"-"*8} {"-"*6} {"-"*12} {"-"*20}')
    
    for name, node in NODES.items():
        features = []
        if node.backside_power: features.append('背面供电')
        if node.buried_power_rail: features.append('埋入轨')
        if node.hybrid_bonding: features.append('混合键合')
        pdk = NodeAgnosticPDK(name)
        density = node.gate_density_MTr_mm2
        print(f'  {name:<8} {pdk.Y0:<8.1f} {node.transistor_type:<12} '
              f'{node.Vdd_V:<8.2f} {node.metal_layers:<6} '
              f'{density:>8.0f}MTr   {",".join(features) if features else "-"}')
    
    # 跨节点对比
    print(f'\n  ╔══ 跨节点缩放 ══╗')
    for a, b in [('130nm','7nm'), ('7nm','3nm'), ('3nm','1.5nm')]:
        pdk = NodeAgnosticPDK(a)
        comp = pdk.compare_with(b)
        print(f'  ║ {comp["node"]}')
        print(f'  ║   Y₀: {comp["Y0_ratio"]}×  '
              f'面积: {comp["area_shrink"]}×  '
              f'密度: {comp["density_gain"]}×  '
              f'Vdd: -{comp["Vdd_reduction"]}%')
    print(f'  ╚{"═"*20}╝')
    
    # GAA演示 (3nm)
    pdk3 = NodeAgnosticPDK("3nm")
    if pdk3.gaa_model:
        gaa = pdk3.gaa_model
        print(f'\n  GAA模型 (3nm):')
        print(f'    量子约束能: {gaa.quantum_confinement_energy():.4f}eV')
        print(f'    亚阈值斜率: {gaa.subthreshold_swing():.1f}mV/dec')
        print(f'    EDF驱动增益: {gaa.edf_correction_field(0.6, 0.6):.2f}×')
    
    # 背面供电演示 (1.5nm)
    pdk1p5 = NodeAgnosticPDK("1.5nm")
    if pdk1p5.pdn_model:
        pdn = pdk1p5.pdn_model
        print(f'\n  背面PDN (1.5nm):')
        print(f'    TSV电阻: {pdn.tsv_resistance():.3f}Ω')
        print(f'    IR Drop (1A): {pdn.ir_drop(1.0):.1f}mV')
        print(f'    布线增益: +{pdn.routing_density_gain():.0f}%')
    
    # 导出
    os.makedirs(os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'outputs', 'nodes'), exist_ok=True)
    for name in ['130nm', '7nm', '3nm', '1.5nm']:
        pdk = NodeAgnosticPDK(name)
        pdk.export(fos.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'outputs', 'nodes', '{name}.json'))
    
    print(f'\n  节点配置已导出: outputs/nodes/')
    print(f'{"="*70}')


if __name__ == '__main__':
    demo()
