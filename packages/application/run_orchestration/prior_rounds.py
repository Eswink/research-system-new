"""同 program 的**更早轮次** run 读取器（GOAL-20261220-131 EC-02 / W-14 口径扩大）。

**它补哪一格**：`prior_retrieval` 与 `review_outcome` 此前只取同一 program 的**上一轮**
（`prior[-1]`）；更早轮次的材料 / 判词读不到。本模块把「同 program、`program_index` 严格
小于当前 run」的全部更早 run 取出来，按 `program_index` 升序（同号用 run id 次序打破平票）
去重，供两个读取器聚合。

**边界**：

- 只读 `RunStore.get_run` / `RunStore.for_program`（零出网、零时钟、确定性）；
- 跨 program 读不到（`for_program` 只返回同一 program 的 run）；
- 无 program / run 行未落库 / 没有更早轮次 ⇒ 各自返回**可读状态**，由调用方点名理由
  （不返回伪装成空集合的成功状态）；
- 不新增域实体，不改 `RunStore` 端口。
"""

from __future__ import annotations

from typing import Any

from packages.application.ports.errors import InvalidInputError

#: `resolve_earlier_runs` 的状态值（闭集）。
MISSING = "missing"
NO_PROGRAM = "no_program"
NO_EARLIER = "no_earlier"
OK = "ok"


def _index_of(run: Any) -> int:
    """`program_index`（缺失的旧夹具按 0 处理，仅用于排序/比较）。"""
    value = getattr(run, "program_index", None)
    try:
        return int(value) if value is not None else 0
    except (TypeError, ValueError):
        return 0


def resolve_earlier_runs(
    runs: Any,
    run_id: str,
    *,
    program_runs: tuple[Any, ...] | None = None,
) -> tuple[str, tuple[Any, ...]]:
    """`(状态, 更早 run 升序元组)`：同 program、`program_index < current`、去重、确定性。

    `program_runs` 允许调用方传入它已经从 `runs.for_program(program_id)` 取好的同 program
    列表（同一份查询，避免重复读）；`None` ⇒ 本函数自己取。
    """
    try:
        run = runs.get_run(run_id)
    except (KeyError, InvalidInputError):
        return MISSING, ()
    program_id = getattr(run, "program_id", None)
    if not program_id:
        return NO_PROGRAM, ()
    current_index = getattr(run, "program_index", None)
    candidates: list[Any] = []
    seen: set[str] = set()
    for item in program_runs if program_runs is not None else runs.for_program(program_id):
        item_id = str(getattr(getattr(item, "id", item), "value", getattr(item, "id", "")))
        if item_id == run_id or item_id in seen:
            continue
        if current_index is not None and _index_of(item) >= _index_of(run):
            continue
        seen.add(item_id)
        candidates.append(item)
    if not candidates:
        return NO_EARLIER, ()
    ordered = sorted(
        candidates,
        key=lambda item: (
            _index_of(item),
            str(getattr(getattr(item, "id", item), "value", getattr(item, "id", ""))),
        ),
    )
    return OK, tuple(ordered)


__all__ = ["MISSING", "NO_EARLIER", "NO_PROGRAM", "OK", "resolve_earlier_runs"]
