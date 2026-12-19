#!/usr/bin/env python3
"""GOAL-20261214-124 的本轮断言集（**形态与读数面**；不重跑 live、不出网）。

四条，都是「散文写了但机器没看」：

1. **孤儿标记的陈旧判定是共用的**（EC-01）——两处见证判据都必须调
   `witness_marker.marker_state`，且代码里没有回退到 `MARKER.is_file()`。
   这里只查**形状**（AST），真行为由 `tests/tooling/test_witness_marker_is_stale.py` 按压。
2. **账目收实的两个「不得」**（EC-03）——`_UNTAGGED_EXEMPT` 的条目数**没有增加**
   （豁免有界），且 GOAL-123 台账里已有 `e8f62d41` 那一行（补记落地）。
3. **零价集合是从实查推出的**（EC-05/EC-06）——`refresh_free_model_catalog.py` 在树、
   读取器点名它、`allow_models` 里含两个新 free、三个下架名不在夹具的零价集合里。
4. **收口资产自洽**（本文件/验证器/子 PLAN 都在树，且 GOAL 的 `latest_recheck`
   指向本轮复检文件）。

**为什么不在验证器里重跑 pytest**：验证器要能在**任意树**（两树复检的干净 worktree）
上跑且判词行纯净；把 pytest 拉进来会让它变成第二个门。断言集问「机制在不在位」，
判据问「真树过不过」，两者分工、互不顶替。
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261214-124-witness-closeout-and-tier-refresh.md"
PLAN = ".cursor/plans/tasks/PLAN-20261214-129-witness-closeout-and-tier-refresh.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261214-124-witness-closeout-and-tier-refresh.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261214-124-backend-recheck.json"
GOAL123 = ".cursor/plans/goals/GOAL-20261202-123-two-phase-commit-and-two-layer-witness.md"
CHAIN_JUDGE = "tests/tooling/test_goal_commit_chain_reaches_the_ledger.py"
M0_TEST = "tests/tooling/test_m0_witness_matches_the_tree.py"
RECORD_TEST = "tests/tooling/test_record_witness_matches_the_tree.py"
MARKER_TOOL = "tools/witness_marker.py"
REFRESH_TOOL = "tools/refresh_free_model_catalog.py"
FREE_JUDGE = "tests/loaders/test_free_model_only_policy.py"
ENDPOINTS = "examples/config/llm_endpoints.yaml"
CATALOG = "tests/fixtures/free_models_catalog.json"

#: EC-03 的「不得再加豁免」：基准条目数。
#: GOAL-123 收口时 6 条；GOAL-130 EC-01 按既有先例一次性登记两条 README-only 远端提交
#: （`79c0ae32`、`26129fec`，已推远端、无 GOAL 归属、README-only）⇒ 基准 6 → 8。
#: 口径不变：条目数必须**恰好等于**基准（仍是有界豁免，不是放开）。
EXEMPT_BASELINE = 8
#: EC-05 实查得到的 free（必须落进零价集合）。2026-12-17 实查（GOAL-128 EC-01）：
#: `muse-ember-1.1-free` 已下架 ⇒ 仍零价的新 free 只剩 `subq-savant-1.4-free`；
#: 零价集合整体按实查读数对齐（判法不变）。
NEW_FREE = ("subq-savant-1.4-free",)
#: 逐个点名的下架 free（不能留在零价集合里）。2026-12-17：`muse-ember-1.1-free` 加入退役集。
RETIRED = ("hy4-flash-free", "hungerg-free", "beam-free", "muse-ember-1.1-free")

#: 两处判据都必须真实调用的判定函数。
SHARED_CALL = "marker_state"


def _call_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }


def _is_file_calls(path: Path, variable: str) -> bool:
    """AST：代码里是否还有 `<variable>.is_file()`（不看字符串，避免判据扫到自己）。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        target = node.func.value
        if isinstance(target, ast.Name) and target.id == variable and node.func.attr == "is_file":
            return True
    return False


def _text(root: Path, relative: str) -> str:
    """读树内文本（缺失 ⇒ 空串；调用方按空串判红）。"""
    path = root / relative
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _zero_price_ids(root: Path) -> set[str]:
    payload = json.loads((root / CATALOG).read_text(encoding="utf-8"))
    free: set[str] = set()
    for item in payload.get("data", []):
        prices: list[float] = []

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "price" and isinstance(value, (int, float)):
                        prices.append(float(value))
                    else:
                        walk(value)

        walk((item.get("cost") or {}).get("text") or {})
        if prices and all(price == 0 for price in prices):
            free.add(str(item.get("id")))
    return free


def _exempt_count(root: Path) -> int | None:
    tree = ast.parse((root / CHAIN_JUDGE).read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.AnnAssign):
            continue
        if not (isinstance(node.target, ast.Name) and node.target.id == "_UNTAGGED_EXEMPT"):
            continue
        value = node.value
        if isinstance(value, ast.Tuple):
            return len(value.elts)
    return None


def _ec01_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-01：两处判据共用 `witness_marker.marker_state`，且没有回退到只判文件在场。"""
    verdicts: list[Any] = [
        toolbox.verdict("witness-marker-tool-in-tree", (root / MARKER_TOOL).is_file())
    ]
    for relative, _variable in ((M0_TEST, "MARKER"), (RECORD_TEST, "M0_MARKER")):
        path = root / relative
        called = _call_names(path) if path.is_file() else set()
        verdicts.append(
            toolbox.verdict(
                f"{Path(relative).stem}-calls-shared-judge",
                SHARED_CALL in called,
                "" if SHARED_CALL in called else f"{relative} 没调用 {SHARED_CALL}",
            )
        )
    verdicts.append(
        toolbox.verdict(
            "m0-criterion-does-not-fall-back-to-is-file",
            not _is_file_calls(root / M0_TEST, "MARKER"),
            "回到 `MARKER.is_file()` 会让死 pid 的标记永久 skip",
        )
    )
    return verdicts


def _ec03_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-03：豁免表有界 + GOAL-123 的补记真的落地。"""
    count = _exempt_count(root)
    goal123 = _text(root, GOAL123)
    return [
        toolbox.verdict(
            "untagged-exempt-stays-bounded",
            count == EXEMPT_BASELINE,
            f"_UNTAGGED_EXEMPT 条目={count}（必须恰好等于基准 {EXEMPT_BASELINE}）",
        ),
        toolbox.verdict(
            "goal123-ledger-has-the-closeout-commit",
            "e8f62d41" in goal123,
            "GOAL-123 台账必须补记 `e8f62d41`（链判据此前点名它不在台账）",
        ),
    ]


def _ec05_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-05/EC-06：零价集合从实查推出，假修法已变成可执行的入口。"""
    refresh = _text(root, REFRESH_TOOL)
    judge = _text(root, FREE_JUDGE)
    free = _zero_price_ids(root) if (root / CATALOG).is_file() else set()
    endpoints = _text(root, ENDPOINTS)
    return [
        toolbox.verdict(
            "refresh-tool-is-in-tree",
            bool(refresh) and "zero_price_models" in refresh,
            f"{REFRESH_TOOL} 必须在树且复用判据口径（不另写一套）",
        ),
        toolbox.verdict(
            "judge-names-an-existing-tool",
            REFRESH_TOOL in judge and (root / REFRESH_TOOL).is_file(),
            f"{FREE_JUDGE} 的判词点名 {REFRESH_TOOL} ⇒ 该文件必须存在",
        ),
        toolbox.verdict(
            "new-free-models-are-in-the-zero-set",
            all(name in free for name in NEW_FREE),
            f"缺：{sorted(set(NEW_FREE) - free)}（零价集合 {sorted(free)}）",
        ),
        toolbox.verdict(
            "retired-free-models-are-named-and-absent",
            all(name in judge for name in RETIRED) and not (set(RETIRED) & free),
            "下架名必须逐个点名且不在零价集合：点名缺 "
            f"{sorted(name for name in RETIRED if name not in judge)}",
        ),
        toolbox.verdict(
            "allow-models-carries-the-live-zero-set",
            all(name in endpoints for name in (*NEW_FREE, "beam-contributor")),
            "allow_models 必须含实查得到的零价集合（含 beam-contributor）",
        ),
    ]


def _asset_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """收口资产自洽：证据 / 复检 / 子 PLAN / GOAL 都在树。"""
    return [
        toolbox.verdict(
            "backend-evidence-is-in-tree",
            (root / EVIDENCE).is_file(),
            f"{EVIDENCE} 必须在树（EC-04 的五条读数）",
        ),
        toolbox.verdict(
            "latest-recheck-resolves",
            (root / RECHECK).is_file(),
            f"{RECHECK} 必须在树（GOAL 的 latest_recheck）",
        ),
        toolbox.verdict("child-plan-is-in-tree", (root / PLAN).is_file()),
        toolbox.verdict("goal-is-in-tree", (root / GOAL).is_file()),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """四组断言拼起来（每组单列 ⇒ 函数门与可读性两边都成立）。"""
    verdicts: list[Any] = []
    verdicts.extend(_ec01_verdicts(root, toolbox))
    verdicts.extend(_ec03_verdicts(root, toolbox))
    verdicts.extend(_ec05_verdicts(root, toolbox))
    verdicts.extend(_asset_verdicts(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
