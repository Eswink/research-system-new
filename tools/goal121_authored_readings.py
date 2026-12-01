"""GOAL-121 EC-03/EC-07 live 采集器：authored 实验的 k=15 读数（可断点续跑）。

一次 run = 全新 SQLite 库 + 真实 runtime + 真实 relay；`authored_experiment_v1` 让计划
撰写脚本、沙箱执行，失败时按 `experiment_failed` 回边到 plan 改一版（最多 2 次）。

**读数**（口径见 `goal121_readings_support.DEFINITION`）：两列（首跑成功 / 修复后成功）
+ 失败分类（只从事实推导）+ 代码 digest + 审计里的脚本前后读数 + tokens / 成本。

另跑**一次** `code_exec_probe_v1` 作为 EC-01 的读面取证（工具输出进列表、全文走 content）。

用法（凭据只由操作者注入）::

    set -a; . ./.env; set +a
    export RESEARCHOS_AUTHORED_SAFETY_PROFILE=authored-experiments-v1
    uv run --frozen --no-sync python -B tools/goal121_authored_readings.py \
        --out .cursor/plans/goals/evidence/GOAL-20261201-121-authored-k15.json --resume
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:  # 直接以脚本运行 ⇒ 同级 import 可用
    sys.path.insert(0, str(_TOOLS_DIR))

from goal120_live_config import load_rows  # noqa: E402
from goal120_run_support import _settle  # noqa: E402
from goal121_readings_support import (  # noqa: E402
    DECLARED_ORDER,
    DIRECTION_LOOKUP,
    PROBE_PROTOCOL,
    PROTOCOL,
    blank_row,
    document,
    dump,
    finalize_columns,
)

os.environ.setdefault("RESEARCHOS_RETMAX", "20")


def _new_deps(db_path: Path) -> Any:
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings
    from tests.e2e.manuscript_chain_live_support import preflight_override, register_credential

    deps = assemble(
        ApiSettings(
            db_path=str(db_path),
            agent_runtime=OPENHANDS_RUNTIME,
            allow_localhost_endpoints=False,
            workspace_allow_host_shell=True,
            experiment_design_source="plan",
            authored_safety_profile=os.environ.get("RESEARCHOS_AUTHORED_SAFETY_PROFILE"),
            workflow_lease_ttl_seconds=3600,
        )
    )
    register_credential(deps)
    deps.preflight_override = preflight_override(deps)
    return deps


def _create_run(client: Any, row: dict[str, Any], direction: dict[str, str]) -> None:
    from tests.e2e.manuscript_chain_live_support import unique

    declared = client.put(
        "/projects/example-project/direction",
        json={"direction": direction["text"]},
        headers={"Idempotency-Key": f"goal121-{row['index']}-direction-{unique()}"},
    )
    row["direction_status"] = declared.status_code
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": PROTOCOL, "accept_authored_experiments": True},
        headers={"Idempotency-Key": f"goal121-{row['index']}-run-{unique()}"},
    )
    row["create_status"] = response.status_code
    if response.status_code != 200:
        row["create_error"] = response.text[:2000]
        row["state"] = None
        return
    created = response.json()
    row["run_id"] = str(created.get("id") or "")
    row["state"] = created.get("state")


def _artifact_rows(client: Any, run_id: str) -> list[dict[str, Any]]:
    body = client.get(f"/runs/{run_id}/artifacts").json()
    return [item for item in body if isinstance(item, dict)] if isinstance(body, list) else []


def _content(client: Any, artifact_id: str) -> bytes | None:
    response = client.get(f"/artifacts/{artifact_id}/content")
    return response.content if response.status_code == 200 else None


def _audits(client: Any, ids: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    audits: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    for artifact_id in ids:
        if ":iteration_audit:" not in artifact_id or artifact_id.endswith(":before"):
            continue
        raw = _content(client, artifact_id)
        if raw is None:
            audits.append({"artifact_id": artifact_id, "error": "content unavailable"})
            continue
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        audits.append({
            "artifact_id": artifact_id,
            "trigger": payload.get("trigger"),
            "document": payload.get("document"),
            "verdict_text": str(payload.get("verdict_text") or "")[:600],
        })
        if isinstance(payload.get("script_change"), dict):
            changes.append({"artifact_id": artifact_id, **payload["script_change"]})
    return audits, changes


def _tool_outputs(client: Any, run_ids: list[str]) -> list[dict[str, Any]]:
    """**会话工具产物**的读面取证（EC-01）：列表给 id、content 给全文、digest 对得上。"""
    found: list[dict[str, Any]] = []
    for run_id in run_ids:
        rows = [
            row
            for row in _artifact_rows(client, run_id)
            if str(row.get("id", "")).startswith("tool-output:")
        ]
        for row in rows:
            artifact_id = str(row.get("id"))
            raw = _content(client, artifact_id)
            found.append({
                "run_id": run_id,
                "artifact_id": artifact_id,
                "listed": True,
                "list_keys": sorted(row),
                "content_status": 200 if raw is not None else None,
                "content_bytes": None if raw is None else len(raw),
                "digest_matches": raw is not None
                and "sha256:" + hashlib.sha256(raw).hexdigest() == str(row.get("digest")),
                "list_carries_content": "content" in row,
            })
    return found


def _experiment_rows(deps: Any, run_id: str) -> list[dict[str, Any]]:
    """本 run 的实验行：从**实验日志制品的来源**反查实验 id（无投影依赖）。

    为什么不用任务投影：`experiment` 相是 `deterministic` 相，**不进任务投影**
    （实测：`/runs/{id}/tasks` 只有 `plan` 的任务）。为什么不用读面
    `/runs/{id}/experiments`：它按**证据**聚合，失败尝试没有准入 ⇒ 读面为空。
    实验日志（`{实验 id}:stdout.log`）在**每次**执行后都落盘且带 `run:<id>` 来源
    （EC-05）⇒ 这是「本 run 真的跑过哪些实验」的 canonical 事实。
    """
    artifacts = getattr(deps, "artifacts", None)
    experiment_ids: set[str] = set()
    for meta in artifacts.list_refs() if artifacts is not None else []:
        if f"run:{run_id}" not in set(meta.source_refs):
            continue
        if not str(meta.id).endswith((":stdout.log", ":stderr.log")):
            continue
        experiment_ids.add(str(meta.id).split(":", 1)[0])
    rows: list[dict[str, Any]] = []
    for experiment_id in sorted(experiment_ids):
        try:
            stored = deps.experiment_store.get_run(experiment_id)
        except Exception:  # noqa: BLE001 - 有日志但行不在（存储被清）⇒ 记「无行」事实
            rows.append({"experiment_run_id": experiment_id, "state": None, "failure_reason": None})
            continue
        spec = getattr(stored, "spec", None)
        result = getattr(stored, "result", None)
        rows.append({
            "experiment_run_id": experiment_id,
            "state": str(stored.state),
            "failure_reason": getattr(result, "failure_reason", None),
            "code_digest": (
                None if spec is None or spec.code_digest is None else str(spec.code_digest)
            ),
        })
    return rows


def _usage_and_cost(client: Any, run_id: str) -> tuple[int | None, dict[str, Any] | None]:
    usage = client.get(f"/runs/{run_id}/usage")
    tokens: int | None = None
    if usage.status_code == 200:
        entries = usage.json().get("entries") or []
        values = [
            int(item.get("quantity") or 0)
            for item in entries
            if item.get("resource_type") == "MODEL_TOKENS"
        ]
        tokens = sum(values) if values else None
    cost = client.get(f"/runs/{run_id}/cost")
    body = cost.json() if cost.status_code == 200 else None
    if body is None:
        return tokens, None
    total = body.get("total") or {}
    return tokens, {
        "pricing_version": body.get("pricing_version"),
        "pricing_digest": body.get("pricing_digest"),
        "total": {
            "status": total.get("status"),
            "minor_units": total.get("minor_units"),
            "currency": total.get("currency"),
        },
    }


def _observations(client: Any, deps: Any, row: dict[str, Any]) -> None:
    from tests.e2e.manuscript_chain_live_support import failure_events

    run_id = row["run_id"]
    state, resumes = _settle(client, run_id, row["state"])
    row["state"], row["resumes"] = state, resumes
    detail = client.get(f"/runs/{run_id}").json()
    phases = detail.get("phases") or []
    row["phase_states"] = {str(p.get("phase_id")): str(p.get("state")) for p in phases}
    row["iterations"] = {str(p.get("phase_id")): p.get("iterations") for p in phases}
    row["loop_budget"] = detail.get("loop_budget")
    row["experiment_rows"] = _experiment_rows(deps, run_id)
    row["code_digests"] = [
        item["code_digest"] for item in row["experiment_rows"] if item.get("code_digest")
    ]
    ids = [str(item.get("id")) for item in _artifact_rows(client, run_id)]
    row["iteration_audits"], row["script_changes"] = _audits(client, ids)
    row["tool_outputs"] = _tool_outputs(client, [run_id])
    row["failure_messages"] = failure_events(client, run_id)
    row["tokens"], row["cost"] = _usage_and_cost(client, run_id)


def one_authored_run(
    index: int,
    direction_id: int,
    repetition: int,
    db_root: Path,
    *,
    direction: dict[str, str] | None = None,
) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from services.api.app import create_app

    chosen = direction or DIRECTION_LOOKUP[direction_id]
    db_root.mkdir(parents=True, exist_ok=True)
    row = blank_row(index, chosen, repetition, db_root)
    started = time.monotonic()
    deps = _new_deps(Path(row["db_path"]))
    try:
        with TestClient(create_app(deps)) as client:
            _create_run(client, row, chosen)
            if row["run_id"]:
                _observations(client, deps, row)
    except BaseException as error:  # noqa: BLE001 - live 异常是要落的读数
        row["error"] = f"{type(error).__name__}: {error}"
    finally:
        row["elapsed_seconds"] = round(time.monotonic() - started, 1)
        deps.close()
    finalize_columns(row)
    return row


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
    attempts: list[dict[str, Any]] = []
    for offset, direction in enumerate(REPAIR_DIRECTIONS):
        row = one_authored_run(100 + offset, 0, 1, db_root, direction=direction)
        summary = _repair_summary(row, direction)
        attempts.append(summary)
        if int(row.get("experiment_iterations") or 0) >= 2 and row.get("state") == "SUCCEEDED":
            return {"triggered": summary, "attempts": attempts}
    return {"triggered": None, "attempts": attempts}


def probe_run(db_root: Path, index: int = 0) -> dict[str, Any]:
    """一次 `code_exec_probe_v1` run：EC-01 的读面取证（工具输出可列、全文可下载）。"""
    from fastapi.testclient import TestClient

    from services.api.app import create_app
    from tests.e2e.manuscript_chain_live_support import unique

    db_root.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"protocol": PROBE_PROTOCOL, "run_id": "", "state": None}
    deps = _new_deps(db_root / "probe.db")
    try:
        with TestClient(create_app(deps)) as client:
            response = client.post(
                "/projects/example-project/runs",
                json={"protocol_path": PROBE_PROTOCOL},
                headers={"Idempotency-Key": f"goal121-probe-{unique()}"},
            )
            report["create_status"] = response.status_code
            if response.status_code != 200:
                report["create_error"] = response.text[:2000]
                return report
            created = response.json()
            report["run_id"] = str(created.get("id") or "")
            state, resumes = _settle(client, report["run_id"], str(created.get("state")))
            report["state"], report["resumes"] = state, resumes
            report["tool_outputs"] = _tool_outputs(client, [report["run_id"]])
    finally:
        deps.close()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GOAL-121 authored k=15 readings (resumable)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="skip completed rows and continue")
    parser.add_argument("--skip-probe", action="store_true", help="do not run the EC-01 probe")
    parser.add_argument("--repair-probe", action="store_true", help="run the EC-04 repair loop")
    args = parser.parse_args(argv)
    db_root = Path("data/goal121-live")
    previous = _previous(args.out, args.resume)
    existing = load_rows(args.out) if args.resume else {}
    runs: list[dict[str, Any]] = []
    completed = 0
    for index, (direction_id, repetition) in enumerate(DECLARED_ORDER, start=1):
        row = existing.get(index)
        if row_is_done(row):
            runs.append(row)  # type: ignore[arg-type]
            completed += 1
            continue
        row = one_authored_run(index, direction_id, repetition, db_root)
        runs.append(row)
        dump(
            args.out,
            document(
                runs,
                list(previous.get("probes") or []),
                repair_probe=previous.get("repair_probe"),
                resumed_from=completed,
            ),
        )
        print(json.dumps(_summary(row), ensure_ascii=False), flush=True)
    probes = list(previous.get("probes") or [])
    if not args.skip_probe:
        probes = [probe_run(db_root)]
    repair = previous.get("repair_probe")
    if args.repair_probe:
        repair = repair_probe(db_root)
    payload = document(runs, probes, repair_probe=repair, resumed_from=completed)
    dump(args.out, payload)
    print(json.dumps({"columns": payload["columns"]}, ensure_ascii=False), flush=True)
    return 0


#: 一次 run 的终态闭集（PAUSED = 用尽恢复后的停车态，也算**已有读数**）。
TERMINAL_STATES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "PAUSED"})


def row_is_done(row: dict[str, Any] | None) -> bool:
    """这一行是否**已经有读数**（`--resume` 只跳过这种）。

    被拒（`create_status` 非 200）**也是一次读数**：重跑它等于重摇一次骰子，而 k=15
    的分母固定 ⇒ 「失败的行下次再试」会静默改写成功率。GOAL-120 的
    `is_completed` 只认「终态 + run id」，被拒行因此在 resume 时会被重跑 —— 本采集器
    不沿用那条口径（GOAL-121 实测：一行 422 被 resume 重跑后变成了成功）。
    """
    if not row:
        return False
    if row.get("create_status") not in (None, 200):
        return True
    return bool(row.get("run_id")) and str(row.get("state")) in TERMINAL_STATES


def _previous(path: Path, resume: bool) -> dict[str, Any]:
    if not resume or not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": row.get("index"),
        "state": row.get("state"),
        "first_shot_success": row.get("first_shot_success"),
        "after_repair_success": row.get("after_repair_success"),
        "experiment_iterations": row.get("experiment_iterations"),
        "failure_class": row.get("failure_class"),
        "audits": len(row.get("iteration_audits") or []),
        "elapsed_seconds": row.get("elapsed_seconds"),
    }


if __name__ == "__main__":
    raise SystemExit(main())
