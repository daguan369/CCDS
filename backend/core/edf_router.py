# -*- coding: utf-8 -*-
"""
M6.53 / PR2 布线引擎：pin 连通 + 绕障 + 层分配 + via（真 P&R 第二里程碑）

对照立项方案 §三 C4 与 §四 PR2：
- 每 net 真实连通其全部 pin（旧伪布线：取首末 cell 中心拉直线、不碰 pin）
- 迷宫绕障（A* on 0.1µm 网格，obstacle = cell bbox 膨胀 + 他 net 已布金属）
- 层分配 M1 水平 / M2 垂直，拐点 VIA1（sky130 层号 M1=68 VIA1=69 M2=70）
- 几何不穿他人 cell（自 net pin cell 内 stub 豁免，电学上属本 cell 引出）

布线模型（v1，诚实边界见模块尾注释）：
  ① pin pad：每端口绝对坐标处画 M1 pad（0.2×0.2）
  ② via + M2 stub：从 pad 竖直引出到 cell 顶上方自由高度（行上布线域）
  ③ 域内连接：每 net 的 tap 集按 MST(曼哈顿) 序两两 A*；
     他 net 已布金属为障碍（同 net 段可触碰——同一电气网络无妨）

输出（供 Foundry GDS 直绘）：
    routes_phys = [{'net': str, 'm1': [(x1,y1,x2,y2)...],   # 水平段
                    'm2': [(x1,y1,x2,y2)...],   # 垂直段（含 stub）
                    'vias': [(x,y)...]}, ...]
"""

from __future__ import annotations

import heapq
import math
from typing import Dict, List, Optional, Tuple

# ---- sky130 层号（与 pdk/sky130_pdk.py 一致）----
M1 = 68
VIA1 = 69
M2 = 70

GRID = 0.1          # 布线网格 (µm)，与 site 一致
WIRE_HALF = 0.07    # 金属半宽 (µm) ≈ min_width_m1/2 = 0.07
PAD_HALF = 0.05     # pin pad 半宽（≤ min(pin 到 cell 边距)=INV Y 距右边 0.066）
VIA_HALF = 0.05     # via 半宽（同上；0.10×0.10 足以表达 M1→M2 连接）
OBST_MARGIN = 0.06  # cell 障碍膨胀（覆盖绘制外扩 ≤0.023）
STUB_RAISE = 0.50   # stub 出 cell 顶后的抬升高度（须越过障碍膨胀格：h+0.06+0.1*2）


class PR2Router:
    """PR2 布线引擎：pin 连通 + A* 绕障 + M1/M2/via。"""

    def __init__(self, cell_geom: Dict[str, Dict],   # name->{w,h,ports{abs}}
                 core: Tuple[float, float, float, float],  # x0,y0,W,H
                 grid: float = GRID):
        """
        Args:
            cell_geom: {inst: {'w':..,'h':..,
                               'ports': {pin: (x_abs, y_abs)}}}
                       （物理绝对坐标；由调用方从 PR1 表 + pdk ports 合成）
            core: 布线域 (x0, y0, W, H)（核绝对域）
        """
        self.cell_geom = cell_geom
        self.x0, self.y0, self.W, self.H = core
        self.g = grid
        self.nx = int(round(self.W / self.g))
        self.ny = int(round(self.H / self.g))
        # 障碍格：cell bbox 膨胀（两金属层都禁入，除自 net pin stub）
        self.block = set()
        for name, cg in cell_geom.items():
            self._fill_rect(self.block, cg['x0'], cg['y0'],
                            cg['x0'] + cg['w'] + OBST_MARGIN,
                            cg['y0'] + cg['h'] + OBST_MARGIN,
                            pad=1)
        # 已布他 net 金属占用 occ[layer] = set((gx,gy))
        self.occ = {M1: set(), M2: set()}

    # ------------------------------------------------------------------
    # 网格工具
    # ------------------------------------------------------------------
    def _gx(self, x: float) -> int:
        return int(round((x - self.x0) / self.g))

    def _gy(self, y: float) -> int:
        return int(round((y - self.y0) / self.g))

    def _px(self, gx: int) -> float:
        return self.x0 + gx * self.g

    def _py(self, gy: int) -> float:
        return self.y0 + gy * self.g

    def _fill_rect(self, s: set, x1, y1, x2, y2, pad: int = 0):
        gx1 = max(0, self._gx(x1) - pad)
        gx2 = min(self.nx - 1, self._gx(x2) + pad)
        gy1 = max(0, self._gy(y1) - pad)
        gy2 = min(self.ny - 1, self._gy(y2) + pad)
        for gx in range(gx1, gx2 + 1):
            for gy in range(gy1, gy2 + 1):
                s.add((gx, gy))

    def _free(self, gx: int, gy: int, lay: int) -> bool:
        if not (0 <= gx < self.nx and 0 <= gy < self.ny):
            return False
        if (gx, gy) in self.block:
            return False
        return (gx, gy) not in self.occ[lay]

    # ------------------------------------------------------------------
    # pin stub：pad(M1) + via + M2 竖段到 cell 顶上方
    # ------------------------------------------------------------------
    def make_stubs(self, nets: Dict) -> Tuple[Dict, Dict]:
        """
        为每 net 生成 stub 几何与 tap（net → 几何 + tap 列表）。

        Returns:
            (net_geom, taps)
              net_geom: {net: {'m1':[...], 'm2':[...], 'vias':[...], 'pads':[...]}}
              taps:     {net: [(tap_x, tap_y), ...]}  （升到行上自由高度）
        """
        net_geom: Dict = {}
        taps: Dict = {}
        for net, nd in nets.items():
            gm = {'m1': [], 'm2': [], 'vias': [], 'pads': []}
            tl = []
            seen = set()
            for (inst, pin) in nd['ports']:
                if (inst, pin) in seen:
                    continue          # 同 cell 同 pin 重复引用只布一次
                seen.add((inst, pin))
                cg = self.cell_geom[inst]
                px, py = cg['ports'][pin]
                pad = (px - PAD_HALF, py - PAD_HALF,
                       px + PAD_HALF, py + PAD_HALF)
                gm['pads'].append(pad)
                # stub：从 pad 顶竖直 M2 抬升到 cell 顶 + STUB_RAISE
                top = cg['y0'] + cg['h']
                tx, ty = px, top + STUB_RAISE
                gm['m2'].append((px, py, tx, ty))
                gm['vias'].append((px, py))
                tl.append((tx, ty))
            net_geom[net] = gm
            taps[net] = tl
        return net_geom, taps

    # ------------------------------------------------------------------
    # 域内 A* 连接（两层：M1 水平 / M2 垂直，拐点 via）
    # ------------------------------------------------------------------
    def _astar(self, sa: Tuple[int, int], ta: Tuple[int, int],
               home: set) -> Optional[List[Tuple[int, int, int]]]:
        """(gx,gy) sa→ta，返回 [(gx,gy,lay)...] 路径（含两端，含层）。"""
        sx, sy = sa; tx, ty = ta
        start = (sx, sy, M2)
        goal_lay = (tx, ty, M2)   # tap 端是 M2 stub——须 M2 态到达
        # home = 本 net 已布格集（同 net 可通行）
        open_h = []
        gcost = {start: 0.0}
        came: Dict = {}
        heapq.heappush(open_h, (0.0, start))
        goal = None
        closed = set()
        while open_h:
            f, st = heapq.heappop(open_h)
            if st in closed:
                continue
            closed.add(st)
            gx, gy, lay = st
            if st == goal_lay:
                goal = st
                break
            # 移动
            if lay == M1:
                moves = [(gx - 1, gy, M1), (gx + 1, gy, M1)]
            else:
                moves = [(gx, gy - 1, M2), (gx, gy + 1, M2)]
            for ngx, ngy, nlay in moves:
                if not (0 <= ngx < self.nx and 0 <= ngy < self.ny):
                    continue
                if (ngx, ngy) in self.block:
                    continue
                if (ngx, ngy) in self.occ[nlay] and \
                        (ngx, ngy) not in home:
                    continue
                # 注：不做对侧层禁入——M1/M2 立体交叉合法（层间绝缘，
                # 仅同层短路）；同层防贴由 occ pad=1 粗化保证
                ng = gcost[st] + 1.0
                if (ngx, ngy, nlay) not in gcost or \
                        ng < gcost[(ngx, ngy, nlay)]:
                    gcost[(ngx, ngy, nlay)] = ng
                    came[(ngx, ngy, nlay)] = st
                    h = abs(ngx - tx) + abs(ngy - ty)
                    heapq.heappush(open_h, (ng + h, (ngx, ngy, nlay)))
            # 同格换层 via（双向 M2<->M1；对侧层空或属 home）
            olay = M1 if lay == M2 else M2
            if (gx, gy) not in self.block and \
                    ((gx, gy) not in self.occ[olay] or (gx, gy) in home):
                ng = gcost[st] + 3.0
                nst = (gx, gy, olay)
                if nst not in gcost or ng < gcost[nst]:
                    gcost[nst] = ng
                    came[nst] = st
                    h = abs(gx - tx) + abs(gy - ty)
                    heapq.heappush(open_h, (ng + h, nst))
        if goal is None:
            return None
        # 回溯
        path = [goal]
        while path[-1] != start:
            path.append(came[path[-1]])
        path.reverse()
        return path

    # ------------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------------
    def route(self, nets: Dict,
              ) -> Tuple[List[Dict], Dict]:
        """
        逐 net 布线：stub + MST(A*) 连接全部 tap。

        Returns:
            (routes_phys, report)
              routes_phys: Foundry 直绘结构
              report: {n_nets, n_routed, failed:[...], segs, vias}
        """
        net_geom, taps = self.make_stubs(nets)
        routes_phys: List[Dict] = []
        failed: List[str] = []
        skipped: List[str] = []
        total_vias = 0
        for net, nd in nets.items():
            gm = net_geom[net]
            tl = taps[net]
            if len(tl) < 2:
                # 单 pin 悬空 net：无连接需求，不出布线几何（非失败）
                skipped.append(net)
                continue
            # 本 net 已布格（同 net 可通行）——从 stub m2 填充
            home = set()
            for (x1, y1, x2, y2) in gm['m2']:
                self._fill_rect(home, min(x1, x2), min(y1, y2),
                                max(x1, x2), max(y1, y2))
            # MST 序连接（Manhattan 距离 prim）
            order = self._mst_order(tl)
            path_pts = []  # [(gx,gy,lay)]（含每段起点——起点含 stub tap 换层 via）
            ok = True
            for a, b in zip(order, order[1:]):
                sa = (self._gx(a[0]), self._gy(a[1]))
                ta = (self._gx(b[0]), self._gy(b[1]))
                p = self._astar(sa, ta, home)
                if p is None:
                    failed.append(net)
                    ok = False
                    break
                if path_pts and path_pts[-1] == p[0]:
                    path_pts.extend(p[1:])
                else:
                    path_pts.extend(p)
            if not ok:
                continue
            # 路径 → 几何（合并共线）
            segs, vias = self._path_to_geo(gm, path_pts)
            # 登记他 net 障碍（本 net 段；pad=1 粗化：禁入 ≥ 线宽 0.14 + 间隙
            # 0.1µm → 不同 net 平行段几何不相交（网格 0.1 < 线宽 0.14 的关键修正））
            for lay, rects in (('m1', segs['m1']), ('m2', segs['m2'])):
                lnum = M1 if lay == 'm1' else M2
                for (x1, y1, x2, y2) in rects:
                    self._fill_rect(self.occ[lnum],
                                    min(x1, x2), min(y1, y2),
                                    max(x1, x2), max(y1, y2), pad=1)
            for (vx, vy) in vias:
                for lnum in (M1, M2):
                    self._fill_rect(self.occ[lnum], vx - self.g, vy - self.g,
                                    vx + self.g, vy + self.g, pad=1)
            total_vias += len(vias)
            routes_phys.append({'net': net, **segs, 'vias': vias,
                                'pads': gm['pads']})
        report = {'n_nets': len(nets), 'n_routed': len(routes_phys),
                  'failed': failed, 'skipped': skipped, 'vias': total_vias}
        return routes_phys, report

    @staticmethod
    def _mst_order(tl: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        """按 Manhattan 距离 Prim 求访问序（保持 tap 起点）。"""
        if len(tl) <= 2:
            return tl
        n = len(tl)
        in_mst = {0}
        order = [tl[0]]
        while len(in_mst) < n:
            best = None
            for i in in_mst:
                for j in range(n):
                    if j in in_mst:
                        continue
                    d = abs(tl[i][0] - tl[j][0]) + abs(tl[i][1] - tl[j][1])
                    if best is None or d < best[0]:
                        best = (d, j)
            in_mst.add(best[1])
            order.append(tl[best[1]])
        return order

    def _path_to_geo(self, gm: Dict, pts: List[Tuple[int, int, int]],
                     ) -> Tuple[Dict, List[Tuple[float, float]]]:
        """路径格点对 → 逐段几何（端点相接合并）+ 拐点 via（并入 stub）。"""
        segs = {'m1': list(gm['m1']), 'm2': list(gm['m2'])}
        vias = list(gm['vias'])
        # 相邻点对：同 lay 共线延长/断向新段；换层同格记 via
        def key(lay): return 'm1' if lay == M1 else 'm2'

        def add_seg(lay: int, a: Tuple[int, int], b: Tuple[int, int]):
            """加段；与末段共线相接则延长（逐格路径合并为长段）。"""
            x1, y1 = self._px(a[0]), self._py(a[1])
            x2, y2 = self._px(b[0]), self._py(b[1])
            k = key(lay)
            lst = segs[k]
            if lst:
                px1, py1, px2, py2 = lst[-1]
                if abs(px2 - x1) < 1e-9 and abs(py2 - y1) < 1e-9:
                    if abs(py2 - py1) < 1e-9 and abs(y2 - y1) < 1e-9:
                        lst[-1] = (px1, py1, x2, y2)   # 水平共线延长
                        return
                    if abs(px2 - px1) < 1e-9 and abs(x2 - x1) < 1e-9:
                        lst[-1] = (px1, py1, x2, y2)   # 垂直共线延长
                        return
            segs[k].append((x1, y1, x2, y2))

        for i in range(len(pts) - 1):
            gx1, gy1, l1 = pts[i]
            gx2, gy2, l2 = pts[i + 1]
            if (gx1, gy1) == (gx2, gy2):
                if l1 != l2:
                    vias.append((self._px(gx1), self._py(gy1)))  # 同格换层
                continue            # 同点（跨段衔接）无几何
            if l1 == l2:
                add_seg(l1, (gx1, gy1), (gx2, gy2))
        return segs, vias


def build_cell_geom(phys: Dict[str, Tuple[float, float, str]],
                    cell_types: Dict[str, str],
                    port_tables: Dict[str, Dict],
                    ) -> Dict[str, Dict]:
    """合成 {inst: {x0,y0,w,h,ports:{pin:(abs_x,abs_y)}}}。

    Args:
        phys: PR1 物理坐标 {inst:(x,y,o)}
        cell_types: {inst: 逻辑类型}
        port_tables: {结构名: {'_w':..,'_h':.., pin:(rel_x, rel_y)}}（pdk 真值源）
    """
    from edf_placer import LOGIC_TO_STRUCT as _L2S    # noqa: PLC0415
    out = {}
    for inst, (x, y, o) in phys.items():
        ltype = cell_types[inst]
        struct = _L2S.get(ltype, 'CUSTOM')
        pt = port_tables[struct]
        w = pt['_w']; h = pt['_h']
        ports = {}
        for pin, val in pt.items():
            if pin.startswith('_'):
                continue
            rx, ry = val
            # I/O buffer 逻辑：INPUT 的信号端=输出 Y；OUTPUT 的信号端=输入 A
            if ltype in ('INPUT', 'OUTPUT'):
                if pin != ('Y' if ltype == 'INPUT' else 'A'):
                    continue
            ports[pin] = (x + rx, y + ry)
        out[inst] = {'x0': x, 'y0': y, 'w': w, 'h': h, 'ports': ports}
    return out


def _rel_tables() -> Dict[str, Dict]:
    """结构端口相对坐标真值源（pdk 生成器实测；含 _w/_h）。"""
    import os as _os, sys as _sys                       # noqa: PLC0415
    _root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    from pdk.sky130_pdk import Sky130DesignRules, Sky130StdCell  # noqa
    _cell = Sky130StdCell(Sky130DesignRules())
    out = {}
    for struct, fn in (('INV_X1', 'generate_inv'),
                       ('NAND2_X1', 'generate_nand2'),
                       ('AND2_X1', 'generate_and2'),
                       ('DFF_X1', 'generate_dff')):
        d = getattr(_cell, fn)(struct)
        out[struct] = {'_w': d['width'], '_h': d['height']}
        for pin, p in d['ports'].items():
            out[struct][pin] = (p['x'], p['y'])
    return out


def route_design(nl: Dict, phys: Dict[str, Tuple[float, float, str]],
                 cell_types: Dict[str, str],
                 core: Tuple[float, float, float, float],
                 ) -> Tuple[List[Dict], Dict]:
    """高层入口：netlist + PR1 物理 → PR2 布线（供 run_foundry / 裁决复用）。

    Args:
        nl: EDF netlist（nets[name]['ports']=[(cell,pin),...]）
        phys: PR1 物理坐标
        cell_types: {inst: 逻辑类型}
        core: (x0, y0, W, H) 布线域
    """
    import copy                                   # noqa: PLC0415
    rel = _rel_tables()
    cg = build_cell_geom(phys, cell_types, rel)
    nets = copy.deepcopy(nl['nets'])
    for nd in nets.values():
        for i, (inst, pin) in enumerate(nd['ports']):
            if inst not in cg:
                continue          # 无物理实例（结构缺失被 PR1 如实丢弃）
            if pin not in cg[inst]['ports']:
                # 结构物理 pin 名兜底：I/O 已映射，逻辑门 pin 名应已语义化
                avail = list(cg[inst]['ports'])
                if avail:
                    nd['ports'][i] = (inst, avail[0])
    r = PR2Router(cg, core)
    return r.route(nets)
