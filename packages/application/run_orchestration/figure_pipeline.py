"""Figure pipeline (GOAL-20261220-131 EC-09): figure.png to manuscript Figures section.

- No figure artifact in the run => figures=() and the manuscript is byte-identical.
- `assemble_figures` copies each run figure (`figure*.png` artifact referenced by this
  run's evidence) into canonical `{run_id}:figure_<n>` (classification `figure`,
  media `image/png`) and registers SourceRecord + Evidence + Claim in the ledger.
- The manuscript renders a Figures block after the data table with links to canonical ids.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.run_orchestration.artifact_lineage import (
    versioned_claim_id,
    versioned_evidence_id,
    versioned_origin,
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

FIGURE_CLASSIFICATION = "figure"
FIGURE_MEDIA = "image/png"
FIGURES_HEADING = "### Figures (assembler-written; image artifacts from this run)"


@dataclass(frozen=True, slots=True)
class FigureRef:
    """One embeddable figure: 1-based index + canonical artifact id + source artifact id."""

    index: int
    artifact_id: str
    source_artifact_id: str


def _is_figure_id(artifact_id: str) -> bool:
    tail = artifact_id.rsplit(":", 1)[-1].lower()
    if not tail.endswith(".png"):
        return False
    return tail == "figure.png" or (tail.startswith("figure_") and tail.endswith(".png"))


def figure_source_ids(artifacts: Any, *, run_id: str | None = None) -> list[str]:
    """Figure artifact ids (sorted for determinism).

    With `run_id`, only artifacts attributable to that run are kept: an artifact whose
    `source_refs` names `run:<run_id>` or whose id starts with `<run_id>:`. Callers with
    an evidence ledger should prefer `figure_ids_of_run` (evidence proves provenance).
    """
    ids = [str(meta.id) for meta in artifacts.list_refs() if _is_figure_id(str(meta.id))]
    if run_id is not None:
        ids = [item for item in ids if _belongs_to_run(artifacts.meta(item), run_id)]
    return sorted(ids)


def _belongs_to_run(meta: Artifact | None, run_id: str) -> bool:
    if meta is None:
        return False
    if str(meta.id).startswith(f"{run_id}:"):
        return True
    return f"run:{run_id}" in {str(ref) for ref in meta.source_refs}


def figure_ids_of_run(artifacts: Any, ledger: Any, run_id: str) -> list[str]:
    """Figure artifact ids this run's evidence points at (claim->relation projection)."""
    if ledger is None:
        return figure_source_ids(artifacts, run_id=run_id)
    from packages.application.run_orchestration.report_facts import evidence_of_run

    found = {
        str(item.artifact_id)
        for item in evidence_of_run(ledger, run_id)
        if item.artifact_id and _is_figure_id(str(item.artifact_id))
    }
    present = {str(meta.id) for meta in artifacts.list_refs()}
    return sorted(found & present)


def _register_figure(ledger: Any, run_id: str, artifact: Artifact, index: int) -> None:
    if ledger is None:
        return
    name = f"figure_{index}"
    source = SourceRecord(
        origin=versioned_origin("figure", run_id, name, artifact.digest),
        content_digest=str(artifact.digest),
        trust_label=TrustLabel.GENERATED,
        access_time=Timestamp.now(),
        parser_version="research-figure-pipeline-v1",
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
    claim_id = versioned_claim_id("figure", run_id, name, artifact.digest)
    ledger.register_claim(
        Claim(
            id=claim_id,
            statement=f"Run {run_id} figure {index} is a canonical image artifact",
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


def assemble_figures(
    artifacts: Any,
    ledger: Any,
    run_id: str,
    *,
    sources: list[str] | None = None,
) -> tuple[FigureRef, ...]:
    """Copy each run figure into canonical `{run_id}:figure_<n>`; return refs by index.

    Returns () when this run has no figure artifact (zero regression). Sources default
    to `figure_ids_of_run` (evidence projection, run-scoped).
    """
    ids = list(sources) if sources is not None else figure_ids_of_run(artifacts, ledger, run_id)
    refs: list[FigureRef] = []
    for index, source_id in enumerate(ids, start=1):
        content = artifacts.get(source_id)
        canonical_id = f"{run_id}:figure_{index}"
        artifact = Artifact(
            id=canonical_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type=FIGURE_MEDIA,
            storage_uri=None,
            created_by="system:figure-pipeline",
            source_refs=[f"run:{run_id}", f"artifact:{source_id}"],
            classification=FIGURE_CLASSIFICATION,
        )
        artifacts.put(artifact, content)
        artifacts.mark(artifact.id, ArtifactState.VERIFIED)
        _register_figure(ledger, run_id, artifact, index)
        refs.append(FigureRef(index=index, artifact_id=canonical_id, source_artifact_id=source_id))
    return tuple(refs)


def canonical_figure_refs(artifacts: Any, run_id: str) -> tuple[FigureRef, ...]:
    """Already-assembled canonical figure refs for this run (sorted by index)."""
    prefix = f"{run_id}:figure_"
    found: list[FigureRef] = []
    for meta in artifacts.list_refs():
        artifact_id = str(meta.id)
        if not artifact_id.startswith(prefix):
            continue
        if meta.classification != FIGURE_CLASSIFICATION:
            continue
        suffix = artifact_id[len(prefix) :]
        if not suffix.isdigit():
            continue
        source = next(
            (
                str(ref)[len("artifact:") :]
                for ref in meta.source_refs
                if str(ref).startswith("artifact:")
            ),
            "",
        )
        found.append(
            FigureRef(index=int(suffix), artifact_id=artifact_id, source_artifact_id=source)
        )
    return tuple(sorted(found, key=lambda item: item.index))


def figures_markdown(refs: tuple[FigureRef, ...] | list[FigureRef]) -> str:
    """FigureRefs -> markdown block (empty string when there are none)."""
    if not refs:
        return ""
    lines = [FIGURES_HEADING, ""]
    for ref in refs:
        lines.append(f"![Figure {ref.index}](artifact://{ref.artifact_id})")
        lines.append("")
        lines.append(f"Figure {ref.index} - canonical artifact `{ref.artifact_id}`.")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


__all__ = [
    "FIGURE_CLASSIFICATION",
    "FIGURE_MEDIA",
    "FIGURES_HEADING",
    "FigureRef",
    "assemble_figures",
    "canonical_figure_refs",
    "figure_ids_of_run",
    "figure_source_ids",
    "figures_markdown",
]
