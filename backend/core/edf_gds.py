"""
CCDS GDSII/OASIS版图输出

将EDF结晶引擎输出的单元位置和布线转换为标准GDSII格式。
纯二进制格式写入，不依赖任何外部库。

GDSII格式规范 (简要):
  记录长度(2B) + 记录类型(1B) + 数据类型(1B) + 数据
  关键记录类型:
    0x00 HEADER, 0x01 BGNLIB, 0x02 LIBNAME
    0x04 UNITS, 0x05 BGNSTR, 0x06 STRNAME
    0x07 ENDSTR, 0x08 BOUNDARY, 0x0D LAYER
    0x0F DATATYPE, 0x10 XY, 0x11 ENDEL
    0x12 SREF (单元引用), 0x13 SNAME
    0x1B STRANS (变换), 0x1C MAG (缩放)
    0x1D ANGLE (旋转), 0x26 COLROW (阵列)
    0x04 ENDLIB
"""
import os
import struct, os, math
from typing import Dict, List, Tuple, Optional
from datetime import datetime


class GDSWriter:
    """GDSII二进制格式写入器"""

    # 记录类型
    HEADER = 0x00
    BGNLIB = 0x01
    LIBNAME = 0x02
    UNITS = 0x03
    ENDLIB = 0x04
    BGNSTR = 0x05
    STRNAME = 0x06
    ENDSTR = 0x07
    BOUNDARY = 0x08
    PATH = 0x09
    SREF = 0x0A
    AREF = 0x0B
    TEXT = 0x0C
    LAYER = 0x0D
    DATATYPE = 0x0E
    WIDTH = 0x0F
    XY = 0x10
    ENDEL = 0x11
    SNAME = 0x12
    COLROW = 0x13
    TEXTNODE = 0x14
    NODE = 0x15
    TEXTTYPE = 0x16
    PRESENTATION = 0x17
    STRING = 0x19
    STRANS = 0x1A
    MAG = 0x1B
    ANGLE = 0x1C
    REFLIBS = 0x1F
    FONTS = 0x20
    PATHTYPE = 0x21
    GENERATIONS = 0x22
    ATTRTABLE = 0x23
    STYPTABLE = 0x24
    STRTYPE = 0x25
    ELFLAGS = 0x26
    ELKEY = 0x27
    PROPATTR = 0x2B
    PROPVALUE = 0x2C
    BOX = 0x2D
    BOXTYPE = 0x2E
    PLEX = 0x2F
    BGNEXTN = 0x30
    ENDEXTN = 0x31

    def __init__(self, db_units: float = 0.001, db_user: float = 1e-6):
        """
        Args:
            db_units: 数据库单位 (um), 默认0.001um = 1nm
            db_user:  用户单位 (m), 默认1e-6m = 1um（GDS UNITS 首个 REAL8 规范值）
        """
        self.db_units = db_units
        self.db_user = db_user
        self._buffer = bytearray()
        self._struct_count = 0

    # GDSII 记录数据类型标注码：0=NODATA 1=BITARRAY 2=INT2 3=INT4
    #                              4=REAL4 5=REAL8 6=ASCII
    DT_NONE = 0x00
    DT_BIT = 0x01
    DT_INT2 = 0x02
    DT_INT4 = 0x03
    DT_REAL8 = 0x05
    DT_ASCII = 0x06

    # 记录类型 → 数据类型（M6.46 合规：原实现全部写死 0x00 致 KLayout 拒读）
    _REC_DTYPE = {
        STRANS: DT_BIT, PRESENTATION: DT_BIT,      # bit array(2B)
    }

    def _write_record(self, rec_type: int, data: bytes,
                      dtype: Optional[int] = None):
        """写入一条GDS记录（dtype=None → NODATA=0，由调用方按记录语义标注）"""
        total_len = len(data) + 4
        if total_len % 2:
            data += b'\x00'
            total_len += 1
        self._buffer.extend(struct.pack('>H', total_len))
        self._buffer.append(rec_type)
        self._buffer.append(dtype if dtype is not None else self.DT_NONE)
        self._buffer.extend(data)

    def _write_int16(self, rec_type: int, values: List[int]):
        """写入16位整数数组（INT2=2；STRANS/PRESENTATION 按 BITARRAY=1）"""
        dt = self._REC_DTYPE.get(rec_type, self.DT_INT2)
        self._write_record(rec_type, struct.pack(f'>{len(values)}h', *values),
                           dt)

    def _write_int32(self, rec_type: int, values: List[int]):
        """写入32位整数数组（INT4=3：XY/WIDTH 等）"""
        self._write_record(rec_type, struct.pack(f'>{len(values)}i', *values),
                           self.DT_INT4)

    def _write_real8(self, rec_type: int, values: List[float]):
        """写入64位浮点数组（REAL8=5；多值同类型必须单条记录，如 UNITS=2×REAL8）"""
        data = b''.join(self._float_to_gds8(v) for v in values)
        self._write_record(rec_type, data, self.DT_REAL8)

    def _float_to_gds8(self, value: float) -> bytes:
        """浮点 → GDS 8字节实数（Calma base-16，与 SKY130 官方字节同布局）

        布局: [sign<<7 | (exp7=真指数+64)] + 56-bit mantissa(7B 大端)。
        规范化区间 [1/16,1)（原实现 >=16 归一 + '>BBQ'[:8] 10→8 截断均为错）。
        """
        if value == 0:
            return b'\x00' * 8
        sign = 0x80 if value < 0 else 0x00
        v = abs(value)
        exp = 0
        while v >= 1.0:                 # 修正：原 >=16.0 致 mantissa 溢出 56 位
            v /= 16.0
            exp += 1
        while v < 1.0 / 16.0:
            v *= 16.0
            exp -= 1
        mantissa = int(v * 2**56)
        e7 = exp + 64                   # 7-bit 偏置指数
        if not (0 <= e7 <= 0x7F):
            raise ValueError(f"GDS real 指数越界: {value} e7={e7}")
        if not (0 <= mantissa < 2**56):
            raise ValueError(f"GDS real mantissa 越界: {value}")
        return bytes([sign | e7]) + mantissa.to_bytes(7, "big")

    def _write_string(self, rec_type: int, text: str):
        """写入字符串（ASCII=6，记录长度自定界不附加 NUL）"""
        self._write_record(rec_type,
                           text.encode('ascii', errors='replace'),
                           self.DT_ASCII)

    # ================================================================
    # 公共API
    # ================================================================
    def begin_library(self, name: str = "CCDS"):
        """开始GDS库"""
        self._write_int16(self.HEADER, [3])  # GDS版本3
        now = datetime.now()
        self._write_int16(self.BGNLIB, [
            now.year, now.month, now.day,
            now.hour, now.minute, now.second,
            now.year, now.month, now.day,
            now.hour, now.minute, now.second,
        ])
        self._write_string(self.LIBNAME, name)
        # 单位 —— 与 SKY130 官方 GDS 同款写序（KLayout/MIIS 双读一致）：
        #   REAL8#0 = µm/dbu（db_units，如 0.001µm/dbu=1nm）
        #   REAL8#1 = 米/dbu（db_units×1e-6，如 1e-9）
        self._write_real8(self.UNITS,
                          [self.db_units, self.db_units * 1e-6])

    def end_library(self):
        """结束GDS库"""
        self._write_record(self.ENDLIB, b'')

    def begin_structure(self, name: str):
        """开始一个单元结构"""
        self._write_int16(self.BGNSTR, [
            datetime.now().year, datetime.now().month, datetime.now().day,
            datetime.now().hour, datetime.now().minute, datetime.now().second,
            datetime.now().year, datetime.now().month, datetime.now().day,
            datetime.now().hour, datetime.now().minute, datetime.now().second,
        ])
        self._write_string(self.STRNAME, name[:32])
        self._struct_count += 1

    def end_structure(self):
        """结束单元结构"""
        self._write_record(self.ENDSTR, b'')

    def add_boundary(self, layer: int, points: List[Tuple[float, float]],
                     datatype: int = 0):
        """添加多边形边界"""
        self._write_record(self.BOUNDARY, b'')
        self._write_int16(self.LAYER, [layer])
        self._write_int16(self.DATATYPE, [datatype])
        coords = []
        for x, y in points:
            coords.extend([int(round(x / self.db_units)), int(round(y / self.db_units))])
        self._write_int32(self.XY, coords)
        self._write_record(self.ENDEL, b'')

    def add_rectangle(self, layer: int, x1: float, y1: float,
                      x2: float, y2: float, datatype: int = 0):
        """添加矩形"""
        self.add_boundary(layer, [(x1, y1), (x2, y1), (x2, y2), (x1, y2)],
                          datatype)

    def add_path(self, layer: int, width: float,
                 points: List[Tuple[float, float]], datatype: int = 0):
        """添加连线路径"""
        self._write_record(self.PATH, b'')
        self._write_int16(self.LAYER, [layer])
        self._write_int16(self.DATATYPE, [datatype])
        # PATHTYPE: 0=方形末端, 1=圆形, 2=扩展方形
        self._write_int16(self.PATHTYPE, [0])
        if width > 0:
            self._write_int32(self.WIDTH, [int(round(width / self.db_units))])
        coords = []
        for x, y in points:
            coords.extend([int(round(x / self.db_units)), int(round(y / self.db_units))])
        self._write_int32(self.XY, coords)
        self._write_record(self.ENDEL, b'')

    def add_cell_reference(self, cell_name: str, x: float, y: float,
                          mag: float = 1.0, angle: float = 0.0,
                          mirrored: bool = False):
        """引用另一个单元 (SREF)"""
        self._write_record(self.SREF, b'')
        self._write_string(self.SNAME, cell_name[:32])
        if mirrored or angle or mag != 1.0:
            strans = 0x8000 if mirrored else 0
            self._write_int16(self.STRANS, [strans])
        if mag != 1.0:
            self._write_real8(self.MAG, [mag])
        if angle:
            self._write_real8(self.ANGLE, [angle])
        self._write_int32(self.XY, [int(round(x / self.db_units)),
                                     int(round(y / self.db_units))])
        self._write_record(self.ENDEL, b'')

    def save(self, filepath: str):
        """保存GDS文件"""
        with open(filepath, 'wb') as f:
            f.write(bytes(self._buffer))
        size_kb = len(self._buffer) / 1024
        print(f"GDSII 已保存: {filepath} ({size_kb:.1f} KB, "
              f"{self._struct_count}个结构)")


class CCDSLayoutWriter:
    """
    CCDS版图输出器 — EDF结晶结果 → GDSII

    映射规则:
      - 层1 (M1): 金属1层 (标准单元内部连线)
      - 层2 (M2): 金属2层 (单元间水平连线)
      - 层3 (M3): 金属3层 (单元间垂直连线)
      - 层10 (PO): 多晶硅层 (晶体管栅极)
      - 层20 (RX): 有源区 (扩散层)
      - 层30 (CO): 接触孔
      - 层40 (V1): 通孔1
      - 层100 (PW): P阱
      - 层200 (NW): N阱
    """

    LAYER_M1 = 1
    LAYER_M2 = 2
    LAYER_M3 = 3
    LAYER_PO = 10
    LAYER_RX = 20
    LAYER_CO = 30
    LAYER_V1 = 40

    def __init__(self, db_unit_um: float = 0.001):
        self.db_unit = db_unit_um  # 1nm精度

    def write_layout(self, crystallization_result: Dict,
                     design_name: str = "CCDS_CHIP",
                     output_path: str = "outputs/chip.gds") -> str:
        """
        将EDF结晶结果写入GDSII文件

        Args:
            crystallization_result: EDFCrystallizationEngine.crystallize()的输出
            design_name: 芯片名称
            output_path: 输出文件路径

        Returns:
            输出文件的绝对路径
        """
        gds = GDSWriter(db_units=self.db_unit)
        cells = crystallization_result.get('cell_positions', {})
        routes = crystallization_result.get('routes', [])

        gds.begin_library(design_name)

        # 顶层结构
        gds.begin_structure(design_name)

        # 放置所有单元
        for cell_name, (x, y, orientation) in cells.items():
            angle_map = {"N": 0, "S": 180, "E": 90, "W": 270}
            angle = angle_map.get(orientation, 0)
            mirrored = orientation in ("FN", "FS", "FE", "FW")

            # 放入标准单元
            gds.add_cell_reference(cell_name, x, y, angle=angle,
                                  mirrored=mirrored)

        # 布线
        for (x1, y1), (x2, y2), layer_name in routes:
            layer_map = {"M1": self.LAYER_M1, "M2": self.LAYER_M2,
                        "M3": self.LAYER_M3}
            layer = layer_map.get(layer_name, self.LAYER_M1)
            gds.add_path(layer, 0.05, [(x1, y1), (x2, y2)])

        gds.end_structure()

        # 为标准单元创建占位结构
        for cell_name in cells:
            gds.begin_structure(cell_name)
            # 简单矩形表示
            gds.add_rectangle(self.LAYER_RX, 0, 0, 0.5, 1.0)
            gds.end_structure()

        gds.end_library()

        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        gds.save(output_path)
        return os.path.abspath(output_path)


def demo():
    """演示: 将EDF结晶结果写入GDSII"""
    from edf_solver import EDFCrystallizationEngine, SolverConfig

    print("=" * 60)
    print("  CCDS GDSII输出 — 演示")
    print("=" * 60)

    # 运行结晶
    cells = {'A': {}, 'B': {}, 'AND1': {}, 'Y': {}}
    nets = {'n1': {'ports': [('A','A'),('AND1','A')], 'criticality': 0.9},
            'n2': {'ports': [('B','B'),('AND1','B')], 'criticality': 0.9},
            'n3': {'ports': [('AND1','Y'),('Y','IN')], 'criticality': 0.9}}

    config = SolverConfig(grid_size=128, max_iter=300, verbose=False)
    engine = EDFCrystallizationEngine(config)
    result = engine.crystallize({'cells': cells, 'nets': nets})

    # 写入GDSII
    writer = CCDSLayoutWriter()
    path = writer.write_layout(result, "AND2_GATE",
                              os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'outputs', 'and2_gate.gds'))
    print(f"  GDSII已生成: {path}")


if __name__ == "__main__":
    demo()
