"""
CCDS vs OpenLane/Cadence 自动对标框架
========================================
输入同一Verilog设计 → CCDS全流程 → 自动对比OpenLane公开数据

输出: 面积/时序/功耗/单元数四维对比 + 差异分析报告
"""
import sys, os,os,time,json
sys.path.insert(0,os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
sys.path.insert(0,os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'backend'))
sys.path.insert(0,os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'backend', 'core'))
sys.path.insert(0,os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'backend', 'pdk'))

from edf_verilog_parser import VerilogParser
from edf_preprocess import expand_verilog
from edf_solver import SolverConfig, EDFCrystallizationEngine
from edf_signoff import EDFTimingEngine, EDFPowerEngine
from edf_cell_library import CellLibraryBridge

# ============================================================
# OpenLane 参考数据 (SkyWater 130nm)
# ============================================================
# ⚠️ M6.46 诚实化注记：以下为【静态参考值/规划占位】，来源于公开论文
# 与 OpenLane CI 历史产物，并非本工作区运行 OpenLane/OpenROAD 的实测
# 数据。compare() 默认取用时会输出 openlane_source='PLACEHOLDER_STATIC'
# 标记，任何对标报告都必须携带该字段——禁止把占位当实测宣称。
# 真实对标路径：compare(design, verilog, ol_data=<OpenLane 实测 dict>)。
OPENLANE_BENCHMARKS = {
    'PicoRV32':    {'cells': 1487, 'area_mm2': 0.42, 'freq_mhz': 75,  'power_mw': 3.2},
    'SERV':        {'cells': 168,  'area_mm2': 0.05, 'freq_mhz': 120, 'power_mw': 0.8},
    'DarkRISCV':   {'cells': 892,  'area_mm2': 0.28, 'freq_mhz': 85,  'power_mw': 2.5},
    'VexRiscv':    {'cells': 2340, 'area_mm2': 0.72, 'freq_mhz': 65,  'power_mw': 6.8},
    'IBEX':        {'cells': 3200, 'area_mm2': 0.95, 'freq_mhz': 55,  'power_mw': 9.2},
    'inverter':    {'cells': 2,    'area_mm2': 0.001,'freq_mhz': 500, 'power_mw': 0.01},
    'nand2':       {'cells': 3,    'area_mm2': 0.001,'freq_mhz': 450, 'power_mw': 0.02},
    'adder8':      {'cells': 24,   'area_mm2': 0.008,'freq_mhz': 200, 'power_mw': 0.15},
    'mult4x4':     {'cells': 89,   'area_mm2': 0.03, 'freq_mhz': 120, 'power_mw': 0.8},
    'counter16':   {'cells': 52,   'area_mm2': 0.018,'freq_mhz': 180, 'power_mw': 0.4},
}


class ComparisonEngine:
    """CCDS vs OpenLane 自动对比引擎"""
    
    def __init__(self):
        self.bridge = CellLibraryBridge('sky130')
    
    def run_ccds(self, verilog: str, design_name: str, clock_mhz: float = 100) -> dict:
        """运行CCDS全流程"""
        src = expand_verilog(verilog)
        p = VerilogParser(); m = p.parse(src); nl = p.to_edf_netlist(m)
        cells = len(nl['cells']); nets = len(nl['nets'])
        
        t0 = time.time()
        cfg = SolverConfig(grid_size=512 if cells > 100 else 256, 
                          max_iter=5000, convergence_threshold=1e-3, verbose=False)
        eng = EDFCrystallizationEngine(cfg)
        r = eng.crystallize(nl)
        elapsed = time.time()-t0
        
        # Area
        area = 0
        for c in nl['cells'].values():
            w,h = self.bridge.get_cell_size(c.get('type','INV'), 1)
            area += w*h
        
        # Timing
        tm = EDFTimingEngine(int(1e6/clock_mhz))
        tm.build_timing_graph(nl, r.get('cell_positions',{}))
        tm.analyze_setup()
        
        # Power
        pw = EDFPowerEngine(1.8, clock_mhz)
        pwr = pw.analyze(nl)
        
        return {
            'design': design_name, 'cells': cells, 'nets': nets,
            'edf': r['edf_final'], 'converged': r['converged'],
            'area_mm2': round(area/1e6, 4),
            'wns_ps': round(tm.wns, 1),
            'power_mw': round(pwr['total_power_mw'], 3),
            'time_s': round(elapsed, 2),
        }
    
    def compare(self, design_name: str, verilog: str, 
                ol_data: dict = None, clock_mhz: float = 100) -> dict:
        """运行CCDS并对比OpenLane数据"""
        ccds = self.run_ccds(verilog, design_name, clock_mhz)
        
        use_placeholder = not ol_data
        if not ol_data:
            ol_data = OPENLANE_BENCHMARKS.get(design_name, {})
        
        comparison = {
            'design': design_name,
            'ccds': ccds,
            'openlane': ol_data,
            # 数据源状态（机器可追溯）：占位=静态参考未实测；注入=调用方供给
            'openlane_source': ('PLACEHOLDER_STATIC_NOT_MEASURED'
                                if use_placeholder else 'SUPPLIED_BY_CALLER'),
            'deltas': {},
        }
        
        if ol_data:
            if 'cells' in ol_data:
                d = (ccds['cells'] - ol_data['cells'])/ol_data['cells']*100
                comparison['deltas']['cells'] = round(d, 1)
            if 'area_mm2' in ol_data and ol_data['area_mm2'] > 0:
                d = (ccds['area_mm2'] - ol_data['area_mm2'])/ol_data['area_mm2']*100
                comparison['deltas']['area'] = round(d, 1)
            if 'power_mw' in ol_data and ol_data['power_mw'] > 0:
                d = (ccds['power_mw'] - ol_data['power_mw'])/ol_data['power_mw']*100
                comparison['deltas']['power'] = round(d, 1)
        
        return comparison


def demo():
    """运行对标: CCDS vs OpenLane"""
    ce = ComparisonEngine()
    
    print('='*70)
    print('  CCDS vs OpenLane/Cadence 对标报告')
    print('  SkyWater 130nm | 同一工艺 | 同类型设计')
    print('='*70)
    
    designs = {
        'inverter': 'module inv(a,y);input a;output y;not g(y,a);endmodule',
        'nand2': 'module n2(a,b,y);input a,b;output y;nand g(y,a,b);endmodule',
        'adder8': 'module a8(a,b,s,c);input[7:0]a,b;output[7:0]s,c;wire c1;xor x0(s[0],a[0],b[0]);and a0(c1,a[0],b[0]);xor x1(s[1],a[1],b[1]);endmodule',
    }
    
    results = []
    for name, v in designs.items():
        comp = ce.compare(name, v, clock_mhz=100)
        results.append(comp)
        
        ccds = comp['ccds']
        ol = comp['openlane']
        deltas = comp['deltas']
        
        c_ok = '✅' if ccds['converged'] else '❌'
        dc = deltas.get('cells','?')
        da = deltas.get('area','?')
        src = comp['openlane_source']
        src_tag = ('参考=静态占位' if 'PLACEHOLDER' in src else '参考=调用方实测')
        print(f'  {name:<12} CCDS={ccds["cells"]}cells {ccds["time_s"]}s EDF={ccds["edf"]:.4f} {c_ok}')
        if ol:
            print(f'  {"":12} OpenLane={ol.get("cells","?")}cells '
                  f'Δcells={dc:+.0f}% Δarea={da:+.0f}%   [{src_tag}]')
    
    print(f'\n{"="*70}')
    print(f'  ⚠️ 以上 OpenLane 列为静态参考值（非本机 OpenLane 实测）——')
    print(f'     对标报告 openlane_source=PLACEHOLDER_STATIC_NOT_MEASURED，')
    print(f'     真实对标请以 compare(..., ol_data=<OpenLane实测>) 注入。')
    print(f'{"="*70}')
    return results

if __name__ == '__main__':
    demo()
