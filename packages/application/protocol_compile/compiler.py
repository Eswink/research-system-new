"""ProtocolDefinition → CompiledRunPlan 的确定性编译器。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.ports import CatalogSnapshot, ProjectSettings
from packages.application.protocol_compile.back_edges import validate_back_edges
from packages.application.protocol_compile.cross_phase_inputs import (
    CrossPhaseResolution,
    local_inputs,
    resolve_cross_phase_inputs,
)
from packages.application.protocol_compile.dag import DagResult, compile_dag, is_phase_id
from packages.application.protocol_compile.requirements import (
    budget_reservations,
    task_contract_refs,
    tool_requirements,
    workspace_requirements,
)
from packages.application.protocol_compile.resolution import RoleResolution, resolve_roles
from packages.domain.protocols import (
    CompiledPhase,
    CompiledRunPlan,
    CompiledStopCondition,
    CompileFindingCode,
    FindingSeverity,
    GateRequirement,
    PreflightFinding,
    ProtocolDefinition,
    ToolRequirement,
    WorkspaceRequirement,
)
from packages.domain.serialization import digest_of


@dataclass(frozen=True, slots=True)
class CompileResult:
    plan: CompiledRunPlan | None
    findings: tuple[PreflightFinding, ...] = ()

    @property
    def successful(self) -> bool:
        return self.plan is not None and not self.findings


@dataclass(frozen=True, slots=True)
class PlanParts:
    """Compile 各派生步骤的中间产物，打包传给 plan 组装。"""

    dag: DagResult
    roles: RoleResolution
    task_contract_refs: list[str]
    tools: list[ToolRequirement]
    workspaces: list[WorkspaceRequirement]
    gates: list[GateRequirement]
    #: GOAL-20261016-081 EC-04：跨相输入（编译期解析结果；非法引用已进 findings）。
    cross_phase: CrossPhaseResolution
    #: GOAL-20261129-118 EC-01：最坏相数（GOAL-129 起为 goto 感知上界，见 `back_edges`）。
    worst_case_phases: int


def _finding(code: str, message: str, subject: str | None = None) -> PreflightFinding:
    return PreflightFinding(code, FindingSeverity.ERROR, message, subject)


def _compiled_phases(
    protocol: ProtocolDefinition,
    ordered: tuple[str, ...],
    cross_phase: CrossPhaseResolution,
) -> list[CompiledPhase]:
    phases = {phase.id: phase for phase in protocol.phases}
    return [
        CompiledPhase(
            id=phase_id,
            strategy=phases[phase_id].strategy,
            depends_on=tuple(sorted(phases[phase_id].depends_on)),
            task_contract_refs=tuple(phases[phase_id].task_contracts),
            timeout_seconds=phases[phase_id].timeout_seconds,
            # 跨相引用**不**进 `inputs`：两类的来源类别不同（外部供应 vs 本 run 上游产物），
            # 混在一个字段里会让 `test_declared_input_sources.py` 的等号判据失真。
            inputs=local_inputs(protocol, phases[phase_id]),
            cross_phase_inputs=tuple(
                (item.producer_phase_id, item.artifact_name, item.trust_label)
                for item in cross_phase.for_phase(phase_id)
            ),
            # GOAL-011 EC-01：原样透传（编译不解释它；解释在会话解析处）。
            capability_execution=phases[phase_id].capability_execution,
            # GOAL-028 EC-01：会话工具绑定同样原样透传（解释在会话解析处）。
            session_tool_bindings=tuple(phases[phase_id].session_tool_bindings),
            # GOAL-20261103-105 EC-03：相级运行链参数原样透传（同上：编译不解释它）。
            # `None` = 该相未声明 ⇒ 施加点回落到项目/env/默认。
            run_chain_arguments=phases[phase_id].run_chain_arguments,
            # GOAL-20261129-118 EC-01：回边声明原样携带（合法性已在 ingress 判定）。
            on_result=tuple(phases[phase_id].on_result),
        )
        for phase_id in ordered
    ]


def _gates(protocol: ProtocolDefinition) -> tuple[list[GateRequirement], list[PreflightFinding]]:
    findings: list[PreflightFinding] = []
    gates = [GateRequirement(phase.id, phase.gate) for phase in protocol.phases if phase.gate]
    for requirement in gates:
        if not is_phase_id(protocol, requirement.phase_id):
            findings.append(
                _finding(
                    CompileFindingCode.PROTOCOL_INVALID.value,
                    f"gate references unknown phase {requirement.phase_id}",
                    f"phase:{requirement.phase_id}",
                )
            )
    return gates, findings


def _stop_conditions(protocol: ProtocolDefinition) -> list[CompiledStopCondition]:
    return [
        CompiledStopCondition(
            phase_id=phase.id,
            max_iterations=phase.stop_conditions.max_iterations,
            budget_exhausted=phase.stop_conditions.budget_exhausted,
        )
        for phase in protocol.phases
        if phase.stop_conditions is not None
    ]


def _validate_stop_conditions(protocol: ProtocolDefinition) -> list[PreflightFinding]:
    """stop_conditions 引用的 phase 必须存在；否则协议非法。"""
    return [
        _finding(
            CompileFindingCode.PROTOCOL_INVALID.value,
            f"stop_conditions reference unknown phase {condition.phase_id}",
            f"phase:{condition.phase_id}",
        )
        for condition in _stop_conditions(protocol)
        if not is_phase_id(protocol, condition.phase_id)
    ]


def _assemble_plan(
    protocol: ProtocolDefinition,
    parts: PlanParts,
    catalog: CatalogSnapshot,
) -> CompiledRunPlan:
    return CompiledRunPlan(
        protocol_id=protocol.id,
        protocol_version=protocol.version,
        protocol_digest=digest_of(protocol),
        phase_dag=parts.dag.phase_dag,
        phases=_compiled_phases(protocol, parts.dag.ordered_phase_ids, parts.cross_phase),
        task_contract_refs=parts.task_contract_refs,
        role_pools=parts.roles.role_pools,
        agent_candidates=parts.roles.agent_candidates,
        resolved_models=parts.roles.resolved_models,
        model_eligibility=parts.roles.model_eligibility,
        tool_requirements=parts.tools,
        workspace_requirements=parts.workspaces,
        budget_reservations=budget_reservations(protocol, catalog),
        tool_pack_digests=dict(sorted(catalog.tool_pack_digests.items())),
        gates=parts.gates,
        stop_conditions=_stop_conditions(protocol),
        role_activations=list(parts.roles.role_activations),
        phase_assignments=list(parts.roles.phase_assignments),
        agent_workspace_policies=dict(parts.roles.agent_workspace_policies),
        worst_case_phases=parts.worst_case_phases,
    )


def _dag_findings(dag: DagResult) -> list[PreflightFinding]:
    return [
        PreflightFinding(
            item.code,
            FindingSeverity.INFO
            if item.code == CompileFindingCode.DAG_ORPHAN_PHASE.value
            else FindingSeverity.ERROR,
            item.message,
            item.subject_ref,
        )
        for item in dag.findings
    ]


def compile_protocol(
    protocol: ProtocolDefinition,
    catalog: CatalogSnapshot,
    project: ProjectSettings,
    *,
    round_loops: tuple[Any, ...] = (),
) -> CompileResult:
    dag = compile_dag(protocol)
    findings = _dag_findings(dag)
    blocking = [finding for finding in findings if finding.severity is FindingSeverity.ERROR]
    if blocking:
        return CompileResult(None, tuple(findings))
    gates, gate_findings = _gates(protocol)
    findings.extend(gate_findings)
    findings.extend(_validate_stop_conditions(protocol))
    # GOAL-20261129-118 EC-01：相级回边五类拒绝 + 最坏相数（进语义摘要）。
    # `round_loops` 缺省空 ⇒ 既有调用点逐字不变；装配面把声明传进来才判共存。
    back_edge_findings, worst_case = validate_back_edges(
        protocol, dag.phase_dag, round_loops, dag.ordered_phase_ids
    )
    findings.extend(back_edge_findings)
    roles = resolve_roles(protocol, catalog, project)
    findings.extend(roles.findings)
    refs, ref_findings = task_contract_refs(protocol, catalog)
    findings.extend(ref_findings)
    tools, tool_findings = tool_requirements(protocol, catalog)
    findings.extend(tool_findings)
    workspaces, workspace_findings = workspace_requirements(protocol, catalog, project)
    findings.extend(workspace_findings)
    cross_phase = resolve_cross_phase_inputs(protocol, catalog)
    findings.extend(cross_phase.findings)
    parts = PlanParts(
        dag=dag,
        roles=roles,
        task_contract_refs=refs,
        tools=tools,
        workspaces=workspaces,
        gates=gates,
        cross_phase=cross_phase,
        worst_case_phases=worst_case,
    )
    plan = _assemble_plan(protocol, parts, catalog)
    # ERROR 使计划不可用；INFO/WARNING（如策略退化、孤立 phase）随计划携带，
    # 由 Preflight 聚合展示（不得静默丢弃）。
    if findings:
        return CompileResult(plan, tuple(findings))
    return CompileResult(plan, ())
