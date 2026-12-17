#!/usr/bin/env python3
"""GOAL-20261217-128 收口复检：标准断言集 + 本轮断言集 + 记录面。

与 GOAL-031…127 的验证器同形：公共面（受保护判据 / 规模门 / 产品根 / m0 条数 /
两树入口 / 规范页 / 记录自洽）**一行都不重写** —— 直接调用
`tools/closeout_recheck_assertions.standard_verdicts`。本文件只写本轮特有的**记录面**
（八条 EC 终态、宪章程序表、进度行、残余逐条明写）；形态与读数面收在
`tools/goal128_closeout_assertions.py`（不重跑 live、不出网）。

用法：`uv run --frozen --no-sync python -B tools/verify_goal128_closeout.py --root .
--verdict-only`；判词行只有 `PASS` / `FAIL` 且不含任何树的绝对路径。
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

STANDARD = "tools/closeout_recheck_assertions.py"
SELF = "tools/verify_goal128_closeout.py"
ASSERTIONS = "tools/goal128_closeout_assertions.py"
GOAL = ".cursor/plans/goals/GOAL-20261217-128-model-pool-and-concurrency-hardening.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261217-128-model-pool-and-concurrency-hardening.md"
ALL_PLAN = ".cursor/plans/ALL_PLAN.md"
PLAN = ".cursor/plans/tasks/PLAN-20261217-133-model-pool-and-concurrency-hardening.md"
EC_COUNT = 8
PROGRAM_SEQ = 96
LADDER_GOAL = "GOAL-20261217-128"
#: `### 残余` 小节里的条目行（`- `W-N``）。
RESIDUAL_ENTRY = re.compile(r"(?m)^- `W-(\d+)`")
UNCOVERED_MARKERS: tuple[str, ...] = tuple(f"`U-{n}`" for n in range(1, 7))
CLAIM_BOUNDARIES: tuple[str, ...] = ("`R-1`", "`R-2`", "`R-3`", "`R-4`")


def _load_path(path: Path, module_name: str) -> Any:
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


TOOLBOX = _load_path(
    Path(__file__).resolve().parent / "closeout_recheck_tools.py", "goal128_toolbox"
)


def _load_assertions() -> Any:
    path = Path(__file__).resolve().parent / "goal128_closeout_assertions.py"
    return _load_path(path, "goal128_assertions")


def load_standard(root: Path) -> Any | None:
    path = TOOLBOX.tree(root, STANDARD)
    if not path.is_file():
        return None
    return _load_path(path, "goal128_standard")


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


def _progress_verdicts(root: Path) -> list[Any]:
    progress_rows = TOOLBOX.progress_rows(root, LADDER_GOAL)
    return [
        TOOLBOX.verdict(
            "progress-records-this-goal",
            bool(progress_rows),
            "宪章「进展记录」必须有本 GOAL 的一行",
        ),
        TOOLBOX.verdict(
            "progress-row-names-the-recheck",
            any(Path(RECHECK).stem in line for line in progress_rows),
            "进展记录那一行的 RECHECK 列必须指向本轮复检文件",
        ),
    ]


def _ec_status_verdicts(goal: str) -> list[Any]:
    status = _frontmatter_status(goal)
    ids = [f"EC-{n:02d}" for n in range(1, EC_COUNT + 1)]
    statuses = {ec: ec_status(goal, ec) for ec in ids}
    if status == "ACHIEVED":
        return [
            TOOLBOX.verdict(
                f"goal-{ec.lower()}-status",
                value == "PASS",
                f"{ec}={value!r}（ACHIEVED 要求全 PASS）",
            )
            for ec, value in statuses.items()
        ]
    allowed = {"PASS", "PENDING", "BLOCKED"}
    return [
        TOOLBOX.verdict(
            "goal-ec-statuses-are-legal-values",
            all(value in allowed for value in statuses.values()),
            f"非 ACHIEVED 时 EC 取值必须属于 {sorted(allowed)}",
        ),
        TOOLBOX.verdict(
            "goal-does-not-claim-completion",
            status != "ACHIEVED" or all(v == "PASS" for v in statuses.values()),
            f"status={status!r} 且 EC={statuses}",
        ),
    ]


def _todo_projection_verdict(root: Path) -> Any:
    goal = TOOLBOX.text(root, GOAL)
    projection = TOOLBOX.text(root, ALL_PLAN)
    return TOOLBOX.verdict(
        "child-plan-is-projected",
        PLAN in goal and Path(PLAN).name in projection,
        "子 PLAN 既要在 GOAL 的 child_plans 里，也要在 ALL_PLAN 的投影里",
    )


def _residual_numbers(goal: str) -> list[int]:
    start = goal.find("### 残余")
    end = goal.find("### 未覆盖范围")
    if start == -1 or end == -1:
        return []
    return [int(value) for value in RESIDUAL_ENTRY.findall(goal[start:end])]


def _scope_verdicts(goal: str) -> list[Any]:
    verdicts: list[Any] = []
    for name, markers in (
        ("uncovered-scope-enumerated", UNCOVERED_MARKERS),
        ("claim-boundaries-enumerated", CLAIM_BOUNDARIES),
    ):
        missing = [item for item in markers if item not in goal]
        verdicts.append(TOOLBOX.verdict(name, not missing, ",".join(missing)))
    residuals = _residual_numbers(goal)
    verdicts.append(
        TOOLBOX.verdict(
            "residuals-enumerated",
            len(residuals) >= 11 and residuals == list(range(1, len(residuals) + 1)),
            f"残余必须从 W-1 起连续（读到 {residuals}）",
        )
    )
    return verdicts


def record_verdicts(root: Path) -> list[Any]:
    goal = TOOLBOX.text(root, GOAL)
    verdicts: list[Any] = [
        TOOLBOX.verdict(
            "goal-declares-eight-ecs",
            all(f"id: EC-{n:02d}" in goal for n in range(1, EC_COUNT + 1)),
            "GOAL 必须声明 EC-01…EC-08",
        ),
        _self_loading_verdict(),
        *_program_verdicts(root),
        *_progress_verdicts(root),
        _todo_projection_verdict(root),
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
    parser = argparse.ArgumentParser(description="GOAL-20261217-128 closeout verifier")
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
        format_line: Callable[[Any], str] = standard.verdict_line
    else:  # pragma: no cover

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
