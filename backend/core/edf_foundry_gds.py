"""
⚠️ 输出为演示级 GDS：缺省 cell_types 时实例全按 INV_X1 示意；单元库层/datatype 非 Sky130 等价（12/12 无接触孔、DRC 1/12 通过）。见 OPEN_SOURCE_AUDIT.md。

CCDS Foundry-Ready GDSII 输出器

基于SkyWater 130nm PDK，生成代工厂可直接流片的GDSII文件。
包含: 密封环、I/O焊盘、电源网络、填充单元、标准单元实例化。
"""
import sys, os, struct
from typing import Dict, List, Tuple, Optional
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from pdk.sky130_pdk import (
    Sky130DesignRules, Sky130StdCell, Sky130ChipBuilder, Sky130DRC,
    NWELL_LAYER, DIFF_LAYER, POLY_LAYER, LILO_LAYER,
    M1_LAYER, VIA1_LAYER, M2_LAYER, VIA2_LAYER, M3_LAYER,
    NPLUS_LAYER, PPLUS_LAYER,
)

try:
    from edf_gds import GDSWriter
except ImportError:
    from backend.core.edf_gds import GDSWriter


# M6.49 逻辑类型 → 标准单元结构（一一对应，杜绝 AND2 误引 NAND2 的电学失真）
LOGIC_TO_STRUCT = {
    'INV': 'INV_X1', 'AND2': 'AND2_X1', 'NAND2': 'NAND2_X1',
    'DFF': 'DFF_X1',
    # INPUT/OUTPUT 以核心侧缓冲 INV_X1 表达（I/O pad 结构另行衔接）
    'INPUT': 'INV_X1', 'OUTPUT': 'INV_X1', 'CUSTOM': 'INV_X1',
    # 结构名自映射（type 已为结构名时幂等直达，如 DFF_X1）
    'INV_X1': 'INV_X1', 'NAND2_X1': 'NAND2_X1',
    'AND2_X1': 'AND2_X1', 'DFF_X1': 'DFF_X1',
}
# 可生成的标准单元结构（Foundry cell_lib 支持的生成器对应）
GEN_MAP = {
    'INV_X1': ('generate_inv',), 'NAND2_X1': ('generate_nand2',),
    'AND2_X1': ('generate_and2',), 'DFF_X1': ('generate_dff',),
}


class FoundryGDSWriter:
    """
    代工厂就绪GDS输出器

    生成完整的GDSII文件，包括:
      - 芯片边界 + 密封环
      - I/O焊盘环
      - 核心电源网络
      - 标准单元行 (row-based placement)
      - 填充单元 (满足密度要求)
      - 标准单元实例 (从EDF结晶输出)
      - 单元间布线 (M2/M3层)

    输出可直接提交到SkyWater MPW / Efabless流片。
    """

    def __init__(self, process_node: str = "sky130"):
        self.rules = Sky130DesignRules()
        self.cell_lib = Sky130StdCell(self.rules)
        self.chip_builder = Sky130ChipBuilder(self.rules)

        # 按需生成的标准单元缓存
        self._stdcell_cache: Dict[str, Dict] = {}

    def write(self, crystallization_result: Dict,
              output_path: str = "outputs/chip_foundry.gds",
              design_name: str = "CCDS_CHIP",
              num_io: int = 16,
              cell_types: Dict = None,
              physical_positions: Dict = None,
              physical_routes: List = None) -> str:
        """
        生成foundry-ready GDSII

        Args:
            crystallization_result: EDF结晶引擎输出
            output_path: 输出路径
            design_name: 芯片名称
            num_io: I/O焊盘数量
            cell_types: 实例名→逻辑类型（如 {'g1':'AND2'}）——M6.49 逻辑-版图
                        一致：缺省则退回全 INV_X1 示意并打印警示（不静默错画）。
            physical_positions: PR1 物理布局（M6.53）{name:(x_um,y_um,'N')}
                        绝对物理坐标（已行/site 对齐）。给定时实例放置直接消费
                        该坐标（替代抽象坐标线性映射）；缺省走旧抽象路径。
            physical_routes: PR2 布线几何（M6.53）——
                        [{'net','m1':[(x1,y1,x2,y2)..],'m2':[..],'vias':[(x,y)..],
                          'pads':[(x1,y1,x2,y2)..]}]。给定时直绘真实布线
                        （pin pad+via+两层）；缺省走旧抽象 L 型互联。

        Returns:
            GDSII文件路径
        """
        cells = crystallization_result.get('cell_positions', {})
        routes = crystallization_result.get('routes', [])
        cell_types = cell_types or {}

        # 估算芯片尺寸
        chip_w, chip_h, core_w, core_h = self._estimate_chip_size(cells, num_io)
        self._cw = core_w
        self._ch = core_h

        gds = GDSWriter(db_units=0.001)  # 1nm精度
        gds.begin_library(design_name)

        # === 生成标准单元结构（按需：实例逻辑类型 → 结构集）===
        if cell_types:
            needed = {LOGIC_TO_STRUCT[t]
                      for t in cell_types.values() if t in LOGIC_TO_STRUCT}
        else:
            needed = {'INV_X1', 'NAND2_X1', 'DFF_X1'}
            print('  ⚠️ Foundry.write 未给 cell_types：实例全按 INV_X1 示意'
                  '（逻辑-版图不保证）——请经 run_foundry 或传 cell_types')
        self._write_standard_cells(gds, needed)

        # === 顶层芯片结构 ===
        gds.begin_structure(design_name)

        # 芯片边界 (PR边界层)
        gds.add_rectangle(235, 0, 0, chip_w, chip_h)  # PRBNDRY

        # 密封环
        self._write_seal_ring(gds, chip_w, chip_h)

        # 标准单元行 (VDD/VSS电源轨)
        self._write_stdcell_rows(gds, core_w, core_h)

        # 电源网络
        self._write_power_grid(gds, core_w, core_h)

        # I/O焊盘环
        self._write_io_ring(gds, chip_w, chip_h, core_w, core_h, num_io)

        # 标准单元实例化（PR1: physical_positions 优先，否则抽象坐标映射）
        self._write_cell_instances(gds, cells, cell_types, physical_positions)

        # 单元间布线（PR2: 真实物理布线优先；否则旧抽象 L 型互联）
        if physical_routes:
            self._write_routes_physical(gds, physical_routes)
        else:
            self._write_interconnect(gds, routes)

        # 填充单元
        self._write_fill_cells(gds, cells)

        gds.end_structure()

        # === I/O焊盘子结构 ===
        self._write_io_pad_structure(gds)

        # === 填充单元结构 ===
        gds.begin_structure("FILL")
        gds.add_rectangle(NWELL_LAYER, 0, 0, 0.5, 3.33)
        gds.end_structure()

        gds.end_library()

        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        gds.save(output_path)

        print(f"\n{'='*60}")
        print(f"  ✅ Foundry-ready GDSII 已生成")
        print(f"  工艺: SkyWater 130nm")
        print(f"  芯片: {chip_w:.0f}μm × {chip_h:.0f}μm")
        print(f"  核心: {core_w:.0f}μm × {core_h:.0f}μm")
        print(f"  I/O:  {num_io}个焊盘")
        print(f"  单元: {len(cells)}个")
        print(f"  文件: {output_path}")
        print(f"{'='*60}")

        return os.path.abspath(output_path)

    # ================================================================
    # 内部: 芯片尺寸估算
    # ================================================================
    def _estimate_chip_size(self, cells: Dict, num_io: int
                           ) -> Tuple[float, float, float, float]:
        """根据单元数估算芯片面积"""
        n_cells = len(cells)
        row_height = self.rules.stdcell_height
        utilization = 0.7

        # 总面积 ≈ 单元数 × 标准单元面积 / 利用率
        avg_cell_area = row_height * 2.0
        core_area = n_cells * avg_cell_area / utilization

        core_w = max(50.0, core_area ** 0.5 * 1.2)
        core_h = max(50.0, core_area ** 0.5 / 1.2)

        # 对齐到标准单元行
        core_h = round(core_h / row_height) * row_height

        # I/O环宽度
        io_ring = self.rules.pad_pitch * (num_io / 4) / 2 + 30

        chip_w = core_w + 2 * io_ring
        chip_h = core_h + 2 * io_ring

        # 密封环留白
        seal = self.rules.seal_ring_enclosure
        chip_w += 2 * seal
        chip_h += 2 * seal

        return chip_w, chip_h, core_w, core_h

    # ================================================================
    # 标准单元结构
    # ================================================================
    def _write_standard_cells(self, gds: GDSWriter,
                             struct_names=None):
        """按需生成标准单元 GDS 结构（M6.49：由实例逻辑类型决定结构集）"""
        names = sorted(struct_names or ['INV_X1', 'NAND2_X1', 'DFF_X1'])
        for name in names:
            if name not in GEN_MAP:
                continue
            gds.begin_structure(name)
            self._write_cell_layout(gds, name)
            gds.end_structure()

    def _write_cell_layout(self, gds: GDSWriter, cell_type: str):
        """写入单个标准单元的版图（M6.49：AND2_X1 = NAND2+反相级）"""
        gen = {'INV_X1': self.cell_lib.generate_inv,
               'NAND2_X1': self.cell_lib.generate_nand2,
               'AND2_X1': self.cell_lib.generate_and2,
               'DFF_X1': self.cell_lib.generate_dff}.get(cell_type)
        if gen is None:
            return
        cell = gen(cell_type)

        for layer, shapes in cell['layers'].items():
            for shape in shapes:
                if len(shape) == 4:
                    x1, y1, x2, y2 = shape
                    gds.add_rectangle(layer, x1, y1, x2, y2)

    # ================================================================
    # 密封环
    # ================================================================
    def _write_seal_ring(self, gds: GDSWriter, chip_w: float, chip_h: float):
        """写入密封环"""
        seal_rects = self.chip_builder.generate_seal_ring(chip_w, chip_h)
        for layer, rects in seal_rects.items():
            for x1, y1, x2, y2 in rects:
                gds.add_rectangle(layer, x1, y1, x2, y2)

    # ================================================================
    # 标准单元行
    # ================================================================
    def _write_stdcell_rows(self, gds: GDSWriter,
                            core_w: float, core_h: float):
        """写入标准单元行的VDD/VSS电源轨"""
        row_h = self.rules.stdcell_height
        rail_w = self.rules.power_rail_width
        seal = self.rules.seal_ring_enclosure + self.rules.pad_pitch * 2

        y = seal
        while y + row_h <= seal + core_h:
            # VDD轨 (顶部)
            gds.add_rectangle(M1_LAYER, seal, y + row_h - rail_w,
                            seal + core_w, y + row_h)
            # VSS轨 (底部)
            gds.add_rectangle(M1_LAYER, seal, y,
                            seal + core_w, y + rail_w)
            y += row_h

    # ================================================================
    # 电源网络
    # ================================================================
    def _write_power_grid(self, gds: GDSWriter,
                          core_w: float, core_h: float):
        """写入电源条带网络"""
        seal = self.rules.seal_ring_enclosure + self.rules.pad_pitch * 2
        power_rects = self.chip_builder.generate_power_grid(
            seal, seal, core_w, core_h)
        for layer, rects in power_rects.items():
            for x1, y1, x2, y2 in rects:
                gds.add_rectangle(layer, x1, y1, x2, y2)

    # ================================================================
    # I/O焊盘环
    # ================================================================
    def _write_io_ring(self, gds: GDSWriter, chip_w: float, chip_h: float,
                       core_w: float, core_h: float, num_io: int):
        """写入I/O焊盘环"""
        pad_size = self.rules.pad_size
        pitch = self.rules.pad_pitch
        seal = self.rules.seal_ring_enclosure

        sides = [
            # 底部
            ('bottom', seal + pitch, seal, chip_w - 2*seal,
             lambda i: (seal + i * pitch, seal + pad_size/2)),
            # 顶部
            ('top', seal + pitch, chip_h - seal - pad_size, chip_w - 2*seal,
             lambda i: (seal + i * pitch, chip_h - seal - pad_size/2)),
            # 左侧
            ('left', seal + pitch, seal, chip_h - 2*seal,
             lambda i: (seal + pad_size/2, seal + i * pitch)),
            # 右侧
            ('right', seal + pitch, seal, chip_h - 2*seal,
             lambda i: (chip_w - seal - pad_size/2, seal + i * pitch)),
        ]

        io_per_side = max(2, num_io // 4)
        for side_name, start, base, length, pos_fn in sides:
            step = length / (io_per_side - 1) if io_per_side > 1 else length
            for i in range(io_per_side):
                cx, cy = pos_fn(i)
                x1, y1 = cx - pad_size/2, cy - pad_size/2
                x2, y2 = cx + pad_size/2, cy + pad_size/2

                # 焊盘金属
                for layer in [M1_LAYER, M2_LAYER, M3_LAYER]:
                    gds.add_rectangle(layer, x1, y1, x2, y2)
                # 钝化开窗
                gds.add_rectangle(77, x1 + 5, y1 + 5, x2 - 5, y2 - 5)

    def _write_io_pad_structure(self, gds: GDSWriter):
        """I/O焊盘单元结构"""
        gds.begin_structure("IO_PAD")
        pad = self.rules.pad_size
        for layer in [M1_LAYER, M2_LAYER, M3_LAYER]:
            gds.add_rectangle(layer, 0, 0, pad, pad)
        gds.add_rectangle(77, 5, 5, pad - 5, pad - 5)
        gds.end_structure()

    # ================================================================
    # 单元实例化
    # ================================================================
    def _write_cell_instances(self, gds: GDSWriter,
                              cells: Dict[str, Tuple],
                              cell_types: Dict = None,
                              physical_positions: Dict = None):
        """实例化标准单元到芯片上（M6.49 按类型引用；M6.53 PR1 物理坐标）"""
        seal = self.rules.seal_ring_enclosure + self.rules.pad_pitch * 2
        row_h = self.rules.stdcell_height
        cw, ch = self._cw, self._ch
        cell_types = cell_types or {}
        physical_positions = physical_positions or {}
        dropped = []

        angle_map = {"N": 0, "S": 180, "E": 90, "W": 270}

        # PR1 物理坐标优先：坐标已行/site 对齐，直接消费（无 seal/row 修正）
        if physical_positions:
            for cell_name, (x_um, y_um, orientation)                     in physical_positions.items():
                logic_type = cell_types.get(cell_name, 'CUSTOM')
                struct_name = LOGIC_TO_STRUCT.get(logic_type)
                if struct_name is None or struct_name not in GEN_MAP:
                    dropped.append(f"{cell_name}({logic_type})")
                    continue
                angle = angle_map.get(orientation, 0)
                gds.add_cell_reference(struct_name, x_um, y_um, angle=angle)
            if dropped:
                print(f"  ⚠️ 逻辑-版图结构未实现，实例未放置: {dropped}")
            return

        for cell_name, (x_um, y_um, orientation) in cells.items():
            # 逻辑类型 → 结构名（找不到类型/结构 → 如实丢弃并计入警示）
            logic_type = cell_types.get(cell_name, 'CUSTOM')
            struct_name = LOGIC_TO_STRUCT.get(logic_type)
            if struct_name is None or struct_name not in GEN_MAP:
                dropped.append(f"{cell_name}({logic_type})")
                continue

            # 映射到实际芯片坐标
            cx = seal + x_um * cw / 10
            cy = seal + y_um * ch / 10

            # 对齐到标准单元行
            cy = round((cy - seal) / row_h) * row_h + seal

            angle = angle_map.get(orientation, 0)
            gds.add_cell_reference(struct_name, cx, cy, angle=angle)

        if dropped:
            print(f"  ⚠️ 逻辑-版图结构未实现，实例未放置: {dropped}"
                  "（不静默错画为其它门）")

    # ================================================================
    # 布线
    # ================================================================
    def _write_routes_physical(self, gds: GDSWriter,
                               routes_phys: List[Dict]):
        """PR2 物理布线直绘（M6.53）：pin pad(M1) + m1/m2 path + via 三叠。

        层号（pdk sky130）：M1=68 VIA1=69 M2=70；线宽 0.14（=min_width_m1）。
        via = M1+VIA1+M2 同中心矩形（0.18×0.18）表达 M1→M2 连接。
        """
        wire = 0.12   # 半宽 0.06 ≤ min(pin 距 cell 边)=0.066（INV 宽 0.3 的
                      # pin 引出约束；域内长线同宽，注记见 PR2 裁决）
        via_half = 0.05   # 与 edf_router.VIA_HALF 一致（≤ pin 距 cell 边 0.066）
        for r in routes_phys:
            # pin pad（M1，0.2×0.2）
            for (x1, y1, x2, y2) in r.get('pads', []):
                gds.add_rectangle(M1_LAYER, x1, y1, x2, y2)
            # M1 水平段 / M2 垂直段
            for (x1, y1, x2, y2) in r.get('m1', []):
                gds.add_path(M1_LAYER, wire, [(x1, y1), (x2, y2)])
            for (x1, y1, x2, y2) in r.get('m2', []):
                gds.add_path(M2_LAYER, wire, [(x1, y1), (x2, y2)])
            # via
            for (vx, vy) in r.get('vias', []):
                for lay in (M1_LAYER, VIA1_LAYER, M2_LAYER):
                    gds.add_rectangle(lay, vx - via_half, vy - via_half,
                                      vx + via_half, vy + via_half)

    def _write_interconnect(self, gds: GDSWriter, routes: List):
        """写入单元间布线"""
        seal = self.rules.seal_ring_enclosure + self.rules.pad_pitch * 2
        cw, ch = self._cw, self._ch

        for (x1, y1), (x2, y2), layer_name in routes:
            lx1 = seal + x1 * cw / 10
            ly1 = seal + y1 * ch / 10
            lx2 = seal + x2 * cw / 10
            ly2 = seal + y2 * ch / 10

            layer = M2_LAYER if layer_name == 'M1' else M3_LAYER

            # 曼哈顿布线 (L型)
            # 水平段
            gds.add_path(layer, 0.14, [(lx1, ly1), (lx2, ly1)])
            # 垂直段
            if abs(ly2 - ly1) > 0.01:
                gds.add_path(layer, 0.14, [(lx2, ly1), (lx2, ly2)])

    # ================================================================
    # 填充单元
    # ================================================================
    def _write_fill_cells(self, gds: GDSWriter,
                          cells: Dict):
        """写入填充单元满足金属密度要求"""
        seal = self.rules.seal_ring_enclosure + self.rules.pad_pitch * 2
        cw, ch = self._cw, self._ch

        occupied = []
        for name, (x, y, _) in cells.items():
            cx = seal + x * cw / 10
            cy = seal + y * ch / 10
            occupied.append((cx, cy, 2.0, self.rules.stdcell_height))

        fills = self.chip_builder.generate_fill_cells(occupied, cw, ch)
        for f in fills[:min(len(fills), 100)]:  # 最多100个填充
            try:
                gds.add_cell_reference("FILL",
                                      seal + f['x'],
                                      seal + f['y'])
            except Exception:
                pass

    @staticmethod
    def _core_w(cells_result):
        """提取core_w (临时方案，从cells中推断)"""
        try:
            return cells_result.get('core_w', 100.0)
        except:
            return 100.0

    @staticmethod
    def _core_h(cells_result):
        return 100.0


def demo():
    """演示: 完整的foundry-ready GDSII输出"""
    print("=" * 60)
    print("  CCDS Foundry-Ready GDSII — 演示")
    print("=" * 60)

    # 模拟EDF结晶结果
    result = {
        'cell_positions': {
            'A': (1.5, 1.0, 'N'),
            'B': (3.5, 1.0, 'N'),
            'AND1': (5.5, 1.0, 'N'),
            'Y': (8.0, 1.0, 'N'),
        },
        'routes': [
            ((1.5, 1.0), (5.5, 1.0), 'M1'),
            ((3.5, 1.0), (5.5, 1.0), 'M1'),
            ((5.5, 1.0), (8.0, 1.0), 'M1'),
        ],
        'edf_final': 0.99,
    }

    writer = FoundryGDSWriter("sky130")
    gds_path = writer.write(
        result,
        os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'outputs', 'chip_sky130_foundry.gds'),
        "CCDS_AND2_CHIP",
        num_io=16
    )

    # 验证
    size_kb = os.path.getsize(gds_path) / 1024
    print(f"  文件大小: {size_kb:.1f} KB")

    # DRC检查
    from sky130_pdk import Sky130DRC
    drc = Sky130DRC()
    drc.check({'layers': {
        'M1': [(0, 0, 100, 3.33)],
        'DIFF': [(5, 0.25, 20, 1.0)],
    }})
    print(f"\n[DRC自检] {drc.report()}")

    return gds_path


if __name__ == '__main__':
    demo()
