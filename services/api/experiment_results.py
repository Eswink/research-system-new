"""实验结果的**落库与多臂收敛**（GOAL-20261201-120 EC-04；自 `experiment_support` 分列）。

两件与派发逻辑无关、只消费结果的动作：

- `persist_run`：把实验（含可复现性审计）写进实验存储 —— 读面读的是存储，不是内存；
- `primary_arm_result`：成功时用**第一个臂**作兼容代表；任一臂执行失败/取消时返回失败 outcome，
  并在消息里保留每个臂的身份、状态与归因。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from packages.application.run_orchestration.task_executor import TaskExecutionResult


def persist_run(assembly: Any, result: Any) -> None:
    outcome = getattr(result, "experiment_outcome", None)
    if assembly.experiment_store is not None and outcome is not None:
        assembly.experiment_store.save_run(outcome.run)
        if outcome.audit is not None:
            assembly.experiment_store.save_audit(outcome.audit)


def primary_arm_result(results: list[TaskExecutionResult]) -> TaskExecutionResult:
    """聚合逐臂结果：失败/取消不可被首臂遮蔽，成功时保留首臂代表语义。

    消息对所有臂保留 id（可用时）、outcome 与各自的失败归因；失败聚合本身按声明
    顺序取第一个失败臂为代表，避免伪造状态或丢失 runner 识别失败所需的 `succeeded=False`。
    """
    primary = results[0]
    failed = next(
        (result for result in results if result.outcome in {"FAILED", "CANCELLED"}),
        None,
    )
    representative = failed if failed is not None else primary
    summary = "; ".join(_arm_attribution(result) for result in results)
    return replace(representative, message=f"{representative.message} (arms: {summary})")


def _arm_attribution(result: TaskExecutionResult) -> str:
    outcome = result.experiment_outcome
    arm = outcome.run.spec.arm if outcome is not None and outcome.run.spec is not None else None
    identity = arm or (outcome.run.id.value if outcome is not None else result.task.id.value)
    failure = result.failure_category.value if result.failure_category is not None else "none"
    return f"{identity}={result.outcome} (failure_category={failure}; message={result.message})"


__all__ = ["persist_run", "primary_arm_result"]
