"""会话执行面：**建会话 → run →（交付物形状违约时）一次有界重问**（从 task_executor 拆出）。

**为什么单列**：`task_executor.py` 贴着 450 行硬上限，而「会话怎么起、提示词几段怎么拼、
冻结 manifest 怎么核、交付物不规则时怎么再问一次」是可独立读的一段装配 —— 与
`task_phase_helpers` / `session_prompts` 同一手法。本模块**不含**执行策略（谁该跑、
重试几次、失败怎么落地），只负责**一次会话**本身。

**W-6 的机制**（GOAL-20261125-117 EC-02）：汇编器对交付物形状的**点名拒绝一字未改**；
本模块只在拒绝**之前**多给模型一次机会 —— 把汇编器会说的话交给它，再交一版。第二次仍
违约 ⇒ 原样返回，下游照旧失败并点名（所以这里**不**吞掉任何失败事实）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from packages.application.ports.agent_runtime import (
    AgentRuntime,
    AgentSessionResult,
    AgentSessionSpec,
)
from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration import session_prompts
from packages.application.run_orchestration.deliverable_reask import structural_violation
from packages.domain.memory import ContextSnapshot
from packages.domain.session_state import AgentSessionState
from packages.domain.tasks import ResearchTask, TaskContract
from packages.domain.workspace import WorkspaceLease

if TYPE_CHECKING:  # 只借类型：`SessionSpecContext` 定义在 task_executor（本模块的调用方）
    from packages.application.run_orchestration.task_executor import SessionSpecContext


class ResumeManifestMismatchError(Exception):
    """resume 会话的 manifest 与冻结 snapshot 不一致（AGENTS.md §5）。"""


def _workspace_lease(spec_context: SessionSpecContext) -> WorkspaceLease | None:
    """本会话的租约；声明了租约能力却没有租约 ⇒ 装配即拒（GOAL-120 EC-01）。"""
    if spec_context.workspace_lease is not None:
        return spec_context.workspace_lease
    if spec_context.workspace_lease_required:
        raise InvalidInputError(
            "phase declares a capability whose policy requires a workspace lease"
            " (requires_workspace_lease) but this assembly produced none"
            f" (phase {spec_context.phase_id!r})"
        )
    return None


def run_session(
    runtime: AgentRuntime,
    task: ResearchTask,
    contract: TaskContract,
    spec_context: SessionSpecContext,
    trace_id: str,
) -> AgentSessionResult:
    """create_session（携带冻结 manifest 引用）+ run；resume 校验冻结语义。"""
    spec = AgentSessionSpec(
        task_id=task.id,
        task_contract=contract,
        role=spec_context.role,
        agent=spec_context.agent,
        frozen_tool_set=spec_context.frozen_tool_set,
        run_chain_tool_ids=spec_context.run_chain_tool_ids,
        session_tool_bindings=spec_context.session_tool_bindings,
        manifest_ref=spec_context.frozen_manifest_digest,
        # GOAL-20261201-120 EC-01：**租约事实**随 spec 进会话装配（此前从未被填充）。
        # 声明了租约能力却没有租约 ⇒ 在这里就拒绝（不等工具调用）。
        workspace_lease=_workspace_lease(spec_context),
        # GOAL-20261014-078 EC-01：检索内容进会话上下文（缺省 None ⇒ 逐字节不变）。
        context_snapshot=_context_snapshot(spec_context),
        # GOAL-20261016-081 EC-01：同一份摘录**进提示词**（缺省 None ⇒ 提示词逐字不变）。
        retrieval_prompt=session_prompts.retrieval_prompt(spec_context),
        # GOAL-20261018-082 EC-01：**前序知识那一段**（缺省 None ⇒ 提示词逐字不变）。
        prior_knowledge_prompt=session_prompts.prior_knowledge_prompt(spec_context),
        prior_retrieval_prompt=session_prompts.prior_retrieval_prompt(spec_context),
        # GOAL-20261020-091 EC-02：**被评对象**那一段（缺省 None ⇒ 提示词逐字不变）。
        review_material_prompt=session_prompts.review_material_prompt(spec_context),
        # GOAL-20261022-093：**上一轮评审结论**那一段（缺省 None ⇒ 提示词逐字不变）。
        review_outcome_prompt=session_prompts.review_outcome_prompt(spec_context),
        # GOAL-20261029-100 EC-03：**本次评审的逐条点表**那一段（缺省 None ⇒ 逐字不变）。
        review_points_prompt=session_prompts.review_points_prompt(spec_context),
        # GOAL-20261220-131 EC-03：深度分析相的选中假设段（缺省 None ⇒ 逐字不变）。
        selection_prompt=session_prompts.selection_prompt(spec_context),
        # GOAL-20261220-131 EC-04：本 run 环境自检段（缺省 None ⇒ 逐字不变）。
        environment_prompt=session_prompts.environment_prompt(spec_context),
        # GOAL-20261129-118 EC-05：**上一版被判负的逐字正文**（L2 重入时才挂）。
        phase_rejection_prompt=session_prompts.phase_rejection_prompt(spec_context),
        # GOAL-20261019-089 EC-02：**研究方向那一段**（缺省 None ⇒ 提示词逐字不变）。
        direction_prompt=session_prompts.direction_prompt(spec_context),
        endpoint=spec_context.endpoint,
        model=spec_context.model,
        # GOAL-20261201-121 EC-01：run 归属随 spec 进会话装配（制品来源写 `run:<id>`）。
        run_id=task.run_id.value,
        # GOAL-20261125-117 EC-02 / W-6：一次有界重问的修正说明（缺省 None ⇒ 逐字不变）。
        correction_prompt=spec_context.correction_prompt,
        # GOAL-20261215-127 EC-11：声明候选 + 硬能力随 spec 进会话装配（缺省空 ⇒ 不变）。
        fallback_candidates=spec_context.fallback_candidates,
        fallback_hard_capabilities=spec_context.fallback_hard_capabilities,
    )
    handle = runtime.create_session(spec)
    _assert_frozen_manifest(spec, spec_context)
    return runtime.run(handle.session_id)


def reask_if_unusable(  # noqa: PLR0913 - 与 run_session 同参 + 上一版结果（6 个是对的）
    runtime: AgentRuntime,
    task: ResearchTask,
    contract: TaskContract,
    spec_context: SessionSpecContext,
    trace_id: str,
    first: AgentSessionResult,
) -> AgentSessionResult:
    """交付物**违反它自己声明的形状** ⇒ 有界重问（GOAL-118 EC-06；不改判据）。

    - **未声明**（`contract.reask is None`）：既有行为**逐字不变** —— 恰一次重问，
      第二次仍违约就原样返回，下游照旧失败并点名；
    - **已声明**：最多 `max_retries` 次重问，每次把**全部**违约原因交给同一个任务、
      同一个角色/模型；用尽后仍违约 ⇒ 返回**失败**结果并点名
      `reask retries exhausted (max_retries=n)`（与「无进展」是两条不同的停止理由）。

    「重问」不是重试策略（那由 `retry_policy` 管，只覆盖瞬时失败）。
    """
    reask = contract.reask
    if reask is None:
        if first.status != "SUCCEEDED":
            return first
        violation = structural_violation(contract.id, first.structured_output)
        if violation is None:
            return first
        corrected = replace(spec_context, correction_prompt=violation)
        return run_session(runtime, task, contract, corrected, trace_id)
    current = first
    for _ in range(reask.max_retries):
        if current.status != "SUCCEEDED":
            return current
        violation = structural_violation(contract.id, current.structured_output)
        if violation is None:
            return current
        current = run_session(
            runtime,
            task,
            contract,
            replace(spec_context, correction_prompt=violation),
            trace_id,
        )
    if current.status == "SUCCEEDED":
        violation = structural_violation(contract.id, current.structured_output)
        if violation is not None:
            return replace(
                current,
                status=AgentSessionState.State.FAILED,
                message=(f"reask retries exhausted (max_retries={reask.max_retries}): {violation}"),
            )
    return current


def _context_snapshot(spec_context: SessionSpecContext) -> ContextSnapshot | None:
    """会话上下文快照（GOAL-20261014-078 EC-01）。

    `retrieval_context` 是 `retrieval_context.RetrievalContextView`（装配结果：快照 +
    逐条读数 + 空集合的理由）；**缺省 `None` ⇒ 返回 `None`**（不带上下文）。
    """
    view = spec_context.retrieval_context
    if view is None:
        return None
    return cast(ContextSnapshot | None, view.snapshot)


def _assert_frozen_manifest(spec: AgentSessionSpec, context: SessionSpecContext) -> None:
    """resume/会话必须基于冻结 snapshot：manifest 引用与 digest 不一致即拒绝。"""
    if spec.manifest_ref != context.frozen_manifest_digest:
        raise ResumeManifestMismatchError(
            f"session manifest ref {spec.manifest_ref!r} does not match frozen "
            f"{context.frozen_manifest_digest!r}"
        )


__all__ = ["ResumeManifestMismatchError", "reask_if_unusable", "run_session"]
