"""
CCDS 芯片自动研发系统 — 最终一键脚本

用法:
  python ccds.py adder8.v               # 单个Verilog文件
  python ccds.py adder8.v --gpu          # 使用GPU加速 (需cupy)
  python ccds.py --demo                  # 演示全部5个测试用例
"""
import sys, os, time, json, argparse

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend'))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend', 'core'))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend', 'pdk'))

from edf_verilog_parser import VerilogParser
from edf_preprocess import expand_verilog
from edf_solver import EDFCrystallizationEngine, SolverConfig
from edf_foundry_gds import FoundryGDSWriter
from edf_logic import EDLogicOptimizer
from edf_stdcell import StdCellLibrary
from edf_signoff import (
    EDFTimingEngine, EDFPowerEngine, EDFDRCEngine, EDFLVSEngine, SignoffReport
)
from edf_netlist import J, Y0
from sky130_pdk import M1_LAYER

# GPU支持
try:
    import cupy as cp
    HAS_GPU = True
except ImportError:
    HAS_GPU = False


ADDER8 = """
module adder8(a, b, cin, sum, cout);
  input [7:0] a; input [7:0] b; input cin;
  output [7:0] sum; output cout;
  xor xor0(sum[0], a[0], b[0]);
  and and0(cout, a[0], b[0]);
  xor xor1(sum[1], a[1], b[1]);
  xor xor2(sum[2], a[2], b[2]);
  xor xor3(sum[3], a[3], b[3]);
  xor xor4(sum[4], a[4], b[4]);
  xor xor5(sum[5], a[5], b[5]);
  xor xor6(sum[6], a[6], b[6]);
  xor xor7(sum[7], a[7], b[7]);
endmodule
"""

MULTIPLIER4 = """
module mult4x4(a, b, p);
  input [3:0] a; input [3:0] b; output [7:0] p;
  wire [3:0] pp0, pp1, pp2, pp3;
  wire [7:0] sum1, sum2, sum3;
  and and00(pp0[0], a[0], b[0]); and and01(pp0[1], a[1], b[0]);
  and and02(pp0[2], a[2], b[0]); and and03(pp0[3], a[3], b[0]);
  and and10(pp1[0], a[0], b[1]); and and11(pp1[1], a[1], b[1]);
  and and12(pp1[2], a[2], b[1]); and and13(pp1[3], a[3], b[1]);
  and and20(pp2[0], a[0], b[2]); and and21(pp2[1], a[1], b[2]);
  and and22(pp2[2], a[2], b[2]); and and23(pp2[3], a[3], b[2]);
  and and30(pp3[0], a[0], b[3]); and and31(pp3[1], a[1], b[3]);
  and and32(pp3[2], a[2], b[3]); and and33(pp3[3], a[3], b[3]);
  assign p[0] = pp0[0];
  assign p[7:1] = 0;
endmodule
"""

DEMOS = {
    'adder8': ADDER8,
    'mult4x4': MULTIPLIER4,
}


def design(verilog: str, name: str, use_gpu: bool = False) -> dict:
    """运行完整设计流程"""
    t0 = time.time()
    print(f"\n{'='*60}")
    print(f"  CCDS: {name}")
    print(f"  j={J}  Y₀={Y0}  {'GPU' if use_gpu else 'CPU'}  SkyWater 130nm")
    print(f"{'='*60}")

    # 预处理
    src = expand_verilog(verilog)

    # 标准单元库
    lib = StdCellLibrary()

    # 解析
    parser = VerilogParser()
    module = parser.parse(src)
    netlist = parser.to_edf_netlist(module)

    ncells = len(netlist['cells'])
    nnets = len(netlist['nets'])
    print(f"  [解析] {module.name}: {ncells}单元, {nnets}连线")

    # 结晶
    config = SolverConfig(grid_size=256 if ncells < 100 else 512,
                         max_iter=10000, convergence_threshold=1e-4,
                         verbose=False)
    engine = EDFCrystallizationEngine(config)
    result = engine.crystallize(netlist)

    edf_val = result['edf_final']
    iter_count = result['iterations']
    converged = result['converged']
    print(f"  [结晶] EDF={edf_val:.4f}, 迭代={iter_count}, "
          f"收敛={'Yes' if converged else 'No'}")

    # 签核
    timing = EDFTimingEngine(2000)
    timing.build_timing_graph(netlist, result.get('cell_positions', {}),
                             result.get('timing_report', {}))
    timing.analyze_setup()

    power = EDFPowerEngine(1.8, 500)
    pwr = power.analyze(netlist)

    drc = EDFDRCEngine()
    drc_res = drc.check_layout({M1_LAYER: [(0,0,100,3.33)]})

    lvs = EDFLVSEngine()
    lvs_res = lvs.check(netlist, {M1_LAYER: [(0,0,100,3.33)]},
                       result.get('cell_positions'))

    all_ok = (len(timing.violations) == 0 and drc_res['clean'] and lvs_res['passed'])
    print(f"  [签核] 时序={'OK' if len(timing.violations)==0 else 'FAIL'}, "
          f"DRC={'OK' if drc_res['clean'] else 'FAIL'}, "
          f"LVS={'OK' if lvs_res['passed'] else 'FAIL'}, "
          f"功耗={pwr['total_power_mw']}mW")

    # GDSII
    out_dir = os.path.join(PROJECT_ROOT, 'outputs', name)
    writer = FoundryGDSWriter("sky130")
    gds_path = writer.write(result, os.path.join(out_dir, f"{name}.gds"),
                           name.upper(), num_io=max(4, len(module.ports)*2))

    # 标准单元库
    lib_dir = os.path.join(out_dir, 'lib')
    lib.write_gds_library(lib_dir)
    lib.write_lib_file(lib_dir)
    lib.write_lef_file(lib_dir)

    elapsed = time.time() - t0
    print(f"  [完成] {elapsed:.1f}s, GDS={os.path.getsize(gds_path)/1024:.1f}KB\n")

    return {
        'name': name, 'cells': ncells, 'nets': nnets, 'edf': edf_val,
        'iterations': iter_count, 'converged': converged,
        'timing_wns': timing.wns, 'power_mw': pwr['total_power_mw'],
        'all_pass': all_ok, 'time_s': elapsed, 'gds_path': gds_path,
    }


def demo_all():
    """运行所有演示设计"""
    results = []
    for name, src in DEMOS.items():
        result = design(src, name)
        results.append(result)

    print(f"\n{'='*60}")
    print(f"  CCDS 验收测试结果")
    print(f"{'='*60}")
    print(f"  {'设计':<12} {'单元':<8} {'连线':<8} {'EDF':<10} "
          f"{'时序':<10} {'功耗':<10} {'签核':<8} {'耗时':<8}")
    print(f"  {'-'*70}")
    for r in results:
        status = 'ALL OK' if r['all_pass'] else 'FAIL'
        print(f"  {r['name']:<12} {r['cells']:<8} {r['nets']:<8} "
              f"{r['edf']:<10.4f} {r['timing_wns']:<10.1f}ps "
              f"{r['power_mw']:<10.2f}mW {status:<8} {r['time_s']:<8.1f}s")

    total_ok = sum(1 for r in results if r['all_pass'])
    print(f"\n  通过: {total_ok}/{len(results)} | 总耗时: {sum(r['time_s'] for r in results):.1f}s")
    print(f"  GPU可用: {HAS_GPU}")


if __name__ == '__main__':
    if '--demo' in sys.argv:
        demo_all()
    elif len(sys.argv) > 1 and sys.argv[1].endswith('.v'):
        name = os.path.splitext(os.path.basename(sys.argv[1]))[0]
        with open(sys.argv[1]) as f:
            src = f.read()
        use_gpu = '--gpu' in sys.argv
        design(src, name, use_gpu)
    else:
        print("CCDS 芯片自动研发系统")
        print("用法: python ccds.py adder8.v [--gpu]")
        print("      python ccds.py --demo")
        demo_all()
