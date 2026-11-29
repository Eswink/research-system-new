"""GOAL-20261129-118 EC-05：相判负的**逐字正文**进重入相位的提示词。

判什么：

- 渲染器把判词**逐字**放进提示词（有界：超长截断并显式标注，全文留在审计制品里）；
- 缺省（没有判词）⇒ 提示词**逐字节**等于既有形态；
- 只有 **goto 相**的会话挂这段判词（下游相不重复读同一段）；
- 这段判词从 `SessionSpecContext` 一路到 `AgentSessionSpec`（适配器只消费已渲染的 str）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from packages.application.ports.agent_runtime import AgentSessionResult
from packages.application.run_orchestration.phase_rejection_prompt import (
    MAX_PHASE_REJECTION_CHARS,
    prompt_with_phase_rejection,
)
from packages.application.run_orchestration.phase_runner import _with_rejection
from packages.application.run_orchestration.retrieval_prompt import compose_prompt
from packages.application.run_orchestration.session_prompts import phase_rejection_prompt
from packages.application.run_orchestration.session_run import run_session
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import ID
from tests.contracts.fixtures import agent_spec, research_task, role_definition, task_contract

_VERDICT = "reference [13, 14] is never cited in the body: every listed work must be cited"


def _context(**kwargs: Any) -> SessionSpecContext:
    base = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id="manuscript",
    )
    return replace(base, **kwargs)


class _Runtime:
    def __init__(self) -> None:
        self.spec: Any = None

    def create_session(self, spec: Any) -> Any:
        self.spec = spec
        return type("Handle", (), {"session_id": "s-1"})()

    def run(self, session_id: str) -> AgentSessionResult:
        return AgentSessionResult(session_id=session_id, status="SUCCEEDED")

    def pause(self, session_id: str) -> None: ...
    def cancel(self, session_id: str) -> None: ...


def test_the_verdict_text_is_rendered_verbatim_after_the_contract() -> None:
    text = prompt_with_phase_rejection("CONTRACT TEXT", _VERDICT)
    assert text.startswith("CONTRACT TEXT")
    assert _VERDICT in text, "判词必须逐字在场（不摘要、不改写）"
    assert "REJECTED THE PREVIOUS PASS" in text


def test_the_absent_or_empty_verdict_keeps_the_prompt_byte_identical() -> None:
    assert prompt_with_phase_rejection("CONTRACT TEXT", None) == "CONTRACT TEXT"
    assert prompt_with_phase_rejection("CONTRACT TEXT", "   ") == "CONTRACT TEXT"


def test_a_long_verdict_is_bounded_and_says_so() -> None:
    long = "x" * (MAX_PHASE_REJECTION_CHARS + 500)
    text = prompt_with_phase_rejection("CONTRACT", long)
    assert long[:MAX_PHASE_REJECTION_CHARS] in text
    assert "truncated" in text and "iteration_audit" in text
    assert len(text) < len(long) + 300, "截断后的提示词必须真的变短"


def test_the_section_is_rendered_last_in_the_composition() -> None:
    text = compose_prompt(
        "PURPOSE",
        correction="FIRST CORRECTION",
        phase_rejection=_VERDICT,
    )
    assert text.index("FIRST CORRECTION") < text.index(_VERDICT)


def test_the_getter_reads_the_context_field() -> None:
    assert phase_rejection_prompt(_context()) is None
    assert phase_rejection_prompt(_context(phase_rejection_prompt=_VERDICT)) == _VERDICT


def test_the_context_field_reaches_the_agent_session_spec() -> None:
    runtime = _Runtime()
    context = _context(phase_rejection_prompt=_VERDICT)
    run_session(
        runtime,  # type: ignore[arg-type]
        research_task(str(ID.generate().value)),
        task_contract(),
        context,
        "trace",
    )
    assert runtime.spec.phase_rejection_prompt == _VERDICT


def test_only_the_goto_group_carries_the_verdict() -> None:
    task = research_task()
    contract = task_contract()
    groups = (
        ((task, contract, _context(phase_id="manuscript")),),
        ((task, contract, _context(phase_id="report")),),
    )
    injected = _with_rejection(groups[0], "manuscript", _VERDICT)
    untouched = _with_rejection(groups[1], "manuscript", _VERDICT)

    assert injected[0][2].phase_rejection_prompt == _VERDICT
    assert untouched[0][2].phase_rejection_prompt is None


def test_the_reentered_task_carries_the_verdict_and_the_wide_window(monkeypatch: Any) -> None:
    """执行循环把判词与加宽窗口挂到 **goto 相的新任务**上（不是只挂在声明上）。"""
    from adapters.fakes import FakeArtifactStore
    from packages.application.run_orchestration import phase_runner as pr
    from packages.application.run_orchestration.back_edges_runtime import rejection_for
    from packages.application.run_orchestration.phase_failures import PhaseStep
    from packages.application.run_orchestration.retrieval_context import WIDE_RETRIEVAL_ITEMS

    store = FakeArtifactStore()
    contexts: list[Any] = []
    attempts = {"report": 0}

    def run(deps: Any, tctx: Any) -> Any:
        contexts.append((tctx.spec_context.phase_id, tctx.spec_context))
        if tctx.spec_context.phase_id != "report":
            return PhaseStep(handoff={"summary": "ok"}, verdict="PASS")
        attempts["report"] += 1
        if attempts["report"] > 1:
            return PhaseStep(handoff={"summary": "ok"}, verdict="PASS")
        rejection = rejection_for(
            deps.back_edges,
            run_id=tctx.ctx.run_id,
            phase_id="report",
            task_id=tctx.task.id.value,
            verdict_text=_VERDICT,
            gate_rejected=True,
        )
        return PhaseStep(rejected=rejection, verdict="REJECT")

    monkeypatch.setattr(pr, "_execute_one_task", run)
    from tests.application.run_orchestration.test_back_edge_execution import (
        _ctx,
        _deps,
        _spec,
        _state,
    )

    pr.execute_phases(
        _deps([], store, _state(max_iterations=1)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )

    manuscripts = [ctx for phase, ctx in contexts if phase == "manuscript"]
    reports = [ctx for phase, ctx in contexts if phase == "report"]
    assert len(manuscripts) == 2 and len(reports) == 2
    assert manuscripts[0].phase_rejection_prompt is None
    assert manuscripts[1].phase_rejection_prompt == _VERDICT
    # 判词只挂 goto 相；**整个后缀**都用加宽窗口（下游 revision 也要能引用全部记录）。
    assert reports[1].phase_rejection_prompt is None
    assert all(
        ctx.retrieval_max_items == WIDE_RETRIEVAL_ITEMS for ctx in (*manuscripts[1:], *reports[1:])
    )
