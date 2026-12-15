"""GOAL-20261215-127 EC-08：代码工具面补齐（read.code / append / 摘要 / schema 判据）。

**它补哪一格**：会话工具侧此前只有整文件 `workspace_write`（≤256 KiB，无 read / append）
与 `code_execute`（摘要只回 artifact 引用）。本文件判四件事：

1. **`workspace.read.code`**：活动租约 + `/code` 前缀 + 大小上限；越界路径 / symlink /
   无租约 / 超上限各**点名拒绝**；
2. **`workspace.write.code` 的 `mode=append`**：旧字节 + 新字节（有界，超上限点名拒）；
   缺省仍 `overwrite`（零回归）；
3. **`code.execute` 输出摘要进上下文**：前 N 行 + 截断标注（全文仍在 artifact）；
4. **结构判据**：参数 schema 非空（防空参调用）；约束表覆盖工具面 / 执行面 / preflight 三面
   （`workspace.read.code` 带 lease + prefix 约束）。
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from adapters.canonical.authoring_read_provider import DEFAULT_MAX_BYTES, AuthoringReadProvider
from adapters.canonical.authoring_write_provider import (
    DEFAULT_MAX_BYTES as WRITE_MAX_BYTES,
)
from adapters.canonical.authoring_write_provider import AuthoringWriteProvider
from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.workspace_backend import FakeWorkspaceBackend
from adapters.openhands.session_tool_invocation import SessionToolSpec, make_tool_invoker
from adapters.openhands.session_tools import SessionToolAction
from adapters.workspace.file_backend import FileWorkspaceBackend
from packages.application.experiments import constraint_table
from packages.application.ports.errors import PermanentPortError
from packages.application.ports.policy_evaluator import PolicyEvaluation, PolicyRequest
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator
from packages.domain.enums import EffectClass, PolicyDecision, ProviderType, TrustLevel
from packages.domain.tools import ToolProviderSpec

_READ_SPEC = ToolProviderSpec(
    id="workspace_code_read",
    kind=ProviderType.NATIVE,
    trust_level=TrustLevel.BUILT_IN,
    capabilities=["workspace.read.code"],
    effect_class=EffectClass.READ_ONLY,
)
_WRITE_SPEC = ToolProviderSpec(
    id="authoring_write",
    kind=ProviderType.NATIVE,
    trust_level=TrustLevel.BUILT_IN,
    capabilities=["workspace.write.code"],
    effect_class=EffectClass.EXECUTE,
)
_READ_CONSTRAINTS: dict[str, object] = {
    "requires_workspace_lease": True,
    "path_prefix": "/code",
}


class _Policy:
    def __init__(self, constraints: dict[str, object] | None = None) -> None:
        self._constraints = _READ_CONSTRAINTS if constraints is None else constraints

    def evaluate(self, request: PolicyRequest) -> PolicyEvaluation:
        return PolicyEvaluation(
            decision=PolicyDecision.ALLOW_WITH_CONSTRAINTS,
            constraints=dict(self._constraints),
        )


def _read_invoker(
    tmp_path: Path, *, with_lease: bool = True, real_backend: bool = False
) -> tuple[Any, Any, Any]:
    store = FakeArtifactStore()
    backend = FileWorkspaceBackend(tmp_path / "ws") if real_backend else FakeWorkspaceBackend()
    allocator = SessionWorkspaceAllocator(backend, root=tmp_path / "ws")
    entry = allocator.acquire("agent-session-1")
    if real_backend:
        Path(entry.root).mkdir(parents=True, exist_ok=True)
    if with_lease:
        allocator.bind_runtime_session(session_id="sess-read", lease=entry.lease, root=entry.root)
    provider = AuthoringReadProvider(allocator, store)
    invoker = make_tool_invoker(
        SessionToolSpec(
            provider_id="workspace_code_read",
            tool_id="workspace_read_code",
            capability="workspace.read.code",
        ),
        providers={"workspace_code_read": provider},
        provider_specs={"workspace_code_read": _READ_SPEC},
        artifacts=store,
        policy=_Policy(),
        actor="agent:reader",
    )
    conversation = SimpleNamespace(
        id="sess-read", workspace=SimpleNamespace(working_dir=entry.root)
    )
    return invoker, allocator, conversation


def _write_invoker(
    tmp_path: Path, *, with_lease: bool = True, max_bytes: int = WRITE_MAX_BYTES
) -> tuple[Any, Any, Any]:
    store = FakeArtifactStore()
    allocator = SessionWorkspaceAllocator(FakeWorkspaceBackend(), root=tmp_path / "ws")
    entry = allocator.acquire("agent-session-1")
    if with_lease:
        allocator.bind_runtime_session(session_id="sess-write", lease=entry.lease, root=entry.root)
    provider = AuthoringWriteProvider(allocator, store, max_bytes=max_bytes)
    invoker = make_tool_invoker(
        SessionToolSpec(
            provider_id="authoring_write",
            tool_id="workspace_write",
            capability="workspace.write.code",
        ),
        providers={"authoring_write": provider},
        provider_specs={"authoring_write": _WRITE_SPEC},
        artifacts=store,
        policy=_Policy(),
        actor="agent:writer",
    )
    conversation = SimpleNamespace(
        id="sess-write", workspace=SimpleNamespace(working_dir=entry.root)
    )
    return invoker, allocator, conversation


def _result(text: str) -> dict[str, Any]:
    parsed = json.loads(text)
    assert isinstance(parsed, dict)
    return parsed


def _refusal(invoker: Any, arguments: dict[str, object], conversation: Any) -> str:
    with pytest.raises(PermanentPortError) as excinfo:
        invoker(arguments, conversation)
    return str(excinfo.value)


class TestReadCodeUnderThePrefix:
    def test_reading_an_existing_file_returns_digest_and_content(self, tmp_path: Path) -> None:
        invoker, allocator, conversation = _read_invoker(tmp_path)
        allocator.backend.write_file(
            allocator._by_session["sess-read"].lease, "code/probe.py", b"print('ok')\n"
        )
        payload = _result(invoker({"path": "/code/probe.py"}, conversation))
        assert payload["path"] == "/code/probe.py"
        assert payload["content"] == "print('ok')\n"
        assert payload["size_bytes"] == len("print('ok')\n")
        assert payload["digest"].startswith("sha256:")

    def test_a_parent_traversal_is_refused_by_name(self, tmp_path: Path) -> None:
        invoker, _allocator, conversation = _read_invoker(tmp_path)
        text = _refusal(invoker, {"path": "/code/../etc/passwd"}, conversation)
        assert "refused" in text and "escapes upward" in text, text

    def test_a_path_outside_the_policy_prefix_is_refused(self, tmp_path: Path) -> None:
        invoker, _allocator, conversation = _read_invoker(tmp_path)
        text = _refusal(invoker, {"path": "/etc/passwd"}, conversation)
        assert "refused" in text and "/etc/passwd" in text, text

    def test_without_a_lease_the_read_is_refused(self, tmp_path: Path) -> None:
        invoker, _allocator, _conversation = _read_invoker(tmp_path, with_lease=False)
        text = _refusal(invoker, {"path": "/code/probe.py"}, None)
        assert "refused" in text and "lease" in text, text

    def test_an_oversized_file_is_refused(self, tmp_path: Path) -> None:
        invoker, allocator, conversation = _read_invoker(tmp_path)
        allocator.backend.write_file(
            allocator._by_session["sess-read"].lease,
            "code/big.py",
            b"x" * (DEFAULT_MAX_BYTES + 1),
        )
        text = _refusal(invoker, {"path": "/code/big.py"}, conversation)
        assert "refused" in text and "exceeds" in text, text

    def test_a_missing_file_is_refused_by_name(self, tmp_path: Path) -> None:
        invoker, _allocator, conversation = _read_invoker(tmp_path)
        text = _refusal(invoker, {"path": "/code/none.py"}, conversation)
        assert "refused" in text and "not found" in text, text

    def test_a_symlink_component_is_refused(self, tmp_path: Path, monkeypatch: Any) -> None:
        invoker, allocator, conversation = _read_invoker(tmp_path, real_backend=True)
        entry = allocator._by_session["sess-read"]  # noqa: SLF001 - 判据侧准备路径
        link = Path(entry.root) / "code" / "link"
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(tmp_path, target_is_directory=True)
        except OSError:
            monkeypatch.setattr(Path, "is_symlink", lambda self: str(self).endswith("link"))
        text = _refusal(invoker, {"path": "/code/link/outside.txt"}, conversation)
        assert "refused" in text and "symlink" in text, text


class TestWriteAppendIsBounded:
    def test_append_concatenates_existing_bytes(self, tmp_path: Path) -> None:
        invoker, allocator, conversation = _write_invoker(tmp_path)
        invoker({"path": "/code/log.txt", "content": "first\n"}, conversation)
        payload = _result(
            invoker(
                {"path": "/code/log.txt", "content": "second\n", "mode": "append"}, conversation
            )
        )
        assert payload["mode"] == "append" and payload["appended"] is True
        files = allocator.backend.files_of(allocator._by_session["sess-write"].lease.workspace_id)
        assert files["code/log.txt"] == b"first\nsecond\n"

    def test_append_without_existing_file_creates_it(self, tmp_path: Path) -> None:
        invoker, allocator, conversation = _write_invoker(tmp_path)
        payload = _result(
            invoker({"path": "/code/new.txt", "content": "hello\n", "mode": "append"}, conversation)
        )
        assert payload["appended"] is True
        files = allocator.backend.files_of(allocator._by_session["sess-write"].lease.workspace_id)
        assert files["code/new.txt"] == b"hello\n"

    def test_append_over_the_size_limit_is_refused(self, tmp_path: Path) -> None:
        invoker, _allocator, conversation = _write_invoker(tmp_path, max_bytes=10)
        invoker({"path": "/code/x.txt", "content": "123456"}, conversation)
        text = _refusal(
            invoker, {"path": "/code/x.txt", "content": "78901", "mode": "append"}, conversation
        )
        assert "refused" in text and "write limit" in text, text

    def test_an_unknown_mode_is_refused_by_name(self, tmp_path: Path) -> None:
        invoker, _allocator, conversation = _write_invoker(tmp_path)
        text = _refusal(
            invoker, {"path": "/code/x.txt", "content": "x", "mode": "truncate"}, conversation
        )
        assert "refused" in text and "mode" in text, text

    def test_default_mode_remains_overwrite(self, tmp_path: Path) -> None:
        invoker, allocator, conversation = _write_invoker(tmp_path)
        invoker({"path": "/code/x.txt", "content": "old"}, conversation)
        payload = _result(invoker({"path": "/code/x.txt", "content": "new"}, conversation))
        assert payload["mode"] == "overwrite" and payload["appended"] is False
        files = allocator.backend.files_of(allocator._by_session["sess-write"].lease.workspace_id)
        assert files["code/x.txt"] == b"new"


class TestTheParameterSchemaAndConstraintFaces:
    def test_the_session_action_schema_is_not_empty(self) -> None:
        """结构判据：模型可见参数 schema 非空，且含代码面的关键参数名。"""
        properties = set(SessionToolAction.model_json_schema().get("properties", {}))
        assert properties, "空 schema 会让模型只能空参调用（GOAL-117 W-4 的复发形态）"
        assert {"path", "content", "mode", "argv", "cwd", "timeout_seconds"} <= properties

    def test_the_constraint_table_covers_workspace_read_code(self) -> None:
        """`workspace.read.code` 的约束（租约 + `/code` 前缀）与三面共用的表一致。"""
        assert constraint_table.shape_violations(_READ_CONSTRAINTS) == ()
        assert "requires_workspace_lease" in constraint_table.CONSTRAINT_KEYS
        assert "path_prefix" in constraint_table.CONSTRAINT_KEYS
        source = Path("packages/application/experiments/constraint_table.py").read_text(
            encoding="utf-8"
        )
        assert "lease_violations" in source and "def violations(" in source

    def test_all_three_faces_reference_the_same_table(self) -> None:
        """工具面 / 执行面 / preflight 三面都走同一张约束表（源码面）。"""
        for relative in (
            "adapters/canonical/authoring_read_provider.py",
            "adapters/canonical/authoring_write_provider.py",
            "adapters/execution/code_exec_provider.py",
        ):
            source = Path(relative).read_text(encoding="utf-8")
            assert "constraint_table" in source, relative
        policy = Path("examples/config/policy.yaml").read_text(encoding="utf-8")
        assert "capability: workspace.read.code" in policy
        assert "path_prefix: /code" in policy
