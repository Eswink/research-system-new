"""GOAL-20261215-127 EC-10：暂停 / 取消打断在途容器 + 租约撤销。

**它补哪一格**：`CodeExecProvider` 调 `backend.execute` 时从不传 `cancelled`，
而 `DockerExecutionBackend.execute(..., cancelled=)` 与 `_wait` 探针早就存在 ⇒
「pause / cancel 正在跑的 `code.execute`」无从生效，只能等超时。本文件钉住：

1. **探针接上**：`run_state_reader` + `ToolExecutionContext.run_id` 在场 ⇒ provider 把
   `cancelled` 探针传给 backend；探针读 canonical run state 的 `PAUSED` / `CANCELLED`；
2. **旧行为不变**：无 reader 或无 run_id ⇒ 传给 backend 的 `cancelled` 是 `None`
   （逐字旧语义），返回值无打断标注；
3. **打断 ⇒ 租约撤销**：执行以 `CANCELLED` 结束时撤销本会话租约（后续读写/执行按
   「无活动租约」点名拒）；
4. **读面如实标注**：summary 带 `interrupted=True` + `interrupt_reason`（`PAUSED` /
   `CANCELLED`）；正常结束 `interrupted=False`；
5. **一个轮询周期内被 kill**：真实 Docker 的 `_wait` 探针在每个轮询步调用（0.5s），
   由 `tests/adapters/execution/test_docker_backend_unit.py` 的 stub 与 e2e 取证。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from adapters.execution.code_exec_provider import CodeExecProvider
from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.workspace_backend import FakeWorkspaceBackend
from packages.application.ports.errors import PermanentPortError
from packages.application.ports.tool_provider import ToolExecutionContext
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import EffectClass, ProviderType, ToolCallStatus, TrustLevel
from packages.domain.run_state import ResearchRunState
from packages.domain.tools import ToolCallRecord, ToolProviderSpec
from packages.domain.workspace import ExecutionRun, ExecutionSpec, ExecutionStatus

_SPEC = ToolProviderSpec(
    id="code_exec",
    kind=ProviderType.NATIVE,
    trust_level=TrustLevel.BUILT_IN,
    capabilities=["code.execute"],
    effect_class=EffectClass.EXECUTE,
)
_CONSTRAINTS: dict[str, object] = {"sandbox_required": True, "max_seconds": 1800}
_RUN_ID = "11111111-1111-4111-8111-111111111111"
_ARGS = json.dumps({"argv": ["python", "probe.py"]}).encode("utf-8")


class _Backend:
    """记录型执行后端：轮询看到的 `cancelled()` 为真 ⇒ 返回 CANCELLED。"""

    def __init__(self) -> None:
        self.cancelled_arg: Any = "not-called"

    def execute(
        self,
        spec: ExecutionSpec,
        timeout_seconds: int | None = None,
        *,
        cancelled: Any = None,
    ) -> ExecutionRun:
        self.cancelled_arg = cancelled
        status = ExecutionStatus.SUCCEEDED
        if cancelled is not None and cancelled():
            status = ExecutionStatus.CANCELLED
        workspace = Path(spec.workspace_path or ".")
        (workspace / "stdout.log").write_bytes(b"")
        (workspace / "stderr.log").write_bytes(b"")
        return ExecutionRun(
            run_id="exec-1",
            spec=spec,
            status=status,
            started_at=Timestamp.now(),
            completed_at=Timestamp.now(),
            exit_code=0,
            stdout_digest=Digest.of_bytes(b""),
            stderr_digest=Digest.of_bytes(b""),
            compute_usage_summary={"elapsed_seconds": 0.1, "image_digest": "sha256:img"},
        )

    def close(self) -> None:
        return None


def _run_provider(
    tmp_path: Path,
    backend: _Backend,
    reader: Any,
    *,
    run_id: str | None = _RUN_ID,
) -> tuple[dict[str, Any], Any, Any]:
    """调 provider（带 run_id 上下文），返回 (summary, allocator, entry)。"""
    store = FakeArtifactStore()
    allocator = SessionWorkspaceAllocator(FakeWorkspaceBackend(), root=tmp_path / "ws")
    entry = allocator.acquire("agent-exec")
    Path(entry.root).mkdir(parents=True, exist_ok=True)
    allocator.bind_runtime_session(session_id="sess-exec", lease=entry.lease, root=entry.root)
    provider = CodeExecProvider(
        allocator, store, backend_factory=lambda: backend, run_state_reader=reader
    )
    store.put(
        Artifact(
            id="tool-args:sess-exec:op-1",
            digest=Digest.of_bytes(_ARGS),
            size_bytes=len(_ARGS),
            media_type="application/json",
            created_by="agent:executor",
        ),
        _ARGS,
    )
    call = ToolCallRecord(
        task_id="sess-exec",
        attempt=1,
        operation_key="op-1",
        tool_id="code_execute",
        capability="code.execute",
        argument_digest=Digest.of_bytes(_ARGS),
        status=ToolCallStatus.REQUESTED,
        recorded_at=Timestamp.now(),
    )
    context = ToolExecutionContext(
        session_id="sess-exec",
        workspace_root=entry.root,
        constraints=dict(_CONSTRAINTS),
        run_id=run_id,
    )
    result = provider.execute(_SPEC, call, context=context)
    # provider 经 spill_tool_result 落盘；按 `fetch_spilled_result` 同一取回口径读正文。
    from packages.application.tool_plane.results import fetch_spilled_result

    raw = fetch_spilled_result(store, result)
    assert raw is not None
    return json.loads(raw.decode("utf-8")), allocator, entry


class TestTheProbeIsPassedOnlyWhenDeclared:
    def test_with_reader_and_run_id_the_probe_reaches_the_backend(self, tmp_path: Path) -> None:
        state = {"v": ResearchRunState.State.RUNNING}
        backend = _Backend()
        _summary, _allocator, _entry = _run_provider(tmp_path, backend, lambda run_id: state["v"])
        assert callable(backend.cancelled_arg), "有 reader + run_id ⇒ 必须传 cancelled 探针"
        assert backend.cancelled_arg() is False
        state["v"] = ResearchRunState.State.PAUSED
        assert backend.cancelled_arg() is True, "canonical PAUSED 必须让探针为真"
        state["v"] = ResearchRunState.State.CANCELLED
        assert backend.cancelled_arg() is True, "canonical CANCELLED 必须让探针为真"

    def test_without_a_reader_the_backend_gets_none(self, tmp_path: Path) -> None:
        backend = _Backend()
        payload, _allocator, _entry = _run_provider(tmp_path, backend, None)
        assert backend.cancelled_arg is None, "不传探针 ⇒ 旧行为逐字不变"
        assert payload["interrupted"] is False
        assert payload["interrupt_reason"] is None

    def test_without_a_run_id_the_backend_gets_none(self, tmp_path: Path) -> None:
        backend = _Backend()
        payload, _allocator, _entry = _run_provider(
            tmp_path, backend, lambda run_id: "PAUSED", run_id=None
        )
        assert backend.cancelled_arg is None
        assert payload["interrupted"] is False

    def test_a_reader_that_raises_is_treated_as_not_interrupted(self, tmp_path: Path) -> None:
        backend = _Backend()

        def boom(run_id: str) -> str | None:
            raise RuntimeError("state read down")

        payload, _allocator, _entry = _run_provider(tmp_path, backend, boom)
        assert callable(backend.cancelled_arg)
        assert backend.cancelled_arg() is False, "读状态失败不得误判为打断"
        assert payload["interrupted"] is False


class TestAnInterruptedExecutionRevokesTheLeaseAndIsMarked:
    def test_paused_probe_returns_cancelled_and_revokes_the_lease(self, tmp_path: Path) -> None:
        backend = _Backend()
        payload, allocator, entry = _run_provider(
            tmp_path, backend, lambda run_id: ResearchRunState.State.PAUSED
        )
        assert payload["status"] == "CANCELLED", payload
        assert payload["interrupted"] is True
        assert payload["interrupt_reason"] == ResearchRunState.State.PAUSED
        assert allocator.for_session("sess-exec") is None, "打断 ⇒ 会话租约撤销"
        assert allocator.for_root(entry.root) is None
        with pytest.raises(PermanentPortError) as exc_info:
            allocator.backend.read_file(entry.lease, "code/probe.py")
        assert "no active lease" in str(exc_info.value)

    def test_cancelled_probe_marks_the_interrupt_reason(self, tmp_path: Path) -> None:
        backend = _Backend()
        payload, _allocator, _entry = _run_provider(
            tmp_path, backend, lambda run_id: ResearchRunState.State.CANCELLED
        )
        assert payload["interrupted"] is True
        assert payload["interrupt_reason"] == ResearchRunState.State.CANCELLED

    def test_a_normal_run_is_not_marked_interrupted(self, tmp_path: Path) -> None:
        backend = _Backend()
        payload, allocator, _entry = _run_provider(
            tmp_path, backend, lambda run_id: ResearchRunState.State.RUNNING
        )
        assert payload["status"] == "SUCCEEDED"
        assert payload["interrupted"] is False and payload["interrupt_reason"] is None
        assert allocator.for_session("sess-exec") is not None, "正常结束不撤租约"


class TestTheAllocatorRevokeIsIdempotent:
    def test_revoke_removes_and_is_idempotent(self, tmp_path: Path) -> None:
        allocator = SessionWorkspaceAllocator(FakeWorkspaceBackend(), root=tmp_path / "ws")
        entry = allocator.acquire("agent-1")
        assert allocator.for_session("agent-1") is not None
        assert allocator.revoke(entry.lease) is True
        assert allocator.for_session("agent-1") is None
        assert allocator.revoke(entry.lease) is False
