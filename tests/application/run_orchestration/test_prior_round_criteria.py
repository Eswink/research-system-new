"""GOAL-20261218-130 EC-04 / EC-05：两项上一轮事实的验收判据。

`PRIOR_RETRIEVAL_CITED`（EC-04）—— 有上一轮检索标识符时，立题交付物正文必须至少引用一条；
无上一轮 ⇒ **不适用**（判过并点名理由，不空真、不误杀）。

`PRIOR_REVIEW_ADDRESSED`（EC-05）—— 有可归因上一轮判词锚点时，立题交付物正文必须至少引用
一条；无判词 ⇒ **不适用**（判过并点名理由）。

两向按压：有材料零引用 ⇒ 判负并点名；改上一轮标识符 / 锚点 ⇒ 判负随之变化；无上一轮 ⇒
不适用带理由；未声明该判据的合约行为不变；合约面声明了这两条判据。
"""

from __future__ import annotations

from packages.domain.acceptance import (
    CriterionInputs,
    evaluate_contract,
    evaluate_criterion,
)
from packages.domain.enums import AcceptanceCriterionType
from packages.domain.tasks import AcceptanceCriterion

_RETRIEVAL = AcceptanceCriterion(
    type=AcceptanceCriterionType.PRIOR_RETRIEVAL_CITED, artifact="research_question"
)
_REVIEW = AcceptanceCriterion(
    type=AcceptanceCriterionType.PRIOR_REVIEW_ADDRESSED, artifact="research_question"
)


def _deliverable(text: str) -> CriterionInputs:
    return CriterionInputs(
        artifacts={"research_question": {"content": text}},
        structured_output={"research_question": {"content": text}},
    )


def test_prior_retrieval_cited_passes_when_an_identifier_is_quoted() -> None:
    inputs = _deliverable("The question builds on PMID 39284801.")
    inputs = CriterionInputs(
        artifacts=inputs.artifacts,
        structured_output=inputs.structured_output,
        prior_retrieval_identifiers=("39284801",),
    )
    verdict = evaluate_criterion(_RETRIEVAL, inputs)
    assert verdict.passed is True
    assert "39284801" in verdict.reason


def test_prior_retrieval_cited_rejects_zero_citation_and_names_the_identifiers() -> None:
    inputs = CriterionInputs(
        artifacts={"research_question": {"content": "A question with no identifier."}},
        prior_retrieval_identifiers=("39284801", "10.1371/journal.pcbi.1013215"),
    )
    verdict = evaluate_criterion(_RETRIEVAL, inputs)
    assert verdict.passed is False
    assert "39284801" in verdict.reason


def test_prior_retrieval_cited_case_insensitive_match() -> None:
    inputs = CriterionInputs(
        artifacts={"research_question": {"content": "see 10.1371/JOURNAL.PCBI.1013215"}},
        prior_retrieval_identifiers=("10.1371/journal.pcbi.1013215",),
    )
    assert evaluate_criterion(_RETRIEVAL, inputs).passed is True


def test_prior_retrieval_cited_is_not_applicable_without_prior_material() -> None:
    inputs = CriterionInputs(
        artifacts={"research_question": {"content": "A question with no identifier."}},
        prior_retrieval_identifiers=None,
        prior_retrieval_reason="program has no earlier run",
    )
    verdict = evaluate_criterion(_RETRIEVAL, inputs)
    assert verdict.passed is True
    assert "not applicable" in verdict.reason
    assert "program has no earlier run" in verdict.reason


def test_prior_retrieval_cited_changes_when_the_upstream_identifier_changes() -> None:
    text = "The question builds on 39284801."
    first = CriterionInputs(
        artifacts={"research_question": {"content": text}},
        prior_retrieval_identifiers=("39284801",),
    )
    second = CriterionInputs(
        artifacts={"research_question": {"content": text}},
        prior_retrieval_identifiers=("40000002",),
    )
    assert evaluate_criterion(_RETRIEVAL, first).passed is True
    assert evaluate_criterion(_RETRIEVAL, second).passed is False


def test_prior_review_addressed_passes_when_an_anchor_is_quoted() -> None:
    inputs = CriterionInputs(
        artifacts={"research_question": {"content": "Addresses P1 and the shallow baseline."}},
        prior_review_anchors=("P1", "shallow", "REJECT"),
    )
    verdict = evaluate_criterion(_REVIEW, inputs)
    assert verdict.passed is True
    assert "P1" in verdict.reason


def test_prior_review_addressed_rejects_zero_response() -> None:
    inputs = CriterionInputs(
        artifacts={"research_question": {"content": "An unrelated question."}},
        prior_review_anchors=("P1", "shallow", "REJECT"),
    )
    verdict = evaluate_criterion(_REVIEW, inputs)
    assert verdict.passed is False
    assert "P1" in verdict.reason


def test_prior_review_addressed_is_not_applicable_without_prior_verdicts() -> None:
    inputs = CriterionInputs(
        artifacts={"research_question": {"content": "An unrelated question."}},
        prior_review_anchors=None,
        prior_review_reason="no prior run in this program",
    )
    verdict = evaluate_criterion(_REVIEW, inputs)
    assert verdict.passed is True
    assert "not applicable" in verdict.reason
    assert "no prior run in this program" in verdict.reason


def test_prior_review_addressed_changes_when_the_verdict_anchor_changes() -> None:
    text = "Addresses P1."
    first = CriterionInputs(
        artifacts={"research_question": {"content": text}},
        prior_review_anchors=("P1",),
    )
    second = CriterionInputs(
        artifacts={"research_question": {"content": text}},
        prior_review_anchors=("P2",),
    )
    assert evaluate_criterion(_REVIEW, first).passed is True
    assert evaluate_criterion(_REVIEW, second).passed is False


def test_an_undeclared_contract_is_unaffected_by_the_two_criteria() -> None:
    """未声明该判据的合约：evaluate_contract 只对它自己声明的判据求值。"""
    from packages.domain.tasks import TaskContract

    contract = TaskContract(
        id="plain",
        version="1.0.0",
        purpose="p",
        acceptance_criteria=[
            AcceptanceCriterion(type=AcceptanceCriterionType.ARTIFACT_EXISTS, artifact="x")
        ],
    )
    verdicts = evaluate_contract(
        contract.acceptance_criteria,
        CriterionInputs(artifacts={"x": {"content": "whatever"}}),
    )
    assert [item.criterion_type for item in verdicts] == [AcceptanceCriterionType.ARTIFACT_EXISTS]
    assert verdicts[0].passed is True


def test_the_question_contract_declares_both_prior_criteria() -> None:
    """合约面：`research_question_proposal` 同时声明两条新判据（都锚 `research_question`）。"""
    from adapters.contracts import load_task_contracts

    contract = load_task_contracts("examples/contracts/task_contracts.yaml")[
        "research_question_proposal"
    ]
    declared = {item.type for item in contract.acceptance_criteria}
    assert AcceptanceCriterionType.PRIOR_RETRIEVAL_CITED in declared
    assert AcceptanceCriterionType.PRIOR_REVIEW_ADDRESSED in declared
    assert AcceptanceCriterionType.ARTIFACT_EXISTS in declared


def test_orchestration_extracts_prior_identifiers_and_review_anchors() -> None:
    """Gojo 路径：视图对象 → 门输入（`prior_retrieval` / `review_outcome` 两个装配器）。"""
    from types import SimpleNamespace

    from packages.application.run_orchestration.prior_round_anchors import (
        prior_retrieval_identifiers,
        prior_retrieval_reason,
        prior_review_anchors,
        prior_review_reason,
    )

    retrieval = SimpleNamespace(
        entries=(
            SimpleNamespace(identifier="39284801", shown="a record", truncated=False),
            SimpleNamespace(identifier="39284801", shown="dup", truncated=False),
            SimpleNamespace(identifier="10.1/x", shown="another", truncated=False),
        ),
        reason=None,
    )
    assert prior_retrieval_identifiers(retrieval) == ("39284801", "10.1/x")
    assert prior_retrieval_reason(retrieval) is None
    empty = SimpleNamespace(entries=(), reason="no earlier run")
    assert prior_retrieval_identifiers(empty) is None
    assert prior_retrieval_reason(empty) == "no earlier run"

    outcome = SimpleNamespace(
        empty=False,
        prior_run_id="run-prior",
        advisory="REJECT",
        targets=("glm/model-a",),
        dissent=(
            SimpleNamespace(
                speaker="gate:reviewer_a",
                verdict="REJECT",
                detail="the baseline is too shallow to compare",
            ),
        ),
        reason="carried",
    )
    anchors = prior_review_anchors(outcome)
    assert anchors is not None
    assert "REJECT" in anchors
    assert "baseline" in anchors
    assert "run-prior" in anchors
    assert prior_review_reason(outcome) == "carried"
    assert prior_review_anchors(SimpleNamespace(empty=True)) is None


def test_the_gate_inputs_carry_the_prior_facts_from_the_spec_context() -> None:
    """`evaluate_gate` 的 `_prior_round_facts` 路由到视图形状（真实路径）。"""
    from types import SimpleNamespace

    from packages.application.run_orchestration.task_executor import SessionSpecContext
    from packages.application.run_orchestration.task_phase_helpers import _prior_round_facts
    from tests.contracts.fixtures import agent_spec, role_definition

    spec = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="m",
        prior_retrieval=SimpleNamespace(
            entries=(SimpleNamespace(identifier="39284801", shown="x", truncated=False),),
            reason=None,
        ),
        review_outcome=SimpleNamespace(
            empty=False,
            prior_run_id="run-prior",
            advisory="REJECT",
            targets=("glm/model-a",),
            dissent=(),
            reason="carried",
        ),
    )
    facts = _prior_round_facts(SimpleNamespace(spec_context=spec))
    assert facts["prior_retrieval_identifiers"] == ("39284801",)
    assert facts["prior_review_anchors"]
    assert "REJECT" in facts["prior_review_anchors"]
