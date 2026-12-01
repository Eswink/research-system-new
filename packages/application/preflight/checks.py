"""Preflight 的资源检查纯函数。"""

from __future__ import annotations

from collections.abc import Mapping

from packages.application.model_relay.eligibility import decide_eligibility
from packages.application.ports import InvalidInputError, PreflightContext
from packages.application.session_tool_face import session_tool_face
from packages.domain.core import Digest
from packages.domain.enums import EndpointHealth, RiskClass, TrustLevel
from packages.domain.models import ModelDefinition
from packages.domain.protocols import (
    CompiledPhase,
    CompiledRunPlan,
    FindingSeverity,
    ModelEligibilityRecord,
    PreflightFinding,
    PreflightFindingCode,
)
from packages.domain.tasks import TaskContract
from packages.domain.tools import ToolProviderSpec, classify_risk


def _finding(code: str, message: str, subject: str | None = None) -> PreflightFinding:
    return PreflightFinding(code, FindingSeverity.ERROR, message, subject)


def _warning(code: str, message: str, subject: str | None = None) -> PreflightFinding:
    return PreflightFinding(code, FindingSeverity.WARNING, message, subject)


def _check_record_eligibility(
    record: ModelEligibilityRecord,
    model: ModelDefinition,
) -> list[PreflightFinding]:
    if not record.eligible:
        missing = ", ".join(item.value for item in record.missing_capabilities)
        return [
            _finding(
                PreflightFindingCode.MODEL_ELIGIBILITY.value,
                f"model {record.model_id} is not eligible; missing: {missing or 'unknown'}",
                f"agent:{record.agent_id}",
            )
        ]
    decision = decide_eligibility(model, set(record.hard_capabilities))
    if decision.allowed:
        return []
    missing = ", ".join(item.value for item in decision.missing_capabilities)
    return [
        _finding(
            PreflightFindingCode.MODEL_ELIGIBILITY.value,
            f"model {record.model_id} is no longer eligible; missing: {missing}",
            f"agent:{record.agent_id}",
        )
    ]


def _credential_findings(
    endpoint_id: str,
    credential_ref: str,
    context: PreflightContext,
) -> list[PreflightFinding]:
    # 消息**点名 ref**（GOAL-007 EC-02「拒绝点名缺哪条事实」）：只说 endpoint
    # 能让运维知道哪里断，但不知道要配哪一条凭据。ref 是键名，不是秘密值。
    subject = f"endpoint:{endpoint_id}"
    message = f"credential {credential_ref} for endpoint {endpoint_id} cannot be resolved"
    if context.credentials is None:
        return [_finding(PreflightFindingCode.CREDENTIAL_MISSING.value, message, subject)]
    try:
        context.credentials.resolve(credential_ref)
    except InvalidInputError:
        return [_finding(PreflightFindingCode.CREDENTIAL_MISSING.value, message, subject)]
    return []


def _check_endpoint(
    record: ModelEligibilityRecord,
    model: ModelDefinition,
    context: PreflightContext,
    checked_endpoints: set[str],
) -> list[PreflightFinding]:
    endpoint = context.catalog.endpoints.get(model.endpoint_id)
    if endpoint is None:
        return [
            _finding(
                PreflightFindingCode.ENDPOINT_UNHEALTHY.value,
                f"endpoint {model.endpoint_id} is unavailable",
                f"model:{record.model_id}",
            )
        ]
    if not endpoint.enabled:
        return [
            _finding(
                PreflightFindingCode.ENDPOINT_UNHEALTHY.value,
                f"endpoint {endpoint.id} is disabled",
                f"endpoint:{endpoint.id}",
            )
        ]
    if endpoint.id in checked_endpoints:
        return []
    checked_endpoints.add(endpoint.id)
    # 门链第一环（GOAL-007 EC-02）：URL 策略先于健康/凭据。被拒即**短路**——探测
    # 根本没发生，此时把 health 报成 UNKNOWN 是派生噪声，凭据也不是当前阻塞事实。
    denial = context.endpoint_url_denials.get(endpoint.id)
    if denial is not None:
        return [
            _finding(
                PreflightFindingCode.ENDPOINT_URL_DENIED.value,
                f"endpoint {endpoint.id} base_url is refused by the endpoint URL policy: {denial}",
                f"endpoint:{endpoint.id}",
            )
        ]
    findings: list[PreflightFinding] = []
    health = context.endpoint_health.get(endpoint.id, EndpointHealth.UNKNOWN)
    if health is not EndpointHealth.HEALTHY:
        findings.append(
            _finding(
                PreflightFindingCode.ENDPOINT_UNHEALTHY.value,
                f"endpoint {endpoint.id} health is {health.value}",
                f"endpoint:{endpoint.id}",
            )
        )
    findings.extend(_credential_findings(endpoint.id, endpoint.credential_ref, context))
    return findings


def _check_model_record(
    record: ModelEligibilityRecord,
    context: PreflightContext,
    checked_endpoints: set[str],
) -> list[PreflightFinding]:
    model = context.catalog.models.get(record.model_id)
    if model is None:
        return [
            _finding(
                PreflightFindingCode.MODEL_MISSING.value,
                f"model {record.model_id} is unavailable",
                record.model_id,
            )
        ]
    if not model.enabled:
        return [
            _finding(
                PreflightFindingCode.MODEL_MISSING.value,
                f"model {record.model_id} is disabled",
                record.model_id,
            )
        ]
    findings = _check_record_eligibility(record, model)
    findings.extend(_check_endpoint(record, model, context, checked_endpoints))
    return findings


def check_models(plan: CompiledRunPlan, context: PreflightContext) -> list[PreflightFinding]:
    checked_endpoints: set[str] = set()
    return [
        finding
        for record in plan.model_eligibility
        for finding in _check_model_record(record, context, checked_endpoints)
    ]


def _is_pinned_digest(value: str | None) -> bool:
    try:
        Digest.parse(value or "")
    except ValueError:
        return False
    return True


def check_tools(plan: CompiledRunPlan, context: PreflightContext) -> list[PreflightFinding]:
    findings: list[PreflightFinding] = []
    for requirement in plan.tool_requirements:
        if not requirement.provider_ids:
            findings.append(
                _finding(
                    PreflightFindingCode.TOOL_UNAVAILABLE.value,
                    f"no provider is available for capability {requirement.capability}",
                    f"phase:{requirement.phase_id}",
                )
            )
            continue
        available = False
        for provider_id in requirement.provider_ids:
            provider = context.catalog.tool_providers.get(provider_id)
            if provider is None or provider.trust_level in {
                TrustLevel.REVOKED,
                TrustLevel.UNTRUSTED,
            }:
                continue
            health = context.provider_health.get(provider_id, EndpointHealth.HEALTHY)
            if health in {EndpointHealth.OPEN_CIRCUIT, EndpointHealth.DISABLED}:
                continue
            available = True
            findings.extend(_provider_health_findings(provider_id, health))
            findings.extend(_provider_trust_findings(plan, provider_id, provider))
        if not available:
            findings.append(
                _finding(
                    PreflightFindingCode.TOOL_UNAVAILABLE.value,
                    f"no healthy provider is available for capability {requirement.capability}",
                    f"phase:{requirement.phase_id}",
                )
            )
    return findings


def _provider_trust_findings(
    plan: CompiledRunPlan, provider_id: str, provider: ToolProviderSpec
) -> list[PreflightFinding]:
    """effect/trust 风险分层与 ToolPack pin 检查（M8 供应链面）。"""
    findings: list[PreflightFinding] = []
    risk = classify_risk(provider.effect_class, provider.trust_level)
    if risk in {RiskClass.HIGH, RiskClass.CRITICAL}:
        findings.append(
            _warning(
                PreflightFindingCode.TOOL_RISK_ELEVATED.value,
                f"provider {provider_id} has elevated risk class {risk.value}",
                f"provider:{provider_id}",
            )
        )
    if provider.kind.value != "NATIVE":
        if not _is_pinned_digest(plan.tool_pack_digests.get(provider_id)):
            findings.append(
                _finding(
                    PreflightFindingCode.SUPPLY_CHAIN_UNPINNED.value,
                    f"provider {provider_id} has no pinned ToolPack digest",
                    f"provider:{provider_id}",
                )
            )
    return findings


def _provider_health_findings(provider_id: str, health: EndpointHealth) -> list[PreflightFinding]:
    """WP-D 三态健康语义：UNKNOWN/DEGRADED 警示不阻断（不伪装健康）。"""
    if health is EndpointHealth.UNKNOWN:
        return [
            _warning(
                PreflightFindingCode.TOOL_HEALTH_UNPROVEN.value,
                f"provider {provider_id} health is not proven (no runnable probe)",
                f"provider:{provider_id}",
            )
        ]
    if health is EndpointHealth.DEGRADED:
        return [
            _warning(
                PreflightFindingCode.TOOL_HEALTH_DEGRADED.value,
                f"provider {provider_id} probe reported degraded health",
                f"provider:{provider_id}",
            )
        ]
    return []


def _session_contract(
    phase: CompiledPhase, contracts: Mapping[str, TaskContract]
) -> TaskContract | None:
    """本相**真的会建会话**吗（判据与 `task_dispatch` 的最后一条分支同源）。

    报告 / 实验 / 审计三个执行体任一在场 ⇒ 该相不建会话 ⇒ 会话工具面不构成运行期
    风险面（`direction_to_manuscript_v1` 的 `experiment` / `report` / `audit` 三相就是
    这种：`capability_execution` 仍是缺省 `session`，但它们从不建会话）。
    """
    refs = phase.task_contract_refs
    if not refs:
        return None
    contract = contracts.get(refs[0])
    if contract is None or not contract.runs_a_session:
        return None
    return contract


def _declared_capabilities(provider_id: str, context: PreflightContext) -> str:
    provider = context.catalog.tool_providers.get(provider_id)
    if provider is None:
        return "provider is not declared in the catalog"
    return f"provider declares: {', '.join(sorted(provider.capabilities))}"


def check_session_tool_coverage(
    plan: CompiledRunPlan, context: PreflightContext
) -> list[PreflightFinding]:
    """会话工具面**能力-实现 fail-closed**（GOAL-120 EC-03）。

    `check_tools` 只判「能力有 provider、且该 provider 信任与健康」；它**不判**这个
    provider 在会话里会不会解析出一个真有实现的名字。实测两种运行期失败形态都绕过了它：

    1. **未绑定的 provider**：`ToolDefinition '<provider id>' is not registered`
       （provider id 不是 SDK 工具名）；
    2. **绑到没有实现的工具名**：`ToolDefinition '<工具名>' is not registered`。

    本检查把两条都提前到 preflight：对每个**会建会话**的相，其会话工具面
    （冻结集 − 本相 run-chain 排除）上的每个 provider，都必须解析到
    `implemented_session_tools` 里的名字（绑定名，未绑定则 provider id）。
    绑定越出本相工具面同样点名（`session_tool_bindings` 会在运行期抛错，这里提前判）。

    `implemented_session_tools is None` = 注入方未声明该面（单测/fixture）⇒ 不产生
    finding（与 `provider_health` 未注入 key 的既有口径一致）。
    """
    implemented = context.implemented_session_tools
    if implemented is None:
        return []
    findings: list[PreflightFinding] = []
    for phase in plan.phases:
        if _session_contract(phase, context.catalog.task_contracts) is None:
            continue
        bindings = {item.provider_id: item.tool_name for item in phase.session_tool_bindings}
        face = session_tool_face(plan, phase.id)
        findings.extend(_unresolved_face_findings(phase.id, face, bindings, implemented, context))
        findings.extend(_out_of_face_findings(phase.id, face, bindings))
    return findings


def _unresolved_face_findings(
    phase_id: str,
    face: tuple[str, ...],
    bindings: Mapping[str, str],
    implemented: frozenset[str],
    context: PreflightContext,
) -> list[PreflightFinding]:
    """会话面上解析不到实现的名字（绑定名，未绑定则 provider id）。"""
    findings: list[PreflightFinding] = []
    for provider_id in face:
        tool_name = bindings.get(provider_id, provider_id)
        if tool_name in implemented:
            continue
        findings.append(
            _finding(
                PreflightFindingCode.TOOL_UNAVAILABLE.value,
                f"session phase {phase_id} would expose provider {provider_id} as tool "
                f"{tool_name!r}, but this assembly has no implementation for that name "
                f"({_declared_capabilities(provider_id, context)}); bind it to an "
                "implemented capability name in session_tool_bindings",
                f"phase:{phase_id}",
            )
        )
    return findings


def _out_of_face_findings(
    phase_id: str, face: tuple[str, ...], bindings: Mapping[str, str]
) -> list[PreflightFinding]:
    """绑定越出本相工具面（运行期 `session_tool_bindings` 会抛错，这里提前判）。"""
    findings: list[PreflightFinding] = []
    for provider_id, tool_name in sorted(bindings.items()):
        if provider_id in face:
            continue
        findings.append(
            _finding(
                PreflightFindingCode.TOOL_UNAVAILABLE.value,
                f"session phase {phase_id} binds provider {provider_id} to session tool "
                f"{tool_name!r}, but that provider is not on this phase's session tool "
                "face (the binding does not describe this assembly)",
                f"phase:{phase_id}",
            )
        )
    return findings


def check_workspaces(plan: CompiledRunPlan, context: PreflightContext) -> list[PreflightFinding]:
    findings: list[PreflightFinding] = []
    for requirement in plan.workspace_requirements:
        if requirement.workspace_backend not in context.catalog.workspaces:
            findings.append(
                _finding(
                    PreflightFindingCode.WORKSPACE_UNAVAILABLE.value,
                    f"workspace {requirement.workspace_backend} is not available",
                    f"phase:{requirement.phase_id}",
                )
            )
        elif context.workspace_available.get(requirement.workspace_backend, True) is False:
            findings.append(
                _finding(
                    PreflightFindingCode.WORKSPACE_UNAVAILABLE.value,
                    f"workspace {requirement.workspace_backend} allocation is unavailable",
                    f"phase:{requirement.phase_id}",
                )
            )
    return findings
