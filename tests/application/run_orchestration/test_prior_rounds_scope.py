"""GOAL-20261220-131 EC-02：W-14 口径扩大 —— 同 program **全部更早轮次** 可见。

**它补哪一格**：两项读取器（`prior_retrieval` / `review_outcome`）此前只取同 program 的
**上一轮**（`prior[-1]`）；更早轮次的检索材料 / 判词读不到。本文件对拍新口径：

1. **更早（非最近）轮次可见**：round 1 的材料在 round 3 的提示词里可见（不只是 round 2）；
2. **两向按压**：改 round 1（相当于「更早」）的报告 ⇒ 提示词变；改 round 1 判词 ⇒ 锚点变；
3. **去重 + 有界**：同一标识符跨轮次只保留一条，条数不超过 `max_items`；
4. **跨 program 仍读不到**：别的 program 的材料 / 判词不进本 program 视图；
5. **无更早轮次 ⇒ 不适用带理由**（`no earlier run`），不是空真。
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from adapters.fakes.artifact_store import FakeArtifactStore
from packages.application.run_orchestration.prior_retrieval import build_prior_retrieval
from packages.application.run_orchestration.prior_rounds import (
    NO_EARLIER,
    NO_PROGRAM,
    OK,
    resolve_earlier_runs,
)
from packages.application.run_orchestration.review_outcome import build_review_outcome
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.run import ResearchRun

_CURRENT = "11111111-1111-4111-8111-111111111111"
_ROUND_1 = "22222222-2222-4222-8222-222222222222"
_ROUND_2 = "33333333-3333-4333-8333-333333333333"
_OTHER = "44444444-4444-4444-8444-444444444444"

_REPORT_1 = """Round one read record 39284801.
```json
{"retrieval_report": {"decision": "round one decision", "cited_ids": ["39284801"]}}
```
"""

_REPORT_2 = """Round two read record 40000002.
```json
{"retrieval_report": {"decision": "round two decision", "cited_ids": ["40000002"]}}
```
"""


class _Runs:
    """最小 RunStore 读面（`get_run` / `for_program`；后者按 `program_index` 升序）。"""

    def __init__(self, runs: tuple[ResearchRun, ...]) -> None:
        self._runs = {run.id.value: run for run in runs}

    def get_run(self, run_id: str) -> ResearchRun:
        if run_id not in self._runs:
            raise KeyError(f"run not found: {run_id!r}")
        return self._runs[run_id]

    def for_program(self, program_id: str) -> tuple[ResearchRun, ...]:
        return tuple(
            sorted(
                (run for run in self._runs.values() if run.program_id == program_id),
                key=lambda run: run.program_index or 0,
            )
        )


class _Findings:
    """最小 ReviewFindingStore 读面（`for_run(run_id)`）。"""

    def __init__(self, by_run: dict[str, tuple[_Scoped, ...]]) -> None:
        self._by_run = by_run

    def for_run(self, run_id: str) -> tuple[_Scoped, ...]:
        return self._by_run.get(run_id, ())


@dataclass(frozen=True)
class _Finding:
    id: str
    verdict: str
    findings: tuple[str, ...]
    reviewed_by: str
    reviewer_model: str | None


@dataclass(frozen=True)
class _Scoped:
    finding: _Finding
    run_id: str
    task_id: str = "task-1"
    contract_id: str = "contract-1"
    phase_id: str | None = "review"


def _run(run_id: str, *, program_id: str | None, index: int | None = None) -> ResearchRun:
    return ResearchRun(
        id=ID(run_id),
        project_id="project",
        protocol_id="direction_to_question_v1",
        program_id=program_id,
        program_index=index,
    )


def _put_report(artifacts: FakeArtifactStore, run_id: str, text: str) -> None:
    content = text.encode("utf-8")
    artifacts.put(
        Artifact(
            id=f"task:{run_id}:retrieval_report",
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            source_refs=["task:producer", f"run:{run_id}"],
        ),
        content,
    )


def _finding(finding_id: str, *, verdict: str, findings: tuple[str, ...]) -> _Scoped:
    return _Scoped(
        finding=_Finding(
            id=finding_id,
            verdict=verdict,
            findings=findings,
            reviewed_by="gate:reviewer_a",
            reviewer_model="main/glm-5.3",
        ),
        run_id="unused",
    )


def _scoped_for(run_id: str, records: tuple[_Scoped, ...]) -> list[_Scoped]:
    return [replace(record, run_id=run_id) for record in records]


def test_resolve_earlier_runs_returns_every_earlier_round_ascending() -> None:
    runs = _Runs((
        _run(_ROUND_1, program_id="program", index=1),
        _run(_ROUND_2, program_id="program", index=2),
        _run(_CURRENT, program_id="program", index=3),
    ))
    status, earlier = resolve_earlier_runs(runs, _CURRENT)
    assert status == OK
    assert [run.id.value for run in earlier] == [_ROUND_1, _ROUND_2]


def test_resolve_earlier_runs_never_reads_a_later_or_other_program_run() -> None:
    runs = _Runs((
        _run(_ROUND_1, program_id="program", index=1),
        _run(_CURRENT, program_id="program", index=2),
        _run(_OTHER, program_id="other-program", index=1),
    ))
    status, earlier = resolve_earlier_runs(runs, _CURRENT)
    assert status == OK
    assert [run.id.value for run in earlier] == [_ROUND_1]
    assert resolve_earlier_runs(runs, _ROUND_1)[0] == NO_EARLIER
    bare = _Runs((_run(_CURRENT, program_id=None),))
    assert resolve_earlier_runs(bare, _CURRENT)[0] == NO_PROGRAM


def test_a_round_before_the_immediately_previous_one_is_visible() -> None:
    """更早（非最近）轮次：round 1 的材料在 round 3 的提示词里可见。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _ROUND_1, _REPORT_1)
    _put_report(artifacts, _ROUND_2, _REPORT_2)
    runs = _Runs((
        _run(_ROUND_1, program_id="program", index=1),
        _run(_ROUND_2, program_id="program", index=2),
        _run(_CURRENT, program_id="program", index=3),
    ))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    identifiers = [entry.identifier for entry in view.entries]
    assert "39284801" in identifiers, f"round 1 的标识符必须可见：{identifiers}"
    assert "40000002" in identifiers, f"round 2 的标识符必须可见：{identifiers}"
    assert view.prior_run_ids == (_ROUND_1, _ROUND_2), view.prior_run_ids


def test_changing_an_earlier_rounds_report_changes_the_view() -> None:
    """两向按压：改「更早」那一轮的报告 ⇒ 读取结果变（不是只看最近一轮）。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _ROUND_1, _REPORT_1)
    _put_report(artifacts, _ROUND_2, _REPORT_2)
    runs = _Runs((
        _run(_ROUND_1, program_id="program", index=1),
        _run(_ROUND_2, program_id="program", index=2),
        _run(_CURRENT, program_id="program", index=3),
    ))
    before = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    _put_report(artifacts, _ROUND_1, _REPORT_1.replace("39284801", "99999999"))
    after = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    assert before != after
    assert "99999999" in [entry.identifier for entry in after.entries]
    assert "39284801" not in [entry.identifier for entry in after.entries]


def test_duplicate_identifiers_across_rounds_are_deduplicated_and_bounded() -> None:
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _ROUND_1, _REPORT_1)
    _put_report(artifacts, _ROUND_2, _REPORT_1)
    runs = _Runs((
        _run(_ROUND_1, program_id="program", index=1),
        _run(_ROUND_2, program_id="program", index=2),
        _run(_CURRENT, program_id="program", index=3),
    ))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    identifiers = [entry.identifier for entry in view.entries]
    assert identifiers.count("39284801") == 1, identifiers
    tight = build_prior_retrieval(runs, artifacts, run_id=_CURRENT, max_items=1)
    assert len(tight.entries) == 1


def test_another_programs_earlier_material_stays_unreadable() -> None:
    """跨 program：别的 program 的报告（即使有更早轮次）读不到。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _OTHER, _REPORT_1)
    runs = _Runs((
        _run(_OTHER, program_id="other-program", index=1),
        _run(_CURRENT, program_id="program", index=1),
    ))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    assert view.entries == ()
    assert view.reason is not None and "no earlier run" in view.reason


def test_earlier_rounds_review_findings_aggregate_and_change_anchors() -> None:
    """review_outcome：更早轮次的判词也进聚合；改更早判词 ⇒ 锚点变。"""
    first = _scoped_for(
        _ROUND_1,
        (_finding("f-1", verdict="REJECT", findings=("shallow baseline",)),),
    )
    second = _scoped_for(
        _ROUND_2,
        (_finding("f-2", verdict="PASS", findings=("adequate baseline",)),),
    )
    runs = _Runs((
        _run(_ROUND_1, program_id="program", index=1),
        _run(_ROUND_2, program_id="program", index=2),
        _run(_CURRENT, program_id="program", index=3),
    ))
    findings = _Findings({_ROUND_1: tuple(first), _ROUND_2: tuple(second)})
    view = build_review_outcome(runs, findings, run_id=_CURRENT)
    assert view.prior_run_ids == (_ROUND_1, _ROUND_2), view.prior_run_ids
    assert view.voters == 2, view.votes
    details = " ".join(entry.detail for entry in view.dissent)
    assert "shallow baseline" in details, details
    assert "adequate baseline" in details, details
    # 改更早轮次的判词 ⇒ 视图变化（锚点随判词变）。
    changed_first = _scoped_for(
        _ROUND_1,
        (_finding("f-1", verdict="REJECT", findings=("totally different wording",)),),
    )
    changed = build_review_outcome(
        runs,
        _Findings({_ROUND_1: tuple(changed_first), _ROUND_2: tuple(second)}),
        run_id=_CURRENT,
    )
    assert changed != view
    assert "totally different wording" in " ".join(e.detail for e in changed.dissent)


def test_no_earlier_round_still_reports_not_applicable_with_a_reason() -> None:
    artifacts = FakeArtifactStore()
    runs = _Runs((_run(_CURRENT, program_id="program", index=1),))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    assert view.entries == ()
    assert view.reason is not None and "no earlier run" in view.reason
    outcome = build_review_outcome(runs, _Findings({}), run_id=_CURRENT)
    assert outcome.empty is True
    assert "no prior run" in outcome.reason
