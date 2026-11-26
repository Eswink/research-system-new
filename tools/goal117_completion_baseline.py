"""GOAL-20261125-117 EC-01：**完成率基线读数**（15 次旗舰十一相 run，只取读数）。

**它补哪一格**：本仓历史上唯一可用的完成率是**混合口径**（4 SUCCEEDED / 36 次，跨越多个
协议、多个模型站、多个调试窗口）。混合口径不能被后来的几次成功抹平，也不能回答「现在有
多能跑完」。本工具取一份**同一协议、同一模型档、固定方向、固定顺序、N=5 重复**的读数，
作为 EC-02 的唯一对照基线。

**它不修任何东西**：不碰产品代码、不改判据、不改装配。失败按域 `FailureCategory` 分类后
如实记下（取不到就 `UNKNOWN`），归因留给 EC-02。

**读数的定义先写死，再开跑**（`DEFINITION`，逐字进证据文件；EC-02 必须用同一份）：

- `reached_report`：终态 `SUCCEEDED` **且** run 级产物 `<run_id>:research_report.md` 可读非空；
- `reached_phase` / `failed_phase` / `death_mode`：见 `goal117_baseline_support.phase_verdict`；
- `arrival_rate`：`sum(reached_report) / 15`，分母**固定 15**，永不调整。

**隔离形态**：每次 run 一个**独立子进程**（SDK 工具注册表是进程全局的；一次 run 的残留不能
污染下一次），每次一个**全新 SQLite 库**（`data/goal117-baseline/run-<index>.db` ⇒ 事后可按
run 自己的库复核 `budget_usage_entries`）。逐次落盘：中断后重跑同一命令即续跑。

**为什么子进程还要墙钟上限**：静默停滞（`phase.started` 之后既无任务也无失败事件）是真实
形态。超时记为一次读数（`failure_category=UNKNOWN` + 取证文本），**不**记成模型超时。

跑它（凭据只由操作者注入；本文件不读值、不回显、不落盘）：

    set -a; . ./.env; set +a
    RESEARCHOS_AGENT_RUNTIME=openhands RESEARCHOS_LIVE_E2E=1 \\
      uv run --frozen --no-sync python -B tools/goal117_completion_baseline.py --all
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
# 直接以脚本运行 ⇒ `sys.path[0]` 是 `tools/`；产品包在仓根下，必须显式补上。
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_support() -> Any:
    """按**路径**加载同目录的支持件。

    `tools/` **不是包**（没有 `__init__.py`）⇒ 静态 `import tools.x` 会让 mypy 报
    「Source file found twice」（承 `MEM-20261001-181`：按路径加载，且必须**先写
    `sys.modules`** 再 `exec_module`）。
    """
    import importlib.util

    path = Path(__file__).resolve().parent / "goal117_baseline_support.py"
    spec = importlib.util.spec_from_file_location("goal117_baseline_support", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules["goal117_baseline_support"] = module
    spec.loader.exec_module(module)
    return module


SUPPORT = _load_support()

EVIDENCE_DIR = ROOT / ".cursor/plans/goals/evidence"
#: 两轮读数**必须**分开落盘：EC-01 的基线是修复前的读数，EC-02 的重跑是修复后的读数。
#: 覆盖前者会让「基线 → 修复 → 重跑」这条因果链失去一端（判据也就无从对拍）。
TAGS: tuple[str, ...] = ("baseline", "rerun", "rerun2", "audit")


def evidence_path(tag: str) -> Path:
    if tag not in TAGS:
        raise ValueError(f"unknown tag {tag!r} (expected one of {TAGS})")
    return EVIDENCE_DIR / f"GOAL-20261125-117-completion-{tag}.json"


def per_run_dir(tag: str) -> Path:
    if tag not in TAGS:
        raise ValueError(f"unknown tag {tag!r} (expected one of {TAGS})")
    return ROOT / f"data/goal117-{tag}"


PROTOCOL = "direction_to_manuscript_v1.yaml"
PROTOCOL_ID = "direction_to_manuscript_v1_0_0"
PROJECT = "example-project"

#: **预先声明**的 3 个方向（写入证据文件的 `directions`；EC-01/EC-02 逐字复用）。
#: 三个不同学科，难度相当：都不依赖外部数据下载（沙盒 `network none`），都能用白名单
#: 脚本做一次最小实验。
DIRECTIONS: tuple[dict[str, str], ...] = (
    {
        "id": "D1",
        "field": "computer-science",
        "text": "retrieval augmentation for scientific hypothesis generation",
    },
    {
        "id": "D2",
        "field": "materials-science",
        "text": "uncertainty calibration of machine-learned interatomic potentials",
    },
    {
        "id": "D3",
        "field": "bioinformatics",
        "text": "batch effects in single-cell transcriptomics normalization",
    },
)

#: 每个方向的重复次数（EC-01 固定为 5 ⇒ 分母 15）。
REPETITIONS = 5

DEFINITION: dict[str, str] = {
    "reached_report": (
        "terminal state is SUCCEEDED AND the run-level artifact '<run_id>:research_report.md' "
        "is readable with a non-empty body"
    ),
    "reached_phase": ("the last phase in PHASES whose state is SUCCEEDED (empty string when none)"),
    "failed_phase": (
        "the first phase in PHASES whose state is FAILED or CANCELLED; when the terminal state "
        "is not SUCCEEDED and no phase reports failure, the phase right after reached_phase "
        "(recorded together with death_mode='no_failure_phase')"
    ),
    "failure_category": (
        "nearest domain FailureCategory inferred from the run's own failure events / state; "
        "UNKNOWN when nothing names a cause (never guessed into a category)"
    ),
    "arrival_rate": "sum(reached_report) / 15 — denominator fixed by the criterion, never adjusted",
}

#: 子进程默认墙钟上限（秒）。
DEFAULT_TIMEOUT_SECONDS = 2700


def declared_order() -> list[dict[str, Any]]:
    """预先声明的 15 次顺序：**轮转**（D1,D2,D3,…）——按重复轮次展开。

    为什么轮转而不是分块：分块会把「时间漂移」（上游负载、配额消耗）混进方向差异里；
    轮转让每个方向在每个时间片各出现一次。EC-02 必须用**同一顺序**重跑。
    """
    order: list[dict[str, Any]] = []
    for repetition in range(1, REPETITIONS + 1):
        for direction in DIRECTIONS:
            order.append({
                "index": len(order) + 1,
                "direction_id": direction["id"],
                "repetition": repetition,
            })
    return order


def _digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def model_tier() -> dict[str, Any]:
    """模型档的可读声明（端点 + 零价模型闭集）。**不**包含任何凭据。"""
    config = ROOT / "examples/config/llm_endpoints.yaml"
    tier: dict[str, Any] = {
        "endpoint_id": "main",
        "endpoint_config": str(config.relative_to(ROOT)),
        "allow_models": [],
        "note": "same tier for all 15 runs; per-run manifest digest is recorded separately",
    }
    try:
        import yaml

        payload = yaml.safe_load(config.read_text("utf-8")) or {}
        main = (payload.get("llm_endpoints") or {}).get("main") or {}
        tier["base_url_host"] = urlsplit(str(main.get("base_url") or "")).netloc
        tier["allow_models"] = list((main.get("discovery") or {}).get("allow_models") or [])
        tier["endpoint_config_digest"] = _digest(config)
    except Exception:  # noqa: BLE001 - 声明面不得因解析失败掩盖 run
        tier["parse_error"] = traceback.format_exc(limit=1)
    return tier


# --------------------------------------------------------------------------------------
# 子进程：一次 run
# --------------------------------------------------------------------------------------


def run_single(index: int, tag: str) -> int:
    """子进程入口：跑一次 run，把逐字读数写到 `data/goal117-baseline/run-<index>.json`。"""
    from adapters.contracts.models_loaders import load_llm_endpoints
    from adapters.relay.credential_resolver import EnvCredentialResolver
    from packages.application.model_relay.live_run_gate import (
        evaluate_live_run_gate,
        skip_record_for_gate,
    )
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from tests.e2e.live_switch_support import live_e2e_switch_enabled

    run_dir = per_run_dir(tag)
    run_dir.mkdir(parents=True, exist_ok=True)
    target = run_dir / f"run-{index:02d}.json"
    slot = next(item for item in declared_order() if item["index"] == index)
    direction = next(item for item in DIRECTIONS if item["id"] == slot["direction_id"])
    gate = evaluate_live_run_gate(
        credentials=EnvCredentialResolver(),
        endpoint=load_llm_endpoints("examples/config/llm_endpoints.yaml")["main"],
        agent_runtime=os.environ.get("RESEARCHOS_AGENT_RUNTIME", ""),
        live_agent_runtime=OPENHANDS_RUNTIME,
        live_switch=live_e2e_switch_enabled(),
    )
    if not gate.open:
        blocked = {"index": index, "gate": skip_record_for_gate(f"goal117-baseline-{index}", gate)}
        target.write_text(json.dumps(blocked, ensure_ascii=False, indent=2) + "\n", "utf-8")
        return 3
    reading = execute_run(index, slot, direction, tag)
    target.write_text(
        json.dumps(reading, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return 0


def execute_run(
    index: int, slot: dict[str, Any], direction: dict[str, str], tag: str
) -> dict[str, Any]:
    """起一次 run 并取读数；任何异常都**变成读数的一部分**（不吞、不重试）。"""
    from fastapi.testclient import TestClient

    from services.api.app import create_app
    from tests.e2e.manuscript_chain_live_support import unique

    db_path = per_run_dir(tag) / f"run-{index:02d}.db"
    reading: dict[str, Any] = {
        "index": index,
        "direction_id": direction["id"],
        "direction": direction["text"],
        "field": direction["field"],
        "repetition": slot["repetition"],
        "protocol_id": PROTOCOL_ID,
        "db_path": str(db_path.relative_to(ROOT)),
        "started_at": SUPPORT.now_iso(),
        "state": None,
        "reached_report": False,
        "reached_phase": "",
        "failed_phase": None,
        "death_mode": None,
        "failure_category": None,
        "category_evidence": [],
        "error": None,
    }
    started = time.monotonic()
    deps = None
    try:
        deps = SUPPORT.assemble_product(db_path)
        SUPPORT.register_credential(deps)
        deps.preflight_override = SUPPORT.preflight_override(deps, PROJECT)
        with TestClient(create_app(deps)) as client:
            reading.update(_drive(client, index, direction, unique))
    except Exception:  # noqa: BLE001 - 一次 run 的崩溃就是一次读数
        reading["error"] = traceback.format_exc(limit=6)
    finally:
        reading["duration_seconds"] = round(time.monotonic() - started, 3)
        reading["finished_at"] = SUPPORT.now_iso()
        if deps is not None:
            try:
                deps.close()
            except Exception:  # noqa: BLE001
                pass
    finished: dict[str, Any] = SUPPORT.finish(reading, db_path)
    return finished


def _drive(client: Any, index: int, direction: dict[str, str], unique: Any) -> dict[str, Any]:
    """声明方向 → 起 run → 取四个读面（返回值合并进读数）。"""
    declared = client.put(
        f"/projects/{PROJECT}/direction",
        json={"direction": direction["text"]},
        headers={"Idempotency-Key": f"goal117-baseline-dir-{index}-{unique()}"},
    )
    response = client.post(
        f"/projects/{PROJECT}/runs",
        json={"protocol_path": PROTOCOL},
        headers={"Idempotency-Key": f"goal117-baseline-run-{index}-{unique()}"},
    )
    payload = response.json() if response.status_code == 200 else {}
    run_id = str(payload.get("id") or "")
    collected: dict[str, Any] = {
        "direction_status": declared.status_code,
        "http_status": response.status_code,
        "http_body": response.text[:800],
        "run_id": run_id,
        "state": payload.get("state"),
    }
    if run_id:
        SUPPORT.collect_readings(client, run_id, collected)
        collected["run_id"] = run_id
    return collected


# --------------------------------------------------------------------------------------
# 父进程：批次 + 证据文件
# --------------------------------------------------------------------------------------


def collect_runs(tag: str) -> dict[int, dict[str, Any]]:
    runs: dict[int, dict[str, Any]] = {}
    for path in sorted(per_run_dir(tag).glob("run-*.json")):
        try:
            payload = json.loads(path.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        index = payload.get("index")
        if isinstance(index, int) and not payload.get("gate"):
            runs[index] = payload
    return runs


def write_evidence(runs: dict[int, dict[str, Any]], tag: str) -> dict[str, Any]:
    ordered = [runs[index] for index in sorted(runs)]
    denominator = REPETITIONS * len(DIRECTIONS)
    arrived = sum(1 for row in ordered if row.get("reached_report"))
    document: dict[str, Any] = {
        "schema": "goal117-completion-baseline-v1",
        "goal": "GOAL-20261125-117",
        "criterion": {"baseline": "EC-01", "rerun": "EC-02", "rerun2": "EC-02", "audit": "EC-03"}[
            tag
        ],
        "tag": tag,
        "protocol": PROTOCOL,
        "protocol_id": PROTOCOL_ID,
        "protocol_digest": _digest(ROOT / "examples/protocols" / PROTOCOL),
        "model_tier": model_tier(),
        "directions": [dict(item) for item in DIRECTIONS],
        "repetitions_per_direction": REPETITIONS,
        "declared_order": declared_order(),
        "definition": DEFINITION,
        "runs": ordered,
        "numerator": arrived,
        "denominator": denominator,
        "arrival_rate": round(arrived / denominator, 6),
        "arrival_rate_formula": "sum(reached_report) / 15",
        "updated_at": SUPPORT.now_iso(),
    }
    target = evidence_path(tag)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(document, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return document


def run_batch(missing: list[int], timeout_seconds: int, tag: str) -> None:
    for index in missing:
        command = [sys.executable, "-B", str(Path(__file__)), "--single", str(index), "--tag", tag]
        started = time.monotonic()
        code: Any
        try:
            code = subprocess.run(
                command, cwd=str(ROOT), timeout=timeout_seconds, check=False
            ).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
            print(f"[{index}] wall-clock timeout after {timeout_seconds}s", flush=True)
        print(
            f"[{index}] child exit={code} elapsed={round(time.monotonic() - started, 1)}s",
            flush=True,
        )
        document = write_evidence(collect_runs(tag), tag)
        print(
            f"[{index}] arrival_rate={document['arrival_rate']} "
            f"({document['numerator']}/{document['denominator']})",
            flush=True,
        )


def reclassify(tag: str) -> None:
    """从**已存读数**重算 `failure_category`（只改派生，不补跑任何 run）。

    run 次数与分子分母不受影响：这里读的是各自已落盘的 `failure_events`。
    """
    for path in sorted(per_run_dir(tag).glob("run-*.json")):
        payload = json.loads(path.read_text("utf-8"))
        if payload.get("gate") or payload.get("reached_report"):
            continue
        events = list(payload.get("failure_events") or [])
        events += list(payload.get("budget_unavailable_reasons") or [])
        if payload.get("error"):
            events.append(str(payload["error"]).strip().splitlines()[-1])
        category, hits = SUPPORT.classify(events, payload.get("state"))
        payload["failure_category"], payload["category_evidence"] = category, hits
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
            newline="\n",
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GOAL-117 EC-01 completion baseline")
    parser.add_argument("--single", type=int, default=None, help="子进程模式：只跑第 N 次")
    parser.add_argument("--all", action="store_true", help="跑完所有缺的 index")
    parser.add_argument("--limit", type=int, default=None, help="本次最多跑几次")
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--reclassify", action="store_true", help="只按已存事件重算分类")
    parser.add_argument("--tag", choices=TAGS, default="baseline", help="两轮读数分开落盘")
    args = parser.parse_args(argv)

    if args.single is not None:
        return run_single(args.single, args.tag)
    if args.reclassify:
        reclassify(args.tag)
        write_evidence(collect_runs(args.tag), args.tag)
        return 0

    have = collect_runs(args.tag)
    missing = [slot["index"] for slot in declared_order() if slot["index"] not in have]
    if args.limit is not None:
        missing = missing[: args.limit]
    print(f"declared=15 present={len(have)} missing={missing}", flush=True)
    run_batch(missing, args.timeout_seconds, args.tag)
    document = write_evidence(collect_runs(args.tag), args.tag)
    print(
        json.dumps(
            {
                "runs": len(document["runs"]),
                "arrival_rate": document["arrival_rate"],
                "numerator": document["numerator"],
                "denominator": document["denominator"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0 if len(document["runs"]) == 15 else 1


__all__ = [
    "DEFINITION",
    "DIRECTIONS",
    "REPETITIONS",
    "declared_order",
    "main",
    "model_tier",
    "write_evidence",
]

if __name__ == "__main__":
    raise SystemExit(main())
