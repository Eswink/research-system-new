"""GOAL-20261130-119 EC-05：`iteration_audit` 必须经 **ledger** 登记，读面才看得见它。

**它补哪一格**：`write_iteration_audit` 原先只 `store.put`/`mark` ⇒ 制品在 store 里，
但 `GET /runs/{id}/artifacts` 是按 **evidence 投影**（claim→relation）拼的 ⇒ 审计不在
读面上，采集器的 `iteration_audit_ids` 永远为空。GOAL-118 的审计就是这样「写了但读不到」。

判什么：

1. 真跑一次回边 ⇒ `_run_artifact_ids` 含 `{run}:iteration_audit:{phase}:{n}`；
2. **反证**：同一 run 不接 ledger ⇒ 审计不在读面上（证明可见性来自登记，不是来自
   制品上的 `run:` ref 或 id 前缀）；
3. 审计的登记是 **GENERATED**（不冒充检索来源，覆盖率计数不因它变大）。

**射程边界**：本判据用 `_run_artifact_ids`（读面的**实际**实现）而不是另写一份「哪些
制品算 run 的」的规则 —— 两处各写一遍会让「读面看不见」在判据里假绿。
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger
from packages.application.run_orchestration.phase_runner import execute_phases
from services.api.routers.artifacts import _run_artifact_ids
from tests.application.run_orchestration.test_back_edge_execution import (
    _RUN_ID,
    _ctx,
    _deps,
    _scripted_runner,
    _spec,
    _state,
)

_AUDIT_ID = f"{_RUN_ID}:iteration_audit:report:2"


def _run_reentry(monkeypatch: Any, *, with_ledger: bool) -> tuple[FakeArtifactStore, Any]:
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger() if with_ledger else None
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    execute_phases(
        _deps([], store, _state(1), ledger),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )
    return store, ledger


def test_the_audit_reaches_the_read_face_through_the_ledger(monkeypatch: Any) -> None:
    store, ledger = _run_reentry(monkeypatch, with_ledger=True)
    assert store.meta(_AUDIT_ID) is not None, "前提：审计制品确实落在 store 里"
    deps: Any = SimpleNamespace(ledger=ledger, projection=None)
    assert _AUDIT_ID in _run_artifact_ids(deps, store, _RUN_ID)


def test_without_the_ledger_registration_the_audit_stays_invisible(monkeypatch: Any) -> None:
    """**反证**：不接 ledger ⇒ 读面看不见（可见性来自登记，不是 `run:` ref）。"""
    store, _ledger = _run_reentry(monkeypatch, with_ledger=False)
    assert store.meta(_AUDIT_ID) is not None, "前提：制品仍在 store 里"
    deps: Any = SimpleNamespace(ledger=None, projection=None)
    assert _AUDIT_ID not in _run_artifact_ids(deps, store, _RUN_ID)


def test_the_registered_evidence_is_generated_not_retrieved(monkeypatch: Any) -> None:
    """登记为 GENERATED：它不进检索集合，也不把覆盖率算大。"""
    from packages.domain.enums import TrustLabel

    _store, ledger = _run_reentry(monkeypatch, with_ledger=True)
    assert ledger is not None
    found = [
        ledger.get_evidence(relation.evidence_id)
        for claim in ledger.claims()
        for relation in ledger.relations_for_claim(claim.id)
        if ledger.get_evidence(relation.evidence_id).artifact_id == _AUDIT_ID
    ]
    assert len(found) == 1, found
    assert ledger.get_source(found[0].source_ref).trust_label is TrustLabel.GENERATED
