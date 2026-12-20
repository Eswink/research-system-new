"""选择门裁决落库（GOAL-20261220-131 EC-03；自 `routers/approvals.py` 拆出守 450 行）。

`approve` + 可选 `selected_candidate`：未知候选 id ⇒ 422 点名；无 hypothesis store ⇒
503 点名（不伪装保存成功）；无已记录假设集 ⇒ 409；否则把选中的候选写回 `HypothesisSet`。
"""

from __future__ import annotations

from typing import Any

from services.api.errors import ApiError


def apply_selected_candidate(deps: Any, payload: Any, approval: Any) -> None:
    """选择门裁决：只在 `hypothesis-select:` 审批 + approve + 指定了候选时生效。"""
    from packages.application.run_orchestration.hypothesis_gate import (
        SELECTION_GATE_PREFIX,
        candidate_ids,
        reset_selection,
        selected_hypothesis_of_run,
    )

    if not approval.action.startswith(SELECTION_GATE_PREFIX):
        return
    if payload.decision != "approve" or payload.selected_candidate is None:
        return
    chosen = payload.selected_candidate
    known = candidate_ids(approval.context)
    if known and chosen not in known:
        raise ApiError(
            422,
            "Unknown Candidate",
            f"selected_candidate {chosen!r} is not among the gate candidates "
            f"({', '.join(known[:8])})",
        )
    store = getattr(deps, "hypothesis_store", None)
    if store is None:
        raise ApiError(503, "Hypothesis Store Unavailable", "hypothesis store not configured")
    current = selected_hypothesis_of_run(store, approval.run_id)
    if current is None:
        raise ApiError(409, "No Hypothesis Set", "no hypothesis set is recorded for this run")
    store.save(reset_selection(current, chosen))


__all__ = ["apply_selected_candidate"]
