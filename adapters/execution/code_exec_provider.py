"""`code.execute` 的会话工具实现（GOAL-20261201-120 EC-02）。

**它补哪一格**（建档实测）：`tool_providers.yaml` 声明了 `code.execute`、`policy.yaml`
也放行了（`sandbox_required: true` + `max_seconds: 1800`），但执行面只有**实验缝**
（契约声明 `experiment:` 的确定性任务），会话里的模型没有任何"跑一段代码"的通道；
`ExecutionSpec.command` 还是字符串、容器固定把字符串交给一个 shell 解释器
（`docker_backend.py`）⇒ 不给 argv 一条不经 shell 的路，就只能把模型输入拼进 shell。

**五条硬约束**：

1. **只接受 argv 数组**：`command` / `shell` 之类的字符串入口**点名拒绝**；
   `ExecutionSpec.argv` 非空时后端用参数数组直接启动，不拼接、不解析。
2. **沙箱**：永远跑在容器里（`network none` / `CapDrop ALL` / `no-new-privileges` /
   readonly rootfs / tmpfs / CPU·内存·pids 上限，全部由 `DockerExecutionBackend` 施加）。
3. **宿主不可见**：挂载点只有一个——**本会话的工作区**（租约登记的那份根目录），
   没有宿主 home / docker socket / 额外 bind。
4. **时间上限**：`min(请求值, 策略 max_seconds, 工具上限)`；请求超过策略上限**点名拒**
   （由 `constraint_table.violations` 判，不在工具里放宽）。
5. **输出不进上下文**：stdout / stderr 各截断到 256 KiB 后落 `ArtifactStore`，
   返回的只有摘要（artifact id / digest / 字节数 / 是否截断 / 退出码）。

**边界**：不判定能力是否被允许（`execute_tool_call` 的策略门）；不读模型上下文
（参数经 `tool-args` 制品，digest 重算校验）；不做重试与补偿（`at-least-once` 语义在
调用方）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from adapters.canonical.read_surface import read_tool_args, spill_tool_result
from packages.application.experiments.constraint_table import MAX_SECONDS_KEY, violations
from packages.application.experiments.log_files import read_log_bytes
from packages.application.experiments.types import STDERR_LOG, STDOUT_LOG
from packages.application.ports.errors import InvalidInputError, PermanentPortError
from packages.application.ports.tool_provider import ToolExecutionContext
from packages.application.tool_plane.results import artifact_source_refs
from packages.domain.artifacts import Artifact, verify_artifact_content
from packages.domain.core import Digest
from packages.domain.enums import ArtifactState, EndpointHealth, FailureCategory, ProviderType
from packages.domain.run_state import ResearchRunState
from packages.domain.tools import (
    ToolCallRecord,
    ToolHealthReport,
    ToolProviderSpec,
    ToolResultRecord,
    ToolSpec,
)
from packages.domain.workspace import ExecutionRun, ExecutionSpec, ExecutionStatus

_TOOL_CAPABILITIES: dict[str, str] = {"code_execute": "code.execute"}

_TOOL_DESCRIPTION = (
    "Run a command inside this run's sandbox container. Pass argv as a LIST of strings "
    "(no shell, no string command): for example argv=['python','/workspace/code/probe.py']. "
    "Output is written to artifacts and only a summary is returned."
)

DEFAULT_MAX_SECONDS = 1800
DEFAULT_TIMEOUT_SECONDS = 600
MAX_OUTPUT_BYTES = 256 * 1024
_STRING_ENTRIES = ("command", "shell", "script")


class CodeExecProvider:
    """argv-only 的沙箱执行面；失败一律点名（不静默降级、不回退到 shell）。"""

    def __init__(  # noqa: PLR0913 - 装配面：后端工厂 + 三件注入
        self,
        allocator: Any,
        artifacts: Any,
        *,
        backend_factory: Callable[[], Any],
        max_seconds: int = DEFAULT_MAX_SECONDS,
        max_output_bytes: int = MAX_OUTPUT_BYTES,
        run_state_reader: Callable[[str], str | None] | None = None,
    ) -> None:
        self._allocator = allocator
        self._artifacts = artifacts
        self._backend_factory = backend_factory
        self._backend: Any | None = None
        self._max_seconds = max_seconds
        self._max_output_bytes = max_output_bytes
        # GOAL-20261215-127 EC-10：canonical run 状态读取面（`WorkflowEngine.run_state`）。
        # 缺席 ⇒ 不传 `cancelled` 探针（旧行为逐字不变）。
        self._run_state_reader = run_state_reader

    def execute(
        self,
        provider: ToolProviderSpec,
        call: ToolCallRecord,
        *,
        context: ToolExecutionContext | None = None,
    ) -> ToolResultRecord:
        if call.tool_id != "code_execute":
            raise InvalidInputError(f"unknown tool id: {call.tool_id}")
        args = read_tool_args(self._artifacts, call)
        argv = _argv(args)
        constraints = dict(context.constraints) if context is not None else {}
        timeout = _timeout(args, constraints, self._max_seconds)
        problems = violations(constraints, sandboxed=True, requested_seconds=timeout)
        if problems:
            raise _denied(problems[0].describe())
        session = self._session(context)
        spec = ExecutionSpec(
            backend_kind="docker",
            argv=argv,
            resource_profile="small",
            workspace_path=session.root,
            workdir=_workdir(args),
        )
        probe, probe_state = self._cancellation_probe(context)
        run = self._execution_backend().execute(spec, timeout_seconds=timeout, cancelled=probe)
        interrupted_by = None
        if probe is not None and run.status is ExecutionStatus.CANCELLED:
            # 打断 ⇒ 记下原因并撤销本会话租约（后续读写/执行按无活动租约点名拒）。
            interrupted_by = probe_state()
            self._revoke_lease(session.lease)
        face = _SummaryFace(self._artifacts, call, session.root, self._max_output_bytes)
        summary = _summary(run, face, interrupted_by=interrupted_by)
        return spill_tool_result(self._artifacts, call, summary, threshold_bytes=1)

    def _cancellation_probe(
        self, context: ToolExecutionContext | None
    ) -> tuple[Callable[[], bool] | None, Callable[[], str | None]]:
        """协作式打断探针（读 canonical run state 的 PAUSED / CANCELLED）。

        只有 `run_state_reader` 与 `context.run_id` **都在场**时才给探针；缺任一 ⇒
        `(None, ...)`（旧行为逐字不变：backend 收到 `cancelled=None`）。
        """
        reader = self._run_state_reader
        run_id = context.run_id if context is not None else None

        def _none() -> str | None:
            return None

        if reader is None or not run_id:
            return None, _none

        def _state() -> str | None:
            try:
                return reader(run_id)
            except Exception:  # noqa: BLE001 - 读状态失败不阻断执行（探针保守为「未打断」）
                return None

        def _cancelled() -> bool:
            return _state() in (
                ResearchRunState.State.PAUSED,
                ResearchRunState.State.CANCELLED,
            )

        return _cancelled, _state

    def _revoke_lease(self, lease: Any) -> None:
        revoke = getattr(self._allocator, "revoke", None)
        if callable(revoke):
            revoke(lease)

    def _session(self, context: ToolExecutionContext | None) -> Any:
        session = None
        if context is not None:
            session = self._allocator.for_root(context.workspace_root)
            if session is None:
                session = self._allocator.for_session(context.session_id)
        if session is None:
            raise _denied(
                "no active workspace lease is held for this session; the sandbox mount"
                " point is the leased workspace, and the tool never creates one implicitly"
            )
        return session

    def _execution_backend(self) -> Any:
        if self._backend is None:
            self._backend = self._backend_factory()
        return self._backend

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
            detail="NATIVE provider：沙箱后端在第一次执行时惰性连接（装配期零 Docker 连接）",
        )

    def close(self) -> None:
        if self._backend is not None:
            self._backend.close()
            self._backend = None


def _argv(args: dict[str, object]) -> tuple[str, ...]:
    for key in _STRING_ENTRIES:
        if key in args:
            raise _denied(
                f"code_execute only accepts an argv array; the {key!r} entry is refused"
                " (no shell, no string commands)"
            )
    value = args.get("argv")
    if not isinstance(value, list) or not value:
        raise _denied("code_execute requires a non-empty argv list of strings")
    if any(not isinstance(item, str) or not item for item in value):
        raise _denied("code_execute argv items must be non-empty strings")
    return tuple(value)


def _timeout(args: dict[str, object], constraints: dict[str, object], max_seconds: int) -> int:
    value = args.get("timeout_seconds")
    requested = DEFAULT_TIMEOUT_SECONDS if value is None else value
    if not isinstance(requested, int) or isinstance(requested, bool) or requested < 1:
        raise _denied("code_execute timeout_seconds must be a positive integer")
    limit = constraints.get(MAX_SECONDS_KEY)
    if isinstance(limit, (int, float)) and not isinstance(limit, bool):
        if float(requested) > float(limit):
            raise _denied(f"requested {requested}s exceeds the policy limit of {limit}s")
    return int(min(requested, max_seconds))


def _workdir(args: dict[str, object]) -> str:
    value = args.get("cwd")
    if value is None:
        return "/workspace"
    if not isinstance(value, str) or not value.startswith("/") or ".." in Path(value).parts:
        raise _denied("code_execute cwd must be an absolute container path without '..'")
    return value


@dataclass(frozen=True, slots=True)
class _SummaryFace:
    """`_summary` 的静态输入面（参数对象：`artifacts/call/root/max_bytes` 四件同层）。"""

    artifacts: Any
    call: ToolCallRecord
    root: str
    max_bytes: int


def _summary(
    run: ExecutionRun,
    face: _SummaryFace,
    interrupted_by: str | None = None,
) -> dict[str, object]:
    """摘要（内容只进 artifact）：stdout / stderr 各一段，截断可见。"""
    artifacts, call, max_bytes = face.artifacts, face.call, face.max_bytes
    workspace = Path(face.root)
    return {
        "status": run.status.value,
        "exit_code": run.exit_code,
        # GOAL-20261215-127 EC-10：读面如实标注打断（状态保持可机判，不进正文）。
        "interrupted": interrupted_by is not None,
        "interrupt_reason": interrupted_by,
        "failure_category": None if run.failure_category is None else run.failure_category.value,
        "run_id": run.run_id,
        "elapsed_seconds": run.compute_usage_summary.get("elapsed_seconds"),
        "image_digest": run.compute_usage_summary.get("image_digest"),
        "stdout": _output(artifacts, call, "stdout", workspace / STDOUT_LOG, max_bytes),
        "stderr": _output(artifacts, call, "stderr", workspace / STDERR_LOG, max_bytes),
        # GOAL-20261215-127 EC-08：有界摘要进上下文（前 N 行 + 截断标注；全文仍在
        # artifact 里，模型据此决定要不要读 artifact 或改脚本）。
        "stdout_preview": _preview(workspace, STDOUT_LOG),
        "stderr_preview": _preview(workspace, STDERR_LOG),
    }


def _output(
    artifacts: Any,
    call: ToolCallRecord,
    stream: str,
    path: Path,
    max_bytes: int,
) -> dict[str, object]:
    try:
        raw = read_log_bytes(path.parent, path.name)
    except InvalidInputError as exc:
        raise _denied(str(exc)) from exc
    data = raw[:max_bytes]
    artifact = Artifact(
        id=f"tool-output:{call.task_id}:{call.operation_key}:{stream}",
        digest=Digest.of_bytes(data),
        size_bytes=len(data),
        media_type="text/plain",
        created_by=f"tool:{call.tool_id}",
        source_refs=artifact_source_refs(call),
        classification="tool-output",
    )
    if not verify_artifact_content(artifact, data):
        raise _denied(f"{stream} digest mismatch while spilling the sandbox output")
    artifacts.put(artifact, data)
    artifacts.mark(artifact.id, ArtifactState.VERIFIED)
    return {
        "artifact_id": artifact.id,
        "digest": str(artifact.digest),
        "size_bytes": len(data),
        "original_size_bytes": len(raw),
        "truncated": len(raw) > max_bytes,
    }


#: 摘要进上下文的**行数上限**（可见截断标注；全文只留在 artifact 里）。
PREVIEW_MAX_LINES = 20


def _preview(workspace: Path, name: str) -> dict[str, object]:
    """有界摘要：前 `PREVIEW_MAX_LINES` 行 + `truncated` 标注（超限/超长都标）。"""
    try:
        raw = read_log_bytes(workspace, name)
    except InvalidInputError:
        return {"lines": [], "truncated": False, "total_lines": 0}
    decoded = raw.decode("utf-8", errors="replace")
    all_lines = decoded.splitlines()
    shown = all_lines[:PREVIEW_MAX_LINES]
    truncated = len(all_lines) > len(shown)
    return {
        "lines": shown,
        "truncated": truncated,
        "total_lines": len(all_lines),
        "truncated_marker": "… (truncated; full output in the artifact)" if truncated else None,
    }


def _denied(reason: str) -> PermanentPortError:
    return PermanentPortError(
        f"code execute refused: {reason}", failure_category=FailureCategory.POLICY_DENIED
    )


__all__ = [
    "CodeExecProvider",
    "DEFAULT_MAX_SECONDS",
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_OUTPUT_BYTES",
    "PREVIEW_MAX_LINES",
]
