"""GOAL-20261222-132 EC-04（W-14）：本 run 真实检索标识的引用验收（编排层）。

判什么：

1. `retrieval_report_from_the_run_chain`：`retrieval_report` 块 `cited_ids` 非空且至少
   一条命中本 run canonical 工具证据的真实标识（去前缀、大小写不敏感）；
2. `research_report_plan`：`research_plan` 交付物正文至少出现一条本 run 真实检索标识；
3. 无工具检索证据 ⇒ 不适用（原 gate 原样返回，不空真判负）；
4. 判负时门 `REJECT` 且判词以 `RETRIEVED_IDENTIFIER_CITED` 开头，并列追加（不覆盖）；
5. 其它合约 ⇒ 同一个 gate 对象原样返回（零回归）。
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger
from packages.application.run_orchestration.citation_requirement_step import (
    CITATION_CRITERION,
    PLAN_CONTRACT_ID,
    RETRIEVAL_CONTRACT_ID,
    bare_identifier,
    citation_verdict,
    with_citation_requirement,
)
from packages.application.run_orchestration.evaluation_gate import (
    GateAttribution,
    _gate_outcome,
)
from packages.domain.acceptance import CriterionEvaluation
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest
from packages.domain.enums import AcceptanceCriterionType, ArtifactState, TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)

_RUN_ID = "aa11bb22-cc33-4d44-8e55-ff66aa77bb88"
_TASK_ID = "bb22cc33-dd44-4e55-9f66-aa77bb88cc99"


def _task() -> Any:
    return SimpleNamespace(
        run_id=SimpleNamespace(value=_RUN_ID), id=SimpleNamespace(value=_TASK_ID)
    )


def _gate() -> Any:
    evaluations = [
        CriterionEvaluation(
            criterion_type=AcceptanceCriterionType.ARTIFACT_EXISTS,
            passed=True,
            reason="ARTIFACT_EXISTS(retrieval_report) satisfied",
        )
    ]
    return _gate_outcome(
        _task(),
        evaluations,
        True,
        GateAttribution(reviewer="gate:domain_researcher", reviewer_model="main/twin-a"),
    )


def _tctx(contract_id: str) -> Any:
    return SimpleNamespace(
        contract=SimpleNamespace(id=contract_id),
        task=_task(),
    )


def _deps_with_retrieval() -> SimpleNamespace:
    """一个 Fake 制品库 + 账本：一条 tool 证据，标识 = 39284801。"""
    store, ledger = FakeArtifactStore(), FakeEvidenceLedger()
    content = json.dumps(
        {"query": "q", "count": 1, "ids": [], "articles": [{"pmid": "39284801", "title": "T"}]},
        sort_keys=True,
    ).encode("utf-8")
    artifact = Artifact(
        id=f"tool-result:{_TASK_ID}:lit",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        source_refs=[f"run:{_RUN_ID}"],
        classification="tool_result",
        state=ArtifactState.VERIFIED,
    )
    store.put(artifact, content)
    origin = f"tool:europe_pmc:{artifact.id}"
    ledger.register_source(
        SourceRecord(
            origin=origin,
            content_digest=str(artifact.digest),
            trust_label=TrustLabel.RETRIEVED,
        )
    )
    evidence = Evidence(
        id=f"evidence:{artifact.id}",
        source_ref=origin,
        content_digest=str(artifact.digest),
        run_id=_RUN_ID,
        artifact_id=artifact.id,
    )
    ledger.register_evidence(evidence)
    claim = Claim(
        id=f"claim:{artifact.id}",
        statement="fixture",
        status=ClaimStatus.PROPOSED,
        evidence_relations=[(evidence.id, EvidenceRelationType.SUPPORTS)],
    )
    ledger.register_claim(claim)
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim.id, evidence_id=evidence.id, relation=EvidenceRelationType.SUPPORTS
        )
    )
    return SimpleNamespace(artifacts=store, ledger=ledger)


def _add_artifact(store: FakeArtifactStore, name: str, payload: dict[str, Any]) -> None:
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    artifact = Artifact(
        id=f"{_TASK_ID}:{name}",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        source_refs=[f"task:{_TASK_ID}", f"run:{_RUN_ID}"],
        classification="execution_result",
        state=ArtifactState.VERIFIED,
    )
    store.put(artifact, content)


def _with_retrieval(cited: list[str] | None = None, *, text_plan: str | None = None) -> Any:
    deps = _deps_with_retrieval()
    if text_plan is None:
        block: dict[str, Any] = {"decision": "d", "rationale": "r"}
        if cited is not None:
            block["cited_ids"] = cited
        _add_artifact(deps.artifacts, "retrieval_report", {"retrieval_report": block})
    else:
        _add_artifact(deps.artifacts, "research_plan", {"research_plan": {"question": text_plan}})
    return deps


def test_a_retrieval_report_citing_a_real_identifier_passes() -> None:
    deps = _with_retrieval(["39284801"])
    assert citation_verdict(deps, _tctx(RETRIEVAL_CONTRACT_ID)) is None


def test_a_retrieval_report_with_an_empty_cited_ids_is_named() -> None:
    deps = _with_retrieval([])
    verdict = citation_verdict(deps, _tctx(RETRIEVAL_CONTRACT_ID))
    assert verdict is not None and CITATION_CRITERION in verdict
    assert "cited_ids" in verdict


def test_a_retrieval_report_citing_no_real_identifier_is_named() -> None:
    deps = _with_retrieval(["PMID:99999999"])
    verdict = citation_verdict(deps, _tctx(RETRIEVAL_CONTRACT_ID))
    assert verdict is not None and CITATION_CRITERION in verdict
    assert "39284801" in verdict


def test_a_prefixed_identifier_matches_case_insensitively() -> None:
    assert bare_identifier("PMID:39284801") == "39284801"
    deps = _with_retrieval(["pmid:39284801"])
    assert citation_verdict(deps, _tctx(RETRIEVAL_CONTRACT_ID)) is None


def test_a_plan_citing_a_real_identifier_passes() -> None:
    deps = _with_retrieval(text_plan="This plan stands on PMID 39284801.")
    assert citation_verdict(deps, _tctx(PLAN_CONTRACT_ID)) is None


def test_a_plan_citing_no_real_identifier_is_named() -> None:
    deps = _with_retrieval(text_plan="A plan with no identifiers at all.")
    verdict = citation_verdict(deps, _tctx(PLAN_CONTRACT_ID))
    assert verdict is not None and CITATION_CRITERION in verdict
    assert "39284801" in verdict


def test_without_tool_evidence_the_step_is_not_applicable() -> None:
    deps = SimpleNamespace(artifacts=FakeArtifactStore(), ledger=FakeEvidenceLedger())
    gate = _gate()
    assert citation_verdict(deps, _tctx(RETRIEVAL_CONTRACT_ID)) is None
    assert with_citation_requirement(deps, _tctx(RETRIEVAL_CONTRACT_ID), gate) is gate


def test_a_rejection_turns_the_gate_red_and_appends_one_criterion() -> None:
    deps = _with_retrieval(["PMID:99999999"])
    gate = _gate()
    outcome = with_citation_requirement(deps, _tctx(RETRIEVAL_CONTRACT_ID), gate)
    assert outcome.verdict == "REJECT" and outcome.passed is False
    assert outcome.decision.decision == "REJECT"
    assert CITATION_CRITERION in outcome.decision.rationale
    assert len(outcome.evaluations) == len(gate.evaluations) + 1
    assert outcome.evaluations[0] == gate.evaluations[0]
    assert outcome.review_finding.reviewed_by == gate.review_finding.reviewed_by
    assert outcome.review_finding.reviewer_model == gate.review_finding.reviewer_model


def test_an_unrelated_contract_returns_the_same_gate_object() -> None:
    sentinel = object()
    deps = _with_retrieval(["39284801"])
    other = SimpleNamespace(contract=SimpleNamespace(id="research_question_proposal"))
    assert with_citation_requirement(deps, other, sentinel) is sentinel


def test_the_helpers_are_not_vacuous() -> None:
    """反证：`_cites_any` 在空引用/无标识时必须是 False（证明比较真的在跑）。"""
    from packages.application.run_orchestration.citation_requirement_step import _cites_any

    assert _cites_any(("39284801",), cited=["PMID:11111111"]) is False
    assert _cites_any(("39284801",), cited=["PMID:39284801"]) is True
    assert _cites_any(("39284801",), text="no identifiers here") is False
    assert _cites_any(("39284801",), text="stands on 39284801") is True
    # 标识必须真来自本 run 证据（不是常量）
    ids: dict[str, Any] = {}
    deps = _deps_with_retrieval()
    from packages.application.run_orchestration.citation_requirement_step import (
        _retrieved_identifiers,
    )

    found, error = _retrieved_identifiers(deps, _RUN_ID)
    assert error is None and found == ("39284801",)
    ids["ok"] = True
    assert ids["ok"]
