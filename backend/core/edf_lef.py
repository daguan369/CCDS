"""CCDS 标准单元 LEF 抽象 writer（M6.48 引擎路线 M3a）

为 CCDS 自研 SKY130 风格标准单元库生成 LEF 抽象（MACRO/SIZE/PIN 方向），
尺寸与真实 GDS（Sky130CellLayoutGenerator 生成参数）**同源一致**，PIN
语义与门级网表（edf_verilog_parser 的 Y/A/B/Q/CLK/D）**同表一致**——
LEF/DEF/GDS 三方口径统一，是 OpenROAD 消费 DEF 的前置门槛。

裁决口径（MIIS 侧 verify 工具）：
  LEF SIZE == KLayout 读 cells GDS 的 bbox 宽（逐 cell 一致）
  LEF PIN 方向与门级端口表一致
"""
from __future__ import annotations

import os
from typing import Dict, List, Tuple

# 单元高度（µm，Sky130 HD 标准）——与 GDS 生成器 CELL_HEIGHT 同源
CELL_HEIGHT_UM = 2.72

# 单元 → (宽度µm, [ (pin名, 方向), ... ]) —— 宽度与 Sky130CellLayoutGenerator
# 的 _gen_*(name, width) 实参逐项一致（INV_X1 0.92 … DFF_X1 4.60）
CELLS: Dict[str, Tuple[float, List[Tuple[str, str]]]] = {
    "INV_X1":   (0.92, [("Y", "OUTPUT"), ("A", "INPUT")]),
    "INV_X2":   (1.38, [("Y", "OUTPUT"), ("A", "INPUT")]),
    "INV_X4":   (2.30, [("Y", "OUTPUT"), ("A", "INPUT")]),
    "NAND2_X1": (0.92, [("Y", "OUTPUT"), ("A", "INPUT"), ("B", "INPUT")]),
    "NOR2_X1":  (0.92, [("Y", "OUTPUT"), ("A", "INPUT"), ("B", "INPUT")]),
    "AND2_X1":  (1.84, [("Y", "OUTPUT"), ("A", "INPUT"), ("B", "INPUT")]),
    "OR2_X1":   (1.84, [("Y", "OUTPUT"), ("A", "INPUT"), ("B", "INPUT")]),
    "XOR2_X1":  (2.76, [("Y", "OUTPUT"), ("A", "INPUT"), ("B", "INPUT")]),
    "DFF_X1":   (4.60, [("Q", "OUTPUT"), ("CLK", "INPUT"), ("D", "INPUT")]),
    "BUF_X1":   (1.84, [("Y", "OUTPUT"), ("A", "INPUT")]),
    "FILL_1":   (0.46, []),
    "FILL_2":   (0.92, []),
}


def cell_size_um(name: str) -> Tuple[float, float]:
    """单元抽象尺寸（µm）——真实 GDS 生成参数同源。"""
    w = CELLS[name][0]
    return w, CELL_HEIGHT_UM


def write_lef_text(sizes: Dict[str, Tuple[float, float]] | None = None
                   ) -> str:
    """生成标准单元库 LEF 文本（MACRO 头级抽象：SIZE/CLASS/PIN 方向）。

    sizes: 可选几何校准覆盖 {name: (w_um, h_um)} —— 供外部裁决器
    （MIIS+KLayout）以真实 GDS bbox 校准，使 LEF SIZE 与流片几何一致；
    缺省用名义尺寸（site/行定义）。名义 vs 几何差如实注记不掩盖。
    """
    src = sizes or {}
    out: list[str] = [
        "# CCDS Sky130-style standard-cell library (LEF abstraction, M6.48)",
        "# Unit: MICRONS · 与真实 GDS(Sky130CellLayoutGenerator)尺寸同源",
        "# 名义 SIZE=行定义(2.72)；几何校准见 ccds_sky130_cells.geo.lef",
        "VERSION 5.8 ;",
        "BUSBITCHARS \"[]\" ;",
        "DIVIDERCHAR \"/\" ;",
        "",
    ]
    for name in sorted(CELLS):
        w, h = (src.get(name) or cell_size_um(name))
        pins = CELLS[name][1]
        out += [
            f"MACRO {name}",
            f"  CLASS CORE ;",
            f"  ORIGIN 0 0 ;",
            f"  FOREIGN {name} 0 0 ;",
            f"  SIZE {w:.3f} BY {h:.3f} ;",
            f"  SYMMETRY X Y ;",
            f"  SITE core ;",
        ]
        for pin, direction in pins:
            out += [
                f"  PIN {pin}",
                f"    DIRECTION {direction} ;",
                f"    USE SIGNAL ;",
                f"    PORT",
                f"      LAYER M1 ;",
                f"      RECT 0 0 0 0 ;",
                f"    END",
                f"  END {pin}",
            ]
        out += [f"END {name}", ""]
    return "\n".join(out)


def write_lef(filepath: str | os.PathLike = None,
              sizes: Dict[str, Tuple[float, float]] | None = None) -> str:
    """写 LEF 文件；sizes=几何校准覆盖（见 write_lef_text）。"""
    import sys
    if filepath is None:
        # 工作区相对：backend/core → 上两级 = 项目根
        root = os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))))
        filepath = os.path.join(root, "outputs", "cells",
                                "ccds_sky130_cells.lef")
    p = os.fspath(filepath)
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(write_lef_text(sizes))
    return p


def write_foundry_lef_text(port_r: float = 0.06) -> tuple[str, dict]:
    """Foundry 布局配套 LEF（M6.50 M5）：PIN 带真实 PORT 几何。

    端口坐标取自 pdk Sky130StdCell.generate_* 返回的 ports{x,y,layer}，
    与 Foundry GDS 中实际绘制的端口图形同源——OpenROAD pin-access
    所需的几何信息。返回 (lef文本, 端口统计)。
    """
    import os as _os, sys as _sys
    root = _os.path.dirname(_os.path.dirname(_os.path.dirname(
        _os.path.abspath(__file__))))
    if root not in _sys.path:
        _sys.path.insert(0, root)
    backend = _os.path.join(root, "backend")
    if backend not in _sys.path:
        _sys.path.insert(0, backend)          # pdk 包在 backend/ 下
    from pdk.sky130_pdk import Sky130DesignRules, Sky130StdCell  # noqa: PLC0415

    lib = Sky130StdCell(Sky130DesignRules())
    gens = {'INV_X1': lib.generate_inv, 'NAND2_X1': lib.generate_nand2,
            'AND2_X1': lib.generate_and2, 'DFF_X1': lib.generate_dff}
    DIR = {'input': 'INPUT', 'output': 'OUTPUT',
           'power': 'POWER', 'ground': 'GROUND'}
    stats: dict[str, int] = {}
    out = [
        "# CCDS Sky130-style Foundry 配套标准单元 LEF (M6.50 M5)",
        "# PIN 带真实 PORT 几何（与 Foundry GDS 端口图形同源）",
        "# Unit: MICRONS",
        "VERSION 5.8 ;",
        "BUSBITCHARS \"[]\" ;",
        "DIVIDERCHAR \"/\" ;",
        "",
    ]
    for name in sorted(gens):
        cell = gens[name](name)
        w, h = cell['width'], cell['height']
        pins = cell.get('ports', {})
        out += [
            f"MACRO {name}",
            f"  CLASS CORE ;",
            f"  ORIGIN 0 0 ;",
            f"  FOREIGN {name} 0 0 ;",
            f"  SIZE {w:.3f} BY {h:.3f} ;",
            f"  SYMMETRY X Y ;",
            f"  SITE core ;",
        ]
        for pin, p in sorted(pins.items()):
            direction = DIR.get(p.get('type', ''), 'INPUT')
            x, y = p['x'], p['y']
            out += [
                f"  PIN {pin}",
                f"    DIRECTION {direction} ;",
                f"    USE SIGNAL ;",
                f"    PORT",
                f"      LAYER M1 ;",
                f"      RECT {x-port_r:.3f} {y-port_r:.3f} "
                f"{x+port_r:.3f} {y+port_r:.3f} ;",
                f"    END",
                f"  END {pin}",
            ]
            stats[f"{name}.{pin}"] = 1
        out += [f"END {name}", ""]
    return "\n".join(out), stats


def write_foundry_lef(filepath: str | os.PathLike = None) -> str:
    """写 Foundry 配套 LEF；缺省 → outputs/cells/ccds_sky130_foundry.lef"""
    import os as _os
    if filepath is None:
        root = _os.path.dirname(_os.path.dirname(_os.path.dirname(
            _os.path.abspath(__file__))))
        filepath = _os.path.join(root, "outputs", "cells",
                                 "ccds_sky130_foundry.lef")
    p = _os.fspath(filepath)
    _os.makedirs(_os.path.dirname(p) or ".", exist_ok=True)
    txt, _ = write_foundry_lef_text()
    with open(p, "w", encoding="utf-8") as f:
        f.write(txt)
    return p


def demo() -> str:
    p = write_lef()
    print(f"LEF: {p} ({os.path.getsize(p)}B, {len(CELLS)} MACRO)")
    p2 = write_foundry_lef()
    print(f"Foundry LEF: {p2} ({os.path.getsize(p2)}B)")
    return p


if __name__ == "__main__":
    demo()
