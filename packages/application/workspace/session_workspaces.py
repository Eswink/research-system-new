"""会话工作区与租约的分配面（GOAL-20261201-120 EC-01 的「租约事实先接通」）。

**它补哪一格**（建档实测）：`AgentSessionSpec.workspace_lease` 从未被填充，
`adapters/openhands/workspace_adapter.build_local_workspace` 也忽略租约参数 ⇒
「会话持有租约」这条事实在运行期不存在；而写入工具的第一条硬约束就是
「无 Lease 不得写入」（ADR-0006）。本模块把租约变成**会话装配期的真实事实**：

- `acquire()`：为一次会话创建一个独立工作区并从 `WorkspaceBackend` 取租约；
- 会话装配（`SessionBuilder`）在建工作区时把 `(session_id, lease, root)` 登记进来；
- 写入/执行工具按**会话 id 或工作区根**查到自己的租约与根目录 —— 查不到 ⇒ 点名拒绝
  （不静默新建，否则「无租约」永远不可能被观测到）。

**目录布局**：`<root>/<workspace_id>`，`workspace_id = "session-<uuid4>"`，满足
`FileWorkspaceBackend` 的单段安全名约束；会话工作区**不自动回收**（与既有
`data/session-workspaces/<session_id>` 的事实同形，根目录已在 .gitignore 里）。

**边界**：不判定策略（那是 PolicyEvaluator）；不发明默认值（TTL / 根目录由组合根给）；
不把租约泄漏到 domain（`WorkspaceLease` 是既有域对象）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from packages.application.ports.workspace_backend import WorkspaceBackend
from packages.domain.workspace import Workspace, WorkspaceLease

#: 会话工作区的写作用域（与 `policy.yaml` 的 `workspace.write.code` 前缀同源）。
SESSION_WRITE_SCOPES: tuple[str, ...] = ("code",)


@dataclass(frozen=True, slots=True)
class SessionWorkspace:
    """一次会话的**租约 + 根目录**（工具面与装配面共用的那两条事实）。"""

    lease: WorkspaceLease
    root: str


@dataclass
class SessionWorkspaceAllocator:
    """按会话分配独立工作区租约，并维护「会话 → 租约」登记面。"""

    backend: WorkspaceBackend
    root: Path
    _by_session: dict[str, SessionWorkspace] = field(default_factory=dict, repr=False)
    _by_root: dict[str, SessionWorkspace] = field(default_factory=dict, repr=False)

    def acquire(self, agent_session_id: str) -> SessionWorkspace:
        """创建一个会话工作区并取得租约（同一 `agent_session_id` 复用已登记的那份）。"""
        existing = self._by_session.get(agent_session_id)
        if existing is not None:
            return existing
        workspace_id = f"session-{uuid4().hex}"
        workspace = Workspace(
            id=workspace_id,
            name=f"session workspace {agent_session_id}",
            write_scopes=list(SESSION_WRITE_SCOPES),
        )
        self.backend.create_workspace(workspace)
        lease = self.backend.acquire_lease(workspace, agent_session_id)
        return self.bind(agent_session_id=agent_session_id, lease=lease, root=None)

    def bind(
        self,
        *,
        agent_session_id: str,
        lease: WorkspaceLease,
        root: str | None,
    ) -> SessionWorkspace:
        """登记一次会话的租约；`root` 缺省由工作区 id 推出（与 backend 同一布局）。"""
        resolved_root = (
            str(Path(root).resolve())
            if root is not None
            else str((self.root / lease.workspace_id).resolve())
        )
        entry = SessionWorkspace(lease=lease, root=resolved_root)
        self._by_session[agent_session_id] = entry
        self._by_root[resolved_root] = entry
        return entry

    def bind_runtime_session(
        self,
        *,
        session_id: str,
        lease: WorkspaceLease | None,
        root: str | None,
    ) -> None:
        """会话装配面（`SessionBuilder`）登记：`lease` 缺席 ⇒ 不登记（工具将点名拒）。"""
        if lease is None:
            return
        self.bind(agent_session_id=session_id, lease=lease, root=root)

    def for_session(self, session_id: str | None) -> SessionWorkspace | None:
        if not session_id:
            return None
        return self._by_session.get(session_id)

    def root_for(self, lease: WorkspaceLease) -> str:
        """租约工作区在宿主上的根目录（与 `FileWorkspaceBackend` 的布局同源）。"""
        return str((self.root / lease.workspace_id).resolve())

    def for_root(self, root: str | None) -> SessionWorkspace | None:
        if not root:
            return None
        return self._by_root.get(str(Path(root).resolve()))

    def release(self, agent_session_id: str) -> None:
        """释放租约并移除登记（保留保留面：工作区目录不回收）。"""
        entry = self._by_session.pop(agent_session_id, None)
        if entry is None:
            return
        self._by_root.pop(entry.root, None)
        self.backend.release_lease(entry.lease)

    def revoke(self, lease: WorkspaceLease) -> bool:
        """按**租约对象**撤销并移除登记（GOAL-20261215-127 EC-10 在途打断）。

        与 `release(agent_session_id)` 同一清理语义，但身份取租约本身：运行时会话按
        `session_id` 登记，而编排解析按 idempotency key 取得租约 —— 只有租约对象在两面
        都相同。撤销后该会话的读写/执行工具按「无活动租约」点名拒绝（不静默重建）。
        返回是否真的撤销了一份登记（不存在 ⇒ `False`，幂等）。
        """
        keys = [
            key
            for key, entry in self._by_session.items()
            if entry.lease.workspace_id == lease.workspace_id
            and entry.lease.agent_session_id == lease.agent_session_id
        ]
        if not keys:
            return False
        for key in keys:
            entry = self._by_session.pop(key)
            self._by_root.pop(entry.root, None)
            try:
                self.backend.release_lease(entry.lease)
            except Exception:  # noqa: BLE001 - 撤销已不可用后端时仍移除本地登记（幂等）
                pass
        return True


__all__ = ["SESSION_WRITE_SCOPES", "SessionWorkspace", "SessionWorkspaceAllocator"]
