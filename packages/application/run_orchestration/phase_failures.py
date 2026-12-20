"""任务失败的**唯一分叉点**（GOAL-20261129-118 从 `task_phase_helpers` 拆出）。

**为什么单列**：`task_phase_helpers.py` 贴着 450 行硬上限，而 L2 回边需要在失败分叉处
（`deps.fail` **之前**）判断「这次判负能不能拿判词回去改一次」。分叉的语义只此一份：
容忍（`CONTINUE`）优先，其次可回边（`rejected`），否则既有 `deps.fail(...)`。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.run_orchestration.back_edges_runtime import (
    rejection_for,
)
from packages.application.run_orchestration.outcomes import TaskOutcome
from packages.domain.events import EventType
from packages.domain.failure_policy import OnTaskFailure
from packages.domain.tasks import ResearchTask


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
    # GOAL-20261129-118 EC-02：这次判负**命中回边**（有界、有声明）⇒ 交回执行循环
    # 重入上游相；非 None 时 `failure` 必为 None（run **没有**被判失败）。
    rejected: Any | None = None
    #: GOAL-20261220-131 EC-03：选择门任务完成后的等待标记（审批 context 的 JSON 文本）。
    #: 非 None ⇒ 执行循环在此停车等待用户裁决（与 human gate 同形）。
    awaiting_selection: str | None = None


def tolerated_outcome(task: ResearchTask, message: str) -> TaskOutcome:
    """被容忍失败的 `TaskOutcome`（GOAL-004 cycle 3）：记账但不改 run 的走向。"""
    return TaskOutcome(
        task=task,
        outcome="FAILED",
        verdict=OnTaskFailure.CONTINUE,
        message=message,
        failure_policy=OnTaskFailure.CONTINUE,
    )


def failure_step(  # noqa: PLR0913 - 失败分叉的完整事实（容忍/回边/失败）
    deps: Any,
    tctx: Any,
    message: str,
    system_failure: bool,
    *,
    verdict: str | None = None,
    gate_rejected: bool = False,
    failure_category: str | None = None,
    document: str | None = None,
    experiment_failed: bool = False,
    audit_incomplete: bool = False,
    review_unavailable: bool = False,
    review_rejected: bool = False,
    target_not_met: bool = False,
) -> PhaseStep:
    """一个任务失败该怎么落地——**唯一的失败分叉点**（EC-03 / GOAL-118 EC-02）。

    顺序固定：**容忍**（`CONTINUE`，L1 语义）→ **可回边**（L2，有界）→ 既有 `deps.fail`。
    回边不吞判负：重入用尽后仍由同一 `deps.fail` 收敛，消息逐字保留本次判词。
    `document` 是**被拒文档**（`manuscript` / `revision`；GOAL-119 EC-04），随拒绝进审计。
    `experiment_failed`（GOAL-121 EC-04）是**声明事实**：本相声明了沙箱实验 ⇒ 实验执行
    失败可以回边改脚本；分类组合（必须 `EXECUTION_FAILURE`）由 `classify_rejection` 判。
    """
    if tctx.contract.failure_policy_view().tolerated:
        _emit_tolerated(deps, tctx, message)
        return PhaseStep(tolerated_failure=message, verdict=verdict)
    rejection = _rejection_for(
        deps,
        tctx,
        message,
        gate_rejected=gate_rejected,
        failure_category=failure_category,
        document=document,
        experiment_failed=experiment_failed,
        audit_incomplete=audit_incomplete,
        review_unavailable=review_unavailable,
        review_rejected=review_rejected,
        target_not_met=target_not_met,
    )
    if rejection is not None:
        return PhaseStep(rejected=rejection, verdict=verdict)
    return PhaseStep(failure=deps.fail(tctx.ctx.run_id, message, system_failure), verdict=verdict)


def _emit_tolerated(deps: Any, tctx: Any, message: str) -> None:
    """被容忍失败仍要发 `task.failed`（载荷逐字同既有；单列守函数长度门）。"""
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


def _rejection_for(  # noqa: PLR0913 - 失败事实逐项来自调用方（与 failure_step 同一组）
    deps: Any,
    tctx: Any,
    message: str,
    *,
    gate_rejected: bool,
    failure_category: str | None,
    document: str | None,
    experiment_failed: bool,
    audit_incomplete: bool,
    review_unavailable: bool,
    review_rejected: bool,
    target_not_met: bool = False,
) -> Any:
    """`failure_step` 的回边判定（单列守函数长度门；语义逐字不变）。"""
    return rejection_for(
        getattr(deps, "back_edges", None),
        run_id=tctx.ctx.run_id,
        phase_id=tctx.spec_context.phase_id,
        task_id=tctx.task.id.value,
        verdict_text=message,
        gate_rejected=gate_rejected,
        failure_category=failure_category,
        document=document,
        experiment_failed=experiment_failed,
        audit_incomplete=audit_incomplete,
        review_unavailable=review_unavailable,
        review_rejected=review_rejected,
        target_not_met=target_not_met,
    )


def failure_or_deferred(deps: Any, tctx: Any, execution: Any) -> PhaseStep:
    """未成功的执行 → 「停车等重排」或「按契约失败策略落地」（两件事必须分开）。

    `retry_deferred` 不是终局失败：durable 侧已经排了下一次尝试（带 deadline），由派发方
    再来取。这里不 fail run —— FAILED 是终态，会把那条重排变成孤儿（PLAN-20260915-081）。

    **实验失败的声明事实**（GOAL-121 EC-04）：执行在这里**短路在验收门之前**，因此
    「本相声明了沙箱实验」只能在这里显式传下去 —— 只改分类器不会生效（它收不到这个事实）。
    """
    if execution.retry_deferred:
        return PhaseStep(retry_deferred=True)
    category = getattr(execution, "failure_category", None)
    return failure_step(
        deps,
        tctx,
        f"task {tctx.task.id.value} failed: {failure_text(execution)}",
        category is not None,
        failure_category=None if category is None else str(getattr(category, "value", category)),
        document=getattr(execution, "document", None),
        experiment_failed=getattr(tctx.contract, "experiment", None) is not None,
        # GOAL-20261215-127 EC-02：评审模型不可用（MODEL_* 类别）⇒ review_unavailable
        # 有真生产者（评审相声明该 when 才回边）。
        review_unavailable=_review_unavailable(category),
        # GOAL-20261215-127 EC-02：审计载荷缺必需事实 ⇒ audit_incomplete 有真生产者。
        audit_incomplete=bool(getattr(execution, "audit_incomplete", False)),
    )


def _review_unavailable(category: Any) -> bool:
    """评审执行失败类别是否属于「评审模型不可用」（GOAL-20261215-127 EC-02 生产者）。

    只认 MODEL_MODEL 传输层瞬时/不可用类别（MODEL_RELAY_UNAVAILABLE / MODEL_TIMEOUT /
    MODEL_RATE_LIMIT）——它们是「评审模型不可用」的事实。其它失败（配置/校验）不映射，
    由既有 fail 路径收敛。
    """
    if category is None:
        return False
    value = str(getattr(category, "value", category))
    return value in {
        "MODEL_RELAY_UNAVAILABLE",
        "MODEL_TIMEOUT",
        "MODEL_RATE_LIMIT",
    }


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


__all__ = ["PhaseStep", "failure_or_deferred", "failure_step", "failure_text", "tolerated_outcome"]
