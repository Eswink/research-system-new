"""回退审计的 canonical 事实（GOAL-20261215-127 EC-11）。

会话终态带回的 `FallbackAuditRecord` 在任务执行后落成**既有** `model.resolved` 事件
（词表零扩张；此前该枚举成员已声明但无人发出）。**没有审计 ⇒ 不发事件**（既有事件链
逐字节不变）。

payload 只含审计事实（模型 id / 原因 / 时间 / 任务引用 / 策略标签 / `session_switched`），
不含 Prompt、模型输入输出或凭据（AGENTS.md §10）。
"""

from __future__ import annotations

from packages.domain.events import EventType
from packages.domain.models import FallbackAuditRecord


def audit_payload(record: FallbackAuditRecord) -> dict[str, object]:
    """`FallbackAuditRecord` → 可序列化 payload（键与 fallback-audit-record schema 同源）。"""
    return {
        "from_model": record.from_model,
        "to_model": record.to_model,
        "reason": record.reason,
        "occurred_at": record.occurred_at.isoformat(),
        "task_ref": record.task_ref,
        "manifest_policy": record.manifest_policy,
        "session_switched": record.session_switched,
    }


def publish_fallback_audits(deps: object, tctx: object, execution: object) -> None:
    """把本次任务的回退审计落成 `model.resolved`；**没有审计 ⇒ 什么都没发**。"""
    audits = tuple(getattr(execution, "fallback_audits", ()) or ())
    if not audits:
        return
    ctx = getattr(tctx, "ctx")
    task = getattr(tctx, "task")
    payload: dict[str, object] = {"fallback_audits": [audit_payload(item) for item in audits]}
    getattr(deps, "emit")(
        EventType.MODEL_RESOLVED,
        payload,
        ctx.run_id,
        ctx.trace_id,
        task.id.value,
    )


__all__ = ["audit_payload", "publish_fallback_audits"]
