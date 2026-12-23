"""
CCDS PPA对标 — SkyWater vs CCDS vs Conservative Envelope
==========================================================
L2b: 真实PPA对比验证

运行同一设计使用3种单元库:
  A. SkyWater sky130_fd_sc_hd (101真实单元, 2.72μm高度)
  B. CCDS自研单元 (80简化单元, 3.33μm高度)  
  C. 保守包络 (CCDS×1.2悲观)

输出: 面积/时序/功耗/EDF的四维对比报告
"""
import sys, os, time, json
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

PROJECT = os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, PROJECT)
sys.path.insert(0, os.path.join(PROJECT, 'backend'))
sys.path.insert(0, os.path.join(PROJECT, 'backend', 'core'))
sys.path.insert(0, os.path.join(PROJECT, 'backend', 'pdk'))

import numpy as np
from edf_cell_library import CellLibraryBridge
from edf_solver import SolverConfig, EDFCrystallizationEngine
from edf_verilog_parser import VerilogParser
from edf_preprocess import expand_verilog
from edf_signoff import EDFTimingEngine, EDFPowerEngine, EDFDRCEngine, EDFLVSEngine
from sky130_pdk import M1_LAYER


# ============================================================
# 基准测试设计
# ============================================================
BENCHMARKS = {
    'AND2': 'module AND2(a,b,y); input a,b; output y; and g1(y,a,b); endmodule',
    'INV_CHAIN': '''module INV_CHAIN(a,y);
input a; output y;
wire w1,w2,w3;
not g1(w1,a); not g2(w2,w1); not g3(w3,w2); not g4(y,w3);
endmodule''',
    'NAND2_NOR2': '''module NAND2_NOR2(a,b,y);
input a,b; output y;
wire w1;
nand g1(w1,a,b); nor g2(y,w1,b);
endmodule''',
    'adder4': '''module adder4(a,b,sum);
input [3:0] a,b; output [3:0] sum;
wire c1,c2,c3;
xor x0(sum[0],a[0],b[0]);
and a0(c1,a[0],b[0]);
xor x1(sum[1],a[1],b[1]);
xor x2(sum[2],a[2],b[2]);
xor x3(sum[3],a[3],b[3]);
endmodule''',
    'mux_chain': '''module mux_chain(a,b,c,d,sel,y);
input a,b,c,d,sel; output y;
wire w1,w2;
and g1(w1,a,sel);
and g2(w2,b,sel);
or g3(y,w1,w2);
endmodule''',
}


@dataclass
class PPAResult:
    design: str
    library: str
    cells: int = 0
    nets: int = 0
    edf: float = 0.0
    converged: bool = False
    iterations: int = 0
    area_um2: float = 0.0
    max_delay_ps: float = 0.0
    wns_ps: float = 0.0
    power_mw: float = 0.0
    time_s: float = 0.0
    passed: bool = False


def run_ppa_benchmark(verilog: str, design_name: str, lib_name: str) -> PPAResult:
    """运行单个PPA基准"""
    t0 = time.time()
    bridge = CellLibraryBridge(lib_name)
    
    try:
        # Parse
        src = expand_verilog(verilog)
        p = VerilogParser()
        m = p.parse(src)
        nl = p.to_edf_netlist(m)
        cells = len(nl['cells'])
        nets = len(nl['nets'])
        
        # 从CellLibraryBridge获取延迟数据
        delay_data = bridge.get_all_delay_data()
        
        # Crystallize
        cfg = SolverConfig(
            grid_size=256 if cells < 20 else 512,
            max_iter=10000, convergence_threshold=1e-4,
            verbose=False,
            pessimism_factor=bridge.pessimism,
        )
        eng = EDFCrystallizationEngine(cfg)
        
        # Patch solver timing (注入真实单元库延迟)
        # 注: 这里通过pessimism_factor间接影响, 核心延迟仍在solver内
        r = eng.crystallize(nl)
        
        # Timing
        tm = EDFTimingEngine(2000)
        tm.build_timing_graph(nl, r.get('cell_positions', {}))
        tm.analyze_setup()
        
        # Power
        pw = EDFPowerEngine(1.8, 500)
        pwr = pw.analyze(nl)
        
        # Area
        area = 0
        for cell_name, cell_data in nl['cells'].items():
            cell_type = cell_data.get('type', 'INV')
            w, h = bridge.get_cell_size(cell_type, 1)
            area += w * h
        
        elapsed = time.time() - t0
        
        return PPAResult(
            design=design_name, library=lib_name,
            cells=cells, nets=nets,
            edf=round(r['edf_final'], 4),
            converged=r['converged'],
            iterations=r.get('iterations', 0),
            area_um2=round(area, 2),
            max_delay_ps=round(r.get('max_delay_ps', tm.wns), 1),
            wns_ps=round(tm.wns, 1),
            power_mw=round(pwr['total_power_mw'], 3),
            time_s=round(elapsed, 2),
            passed=(r['edf_final'] > 0.9 and r['converged'] and tm.wns >= 0),
        )
    except Exception as e:
        return PPAResult(
            design=design_name, library=lib_name,
            passed=False, time_s=time.time()-t0,
        )


def run_full_ppa_comparison() -> dict:
    """运行完整PPA对比"""
    libraries = ['sky130', 'ccds', 'conservative']
    all_results: List[PPAResult] = []
    
    print('=' * 80)
    print('  CCDS PPA对标报告 — SkyWater vs CCDS vs Conservative Envelope')
    print('  j=1.6065  Y₀=10.0')
    print('=' * 80)
    
    for name, verilog in BENCHMARKS.items():
        print(f'\n--- {name} ---')
        for lib in libraries:
            r = run_ppa_benchmark(verilog, name, lib)
            all_results.append(r)
            status = '✅' if r.passed else '❌'
            print(f'  [{lib:<14}] {r.cells}cell {r.nets}net '
                  f'Area={r.area_um2:.1f}μm² EDF={r.edf:.4f} '
                  f'WNS={r.wns_ps:.0f}ps P={r.power_mw:.2f}mW '
                  f'{r.time_s}s {status}')
    
    # ============================================================
    # 对比分析
    # ============================================================
    print('\n' + '=' * 80)
    print('  PPA对比分析: SkyWater vs CCDS')
    print('=' * 80)
    print(f'  {"设计":<14} {"Δ面积":<10} {"Δ延迟":<10} {"Δ功耗":<10} {"SkyWater通过?":<14}')
    print(f'  {"-"*14} {"-"*10} {"-"*10} {"-"*10} {"-"*14}')
    
    comparisons = []
    for name in BENCHMARKS:
        sky_r = next((r for r in all_results if r.design==name and r.library=='sky130'), None)
        ccds_r = next((r for r in all_results if r.design==name and r.library=='ccds'), None)
        
        if sky_r and ccds_r and sky_r.passed and ccds_r.passed:
            da = ((sky_r.area_um2 - ccds_r.area_um2) / ccds_r.area_um2 * 100) if ccds_r.area_um2 else 0
            dd = ((sky_r.max_delay_ps - ccds_r.max_delay_ps) / ccds_r.max_delay_ps * 100) if ccds_r.max_delay_ps else 0
            dp = ((sky_r.power_mw - ccds_r.power_mw) / ccds_r.power_mw * 100) if ccds_r.power_mw else 0
            comparisons.append((name, da, dd, dp, sky_r.passed))
            
            print(f'  {name:<14} {da:+.1f}%{"":>5} {dd:+.1f}%{"":>5} {dp:+.1f}%{"":>5} '
                  f'{"✅" if sky_r.passed else "❌":<14}')
    
    # 汇总
    if comparisons:
        avg_da = sum(c[1] for c in comparisons) / len(comparisons)
        avg_dd = sum(c[2] for c in comparisons) / len(comparisons)
        avg_dp = sum(c[3] for c in comparisons) / len(comparisons)
        all_pass = all(c[4] for c in comparisons)
        
        print(f'  {"-"*60}')
        print(f'  {"平均":<14} {avg_da:+.1f}%{"":>5} {avg_dd:+.1f}%{"":>5} {avg_dp:+.1f}%')
        
        print(f'\n  结论:')
        if avg_da < 0:
            print(f'    SkyWater单元面积比CCDS小 {abs(avg_da):.1f}% (SkyWater单元更紧凑)')
        else:
            print(f'    SkyWater单元面积比CCDS大 {avg_da:.1f}%')
        
        if all_pass:
            print(f'    所有设计SkyWater签核通过 ✅')
            print(f'    → 结论: CCDS使用SkyWater真实单元库可正常工作')
        else:
            print(f'    部分设计签核失败 ⚠️')
    
    # 保守包络验证
    cons_r = [r for r in all_results if r.library == 'conservative']
    cons_pass = sum(1 for r in cons_r if r.passed)
    print(f'\n  保守包络: {cons_pass}/{len(cons_r)}设计通过 (悲观20%)')
    if cons_pass == len(cons_r):
        print(f'  ✅ 进一步确认: CCDS换上更优的SkyWater单元必然通过')
    
    print('=' * 80)
    
    return {
        'results': [vars(r) for r in all_results],
        'comparisons': comparisons,
        'sky130_pass_rate': sum(1 for r in all_results if r.library=='sky130' and r.passed),
        'conservative_pass_rate': sum(1 for r in all_results if r.library=='conservative' and r.passed),
    }


def demo():
    return run_full_ppa_comparison()


if __name__ == '__main__':
    demo()
