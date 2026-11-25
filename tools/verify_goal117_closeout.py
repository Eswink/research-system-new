#!/usr/bin/env python3
"""GOAL-20261125-117 收口复检：**标准断言集 + 本轮读数面 + 记录面**。

与 GOAL-023…115 的收口验证器同形：公共面（受保护判据 / 规模门 / 产品根 / m0 条数 /
两树入口 / 规范页 / 记录自洽）**一行都不重写** —— 直接调用
`tools/closeout_recheck_assertions.standard_verdicts`。本文件只写本 GOAL 特有的
**记录面**（九条 EC 终态、宪章记账、残余逐条明写）；读数面（两条完成率读数、定义稳定性、
三类修复的判据文件、AGPL 许可、未交付项不得宣称）收在
`tools/goal117_closeout_assertions.py`。

**这个 GOAL 是 BLOCKED，不是 ACHIEVED**：验证器因此按 `status` 分叉 —— 未收口时只判
「EC 取值合法」，且**不要求** `arrival_rate >= 0.70`（那会逼着人去改分母，正是硬约束 2
禁止的动作）。读数面判的是**自洽与如实**。

用法：`uv run --frozen --no-sync python -B tools/verify_goal117_closeout.py --root .
--verdict-only`；判词行只有 `PASS` / `FAIL` 且不含任何树的绝对路径。
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

STANDARD = "tools/closeout_recheck_assertions.py"
SELF = "tools/verify_goal117_closeout.py"
ASSERTIONS = "tools/goal117_closeout_assertions.py"

GOAL = ".cursor/plans/goals/GOAL-20261125-117-full-stack-catch-up.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261126-117-cycle1-blocked.md"
ALL_PLAN = ".cursor/plans/ALL_PLAN.md"

EC_COUNT = 9
PROGRAM_SEQ = 85
LADDER_GOAL = "GOAL-20261125-117"

#: 本轮残余 / 未覆盖 / 声称边界（逐条明写；不得留空）。
RESIDUAL_MARKERS: tuple[str, ...] = tuple(f"`W-{n}`" for n in range(1, 8))
UNCOVERED_MARKERS: tuple[str, ...] = ("`U-1`", "`U-2`", "`U-3`")
CLAIM_BOUNDARIES: tuple[str, ...] = ("`R-1`", "`R-2`", "`R-3`", "`R-4`")


def _load(name: str, filename: str, module_name: str) -> Any:
    path = Path(__file__).resolve().parent / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


TOOLBOX = _load("toolbox", "closeout_recheck_tools.py", "goal117_toolbox")


def _load_assertions() -> Any:
    """按路径加载**本 GOAL 自己**的断言集（形状与 023…115 同源：`Path(...) / "<file>"`）。"""
    path = Path(__file__).resolve().parent / "goal117_closeout_assertions.py"
    spec = importlib.util.spec_from_file_location("goal117_assertions", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules["goal117_assertions"] = module
    spec.loader.exec_module(module)
    return module


def load_standard(root: Path) -> Any | None:
    """按路径加载标准断言集（`root` 下的那一份；两树各自解析自己的）。"""
    path = TOOLBOX.tree(root, STANDARD)
    if not path.is_file():
        return None
    return _load("standard", str(path), "goal117_standard")


def ec_status(goal_text: str, ec_id: str) -> str:
    marker = f"  - id: {ec_id}\n"
    index = goal_text.find(marker)
    if index == -1:
        return "MISSING"
    tail = goal_text[index:]
    stop = tail.find("\n  - id: ")
    block = tail[: stop if stop != -1 else len(tail)]
    for line in block.splitlines():
        if line.strip().startswith("status:"):
            return line.split(":", 1)[1].strip()
    return "MISSING"


def _frontmatter_status(goal: str) -> str:
    if not goal.startswith("---"):
        return "MISSING"
    body = goal.split("---", 2)
    if len(body) < 3:
        return "MISSING"
    for line in body[1].splitlines():
        if line.startswith("status:"):
            return line.split(":", 1)[1].strip()
    return "MISSING"


def _self_loading_verdict() -> Any:
    digits = "".join(ch for ch in Path(__file__).name.split("_")[1] if ch.isdigit())
    expected = f"goal{digits}_closeout_assertions.py"
    source = Path(__file__).read_text(encoding="utf-8")
    loaded_own = f'"{expected}"' in source.split("def _load_assertions")[1]
    return TOOLBOX.verdict(
        "self-loads-its-own-assertions",
        loaded_own,
        "" if loaded_own else f"加载的不是本轮断言集（应为 {expected}）",
    )


def _program_verdicts(root: Path) -> list[Any]:
    charter = TOOLBOX.text(root, ".cursor/plans/goals/MAINLINE.md")
    rows = [
        line
        for line in charter.splitlines()
        if line.startswith(f"| {PROGRAM_SEQ} | {LADDER_GOAL} |")
    ]
    return [
        TOOLBOX.verdict(
            "program-table-has-this-round",
            bool(rows),
            f"宪章程序表必须有 `| {PROGRAM_SEQ} | {LADDER_GOAL} |` 那一行",
        ),
        TOOLBOX.verdict(
            "program-row-has-six-cells",
            bool(rows) and len(rows[0].strip("|").split("|")) == 6,
            "程序表每行六格（序 / GOAL id / 轴 / 目标 / 依赖 / 能力域）",
        ),
    ]


def _ec_status_verdicts(goal: str) -> list[Any]:
    status = _frontmatter_status(goal)
    statuses = {
        f"EC-{index:02d}": ec_status(goal, f"EC-{index:02d}") for index in range(1, EC_COUNT + 1)
    }
    if status == "ACHIEVED":
        return [
            TOOLBOX.verdict(f"goal-{ec.lower()}-status", value == "PASS", f"{ec}={value!r}")
            for ec, value in statuses.items()
        ]
    allowed = {"PASS", "PENDING", "BLOCKED"}
    return [
        TOOLBOX.verdict(
            "goal-ec-statuses-are-legal-values",
            all(value in allowed for value in statuses.values()),
            f"非 ACHIEVED 时 EC 取值必须属于 {sorted(allowed)}: {statuses}",
        ),
        TOOLBOX.verdict(
            "goal-does-not-claim-completion",
            status != "ACHIEVED" or all(v == "PASS" for v in statuses.values()),
            f"status={status!r} 且 EC={statuses} —— 声称完成就必须逐条 PASS",
        ),
    ]


def _scope_verdicts(goal: str) -> list[Any]:
    verdicts: list[Any] = []
    for name, markers in (
        ("uncovered-scope-enumerated", UNCOVERED_MARKERS),
        ("residuals-enumerated", RESIDUAL_MARKERS),
        ("claim-boundaries-enumerated", CLAIM_BOUNDARIES),
    ):
        missing = [item for item in markers if item not in goal]
        verdicts.append(TOOLBOX.verdict(name, not missing, ",".join(missing)))
    return verdicts


def record_verdicts(root: Path) -> list[Any]:
    goal = TOOLBOX.text(root, GOAL)
    verdicts: list[Any] = [
        TOOLBOX.verdict(
            "goal-declares-nine-ecs",
            all(f"id: EC-{n:02d}" in goal for n in range(1, EC_COUNT + 1)),
            "GOAL 必须声明 EC-01…EC-09",
        ),
        _self_loading_verdict(),
        *_program_verdicts(root),
        *_ec_status_verdicts(goal),
    ]
    for relative in (RECHECK, ALL_PLAN, ASSERTIONS, SELF):
        verdicts.append(
            TOOLBOX.verdict(f"record-{Path(relative).name}", TOOLBOX.tree(root, relative).is_file())
        )
    verdicts.append(
        TOOLBOX.verdict(
            "goal-latest-recheck-resolves",
            RECHECK in goal and TOOLBOX.tree(root, RECHECK).is_file(),
            "GOAL frontmatter 的 latest_recheck 必须指向本轮复检文件且它在树",
        )
    )
    verdicts.extend(_scope_verdicts(goal))
    return verdicts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GOAL-20261125-117 closeout verifier")
    parser.add_argument("--root", default=".")
    parser.add_argument("--verdict-only", action="store_true")
    return parser


def verdicts_for(root: Path) -> list[Any]:
    module = _load_assertions()
    verdicts: list[Any] = list(module.assertion_verdicts(root, TOOLBOX))
    standard = load_standard(root)
    if standard is not None:
        verdicts.extend(standard.standard_verdicts(root))
    verdicts.extend(record_verdicts(root))
    return verdicts


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    root = Path(args.root).resolve()
    verdicts = verdicts_for(root)
    standard = load_standard(root)
    if standard is not None:
        format_line = standard.verdict_line
    else:  # 标准集缺席时的退化格式（两树复检仍可比）

        def format_line(item: Any) -> str:
            return f"{'PASS' if item.ok else 'FAIL'} {item.name}"

    lines: list[str] = [format_line(verdict) for verdict in verdicts]
    failed = [item for item in verdicts if not item.ok]
    if not args.verdict_only:
        lines.append(f"SUMMARY total={len(verdicts)} failed={len(failed)}")
    print("\n".join(lines))
    return 1 if failed else 0


assert_callable: Callable[..., Any] = verdicts_for

if __name__ == "__main__":
    raise SystemExit(main())
