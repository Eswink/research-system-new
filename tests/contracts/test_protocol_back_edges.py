"""GOAL-20261129-118 EC-01：L2 回边（`on_result`）的编译期判据。

判什么：

- 合法回边编译零 ERROR，`worst_case_phases` 与手算一致（基线 × Π(1 + max_iterations)）；
- 五类非法各一条反证臂，逐条点名 finding code：
  未知目标 / 非上游目标 / 缺或非法 `max_iterations` / 最坏相数超 `MAX_PHASES` /
  与装配面 `RoundLoop` 共存；
- 同一相的两条回边不得声明同一个 `when`（一次失败只命中一条）；
- `on_result` 进语义摘要（只改上限 ⇒ `plan.digest()` 变）；
- 缺省（未声明 `on_result`）⇒ 最坏相数 == 相数，既有语义逐字不变。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from adapters.contracts.protocol_text_loader import load_protocol_from_text
from packages.application.protocol_compile import CompileResult, compile_protocol
from packages.application.run_orchestration.round_loop import RoundLoop
from packages.domain.core import Version
from packages.domain.protocols import (
    BackEdgeWhen,
    CompileFindingCode,
    FindingSeverity,
    PhaseBackEdge,
    PhaseStrategy,
    PreflightFinding,
    ProtocolDefinition,
    ProtocolPhase,
    RoleRequirement,
)
from tests.application import protocol_fixtures as fixtures

_COLLECT = ProtocolPhase(
    id="collect",
    strategy=PhaseStrategy.SINGLE_AGENT,
    required_roles=[RoleRequirement("researcher", 1, 1)],
    required_capabilities=["literature.search"],
    task_contract="research",
)


def _protocol(
    edges: tuple[PhaseBackEdge, ...] = (), *, extra_phases: int = 0
) -> ProtocolDefinition:
    phases = [
        _COLLECT,
        ProtocolPhase(
            id="report",
            strategy=PhaseStrategy.SINGLE_AGENT,
            depends_on=["collect"],
            on_result=list(edges),
        ),
    ]
    previous = "report"
    for index in range(extra_phases):
        phase_id = f"stage_{index}"
        phases.append(
            ProtocolPhase(id=phase_id, strategy=PhaseStrategy.SINGLE_AGENT, depends_on=[previous])
        )
        previous = phase_id
    return ProtocolDefinition(id="back_edge_protocol", version=Version("0.1.0"), phases=phases)


def _compile(protocol: ProtocolDefinition, loops: tuple[RoundLoop, ...] = ()) -> CompileResult:
    return compile_protocol(
        protocol, fixtures.catalog(), fixtures.context().project, round_loops=loops
    )


def _errors(result: CompileResult, code: CompileFindingCode) -> list[PreflightFinding]:
    return [
        finding
        for finding in result.findings
        if finding.severity is FindingSeverity.ERROR and finding.code == code.value
    ]


def test_legal_back_edge_compiles_with_hand_computed_worst_case() -> None:
    edge = PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 2)
    result = _compile(_protocol((edge,)))
    errors = [item for item in result.findings if item.severity is FindingSeverity.ERROR]
    assert errors == [], errors
    assert result.plan is not None
    # 2 相 × (1 + 2) = 6（手算；不是回读实现）。
    assert result.plan.worst_case_phases == 6
    compiled = {phase.id: phase for phase in result.plan.phases}
    assert compiled["report"].on_result == (edge,)
    assert compiled["collect"].on_result == ()


def test_absent_back_edge_keeps_the_baseline_count() -> None:
    result = _compile(_protocol())
    assert result.plan is not None
    assert result.plan.worst_case_phases == 2
    assert all(not phase.on_result for phase in result.plan.phases)


def test_unknown_goto_is_named() -> None:
    result = _compile(_protocol((PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "ghost", 1),)))
    (finding,) = _errors(result, CompileFindingCode.BACK_EDGE_UNKNOWN_TARGET)
    assert "ghost" in finding.message
    assert finding.subject_ref == "phase:report"


def test_non_upstream_goto_is_named() -> None:
    # collect -> report -> stage_0：collect 回跳到 stage_0 是**下游**，必须拒绝。
    protocol = _protocol((), extra_phases=1)
    back_edge = PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "stage_0", 1)
    phases = [replace(protocol.phases[0], on_result=[back_edge]), *protocol.phases[1:]]
    result = _compile(ProtocolDefinition(protocol.id, protocol.version, phases))
    (finding,) = _errors(result, CompileFindingCode.BACK_EDGE_NOT_UPSTREAM)
    assert "stage_0" in finding.message
    assert finding.subject_ref == "phase:collect"


@pytest.mark.parametrize("bound", [None, 0])
def test_missing_or_non_positive_iterations_is_named(bound: int | None) -> None:
    result = _compile(_protocol((PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", bound),)))
    (finding,) = _errors(result, CompileFindingCode.BACK_EDGE_ITERATION_BOUND)
    assert "max_iterations" in finding.message
    assert finding.subject_ref == "phase:report"


def test_worst_case_ceiling_is_named_at_the_boundary() -> None:
    allowed = _compile(_protocol((PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 31),)))
    assert _errors(allowed, CompileFindingCode.BACK_EDGE_PHASE_CEILING) == []
    assert allowed.plan is not None and allowed.plan.worst_case_phases == 64

    refused = _compile(_protocol((PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 32),)))
    (finding,) = _errors(refused, CompileFindingCode.BACK_EDGE_PHASE_CEILING)
    assert refused.plan is not None and refused.plan.worst_case_phases == 66
    assert "MAX_PHASES" in finding.message


def test_round_loop_coexistence_is_refused_only_when_declared() -> None:
    edge = PhaseBackEdge(BackEdgeWhen.AUDIT_INCOMPLETE, "collect", 1)
    loop = RoundLoop(phases=("collect", "report"), max_rounds=2)
    refused = _compile(_protocol((edge,)), loops=(loop,))
    (finding,) = _errors(refused, CompileFindingCode.BACK_EDGE_ROUND_LOOP_CONFLICT)
    assert "collect" in finding.message
    # 同一协议、同一回边，但装配面没有循环声明 ⇒ 不误判。
    unlooped = _compile(_protocol((edge,)))
    assert _errors(unlooped, CompileFindingCode.BACK_EDGE_ROUND_LOOP_CONFLICT) == []


def test_duplicate_when_is_refused_by_the_domain() -> None:
    with pytest.raises(ValueError, match="triggers must be unique"):
        ProtocolPhase(
            id="report",
            strategy=PhaseStrategy.SINGLE_AGENT,
            on_result=[
                PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 1),
                PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 2),
            ],
        )


def test_the_bound_reaches_the_plan_digest() -> None:
    one = _compile(_protocol((PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 1),)))
    two = _compile(_protocol((PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 2),)))
    assert one.plan is not None and two.plan is not None
    assert one.plan.worst_case_phases != two.plan.worst_case_phases
    assert one.plan.digest() != two.plan.digest()


_YAML = """
id: back_edge_yaml_v0_1_0
version: 0.1.0
phases:
  - id: collect
    strategy: single_agent
  - id: report
    strategy: single_agent
    depends_on: [collect]
    on_result:
      - when: gate_rejected
        goto: collect
        max_iterations: 2
"""


def test_yaml_parses_on_result_and_refuses_illegal_shapes() -> None:
    protocol = load_protocol_from_text(_YAML)
    assert protocol.phases[1].on_result == [PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", 2)]
    with pytest.raises(ValueError, match="max_iterations"):
        load_protocol_from_text(_YAML.replace("        max_iterations: 2\n", ""))
    with pytest.raises(ValueError, match="gate_rejected"):
        load_protocol_from_text(_YAML.replace("gate_rejected", "always"))
    duplicated = _YAML.replace(
        "      - when: gate_rejected\n        goto: collect\n        max_iterations: 2\n",
        "      - when: gate_rejected\n        goto: collect\n        max_iterations: 2\n"
        "      - when: gate_rejected\n        goto: collect\n        max_iterations: 1\n",
    )
    with pytest.raises(ValueError, match="triggers must be unique"):
        load_protocol_from_text(duplicated)


#: GOAL-20261201-121 EC-04：**只** authored 协议声明实验回边（旗舰协议不加：
#: 12×4=48，再加 1 会变 96 > 64）。
_AUTHORED = "examples/protocols/authored_experiment_v1.yaml"


def test_the_authored_protocol_declares_the_experiment_back_edge_within_the_phase_bound() -> None:
    """实验相声明 `experiment_failed → plan, max_iterations=2`；最坏相数 = 2×3 = 6 ≤ 64。"""
    from adapters.contracts.protocol_loaders import load_protocol
    from packages.application.protocol_compile.back_edges import worst_case_phases
    from packages.domain.protocols import MAX_PROTOCOL_PHASES

    protocol = load_protocol(_AUTHORED)
    experiment = next(phase for phase in protocol.phases if phase.id == "experiment")
    assert experiment.on_result == [
        PhaseBackEdge(BackEdgeWhen.EXPERIMENT_FAILED, "plan", max_iterations=2)
    ]
    assert worst_case_phases(protocol) == 6
    assert worst_case_phases(protocol) <= MAX_PROTOCOL_PHASES


def test_the_flagship_protocol_does_not_gain_the_experiment_back_edge() -> None:
    """旗舰协议的 experiment 相**不**声明它（加了会越 64 相上界）。"""
    from adapters.contracts.protocol_loaders import load_protocol

    protocol = load_protocol("examples/protocols/direction_to_manuscript_v1.yaml")
    for phase in protocol.phases:
        triggers = [edge.when for edge in phase.on_result]
        assert BackEdgeWhen.EXPERIMENT_FAILED not in triggers, phase.id
