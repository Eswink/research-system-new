"""GOAL-120 EC-03：会话工具面**能力-实现 fail-closed**（preflight 点名 FAIL）。

**它补哪一格**：`check_tools` 只判「能力有 provider、provider 信任且健康」；它不判
「这个 provider 在会话里会解析成一个**真有实现**的名字」。实测两条运行期失败形态
（`ToolDefinition '<provider id>' is not registered` / `ToolDefinition '<工具名>' is
not registered`）此前都要等到建会话才炸；本判据把它们提前到 preflight。

**受判面**：只有**真的会建会话**的相（契约没有 `report` / `experiment` / `audit` 声明）。
`direction_to_manuscript_v1` 的 `experiment` / `report` / `audit` 三相 `capability_execution`
仍是缺省 `session`，但它们由确定性执行体接管 ⇒ 不是运行期风险面（本判据对它们不判）。

**五件事**：

1. 删掉一条绑定 ⇒ 红，判词点名该 provider 与它声明的能力；
2. 绑到没有实现的工具名 ⇒ 红，判词点名那个工具名；
3. 绑定越出本相工具面 ⇒ 红（运行期 `session_tool_bindings` 会抛错，这里提前判）；
4. 全绑定齐全 ⇒ 绿（真实出厂协议 `direction_to_manuscript_v1` 的 `review` 相）；
5. 未声明该面（`implemented_session_tools is None`）⇒ 不判（单测/fixture 的既有口径）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from packages.application.ports import CatalogSnapshot, PreflightContext
from packages.application.preflight.checks import check_session_tool_coverage
from packages.application.protocol_compile.compiler import compile_protocol
from packages.domain.protocols import CompiledRunPlan, PreflightFinding, SessionToolBinding
from packages.domain.tasks import ReportAssemblySpec
from tests.application.protocol_fixtures import catalog, context, protocol


def _plan_with(
    bindings: list[SessionToolBinding],
) -> tuple[CompiledRunPlan, CatalogSnapshot]:
    base = protocol()
    phase = replace(base.phases[0], session_tool_bindings=bindings)
    snapshot = catalog()
    result = compile_protocol(replace(base, phases=[phase]), snapshot, context().project)
    assert result.plan is not None, result.findings
    return result.plan, snapshot


def _codes(findings: Sequence[PreflightFinding]) -> list[str]:
    return [finding.code for finding in findings]


def test_a_missing_binding_is_named_by_capability() -> None:
    """反证一：会话面上的 provider 没有绑定 ⇒ 红，且判词**点名**它声明的能力。"""
    plan, snapshot = _plan_with([])
    findings = check_session_tool_coverage(
        plan, replace(context(snapshot), implemented_session_tools=frozenset({"literature.search"}))
    )
    assert _codes(findings) == ["TOOL_UNAVAILABLE"], findings
    assert "fixture-tools" in findings[0].message
    assert "literature.search" in findings[0].message, findings[0].message
    assert findings[0].subject_ref == "phase:collect"


def test_a_binding_to_an_unimplemented_name_is_named() -> None:
    """反证二：绑定指向**没有实现**的工具名 ⇒ 红，判词点名那个名字。"""
    binding = SessionToolBinding(provider_id="fixture-tools", tool_name="literature.search.unwired")
    plan, snapshot = _plan_with([binding])
    findings = check_session_tool_coverage(
        plan, replace(context(snapshot), implemented_session_tools=frozenset({"literature.search"}))
    )
    assert _codes(findings) == ["TOOL_UNAVAILABLE"], findings
    assert "literature.search.unwired" in findings[0].message


def test_a_binding_outside_the_session_face_is_named() -> None:
    """绑定越界（provider 不在本相工具面）⇒ 红（运行期会 ValueError，这里提前判）。"""
    bindings = [
        SessionToolBinding(provider_id="fixture-tools", tool_name="literature.search"),
        SessionToolBinding(provider_id="ghost-tools", tool_name="literature.search"),
    ]
    plan, snapshot = _plan_with(bindings)
    findings = check_session_tool_coverage(
        plan, replace(context(snapshot), implemented_session_tools=frozenset({"literature.search"}))
    )
    assert _codes(findings) == ["TOOL_UNAVAILABLE"], findings
    assert "ghost-tools" in findings[0].message


def test_a_fully_bound_session_face_passes() -> None:
    """反证：绑定与实现都齐全 ⇒ 绿。"""
    binding = SessionToolBinding(provider_id="fixture-tools", tool_name="literature.search")
    plan, snapshot = _plan_with([binding])
    findings = check_session_tool_coverage(
        plan, replace(context(snapshot), implemented_session_tools=frozenset({"literature.search"}))
    )
    assert findings == [], findings


def test_an_undeclared_face_skips_the_check() -> None:
    """未声明 `implemented_session_tools` ⇒ 不判（与 provider_health 未注入同口径）。"""
    plan, snapshot = _plan_with([])
    findings = check_session_tool_coverage(plan, context(snapshot))
    assert findings == [], findings


def test_a_phase_that_does_not_build_a_session_is_skipped() -> None:
    """确定性执行体接管的相（契约声明 `report`）不判会话面。"""
    base = protocol()
    snapshot = catalog()
    contracts = dict(snapshot.task_contracts)
    contracts["research"] = replace(contracts["research"], report=ReportAssemblySpec())
    deterministic = replace(snapshot, task_contracts=contracts)
    result = compile_protocol(base, deterministic, context().project)
    assert result.plan is not None, result.findings
    findings = check_session_tool_coverage(
        result.plan, replace(context(deterministic), implemented_session_tools=frozenset())
    )
    assert findings == [], findings


# ── 真实出厂资产：正向（全绑定）与反向（删一条绑定）────────────────────────────


def _example_catalog() -> CatalogSnapshot:
    from adapters.contracts import (
        load_agents,
        load_budget_policies,
        load_llm_endpoints,
        load_model_profiles,
        load_models,
        load_policy,
        load_roles,
        load_skills,
        load_task_contracts,
        load_team_templates,
        load_tool_providers,
        load_workspaces,
    )

    return CatalogSnapshot(
        roles=load_roles("examples/config/roles.yaml"),
        agents=load_agents("examples/config/agents.yaml"),
        team_templates=load_team_templates("examples/config/team_templates.yaml"),
        models=load_models("examples/config/models.yaml"),
        model_profiles=load_model_profiles("examples/config/model_profiles.yaml"),
        task_contracts=load_task_contracts("examples/contracts/task_contracts.yaml"),
        endpoints=load_llm_endpoints("examples/config/llm_endpoints.yaml"),
        tool_providers=load_tool_providers("examples/config/tool_providers.yaml"),
        workspaces=load_workspaces("examples/config/backends.yaml"),
        budget_policies=load_budget_policies("examples/config/budgets.yaml"),
        policy=load_policy("examples/config/policy.yaml"),
        skills=load_skills("examples/config/skills.yaml"),
    )


def _production_like_context(snapshot: CatalogSnapshot) -> PreflightContext:
    """与两条生产路径同源的「已实现会话工具」集合（实例 + 声明都在场）。"""
    from services.api.session_tool_support import production_implemented_session_tools
    from tests.application.protocol_fixtures import context as fixture_context

    ctx = fixture_context(snapshot)
    # 生产组合根手里的实例：canonical 读面（两个别名）+ 出厂检索面 + 会话租约分配面
    # （GOAL-20261215-126 EC-01：旗舰协议的评审格绑定了写/执行两个工具名 ⇒ 生产上下文必须
    # 带上产品根本来就会传的 `session_workspaces`，否则读到的不是生产实现面）。
    instances = {"ncbi_eutils": object(), "europe_pmc": object()}
    return replace(
        ctx,
        policy_evaluator=None,
        implemented_session_tools=production_implemented_session_tools(
            provider_specs=snapshot.tool_providers,
            extra_providers=instances,
            session_workspaces=object(),
        ),
    )


def _manuscript_plan() -> tuple[CompiledRunPlan, CatalogSnapshot]:
    from adapters.contracts.protocol_loaders import load_protocol

    snapshot = _example_catalog()
    result = compile_protocol(
        load_protocol("examples/protocols/direction_to_manuscript_v1.yaml"),
        snapshot,
        context().project,
    )
    assert result.plan is not None, result.findings
    return result.plan, snapshot


def test_the_real_manuscript_protocol_passes_with_its_declared_bindings() -> None:
    plan, snapshot = _manuscript_plan()
    findings = check_session_tool_coverage(plan, _production_like_context(snapshot))
    assert findings == [], [(f.code, f.message) for f in findings]


def test_deleting_one_real_binding_is_caught_and_named() -> None:
    """删掉 `review` 相的 `europe_pmc → literature.read` ⇒ 红且点名该能力。

    GOAL-20261215-127 EC-01（按相收紧，逐条写理由）：本判据原先只删 `review` 一处绑定、
    期望恰 1 条 finding；按相收紧后旗舰协议的 `plan` / `manuscript` / `submission`
    也绑定同一 provider（写/执行扩到会话相），同一删除会命中每个绑定了 `europe_pmc`
    的会话相 ⇒ 断言从「恰 1 条、落在 review」改为「每条落点都该点名 europe_pmc 与
    literature.read，且包含 review」——强度不降（仍逐条点名缺哪个 provider 与能力）。
    """
    from adapters.contracts.protocol_loaders import load_protocol

    snapshot = _example_catalog()
    base = load_protocol("examples/protocols/direction_to_manuscript_v1.yaml")
    phases = [
        replace(
            phase,
            session_tool_bindings=[
                item for item in phase.session_tool_bindings if item.provider_id != "europe_pmc"
            ],
        )
        for phase in base.phases
    ]
    result = compile_protocol(replace(base, phases=phases), snapshot, context().project)
    assert result.plan is not None, result.findings
    findings = check_session_tool_coverage(result.plan, _production_like_context(snapshot))
    assert findings, "删掉 europe_pmc 绑定后必须判红"
    review = [item for item in findings if item.subject_ref == "phase:review"]
    assert len(review) == 1, [(f.subject_ref, f.message) for f in findings]
    for item in findings:
        assert "europe_pmc" in item.message, item.message
        assert "literature.read" in item.message, item.message
    assert "literature.read" in review[0].message, review[0].message


__all__: tuple[str, ...] = ()
