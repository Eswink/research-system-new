"""把 `prior_retrieval.build_prior_retrieval` 包成组合根可用的闭包（GOAL-20261217-129 EC-03）。

与 `prior_knowledge_support` / `review_outcome_support` **同形同层**：这两个组合根
（SQLite / Postgres）共用这一处装配决策；`runs_store` 与 `artifacts` 是组合根持有的
**同一实例**（读的是刚落库的上一轮制品）。

**默认行为逐字不变**：闭包只在组合根**显式**接上时生效（`prior_retrieval=None` ⇒
提示词里没有那一段）。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def prior_retrieval_builder(*, runs_store: Any, artifacts: Any) -> Callable[[str], Any]:
    """`(run_id) -> PriorRetrievalView` 的闭包（两个组合根共用这一处装配决策）。"""
    from packages.application.run_orchestration.prior_retrieval import build_prior_retrieval

    def build(run_id: str) -> Any:
        return build_prior_retrieval(runs_store, artifacts, run_id=run_id)

    return build


__all__ = ["prior_retrieval_builder"]
