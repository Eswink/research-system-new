"""GOAL-121 authored k=15 读数的**口径与纯函数**（EC-03/EC-07）。

**为什么单列**：`tools/goal121_authored_readings.py` 要守 450 行规模门；把「方向 /
轮转表 / 定义 / 分类 / 两列 / 成本合并」放这里，主脚本只剩「跑一次 → 落一次盘」。

**判据口径先写死再开跑**：`DEFINITION` 的每一项都是**读数定义**；空 `runs` 的分子是
0（「没跑」），分母恒为 15（判据不因失败率调整）。

**只从事实推导**（GOAL-121 EC-03）：分类读 run/phase 状态、实验行的
`result.failure_reason` 与失败事件文本；取不到 ⇒ `unknown`，不猜进某个命名类。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:  # 直接以脚本运行 ⇒ 同级 import 可用
    sys.path.insert(0, str(_TOOLS_DIR))

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PROJECT = "example-project"
PROTOCOL = "authored_experiment_v1.yaml"
PROTOCOL_ID = "authored_experiment_v1_0_0"
PROBE_PROTOCOL = "code_exec_probe_v1.yaml"
SCHEMA = "goal121-authored-k15-v1"
DENOMINATOR = 15

#: 5 个方向（模型据此撰写实验脚本；都足够短，能在沙箱里秒级跑完）。
DIRECTIONS = [
    {
        "id": "A1",
        "field": "computer-science",
        "text": "compare insertion sort and built-in sort on small integer arrays",
    },
    {
        "id": "A2",
        "field": "algorithms",
        "text": "count primes by trial division up to a small bound",
    },
    {
        "id": "A3",
        "field": "numerical-methods",
        "text": "bisection root finding convergence on a simple polynomial",
    },
    {
        "id": "A4",
        "field": "systems",
        "text": "hash table collision counts for sequential integer keys",
    },
    {
        "id": "A5",
        "field": "data-analysis",
        "text": "running mean and variance over a small synthetic series",
    },
]
#: 5 方向 × 3 次（**写死**；分母 15 与它同源）。
DECLARED_ORDER = [(index % 5, index // 5 + 1) for index in range(DENOMINATOR)]
DIRECTION_LOOKUP = {index: direction for index, direction in enumerate(DIRECTIONS)}

#: 失败分类闭集（只从事实推导；`unknown` 是「事实不足」的显式值）。
FAILURE_CLASSES = (
    "create_refused",
    "plan_failed",
    "experiment_exit",
    "experiment_timeout",
    "experiment_missing_result",
    "metrics_invalid",
    "no_tool_call",
    "unknown",
)

DEFINITION = {
    "first_shot_success": (
        "run terminal state is SUCCEEDED and the experiment phase was entered exactly once "
        "(the plan's script ran correctly on the first try)"
    ),
    "after_repair_success": (
        "run terminal state is SUCCEEDED, regardless of how many experiment entries it took "
        "(bounded by the protocol's max_iterations=2)"
    ),
    "experiment_iterations": "number of phase.started entries recorded for the experiment phase",
    "failure_class": (
        "create_refused: POST /runs returned non-200; plan_failed: the plan phase ended "
        "FAILED/CANCELLED; metrics_invalid: the experiment run was scientific but the run "
        "failed at the acceptance gate; experiment_timeout / experiment_missing_result / "
        "experiment_exit: derived from the experiment rows' failure_reason; no_tool_call: the "
        "experiment phase failed and the run has no experiment row at all (the plan produced "
        "nothing runnable); unknown: nothing above fits (never guessed into a named class)"
    ),
    "columns_formula": "first_shot_success = sum(first_shot_success) / 15; "
    "after_repair_success = sum(after_repair_success) / 15 — denominator fixed at 15",
}


def blank_row(
    index: int, direction: dict[str, str], repetition: int, db_root: Path
) -> dict[str, Any]:
    """一次 run 的初始读数（字段先写全 ⇒ 失败路径也有同一形状）。"""
    return {
        "index": index,
        "direction_id": direction["id"],
        "direction": direction["text"],
        "field": direction["field"],
        "repetition": repetition,
        "protocol": PROTOCOL,
        "db_path": str(db_root / f"run-{index:02d}.db"),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "create_status": None,
        "create_error": None,
        "run_id": "",
        "state": None,
        "phase_states": {},
        "iterations": {},
        "experiment_iterations": 0,
        "first_shot_success": False,
        "after_repair_success": False,
        "failure_class": None,
        "experiment_rows": [],
        "failure_messages": [],
        "code_digests": [],
        "iteration_audits": [],
        "script_changes": [],
        "tool_outputs": [],
        "tokens": None,
        "cost": None,
        "elapsed_seconds": None,
        "error": None,
    }


def classify(row: dict[str, Any]) -> str | None:
    """一行 → `FAILURE_CLASSES` 之一；成功行 ⇒ `None`（两列自会读它）。"""
    if row.get("create_status") not in (None, 200):
        return "create_refused"
    if row.get("state") == "SUCCEEDED":
        return None
    messages = " \n ".join(str(item) for item in row.get("failure_messages") or [])
    rows = list(row.get("experiment_rows") or [])
    if "acceptance gate" in messages and any(_scientific(item) for item in rows):
        return "metrics_invalid"
    states = dict(row.get("phase_states") or {})
    if states.get("plan") in {"FAILED", "CANCELLED"}:
        return "plan_failed"
    if states.get("experiment") in {"FAILED", "CANCELLED"}:
        if not rows:
            return "no_tool_call"
        reasons = " ".join(str(item.get("failure_reason") or "") for item in rows)
        if "timed out" in reasons or any(item.get("state") == "TIMED_OUT" for item in rows):
            return "experiment_timeout"
        if "missing experiment_result.json" in reasons:
            return "experiment_missing_result"
        return "experiment_exit"
    return "unknown"


def _scientific(item: dict[str, Any]) -> bool:
    return str(item.get("state")) in {"SUCCEEDED", "NEGATIVE_RESULT"}


def finalize_columns(row: dict[str, Any]) -> None:
    """两列 + 归纳（只从已落盘的事实：终态、实验相进入次数、实验行状态）。"""
    entries = list((row.get("iterations") or {}).get("experiment") or [])
    row["experiment_iterations"] = len(entries)
    succeeded = row.get("state") == "SUCCEEDED"
    row["first_shot_success"] = bool(succeeded and len(entries) == 1)
    row["after_repair_success"] = bool(succeeded)
    row["failure_class"] = classify(row)


def columns(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """两列读数（分子现算；分母恒 15）。空 `runs` ⇒ 0/15（不是「全失败」）。"""
    first = sum(1 for row in rows if row.get("first_shot_success"))
    repaired = sum(1 for row in rows if row.get("after_repair_success"))
    return {
        "first_shot_success": first,
        "after_repair_success": repaired,
        "denominator": DENOMINATOR,
        "first_shot_rate": round(first / DENOMINATOR, 6),
        "after_repair_rate": round(repaired / DENOMINATOR, 6),
    }


def failure_histogram(rows: list[dict[str, Any]]) -> dict[str, int]:
    """失败分类直方图（成功行不计数；类别闭集外的值不出现）。"""
    counts = {name: 0 for name in FAILURE_CLASSES}
    for row in rows:
        name = row.get("failure_class")
        if name in counts:
            counts[name] += 1
    return counts


def cost_rollup(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """15 次成本合并：**同 (定价版本, digest) 才求和**；状态传播最差值（EC-07）。

    一个 run 一个库 ⇒ 逐 run 读数相加不会跨 run 双计（每个 run 的 `/cost` 只看自己
    的 usage）。有 `MONETARY_UNAVAILABLE` / `USAGE_UNKNOWN` / `NO_DATA` /
    `CURRENCY_CONFLICT` 的行 ⇒ 总额为 `None` 并如实标最差状态；`PARTIALLY_METERED`
    行有小计但总额不完整 ⇒ `total_minor=None` + `complete=false`。
    """
    costs = [row["cost"] for row in rows if isinstance(row.get("cost"), dict)]
    versions = {(item.get("pricing_version"), item.get("pricing_digest")) for item in costs}
    amounts = [item.get("total") or {} for item in costs]
    statuses = [str(item.get("status")) for item in amounts]
    blocking = {
        "MONETARY_UNAVAILABLE",
        "USAGE_UNKNOWN",
        "NO_DATA",
        "CURRENCY_CONFLICT",
        "PARTIALLY_METERED",
    }
    worst = next((name for name in statuses if name in blocking), None)
    complete = bool(costs) and worst is None and len(versions) == 1
    present = [item["minor_units"] for item in amounts if isinstance(item.get("minor_units"), int)]
    subtotal = sum(present) if present else None
    total = subtotal if complete else None
    return {
        "runs_with_cost": len(costs),
        "pricing_pairs": sorted(
            [{"version": version, "digest": digest} for version, digest in versions],
            key=lambda item: (str(item["version"]), str(item["digest"])),
        ),
        "per_run_status": statuses,
        "worst_status": worst,
        "total_minor": total,
        # 不完整时**仍给出已计量小计**（可读），同时 total_minor=None（不冒充总额）。
        "known_subtotal_minor": subtotal,
        "summed_runs": len(present),
        "currency": next((item.get("currency") for item in amounts if item.get("currency")), None),
        "complete": complete,
        "note": (
            "total is summed only when every run shares one (pricing_version, pricing_digest) "
            "and no run is partially metered; otherwise it is null and worst_status names why"
        ),
    }


def token_rollup(rows: list[dict[str, Any]]) -> dict[str, Any]:
    values = [row.get("tokens") for row in rows]
    known = [item for item in values if isinstance(item, int)]
    return {
        "runs_with_tokens": len(known),
        "total_tokens": sum(known) if known else None,
        "note": "tokens are per-run usage rows summed; a missing value is null, never 0",
    }


def document(
    runs: list[dict[str, Any]],
    probes: list[dict[str, Any]],
    *,
    repair_probe: dict[str, Any] | None = None,
    resumed_from: int = 0,
) -> dict[str, Any]:
    from goal120_live_config import _digest, _git_state, _tier

    return {
        "schema": SCHEMA,
        "goal": "GOAL-20261201-121",
        "criterion": "EC-03 / EC-07",
        "protocol": {"id": PROTOCOL_ID, "path": f"examples/protocols/{PROTOCOL}"},
        "protocol_sha256": _digest(f"examples/protocols/{PROTOCOL}"),
        "authored_back_edge": {"when": "experiment_failed", "goto": "plan", "max_iterations": 2},
        "code": _git_state(),
        "model_tier": _tier(),
        "directions": DIRECTIONS,
        "declared_order": [
            {"index": index + 1, "direction_id": DIRECTIONS[item[0]]["id"], "repetition": item[1]}
            for index, item in enumerate(DECLARED_ORDER)
        ],
        "definition": DEFINITION,
        "resumed_from": resumed_from,
        "runs": runs,
        "probes": probes,
        "repair_probe": repair_probe,
        "columns": columns(runs),
        "failure_histogram": failure_histogram(runs),
        "cost": cost_rollup(runs),
        "tokens": token_rollup(runs),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def dump(path: Path, payload: dict[str, Any]) -> None:
    """原子落盘（复用 GOAL-120 的实现：中断后磁盘上是完整 JSON，不是半个）。"""
    from goal120_live_config import atomic_write

    atomic_write(path, payload)


__all__ = [
    "DECLARED_ORDER",
    "DEFINITION",
    "DENOMINATOR",
    "DIRECTIONS",
    "DIRECTION_LOOKUP",
    "FAILURE_CLASSES",
    "PROBE_PROTOCOL",
    "PROTOCOL",
    "PROTOCOL_ID",
    "blank_row",
    "classify",
    "columns",
    "cost_rollup",
    "document",
    "dump",
    "failure_histogram",
    "finalize_columns",
    "token_rollup",
]
