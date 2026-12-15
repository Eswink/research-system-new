"""WorkspaceBackend Port：工作区生命周期（ADR-0006、WORKSPACE_RUNTIME.md）。

职责：工作区创建、Lease 获取/续期/释放、快照/恢复/合并；无 Lease 不得
写入（ADR-0006）。非职责：不执行命令（ExecutionBackend）；不管理工作区
内容的领域语义（domain Workspace/WorkspaceLease）。

M5 决策 D2：同步语义；Lease 过期与续期语义由实现保证，Fake 提供
deterministic 时钟（可注入 now）。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from packages.domain.workspace import (
    Workspace,
    WorkspaceLease,
    WorkspaceSnapshot,
)


@runtime_checkable
class WorkspaceBackend(Protocol):
    """工作区与 Lease 生命周期。"""

    def create_workspace(self, workspace: Workspace) -> None: ...

    def acquire_lease(self, workspace: Workspace, agent_session_id: str) -> WorkspaceLease: ...

    def renew_lease(self, lease: WorkspaceLease) -> WorkspaceLease: ...

    def release_lease(self, lease: WorkspaceLease) -> None: ...

    def snapshot(self, lease: WorkspaceLease) -> WorkspaceSnapshot: ...

    def restore(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> None: ...

    def merge(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> None: ...

    def write_file(self, lease: WorkspaceLease, relative_path: str, content: bytes) -> str:
        """在**活动租约**的工作区里写一个文件，返回内容摘要 `sha256:<hex>`。

        GOAL-20261201-120 EC-01（ADR-0006「无 Lease 不得写入」的端口面）：此前本 Port
        只有生命周期、没有写操作，`Workspace.write_scopes` 只被复制到租约而从不执行。
        契约与实现同 side 的三条硬约束：

        - **租约必须是活动的**（未持有/已过期 ⇒ 点名拒绝，不静默创建）；
        - **路径必须是工作区内的相对路径**（绝对路径、`..` 越界、符号链接逃逸 ⇒ 拒绝）；
        - 内容按字节写入，父目录按需创建；返回的 digest 由**内容**计算（可核对）。

        调用方仍负责策略与大小上限（工具面在调用前判定）；本方法只回答「能不能写、
        写到哪、写进去的摘要是什么」。
        """
        ...

    def read_file(self, lease: WorkspaceLease, relative_path: str) -> bytes:
        """在**活动租约**的工作区里读一个文件（GOAL-20261215-127 EC-08）。

        三条硬约束与 `write_file` 对称：

        - 租约必须是活动的（未持有 / 已过期 ⇒ 点名拒绝）；
        - 路径必须是工作区内的相对路径（绝对路径 / `..` / 盘符 ⇒ 点名拒绝）；
        - 路径上任何 symlink 组件或目标 symlink ⇒ 点名拒绝（不跟随链接读宿主文件）。

        文件不存在 ⇒ `InvalidInputError`（点名路径）。调用方负责策略与大小上限。
        """
        ...

    def export_bundle(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> bytes:
        """Serialize a snapshot's tree into a portable, canonical bundle (M16).

        The bundle carries only regular files (symlinks rejected) and is
        content-addressed by the caller through ArtifactStore. Remote workers
        materialize it via `import_bundle`; the workspace tree digest is
        re-verified there, so a corrupt/truncated bundle cannot masquerade as
        a valid snapshot.
        """
        ...

    def import_bundle(
        self, workspace_id: str, bundle: bytes, expected_digest: str
    ) -> WorkspaceSnapshot:
        """Materialize a bundle into a workspace and verify its tree digest.

        Rejects traversal / absolute / symlink paths and a tree digest that
        does not equal `expected_digest` (the snapshot digest). Returns the
        verified WorkspaceSnapshot.
        """
        ...

    def close(self) -> None: ...
