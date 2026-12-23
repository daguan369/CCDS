"""
CCDS EDF网表数据结构 — 存在度原生网表表示
替代传统EDIF/Verilog网表格式

所有电路元素统一表示为存在度状态向量:
  Y = [功能类型, 驱动强度, 位置, 连接度, ...]
  EDF = exp(-j * ||Y - Y_ideal||² / Y₀)

层次: System > Block > Module > Cell > Transistor
"""
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from enum import Enum

# 核心常数
J = 1.6065
Y0 = 10.0


class CellType(Enum):
    """标准单元类型"""
    # 组合逻辑
    INV = "INV"
    NAND2 = "NAND2"
    NAND3 = "NAND3"
    NAND4 = "NAND4"
    NOR2 = "NOR2"
    NOR3 = "NOR3"
    AND2 = "AND2"
    OR2 = "OR2"
    XOR2 = "XOR2"
    XNOR2 = "XNOR2"
    MUX2 = "MUX2"
    AOI21 = "AOI21"
    OAI21 = "OAI21"
    BUF = "BUF"
    # 时序逻辑
    DFF = "DFF"
    DFFR = "DFFR"
    DFFS = "DFFS"
    SDFF = "SDFF"
    LAT = "LAT"
    # 时钟
    CLKBUF = "CLKBUF"
    ICG = "ICG"
    # 特殊
    FILL = "FILL"
    TIEHI = "TIEHI"
    TIELO = "TIELO"
    # 自定义
    CUSTOM = "CUSTOM"


class PortDirection(Enum):
    INPUT = "input"
    OUTPUT = "output"
    INOUT = "inout"


@dataclass
class EDFPort:
    """EDF端口"""
    name: str
    direction: PortDirection
    width: int = 1
    # EDF状态
    edf_drive_strength: float = 1.0
    edf_capacitance: float = 0.0


@dataclass
class EDFNet:
    """EDF连线 (net)"""
    name: str
    ports: List[Tuple[str, str]] = field(default_factory=list)
    # EDF属性
    edf_length_estimate: float = 0.0
    edf_rc_delay: float = 0.0
    edf_criticality: float = 0.0  # 0~1, 时序关键度
    is_clock: bool = False


@dataclass
class EDFCell:
    """EDF标准单元实例"""
    name: str
    cell_type: CellType
    # EDF状态向量 Y = [时序, 功耗, 面积, 驱动, 负载, ...]
    y_current: np.ndarray = field(default_factory=lambda: np.zeros(6))
    y_ideal: np.ndarray = field(default_factory=lambda: np.ones(6) * 0.8)
    # 物理属性
    position: Tuple[float, float] = (0.0, 0.0)  # (x, y) 微米
    size: Tuple[float, float] = (1.0, 1.0)       # (w, h) 微米
    orientation: str = "N"  # N/S/E/W/FN/FS/FE/FW
    # 连接
    ports: Dict[str, EDFPort] = field(default_factory=dict)
    # 工艺
    num_fins: int = 2        # FinFET鳍片数
    vt_type: str = "RVT"     # RVT/LVT/HVT/SLVT
    # 层级
    parent_module: Optional[str] = None

    @property
    def edf(self) -> float:
        """计算该单元的存在度"""
        diff = self.y_current - self.y_ideal
        return float(np.exp(-J * np.dot(diff, diff) / Y0))

    @property
    def edf_gradient(self) -> np.ndarray:
        """存在度梯度"""
        diff = self.y_current - self.y_ideal
        return -2 * J * self.edf * diff / Y0


@dataclass
class EDFModule:
    """EDF模块 (层次化设计单元)"""
    name: str
    # 子组件
    cells: Dict[str, EDFCell] = field(default_factory=dict)
    nets: Dict[str, EDFNet] = field(default_factory=dict)
    submodules: Dict[str, 'EDFModule'] = field(default_factory=dict)
    # 端口
    ports: Dict[str, EDFPort] = field(default_factory=dict)
    # EDF聚合状态
    y_aggregate: np.ndarray = field(default_factory=lambda: np.zeros(6))
    # 约束
    clock_period: float = 0.0
    area_budget: float = 0.0
    power_budget: float = 0.0
    # 统计
    cell_count: int = 0
    net_count: int = 0

    def compute_aggregate_edf(self) -> float:
        """计算模块的聚合EDF"""
        if not self.cells:
            return 1.0
        edfs = [c.edf for c in self.cells.values()]
        return float(np.exp(np.mean(np.log(np.maximum(edfs, 1e-10)))))

    def get_connectivity_matrix(self) -> np.ndarray:
        """获取连接矩阵 (用于EDF结晶引擎)"""
        n = len(self.cells)
        if n == 0:
            return np.zeros((0, 0))

        cell_names = list(self.cells.keys())
        name_to_idx = {name: i for i, name in enumerate(cell_names)}
        C = np.zeros((n, n))

        for net in self.nets.values():
            connected = []
            for cell_name, port_name in net.ports:
                if cell_name in name_to_idx:
                    connected.append(name_to_idx[cell_name])
            for i in connected:
                for j in connected:
                    if i != j:
                        w = net.edf_criticality
                        C[i, j] += w
                        C[j, i] += w

        return C


@dataclass
class EDFDesign:
    """EDF顶层设计"""
    name: str
    top_module: EDFModule
    # 工艺
    process_node: str = "ASAP7"  # ASAP7 / Sky130
    process_nm: int = 7          # 工艺节点 (nm)
    # 全局约束
    target_frequency_mhz: float = 500.0
    supply_voltage: float = 0.7
    temperature: float = 25.0
    # 统计
    total_cells: int = 0
    total_nets: int = 0
    total_area_um2: float = 0.0

    @property
    def edf_signature(self) -> str:
        """设计的EDF签名 (用于版本对比)"""
        import hashlib
        state = f"{self.name}_{self.top_module.compute_aggregate_edf()}"
        return hashlib.md5(state.encode()).hexdigest()[:12]
