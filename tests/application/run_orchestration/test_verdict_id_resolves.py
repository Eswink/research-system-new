"""GOAL-20261130-119 EC-02：`iteration_audit.verdict_id` 必须**可解析**。

**它补哪一格**：GOAL-118 把判负事实写进审计后，`verdict_id` 只是拼出来的标签
（`<run>:phase_rejection:<phase>:<n>`）—— run 库里**零条记录**在这个键下。字段在场不等于
引用成立：读审计的人拿到 id 却回查不到任何东西。

判什么：

1. 真跑一次回边（`test_back_edge_execution` 的同一 harness），审计的 `verdict_id` 在
   **同一个 canonical store** 里读得到，且 `phase_id` / `verdict_text`（逐字）/ 失败任务
   id 与审计一致；
2. 两次判负 ⇒ 两个 id，各自可解析且内容不同（不互相覆盖）；
3. **反证**：把那条记录 tombstone 掉 ⇒ 同一个 resolver 读不到 —— 判据咬的是「指向」，
   不是「字段在场」。
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from adapters.fakes import FakeArtifactStore
from packages.application.run_orchestration.phase_runner import execute_phases
from packages.domain.enums import ArtifactState
from tests.application.run_orchestration.test_back_edge_execution import (
    _VERDICT,
    _ctx,
    _deps,
    _rejecting_runner,
    _scripted_runner,
    _spec,
    _state,
)


def _execute(
    monkeypatch: Any,
    runner: Any,
    *,
    max_iterations: int,
    texts: list[str],
) -> FakeArtifactStore:
    """按同一 harness 真跑执行面，返回写入了审计的 store。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    monkeypatch.setattr(pr, "_execute_one_task", runner(store, texts))
    execute_phases(
        _deps([], store, _state(max_iterations)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )
    return store


def _audits(store: FakeArtifactStore) -> list[dict[str, Any]]:
    return [
        json.loads(store.get(meta.id))
        for meta in store.list_refs()
        if ":iteration_audit:" in meta.id and not meta.id.endswith(":before")
    ]


def _resolve(store: FakeArtifactStore, verdict_id: str) -> dict[str, Any]:
    """按 id 回查；记录不在（或已 tombstone）⇒ 抛 ⇒ 判据红。"""
    assert store.meta(verdict_id) is not None, f"verdict_id 悬空：{verdict_id}"
    payload: dict[str, Any] = json.loads(store.get(verdict_id))
    return payload


def test_every_audit_verdict_id_resolves_to_its_rejection_record(monkeypatch: Any) -> None:
    store = _execute(
        monkeypatch,
        _scripted_runner,
        max_iterations=1,
        texts=["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."],
    )
    audits = _audits(store)
    assert len(audits) == 1, audits
    audit = audits[0]
    record = _resolve(store, str(audit["verdict_id"]))
    assert record["phase_id"] == audit["phase_id"] == "report"
    assert record["verdict_text"] == audit["verdict_text"] == _VERDICT
    assert record["iteration"] == audit["iteration"] - 1
    assert record["task_id"] and record["trigger"] == "gate_rejected"


def test_two_rejections_get_two_resolvable_ids(monkeypatch: Any) -> None:
    """`max_iterations=2` ⇒ 审计 `report:2` / `report:3`，判负记录 `:1` / `:2` 各自可查。"""
    store = _execute(
        monkeypatch, _rejecting_runner, max_iterations=2, texts=["v1 [1]", "v2 [1]", "v3 [1]"]
    )
    # 嵌套重入：内层审计先落盘 ⇒ 按 iteration 排序后读（顺序不是契约，编号才是）。
    audits = sorted(_audits(store), key=lambda item: int(item["iteration"]))
    assert [item["iteration"] for item in audits] == [2, 3], audits
    ids = [str(item["verdict_id"]) for item in audits]
    assert len(set(ids)) == 2, ids
    assert [item["iteration"] for item in map(lambda i: _resolve(store, i), ids)] == [1, 2]


def test_a_tombstoned_record_no_longer_resolves(monkeypatch: Any) -> None:
    """**反证**：删掉记录 ⇒ 同一个 resolver 读不到；「字段在场」不再算过。"""
    store = _execute(
        monkeypatch,
        _scripted_runner,
        max_iterations=1,
        texts=["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."],
    )
    verdict_id = str(_audits(store)[0]["verdict_id"])
    store.mark(verdict_id, ArtifactState.ACTIVE)
    store.delete(verdict_id)
    assert store.meta(verdict_id) is not None, "tombstone 应保留元数据（删除的是内容）"
    with pytest.raises(Exception, match="deleted|unknown"):
        _resolve(store, verdict_id)
