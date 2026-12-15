"""FileWorkspaceBackend：WorkspaceBackend Port 的真实文件系统实现（M9）。

职责：工作区目录生命周期（create/lease/renew/release/snapshot/restore/
merge）；无 Lease 不得写入（ADR-0006）。非职责：不执行命令
（ExecutionBackend）。snapshot digest 为真实内容寻址（确定性文件树
digest），可支撑容器挂载与 ReproducibilityAudit；Fake 的 `snap-N` 计数器
语义不在本实现中复刻。

实现细节：
- workspace 目录 = root / <workspace.id>（id 为 UUID 形式，安全路径）；
- snapshot 内容存 root/.snapshots/<digest_hex>/（内容寻址，重复快照跳过拷贝）；
- restore = 清空工作区后复制快照内容；merge = 快照文件覆盖到工作区
  （工作区独有文件保留）；
- lease 以 agent_session_id 为键，过期即拒绝（与 FakeWorkspaceBackend 语义一致）；
- call recording 为 contract suite 要求（tests/contracts registry 断言
  hasattr(instance, "calls")），只记摘要不记内容明文。
"""

from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from packages.application.ports.errors import InvalidInputError, PermanentPortError
from packages.application.ports.workspace_backend import WorkspaceBackend
from packages.domain.core import Timestamp
from packages.domain.enums import FailureCategory
from packages.domain.workspace import (
    Workspace,
    WorkspaceLease,
    WorkspaceSnapshot,
)

_CLOSED_ERROR = PermanentPortError(
    "workspace backend is closed",
    failure_category=FailureCategory.CONFIGURATION,
)

# workspace_id 必须是安全单段名称（禁止路径分隔符/.. /盘符等），
# 目录在 root 下的解析与容器 bind-mount 都依赖这一约束。
_SAFE_WORKSPACE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class _CallRecord:
    """一次调用的可审计摘要（不记录文件内容）。"""

    port: str
    method: str
    index: int
    args_summary: str
    result_summary: str | None = None
    error: str | None = None
    recorded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def workspace_tree_digest(directory: Path) -> str:
    """Deterministic directory content digest (delegates to the bundle codec)."""
    from adapters.workspace.bundle import tree_digest

    return tree_digest(directory)


class FileWorkspaceBackend(WorkspaceBackend):
    """真实目录工作区 + Lease 生命周期 + 内容寻址 snapshot。"""

    def __init__(
        self,
        root: str | Path,
        *,
        lease_ttl_seconds: int = 3600,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._port = "workspace_backend"
        self._calls: list[_CallRecord] = []
        self._closed = False
        self._root = Path(root).resolve()
        self._ttl = timedelta(seconds=lease_ttl_seconds)
        self._now = now
        self._workspaces: dict[str, Workspace] = {}
        self._leases: dict[str, WorkspaceLease] = {}
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def calls(self) -> tuple[_CallRecord, ...]:
        return tuple(self._calls)

    def method_calls(self, method: str) -> int:
        return sum(1 for call in self._calls if call.method == method)

    def workspace_dir(self, lease: WorkspaceLease) -> Path:
        """租约工作区的宿主绝对路径（供 ExecutionSpec.workspace_path 挂载）。

        Port 契约不含此方法；它是 composition root 把容器挂载路径解析器
        注入 experiment use case 时的实现侧能力。
        """
        return self._dir_for(lease.workspace_id)

    def create_workspace(self, workspace: Workspace) -> None:
        self._enter("create_workspace", workspace.id)
        self._dir_for(workspace.id).mkdir(parents=True, exist_ok=True)
        self._workspaces[workspace.id] = workspace
        self._record("create_workspace", workspace.id)

    def acquire_lease(self, workspace: Workspace, agent_session_id: str) -> WorkspaceLease:
        self._enter("acquire_lease", workspace.id)
        if workspace.id not in self._workspaces:
            self._record("acquire_lease", workspace.id, error="InvalidInputError")
            raise InvalidInputError(f"unknown workspace: {workspace.id}")
        lease = WorkspaceLease(
            workspace_id=workspace.id,
            agent_session_id=agent_session_id,
            read_scopes=list(workspace.read_scopes),
            write_scopes=list(workspace.write_scopes),
            expires_at=Timestamp(self._now() + self._ttl),
            heartbeat=Timestamp(self._now()),
        )
        self._leases[lease.agent_session_id] = lease
        self._record("acquire_lease", workspace.id)
        return lease

    def renew_lease(self, lease: WorkspaceLease) -> WorkspaceLease:
        self._enter("renew_lease", lease.agent_session_id)
        current = self._active_lease("renew_lease", lease)
        renewed = WorkspaceLease(
            workspace_id=current.workspace_id,
            agent_session_id=current.agent_session_id,
            base_snapshot=current.base_snapshot,
            read_scopes=list(current.read_scopes),
            write_scopes=list(current.write_scopes),
            network_profile=current.network_profile,
            compute_profile=current.compute_profile,
            expires_at=Timestamp(self._now() + self._ttl),
            heartbeat=Timestamp(self._now()),
        )
        self._leases[renewed.agent_session_id] = renewed
        self._record("renew_lease", lease.agent_session_id)
        return renewed

    def release_lease(self, lease: WorkspaceLease) -> None:
        self._enter("release_lease", lease.agent_session_id)
        self._leases.pop(lease.agent_session_id, None)
        self._record("release_lease", lease.agent_session_id)

    def snapshot(self, lease: WorkspaceLease) -> WorkspaceSnapshot:
        self._enter("snapshot", lease.workspace_id)
        self._active_lease("snapshot", lease)
        source = self._dir_for(lease.workspace_id)
        self._reject_symlinks("snapshot", source)
        digest = workspace_tree_digest(source)
        snapshot_dir = self._snapshots_root() / digest.split(":", 1)[1]
        if not snapshot_dir.exists():
            staged = snapshot_dir.with_name(snapshot_dir.name + ".staging")
            if staged.exists():
                shutil.rmtree(staged)
            shutil.copytree(source, staged)
            staged.replace(snapshot_dir)
        snapshot = WorkspaceSnapshot(
            workspace_id=lease.workspace_id,
            digest=digest,
            created_at=Timestamp(self._now()),
        )
        self._record("snapshot", lease.workspace_id, result=digest)
        return snapshot

    def restore(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> None:
        self._enter("restore", snapshot.digest)
        self._active_lease("restore", lease)
        snapshot_dir = self._require_snapshot("restore", snapshot)
        target = self._dir_for(lease.workspace_id)
        shutil.rmtree(target)
        shutil.copytree(snapshot_dir, target)
        self._record("restore", snapshot.digest)

    def merge(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> None:
        self._enter("merge", snapshot.digest)
        self._active_lease("merge", lease)
        snapshot_dir = self._require_snapshot("merge", snapshot)
        target = self._dir_for(lease.workspace_id)
        for source in sorted(snapshot_dir.rglob("*")):
            if not source.is_file():
                continue
            rel = source.relative_to(snapshot_dir)
            destination = target / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        self._record("merge", snapshot.digest)

    def write_file(self, lease: WorkspaceLease, relative_path: str, content: bytes) -> str:
        """租约内写文件（GOAL-120 EC-01）：活动租约 + 相对路径 + 无符号链接组件。"""
        self._enter("write_file", relative_path)
        self._active_lease("write_file", lease)
        try:
            target = self._write_target(lease, relative_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        except (InvalidInputError, PermanentPortError) as exc:
            self._record("write_file", relative_path, error=type(exc).__name__)
            raise
        digest = "sha256:" + hashlib.sha256(content).hexdigest()
        self._record("write_file", relative_path, result=digest)
        return digest

    def read_file(self, lease: WorkspaceLease, relative_path: str) -> bytes:
        """租约内读文件：活动租约 + 相对路径 + 无符号链接组件（不跟随链接）。"""
        self._enter("read_file", relative_path)
        self._active_lease("read_file", lease)
        try:
            target = self._resolved_workspace_path(lease, relative_path, "read")
            if target.is_symlink():
                raise PermanentPortError(
                    f"symlink component in workspace read path: {relative_path!r}",
                    failure_category=FailureCategory.POLICY_DENIED,
                )
            if not target.is_file():
                raise InvalidInputError(f"workspace file not found: {relative_path!r}")
            content = target.read_bytes()
        except (InvalidInputError, PermanentPortError) as exc:
            self._record("read_file", relative_path, error=type(exc).__name__)
            raise
        self._record("read_file", relative_path, result=str(len(content)))
        return content

    def _write_target(self, lease: WorkspaceLease, relative_path: str) -> Path:
        """把工作区相对路径解析成宿主路径；三条越界一律点名拒绝。"""
        return self._resolved_workspace_path(lease, relative_path, "write")

    def _resolved_workspace_path(
        self, lease: WorkspaceLease, relative_path: str, verb: str
    ) -> Path:
        """把工作区相对路径解析成宿主路径；三条越界一律点名拒绝。"""
        normalized = relative_path.replace("\\", "/").strip()
        if not normalized:
            raise InvalidInputError(f"workspace {verb} path must not be empty")
        candidate = Path(normalized)
        if candidate.is_absolute() or (len(normalized) > 1 and normalized[1] == ":"):
            raise InvalidInputError(f"workspace {verb} path must be relative: {relative_path!r}")
        if ".." in candidate.parts:
            raise InvalidInputError(f"workspace {verb} path escapes upward: {relative_path!r}")
        root = self._dir_for(lease.workspace_id)
        current = root
        for part in candidate.parts:
            current = current / part
            if current.is_symlink():
                raise PermanentPortError(
                    f"symlink component in workspace {verb} path: "
                    f"{current.relative_to(root).as_posix()!r}",
                    failure_category=FailureCategory.POLICY_DENIED,
                )
        resolved = (root / candidate).resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise InvalidInputError(
                f"workspace {verb} path escapes the workspace: {relative_path!r}"
            )
        return resolved

    def close(self) -> None:
        self._closed = True

    def export_bundle(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> bytes:
        from adapters.workspace.bundle import BundleError, bundle_from_directory

        self._enter("export_bundle", snapshot.digest)
        try:
            snapshot_dir = self._require_snapshot("export_bundle", snapshot)
            bundle, _digest = bundle_from_directory(snapshot_dir)
        except BundleError as exc:
            self._record("export_bundle", snapshot.digest, error="BundleError")
            raise InvalidInputError(str(exc)) from exc
        self._record("export_bundle", snapshot.digest, result=f"{len(bundle)}B")
        return bundle

    def import_bundle(
        self, workspace_id: str, bundle: bytes, expected_digest: str
    ) -> WorkspaceSnapshot:
        from adapters.workspace.bundle import BundleError, bundle_to_directory

        self._enter("import_bundle", expected_digest)
        target = self._dir_for(workspace_id)
        try:
            bundle_to_directory(bundle, target, expected_digest)
        except BundleError as exc:
            self._record("import_bundle", expected_digest, error="BundleError")
            raise InvalidInputError(str(exc)) from exc
        snapshot = WorkspaceSnapshot(
            workspace_id=workspace_id, digest=expected_digest, created_at=Timestamp(self._now())
        )
        self._record("import_bundle", expected_digest, result="verified")
        return snapshot

    def _enter(self, method: str, args_summary: str) -> None:
        if self._closed:
            self._record(method, args_summary, error="PermanentPortError")
            raise _CLOSED_ERROR

    def _record(
        self,
        method: str,
        args_summary: str,
        *,
        result: str | None = None,
        error: str | None = None,
    ) -> None:
        self._calls.append(
            _CallRecord(
                port=self._port,
                method=method,
                index=len(self._calls),
                args_summary=args_summary,
                result_summary=result,
                error=error,
            )
        )

    def _active_lease(self, method: str, lease: WorkspaceLease) -> WorkspaceLease:
        stored = self._leases.get(lease.agent_session_id)
        if stored is None:
            self._record(method, lease.agent_session_id, error="InvalidInputError")
            raise InvalidInputError(f"no active lease for session {lease.agent_session_id}")
        if stored.expires_at is not None and stored.expires_at.value < self._now():
            self._record(method, lease.agent_session_id, error="InvalidInputError")
            raise InvalidInputError(f"lease expired for session {lease.agent_session_id}")
        return stored

    def _dir_for(self, workspace_id: str) -> Path:
        if not _SAFE_WORKSPACE_ID.fullmatch(workspace_id):
            raise InvalidInputError(
                f"unsafe workspace id {workspace_id!r}: must match "
                f"[A-Za-z0-9][A-Za-z0-9._-]{{0,63}}"
            )
        directory = (self._root / workspace_id).resolve()
        if not directory.is_relative_to(self._root.resolve()):
            raise InvalidInputError(f"workspace id escapes root: {workspace_id!r}")
        return directory

    def _snapshots_root(self) -> Path:
        return self._root / ".snapshots"

    def _reject_symlinks(self, method: str, directory: Path) -> None:
        """拒绝工作区内任何 symlink：跟随链接会泄露工作区外宿主文件。"""
        for path in directory.rglob("*"):
            if path.is_symlink():
                self._record(method, "symlink rejected", error="PermanentPortError")
                raise PermanentPortError(
                    f"symlink in workspace is not permitted: "
                    f"{path.relative_to(directory).as_posix()!r}",
                    failure_category=FailureCategory.POLICY_DENIED,
                )

    def _require_snapshot(self, method: str, snapshot: WorkspaceSnapshot) -> Path:
        if not snapshot.digest.startswith("sha256:"):
            self._record(method, snapshot.digest, error="InvalidInputError")
            raise InvalidInputError(f"unknown snapshot digest: {snapshot.digest}")
        snapshot_dir = self._snapshots_root() / snapshot.digest.split(":", 1)[1]
        if not snapshot_dir.exists():
            self._record(method, snapshot.digest, error="InvalidInputError")
            raise InvalidInputError(f"unknown snapshot digest: {snapshot.digest}")
        return snapshot_dir
