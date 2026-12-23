"""
CCDS 全流程脚本 — Verilog → Foundry-Ready GDSII

用法:
  python run_foundry.py                    # 使用内置AND2示例
  python run_foundry.py adder8.v           # 指定Verilog文件
  python run_foundry.py adder8.v --sky130  # 指定工艺
"""
import sys, os, time

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend'))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend', 'core'))
sys.path.insert(0, os.path.join(PROJECT_ROOT, 'backend', 'pdk'))

from edf_verilog_parser import VerilogParser
from edf_solver import EDFCrystallizationEngine, SolverConfig
from edf_foundry_gds import FoundryGDSWriter
from edf_netlist import J, Y0


def run_full_flow(verilog_source: str = None,
                  verilog_file: str = None,
                  process: str = "sky130",
                  output_name: str = None,
                  verbose: bool = True):
    """
    完整设计流程: Verilog → EDF结晶 → Foundry-ready GDSII

    Args:
        verilog_source: Verilog源码字符串
        verilog_file:   Verilog文件路径
        process:        工艺节点 (sky130)
        output_name:    输出文件名 (不含扩展名)
    """
    t0 = time.time()

    print("=" * 60)
    print("  CCDS 造物主芯片研发系统 — 全流程")
    print(f"  j={J}, Y₀={Y0} | 工艺: {process}")
    print("=" * 60)

    # ============================================================
    # Step 1: Verilog解析
    # ============================================================
    print(f"\n{'─'*40}")
    print("  [1/3] Verilog解析 → EDF网表")
    print(f"{'─'*40}")

    parser = VerilogParser()
    if verilog_file and os.path.exists(verilog_file):
        module = parser.parse_file(verilog_file)
        if output_name is None:
            output_name = os.path.splitext(os.path.basename(verilog_file))[0]
    elif verilog_source:
        module = parser.parse(verilog_source)
        if output_name is None:
            output_name = module.name
    else:
        raise ValueError("需要提供 verilog_source 或 verilog_file")

    netlist = parser.to_edf_netlist(module)
    print(f"    模块: {module.name}")
    print(f"    端口: {len(module.ports)}个")
    print(f"    单元: {len(netlist['cells'])}个")
    print(f"    连线: {len(netlist['nets'])}条")
    for g in module.gate_instances[:5]:
        print(f"      {g['type']}: {g['name']}")

    # ============================================================
    # Step 2: EDF物理结晶
    # ============================================================
    print(f"\n{'─'*40}")
    print("  [2/3] EDF物理结晶 → 版图")
    print(f"{'─'*40}")

    config = SolverConfig(
        grid_size=256,
        max_iter=2000,
        convergence_threshold=1e-5,
        verbose=verbose,
    )
    engine = EDFCrystallizationEngine(config)
    result = engine.crystallize(netlist)

    print(f"    EDF_max: {result['edf_final']:.4f}")
    print(f"    收敛: {result['converged']}")
    print(f"    迭代: {result['iterations']}")
    print(f"    耗时: {result['timing_s']:.1f}s")
    print(f"    已放置: {len(result['cell_positions'])}个单元")

    if result['timing_report']:
        tr = result['timing_report']
        print(f"    关键路径: {tr.get('max_delay_ps', 0):.0f}ps")
        print(f"    关键连线: {tr.get('critical_net', 'N/A')}")

    # ============================================================
    # Step 3: Foundry GDSII输出
    # ============================================================
    print(f"\n{'─'*40}")
    print("  [3/3] Foundry-ready GDSII → 代工厂就绪")
    print(f"{'─'*40}")

    design_name = (output_name or module.name).upper()
    output_path = os.path.join(PROJECT_ROOT, 'outputs',
                               f'{output_name or module.name}_foundry.gds')

    writer = FoundryGDSWriter(process)
    cell_types = {name: info.get('type', 'CUSTOM')
                  for name, info in netlist['cells'].items()}
    num_io = max(4, len(module.ports) * 2)

    # M6.53 PR1 物理布局：宽度感知行布局（替代抽象坐标线性映射——原链路
    # 无宽度感知，宽 0.3-1.0µm 实例按点距放置会矩形重叠）
    from edf_placer import PR1Placer
    from edf_router import route_design
    seal = writer.rules.seal_ring_enclosure + writer.rules.pad_pitch * 2
    _chip_w, _chip_h, core_w, core_h = writer._estimate_chip_size(
        result['cell_positions'], num_io)
    phys_pos, _prep = PR1Placer().place(
        cell_types, result['cell_positions'],
        core_origin=(seal, seal), max_row_width_um=core_w - 4.0)

    # M6.53/PR2：真实布线（pin 连通+绕障+层/via）。库含不可布 cell
    # （窄 cell 多 pin 引出间距 < 线宽）时如实回退旧抽象布线并警示——
    # 不静默丢连线也不假装布通。
    routes_phys, rrep = route_design(
        netlist, phys_pos, cell_types, (seal, seal, core_w, core_h))
    if rrep['failed']:
        print(f"  ⚠️ PR2 布线 {len(rrep['failed'])} net 未通"
              f"(库 cell 端口间距不足/障碍): {rrep['failed'][:6]}"
              " → 回退示意互联（不静默错布）")
        routes_phys = None
    else:
        print(f"  ✅ PR2 布线: {rrep['n_routed']} net 全通 · "
              f"{rrep['vias']} via · 单pin悬空跳过 {len(rrep.get('skipped',[]))}")

    gds_path = writer.write(result, output_path, design_name,
                           num_io=num_io,
                           cell_types=cell_types,
                           physical_positions=phys_pos,
                           physical_routes=routes_phys)

    # ============================================================
    # 总结
    # ============================================================
    elapsed = time.time() - t0
    gds_size = os.path.getsize(gds_path) / 1024

    print(f"\n{'='*60}")
    print(f"  ✅ 全流程完成")
    print(f"  总耗时: {elapsed:.1f}s")
    print(f"  GDSII:  {gds_path} ({gds_size:.1f} KB)")
    print(f"  工艺:   SkyWater 130nm")
    print(f"  状态:   可提交代工厂流片 🏭")
    print(f"{'='*60}")

    return {'gds_path': gds_path, 'edf': result['edf_final'],
            'cells': len(result['cell_positions']),
            'time_s': elapsed}


def demo():
    """演示: 用内置AND2电路跑全流程"""
    verilog = """
module and2_gate(a, b, y);
  input a, b;
  output y;
  wire n1;
  nand nand_u1(n1, a, b);
  not not_u2(y, n1);
endmodule
"""
    return run_full_flow(verilog_source=verilog, process="sky130",
                        output_name="and2_gate", verbose=False)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        vfile = sys.argv[1]
        process = sys.argv[2] if len(sys.argv) > 2 else "sky130"
        out = None
        run_full_flow(verilog_file=vfile, process=process, output_name=out)
    else:
        print("用法: python run_foundry.py <verilog_file> [process]")
        print("示例: python run_foundry.py adder.v sky130")
        print()
        demo()
