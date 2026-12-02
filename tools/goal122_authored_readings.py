"""GOAL-122 EC-05 live 采集器：authored k=15 的**三列**读数（可断点续跑）。

复用 GOAL-121 的全部跑法（同协议、同方向、同 `declared_order`、同分母、独立库、
`--resume`），只加第三列 `design_block_repaired`：

    首跑成功 / 修复后成功 / **计划缺块被修复**

**为什么必须重跑而不是复用 GOAL-121 的证据**：本轮改了提示词拼装（EC-01 去重）与
缺块的失败面（EC-03）。同配置重跑才有可比性；GOAL-121 的 `12/15` 与 `14/15` 只作
**对照**，不并列表、不改分母、不跨 tier。

用法（凭据只由操作者注入）::

    set -a; . ./.env; set +a
    export RESEARCHOS_AUTHORED_SAFETY_PROFILE=authored-experiments-v1
    uv run --frozen --no-sync python -B tools/goal122_authored_readings.py \
        --out .cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json --resume
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:  # 直接以脚本运行 ⇒ 同级 import 可用
    sys.path.insert(0, str(_TOOLS_DIR))

from goal120_live_config import load_rows  # noqa: E402
from goal121_authored_readings import (  # noqa: E402
    TERMINAL_STATES,
    one_authored_run,
)
from goal121_readings_support import (  # noqa: E402
    DECLARED_ORDER,
    cost_rollup,
    dump,
    failure_histogram,
    token_rollup,
)
from goal121_readings_support import (  # noqa: E402
    DEFINITION as DEF_121,
)
from goal121_readings_support import (  # noqa: E402
    document as document_121,
)
from goal122_readings_support import (  # noqa: E402
    DEFINITION as DEF_122,
)
from goal122_readings_support import (  # noqa: E402
    MISSING_BLOCK_MARKERS,
    columns,
    finalize_row,
)

os.environ.setdefault("RESEARCHOS_RETMAX", "20")

SCHEMA = "goal122-authored-k15-v1"
DB_ROOT = Path("data/goal122-live")
#: GOAL-121 的对照读数（**只作对照**，不进本证据的分母）。
CONTRACT_121 = {"first_shot_success": 12, "after_repair_success": 14, "denominator": 15}


def _row_is_done(row: dict[str, Any] | None) -> bool:
    """沿用 GOAL-121 的口径（被拒行**也是一次读数**，`--resume` 不重摇骰子）。"""
    if not row:
        return False
    if row.get("create_status") not in (None, 200):
        return True
    return bool(row.get("run_id")) and str(row.get("state")) in TERMINAL_STATES


def _document(runs: list[dict[str, Any]], *, resumed_from: int) -> dict[str, Any]:
    """证据载荷：GOAL-121 的全部字段 + 本轮的三列与口径。"""
    payload = document_121(runs, [], resumed_from=resumed_from)
    payload["schema"] = SCHEMA
    payload["goal"] = "GOAL-20261202-122"
    payload["criterion"] = "EC-05"
    payload["columns"] = columns(runs)
    payload["definition"] = {**DEF_121, **DEF_122}
    payload["baseline_goal121"] = CONTRACT_121
    payload["baseline_note"] = (
        "GOAL-121 readings are shown for contrast only: same protocol and tier, a different "
        "prompt assembly (EC-01) and a different missing-block failure face (EC-03)"
    )
    payload["failure_histogram"] = failure_histogram(runs)
    payload["cost"] = cost_rollup(runs)
    payload["tokens"] = token_rollup(runs)
    payload["markers"] = {"missing_design_block": list(MISSING_BLOCK_MARKERS)}
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GOAL-122 authored k=15 readings (resumable)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="skip rows already recorded")
    parser.add_argument("--limit", type=int, default=0, help="run at most N rows (smoke test)")
    args = parser.parse_args(argv)
    existing = load_rows(args.out) if args.resume else {}
    runs: list[dict[str, Any]] = []
    completed = 0
    planned = list(DECLARED_ORDER)[: args.limit or None]
    for index, (direction_id, repetition) in enumerate(planned, start=1):
        row = existing.get(index)
        if _row_is_done(row):
            finalize_row(row)  # type: ignore[arg-type]
            runs.append(row)  # type: ignore[arg-type]
            completed += 1
            continue
        row = one_authored_run(index, direction_id, repetition, DB_ROOT)
        finalize_row(row)
        runs.append(row)
        dump(args.out, _document(runs, resumed_from=completed))
        print(json.dumps(_summary(row), ensure_ascii=False), flush=True)
    payload = _document(runs, resumed_from=completed)
    dump(args.out, payload)
    print(json.dumps({"columns": payload["columns"]}, ensure_ascii=False), flush=True)
    return 0


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": row.get("index"),
        "state": row.get("state"),
        "first_shot_success": row.get("first_shot_success"),
        "after_repair_success": row.get("after_repair_success"),
        "design_block_repaired": row.get("design_block_repaired"),
        "experiment_iterations": row.get("experiment_iterations"),
        "failure_class": row.get("failure_class"),
        "elapsed_seconds": row.get("elapsed_seconds"),
    }


if __name__ == "__main__":
    raise SystemExit(main())
