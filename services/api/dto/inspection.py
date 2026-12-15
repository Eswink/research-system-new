"""Evidence / Claim / Budget / Audit DTO。"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field

from services.api.dto.enums import (
    LedgerCostStatusValue,
    LedgerQuantityStatusValue,
    ResourceTypeValue,
)


class EvidenceDto(BaseModel):
    id: str
    source_ref: str
    content_digest: str
    run_id: str | None = None
    experiment_run_id: str | None = None
    artifact_id: str | None = None
    image_digest: str | None = None
    environment_digest: str | None = None
    workspace_snapshot_before: str | None = None
    workspace_snapshot_after: str | None = None
    model_refs: list[str] = Field(default_factory=list)
    manifest_digest: str | None = None
    # GOAL-010 EC-02：来源记录的**可读面**。`EVIDENCE_COVERAGE` 的判据要求
    # 「其 `origin` / `trust_label` 可取」，而在加这两个字段之前 `SourceRecord`
    # **没有任何读面**（`services/` 里对 `SourceRecord` 零命中）⇒ 判据只能靠读库
    # 或读代码间接凑。取不到来源时保持 None（不伪填充）。
    source_origin: str | None = None
    source_trust_label: str | None = None
    source_access_time: str | None = None
    # GOAL-011 EC-01：**工具观测**的可读面之一。`Evidence.tool_refs` 一直有持久化，
    # 但直到这里才有读面 ⇒ 判据此前**没法**从读面区分「这条证据是一次工具调用产生的」
    # 与「它是模型自述」。空列表 = 不是工具来源（**不**伪填充一个工具名）。
    tool_refs: list[str] = Field(default_factory=list)


class RelationDto(BaseModel):
    claim_id: str
    evidence_id: str
    relation: str
    strength: float = 1.0


class ClaimDto(BaseModel):
    id: str
    statement: str
    status: str
    author: str | None = None
    relations: list[RelationDto] = Field(default_factory=list)


class ClaimMapDto(BaseModel):
    claims: list[ClaimDto] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    contradictory_claims: list[str] = Field(default_factory=list)
    degraded: bool = False


class ReviewFindingDto(BaseModel):
    """验收门求值结论（GOAL-20261008-035 EC-01）。

    `findings` 是**域函数逐字给出的判词**（如覆盖判据的
    `1 >= 1 sources; 1 >= 1 retrieved`）——读面读原文，不在读取时重算判据：
    「门判过」与「门根本没跑」必须可区分（重算在这件事上是掩盖）。
    """

    id: str
    run_id: str
    task_id: str
    contract_id: str
    review_type: str
    verdict: str
    findings: list[str] = Field(default_factory=list)
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    # GOAL-20261101-103 EC-02：**这条判词是哪个模型判的**。域 `ReviewFinding.reviewer_model`
    # 自 GOAL-20261018-085 EC-01 起就有（`(endpoint_id, model_name)` 的稳定串形
    # `endpoint/model_name`），而读面此前不披露 ⇒ 阶梯「复检」域的「判词可归因到模型」
    # 在产品读面上拿不到。`None` = 未声明该面（不得读成「同一个模型」，也不得读成「独立」）。
    reviewer_model: str | None = None


class PanelAdviceDto(BaseModel):
    """一个**被评对象**（phase）上的**建议性**读数（GOAL-20261119-115 EC-05）。

    **它不是验收结论**：硬门仍是 `REVIEW_SCORE ≥ 0.8` 与
    `review_panel_judging.panel_rejection()`，两者一行未改。本面只让「一负一过」这类
    分歧在不改变 run 终态的前提下可读。

    `advisory is None` 的成因（`notes` 逐条点名）：该组只有一份判词、平票、或没有
    可归因的票 —— 三者**不合并**成一句"无结论"，否则「没评」与「评了但没多数」不可分。
    """

    phase_id: str
    voters: int = 0
    votes: dict[str, int] = Field(default_factory=dict)
    advisory: str | None = None
    dissent: list[str] = Field(default_factory=list)
    ineligible: list[str] = Field(default_factory=list)
    targets: list[str] = Field(default_factory=list)
    independent: bool = False
    independence_notes: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class UsageEntryDto(BaseModel):
    entry_id: str
    resource_type: ResourceTypeValue
    # PA-1 W3: duration resources (seconds) may be fractional Decimals.
    quantity: int | Decimal
    unit: str
    cost_status: LedgerCostStatusValue
    estimated_cost_minor: int | None = None
    actual_cost_minor: int | None = None
    currency: str
    quantity_status: LedgerQuantityStatusValue
    unavailable_reason: str | None = None
    attempt: int
    run_id: str | None = None
    model_id: str | None = None
    task_id: str | None = None


class BudgetViewDto(BaseModel):
    entries: list[UsageEntryDto] = Field(default_factory=list)
    # None 表示总额不完整（UNKNOWN / 未定价），绝不以 0 补齐。
    total_estimated_cost_minor: int | None = None
    total_currency: str | None = None
    known_cost_subtotal_minor: int | None = 0
    unknown_cost_entries: int
    reservations: list[dict[str, object]] = Field(default_factory=list)


class ExportBundleDto(BaseModel):
    run_id: str
    run_state: str
    manifest_digest: str | None = None
    evidence: list[EvidenceDto] = Field(default_factory=list)
    claims: list[ClaimDto] = Field(default_factory=list)
    usage: BudgetViewDto
    exported_from: str


class DeliverableDto(BaseModel):
    """Run 的 persisted research deliverable（M12 build_deliverable 产物）。

    available=false 时 deliverable 恒空 dict，reason 说明为何不可用（不伪装
    生成空报告）。artifact_id/digest 指向 artifact store 中的 `deliverable.json`。
    """

    run_id: str
    available: bool
    reason: str | None = None
    artifact_id: str | None = None
    artifact_digest: str | None = None
    deliverable: dict[str, object] = Field(default_factory=dict)


class LineageNodeDto(BaseModel):
    id: str
    kind: str
    text: str
    run_id: str | None = None


class LineageEdgeDto(BaseModel):
    source: str
    target: str
    relation: str


class LineageDto(BaseModel):
    """Run 级来源血缘投影（nodes/edges 确定性排序）。

    只由 API 明确返回的 evidence/claim/artifact 引用构造边；缺失引用显示为
    断开（不补节点）。全局跨 run 血缘仍不可用（G9）。
    """

    run_id: str
    nodes: list[LineageNodeDto] = Field(default_factory=list)
    edges: list[LineageEdgeDto] = Field(default_factory=list)
    global_lineage_available: bool = False
    global_lineage_reason: str | None = None
    degraded: bool = False


class ProjectLineageNodeDto(BaseModel):
    """项目级血缘节点：run-scope 同规则，另带贡献该节点的 run 列表。

    `shared=true` 表示有多个 run 贡献同一节点 id（跨 run 的公共来源/制品/模型）
    —— 跨 run 关系由**共享节点**表达，不由猜测的连边表达。
    """

    id: str
    kind: str
    text: str
    run_ids: list[str] = Field(default_factory=list)
    shared: bool = False


class ProjectLineageResourceDto(BaseModel):
    """项目库资源条目（数据集/提示词/笔记本）的未连边清单项。"""

    id: str
    kind: str
    name: str
    status: str


class ProjectLineageDto(BaseModel):
    """项目级来源血缘投影（G9 / GOAL-20260915-002 EC-01）。

    `reference_recording` 如实说明：run 与库资源（数据集/提示词）的引用关系当前
    **没有记录面**，因此 `library_resources` 只是未连边清单，不画资源边。
    """

    project_id: str
    run_count: int
    nodes: list[ProjectLineageNodeDto] = Field(default_factory=list)
    edges: list[LineageEdgeDto] = Field(default_factory=list)
    library_resources: list[ProjectLineageResourceDto] = Field(default_factory=list)
    reference_recording: str = "NOT_RECORDED"
    reference_recording_reason: str | None = None
    degraded: bool = False
    degraded_reason: str | None = None


class AuditFindingDto(BaseModel):
    """一条审计发现（GOAL-20261008-035 EC-02）：域类型 `AuditFinding` 的读面投影。

    `message` 里会**点名**出问题的那一项（制品 id / 锚点名），故它同时是反证的读面。
    """

    code: str
    severity: str
    message: str


class ExperimentRunDto(BaseModel):
    """单个 experiment run 的只读视图（persisted truth）。

    `reproduction_*` 是**审计的读数**（GOAL-20261008-035 EC-02）：`audit_digest` 是封存
    digest，`audit_status` 是域锚点检查的结论，`audit_verified` 是**重算**封存 digest 的
    结果（漂移/篡改检测），`audit_findings` 逐条给出发现。没有审计 ⇒ 三个字段缺席 +
    `reproduction_available=false`（诚实标注，不推测）。
    """

    experiment_run_id: str
    artifact_ids: list[str] = Field(default_factory=list)
    image_digest: str | None = None
    environment_digest: str | None = None
    #: 本次实验要跑的代码的正文摘要（`ExperimentRunSpec.code_digest`，GOAL-20261201-121
    #: EC-02）。**主读面**（手头的实验读面就是这一张）；`None` = 该行没有声明 digest
    #: （旧行 / 非 authored 实验）—— 读面如实缺席，**不猜**（不回填镜像或别的摘要）。
    code_digest: str | None = None
    #: GOAL-20261215-127 EC-07：本实验所属臂名（单臂 / 旧行 `None`）。
    arm: str | None = None
    metrics: dict[str, object] = Field(default_factory=dict)
    reproduction_available: bool = False
    audit_digest: str | None = None
    audit_status: str | None = None
    audit_verified: bool | None = None
    audit_findings: list[AuditFindingDto] = Field(default_factory=list)


class ArmDeltaDto(BaseModel):
    """一个指标在两臂上的读数与差值（GOAL-20261215-127 EC-07）。"""

    metric: str
    left_arm: str
    right_arm: str
    left_value: str
    right_value: str
    delta: str


class ArmComparisonDto(BaseModel):
    """两臂指标对比读数（由落库 metrics 算出；不以重跑冒充）。"""

    left_arm: str
    right_arm: str
    deltas: list[ArmDeltaDto] = Field(default_factory=list)
    missing_in_left: list[str] = Field(default_factory=list)
    missing_in_right: list[str] = Field(default_factory=list)
    not_numeric: list[str] = Field(default_factory=list)


class ExperimentViewDto(BaseModel):
    """run 的 experiment 聚合视图；reproduction 诚实标注 unavailable。"""

    experiments: list[ExperimentRunDto] = Field(default_factory=list)
    reproduction_note: str = ""
    #: GOAL-20261215-127 EC-07：本 run 两个臂的对比（<2 个命名臂 ⇒ `None`）。
    arm_comparison: ArmComparisonDto | None = None
