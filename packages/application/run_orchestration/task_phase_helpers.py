"""Shared phase-runner helper functions (IG-1 refactor for source limits)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, cast

from packages.application.experiments.types import ExperimentExecutionOutcome
from packages.application.ports.agent_runtime import AgentSessionResult
from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration.acceptance_observation import (
    criterion_line,
    record_acceptance_evaluation,
)
from packages.application.run_orchestration.declared_consumption import consumption_inputs
from packages.application.run_orchestration.evaluation_gate import (
    EvaluationInputs,
    GateOutcome,
    evaluate_task_gate,
)
from packages.application.run_orchestration.experiment_gate_inputs import (
    metric_inputs,
    recorded_policy_decision,
    reported_tests,
)
from packages.application.run_orchestration.memory_promotion import promote_memory
from packages.application.run_orchestration.outcomes import TaskOutcome
from packages.application.run_orchestration.result_handler import (
    RegistrationDeps,
    ResultRegistration,
    count_retrieved_sources,
    count_tool_evidences,
    register_session_result,
)
from packages.application.run_orchestration.review_attribution import reviewer_model_of
from packages.domain.enums import MemoryType
from packages.domain.events import EventType
from packages.domain.evidence import Evidence
from packages.domain.experiment_state import ExperimentRunState
from packages.domain.failure_policy import OnTaskFailure
from packages.domain.session_state import AgentSessionState
from packages.domain.tasks import ResearchTask, TaskContract


@dataclass(frozen=True, slots=True)
class PhaseStep:
    """Return type for phase-runner step helpers."""

    handoff: object | None = None
    verdict: str | None = None
    failure: Any | None = None
    # 这次失败是"交回派发方的重排"（durable 侧已 RETRY_SCHEDULED、等 deadline），
    # 不是终局失败：run 级据此停车（PAUSED）而不是判 FAILED（PLAN-20260915-081）。
    retry_deferred: bool = False
    # GOAL-004 cycle 3（EC-03）：终局失败但契约声明了 `on_task_failure: CONTINUE`
    # ⇒ 失败被记账（消息在这里）但不返回 RunOutcome，run 继续跑剩余工作。
    tolerated_failure: str | None = None
    # GOAL-20261006-031 EC-03：本任务的能力步里**带理由跳过的调用**（声明式触发的
    # 「不触发」臂）。任务**照常成功**（跳过不是失败），但跳过这件事必须落在读面上
    # ——理由逐字点名「哪条工具因上一步的哪个字段而没跑」。
    skipped: tuple[str, ...] = ()
    # GOAL-20261008-034 EC-01：本任务的运行链**返回内容**（多轮循环的停止判据读它）。
    # 缺省空 = 既有行为逐字节不变。
    chain_outputs: tuple[object, ...] = ()
    # GOAL-20261009-042 EC-03：**记忆时效门的标注**（待复核的记忆：执行了、但带标注）。
    # 与 `skipped` **互不混用**：那是「没执行」，这是「执行了但需复核」。缺省空 = 不变。
    annotations: tuple[str, ...] = ()


def tolerated_outcome(task: ResearchTask, message: str) -> TaskOutcome:
    """被容忍失败的 `TaskOutcome`（GOAL-004 cycle 3）：记账但不改 run 的走向。"""
    return TaskOutcome(
        task=task,
        outcome="FAILED",
        verdict=OnTaskFailure.CONTINUE,
        message=message,
        failure_policy=OnTaskFailure.CONTINUE,
    )


def failure_step(
    deps: Any,
    tctx: Any,
    message: str,
    system_failure: bool,
    *,
    verdict: str | None = None,
) -> PhaseStep:
    """一个任务失败该怎么落地——**唯一的失败分叉点**（EC-03）。

    契约视图说容忍（`CONTINUE`）⇒ 返回被容忍的步骤（调用方转成 TaskOutcome 继续跑）；
    否则与基线逐字一致：`deps.fail(...)`（run 立刻失败）。三处失败点（任务失败 /
    结果畸形 / 验收门拒收）都走这里，策略因此没有第二条解释。
    """
    if tctx.contract.failure_policy_view().tolerated:
        deps.emit(
            EventType.TASK_FAILED,
            {
                "task_id": tctx.task.id.value,
                "message": message,
                "failure_policy": tctx.contract.failure_policy_view().on_task_failure,
            },
            tctx.ctx.run_id,
            tctx.ctx.trace_id,
            tctx.task.id.value,
        )
        return PhaseStep(tolerated_failure=message, verdict=verdict)
    return PhaseStep(failure=deps.fail(tctx.ctx.run_id, message, system_failure), verdict=verdict)


def failure_or_deferred(deps: Any, tctx: Any, execution: Any) -> PhaseStep:
    """未成功的执行 → 「停车等重排」或「按契约失败策略落地」（两件事必须分开）。

    `retry_deferred` 不是终局失败：durable 侧已经排了下一次尝试（带 deadline），由派发方
    再来取。这里不 fail run —— FAILED 是终态，会把那条重排变成孤儿（PLAN-20260915-081）。
    """
    if execution.retry_deferred:
        return PhaseStep(retry_deferred=True)
    return failure_step(
        deps,
        tctx,
        f"task {tctx.task.id.value} failed: {failure_text(execution)}",
        execution.failure_category is not None,
    )


def failure_text(execution: Any) -> str:
    """失败的**可归因文本**；消息为空时点名会话终态与类别，绝不返回空串。

    为什么要有兜底（GOAL-20261125-117 EC-02 实测）：会话**正常返回**但终态不是
    `SUCCEEDED` 时，`TaskExecutionResult.message` 曾一路为空 ⇒ run 级事件正文是
    `task <id> failed: `（冒号后面什么都没有）⇒ 失败不可归因。兜底只填空，不覆盖
    真消息（有消息时逐字返回）。
    """
    message = str(getattr(execution, "message", "") or "").strip()
    if message:
        return message
    session = getattr(execution, "session_result", None)
    status = getattr(session, "status", None)
    return f"no failure message (session ended with status={status!r})"


def registration_from_experiment(
    deps: Any,
    execution: Any,
    tctx: Any,
) -> ResultRegistration:
    """沙箱实验路径的 `ResultRegistration`（实现单列以守 450 行规模门）。"""
    from packages.application.run_orchestration.experiment_registration import (
        registration_from_experiment as _impl,
    )

    return _impl(deps, execution, tctx)


def evaluate_gate_experiment(
    deps: Any,
    tctx: Any,
    registration: ResultRegistration,
    outcome: object,
) -> GateOutcome:
    assert isinstance(outcome, ExperimentExecutionOutcome)
    run = outcome.run
    metrics: dict[str, object] = {}
    if run.result is not None:
        for metric in run.result.metrics:
            value = metric.value
            if hasattr(value, "to_eng_string"):
                value = str(value)
            metrics[metric.metric.name] = value
    structured_output: dict[str, object] = {
        "experiment_run_id": run.id.value,
        "status": run.state,
        "artifact_refs": (list(run.result.artifact_refs) if run.result is not None else []),
        "metrics": metrics,
    }
    session_result = AgentSessionResult(
        session_id=f"experiment:{run.id.value}",
        status=AgentSessionState.State.SUCCEEDED,
        structured_output=structured_output,
    )
    return evaluate_gate(deps, tctx, registration, session_result, experiment=outcome)


def register_or_fail(
    deps: Any,
    tctx: Any,
    session_result: AgentSessionResult,
    retrieved: tuple[Evidence, ...] = (),
    cross_phase: tuple[Evidence, ...] = (),
) -> ResultRegistration | str:
    try:
        return register_session_result(
            RegistrationDeps(
                store=deps.artifacts,
                agent_id=tctx.spec_context.agent.id,
                ledger=deps.ledger,
                declared_inputs=tctx.spec_context.declared_input_artifacts,
                retrieved_evidence=retrieved,
                # GOAL-20261016-081 EC-04：跨相输入（已由编排登记；性质由产出方决定）。
                cross_phase_evidence=cross_phase,
            ),
            tctx.task,
            tctx.contract,
            session_result.structured_output,
        )
    except InvalidInputError as error:
        return str(error)


def evaluate_gate(
    deps: Any,
    tctx: Any,
    registration: ResultRegistration,
    session_result: AgentSessionResult,
    *,
    experiment: Any | None = None,
) -> GateOutcome:
    """验收门的求值结果**总是**返回（含被拒时的逐条判词）。

    GOAL-011 EC-02 之前这里把被拒的结局换成 `None`，调用方只能写「rejected by
    acceptance gate」——**哪一条**判据判的、判词里的数是多少被丢掉了（GOAL-010 W-9）。

    `experiment` 非空（= 本次任务由**沙箱实验**执行）时，把实验侧**已经产生的**三项事实
    一起送进门（GOAL-014 EC-02 / F-11）。会话路径不传 ⇒ 维持既有 fail-closed 判词。
    GOAL-097 EC-04(a)：创新点合约另过一道判据（`novelty_claim_step`）；其余合约逐字不变。
    """
    from packages.application.run_orchestration.novelty_claim_step import with_novelty

    gate = evaluate_task_gate(
        tctx.task,
        tctx.contract,
        EvaluationInputs(
            structured_output=session_result.structured_output,
            artifacts=artifact_view(registration),
            evidence_source_count=registration.evidence_source_count,
            # 性质维度（GOAL-011 EC-02）：从 canonical 的 SourceRecord 判**检索来源**数，
            # 与读面同源；合约没声明 `minimum_retrieved_sources` 时它不参与判定。
            retrieved_source_count=count_retrieved_sources(deps.ledger, registration.evidence),
            # 工具维度（GOAL-20261020-090）：只数**带 tool_refs** 的证据 ⇒ 问的是
            # 「本任务真的调用过工具吗」，与「来源性质」（可由跨相输入的产出方声明推出）
            # 判的是**不同的面**；合约没声明 `minimum_tool_evidences` 时不参与判定。
            tool_evidence_count=count_tool_evidences(registration.evidence),
            schema_check=_output_schema_check(deps, tctx.contract),
            # GOAL-20261008-038 EC-04：合约声明了 `cross_run_consumption` 时，按**前序 run
            # 的落库结论**先算好求值器结论（域层不执行外部求值器 —— 那是它的设计）；
            # 没有该声明 / 没有前序面 ⇒ 不算（域层既有判词逐字保留或按 fail-closed 点名）。
            consumption=consumption_inputs(deps, tctx, session_result),
            **_experiment_facts(deps, experiment),
        ),
        reviewer=f"gate:{tctx.spec_context.agent.id}",
        reviewer_model=reviewer_model_of(tctx.spec_context),
    )
    return cast(GateOutcome, with_novelty(deps, tctx, gate))


def _output_schema_check(deps: Any, contract: TaskContract) -> Any:
    """按**合约自己声明的** `output_schema` 向装配方取校验回调（GOAL-014 EC-02 / a）。

    取不到（装配方没接、或合约没声明 schema、或该 schema 不在目录里）⇒ `None` ⇒
    `SCHEMA_VALID` 维持既有的 `schema validator unavailable`（**不是**算过）。
    """
    factory = getattr(deps, "output_schema_validator", None)
    if factory is None:
        return None
    return factory(contract.output_schema)


def _experiment_facts(deps: Any, experiment: Any | None) -> dict[str, Any]:
    """实验侧三项事实（GOAL-014 EC-02 / F-11；来源见 `experiment_gate_inputs`）。"""
    if experiment is None:
        return {}
    return {
        "metrics": metric_inputs(experiment.run.result),
        "tests": reported_tests(experiment, deps.artifacts),
        "policy_decision": recorded_policy_decision(experiment.policy_decisions),
    }


def gate_rejection_reason(gate: Any) -> str:
    """被拒时落进失败消息的**逐条判词**（点名判据与它的数，不写泛泛的「被拒」）。"""
    failed = [item for item in gate.evaluations if not item.passed]
    # 渲染与落库面**同一处**（`criterion_line`）：读面与失败消息不各说一套。
    detail = "; ".join(criterion_line(item) for item in failed)
    return f"acceptance gate rejected: {detail}" if detail else "acceptance gate rejected"


def artifact_view(registration: ResultRegistration) -> dict[str, object]:
    view: dict[str, object] = {}
    for artifact in registration.artifacts:
        view[artifact.id] = artifact
        view[artifact.id.split(":")[-1]] = artifact
    return view


@dataclass(frozen=True, slots=True)
class ChainCarry:
    """随会话结果一起登记/回传的**运行链产物**（参数对象：守住 5 参数上限）。

    三件事同源（都是「运行链这一步产出了什么」）：`retrieved` 证据随会话结果进同一个
    claim（读面才看得到）；`skipped` 是声明式跳过的理由（进事件链）；`chain_outputs` 是
    各步**返回内容**（多轮循环的停止判据读它）。缺省全空 ⇒ 既有行为逐字节不变。
    """

    retrieved: tuple[Evidence, ...] = ()
    skipped: tuple[str, ...] = ()
    chain_outputs: tuple[object, ...] = ()
    #: 记忆时效门的标注（GOAL-20261009-042 EC-03；见 `PhaseStep.annotations`）。
    annotations: tuple[str, ...] = ()
    #: GOAL-20261016-081 EC-04：**跨相输入**登记出的证据（上游 phase 的产物；
    #: 性质由产出方决定）。缺省空 ⇒ 既有行为逐字节不变。
    cross_phase: tuple[Evidence, ...] = ()


def register_and_gate(
    deps: Any,
    tctx: Any,
    session_result: AgentSessionResult,
    carry: ChainCarry | None = None,
) -> PhaseStep:
    """Register session output, evaluate gate, promote claim/memory, handoff.

    `carry.retrieved` = 运行链自己取得的证据（GOAL-011 EC-01）：它随会话结果**同一个** claim
    登记，读面与覆盖计数因此看得到它（experiment 路径暂不携带——EC-03 的范围）。

    `carry.skipped` = 运行链里**声明式跳过**的调用（GOAL-031 EC-03）：原样进 `PhaseStep`，
    由执行循环记到任务终局读面上（跳过不是失败，但必须可见）。
    """
    task = tctx.task
    carry = carry or ChainCarry()
    registered = register_or_fail(deps, tctx, session_result, carry.retrieved, carry.cross_phase)
    if isinstance(registered, str):
        return failure_step(
            deps,
            tctx,
            f"task {task.id.value} produced malformed result: {registered}",
            True,
        )
    registration = registered
    gate = evaluate_gate(deps, tctx, registration, session_result)
    record_acceptance_evaluation(deps, tctx, gate)
    if not gate.passed:
        return failure_step(
            deps,
            tctx,
            f"task {task.id.value} rejected by acceptance gate ({gate_rejection_reason(gate)})",
            False,
            verdict=gate.verdict,
        )
    step = finish_task_step(
        deps,
        tctx,
        registration,
        gate,
        producer=f"agent:{tctx.spec_context.agent.id}",
    )
    return replace(
        step,
        skipped=carry.skipped,
        chain_outputs=carry.chain_outputs,
        annotations=carry.annotations,
    )


def register_and_gate_experiment(
    deps: Any,
    tctx: Any,
    execution: Any,
) -> PhaseStep:
    """Register/gate/handoff an ExperimentTask execution result."""
    task = tctx.task
    assert execution.experiment_outcome is not None
    registration = registration_from_experiment(deps, execution, tctx)
    gate = evaluate_gate_experiment(deps, tctx, registration, execution.experiment_outcome)
    record_acceptance_evaluation(deps, tctx, gate)
    if not gate.passed:
        return failure_step(
            deps,
            tctx,
            f"task {task.id.value} rejected by acceptance gate ({gate_rejection_reason(gate)})",
            False,
            verdict=gate.verdict,
        )
    kind = (
        MemoryType.NEGATIVE_RESULT
        if execution.experiment_outcome is not None
        and execution.experiment_outcome.run.state == ExperimentRunState.State.NEGATIVE_RESULT
        else MemoryType.FACT
    )
    return finish_task_step(
        deps,
        tctx,
        registration,
        gate,
        producer=f"experiment:{tctx.spec_context.agent.id}",
        kind=kind,
    )


def finish_task_step(  # noqa: PLR0913
    deps: Any,
    tctx: Any,
    registration: ResultRegistration,
    gate: Any,
    *,
    producer: str,
    kind: MemoryType = MemoryType.FACT,
) -> PhaseStep:
    """Promote claims/memory, record usage, and build the handoff step."""
    from packages.application.run_orchestration.claim_promotion import (
        ClaimPromotionContext,
        promote_registered_claims,
    )
    from packages.application.run_orchestration.handoff_builder import (
        HandoffPayload,
        build_handoff,
    )
    from packages.application.run_orchestration.usage_recording import record_task_usage

    task = tctx.task
    if deps.ledger is not None:
        promote_registered_claims(
            ClaimPromotionContext(
                ledger=deps.ledger,
                reviewer=f"gate:{tctx.spec_context.agent.id}",
                run_id=tctx.ctx.run_id,
                trace_id=tctx.ctx.trace_id,
                task_id=tctx.task.id.value,
                emit=deps.emit,
            ),
            registration,
            gate,
        )
    promote_memory(deps, registration, kind=kind, memory_export=tctx.contract.memory_export)
    record_task_usage(deps.budget, task)
    return PhaseStep(
        handoff=build_handoff(
            HandoffPayload(
                task=task,
                producer=producer,
                summary=f"phase output for {task.contract_id}",
                artifact_refs=registration.artifact_refs(),
                evidence_refs=registration.evidence_refs(),
                claim_refs=registration.claim_refs(),
                decision_refs=(gate.decision.id,),
            )
        ),
        verdict=gate.verdict,
    )
