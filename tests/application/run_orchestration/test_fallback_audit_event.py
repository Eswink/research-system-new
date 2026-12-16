"""GOAL-20261215-127 EC-11：回退审计落 canonical 事件链（`model.resolved`）。

**它补哪一格**：`FallbackAuditRecord` 此前只存在于内存里的 `FallbackPlan`，读面上没有
任何事实。本文件钉三件事：

1. **payload 与 schema 同源**：`audit_payload` 带 `fallback-audit-record` 的全部必需键
   （from_model / to_model / reason / occurred_at）与可选键；
2. **有审计 ⇒ 恰一条 `model.resolved`**（复用既有枚举成员，词表零扩张），带 run/task 关联；
3. **无审计 ⇒ 不发事件**（既有事件链逐字节不变）。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from packages.application.run_orchestration.fallback_audit_events import (
    audit_payload,
    publish_fallback_audits,
)
from packages.domain.events import EventType
from packages.domain.models import FallbackAuditRecord

_ROOT = Path(__file__).resolve().parents[3]
_NOW = datetime(2026, 12, 16, 9, 0, 0, tzinfo=timezone.utc)


def _record(**overrides: Any) -> FallbackAuditRecord:
    values: dict[str, Any] = {
        "from_model": "research_alpha",
        "to_model": "coding_beta",
        "reason": "LLMServiceUnavailableError: upstream exploded",
        "occurred_at": _NOW,
        "task_ref": "research-task:fixture",
        "manifest_policy": "fallback_allowed_when_hard_capabilities_satisfied",
        "session_switched": False,
    }
    values.update(overrides)
    return FallbackAuditRecord(**values)


class _Deps:
    def __init__(self) -> None:
        self.emitted: list[tuple[Any, dict[str, object], str, str, str | None]] = []

    def emit(
        self,
        event_type: Any,
        payload: dict[str, object],
        run_id: str,
        trace_id: str,
        task_id: str | None,
    ) -> None:
        self.emitted.append((event_type, payload, run_id, trace_id, task_id))


def _tctx() -> Any:
    task = SimpleNamespace(id=SimpleNamespace(value="task-1"))
    ctx = SimpleNamespace(run_id="run-1", trace_id="trace-1")
    return SimpleNamespace(task=task, ctx=ctx)


def _execution(*audits: FallbackAuditRecord) -> Any:
    return SimpleNamespace(fallback_audits=audits)


def test_the_payload_carries_the_schema_keys() -> None:
    payload = audit_payload(_record())
    schema = json.loads(
        (_ROOT / "schemas" / "fallback-audit-record.schema.json").read_text(encoding="utf-8")
    )
    required = set(schema["required"])
    assert required <= set(payload), (sorted(required), sorted(payload))
    assert set(payload) <= set(schema["properties"]), "payload 不得有 schema 外的键"
    assert payload["occurred_at"] == _NOW.isoformat()
    assert payload["session_switched"] is False


def test_audits_are_published_as_one_model_resolved_event() -> None:
    deps = _Deps()
    publish_fallback_audits(deps, _tctx(), _execution(_record()))

    assert len(deps.emitted) == 1
    event_type, payload, run_id, trace_id, task_id = deps.emitted[0]
    assert event_type is EventType.MODEL_RESOLVED
    assert run_id == "run-1" and trace_id == "trace-1" and task_id == "task-1"
    audits = payload["fallback_audits"]
    assert isinstance(audits, list) and audits[0]["to_model"] == "coding_beta"


def test_no_audits_means_no_event() -> None:
    deps = _Deps()
    publish_fallback_audits(deps, _tctx(), _execution())
    assert deps.emitted == []
