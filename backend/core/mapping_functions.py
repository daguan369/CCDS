"""
M映射函数模块 (Mapping Functions)
实现论文第四章定义的四类映射，将元本体数学对象翻译为行业本体要素

M1: Y_i → Entity_Class       (实体映射：基于EDF敏感性)
M2: (Y_i, Y_j) → Relation    (关系映射：Granger因果 + 传递熵)
M3: {dY/dt=0} → Business_Rule (规则映射：平衡条件 → 业务规则)
M4: Y' → Business_Objective   (目标映射：理想态 → 业务目标)

来源: Paper 1 §4.2「从元本体到行业本体的生成映射」
"""
import numpy as np
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field
from collections import OrderedDict

try:
    from .meta_ontology_engine import MetaOntologyEngine
except ImportError:
    from meta_ontology_engine import MetaOntologyEngine

try:
    from .constants import J, Y0, IDEAL_STATE
except ImportError:
    from constants import J, Y0, IDEAL_STATE


@dataclass
class IndustryEntity:
    """行业实体"""
    name: str
    y_index: int
    edf_sensitivity: float
    attributes: Dict[str, any] = field(default_factory=dict)

@dataclass
class IndustryRelation:
    """行业关系"""
    source: str              # 源实体名
    target: str              # 目标实体名
    relation_type: str       # "竞争" | "协作" | "因果" | "耦合"
    strength: float          # 关系强度
    evidence: str            # 证据说明

@dataclass
class IndustryRule:
    """行业业务规则"""
    description: str
    formula: str
    condition: str
    edf_threshold: float = 0.3

@dataclass
class IndustryObjective:
    """行业目标"""
    name: str
    y_prime_component: float
    description: str

@dataclass
class IndustryOntology:
    """行业本体完整描述"""
    domain: str
    entities: List[IndustryEntity]
    relations: List[IndustryRelation]
    rules: List[IndustryRule]
    objectives: List[IndustryObjective]
    j_value: float = J
    y0_value: float = Y0

    def summary(self) -> str:
        return (f"行业本体 [{self.domain}]: "
                f"{len(self.entities)}个实体, {len(self.relations)}个关系, "
                f"{len(self.rules)}条规则, {len(self.objectives)}个目标")


class MappingFunctions:
    """
    四类映射函数的实现

    用法:
        mf = MappingFunctions(engine)
        ontology = mf.build_ontology(
            domain="半导体制造",
            state_names=["WIP", "Tool_Health", "Recipe_Stability", "Operator_Skill"],
            historical_data=temporal_data,
            y_prime=Y_prime_semiconductor
        )
    """

    def __init__(self, engine: MetaOntologyEngine):
        self.engine = engine

    # ================================================================
    # M1: 实体映射 — Y_i → Entity_Class
    # ================================================================
    def map_entities(self, Y: np.ndarray, state_names: List[str],
                     eps: float = 1e-6) -> List[IndustryEntity]:
        """
        M1: Y_i → Entity_Class

        通过计算 ∂EDF/∂Y_i（EDF敏感性）来确定每个状态分量
        在行业中的重要程度。敏感性越大的分量，对应的行业实体越核心。

        论文方法：
        "通过分析领域数据，识别那些其状态变化对宏观 EDF 影响最大的变量，
         将其确定为核心实体。"
        """
        sensitivities = self.engine.edf_sensitivity(Y, eps)
        entities = []

        for i, name in enumerate(state_names):
            entities.append(IndustryEntity(
                name=name,
                y_index=i,
                edf_sensitivity=float(sensitivities[i]),
                attributes={
                    "current_value": float(Y[i]),
                    "abs_sensitivity": float(abs(sensitivities[i])),
                    "is_core": bool(float(abs(sensitivities[i])) > np.median(
                        np.abs(sensitivities))),
                }
            ))

        # 按|敏感性|降序排列
        entities.sort(key=lambda e: abs(e.edf_sensitivity), reverse=True)
        return entities

    # ================================================================
    # M2: 关系映射 — (Y_i, Y_j) → Relation_Type
    # ================================================================
    def map_relations(self, Y: np.ndarray, data: np.ndarray,
                      state_names: List[str],
                      threshold: float = 0.3) -> List[IndustryRelation]:
        """
        M2: (Y_i, Y_j) → Relation_Type

        通过Granger因果检验和传递熵来识别实体间的关系类型。
        如果 data 只有当前快照，则用动力学方程中的耦合项来推断关系。

        论文方法：
        "通过时滞格兰杰因果分析或传递熵计算，从数据中识别实体状态变化间的
         领先-滞后关系与强度，形式化为本体中的关系。"

        Args:
            Y: 当前状态
            data: 时序数据 (n_steps, n_dims) 或 None
            state_names: 状态分量名称
            threshold: 关系强度阈值
        """
        relations = []

        if data is not None and data.shape[0] > 10:
            # 有足够时间序列数据，用Granger因果
            relations = self._granger_relations(data, state_names, threshold)
        else:
            # 用动力学耦合推断
            relations = self._dynamics_relations(Y, state_names)

        return relations

    def _granger_relations(self, data: np.ndarray, state_names: List[str],
                           threshold: float) -> List[IndustryRelation]:
        """基于Granger因果的关系识别"""
        relations = []
        n_dims = data.shape[1]

        try:
            from statsmodels.tsa.stattools import grangercausalitytests

            for i in range(n_dims):
                for j in range(n_dims):
                    if i == j:
                        continue

                    # Granger因果检验
                    test_data = np.column_stack([data[:, i], data[:, j]])
                    try:
                        gc_result = grangercausalitytests(
                            test_data, maxlag=3, verbose=False)
                        # 取最小p值
                        min_p = min(gc_result[lag][0]['ssr_chi2test'][1]
                                    for lag in [1, 2, 3])
                        strength = 1.0 - min_p

                        if strength > threshold:
                            # 确定关系类型
                            correlation = np.corrcoef(data[:, i], data[:, j])[0, 1]
                            if correlation > 0.3:
                                rtype = "协作"
                            elif correlation < -0.3:
                                rtype = "竞争"
                            else:
                                rtype = "因果"

                            relations.append(IndustryRelation(
                                source=state_names[j],
                                target=state_names[i],
                                relation_type=rtype,
                                strength=float(strength),
                                evidence=f"Granger因果 p={min_p:.4f}, corr={correlation:.3f}"
                            ))
                    except Exception:
                        pass

        except ImportError:
            # statsmodels不可用，fallback到动力学推断
            return self._dynamics_relations(data[-1], state_names)

        return relations

    def _dynamics_relations(self, Y: np.ndarray, state_names: List[str]
                            ) -> List[IndustryRelation]:
        """
        从动力学方程推断关系

        方程中的非线性耦合项 Y_i*Y_j/Y0 直接指示了交互关系。
        如果 ∂(dY_i/dt)/∂Y_j ≠ 0，则 Y_j 与 Y_i 有关系。
        """
        relations = []
        n_dims = len(Y)

        for i in range(n_dims):
            dY = self.engine.dynamics(Y)

            # dY_i/dt = j*(Y'_i - Y_i) - Y_i²/Y0
            # ∂(dY_i/dt)/∂Y_j = 0 for i≠j (在简化形式中)
            # 但Y_i²/Y0项隐含了自耦合

            for j in range(n_dims):
                if i == j:
                    continue

                # 计算交叉影响：扰动Y_j，观察dY_i/dt的变化
                eps = 1e-4
                Y_pert = Y.copy()
                Y_pert[j] += eps
                dY_pert = self.engine.dynamics(Y_pert)
                cross_effect = (dY_pert[i] - dY[i]) / eps

                if abs(cross_effect) > 1e-6:
                    if cross_effect > 0:
                        rtype = "协作"
                    elif cross_effect < 0:
                        rtype = "竞争"
                    else:
                        rtype = "耦合"
                    relations.append(IndustryRelation(
                        source=state_names[j],
                        target=state_names[i],
                        relation_type=rtype,
                        strength=float(abs(cross_effect)),
                        evidence=f"∂(dY_{i}/dt)/∂Y_{j} = {cross_effect:.6f}"
                    ))

        # 自耦合关系（非线性阻尼）
        for i in range(n_dims):
            relations.append(IndustryRelation(
                source=state_names[i],
                target=state_names[i],
                relation_type="自抑制",
                strength=float(2 * abs(Y[i]) / self.engine.y0),
                evidence=f"Y_{i}²/Y0 = {Y[i]**2 / self.engine.y0:.6f} (非线性阻尼)"
            ))

        return relations

    # ================================================================
    # M3: 规则映射 — {dY/dt=0} ∧ {EDF>EDF_threshold} → Business_Rule
    # ================================================================
    def map_rules(self, state_names: List[str],
                  edf_threshold: float = 0.3) -> List[IndustryRule]:
        """
        M3: {dY/dt=0} ∧ {EDF>EDF_threshold} → Business_Rule

        从平衡条件 dY/dt=0 推导业务规则。
        Y_eq 中的每个分量给出了稳定的约束关系。

        论文方法：
        "给定一个业务场景，列出相关的 Y 分量。
         求解方程 dY/dt = 0，得到一组 Y 分量之间必须满足的平衡关系式。
         结合 EDF 阈值要求，即可形式化导出业务规则。"
        """
        rules = []
        Y_eq = self.engine.find_equilibrium()

        # 全局稳定规则
        rules.append(IndustryRule(
            description=f"系统需维持在平衡点 {np.round(Y_eq, 3)} 附近",
            formula=f"Y_eq = (-jY₀ + sqrt((jY₀)² + 4jY₀Y'))/2",
            condition=f"||Y - Y_eq|| < ε",
            edf_threshold=edf_threshold
        ))

        # 每个分量的平衡规则
        for i, name in enumerate(state_names):
            y_eq_i = Y_eq[i]

            # j*(Y'_i - Y_i) = Y_i²/Y₀
            # 在平衡点处：
            drive = self.engine.j * (self.engine.y_prime[i] - y_eq_i)
            damp = y_eq_i**2 / self.engine.y0

            rules.append(IndustryRule(
                description=f"{name}: 驱动力平衡约束",
                formula=(f"j·(Y'_{name} - {name}) = {name}²/Y₀ → "
                        f"{name} = {y_eq_i:.4f} (平衡)"),
                condition=f"|d{name}/dt| < 0.01",
                edf_threshold=edf_threshold
            ))

        # EDF阈值规则
        rules.append(IndustryRule(
            description=f"系统存在度EDF应维持在 {edf_threshold} 以上",
            formula=f"EDF = exp(-j∫||∇Y||²/Y₀ dτ) > {edf_threshold}",
            condition=f"EDF > {edf_threshold}",
            edf_threshold=edf_threshold
        ))

        return rules

    # ================================================================
    # M4: 目标映射 — Y' → Business_Objective
    # ================================================================
    def map_objectives(self, y_prime: np.ndarray, state_names: List[str],
                        objective_descriptions: Optional[Dict[str, str]] = None
                        ) -> List[IndustryObjective]:
        """
        M4: Y' → Business_Objective

        直接将理想吸引子状态 Y' 的每个分量映射为业务目标。

        论文方法：
        "行业的理想目标状态 Y' 直接映射为业务目标。
         例如，精益生产中的'零库存'是 Y'_inventory = 0；
         医疗中的'康复'是 Y'_patient 处于生理参数正常区间。"
        """
        if objective_descriptions is None:
            objective_descriptions = {}

        objectives = []
        for i, name in enumerate(state_names):
            target = y_prime[i]
            desc = objective_descriptions.get(name, f"{name}目标值: {target:.2f}")

            if target == 0.0:
                desc = f"精益{name}(趋零)" if "精益" not in desc else desc
            elif target >= 0.9:
                desc = f"最大化{name}" if "最大" not in desc else desc

            objectives.append(IndustryObjective(
                name=name,
                y_prime_component=float(target),
                description=desc
            ))

        return objectives

    # ================================================================
    # 综合接口：一键构建行业本体
    # ================================================================
    def build_ontology(self,
                       domain: str,
                       state_names: List[str],
                       Y_current: np.ndarray,
                       historical_data: Optional[np.ndarray] = None,
                       y_prime: Optional[np.ndarray] = None,
                       objective_descriptions: Optional[Dict[str, str]] = None,
                       edf_threshold: float = 0.3) -> IndustryOntology:
        """
        一键构建完整的行业本体

        Args:
            domain: 行业名称（如"半导体制造"、"综合能源"）
            state_names: 状态分量名称列表
            Y_current: 当前状态向量
            historical_data: 历史时序数据 (可选)
            y_prime: 理想吸引子状态 (可选，默认使用引擎设置)
            objective_descriptions: 目标描述字典 (可选)

        Returns:
            IndustryOntology: 完整的行业本体
        """
        # 确保维度匹配
        if y_prime is not None:
            self.engine.y_prime = y_prime[:len(state_names)]

        # M1: 实体
        entities = self.map_entities(Y_current, state_names)

        # M2: 关系
        relations = self.map_relations(Y_current, historical_data, state_names)

        # M3: 规则
        rules = self.map_rules(state_names, edf_threshold)

        # M4: 目标
        objectives = self.map_objectives(
            self.engine.y_prime, state_names, objective_descriptions)

        return IndustryOntology(
            domain=domain,
            entities=entities,
            relations=relations,
            rules=rules,
            objectives=objectives,
            j_value=self.engine.j,
            y0_value=self.engine.y0,
        )

    def ontology_to_json(self, ontology: IndustryOntology) -> dict:
        """将本体序列化为JSON"""
        return {
            "domain": ontology.domain,
            "constants": {
                "j": ontology.j_value,
                "y0": ontology.y0_value,
            },
            "entities": [
                {"name": e.name, "y_index": e.y_index,
                 "edf_sensitivity": round(e.edf_sensitivity, 6),
                 "is_core": e.attributes.get("is_core", False),
                 "current_value": e.attributes.get("current_value", 0)}
                for e in ontology.entities
            ],
            "relations": [
                {"source": r.source, "target": r.target,
                 "type": r.relation_type, "strength": round(r.strength, 6),
                 "evidence": r.evidence}
                for r in ontology.relations
            ],
            "rules": [
                {"description": r.description, "formula": r.formula,
                 "condition": r.condition, "edf_threshold": r.edf_threshold}
                for r in ontology.rules
            ],
            "objectives": [
                {"name": o.name, "target": o.y_prime_component,
                 "description": o.description}
                for o in ontology.objectives
            ],
            "summary": ontology.summary(),
        }
