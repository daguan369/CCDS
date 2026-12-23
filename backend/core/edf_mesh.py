"""
CCDS EDF自适应网格生成器

根据EDF梯度自动细化网格，用于FinFET约束下的版图离散化。
支持八叉树(3D)和四叉树(2D)自适应细分。
"""
import numpy as np
from typing import Tuple, List, Optional
from dataclasses import dataclass


@dataclass
class MeshConfig:
    """网格配置"""
    max_depth: int = 6            # 最大细分级数
    gradient_threshold: float = 0.1  # EDF梯度细分阈值
    min_cell_size: float = 0.01   # 最小网格单元 (um)
    fin_pitch: float = 0.027      # FinFET鳍片间距 (um, 7nm)
    fin_direction: str = "vertical"  # 鳍片方向


class QuadtreeNode:
    """四叉树节点"""
    def __init__(self, x: float, y: float, w: float, h: float, depth: int = 0):
        self.x, self.y = x, y
        self.w, self.h = w, h
        self.depth = depth
        self.children: List['QuadtreeNode'] = []
        self.is_leaf = True
        self.edf_value: float = 0.0
        self.edf_gradient: float = 0.0
        # 材料属性 (FinFET)
        self.num_fins: int = 0
        self.vt_type: str = "RVT"

    def subdivide(self):
        """细分为4个子节点"""
        if not self.is_leaf:
            return
        hw, hh = self.w / 2, self.h / 2
        self.children = [
            QuadtreeNode(self.x, self.y, hw, hh, self.depth + 1),
            QuadtreeNode(self.x + hw, self.y, hw, hh, self.depth + 1),
            QuadtreeNode(self.x, self.y + hh, hw, hh, self.depth + 1),
            QuadtreeNode(self.x + hw, self.y + hh, hw, hh, self.depth + 1),
        ]
        self.is_leaf = False

    def get_leaves(self) -> List['QuadtreeNode']:
        """获取所有叶节点"""
        if self.is_leaf:
            return [self]
        leaves = []
        for child in self.children:
            leaves.extend(child.get_leaves())
        return leaves


class EDFMeshGenerator:
    """EDF驱动自适应网格生成器

    用于:
      1. 将连续EDF场离散化为版图网格
      2. FinFET约束编码为网格各向异性
      3. 标准单元布局的像素化表示
    """

    def __init__(self, config: MeshConfig = None):
        self.cfg = config or MeshConfig()

    def generate_quadtree(self, edf_field: np.ndarray,
                         region: Tuple[float, float, float, float]
                         ) -> QuadtreeNode:
        """
        从EDF场生成自适应四叉树网格

        Args:
            edf_field: EDF场 (2D numpy array)
            region: (x_min, y_min, x_max, y_max) 物理区域 (um)

        Returns:
            四叉树根节点
        """
        x0, y0, x1, y1 = region
        root = QuadtreeNode(x0, y0, x1 - x0, y1 - y0)

        self._refine_recursive(root, edf_field, region)
        return root

    def _refine_recursive(self, node: QuadtreeNode,
                          edf_field: np.ndarray,
                          region: Tuple[float, float, float, float]):
        """递归细化"""
        if node.depth >= self.cfg.max_depth:
            return

        # 计算当前节点区域的EDF梯度
        grad = self._compute_local_gradient(node, edf_field, region)
        node.edf_gradient = grad

        if grad > self.cfg.gradient_threshold:
            node.subdivide()
            for child in node.children:
                cx, cy = child.x + child.w/2, child.y + child.h/2
                half_w, half_h = child.w/2, child.h/2
                sub_region = (cx - half_w, cy - half_h,
                            cx + half_w, cy + half_h)
                self._refine_recursive(child, edf_field, sub_region)

    def _compute_local_gradient(self, node: QuadtreeNode,
                                edf_field: np.ndarray,
                                region: Tuple[float, float, float, float]
                                ) -> float:
        """计算局部EDF梯度"""
        g = edf_field.shape[0]
        x0, y0, x1, y1 = region

        # 映射到网格坐标
        ix0 = max(0, int(x0 / (x1 - x0) * g) if x1 != x0 else 0)
        ix1 = min(g, int(node.x + node.w) if (ix0 + 5) < g else g)
        iy0 = max(0, int(y0 / (y1 - y0) * g) if y1 != y0 else 0)
        iy1 = min(g, int(node.y + node.h) if (iy0 + 5) < g else g)

        if ix1 <= ix0 or iy1 <= iy0:
            return 0.0

        patch = edf_field[iy0:iy1, ix0:ix1]
        if patch.size < 4:
            return 0.0

        gx = np.abs(np.diff(patch, axis=1)).mean()
        gy = np.abs(np.diff(patch, axis=0)).mean()
        return float(np.sqrt(gx**2 + gy**2))

    def generate_finfet_grid(self, core_w: float, core_h: float
                            ) -> np.ndarray:
        """
        生成FinFET约束下的规则网格

        FinFET约束:
          - 鳍片必须沿固定方向 (vertical/horizontal)
          - 鳍片间距 = fin_pitch
          - 标准单元行高度固定
        """
        fin_dir = self.cfg.fin_direction

        if fin_dir == "vertical":
            # 垂直鳍片: 细X, 粗Y的网格
            nx = int(core_w / self.cfg.fin_pitch)
            ny = int(core_h / 3.33)  # 标准单元行
        else:
            nx = int(core_w / 3.33)
            ny = int(core_h / self.cfg.fin_pitch)

        # EDF扩散张量: 各向异性
        D = np.zeros((ny, nx, 2, 2))
        if fin_dir == "vertical":
            D[:, :, 0, 0] = 1.0   # 沿鳍片方向扩散快
            D[:, :, 1, 1] = 0.1   # 垂直于鳍片方向扩散慢
        else:
            D[:, :, 0, 0] = 0.1
            D[:, :, 1, 1] = 1.0

        return D

    def place_on_grid(self, positions: dict,
                     core_w: float, core_h: float) -> dict:
        """
        将单元位置对齐到FinFET网格

        每个单元的位置必须满足:
          1. X坐标对齐到鳍片间距的整数倍
          2. Y坐标对齐到标准单元行
        """
        fin_pitch = self.cfg.fin_pitch
        row_height = 3.33  # SkyWater标准单元行高

        snapped = {}
        for name, (x, y, orient) in positions.items():
            # 对齐X到鳍片网格
            sx = round(x / fin_pitch) * fin_pitch
            # 对齐Y到标准单元行
            sy = round(y / row_height) * row_height
            snapped[name] = (sx, sy, orient)

        return snapped


def demo():
    """演示: 自适应网格生成"""
    import numpy as np

    print("=" * 50)
    print("  EDF自适应网格 — 演示")
    print("=" * 50)

    # 创建测试EDF场
    g = 128
    E = np.zeros((g, g))
    # 几个高斯峰值 (模拟门位置)
    for cx, cy in [(30, 40), (60, 70), (90, 30), (50, 90)]:
        for i in range(g):
            for j in range(g):
                E[i, j] += np.exp(-((i-cx)**2 + (j-cy)**2) / 200)

    config = MeshConfig(max_depth=4, gradient_threshold=0.05)
    mesh = EDFMeshGenerator(config)

    root = mesh.generate_quadtree(E, (0, 0, 10, 10))
    leaves = root.get_leaves()

    print(f"  四叉树根: {root.w:.1f}x{root.h:.1f}μm")
    print(f"  叶节点: {len(leaves)}个")
    print(f"  最大深度: {max(n.depth for n in leaves)}")

    # FinFET网格
    D = mesh.generate_finfet_grid(100, 100)
    print(f"  FinFET网格: {D.shape[0]}x{D.shape[1]}")
    print(f"  扩散张量: D_par={D[0,0,0,0]:.1f}, D_perp={D[0,0,1,1]:.1f}")


if __name__ == "__main__":
    demo()
