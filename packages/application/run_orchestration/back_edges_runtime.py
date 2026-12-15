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
import re
from dataclasses import dataclass, field
from typing import Any, cast

from packages.application.run_orchestration import script_readings as readings
from packages.application.run_orchestration.artifact_lineage import (
    versioned_evidence_id,
    versioned_origin,
)
from packages.application.run_orchestration.audit_basis import audit_basis
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import ArtifactState, FailureCategory, TrustLabel
from packages.domain.events import EventType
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
AUDIT_CLASSIFICATION = "iteration_audit"
#: 判负事实自己的分类：`verdict_id` 键下的那条记录（GOAL-119 EC-02）。
REJECTION_CLASSIFICATION = "phase_rejection"
#: 重入事实的**先写**记录（GOAL-20261215-126 EC-06）：在跑后缀**之前**落盘，
#: crash 后 `resume_rebuilt` 据此续回同一后缀（迭代号 / 判词 / goto / 改动前快照）。
REENTRY_CLASSIFICATION = "iteration_reentry"
#: 单个制品进入前后快照的上限（超过则**不参与** diff；审计里点名缺席而不是猜内容）。
MAX_SNAPSHOT_BYTES = 262_144

_CITATION = re.compile(r"\[(\d+)\]")
_HEADING = re.compile(r"^#{1,3} .+$", re.M)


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

    @classmethod
    def from_plan(cls, plan: Any) -> BackEdgeState | None:
        """编译产物 → 状态；没有任何 `on_result` ⇒ `None`（执行面逐字节不变）。"""
        declarations = {
            phase.id: tuple(phase.on_result) for phase in plan.phases if phase.on_result
        }
        return cls(declarations=declarations) if declarations else None

    def seed_from_events(self, events: Any, run_id: str) -> None:
        """从**持久事件**恢复每相进入次数（GOAL-20261215-126 EC-06）。

        重启后 `BackEdgeState` 若是从 plan 重建，`entries` 归零 ⇒ `max_iterations`
        可被重启绕过。`phase.started` 的 `iteration` 就是进入次数（1-based 连续），
        取每个相的最大值即可；缺该字段的旧事件不参与（不猜）。
        """
        published = getattr(events, "published", ())
        if callable(published):
            published = published()
        for envelope in published:
            if str(getattr(envelope, "run_id", "") or "") != run_id:
                continue
            if getattr(envelope, "event_type", None) is not EventType.PHASE_STARTED:
                continue
            payload = getattr(envelope, "payload", None) or {}
            phase_id = payload.get("phase_id")
            iteration = payload.get("iteration")
            if isinstance(phase_id, str) and phase_id and isinstance(iteration, int):
                self.entries[phase_id] = max(self.entries.get(phase_id, 0), iteration)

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


def classify_rejection(
    *,
    gate_rejected: bool,
    failure_category: str | None,
    audit_incomplete: bool = False,
    review_unavailable: bool = False,
    experiment_failed: bool = False,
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
) -> PhaseRejection | None:
    """可回边 ⇒ `PhaseRejection`；不可（无声明 / 空正文 / 超限）⇒ `None`。"""
    if state is None or not state.declarations.get(phase_id) or not verdict_text.strip():
        return None
    when = classify_rejection(
        gate_rejected=gate_rejected,
        failure_category=failure_category,
        experiment_failed=experiment_failed,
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


def _citations(text: str) -> set[int]:
    return {int(mark) for mark in _CITATION.findall(text)}


def _sections(text: str) -> set[str]:
    return set(_HEADING.findall(text))


def diff_artifacts(before: dict[str, str], after: dict[str, str]) -> list[dict[str, object]]:
    """两版 run 制品文本 → 结构化改动清单（引用编号 / 小节标题 / 内容变化）。

    **脚本级读数**（GOAL-20261201-121 EC-05）：计划制品里若有模型撰写的脚本，
    逐条给出它**前后**的 digest 与行数 —— 与实验请求里的 `code_digest` 同一算法
    （`Digest.of_bytes(脚本正文)`），因此「写进计划的脚本」与「真跑的那段代码」
    可逐字节对账；取不到脚本 ⇒ 四个字段全 `None`（不猜）。
    """
    changes: list[dict[str, object]] = []
    for artifact_id in sorted(set(before) | set(after)):
        old, new = before.get(artifact_id), after.get(artifact_id)
        if old == new:
            continue
        old_text, new_text = old or "", new or ""
        old_script, new_script = readings.script_in(old_text), readings.script_in(new_text)
        entry: dict[str, object] = {
            "artifact_id": artifact_id,
            "digest_before": None if old is None else readings.text_digest(old),
            "digest_after": None if new is None else readings.text_digest(new),
            "script_digest_before": (
                None if old_script is None else readings.text_digest(old_script)
            ),
            "script_digest_after": (
                None if new_script is None else readings.text_digest(new_script)
            ),
            "script_lines_before": None if old_script is None else readings.line_count(old_script),
            "script_lines_after": None if new_script is None else readings.line_count(new_script),
            "added_citations": sorted(_citations(new_text) - _citations(old_text)),
            "removed_citations": sorted(_citations(old_text) - _citations(new_text)),
            "added_sections": sorted(_sections(new_text) - _sections(old_text)),
            "removed_sections": sorted(_sections(old_text) - _sections(new_text)),
        }
        structural = ("added_citations", "removed_citations", "added_sections", "removed_sections")
        if not any(entry[key] for key in structural):
            entry["content_changed"] = True
        changes.append(entry)
    return changes


#: 审计自己的**记账制品**：不得参与 `changes` 的 diff（否则第二次重入会把第一份审计
#: 当成「研究改动」；更糟的是重入先写记录，after 快照会把它读成一条新增）。
_BOOKKEEPING_CLASSIFICATIONS = frozenset({
    REENTRY_CLASSIFICATION,
    AUDIT_CLASSIFICATION,
    REJECTION_CLASSIFICATION,
    "iteration_audit_snapshot",
})


def run_artifact_snapshot(store: Any, run_id: str) -> dict[str, str]:
    """run 作用域制品的文本快照（`source_refs` 含 `run:<id>`；二进制/超限**跳过**）。

    审计自己的记账制品（重入记录 / 审计 / 快照 / 判负记录）**不进快照** —— 它们不是
    研究产出，出现在 `changes` 里会让「重入改了什么」失真。
    """
    snapshot: dict[str, str] = {}
    for meta in store.list_refs():
        if f"run:{run_id}" not in meta.source_refs:
            continue
        if str(getattr(meta, "classification", "")) in _BOOKKEEPING_CLASSIFICATIONS:
            continue
        if meta.size_bytes > MAX_SNAPSHOT_BYTES:
            continue
        try:
            snapshot[meta.id] = store.get(meta.id).decode("utf-8")
        except Exception:  # noqa: BLE001 - 二进制/已删/缺 blob：不参与 diff（不猜内容）
            continue
    return snapshot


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


def back_edge_state(plan: Any, *, events: Any = None, run_id: str = "") -> BackEdgeState | None:
    """编译产物 → 回边状态；给了持久事件面就**恢复进入次数**（重启不归零）。"""
    state = BackEdgeState.from_plan(plan)
    if state is not None and events is not None:
        state.seed_from_events(events, run_id)
    return state


def reentry_record_id(run_id: str, rejection: PhaseRejection, iteration: int) -> str:
    """重入事实的制品 id（与审计 id 同一坐标，分类不同）。"""
    return f"{run_id}:{REENTRY_CLASSIFICATION}:{rejection.phase_id}:{iteration}"


def write_reentry_record(  # noqa: PLR0913 - 重入事实的字段清单（run/判负/迭代/goto/快照）
    store: Any,
    *,
    run_id: str,
    rejection: PhaseRejection,
    iteration: int,
    goto: str,
    before: dict[str, str],
) -> Artifact:
    """**跑后缀之前**落重入事实（被拒相 / 迭代号 / verdict_id / goto / 改动前快照）。

    没有这一条，进程在重入后缀里崩溃后 `resume_rebuilt` 只能看到「初始幂等键」的任务，
    整个 `@iteration` 后缀会被当成从未存在（GOAL-125 `W-14`）。
    """
    payload: dict[str, Any] = {
        "run_id": run_id,
        "phase_id": rejection.phase_id,
        "trigger": rejection.trigger.value,
        "verdict_id": rejection.verdict_id,
        "verdict_text": rejection.verdict_text,
        "task_id": rejection.task_id,
        "document": rejection.document,
        "iteration": iteration,
        "goto": goto,
        "before": dict(before),
    }
    return _write_json(
        store,
        run_id=run_id,
        artifact_id=reentry_record_id(run_id, rejection, iteration),
        payload=payload,
        source_refs=(f"task:{rejection.task_id}", f"phase:{rejection.phase_id}"),
        classification=REENTRY_CLASSIFICATION,
    )


def pending_reentry(store: Any, run_id: str) -> dict[str, Any] | None:
    """本 run **尚未收口**的重入事实（有记录、无 `iteration_audit`）；缺 ⇒ `None`。

    多条候选（历次重入都留了记录）时取**迭代号最大**的那条 —— 一次只能有一个 pending
    后缀在跑；已完成的重入有审计制品，因此不在此列。
    """
    pending: list[dict[str, Any]] = []
    for meta in store.list_refs():
        if str(getattr(meta, "classification", "")) != REENTRY_CLASSIFICATION:
            continue
        if f"run:{run_id}" not in getattr(meta, "source_refs", ()):
            continue
        try:
            payload = json.loads(store.get(meta.id).decode("utf-8"))
        except Exception:  # noqa: BLE001 - 读不出就不当作可续事实（不猜）
            continue
        phase_id = payload.get("phase_id")
        iteration = payload.get("iteration")
        if not isinstance(phase_id, str) or not isinstance(iteration, int):
            continue
        audit_id = f"{run_id}:{AUDIT_NAME}:{phase_id}:{iteration}"
        if store.meta(audit_id) is None:
            pending.append(payload)
    return max(pending, key=lambda item: int(item["iteration"])) if pending else None


def rejection_from_record(record: dict[str, Any]) -> PhaseRejection:
    """重入记录 → `PhaseRejection`（字段同源；trigger 走闭集解析）。"""
    return PhaseRejection(
        phase_id=str(record["phase_id"]),
        trigger=BackEdgeWhen(str(record["trigger"])),
        verdict_id=str(record["verdict_id"]),
        verdict_text=str(record["verdict_text"]),
        task_id=str(record["task_id"]),
        document=None if record.get("document") is None else str(record["document"]),
    )


def finish_pending_reentry(deps: Any, ctx: Any) -> None:
    """续跑收口：把 pending 重入的 `iteration_audit` 写**一次**（已有 ⇒ 不重写）。"""
    record = getattr(deps, "pending_reentry", None)
    if not record:
        return
    rejection = rejection_from_record(record)
    audit_id = f"{ctx.run_id}:{AUDIT_NAME}:{rejection.phase_id}:{int(record['iteration'])}"
    if deps.artifacts.meta(audit_id) is not None:
        return
    write_iteration_audit(
        deps.artifacts,
        run_id=ctx.run_id,
        rejection=rejection,
        iteration=int(record["iteration"]),
        goto=str(record["goto"]),
        before=dict(record.get("before") or {}),
        ledger=deps.ledger,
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
    # GOAL-122 EC-04（`W-29`）：`script_change` 的配对依据是 `supersedes` 链，不是
    # id 后缀启发式。链从**制品店**读（快照只有文本）；歧义 ⇒ `ScriptPairingError` 点名，
    # 不写一个猜的读数。
    plan_ids = sorted({*readings.plan_ids(before), *readings.plan_ids(after)})
    audit = {
        "run_id": run_id,
        "phase_id": rejection.phase_id,
        "iteration": iteration,
        "trigger": rejection.trigger.value,
        "verdict_id": rejection.verdict_id,
        "verdict_text": rejection.verdict_text,
        "document": rejection.document,
        "changes": changes,
        "script_change": readings.script_readings(
            before, after, supersedes=readings.plan_supersedes(store, plan_ids)
        ),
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
    "back_edge_state",
    "classify_rejection",
    "diff_artifacts",
    "finish_pending_reentry",
    "pending_reentry",
    "reentry_record_id",
    "rejection_for",
    "rejection_from_record",
    "run_artifact_snapshot",
    "write_iteration_audit",
    "write_phase_rejection",
    "write_reentry_record",
]
