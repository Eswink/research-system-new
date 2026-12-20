"""GOAL-131 EC-09: .tex export criteria (offline).

- no TeX engine => .tex source only + named dependency, NO PDF artifact;
- compile failure => pdf=None + named dependency;
- stubbed compiler => PDF stored as {run_id}:manuscript.pdf and registered;
- no manuscript artifact => export returns None.
"""

from __future__ import annotations

from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.evidence_ledger import FakeEvidenceLedger
from packages.application.deliverable.manuscript import MANUSCRIPT_ARTIFACT_NAME
from packages.application.run_orchestration.manuscript_export import (
    MISSING_TEX_DEPENDENCY,
    PDF_ARTIFACT_NAME,
    TEX_ARTIFACT_NAME,
    export_tex,
    render_tex,
)
from packages.application.run_orchestration.manuscript_export_assembly import (
    maybe_export_manuscript_tex,
)
from packages.application.run_orchestration.report_facts import evidence_of_run
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest
from packages.domain.enums import ArtifactState

_RUN_ID = "22222222-2222-4222-8222-222222222222"
_MARKDOWN = "# Title\n\n## 1. Results\n\nText with 50% & <x>.\n"


def _seed(store: FakeArtifactStore) -> None:
    content = _MARKDOWN.encode("utf-8")
    artifact = Artifact(
        id=f"{_RUN_ID}:{MANUSCRIPT_ARTIFACT_NAME}",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="text/markdown",
        storage_uri=None,
        created_by="model_assisted:tester",
        source_refs=[f"run:{_RUN_ID}"],
        classification="research_manuscript",
    )
    store.put(artifact, content)
    store.mark(artifact.id, ArtifactState.VERIFIED)


def test_render_tex_escapes_and_is_deterministic() -> None:
    first = render_tex(_MARKDOWN)
    assert first == render_tex(_MARKDOWN)
    assert "\\title{Title}" in first and "\\section{1. Results}" in first
    assert "50\\%" in first and "\\&" in first
    assert first.endswith("\\end{document}\n")


def test_no_engine_writes_tex_only_and_names_dependency() -> None:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    _seed(store)
    result = maybe_export_manuscript_tex(
        store, ledger, _RUN_ID, detect_engine=lambda: None, compile_port=None
    )
    assert result is not None
    assert result.pdf_artifact is None
    assert result.missing_dependency == MISSING_TEX_DEPENDENCY
    assert store.meta(f"{_RUN_ID}:{PDF_ARTIFACT_NAME}") is None
    tex = store.get(f"{_RUN_ID}:{TEX_ARTIFACT_NAME}").decode("utf-8")
    assert tex == render_tex(_MARKDOWN)
    ids = {item.artifact_id for item in evidence_of_run(ledger, _RUN_ID)}
    assert f"{_RUN_ID}:{TEX_ARTIFACT_NAME}" in ids


def test_failed_compile_does_not_produce_pdf() -> None:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    _seed(store)
    result = maybe_export_manuscript_tex(
        store,
        ledger,
        _RUN_ID,
        detect_engine=lambda: "/usr/bin/pdflatex",
        compile_port=lambda tex, figures, images, engine: None,
    )
    assert result is not None and result.pdf_artifact is None
    assert result.missing_dependency is not None and "compile failed" in result.missing_dependency
    assert store.meta(f"{_RUN_ID}:{PDF_ARTIFACT_NAME}") is None


def test_stubbed_compiler_stores_and_registers_pdf() -> None:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    _seed(store)
    result = maybe_export_manuscript_tex(
        store,
        ledger,
        _RUN_ID,
        detect_engine=lambda: "C:/tex/pdflatex.exe",
        compile_port=lambda tex, figures, images, engine: b"%PDF-1.4\nfake\n",
    )
    assert result is not None
    assert result.pdf_artifact is not None
    meta = store.meta(f"{_RUN_ID}:{PDF_ARTIFACT_NAME}")
    assert meta is not None and meta.media_type == "application/pdf"
    assert store.get(f"{_RUN_ID}:{PDF_ARTIFACT_NAME}").startswith(b"%PDF-1.4")
    ids = {item.artifact_id for item in evidence_of_run(ledger, _RUN_ID)}
    assert f"{_RUN_ID}:{PDF_ARTIFACT_NAME}" in ids
    assert f"{_RUN_ID}:{TEX_ARTIFACT_NAME}" in ids


def test_no_manuscript_artifact_returns_none() -> None:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    assert maybe_export_manuscript_tex(store, ledger, _RUN_ID) is None


def test_export_tex_compile_disabled_returns_source_only() -> None:
    outcome = export_tex(_MARKDOWN, compile_enabled=False)
    assert outcome.pdf is None and outcome.missing_dependency is None and outcome.engine is None


def test_real_engine_reports_pdf_or_named_dependency_without_fake() -> None:
    """Environment-dependent arm (honest): with a real TeX engine a PDF is produced;
    without one the named dependency is reported and NO bytes are returned."""
    from adapters.export.tex_toolchain import compile_pdf, detect_tex_engine

    outcome = export_tex(_MARKDOWN, detect_engine=detect_tex_engine, compile_pdf=compile_pdf)
    if detect_tex_engine() is None:
        assert outcome.pdf is None and outcome.missing_dependency == MISSING_TEX_DEPENDENCY
    else:
        assert outcome.pdf is None or outcome.pdf.startswith(b"%PDF")
        assert (outcome.pdf is None) == (outcome.missing_dependency is not None)
