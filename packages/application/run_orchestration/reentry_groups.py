"""重入的**分组与后缀构造**（GOAL-20261215-126 EC-06；自 `phase_runner.py` 拆出）。

`phase_runner.py` 守 450 行硬上限；「按相分组 / 找 goto / 构造 `@iteration` 新任务/
挂判词」是可独立读的一段纯函数，正常重入与 `resume_rebuilt` 续回共用它 —— 两处各写
一份会让同一后缀在重启后换一套幂等键。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from packages.application.run_orchestration.phase_deps import SessionSpec
from packages.application.run_orchestration.retrieval_context import (
    WIDE_RETRIEVAL_ITEMS as WIDE_ITEMS,
)
from packages.domain.core import ID


def phase_groups(specs: tuple[SessionSpec, ...]) -> Iterator[tuple[SessionSpec, ...]]:
    """按连续相同 phase_id 分组（resolve_sessions 按 DAG 序产出，同 phase 连续）。"""
    index = 0
    while index < len(specs):
        phase_id = specs[index][2].phase_id
        end = index
        while end < len(specs) and specs[end][2].phase_id == phase_id:
            end += 1
        yield specs[index:end]
        index = end


def group_index(groups: list[tuple[SessionSpec, ...]], phase_id: str) -> int | None:
    for index, group in enumerate(groups):
        if group[0][2].phase_id == phase_id:
            return index
    return None


def group_specs(specs: tuple[SessionSpec, ...]) -> tuple[tuple[SessionSpec, ...], ...]:
    """按相分组（`_remaining_specs` 与重入口共用同一分组口径）。"""
    return tuple(phase_groups(specs))


def fresh_group(group: tuple[SessionSpec, ...], iteration: int) -> tuple[SessionSpec, ...]:
    """重入的每个任务都是**新任务**（新 id / 新幂等键 `@iteration`；attempt 从 1 起）。"""
    fresh: list[SessionSpec] = []
    for task, contract, context in group:
        key = task.idempotency_key
        fresh.append((
            replace(
                task,
                id=ID.generate(),
                idempotency_key=None if key is None else f"{key}@{iteration}",
            ),
            contract,
            replace(context, reentry_previous_owner=task.id.value, retrieval_max_items=WIDE_ITEMS),
        ))
    return tuple(fresh)


def with_rejection(
    group: tuple[SessionSpec, ...], goto: str, verdict_text: str
) -> tuple[SessionSpec, ...]:
    """只给 **goto 相**挂逐字判词（下游相不重复读同一段）。"""
    if group[0][2].phase_id != goto:
        return group
    return tuple(
        (task, contract, replace(context, phase_rejection_prompt=verdict_text))
        for task, contract, context in group
    )


def reentry_suffix(
    groups: list[tuple[SessionSpec, ...]] | tuple[tuple[SessionSpec, ...], ...],
    goto: str,
    iteration: int,
    verdict_text: str,
) -> tuple[SessionSpec, ...]:
    """重入后缀：goto 相及其下游的**新任务**（新 id / `key@iteration` 幂等键）。"""
    materialized = list(groups)
    start = group_index(materialized, goto)
    if start is None:
        return ()
    return tuple(
        task_spec
        for group in materialized[start:]
        for task_spec in with_rejection(fresh_group(group, iteration), goto, verdict_text)
    )


__all__ = [
    "fresh_group",
    "group_index",
    "group_specs",
    "phase_groups",
    "reentry_suffix",
    "with_rejection",
]
