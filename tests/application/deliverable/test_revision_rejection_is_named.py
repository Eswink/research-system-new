"""GOAL-20261130-119 EC-04：判词归因（被拒的是**修订稿**）且可由落盘制品重算。

**它补哪一格**：GOAL-118 的 run-05 里，修订稿漏引 `[2, 13, 19]`，`revision_assembly`
正确拒绝，但报告任务把它写成 `narrative ... is unusable` —— 「判的是哪一份」与
「说的是哪一份」不是同一件东西。`iteration_audit` 也没有 `document` 字段，读审计的人
分不出拒的是 v1 手稿还是修订稿。

判什么：

1. 修订稿违反引用闭合 ⇒ 判词点名 `revised manuscript`、**不含** `narrative`；
   `TaskExecutionResult.document == "revision"`；
2. 判词里的孤儿编号集合 == 由**落盘** `author_responses` 的改稿正文 + 参考表重算的
   集合（逐字相等）；
3. **反证**：同一份落盘正文改成引全 ⇒ 拒绝消失（判词跟着制品走，不是常量）；
4. 回边审计：`document` 随 `TaskExecutionResult` 进入 `iteration_audit`。
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger
from packages.application.deliverable.manuscript import CITATION_PATTERN
from packages.application.deliverable.references import reference_table
from packages.application.run_orchestration.manuscript_assembly import response_artifact_content
from packages.application.run_orchestration.phase_failures import PhaseStep, failure_or_deferred
from packages.application.run_orchestration.phase_runner import execute_phases
from packages.application.run_orchestration.report_facts import evidence_of_run, tool_evidence
from packages.application.run_orchestration.report_task import ReportTaskDeps, execute_report_task
from packages.application.run_orchestration.revision_assembly import parse_revised_manuscript
from packages.domain.core import ID
from packages.domain.enums import FailureCategory
from packages.domain.tasks import ResearchTask
from tests.application.run_orchestration.test_back_edge_execution import (
    _RUN_ID,
    _ctx,
    _deps,
    _spec,
    _state,
)
from tests.application.test_manuscript_assembly import _context, _report_contract, _Reviews
from tests.application.test_revision_closure import _reply, _revised_sections
from tests.application.test_revision_closure import _state as _revision_state


def _uncited_reply() -> str:
    """同一封应答，但改稿正文把 `[1]` 全部去掉（质量判据会判 Results 无引用）。"""
    revised = {key: value.replace(" [1]", "") for key, value in _revised_sections().items()}
    good = json.dumps({"revised_manuscript": _revised_sections()}, ensure_ascii=False)
    bad = json.dumps({"revised_manuscript": revised}, ensure_ascii=False)
    reply = _reply()
    assert good in reply, "反证的前提：夹具的改稿块逐字在场"
    return reply.replace(good, bad)


def _run(reply: str) -> tuple[Any, FakeArtifactStore, FakeEvidenceLedger, str]:
    run_id = ID.generate()
    store, ledger = _revision_state(run_id.value, reply=reply)
    deps = ReportTaskDeps(artifacts=store, ledger=ledger, reviews=_Reviews(), manuscript=True)
    result = execute_report_task(
        deps,
        ResearchTask(id=ID.generate(), run_id=run_id),
        _report_contract(),
        _context(run_id),
        "trace-1",
    )
    return result, store, ledger, run_id.value


def _orphan_or_missing_mark(
    store: FakeArtifactStore, ledger: FakeEvidenceLedger, run_id: str
) -> list[int]:
    """落盘改稿正文 + 参考表 → 破坏引用闭合的编号（判据自己的重算，不读判词）。"""
    evidence = evidence_of_run(ledger, run_id)
    content = response_artifact_content(store, evidence)
    assert content is not None, "夹具里必须有 author_responses 制品"
    revised = parse_revised_manuscript(content)
    assert revised is not None, "夹具里必须有 revised_manuscript 块"
    cited = {
        int(mark) for value in revised.values() for mark in CITATION_PATTERN.findall(str(value))
    }
    table = reference_table(store, tool_evidence(evidence))
    return [number for number, _entry in enumerate(table.entries, start=1) if number not in cited]


def test_a_revision_rejection_names_the_revised_manuscript() -> None:
    """判词点名修订稿（不是 `narrative`），且 `document == "revision"`。

    GOAL-20261222-132 EC-01/EC-02：W-12 改为只列被引条目后，未引不再因「孤儿」拒绝；
    但去掉了 Results 里的唯一引用标记会触发质量判据（Results 无引用标记），该失败
    也应归为修订稿的 `VALIDATION_FAILURE`（`document="revision"`）。
    """
    result, _store, _ledger, _run_id = _run(_uncited_reply())
    assert result.outcome == "FAILED", result.message
    assert "revised manuscript for run" in result.message, result.message
    assert "narrative" not in result.message, result.message
    assert result.document == "revision", result.document
    assert result.failure_category is FailureCategory.VALIDATION_FAILURE, result.failure_category


def test_the_verdict_recomputes_from_the_persisted_revised_body() -> None:
    """判词与落盘改稿正文重算一致（GOAL-20261222-132 EC-02：质量判负点名正文）。

    改稿把 `[1]` 去掉 ⇒ Results 段无引用标记（品质第一条）⇒ 判词逐字是那一条
    质量判负，且 `document == "revision"`；落盘正文里确实零引用标记。
    """
    result, store, ledger, run_id = _run(_uncited_reply())
    assert result.outcome == "FAILED", result.message
    assert "the Results section carries no citation mark" in result.message, result.message
    assert result.document == "revision", result.document
    assert _orphan_or_missing_mark(store, ledger, run_id) == [1]


def test_a_cited_revision_clears_the_verdict() -> None:
    """**反证**：落盘正文引全 ⇒ 同一个入口不再拒绝（判词跟着制品走）。"""
    result, _store, _ledger, _run_id = _run(_reply())
    assert result.outcome == "SUCCEEDED", result.message
    assert "is never cited" not in result.message, result.message
    assert result.document is None, result.document


def test_the_iteration_audit_names_the_rejected_document(monkeypatch: Any) -> None:
    """`TaskExecutionResult.document` → `failure_or_deferred` → 拒绝 → 审计 payload。"""
    from packages.application.run_orchestration import phase_runner as pr

    message = "revised manuscript for run X is unusable: reference [1] is never cited"
    attempts = {"report": 0}

    def run(deps: Any, tctx: Any) -> Any:
        if tctx.spec_context.phase_id != "report":
            return PhaseStep(handoff={"summary": tctx.spec_context.phase_id}, verdict="PASS")
        attempts["report"] += 1
        if attempts["report"] == 1:
            execution = SimpleNamespace(
                retry_deferred=False,
                failure_category=FailureCategory.VALIDATION_FAILURE,
                message=message,
                document="revision",
            )
            return failure_or_deferred(deps, tctx, execution)
        return PhaseStep(handoff={"summary": "report"}, verdict="PASS")

    store = FakeArtifactStore()
    monkeypatch.setattr(pr, "_execute_one_task", run)
    execute_phases(
        _deps([], store, _state(1)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )

    audit = json.loads(store.get(f"{_RUN_ID}:iteration_audit:report:2"))
    assert audit["document"] == "revision", audit
    assert message in audit["verdict_text"], audit["verdict_text"]
