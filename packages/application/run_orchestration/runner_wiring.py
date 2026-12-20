"""`PhaseRunnerDeps` 的装配（GOAL-20261014-077 EC-02；自 `service.py` 拆出守规模门）。

**为什么单列**：`service.py` 卡在 450 行硬上限上，而本轮新增的第三条执行体声明
（`report_task`）让那里的关键字列表越界。拆法与 GOAL-011 EC-03 拆 `experiment_task`
同源：**装配**（把 service 的回调与 Port 收成一个 `PhaseRunnerDeps`）与**编排**
（compile/preflight/freeze/complete）分列。

**逐字搬运，零语义变化**：每个关键字都与拆出前的那一份**同名同值**（含
`**self._deps.fact_stores()` 的三件事实面与 `round_loop_fields` 的按轮展开）。
`RuntimeFingerprintCollector` 缺省 `None` ⇒ `on_observation=None`（既有语义：没有观测
就不是一次空调用）。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from packages.application.run_orchestration.human_gates import pending_human_gates
from packages.application.run_orchestration.outcomes import RunOutcome, TaskOutcome
from packages.application.run_orchestration.phase_runner import (
    PhaseContext,
    PhaseRunnerDeps,
)
from packages.application.run_orchestration.reentry_persistence import (
    back_edge_state,
    pending_reentry,
)
from packages.application.run_orchestration.round_loop_runner import round_loop_fields
from packages.domain.events import EventType

if TYPE_CHECKING:  # 只为类型：避免与 service 形成导入环
    from packages.application.run_orchestration.context import RunContext
    from packages.application.run_orchestration.dependencies import (
        OrchestrationDependencies,
    )
    from packages.application.run_orchestration.service import SessionSpec


@dataclass(frozen=True, slots=True)
class RunnerFaces:
    """service 侧交给执行循环的**回调面**（参数对象，避免参数爆发）。

    每件都是 service 的绑定方法（`self._publish_phase_event` 等）或它的解析器；
    本模块不解释它们，只搬运。**签名逐字取自 `PhaseRunnerDeps` 的字段**（不写
    `Callable[..., object]`：那会让「搬的是不是同一个东西」交给调用点自己保证）。
    """

    publish: Callable[[EventType, dict[str, object], str, str, str | None], None]
    fail_run: Callable[[str, str, bool], RunOutcome]
    degrade_run: Callable[[PhaseContext, tuple[TaskOutcome, ...], str], RunOutcome]
    resolve_sessions: Callable[["RunContext"], tuple["SessionSpec", ...]]


def runner_deps(  # noqa: PLR0913 - 装配面：Port 聚合 + 现场面（齐了才叫一份 deps）
    deps: "OrchestrationDependencies",
    context: "RunContext",
    run_id: str,
    *,
    faces: RunnerFaces,
    paused: list[tuple["SessionSpec", ...]],
    collector: Any | None,
    pause_requested: Callable[[], bool],
    resuming: bool = False,
) -> PhaseRunnerDeps:
    """本 run 的 `PhaseRunnerDeps`（关键字与拆出前的原实现**同名同值**）。"""
    return PhaseRunnerDeps(
        workflow=deps.workflow,
        runtime=deps.runtime,
        artifacts=deps.artifacts,
        budget=deps.budget,
        **deps.fact_stores(),
        publish=faces.publish,
        fail_run=faces.fail_run,
        degrade_run=faces.degrade_run,
        telemetry=deps.telemetry,
        approvals=deps.approvals,
        hypothesis_store=deps.hypothesis_store,
        environment_probe=getattr(context, "environment", None),
        # GOAL-20261019-089 EC-01：运行链要解析跨相输入的真实制品 id（身份面 = 本装配的
        # workflow 引擎；不声明跨相输入的 phase 逐字节不变）。
        capabilities=_capabilities_for(deps, context),
        experiment_task=deps.experiment_task,
        # GOAL-2026-077 EC-02 报告汇编缝 / GOAL-117 EC-03 审计缝（缺省 None ⇒ 点名拒绝）。
        report_task=deps.report_task,
        audit_task=deps.audit_task,  # GOAL-117 EC-03
        # GOAL-20261014-078 EC-01：检索内容 → 会话上下文装配器（缺省 None ⇒ 切换语义不变）。
        retrieval_context=deps.retrieval_context,
        # GOAL-20261018-082 EC-01：前序知识（缺省 None ⇒ 提示词逐字不变）。
        prior_knowledge=deps.prior_knowledge,
        # GOAL-20261020-091 EC-02：被评对象（缺省 None ⇒ 提示词逐字不变）。
        review_material=deps.review_material,
        # GOAL-20261022-093：上一轮评审结论（缺省 None ⇒ 提示词逐字不变）。
        review_outcome=deps.review_outcome,
        output_schema_validator=deps.output_schema_validator,
        # GOAL-20261114-113 EC-01：记忆晋升装配面（None ⇒ 不晋升；晋升还须合约声明）。
        memory_gate=deps.memory_gate,
        human_gated=pending_human_gates(deps.approvals, context.plan, run_id),
        on_pause=paused.append,
        on_observation=None if collector is None else collector.observe,
        pause_requested=pause_requested,
        **resume_fields(deps, context, run_id, resuming),
        budget_policy=_budget_policy_of(context),
        **round_loop_fields(_loops_for(deps, context), faces.resolve_sessions(context)),
    )


def _capabilities_for(deps: "OrchestrationDependencies", context: "RunContext") -> Any:
    """本 run 的能力步装配面（项目级 retmax 覆写 + workflow 身份 + 本 run 熔断状态）。"""
    wired = _with_project_retmax(_with_workflow(deps.capabilities, deps.workflow), context)
    return _with_run_circuit(wired)


def _with_run_circuit(capabilities: Any) -> Any:
    """没有熔断状态容器 ⇒ 补一个空容器（GOAL-20261217-128 EC-06）。

    容器的键是 `(run_id, provider_id)` ⇒ **同一个**容器被多次 run 复用也是「每 run」隔离
    （run 的键不同）；因此不需要按 run 派生新对象（原样返回最省事、且不改其它字段）。
    `capabilities is None`（该步不启用）⇒ 原样返回。
    """
    if capabilities is None:
        return None
    if getattr(capabilities, "retrieval_circuit", None) is not None:
        return capabilities
    from dataclasses import replace

    from packages.application.run_orchestration.retrieval_circuit import (
        RetrievalCircuitState,
    )

    return replace(capabilities, retrieval_circuit=RetrievalCircuitState())


def _loops_for(deps: "OrchestrationDependencies", context: "RunContext") -> tuple[Any, ...]:
    """本协议适用的 `RoundLoop` 元组（GOAL-20261215-127 EC-04）。

    组合根把 `examples/config/round_loops.yaml` 读进 `deps.round_loops`（所有协议的
    声明都在一起）；本 run 只取**本协议**（`protocol_id` 匹配或通用）的那几条 —— 别的
    协议的循环不能驱动这次 run（`validate_loops` 也只看本协议）。
    """
    from services.api.round_loop_wiring import loops_for_protocol

    plan = getattr(getattr(context, "plan", None), "protocol_id", None)
    return loops_for_protocol(tuple(getattr(deps, "round_loops", ()) or ()), str(plan or ""))


def _budget_policy_of(context: "RunContext") -> Any:
    """本 run 的预算策略（`context.catalog.budget_policies[project.budget_policy_id]`）。

    GOAL-20261215-127 EC-03：`StopConditions.budget_exhausted` 的硬限来源。缺目录 /
    缺项目设置 / 策略未声明 ⇒ `None`（不猜默认值）。
    """
    policies = getattr(getattr(context, "catalog", None), "budget_policies", None)
    project = getattr(context, "project", None)
    policy_id = getattr(project, "budget_policy_id", None)
    if not policies or not policy_id:
        return None
    return policies.get(policy_id)


def resume_fields(
    deps: "OrchestrationDependencies", context: "RunContext", run_id: str, resuming: bool
) -> dict[str, Any]:
    """续跑面：从持久 `phase.started` 恢复回边计数 + 读 pending 重入（fresh run 不扫 outbox）。"""
    return {
        "back_edges": back_edge_state(
            context.plan, events=deps.events if resuming else None, run_id=run_id
        ),
        "pending_reentry": pending_reentry(deps.artifacts, run_id) if resuming else None,
    }


def run_context(  # noqa: PLR0913 - 与拆出前的 `_start_run_impl` 同一组输入（照抄既有豁免）
    deps: "OrchestrationDependencies",
    protocol: Any,
    plan: Any,
    report: Any,
    run: Any,
    catalog: Any,
    project: Any,
    preflight_context: Any,
    command: Any,
) -> Any:
    """冻结之后的那份执行上下文（单列：`_start_run_impl` 卡在 50 行函数门）。

    GOAL-20261019-089 EC-02：**项目方向**在这里解析一次（组合根注入的解析器；
    缺省 `None` ⇒ 提示词既有形态逐字不变）。
    """
    from packages.application.run_orchestration.context import RunContext as _RunContext

    return _RunContext(
        protocol=protocol,
        plan=plan,
        report=report,
        run=run,
        catalog=catalog,
        project=project,
        preflight=preflight_context,
        trace_id=command.trace_id,
        direction=project_direction(deps, project.project_id),
        environment=_environment_view(deps),
    )


def _environment_view(deps: "OrchestrationDependencies") -> Any | None:
    """GOAL-20261220-131 EC-04：本 run 的一次性环境自检视图（读口未接 ⇒ None 逐字不变）。"""
    reader = getattr(deps, "environment_reader", None)
    if reader is None:
        return None
    from packages.application.run_orchestration.environment_check import (
        build_environment_snapshot,
    )

    return build_environment_snapshot(reader)


def project_direction(deps: "OrchestrationDependencies", project_id: str) -> str | None:
    """本项目的**研究方向**（GOAL-20261019-089 EC-02；缺省 None ⇒ 提示词不含那一段）。

    **不吞异常**：解析器抛错就让它冒出去 —— 「读不到方向」与「没有方向」是两件事，
    静默当成后者会把一个装配缺陷伪装成「用户没声明方向」。
    """
    resolve = deps.project_direction
    if resolve is None:
        return None
    value = resolve(project_id)
    return value if isinstance(value, str) else None


def _with_workflow(capabilities: Any, workflow: Any) -> Any:
    """把 workflow 身份面补进运行链能力装配（GOAL-20261019-089 EC-01）。

    `CapabilityDeps` 是 frozen dataclass ⇒ 用 `replace` 派生一份，**其它字段逐字保留**。
    装配面缺省 `None`（该步不启用）⇒ 原样返回 `None`（既有语义不变）。
    """
    if capabilities is None:
        return None
    if getattr(capabilities, "workflow", None) is not None:
        return capabilities
    from dataclasses import replace

    return replace(capabilities, workflow=workflow)


def _with_project_retmax(capabilities: Any, context: Any) -> Any:
    """把**本 run 所属项目**的 `retmax` 声明补进运行链能力装配（GOAL-103 EC-05）。

    为什么是**这里**：`context.project` 是 `RunContext` 上「这条 run 属于哪个项目」的
    那份 `ProjectSettings`（组合根在执行前解析）。进程级装配面（`deps.capabilities`）
    只造一次，在这里取值才与「本次 run 的项目」对齐 —— 反过来在装配期取，会把第一个
    项目的设置施加给之后所有项目。

    **两条零回归边界**：`capabilities is None`（该步不启用）⇒ 原样返回；项目的
    `retmax` 与 `CapabilityDeps.retmax` 已经相同 ⇒ 也原样返回（避免每次多造一个对象，
    也让「没声明项目设置」这条路径与改动前**逐字相同**）。
    """
    if capabilities is None:
        return None
    project = getattr(context, "project", None)
    declared = getattr(project, "retmax", None)
    if declared is None or declared == getattr(capabilities, "retmax", None):
        return capabilities
    from dataclasses import replace

    return replace(capabilities, retmax=declared)


__all__ = ["RunnerFaces", "project_direction", "run_context", "runner_deps"]
