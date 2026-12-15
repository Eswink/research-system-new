"""同批评审「先评完再判」的执行面（GOAL-20261018-087 EC-01/EC-02/EC-03）。

**它补哪一格**：`phase_runner._run_group_task` 在 `step.failure` 非空时**立即**返回失败
`RunOutcome` ⇒ 同一 phase 的**后续任务不再执行**。对研究循环里的一批评审者，这意味着
**第一位判负的评审者就把整个 run 打死**，第二位连跑都不跑 ⇒ 阶梯说的「两个模型在同一个
上游产物上给出**不同判词**」在**结构上不可达**（实测：两位评审者都判负 ⇒
`state: FAILED, records: 1, panels: []`）。

**本模块只做三件事**：判定这一组要不要「先评完再判」、把组内失败**记下来**让同组继续、
组末把**全体**票型汇成一条点名每位评审者的失败。

**三条边界**（逐条可判）：

1. **不吞判负**：全体评完后仍有任一位判负 ⇒ run **仍然 `FAILED`**（终态与既有语义一致）。
   被改的只有**时机**与**可见性**。
2. **有条件的**：只有该组**全部**任务都声明了 `review_panel: COMPLETE_THEN_JUDGE` 才生效；
   缺一 ⇒ 逐字回到既有 fail-fast（那条声明是承诺，不是半数生效）。
3. **不复用 `on_task_failure: CONTINUE`**：那是「容忍失败、run 收敛 `DEGRADED`」的既有
   语义（判负成了可带走的瑕疵），与本模块的「先评完、再判负」是两件事。
"""

from __future__ import annotations

from typing import Any

from packages.application.run_orchestration.outcomes import TaskOutcome

#: 声明键的取值（与 `packages/domain/failure_policy.ReviewPanelFailure` 同一个名字）。
COMPLETE_THEN_JUDGE = "COMPLETE_THEN_JUDGE"


def panel_plan(group: tuple[Any, ...]) -> bool:
    """这一组任务是否**全部**声明了「先评完再判」（缺一即不生效）。

    「半数生效」会让同一组里两位评审者**一个评完、一个被短路** —— 那正是本 GOAL 要消灭的
    形态（看起来有面板、其实只有一票）。
    """
    if not group:
        return False
    return all(_declares(contract) for _task, contract, _spec in group)


def _declares(contract: Any) -> bool:
    view = getattr(contract, "failure_policy_view", None)
    if view is None:
        return False
    return bool(view().panel_completes_before_judging)


def reviewer_target(spec_context: Any) -> str:
    """一位评审者的**解析后目标**（`endpoint/model_name`；与 GOAL-084/085/086 同源）。

    取不到任一半 ⇒ `"unknown"`（**不**拼半个目标、**不**回落到 agent 名）。
    """
    endpoint_id = getattr(getattr(spec_context, "endpoint", None), "id", None)
    model_name = getattr(getattr(spec_context, "model", None), "model_name", None)
    if not endpoint_id or not model_name:
        return "unknown"
    return f"{endpoint_id}/{model_name}"


def record_rejection(run: Any, task: Any, step: Any) -> None:
    """把这一位评审者的**判负**记账（`run.outcomes`），让同组继续跑。

    判负**没被吞掉**：它进 `outcomes`，组末由 `panel_rejection` 取出并变成 run 的失败。
    这里之所以不返回 `RunOutcome`：那会让同组剩下的评审者**不执行**，分歧就永远不会出现。

    `verdict` 取**门上的裁决**（`step.failure` 的来源已丢了载体 —— 失败 `RunOutcome` 只有
    消息）。传 `None` ⇒ 组末按 `"UNKNOWN"` 点名（**不**猜成 PASS/REJECT）。
    """
    run.outcomes.append(
        TaskOutcome(
            task=task,
            outcome="FAILED",
            verdict=_verdict_of(step),
            message=step.failure.message if step.failure is not None else "",
            failure_policy=COMPLETE_THEN_JUDGE,
        )
    )


def _verdict_of(step: Any) -> str | None:
    """这一位评审者的裁决（门上给的；取不到 ⇒ `None`，组末按 `UNKNOWN` 点名，不猜）。"""
    return getattr(step, "verdict", None)


def record_success(run: Any, task: Any, step: Any) -> None:
    """一个任务成功：handoff + outcome 记账。

    放在本模块（而不是执行器里）是为了守住 `phase_runner` 的 **450 行硬上限** ——
    它已经贴着上限，组级记账的三件事（判负 / 成功 / 组末判定）因此收在一处。
    """
    run.handoffs[task.id.value] = step.handoff
    run.outcomes.append(
        TaskOutcome(
            task=task,
            outcome="SUCCEEDED",
            verdict=step.verdict,
            skipped=step.skipped,
            chain_outputs=step.chain_outputs,
            annotations=step.annotations,
        )
    )


def panel_rejection(
    deps: Any,
    group: tuple[Any, ...],
    run: Any,
    run_id: str,
    *,
    phase_id: str = "",
) -> Any | None:
    """组末判定：有**未被容忍的**判负 ⇒ `PhaseStep`（rejected 命中回边则回边，否则失败）。

    GOAL-20261215-127 EC-02：面板组末判负不再直接 `deps.fail`，而是走 `rejection_for`
    （先评完再判负，判词逐字进重入提示词）——在 `review` 相声明了
    `on_result(review_rejected → plan)` 的协议上，判负会由 `_reenter` 接走并回边到
    `plan` 改稿；未声明该 when 的协议逐字回到 `deps.fail`（既有语义不变）。

    判负的**后果没变**：没有可接的回边时，run 仍 `FAILED`；变了的是「等到全体评完才
    判」、回边可达性、以及失败消息逐条点名全体票型（`_message` 保留原句）。
    """
    verdicts = _verdicts(group, run)
    rejected = tuple(item for item in verdicts if item[1] != "PASS")
    if not rejected:
        return None
    message = _message(rejected, verdicts)
    from packages.application.run_orchestration.phase_failures import failure_step

    tctx = _PanelTaskContext(phase_id=phase_id, group=group, run_id=run_id)
    return failure_step(
        deps,
        tctx,
        message,
        False,
        review_rejected=True,
    )


class _PanelTaskContext:
    """`failure_step` 所需的 `tctx` 最小面（组末判负没有单一 task 的 spec_context 时用）。

    面板组末判负的 `tctx` 不是某一个任务：它只要 `task`（用于消息与 fail 记账）、
    `contract`（`failure_policy_view`）、`spec_context`（`phase_id` 用于回边声明）与 `ctx`。
    这里构造一个最小对象，让同一个 `failure_step` 分叉点（容忍 → 回边 → fail）只此一条。
    """

    __slots__ = ("task", "contract", "spec_context", "ctx")

    def __init__(self, *, phase_id: str, group: tuple[Any, ...], run_id: str) -> None:
        task, contract, spec_context = group[0]
        self.task = task
        self.contract = contract
        if phase_id:
            spec_context = _with_phase_id(spec_context, phase_id)
        self.spec_context = spec_context
        self.ctx = _PanelCtx(run_id)


class _PanelCtx:
    """`failure_step` 读取的 ctx（run_id/trace_id）；组末无独立 ctx。"""

    __slots__ = ("run_id", "trace_id")

    def __init__(self, run_id: str) -> None:
        self.run_id = str(run_id or "")
        self.trace_id = ""


def _with_phase_id(spec_context: Any, phase_id: str) -> Any:
    from dataclasses import replace

    try:
        return replace(spec_context, phase_id=phase_id)
    except TypeError:
        return spec_context


def _verdicts(group: tuple[Any, ...], run: Any) -> list[tuple[str, str]]:
    """本组每位评审者的 `(目标, verdict)`（按声明顺序）。

    只收**本模块记账的判负**（`failure_policy is COMPLETE_THEN_JUDGE`）与**通过的**任务；
    `on_task_failure: CONTINUE` 记下的被容忍失败**不在此列**（那是另一个声明面）。
    """
    by_task = {outcome.task.id.value: outcome for outcome in run.outcomes}
    pairs: list[tuple[str, str]] = []
    for task, _contract, spec in group:
        outcome = by_task.get(task.id.value)
        if outcome is None:
            continue
        if outcome.outcome == "FAILED" and outcome.failure_policy != COMPLETE_THEN_JUDGE:
            continue
        pairs.append((reviewer_target(spec), str(outcome.verdict or "UNKNOWN")))
    return pairs


def _message(rejected: tuple[tuple[str, str], ...], verdicts: list[tuple[str, str]]) -> str:
    """失败消息（逐条点名 + 全体票型；两个面都必须读得出）。"""
    down = ", ".join(f"{target}={verdict}" for target, verdict in rejected)
    panel = ", ".join(f"{target}={verdict}" for target, verdict in verdicts)
    return (
        f"review panel rejected the artifact after every reviewer finished: "
        f"{len(rejected)} of {len(verdicts)} reviewer(s) rejected ({down}); "
        f"panel verdicts: {panel}"
    )


__all__ = [
    "COMPLETE_THEN_JUDGE",
    "panel_plan",
    "panel_rejection",
    "record_rejection",
    "record_success",
    "reviewer_target",
]
