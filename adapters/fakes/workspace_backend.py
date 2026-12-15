"""FakeWorkspaceBackend：工作区 + Lease 生命周期（deterministic 时钟）。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from adapters.fakes.base import FakeBase
from packages.application.ports.errors import InvalidInputError
from packages.domain.core import Timestamp
from packages.domain.workspace import (
    Workspace,
    WorkspaceLease,
    WorkspaceSnapshot,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class FakeWorkspaceBackend(FakeBase):
    """create/lease/snapshot/restore/merge；Lease 过期后操作被拒绝。"""

    def __init__(
        self,
        *,
        lease_ttl_seconds: int = 3600,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        super().__init__("workspace_backend")
        self._ttl = timedelta(seconds=lease_ttl_seconds)
        self._now = now
        self._workspaces: dict[str, Workspace] = {}
        self._leases: dict[str, WorkspaceLease] = {}
        self._snapshots: dict[str, WorkspaceSnapshot] = {}
        self._bundles: dict[str, bytes] = {}
        self._bundle_contents: dict[str, dict[str, bytes]] = {}
        self._files: dict[str, dict[str, bytes]] = {}
        self._snapshot_counter = 0

    def create_workspace(self, workspace: Workspace) -> None:
        self._enter("create_workspace", workspace.id)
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

    def _active_lease(self, method: str, lease: WorkspaceLease) -> WorkspaceLease:
        stored = self._leases.get(lease.agent_session_id)
        if stored is None:
            self._record(method, lease.agent_session_id, error="InvalidInputError")
            raise InvalidInputError(f"no active lease for session {lease.agent_session_id}")
        if stored.expires_at is not None and stored.expires_at.value < self._now():
            self._record(method, lease.agent_session_id, error="InvalidInputError")
            raise InvalidInputError(f"lease expired for session {lease.agent_session_id}")
        return stored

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

    def _new_snapshot(self, lease: WorkspaceLease, digest: str) -> WorkspaceSnapshot:
        self._snapshot_counter += 1
        return WorkspaceSnapshot(
            workspace_id=lease.workspace_id,
            digest=digest,
            created_at=Timestamp(self._now()),
        )

    def snapshot(self, lease: WorkspaceLease) -> WorkspaceSnapshot:
        self._enter("snapshot", lease.workspace_id)
        self._active_lease("snapshot", lease)
        snapshot = self._new_snapshot(lease, f"snap-{self._snapshot_counter}")
        self._snapshots[snapshot.digest] = snapshot
        self._record("snapshot", lease.workspace_id, result=snapshot.digest)
        return snapshot

    def restore(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> None:
        self._enter("restore", snapshot.digest)
        self._active_lease("restore", lease)
        if snapshot.digest not in self._snapshots:
            self._record("restore", snapshot.digest, error="InvalidInputError")
            raise InvalidInputError(f"unknown snapshot digest: {snapshot.digest}")
        self._record("restore", snapshot.digest)

    def merge(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> None:
        self._enter("merge", snapshot.digest)
        self._active_lease("merge", lease)
        if snapshot.digest not in self._snapshots:
            self._record("merge", snapshot.digest, error="InvalidInputError")
            raise InvalidInputError(f"unknown snapshot digest: {snapshot.digest}")
        self._record("merge", snapshot.digest)

    def write_file(self, lease: WorkspaceLease, relative_path: str, content: bytes) -> str:
        """租约内写文件（GOAL-120 EC-01）：与 FileWorkspaceBackend 同语义的确定性替身。"""
        import hashlib
        from pathlib import Path

        self._enter("write_file", relative_path)
        self._active_lease("write_file", lease)
        normalized = relative_path.replace("\\", "/").strip()
        candidate = Path(normalized)
        drive_absolute = len(normalized) > 1 and normalized[1] == ":"
        if not normalized or candidate.is_absolute() or drive_absolute:
            self._record("write_file", relative_path, error="InvalidInputError")
            raise InvalidInputError(f"workspace write path must be relative: {relative_path!r}")
        if ".." in candidate.parts:
            self._record("write_file", relative_path, error="InvalidInputError")
            raise InvalidInputError(f"workspace write path escapes upward: {relative_path!r}")
        self._files.setdefault(lease.workspace_id, {})[normalized] = content
        digest = "sha256:" + hashlib.sha256(content).hexdigest()
        self._record("write_file", relative_path, result=digest)
        return digest

    def read_file(self, lease: WorkspaceLease, relative_path: str) -> bytes:
        """租约内读文件（与 `FileWorkspaceBackend.read_file` 同语义的替身）。"""
        from pathlib import Path

        self._enter("read_file", relative_path)
        self._active_lease("read_file", lease)
        normalized = relative_path.replace("\\", "/").strip()
        candidate = Path(normalized)
        drive_absolute = len(normalized) > 1 and normalized[1] == ":"
        if not normalized or candidate.is_absolute() or drive_absolute:
            self._record("read_file", relative_path, error="InvalidInputError")
            raise InvalidInputError(f"workspace read path must be relative: {relative_path!r}")
        if ".." in candidate.parts:
            self._record("read_file", relative_path, error="InvalidInputError")
            raise InvalidInputError(f"workspace read path escapes upward: {relative_path!r}")
        files = self._files.get(lease.workspace_id, {})
        if normalized not in files:
            self._record("read_file", relative_path, error="InvalidInputError")
            raise InvalidInputError(f"workspace file not found: {relative_path!r}")
        content = files[normalized]
        self._record("read_file", relative_path, result=str(len(content)))
        return content

    def files_of(self, workspace_id: str) -> dict[str, bytes]:
        """判据侧读取面：本工作区已写入的文件（不在 Port 契约内）。"""
        return dict(self._files.get(workspace_id, {}))

    def export_bundle(self, lease: WorkspaceLease, snapshot: WorkspaceSnapshot) -> bytes:
        from adapters.workspace.bundle import encode_bundle

        self._enter("export_bundle", snapshot.digest)
        self._active_lease("export_bundle", lease)
        if snapshot.digest not in self._snapshots:
            self._record("export_bundle", snapshot.digest, error="InvalidInputError")
            raise InvalidInputError(f"unknown snapshot digest: {snapshot.digest}")
        # Fake snapshots carry no real tree; export a canonical empty bundle
        # so the roundtrip contract (import verifies the digest) still holds.
        bundle = encode_bundle(self._bundle_contents.get(snapshot.digest, {}))
        self._bundles[snapshot.digest] = bundle
        self._record("export_bundle", snapshot.digest, result=f"{len(bundle)}B")
        return bundle

    def import_bundle(
        self, workspace_id: str, bundle: bytes, expected_digest: str
    ) -> WorkspaceSnapshot:
        from adapters.workspace.bundle import BundleError, decode_bundle

        self._enter("import_bundle", expected_digest)
        try:
            decode_bundle(bundle)  # validates paths + per-entry digests
        except BundleError as exc:
            self._record("import_bundle", expected_digest, error="BundleError")
            raise InvalidInputError(str(exc)) from exc
        if expected_digest not in self._snapshots:
            self._record("import_bundle", expected_digest, error="InvalidInputError")
            raise InvalidInputError(f"unknown snapshot digest: {expected_digest}")
        snapshot = WorkspaceSnapshot(
            workspace_id=workspace_id, digest=expected_digest, created_at=Timestamp(self._now())
        )
        self._snapshots[expected_digest] = snapshot
        self._record("import_bundle", expected_digest, result="verified")
        return snapshot
