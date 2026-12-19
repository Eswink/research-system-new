"""见证的指纹必须与它点名的 HEAD 提交树自洽（GOAL-20261218-130 EC-01）。

**它补哪一格**：已有判据只比对「见证 vs 当前树」，并检查 `terminal_line` 与 `green`
一致。但 `99f7eb73` 手改了 `RECORD-WITNESS.json` 的 `fingerprint_after` / `ran_at_head`
把见证的 head 指向另一个提交 —— 见证内部仍然 `terminal_line=FAILED` + `green=false`
自洽，`--verify-only` 在当时的树上也能报覆盖成立，直到树再动才露馅。缺的是：
`fingerprint_after.head` 点名的那个提交树的受判文件内容，必须逐条等于
`fingerprint_after.files`。手改 head 或任一文件 digest 都会在这里对不上。

**两向**：

1. 现树上的两枚见证（RECORD / M0）各判一次：`fingerprint_after.head` 的受判树
   与 `files` 逐条相等（集合相等，不是计数相等）。
2. 合成反证：改一个 digest 或改 head ⇒ 同一函数判红，并点名差在哪。

**边界**：本判据不替代覆盖判据（见证 vs 当前树）；它判的是「这枚见证自己有没有
被手改过」。
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / ".cursor" / "plans" / "goals" / "evidence"
TOOLS: tuple[tuple[str, str], ...] = (
    ("RECORD-WITNESS.json", "run_record_witness.py"),
    ("M0-WITNESS.json", "run_m0_with_witness.py"),
)
#: 两枚见证的进行中标记：见证在门**跑完后**才写 ⇒ 门内部的判据读到的还是旧见证，
#: 判红会是「判据成了它自己的反例」。与既有见证判据同手法：在场且 pid 存活 ⇒
#: skip 并点名（可见），陈旧 ⇒ 走正常判据路径。判定共用 `tools/witness_marker.py`。
MARKERS: tuple[Path, ...] = (
    EVIDENCE / "RECORD-WITNESS.in-progress",
    EVIDENCE / "M0-WITNESS.in-progress",
)

#: CI 的 `actions/checkout` 默认 `fetch-depth: 1`（与 `test_goal_commit_chain_reaches_the_ledger`
#: 同一形态）⇒ 浅克隆里只有 HEAD 一个提交，`git ls-tree <witness head>` 找不到那个对象。
#: 此时**点名 skip**（可见、带理由），不把「历史取不到」报成「见证被手改」。
_SHALLOW_REASON = (
    "shallow checkout: `git ls-tree <witness head>` cannot find the commit, so the "
    "witness fingerprint cannot be compared against its head tree here (needs full history; "
    "runs locally and on a non-shallow clone)"
)


def _require_full_history() -> None:
    """浅克隆无历史 ⇒ 点名 skip（不把「取不到对象」误报成判据红）。"""
    completed = subprocess.run(
        ("git", "rev-parse", "--is-shallow-repository"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.stdout.strip() == "true":
        pytest.skip(_SHALLOW_REASON)


def _load(name: str, path: Path) -> Any:
    """按路径加载工具模块（`tools/` 没有 `__init__.py`；先写 `sys.modules`）。"""
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _rows(fingerprint: object) -> set[tuple[str, str]]:
    files = fingerprint.get("files", []) if isinstance(fingerprint, dict) else []
    return {(str(item.get("path")), str(item.get("sha256"))) for item in files}


def _head_tree_rows(tool: Any, head: str) -> set[tuple[str, str]]:
    """`head` 提交树里、按工具自己的受判面筛过的 `(path, blob sha)` 集合。"""
    completed = subprocess.run(
        ("git", "ls-tree", "-r", "-z", head),
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", "replace")[:200]
        raise AssertionError(f"git ls-tree {head} 失败：{detail}")
    rows: set[tuple[str, str]] = set()
    for entry in completed.stdout.decode("utf-8").split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        blob = meta.split()[2]
        if tool._watched(path):
            rows.add((path, blob))
    return rows


def inconsistencies(
    tool: Any, witness: dict[str, Any], tree_rows: set[tuple[str, str]]
) -> list[str]:
    """见证 `fingerprint_after.files` 与它点名的 head 树之间的逐条差异（空 = 自洽）。"""
    recorded = _rows(witness.get("fingerprint_after"))
    added = sorted(recorded - tree_rows)
    removed = sorted(tree_rows - recorded)
    problems: list[str] = []
    if added:
        problems.append(f"见证有而 head 树没有（{len(added)} 项）：{added[:5]}")
    if removed:
        problems.append(f"head 树有而见证没有（{len(removed)} 项）：{removed[:5]}")
    return problems


def _witnesses() -> list[tuple[str, dict[str, Any]]]:
    """事件面检查：见证入口正在跑 ⇒ skip 并点名（不是静默通过）。"""
    marker_tool = _load("witness_marker", ROOT / "tools" / "witness_marker.py")
    for marker in MARKERS:
        state, reason = marker_tool.marker_state(marker)
        if state == "live":
            pytest.skip(
                f"见证入口正在运行（{marker.name} 在场且 pid 存活：{reason}）⇒ 见证在门跑完后"
                "才写；覆盖与自洽由跑完后写下的见证证明，不在门内部自证。"
            )
    loaded: list[tuple[str, dict[str, Any]]] = []
    for name, _tool_name in TOOLS:
        loaded.append((name, json.loads((EVIDENCE / name).read_text(encoding="utf-8"))))
    return loaded


def test_the_witness_fingerprint_matches_the_head_commit_tree_it_names() -> None:
    """两枚见证的 `fingerprint_after` 必须等于 `fingerprint_after.head` 那棵提交树。"""
    _require_full_history()
    for (name, tool_name), (_, witness) in zip(TOOLS, _witnesses(), strict=True):
        tool = _load(tool_name.removesuffix(".py"), ROOT / "tools" / tool_name)
        head = str(witness.get("fingerprint_after", {}).get("head", ""))
        assert len(head) == 40, f"{name} 的 fingerprint_after.head 不是 40 位提交：{head!r}"
        problems = inconsistencies(tool, witness, _head_tree_rows(tool, head))
        assert problems == [], f"{name} 的指纹与它点名的 head 提交树不一致（疑被手改）：{problems}"


def test_a_hand_edited_witness_fingerprint_is_refused() -> None:
    """反证：改一个 digest 或把 head 换成另一提交 ⇒ 同一函数判红并点名。"""
    _require_full_history()
    witness = dict(_witnesses())[TOOLS[0][0]]
    tool = _load("run_record_witness", ROOT / "tools" / "run_record_witness.py")
    head = str(witness["fingerprint_after"]["head"])
    tree_rows = _head_tree_rows(tool, head)
    assert inconsistencies(tool, witness, tree_rows) == [], "真实见证先要自洽，反证才有意义"

    tampered = json.loads(json.dumps(witness))
    first = tampered["fingerprint_after"]["files"][0]
    first["sha256"] = "0" * 40
    assert inconsistencies(tool, tampered, tree_rows), "改一个 digest 必须被点名"

    # 找一个受判树内容与见证不同的提交（最近的提交可能只改工作树外内容/记录面以外的
    # 等价快照）；把 head 指向它 ⇒ 必须被点名。
    history = subprocess.run(
        ("git", "rev-list", "--max-count=40", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.split()
    for candidate in history:
        if candidate == head:
            continue
        candidate_tree = _head_tree_rows(tool, candidate)
        if candidate_tree != tree_rows:
            assert inconsistencies(tool, witness, candidate_tree), "把 head 指向另一提交必须被点名"
            break
    else:
        raise AssertionError("找不到受判树内容与见证不同的历史提交 ⇒ 反证臂失去对象")


def test_a_pass_terminal_line_implies_green_in_both_witnesses() -> None:
    """`terminal_line` 为 PASS 时 `green` 必为 true（两枚见证逐条钉住）。"""
    for name, witness in _witnesses():
        terminal = str(witness.get("terminal_line", "")).strip()
        assert terminal, f"{name} 的 terminal_line 为空"
        says_pass = terminal.startswith("PASS:")
        assert (witness.get("green") is True) == says_pass, (
            f"{name} 的 green={witness.get('green')!r} 与终态行 {terminal!r} 不一致"
        )
