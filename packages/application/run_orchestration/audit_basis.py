"""`iteration_audit` 的 `basis` 那一格（自 `back_edges_runtime` 拆出：规模门 450 行）。

**为什么只拆这一格**：`back_edges_runtime.py` 贴 450 行硬上限，而 `basis` 是**唯一**
可独立成句的字段（「第几次判负、判词 id 是什么、重入到哪一相」一行为文）。拆出后
`write_iteration_audit` 的其余字段仍在原处 —— 那里是它们唯一的出处。

**逐字不变**：`basis` 的文案与拼法一个字都没改。
"""

from __future__ import annotations

from typing import Any


def audit_basis(rejection: Any, *, iteration: int, goto: str) -> str:
    """`basis` 那一句（`<trigger> at iteration <n-1> (<verdict_id>); re-entered <goto>`）。"""
    return (
        f"{rejection.trigger.value} at iteration {iteration - 1} "
        f"({rejection.verdict_id}); re-entered {goto}"
    )


__all__ = ["audit_basis"]
