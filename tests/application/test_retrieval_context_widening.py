"""GOAL-20261129-118 EC-05 / GOAL-20261130-119 EC-03：上下文窗口必须覆盖参考表这一层。

GOAL-118 的 EC-05 把**重入**窗口扩到全部检索条目（判词点名的条目首跑看不到）。
GOAL-119 的 EC-03 发现**首跑本身**也必须取全部条目：参考表从全部 tool evidence 取条目、
不设 12 条上限，提示词只给 12 条 ⇒ 首跑必然「表里有、提示词里没有」。因此产品路径的
首跑与重入**同一窗口**（`WIDE_RETRIEVAL_ITEMS`）；`build_retrieval_context` 的直接
默认仍是 12（该函数还有别的调用面）。
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger
from packages.application.run_orchestration.retrieval_context import (
    DEFAULT_MAX_ITEMS,
    WIDE_RETRIEVAL_ITEMS,
    build_retrieval_context,
    with_retrieval_context,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest, Timestamp
from packages.domain.enums import ArtifactState, TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)
from tests.contracts.fixtures import agent_spec, role_definition


def _assets(count: int) -> tuple[FakeArtifactStore, FakeEvidenceLedger, str, str]:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    run_id, task_id = str(ID.generate().value), str(ID.generate().value)
    articles = [{"pmid": str(40000000 + i), "title": f"Record {i}"} for i in range(count)]
    payload = {"query": "q", "count": count, "ids": [], "articles": articles}
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    artifact = Artifact(
        id=f"tool-result:{task_id}:literature_read",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        source_refs=[f"run:{run_id}"],
        classification="tool_result",
    )
    store.put(artifact, content)
    store.mark(artifact.id, ArtifactState.VERIFIED)
    origin = f"tool:europe_pmc:{artifact.id}"
    ledger.register_source(
        SourceRecord(
            origin=origin,
            content_digest=str(artifact.digest),
            trust_label=TrustLabel.RETRIEVED,
            access_time=Timestamp.now(),
        )
    )
    evidence = Evidence(
        id=f"evidence:{artifact.id}",
        source_ref=origin,
        content_digest=str(artifact.digest),
        run_id=run_id,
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
    return store, ledger, run_id, task_id


def _context(wide: bool) -> SessionSpecContext:
    return SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        retrieval_max_items=WIDE_RETRIEVAL_ITEMS if wide else None,
    )


def test_the_default_window_stays_bounded_at_twelve() -> None:
    store, ledger, run_id, _task = _assets(19)

    view = build_retrieval_context(store, ledger, run_id)

    assert len(view.entries) == DEFAULT_MAX_ITEMS == 12


def test_a_reentry_widens_the_window_to_every_retrieved_record() -> None:
    """GOAL-119 EC-03：**首跑与重入同一窗口**（参考表不设 12 条上限）。

    首跑只给 12 条时，表里第 13…n 条在提示词里不可见 ⇒ 首跑必然「表里有、提示词里没有」
    （GOAL-118 的 4/15 真因）。模块的 `build_retrieval_context` 默认仍是 12；产品路径
    `with_retrieval_context` 两个分支都取 `WIDE_RETRIEVAL_ITEMS`。
    """
    store, ledger, run_id, _task = _assets(19)
    task = SimpleNamespace(run_id=ID(run_id), id=ID(str(ID.generate().value)), contract=None)
    deps = SimpleNamespace(
        retrieval_context=lambda value: build_retrieval_context(store, ledger, value),
        artifacts=store,
        ledger=ledger,
    )

    first = with_retrieval_context(deps, task, _context(False))
    reentry = with_retrieval_context(deps, task, _context(True))

    assert len(first.retrieval_context.entries) == 19
    assert len(reentry.retrieval_context.entries) == 19


def test_the_wide_constant_covers_the_retrieval_ceiling() -> None:
    assert WIDE_RETRIEVAL_ITEMS >= 100
