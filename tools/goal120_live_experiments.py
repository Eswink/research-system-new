"""GOAL-120 live 采集器：**可断点续跑**的 15 次 run 读数（EC-04/05/07）。

用法与纪律见 `goal120_live_config` / `goal120_run_support` 的 docstring；本文件只做：

1. `--resume`：读已有 JSON，**跳过已完成的 index**（终态 + run id），从下一个未完成行
   继续；不重跑已完成的 1..N（反证在 `tests/tooling/test_collector_resumes.py`）。
2. 每 run 完成即**原子**落盘（`atomic_write`），中断后磁盘上是完整 JSON。
3. `POST /runs` 非 200 ⇒ `create_error` 落响应体（截断 2000 字符；GOAL-119 `W-18`）。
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

from goal120_live_config import (  # noqa: E402
    DECLARED_ORDER,
    atomic_write,
    document,
    is_completed,
    load_rows,
)
from goal120_run_support import one_run  # noqa: E402

os.environ.setdefault("RESEARCHOS_RETMAX", "20")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GOAL-120 live run collector (15 runs, resumable)")
    parser.add_argument("--iterations", type=int, choices=(2, 3), default=3)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="skip completed rows and continue")
    args = parser.parse_args(argv)
    db_root = Path("data/goal120-live") / f"iter{args.iterations}"
    existing = load_rows(args.out) if args.resume else {}
    runs: list[dict[str, Any]] = []
    completed = 0
    for index, (direction_id, repetition) in enumerate(DECLARED_ORDER, start=1):
        row = existing.get(index)
        if is_completed(row):
            runs.append(row)  # type: ignore[arg-type]
            completed += 1
            continue
        row = one_run(index, direction_id, repetition, args.iterations, db_root)
        runs.append(row)
        atomic_write(args.out, document(args.iterations, runs, resumed_from=completed))
        print(
            json.dumps(
                {
                    "index": index,
                    "state": row.get("state"),
                    "reached_report": row.get("reached_report"),
                    "failed_phase": row.get("failed_phase"),
                    "audits": len(row.get("iteration_audit_ids") or []),
                    "elapsed_seconds": row.get("elapsed_seconds"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    atomic_write(args.out, document(args.iterations, runs, resumed_from=completed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
