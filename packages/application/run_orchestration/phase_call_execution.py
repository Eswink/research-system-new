"""运行链**单步执行**与**检索源降级**（GOAL-20261215-127 EC-05；守规模门拆出）。

**为什么单列**：`phase_capabilities.py` 贴着 450 行硬上限；而 EC-05 的 failover 需要把
「一次调用怎么执行」独立出来（主源 → 备用源按声明顺序尝试）。本模块只做一步的执行：
`RunChainCall` 声明 → 参数 → 冻结集 → 策略+执行 → 内容寻址证据 → 返回可链式传递的结果。

**降级语义（声明式）**：

- `RunChainCall.failover_provider_ids` 缺省 `()` ⇒ 行为**逐字节不变**（主源失败直接抛）；
- 非空 ⇒ 主源抛 `TransientPortError`（含其超时子类）时按声明顺序尝试备用 provider；
  第一次成功即返回，并在 `annotations` 通道落一条含 `RETRIEVAL_FALLBACK` 的事实
  （与记忆时效门的标注同一条可读通道 → `run.completed` 的 `annotated`）；
- 全部失败 ⇒ 抛 `TransientPortError`，消息点名 `RETRIEVAL_UNAVAILABLE` 与每个 provider
  的失败（不是无消息超时）；
- 永久失败（策略拒绝 / 校验失败）**不降级**：换一个源不会让永久失败变成成功。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from packages.application.evidence.tool_evidence import (
    ToolEvidenceInput,
    register_tool_evidence,
)
from packages.application.ports.errors import (
    InvalidInputError,
    TransientPortError,
)
from packages.application.ports.policy_evaluator import (
    PolicyEvaluation,
    PolicyEvaluator,
    PolicyRequest,
)
from packages.application.preflight.policy_check import policy_scope_for
from packages.application.run_orchestration.phase_call_arguments import (
    arguments_for,
    operation_key,
)
from packages.application.tool_plane.execution import (
    execute_tool_call,
    require_frozen_tool_set,
)
from packages.application.tool_plane.results import fetch_spilled_result
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import FailureCategory, ToolCallStatus, TrustLabel
from packages.domain.evidence import Evidence
from packages.domain.tasks import ResearchTask
from packages.domain.tools import ToolCallRecord, ToolProviderSpec, ToolResultRecord

if TYPE_CHECKING:  # 只为类型：避免与 phase_capabilities 形成导入环
    from packages.application.run_orchestration.phase_capabilities import (
        CapabilityDeps,
        RunChainCall,
    )
    from packages.application.run_orchestration.task_executor import SessionSpecContext

ARGS_ARTIFACT_PREFIX = "tool-args:"


@dataclass(frozen=True, slots=True)
class ScopedPolicy:
    """把「capability → scope」补进执行期策略请求（与 preflight **同一张表**）。

    `execute_tool_call` 构造的 `PolicyRequest` 不带 scope，而 policy.yaml 里带 scope 的
    allow 规则（`literature.search@approved_tool_providers`）要求 scope 相等 ⇒ 不补这一
    字段就会出现「preflight 放行、执行期落到 `default_effect: DENY`」的分裂。本包装只
    补齐这一个字段：裁决仍由既有 evaluator 做，执行仍由既有 `execute_tool_call` 做。
    """

    inner: PolicyEvaluator

    def evaluate(self, request: PolicyRequest) -> PolicyEvaluation:
        if request.scope is None:
            scope = policy_scope_for(request.capability)
            if scope is not None:
                request = replace(request, scope=scope)
        return self.inner.evaluate(request)


@dataclass(frozen=True, slots=True)
class _StepInputs:
    """一步的输入材料：声明输入制品的字段 + 上一步的结果 + 本次 run 的标识。

    `run_id` 是 `run_id_argument` 的取值来源（**只在执行期存在**的标识；见
    `RunChainCall.run_id_argument`）。缺省 `None` ⇒ 该参数不注入。
    `previous_round_ids` 是 `ids_from_previous_round` 的取值来源（上一轮结果 ids）。
    """

    material: Mapping[str, object]
    previous: Mapping[str, object] | None = None
    run_id: str | None = None
    #: **上一轮**任务的制品前缀（`artifact_from_previous_round` 的收窄条件；执行期才知道）。
    previous_round_task_prefixes: tuple[str, ...] = ()
    #: **上一轮**结果的标识（`ids_from_previous_round` 的取值来源；执行期才知道）。
    previous_round_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _CallFrame:
    """一次调用的装配上下文（参数对象：守住 5 参数门）。"""

    deps: CapabilityDeps
    task: ResearchTask
    spec: SessionSpecContext
    call: RunChainCall
    inputs: _StepInputs


def execute_one(
    deps: CapabilityDeps,
    task: ResearchTask,
    spec: SessionSpecContext,
    call: RunChainCall,
    inputs: _StepInputs,
) -> tuple[Mapping[str, object], Evidence, tuple[str, ...]]:
    """一步：参数 → 冻结集 → 策略+执行 → 内容寻址证据 → 返回结果与降级标注。

    无 `failover_provider_ids` 声明 ⇒ 与拆分前的 `_execute_one` 行为**逐字节相同**。
    `circuit_failure_threshold` 非空（GOAL-20261217-128 EC-06）⇒ 每 run 每 provider 熔断：
    OPEN 的 provider 零请求直接跳过并记 `RETRIEVAL_OPEN_CIRCUIT`。
    """
    frame = _CallFrame(deps=deps, task=task, spec=spec, call=call, inputs=inputs)
    if call.circuit_failure_threshold is not None and _circuit_open(frame, call.provider_id):
        return _open_circuit_skip(frame)
    try:
        payload, evidence = _attempt_provider(frame, call.provider_id)
        _record_success(frame, call.provider_id)
        return payload, evidence, ()
    except TransientPortError as error:
        _record_failure(frame, call.provider_id)
        if not call.failover_provider_ids:
            raise
        return _failover(frame, error)


def _circuit(frame: _CallFrame) -> Any | None:
    """本步的熔断状态容器（`deps.retrieval_circuit`；None ⇒ 熔断未装配 ⇒ 不判）。"""
    return frame.deps.retrieval_circuit


def _circuit_open(frame: _CallFrame, provider_id: str) -> bool:
    state = _circuit(frame)
    if state is None:
        return False
    return bool(state.is_open(frame.task.run_id.value, provider_id))


def _record_success(frame: _CallFrame, provider_id: str) -> None:
    state = _circuit(frame)
    if state is not None and frame.call.circuit_failure_threshold is not None:
        state.record_success(frame.task.run_id.value, provider_id)


def _record_failure(frame: _CallFrame, provider_id: str) -> bool:
    """记一次瞬时失败；返回本次是否转入（或已在）OPEN。"""
    state = _circuit(frame)
    threshold = frame.call.circuit_failure_threshold
    if state is None or threshold is None:
        return False
    return bool(state.record_failure(frame.task.run_id.value, provider_id, threshold))


def _failover(
    frame: _CallFrame, primary_error: TransientPortError
) -> tuple[Mapping[str, object], Evidence, tuple[str, ...]]:
    """主源瞬时失败后的顺序降级（按 `failover_provider_ids` 声明顺序）。"""
    call = frame.call
    attempts = [f"{call.provider_id}: {primary_error}"]
    for provider_id in call.failover_provider_ids:
        try:
            payload, evidence = _attempt_provider(frame, provider_id)
        except TransientPortError as error:
            _record_failure(frame, provider_id)
            attempts.append(f"{provider_id}: {error}")
            continue
        _record_success(frame, provider_id)
        fact = (
            f"RETRIEVAL_FALLBACK: run-chain tool {call.tool_id} failed over from "
            f"{call.provider_id} to {provider_id} "
            f"(attempts: {'; '.join(attempts)})"
        )
        return payload, evidence, (fact,)
    raise TransientPortError(
        f"RETRIEVAL_UNAVAILABLE: run-chain tool {call.tool_id} is unavailable on every "
        f"declared provider ({'; '.join(attempts)})",
        failure_category=FailureCategory.TOOL_UNAVAILABLE,
    )


def _open_circuit_skip(
    frame: _CallFrame,
) -> tuple[Mapping[str, object], Evidence, tuple[str, ...]]:
    """OPEN 的 provider：零请求跳过并记 `RETRIEVAL_OPEN_CIRCUIT` 标注。

    有 failover 声明 ⇒ 只尝试 failover 候选（同样过 OPEN 检查与失败记账），成功时标注
    里同时带 OPEN_CIRCUIT 与 FALLBACK；无 failover 或全失败 ⇒ `RETRIEVAL_UNAVAILABLE`。
    """
    call = frame.call
    fact = (
        f"RETRIEVAL_OPEN_CIRCUIT: run-chain tool {call.tool_id} skipped provider "
        f"{call.provider_id} (circuit OPEN for run {frame.task.run_id.value})"
    )
    if not call.failover_provider_ids:
        raise TransientPortError(
            f"RETRIEVAL_OPEN_CIRCUIT: run-chain tool {call.tool_id} provider "
            f"{call.provider_id} has an open circuit for this run (zero requests sent)",
            failure_category=FailureCategory.TOOL_UNAVAILABLE,
        )
    return _failover_after_open(frame, fact)


def _failover_after_open(
    frame: _CallFrame, fact: str
) -> tuple[Mapping[str, object], Evidence, tuple[str, ...]]:
    """主源 OPEN ⇒ 只尝试 failover 候选（每个候选也过自己的 OPEN 检查与失败记账）。"""
    call = frame.call
    attempts = [f"{call.provider_id}: skipped (open circuit)"]
    for provider_id in call.failover_provider_ids:
        if _circuit_open(frame, provider_id):
            attempts.append(f"{provider_id}: open circuit")
            continue
        try:
            payload, evidence = _attempt_provider(frame, provider_id)
        except TransientPortError as error:
            _record_failure(frame, provider_id)
            attempts.append(f"{provider_id}: {error}")
            continue
        _record_success(frame, provider_id)
        return (
            payload,
            evidence,
            (
                fact,
                f"RETRIEVAL_FALLBACK: run-chain tool {call.tool_id} failed over from "
                f"{call.provider_id} to {provider_id} "
                f"(attempts: {'; '.join(attempts)})",
            ),
        )
    raise TransientPortError(
        f"RETRIEVAL_UNAVAILABLE: run-chain tool {call.tool_id} is unavailable on every "
        f"declared provider ({'; '.join(attempts)})",
        failure_category=FailureCategory.TOOL_UNAVAILABLE,
    )


def _attempt_provider(frame: _CallFrame, provider_id: str) -> tuple[Mapping[str, object], Evidence]:
    """对一个 provider 尝试一次（缺实例 / 不在冻结集 / 策略拒绝都点名失败）。"""
    deps, task, spec, call, inputs = frame.deps, frame.task, frame.spec, frame.call, frame.inputs
    provider = deps.providers.get(provider_id)
    provider_spec = deps.provider_specs.get(provider_id)
    if provider is None or provider_spec is None:
        # 点名到**能力**与**工具**，不只是 provider：缺实现的可观测后果必须能指回
        # 「哪条声明没人承接」（GOAL-20261005-030 EC-01 的反证要求点名缺哪条）。
        raise InvalidInputError(
            f"run-chain provider {provider_id!r} has no registered instance in this "
            f"assembly (capability {call.capability!r}, tool {call.tool_id!r})"
        )
    require_frozen_tool_set(spec.frozen_tool_set, provider_id)
    args = arguments_for(call, inputs)
    record = _tool_call(deps, task, call, args)
    outcome = execute_tool_call(
        provider,
        provider_spec,
        record,
        ScopedPolicy(deps.policy),
        deps.actor,
        telemetry=deps.telemetry,
    )
    result = outcome.result
    if result is None:
        raise InvalidInputError(f"run-chain tool {call.tool_id} returned no result record")
    _source, evidence = register_tool_evidence(
        deps.ledger,
        deps.artifacts,
        input=ToolEvidenceInput(
            result=result,
            run_id=task.run_id.value,
            manifest_digest=spec.frozen_manifest_digest,
            tool_refs=(provider_id, call.tool_id),
            trust_label=_trust_label_for(provider_spec),
        ),
    )
    return _payload(deps, result, call), evidence


def _trust_label_for(provider_spec: ToolProviderSpec) -> TrustLabel:
    """来源性质由 **provider 的声明**决定（GOAL-011 EC-02），不由本步自称。

    声明了外部网络域（`network_domains`）⇒ 内容取自系统之外 ⇒ `RETRIEVED`
    （`execute_tool_call` 的 URL 策略正是按这份声明在触网前判的）；
    否则 `GENERATED`：本地计算/读取**不得**冒充「系统取得」。
    """
    if provider_spec.network_domains:
        return TrustLabel.RETRIEVED
    return TrustLabel.GENERATED


def _tool_call(
    deps: CapabilityDeps,
    task: ResearchTask,
    call: RunChainCall,
    args: Mapping[str, object],
) -> ToolCallRecord:
    """参数经 ArtifactStore 传递（provider 按 `argument_digest` 重算校验，防篡改）。"""
    key = operation_key(call, args)
    content = json.dumps(dict(args), ensure_ascii=False, sort_keys=True).encode("utf-8")
    artifact_id = f"{ARGS_ARTIFACT_PREFIX}{task.id.value}:{key}"
    deps.artifacts.put(
        Artifact(
            id=artifact_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            created_by=deps.actor,
            source_refs=[f"task:{task.id.value}"],
            classification="tool-args",
        ),
        content,
    )
    return ToolCallRecord(
        task_id=task.id.value,
        attempt=1,
        operation_key=key,
        tool_id=call.tool_id,
        capability=call.capability,
        argument_digest=Digest.of_bytes(content),
        status=ToolCallStatus.REQUESTED,
        recorded_at=Timestamp.now(),
        # GOAL-20261201-121 EC-01：运行链调用由**运行链**执行，run 归属当场可见
        # （会话路径由 `ToolExecutionContext.run_id` 带下来）。
        run_id=task.run_id.value,
    )


def _payload(
    deps: CapabilityDeps,
    result: ToolResultRecord,
    call: RunChainCall,
) -> Mapping[str, object]:
    """工具内容（内容寻址，digest 重算）→ 供下一步取标识的 JSON 对象。"""
    if result.output_digest is None:
        raise InvalidInputError(
            f"run-chain tool {call.tool_id} returned no spilled content; nothing to chain"
        )
    content = fetch_spilled_result(deps.artifacts, result)
    if content is None:  # pragma: no cover - fetch 只在无 digest 时给 None（上面已挡）
        raise InvalidInputError(f"run-chain tool {call.tool_id} result is not retrievable")
    parsed = json.loads(content.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise InvalidInputError(f"run-chain tool {call.tool_id} content is not a JSON object")
    return parsed


__all__ = [
    "ARGS_ARTIFACT_PREFIX",
    "ScopedPolicy",
    "_StepInputs",
    "execute_one",
]
