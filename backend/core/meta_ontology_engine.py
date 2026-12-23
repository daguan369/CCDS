"""
元本体核心引擎 (Meta-Ontology Engine)
基于介子j统一场论与存在度梯度动力学

核心公式（已验证）:
  dY/dt = j·(Y' - Y) - Y⊗Y/Y₀        — 动态平衡方程 (公理3.1)
  EDF(Y,t) = exp(-j·∫||∇Y||²/Y₀ dτ)  — 存在度函数 (定义3.2)

来源: Paper 1 「基于第一性原理元本体与行业本体融合的深度认知AI框架」
验证: 地震预测大模型 v4.2 physics_engine.py
"""
import numpy as np
from typing import Tuple, List, Optional
from dataclasses import dataclass
try:
    from .constants import J, Y0, IDEAL_STATE, EDF_INITIAL, EDF_THRESHOLD
except ImportError:
    from constants import J, Y0, IDEAL_STATE, EDF_INITIAL, EDF_THRESHOLD

@dataclass
class SystemState:
    """系统状态快照"""
    Y: np.ndarray           # 状态张量 (n_dims,)
    EDF: float              # 存在度
    dY_dt: np.ndarray       # 状态变化率
    t: float = 0.0          # 时间

    @property
    def health(self) -> str:
        if self.EDF > 0.7: return "优秀"
        if self.EDF > 0.4: return "正常"
        if self.EDF > EDF_THRESHOLD: return "预警"
        return "危险"

class MetaOntologyEngine:
    """
    元本体核心引擎：封装介子j统一场论的全部计算

    使用方式:
        engine = MetaOntologyEngine(n_dims=3)
        state = engine.evolve(initial_Y, dt=0.1, steps=100)
        print(f"EDF: {state.EDF:.4f}, 健康度: {state.health}")
    """

    def __init__(self, n_dims: int = 3, j: float = J, y0: float = Y0,
                 y_prime: Optional[np.ndarray] = None):
        """
        Args:
            n_dims: 系统状态维度
            j: 介子常数
            y0: 特征尺度
            y_prime: 理想吸引子状态
        """
        self.j = j
        self.y0 = y0
        self.n_dims = n_dims
        self.y_prime = y_prime if y_prime is not None else np.full(n_dims, 0.8)
        self.edf_initial = EDF_INITIAL

        # 历史缓存
        self.edf_history: List[float] = []
        self.state_history: List[np.ndarray] = []

    # ================================================================
    # 动态平衡方程 (公理3.1)
    # ================================================================
    def dynamics(self, Y: np.ndarray) -> np.ndarray:
        """
        dY/dt = j·(Y' - Y) - Y⊗Y/Y₀

        第一项 j·(Y'-Y): 趋向理想态的线性驱动力
        第二项 -Y²/Y₀:   非线性饱和阻尼项（资源竞争）

        Args:
            Y: 当前状态向量 (n_dims,)
        Returns:
            dY/dt: 状态变化率 (n_dims,)
        """
        if Y.shape != self.y_prime.shape:
            raise ValueError(f"Shape mismatch: Y{Y.shape} vs Y'{self.y_prime.shape}")

        linear_drive = self.j * (self.y_prime - Y)
        nonlinear_damp = - (Y * Y) / self.y0  # 逐元素平方（张量积简化为逐元素）
        return linear_drive + nonlinear_damp

    # ================================================================
    # 存在度函数 EDF (定义3.2)
    # ================================================================
    def compute_edf(self, Y: np.ndarray, edf_prev: float, dt: float) -> float:
        """
        EDF(t+dt) = EDF(t) · exp(-j · ||∇Y||² / Y₀ · dt)

        Args:
            Y: 当前状态
            edf_prev: 上一步EDF
            dt: 时间步长
        Returns:
            新的EDF值
        """
        # 梯度范数平方（空间不均匀性）
        grad_norm_sq = np.sum(np.gradient(Y) ** 2)
        decay_rate = self.j * grad_norm_sq / self.y0
        edf = edf_prev * np.exp(-decay_rate * dt)
        return max(edf, 1e-10)  # 防止下溢

    # ================================================================
    # 状态演化
    # ================================================================
    def step(self, state: SystemState, dt: float) -> SystemState:
        """单步演化"""
        dY = self.dynamics(state.Y) * dt
        Y_new = state.Y + dY
        edf_new = self.compute_edf(Y_new, state.EDF, dt)
        return SystemState(Y=Y_new, EDF=edf_new, dY_dt=self.dynamics(Y_new),
                          t=state.t + dt)

    def evolve(self, Y0: np.ndarray, dt: float = 0.1, steps: int = 100,
               edf0: float = EDF_INITIAL) -> List[SystemState]:
        """
        多步演化

        Args:
            Y0: 初始状态
            dt: 时间步长
            steps: 演化步数
            edf0: 初始EDF
        Returns:
            状态轨迹列表
        """
        self.edf_history = [edf0]
        self.state_history = [Y0.copy()]
        states = []

        current = SystemState(Y=Y0.astype(float).copy(), EDF=edf0,
                             dY_dt=self.dynamics(Y0), t=0.0)
        states.append(current)

        for _ in range(steps):
            current = self.step(current, dt)
            states.append(current)
            self.edf_history.append(current.EDF)
            self.state_history.append(current.Y.copy())

        return states

    # ================================================================
    # 系统分析接口
    # ================================================================
    def is_stable(self, Y: np.ndarray, tol: float = 0.01) -> bool:
        """判断系统是否处于稳定状态 (dY/dt ≈ 0)"""
        return bool(np.all(np.abs(self.dynamics(Y)) < tol))

    def distance_to_ideal(self, Y: np.ndarray) -> float:
        """计算当前状态到理想态的欧氏距离"""
        return float(np.linalg.norm(Y - self.y_prime))

    def edf_sensitivity(self, Y: np.ndarray, eps: float = 1e-6) -> np.ndarray:
        """
        计算EDF对各状态分量的敏感性
        ∂EDF/∂Y_i ≈ (EDF(Y+εe_i) - EDF(Y)) / ε

        用于M1实体映射：敏感性最大的分量是最核心的行业实体
        """
        base_edf = self.compute_edf(Y, 1.0, 0.01)
        sensitivities = np.zeros(self.n_dims)

        for i in range(self.n_dims):
            Y_perturbed = Y.copy()
            Y_perturbed[i] += eps
            pert_edf = self.compute_edf(Y_perturbed, 1.0, 0.01)
            sensitivities[i] = (pert_edf - base_edf) / eps

        return sensitivities

    # ================================================================
    # 平衡点求解 (用于M3规则映射)
    # ================================================================
    def find_equilibrium(self) -> np.ndarray:
        """
        求解 dY/dt = 0 的平衡点（解析解）

        dY/dt = j(Y' - Y) - Y²/Y₀ = 0
        → Y² + jY₀Y - jY₀Y' = 0
        → Y = (-jY₀ + sqrt((jY₀)² + 4jY₀Y')) / 2

        对应论文M3规则映射: {dY/dt=0} → 行业业务规则
        """
        a = self.j * self.y0
        discriminant = a**2 + 4 * a * self.y_prime
        Y_eq = (-a + np.sqrt(np.maximum(discriminant, 0))) / 2.0
        return Y_eq

    def get_summary(self, state: SystemState) -> dict:
        """生成系统状态摘要"""
        return {
            "time": round(state.t, 2),
            "state": state.Y.tolist(),
            "edf": round(state.EDF, 6),
            "health": state.health,
            "dY_dt": [round(v, 6) for v in state.dY_dt.tolist()],
            "stable": self.is_stable(state.Y),
            "distance_to_ideal": round(self.distance_to_ideal(state.Y), 4),
        }
