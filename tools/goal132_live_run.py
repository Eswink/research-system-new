#!/usr/bin/env python3
"""GOAL-20261222-132 EC-07：**旗舰链单次真实 live run** 与证据归档。

产品组合根 `assemble()`（不补缝；只做凭据注入与 `preflight_override` 运维上下文）；
`RESEARCHOS_RETMAX=20`；真实中转站 + OpenHands runtime；全新 SQLite 库；协议
`direction_to_manuscript_v1.yaml`；方向取命令行/默认。读数先落盘（失败路径也写），
归档到 `--out-dir`：

- `readings.json`：run_id / 终态 / 相状态 / 失败事件 / 引用读数（正文引用集合、
  References 编号集合、References 条数、uncited reading 行）/ 手稿与报告 digest；
- `manuscript.md` / `research_report.md`：从读面取回的字节（若产出）。

凭据只从环境读（`LLM_MAIN_KEY`），不打印、不落盘、不写入任何归档。门不开（缺 runtime /
live 开关 / 凭据）⇒ 写出带 `gate` 的 readings.json 并以退出码 3 结束，不伪造读数。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT), str(Path(__file__).resolve().parent)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

os.environ.setdefault("RESEARCHOS_RETMAX", "20")

PROJECT = "example-project"
PROTOCOL = "direction_to_manuscript_v1.yaml"
PROTOCOL_ID = "direction_to_manuscript_v1_0_0"
DEFAULT_DIRECTION = "retrieval augmentation for scientific hypothesis generation"
READINGS_NAME = "readings.json"
MANUSCRIPT_NAME = "manuscript.md"
REPORT_NAME = "research_report.md"
PHASES = (
    "question",
    "retrieval",
    "novelty",
    "plan",
    "experiment",
    "review",
    "manuscript",
    "editorial",
    "revision",
    "submission",
    "report",
    "audit",
)
_CITATION = re.compile(r"\[(\d+)\]")
_REFERENCES = re.compile(r"^(\d+)\. ", re.MULTILINE)
_UNCITED = re.compile(r"Uncited retrieved records \(reading, not a judgement\)\*\*: ([^\n]+)")


def _rel(path: Path) -> str:
    """仓内相对路径（失败回落到原串）。"""
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path)


def _allow_local() -> bool:
    raw = os.environ.get("RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS", "")
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _gate_open() -> tuple[bool, str]:
    """live 门（与既有 live 判据同一谓词；缺一 ⇒ 不开）。"""
    from adapters.contracts.models_loaders import load_llm_endpoints
    from adapters.relay.credential_resolver import EnvCredentialResolver
    from packages.application.model_relay.live_run_gate import evaluate_live_run_gate
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from tests.e2e.live_switch_support import live_e2e_switch_enabled

    endpoints = load_llm_endpoints("examples/config/llm_endpoints.yaml")
    gate = evaluate_live_run_gate(
        credentials=EnvCredentialResolver(),
        endpoint=endpoints["main"],
        agent_runtime=os.environ.get("RESEARCHOS_AGENT_RUNTIME", ""),
        live_agent_runtime=OPENHANDS_RUNTIME,
        live_switch=live_e2e_switch_enabled(),
    )
    if not getattr(gate, "open", False):
        from packages.application.model_relay.live_run_gate import skip_record_for_gate

        return False, str(skip_record_for_gate("goal132-live-run", gate))
    return True, "open"


def _assemble(db_path: Path) -> Any:
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings
    from tests.e2e.manuscript_chain_live_support import preflight_override, register_credential

    deps = assemble(
        ApiSettings(
            db_path=str(db_path),
            agent_runtime=OPENHANDS_RUNTIME,
            allow_localhost_endpoints=_allow_local(),
            workspace_allow_host_shell=True,
            experiment_design_source="plan",
            workflow_lease_ttl_seconds=3600,
        )
    )
    register_credential(deps)
    deps.preflight_override = preflight_override(deps)
    return deps


def _artifact_ids(client: Any, run_id: str) -> list[str]:
    payload = client.get(f"/runs/{run_id}/artifacts").json()
    rows = payload.get("items") if isinstance(payload, dict) else payload
    return [str(row.get("id")) for row in rows or [] if isinstance(row, dict)]


def _content_of(client: Any, ids: list[str], name: str) -> str | None:
    for artifact_id in ids:
        if not artifact_id.endswith(f":{name}"):
            continue
        response = client.get(f"/artifacts/{artifact_id}/content")
        if response.status_code == 200:
            return str(response.content.decode("utf-8", errors="replace"))
    return None


def _failure_events(client: Any, run_id: str) -> list[str]:
    try:
        rows = client.get(f"/runs/{run_id}/events").json()
    except Exception:  # noqa: BLE001 - 取证失败不得掩盖读数
        return []
    items = rows.get("items") if isinstance(rows, dict) else rows
    out: list[str] = []
    for row in items or []:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("event_type") or row.get("type") or "")
        if not kind.endswith(("failed", "rejected", "cancelled")):
            continue
        payload = row.get("payload") or {}
        message = payload.get("message") if isinstance(payload, dict) else payload
        out.append(f"{kind}: {message}")
    return out[-12:]


def _citation_reading(manuscript: str | None) -> dict[str, Any]:
    """手稿 → 引用读数（body 引用集合 / References 编号 / uncited reading）。"""
    if not manuscript:
        return {"manuscript_present": False}
    body = manuscript.split("## References", 1)[0]
    body_marks = sorted({int(mark) for mark in _CITATION.findall(body)})
    references_part = (
        manuscript.split("## References", 1)[1] if "## References" in manuscript else ""
    )
    ref_numbers = [int(number) for number in _REFERENCES.findall(references_part)]
    uncited = _UNCITED.search(manuscript)
    return {
        "manuscript_present": True,
        "body_marks": body_marks,
        "reference_numbers": ref_numbers,
        "reference_count": len(ref_numbers),
        "uncited_reading_line": uncited.group(1).strip() if uncited else None,
    }


def _collect(client: Any, run_id: str, direction: str, out_dir: Path) -> dict[str, Any]:
    ids = _artifact_ids(client, run_id)
    run = client.get(f"/runs/{run_id}").json()
    phases = run.get("phases") or []
    manuscript = _content_of(client, ids, MANUSCRIPT_NAME)
    report = _content_of(client, ids, REPORT_NAME)
    for name, text in ((MANUSCRIPT_NAME, manuscript), (REPORT_NAME, report)):
        if text is not None:
            (out_dir / name).write_bytes(text.encode("utf-8"))
    reading = {
        "direction": direction,
        "protocol": PROTOCOL,
        "protocol_id": PROTOCOL_ID,
        "retmax": os.environ.get("RESEARCHOS_RETMAX", ""),
        "run_id": run_id,
        "state": run.get("state"),
        "phase_states": {str(item.get("phase_id")): str(item.get("state")) for item in phases},
        "iterations": {str(item.get("phase_id")): item.get("iterations") for item in phases},
        "failure_events": _failure_events(client, run_id),
        "artifact_count": len(ids),
        "manuscript_sha256": None,
        "report_sha256": None,
        "citation_reading": _citation_reading(manuscript),
    }
    if manuscript is not None:
        import hashlib

        reading["manuscript_sha256"] = hashlib.sha256(manuscript.encode()).hexdigest()
    if report is not None:
        import hashlib

        reading["report_sha256"] = hashlib.sha256(report.encode()).hexdigest()
    reading["reached_report"] = bool(report)
    return reading


def _write(out_dir: Path, reading: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / READINGS_NAME).write_text(
        json.dumps(reading, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _drive(deps: Any, direction: str, out_dir: Path, timeout_seconds: int) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from services.api.app import create_app
    from tests.e2e.manuscript_chain_live_support import unique

    reading: dict[str, Any] = {
        "goal": "GOAL-20261222-132",
        "criterion": "EC-07",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "gate": "open",
    }
    started = time.monotonic()
    with TestClient(create_app(deps)) as client:
        declared = client.put(
            f"/projects/{PROJECT}/direction",
            json={"direction": direction},
            headers={"Idempotency-Key": f"goal132-dir-{unique()}"},
        )
        response = client.post(
            f"/projects/{PROJECT}/runs",
            json={"protocol_path": PROTOCOL},
            headers={"Idempotency-Key": f"goal132-run-{unique()}"},
        )
        payload = response.json() if response.status_code == 200 else {}
        run_id = str(payload.get("id") or "")
        reading.update({
            "direction_status": declared.status_code,
            "http_status": response.status_code,
            "http_body": response.text[:800],
            "run_id": run_id,
            "state": payload.get("state"),
        })
        if response.status_code == 200 and run_id:
            deadline = time.monotonic() + timeout_seconds
            state = payload.get("state")
            while state not in {"SUCCEEDED", "FAILED", "CANCELLED"} and time.monotonic() < deadline:
                time.sleep(2.0)
                try:
                    state = client.get(f"/runs/{run_id}").json().get("state")
                except Exception:  # noqa: BLE001
                    break
            reading.update(_collect(client, run_id, direction, out_dir))
    reading["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    reading["elapsed_seconds"] = round(time.monotonic() - started, 1)
    return reading


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GOAL-132 flagship live run")
    parser.add_argument(
        "--out-dir",
        default=".cursor/plans/goals/evidence/GOAL-20261222-132-live-run",
    )
    parser.add_argument("--direction", default=DEFAULT_DIRECTION)
    parser.add_argument("--timeout-seconds", type=int, default=3300)
    parser.add_argument("--db-path", default="")
    return parser.parse_args(argv)


def _db_path_for(raw: str) -> Path:
    if raw:
        db_path = Path(raw)
    else:
        db_path = ROOT / "data/goal132-live" / f"run-{int(time.time())}.db"
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def _run_once(args: argparse.Namespace, out_dir: Path) -> dict[str, Any]:
    db_path = _db_path_for(args.db_path)
    deps = None
    try:
        deps = _assemble(db_path)
        return _drive(deps, args.direction, out_dir, args.timeout_seconds)
    except Exception:  # noqa: BLE001 - 失败也如实落盘
        return {
            "goal": "GOAL-20261222-132",
            "criterion": "EC-07",
            "gate": "open",
            "error": traceback.format_exc(limit=8),
            "reached_report": False,
            "db_path": _rel(db_path),
        }
    finally:
        if deps is not None:
            try:
                deps.close()
            except Exception:  # noqa: BLE001
                pass


def _print_summary(reading: dict[str, Any]) -> None:
    print(
        json.dumps(
            {
                "run_id": reading.get("run_id"),
                "state": reading.get("state"),
                "reached_report": reading.get("reached_report"),
                "citation_reading": reading.get("citation_reading"),
                "failure_events": reading.get("failure_events"),
            },
            ensure_ascii=False,
        )
    )


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    opened, detail = _gate_open()
    if not opened:
        _write(
            out_dir,
            {
                "goal": "GOAL-20261222-132",
                "criterion": "EC-07",
                "gate": "closed",
                "gate_detail": detail,
                "reached_report": False,
            },
        )
        print(f"gate closed: {detail}")
        return 3
    reading = _run_once(args, out_dir)
    reading["db_path"] = reading.get("db_path") or _rel(_db_path_for(args.db_path))
    _write(out_dir, reading)
    _print_summary(reading)
    return 0 if reading.get("state") == "SUCCEEDED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
