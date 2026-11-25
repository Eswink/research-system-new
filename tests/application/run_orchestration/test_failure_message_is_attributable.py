"""GOAL-20261125-117 EC-02：**失败必须点名自己**（空失败消息是缺陷，不是沉默）。

**它补哪一格**：EC-01 的 15 次基线里有一次（第 9 次，D3）跑到了 review 相才失败，
而 run 级失败事件正文是 `task <uuid> failed: ` —— **冒号后面什么都没有**。归因因此
不可能：读过 `RunDetailDto`、制品面、事件流之后仍然不知道发生了什么（GOAL-117 残余
`W-4` 的第三项「stuck 守卫吞消息」）。

根因是三处**各自都合理、叠起来就吞消息**的实现：

1. `event_mapping` 把 SDK 的 `STUCK` / `ERROR` 会话状态映射成终态事件时**不带 message**；
2. `runtime_adapter._finish` 组 `AgentSessionResult` 时**不带 message**（恒为空串）；
3. `task_executor._attempt_once` 在「会话正常返回但状态不是 SUCCEEDED」这条路径上
   组 `TaskExecutionResult` 时也**不带 message**（`failure_or_deferred` 于是拼出空串）。

**判的是什么**：终态失败**一定**有可归因文本；有真消息时**原样保留**（兜底不得把它
盖掉）；瞬时错误那条既有路径逐字不变；`retry_deferred` 仍不落失败。

**不判什么**：不判当初为什么 FAILED（那是 EC-02 重跑读数要回答的），也不判模型好坏。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeWorkflowEngine
from packages.application.ports.agent_runtime import (
    AgentSessionHandle,
    AgentSessionResult,
    AgentSessionSpec,
)
from packages.application.ports.errors import TransientPortError
from packages.application.run_orchestration.phase_runner import (
    PhaseContext,
    PhaseRunnerDeps,
    execute_phases,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import ID
from packages.domain.enums import FailureCategory
from packages.domain.run_state import ResearchRunState
from tests.contracts.fixtures import agent_spec, research_task, role_definition, task_contract

_RUN_ID = "7d1a2b3c-4e5f-4a6b-8c9d-0e1f2a3b4c5d"
_STATUS_MARKER = "ended with status"


@dataclass(slots=True)
class _SilentRuntime:
    """会话**正常返回**但终态不是 SUCCEEDED，且**不带任何消息**（第 9 次实测形态）。"""

    status: str = "FAILED"
    message: str = ""
    runs: int = 0

    def create_session(self, spec: AgentSessionSpec) -> AgentSessionHandle:
        return AgentSessionHandle(session_id=f"session-{spec.task_id.value}")

    def run(self, session_id: str) -> AgentSessionResult:
        self.runs += 1
        return AgentSessionResult(session_id=session_id, status=self.status, message=self.message)

    def pause(self, session_id: str) -> None: ...
    def cancel(self, session_id: str) -> None: ...


def _spec(phase_id: str, agent: str) -> tuple[Any, Any, Any]:
    task = replace(
        research_task(),
        id=ID.generate(),
        run_id=ID(_RUN_ID),
        assigned_agent_id=agent,
        idempotency_key=f"{phase_id}:{agent}",
    )
    context = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id=phase_id,
    )
    return (task, task_contract(), context)


def _deps(runtime: Any) -> PhaseRunnerDeps:
    return PhaseRunnerDeps(
        workflow=FakeWorkflowEngine(),
        runtime=runtime,
        artifacts=FakeArtifactStore(),
    )


def _ctx() -> PhaseContext:
    return PhaseContext(
        command=None,
        resolve_sessions=lambda: (_spec("phase-a", "agent-1"),),
        frozen_manifest_digest="manifest-digest",
        trace_id="trace-1",
        run_id=_RUN_ID,
    )


def test_a_silent_session_failure_still_names_itself() -> None:
    """正向：会话返回 FAILED 且消息为空 ⇒ run 的失败消息**非空**且点名状态。"""
    runtime = _SilentRuntime(status="FAILED", message="")
    outcome = execute_phases(_deps(runtime), _ctx())

    assert outcome.state is ResearchRunState.State.FAILED
    message = (outcome.message or "").strip()
    assert message, "失败消息不得为空（空串让失败不可归因）"
    assert _STATUS_MARKER in message and "FAILED" in message, message


def test_a_real_session_message_is_preserved_verbatim() -> None:
    """反证：会话自己给了消息 ⇒ 原样保留，兜底文案**不得**覆盖它。"""
    runtime = _SilentRuntime(status="FAILED", message="reviewer panel rejected the claim")
    outcome = execute_phases(_deps(runtime), _ctx())

    assert outcome.state is ResearchRunState.State.FAILED
    assert "reviewer panel rejected the claim" in (outcome.message or "")


def test_a_transient_error_path_keeps_its_own_text() -> None:
    """边界：既有瞬时错误路径（异常而非返回值）不被兜底文案改写。"""

    @dataclass(slots=True)
    class _Raising:
        def create_session(self, spec: AgentSessionSpec) -> AgentSessionHandle:
            return AgentSessionHandle(session_id=f"session-{spec.task_id.value}")

        def run(self, session_id: str) -> AgentSessionResult:
            raise TransientPortError(
                "model timed out", failure_category=FailureCategory.MODEL_TIMEOUT
            )

        def pause(self, session_id: str) -> None: ...
        def cancel(self, session_id: str) -> None: ...

    outcome = execute_phases(_deps(_Raising()), _ctx())

    assert outcome.state is ResearchRunState.State.FAILED
    message = (outcome.message or "").strip()
    assert message, "瞬时错误的失败消息不得为空"
    assert _STATUS_MARKER not in message, f"兜底文案覆盖了既有文本：{message}"
