"""GOAL-120 EC-01：会话写工具 `workspace.write.code`（租约 + 前缀 + 上限 + 符号链接）。

**受判面是产品链**：`make_tool_invoker`（与生产会话工具同一条调用桥）→ `execute_tool_call`
（策略门）→ `AuthoringWriteProvider` → `WorkspaceBackend.write_file`。不直接调 provider 的
私有函数 —— 要证的是「模型调用这个工具时会发生什么」。

**六条**（每条都是 EC 的 verify 项）：

1. 写 `/code/...` 成功，结果回 `digest` + `size_bytes`（内容不进上下文）；
2. `../x` 点名拒；
3. `/etc/x`（策略前缀外）点名拒；
4. 指向工作区外的符号链接点名拒；
5. 超 256 KiB 点名拒；
6. **无租约**点名拒（工具从不静默创建租约）。

**约束来源**：策略 `ALLOW_WITH_CONSTRAINTS` 声明的 `requires_workspace_lease` /
`path_prefix` 经 `execute_tool_call` 进 `ToolExecutionContext`（此前被静默丢弃）。
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from adapters.canonical.authoring_write_provider import DEFAULT_MAX_BYTES, AuthoringWriteProvider
from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.workspace_backend import FakeWorkspaceBackend
from adapters.openhands.session_tool_invocation import SessionToolSpec, make_tool_invoker
from adapters.workspace.file_backend import FileWorkspaceBackend
from packages.application.ports.errors import PermanentPortError
from packages.application.ports.policy_evaluator import PolicyEvaluation, PolicyRequest
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator
from packages.domain.enums import EffectClass, PolicyDecision, ProviderType, TrustLevel
from packages.domain.tools import ToolProviderSpec

_SPEC = ToolProviderSpec(
    id="authoring_write",
    kind=ProviderType.NATIVE,
    trust_level=TrustLevel.BUILT_IN,
    capabilities=["workspace.write.code"],
    effect_class=EffectClass.EXECUTE,
)

_WRITE_CONSTRAINTS: dict[str, object] = {
    "requires_workspace_lease": True,
    "path_prefix": "/code",
}


class _Policy:
    """固定的 `ALLOW_WITH_CONSTRAINTS` 求值器（约束就是 `policy.yaml` 里那两键）。"""

    def __init__(self, constraints: dict[str, object] | None = None) -> None:
        self._constraints = _WRITE_CONSTRAINTS if constraints is None else constraints

    def evaluate(self, request: PolicyRequest) -> PolicyEvaluation:
        return PolicyEvaluation(
            decision=PolicyDecision.ALLOW_WITH_CONSTRAINTS,
            constraints=dict(self._constraints),
        )


def _fixture(
    tmp_path: Path, *, with_lease: bool = True, real_backend: bool = False
) -> tuple[Any, Any, Any]:
    """(invoker, allocator, conversation)；`with_lease=False` ⇒ 会话未登记租约。

    `real_backend=True` ⇒ 用 `FileWorkspaceBackend`（符号链接守卫在文件后端里；
    内存替身没有文件系统，无法承载那条反证）。
    """
    store = FakeArtifactStore()
    backend = FileWorkspaceBackend(tmp_path / "ws") if real_backend else FakeWorkspaceBackend()
    allocator = SessionWorkspaceAllocator(backend, root=tmp_path / "ws")
    entry = allocator.acquire("agent-session-1")
    if with_lease:
        allocator.bind_runtime_session(session_id="sess-1", lease=entry.lease, root=entry.root)
    provider = AuthoringWriteProvider(allocator, store)
    invoker = make_tool_invoker(
        SessionToolSpec(
            provider_id="authoring_write",
            tool_id="workspace_write",
            capability="workspace.write.code",
        ),
        providers={"authoring_write": provider},
        provider_specs={"authoring_write": _SPEC},
        artifacts=store,
        policy=_Policy(),
        actor="agent:writer",
    )
    conversation = SimpleNamespace(id="sess-1", workspace=SimpleNamespace(working_dir=entry.root))
    return invoker, allocator, conversation


def _lease_of(allocator: Any) -> Any:
    return allocator._by_session["sess-1"].lease  # noqa: SLF001 - 判据侧读取登记事实


def _result(text: str) -> dict[str, Any]:
    from typing import cast

    return cast("dict[str, Any]", json.loads(text))


def _refusal(invoker: Any, arguments: dict[str, object], conversation: Any) -> str:
    """调用并取**点名拒绝**的判词（桥抛 PermanentPortError；SDK executor 转成错误 observation）。"""
    with pytest.raises(PermanentPortError) as excinfo:
        invoker(arguments, conversation)
    return str(excinfo.value)


def test_writing_under_the_code_prefix_succeeds(tmp_path: Path) -> None:
    invoker, allocator, conversation = _fixture(tmp_path)
    text = invoker({"path": "/code/probe.py", "content": "print('ok')\n"}, conversation)
    payload = _result(text)
    assert payload["path"] == "/code/probe.py"
    assert payload["size_bytes"] == len("print('ok')\n")
    assert str(payload["digest"]).startswith("sha256:")
    files = allocator.backend.files_of(_lease_of(allocator).workspace_id)
    assert files["code/probe.py"] == b"print('ok')\n"


def test_a_parent_traversal_is_refused_by_name(tmp_path: Path) -> None:
    invoker, _allocator, conversation = _fixture(tmp_path)
    text = _refusal(invoker, {"path": "/code/../escape.py", "content": "x"}, conversation)
    assert "refused" in text and "escapes upward" in text, text


def test_a_path_outside_the_policy_prefix_is_refused(tmp_path: Path) -> None:
    invoker, _allocator, conversation = _fixture(tmp_path)
    text = _refusal(invoker, {"path": "/etc/passwd", "content": "x"}, conversation)
    assert "refused" in text and "/etc/passwd" in text, text


def test_a_symlink_component_is_refused(tmp_path: Path, monkeypatch: Any) -> None:
    """路径上出现符号链接组件 ⇒ 点名拒（不跟随链接写出工作区）。

    平台细节：Windows 未开开发者模式时**创建** symlink 会 `OSError`。那种环境下用
    「确定性替身」验证**同一个守卫**（`Path.is_symlink` 对该组件为真）——不放宽判据、
    不 skip：守卫本身在两种环境下都被执行到。
    """
    invoker, allocator, conversation = _fixture(tmp_path, real_backend=True)
    entry = allocator._by_session["sess-1"]  # noqa: SLF001 - 判据侧准备路径
    link = Path(entry.root) / "code" / "link"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        monkeypatch.setattr(Path, "is_symlink", lambda self: str(self).endswith("link"))
    text = _refusal(invoker, {"path": "/code/link/outside.txt", "content": "evil"}, conversation)
    assert "refused" in text and "symlink" in text, text


def test_oversized_content_is_refused(tmp_path: Path) -> None:
    invoker, _allocator, conversation = _fixture(tmp_path)
    text = _refusal(
        invoker, {"path": "/code/big.py", "content": "x" * (DEFAULT_MAX_BYTES + 1)}, conversation
    )
    assert "refused" in text and "write limit" in text, text


def test_without_a_lease_the_write_is_refused(tmp_path: Path) -> None:
    invoker, _allocator, _conversation = _fixture(tmp_path, with_lease=False)
    text = _refusal(invoker, {"path": "/code/probe.py", "content": "x"}, None)
    assert "refused" in text and "lease" in text, text


def test_a_tighter_policy_prefix_is_honoured(tmp_path: Path) -> None:
    """策略把前缀收紧到 `/code/out` ⇒ `/code/probe.py` 在策略面就被拒。"""
    store = FakeArtifactStore()
    allocator = SessionWorkspaceAllocator(FakeWorkspaceBackend(), root=tmp_path / "ws")
    entry = allocator.acquire("agent-session-1")
    allocator.bind_runtime_session(session_id="sess-1", lease=entry.lease, root=entry.root)
    invoker = make_tool_invoker(
        SessionToolSpec(
            provider_id="authoring_write",
            tool_id="workspace_write",
            capability="workspace.write.code",
        ),
        providers={"authoring_write": AuthoringWriteProvider(allocator, store)},
        provider_specs={"authoring_write": _SPEC},
        artifacts=store,
        policy=_Policy({**_WRITE_CONSTRAINTS, "path_prefix": "/code/out"}),
    )
    conversation = SimpleNamespace(id="sess-1", workspace=SimpleNamespace(working_dir=entry.root))
    text = _refusal(invoker, {"path": "/code/probe.py", "content": "x"}, conversation)
    assert "refused" in text and "/code/out" in text, text


def test_the_tool_lists_its_capability_for_the_declared_provider() -> None:
    """声明面：provider 声明了 workspace.write.code ⇒ 工具面承载它（否则不列）。"""
    provider = AuthoringWriteProvider(object(), FakeArtifactStore())
    tools = provider.list_tools(_SPEC)
    assert [tool.capabilities for tool in tools] == [["workspace.write.code"]]
