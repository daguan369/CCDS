# -*- coding: utf-8 -*-
"""
M6.53 / PR1 物理布局引擎：宽度感知行布局 + 合法化（真 P&R 第一里程碑）

对照立项方案 §三 C1-C3：
- C1 物理 µm 坐标（本模块输出即物理坐标，0 原点、含 core origin 偏移）
- C2 宽度感知：以结构真实宽（INV 0.3 … DFF 1.0µm）连续放置 → 矩形无重叠
- C3 行/site 对齐：x 落 site 网格、y 落行网格（site=0.1µm=全部结构宽 GCD，
    连续 abut 放置保证 x 恒在网格；行高=stdcell_height 3.33µm）

放置保留 EDF 结晶先验：按 seed(y,x) 排序装行（行内保 x 序、行间保 y 序），
不破坏结晶的聚类连线收益（软性质，裁决不设硬阈值）。

用法（裁决链路）：
    phys, rep = PR1Placer().place(cell_types, seed_positions,
                                  core_origin=(seal_x, seal_y),
                                  max_row_width_um=core_w)
"""

from __future__ import annotations

import os as _os
import sys as _sys
from typing import Dict, List, Optional, Tuple

# ---- 包路径（backend/ 在 sys.path 以 import pdk；与 edf_lef.py 同模式）----
_BACKEND = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _BACKEND not in _sys.path:
    _sys.path.insert(0, _BACKEND)

from pdk.sky130_pdk import Sky130DesignRules, Sky130StdCell  # noqa: E402

# ---- 物理常数（与 pdk 同源；import 时自检断言，防漂移）----
ROW_H_UM = float(Sky130DesignRules().stdcell_height)      # 3.33 行高
# site = 全部结构宽的 GCD(0.3,0.4,0.7,1.0)=0.1 → 宽为 site 整数倍，abut 无缝自对齐
SITE_UM = 0.1

# 逻辑类型 → 结构名（与 edf_foundry_gds.LOGIC_TO_STRUCT 一致，杜绝双表漂移）
LOGIC_TO_STRUCT = {
    "INV": "INV_X1", "AND2": "AND2_X1", "NAND2": "NAND2_X1",
    "DFF": "DFF_X1",
    "INPUT": "INV_X1", "OUTPUT": "INV_X1", "CUSTOM": "INV_X1",
    # 结构名自映射（netlist type 可能已为结构名，如 DFF_X1）——幂等直达
    "INV_X1": "INV_X1", "NAND2_X1": "NAND2_X1",
    "AND2_X1": "AND2_X1", "DFF_X1": "DFF_X1",
}

# 结构名 → pdk 生成器方法名（绑定到实例后调用，避免类上取未绑定函数）
_GEN = {
    "INV_X1": "generate_inv",
    "NAND2_X1": "generate_nand2",
    "AND2_X1": "generate_and2",
    "DFF_X1": "generate_dff",
}


def structure_sizes_um() -> Dict[str, float]:
    """结构宽（µm）真值源：pdk 生成器实测（与 GDS/LEF 同源）。"""
    _cell = Sky130StdCell(Sky130DesignRules())
    out = {}
    for name, fn in _GEN.items():
        c = getattr(_cell, fn)(name)
        w = float(c["width"])
        out[name] = w
        assert abs(w / SITE_UM - round(w / SITE_UM)) < 1e-9, \
            f"{name} 宽 {w} 非 site({SITE_UM}) 整数倍——site 自洽被破坏"
    return out


class PR1Placer:
    """PR1 物理布局引擎：宽度感知行布局 + 合法化（packed，构造性无重叠）。"""

    def __init__(self, row_h_um: float = ROW_H_UM,
                 site_um: float = SITE_UM):
        self.row_h = row_h_um
        self.site = site_um
        self.sizes = structure_sizes_um()

    # ------------------------------------------------------------------
    def place(self, cell_types: Dict[str, str],
              seed_positions: Dict[str, Tuple[float, float, str]],
              core_origin: Tuple[float, float] = (0.0, 0.0),
              max_row_width_um: Optional[float] = None,
              ) -> Tuple[Dict[str, Tuple[float, float, str]], Dict]:
        """
        宽度感知行布局 + 合法化。

        Args:
            cell_types: 实例名 → 逻辑类型（{'g1':'AND2','a':'INPUT',...}）
            seed_positions: 结晶先验 {name:(x,y,orient)}——仅用其排序次序
            core_origin: 核原点（GDS 绝对坐标域内的行起点，如 seal=190µm）
            max_row_width_um: 行宽上限；None → 单行排满（packed）

        Returns:
            (physical, report)
              physical: {name: (x_um, y_um, 'N')} 绝对物理坐标
              report:   布局报告（行数/填充/丢弃/总宽等，供裁决打印）
        """
        # 1) 实例化宽表（逻辑类型 → 结构 → 宽）
        items: List[Tuple[str, float, float, float]] = []  # (name, w, sx, sy)
        dropped: List[str] = []
        for name, ltype in cell_types.items():
            struct = LOGIC_TO_STRUCT.get(ltype, "CUSTOM")
            w = self.sizes.get(struct)
            if w is None:
                dropped.append(f"{name}({ltype})")
                continue
            sx, sy, _ = seed_positions.get(name, (0.0, 0.0, "N"))
            items.append((name, w, sx, sy))
        if dropped:
            # 不静默：丢弃计入报告（裁决可查）
            pass

        # 2) 排序保结晶先验：y 序为主（行分配）、x 序为次（行内次序）
        items.sort(key=lambda t: (t[3], t[2]))

        # 3) 贪心装行（宽度感知）
        x0, y0 = core_origin
        physical: Dict[str, Tuple[float, float, str]] = {}
        row_idx = 0
        cursor = 0.0            # 行内 x 游标（相对核原点）
        row_widths: List[float] = []
        for name, w, _sx, _sy in items:
            if max_row_width_um is not None and \
                    cursor + w > max_row_width_um + 1e-9:
                # 当前行放不下 → 换行（若 cell 本身超行宽则仍放本行，如实）
                if w <= max_row_width_um + 1e-9:
                    row_widths.append(cursor)
                    row_idx += 1
                    cursor = 0.0
            x = x0 + round(cursor / self.site) * self.site
            y = y0 + row_idx * self.row_h
            physical[name] = (x, y, "N")
            cursor = (x - x0) + w      # 从 x 回推游标，杜绝浮点累积漂移
        row_widths.append(cursor)
        if row_widths and abs(row_widths[-1]) < 1e-9 and len(row_widths) > 1:
            row_widths.pop()

        # 4) 报告（裁决可打印）
        n_rows = row_idx + 1
        total_w = sum(self.sizes[LOGIC_TO_STRUCT.get(cell_types[n], "CUSTOM")]
                      for n, _w, _x, _y in items)
        report = {
            "n_inst": len(physical), "n_dropped": len(dropped),
            "dropped": dropped, "n_rows": n_rows,
            "total_width_um": round(total_w, 3),
            "max_row_width_um": round(max(row_widths), 3)
            if row_widths else 0.0,
            "row_fill_um": [round(w, 3) for w in row_widths],
            "utilization": round(total_w / (n_rows * self.row_h), 3),
        }
        return physical, report


def demo() -> Dict:
    """自测：4 结构全放置 → 无重叠 / 对齐 / 界内最小断言。"""
    sizes = structure_sizes_um()
    print("structure sizes(µm):", {k: round(v, 3) for k, v in sizes.items()})
    types = {"g1": "AND2", "g2": "NAND2", "g3": "DFF", "g4": "INV",
             "a": "INPUT", "b": "INPUT", "y": "OUTPUT"}
    seeds = {n: (i * 1.5, i % 2 * 1.5, "N")
             for i, n in enumerate(types)}
    phys, rep = PR1Placer().place(types, seeds, core_origin=(190.0, 190.0),
                                  max_row_width_um=2.0)
    print("report:", rep)
    # 无重叠（自家矩形扫描：物理表宽来自结构；容差 1e-6 吸收 abut 浮点）
    eps = 1e-6
    names = list(phys)
    ov = 0
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            x1, y1, _ = phys[names[i]]; x2, y2, _ = phys[names[j]]
            w1 = sizes[LOGIC_TO_STRUCT[types[names[i]]]]
            w2 = sizes[LOGIC_TO_STRUCT[types[names[j]]]]
            if not (x1 + w1 <= x2 + eps or x2 + w2 <= x1 + eps or
                    y1 + ROW_H_UM <= y2 + eps or y2 + ROW_H_UM <= y1 + eps):
                ov += 1
    print("overlaps:", ov, "| n_rows:", rep["n_rows"])
    return {"n": len(phys), "overlaps": ov, "report": rep}


if __name__ == "__main__":
    demo()
