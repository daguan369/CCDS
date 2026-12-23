"""
CCDS EDF原生设计数据库 — 替代OpenAccess

层次: System → Block → Module → Cell → Transistor
每层存储完整的EDF状态历史，支持设计版本回溯

与edf_netlist.py互补: netlist定义数据结构，database管理存储和查询
"""
import numpy as np
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
import json


@dataclass
class EDFStateSnapshot:
    """EDF状态快照 — 设计数据库中每次迭代的状态记录"""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    iteration: int = 0
    # 状态
    y_current: List[float] = field(default_factory=list)
    y_prime: List[float] = field(default_factory=list)
    edf: float = 1.0
    gradient_norm: float = 0.0
    # 品质
    timing_score: float = 0.0
    power_score: float = 0.0
    area_score: float = 0.0
    drc_violations: int = 0
    # 元数据
    solver_time_s: float = 0.0
    convergence_status: str = "running"


class EDFDatabase:
    """EDF原生设计数据库"""

    def __init__(self, design_name: str):
        self.design_name = design_name
        self.created_at = datetime.now().isoformat()

        # 层级存储
        self.systems: Dict[str, Dict] = {}      # 多芯片系统
        self.blocks: Dict[str, Dict] = {}       # 顶层模块
        self.modules: Dict[str, Dict] = {}      # 子模块
        self.cells: Dict[str, Dict] = {}        # 标准单元实例
        self.transistors: Dict[str, Dict] = {}  # 晶体管级

        # 连接关系
        self.connectivity: Dict[str, Any] = {}

        # 设计历史 (EDF迭代轨迹)
        self.history: List[EDFStateSnapshot] = []

        # 分支管理 (类似git)
        self.branches: Dict[str, str] = {"main": "HEAD"}
        self.current_branch = "main"

    # ================================================================
    # 基本操作
    # ================================================================
    def add_module(self, name: str, module_data: Dict):
        """添加模块"""
        module_data['_created'] = datetime.now().isoformat()
        self.modules[name] = module_data

    def add_cell(self, name: str, cell_data: Dict):
        """添加标准单元实例"""
        cell_data['_created'] = datetime.now().isoformat()
        self.cells[name] = cell_data

    def get_hierarchy(self, top_name: str) -> Dict:
        """获取从顶层向下的完整层次树"""
        def _recurse(name: str, visited: set) -> Dict:
            if name in visited:
                return {"name": name, "_circular": True}
            visited.add(name)

            if name in self.modules:
                mod = self.modules[name]
                children = {}
                for child_name in mod.get('submodules', []):
                    children[child_name] = _recurse(child_name, visited.copy())
                return {"name": name, "type": "module",
                        "cells": mod.get('cells', []),
                        "children": children}
            return {"name": name, "type": "leaf"}

        return _recurse(top_name, set())

    # ================================================================
    # 设计历史
    # ================================================================
    def snapshot(self, **kwargs) -> EDFStateSnapshot:
        """记录当前状态快照"""
        snap = EDFStateSnapshot(
            iteration=len(self.history),
            **{k: v for k, v in kwargs.items()
               if k in EDFStateSnapshot.__dataclass_fields__})
        self.history.append(snap)
        return snap

    def get_edf_trajectory(self) -> List[float]:
        """获取EDF演化轨迹"""
        return [s.edf for s in self.history]

    def get_best_snapshot(self) -> Optional[EDFStateSnapshot]:
        """获取EDF最高的快照"""
        if not self.history:
            return None
        return max(self.history, key=lambda s: s.edf)

    # ================================================================
    # EDF签名与版本
    # ================================================================
    def compute_signature(self) -> str:
        """计算当前设计的EDF签名"""
        import hashlib
        data = json.dumps({
            "modules": sorted(self.modules.keys()),
            "cells": sorted(self.cells.keys()),
            "edf": self.history[-1].edf if self.history else 1.0,
        }, sort_keys=True)
        return hashlib.sha256(data.encode()).hexdigest()[:16]

    def branch(self, name: str):
        """创建设计分支"""
        self.branches[name] = self.compute_signature()
        self.current_branch = name

    # ================================================================
    # 查询
    # ================================================================
    def find_critical_path(self) -> List[str]:
        """查找EDF梯度最大的路径 (关键路径)"""
        if not self.connectivity:
            return []
        # 简化: 找连接矩阵中权重最大的边
        max_weight = 0
        best_edge = None
        for edge, weight in self.connectivity.items():
            if abs(weight) > max_weight:
                max_weight = abs(weight)
                best_edge = edge
        return [best_edge] if best_edge else []

    def get_design_stats(self) -> Dict:
        """设计统计"""
        return {
            "design": self.design_name,
            "created": self.created_at,
            "modules": len(self.modules),
            "cells": len(self.cells),
            "history_length": len(self.history),
            "current_edf": self.history[-1].edf if self.history else 0,
            "converged": (self.history[-1].convergence_status == "converged"
                         if self.history else False),
            "branch": self.current_branch,
        }
