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
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from packages.application.run_orchestration.artifact_lineage import (
    versioned_evidence_id,
    versioned_origin,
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
AUDIT_CLASSIFICATION = "iteration_audit"
#: 判负事实自己的分类：`verdict_id` 键下的那条记录（GOAL-119 EC-02）。
REJECTION_CLASSIFICATION = "phase_rejection"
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


def _digest(text: str) -> str:
    return str(Digest.of_bytes(text.encode("utf-8")))


def _line_count(text: str) -> int:
    """行数（空文本 0；末尾换行不多算一行 —— 与编辑器读数同口径）。"""
    if not text:
        return 0
    return len(text.splitlines())


def _script_in(text: str) -> str | None:
    """制品正文里的**模型撰写脚本**（只有 authored 设计块才有；否则 `None`）。

    复用**既有的**设计块读取口径（`design_from_plan.design_block_in`：直形态与交付物
    信封两种形态都认），不在这里新造第二套解析；函数内 import 只为避免模块级环。
    """
    from packages.application.experiments.design_from_plan import design_block_in
    from packages.application.experiments.design_script import SCRIPT_TEXT_KEY

    try:
        payload: Any = json.loads(text)
    except ValueError:
        return None
    if not isinstance(payload, Mapping):
        return None
    design = design_block_in(payload)
    if not isinstance(design, Mapping):
        return None
    script = design.get(SCRIPT_TEXT_KEY)
    return script if isinstance(script, str) else None


def script_readings(before: dict[str, str], after: dict[str, str]) -> dict[str, object]:
    """**脚本级**前后读数（GOAL-20261201-121 EC-05）：计划制品的脚本 digest 与行数。

    为什么不能只看逐制品 `changes`：L2 重入是**新任务**写**新**计划制品（id 不同）⇒
    改动会拆成「增新」一条（旧制品仍在场），脚本的「前」与「后」因此落在不同制品里。
    本函数按**计划制品的后缀**把两版脚本配成一对：优先取**只在一侧出现**的那份
    （前 = 只在 before、后 = 只在 after 的计划制品），两侧同 id 时退回该 id 的各自正文。
    取不到 ⇒ 相应字段 `None`（不猜；解析口径与 `_script_in` 同一份）。
    """
    old_id, old_script = _plan_script(before, prefer_absent=set(after))
    new_id, new_script = _plan_script(after, prefer_absent=set(before))
    return {
        "plan_before": old_id,
        "plan_after": new_id,
        "digest_before": None if old_script is None else _digest(old_script),
        "digest_after": None if new_script is None else _digest(new_script),
        "lines_before": None if old_script is None else _line_count(old_script),
        "lines_after": None if new_script is None else _line_count(new_script),
        "changed": old_script != new_script,
    }


def _plan_script(
    snapshot: dict[str, str], *, prefer_absent: set[str]
) -> tuple[str | None, str | None]:
    from packages.application.experiments.design_from_plan import PLAN_ARTIFACT_NAME

    found: list[tuple[str, str]] = []
    for artifact_id in sorted(snapshot):
        if not artifact_id.endswith(f":{PLAN_ARTIFACT_NAME}"):
            continue
        script = _script_in(snapshot[artifact_id])
        if script is not None:
            found.append((artifact_id, script))
    # 优先「只在这一侧出现」的计划制品（重入换 id 的常态）；同 id 改写时退回最后一份。
    only_here = [item for item in found if item[0] not in prefer_absent]
    candidates = only_here or found
    return candidates[-1] if candidates else (None, None)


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
        old_script, new_script = _script_in(old_text), _script_in(new_text)
        entry: dict[str, object] = {
            "artifact_id": artifact_id,
            "digest_before": None if old is None else _digest(old),
            "digest_after": None if new is None else _digest(new),
            "lines_before": None if old is None else _line_count(old),
            "lines_after": None if new is None else _line_count(new),
            "script_digest_before": None if old_script is None else _digest(old_script),
            "script_digest_after": None if new_script is None else _digest(new_script),
            "script_lines_before": None if old_script is None else _line_count(old_script),
            "script_lines_after": None if new_script is None else _line_count(new_script),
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


def run_artifact_snapshot(store: Any, run_id: str) -> dict[str, str]:
    """run 作用域制品的文本快照（`source_refs` 含 `run:<id>`；二进制/超限**跳过**）。"""
    snapshot: dict[str, str] = {}
    for meta in store.list_refs():
        if f"run:{run_id}" not in meta.source_refs:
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
    payload = {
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
    """重入执行完之后落 `iteration_audit`（+ 改动前快照），返回审计制品。"""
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
        # GOAL-119 EC-04：被拒文档（`manuscript` / `revision`；无归属 ⇒ `null`）。
        "document": rejection.document,
        "changes": changes,
        # GOAL-121 EC-05：脚本级前后读数（计划制品的脚本 digest + 行数；与逐制品
        # `changes` 并列 —— 重入会写**新**计划制品，脚本的「前/后」不在同一条里）。
        "script_change": script_readings(before, after),
        "basis": (
            f"{rejection.trigger.value} at iteration {iteration - 1} "
            f"({rejection.verdict_id}); re-entered {goto}"
        ),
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
