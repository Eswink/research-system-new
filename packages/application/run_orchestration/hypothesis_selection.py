"""选择门的确定性执行体与深度分析视图（GOAL-20261220-131 EC-03）。

从 `hypothesis_gate` 拆出（该文件贴 450 行硬上限）：本模块只放执行体
`execute_hypothesis_selection` / `register_and_gate_hypothesis` / 深度分析视图。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from packages.application.run_orchestration.hypothesis_gate import (
    SELECTION_GATE_PREFIX,
    HypothesisAdmission,
    HypothesisAssemblyError,
    assemble_hypothesis_set,
)
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.hypotheses import HypothesisSet
from packages.domain.tasks import ResearchTask


@dataclass(frozen=True, slots=True)
class HypothesisSelectionAdmission:
    """选择门确定性任务的产物（制品 + 选择门 context）。"""

    hypothesis_set: HypothesisSet
    selected_id: str
    gate_context: str
    artifact: Artifact
    payload: dict[str, object]


def execute_hypothesis_selection(
    deps: Any,
    task: ResearchTask,
    contract: Any,
    spec_context: Any,
) -> Any:
    """契约声明 `hypothesis_selection` ⇒ 确定性任务（不建会话）。

    装配 → `HypothesisStore.save` → 写 `hypothesis_set` 制品（经 claim 可达）→ 注册选择门。
    无 store / 装配失败 ⇒ 点名失败（不静默跳过）。
    """
    from packages.application.run_orchestration.task_executor import TaskExecutionResult

    del contract
    artifacts = getattr(deps, "artifacts", None)
    if artifacts is None:
        return _failed(task, "contract declares hypothesis_selection but no artifacts store")
    run = getattr(spec_context, "run", None)
    project_id = str(getattr(run, "project_id", "") or "default")
    try:
        admission = assemble_hypothesis_set(
            artifacts, getattr(deps, "ledger", None), task=task, project_id=project_id
        )
    except HypothesisAssemblyError as error:
        return _failed(task, str(error), _category("VALIDATION_FAILURE"))
    store = getattr(deps, "hypothesis_store", None)
    if store is None:
        return _failed(
            task,
            "contract declares hypothesis_selection but no hypothesis store is wired "
            "(HypothesisStore is required to land the set; refusing to fake it)",
            _category("CONFIGURATION"),
        )
    store.save(admission.hypothesis_set)
    landed = _land(deps, task, admission)
    return TaskExecutionResult(
        task=task,
        outcome="SUCCEEDED",
        message=(
            f"hypothesis set {landed.hypothesis_set.id} saved "
            f"({len(landed.hypothesis_set.candidates)} candidates; selected={landed.selected_id})"
        ),
        hypothesis_outcome=landed,
    )


def _category(name: str) -> Any:
    from packages.domain.enums import FailureCategory

    return FailureCategory[name]


def _land(
    deps: Any, task: ResearchTask, admission: HypothesisAdmission
) -> HypothesisSelectionAdmission:
    run_id = str(task.run_id.value)
    payload: dict[str, object] = {
        "hypothesis_set_id": admission.hypothesis_set.id,
        "selected_id": admission.selected_id,
        "candidate_count": len(admission.hypothesis_set.candidates),
        "digest": str(admission.hypothesis_set.digest),
    }
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    artifact = Artifact(
        id=f"{run_id}:hypothesis_selection",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        storage_uri=None,
        created_by="system:hypothesis-selector",
        source_refs=[f"run:{run_id}", f"task:{task.id.value}"],
        classification="hypothesis_set",
    )
    deps.artifacts.put(artifact, content)
    _register_evidence(deps, task, artifact, run_id, admission)
    approvals = getattr(deps, "approvals", None)
    if approvals is not None:
        from packages.application.ports.approval_store import ApprovalSpec

        approvals.register(
            ApprovalSpec(
                run_id=run_id,
                action=f"{SELECTION_GATE_PREFIX}{task.contract_id or 'select'}",
                risk="HUMAN_GATE",
                context=admission.gate_context,
                policy_source="hypothesis-selection",
                requested_event_id="",
            )
        )
    return HypothesisSelectionAdmission(
        hypothesis_set=admission.hypothesis_set,
        selected_id=admission.selected_id,
        gate_context=admission.gate_context,
        artifact=artifact,
        payload=payload,
    )


def _record_claim(
    ledger: Any, task: ResearchTask, evidence: Any, run_id: str, admission: HypothesisAdmission
) -> None:
    """把一个 claim + SUPPORTS 关系挂到已有证据上（与 `_register_evidence` 同一口径）。"""
    from packages.domain.evidence import Claim, ClaimStatus, EvidenceRelation, EvidenceRelationType

    claim = Claim(
        id=f"claim:{task.id.value}:hypothesis",
        statement=(
            f"Run {run_id} produced a HypothesisSet of "
            f"{len(admission.hypothesis_set.candidates)} candidates; user selection gate "
            f"registered (selected={admission.selected_id})"
        ),
        status=ClaimStatus.PROPOSED,
        author="system:hypothesis-selector",
        evidence_relations=[(evidence.id, EvidenceRelationType.SUPPORTS)],
    )
    ledger.register_claim(claim)
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim.id,
            evidence_id=evidence.id,
            relation=EvidenceRelationType.SUPPORTS,
        )
    )


def _register_evidence(
    deps: Any,
    task: ResearchTask,
    artifact: Artifact,
    run_id: str,
    admission: HypothesisAdmission,
) -> None:
    ledger = getattr(deps, "ledger", None)
    if ledger is None:
        return
    from packages.domain.enums import TrustLabel
    from packages.domain.evidence import Evidence, SourceRecord

    evidence = Evidence(
        id=f"evidence:{artifact.id}",
        source_ref=f"hypothesis-set:{run_id}:{admission.hypothesis_set.id}",
        content_digest=str(artifact.digest),
        extracted_by="system:hypothesis-selector",
        captured_at=Timestamp.now(),
        artifact_id=artifact.id,
        run_id=run_id,
    )
    ledger.register_source(
        SourceRecord(
            origin=evidence.source_ref,
            content_digest=str(artifact.digest),
            trust_label=TrustLabel.GENERATED,
            access_time=Timestamp.now(),
            parser_version="hypothesis-selector-v1",
        )
    )
    ledger.register_evidence(evidence)
    _record_claim(ledger, task, evidence, run_id, admission)


def _failed(task: ResearchTask, message: str, category: Any = None) -> Any:
    from packages.application.run_orchestration.task_executor import TaskExecutionResult
    from packages.domain.enums import FailureCategory

    return TaskExecutionResult(
        task=task,
        outcome="FAILED",
        message=message,
        failure_category=category or FailureCategory.CONFIGURATION,
    )


def register_and_gate_hypothesis(deps: Any, tctx: Any, execution: Any) -> Any:
    """选择门任务：登记制品、过验收门、返回等待用户选择标记。"""
    from dataclasses import replace

    from packages.application.run_orchestration.acceptance_observation import (
        record_acceptance_evaluation,
    )
    from packages.application.run_orchestration.phase_failures import failure_step
    from packages.application.run_orchestration.result_handler import ResultRegistration
    from packages.application.run_orchestration.task_phase_helpers import (
        evaluate_gate,
        finish_task_step,
        gate_rejection_reason,
    )

    admission = execution.hypothesis_outcome
    assert isinstance(admission, HypothesisSelectionAdmission)
    registration = ResultRegistration(
        artifacts=(admission.artifact,),
        self_artifact_ids=frozenset({admission.artifact.id}),
    )
    session_result = _session_result(admission)
    gate = evaluate_gate(deps, tctx, registration, session_result)
    record_acceptance_evaluation(deps, tctx, gate)
    if not gate.passed:
        return failure_step(
            deps,
            tctx,
            f"task {tctx.task.id.value} rejected by acceptance gate "
            f"({gate_rejection_reason(gate)})",
            False,
            gate_rejected=True,
        )
    step = finish_task_step(
        deps,
        tctx,
        registration,
        gate,
        producer=f"selector:{tctx.spec_context.agent.id}",
    )
    return replace(step, awaiting_selection=admission.gate_context)


def _session_result(admission: HypothesisSelectionAdmission) -> Any:
    from packages.application.ports.agent_runtime import AgentSessionResult
    from packages.domain.session_state import AgentSessionState

    return AgentSessionResult(
        session_id=f"selector:{admission.hypothesis_set.run_id}",
        status=AgentSessionState.State.SUCCEEDED,
        structured_output={"hypothesis_selection": dict(admission.payload)},
    )


def selection_gate_deep_analysis_view(hypothesis_set: HypothesisSet) -> str:
    """深度分析相的选择上下文段（选中候选 + 其余候选的秩序列，有界）。"""
    selected = hypothesis_set.selected_candidate
    lines = [
        "SELECTED HYPOTHESIS (the user's pick from the selection gate; deepen this one)",
        "",
        f"- selected: {selected.id} (rank {selected.rank}): {selected.statement}",
        f"- evidence: {', '.join(selected.evidence_refs)}",
    ]
    if selected.rationale:
        lines.append(f"- rationale: {selected.rationale}")
    others = ", ".join(f"{item.id}#{item.rank}" for item in hypothesis_set.rejected)
    if others:
        lines.append(f"- ranked alternatives (not selected): {others}")
    lines.append("")
    return "\n".join(lines)


__all__ = [
    "HypothesisSelectionAdmission",
    "execute_hypothesis_selection",
    "register_and_gate_hypothesis",
    "selection_gate_deep_analysis_view",
]
