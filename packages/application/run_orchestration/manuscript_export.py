""".tex export (GOAL-20261220-131 EC-09): manuscript.md + canonical figures -> .tex.

- Deterministic pure conversion: same markdown + figures => byte-identical `.tex`.
- The **host** questions (which TeX engine exists, running a compile) are injected
  callables (port style, like `environment_check.build_environment_snapshot`); the
  concrete implementation is the adapter `adapters/export/tex_toolchain.py`, wired by
  the composition root. This module never imports adapters.
- **No TeX** (or a compile failure) => NO PDF bytes; the result names the missing
  dependency (`missing_dependency="pdflatex (TeX toolchain not found on PATH)"`) —
  never a fake PDF.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TEX_ARTIFACT_NAME = "manuscript.tex"
PDF_ARTIFACT_NAME = "manuscript.pdf"
TEX_MEDIA = "application/x-tex"
PDF_MEDIA = "application/pdf"
TEX_CLASSIFICATION = "manuscript_export"
PDF_CLASSIFICATION = "manuscript_export"
MISSING_TEX_DEPENDENCY = "pdflatex (TeX toolchain not found on PATH)"

#: `(tex, figures, images, engine) -> pdf bytes | None`
CompileTex = Callable[[str, tuple[Any, ...], dict[str, bytes], str], bytes | None]
#: `() -> engine path | None`
DetectTex = Callable[[], str | None]

_TEX_SPECIALS = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "^": r"\^{}",
    "_": r"\_",
    "%": r"\%",
    "~": r"\~{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
}
_TEX_ESCAPE = re.compile("|".join(re.escape(char) for char in _TEX_SPECIALS))
_SECTION = re.compile(r"^## (.+)$")
_SUBSECTION = re.compile(r"^### (.+)$")
_FIGURE = re.compile(r"^!\[([^\]]*)\]\(artifact://([^)]+)\)\s*$")


@dataclass(frozen=True, slots=True)
class TexExport:
    """Result of a `.tex` export: the source text plus an optional PDF outcome."""

    tex: str
    pdf: bytes | None
    engine: str | None
    missing_dependency: str | None
    figures: tuple[str, ...] = ()


def tex_escape(text: str) -> str:
    """Escape LaTeX special characters (deterministic, single pass)."""
    return _TEX_ESCAPE.sub(lambda match: _TEX_SPECIALS[match.group(0)], text)


def _flush(lines: list[str], paragraph: list[str]) -> None:
    if paragraph:
        lines.append(tex_escape(" ".join(paragraph)))
        lines.append("")
        paragraph.clear()


def _figure_block(caption: str, link: str, by_link: dict[str, Any]) -> str:
    ref = by_link.get(link)
    if ref is None:
        return f"% unresolved figure link: {tex_escape(link)}"
    return (
        "\\begin{figure}[htbp]\n\\centering\n"
        f"\\includegraphics[width=0.8\\linewidth]{{figure_{ref.index}.png}}\n"
        f"\\caption{{{tex_escape(caption)}}}\n\\end{{figure}}\n"
    )


def _title_of(markdown: str) -> str:
    for raw in markdown.splitlines():
        if raw.startswith("# "):
            return tex_escape(raw[2:].strip())
    return "Manuscript"


def _tex_body(markdown: str, figures: tuple[Any, ...]) -> str:
    """Markdown manuscript body -> LaTeX body (headings, paragraphs, figures)."""
    by_link = {f"artifact://{ref.artifact_id}": ref for ref in figures}
    lines: list[str] = []
    paragraph: list[str] = []
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            _flush(lines, paragraph)
            continue
        if line.startswith("# "):
            _flush(lines, paragraph)
            continue
        figure_match = _FIGURE.match(line)
        if figure_match is not None:
            _flush(lines, paragraph)
            lines.append(_figure_block(figure_match.group(1), figure_match.group(2), by_link))
            continue
        section = _SECTION.match(line)
        if section is not None:
            _flush(lines, paragraph)
            lines.append(f"\\section{{{tex_escape(section.group(1))}}}")
            continue
        subsection = _SUBSECTION.match(line)
        if subsection is not None:
            _flush(lines, paragraph)
            lines.append(f"\\subsection{{{tex_escape(subsection.group(1))}}}")
            continue
        paragraph.append(line.strip())
    _flush(lines, paragraph)
    return "\n".join(lines).rstrip() + "\n"


def _preamble(title: str) -> str:
    return (
        "\\documentclass{article}\n"
        "\\usepackage[utf8]{inputenc}\n"
        "\\usepackage[T1]{fontenc}\n"
        "\\usepackage{textcomp}\n"
        "\\usepackage{graphicx}\n"
        "\\usepackage{booktabs}\n"
        "\\usepackage{hyperref}\n"
        f"\\title{{{title}}}\n"
        "\\begin{document}\n"
        "\\maketitle\n\n"
    )


def render_tex(markdown: str, figures: tuple[Any, ...] = ()) -> str:
    """Manuscript markdown (+ canonical FigureRefs) -> a complete `.tex` document."""
    body = _tex_body(markdown, figures)
    return _preamble(_title_of(markdown)) + body + "\\end{document}\n"


def export_tex(  # noqa: PLR0913 - export boundary: source + figures + two injected ports
    markdown: str,
    figures: tuple[Any, ...] = (),
    *,
    images: dict[str, bytes] | None = None,
    detect_engine: DetectTex | None = None,
    compile_pdf: CompileTex | None = None,
    engine: str | None = None,
    compile_enabled: bool = True,
) -> TexExport:
    """Deterministic `.tex` export; PDF only when TeX actually compiles it.

    `detect_engine` / `compile_pdf` are the injected host ports. `engine` overrides
    detection and `compile_enabled=False` returns the source only (no engine probe).
    Missing toolchain / failed compile => `pdf=None` + `missing_dependency` named.
    No fake PDF is ever returned.
    """
    tex = render_tex(markdown, figures)
    figure_ids = tuple(ref.artifact_id for ref in figures)
    if not compile_enabled:
        return TexExport(
            tex=tex, pdf=None, engine=None, missing_dependency=None, figures=figure_ids
        )
    resolved = engine if engine is not None else (detect_engine() if detect_engine else None)
    if not resolved:
        return TexExport(
            tex=tex,
            pdf=None,
            engine=None,
            missing_dependency=MISSING_TEX_DEPENDENCY,
            figures=figure_ids,
        )
    if compile_pdf is None:
        return TexExport(
            tex=tex,
            pdf=None,
            engine=None,
            missing_dependency="tex compile adapter is not wired",
            figures=figure_ids,
        )
    pdf = compile_pdf(tex, figures, dict(images or {}), resolved)
    if pdf is None:
        return TexExport(
            tex=tex,
            pdf=None,
            engine=resolved,
            missing_dependency=f"{Path(resolved).name} (compile failed)",
            figures=figure_ids,
        )
    return TexExport(tex=tex, pdf=pdf, engine=resolved, missing_dependency=None, figures=figure_ids)


__all__ = [
    "MISSING_TEX_DEPENDENCY",
    "PDF_ARTIFACT_NAME",
    "PDF_CLASSIFICATION",
    "PDF_MEDIA",
    "TEX_ARTIFACT_NAME",
    "TEX_CLASSIFICATION",
    "TEX_MEDIA",
    "CompileTex",
    "DetectTex",
    "TexExport",
    "export_tex",
    "render_tex",
    "tex_escape",
]
