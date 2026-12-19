"""GOAL-20261129-118 EC-01：L2 回边（`on_result`）的编译期判据。

判什么：

- 合法回边编译零 ERROR，`worst_case_phases` 与手算一致（GOAL-130 EC-03 起为**精确
  记忆化 DP**；闭式上界降为旁证读数 `upper_bound`）；
- 五类非法各一条反证臂，逐条点名 finding code：
  未知目标 / 非上游目标 / 缺或非法 `max_iterations` / 最坏相数超 `MAX_PHASES` /
  与装配面 `RoundLoop` 共存；
- 同一相的两条回边不得声明同一个 `when`（一次失败只命中一条）；
- `on_result` 进语义摘要（只改上限 ⇒ `plan.digest()` 变）；
- 缺省（未声明 `on_result`）⇒ 最坏相数 == 相数，既有语义逐字不变。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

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


#: GOAL-20261201-121 EC-04：authored 协议声明实验回边；GOAL-129 EC-04 起旗舰也声明
#: （新界下 48 ≤ 64，旧的乘积式会算成 96）。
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


def test_the_flagship_protocol_declares_the_experiment_back_edge_within_the_phase_bound() -> None:
    """GOAL-130 EC-03：旗舰封顶值 = 精确记忆化 DP = 32（闭式 48 降为旁证读数）。

    旗舰四条回边：review→plan 1×9、report→manuscript 3×6、experiment→plan 1×9
    闭式 = 12 + 9 + 18 + 9 = 48（`upper_bound`）；精确 DP = 32（`worst_case_phases`）≤ 64。
    """
    from adapters.contracts.protocol_loaders import load_protocol
    from packages.application.protocol_compile.back_edges import upper_bound, worst_case_phases
    from packages.domain.protocols import MAX_PROTOCOL_PHASES

    protocol = load_protocol("examples/protocols/direction_to_manuscript_v1.yaml")
    experiment = next(phase for phase in protocol.phases if phase.id == "experiment")
    assert experiment.on_result == [
        PhaseBackEdge(BackEdgeWhen.EXPERIMENT_FAILED, "plan", max_iterations=1)
    ]
    assert worst_case_phases(protocol) == 32
    assert upper_bound(protocol) == 48
    assert worst_case_phases(protocol) <= MAX_PROTOCOL_PHASES


def _chain(count: int) -> list[ProtocolPhase]:
    """`phase_0 → … → phase_{count-1}` 的线性链（无边）。"""
    phases = [ProtocolPhase(id="phase_0", strategy=PhaseStrategy.SINGLE_AGENT)]
    for index in range(1, count):
        phases.append(
            ProtocolPhase(
                id=f"phase_{index}",
                strategy=PhaseStrategy.SINGLE_AGENT,
                depends_on=[f"phase_{index - 1}"],
            )
        )
    return phases


def _chain_with_edge(count: int, failing: int, goto: int, bound: int) -> ProtocolDefinition:
    phases = _chain(count)
    phases[failing] = replace(
        phases[failing],
        on_result=[PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, f"phase_{goto}", bound)],
    )
    return ProtocolDefinition(id="suffix_protocol", version=Version("0.1.0"), phases=phases)


def test_the_goto_aware_bound_accepts_what_the_old_product_formula_refused() -> None:
    """GOAL-129 EC-01 反证：旧乘积式拒绝、新界接受的协议必须可编译。

    12 相链，末相回 `phase_3`（后缀 9）k=5：旧式 12 × (1 + 5) = 72 > 64，
    精确 DP（单回边时与 goto 感知闭式相同）= 12 + 5 × 9 = 57 ≤ 64。
    """
    from packages.application.protocol_compile.back_edges import worst_case_phases
    from packages.domain.protocols import MAX_PROTOCOL_PHASES

    protocol = _chain_with_edge(12, failing=11, goto=3, bound=5)
    assert 12 * (1 + 5) > MAX_PROTOCOL_PHASES
    assert worst_case_phases(protocol) == 12 + 5 * 9
    result = _compile(protocol)
    assert _errors(result, CompileFindingCode.BACK_EDGE_PHASE_CEILING) == []
    assert result.plan is not None and result.plan.worst_case_phases == 57


def test_the_ceiling_uses_the_exact_dp_not_the_closed_form() -> None:
    """GOAL-130 EC-03 反证：闭式上界 > 64 而精确 DP ≤ 64 ⇒ 仍接受（封顶取 DP 更紧）。

    10 相链、五条回边：闭式 `upper_bound` = 96 > 64，精确 DP = 41 ≤ 64（实测值）。
    若封顶值退回闭式 ⇒ 本用例会判 `BACK_EDGE_PHASE_CEILING` 红。
    """
    from packages.application.protocol_compile.back_edges import (
        exact_worst_case_phases,
        upper_bound,
    )
    from packages.domain.protocols import MAX_PROTOCOL_PHASES

    phases = _chain(10)
    spec = {
        1: [
            PhaseBackEdge(BackEdgeWhen.REVIEW_REJECTED, "phase_0", 1),
            PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "phase_1", 2),
        ],
        2: [
            PhaseBackEdge(BackEdgeWhen.EXPERIMENT_FAILED, "phase_2", 2),
            PhaseBackEdge(BackEdgeWhen.AUDIT_INCOMPLETE, "phase_1", 1),
        ],
        5: [
            PhaseBackEdge(BackEdgeWhen.REVIEW_REJECTED, "phase_0", 1),
            PhaseBackEdge(BackEdgeWhen.EXPERIMENT_FAILED, "phase_5", 1),
        ],
        8: [PhaseBackEdge(BackEdgeWhen.REVIEW_UNAVAILABLE, "phase_2", 2)],
        9: [PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "phase_9", 2)],
    }
    for position, edges in spec.items():
        phases[position] = replace(phases[position], on_result=edges)
    protocol = ProtocolDefinition(id="dp_tighter", version=Version("0.1.0"), phases=phases)
    assert upper_bound(protocol) > MAX_PROTOCOL_PHASES
    exact = exact_worst_case_phases(protocol)
    assert exact == 41 <= MAX_PROTOCOL_PHASES
    result = _compile(protocol)
    assert _errors(result, CompileFindingCode.BACK_EDGE_PHASE_CEILING) == []
    assert result.plan is not None and result.plan.worst_case_phases == exact


def test_a_protocol_whose_exact_dp_exceeds_the_ceiling_is_named() -> None:
    """GOAL-129 EC-01 反证：DP 超 64 ⇒ `BACK_EDGE_PHASE_CEILING` 点名（单回边时新旧同值）。"""
    from packages.application.protocol_compile.back_edges import exact_worst_case_phases
    from packages.domain.protocols import MAX_PROTOCOL_PHASES

    protocol = _chain_with_edge(12, failing=11, goto=0, bound=5)
    # 末相回首相：每个事件都重跑整份协议 ⇒ DP = 12 + 5 × 12 = 72，紧且超限。
    assert exact_worst_case_phases(protocol) == 72 > MAX_PROTOCOL_PHASES
    result = _compile(protocol)
    (finding,) = _errors(result, CompileFindingCode.BACK_EDGE_PHASE_CEILING)
    assert "MAX_PHASES" in finding.message


@pytest.mark.parametrize("bound", [2, 31])
def test_a_single_back_edge_keeps_the_old_product_formula(bound: int) -> None:
    """单回边：旧乘积式与 goto 感知上界**逐字相同**（6 / 64 两个边界值照旧）。"""
    from packages.application.protocol_compile.back_edges import (
        exact_worst_case_phases,
        upper_bound,
        worst_case_phases,
    )

    edge = PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "collect", bound)
    protocol = _protocol((edge,))
    assert worst_case_phases(protocol) == 2 * (1 + bound)
    assert exact_worst_case_phases(protocol) == 2 * (1 + bound)
    assert upper_bound(protocol) == 2 * (1 + bound)


def test_the_exact_dp_never_exceeds_the_closed_form_on_shipped_protocols() -> None:
    """GOAL-130 EC-03：`upper_bound` 是闭式上界，`worst_case_phases` 取精确 DP。

    旗舰（含 EC-04 的实验回边）：闭式 12 + 1×9 + 3×6 + 1×9 = 48；精确 DP = 32。
    差额来自运行期在判负相 `return _reenter(...)`：当遍在判负相之后的剩余相不再
    单独执行（它们在重入后缀里补跑一次），闭式却按「每个事件都完整重跑后缀」计数。
    """
    from adapters.contracts.protocol_loaders import load_protocol
    from packages.application.protocol_compile.back_edges import (
        exact_worst_case_phases,
        upper_bound,
        worst_case_phases,
    )

    for path in sorted(Path("examples/protocols").glob("*.yaml")):
        protocol = load_protocol(f"examples/protocols/{path.name}")
        closed = upper_bound(protocol)
        exact = exact_worst_case_phases(protocol)
        assert worst_case_phases(protocol) == exact, path.name
        assert exact <= closed, path.name
        if path.name == "direction_to_manuscript_v1.yaml":
            assert (closed, exact) == (48, 32), path.name
        else:
            assert exact == closed, path.name


def test_the_exact_dp_sees_the_truncated_pass() -> None:
    """3 相链、`phase_1→0` 与 `phase_2→0` 各 k=1：闭式 9，精确 8（首遍在 phase_1 截断）。"""
    from packages.application.protocol_compile.back_edges import (
        exact_worst_case_phases,
        upper_bound,
        worst_case_phases,
    )

    phases = _chain(3)
    phases[1] = replace(
        phases[1], on_result=[PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "phase_0", 1)]
    )
    phases[2] = replace(
        phases[2], on_result=[PhaseBackEdge(BackEdgeWhen.REVIEW_UNAVAILABLE, "phase_0", 1)]
    )
    protocol = ProtocolDefinition(id="truncation_protocol", version=Version("0.1.0"), phases=phases)
    assert upper_bound(protocol) == 3 + 3 + 3
    assert exact_worst_case_phases(protocol) == 8
    assert worst_case_phases(protocol) == 8
