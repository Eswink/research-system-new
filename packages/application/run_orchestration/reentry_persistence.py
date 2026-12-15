"""重入事实的**先写记录 / 续回读取**（GOAL-20261215-126 EC-06；自 `back_edges_runtime` 拆出）。

**为什么单列**：`back_edges_runtime.py` 守 450 行硬上限；重入记录的写入/读取/收口是独立
的一段，且被 `phase_runner` / `runner_wiring` / `reentry_resume` 三处共用。没有这些函数时，
进程在重入后缀里崩溃后 `resume_rebuilt` 只能看到「初始幂等键」的任务，整个 `@iteration`
后缀会被当成从未存在（`W-14`），迭代计数也从 plan 重建归零。
"""

from __future__ import annotations

import json
from typing import Any

from packages.application.run_orchestration.back_edges_runtime import (
    AUDIT_NAME,
    REENTRY_CLASSIFICATION,
    BackEdgeState,
    PhaseRejection,
)
from packages.domain.events import EventType
from packages.domain.protocols import BackEdgeWhen


def seed_entries(state: BackEdgeState, events: Any, run_id: str) -> None:
    """从**持久事件**恢复每相进入次数（`phase.started` 的 `iteration` 最大值）。"""
    published = getattr(events, "published", ())
    if callable(published):
        published = published()
    for envelope in published:
        if str(getattr(envelope, "run_id", "") or "") != run_id:
            continue
        if getattr(envelope, "event_type", None) is not EventType.PHASE_STARTED:
            continue
        payload = getattr(envelope, "payload", None) or {}
        phase_id = payload.get("phase_id")
        iteration = payload.get("iteration")
        if isinstance(phase_id, str) and phase_id and isinstance(iteration, int):
            state.entries[phase_id] = max(state.entries.get(phase_id, 0), iteration)


def back_edge_state(plan: Any, *, events: Any = None, run_id: str = "") -> BackEdgeState | None:
    """编译产物 → 回边状态；给了持久事件面就**恢复进入次数**（重启不归零）。"""
    state = BackEdgeState.from_plan(plan)
    if state is not None and events is not None:
        seed_entries(state, events, run_id)
    return state


def reentry_record_id(run_id: str, rejection: PhaseRejection, iteration: int) -> str:
    return f"{run_id}:{REENTRY_CLASSIFICATION}:{rejection.phase_id}:{iteration}"


def write_reentry_record(  # noqa: PLR0913 - 重入事实字段清单（判负/迭代/goto/快照）
    store: Any,
    *,
    run_id: str,
    rejection: PhaseRejection,
    iteration: int,
    goto: str,
    before: dict[str, str],
) -> Any:
    """**跑后缀之前**落重入事实（被拒相 / 迭代号 / verdict_id / goto / 改动前快照）。"""
    from packages.application.run_orchestration.back_edges_runtime import _write_json

    payload: dict[str, Any] = {
        "run_id": run_id,
        "phase_id": rejection.phase_id,
        "trigger": rejection.trigger.value,
        "verdict_id": rejection.verdict_id,
        "verdict_text": rejection.verdict_text,
        "task_id": rejection.task_id,
        "document": rejection.document,
        "iteration": iteration,
        "goto": goto,
        "before": dict(before),
    }
    return _write_json(
        store,
        run_id=run_id,
        artifact_id=reentry_record_id(run_id, rejection, iteration),
        payload=payload,
        source_refs=(f"task:{rejection.task_id}", f"phase:{rejection.phase_id}"),
        classification=REENTRY_CLASSIFICATION,
    )


def pending_reentry(store: Any, run_id: str) -> dict[str, Any] | None:
    """本 run **尚未收口**的重入事实（有记录、无 `iteration_audit`）；缺 ⇒ `None`。"""
    pending: list[dict[str, Any]] = []
    for meta in store.list_refs():
        if str(getattr(meta, "classification", "")) != REENTRY_CLASSIFICATION:
            continue
        if f"run:{run_id}" not in getattr(meta, "source_refs", ()):
            continue
        try:
            payload = json.loads(store.get(meta.id).decode("utf-8"))
        except Exception:  # noqa: BLE001 - 读不出就不当作可续事实（不猜）
            continue
        phase_id = payload.get("phase_id")
        iteration = payload.get("iteration")
        if not isinstance(phase_id, str) or not isinstance(iteration, int):
            continue
        audit_id = f"{run_id}:{AUDIT_NAME}:{phase_id}:{iteration}"
        if store.meta(audit_id) is None:
            pending.append(payload)
    return max(pending, key=lambda item: int(item["iteration"])) if pending else None


def rejection_from_record(record: dict[str, Any]) -> PhaseRejection:
    """重入记录 → `PhaseRejection`（字段同源；trigger 走闭集解析）。"""
    return PhaseRejection(
        phase_id=str(record["phase_id"]),
        trigger=BackEdgeWhen(str(record["trigger"])),
        verdict_id=str(record["verdict_id"]),
        verdict_text=str(record["verdict_text"]),
        task_id=str(record["task_id"]),
        document=None if record.get("document") is None else str(record["document"]),
    )


def finish_pending_reentry(deps: Any, ctx: Any) -> None:
    """续跑收口：把 pending 重入的 `iteration_audit` 写**一次**（已有 ⇒ 不重写）。"""
    record = getattr(deps, "pending_reentry", None)
    if not record:
        return
    from packages.application.run_orchestration.back_edges_runtime import write_iteration_audit

    rejection = rejection_from_record(record)
    audit_id = f"{ctx.run_id}:{AUDIT_NAME}:{rejection.phase_id}:{int(record['iteration'])}"
    if deps.artifacts.meta(audit_id) is not None:
        return
    write_iteration_audit(
        deps.artifacts,
        run_id=ctx.run_id,
        rejection=rejection,
        iteration=int(record["iteration"]),
        goto=str(record["goto"]),
        before=dict(record.get("before") or {}),
        ledger=deps.ledger,
    )


__all__ = [
    "back_edge_state",
    "finish_pending_reentry",
    "pending_reentry",
    "reentry_record_id",
    "rejection_from_record",
    "seed_entries",
    "write_reentry_record",
]
