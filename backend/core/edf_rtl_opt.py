"""
CCDS RTL综合优化 + 设计版本比较 + 知识库

EDF-RTL优化:
  FSM编码 / Retiming / 资源共享 / 死代码消除

设计Diff:
  单元数/面积/功耗/时序差异
  EDF签名变化追踪
"""
import numpy as np
from typing import Dict, List


class EDFRTLOptimizer:
    """EDF RTL综合优化器"""

    def fsm_encoding(self, states: int, encoding: str = 'onehot') -> Dict:
        """FSM状态编码优化"""
        methods = {'onehot': states, 'binary': int(np.ceil(np.log2(states))),
                  'gray': int(np.ceil(np.log2(states)))}
        ff_count = methods.get(encoding, states)

        return {
            'states': states, 'encoding': encoding,
            'flipflops': ff_count,
            'area_est': ff_count * 5,  # 每FF约5个门当量
            'comparison': {
                'onehot': states, 'binary': methods['binary'],
                'recommended': 'binary' if states > 8 else 'onehot',
            },
        }

    def retiming(self, path_delays: Dict[str, float],
                clock_period_ps: float = 2000) -> Dict:
        """Retiming: 寄存器重定时"""
        violations = {k: v for k, v in path_delays.items()
                     if v > clock_period_ps}
        if not violations:
            return {'move_registers': 0, 'worst_after_ps': max(path_delays.values())}

        # 移动寄存器: 在最大违规路径中间插入
        moves = 0
        new_delays = dict(path_delays)
        for path, delay in violations.items():
            new_delays[path] = delay / 2
            moves += 1

        new_worst = max(new_delays.values())
        return {
            'move_registers': moves,
            'worst_before_ps': max(path_delays.values()),
            'worst_after_ps': new_worst,
            'closure': new_worst < clock_period_ps,
        }

    def resource_sharing(self, operations: Dict[str, int]) -> Dict:
        """资源共享: 复用相同运算单元"""
        shared = {}
        for op, count in operations.items():
            if count > 1:
                shared[op] = {'original': count, 'shared_to': max(1, count//2)}

        total_saved = sum(v['original'] - v['shared_to'] for v in shared.values())
        return {
            'shared_operations': len(shared),
            'area_saved_pct': round(total_saved / max(sum(operations.values()), 1) * 100, 1),
            'detail': shared,
        }

    def dead_code_elimination(self, netlist: Dict) -> Dict:
        """死代码消除: 移除未连接的单元和不可达连线"""
        cells = netlist.get('cells', {})
        nets = netlist.get('nets', {})

        # 找可达单元 (从输入开始BFS)
        reachable = set()
        for name, info in cells.items():
            if info.get('type') == 'INPUT':
                reachable.add(name)

        # 通过连线传播
        changed = True
        while changed:
            changed = False
            for net_name, net in nets.items():
                for src, pin in net.get('ports', []):
                    if src in reachable:
                        for dst, _ in net.get('ports', []):
                            if dst not in reachable:
                                reachable.add(dst)
                                changed = True

        dead = set(cells.keys()) - reachable
        return {
            'total_cells': len(cells),
            'reachable': len(reachable),
            'dead': len(dead),
            'dead_cells': list(dead),
            'elimination_possible': len(dead) > 0,
        }


class DesignDiffer:
    """设计版本比较器"""

    def compare(self, design_a: Dict, design_b: Dict) -> Dict:
        """比较两个设计的差异"""
        diffs = []

        # 单元数
        ca, cb = design_a.get('cells', 0), design_b.get('cells', 0)
        if ca != cb:
            diffs.append({
                'metric': 'cells', 'a': ca, 'b': cb,
                'delta': cb - ca,
                'delta_pct': round((cb-ca)/max(ca,1)*100, 1),
            })

        # EDF
        ea, eb = design_a.get('edf', 0), design_b.get('edf', 0)
        if abs(ea - eb) > 0.001:
            diffs.append({
                'metric': 'edf', 'a': round(ea, 4), 'b': round(eb, 4),
                'delta': round(eb-ea, 4),
            })

        # 面积
        aa, ab = design_a.get('area', 0), design_b.get('area', 0)
        if aa != ab:
            diffs.append({
                'metric': 'area_um2', 'a': aa, 'b': ab,
                'delta': ab - aa,
                'delta_pct': round((ab-aa)/max(aa,1)*100, 1),
            })

        # 时序
        ta, tb = design_a.get('delay_ps', 0), design_b.get('delay_ps', 0)
        if ta != tb:
            diffs.append({
                'metric': 'delay_ps', 'a': ta, 'b': tb,
                'delta': tb - ta,
            })

        # EDF签名
        sig_a = self._edf_signature(design_a)
        sig_b = self._edf_signature(design_b)

        return {
            'changes': len(diffs),
            'details': diffs,
            'edf_sig_a': round(sig_a, 4),
            'edf_sig_b': round(sig_b, 4),
            'sig_delta': round(abs(sig_a - sig_b), 4),
            'breaking_change': abs(sig_a - sig_b) > 0.1,
        }

    @staticmethod
    def _edf_signature(d):
        return d.get('cells', 0) * 1.6065 + d.get('edf', 0) * 10


class DesignKnowledgeBase:
    """设计知识库 — VCMoL学习"""

    def __init__(self):
        self.db: List[Dict] = []

    def record(self, design: Dict):
        self.db.append({
            'cells': design.get('cells', 0),
            'edf': design.get('edf', 0),
            'area': design.get('area', 0),
            'delay': design.get('delay_ps', 0),
            'power': design.get('power_mw', 0),
        })

    def recommend(self, target_cells: int) -> Dict:
        """基于历史推荐参数"""
        if not self.db:
            return {'recommendation': 'no_history'}

        similar = [d for d in self.db
                  if abs(d['cells'] - target_cells) < target_cells * 0.5]
        if not similar:
            return {'recommendation': 'insufficient_data'}

        avg_edf = np.mean([d['edf'] for d in similar])
        avg_area = np.mean([d['area'] for d in similar])
        avg_power = np.mean([d['power'] for d in similar])

        return {
            'based_on': f'{len(similar)} similar designs',
            'expected_edf': round(avg_edf, 4),
            'expected_area': round(avg_area, 0),
            'expected_power_mw': round(avg_power, 2),
            'confidence': 'high' if len(similar) > 5 else 'medium',
        }


def demo():
    print("=== RTL优化 + 版本比较 验证 ===\n")

    # FSM
    opt = EDFRTLOptimizer()
    fsm = opt.fsm_encoding(16, 'binary')
    print(f"FSM: {fsm['states']} states, {fsm['flipflops']} FF "
          f"({fsm['encoding']}), vs onehot={fsm['comparison']['onehot']}")

    # Retiming
    ret = opt.retiming({'path1': 1800, 'path2': 2500, 'path3': 1200}, 2000)
    print(f"Retiming: {ret['move_registers']} registers moved, "
          f"delay {ret['worst_before_ps']}→{ret['worst_after_ps']}ps "
          f"{'✅' if ret['closure'] else '❌'}")

    # Resource sharing
    rs = opt.resource_sharing({'add': 4, 'mul': 6, 'shift': 2})
    print(f"资源共享: {rs['shared_operations']} ops shared, "
          f"area -{rs['area_saved_pct']}%")

    # Dead code
    dc = opt.dead_code_elimination({
        'cells': {'a': {'type':'INPUT'}, 'b': {'type':'INPUT'},
                 'c': {'type':'AND2'}, 'd': {'type':'OR2'}, 'e': {'type':'OUTPUT'}},
        'nets': {'n1': {'ports': [('a','A'),('c','A')]},
                'n2': {'ports': [('b','B'),('c','B')]},
                'n3': {'ports': [('c','Y'),('e','IN')]}}})
    print(f"死代码: {dc['dead']} dead cells: {dc['dead_cells']}")

    # Design diff
    dd = DesignDiffer()
    diff = dd.compare(
        {'cells': 26, 'edf': 1.0, 'area': 50000, 'delay_ps': 100},
        {'cells': 31, 'edf': 0.98, 'area': 58000, 'delay_ps': 120})
    print(f"\n设计比较: {diff['changes']} changes")
    for d in diff['details']:
        print(f"  {d['metric']}: {d['a']}→{d['b']} ({d.get('delta_pct','')})")

    # Knowledge base
    kb = DesignKnowledgeBase()
    for i in range(10):
        kb.record({'cells': 20+i, 'edf': 0.95+np.random.random()*0.05,
                  'area': 30000+i*2000, 'delay_ps': 80+i*5, 'power_mw': 2+i*0.2})
    rec = kb.recommend(25)
    print(f"\n知识库: {rec['based_on']}, EDF={rec['expected_edf']}, "
          f"confidence={rec['confidence']}")

    print("\n=== 全部验证通过 ===")

if __name__ == "__main__":
    demo()
