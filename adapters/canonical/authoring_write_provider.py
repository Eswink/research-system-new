"""`workspace.write.code` 的会话工具实现（GOAL-20261201-120 EC-01）。

**它补哪一格**（建档实测）：`tool_providers.yaml` 早就在 `openhands_workspace` 上声明了
`workspace.write.code`、`policy.yaml` 也早放行了（`requires_workspace_lease: true` +
`path_prefix: /code`），但**没有任何执行面**：会话工具表里只有读 + `citation.validate`，
workspace 端口也没有写操作。本模块是第一条**写**通道。

**四条硬约束（缺一条就是越权，不是「不方便」）**：

1. **租约**：写入必须落在一次**活动会话租约**的工作区里（ADR-0006）。租约由
   `SessionWorkspaceAllocator` 在会话装配期登记；查不到 ⇒ 点名拒绝，**不**新建。
2. **路径前缀**：策略的 `path_prefix`（缺省 `/code`）必须在场；`..` / 绝对路径 /
   盘符路径一律拒（`constraint_table` 的同一张表）。
3. **符号链接**：后端拒绝路径上任何 symlink 组件（跟随链接会写出工作区、泄露宿主文件）。
4. **大小上限**：默认 256 KiB，内容按 UTF-8 字节计；超限点名拒（策略只能收紧）。

**边界**：不判定能力是否被允许（那是 `execute_tool_call` 的策略门）；不读模型上下文
（参数经 `tool-args` 制品，digest 重算校验）；结果只回 `path` / `digest` / `size_bytes`
（内容不进上下文；写入成功的事实就是 digest）。
"""

from __future__ import annotations

from typing import Any

from adapters.canonical.read_surface import read_tool_args, spill_tool_result
from packages.application.experiments.constraint_table import lease_violations, violations
from packages.application.ports.errors import InvalidInputError, PermanentPortError
from packages.application.ports.tool_provider import ToolExecutionContext
from packages.domain.enums import EndpointHealth, FailureCategory, ProviderType
from packages.domain.tools import (
    ToolCallRecord,
    ToolHealthReport,
    ToolProviderSpec,
    ToolResultRecord,
    ToolSpec,
)

#: provider 侧 tool id → 能力名（工具名/能力名与 `policy.yaml` 同源）。
_TOOL_CAPABILITIES: dict[str, str] = {"workspace_write": "workspace.write.code"}

_TOOL_DESCRIPTION = (
    "Write one text file into this session's workspace. `path` must be workspace-relative "
    "under /code (for example /code/probe.py) and `content` is the file's text. Optional "
    "`mode`: 'overwrite' (default) or 'append' (the combined file stays under the size "
    "limit). The write needs a live workspace lease; it returns the content digest, not an "
    "echo of the text."
)

#: 默认上限（策略只能收紧，不能放宽 —— 本工具不接受把上限调大的约束键）。
DEFAULT_MAX_BYTES = 256 * 1024
DEFAULT_PATH_PREFIX = "/code"


class AuthoringWriteProvider:
    """把会话租约里的一个文件写下来；失败一律点名（不静默降级）。"""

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
        if call.tool_id != "workspace_write":
            raise InvalidInputError(f"unknown tool id: {call.tool_id}")
        args = read_tool_args(self._artifacts, call)
        path = _doc_path(_text_arg(args, "path"))
        content = _text_arg(args, "content")
        mode = _write_mode(args)
        constraints = dict(context.constraints) if context is not None else {}
        prefix = _prefix_of(constraints, self._path_prefix)
        problems = violations(constraints, write_path=path)
        if problems:
            raise _denied(problems[0].describe())
        if not _within_prefix(path, prefix):
            raise _denied(f"write path {path!r} is outside the policy prefix {prefix!r}")
        session = self._session(context)
        encoded, appended = self._payload_for_mode(session, path, content, mode)
        lease_problems = lease_violations(
            session.lease,
            path=path.lstrip("/"),
            size_bytes=len(encoded),
            max_bytes=self._max_bytes,
            write_scopes=tuple(session.lease.write_scopes),
        )
        if lease_problems:
            raise _denied(lease_problems[0].describe())
        try:
            digest = self._allocator.backend.write_file(session.lease, path.lstrip("/"), encoded)
        except (InvalidInputError, PermanentPortError) as exc:
            # 后端的拒绝（符号链接 / 路径越界 / 租约过期）也走**同一个**判词前缀。
            raise _denied(str(exc)) from exc
        return spill_tool_result(
            self._artifacts,
            call,
            {
                "path": path,
                "digest": digest,
                "size_bytes": len(encoded),
                "mode": mode,
                "appended": appended,
            },
            threshold_bytes=1,
        )

    def _payload_for_mode(
        self, session: Any, path: str, content: str, mode: str
    ) -> tuple[bytes, bool]:
        """按 `mode` 得到最终字节：overwrite=新字节；append=旧字节+新字节（缺旧文件按空）。"""
        encoded = content.encode("utf-8")
        if mode != "append":
            return encoded, False
        try:
            existing = self._allocator.backend.read_file(session.lease, path.lstrip("/"))
        except InvalidInputError as exc:
            if "not found" in str(exc):
                existing = b""
            else:
                raise _denied(str(exc)) from exc
        except PermanentPortError as exc:
            raise _denied(str(exc)) from exc
        return existing + encoded, True

    def _session(self, context: ToolExecutionContext | None) -> Any:
        session = None
        if context is not None:
            session = self._allocator.for_root(context.workspace_root)
            if session is None:
                session = self._allocator.for_session(context.session_id)
        if session is None:
            raise _denied(
                "no active workspace lease is held for this session;"
                " the write tool never creates one implicitly"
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


def _write_mode(args: dict[str, object]) -> str:
    """`mode` 闭集：`overwrite`（缺省）或 `append`；其它值点名拒绝。"""
    value = args.get("mode")
    if value is None:
        return "overwrite"
    if not isinstance(value, str) or value not in ("overwrite", "append"):
        raise _denied(f"workspace_write mode must be 'overwrite' or 'append', got {value!r}")
    return value


def _text_arg(args: dict[str, object], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise InvalidInputError(f"workspace_write requires a non-empty string {key!r}")
    return value


def _doc_path(path: str) -> str:
    """策略面的路径写法：统一成 `/code/...` 形态（工作区相对、无盘符）。"""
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
        f"workspace write refused: {reason}", failure_category=FailureCategory.POLICY_DENIED
    )


__all__ = ["AuthoringWriteProvider", "DEFAULT_MAX_BYTES", "DEFAULT_PATH_PREFIX"]
