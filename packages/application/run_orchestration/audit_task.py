"""复现性审计的**执行体**：契约声明 `audit` ⇒ 按本 run 的持久事实写一份可复检凭证。

**它补哪一格**（GOAL-20261125-117 EC-03）：`reproducibility_auditor` 在旗舰协议里
**一次都没被点名**（建档读数 27 个角色只用 8 个），而「manifest 冻结 + 证据链 + 双模型评审」
恰是本仓最强的差异面。本模块把这一相接上：本 run 走完之后，由**装配面**（不是模型）把
「这次 run 到底锚在什么上、拿什么去复检、指纹到底验没验」写成一个制品。

**为什么是确定性的**（与 `report_task` 同一条理由，另有更强的理由）：审计的内容是**事实**
（digest / 证据 id / 命令 / 指纹状态）。让模型来写会引入不可核的散文，而「可复检」正是这份
制品的全部意义 —— 一条模型编的复检命令比没有更糟。

**判的是什么**：审计**被激活**且**如实**：`manifest_digest` 与本 run 的冻结事实逐字相同、
`evidence_ids` 是本 run 证据的真实集合、`recheck_command` 指向树里真实存在的脚本、
`runtime_fingerprint.status` 缺观测就写 `NOT_VERIFIED`（**不**写成已验证）。

**不判什么**：「复现成功」。同一份代码在两次 run 上给出同样的 digest 是**可重复配置**，
不是「模型可复现」（AGENTS.md §4 的边界，逐字不动）。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from packages.application.model_relay.fingerprint import endpoint_config_digest
from packages.application.ports.agent_runtime import AgentSessionResult
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.evidence_ledger import EvidenceLedger
from packages.application.run_orchestration.acceptance_observation import (
    record_acceptance_evaluation,
)
from packages.application.run_orchestration.phase_failures import failure_step
from packages.application.run_orchestration.report_facts import evidence_of_run
from packages.application.run_orchestration.result_handler import ResultRegistration
from packages.application.run_orchestration.task_executor import (
    SessionSpecContext,
    TaskExecutionResult,
)
from packages.application.run_orchestration.task_phase_helpers import (
    evaluate_gate,
    finish_task_step,
    gate_rejection_reason,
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
from packages.domain.session_state import AgentSessionState
from packages.domain.tasks import ResearchTask, TaskContract

#: 制品名（与协议相 `outputs` 逐字一致）。
AUDIT_ARTIFACT_NAME = "reproducibility_audit"
AUDIT_MIME = "application/json"
#: 复检命令指向的脚本（树里真实存在；只读 / 零出网 / 零模型）。
RECHECK_TOOL = "tools/verify_run_reproducibility.py"
AUDITOR = "system:reproducibility-auditor"

#: 指纹状态闭集（与 AGENTS.md §4 的措辞同源）。
NOT_VERIFIED = "NOT_VERIFIED"


@dataclass(frozen=True, slots=True)
class AuditTaskDeps:
    """审计的装配面：制品、证据账本、以及（可选）端点。**

    `endpoint` / `model` 取自本相解析出的执行目标（`SessionSpecContext`），只用来算
    **配置侧**的 digest —— 返回侧（模型自己报的名字）审计器看不到，所以状态恒为
    `NOT_VERIFIED`，这不因为「配好了端点」而升级。
    """

    artifacts: ArtifactStore
    ledger: EvidenceLedger | None = None
    actor: str = AUDITOR


@dataclass(frozen=True, slots=True)
class AuditAdmission:
    """一次审计的产物（登记面与判据共用）。"""

    artifact: Artifact
    payload: dict[str, Any]
    evidence: Evidence
    claim: Any | None = None


def recheck_command(run_id: str) -> str:
    """复检命令（模板化，带 `--run-id`；脚本在树里，dry-run 可执行）。"""
    return f"uv run --frozen --no-sync python -B {RECHECK_TOOL} --run-id {run_id}"


def _text(value: Any) -> str | None:
    """任何 digest 形态 → 字符串（`Digest` 的 `str()` 就是 `sha256:<hex>`）；缺省 None。"""
    return None if value is None else str(value)


def build_audit_payload(  # noqa: PLR0913 - 事实清单式入参：少一个就得让调用方先拼对象
    *,
    run: Any,
    run_id: str,
    evidence_ids: list[str],
    artifact_ids: list[str],
    endpoint: Any = None,
    model: Any = None,
) -> dict[str, Any]:
    """本 run 的审计载荷（**纯函数**：判据直接喂事实进来对拍）。

    四个必需字段（EC-03）：`manifest_digest` / `evidence_ids` / `recheck_command` /
    `runtime_fingerprint`（含 `status`）。其余是**可复核的补充**：语义 digest、协议正文
    digest、制品清单 —— 让复检者不必先信这份制品就能重算。
    """
    fingerprint: dict[str, Any] = {
        "status": NOT_VERIFIED,
        "reason": (
            "the auditor sees the configured endpoint only; the returned model identifier and "
            "system fingerprint are not readable from this assembly"
        ),
        "requested_model_id": getattr(model, "name", None),
        "endpoint_config_digest": None,
        "returned_model_identifier": None,
        "system_fingerprint": None,
    }
    if endpoint is not None:
        try:
            fingerprint["endpoint_config_digest"] = str(endpoint_config_digest(endpoint))
        except (AttributeError, TypeError, ValueError):
            fingerprint["endpoint_config_digest"] = None
    manifest = getattr(run, "manifest_digest", None)
    semantic = getattr(run, "manifest_semantic_digest", None)
    protocol_body = getattr(run, "protocol_body", None)
    return {
        "schema_version": "reproducibility-audit-v1",
        "run_id": run_id,
        "protocol_id": str(getattr(run, "protocol_id", "") or ""),
        "manifest_digest": str(manifest) if manifest is not None else None,
        "manifest_semantic_digest": str(semantic) if semantic is not None else None,
        "protocol_body_digest": _text(getattr(protocol_body, "digest", None)),
        "evidence_ids": sorted(evidence_ids),
        "artifact_ids": sorted(artifact_ids),
        "recheck_command": recheck_command(run_id),
        "runtime_fingerprint": fingerprint,
        "captured_at": Timestamp.now().value.isoformat(),
        "created_by": AUDITOR,
    }


def execute_audit_task(
    deps: AuditTaskDeps,
    task: ResearchTask,
    contract: TaskContract,
    spec_context: SessionSpecContext,
    trace_id: str,
) -> TaskExecutionResult:
    """一次审计任务（契约声明 `audit` ⇒ 派发到这里；**不**建会话）。"""
    del trace_id  # 本任务的执行体不是会话，没有会话级标识可用
    run = spec_context.run
    if run is None:
        return _audit_incomplete(
            task,
            f"contract {contract.id} declares an audit but this run carries no RunContext entity: "
            "the audit anchors on the frozen manifest",
        )
    run_id = str(task.run_id.value)
    evidence = evidence_of_run(deps.ledger, run_id) if deps.ledger is not None else ()
    artifact_ids = sorted(
        str(item.id) for item in deps.artifacts.list_refs() if str(item.id).startswith(f"{run_id}:")
    )
    payload = build_audit_payload(
        run=run,
        run_id=run_id,
        evidence_ids=[str(item.id) for item in evidence],
        artifact_ids=artifact_ids,
        endpoint=spec_context.endpoint,
        model=spec_context.model,
    )
    missing = _missing_required_facts(payload)
    if missing:
        return _audit_incomplete(
            task,
            f"reproducibility audit payload is incomplete: missing required fact(s) "
            f"{', '.join(missing)} (the audit cannot anchor on absent facts)",
        )
    admission = _admit(deps, task, run_id, payload)
    return TaskExecutionResult(
        task=task,
        outcome="SUCCEEDED",
        audit_outcome=admission,
        attempts=task.attempt,
        message=(
            f"reproducibility audit written for run {run_id}: "
            f"manifest={payload['manifest_digest']} evidence={len(payload['evidence_ids'])} "
            f"fingerprint={payload['runtime_fingerprint']['status']}"
        ),
    )


def dispatch_audit(deps: Any, tctx: Any) -> TaskExecutionResult:
    """契约**声明了**「由审计器执行」⇒ 交给装配方声明的缝（未接线 ⇒ 点名拒绝）。"""
    runner = deps.audit_task
    if runner is None:
        return _failed(
            tctx.task,
            f"contract {tctx.contract.id} declares an audit but no reproducibility auditor is "
            "wired into this assembly",
            FailureCategory.CONFIGURATION,
        )
    return runner(tctx.task, tctx.contract, tctx.spec_context, tctx.ctx.trace_id)  # type: ignore[no-any-return]


def _admit(
    deps: AuditTaskDeps, task: ResearchTask, run_id: str, payload: dict[str, Any]
) -> AuditAdmission:
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    artifact = Artifact(
        id=f"{run_id}:{AUDIT_ARTIFACT_NAME}",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type=AUDIT_MIME,
        storage_uri=None,
        created_by=deps.actor,
        # `run:` 说明它属于哪条 run；`task:` 让**读面**（`/runs/{id}/artifacts`）
        # 把它算进本 run 的产物 —— 那个端点按「证据可达 ∪ task 引用/前缀」收集，
        # 而审计制品**不发 claim**（它不是模型自述），所以只能靠后者。
        source_refs=[f"run:{run_id}", f"task:{task.id.value}"],
        classification="reproducibility_audit",
    )
    deps.artifacts.put(artifact, content)
    deps.artifacts.mark(artifact.id, ArtifactState.VERIFIED)
    evidence = _evidence(deps, artifact, run_id)
    claim = _claim(deps, task, run_id, evidence)
    return AuditAdmission(artifact=artifact, payload=payload, evidence=evidence, claim=claim)


def _claim(
    deps: AuditTaskDeps, task: ResearchTask, run_id: str, evidence: Evidence
) -> Claim | None:
    """审计制品 → Claim + relation（与报告同一手法：读面经 claim relations 才看得到）。

    这不是「模型自述」：statement 逐字写明它是**装配面按事实写出**的产物，author 是
    `system:reproducibility-auditor`。没有它，`/runs/{id}/artifacts` 走证据路径时看不到
    这份制品（那个端点按「证据可达 ∪ task 引用」收集）。
    """
    if deps.ledger is None:
        return None
    claim_id = f"claim:{task.id.value}:result"
    claim = Claim(
        id=claim_id,
        statement=(
            f"Run {run_id} was audited for reproducibility: the auditor wrote "
            f"{AUDIT_ARTIFACT_NAME} from the run's persisted facts"
        ),
        status=ClaimStatus.PROPOSED,
        author=deps.actor,
        evidence_relations=[(evidence.id, EvidenceRelationType.SUPPORTS)],
    )
    deps.ledger.register_claim(claim)
    deps.ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim_id,
            evidence_id=evidence.id,
            relation=EvidenceRelationType.SUPPORTS,
        )
    )
    return claim


def _evidence(deps: AuditTaskDeps, artifact: Artifact, run_id: str) -> Evidence:
    """审计制品 → SourceRecord + Evidence（**GENERATED**：本系统产出，不是外部取得）。"""
    evidence = Evidence(
        id=f"evidence:{artifact.id}",
        source_ref=f"reproducibility-audit:{run_id}:{AUDIT_ARTIFACT_NAME}",
        content_digest=str(artifact.digest),
        extracted_by=deps.actor,
        captured_at=Timestamp.now(),
        artifact_id=artifact.id,
        run_id=run_id,
    )
    if deps.ledger is not None:
        deps.ledger.register_source(
            SourceRecord(
                origin=evidence.source_ref,
                content_digest=str(artifact.digest),
                trust_label=TrustLabel.GENERATED,
                access_time=Timestamp.now(),
                parser_version="reproducibility-auditor-v1",
            )
        )
        deps.ledger.register_evidence(evidence)
    return evidence


def audit_session_result(admission: AuditAdmission) -> AgentSessionResult:
    """给门一个**会话形状**的输入面（门接口既定，与 `report_session_result` 同一手法）。

    载荷是审计**自己的**制品内容 —— 不是编造的研究结论，只让 `SCHEMA_VALID` 这类判据
    有东西可判。会话 id 取审计任务自己的前缀，读面因此不会把它当成一次模型会话。
    """
    return AgentSessionResult(
        session_id=f"audit:{admission.payload.get('run_id')}",
        status=AgentSessionState.State.SUCCEEDED,
        structured_output={AUDIT_ARTIFACT_NAME: dict(admission.payload)},
    )


def register_and_gate_assembly(deps: Any, tctx: Any, execution: Any) -> Any:
    """注册 + 验收一次**确定性装配**（报告汇编或复现性审计；按 outcome 分派）。

    为什么合成一个入口：两条路径的装配面（`PhaseRunnerDeps`）只差一件执行缝，而
    `phase_runner` 贴着 450 行硬上限 —— 合并后它只多一个分支条件，不新增分支体。
    """
    from packages.application.run_orchestration.report_task import register_and_gate_report

    if execution.audit_outcome is not None:
        return register_and_gate_audit(deps, tctx, execution)
    if execution.hypothesis_outcome is not None:
        from packages.application.run_orchestration.hypothesis_selection import (
            register_and_gate_hypothesis,
        )

        return register_and_gate_hypothesis(deps, tctx, execution)
    return register_and_gate_report(deps, tctx, execution)


def registration_from_audit(deps: Any, tctx: Any, admission: AuditAdmission) -> ResultRegistration:
    """审计产物 → 任务结果登记（与 `registration_from_report` 同形）。

    审计只产出一件制品 + 一条证据，不产 claim：claim 是**会话自述**的载体，而审计是
    装配面按事实写出来的 —— 给它发一条"模型声称"的 claim 会把两种性质混在一起。
    """
    del tctx  # 签名与其余 `registration_from_*` 同形；本函数不需要任务上下文
    return ResultRegistration(
        artifacts=(admission.artifact,),
        evidence=(admission.evidence,),
        claims=(admission.claim,) if admission.claim is not None else (),
        self_artifact_ids=frozenset({admission.artifact.id}),
    )


def _failed(
    task: ResearchTask, message: str, category: FailureCategory = FailureCategory.CONFIGURATION
) -> TaskExecutionResult:
    return TaskExecutionResult(
        task=task, outcome="FAILED", message=message, failure_category=category
    )


#: `reproducibility_audit` 缺一不可的四个必需事实（EC-03）。
REQUIRED_AUDIT_FACTS: tuple[str, ...] = (
    "manifest_digest",
    "evidence_ids",
    "recheck_command",
    "runtime_fingerprint",
)


def _missing_required_facts(payload: dict[str, Any]) -> tuple[str, ...]:
    """审计载荷缺的必需事实（空 = 齐全）。审计缺项 ≠ 内容判负（GOAL-118 §4）。"""
    missing: list[str] = []
    for key in REQUIRED_AUDIT_FACTS:
        value = payload.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(key)
    return tuple(missing)


def _audit_incomplete(task: ResearchTask, message: str) -> TaskExecutionResult:
    """审计缺必需事实 ⇒ 带 `audit_incomplete` 事实的失败结果（有真生产者）。"""
    return TaskExecutionResult(
        task=task,
        outcome="FAILED",
        message=message,
        failure_category=FailureCategory.VALIDATION_FAILURE,
        audit_incomplete=True,
    )


def payload_digest(payload: dict[str, Any]) -> str:
    """载荷的规范 digest（判据用它断言「同一事实 ⇒ 同一 digest」）。"""
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


__all__ = [
    "AUDIT_ARTIFACT_NAME",
    "AUDIT_MIME",
    "AUDITOR",
    "NOT_VERIFIED",
    "RECHECK_TOOL",
    "AuditAdmission",
    "AuditTaskDeps",
    "audit_session_result",
    "build_audit_payload",
    "dispatch_audit",
    "execute_audit_task",
    "payload_digest",
    "recheck_command",
    "register_and_gate_assembly",
    "register_and_gate_audit",
    "registration_from_audit",
]


def register_and_gate_audit(deps: Any, tctx: Any, execution: Any) -> Any:
    """注册 + 验收一次复现性审计（与 `register_and_gate_report` 同形）。

    审计的验收门读的仍是契约声明的 `ARTIFACT_EXISTS reproducibility_audit`：制品已被
    `audit_task` 写进 store，gate 因此按既有判据评估 —— 本函数不另造一套判决。
    """
    admission = execution.audit_outcome
    assert isinstance(admission, AuditAdmission)
    registration = registration_from_audit(deps, tctx, admission)
    gate = evaluate_gate(deps, tctx, registration, audit_session_result(admission))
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
    return finish_task_step(
        deps,
        tctx,
        registration,
        gate,
        producer=f"audit:{tctx.spec_context.agent.id}",
    )
