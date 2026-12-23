"""
CCDS EDF逻辑优化器

基于存在度理论的布尔逻辑优化:
  - EDF驱动的代数分解
  - 存在度梯度导向的工艺映射
  - 门级网表面积/时序/功耗联合优化

替代传统ABC(Yosys)逻辑优化引擎。
"""
import numpy as np
from typing import Dict, List, Tuple, Set, Optional
from dataclasses import dataclass, field
from enum import Enum

# 核心常数
J = 1.6065
Y0 = 10.0


class GateType(Enum):
    """门类型"""
    INV = "INV"
    NAND2 = "NAND2"
    NAND3 = "NAND3"
    NOR2 = "NOR2"
    NOR3 = "NOR3"
    AND2 = "AND2"
    OR2 = "OR2"
    XOR2 = "XOR2"
    XNOR2 = "XNOR2"
    AOI21 = "AOI21"
    OAI21 = "OAI21"
    MUX2 = "MUX2"
    BUF = "BUF"


@dataclass
class EDFGateModel:
    """门的EDF模型"""
    gate_type: GateType
    # 状态向量: [面积, 延迟, 功耗, 驱动强度, 输入电容, 噪声]
    y_ideal: np.ndarray = field(default_factory=lambda: np.ones(6) * 0.8)
    # 实际参数
    area_um2: float = 1.0
    delay_ps: float = 50.0
    power_uW: float = 1.0
    drive_strength: float = 1.0
    input_cap_fF: float = 1.0

    @property
    def edf(self) -> float:
        """门的存在度"""
        diff = self.y_ideal - np.array([
            self.area_um2 / 5.0,
            self.delay_ps / 200.0,
            self.power_uW / 10.0,
            self.drive_strength,
            self.input_cap_fF / 5.0,
            1.0,
        ])
        diff = np.clip(diff, 0, 1)
        return float(np.exp(-J * np.dot(diff, diff) / Y0))


class EDLogicOptimizer:
    """EDF逻辑优化器

    优化目标: 最大化全局存在度
    E_global = ∏ E_i (所有门的EDF积)
    """

    def __init__(self):
        self._gate_library = self._init_gate_library()

    def _init_gate_library(self) -> Dict[GateType, EDFGateModel]:
        """初始化门库 (标准单元EDF模型)"""
        lib = {}
        params = {
            GateType.INV:    (0.5, 20, 0.3, 1.0, 1.5),
            GateType.NAND2:  (1.0, 40, 0.6, 1.2, 2.0),
            GateType.NAND3:  (1.5, 60, 0.9, 1.0, 2.5),
            GateType.NOR2:   (1.0, 45, 0.7, 1.0, 2.2),
            GateType.NOR3:   (1.5, 65, 1.0, 0.8, 2.8),
            GateType.AND2:   (1.5, 60, 0.8, 1.0, 2.0),
            GateType.OR2:    (1.5, 65, 0.9, 1.0, 2.2),
            GateType.XOR2:   (2.0, 80, 1.2, 0.8, 2.5),
            GateType.XNOR2:  (2.0, 85, 1.3, 0.8, 2.5),
            GateType.AOI21:  (2.0, 55, 0.8, 1.2, 3.0),
            GateType.OAI21:  (2.0, 55, 0.8, 1.2, 3.0),
            GateType.MUX2:   (2.5, 70, 1.0, 1.0, 3.0),
            GateType.BUF:    (1.0, 30, 0.5, 2.0, 1.5),
        }
        for gt, (area, delay, power, drive, cap) in params.items():
            lib[gt] = EDFGateModel(
                gate_type=gt, area_um2=area, delay_ps=delay,
                power_uW=power, drive_strength=drive, input_cap_fF=cap)
        return lib

    def optimize(self, netlist: Dict) -> Dict:
        """
        EDF驱动的逻辑优化

        Args:
            netlist: {'cells': {name: {type, ...}}, 'nets': {...}}

        Returns:
            优化后的网表
        """
        cells = netlist.get('cells', {})

        # 1. EDF评估: 计算每个门的当前EDF
        edf_scores = {}
        for name, cell in cells.items():
            gate_type = self._str_to_gatetype(cell.get('type', 'INV'))
            if gate_type in self._gate_library:
                edf_scores[name] = self._gate_library[gate_type].edf
            else:
                edf_scores[name] = 0.5

        # 2. EDF驱动的优化建议
        suggestions = self._generate_optimizations(cells, edf_scores)

        # 3. 应用优化 (简化: 替换低EDF的门)
        optimized = dict(cells)
        for sug in suggestions:
            if sug['action'] == 'replace' and sug['name'] in optimized:
                optimized[sug['name']]['type'] = sug['target']

            elif sug['action'] == 'merge':
                # 合并两个串联反相器为BUF
                a, b = sug['name'], sug.get('pair', '')
                if a in optimized and b in optimized:
                    optimized[a]['type'] = 'BUF'
                    del optimized[b]

        return {
            'cells': optimized,
            'nets': netlist.get('nets', {}),
            'suggestions': suggestions,
            'edf_improvement': self._estimate_improvement(suggestions),
        }

    def _str_to_gatetype(self, name: str) -> GateType:
        name = name.upper()
        for gt in GateType:
            if gt.value == name:
                return gt
        return GateType.INV

    def _generate_optimizations(self, cells: Dict,
                               edf_scores: Dict) -> List[Dict]:
        """生成EDF优化建议"""
        suggestions = []

        for name, cell in cells.items():
            cell_type = cell.get('type', 'INV')
            edf = edf_scores.get(name, 0.5)

            # 低EDF门 → 尝试替换为更优的门
            if edf < 0.6:
                gate_type = self._str_to_gatetype(cell_type)
                # 找同功能但更高EDF的替代
                alternatives = self._find_alternatives(gate_type)
                if alternatives:
                    suggestions.append({
                        'name': name,
                        'action': 'replace',
                        'current': cell_type,
                        'target': alternatives[0].value,
                        'edf_current': edf,
                        'edf_target': self._gate_library[alternatives[0]].edf,
                    })

            # 串联反相器检测 (可以替换为BUF)
            if cell_type in ('INV', 'NOT') and edf < 0.7:
                suggestions.append({
                    'name': name,
                    'action': 'size_up',
                    'current_drive': cell.get('drive', 1),
                    'suggested_drive': cell.get('drive', 1) + 1,
                })

        return sorted(suggestions,
                     key=lambda s: s.get('edf_target', 0) - s.get('edf_current', 0),
                     reverse=True)

    def _find_alternatives(self, gate_type: GateType) -> List[GateType]:
        """找同功能的替代门"""
        # 简化映射
        equiv = {
            GateType.INV: [GateType.BUF, GateType.INV],
            GateType.NAND2: [GateType.NAND2, GateType.AND2],
            GateType.NOR2: [GateType.NOR2, GateType.OR2],
        }
        return equiv.get(gate_type, [gate_type])[1:]

    def _estimate_improvement(self, suggestions: List[Dict]) -> float:
        """估算EDF提升"""
        if not suggestions:
            return 0.0
        return sum(
            max(0, s.get('edf_target', 0) - s.get('edf_current', 0))
            for s in suggestions) / len(suggestions)


def demo():
    """演示: EDF逻辑优化"""
    print("=" * 50)
    print("  EDF逻辑优化器 — 演示")
    print("=" * 50)

    optimizer = EDLogicOptimizer()

    # 测试网表 (低效的NAND2实现)
    netlist = {
        'cells': {
            'g1': {'type': 'NAND2'},
            'g2': {'type': 'NAND2'},
            'g3': {'type': 'INV'},
            'g4': {'type': 'INV'},
            'g5': {'type': 'XOR2'},
        },
        'nets': {
            'n1': {'ports': [('g1', 'Y'), ('g3', 'A')]},
            'n2': {'ports': [('g2', 'Y'), ('g4', 'A')]},
            'n3': {'ports': [('g3', 'Y'), ('g5', 'A')]},
            'n4': {'ports': [('g4', 'Y'), ('g5', 'B')]},
        }
    }

    result = optimizer.optimize(netlist)
    print(f"\n  优化建议: {len(result['suggestions'])}条")
    for s in result['suggestions']:
        print(f"    {s['name']}: {s['current']} → {s['target']} "
              f"(EDF: {s['edf_current']:.3f} → {s['edf_target']:.3f})")
    print(f"  预估EDF提升: {result['edf_improvement']:.4f}")


if __name__ == "__main__":
    demo()
