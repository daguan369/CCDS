"""
单元库桥接层 — Cell Library Bridge
===================================
连接CCDS内部门类型与SkyWater真实标准单元库。

核心类:
  CellLibraryBridge: 统一接口, 加载任何单元库(CCDS自研/SkyWater)
  → solver查询延迟/电容/驱动
  → parser查询单元尺寸
  → GDS writer查询单元版图
"""
import sys, os, json
from typing import Dict, List, Optional, Tuple
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pdk'))

from edf_stdcell import CellSpec, StdCellLibrary
from edf_sky130_lib import SkywaterCellLibrary, GATE_TYPE_MAP as SKY130_GATE_MAP, SKY130_TO_CCDS


class CellLibraryBridge:
    """
    单元库桥接 — 统一接口
    
    使用方式:
      bridge = CellLibraryBridge('sky130')         # 使用SkyWater真实单元
      bridge = CellLibraryBridge('ccds')           # 使用CCDS自研单元
      bridge = CellLibraryBridge('conservative')   # 保守包络=自研×1.2悲观
      
      delay_rise, delay_fall = bridge.get_delay_tables('NAND2', 1)
      width, height = bridge.get_cell_size('DFF', 2)
      sky_name = bridge.to_sky130_name('INV_X4')
    """
    
    def __init__(self, library: str = 'sky130'):
        self.library_name = library
        self.ccds_lib = None    # CCDS自研单元库
        self.sky130_lib = None  # SkyWater真实单元库
        self.pessimism = 1.0    # 悲观因子
        
        if library == 'sky130':
            self.sky130_lib = SkywaterCellLibrary()
            self.ccds_lib = StdCellLibrary('SVT')  # 用于fallback
        elif library == 'ccds':
            self.ccds_lib = StdCellLibrary('SVT')
        elif library == 'conservative':
            self.ccds_lib = StdCellLibrary('SVT')
            self.pessimism = 1.2
        else:
            self.ccds_lib = StdCellLibrary('SVT')
    
    def get_cell(self, ccds_type: str, drive: int = 1) -> Optional[CellSpec]:
        """获取单元规格"""
        name = f"{ccds_type}_X{drive}"
        
        # 优先从Sky130库取
        if self.sky130_lib:
            cell = self.sky130_lib.get_cell(ccds_type, drive)
            if cell:
                return cell
        
        # Fallback到CCDS库
        if self.ccds_lib:
            return self.ccds_lib.cells.get(name)
        
        return None
    
    def get_cell_size(self, ccds_type: str, drive: int = 1) -> Tuple[float, float]:
        """获取单元尺寸 (width, height) μm"""
        cell = self.get_cell(ccds_type, drive)
        if cell:
            return cell.width, cell.height
        # 默认值
        return 0.46, 2.72  # SkyWater最小site
    
    def get_delay_tables(self, ccds_type: str, drive: int = 1) -> Tuple[List, List]:
        """获取NLDM延迟表 (rise, fall) ps"""
        cell = self.get_cell(ccds_type, drive)
        if cell:
            rise = cell.delay_rise_table or [25] * 7
            fall = cell.delay_fall_table or [22] * 7
            # 应用悲观因子
            if self.pessimism != 1.0:
                rise = [round(v * self.pessimism, 1) for v in rise]
                fall = [round(v * self.pessimism, 1) for v in fall]
            return rise, fall
        return [50] * 7, [45] * 7
    
    def get_gate_delay(self, ccds_type: str, drive: int = 1) -> float:
        """获取典型门延迟 ps"""
        cell = self.get_cell(ccds_type, drive)
        if cell and cell.delay_rise_table:
            return cell.delay_rise_table[0] * self.pessimism
        return 50.0
    
    def get_pin_cap(self, ccds_type: str, drive: int = 1) -> float:
        """获取输入电容 fF"""
        cell = self.get_cell(ccds_type, drive)
        if cell:
            return cell.pin_cap * self.pessimism
        return 2.0
    
    def get_drive_resistance(self, ccds_type: str, drive: int = 1) -> float:
        """获取输出驱动电阻 Ω"""
        cell = self.get_cell(ccds_type, drive)
        if cell:
            # 驱动强度越大, 电阻越小
            base_r = 2000 / drive
            return base_r * self.pessimism
        return 2000
    
    def get_leakage(self, ccds_type: str, drive: int = 1) -> float:
        """获取漏电流 μW"""
        cell = self.get_cell(ccds_type, drive)
        if cell:
            return cell.leakage
        return 0.1
    
    def to_sky130_name(self, ccds_name: str) -> str:
        """CCDS名称 → SkyWater名称"""
        # 解析: NAND2_X1 → (NAND2, 1)
        if '_X' in ccds_name:
            parts = ccds_name.rsplit('_X', 1)
            ccds_type = parts[0]
            drive = int(parts[1]) if parts[1].isdigit() else 1
        else:
            ccds_type = ccds_name
            drive = 1
        
        sky_type = SKY130_GATE_MAP.get(ccds_type.upper(), 'inv')
        return f"sky130_fd_sc_hd__{sky_type}_{drive}"
    
    def to_ccds_name(self, sky130_name: str) -> str:
        """SkyWater名称 → CCDS名称"""
        name = sky130_name.replace("sky130_fd_sc_hd__", "")
        parts = name.rsplit('_', 1)
        if len(parts) == 2 and parts[1].isdigit():
            sky_type = parts[0]
            drive = parts[1]
            # 使用正确的反向映射
            ccds_type = SKY130_TO_CCDS.get(sky_type, sky_type.upper())
            return f"{ccds_type}_X{drive}"
        return SKY130_TO_CCDS.get(sky130_name, sky130_name.upper())
    
    def get_all_delay_data(self) -> dict:
        """获取所有延迟数据 (供solver使用)"""
        data = {'CELL_DELAY': {}, 'CELL_CIN': {}, 'CELL_ROUT': {}}
        
        cell_types = [
            ('INV', 1), ('NAND2', 1), ('NOR2', 1),
            ('AND2', 1), ('OR2', 1), ('XOR2', 1),
            ('MUX2', 1), ('DFF', 1), ('BUF', 1),
            ('INPUT', 1), ('OUTPUT', 1), ('CUSTOM', 1),
        ]
        
        for ccds_type, drive in cell_types:
            base_type = ccds_type
            if ccds_type in ('INPUT', 'OUTPUT'):
                base_type = 'INV' if ccds_type == 'INPUT' else 'BUF'
            
            data['CELL_DELAY'][ccds_type] = self.get_gate_delay(base_type, drive)
            data['CELL_CIN'][ccds_type] = self.get_pin_cap(base_type, drive)
            data['CELL_ROUT'][ccds_type] = self.get_drive_resistance(base_type, drive)
        
        return data
    
    def get_stats(self) -> dict:
        """统计信息"""
        sky_stats = self.sky130_lib.get_stats() if self.sky130_lib else {}
        ccds_stats = self.ccds_lib.get_stats() if self.ccds_lib else {}
        
        return {
            'library': self.library_name,
            'pessimism': self.pessimism,
            'sky130_cells': sky_stats.get('total_cells', 0),
            'ccds_cells': ccds_stats.get('total_cells', 0),
            'using': 'sky130_fd_sc_hd' if self.sky130_lib else 'ccds_internal',
        }


def demo():
    """演示单元库桥接"""
    print('=' * 60)
    print('  CCDS 单元库桥接层')
    print('=' * 60)
    
    for lib_name in ['sky130', 'ccds', 'conservative']:
        bridge = CellLibraryBridge(lib_name)
        stats = bridge.get_stats()
        print(f'\n  [{lib_name}] 单元数: {stats["sky130_cells"] or stats["ccds_cells"]}')
        print(f'  悲观因子: {stats["pessimism"]}')
        
        for ccds_type, drive in [('NAND2', 1), ('INV', 4), ('DFF', 2)]:
            w, h = bridge.get_cell_size(ccds_type, drive)
            d = bridge.get_gate_delay(ccds_type, drive)
            sky_name = bridge.to_sky130_name(f'{ccds_type}_X{drive}')
            ccds_back = bridge.to_ccds_name(sky_name)
            print(f'    {ccds_type}_X{drive}: {w:.2f}×{h:.2f}μm, '
                  f'delay={d:.0f}ps, sky={sky_name}, back={ccds_back} '
                  f'{"✅" if ccds_back == f"{ccds_type}_X{drive}" else "❌"}')
    
    # 导出延迟数据
    bridge = CellLibraryBridge('sky130')
    delay_data = bridge.get_all_delay_data()
    print(f'\n  solver延迟参数:')
    for k in ['CELL_DELAY', 'CELL_CIN', 'CELL_ROUT']:
        print(f'    {k}: {dict(list(delay_data[k].items())[:5])}...')
    
    print(f'\n  名称映射验证:')
    test_names = ['INV_X1', 'NAND2_X4', 'DFF_X2', 'XOR2_X2', 'AND2_X1']
    for name in test_names:
        sky = bridge.to_sky130_name(name)
        back = bridge.to_ccds_name(sky)
        ok = '✅' if back == name else '❌'
        print(f'    {name} → {sky} → {back} {ok}')


if __name__ == '__main__':
    demo()
