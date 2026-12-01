"""GOAL-121 EC-04 的**修复回路探针**（从采集器拆出：规模门）。

逐个候选方向跑一次 authored run，**命中即停**（`experiment_iterations >= 2` 且终态
SUCCEEDED）；全部未命中 ⇒ `triggered=None` 并保留全部尝试 —— 如实记「这次没复现出失败」，
**不**把首跑成功读成修复成功。候选方向的依据都是环境事实（见下方注释），不是对模型的
欺骗。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:  # 直接以脚本运行 ⇒ 同级 import 可用
    sys.path.insert(0, str(_TOOLS_DIR))

#: 修复回路的候选方向（按「第一版大概率真的跑不起来」排序；**不是**人造失败）。
#:
#: 依据都是环境事实，不是对模型的欺骗：
#: 1. `distutils` 在 Python 3.12 **已被移除**（基础镜像 `python:3.12-slim`）⇒ 按名字引用
#:    `distutils.version.LooseVersion` 的脚本以 `ModuleNotFoundError` 退出（stderr 里点名）；
#: 2. 常量样本下 `max - min == 0` ⇒ 按字面实现会 `ZeroDivisionError`；
#: 3. 基础镜像**没有 numpy**（提示词也写明只有标准库）。
REPAIR_DIRECTIONS = (
    {
        "id": "R1",
        "field": "repair-loop",
        "text": (
            "compare the two version strings '1.10.0' and '1.9.3' using "
            "distutils.version.LooseVersion and report which one is newer as a metric"
        ),
    },
    {
        "id": "R2",
        "field": "repair-loop",
        "text": (
            "compute the ratio mean(x)/(max(x)-min(x)) for the constant sample "
            "x = [5,5,5,5] and report it as a metric"
        ),
    },
    {
        "id": "R3",
        "field": "repair-loop",
        "text": (
            "fit a least-squares line to a small x/y sample using the numpy library and report "
            "the slope, intercept and residuals as metrics"
        ),
    },
)


def _repair_summary(row: dict[str, Any], direction: dict[str, str]) -> dict[str, Any]:
    return {
        "kind": "repair_loop",
        "direction_id": direction["id"],
        "direction": direction["text"],
        "run_id": row.get("run_id"),
        "state": row.get("state"),
        "create_status": row.get("create_status"),
        "create_error": row.get("create_error"),
        "experiment_iterations": row.get("experiment_iterations"),
        "first_shot_success": row.get("first_shot_success"),
        "after_repair_success": row.get("after_repair_success"),
        "experiment_rows": row.get("experiment_rows"),
        "iteration_audits": row.get("iteration_audits"),
        "script_changes": row.get("script_changes"),
        "failure_messages": row.get("failure_messages"),
        "error": row.get("error"),
        "elapsed_seconds": row.get("elapsed_seconds"),
    }


def repair_probe(db_root: Path) -> dict[str, Any]:
    """**修复回路**取证（EC-04）：第一版失败 ⇒ plan 收判词改一版 ⇒ 成功。

    逐个候选方向跑，**命中即停**（`experiment_iterations >= 2` 且终态 SUCCEEDED）；
    全部未命中 ⇒ `triggered=None` 并保留全部尝试（如实记「这次没复现出失败」，
    不把首跑成功读成修复成功）。
    """
    from goal121_authored_readings import one_authored_run

    attempts: list[dict[str, Any]] = []
    for offset, direction in enumerate(REPAIR_DIRECTIONS):
        row = one_authored_run(100 + offset, 0, 1, db_root, direction=direction)
        summary = _repair_summary(row, direction)
        attempts.append(summary)
        if int(row.get("experiment_iterations") or 0) >= 2 and row.get("state") == "SUCCEEDED":
            return {"triggered": summary, "attempts": attempts}
    return {"triggered": None, "attempts": attempts}
