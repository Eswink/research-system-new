"""GOAL-122 EC-05 的**第三列**：`design_block_repaired` 的口径（纯函数，可离线判）。

**它补哪一格**：GOAL-121 的 k=15 采集器只有两列（首跑成功 / 修复后成功）。本轮把
`W-33` 修成「缺块 ⇒ plan 相判负 + 有界重问」之后，第三列才有意义 —— 它数的是
**计划缺块被修复过**的次数：那些 run 在修复前会被 `POST /runs` 直接 422 拒掉（
`create_refused`），根本不会出现在分母里。

**口径（先写死再开跑，与两列同一条纪律）**：

- `design_block_repaired` = 该 run 的**首次** plan 相失败消息点名缺设计块，
  且该 run 最终 `SUCCEEDED`；
- 「点名缺块」只认读取器/重问的**逐字**标记（`experiment_design` 键 + 「no ... block」
  形态），**不**按「失败过」猜；
- 只从落盘事实算（终态 + plan 相失败消息 + 实验相进入次数），不读时钟、不出网。

**分母不变**：三列共用 `DENOMINATOR = 15`；`design_block_repaired` 是**子集读数**
（它不替代另两列，也不改变它们）。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

#: 两列口径的唯一权威（第三列与它们同源，不另写一套）。
from goal121_readings_support import DENOMINATOR  # noqa: E402

#: 「计划缺设计块」的逐字标记（读取器与重问消息共有的那两个片段）。
#:
#: 两条真实消息形态都含这两段（`design_from_plan` 的读取器与 `deliverable_reask` 的重问
#: 原因）：`"carries no 'experiment_design' block"` / `"carries no `experiment_design` block"`。
#: **不**用宽词 `block` 单独判 —— 它会撞上任何提到 block 的消息（那正是「按失败猜」）。
MISSING_BLOCK_MARKERS = ("carries no", "experiment_design")

#: plan 相「判负」的状态闭集（PAUSED 不算判负：那是停车等重排）。
_FAILED_PHASES = frozenset({"FAILED", "CANCELLED"})


def plan_failed_with_missing_block(row: dict[str, Any]) -> bool:
    """该 run 的 plan 相是否**因缺设计块**判负（只认逐字标记，不猜）。"""
    states = dict(row.get("phase_states") or {})
    if str(states.get("plan")) not in _FAILED_PHASES:
        return False
    messages = " \n ".join(str(item) for item in row.get("failure_messages") or [])
    return all(marker in messages for marker in MISSING_BLOCK_MARKERS)


def design_block_repaired(row: dict[str, Any]) -> bool:
    """缺块被判负**且最终成功** ⇒ 那一格被修复了（这是第三列的分子口径）。"""
    return bool(plan_failed_with_missing_block(row) and row.get("state") == "SUCCEEDED")


def finalize_row(row: dict[str, Any]) -> None:
    """补齐第三列（在 `goal121` 的 `finalize_columns` **之后**调用）。"""
    row["design_block_repaired"] = design_block_repaired(row)


def columns(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """三列读数（分子现算；分母恒 15 —— 与 GOAL-121 同一条纪律）。"""
    first = sum(1 for row in rows if row.get("first_shot_success"))
    repaired = sum(1 for row in rows if row.get("after_repair_success"))
    block = sum(1 for row in rows if row.get("design_block_repaired"))
    return {
        "first_shot_success": first,
        "after_repair_success": repaired,
        "design_block_repaired": block,
        "denominator": DENOMINATOR,
        "first_shot_rate": round(first / DENOMINATOR, 6),
        "after_repair_rate": round(repaired / DENOMINATOR, 6),
        "design_block_repaired_rate": round(block / DENOMINATOR, 6),
    }


DEFINITION = {
    "first_shot_success": "carried verbatim from GOAL-121 (run SUCCEEDED, one experiment entry)",
    "after_repair_success": "carried verbatim from GOAL-121 (run SUCCEEDED, any entries)",
    "design_block_repaired": (
        "the plan phase failed by name for a missing `experiment_design` block and the run "
        "still ended SUCCEEDED (before GOAL-122 this row would have been a 422 create_refused "
        "and would never have been counted at all)"
    ),
    "denominator": "fixed at 15 (5 directions x 3), never adjusted for failures",
    "columns_formula": "each column is sum(flag) / 15; the third column is a subset reading "
    "and does not replace or alter the first two",
}


__all__ = [
    "DEFINITION",
    "MISSING_BLOCK_MARKERS",
    "columns",
    "design_block_repaired",
    "finalize_row",
    "plan_failed_with_missing_block",
]
