""".tex export adapter read port (GOAL-20261220-131 EC-09).

**Why an adapter module**: the application `manuscript_export.py` owns the pure,
deterministic markdown -> `.tex` renderer and decides *whether* to compile; the
adapter owns the *host* questions: which TeX engine is installed (`shutil.which`) and
running the argv-only compile in a temporary directory (`subprocess.run`). Keeping
process spawning out of the application layer mirrors `adapters/execution/` owning
`nvidia-smi` / docker probing for the EC-04 environment snapshot.

**Boundary (no fake PDF)**: `compile_pdf` returns `None` when no engine exists, when
the engine exits non-zero, or when no `manuscript.pdf` was written. The caller turns
that into a named `missing_dependency`; no placeholder PDF is ever synthesized.

**Safety**: argv-only (`shell=False`), fixed engine name from a closed tuple,
`-interaction=nonstopmode -halt-on-error`, bounded timeout, temp cwd only.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

#: TeX engines looked up on PATH, in preference order. `xelatex` first because the
#: manuscript template uses `ctex` (CJK tables are in Chinese in `manuscript.md`).
TEX_ENGINES: tuple[str, ...] = ("xelatex", "lualatex", "pdflatex")
#: Compile timeout (seconds).
TEX_COMPILE_TIMEOUT = 120


def detect_tex_engine() -> str | None:
    """First TeX engine found on PATH (`None` when no TeX toolchain is installed)."""
    for engine in TEX_ENGINES:
        found = shutil.which(engine)
        if found is not None:
            return found
    return None


def compile_pdf(
    tex: str,
    figures: tuple[Any, ...],
    images: dict[str, bytes],
    engine: str,
    *,
    timeout_seconds: int = TEX_COMPILE_TIMEOUT,
) -> bytes | None:
    """Compile `tex` (+ figure PNGs) in a temp dir; PDF bytes on success, else `None`."""
    with tempfile.TemporaryDirectory(prefix="research-tex-") as tmp:
        root = Path(tmp)
        (root / "manuscript.tex").write_text(tex, encoding="utf-8")
        for ref in figures:
            content = images.get(str(ref.artifact_id))
            if content is not None:
                (root / f"figure_{ref.index}.png").write_bytes(content)
        command = [engine, "-interaction=nonstopmode", "-halt-on-error"]
        if Path(engine).name.lower().startswith(("pdflatex", "miktex")):
            command.append("--disable-installer")
        command.append("manuscript.tex")
        try:
            completed = subprocess.run(
                command,
                cwd=root,
                capture_output=True,
                timeout=timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        pdf_path = root / "manuscript.pdf"
        if completed.returncode != 0 or not pdf_path.is_file():
            return None
        return pdf_path.read_bytes()


__all__ = ["TEX_COMPILE_TIMEOUT", "TEX_ENGINES", "compile_pdf", "detect_tex_engine"]
