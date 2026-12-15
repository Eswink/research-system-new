"""GOAL-20261215-126 EC-06：重入后缀**可续**、迭代计数不归零、审计恰一份。

**它补哪一格**：`_reenter` 的 `BackEdgeState` 只在内存，`_remaining_specs` 只按**初始**
幂等键对齐 ⇒ 进程在重入后缀里崩溃后，`resume_rebuilt` 把整个 `@iteration` 后缀当成从未
存在（`W-14`），迭代计数归零（`max_iterations` 可被重启绕过）。

判六件事：

1. 跑后缀**之前**落持久重入事实（被拒相 / 迭代号 / verdict_id / goto / 改动前快照）；
2. 崩溃后 `pending_reentry` 读得到、`iteration_audit` 还没有；
3. `resume_specs` 续回同一 `@iteration` 后缀（同键、同迭代号）；
4. 已完成的后缀任务不重跑、未完成的重跑一次（换 canonical task id）；
5. 续跑收口**恰写一份**审计（重复收口 no-op）；
6. 反证：没有持久事实 ⇒ 剩余工作回到初始键（后缀丢失）；`max_iterations` 计数若
   不重建 ⇒ 下一次重入被错误放行。
"""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from adapters.fakes import FakeArtifactStore
from packages.application.run_orchestration import reentry_resume
from packages.application.run_orchestration.back_edges_runtime import (
    BackEdgeState,
    rejection_for,
)
from packages.application.run_orchestration.phase_failures import PhaseStep
from packages.application.run_orchestration.phase_runner import execute_phases
from packages.application.run_orchestration.reentry_persistence import (
    back_edge_state,
    finish_pending_reentry,
    pending_reentry,
    write_reentry_record,
)
from packages.domain.core import ID
from packages.domain.events import EventType
from packages.domain.protocols import BackEdgeWhen, PhaseBackEdge
from packages.domain.run_state import ResearchRunState
from packages.domain.task_state import ResearchTaskState
from tests.application.run_orchestration.test_back_edge_execution import (
    _RUN_ID,
    _VERDICT,
    _ctx,
    _deps,
    _put_report,
    _spec,
    _state,
)

_AUDIT = f"{_RUN_ID}:iteration_audit:report:2"
_REPORT_KEY = "report:report@2"
_MANUSCRIPT_KEY = "manuscript:manuscript@2"


def _crash_runner(store: FakeArtifactStore, *, crash_on: str) -> Any:
    """`report` 第一次判负；重入后缀里在指定位置抛 `RuntimeError`（模拟进程崩溃）。"""

    def run(deps: Any, tctx: Any) -> Any:
        phase = tctx.spec_context.phase_id
        if phase == "report":
            calls = tctx.task.idempotency_key or ""
            if calls.endswith("@2"):
                if crash_on == "report":
                    raise RuntimeError("crash inside the reentry suffix")
                return PhaseStep(handoff={"summary": "report"}, verdict="PASS")
            _put_report(store, "# Report v1\n")
            rejection = rejection_for(
                deps.back_edges,
                run_id=_RUN_ID,
                phase_id="report",
                task_id=tctx.task.id.value,
                verdict_text=_VERDICT,
                gate_rejected=True,
            )
            return PhaseStep(rejected=rejection, verdict="REJECT")
        if phase == "manuscript" and (tctx.task.idempotency_key or "").endswith("@2"):
            if crash_on == "manuscript":
                raise RuntimeError("crash before the first suffix task finished")
        return PhaseStep(handoff={"summary": phase}, verdict="PASS")

    return run


def _capsize() -> tuple[Any, ...]:
    return (_spec("plan"), _spec("manuscript"), _spec("report"))


def _crash(monkeypatch: Any, store: FakeArtifactStore, *, crash_on: str) -> None:
    from packages.application.run_orchestration import phase_runner as pr

    monkeypatch.setattr(pr, "_execute_one_task", _crash_runner(store, crash_on=crash_on))
    with pytest.raises(RuntimeError, match="crash"):
        execute_phases(_deps([], store, _state(max_iterations=1)), _ctx(_capsize()))


def test_the_reentry_fact_is_persisted_before_the_suffix_runs(
    monkeypatch: Any,
) -> None:
    store = FakeArtifactStore()
    _crash(monkeypatch, store, crash_on="report")
    record = pending_reentry(store, _RUN_ID)
    assert record is not None
    assert record["goto"] == "manuscript", record
    assert record["iteration"] == 2, record
    assert record["trigger"] == BackEdgeWhen.GATE_REJECTED.value
    assert record["verdict_id"].endswith(":report:1"), record
    assert record["before"], "改动前快照必须随记录落盘（审计可重算）"
    assert store.meta(_AUDIT) is None, "后缀没跑完 ⇒ 审计不得提前出现"


def test_a_crash_before_the_first_suffix_task_finishes_is_also_recoverable(
    monkeypatch: Any,
) -> None:
    """卸载点在前（manuscript @2 未完成）⇒ 续回时它也要重跑一次。"""
    store = FakeArtifactStore()
    _crash(monkeypatch, store, crash_on="manuscript")
    resumed = reentry_resume.resume_specs(store, _RUN_ID, _capsize(), {})
    assert resumed is not None
    keys = {task.idempotency_key for task, _contract, _context in resumed}
    assert keys == {_MANUSCRIPT_KEY, _REPORT_KEY}, keys


def test_resume_rebuilds_the_same_iteration_suffix() -> None:
    store = FakeArtifactStore()
    _seed_pending_record(store)
    specs = _capsize()
    resumed = reentry_resume.resume_specs(store, _RUN_ID, specs, {})
    assert resumed is not None
    keys = {task.idempotency_key for task, _contract, _context in resumed}
    assert keys == {_MANUSCRIPT_KEY, _REPORT_KEY}, keys


def _seed_pending_record(store: FakeArtifactStore) -> None:
    """造一份**已崩溃在 report 后缀里**的持久事实（与 `_crash` 同形，不跑执行面）。"""
    rejection = rejection_for(
        _state(max_iterations=1),
        run_id=_RUN_ID,
        phase_id="report",
        task_id=ID.generate().value,
        verdict_text=_VERDICT,
        gate_rejected=True,
    )
    assert rejection is not None
    write_reentry_record(
        store,
        run_id=_RUN_ID,
        rejection=rejection,
        iteration=2,
        goto="manuscript",
        before={},
    )


def test_completed_suffix_tasks_are_not_rerun_and_unfinished_ones_are() -> None:
    store = FakeArtifactStore()
    _seed_pending_record(store)
    specs = reentry_resume.resume_specs(store, _RUN_ID, _capsize(), {})
    assert specs is not None
    canonical = ID.generate().value
    identities = {
        _MANUSCRIPT_KEY: SimpleNamespace(
            status=ResearchTaskState.State.SUCCEEDED, task_id=ID.generate().value
        ),
        _REPORT_KEY: SimpleNamespace(status=ResearchTaskState.State.QUEUED, task_id=canonical),
    }
    aligned = reentry_resume.align_specs(specs, identities)
    keys = {task.idempotency_key for task, _contract, _context in aligned}
    assert keys == {_REPORT_KEY}, keys
    assert aligned[0][0].id.value == canonical, "未完成的任务必须用 canonical task id"


def test_without_the_persisted_fact_the_suffix_is_lost(monkeypatch: Any) -> None:
    """反证：没有重入记录 ⇒ 剩余工作回到**初始**键（`@2` 后缀整段消失）。"""
    store = FakeArtifactStore()
    monkeypatch.setattr(reentry_resume, "pending_reentry", lambda _store, _run: None)
    assert reentry_resume.resume_specs(store, _RUN_ID, _capsize(), {}) is None
    identities = {
        "manuscript:manuscript": SimpleNamespace(
            status=ResearchTaskState.State.SUCCEEDED, task_id=ID.generate().value
        )
    }
    aligned = reentry_resume.align_specs(_capsize(), identities)
    keys = {task.idempotency_key for task, _contract, _context in aligned}
    assert not any(key and key.endswith("@2") for key in keys), keys
    assert keys == {"plan:plan", "report:report"}, keys


def test_the_suffix_finishes_and_writes_exactly_one_audit(monkeypatch: Any) -> None:
    store = FakeArtifactStore()
    _seed_pending_record(store)
    record = pending_reentry(store, _RUN_ID)
    assert record is not None
    from packages.application.run_orchestration import phase_runner as pr

    def passing(_deps: Any, tctx: Any) -> Any:
        return PhaseStep(handoff={"summary": tctx.spec_context.phase_id}, verdict="PASS")

    monkeypatch.setattr(pr, "_execute_one_task", passing)
    pending = reentry_resume.resume_specs(store, _RUN_ID, _capsize(), {})
    assert pending is not None
    deps = replace(
        _deps([], store, _state(max_iterations=1)),
        pending_reentry=record,
    )
    ctx = replace(_ctx(_capsize()), pending=pending)
    outcome = execute_phases(deps, ctx)
    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome
    audit = json.loads(store.get(_AUDIT))
    assert audit["iteration"] == 2, audit
    assert audit["phase_id"] == "report", audit

    writes = store.method_calls("put")
    finish_pending_reentry(deps, ctx)
    assert store.method_calls("put") == writes, "重复收口不得重写审计"
    audits = [
        meta
        for meta in store.list_refs()
        if str(getattr(meta, "classification", "")) == "iteration_audit"
    ]
    assert [meta.id for meta in audits] == [_AUDIT], [meta.id for meta in audits]


def _plan_with_edge() -> Any:
    return SimpleNamespace(
        phases=[
            SimpleNamespace(
                id="report",
                on_result=(
                    PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "manuscript", max_iterations=1),
                ),
            )
        ]
    )


def _events(*pairs: tuple[str, int]) -> Any:
    envelopes = [
        SimpleNamespace(
            run_id=_RUN_ID,
            event_type=EventType.PHASE_STARTED,
            payload={"phase_id": phase_id, "iteration": iteration},
        )
        for phase_id, iteration in pairs
    ]
    return SimpleNamespace(published=tuple(envelopes))


def test_restart_does_not_reset_the_iteration_budget() -> None:
    """重启从持久 `phase.started` 恢复计数；不恢复 ⇒ 第二次重入被错误放行。"""
    events = _events(("report", 1), ("manuscript", 1), ("manuscript", 2), ("report", 2))
    seeded = back_edge_state(_plan_with_edge(), events=events, run_id=_RUN_ID)
    assert seeded is not None
    assert seeded.entries["report"] == 2, seeded.entries
    assert seeded.can_reenter("report", BackEdgeWhen.GATE_REJECTED) is False

    fresh = BackEdgeState.from_plan(_plan_with_edge())
    assert fresh is not None and fresh.entries == {}
    assert fresh.can_reenter("report", BackEdgeWhen.GATE_REJECTED) is True, (
        "反证：不重建计数时 max_iterations 被重启绕过"
    )
