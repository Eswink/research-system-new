"""GOAL-131 EC-09: figure pipeline criteria (offline).

1. No figure => manuscript byte-identical.
2. figure.png copied to {run_id}:figure_1 (image/png, classification figure),
   registered in the ledger, and the manuscript gains a Figures section.
"""

from __future__ import annotations

from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.evidence_ledger import FakeEvidenceLedger
from packages.application.deliverable.manuscript import build_manuscript
from packages.application.run_orchestration.figure_pipeline import (
    FIGURE_CLASSIFICATION,
    FIGURE_MEDIA,
    FIGURES_HEADING,
    FigureRef,
    assemble_figures,
    figures_markdown,
)
from packages.application.run_orchestration.report_facts import evidence_of_run
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import ArtifactState, TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)
from tests.application.test_manuscript_assembler import (
    _SECTIONS,
    _admission,
    _inputs,
    _table,
)

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_RUN_ID = "11111111-1111-4111-8111-111111111111"


def _seed_figure(store: FakeArtifactStore, ledger: FakeEvidenceLedger, run_id: str) -> str:
    """Seed a run figure artifact plus claim->relation evidence."""
    artifact = Artifact(
        id=f"{run_id}:figure.png",
        digest=Digest.of_bytes(PNG_BYTES),
        size_bytes=len(PNG_BYTES),
        media_type=FIGURE_MEDIA,
        storage_uri=None,
        created_by="experiment_executor",
        source_refs=[f"run:{run_id}"],
        classification="experiment_artifact",
    )
    store.put(artifact, PNG_BYTES)
    store.mark(artifact.id, ArtifactState.VERIFIED)
    origin = f"figure-test:{run_id}"
    ledger.register_source(
        SourceRecord(
            origin=origin,
            content_digest=str(artifact.digest),
            trust_label=TrustLabel.GENERATED,
            access_time=Timestamp.now(),
        )
    )
    evidence = Evidence(
        id=f"evidence:{artifact.id}",
        source_ref=origin,
        content_digest=str(artifact.digest),
        extracted_by="experiment_executor",
        captured_at=Timestamp.now(),
        artifact_id=artifact.id,
        run_id=run_id,
    )
    ledger.register_evidence(evidence)
    claim_id = f"claim:{artifact.id}"
    ledger.register_claim(
        Claim(id=claim_id, statement="figure source", status=ClaimStatus.PROPOSED, author="test")
    )
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim_id,
            evidence_id=evidence.id,
            relation=EvidenceRelationType.SUPPORTS,
        )
    )
    return str(artifact.id)


def test_no_figure_manuscript_is_byte_identical() -> None:
    """Anti-proof: figures=() leaves the manuscript byte-for-byte as before."""
    plain = build_manuscript(_inputs(), _admission(_SECTIONS), _table())
    with_empty = build_manuscript(_inputs(), _admission(_SECTIONS), _table(), figures=())
    assert plain == with_empty
    assert FIGURES_HEADING not in plain


def test_figure_pipeline_copies_registers_and_renders() -> None:
    """Canonical figure artifact + ledger registration + manuscript section."""
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    run_id = _RUN_ID
    source = _seed_figure(store, ledger, run_id)
    refs = assemble_figures(store, ledger, run_id)
    expected = FigureRef(index=1, artifact_id=f"{run_id}:figure_1", source_artifact_id=source)
    assert refs == (expected,)
    meta = store.meta(f"{run_id}:figure_1")
    assert meta is not None and meta.classification == FIGURE_CLASSIFICATION
    assert meta.media_type == FIGURE_MEDIA
    assert store.get(f"{run_id}:figure_1") == PNG_BYTES
    evidence = evidence_of_run(ledger, run_id)
    assert any(item.artifact_id == f"{run_id}:figure_1" for item in evidence)
    md = figures_markdown(refs)
    assert FIGURES_HEADING in md and f"artifact://{run_id}:figure_1" in md


def test_manuscript_with_figures_gains_links() -> None:
    plain = build_manuscript(_inputs(), _admission(_SECTIONS), _table())
    ref = FigureRef(index=1, artifact_id="run-1:figure_1", source_artifact_id="run-1:figure.png")
    with_fig = build_manuscript(_inputs(), _admission(_SECTIONS), _table(), figures=(ref,))
    assert FIGURES_HEADING in with_fig
    assert "artifact://run-1:figure_1" in with_fig
    assert with_fig != plain
