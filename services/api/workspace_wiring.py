"""会话工作区租约的**产品装配面**（GOAL-20261201-120 EC-01）。

两个组合根（SQLite / PG）必须拿**同一份**决策：租约后端落在哪个根目录、TTL 多长、
写入工具用什么上限。本模块是那条决策的唯一落点（`composition.py` 与
`pg_composition.py` 都贴着 450 行硬上限，装配代码不往它们里塞）。

**根目录**：`data/session-workspaces`（已 gitignore 的运行时目录，与既有会话工作区同根；
每个会话一个 `session-<uuid4>` 子目录，不自动回收）。

**容器部署时的根（GOAL-20261214-125 EC-04b）**：镜像的根文件系统是 `read_only: true`，
`data/` 在只读层上 ⇒ 工作区创建必失败（`EROFS`），`workspace.write.code` 在容器里必拒。
自托管 compose 因此挂一个卷，并把 `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT` 指到卷内；本模块
读**同名**变量作为会话工作区的根 —— 一个变量决定两处（会话写的根 + 快照读的根），
否则页面上的快照永远对不上写面。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from adapters.canonical.authoring_read_provider import AuthoringReadProvider
from adapters.canonical.authoring_write_provider import AuthoringWriteProvider
from adapters.workspace.file_backend import FileWorkspaceBackend
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator

#: 会话工作区根（与 `adapters/openhands/workspace_adapter._DEFAULT_WORKSPACE_ROOT` 同根）。
DEFAULT_SESSION_WORKSPACE_ROOT = Path("data") / "session-workspaces"
#: 部署时覆盖会话根与快照根的**同一个**变量（代码读的变量名，逐字）。
WORKSPACE_ROOT_ENV = "RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT"

#: 兼容既有引用（`__all__` 与文档）：缺省根的字面值。
SESSION_WORKSPACE_ROOT = DEFAULT_SESSION_WORKSPACE_ROOT


def session_workspace_root(settings: Any = None) -> Path:
    """会话工作区的根：显式设置 > 环境（与快照根同名）> 仓库内缺省。

    显式设置先于环境是既有分层（`ApiSettings.workspace_snapshot_root` 已由
    `settings.from_env()` 从同名变量解析）；再读一次环境是为了让**未走 settings** 的
    组合根（测试/脚本）对同一个变量也生效 —— 两处取值不可能分叉。
    """
    explicit = getattr(settings, "workspace_snapshot_root", None)
    if isinstance(explicit, str) and explicit.strip():
        return Path(explicit.strip())
    from_env = os.environ.get(WORKSPACE_ROOT_ENV, "").strip()
    return Path(from_env) if from_env else DEFAULT_SESSION_WORKSPACE_ROOT


def session_workspace_allocator(settings: Any) -> SessionWorkspaceAllocator:
    """本装配的租约分配面（backend 的 TTL 跟任务租约同一档，缺省 300s → 组合根可调大）。"""
    ttl = int(getattr(settings, "workflow_lease_ttl_seconds", 300) or 300)
    root = session_workspace_root(settings)
    backend = FileWorkspaceBackend(root, lease_ttl_seconds=ttl)
    return SessionWorkspaceAllocator(backend, root=root)


def snapshot_reader(effective: Any) -> Any:
    """工作区快照读取器：仅显式配置根目录时构建（未配置 → None → 端点 503）。"""
    if not getattr(effective, "workspace_snapshot_root", None):
        return None
    from adapters.workspace.snapshot_reader import FileSnapshotReader

    return FileSnapshotReader(effective.workspace_snapshot_root)


def authoring_write_provider(allocator: SessionWorkspaceAllocator, artifacts: Any) -> Any:
    """`workspace.write.code` 的执行面（与租约分配面共用同一个 backend 实例）。"""
    return AuthoringWriteProvider(allocator, artifacts)


def workspace_code_read_provider(allocator: SessionWorkspaceAllocator, artifacts: Any) -> Any:
    """`workspace.read.code` 的执行面（与写面共用同一个租约分配面/后端）。"""
    return AuthoringReadProvider(allocator, artifacts)


def code_exec_provider(
    allocator: SessionWorkspaceAllocator,
    artifacts: Any,
    *,
    run_state_reader: Any = None,
) -> Any:
    """`code.execute` 的执行面（argv-only；**惰性**连接 Docker：装配期零连接）。

    镜像与实验缝同一个沙箱镜像（`DEFAULT_EXPERIMENT_IMAGE`）：执行面只有一份镜像决策，
    否则「实验跑的镜像」与「模型跑代码的镜像」会分叉。
    """
    from adapters.execution.code_exec_provider import CodeExecProvider
    from services.api.executor_wiring import DEFAULT_EXPERIMENT_IMAGE

    def _backend() -> Any:
        from adapters.execution.docker_backend import DockerExecutionBackend

        return DockerExecutionBackend(image=DEFAULT_EXPERIMENT_IMAGE)

    return CodeExecProvider(
        allocator,
        artifacts,
        backend_factory=_backend,
        run_state_reader=run_state_reader,
    )


__all__ = [
    "DEFAULT_SESSION_WORKSPACE_ROOT",
    "SESSION_WORKSPACE_ROOT",
    "WORKSPACE_ROOT_ENV",
    "authoring_write_provider",
    "code_exec_provider",
    "session_workspace_allocator",
    "session_workspace_root",
    "snapshot_reader",
    "workspace_code_read_provider",
]
