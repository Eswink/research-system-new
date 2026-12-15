"""GOAL-20261215-126 EC-06（`W-15`）：重入后缀失败归到**被判负那一相**，不是下游 report。

`phase_verdict` 只看每个相读面状态里的 FAILED/CANCELLED，取协议顺序第一个。旧读面按
事件到达顺序覆盖同相记录：`manuscript` 第一次的 `phase.completed` 掩盖了第二次（重入）
的 `phase.started`，终态判负时没有相读成 FAILED ⇒ `failed_phase` 落到 `report`。
修法两处（同一判据覆盖）：读面按 `iteration` 取最新一次进入；终态失败的 run 里
「已开始但从未完成」的相读成 FAILED。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from packages.domain.core import ID, Digest
from packages.domain.events import EventType
from packages.domain.protocol_source import ProtocolBody
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState
from services.api.run_phase_view import run_phases_dto

_PROTOCOL = "examples/protocols/direction_to_manuscript_v1.yaml"
_RUN_ID = "0f0e0d0c-0b0a-4c3b-8a79-665544332211"


def _body() -> ProtocolBody:
    text = Path(_PROTOCOL).read_text(encoding="utf-8")
    return ProtocolBody(text=text, digest=Digest.of_bytes(text.encode("utf-8")))


def _run(state: str) -> ResearchRun:
    return ResearchRun(
        id=ID(_RUN_ID),
        project_id="example-project",
        protocol_id="direction_to_manuscript_v1",
        protocol_body=_body(),
        state=state,
    )


def _event(event_type: EventType, payload: dict[str, Any], minute: int) -> Any:
    stamp = datetime(2026, 12, 15, 12, minute, tzinfo=timezone.utc)
    return SimpleNamespace(
        event_type=event_type,
        payload=payload,
        occurred_at=SimpleNamespace(value=stamp),
    )


class _Projection:
    def __init__(self, events: list[Any]) -> None:
        self._events = events

    def list_tasks(self, run_id: str) -> tuple[Any, ...]:
        assert run_id == _RUN_ID
        return ()

    def events(self, run_id: str) -> tuple[Any, ...]:
        assert run_id == _RUN_ID
        return tuple(self._events)


def _reentry_events() -> list[Any]:
    started = EventType.PHASE_STARTED
    completed = EventType.PHASE_COMPLETED
    return [
        _event(started, {"phase_id": "manuscript", "iteration": 1}, 0),
        _event(completed, {"phase_id": "manuscript", "iteration": 1, "outcome": "SUCCEEDED"}, 1),
        _event(completed, {"phase_id": "editorial", "iteration": 1, "outcome": "SUCCEEDED"}, 2),
        _event(started, {"phase_id": "report", "iteration": 1}, 3),
        _event(started, {"phase_id": "manuscript", "iteration": 2}, 4),
    ]


def test_the_manuscript_reentry_failure_is_not_read_as_report() -> None:
    phases = run_phases_dto(_run(ResearchRunState.State.FAILED), _Projection(_reentry_events()))
    assert phases is not None
    states = {phase.phase_id: phase.state for phase in phases}
    assert states["manuscript"] == "FAILED", states
    failed = [phase.phase_id for phase in phases if phase.state in {"FAILED", "CANCELLED"}]
    assert failed[0] == "manuscript", failed


def test_a_completed_manuscript_without_a_later_entry_stays_succeeded() -> None:
    events = [
        _event(EventType.PHASE_STARTED, {"phase_id": "manuscript", "iteration": 1}, 0),
        _event(
            EventType.PHASE_COMPLETED,
            {"phase_id": "manuscript", "iteration": 1, "outcome": "SUCCEEDED"},
            1,
        ),
    ]
    phases = run_phases_dto(_run(ResearchRunState.State.SUCCEEDED), _Projection(events))
    assert phases is not None
    manuscript = next(phase for phase in phases if phase.phase_id == "manuscript")
    assert manuscript.state == "SUCCEEDED"
