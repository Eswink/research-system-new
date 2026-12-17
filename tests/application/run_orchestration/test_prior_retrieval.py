"""GOAL-20261217-129 EC-03：检索 → 下一轮问题。

判什么（缺一即红）：

1. **读取器**：同一 program 上一轮 run 的 `retrieval_report` → 有界摘录，可引用标识符在前；
2. **两向按压**：改上一轮制品 ⇒ 下一轮提示词变；摘掉制品 / 读取器 ⇒ 槽位缺席且理由点名；
3. **run 作用域**：别的 program 的检索材料读不到（不是「碰巧没有」）；
4. **无上一轮** ⇒ 空集合带理由，不报错；**截断可见**（`[truncated]`）。
5. **合约**：`research_question_proposal` 的 purpose 要求引用上一轮检索标识符。
"""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from adapters.fakes.artifact_store import FakeArtifactStore
from packages.application.run_orchestration.prior_retrieval import (
    build_prior_retrieval,
    with_prior_retrieval,
)
from packages.application.run_orchestration.retrieval_prompt import (
    PRIOR_RETRIEVAL_SECTION_TITLE,
    compose_prompt,
)
from packages.application.run_orchestration.session_prompts import prior_retrieval_prompt
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.enums import ArtifactState
from packages.domain.run import ResearchRun
from services.api.catalog import load_catalog_snapshot
from tests.contracts.fixtures import agent_spec, research_task, role_definition

_CURRENT = "11111111-1111-4111-8111-111111111111"
_PRIOR = "22222222-2222-4222-8222-222222222222"
_OTHER = "33333333-3333-4333-8333-333333333333"

_REPORT = """The search returned three records. [39284801] bears on the question directly.
```json
{"retrieval_report": {"decision": "one record bears on the question",
                      "rationale": "the others are off-topic",
                      "cited_ids": ["39284801"]}}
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


def _run(run_id: str, *, program_id: str | None, index: int | None = None) -> ResearchRun:
    return ResearchRun(
        id=ID(run_id),
        project_id="project",
        protocol_id="direction_to_question_v1",
        program_id=program_id,
        program_index=index,
    )


def _put_report(
    store: FakeArtifactStore, run_id: str, text: str, *, name: str = "retrieval_report"
) -> str:
    content = text.encode("utf-8")
    artifact_id = f"task:{run_id}:{name}"
    store.put(
        Artifact(
            id=artifact_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            source_refs=["task:producer", f"run:{run_id}"],
        ),
        content,
    )
    return artifact_id


def _context() -> SessionSpecContext:
    return SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id="question",
    )


def _question_task() -> object:
    return replace(research_task(), run_id=ID(_CURRENT), contract_id="research_question_proposal")


def test_the_previous_rounds_report_reaches_the_next_prompt() -> None:
    """读取器 → 提示词：标识符逐字在场，且段落只出现一次。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _PRIOR, _REPORT)
    runs = _Runs((
        _run(_PRIOR, program_id="program", index=1),
        _run(_CURRENT, program_id="program", index=2),
    ))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    assert view.prior_run_id == _PRIOR
    assert view.reason is None
    text = compose_prompt("TASK", prior_retrieval=view)
    assert PRIOR_RETRIEVAL_SECTION_TITLE in text
    assert text.count(PRIOR_RETRIEVAL_SECTION_TITLE) == 1
    assert "39284801" in text
    assert "retrieval_report.decision" in text


def test_changing_the_upstream_report_changes_the_next_prompt() -> None:
    """两向按压之一：改上一轮检索制品 ⇒ 下一轮提示词变。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _PRIOR, _REPORT)
    runs = _Runs((
        _run(_PRIOR, program_id="program", index=1),
        _run(_CURRENT, program_id="program", index=2),
    ))
    before = compose_prompt(
        "TASK", prior_retrieval=build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    )
    _put_report(artifacts, _PRIOR, _REPORT.replace("39284801", "40000002"))
    after = compose_prompt(
        "TASK", prior_retrieval=build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    )
    assert before != after
    assert "40000002" in after and "39284801" not in after


def test_removing_the_report_or_the_reader_leaves_a_named_absence() -> None:
    """两向按压之二：摘掉制品 ⇒ 理由点名；摘掉读取器 ⇒ 槽位缺席（既有语义）。"""
    empty = FakeArtifactStore()
    runs = _Runs((
        _run(_PRIOR, program_id="program", index=1),
        _run(_CURRENT, program_id="program", index=2),
    ))
    view = build_prior_retrieval(runs, empty, run_id=_CURRENT)
    assert view.entries == ()
    assert view.reason is not None and "retrieval_report" in view.reason
    assert prior_retrieval_prompt(replace(_context(), prior_retrieval=view)) is None
    # 制品在场但内容被删除（tombstone）：理由必须是「读不到」，不是「没有」。
    artifacts = FakeArtifactStore()
    artifact_id = _put_report(artifacts, _PRIOR, _REPORT)
    artifacts.mark(artifact_id, ArtifactState.VERIFIED)
    artifacts.mark(artifact_id, ArtifactState.ACTIVE)
    artifacts.delete(artifact_id)
    deleted = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    assert deleted.entries == ()
    assert deleted.reason is not None and "unreadable" in deleted.reason
    # 摘掉读取器：spec 不被改动，提示词槽位缺席。
    untouched = _context()
    without = with_prior_retrieval(
        SimpleNamespace(prior_retrieval=None), _question_task(), untouched
    )
    assert without is untouched
    assert prior_retrieval_prompt(without) is None


def test_another_programs_retrieval_material_is_unreadable() -> None:
    """run 作用域：别的 program 的报告读不到（理由是「没有上一轮」）。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _OTHER, _REPORT)
    runs = _Runs((
        _run(_OTHER, program_id="other-program", index=1),
        _run(_CURRENT, program_id="program", index=1),
    ))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT)
    assert view.entries == ()
    assert view.reason is not None and "no earlier run" in view.reason


def test_no_program_and_no_previous_run_are_reported_not_raised() -> None:
    """无 program / 无上一轮 ⇒ 空集合带理由（不是异常）。"""
    artifacts = FakeArtifactStore()
    no_program = build_prior_retrieval(
        _Runs((_run(_CURRENT, program_id=None),)), artifacts, run_id=_CURRENT
    )
    assert no_program.entries == () and no_program.reason and "no program" in no_program.reason
    first_round = build_prior_retrieval(
        _Runs((_run(_CURRENT, program_id="program", index=1),)), artifacts, run_id=_CURRENT
    )
    assert first_round.entries == ()
    assert first_round.reason is not None and "no earlier run" in first_round.reason


def test_long_material_is_truncated_and_marked() -> None:
    """有界：超字符上限 ⇒ 截断标注可见，条数按上限。"""
    artifacts = FakeArtifactStore()
    _put_report(artifacts, _PRIOR, _REPORT)
    runs = _Runs((
        _run(_PRIOR, program_id="program", index=1),
        _run(_CURRENT, program_id="program", index=2),
    ))
    view = build_prior_retrieval(runs, artifacts, run_id=_CURRENT, max_items=1, max_chars=5)
    assert len(view.entries) == 1
    assert view.entries[0].truncated is True
    assert "[truncated]" in compose_prompt("TASK", prior_retrieval=view)


def test_the_question_contract_requires_citing_prior_retrieval() -> None:
    """合约面：立题合约的 purpose 写明「若给了上一轮检索材料，至少引用一条标识符」。"""
    purpose = load_catalog_snapshot().task_contracts["research_question_proposal"].purpose
    assert "PRIOR" in purpose
    assert "cite at least one of its identifiers" in purpose
