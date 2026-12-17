"""GOAL-121 EC-05：实验相重入后的审计读数（脚本前后 digest/行数 + `document`）。

与 `test_back_edge_execution.py` 分开的原因：那份文件贴着 450 行硬上限，而这两条判据
需要「真计划制品 + 会失败的 experiment 相」的夹具（见 `audit_flow_support.py`）。

判什么：

- 真重入的 `changes` 非空；`script_change` 的前后 digest/行数与**写进计划的正文**一致，
  且 `plan_before != plan_after`（重入写的是新任务的新制品）；
- `document=experiment`（判负文档归属进审计）；
- 反证：计划制品只带 `task:` 来源（补 `run:` 之前）⇒ `changes` 为空、脚本读数亦空。
"""

from __future__ import annotations

import json
from typing import Any

from adapters.fakes import FakeArtifactStore
from packages.application.run_orchestration import phase_runner as pr
from packages.application.run_orchestration.phase_runner import execute_phases
from packages.domain.core import Digest
from tests.application.run_orchestration.audit_flow_support import (
    experiment_runner,
    experiment_state,
)
from tests.application.run_orchestration.test_back_edge_execution import _ctx, _deps, _spec

AUDIT = "5b6c7d8e-9f0a-4b1c-8d2e-3f4a5b6c7d8e:iteration_audit:experiment:2"


def _reentry_wrote_a_new_plan(store: FakeArtifactStore, audit: dict[str, Any]) -> bool:
    """重入是否真的换了一版（GOAL-129 EC-04）：脚本变了，或配对的两份计划内容不同。

    **不按制品 id 判**：重入总是写新任务的新制品 id，即便正文一字未改。
    """
    script = audit["script_change"]
    if script["changed"]:
        return True
    before, after = script["plan_before"], script["plan_after"]
    if before is None or after is None:
        return False
    return store.get(before) != store.get(after)


def test_the_audit_carries_the_script_change_and_the_experiment_document(
    monkeypatch: Any,
) -> None:
    """真 run 的读数：脚本前后 digest/行数与写进计划的正文一致；`document` 在场。"""
    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    scripts = ["print('v1')", "print('v2')\nprint('more')"]
    monkeypatch.setattr(
        pr, "_execute_one_task", experiment_runner(store, scripts, with_run_ref=True)
    )
    execute_phases(
        _deps(published, store, experiment_state()),
        _ctx((_spec("plan"), _spec("experiment"))),
    )
    audit = json.loads(store.get(AUDIT))
    assert audit["document"] == "experiment"
    assert audit["trigger"] == "experiment_failed"
    # 逐制品 changes：重入写的是**新**计划制品 ⇒ 一条「新增」条目。
    entries = [item for item in audit["changes"] if item["artifact_id"].endswith(":research_plan")]
    assert len(entries) == 1, audit["changes"]
    assert entries[0]["script_digest_after"] == str(Digest.of_bytes(scripts[1].encode("utf-8")))
    assert entries[0]["script_lines_after"] == 2
    # 脚本级配对读数（重入写的是新制品 ⇒ 前/后不在同一条里）。
    script = audit["script_change"]
    assert script["digest_before"] == str(Digest.of_bytes(scripts[0].encode("utf-8")))
    assert script["digest_after"] == str(Digest.of_bytes(scripts[1].encode("utf-8")))
    assert script["lines_before"] == 1
    assert script["lines_after"] == 2
    assert script["changed"] is True
    assert script["plan_before"] != script["plan_after"]
    # GOAL-129 EC-04：重入必须真的换一版（本臂是正控制）。
    assert _reentry_wrote_a_new_plan(store, audit) is True


def test_a_reentry_that_writes_the_same_plan_is_not_a_new_version(monkeypatch: Any) -> None:
    """反证臂（GOAL-129 EC-04）：同一版脚本再写一遍 ⇒ 判据必须是「没换一版」。

    重入仍会发生（审计在场、id 是新的），但内容逐字节相同 ⇒
    `script_change.changed` 为 False 且两份计划正文相等。
    """
    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    monkeypatch.setattr(
        pr,
        "_execute_one_task",
        experiment_runner(store, ["print('v1')", "print('v1')"], with_run_ref=True),
    )
    execute_phases(
        _deps(published, store, experiment_state()),
        _ctx((_spec("plan"), _spec("experiment"))),
    )
    audit = json.loads(store.get(AUDIT))
    assert audit["script_change"]["changed"] is False
    assert _reentry_wrote_a_new_plan(store, audit) is False


def test_without_the_run_source_the_audit_has_no_changes(monkeypatch: Any) -> None:
    """反证臂：计划制品只带 `task:` ⇒ `changes` 为空、脚本读数亦空（不猜旧快照）。"""
    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    monkeypatch.setattr(
        pr,
        "_execute_one_task",
        experiment_runner(store, ["print('v1')", "print('v2')"], with_run_ref=False),
    )
    execute_phases(
        _deps(published, store, experiment_state()),
        _ctx((_spec("plan"), _spec("experiment"))),
    )
    audit = json.loads(store.get(AUDIT))
    assert audit["changes"] == []
    assert audit["script_change"]["digest_before"] is None
    assert audit["script_change"]["digest_after"] is None
