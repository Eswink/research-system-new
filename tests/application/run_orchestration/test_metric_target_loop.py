"""GOAL-20261220-131 EC-05：协议级目标循环（`METRIC_TARGET_MET` + `target_not_met` 回边）。

判什么（每条带反证臂）：

1. **验收判据**：`METRIC_TARGET_MET` 在 `AcceptanceCriterionType` + schema + 求值器落地；
   `metrics` 里指标值满足 operator/threshold ⇒ PASS；不满足 ⇒ FAIL 且判词逐字带读数；
   缺 metric/operator/threshold ⇒ fail-closed；指标缺失 ⇒ 点名 missing。
   不复用 `REVIEW_SCORE`（判据词表新增独立成员）。
2. **回边触发闭集**：`BackEdgeWhen.TARGET_NOT_MET` 在枚举 + schema + loader；
   `classify_rejection(target_not_met=True)` 命中 `target_not_met`（不与其他触发串台）。
3. **生产者**：`metric_target_not_met(gate)` 在 `METRIC_TARGET_MET` 判负时为真（其他判负为假）。
4. **有界**：`BackEdgeState.can_reenter` 只允许最多 `max_iterations` 次；超限 ⇒ 不再回边；
   `exact_worst_case_phases` 对声明 target_not_met 的 2 相循环是确定上界且 ≤ 64。
5. **零回归**：未声明 `METRIC_TARGET_MET` / `target_not_met` 的协议与合约行为逐字不变。
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from packages.application.run_orchestration.back_edges_runtime import (
    BackEdgeState,
    PhaseRejection,
    classify_rejection,
    rejection_for,
)
from packages.application.run_orchestration.task_phase_helpers import metric_target_not_met
from packages.domain.acceptance import CriterionInputs, evaluate_criterion
from packages.domain.core import Version
from packages.domain.enums import AcceptanceCriterionType, ComparisonOperator
from packages.domain.protocols import (
    BackEdgeWhen,
    PhaseBackEdge,
    PhaseStrategy,
    ProtocolDefinition,
    ProtocolPhase,
)
from packages.domain.tasks import AcceptanceCriterion


def _criterion() -> AcceptanceCriterion:
    return AcceptanceCriterion(
        type=AcceptanceCriterionType.METRIC_TARGET_MET,
        metric="accuracy",
        operator=ComparisonOperator.GTE,
        threshold=Decimal("0.8"),
    )


def _inputs(value: Decimal | None) -> CriterionInputs:
    metrics = {} if value is None else {"accuracy": value}
    return CriterionInputs(metrics=metrics)


def test_metric_target_met_passes_when_the_metric_meets_the_threshold() -> None:
    verdict = evaluate_criterion(_criterion(), _inputs(Decimal("0.85")))
    assert verdict.passed is True
    assert "accuracy=0.85" in verdict.reason


def test_metric_target_met_fails_and_names_the_reading() -> None:
    verdict = evaluate_criterion(_criterion(), _inputs(Decimal("0.5")))
    assert verdict.passed is False
    assert "accuracy=0.5" in verdict.reason and "0.8" in verdict.reason


def test_metric_target_met_is_fail_closed_when_the_metric_is_missing() -> None:
    verdict = evaluate_criterion(_criterion(), _inputs(None))
    assert verdict.passed is False
    assert "accuracy missing" in verdict.reason
    incomplete = AcceptanceCriterion(type=AcceptanceCriterionType.METRIC_TARGET_MET, metric="m")
    assert evaluate_criterion(incomplete, CriterionInputs()).passed is False


def test_metric_target_met_is_its_own_criterion_type() -> None:
    names = {item.name for item in AcceptanceCriterionType}
    assert "METRIC_TARGET_MET" in names and "REVIEW_SCORE" in names
    assert AcceptanceCriterionType.METRIC_TARGET_MET.value == "METRIC_TARGET_MET"


def test_target_not_met_is_a_classifier_trigger_that_does_not_bleed() -> None:
    found = classify_rejection(gate_rejected=False, failure_category=None, target_not_met=True)
    assert found is BackEdgeWhen.TARGET_NOT_MET
    other = classify_rejection(gate_rejected=True, failure_category=None)
    assert other is BackEdgeWhen.GATE_REJECTED
    assert BackEdgeWhen.TARGET_NOT_MET.value == "target_not_met"


def test_metric_target_not_met_producer_is_true_only_for_that_criterion() -> None:
    class _Eval:
        def __init__(self, ctype: object, passed: bool) -> None:
            self.criterion_type = ctype
            self.passed = passed

    class _Gate:
        def __init__(self, evaluations: tuple[object, ...]) -> None:
            self.evaluations = evaluations

    target_failed = _Gate((_Eval(AcceptanceCriterionType.METRIC_TARGET_MET, False),))
    assert metric_target_not_met(target_failed) is True
    target_passed = _Gate((_Eval(AcceptanceCriterionType.METRIC_TARGET_MET, True),))
    assert metric_target_not_met(target_passed) is False
    other_failed = _Gate((_Eval(AcceptanceCriterionType.ARTIFACT_EXISTS, False),))
    assert metric_target_not_met(other_failed) is False


def _protocol_with_target_back_edge() -> ProtocolDefinition:
    return ProtocolDefinition(
        id="goal-target-loop-v1",
        version=Version("1.0.0"),
        phases=[
            ProtocolPhase(id="plan", strategy=PhaseStrategy.SINGLE_AGENT),
            ProtocolPhase(
                id="experiment",
                strategy=PhaseStrategy.SINGLE_AGENT,
                depends_on=["plan"],
                on_result=[
                    PhaseBackEdge(when=BackEdgeWhen.TARGET_NOT_MET, goto="plan", max_iterations=2)
                ],
            ),
        ],
    )


def _state_for(protocol: ProtocolDefinition) -> BackEdgeState | None:
    return BackEdgeState.from_plan(
        SimpleNamespace(
            phases=[
                SimpleNamespace(id=phase.id, on_result=tuple(phase.on_result))
                for phase in protocol.phases
            ],
            stop_conditions=(),
        )
    )


def test_a_target_not_met_rejection_reenters_the_upstream_phase() -> None:
    protocol = _protocol_with_target_back_edge()
    state = _state_for(protocol)
    assert state is not None
    rejection = rejection_for(
        state,
        run_id="run-1",
        phase_id="experiment",
        task_id="task-1",
        verdict_text="METRIC_TARGET_MET: accuracy=0.5 GTE 0.8",
        target_not_met=True,
    )
    assert isinstance(rejection, PhaseRejection)
    assert rejection.trigger is BackEdgeWhen.TARGET_NOT_MET


def test_the_target_loop_is_bounded_by_max_iterations() -> None:
    state = BackEdgeState(
        declarations={
            "experiment": (
                PhaseBackEdge(when=BackEdgeWhen.TARGET_NOT_MET, goto="plan", max_iterations=2),
            )
        }
    )
    state.enter("experiment")
    assert state.can_reenter("experiment", BackEdgeWhen.TARGET_NOT_MET) is True
    state.entries["experiment"] = 3  # 2 reentries consumed
    assert state.can_reenter("experiment", BackEdgeWhen.TARGET_NOT_MET) is False


def test_exact_dp_ceiling_for_the_target_loop_stays_within_64() -> None:
    from packages.application.protocol_compile.back_edges import exact_worst_case_phases

    protocol = _protocol_with_target_back_edge()
    worst = exact_worst_case_phases(protocol)
    assert worst == 1 + 1 + 2 * 2, worst
    assert worst <= 64


def test_a_protocol_without_declarations_is_unchanged() -> None:
    from packages.application.protocol_compile.back_edges import exact_worst_case_phases

    protocol = ProtocolDefinition(
        id="plain-v1",
        version=Version("1.0.0"),
        phases=[
            ProtocolPhase(id="plan", strategy=PhaseStrategy.SINGLE_AGENT),
            ProtocolPhase(
                id="experiment", strategy=PhaseStrategy.SINGLE_AGENT, depends_on=["plan"]
            ),
        ],
    )
    assert exact_worst_case_phases(protocol) == 2
    assert _state_for(protocol) is None


def test_the_target_not_met_trigger_reaches_the_schema_loader_enum() -> None:
    root = Path(__file__).resolve().parents[3]
    protocol_schema = json.loads(
        (root / "schemas" / "protocol.schema.json").read_text(encoding="utf-8")
    )
    task_schema = json.loads(
        (root / "schemas" / "task-contract.schema.json").read_text(encoding="utf-8")
    )
    whens = protocol_schema["$defs"]["phaseBackEdge"]["properties"]["when"]["enum"]
    assert "target_not_met" in whens, whens
    types = task_schema["$defs"]["acceptanceCriterion"]["properties"]["type"]["enum"]
    assert "METRIC_TARGET_MET" in types, types
