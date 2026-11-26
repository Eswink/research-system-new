"""GOAL-20261125-117 EC-02 / `W-6`：交付物**结构违约的一次有界重问**。

**它补哪一格**（重跑实测）：14 次失败里 3 次是「模型交的东西违反它自己声明的形状」——
`revised_manuscript` 的 `results` 段一个引用标记都没有（同一条硬规则在 `manuscript` 相已
写明），以及 `author_responses` 块整个缺失。汇编器**点名拒绝是对的**（静默改写会让
「这段是谁说的」不可判），但拒绝发生在报告相 —— 那时写正文的会话早已结束。

**判什么**：
- 正向：第一版违约、第二版合规 ⇒ 会话**恰好**两次，第二次的提示词里带着**具体原因**；
- 反证（不额外花钱）：第一版就合规 ⇒ **一次**会话（不重问）；
- 反证（有界）：两版都违约 ⇒ **恰好两次**（不循环），且下游拿到的仍是失败事实；
- 边界：本模块不管的契约（例如立题）⇒ 从不重问。

**不判什么**：不判模型第二次能不能写好（那是重跑读数）；不判内容质量（`NOT_JUDGED` 五项
逐字不动）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeWorkflowEngine
from packages.application.ports.agent_runtime import (
    AgentSessionHandle,
    AgentSessionResult,
    AgentSessionSpec,
)
from packages.application.run_orchestration.deliverable_reask import structural_violation
from packages.application.run_orchestration.phase_runner import (
    PhaseContext,
    PhaseRunnerDeps,
    execute_phases,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import ID
from tests.contracts.fixtures import agent_spec, research_task, role_definition, task_contract

_RUN_ID = "7d1a2b3c-4e5f-4a6b-8c9d-0e1f2a3b4c5d"
_KEYS = (
    "abstract",
    "introduction",
    "related_work",
    "methods",
    "results",
    "discussion",
    "conclusion",
)


def _section(text: str) -> str:
    """一个非空、足够长的段落（品质判据不在本判据的射程里，但别让它先红）。"""
    return (text + " ") * 12


def _block(name: str, *, results_marked: bool) -> str:
    body = {
        "title": "A title",
        "abstract": _section("abstract words here"),
        "introduction": _section("introduction words here"),
        "related_work": _section("related work [1]"),
        "methods": _section("methods words [1]"),
        "results": _section("results words [1]") if results_marked else _section("results words"),
        "discussion": _section("discussion words [2]"),
        "conclusion": _section("conclusion words [3]"),
    }
    payload = {name: body}
    return "Here is my answer.\n\n```json\n" + json.dumps(payload) + "\n```\n"


def _deliverable(contract_id: str, *, results_marked: bool) -> dict[str, Any]:
    """adapter `_deliverable` 的信封形状：`{块名: {content: 模型全文}}`。"""
    name = "manuscript_narrative" if contract_id == "research_manuscript" else "revised_manuscript"
    extra = ""
    if contract_id == "author_response":
        extra = "\n```json\n" + json.dumps({"author_responses": []}) + "\n```\n"
    return {name: {"content": _block(name, results_marked=results_marked) + extra}}


@dataclass(slots=True)
class _ScriptedRuntime:
    """按脚本逐次返回会话结果；记录每次拿到的 spec（判据读提示词与次数）。"""

    contract_id: str
    marked: list[bool]
    specs: list[AgentSessionSpec] = field(default_factory=list)

    def create_session(self, spec: AgentSessionSpec) -> AgentSessionHandle:
        self.specs.append(spec)
        return AgentSessionHandle(session_id=f"session-{len(self.specs)}")

    def run(self, session_id: str) -> AgentSessionResult:
        index = min(len(self.specs), len(self.marked)) - 1
        marked = self.marked[index]
        return AgentSessionResult(
            session_id=session_id,
            status="SUCCEEDED",
            structured_output=_deliverable(self.contract_id, results_marked=marked),
        )

    def pause(self, session_id: str) -> None: ...
    def cancel(self, session_id: str) -> None: ...
    def stream_events(self, session_id: str) -> tuple[Any, ...]:
        return ()

    def fork(self, session_id: str, spec: Any) -> Any: ...


def _spec(contract_id: str) -> tuple[Any, Any, Any]:
    task = replace(
        research_task(),
        id=ID.generate(),
        run_id=ID(_RUN_ID),
        assigned_agent_id="agent-1",
        idempotency_key="phase-a:agent-1",
    )
    contract = replace(task_contract(), id=contract_id)
    context = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id="phase-a",
    )
    return (task, contract, context)


def _deps(runtime: Any) -> PhaseRunnerDeps:
    return PhaseRunnerDeps(
        workflow=FakeWorkflowEngine(), runtime=runtime, artifacts=FakeArtifactStore()
    )


def _ctx() -> PhaseContext:
    return PhaseContext(
        command=None,
        resolve_sessions=lambda: (_spec(_ACTIVE_CONTRACT[0]),),
        frozen_manifest_digest="manifest-digest",
        trace_id="trace-1",
        run_id=_RUN_ID,
    )


#: 当前用例要跑的契约 id（`resolve_sessions` 是零参闭包，用模块级变量传参）。
_ACTIVE_CONTRACT = ["research_manuscript"]


def _run(contract_id: str, marked: list[bool]) -> _ScriptedRuntime:
    """跑一次 phase 执行并返回 runtime（**不判终态**：重问发生在验收门之前）。

    验收门（`ARTIFACT_EXISTS` 要一个夹具没配的产物名）与本判据的对象无关 —— 夹具的契约
    不是真合约的产物集。本判据读的是「会话起了几次、第二次的提示词里有什么」，那两件
    事实在验收之前就已经确定。
    """
    _ACTIVE_CONTRACT[0] = contract_id
    runtime = _ScriptedRuntime(contract_id=contract_id, marked=marked)
    execute_phases(_deps(runtime), _ctx())
    return runtime


def test_a_manuscript_without_a_mark_in_results_is_a_violation() -> None:
    """正向：`results` 段没有 `[n]` ⇒ 违约，且原因点名该段。"""
    violation = structural_violation(
        "research_manuscript", _deliverable("research_manuscript", results_marked=False)
    )
    assert violation is not None
    assert "Results" in violation and "citation mark" in violation


def test_a_marked_manuscript_is_not_a_violation() -> None:
    """反证：合规的交付物不产生重问。"""
    assert (
        structural_violation(
            "research_manuscript", _deliverable("research_manuscript", results_marked=True)
        )
        is None
    )


def test_a_missing_response_block_is_a_violation() -> None:
    """正向：`author_responses` 块缺失 ⇒ 违约（点名块名）。"""
    only_body = {
        "revised_manuscript": {"content": _block("revised_manuscript", results_marked=True)}
    }
    violation = structural_violation("author_response", only_body)
    assert violation is not None
    assert "author_responses" in violation


def test_an_unknown_contract_is_never_reasked() -> None:
    """边界：本模块不管的契约 ⇒ 从不产生违约文本。"""
    assert (
        structural_violation("research_question_proposal", {"x": {"content": "anything"}}) is None
    )


def test_a_violating_first_answer_is_asked_once_more_with_the_reason() -> None:
    """正向（端到端）：第一版违约 ⇒ 恰好两次会话，第二次提示词带原因。"""
    runtime = _run("research_manuscript", [False, True])

    assert len(runtime.specs) == 2, f"应当重问一次，实测 {len(runtime.specs)} 次会话"
    assert runtime.specs[0].correction_prompt is None, "第一版不该带修正说明"
    correction = runtime.specs[1].correction_prompt or ""
    assert "citation mark" in correction, correction


def test_a_compliant_first_answer_costs_one_session() -> None:
    """反证：合规 ⇒ 只有一次会话（重问不是常态开销）。"""
    runtime = _run("research_manuscript", [True])
    assert len(runtime.specs) == 1
    assert all(spec.correction_prompt is None for spec in runtime.specs)


def test_the_reask_is_bounded_to_one_extra_attempt() -> None:
    """反证：两版都违约 ⇒ **恰好**两次（不循环），且下游仍拿到交付物照旧失败。"""
    runtime = _run("research_manuscript", [False, False])
    assert len(runtime.specs) == 2, f"重问上限恰为一次，实测 {len(runtime.specs)} 次"


def test_the_author_response_phase_is_reasked_too() -> None:
    """正向：`author_response` 的 `revised_manuscript.results` 同样检查。"""
    runtime = _run("author_response", [False, True])
    assert len(runtime.specs) == 2
    assert "citation mark" in (runtime.specs[1].correction_prompt or "")
