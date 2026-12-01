"""实验结果的**落库与多臂收敛**（GOAL-20261201-120 EC-04；自 `experiment_support` 分列）。

两件与派发逻辑无关、只消费结果的动作：

- `persist_run`：把实验（含可复现性审计）写进实验存储 —— 读面读的是存储，不是内存；
- `primary_arm_result`：多臂时用**第一个臂**代表这次任务（声明顺序即语义），并把全部臂
  id 放进消息（读面可逐条复核）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any


def persist_run(assembly: Any, result: Any) -> None:
    outcome = getattr(result, "experiment_outcome", None)
    if assembly.experiment_store is not None and outcome is not None:
        assembly.experiment_store.save_run(outcome.run)
        if outcome.audit is not None:
            assembly.experiment_store.save_audit(outcome.audit)


def primary_arm_result(results: list[Any]) -> Any:
    """主臂结果（声明顺序的第一个）+ 在消息里点名全部臂。"""
    primary = results[0]
    labels = ", ".join(
        str(result.experiment_outcome.run.id.value)
        for result in results
        if result.experiment_outcome is not None
    )
    return replace(primary, message=f"{primary.message} (arms: {labels})")


__all__ = ["persist_run", "primary_arm_result"]
