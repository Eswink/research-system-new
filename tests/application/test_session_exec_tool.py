"""GOAL-120 EC-02：会话执行工具 `code.execute`（argv-only、沙箱、输出落 artifact）。

**受判面是产品链**：`make_tool_invoker` → `execute_tool_call`（策略门）→
`CodeExecProvider` → `ExecutionBackend`。执行后端是**记录型替身**（它按既有契约把
stdout/stderr 写进工作区根）；沙箱参数本身由 `DockerExecutionBackend` 施加，由
`tests/contracts/test_execution_backend_docker.py` 与 AST 边界判据钉住。

**六条**（对应 EC 的 verify）：

1. argv 原样进 `ExecutionSpec.argv`（`command` 为空 ⇒ 后端不走 shell）；
2. 字符串入口（`command` / `shell` / `script`）点名拒；
3. stdout/stderr 落 artifact；返回的摘要里**没有**整段输出（只有 id/digest/字节数）；
4. 超过策略 `max_seconds` 的请求点名拒；未声明时按工具上限截断；
5. 无会话租约 ⇒ 拒（沙箱只挂载租约登记的工作区）；
6. `cwd` 必须是容器内绝对路径且不含 `..`。
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from adapters.execution.code_exec_provider import CodeExecProvider
from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.workspace_backend import FakeWorkspaceBackend
from adapters.openhands.session_tool_invocation import SessionToolSpec, make_tool_invoker
from packages.application.ports.errors import PermanentPortError
from packages.application.ports.policy_evaluator import PolicyEvaluation, PolicyRequest
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import EffectClass, PolicyDecision, ProviderType, TrustLevel
from packages.domain.tools import ToolProviderSpec
from packages.domain.workspace import ExecutionRun, ExecutionSpec, ExecutionStatus

_SPEC = ToolProviderSpec(
    id="code_exec",
    kind=ProviderType.NATIVE,
    trust_level=TrustLevel.BUILT_IN,
    capabilities=["code.execute"],
    effect_class=EffectClass.EXECUTE,
)
_CONSTRAINTS: dict[str, object] = {"sandbox_required": True, "max_seconds": 1800}


class _Policy:
    def __init__(self, constraints: dict[str, object] | None = None) -> None:
        self._constraints = _CONSTRAINTS if constraints is None else constraints

    def evaluate(self, request: PolicyRequest) -> PolicyEvaluation:
        return PolicyEvaluation(
            decision=PolicyDecision.ALLOW_WITH_CONSTRAINTS,
            constraints=dict(self._constraints),
        )


class _Backend:
    """记录型执行后端：按既有契约把 stdout/stderr 写进 `spec.workspace_path` 根。"""

    def __init__(
        self,
        *,
        stdout: bytes = b"",
        stderr: bytes = b"",
        exit_code: int = 0,
        status: ExecutionStatus = ExecutionStatus.SUCCEEDED,
    ) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.exit_code = exit_code
        self.status = status
        self.specs: list[tuple[ExecutionSpec, int | None]] = []
        self.closed = False

    def execute(
        self, spec: ExecutionSpec, timeout_seconds: int | None = None, **_: Any
    ) -> ExecutionRun:
        self.specs.append((spec, timeout_seconds))
        workspace = Path(spec.workspace_path or ".")
        (workspace / "stdout.log").write_bytes(self.stdout)
        (workspace / "stderr.log").write_bytes(self.stderr)
        return ExecutionRun(
            run_id="exec-1",
            spec=spec,
            status=self.status,
            started_at=Timestamp.now(),
            completed_at=Timestamp.now(),
            exit_code=self.exit_code,
            stdout_digest=Digest.of_bytes(self.stdout),
            stderr_digest=Digest.of_bytes(self.stderr),
            compute_usage_summary={"elapsed_seconds": 0.25, "image_digest": "sha256:img"},
        )

    def close(self) -> None:
        self.closed = True


def _fixture(
    tmp_path: Path,
    backend: _Backend,
    *,
    with_lease: bool = True,
    constraints: dict[str, object] | None = None,
    max_output_bytes: int = 256 * 1024,
) -> tuple[Any, Any, Any]:
    store = FakeArtifactStore()
    allocator = SessionWorkspaceAllocator(FakeWorkspaceBackend(), root=tmp_path / "ws")
    entry = allocator.acquire("agent-session-1")
    Path(entry.root).mkdir(parents=True, exist_ok=True)  # 真实后端会建目录；替身不建
    if with_lease:
        allocator.bind_runtime_session(session_id="sess-exec", lease=entry.lease, root=entry.root)
    provider = CodeExecProvider(
        allocator,
        store,
        backend_factory=lambda: backend,
        max_output_bytes=max_output_bytes,
    )
    invoker = make_tool_invoker(
        SessionToolSpec(provider_id="code_exec", tool_id="code_execute", capability="code.execute"),
        providers={"code_exec": provider},
        provider_specs={"code_exec": _SPEC},
        artifacts=store,
        policy=_Policy(constraints),
        actor="agent:executor",
    )
    conversation = SimpleNamespace(
        id="sess-exec", workspace=SimpleNamespace(working_dir=entry.root)
    )
    return invoker, store, conversation


def _fixture_with_paths(tmp_path: Path, backend: _Backend) -> tuple[Any, Any, Any]:
    """带 (allocator, entry, conversation) 的夹具（反证需要直接碰工作区文件）。"""
    store = FakeArtifactStore()
    allocator = SessionWorkspaceAllocator(FakeWorkspaceBackend(), root=tmp_path / "ws")
    entry = allocator.acquire("agent-session-1")
    Path(entry.root).mkdir(parents=True, exist_ok=True)
    allocator.bind_runtime_session(session_id="sess-exec", lease=entry.lease, root=entry.root)
    provider = CodeExecProvider(allocator, store, backend_factory=lambda: backend)
    invoker = make_tool_invoker(
        SessionToolSpec(provider_id="code_exec", tool_id="code_execute", capability="code.execute"),
        providers={"code_exec": provider},
        provider_specs={"code_exec": _SPEC},
        artifacts=store,
        policy=_Policy(),
        actor="agent:executor",
    )
    conversation = SimpleNamespace(
        id="sess-exec", workspace=SimpleNamespace(working_dir=entry.root)
    )
    return invoker, store, (allocator, entry, conversation)


def _refusal(invoker: Any, arguments: dict[str, object], conversation: Any) -> str:
    with pytest.raises(PermanentPortError) as excinfo:
        invoker(arguments, conversation)
    return str(excinfo.value)


def _summary(text: str) -> dict[str, Any]:
    from typing import cast

    return cast("dict[str, Any]", json.loads(text))


def test_argv_reaches_the_backend_unchanged_and_without_shell(tmp_path: Path) -> None:
    backend = _Backend(stdout=b"hello\n")
    invoker, _store, conversation = _fixture(tmp_path, backend)
    payload = _summary(invoker({"argv": ["python", "-c", "print('hello')"]}, conversation))
    spec, timeout = backend.specs[0]
    assert spec.argv == ("python", "-c", "print('hello')")
    assert spec.command == ""
    assert spec.resource_profile == "small"
    assert spec.workdir == "/workspace"
    assert timeout == 600
    assert payload["status"] == "SUCCEEDED"
    assert payload["exit_code"] == 0


def test_a_string_command_is_refused_by_name(tmp_path: Path) -> None:
    backend = _Backend()
    invoker, _store, conversation = _fixture(tmp_path, backend)
    text = _refusal(invoker, {"command": "echo hi"}, conversation)
    assert "argv array" in text and "command" in text, text
    assert backend.specs == [], "字符串入口不得触达执行后端"


def test_a_shell_entry_is_refused_by_name(tmp_path: Path) -> None:
    backend = _Backend()
    invoker, _store, conversation = _fixture(tmp_path, backend)
    text = _refusal(invoker, {"shell": True, "argv": ["echo", "hi"]}, conversation)
    assert "shell" in text and "argv array" in text, text


def test_output_goes_to_artifacts_and_a_bounded_preview_reaches_the_context(
    tmp_path: Path,
) -> None:
    """GOAL-20261215-127 EC-08：全文只进 artifact；**有界摘要**（前 N 行 + 截断标注）进上下文。

    语义变更（是 EC-08 的要求，不是放宽）：此前断言「marker 完全不在返回文本里」；
    现在断言 (a) 全文 artifact 仍逐字节完整；(b) 返回文本带 `stdout_preview` 且前 N 行可见；
    (c) 超过 N 行时摘要被截断并**标注**（全文仍只在 artifact 里）。
    """
    marker = "STDOUT-MARKER-9f3a"
    backend = _Backend(stdout=(marker + chr(10)).encode(), stderr=b"warn" + bytes([10]))
    invoker, store, conversation = _fixture(tmp_path, backend)
    text = invoker({"argv": ["python", "probe.py"]}, conversation)
    payload = _summary(text)
    preview = payload["stdout_preview"]
    assert preview["lines"] == [marker] and preview["truncated"] is False, preview
    out = payload["stdout"]
    assert out["size_bytes"] == len(marker) + 1
    assert out["truncated"] is False
    assert store.get(out["artifact_id"]) == (marker + chr(10)).encode()
    assert store.get(payload["stderr"]["artifact_id"]) == b"warn" + bytes([10])


def test_an_oversized_stdout_preview_is_marked_truncated(tmp_path: Path) -> None:
    """EC-08：摘要只给前 `PREVIEW_MAX_LINES` 行，超出时显式 `truncated` 标注。"""
    from adapters.execution.code_exec_provider import PREVIEW_MAX_LINES

    lines = chr(10).join(f"line-{index}" for index in range(PREVIEW_MAX_LINES + 5)) + chr(10)
    backend = _Backend(stdout=lines.encode())
    invoker, store, conversation = _fixture(tmp_path, backend)
    payload = _summary(invoker({"argv": ["python", "many.py"]}, conversation))
    preview = payload["stdout_preview"]
    assert len(preview["lines"]) == PREVIEW_MAX_LINES, preview
    assert preview["truncated"] is True, preview
    assert preview["total_lines"] == PREVIEW_MAX_LINES + 5, preview
    assert preview["truncated_marker"], preview
    assert "line-0" in preview["lines"]
    assert f"line-{PREVIEW_MAX_LINES}" not in preview["lines"]
    assert store.get(payload["stdout"]["artifact_id"]) == lines.encode()


def test_oversized_output_is_truncated_and_flagged(tmp_path: Path) -> None:
    backend = _Backend(stdout=b"x" * 100)
    invoker, store, conversation = _fixture(tmp_path, backend, max_output_bytes=16)
    payload = _summary(invoker({"argv": ["python", "big.py"]}, conversation))
    out = payload["stdout"]
    assert out["size_bytes"] == 16 and out["original_size_bytes"] == 100
    assert out["truncated"] is True
    assert store.get(out["artifact_id"]) == b"x" * 16


def test_a_timeout_over_the_policy_limit_is_refused(tmp_path: Path) -> None:
    backend = _Backend()
    invoker, _store, conversation = _fixture(tmp_path, backend)
    text = _refusal(invoker, {"argv": ["sleep", "10"], "timeout_seconds": 2000}, conversation)
    assert "exceeds the policy limit" in text, text
    assert backend.specs == []


def test_without_a_policy_limit_the_tool_cap_still_applies(tmp_path: Path) -> None:
    backend = _Backend()
    invoker, _store, conversation = _fixture(
        tmp_path, backend, constraints={"sandbox_required": True}
    )
    _summary(invoker({"argv": ["sleep", "1"], "timeout_seconds": 99999}, conversation))
    assert backend.specs[0][1] == 1800


def test_without_a_lease_the_execution_is_refused(tmp_path: Path) -> None:
    backend = _Backend()
    invoker, _store, _conversation = _fixture(tmp_path, backend, with_lease=False)
    text = _refusal(invoker, {"argv": ["echo", "hi"]}, None)
    assert "lease" in text, text
    assert backend.specs == []


def test_a_relative_cwd_is_refused(tmp_path: Path) -> None:
    backend = _Backend()
    invoker, _store, conversation = _fixture(tmp_path, backend)
    text = _refusal(invoker, {"argv": ["pwd"], "cwd": "../outside"}, conversation)
    assert "cwd" in text, text


def test_a_symlink_log_file_is_refused_not_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """容器可以造 `stdout.log` 符号链接；读取面必须点名拒，不把宿主文件带进证据。"""
    secret = tmp_path / "host-secret.txt"
    secret.write_text("HOST-SECRET", encoding="utf-8")
    backend = _Backend()
    invoker, _store, (allocator, entry, conversation) = _fixture_with_paths(tmp_path, backend)
    link = Path(entry.root) / "stdout.log"
    if link.exists() or link.is_symlink():
        link.unlink()
    try:
        link.symlink_to(secret)
    except OSError:
        monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "stdout.log")
    text = _refusal(invoker, {"argv": ["echo", "hi"]}, conversation)
    assert "symlink" in text, text


def test_the_tool_lists_its_capability_for_the_declared_provider() -> None:
    provider = CodeExecProvider(object(), FakeArtifactStore(), backend_factory=_Backend)
    assert [tool.capabilities for tool in provider.list_tools(_SPEC)] == [["code.execute"]]
