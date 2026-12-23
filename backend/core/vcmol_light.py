"""
VCMoL轻量版 (Variational Causal Meta-Ontology Learning — Light)
从时序数据自动学习元本体参数 j, Y₀, Y'

论文声称: VCMoL可恢复 j=1.58±0.03 (真值1.6), Y₀=9.8±0.5 (真值10)
轻量版目标: 在合成/真实数据上验证参数学习的收敛性，不包含VRNN结构学习

核心方法:
  - 动力学模型: Y_{t+1} = Y_t + [j(Y'-Y_t) - Y_t²/Y₀] * dt
  - 损失函数: MSE(预测轨迹, 真实轨迹)
  - 优化器: 有限差分梯度下降 (避免需要PyTorch依赖)

来源: Paper 3 §3.2「VCMoL算法设计」
"""
import numpy as np
from typing import Tuple, Optional, List, Dict
from dataclasses import dataclass

try:
    from .meta_ontology_engine import MetaOntologyEngine
    from .constants import J, Y0, IDEAL_STATE, LEARNING_RATE, OPTIMIZATION_ITERATIONS
except ImportError:
    from meta_ontology_engine import MetaOntologyEngine
    from constants import J, Y0, IDEAL_STATE, LEARNING_RATE, OPTIMIZATION_ITERATIONS


@dataclass
class VCMoLResult:
    """VCMoL学习结果"""
    j_learned: float
    y0_learned: float
    y_prime_learned: np.ndarray
    final_loss: float
    loss_history: List[float]
    iterations: int
    converged: bool

    def summary(self) -> str:
        return (f"VCMoL结果: j={self.j_learned:.4f}, Y₀={self.y0_learned:.2f}, "
                f"loss={self.final_loss:.6f}, 迭代={self.iterations}")


class VCMoLLight:
    """
    VCMoL轻量版：基于有限差分梯度下降的参数学习器

    用法:
        learner = VCMoLLight(n_dims=3)
        result = learner.fit(data, dt=0.1, max_iter=500)

    预期在合成数据上:
        j误差 < 3%, Y₀误差 < 5%
    """

    def __init__(self, n_dims: int = 3,
                 j_init: float = J,
                 y0_init: float = Y0):
        self.n_dims = n_dims
        self.j_init = j_init
        self.y0_init = y0_init
        self.engine = MetaOntologyEngine(n_dims=n_dims, j=j_init, y0=y0_init)
        self.result: Optional[VCMoLResult] = None

    # ================================================================
    # 损失函数: 预测轨迹 vs 真实轨迹
    # ================================================================
    def _simulate(self, Y0: np.ndarray, dt: float, steps: int,
                  j: float, y0: float, y_prime: np.ndarray) -> np.ndarray:
        """用给定参数模拟轨迹"""
        temp_engine = MetaOntologyEngine(n_dims=self.n_dims, j=j, y0=y0,
                                         y_prime=y_prime.copy())
        states = temp_engine.evolve(Y0, dt=dt, steps=steps)
        return np.array([s.Y for s in states])  # (steps+1, n_dims)

    def _loss(self, Y0_real: np.ndarray, data_real: np.ndarray,
              dt: float, j: float, y0: float, y_prime: np.ndarray) -> float:
        """计算MSE损失"""
        steps = data_real.shape[0] - 1
        Y_pred = self._simulate(Y0_real, dt, steps, j, y0, y_prime)
        return float(np.mean((Y_pred - data_real) ** 2))

    # ================================================================
    # 有限差分梯度
    # ================================================================
    def _compute_gradient(self, Y0: np.ndarray, data: np.ndarray, dt: float,
                          params: Tuple[float, float, np.ndarray],
                          eps: float = 1e-6) -> Tuple[float, float, np.ndarray]:
        """
        计算 ∂Loss/∂j, ∂Loss/∂Y₀, ∂Loss/∂Y'_i
        使用中心差分
        """
        j, y0, y_prime = params
        steps = data.shape[0] - 1

        # ∂Loss/∂j
        loss_plus = self._loss(Y0, data, dt, j + eps, y0, y_prime)
        loss_minus = self._loss(Y0, data, dt, j - eps, y0, y_prime)
        grad_j = (loss_plus - loss_minus) / (2 * eps)

        # ∂Loss/∂Y₀
        loss_plus = self._loss(Y0, data, dt, j, y0 + eps, y_prime)
        loss_minus = self._loss(Y0, data, dt, j, y0 - eps, y_prime)
        grad_y0 = (loss_plus - loss_minus) / (2 * eps)

        # ∂Loss/∂Y'_i (每个分量)
        grad_y_prime = np.zeros(self.n_dims)
        for i in range(self.n_dims):
            y_prime_plus = y_prime.copy()
            y_prime_minus = y_prime.copy()
            y_prime_plus[i] += eps
            y_prime_minus[i] -= eps
            loss_plus = self._loss(Y0, data, dt, j, y0, y_prime_plus)
            loss_minus = self._loss(Y0, data, dt, j, y0, y_prime_minus)
            grad_y_prime[i] = (loss_plus - loss_minus) / (2 * eps)

        return grad_j, grad_y0, grad_y_prime

    # ================================================================
    # 主训练循环
    # ================================================================
    def fit(self, data: np.ndarray, dt: float = 0.1,
            max_iter: int = OPTIMIZATION_ITERATIONS,
            lr: float = LEARNING_RATE,
            tol: float = 1e-8,
            patience: int = 100) -> VCMoLResult:
        """
        从时序数据学习元本体参数
        使用Adam风格的动量优化 + 逐参数自适应学习率

        Args:
            data: 时序数据 (n_steps, n_dims)，第一行是初始状态
            dt: 时间步长
            max_iter: 最大迭代次数
            lr: 学习率
            tol: 收敛容忍度
            patience: 提前停止的耐心值

        Returns:
            VCMoLResult: 学习结果
        """
        # 动态更新维度（根据数据）
        if data.shape[1] != self.n_dims:
            self.n_dims = data.shape[1]
            self.engine = MetaOntologyEngine(n_dims=self.n_dims,
                                            j=self.j_init, y0=self.y0_init)

        Y0_real = data[0].astype(float)

        # 初始参数
        j = self.j_init
        y0 = self.y0_init
        y_prime = np.full(self.n_dims, 0.8)

        # Adam动量
        beta1, beta2 = 0.9, 0.999
        m_j, v_j = 0.0, 0.0
        m_y0, v_y0 = 0.0, 0.0
        m_yp, v_yp = np.zeros(self.n_dims), np.zeros(self.n_dims)

        # 逐参数学习率（j~O(1), y0~O(10), y_prime~O(1)）
        lr_j = lr * 0.5    # j 更敏感，用较小步长
        lr_y0 = lr * 2.0   # y0 范围大，用较大步长
        lr_yp = lr * 0.5

        # 训练
        loss_history = []
        best_loss = float('inf')
        best_params = (j, y0, y_prime.copy())
        patience_counter = 0

        for it in range(max_iter):
            # 前向 + 梯度
            loss = self._loss(Y0_real, data, dt, j, y0, y_prime)
            loss_history.append(loss)

            # 检查收敛
            if loss < best_loss - tol:
                best_loss = loss
                best_params = (j, y0, y_prime.copy())
                patience_counter = 0
            else:
                patience_counter += 1

            if patience_counter >= patience:
                break

            # 梯度 (用更大的eps做有限差分，减少噪声)
            grad_j, grad_y0, grad_y_prime = self._compute_gradient(
                Y0_real, data, dt, (j, y0, y_prime), eps=1e-4)

            # Adam更新 j
            m_j = beta1 * m_j + (1 - beta1) * grad_j
            v_j = beta2 * v_j + (1 - beta2) * grad_j ** 2
            m_hat_j = m_j / (1 - beta1 ** (it + 1))
            v_hat_j = v_j / (1 - beta2 ** (it + 1))
            j -= lr_j * m_hat_j / (np.sqrt(v_hat_j) + 1e-8)

            # Adam更新 y0
            m_y0 = beta1 * m_y0 + (1 - beta1) * grad_y0
            v_y0 = beta2 * v_y0 + (1 - beta2) * grad_y0 ** 2
            m_hat_y0 = m_y0 / (1 - beta1 ** (it + 1))
            v_hat_y0 = v_y0 / (1 - beta2 ** (it + 1))
            y0 -= lr_y0 * m_hat_y0 / (np.sqrt(v_hat_y0) + 1e-8)

            # Adam更新 y_prime
            m_yp = beta1 * m_yp + (1 - beta1) * grad_y_prime
            v_yp = beta2 * v_yp + (1 - beta2) * grad_y_prime ** 2
            m_hat_yp = m_yp / (1 - beta1 ** (it + 1))
            v_hat_yp = v_yp / (1 - beta2 ** (it + 1))
            y_prime -= lr_yp * m_hat_yp / (np.sqrt(v_hat_yp) + 1e-8)

            # 约束: j>0, y0>0, y_prime∈(0,1)
            j = max(j, 0.1)
            y0 = max(y0, 1.0)
            y_prime = np.clip(y_prime, 0.01, 0.99)

        # 恢复最佳参数
        j, y0, y_prime = best_params
        self.result = VCMoLResult(
            j_learned=j, y0_learned=y0, y_prime_learned=y_prime,
            final_loss=best_loss, loss_history=loss_history,
            iterations=len(loss_history),
            converged=patience_counter < patience
        )

        # 更新引擎参数
        self.engine = MetaOntologyEngine(n_dims=self.n_dims, j=j, y0=y0,
                                         y_prime=y_prime)

        return self.result

    def validate(self, data_test: np.ndarray, dt: float = 0.1) -> Dict[str, float]:
        """
        在测试数据上验证
        返回预测误差指标
        """
        if self.result is None:
            raise ValueError("请先调用 fit() 训练")

        Y0_test = data_test[0].astype(float)
        steps = data_test.shape[0] - 1

        Y_pred = self._simulate(
            Y0_test, dt, steps,
            self.result.j_learned,
            self.result.y0_learned,
            self.result.y_prime_learned
        )

        mse = float(np.mean((Y_pred - data_test) ** 2))
        mae = float(np.mean(np.abs(Y_pred - data_test)))
        # R²
        ss_res = np.sum((data_test - Y_pred) ** 2)
        ss_tot = np.sum((data_test - np.mean(data_test)) ** 2)
        r2 = float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0

        return {"mse": mse, "mae": mae, "r2": r2}

    @staticmethod
    def generate_synthetic_data(n_dims: int, n_steps: int, dt: float = 0.1,
                                j_true: float = J, y0_true: float = Y0,
                                y_prime_true: Optional[np.ndarray] = None,
                                noise_std: float = 0.01,
                                seed: int = 42) -> np.ndarray:
        """
        生成合成数据用于测试VCMoL学习
        这是验证参数恢复能力的关键函数
        """
        np.random.seed(seed)

        if y_prime_true is None:
            y_prime_true = np.array([0.85, 0.90, 0.78])[:n_dims]

        engine = MetaOntologyEngine(n_dims=n_dims, j=j_true, y0=y0_true,
                                    y_prime=y_prime_true)
        Y0 = np.random.uniform(0.3, 0.7, n_dims)
        states = engine.evolve(Y0, dt=dt, steps=n_steps - 1)

        data = np.array([s.Y for s in states])
        data += np.random.normal(0, noise_std, data.shape)
        return data

    def verify(self) -> Dict:
        """
        自验证：生成合成数据 → 学习 → 检查恢复精度
        论文预期: |j - j_true| / j_true < 3%, |y0 - y0_true| / y0_true < 5%
        """
        n_dims = 3
        data = self.generate_synthetic_data(n_dims, 100, noise_std=0.005)

        result = self.fit(data, dt=0.1, max_iter=1000, lr=0.005)

        j_err = abs(result.j_learned - J) / J * 100
        y0_err = abs(result.y0_learned - Y0) / Y0 * 100

        return {
            "j_true": J, "j_learned": round(result.j_learned, 4),
            "j_error_pct": round(j_err, 2),
            "y0_true": Y0, "y0_learned": round(result.y0_learned, 2),
            "y0_error_pct": round(y0_err, 2),
            "final_loss": result.final_loss,
            "iterations": result.iterations,
            "converged": result.converged,
            "pass_j": j_err < 3.0,
            "pass_y0": y0_err < 5.0,
            "all_pass": j_err < 3.0 and y0_err < 5.0,
        }
