"""被点名的 `tools/` 脚本的四道门（实现部分；判据在 `test_tooling_scripts_meet_product_gates.py`）。

**为什么单列**：那条判据贴着 450 行硬上限，而 `IN_SCOPE` 每加一个脚本就多一行。
把「怎么跑门」移到这里，判据文件只剩清单与断言 —— 两边都保持在可读长度内
（与 `tools/closeout_recheck_tools.py` 同一个理由），语义一字未改。
"""

from __future__ import annotations

import ast
import subprocess
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

#: 规模的既有计数口径（与 `tests/tooling/test_python_source_limits.py` 同源）。
MAX_FILE_LINES = 450
MAX_FUNCTION_LINES = 50


def _run(command: Sequence[str], root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", *command],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _gate(root: Path, relatives: Sequence[str], argv: Sequence[str], label: str) -> list[str]:
    """跑一道门：不通过即返回问题（不是「打印一下」）；三个包装共用这一份。"""
    paths = [str(root.joinpath(*item.split("/"))) for item in relatives]
    result = _run([*argv, *paths], root)
    if result.returncode == 0:
        return []
    return [f"{label} 不通过：{result.stdout.strip() or result.stderr.strip()}"]


def format_problems(root: Path, relatives: Sequence[str]) -> list[str]:
    """`ruff format --check`：不通过即返回问题（不是「打印一下」）。"""
    return _gate(root, relatives, ["ruff", "format", "--check"], "ruff format --check")


def lint_problems(root: Path, relatives: Sequence[str]) -> list[str]:
    """`ruff check`：既有配置（含 `max-complexity = 10`、行宽 100）原样生效。"""
    return _gate(root, relatives, ["ruff", "check"], "ruff check")


#: 仓库自己的 mypy 配置（`strict = true`）。**必须显式传**：按压用例在 `tmp_path` 上
#: 跑门，`cwd` 里没有 `pyproject.toml` ⇒ mypy 会退化到宽松默认，「未注解」不再是错
#: （实测：四道门里唯独 mypy 在人造坏脚本上空转）。
_REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = _REPO_ROOT / "pyproject.toml"


def typecheck_problems(root: Path, relatives: Sequence[str]) -> list[str]:
    """`mypy`：既有 `strict = true` 配置；**实测可稳定机械执行** ⇒ 不得假绿。"""
    return _gate(root, relatives, ["mypy", "--config-file", str(CONFIG)], "mypy")


def function_spans(path: Path) -> Iterator[tuple[str, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.end_lineno:
            yield node.name, node.end_lineno - node.lineno + 1


def size_problems(root: Path, relatives: Sequence[str]) -> list[str]:
    """规模：函数 ≤ 50 行（`end_lineno - lineno + 1`）、文件 ≤ 450 行（`splitlines()`）。"""
    problems: list[str] = []
    for relative in relatives:
        path = root.joinpath(*relative.split("/"))
        if not path.is_file():
            problems.append(f"{relative} 不存在")
            continue
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > MAX_FILE_LINES:
            problems.append(f"{relative} 超过 {MAX_FILE_LINES} 行（{line_count}）")
        oversized = [name for name, span in function_spans(path) if span > MAX_FUNCTION_LINES]
        if oversized:
            problems.append(f"{relative} 有超过 {MAX_FUNCTION_LINES} 行的函数：{oversized}")
    return problems


__all__ = [
    "MAX_FILE_LINES",
    "MAX_FUNCTION_LINES",
    "format_problems",
    "function_spans",
    "lint_problems",
    "size_problems",
    "typecheck_problems",
]
