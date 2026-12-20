"""Team resolution 的纯辅助函数（service 会话解析的私有逻辑）。"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from packages.application.run_orchestration.session_fallback import fallback_binding

#: 三个纯函数已移到 application 顶层（GOAL-120 EC-03：preflight 也要用，而 preflight
#: 不能 import 本包）。这里 re-export，既有导入点逐字不变。
from packages.application.session_tool_face import (
    flatten_tool_providers as flatten_tool_providers,
)
from packages.application.session_tool_face import (
    phase_tool_providers as phase_tool_providers,
)
from packages.application.session_tool_face import (
    run_chain_tool_ids as run_chain_tool_ids,
)
from packages.application.session_tool_face import (
    session_tool_face as session_tool_face,
)
from packages.domain.core import ID
from packages.domain.models import LLMEndpoint, ModelDefinition
from packages.domain.protocols import CompiledPhase, CompiledRunPlan
from packages.domain.roles import AgentSpec, RoleDefinition
from packages.domain.tasks import ResearchTask, TaskContract
from packages.domain.team_plan import PhaseAssignment
from packages.domain.workspace import WorkspaceLease

if TYPE_CHECKING:
    from packages.application.run_orchestration.context import RunContext
    from packages.application.run_orchestration.task_executor import SessionSpecContext

    SessionSpec = tuple[ResearchTask, TaskContract, SessionSpecContext]

_ContractFor = Callable[["RunContext", tuple[str, ...]], TaskContract]


def assigned_agents(assignment: PhaseAssignment) -> tuple[str, ...]:
    agents: list[str] = []
    for candidates in assignment.role_assignments.values():
        agents.extend(candidates)
    return tuple(agents)


def session_tool_bindings(plan: CompiledRunPlan, phase_id: str) -> tuple[tuple[str, str], ...]:
    """该 phase 的**会话工具绑定** `(provider_id, tool_name)`（GOAL-028 EC-01）。

    这是绑定的**唯一解释点**（域内声明 → 编译透传 → 这里解释 → adapter 消费）。
    返回序列与声明顺序一致，并做两条**点名拒绝**（不猜、不静默取其 一）：

    - 绑定的 provider id 必须在本 phase 的**会话工具面**内（冻结集 − run-chain 排除）：
      越界即装配期错误，点名越界的名字——拿一份不描述本次装配的声明去改工具面是不允许的。
    - 同一个 provider 绑定到**两个**工具名 ⇒ 点名拒绝（一次会话里一个 provider 不该有两个
      身份；静默取其一会让「声明」与实际装配分叉）。

    缺省（未声明）⇒ 空元组 ⇒ adapter 侧逐字保持既有语义（provider id 直接交给 SDK）。
    """
    phase = next((item for item in plan.phases if item.id == phase_id), None)
    if phase is None or not phase.session_tool_bindings:
        return ()
    allowed = set(session_tool_face(plan, phase_id))
    outside = sorted({item.provider_id for item in phase.session_tool_bindings} - allowed)
    if outside:
        raise ValueError(
            "session tool bindings reference providers outside this phase's session "
            f"tool face: {', '.join(outside)}"
        )
    pairs: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for binding in phase.session_tool_bindings:
        previous = seen.get(binding.provider_id)
        if previous is not None and previous != binding.tool_name:
            raise ValueError(
                f"provider {binding.provider_id} is bound to two tool names: "
                f"{previous!r} and {binding.tool_name!r}"
            )
        seen[binding.provider_id] = binding.tool_name
        pairs.append((binding.provider_id, binding.tool_name))
    return tuple(pairs)


def execution_target(
    context: "RunContext", agent_id: str
) -> tuple[LLMEndpoint | None, ModelDefinition | None]:
    """Agent 的**执行目标**（endpoint + model）——EC-03 解析点。

    解析链：`plan.resolved_models[agent_id]`（编译期定下的 agent → model 绑定，与
    `RunManifest.resolved_models` 同源）→ `catalog.models[model_id]` →
    `catalog.endpoints[model.endpoint_id]`。

    三段**各自独立**收敛为 None：没有 model 时两者都是 None；有 model 但其 endpoint
    不在目录里时返回 `(None, model)`——保留已解析出的那一半，拒绝消息才能精确到
    「缺 endpoint」而不是含糊地说「缺目标」。**不**回退到别的 model、**不**编造
    endpoint：解析是纯映射，拒绝语义在 adapter 侧由门链给（点名缺哪条事实）。
    这样「编译期绑定」与「会话期实际调用」始终是同一份事实，不会漂移。
    """
    model_id = context.plan.resolved_models.get(agent_id)
    if model_id is None:
        return None, None
    model = context.catalog.models.get(model_id)
    if model is None:
        return None, None
    endpoint = context.catalog.endpoints.get(model.endpoint_id)
    return endpoint, model


def _lease_required(context: "RunContext", phase_id: str) -> bool:
    """本相声明的能力里是否有策略要求**工作区租约**的（GOAL-120 EC-01）。

    判据取自策略声明本身（`allow_with_constraints` 的 `requires_workspace_lease: true`），
    不在代码里另立一张能力名清单 —— 策略改前缀/改要求时，装配期拒绝跟着变。
    """
    policy = context.catalog.policy
    if policy is None:
        return False
    capabilities = {
        requirement.capability
        for requirement in context.plan.tool_requirements
        if requirement.phase_id == phase_id
    }
    return any(
        rule.capability in capabilities and rule.constraints.get("requires_workspace_lease") is True
        for rule in policy.allow_with_constraints
    )


def _spec_context(  # noqa: PLR0913 - 装配面：context + phase/agent/role/目标，逐项来自调用点
    context: "RunContext",
    *,
    phase: CompiledPhase,
    agent: AgentSpec,
    role: RoleDefinition,
    endpoint: LLMEndpoint | None,
    model: ModelDefinition | None,
    workspace_lease: "WorkspaceLease | None" = None,
) -> "SessionSpecContext":
    """本 phase 的 `SessionSpecContext`（`resolve_sessions` 的装配细节，单列以守住函数长度门）。"""
    from packages.application.run_orchestration.task_executor import SessionSpecContext

    candidates, capabilities = fallback_binding(context.catalog, agent, role, model)
    return SessionSpecContext(
        role=role,
        agent=agent,
        frozen_manifest_digest=context.frozen_manifest_digest,
        # GOAL-20261215-127 EC-01：有效 Tool Set = 本相声明的 provider（按相收紧，W-42）。
        frozen_tool_set=phase_tool_providers(context.plan, phase.id),
        endpoint=endpoint,
        model=model,
        phase_id=phase.id,
        # GOAL-20261101-103 EC-01：本相策略随 spec 走（`phase.started` 的 payload 读它）。
        phase_strategy=str(phase.strategy),
        # GOAL-011 EC-01：本相 run-chain 能力所属 provider 不进会话工具列表。
        run_chain_tool_ids=run_chain_tool_ids(context.plan, phase.id),
        # GOAL-028 EC-01：会话工具绑定（越界 / 一 provider 两名字 ⇒ 点名 ValueError）。
        session_tool_bindings=session_tool_bindings(context.plan, phase.id),
        # GOAL-20261103-105 EC-03：本相运行链参数（取值决策在 phase_call_arguments）。
        run_chain_arguments=phase.run_chain_arguments,
        # GOAL-010 EC-02：phase 声明的输入制品随 spec 走（来源由库内对象复核）。
        declared_input_artifacts=tuple(phase.inputs),
        # GOAL-20261016-081 EC-04：跨相输入（产出方, 产物名）；性质由产出方决定。
        cross_phase_inputs=tuple(phase.cross_phase_inputs),
        # GOAL-20261014-077 EC-02：本次 run 的领域实体（在场事实；缺省 None 不变）。
        run=context.run,
        # GOAL-20261019-089 EC-02：本项目的研究方向（组合根在执行前解析；缺省 None）。
        direction=context.direction,
        # GOAL-120 EC-01：租约事实（写/执行工具按它判「无租约不得写入」；缺 ⇒ 拒）。
        workspace_lease=workspace_lease,
        workspace_lease_required=_lease_required(context, phase.id),
        fallback_candidates=candidates,
        fallback_hard_capabilities=capabilities,
        environment=getattr(context, "environment", None),
        skill_prompt=_skill_prompt_for(context, role, agent),
    )


def _skill_prompt_for(context: "RunContext", role: RoleDefinition, agent: AgentSpec) -> str | None:
    """GOAL-20261220-131 EC-07：本任务引用 skill 的指令段（无 instruction ⇒ None）。"""
    from packages.application.run_orchestration.skill_prompt import skill_prompt_for

    return skill_prompt_for(role, agent, context.catalog.skills)


def resolve_sessions(
    context: "RunContext",
    contract_for: _ContractFor,
    workspace_allocator: Any | None = None,
) -> "tuple[SessionSpec, ...]":
    """M4 team resolution：phase assignments → ResearchTask + session spec。

    `workspace_allocator`（GOAL-120 EC-01，可选）：按 `agent_session_id` 取得
    `SessionWorkspace`（租约 + 根目录）。缺省 `None` ⇒ 不取租约（既有装配逐字不变；
    声明了租约能力的相在 `run_session` 处以点名拒绝收敛）。
    """
    resolved: list[SessionSpec] = []
    assignments = {item.phase_id: item for item in context.plan.phase_assignments}
    for phase in context.plan.phases:
        assignment = assignments.get(phase.id)
        if assignment is None:
            continue
        for agent_id in assigned_agents(assignment):
            agent = context.catalog.agents[agent_id]
            role = context.catalog.roles[agent.role]
            contract = contract_for(context, phase.task_contract_refs)
            endpoint, model = execution_target(context, agent_id)
            task = ResearchTask(
                id=ID.generate(),
                run_id=context.run.id,
                contract_id=contract.id,
                assigned_agent_id=agent_id,
                status="CREATED",
                idempotency_key=f"{context.run.id.value}:{phase.id}:{agent_id}",
            )
            resolved.append((
                task,
                contract,
                _spec_context(
                    context,
                    phase=phase,
                    agent=agent,
                    role=role,
                    endpoint=endpoint,
                    model=model,
                    workspace_lease=_acquire_lease(
                        workspace_allocator,
                        task.idempotency_key or f"{context.run.id.value}:{phase.id}:{agent_id}",
                    ),
                ),
            ))
    return tuple(resolved)


def _acquire_lease(workspace_allocator: Any | None, identity: str) -> "WorkspaceLease | None":
    """一次会话的租约（分配面缺席 ⇒ `None`；`run_session` 决定是否因此拒绝）。

    `identity` 用任务的 **idempotency key**（`run:phase:agent`）：同一租约在重复解析时
    复用（`resolve_sessions` 每次生成新 task id，不能用它当身份）。
    """
    if workspace_allocator is None:
        return None
    entry = workspace_allocator.acquire(identity)
    return getattr(entry, "lease", None)
