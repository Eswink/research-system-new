"""程序级 goal target 的判定（GOAL-20261220-131 EC-06；自 `program_runner` 拆出守 450 行）。

`advance_program` 在 `goal_target` 声明在场时用它判「达标 ⇒ STOP_RULE / 未达标续 ⇒
CONTINUE / 超最大轮数 ⇒ STOP_GUARDRAIL」。读数来源经 `advance_program(goal_reading=...)`
注入的读数闭包（`ExperimentStore` 的 `experiment_result.json` metrics 或 evidence 制品）；
无读数 ⇒ 未达标并点名 `metric <name>=missing`。
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from packages.application.run_orchestration.program_runner import _Evaluation

from packages.domain.program import ResearchProgram, goal_target_met
from packages.domain.run import ResearchRun

GoalReading = Callable[[str, str], str | None]


def _reading_facts(target: Any, value_text: str | None) -> tuple[bool, list[str]]:
    """读数 → (是否达标, 被引事实)；缺读数 / 非数值 ⇒ 未达标并点名。"""
    facts: list[str] = []
    if value_text is None:
        facts.append(f"metric {target.metric}=missing")
        return False, facts
    facts.append(f"metric {target.metric}={value_text} {target.operator} {target.threshold}")
    try:
        return goal_target_met(target, Decimal(str(value_text))), facts
    except InvalidOperation:
        facts.append("metric value is not numeric")
        return False, facts


def goal_target_decision(
    program: ResearchProgram,
    last: ResearchRun,
    goal_reading: GoalReading | None,
) -> "_Evaluation":
    """按本 run 落库读数判 goal target（达标停 / 未达标续 / 超轮数护栏停并点名）。"""
    from packages.application.run_orchestration.program_runner import _Evaluation
    from packages.domain.program import ProgramDecisionKind

    target = program.goal_target
    assert target is not None
    last_index = last.program_index or 0
    value_text = goal_reading(last.id.value, target.metric) if goal_reading is not None else None
    met, facts = _reading_facts(target, value_text)
    upper = target.max_rounds if target.max_rounds is not None else program.max_runs
    facts.extend([f"goal_target max_rounds={upper}", f"program_index={last_index}"])
    compare = f"{target.metric}={value_text} {target.operator} {target.threshold}"
    if met:
        return _Evaluation(
            kind=ProgramDecisionKind.STOP_RULE,
            reason=f"goal target met ({compare}) ⇒ 按目标达标停",
            cited_run_id=last.id.value,
            cited_facts=tuple(facts),
        )
    if last_index >= upper:
        return _Evaluation(
            kind=ProgramDecisionKind.STOP_GUARDRAIL,
            reason=(
                f"goal target not met and max_rounds={upper} reached ({compare}) ⇒ 按上界护栏停"
            ),
            cited_run_id=last.id.value,
            cited_facts=tuple(facts),
        )
    return _Evaluation(
        kind=ProgramDecisionKind.CONTINUE,
        reason=(
            f"goal target not met ({compare}) and rounds remain ⇒ 继续下一轮"
            f"（{last_index}/{upper}）"
        ),
        cited_run_id=last.id.value,
        cited_facts=tuple(facts),
        start_index=last_index + 1,
    )


__all__ = ["GoalReading", "goal_target_decision"]
