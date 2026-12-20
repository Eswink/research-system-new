"""L2 回边的运行期状态、判负分类与 `iteration_audit` 制品（GOAL-20261129-118 EC-02）。

三件事各自可判：

1. **触发分类**：`gate_rejected` 由两类既有事实产生 —— 验收门拒收，或任务的
   `failure_category == VALIDATION_FAILURE`（空正文不触发）。`audit_incomplete` /
   `review_unavailable` 是**闭集里的另外两值**，本轮没有生产者（见 GOAL-118 `W-12`），
   分类器保留这两条分支是为了执行面接通时无需改契约。
2. **有界重入**：每相的进入次数按 `entries` 计数；`max_iterations` 是**回边次数**上限
   （第 1 次执行不是回边）。超限 ⇒ 返回 `None`，调用方走既有 fail 路径（逐字不变）。
3. **改动可复核**：重入后对比 run 作用域制品的**前后文本**，`changes` 由差异生成；
   改动前的文本落一份快照制品，使 `changes` 可被独立重算（判据不读模型自报）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, cast

from packages.application.run_orchestration import script_readings as readings
from packages.application.run_orchestration.artifact_lineage import (
    versioned_evidence_id,
    versioned_origin,
)
from packages.application.run_orchestration.audit_basis import audit_basis
from packages.application.run_orchestration.audit_diff import (
    AUDIT_CLASSIFICATION,
    REENTRY_CLASSIFICATION,
    REJECTION_CLASSIFICATION,
    diff_artifacts,
    run_artifact_snapshot,
)
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import ArtifactState, FailureCategory, TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)
from packages.domain.protocols import BackEdgeWhen, PhaseBackEdge

AUDIT_NAME = "iteration_audit"
AUDIT_MEDIA = "application/json"


@dataclass(frozen=True, slots=True)
class PhaseRejection:
    """一次「相判负且可回边」的事实（`failure_step` 的返回值载体）。"""

    phase_id: str
    trigger: BackEdgeWhen
    verdict_id: str
    verdict_text: str
    task_id: str
    #: 被拒文档（`manuscript` / `revision`；GOAL-119 EC-04）：审计据此指明「拒的是哪一份」。
    #: `None` ⇒ 这次判负没有文档归属（例如重问耗尽 / 验收门拒绝）。
    document: str | None = None


@dataclass(slots=True)
class BackEdgeState:
    """一次 run 的回边状态（由装配面按编译产物构造；`None` ⇒ 没有回边）。"""

    declarations: dict[str, tuple[PhaseBackEdge, ...]]
    entries: dict[str, int] = field(default_factory=dict)
    journal: list[dict[str, object]] = field(default_factory=list)
    #: GOAL-20261215-127 EC-03：本相 `StopConditions`（`plan.stop_conditions` 的按相索引）。
    #: 空 = 该相未声明（逐字节保持既有语义）。
    stop_conditions: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_plan(cls, plan: Any) -> BackEdgeState | None:
        """编译产物 → 状态；没有任何 `on_result` ⇒ `None`（执行面逐字节不变）。"""
        declarations = {
            phase.id: tuple(phase.on_result) for phase in plan.phases if phase.on_result
        }
        if not declarations:
            return None
        stop_conditions = {item.phase_id: item for item in getattr(plan, "stop_conditions", ())}
        return cls(declarations=declarations, stop_conditions=stop_conditions)

    def stop_condition_refusal(
        self, phase_id: str, *, at_hard_limit: tuple[str, ...] = ()
    ) -> str | None:
        """该相声明的 `StopConditions` 是否拒绝「再重入一次」（点名理由；否则 None）。"""
        from packages.application.run_orchestration.stop_conditions_runtime import (
            stop_condition_refusal,
        )

        condition = self.stop_conditions.get(phase_id)
        if condition is None:
            return None
        return stop_condition_refusal(
            phase_id=phase_id,
            max_iterations=getattr(condition, "max_iterations", None),
            entries=self.entries.get(phase_id, 1),
            budget_exhausted=bool(getattr(condition, "budget_exhausted", False)),
            at_hard_limit=at_hard_limit,
        )

    def enter(self, phase_id: str) -> int:
        """记录一次**进入**并返回 1-based 迭代序号（首次 = 1）。"""
        count = self.entries.get(phase_id, 0) + 1
        self.entries[phase_id] = count
        return count

    def declaration(self, phase_id: str, when: BackEdgeWhen) -> PhaseBackEdge | None:
        for edge in self.declarations.get(phase_id, ()):
            if edge.when is when:
                return edge
        return None

    def can_reenter(self, phase_id: str, when: BackEdgeWhen) -> bool:
        edge = self.declaration(phase_id, when)
        if edge is None or edge.max_iterations is None:
            return False
        return self.entries.get(phase_id, 1) - 1 < edge.max_iterations

    def begin_reentry(self, rejection: PhaseRejection, run_id: str) -> int:
        """记一条重入事实，返回**新**迭代序号（失败的那次 + 1）。"""
        iteration = self.entries.get(rejection.phase_id, 1) + 1
        self.journal.append({
            "run_id": run_id,
            "phase_id": rejection.phase_id,
            "iteration": iteration,
            "trigger": rejection.trigger.value,
            "verdict_id": rejection.verdict_id,
            "verdict_text": rejection.verdict_text,
        })
        return iteration


def classify_rejection(  # noqa: PLR0913 - 分类器的输入是闭集事实（加参数不减语义）
    *,
    gate_rejected: bool,
    failure_category: str | None,
    audit_incomplete: bool = False,
    review_unavailable: bool = False,
    experiment_failed: bool = False,
    review_rejected: bool = False,
    target_not_met: bool = False,
) -> BackEdgeWhen | None:
    """判负事实 → 闭集里的 `when`；不匹配 ⇒ `None`（走既有 fail 路径）。

    `experiment_failed`（GOAL-20261201-121 EC-04）是**声明事实**（本相声明了沙箱实验）
    **且** 类别是 `EXECUTION_FAILURE` 时才成立的组合：只有「实验执行失败」这一类
    能把脚本交回上游改一版。docker 的 `CONFIGURATION` / `WORKSPACE_FAILURE` / GPU
    异常与 `metrics` 校验失败（`VALIDATION_FAILURE`，走 `gate_rejected`）**不**映射
    到这里 —— 否则回边会把「环境坏了」当成「脚本写错了」而白跑一轮。
    """
    if audit_incomplete:
        return BackEdgeWhen.AUDIT_INCOMPLETE
    if review_unavailable:
        return BackEdgeWhen.REVIEW_UNAVAILABLE
    if review_rejected:
        return BackEdgeWhen.REVIEW_REJECTED
    if target_not_met:
        return BackEdgeWhen.TARGET_NOT_MET
    if experiment_failed and failure_category == FailureCategory.EXECUTION_FAILURE.value:
        return BackEdgeWhen.EXPERIMENT_FAILED
    if gate_rejected or failure_category == FailureCategory.VALIDATION_FAILURE.value:
        return BackEdgeWhen.GATE_REJECTED
    return None


def rejection_for(  # noqa: PLR0913 - 判定输入即契约（相/任务/判词/三类事实/文档）
    state: BackEdgeState | None,
    *,
    run_id: str,
    phase_id: str,
    task_id: str,
    verdict_text: str,
    gate_rejected: bool = False,
    failure_category: str | None = None,
    document: str | None = None,
    experiment_failed: bool = False,
    audit_incomplete: bool = False,
    review_unavailable: bool = False,
    review_rejected: bool = False,
    target_not_met: bool = False,
) -> PhaseRejection | None:
    """可回边 ⇒ `PhaseRejection`；不可（无声明 / 空正文 / 超限）⇒ `None`。"""
    if state is None or not state.declarations.get(phase_id) or not verdict_text.strip():
        return None
    when = classify_rejection(
        gate_rejected=gate_rejected,
        failure_category=failure_category,
        experiment_failed=experiment_failed,
        audit_incomplete=audit_incomplete,
        review_unavailable=review_unavailable,
        review_rejected=review_rejected,
        target_not_met=target_not_met,
    )
    if when is None or not state.can_reenter(phase_id, when):
        return None
    entry = state.entries.get(phase_id, 1)
    return PhaseRejection(
        phase_id=phase_id,
        trigger=when,
        verdict_id=f"{run_id}:phase_rejection:{phase_id}:{entry}",
        verdict_text=verdict_text,
        task_id=task_id,
        document=document,
    )


def _write_json(  # noqa: PLR0913 - 制品写入的参数清单
    store: Any,
    *,
    run_id: str,
    artifact_id: str,
    payload: dict[str, object],
    source_refs: tuple[str, ...],
    classification: str,
) -> Artifact:
    """把 JSON 载荷写成内容寻址制品（digest 由**实际写入的字节**算出）。"""
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    artifact = Artifact(
        id=artifact_id,
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type=AUDIT_MEDIA,
        storage_uri=None,
        source_refs=[f"run:{run_id}", *source_refs],
        classification=classification,
    )
    store.put(artifact, content)
    store.mark(artifact.id, ArtifactState.VERIFIED)
    return artifact


def write_phase_rejection(
    store: Any,
    *,
    run_id: str,
    rejection: PhaseRejection,
    iteration: int,
) -> Artifact:
    """把判负事实写到 `verdict_id` 这个键下，使审计里的引用**可解析**（GOAL-119 EC-02）.

    `iteration` 是**被判负的那次执行**的序号；`iteration_audit.iteration` 是重入后的，
    比它大 1。不读时钟：与 `iteration_audit` 同口径（run 事件流已带时间轴），
    同输入 ⇒ 同字节。
    """
    payload: dict[str, Any] = {
        "run_id": run_id,
        "phase_id": rejection.phase_id,
        "iteration": iteration,
        "trigger": rejection.trigger.value,
        "verdict_id": rejection.verdict_id,
        "verdict_text": rejection.verdict_text,
        "task_id": rejection.task_id,
        "document": rejection.document,
    }
    return _write_json(
        store,
        run_id=run_id,
        artifact_id=rejection.verdict_id,
        payload=payload,
        source_refs=(f"task:{rejection.task_id}", f"phase:{rejection.phase_id}"),
        classification=REJECTION_CLASSIFICATION,
    )


def _register_audit_claim(  # noqa: PLR0913 - 登记面：run/制品/判负/迭代/证据 id 各一件事实
    ledger: Any,
    run_id: str,
    artifact: Artifact,
    rejection: PhaseRejection,
    iteration: int,
    evidence_id: str,
) -> None:
    """审计证据 → Claim + relation（**只登记不挂关系同样读不到** —— 既有读面口径）。"""
    claim = Claim(
        id=f"claim:{artifact.id}",
        statement=(
            f"Run {run_id} recorded {AUDIT_NAME} for phase {rejection.phase_id} "
            f"at iteration {iteration}"
        ),
        status=ClaimStatus.PROPOSED,
        author="system:iteration-audit",
        evidence_relations=[(evidence_id, EvidenceRelationType.SUPPORTS)],
    )
    ledger.register_claim(claim)
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim.id, evidence_id=evidence_id, relation=EvidenceRelationType.SUPPORTS
        )
    )


def _register_audit_evidence(
    ledger: Any,
    run_id: str,
    artifact: Artifact,
    rejection: PhaseRejection,
    iteration: int,
) -> None:
    """审计制品 → SourceRecord + Evidence（读面按证据投影看得见；GOAL-119 EC-05）。

    只 `store.put`/`mark` 的制品不在 evidence 投影里 ⇒ `GET /runs/{id}/artifacts` 与
    采集器的 `iteration_audit_ids` 都看不到它。登记为 **GENERATED** 自产件（不冒充检索
    来源，`EVIDENCE_COVERAGE` 因此不把它算进来）；relation 由 `_register_audit_claim` 挂。
    """
    if ledger is None:
        return
    origin = versioned_origin(
        AUDIT_NAME, run_id, f"{rejection.phase_id}:{iteration}", artifact.digest
    )
    ledger.register_source(
        SourceRecord(
            origin=origin,
            content_digest=str(artifact.digest),
            trust_label=TrustLabel.GENERATED,
            access_time=Timestamp.now(),
            parser_version="iteration-audit-v1",
        )
    )
    evidence = Evidence(
        id=versioned_evidence_id(artifact.id, artifact.digest),
        source_ref=origin,
        content_digest=str(artifact.digest),
        extracted_by="system:iteration-audit",
        captured_at=Timestamp.now(),
        artifact_id=artifact.id,
        run_id=run_id,
    )
    ledger.register_evidence(evidence)
    _register_audit_claim(ledger, run_id, artifact, rejection, iteration, evidence.id)


def _script_change(store: Any, before: dict[str, str], after: dict[str, str]) -> Any:
    """`script_change` 的配对依据是 `supersedes` 链（GOAL-122 EC-04；歧义 ⇒ 点名拒绝）。"""
    plan_ids = sorted({*readings.plan_ids(before), *readings.plan_ids(after)})
    return readings.script_readings(
        before, after, supersedes=readings.plan_supersedes(store, plan_ids)
    )


def write_iteration_audit(  # noqa: PLR0913 - 审计字段即契约
    store: Any,
    *,
    run_id: str,
    rejection: PhaseRejection,
    iteration: int,
    goto: str,
    before: dict[str, str],
    ledger: Any = None,
) -> Artifact:
    """重入执行完之后落 `iteration_audit`（+ 改动前快照），返回审计制品。

    **幂等**：同一 `(run, phase, iteration)` 的审计已存在 ⇒ 原样返回、**不重写**
    （GOAL-20261215-126 EC-06：resume 收口不得产生第二份审计）。
    """
    audit_id = f"{run_id}:{AUDIT_NAME}:{rejection.phase_id}:{iteration}"
    existing = store.meta(audit_id)
    if existing is not None:
        return cast(Artifact, existing)
    after = run_artifact_snapshot(store, run_id)
    changes = diff_artifacts(before, after)
    prefix = f"{run_id}:{AUDIT_NAME}:{rejection.phase_id}:{iteration}"
    refs = (f"task:{rejection.task_id}", f"phase:{rejection.phase_id}")
    snapshot_id = _write_before_snapshot(store, run_id, prefix, changes, before, refs)
    write_phase_rejection(store, run_id=run_id, rejection=rejection, iteration=iteration - 1)
    audit = {
        "run_id": run_id,
        "phase_id": rejection.phase_id,
        "iteration": iteration,
        "trigger": rejection.trigger.value,
        "verdict_id": rejection.verdict_id,
        "verdict_text": rejection.verdict_text,
        "document": rejection.document,
        "changes": changes,
        "script_change": _script_change(store, before, after),
        "basis": audit_basis(rejection, iteration=iteration, goto=goto),
        "before_snapshot_id": snapshot_id,
        "after_digests": {item["artifact_id"]: item["digest_after"] for item in changes},
    }
    artifact = _write_json(
        store,
        run_id=run_id,
        artifact_id=prefix,
        payload=audit,
        source_refs=refs,
        classification=AUDIT_CLASSIFICATION,
    )
    _register_audit_evidence(ledger, run_id, artifact, rejection, iteration)
    return artifact


def _write_before_snapshot(  # noqa: PLR0913 - 快照写入的参数清单
    store: Any,
    run_id: str,
    prefix: str,
    changes: list[dict[str, object]],
    before: dict[str, str],
    refs: tuple[str, ...],
) -> str | None:
    """改动前的文本只落**真正变过**的那些制品（可据此独立重算 `changes`）。"""
    changed = {
        str(item["artifact_id"]): before[str(item["artifact_id"])]
        for item in changes
        if item["artifact_id"] in before
    }
    if not changed:
        return None
    snapshot_id = f"{prefix}:before"
    _write_json(
        store,
        run_id=run_id,
        artifact_id=snapshot_id,
        payload={"artifacts": changed},
        source_refs=refs,
        classification="iteration_audit_snapshot",
    )
    return snapshot_id


__all__ = [
    "AUDIT_NAME",
    "REENTRY_CLASSIFICATION",
    "REJECTION_CLASSIFICATION",
    "BackEdgeState",
    "PhaseRejection",
    "classify_rejection",
    "diff_artifacts",
    "rejection_for",
    "run_artifact_snapshot",
    "write_iteration_audit",
    "write_phase_rejection",
]
