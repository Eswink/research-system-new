"""GOAL-20261129-118 EC-06：L1 重问**有界且枚举**。

判什么：

- 重问一次就列出该契约**全部**形状违约（不再只说首个 —— GOAL-117 的 `W-9`）；
- 上限来自**合约声明** `reask.max_retries`：声明 2 ⇒ 至多两次重问（第三次必停），
  声明 3 ⇒ 至多三次；用尽后返回**失败**并点名 `max_retries=n`（与「无进展」分开）；
- **未声明** ⇒ 既有行为逐字不变（恰一次重问，第二次仍违约就原样返回）；
- 出厂只有 `research_manuscript` 声明 `max_retries: 2`，其余合约无声明。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from adapters.contracts.base import ContractLoadError
from adapters.contracts.tasks_loaders import _load_reask, load_task_contracts
from packages.application.ports.agent_runtime import AgentSessionResult
from packages.application.run_orchestration.deliverable_reask import (
    structural_violation,
    structural_violations,
)
from packages.application.run_orchestration.session_run import reask_if_unusable
from packages.domain.core import ID
from packages.domain.tasks import ReaskSpec
from tests.contracts.fixtures import research_task, task_contract


class _Runtime:
    """记录每次建会话的 spec；按脚本返回结果（最后一次重复）。"""

    def __init__(self, results: list[AgentSessionResult]) -> None:
        self.specs: list[Any] = []
        self._results = results

    def create_session(self, spec: Any) -> Any:
        self.specs.append(spec)
        return type("Handle", (), {"session_id": f"s-{len(self.specs)}"})()

    def run(self, session_id: str) -> AgentSessionResult:
        index = min(len(self.specs), len(self._results)) - 1
        return replace(self._results[index], session_id=session_id)

    def pause(self, session_id: str) -> None: ...
    def cancel(self, session_id: str) -> None: ...


def _context() -> Any:
    from packages.application.run_orchestration.task_executor import SessionSpecContext
    from tests.contracts.fixtures import agent_spec, role_definition

    return SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id="manuscript",
        phase_strategy="single_agent",
    )


def _violating(session_id: str = "s-1") -> AgentSessionResult:
    """**两块都缺**（`author_response` 声明 `author_responses` + `revised_manuscript`）。"""
    return AgentSessionResult(
        session_id=session_id,
        status="SUCCEEDED",
        structured_output={"author_response": {"content": "no fenced block at all"}},
    )


def _contract(*, max_retries: int | None) -> Any:
    base = replace(task_contract(), id="author_response")
    return base if max_retries is None else replace(base, reask=ReaskSpec(max_retries=max_retries))


def _run(runtime: _Runtime, contract: Any) -> AgentSessionResult:
    task = research_task(str(ID.generate().value))
    # 判据替身只实现本路径用到的三个方法。
    return reask_if_unusable(
        runtime,  # type: ignore[arg-type]
        task,
        contract,
        _context(),
        "trace",
        _violating(),
    )


def test_one_reask_names_every_missing_block() -> None:
    violations = structural_violations("author_response", _violating().structured_output)
    assert len(violations) == 1
    assert "`author_responses`" in violations[0]
    assert "`revised_manuscript`" in violations[0]


def test_the_declared_limit_is_two_reasks_not_three() -> None:
    runtime = _Runtime([_violating()])
    result = _run(runtime, _contract(max_retries=2))

    # `first` 是调用方已经跑过的那一次；这里数的是**重问**次数。
    assert len(runtime.specs) == 2, "声明 2 ⇒ 恰两次重问；第三次必须被拒"
    assert result.status == "FAILED"
    assert "max_retries=2" in result.message
    assert "reask retries exhausted" in result.message
    assert "`author_responses`" in result.message and "`revised_manuscript`" in result.message


def test_each_reask_prompt_carries_both_missing_blocks() -> None:
    runtime = _Runtime([_violating()])
    _run(runtime, _contract(max_retries=2))

    prompts = [spec.correction_prompt for spec in runtime.specs]
    assert len(prompts) == 2
    for prompt in prompts:
        assert prompt is not None
        assert "`author_responses`" in prompt and "`revised_manuscript`" in prompt


def test_a_declared_limit_of_three_allows_exactly_three_reasks() -> None:
    runtime = _Runtime([_violating()])
    result = _run(runtime, _contract(max_retries=3))

    assert len(runtime.specs) == 3, "声明 3 ⇒ 恰三次重问；第四次必须被拒"
    assert result.status == "FAILED"
    assert "max_retries=3" in result.message


def test_the_undeclared_default_keeps_one_reask_and_returns_the_result() -> None:
    """缺省（`reask is None`）⇒ 恰一次重问；第二次仍违约就**原样返回**（既有语义）。"""
    runtime = _Runtime([_violating()])
    result = _run(runtime, _contract(max_retries=None))

    assert len(runtime.specs) == 1, "缺省 ⇒ 恰一次重问（既有语义）"
    assert result.status == "SUCCEEDED", "缺省路径不把形状违约升级成任务失败（下游门判负）"
    assert result.message == ""


def test_a_clean_second_reply_stops_the_loop() -> None:
    clean = AgentSessionResult(
        session_id="s-2",
        status="SUCCEEDED",
        structured_output={
            "author_response": {
                "content": (
                    '```json\n{"author_responses": [], '
                    '"revised_manuscript": {"results": "cite [1]"}}\n```'
                )
            }
        },
    )
    runtime = _Runtime([clean])
    result = _run(runtime, _contract(max_retries=3))

    assert len(runtime.specs) == 1, "第二版合规 ⇒ 不再重问"
    assert result is not None and result.status == "SUCCEEDED"
    assert structural_violation("author_response", result.structured_output) is None


def test_the_factory_declares_reask_only_for_the_manuscript_contract() -> None:
    contracts = load_task_contracts("examples/contracts/task_contracts.yaml")
    declared = {key: value.reask for key, value in contracts.items() if value.reask is not None}
    assert set(declared) == {"research_manuscript"}, declared
    assert declared["research_manuscript"] == ReaskSpec(max_retries=2)


def test_the_loader_refuses_a_non_positive_or_unknown_declaration() -> None:
    with pytest.raises(ValueError, match="max_retries must be >= 1"):
        _load_reask({"max_retries": 0})
    with pytest.raises(ContractLoadError, match="unsupported reask keys"):
        _load_reask({"max_retries": 1, "loop": True})
    assert _load_reask(None) is None
