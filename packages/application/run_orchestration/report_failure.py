"""报告任务的失败面（GOAL-20261130-119 EC-04；自 `report_task.py` 拆出守 450 行规模门）.

**为什么单列**：与 `manuscript_facts.py` / `report_facts.py` 从各自的任务模块拆出同一手法 ——
「一次报告汇编失败怎么收敛」与「报告怎么装」是两件事。判词的主语（被拒文档）在这里
唯一决定：`manuscript` / `revised manuscript` / 无归属时才是 `narrative`。
"""

from __future__ import annotations

from typing import Any

from packages.application.run_orchestration.task_executor import TaskExecutionResult
from packages.domain.enums import FailureCategory
from packages.domain.tasks import ResearchTask


def failed(
    task: ResearchTask,
    message: str,
    category: FailureCategory,
    *,
    document: str | None = None,
) -> TaskExecutionResult:
    """失败结果（`document` 与判词的主语同源；GOAL-119 EC-04）。"""
    return TaskExecutionResult(
        task=task,
        outcome="FAILED",
        message=message,
        failure_category=category,
        document=document,
    )


def document_label(document: str | None) -> str:
    """被拒文档 → 判词里的主语（未知 ⇒ 沿用 `narrative`，不冒充手稿）。"""
    labels = {"manuscript": "manuscript", "revision": "revised manuscript"}
    return labels.get(document or "", "narrative")


def missing_faces(deps: Any) -> str | None:
    """缺哪件装配（点名到**字段名**；齐了返回 `None`）。"""
    for name in ("ledger", "reviews"):
        if getattr(deps, name) is None:
            return name
    return None


__all__ = ["document_label", "failed", "missing_faces"]
