"""Phase 边界的两种「停车」处置（GOAL-004/PLAN-048；GOAL-031 EC-03 从 `phase_runner` 拆出）。

**为什么单列**：`phase_runner.py` 有 450 行硬上限（规模门），EC-03 要把「声明式跳过」
串到任务终局读面上（`_execute_one_task` / `_run_group_task` 各加几行）——先按全仓既有的
「行为独立即单列」手法把这两个 parking 路径搬出来，执行循环本体因此留出余量。
**语义逐字节不变**：两个函数的判定、事件、返回的 `RunOutcome` 与搬迁前一致
（搬迁时逐行搬运，未改一个字符的判定）。

（`deps` / `ctx` 标注为 `Any`：两个参数对象定义在 `phase_runner`，从那边 import 会形成
导入环；本模块只按**属性**使用它们 —— `pause_requested` / `on_pause` / `human_gated` /
`approvals` / `emit` / `run_id` / `trace_id` / `frozen_manifest_digest`。）
"""

from __future__ import annotations

from typing import Any

from packages.application.ports.approval_store import ApprovalSpec
from packages.application.run_orchestration.outcomes import RunOutcome, TaskOutcome
from packages.domain.events import EventType
from packages.domain.run_state import ResearchRunState

SessionSpec = tuple[Any, Any, Any]


def pause_if_requested(
    deps: Any,
    ctx: Any,
    remaining: "list[tuple[SessionSpec, ...]]",
    outcomes: "list[TaskOutcome]",
) -> RunOutcome | None:
    """协作式暂停（PLAN-20260914-048）：组边界观测到暂停信号 → **零任务执行**
    返回 PAUSED，剩余 specs（含当前组）经 on_pause 交回 service 暂存。

    只读 canonical run state（service 注入谓词），不自己造暂停事实；
    已持租约的任务不受影响（不在本函数职责内撤销）。
    """
    if deps.pause_requested is None or not deps.pause_requested():
        return None
    if deps.on_pause is not None:
        deps.on_pause(tuple(spec for group in remaining for spec in group))
    return RunOutcome(
        run_id=ctx.run_id,
        state=ResearchRunState.State.PAUSED,
        message="paused at phase boundary (cooperative pause)",
        tasks=tuple(outcomes),
        manifest_digest=ctx.frozen_manifest_digest,
        system_failure=False,
    )


def pause_for_human_gate(
    deps: Any,
    ctx: Any,
    group: "tuple[SessionSpec, ...]",
    remaining: "list[tuple[SessionSpec, ...]]",
    outcomes: "list[TaskOutcome]",
) -> RunOutcome | None:
    """声明的 human gate：注册 ApprovalRecord + APPROVAL_REQUESTED 事件 +
    WAITING_FOR_APPROVAL outcome（剩余 specs 经 on_pause 交回 service 暂存）。
    没有 approvals store 时 service 不会给出 human_gated 集（fail-closed）。"""
    phase_id = group[0][2].phase_id
    if not phase_id or phase_id not in deps.human_gated or deps.approvals is None:
        return None
    approval = deps.approvals.register(
        ApprovalSpec(
            run_id=ctx.run_id,
            action=f"human-gate:{phase_id}",
            risk="HUMAN_GATE",
            context=phase_id,
            policy_source="protocol-gate",
            # requested_event_id 关联本应指向 approval.requested 事件，但发布在
            # register 之后且 publish 不回传 id；留空（审批记录本身即真相源）。
            requested_event_id="",
        )
    )
    deps.emit(
        EventType.APPROVAL_REQUESTED,
        {"run_id": ctx.run_id, "phase_id": phase_id, "approval_id": approval.id},
        ctx.run_id,
        ctx.trace_id,
        None,
    )
    if deps.on_pause is not None:
        deps.on_pause(tuple(spec for chunk in remaining for spec in chunk))
    return RunOutcome(
        run_id=ctx.run_id,
        state=ResearchRunState.State.WAITING_FOR_APPROVAL,
        message=f"awaiting human approval for phase {phase_id} (approval {approval.id})",
        tasks=tuple(outcomes),
        manifest_digest=ctx.frozen_manifest_digest,
    )


def park_for_retry(
    deps: Any,
    ctx: Any,
    group: "tuple[SessionSpec, ...]",
    position: int,
    run: Any,
) -> RunOutcome:
    """把「重排还没到期」的 run 停在 PAUSED，而不是判失败（PLAN-20260915-081）。

    失败的任务与其后全部 specs 一起交回 service 暂存供 resume。不能判失败：`FAILED`
    是终态（不在迁移表里），一落 FAILED 那条 `RETRY_SCHEDULED` 就再没有派发方会来取。

    GOAL-20261101-103 从 `phase_runner` 搬到本模块（该文件卡 450 行硬上限，而本模块
    正是「相边界的停车处置」的归属地）；判定、交回顺序与返回的 `RunOutcome` 逐字未变。
    """
    if deps.on_pause is not None:
        deps.on_pause(tuple(group[position:]) + tuple(spec for chunk in run.tail for spec in chunk))
    return RunOutcome(
        run_id=ctx.run_id,
        state=ResearchRunState.State.PAUSED,
        message=(
            f"task {group[position][0].id.value} retry scheduled; run parked until the retry is due"
        ),
        tasks=tuple(run.outcomes),
        manifest_digest=ctx.frozen_manifest_digest,
        system_failure=False,
    )


def pause_for_selection(
    deps: Any,
    ctx: Any,
    group: "tuple[SessionSpec, ...]",
    position: int,
    run: Any,
) -> RunOutcome:
    """选择门任务完成后的停车（GOAL-20261220-131 EC-03）。

    与 human gate 同形：剩余 specs（含当前组之后）经 `on_pause` 交回 service 暂存
    WAITING_FOR_APPROVAL；审批记录已由确定性选择门任务注册（`hypothesis-select:`），
    用户裁决指定 `selected_id` 后由既有 approve 路径续跑（进入深度分析相）。
    """
    if deps.on_pause is not None:
        deps.on_pause(tuple(group[position:]) + tuple(spec for chunk in run.tail for spec in chunk))
    return RunOutcome(
        run_id=ctx.run_id,
        state=ResearchRunState.State.WAITING_FOR_APPROVAL,
        message=(
            "hypothesis selection gate is pending: choose a candidate (approval context carries "
            "the candidate list; approve with selected_candidate or accept the default)"
        ),
        tasks=tuple(run.outcomes),
        manifest_digest=ctx.frozen_manifest_digest,
    )


def stop_or_edge_refusal(
    deps: Any,
    state: Any,
    rejection: Any,
    ctx: Any,
) -> str | None:
    """重入前的拒绝理由（GOAL-20261215-127 EC-03 + 既有回边上限）；不拒 ⇒ None。

    判定顺序固定：本相 `StopConditions`（max_iterations / budget_exhausted 硬限）→
    回边声明与次数上限；拒因逐字落进失败消息（读面可判）。从 `phase_runner` 搬出
    （该文件贴 450 行硬上限）；判定与返回逐字不变。
    """
    refusal = _stop_condition_refusal(deps, state, rejection, ctx.run_id)
    if refusal is not None:
        return refusal
    edge = state.declaration(rejection.phase_id, rejection.trigger)
    if edge is None or not state.can_reenter(rejection.phase_id, rejection.trigger):
        return str(rejection.verdict_text)
    return None


def _stop_condition_refusal(
    deps: Any,
    state: Any,
    rejection: Any,
    run_id: str,
) -> str | None:
    """本相 `StopConditions` 的拒绝理由（GOAL-20261215-127 EC-03）；无声明/未触顶 ⇒ None。"""
    from packages.application.run_orchestration.stop_conditions_runtime import (
        usage_at_hard_limit,
    )

    at_hard_limit = usage_at_hard_limit(
        deps.budget, run_id=run_id, policy=getattr(deps, "budget_policy", None)
    )
    refusal = state.stop_condition_refusal(rejection.phase_id, at_hard_limit=at_hard_limit)
    return str(refusal) if refusal is not None else None


__all__ = [
    "park_for_retry",
    "pause_for_human_gate",
    "pause_for_selection",
    "pause_if_requested",
    "stop_or_edge_refusal",
]
