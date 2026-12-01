"""会话工具调用桥：把工具名桥接到装配方给的 ToolProvider 实例（GOAL-028 EC-01）。

**它是什么**：`build_session_tools` 需要「工具名 → 调用桥」；本模块提供**真实**那种桥
（不是空壳）：按 `tool_name` 找到 provider id 与 tool id，构造 `ToolCallRecord`，
经 `execute_tool_call`（与运行链**同一个**策略+执行面）执行，并把结果从 ArtifactStore
读回来当作工具返回内容。

**为什么复用 `execute_tool_call` 而不是自己调 provider**：策略裁决与失败分类只应该有
**一个**判定点（AGENTS.md §5 的 Policy Wrapper 语义）。会话工具与运行链走同一扇门，
「会话里能不能调」与「运行链里能不能调」就不会分叉。

**参数传递同形**：参数经 `tool-args:{task_id}:{operation_key}` 制品传给 provider
（provider 按 `argument_digest` 重算校验，防篡改）——与运行链、REST 适配器、MCP 适配器
同一口径；调用方不能绕过 digest 直接塞参数。

**边界**：本模块只做「构造 + 调用 + 取回」；它不判定能力名是否被允许（那是 policy 的事），
也不编造结果（provider 没了就点名拒绝）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import count

from adapters.openhands.session_tools import SessionToolInvoker
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.errors import InvalidInputError
from packages.application.ports.policy_evaluator import PolicyEvaluator
from packages.application.ports.tool_provider import ToolExecutionContext, ToolProvider
from packages.application.run_orchestration.phase_capabilities import ScopedPolicy
from packages.application.tool_plane.execution import execute_tool_call
from packages.application.tool_plane.results import fetch_spilled_result
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import ToolCallStatus
from packages.domain.tools import ToolCallRecord, ToolProviderSpec

ARGS_ARTIFACT_PREFIX = "tool-args:"

#: 进程内自增序号：同一会话里同名工具的多次调用各有自己的参数制品（见 `_tool_call`）。
_CALL_SEQUENCE = count(1)

#: conversation id → run id（会话级 **run 归属**；GOAL-20261201-121 EC-01）。
#:
#: 为什么需要这张表：`register_session_tools` 是**进程级**回调（每个工具名一个桥），
#: 桥在装配期构造时还不知道任何会话/run；而 run 归属只在**建会话时**可见
#: （`AgentSessionSpec.run_id`）。会话装配面因此在建会话后登记一行，桥在调用期按
#: `conversation.id` 取回。与既有的 `register_policy_context` 同一手法（同一生命周期：
#: adapter `close()` 时清空），不引入新的配置面。
_RUN_BY_CONVERSATION: dict[str, str] = {}


def register_conversation_run(conversation_id: str | None, run_id: str | None) -> None:
    """登记一个会话的 run 归属（缺任一 ⇒ 什么都不做，不伪造归属）。"""
    if conversation_id and run_id:
        _RUN_BY_CONVERSATION[str(conversation_id)] = str(run_id)


def forget_conversation_runs() -> None:
    """清空会话 → run 归属（adapter 释放时调用，与策略上下文同一条清理路径）。"""
    _RUN_BY_CONVERSATION.clear()


def _run_for(conversation: object) -> str | None:
    conversation_id = getattr(conversation, "id", None)
    if not conversation_id:
        return None
    return _RUN_BY_CONVERSATION.get(str(conversation_id))


@dataclass(frozen=True, slots=True)
class SessionToolSpec:
    """一个会话工具的三件事实：provider、provider 侧的工具 id、以及它承载的能力名。

    `capability` 是策略面看到的名字（`execute_tool_call` 用它求值）；它与
    **会话工具名**应当一致（`session_tool_bindings` 的 `tool_name`），否则策略放行的是
    一个名字、实际执行的是另一个——那正是本 GOAL 要修的旧症结的镜像。
    """

    provider_id: str
    tool_id: str
    capability: str


def make_tool_invoker(  # noqa: PLR0913 - 装配面：tool 三件事实 + 四个依赖
    tool: SessionToolSpec,
    *,
    providers: Mapping[str, ToolProvider],
    provider_specs: Mapping[str, ToolProviderSpec],
    artifacts: ArtifactStore,
    policy: PolicyEvaluator,
    actor: str = "system:session-tool",
) -> SessionToolInvoker:
    """构造一个工具名的调用桥。

    会话标识取自 SDK 传入的 `conversation`（`conversation.id`）；SDK 没给上下文
    （直接调 executor 的场景）⇒ 退化为**按工具名**的固定标识。两者都只是
    **参数制品的命名空间**——它不影响谁能执行（策略与冻结面照旧判定）。
    """
    provider_id = tool.provider_id
    # 执行期求值 scope：复用**既有**那一个补齐器（`ScopedPolicy`），不新造第二张表。
    # `execute_tool_call` 构造的 `PolicyRequest` 不带 scope，而带 scope 的 allow 规则
    # 要求 scope 相等才匹配 ⇒ 不补就落 `default_effect: DENY`，于是「preflight 放行、
    # 会话期拒绝」（与运行链 `phase_capabilities` 修过的是同一类分裂）。
    scoped_policy = ScopedPolicy(policy)

    def _invoke(arguments: dict[str, object], conversation: object = None) -> str:
        provider = providers.get(provider_id)
        provider_spec = provider_specs.get(provider_id)
        if provider is None or provider_spec is None:
            raise InvalidInputError(
                f"session tool provider {provider_id!r} has no registered instance in this assembly"
            )
        session_context = _session_context(conversation)
        record = _tool_call(conversation, tool, artifacts, arguments, actor)
        outcome = execute_tool_call(
            provider, provider_spec, record, scoped_policy, actor, context=session_context
        )
        result = outcome.result
        if result is None:
            raise InvalidInputError(f"session tool {tool.tool_id} returned no result record")
        raw = fetch_spilled_result(artifacts, result)
        if raw is None:
            raise InvalidInputError(
                f"session tool {tool.tool_id} produced no spilled output in this assembly"
            )
        payload: object = json.loads(raw.decode("utf-8"))
        return _as_text(payload)

    return _invoke


def _session_context(conversation: object) -> ToolExecutionContext | None:
    """SDK 传进来的会话事实（GOAL-120 EC-01/EC-02）。

    **只取真实在场的事实**：`conversation` 缺席（直接调 executor 的判据路径）⇒ `None`
    （写/执行工具会因此点名「没有租约」，而不是拿一个伪造的会话 id 去查）。
    `workspace.working_dir` 是会话工作区根；租约登记面按它或会话 id 反查。
    """
    if conversation is None:
        return None
    session_id = getattr(conversation, "id", None)
    workspace = getattr(conversation, "workspace", None)
    root = getattr(workspace, "working_dir", None)
    run_id = _run_for(conversation)
    if not session_id and not root and not run_id:
        return None
    return ToolExecutionContext(
        session_id=str(session_id) if session_id else None,
        workspace_root=str(root) if root else None,
        # GOAL-20261201-121 EC-01：run 归属随上下文进 provider，制品来源写 `run:<id>`。
        run_id=run_id,
    )


def _scope_id(conversation: object, tool_id: str) -> str:
    """参数制品的命名空间：优先会话 id，退化时按工具名。"""
    conversation_id = getattr(conversation, "id", None)
    if conversation_id:
        return f"session-{conversation_id}"
    return f"session-tool-{tool_id}"


def _tool_call(
    conversation: object,
    tool: SessionToolSpec,
    artifacts: ArtifactStore,
    arguments: Mapping[str, object],
    actor: str,
) -> ToolCallRecord:
    """参数经 ArtifactStore 传递（provider 按 `argument_digest` 重算校验）。

    **每次调用一个唯一 key（GOAL-20261125-117 EC-02 实测的缺陷）**：此前 key 是
    `session:{tool_id}` ⇒ 同一会话里**第二次**调用同名工具时，参数制品已存在、不覆盖，
    而 `argument_digest` 按**新**参数算 ⇒ provider 侧 `tool args digest mismatch`
    ⇒ 模型永远无法在同一个会话里用不同参数调第二次（搜索一次、再细化一次就死）。
    现在 key 带进程内自增序号：每次调用都有自己的制品，digest 与内容必然一致。

    `conversation` 同时给出两件事实：参数制品命名空间（`_scope_id`）与 run 归属
    （`_run_for`，GOAL-20261201-121 EC-01）。
    """
    task_id = _scope_id(conversation, tool.tool_id)
    run_id = _run_for(conversation)
    content = json.dumps(dict(arguments), ensure_ascii=False, sort_keys=True).encode("utf-8")
    operation_key = f"session:{tool.tool_id}:{next(_CALL_SEQUENCE)}"
    artifact_id = f"{ARGS_ARTIFACT_PREFIX}{task_id}:{operation_key}"
    artifacts.put(
        Artifact(
            id=artifact_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            created_by=actor,
            source_refs=[f"task:{task_id}"] + ([f"run:{run_id}"] if run_id else []),
            classification="tool-args",
        ),
        content,
    )
    return ToolCallRecord(
        task_id=task_id,
        attempt=1,
        operation_key=operation_key,
        tool_id=tool.tool_id,
        capability=tool.capability,
        argument_digest=Digest.of_bytes(content),
        status=ToolCallStatus.REQUESTED,
        recorded_at=Timestamp.now(),
        # GOAL-20261201-121 EC-01：run 归属（会话建会话时才可见；缺省 None ⇒ 只写 task:）。
        run_id=run_id,
    )


def _as_text(payload: object) -> str:
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


__all__ = [
    "ARGS_ARTIFACT_PREFIX",
    "SessionToolSpec",
    "forget_conversation_runs",
    "make_tool_invoker",
    "register_conversation_run",
]
