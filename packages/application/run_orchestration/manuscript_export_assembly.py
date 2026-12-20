""".tex export assembly step (GOAL-20261220-131 EC-09): manuscript -> `.tex` (+ PDF).

Runs deterministically in the report phase after the manuscript is assembled: render
the final manuscript markdown (`manuscript_v2.md` when a revision was assembled, else
`manuscript.md`) plus this run's canonical figure artifacts into `{run_id}:manuscript.tex`;
when the injected TeX ports find an engine and the compile succeeds, also store
`{run_id}:manuscript.pdf`.

Honesty boundaries:

- No figure artifact in the run => the `.tex` simply has no figure environments.
- No TeX engine / failed compile / compile port unwired => `.tex` source only; the
  result carries `missing_dependency` and NO PDF artifact is written (never a fake PDF).
- Both artifacts are registered in the evidence ledger (SourceRecord + Evidence + Claim)
  so they stay readable on `GET /runs/{id}/artifacts` (claim-relation projection).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.run_orchestration.artifact_lineage import (
    versioned_claim_id,
    versioned_evidence_id,
    versioned_origin,
)
from packages.application.run_orchestration.figure_pipeline import canonical_figure_refs
from packages.application.run_orchestration.manuscript_export import (
    PDF_ARTIFACT_NAME,
    PDF_CLASSIFICATION,
    PDF_MEDIA,
    TEX_ARTIFACT_NAME,
    TEX_CLASSIFICATION,
    TEX_MEDIA,
    TexExport,
    export_tex,
)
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


@dataclass(frozen=True, slots=True)
class ManuscriptExportResult:
    """What the export step produced: `.tex` artifact + optional PDF + dependency note."""

    tex_artifact: Artifact
    pdf_artifact: Artifact | None
    engine: str | None
    missing_dependency: str | None
    figure_count: int


def _manuscript_markdown(artifacts: Any, run_id: str) -> str | None:
    """Final manuscript markdown: v2 if present (revision), else v1 (None if neither)."""
    for name in ("manuscript_v2.md", "manuscript.md"):
        artifact_id = f"{run_id}:{name}"
        meta = artifacts.meta(artifact_id)
        if meta is not None:
            return str(artifacts.get(artifact_id).decode("utf-8"))
    return None


def _figure_images(artifacts: Any, run_id: str) -> tuple[tuple[Any, ...], dict[str, bytes]]:
    """This run's canonical figure refs + their bytes (for LaTeX includegraphics)."""
    refs = canonical_figure_refs(artifacts, run_id)
    images = {ref.artifact_id: artifacts.get(ref.artifact_id) for ref in refs}
    return refs, images


def _register_export(ledger: Any, run_id: str, artifact: Artifact, *, kind: str) -> None:
    if ledger is None:
        return
    name = artifact.id.rsplit(":", 1)[-1]
    source = SourceRecord(
        origin=versioned_origin("manuscript_export", run_id, name, artifact.digest),
        content_digest=str(artifact.digest),
        trust_label=TrustLabel.GENERATED,
        access_time=Timestamp.now(),
        parser_version="manuscript-export-v1",
    )
    ledger.register_source(source)
    evidence = Evidence(
        id=versioned_evidence_id(artifact.id, artifact.digest),
        source_ref=source.origin,
        content_digest=str(artifact.digest),
        extracted_by=artifact.created_by,
        captured_at=Timestamp.now(),
        artifact_id=artifact.id,
        run_id=run_id,
    )
    ledger.register_evidence(evidence)
    claim_id = versioned_claim_id("manuscript_export", run_id, name, artifact.digest)
    ledger.register_claim(
        Claim(
            id=claim_id,
            statement=f"Run {run_id} exported manuscript as {name} ({kind})",
            status=ClaimStatus.PROPOSED,
            author=artifact.created_by,
            evidence_relations=[(evidence.id, EvidenceRelationType.SUPPORTS)],
        )
    )
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim_id,
            evidence_id=evidence.id,
            relation=EvidenceRelationType.SUPPORTS,
        )
    )


def _put_export(
    artifacts: Any, run_id: str, name: str, content: bytes, *, meta: dict[str, str]
) -> Artifact:
    artifact = Artifact(
        id=f"{run_id}:{name}",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type=meta["media_type"],
        storage_uri=None,
        created_by=meta["created_by"],
        source_refs=[f"run:{run_id}"],
        classification=meta["classification"],
    )
    artifacts.put(artifact, content)
    artifacts.mark(artifact.id, ArtifactState.VERIFIED)
    return artifact


def _store_exports(
    artifacts: Any, ledger: Any, run_id: str, result: TexExport
) -> tuple[Artifact, Artifact | None]:
    tex_artifact = _put_export(
        artifacts,
        run_id,
        TEX_ARTIFACT_NAME,
        result.tex.encode("utf-8"),
        meta={
            "media_type": TEX_MEDIA,
            "classification": TEX_CLASSIFICATION,
            "created_by": "system:manuscript-export",
        },
    )
    _register_export(ledger, run_id, tex_artifact, kind="tex")
    if result.pdf is None:
        return tex_artifact, None
    pdf_artifact = _put_export(
        artifacts,
        run_id,
        PDF_ARTIFACT_NAME,
        result.pdf,
        meta={
            "media_type": PDF_MEDIA,
            "classification": PDF_CLASSIFICATION,
            "created_by": f"system:manuscript-export:{result.engine}",
        },
    )
    _register_export(ledger, run_id, pdf_artifact, kind="pdf")
    return tex_artifact, pdf_artifact


def maybe_export_manuscript_tex(  # noqa: PLR0913 - export boundary: two ports + two injected TeX ports + switch
    artifacts: Any,
    ledger: Any,
    run_id: str,
    *,
    detect_engine: Any | None = None,
    compile_port: Any | None = None,
    compile_enabled: bool = True,
) -> ManuscriptExportResult | None:
    """Assemble a run manuscript into `.tex` (+ PDF only when TeX compiles it).

    Returns `None` when the run has no manuscript artifact (no manuscript phase).
    `compile_enabled=False` (or unwired engine port) yields the `.tex` source only.
    `compile_port` is the adapter compile function injected by the composition root.
    """
    markdown = _manuscript_markdown(artifacts, run_id)
    if markdown is None:
        return None
    figures, images = _figure_images(artifacts, run_id)
    result: TexExport = export_tex(
        markdown,
        figures,
        images=images,
        detect_engine=detect_engine,
        compile_pdf=compile_port,
        compile_enabled=compile_enabled,
    )
    tex_artifact, pdf_artifact = _store_exports(artifacts, ledger, run_id, result)
    return ManuscriptExportResult(
        tex_artifact=tex_artifact,
        pdf_artifact=pdf_artifact,
        engine=result.engine,
        missing_dependency=result.missing_dependency,
        figure_count=len(figures),
    )


__all__ = [
    "ManuscriptExportResult",
    "maybe_export_manuscript_tex",
]
