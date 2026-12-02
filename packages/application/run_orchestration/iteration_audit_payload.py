"""`iteration_audit` 的**载荷**构造（自 `back_edges_runtime` 拆出：规模门 450 行）。

**为什么单列**：`back_edges_runtime.py` 贴 450 行硬上限，而「审计载荷有哪些字段」是
一件**可独立读**的事（每个字段逐条有出处）。拆出后 `write_iteration_audit` 只负责
「取快照 → 写快照 → 写制品 → 登记证据」这条动作链。

**字段与语义逐字未变**：本次拆分只为守门，不改任何一个键、不改变量的来历。
"""

from __future__ import annotations

from typing import Any

from packages.application.run_orchestration import script_readings as readings


def audit_payload(  # noqa: PLR0913 - 审计载荷即契约（字段逐条有出处）
    store: Any,
    *,
    run_id: str,
    phase_id: str,
    iteration: int,
    trigger: str,
    verdict_id: str,
    verdict_text: str,
    document: str | None,
    goto: str,
    before: dict[str, str],
    after: dict[str, str],
    changes: list[dict[str, object]],
    snapshot_id: str | None,
) -> dict[str, object]:
    """一次重入的审计载荷（`iteration_audit` 制品的正文）。

    `script_change` 的配对依据是 `supersedes` 链（GOAL-122 EC-04 / `W-29`）：链从
    **制品店**读（快照只有文本）；歧义 ⇒ `ScriptPairingError` 点名，不写一个猜的读数。
    """
    plan_ids = sorted({*readings.plan_ids(before), *readings.plan_ids(after)})
    return {
        "run_id": run_id,
        "phase_id": phase_id,
        "iteration": iteration,
        "trigger": trigger,
        "verdict_id": verdict_id,
        "verdict_text": verdict_text,
        # GOAL-119 EC-04：被拒文档（`manuscript` / `revision`；无归属 ⇒ `null`）。
        "document": document,
        "changes": changes,
        # GOAL-121 EC-05：脚本级前后读数（计划制品的脚本 digest + 行数；与逐制品
        # `changes` 并列 —— 重入会写**新**计划制品，脚本的「前/后」不在同一条里）。
        "script_change": readings.script_readings(
            before, after, supersedes=readings.plan_supersedes(store, plan_ids)
        ),
        "basis": f"{trigger} at iteration {iteration - 1} ({verdict_id}); re-entered {goto}",
        "before_snapshot_id": snapshot_id,
        "after_digests": {item["artifact_id"]: item["digest_after"] for item in changes},
    }


__all__ = ["audit_payload"]
