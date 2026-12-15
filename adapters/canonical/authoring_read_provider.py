"""`workspace.read.code` 的会话工具实现（GOAL-20261215-127 EC-08）。

**它补哪一格**：代码工具面今天只有整文件写（`workspace.write.code`）与 argv 执行
（`code.execute`）；模型**读不回**自己刚写的文件，也读不到工作区 `/code` 下的任何
产物。本模块是读通道：

- **活动租约**：读必须落在一次活动会话租约的工作区里（无租约 ⇒ 点名拒绝）；
- **前缀**：策略的 `path_prefix`（缺省 `/code`）必须在场；`..` / 绝对路径 / 盘符一律
  拒（与写入同一口径）；
- **符号链接**：后端拒绝路径上任何 symlink 组件与目标 symlink（不跟随链接读宿主文件）；
- **大小上限**：默认 256 KiB（策略只能收紧）；超限点名拒绝（不截断冒充「读到了」）。
"""

from __future__ import annotations

from typing import Any

from adapters.canonical.read_surface import read_tool_args, spill_tool_result
from packages.application.experiments.constraint_table import lease_violations, violations
from packages.application.ports.errors import InvalidInputError, PermanentPortError
from packages.application.ports.tool_provider import ToolExecutionContext
from packages.domain.core import Digest
from packages.domain.enums import EndpointHealth, FailureCategory, ProviderType
from packages.domain.tools import (
    ToolCallRecord,
    ToolHealthReport,
    ToolProviderSpec,
    ToolResultRecord,
    ToolSpec,
)

#: provider 侧 tool id → 能力名（工具名/能力名与 `policy.yaml` 同源）。
_TOOL_CAPABILITIES: dict[str, str] = {"workspace_read_code": "workspace.read.code"}

_TOOL_DESCRIPTION = (
    "Read one text file from this session's workspace. `path` must be workspace-relative "
    "under /code (for example /code/probe.py). The read needs a live workspace lease and "
    "refuses symlinks and files over the size limit."
)

#: 默认上限（策略只能收紧，不能放宽）。
DEFAULT_MAX_BYTES = 256 * 1024
DEFAULT_PATH_PREFIX = "/code"


class AuthoringReadProvider:
    """把会话租约里的一个文件读回来；失败一律点名（不静默降级）。"""

    def __init__(
        self,
        allocator: Any,
        artifacts: Any,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        path_prefix: str = DEFAULT_PATH_PREFIX,
    ) -> None:
        self._allocator = allocator
        self._artifacts = artifacts
        self._max_bytes = max_bytes
        self._path_prefix = path_prefix

    def execute(
        self,
        provider: ToolProviderSpec,
        call: ToolCallRecord,
        *,
        context: ToolExecutionContext | None = None,
    ) -> ToolResultRecord:
        if call.tool_id != "workspace_read_code":
            raise InvalidInputError(f"unknown tool id: {call.tool_id}")
        args = read_tool_args(self._artifacts, call)
        path = _doc_path(_text_arg(args, "path"))
        constraints = dict(context.constraints) if context is not None else {}
        prefix = _prefix_of(constraints, self._path_prefix)
        problems = violations(constraints, write_path=path)
        if problems:
            raise _denied(problems[0].describe())
        if not _within_prefix(path, prefix):
            raise _denied(f"read path {path!r} is outside the policy prefix {prefix!r}")
        session = self._session(context)
        try:
            content = self._allocator.backend.read_file(session.lease, path.lstrip("/"))
        except (InvalidInputError, PermanentPortError) as exc:
            raise _denied(str(exc)) from exc
        lease_problems = lease_violations(
            session.lease,
            path=path.lstrip("/"),
            size_bytes=len(content),
            max_bytes=self._max_bytes,
            write_scopes=tuple(session.lease.read_scopes),
        )
        if lease_problems:
            raise _denied(lease_problems[0].describe())
        text = content.decode("utf-8", errors="replace")
        return spill_tool_result(
            self._artifacts,
            call,
            {
                "path": path,
                "digest": str(Digest.of_bytes(content)),
                "size_bytes": len(content),
                "content": text,
            },
            threshold_bytes=1,
        )

    def _session(self, context: ToolExecutionContext | None) -> Any:
        session = None
        if context is not None:
            session = self._allocator.for_root(context.workspace_root)
            if session is None:
                session = self._allocator.for_session(context.session_id)
        if session is None:
            raise _denied(
                "no active workspace lease is held for this session;"
                " the read tool never creates one implicitly"
            )
        return session

    def list_tools(self, provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
        declared = set(provider.capabilities)
        return tuple(
            ToolSpec(
                id=tool_id,
                name=tool_id,
                effect_class=provider.effect_class,
                provider_kind=ProviderType.NATIVE,
                capabilities=[capability] if capability in declared else [],
                description=_TOOL_DESCRIPTION,
            )
            for tool_id, capability in _TOOL_CAPABILITIES.items()
        )

    def check_health(self, provider: ToolProviderSpec) -> ToolHealthReport:
        return ToolHealthReport(
            provider_id=provider.id,
            status=EndpointHealth.HEALTHY,
            detail="NATIVE provider：workspace backend 与租约登记面都在进程内",
        )

    def close(self) -> None:
        return None


def _text_arg(args: dict[str, object], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise InvalidInputError(f"workspace_read_code requires a non-empty string {key!r}")
    return value


def _doc_path(path: str) -> str:
    normalized = path.replace("\\", "/").strip()
    if len(normalized) > 1 and normalized[1] == ":":
        return normalized
    return normalized if normalized.startswith("/") else "/" + normalized


def _prefix_of(constraints: dict[str, object], default: str) -> str:
    value = constraints.get("path_prefix")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _within_prefix(path: str, prefix: str) -> bool:
    bare_prefix = prefix.replace("\\", "/").strip().rstrip("/")
    return path == bare_prefix or path.startswith(bare_prefix + "/")


def _denied(reason: str) -> PermanentPortError:
    return PermanentPortError(
        f"workspace read refused: {reason}", failure_category=FailureCategory.POLICY_DENIED
    )


__all__ = ["AuthoringReadProvider", "DEFAULT_MAX_BYTES", "DEFAULT_PATH_PREFIX"]
