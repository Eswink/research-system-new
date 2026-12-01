"""会话工作区租约的**产品装配面**（GOAL-20261201-120 EC-01）。

两个组合根（SQLite / PG）必须拿**同一份**决策：租约后端落在哪个根目录、TTL 多长、
写入工具用什么上限。本模块是那条决策的唯一落点（`composition.py` 与
`pg_composition.py` 都贴着 450 行硬上限，装配代码不往它们里塞）。

**根目录**：`data/session-workspaces`（已 gitignore 的运行时目录，与既有会话工作区同根；
每个会话一个 `session-<uuid4>` 子目录，不自动回收）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from adapters.canonical.authoring_write_provider import AuthoringWriteProvider
from adapters.workspace.file_backend import FileWorkspaceBackend
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator

#: 会话工作区根（与 `adapters/openhands/workspace_adapter._DEFAULT_WORKSPACE_ROOT` 同根）。
SESSION_WORKSPACE_ROOT = Path("data") / "session-workspaces"


def session_workspace_allocator(settings: Any) -> SessionWorkspaceAllocator:
    """本装配的租约分配面（backend 的 TTL 跟任务租约同一档，缺省 300s → 组合根可调大）。"""
    ttl = int(getattr(settings, "workflow_lease_ttl_seconds", 300) or 300)
    backend = FileWorkspaceBackend(SESSION_WORKSPACE_ROOT, lease_ttl_seconds=ttl)
    return SessionWorkspaceAllocator(backend, root=SESSION_WORKSPACE_ROOT)


def snapshot_reader(effective: Any) -> Any:
    """工作区快照读取器：仅显式配置根目录时构建（未配置 → None → 端点 503）。"""
    if not getattr(effective, "workspace_snapshot_root", None):
        return None
    from adapters.workspace.snapshot_reader import FileSnapshotReader

    return FileSnapshotReader(effective.workspace_snapshot_root)


def authoring_write_provider(allocator: SessionWorkspaceAllocator, artifacts: Any) -> Any:
    """`workspace.write.code` 的执行面（与租约分配面共用同一个 backend 实例）。"""
    return AuthoringWriteProvider(allocator, artifacts)


def code_exec_provider(allocator: SessionWorkspaceAllocator, artifacts: Any) -> Any:
    """`code.execute` 的执行面（argv-only；**惰性**连接 Docker：装配期零连接）。

    镜像与实验缝同一个沙箱镜像（`DEFAULT_EXPERIMENT_IMAGE`）：执行面只有一份镜像决策，
    否则「实验跑的镜像」与「模型跑代码的镜像」会分叉。
    """
    from adapters.execution.code_exec_provider import CodeExecProvider
    from services.api.executor_wiring import DEFAULT_EXPERIMENT_IMAGE

    def _backend() -> Any:
        from adapters.execution.docker_backend import DockerExecutionBackend

        return DockerExecutionBackend(image=DEFAULT_EXPERIMENT_IMAGE)

    return CodeExecProvider(allocator, artifacts, backend_factory=_backend)


__all__ = [
    "SESSION_WORKSPACE_ROOT",
    "authoring_write_provider",
    "code_exec_provider",
    "session_workspace_allocator",
    "snapshot_reader",
]
