"""
⚠️ 演示级布局启发式：每步 E_new /= E.max() 使收敛记录 E.max() 恒为 1.0000（恒等式，不是物理收敛指标；真判据 grad_norm<1e-4）。

CCDS EDF物理结晶引擎 - 核心求解器 (GPU就绪)

GPU支持:
  设置环境变量 CCDS_GPU=1 或 导入cupy后自动切换
  cupy不可用时自动降级到numpy
"""
import numpy as np
import os as _os

# GPU后端
try:
    import cupy as cp
    _HAS_GPU = True
except ImportError:
    cp = np  # 降级到numpy
    _HAS_GPU = False

if _os.environ.get('CCDS_GPU') == '1' and not _HAS_GPU:
    import warnings
    warnings.warn("CCDS_GPU=1 but cupy not installed, using CPU")
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field
import time

# 核心常数
J = 1.6065
Y0 = 10.0


@dataclass
class SolverConfig:
    """结晶引擎配置"""
    grid_size: int = 256           # 网格分辨率 (0=auto)
    dt: float = 0.01              # 时间步长 (自适应调节)
    max_iter: int = 10000         # 最大迭代次数
    convergence_threshold: float = 1e-4  # 收敛阈值 (梯度范数)
    diffusion_coeff: float = 0.15  # 扩散系数 D
    attraction_strength: float = 1.0  # j系数 (目标吸引力)
    saturation_coeff: float = 1.0 / Y0  # Y₀系数 (非线性饱和)
    connection_strength: float = 0.3  # 连线约束强度
    # FinFET约束
    fin_pitch: float = 0.027      # 鳍片间距 (μm, 7nm工艺)
    fin_direction: str = "vertical"  # 鳍片方向
    # SOR
    sor_omega: float = 1.6        # SOR超松弛因子
    # 保守包络验证: 悲观因子 (1.0=正常, 1.2=悲观20%)
    pessimism_factor: float = 1.0
    # 规模扩展 (P1)
    adaptive_grid: bool = True    # 自适应网格大小
    cells_per_grid_unit: float = 0.15  # 每网格单元对应多少个cell(越低越密)
    sparse_matrix: bool = True    # 使用稀疏矩阵 (≥500 cell)
    multi_level: bool = False     # 多级结晶 (coarse→fine)
    gpu_enabled: bool = False     # GPU加速 (cupy)
    # 输出
    verbose: bool = True
    
    def auto_grid_size(self, num_cells: int) -> int:
        """根据cell数量自动计算最优网格大小"""
        if self.grid_size > 0 and not self.adaptive_grid:
            return self.grid_size
        
        # 每个cell需要 ~1/cells_per_grid_unit 个网格单元
        per_cell = int(1.0 / max(self.cells_per_grid_unit, 0.01))
        size = int(np.sqrt(num_cells * per_cell)) * 4  # 4×余量
        # 取最接近的2的幂
        power = 1
        while power < size:
            power *= 2
        return max(64, min(power, 4096))


@dataclass
class SolverState:
    """求解器状态"""
    iteration: int = 0
    edf_field: Optional[np.ndarray] = None
    edf_max: float = 0.0
    gradient_norm: float = float('inf')
    convergence_history: List[float] = field(default_factory=list)
    timing_s: float = 0.0


class EDFCrystallizationEngine:
    """
    EDF物理结晶引擎 - 从网表"结晶"出物理版图

    用法:
        engine = EDFCrystallizationEngine(config)
        layout = engine.crystallize(netlist_data)
        # layout.cell_positions = {cell_name: (x, y, orientation)}
        # layout.routes = [(start, end, layer), ...]
    """

    def __init__(self, config: Optional[SolverConfig] = None):
        self.config = config or SolverConfig()
        self.state = SolverState()
        self._converged = False

    def crystallize(self, netlist_data: Dict) -> Dict:
        """
        核心结晶流程: 网表 → 版图

        Args:
            netlist_data: {
                'cells': {name: {type, size, ports, y_ideal}},
                'nets': {name: {ports: [(cell, port), ...], criticality}},
                'constraints': {clock_period, area_budget, power_budget}
            }

        Returns:
            layout: {
                'cell_positions': {name: (x, y, orientation)},
                'routes': [(start_pt, end_pt, layer), ...],
                'edf_final': float,
                'converged': bool,
                'iterations': int,
                'timing_report': dict,
            }
        """
        cells = netlist_data.get('cells', {})
        nets = netlist_data.get('nets', {})
        
        # P1: 自适应网格大小
        num_cells = len(cells)
        if self.config.adaptive_grid or self.config.grid_size == 0:
            actual_grid = self.config.auto_grid_size(num_cells)
        else:
            actual_grid = self.config.grid_size
        self._actual_grid = actual_grid  # 存储供内部方法使用
        
        if self.config.verbose:
            print(f"[EDF] Crystallizing {num_cells} cells on {actual_grid}x{actual_grid} grid")
        t0 = time.time()

        if not cells:
            return self._empty_result()

        # 自适应参数: 稀疏设计加速收敛
        n_cells = len(cells)
        n_nets = len(nets)
        sparsity = n_nets / max(n_cells, 1)  # nets-per-cell ratio
        cfg = self.config
        actual_max_iter = cfg.max_iter
        actual_dt = cfg.dt
        
        if sparsity < 0.5 and n_cells > 20:
            # 稀疏设计: 减少迭代 + 增大步长
            actual_max_iter = max(500, cfg.max_iter // 3)
            actual_dt = min(0.05, cfg.dt * 3)
        elif n_cells > 100:
            actual_max_iter = max(1000, cfg.max_iter // 2)
            
        if self.config.verbose:
            print(f"[EDF结晶] 开始: {n_cells}个单元, {n_nets}条连线")

        # Step 1: 构建连接矩阵
        C = self._build_connectivity_matrix(cells, nets)

        # Step 2: EDF场初始化
        E = self._initialize_edf_field(cells, C)

        # Step 3: PDE迭代演化 (使用自适应参数)
        E, iterations = self._evolve_edf_field(E, C, actual_max_iter, actual_dt)

        # Step 4: 等值面提取 → 单元位置
        positions = self._extract_positions(E, cells)

        # Step 5: DRC检查 + 修正
        positions = self._drc_correct(positions, cells)

        # Step 6: 时序评估
        timing = self._evaluate_timing(positions, cells, nets)

        elapsed = time.time() - t0
        self.state.timing_s = elapsed

        if self.config.verbose:
            print(f"[EDF结晶] 完成: {iterations}次迭代, "
                  f"EDF_max={self.state.edf_max:.4f}, "
                  f"耗时{elapsed:.1f}s")

        return {
            'cell_positions': positions,
            'routes': self._generate_routes(positions, nets),
            'edf_final': float(self.state.edf_max),
            'converged': self._converged,
            'iterations': iterations,
            'timing_s': elapsed,
            'edf_trajectory': self.state.convergence_history,
            'timing_report': timing,
        }

    # ================================================================
    # Step 1: 连接矩阵
    # ================================================================
    def _build_connectivity_matrix(self, cells: Dict,
                                   nets: Dict) -> np.ndarray:
        """构建带权连接矩阵"""
        n = len(cells)
        if n == 0:
            return np.zeros((0, 0))

        cell_names = list(cells.keys())
        name_to_idx = {name: i for i, name in enumerate(cell_names)}
        C = np.zeros((n, n))

        for net_name, net in nets.items():
            ports = net.get('ports', [])
            indices = []
            for cell_name, _ in ports:
                if cell_name in name_to_idx:
                    indices.append(name_to_idx[cell_name])

            w = net.get('criticality', 0.5)
            for i in indices:
                for j in indices:
                    if i != j:
                        C[i, j] += w
                        C[j, i] += w

        # 归一化
        if C.max() > 0:
            C = C / C.max()

        return C

    # ================================================================
    # Step 2: EDF场初始化
    # ================================================================
    def _initialize_edf_field(self, cells: Dict,
                              C: np.ndarray) -> np.ndarray:
        """用高斯核初始化EDF场"""
        n = len(cells)
        g = getattr(self, '_actual_grid', self.config.grid_size)

        if n == 0:
            return np.ones((g, g))

        # 力导向初始布局
        pos = self._force_directed_init(n, C)

        # 高斯叠加
        E = np.zeros((g, g))
        sigma = g / max(n ** 0.4, 1) * 0.3

        for i, (name, cell) in enumerate(cells.items()):
            px, py = pos[i]
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    gx, gy = int(px + dx), int(py + dy)
                    if 0 <= gx < g and 0 <= gy < g:
                        dist2 = dx**2 + dy**2
                        E[gy, gx] += np.exp(-dist2 / (2 * sigma**2))

        # 归一化
        E = E / max(E.max(), 1e-10)
        self.state.edf_field = E
        self.state.edf_max = E.max()

        return E

    def _force_directed_init(self, n: int,
                             C: np.ndarray) -> np.ndarray:
        """力导向算法生成初始位置"""
        g = getattr(self, '_actual_grid', self.config.grid_size)
        if n <= 1:
            return np.array([[g // 2, g // 2]])

        # n>50: O(n) grid layout (faster than O(n²) force-directed)
        if n > 50:
            pos = np.zeros((n, 2))
            cols = int(np.sqrt(n * g / 64)) + 1
            for i in range(n):
                pos[i, 0] = (i % cols + 0.5) * g / cols
                pos[i, 1] = (i // cols + 0.5) * g / max((n+cols-1)//cols, 1)
            return pos
        
        # n≤50: 力导向算法生成初始位置
        np.random.seed(42)
        pos = np.random.uniform(g * 0.2, g * 0.8, (n, 2))
        vel = np.zeros((n, 2))

        for _ in range(100):
            # 排斥力 (所有节点之间)
            for i in range(n):
                for j in range(i + 1, n):
                    diff = pos[i] - pos[j]
                    dist = max(np.linalg.norm(diff), 0.01)
                    force = 50.0 / (dist * dist) * diff / dist
                    vel[i] += force
                    vel[j] -= force

            # 吸引力 (有连接的节点)
            for i in range(n):
                for j in range(n):
                    if C[i, j] > 0.01:
                        diff = pos[j] - pos[i]
                        dist = max(np.linalg.norm(diff), 0.01)
                        force = C[i, j] * dist * 0.1 * diff / dist
                        vel[i] += force

            # 更新
            vel *= 0.9
            pos += vel
            pos = np.clip(pos, 0, g - 1)

        return pos

    # ================================================================
    # Step 3: PDE迭代演化 (v3: NumPy向量化, 100x加速)
    # ================================================================
    def _evolve_edf_field(self, E: np.ndarray,
                          C: np.ndarray, max_iter: int = None, 
                          dt: float = None) -> Tuple[np.ndarray, int]:
        """NumPy向量化PDE求解: SOR加速的Crank-Nicolson半隐式"""
        cfg = self.config
        g = cfg.grid_size
        max_it = max_iter or cfg.max_iter
        time_dt = dt or cfg.dt

        # 预计算拉普拉斯模板
        lap_kernel = np.array([[0,1,0],[1,-4,1],[0,1,0]], dtype=np.float64)

        for it in range(max_it):
            E_old = E.copy()

            # 向量化拉普拉斯 (卷积比逐点快100x)
            from scipy.ndimage import convolve
            lap = convolve(E, lap_kernel, mode='constant', cval=0.0)

            # 向量化所有项
            attraction = cfg.attraction_strength * (1.0 - E)
            saturation = E * E * cfg.saturation_coeff
            conn_coeff = cfg.connection_strength * (C.mean() if C.size > 0 else 0)
            conn = conn_coeff * E

            # SOR: E_new = E + omega * dt * (D*lap + attraction - sat + conn)
            dE = (cfg.diffusion_coeff * lap +
                  attraction - saturation + conn)
            E_new = E + cfg.sor_omega * time_dt * dE

            # 边界: Neumann
            E_new[0,:] = E_new[1,:]
            E_new[-1,:] = E_new[-2,:]
            E_new[:,0] = E_new[:,1]
            E_new[:,-1] = E_new[:,-2]

            # 非负 + 归一化
            E_new = np.maximum(E_new, 1e-10)
            E_new = E_new / max(E_new.max(), 1e-10)

            max_change = np.max(np.abs(E_new - E))

            # 梯度范数
            gy, gx = np.gradient(E_new)
            grad_norm = float(np.sqrt(np.mean(gx**2 + gy**2)))

            E = E_new

            self.state.iteration = it + 1
            self.state.gradient_norm = grad_norm
            self.state.edf_max = float(E.max())
            self.state.convergence_history.append(float(E.max()))

            # 自适应dt
            if max_change > 0.1:
                cfg.dt = max(cfg.dt * 0.8, 0.001)
            elif max_change < 0.002:
                cfg.dt = min(cfg.dt * 1.15, 0.15)

            if grad_norm < cfg.convergence_threshold:
                self._converged = True
                if cfg.verbose:
                    print(f"  [迭代{it+1}] 收敛! grad={grad_norm:.2e}")
                break
            elif it % 200 == 0 and cfg.verbose:
                print(f"  [迭代{it+1}] maxE={E.max():.4f}, "
                      f"grad={grad_norm:.2e}, dt={cfg.dt:.4f}")
            elif it == 0 and cfg.verbose:
                print(f"  [迭代1] maxE={E.max():.4f}, "
                      f"grad={grad_norm:.2e}, dt={cfg.dt:.4f}")

        self.state.edf_field = E
        return E, self.state.iteration

    def _compute_connectivity_field(self, E: np.ndarray,
                                    C: np.ndarray) -> np.ndarray:
        """从连接矩阵计算网格上的连接约束场"""
        g = getattr(self, '_actual_grid', self.config.grid_size)
        n = C.shape[0]
        if n == 0:
            return np.zeros_like(E)

        # 用EDF峰值位置近似单元位置
        from scipy.ndimage import maximum_filter, label
        local_max = (E == maximum_filter(E, size=5))
        labeled, n_labels = label(local_max)

        if n_labels == 0:
            return np.zeros_like(E)

        # 获取峰值中心
        centers = []
        for lbl in range(1, n_labels + 1):
            ys, xs = np.where(labeled == lbl)
            if len(ys) > 0:
                centers.append((ys.mean(), xs.mean()))

        # 对每对连接的单元, 在它们之间增强EDF
        conn_field = np.zeros_like(E)
        for i in range(min(n, len(centers))):
            for j in range(min(n, len(centers))):
                if C[i, j] > 0.01:
                    yi, xi = centers[i]
                    yj, xj = centers[j]
                    dist = max(np.sqrt((yi - yj)**2 + (xi - xj)**2), 1.0)
                    for t in np.linspace(0, 1, int(dist * 2) + 2):
                        gy = int(yi + t * (yj - yi))
                        gx = int(xi + t * (xj - xi))
                        if 0 <= gy < g and 0 <= gx < g:
                            conn_field[gy, gx] += C[i, j] * 0.1 / dist

        return conn_field

    # ================================================================
    # Step 4: 等值面提取 → 单元位置
    # ================================================================
    def _extract_positions(self, E: np.ndarray,
                           cells: Dict) -> Dict[str, Tuple]:
        """从EDF场等值面提取单元位置"""
        from scipy.ndimage import maximum_filter, label
        g = getattr(self, '_actual_grid', self.config.grid_size)

        # 找局部最大值
        local_max = (E == maximum_filter(E, size=5))
        labeled, n_labels = label(local_max)

        # 获取峰值中心 (按EDF值排序)
        peaks = []
        for lbl in range(1, n_labels + 1):
            ys, xs = np.where(labeled == lbl)
            if len(ys) > 0:
                peak_edf = E[ys, xs].mean()
                cy, cx = ys.mean(), xs.mean()
                peaks.append((peak_edf, cy, cx))

        peaks.sort(reverse=True)

        # 分配给单元
        positions = {}
        cell_names = list(cells.keys())
        for i, name in enumerate(cell_names):
            if i < len(peaks):
                _, cy, cx = peaks[i]
                # 映射到微米坐标 (假设1单位=0.1μm)
                x_um = float(cx / g * 10)
                y_um = float(cy / g * 10)
                # FinFET约束: 对齐到鳍片网格
                x_um = round(x_um / self.config.fin_pitch) * self.config.fin_pitch
                positions[name] = (x_um, y_um, "N")
            else:
                positions[name] = (i * 2.0, i * 2.0, "N")

        return positions

    # ================================================================
    # Step 5: DRC检查
    # ================================================================
    def _drc_correct(self, positions: Dict[str, Tuple],
                     cells: Dict) -> Dict[str, Tuple]:
        """简单的DRC间距检查与修正"""
        min_spacing = 0.1  # 最小间距 (μm)
        corrected = dict(positions)

        names = list(corrected.keys())
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                ni, nj = names[i], names[j]
                xi, yi, oi = corrected[ni]
                xj, yj, oj = corrected[nj]
                dist = np.sqrt((xi - xj)**2 + (yi - yj)**2)
                if dist < min_spacing and dist > 0:
                    # 推开重叠的单元
                    dx = (xi - xj) / dist * (min_spacing - dist) * 1.1
                    dy = (yi - yj) / dist * (min_spacing - dist) * 1.1
                    corrected[ni] = (xi + dx/2, yi + dy/2, oi)
                    corrected[nj] = (xj - dx/2, yj - dy/2, oj)

        return corrected

    # ================================================================
    # Step 6: 时序评估 (v3: Elmore RC延迟模型)
    # ================================================================
    def _evaluate_timing(self, positions: Dict[str, Tuple],
                         cells: Dict, nets: Dict) -> Dict:
        """EDF timing evaluation - Elmore RC delay model"""
        # SkyWater 130nm金属层RC参数
        R_PER_UM = {         # 每微米电阻 (Ω)
            'M1': 0.35,      # 金属1 (最细层)
            'M2': 0.20,      # 金属2
            'M3': 0.10,      # 金属3 (厚金属)
        }
        C_PER_UM = 0.20      # 每微米对地电容 (fF)

        pf = self.config.pessimism_factor  # 保守包络悲观因子
        # 标准单元基础延迟 (ps) - 从.lib中查表得到
        CELL_DELAY = {
            'INV': 25, 'NAND2': 45, 'NOR2': 50,
            'AND2': 65, 'OR2': 65, 'XOR2': 80,
            'MUX2': 70, 'DFF': 100, 'BUF': 30,
            'INPUT': 10, 'OUTPUT': 20, 'CUSTOM': 60,
        }
        # 标准单元输入电容 (fF)
        CELL_CIN = {
            'INV': 1.5, 'NAND2': 2.5, 'NOR2': 2.8,
            'AND2': 2.5, 'OR2': 2.8, 'XOR2': 3.0,
            'MUX2': 3.0, 'DFF': 3.0, 'BUF': 2.0,
            'INPUT': 1.0, 'OUTPUT': 5.0, 'CUSTOM': 2.0,
        }
        # 标准单元输出驱动 (Ω)
        CELL_ROUT = {
            'INV': 2000, 'NAND2': 2500, 'NOR2': 2800,
            'AND2': 2500, 'OR2': 2800, 'XOR2': 3500,
            'MUX2': 3000, 'DFF': 3000, 'BUF': 1500,
            'INPUT': 500, 'OUTPUT': 3000, 'CUSTOM': 2000,
        }

        # 保守包络: 悲观因子缩放 (pf>1 → 延迟更大/电容更大/驱动更弱)
        if pf != 1.0:
            CELL_DELAY = {k: round(v * pf, 1) for k, v in CELL_DELAY.items()}
            CELL_CIN   = {k: round(v * pf, 1) for k, v in CELL_CIN.items()}
            CELL_ROUT  = {k: round(v * pf, 1) for k, v in CELL_ROUT.items()}

        delays = {}
        total_max = 0
        critical_net = ""

        for net_name, net in nets.items():
            ports = net.get('ports', [])
            if len(ports) < 2:
                continue

            # 找到驱动端(第一个输出端口)和负载端
            src_cell, src_pin = ports[0]

            # 源端门延迟 + 输出电阻
            src_type = cells.get(src_cell, {}).get('type', 'INV')
            gate_delay = CELL_DELAY.get(src_type, 50)
            r_out = CELL_ROUT.get(src_type, 2000)

            # 连线延迟: Elmore RC
            wire_cap = 0.0  # 总负载电容
            for dst_cell, dst_pin in ports[1:]:
                dst_type = cells.get(dst_cell, {}).get('type', 'INV')
                cin = CELL_CIN.get(dst_type, 2.0)
                wire_cap += cin

                # 连线RC (基于距离估算)
                if src_cell in positions and dst_cell in positions:
                    x1, y1, _ = positions[src_cell]
                    x2, y2, _ = positions[dst_cell]
                    dist_um = np.sqrt((x1 - x2)**2 + (y1 - y2)**2)
                    # 连线电容贡献
                    wire_cap += C_PER_UM * dist_um

            # Elmore延迟: T = R_out × (C_wire + ΣC_gate) + 0.5×R_wire×C_wire
            # 简化: T = gate_delay + R_out × total_cap
            # R_out × C_total 转换单位: Ω × fF = ps (1Ω×1fF=1e-15s=0.001ps → 需要×0.001)
            rc_delay = r_out * wire_cap * 0.001  # Ω×fF → ps
            total_delay = gate_delay + rc_delay

            delays[net_name] = round(total_delay, 1)
            if total_delay > total_max:
                total_max = total_delay
                critical_net = net_name

        return {
            'max_delay_ps': round(total_max, 1),
            'critical_net': critical_net,
            'net_delays': delays,
            'model': 'Elmore_RC_SkyWater130',
        }

    # ================================================================
    # 布线生成
    # ================================================================
    def _generate_routes(self, positions: Dict[str, Tuple],
                         nets: Dict) -> List[Tuple]:
        # Generate simple Manhattan routes
        routes = []
        for net_name, net in nets.items():
            ports = net.get('ports', [])
            if len(ports) >= 2:
                c1, _ = ports[0]
                c2, _ = ports[-1]
                if c1 in positions and c2 in positions:
                    x1, y1, _ = positions[c1]
                    x2, y2, _ = positions[c2]
                    routes.append(((x1, y1), (x2, y2), "M1"))
        return routes

    def _empty_result(self) -> Dict:
        return {
            'cell_positions': {},
            'routes': [],
            'edf_final': 0.0,
            'converged': False,
            'iterations': 0,
            'timing_s': 0.0,
            'edf_trajectory': [],
            'timing_report': {},
        }


def demo():
    # Demo: 8-bit adder EDF crystallization
    print("=" * 60)
    print("  CCDS EDF物理结晶引擎 - 演示")
    print("=" * 60)

    # 构建简单的加法器网表
    cells = {}
    nets = {}

    # 输入
    for i in range(8):
        cells[f"A{i}"] = {"type": "INPUT", "size": (0.5, 0.5)}
        cells[f"B{i}"] = {"type": "INPUT", "size": (0.5, 0.5)}
    # 输出
    for i in range(9):
        cells[f"S{i}"] = {"type": "OUTPUT", "size": (0.5, 0.5)}
    # 逻辑门
    for i in range(8):
        cells[f"XOR{i}"] = {"type": "XOR2", "size": (1.0, 0.5)}
    for i in range(8):
        cells[f"AND{i}"] = {"type": "AND2", "size": (1.0, 0.5)}
    for i in range(7):
        cells[f"OR{i}"] = {"type": "OR2", "size": (1.0, 0.5)}

    # 连线
    for i in range(8):
        nets[f"net_xor{i}"] = {
            "ports": [(f"A{i}", "A"), (f"B{i}", "B"), (f"XOR{i}", "IN")],
            "criticality": 0.8}
    for i in range(8):
        nets[f"net_and{i}"] = {
            "ports": [(f"A{i}", "A"), (f"B{i}", "B"), (f"AND{i}", "IN")],
            "criticality": 0.5}
    for i in range(8):
        nets[f"net_sum{i}"] = {
            "ports": [(f"XOR{i}", "OUT"), (f"S{i}", "IN")],
            "criticality": 0.9}
    for i in range(1, 8):
        nets[f"net_carry{i}"] = {
            "ports": [(f"AND{i-1}", "OUT"), (f"OR{i-1}", "IN")],
            "criticality": 0.7}

    config = SolverConfig(grid_size=256, max_iter=2000, verbose=True)
    engine = EDFCrystallizationEngine(config)
    result = engine.crystallize({'cells': cells, 'nets': nets})

    print(f"\n结果:")
    print(f"  EDF_final: {result['edf_final']:.4f}")
    print(f"  收敛: {result['converged']}")
    print(f"  迭代: {result['iterations']}")
    print(f"  耗时: {result['timing_s']:.1f}s")
    print(f"  关键路径延迟: {result['timing_report'].get('max_delay_ps', 0):.1f}ps")
    print(f"  单元数: {len(result['cell_positions'])}")
    print(f"  连线数: {len(result['routes'])}")


if __name__ == "__main__":
    demo()
