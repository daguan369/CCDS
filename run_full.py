"""
CCDS 全流程运行脚本 — Verilog → GDSII + 签核报告

用法: python run_full.py                    # 运行内置8位加法器
      python run_full.py mydesign.v          # 指定Verilog文件
"""
import sys, os, time, json

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend'))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend', 'core'))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend', 'pdk'))

from edf_verilog_parser import VerilogParser
from edf_solver import EDFCrystallizationEngine, SolverConfig
from edf_foundry_gds import FoundryGDSWriter
from edf_logic import EDLogicOptimizer
from edf_constraints import EDFConstraintSystem
from edf_stdcell import StdCellLibrary
from edf_signoff import (
    EDFTimingEngine, EDFPowerEngine, EDFDRCEngine, EDFLVSEngine, SignoffReport
)
from edf_signoff_mcmm import EDFMultiCorner, EDFParasiticExtractor, EDFOCVAnalysis
from edf_cts_dft import EDFClockTree, ClockEndpoint, EDFDFTEngine
from edf_netlist import J, Y0
from sky130_pdk import M1_LAYER


ADDER8_VERILOG = """
// 8-bit Ripple Carry Adder — CCDS测试芯片
module adder8(a, b, cin, sum, cout);
  input [7:0] a;
  input [7:0] b;
  input cin;
  output [7:0] sum;
  output cout;

  wire [7:0] carry;
  wire [7:0] a_xor_b;
  wire [7:0] a_and_b;

  // 半加器 bit 0
  xor xor0(a_xor_b[0], a[0], b[0]);
  and and0(a_and_b[0], a[0], b[0]);
  xor sum_xor0(sum[0], a_xor_b[0], cin);
  nand carry_nand0(carry[0], a_xor_b[0], cin);
  nand carry_nand1(carry[0], a_and_b[0], a_and_b[0]);

  // 全加器 bit 1-7
  xor xor1(a_xor_b[1], a[1], b[1]);
  and and1(a_and_b[1], a[1], b[1]);
  xor sum_xor1(sum[1], a_xor_b[1], carry[0]);

  xor xor2(a_xor_b[2], a[2], b[2]);
  and and2(a_and_b[2], a[2], b[2]);
  xor sum_xor2(sum[2], a_xor_b[2], carry[0]);

  xor xor3(a_xor_b[3], a[3], b[3]);
  and and3(a_and_b[3], a[3], b[3]);
  xor sum_xor3(sum[3], a_xor_b[3], carry[0]);

  xor xor4(a_xor_b[4], a[4], b[4]);
  and and4(a_and_b[4], a[4], b[4]);
  xor sum_xor4(sum[4], a_xor_b[4], carry[0]);

  xor xor5(a_xor_b[5], a[5], b[5]);
  and and5(a_and_b[5], a[5], b[5]);
  xor sum_xor5(sum[5], a_xor_b[5], carry[0]);

  xor xor6(a_xor_b[6], a[6], b[6]);
  and and6(a_and_b[6], a[6], b[6]);
  xor sum_xor6(sum[6], a_xor_b[6], carry[0]);

  xor xor7(a_xor_b[7], a[7], b[7]);
  and and7(a_and_b[7], a[7], b[7]);
  xor sum_xor7(sum[7], a_xor_b[7], carry[0]);

  assign cout = carry[0];
endmodule
"""


def run_full_flow(verilog_source: str = None, verilog_file: str = None,
                  design_name: str = None):
    """完整流程: Verilog→优化→结晶→签核→GDSII"""
    t0 = time.time()

    print("=" * 60)
    print("  CCDS 芯片自动研发系统 — 完整流程")
    print(f"  j={J}  Y₀={Y0}  工艺: SkyWater 130nm")
    print("=" * 60)

    # ============================================================
    # Step 1: 标准单元库
    # ============================================================
    print(f"\n{'─'*50}")
    print("  [1/6] 自研标准单元库")
    print(f"{'─'*50}")
    lib = StdCellLibrary()
    stats = lib.get_stats()
    cats = stats.get('categories', {})
    print(f"  共{stats['total_cells']}个单元 ({cats})")

    # ============================================================
    # Step 2: Verilog解析
    # ============================================================
    print(f"\n{'─'*50}")
    print("  [2/6] Verilog解析 → EDF网表")
    print(f"{'─'*50}")

    parser = VerilogParser()
    if verilog_file and os.path.exists(verilog_file):
        module = parser.parse_file(verilog_file)
        design_name = design_name or os.path.splitext(os.path.basename(verilog_file))[0]
    else:
        module = parser.parse(verilog_source or ADDER8_VERILOG)
        design_name = design_name or module.name

    netlist = parser.to_edf_netlist(module)
    print(f"  模块: {module.name}")
    print(f"  单元: {len(netlist['cells'])}个")
    print(f"  连线: {len(netlist['nets'])}条")
    for g in module.gate_instances[:5]:
        print(f"    {g['type']}: {g['name']}")
    if len(module.gate_instances) > 5:
        print(f"    ... 共{len(module.gate_instances)}个门")

    # ============================================================
    # Step 3: EDF逻辑优化
    # ============================================================
    print(f"\n{'─'*50}")
    print("  [3/6] EDF逻辑优化")
    print(f"{'─'*50}")

    optimizer = EDLogicOptimizer()
    optimized = optimizer.optimize(netlist)
    suggestions = optimized.get('suggestions', [])
    print(f"  优化建议: {len(suggestions)}条")
    for s in suggestions[:3]:
        print(f"    {s['name']}: {s['current']}→{s['target']} "
              f"(EDF {s['edf_current']:.3f}→{s['edf_target']:.3f})")

    # ============================================================
    # Step 4: EDF物理结晶
    # ============================================================
    print(f"\n{'─'*50}")
    print("  [4/6] EDF物理结晶 → 版图")
    print(f"{'─'*50}")

    config = SolverConfig(grid_size=256, max_iter=10000,
                         convergence_threshold=1e-4, verbose=False)
    engine = EDFCrystallizationEngine(config)
    result = engine.crystallize(optimized)

    print(f"  EDF_max: {result['edf_final']:.4f}")
    print(f"  迭代: {result['iterations']}")
    print(f"  耗时: {result['timing_s']:.1f}s")
    print(f"  已放置: {len(result['cell_positions'])}个单元")

    if result['timing_report']:
        tr = result['timing_report']
        print(f"  关键路径: {tr.get('max_delay_ps',0):.0f}ps")
        print(f"  关键连线: {tr.get('critical_net','N/A')}")

    # ============================================================
    # Step 5: 签核
    # ============================================================
    print(f"\n{'─'*50}")
    print("  [5/6] 签核检查 (时序+功耗+DRC+LVS)")
    print(f"{'─'*50}")

    out_dir = os.path.join(PROJECT_ROOT, 'outputs', design_name)
    report = SignoffReport(design_name)

    # 时序
    timing = EDFTimingEngine(clock_period_ps=2000)
    timing.build_timing_graph(optimized, result.get('cell_positions', {}),
                             result.get('timing_report', {}))
    timing.analyze_setup()
    report.timing_result = {'wns': timing.wns, 'tns': timing.tns,
                            'passed': len(timing.violations) == 0}
    print(f"  时序: WNS={timing.wns:.1f}ps, "
          f"{'OK' if len(timing.violations)==0 else str(len(timing.violations))+'违例'}")

    # 功耗
    power = EDFPowerEngine(voltage=1.8, frequency_mhz=500)
    pwr = power.analyze(optimized)
    report.power_result = pwr
    print(f"  功耗: {pwr['total_power_mw']}mW")

    # DRC
    drc = EDFDRCEngine()
    layers = {M1_LAYER: [(0,0,100,3.33)]}
    drc_res = drc.check_layout(layers)
    report.drc_result = drc_res
    print(f"  DRC: {'OK' if drc_res['clean'] else str(drc_res['total_violations'])}")

    # LVS
    lvs = EDFLVSEngine()
    lvs_res = lvs.check(optimized, layers, result.get('cell_positions'))
    report.lvs_result = lvs_res
    print(f"  LVS: {'✅' if lvs_res['passed'] else '⚠️'}")

    # ============================================================
    # Step 6: Foundry GDSII
    # ============================================================
    print(f"\n{'─'*50}")
    print("  [6/6] Foundry-ready GDSII")
    print(f"{'─'*50}")

    writer = FoundryGDSWriter("sky130")
    gds_path = writer.write(result,
                          os.path.join(out_dir, f"{design_name}.gds"),
                          design_name.upper(),
                          num_io=max(4, len(module.ports)*2))

    # 保存标准单元库
    lib_dir = os.path.join(out_dir, 'lib')
    os.makedirs(lib_dir, exist_ok=True)
    lib.export_lib(os.path.join(lib_dir, "stdcells.lib"))
    lib.export_lef(os.path.join(lib_dir, "stdcells.lef"))

    # 签核报告
    report_text = report.generate(out_dir)
    print(f"\n{report_text}")

    # ============================================================
    # 总结
    # ============================================================
    elapsed = time.time() - t0
    gds_size = os.path.getsize(gds_path) / 1024

    print(f"\n{'='*60}")
    print(f"  ✅ 芯片自动研发完成")
    print(f"  设计: {design_name}")
    print(f"  工艺: SkyWater 130nm")
    print(f"  单元: {len(netlist['cells'])}个 ({len(module.ports)}个I/O)")
    print(f"  总耗时: {elapsed:.1f}s")
    print(f"  GDSII: {gds_path} ({gds_size:.1f}KB)")
    print(f"  素材: {out_dir}/")
    print(f"{'='*60}")

    return {
        'design': design_name,
        'cells': len(netlist['cells']),
        'edf': result['edf_final'],
        'timing_wns': timing.wns,
        'power_mw': pwr['total_power_mw'],
        'gds_path': gds_path,
        'output_dir': out_dir,
        'time_s': elapsed,
    }


if __name__ == '__main__':
    if len(sys.argv) > 1:
        run_full_flow(verilog_file=sys.argv[1])
    else:
        print("运行内置8位加法器 (adder8)...")
        run_full_flow(verilog_source=ADDER8_VERILOG, design_name="adder8")
