"""GOAL-20261222-132 EC-05：arXiv 标识与元数据进参考文献（自 test_manuscript_references 拆出）。"""

from __future__ import annotations

import json
from typing import Any

from adapters.fakes.artifact_store import FakeArtifactStore
from packages.application.deliverable.references import reference_table
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest
from packages.domain.enums import ArtifactState
from packages.domain.evidence import Evidence

_ARXIV_RECORD: dict[str, Any] = {
    "arxiv_id": "2301.00001v1",
    "url": "http://arxiv.org/abs/2301.00001v1",
    "title": "Frozen Embeddings for Low-Resource Classification",
    "summary": "…",
    "authors": "Ann Author, Bob Builder",
    "published": "2023-01-01T00:00:00Z",
    "journal_ref": "J Test",
}


def _store_with(payload: dict[str, Any]) -> tuple[Any, tuple[Evidence, ...]]:
    store = FakeArtifactStore()
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    artifact = Artifact(
        id="tool-result:arxiv",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        created_by="system:tool-registry",
        source_refs=["run:r1"],
        classification="tool_result",
    )
    store.put(artifact, content)
    store.mark(artifact.id, ArtifactState.VERIFIED)
    evidence = Evidence(
        id="evidence:tool-result:arxiv",
        source_ref="tool:arxiv:literature_search:tool-result:arxiv",
        content_digest=str(artifact.digest),
        extracted_by="system:tool-evidence",
        artifact_id=artifact.id,
        run_id="r1",
    )
    return store, (evidence,)


def _payload(record: dict[str, Any]) -> dict[str, Any]:
    return {"query": "q", "count": 1, "ids": [], "articles": [record]}


def test_an_arxiv_record_carries_identifier_and_metadata() -> None:
    """EC-05：无 pmid/doi 的 arXiv 记录 → identifier=`arxiv_id`，作者/年份/刊名齐全。"""
    store, evidence = _store_with(_payload(_ARXIV_RECORD))
    table = reference_table(store, evidence)
    entry = table.entries[0]
    assert (entry.identifier, entry.authors, entry.year, entry.journal) == (
        "2301.00001v1",
        ("Ann Author", "Bob Builder"),
        "2023",
        "J Test",
    )
    assert table.complete, table.problems


def test_an_arxiv_record_without_journal_ref_names_the_journal() -> None:
    """EC-05：缺 `journal_ref` ⇒ problems 点名（不填占位符）。"""
    no_journal = {key: value for key, value in _ARXIV_RECORD.items() if key != "journal_ref"}
    store, evidence = _store_with(_payload(no_journal))
    assert reference_table(store, evidence).problems == ("2301.00001v1: missing journal",)
