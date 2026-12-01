"""ExecuteToolCall use case：execution-time policy 门禁 → provider 分发。

Double enforcement 的 execution-time 半面（exposure-time 在 preflight）：
调用前经 PolicyEvaluator 重新裁决 capability；DENY 抛
PermanentPortError(POLICY_DENIED)。ToolProvider 不拥有 Policy truth，
本 use case 是唯一策略裁决点。

M15 观测:`telemetry` 可选注入(默认 None);TOOL_CALL span 记录
tool_id/resource_type/attempt 与 outcome,无内容通道(ADR-0026)。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.observability.scope import operation
from packages.application.observability.signals import (
    CorrelationRef,
    OperationOutcome,
    OperationScope,
)
from packages.application.ports.errors import PermanentPortError
from packages.application.ports.policy_evaluator import (
    PolicyEvaluation,
    PolicyEvaluator,
    PolicyRequest,
)
from packages.application.ports.telemetry_sink import TelemetrySink
from packages.application.ports.tool_provider import ToolExecutionContext, ToolProvider
from packages.domain.enums import FailureCategory, PolicyDecision
from packages.domain.tools import (
    ToolCallRecord,
    ToolProviderSpec,
    ToolResultRecord,
)

_TOOL_ACTION = "tool_call"


@dataclass(frozen=True, slots=True)
class ExecuteToolCallOutcome:
    decision: PolicyDecision
    result: ToolResultRecord | None = None


def _evaluation(
    evaluator: PolicyEvaluator,
    actor: str,
    capability: str,
    resource: str,
) -> PolicyEvaluation:
    return evaluator.evaluate(
        PolicyRequest(
            actor=actor,
            capability=capability,
            action=_TOOL_ACTION,
            resource=resource,
        )
    )


def evaluate_execution_policy(
    evaluator: PolicyEvaluator,
    actor: str,
    capability: str,
    resource: str,
) -> PolicyDecision:
    return _evaluation(evaluator, actor, capability, resource).decision


def _deny(capability: str, resource: str) -> PermanentPortError:
    return PermanentPortError(
        f"execution-time policy denied capability {capability} for {resource}",
        failure_category=FailureCategory.POLICY_DENIED,
    )


def _approval_required(capability: str, resource: str) -> PermanentPortError:
    return PermanentPortError(
        f"tool execution requires approval for capability {capability} ({resource})",
        failure_category=FailureCategory.APPROVAL_REJECTED,
    )


def _guard(decision: PolicyDecision, call: ToolCallRecord, op: Any) -> None:
    """DENY / REQUIRE_APPROVAL 在触达 provider **之前**收敛（点名 capability 与 tool）。"""
    if decision is PolicyDecision.DENY:
        op.set_outcome(OperationOutcome.DENIED, FailureCategory.POLICY_DENIED.value)
        raise _deny(call.capability, call.tool_id)
    if decision is PolicyDecision.REQUIRE_APPROVAL:
        op.set_outcome(OperationOutcome.DENIED, FailureCategory.APPROVAL_REJECTED.value)
        raise _approval_required(call.capability, call.tool_id)


def _provider_context(
    evaluation: PolicyEvaluation, context: ToolExecutionContext | None
) -> ToolExecutionContext:
    """把**策略约束**与会话事实合并成 provider 看到的执行期上下文（缺省空约束）。

    `run_id`（GOAL-20261201-121 EC-01）**原样透传**：它是调用方声明的执行期事实，
    不是策略产物；丢了它，会话工具就没法把制品的 run 归属写下来。
    """
    return ToolExecutionContext(
        session_id=context.session_id if context is not None else None,
        workspace_root=context.workspace_root if context is not None else None,
        constraints=dict(evaluation.constraints),
        run_id=context.run_id if context is not None else None,
    )


def execute_tool_call(  # noqa: PLR0913 - Port 契约签名,telemetry/context 为可选尾参
    provider: ToolProvider,
    provider_spec: ToolProviderSpec,
    call: ToolCallRecord,
    policy: PolicyEvaluator,
    actor: str,
    *,
    context: ToolExecutionContext | None = None,
    telemetry: TelemetrySink | None = None,
) -> ExecuteToolCallOutcome:
    """execution-time 检查后执行（与 Policy Wrapper 同语义，四面对齐）。

    DENY → POLICY_DENIED；REQUIRE_APPROVAL → APPROVAL_REJECTED（阻塞，
    不触达 provider；审批通道接通前不得静默放行）；其余决策执行。

    **约束不再丢弃**（GOAL-120 EC-03 的建档实测）：`ALLOW_WITH_CONSTRAINTS` 的
    `PolicyEvaluation.constraints` 经 `ToolExecutionContext` 交给 provider；会话事实
    （`session_id` / `workspace_root`）随调用方给的 context 原样透传。缺省 `None`
    ⇒ provider 收到 `constraints={}` 的空上下文（既有 provider 不读它，语义不变）。
    """
    attributes: dict[str, object] = {
        "tool_id": call.tool_id,
        "resource_type": provider_spec.kind.value,
        "attempt": call.attempt,
    }
    with operation(
        telemetry,
        scope=OperationScope.TOOL_CALL,
        name="tool.execute",
        correlation=CorrelationRef(task_id=call.task_id or None),
        attributes=attributes,
    ) as op:
        evaluation = _evaluation(policy, actor, call.capability, resource=call.tool_id)
        _guard(evaluation.decision, call, op)
        try:
            result = provider.execute(
                provider_spec, call, context=_provider_context(evaluation, context)
            )
        except PermanentPortError as exc:
            category = exc.failure_category or FailureCategory.EXECUTION_FAILURE
            op.set_outcome(OperationOutcome.FAILED, category.value)
            raise
        except Exception:
            op.set_outcome(OperationOutcome.FAILED, FailureCategory.EXECUTION_FAILURE.value)
            raise
        op.set_outcome(OperationOutcome.OK)
        return ExecuteToolCallOutcome(decision=evaluation.decision, result=result)


def require_frozen_tool_set(
    frozen_tool_set: tuple[str, ...],
    provider_id: str,
) -> None:
    """AgentSession 启动后 Effective Tool Set 冻结（ADR-0004）。

    不在冻结集合内的 provider 一律拒绝执行，防止会话后新增工具面。
    """
    if provider_id not in frozen_tool_set:
        raise PermanentPortError(
            f"provider {provider_id} is not in the frozen tool set",
            failure_category=FailureCategory.POLICY_DENIED,
        )
