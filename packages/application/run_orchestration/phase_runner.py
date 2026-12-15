"""Phase 执行循环：按 DAG 拓扑序运行任务，每个任务经独立 Evaluation gate。

与 service.py 分离：编排入口（compile/freeze/cancel/resume）与执行语义
（task loop + gate + handoff）职责分离；副作用经注入的 Port 与回调，
保持 application 层不直接实例化 adapter。

GOAL-20261129-118 EC-02/EC-03：相判负且命中 `on_result` 时把 goto 相及其下游**重入**
（有界）；迭代序号进 `phase.*` 载荷，重入完成后落 `iteration_audit`（依赖面在
`phase_deps.py`，本文件守 450 行）。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any

from packages.application.model_relay.observation import observe_session
from packages.application.observability.scope import operation
from packages.application.observability.signals import (
    CorrelationRef,
    OperationOutcome,
    OperationScope,
)
from packages.application.run_orchestration import phase_progress
from packages.application.run_orchestration.audit_task import register_and_gate_assembly
from packages.application.run_orchestration.back_edges_runtime import (
    PhaseRejection,
    finish_pending_reentry,
    run_artifact_snapshot,
    write_iteration_audit,
    write_reentry_record,
)
from packages.application.run_orchestration.outcomes import (
    RunOutcome,
    TaskOutcome,
    handoff_digests,
)
from packages.application.run_orchestration.phase_capabilities import (
    execute_run_chain_capabilities,
)
from packages.application.run_orchestration.phase_deps import (
    PhaseContext,
    PhaseRunnerDeps,
    SessionSpec,
    TaskContext,
)
from packages.application.run_orchestration.phase_failures import (
    PhaseStep,
    failure_or_deferred,
    failure_step,
    tolerated_outcome,
)
from packages.application.run_orchestration.phase_pause import (
    park_for_retry,
    pause_for_human_gate,
    pause_if_requested,
)
from packages.application.run_orchestration.prior_knowledge import with_prior_knowledge
from packages.application.run_orchestration.retrieval_context import (
    WIDE_RETRIEVAL_ITEMS as WIDE_ITEMS,
)
from packages.application.run_orchestration.retrieval_context import (
    with_retrieval_context,
)
from packages.application.run_orchestration.review_material import with_review_material
from packages.application.run_orchestration.review_outcome import with_review_outcome
from packages.application.run_orchestration.review_panel_judging import (
    panel_plan,
    panel_rejection,
    record_rejection,
    record_success,
)
from packages.application.run_orchestration.review_points import with_review_points
from packages.application.run_orchestration.round_loop_runner import execute_rounds
from packages.application.run_orchestration.run_completion_payload import run_completion_payload
from packages.application.run_orchestration.session_carry import (
    SessionCarryInputs,
)
from packages.application.run_orchestration.session_carry import (
    build_session_carry as session_carry,
)
from packages.application.run_orchestration.spec_assembly_guard import (
    assemble_spec,
    fail_on_assembly_error,
)
from packages.application.run_orchestration.task_dispatch import dispatch_task_execution
from packages.application.run_orchestration.task_phase_helpers import (
    register_and_gate,
    register_and_gate_experiment,
)
from packages.domain.core import ID
from packages.domain.events import EventType
from packages.domain.run_state import ResearchRunState
from packages.domain.tasks import ResearchTask

__all__ = [
    "PhaseContext",
    "PhaseRunnerDeps",
    "SessionSpec",
    "TaskContext",
    "execute_phases",
]


def execute_phases(deps: PhaseRunnerDeps, ctx: PhaseContext) -> RunOutcome:
    """按 phase DAG 拓扑序执行任务；human gate 前注册审批并进入 WAITING。

    **多轮循环**：注入 `round_driver` 时按轮重复执行（循环控制在
    `round_loop_runner.execute_rounds`，本模块只暴露**单遍执行**这一原语）；
    无注入路径逐字节不变。
    """
    if deps.round_driver is not None and deps.resolve_round is not None:
        outcome: RunOutcome = execute_rounds(deps, ctx)
        return outcome
    return _execute_one_pass(deps, ctx, ctx.pending or ctx.resolve_sessions())


def _execute_one_pass(
    deps: PhaseRunnerDeps,
    ctx: PhaseContext,
    specs: tuple["SessionSpec", ...],
) -> RunOutcome:
    """**单遍**执行（循环体拆为 `_run_groups`；收尾语义逐字不变）。"""
    outcomes: list[TaskOutcome] = []
    handoffs: dict[str, object] = {}
    failure = _run_groups(deps, ctx, list(_phase_groups(specs)), outcomes, handoffs)
    # GOAL-20261215-126 EC-06：resume 续回的重入在**本遍结束时**收口审计（恰一次；
    # 已有审计的路径在这里是 no-op）。
    finish_pending_reentry(deps, ctx)
    if failure is not None:
        return failure
    tolerating = tuple(outcome for outcome in outcomes if outcome.failure_policy is not None)
    if tolerating:
        return deps.degrade(ctx, tolerating, handoffs)
    # 载荷由**唯一构造点**给出（跳过与标注两条通道只此一份字段清单；缺省不带键）。
    payload = run_completion_payload(ctx.run_id, outcomes)
    deps.emit(EventType.RUN_COMPLETED, payload, ctx.run_id, ctx.trace_id, None)
    return RunOutcome(
        run_id=ctx.run_id,
        state=ResearchRunState.State.SUCCEEDED,
        chain_outputs=tuple(item for outcome in outcomes for item in outcome.chain_outputs),
        message="run completed",
        tasks=tuple(outcomes),
        manifest_digest=ctx.frozen_manifest_digest,
        handoff_digests=handoff_digests(handoffs),
        system_failure=False,
    )


def _run_groups(
    deps: PhaseRunnerDeps,
    ctx: PhaseContext,
    groups: list[tuple[SessionSpec, ...]],
    outcomes: list[TaskOutcome],
    handoffs: dict[str, object],
) -> RunOutcome | None:
    """按组执行；相判负命中回边 ⇒ 重入 goto 相及其下游（后缀由 `_reenter` 跑完）。"""
    for index, group in enumerate(groups):
        paused = pause_for_human_gate(deps, ctx, group, groups[index:], outcomes)
        if paused is not None:
            return paused
        held = pause_if_requested(deps, ctx, groups[index:], outcomes)
        if held is not None:
            return held
        # **相开始**（在本组首个 task.created 之前；被 parking 拦下的组不发）。
        iteration = _enter_phase(deps, group)
        phase_progress.emit_phase_started(deps, ctx, group, iteration)
        run = _GroupRun(outcomes=outcomes, handoffs=handoffs, tail=groups[index + 1 :])
        failure = _execute_phase_group(deps, ctx, group, run, iteration)
        if run.rejection is not None:
            return _reenter(deps, ctx, run.rejection, groups, outcomes, handoffs)
        if failure is not None:
            return failure
    return None


def _enter_phase(deps: PhaseRunnerDeps, group: tuple[SessionSpec, ...]) -> int:
    """本组进入的 1-based 迭代序号（无回边状态 ⇒ 恒为 1，既有载荷逐字节不变）。"""
    phase_id = group[0][2].phase_id
    state = deps.back_edges
    if state is None or not phase_id:
        return 1
    return int(state.enter(phase_id))


def _reenter(  # noqa: PLR0913 - 回边重入的完整现场
    deps: PhaseRunnerDeps,
    ctx: PhaseContext,
    rejection: PhaseRejection,
    groups: list[tuple[SessionSpec, ...]],
    outcomes: list[TaskOutcome],
    handoffs: dict[str, object],
) -> RunOutcome | None:
    """执行 goto 相及其下游一次，并落 `iteration_audit`；返回失败或 None。"""
    state = deps.back_edges
    if state is None:
        return deps.fail(ctx.run_id, rejection.verdict_text, False)
    edge = state.declaration(rejection.phase_id, rejection.trigger)
    if edge is None or not state.can_reenter(rejection.phase_id, rejection.trigger):
        return deps.fail(ctx.run_id, rejection.verdict_text, False)
    goto_index = _group_index(groups, edge.goto)
    if goto_index is None:
        return deps.fail(
            ctx.run_id, f"back edge goto {edge.goto!r} is not in this run's phases", True
        )
    before = run_artifact_snapshot(deps.artifacts, ctx.run_id)
    iteration = state.begin_reentry(rejection, ctx.run_id)
    # GOAL-20261215-126 EC-06：**先落重入事实再跑后缀**。crash 在下面这行之后 ⇒
    # `pending_reentry` 读得到（迭代号 / 判词 / goto / 改动前快照），`resume_rebuilt`
    # 因此能续回同一 `@iteration` 后缀，而不是把整段当成从未存在。
    write_reentry_record(
        deps.artifacts,
        run_id=ctx.run_id,
        rejection=rejection,
        iteration=iteration,
        goto=edge.goto,
        before=before,
    )
    suffix = list(
        _phase_groups(reentry_suffix(groups, edge.goto, iteration, rejection.verdict_text))
    )
    failure = _run_groups(deps, ctx, suffix, outcomes, handoffs)
    write_iteration_audit(
        deps.artifacts,
        run_id=ctx.run_id,
        rejection=rejection,
        iteration=iteration,
        goto=edge.goto,
        before=before,
        ledger=deps.ledger,  # GOAL-119 EC-05：审计登记进 ledger（读面按证据投影可见）。
    )
    return failure


def _fresh_group(group: tuple[SessionSpec, ...], iteration: int) -> tuple[SessionSpec, ...]:
    """重入的每个任务都是**新任务**（新 id / 新幂等键；attempt 从 1 起）。

    durable 引擎按 task id 认身份，复用已终态的 id 会被拒；幂等键加 `@{iteration}`
    后缀（与 `RoundLoop.round_key` 同一手法），phase id **不变**（运行链按它查表）。
    """
    fresh: list[SessionSpec] = []
    for task, contract, context in group:
        key = task.idempotency_key
        fresh.append((
            replace(
                task,
                id=ID.generate(),
                idempotency_key=None if key is None else f"{key}@{iteration}",
            ),
            contract,
            replace(context, reentry_previous_owner=task.id.value, retrieval_max_items=WIDE_ITEMS),
        ))
    return tuple(fresh)


def _with_rejection(
    group: tuple[SessionSpec, ...], goto: str, verdict_text: str
) -> tuple[SessionSpec, ...]:
    """只给 **goto 相**挂逐字判词 + 加宽检索窗口（下游相不重复读同一段）。"""
    if group[0][2].phase_id != goto:
        return group
    return tuple(
        (task, contract, _reentry_context(context, verdict_text))
        for task, contract, context in group
    )


def _reentry_context(context: Any, verdict_text: str) -> Any:
    return replace(context, phase_rejection_prompt=verdict_text)


def _group_index(groups: list[tuple[SessionSpec, ...]], phase_id: str) -> int | None:
    for index, group in enumerate(groups):
        if group[0][2].phase_id == phase_id:
            return index
    return None


def group_specs(specs: tuple[SessionSpec, ...]) -> tuple[tuple[SessionSpec, ...], ...]:
    """按相分组（`_remaining_specs` 也要用同一分组口径；公开包装，语义不变）。"""
    return tuple(_phase_groups(specs))


def reentry_suffix(
    groups: list[tuple[SessionSpec, ...]] | tuple[tuple[SessionSpec, ...], ...],
    goto: str,
    iteration: int,
    verdict_text: str,
) -> tuple[SessionSpec, ...]:
    """重入后缀：goto 相及其下游的**新任务**（新 id / `key@iteration` 幂等键）。

    正常重入与 `resume_rebuilt` 续回共用这一处 —— 两处各写一份会让「同一后缀」在
    重启后换一套幂等键（GOAL-20261215-126 EC-06）。
    """
    materialized = list(groups)
    goto_index = _group_index(materialized, goto)
    if goto_index is None:
        return ()
    return tuple(
        task_spec
        for group in materialized[goto_index:]
        for task_spec in _with_rejection(_fresh_group(group, iteration), goto, verdict_text)
    )


def _phase_groups(
    specs: tuple[SessionSpec, ...],
) -> "Iterator[tuple[SessionSpec, ...]]":
    """按连续相同 phase_id 分组(resolve_sessions 按 DAG 序产出,同 phase 连续)。"""
    index = 0
    while index < len(specs):
        phase_id = specs[index][2].phase_id
        end = index
        while end < len(specs) and specs[end][2].phase_id == phase_id:
            end += 1
        yield specs[index:end]
        index = end


@dataclass(slots=True)
class _GroupRun:
    """一个 phase 组的执行现场：累积结果 + 本组之后的剩余组（参数对象；避免参数爆炸）。"""

    outcomes: list[TaskOutcome]
    handoffs: dict[str, object]
    tail: list[tuple[SessionSpec, ...]]
    #: 命中回边的判负（非 None ⇒ 本组就此停下，run **没有**被判失败）。
    rejection: PhaseRejection | None = None


def _execute_phase_group(
    deps: PhaseRunnerDeps,
    ctx: PhaseContext,
    group: tuple[SessionSpec, ...],
    run: _GroupRun,
    iteration: int = 1,
) -> RunOutcome | None:
    """执行一个 phase 分组(外包 PHASE span);返回失败 RunOutcome 或 None。

    M15 债务清偿:phase_id 为空(resume 重建路径)时不发 PHASE correlation,
    TASK 落回 RUN 父。
    """
    phase_id = group[0][2].phase_id
    phase_correlation = CorrelationRef(
        run_id=ctx.run_id,
        phase_run_id=phase_id if phase_id else None,
        trace_id=ctx.trace_id or None,
    )
    with operation(
        deps.telemetry,
        scope=OperationScope.PHASE,
        name="phase",
        correlation=phase_correlation,
    ) as phase_op:
        frame = _GroupFrame(deps=deps, ctx=ctx, phase_id=phase_id, phase_op=phase_op)
        for position in range(len(group)):
            outcome = _run_group_task(frame, group, position, run)
            if outcome is not None:
                return outcome
            if run.rejection is not None:
                return None
        # GOAL-20261018-087 EC-01：声明了「先评完再判」的组 ⇒ 全体评完后才判负。
        rejection = panel_rejection(deps, group, run, ctx.run_id)
        if rejection is not None:
            phase_op.set_outcome(OperationOutcome.FAILED, "panel_rejected")
            return rejection  # type: ignore[no-any-return]
        # GOAL-20261101-103 EC-01：本组**真的跑完**（无失败/停车/重排）⇒ 发相级完成事件。
        # 两个失败分支都在上面的 `return` 里离开了，故这里发「完成」不是伪造。
        phase_progress.emit_phase_completed(deps, ctx, group, run, iteration)
    return None


@dataclass(frozen=True, slots=True)
class _GroupFrame:
    """组内执行现场（避免参数爆发）：依赖、上下文、phase 身份与 span。"""

    deps: PhaseRunnerDeps
    ctx: PhaseContext
    phase_id: str
    phase_op: Any


def _task_correlation(ctx: PhaseContext, task: ResearchTask, phase_id: str) -> CorrelationRef:
    """本任务的观测 correlation（单列以守住函数长度门）。"""
    return CorrelationRef(
        run_id=ctx.run_id,
        task_id=task.id.value,
        phase_run_id=phase_id if phase_id else None,
        trace_id=ctx.trace_id or None,
    )


#: 五步 spec 装配的**有序**清单（GOAL-20261111-108 R-1）。顺序即求值序；每个 helper 的
#: 形状是 `(deps, task, spec) -> spec`，所以必须**链式**跑（见 `assemble_spec`）。
_SPEC_HELPERS: tuple[Any, ...] = (
    ("with_retrieval_context", with_retrieval_context),
    ("with_prior_knowledge", with_prior_knowledge),
    ("with_review_material", with_review_material),
    ("with_review_outcome", with_review_outcome),
    ("with_review_points", with_review_points),
)


def _run_group_task(
    frame: _GroupFrame,
    group: tuple[SessionSpec, ...],
    position: int,
    run: _GroupRun,
) -> RunOutcome | None:
    """组内一个任务：跑 TASK span → 按步骤结果决定"继续 / 停车 / 失败"。

    返回值非 None = 该组到此为止（停车或失败）；None = 继续下一个任务。
    """
    deps, ctx, phase_id = frame.deps, frame.ctx, frame.phase_id
    task, contract, spec_context = group[position]
    # GOAL-20261111-108 R-1：**装配面的异常边界**。下面五步全在任务级 try 之外，而本文件
    # 与 `service.py` 都没有 try/except ⇒ 任一步抛错会穿透整条栈，run 既不失败也不报错
    # （GOAL-106 `F-17` 的静默停住）。包一层后，抛错走**既有的唯一分叉** `deps.fail(...)`，
    # 「静默停住」变成一条点名的 `run.failed`。无异常时 `prepared` 与原来**同一个对象**。
    prepared, assembly_error = assemble_spec(deps, task, spec_context, _SPEC_HELPERS)
    if assembly_error is not None:
        return fail_on_assembly_error(deps, ctx, task, assembly_error)
    assert prepared is not None
    spec_context = prepared
    with operation(
        deps.telemetry,
        scope=OperationScope.TASK,
        name="task",
        correlation=_task_correlation(ctx, task, phase_id),
    ):
        step = _execute_one_task(
            deps,
            TaskContext(task=task, contract=contract, spec_context=spec_context, ctx=ctx),
        )
    if step.retry_deferred:
        return park_for_retry(deps, ctx, group, position, run)
    if step.tolerated_failure is not None:
        # 容忍（CONTINUE）：失败记账后继续跑，run 最后收敛 DEGRADED（不在这里假装成功）。
        run.outcomes.append(tolerated_outcome(task, step.tolerated_failure))
        return None
    if step.rejected is not None:
        run.rejection = step.rejected
        return None
    if step.failure is not None:
        # GOAL-20261018-087 EC-01：声明了「先评完再判」⇒ 记下判负、让同组继续（组末统一判负）；
        # 未声明 ⇒ 逐字回到既有 fail-fast。
        if panel_plan(group):
            record_rejection(run, task, step)
            return None
        frame.phase_op.set_outcome(OperationOutcome.FAILED, "task_failed")
        return step.failure  # type: ignore[no-any-return]
    record_success(run, task, step)
    return None


def _execute_one_task(deps: PhaseRunnerDeps, tctx: TaskContext) -> PhaseStep:
    """单个任务：执行 → 注册 → gate → handoff；失败返回收敛 RunOutcome。"""
    task = tctx.task
    deps.emit(
        EventType.TASK_CREATED,
        {"task_id": task.id.value},
        task.run_id.value,
        tctx.ctx.trace_id,
        task.id.value,
    )
    capability = execute_run_chain_capabilities(deps.capabilities, task, tctx.spec_context)
    if capability.failure_message is not None:
        return failure_step(deps, tctx, capability.failure_message, capability.system_failure)
    execution = dispatch_task_execution(deps, tctx)
    observe_session(deps.on_observation, tctx.spec_context.endpoint, execution.session_result)
    if not execution.succeeded:
        return failure_or_deferred(deps, tctx, execution)
    if execution.experiment_outcome is not None:
        return register_and_gate_experiment(deps, tctx, execution)
    if execution.report_outcome is not None or execution.audit_outcome is not None:
        step: PhaseStep = register_and_gate_assembly(deps, tctx, execution)
        return step
    assert execution.session_result is not None
    carry = session_carry(
        SessionCarryInputs(
            workflow=deps.workflow,
            artifacts=deps.artifacts,
            ledger=deps.ledger,
            task=tctx.task,
            declared=tctx.spec_context.cross_phase_inputs,
            capability=capability,
        )
    )
    if isinstance(carry, str):
        return failure_step(deps, tctx, carry, True)
    return register_and_gate(deps, tctx, execution.session_result, carry)
