"""GOAL-120 采集器的**单次运行面**（EC-04/05/07 的 live 取证实现）。

一次 run = 全新 SQLite 库 + 真实 runtime + 真实 relay；这里只做「驱动 → 等终态 →
读取数」，**不做判词**（判词是 `DEFINITION` 与证据表的职责）。
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:  # 直接以脚本运行 ⇒ 同级 import 可用
    sys.path.insert(0, str(_TOOLS_DIR))

from goal120_live_config import (  # noqa: E402
    DIRECTION_LOOKUP,
    PHASES,
    PROJECT,
    PROTOCOL_ID,
    VALIDATION_SIGNATURES,
    _arm_text,
)


def _wait_seconds(next_retry_at: Any) -> float:
    """重排到期前等多久（无到期时刻 ⇒ 45s；夹在 5..180s）。"""
    if not next_retry_at:
        return 45.0
    from datetime import datetime, timezone

    try:
        target = datetime.fromisoformat(str(next_retry_at).replace("Z", "+00:00"))
    except ValueError:
        return 45.0
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    delta = (target - datetime.now(timezone.utc)).total_seconds() + 5.0
    return max(5.0, min(180.0, delta))


def _settle(client: Any, run_id: str, state: Any, max_resumes: int = 20) -> tuple[Any, list[Any]]:
    """PAUSED（重排未到期）⇒ 等到达后再 resume；直到终态或用尽恢复次数。"""
    resumes: list[Any] = []
    while state == "PAUSED" and len(resumes) < max_resumes:
        detail = client.get(f"/runs/{run_id}").json()
        retry = (detail.get("dispatch") or {}).get("retry") or {}
        time.sleep(_wait_seconds(retry.get("next_retry_at")))
        response = client.post(
            f"/runs/{run_id}/resume",
            headers={"Idempotency-Key": f"goal120-resume-{uuid.uuid4().hex[:12]}"},
        )
        resumes.append({"status": response.status_code, "body": response.text[:400]})
        state = client.get(f"/runs/{run_id}").json().get("state")
    return state, resumes


def _categories() -> tuple[str, ...]:
    from packages.domain.enums import FailureCategory

    return tuple(item.value for item in FailureCategory)


def _category(events: list[str]) -> tuple[str, list[str]]:
    for signature in VALIDATION_SIGNATURES:
        hits = [event for event in events if signature in event]
        if hits:
            return "VALIDATION_FAILURE", hits[:3]
    for value in _categories():
        hits = [event for event in events if value in event]
        if hits:
            return value, hits[:3]
    return "UNKNOWN", []


def _audit_of(client: Any, artifact_id: str) -> dict[str, Any]:
    response = client.get(f"/artifacts/{artifact_id}/content")
    if response.status_code != 200:
        return {"artifact_id": artifact_id, "error": f"http {response.status_code}"}
    try:
        payload = json.loads(response.content.decode("utf-8", errors="replace"))
    except ValueError:
        return {"artifact_id": artifact_id, "error": "not-json"}
    return {
        "artifact_id": artifact_id,
        "verdict_id": payload.get("verdict_id"),
        "document": payload.get("document"),
        "trigger": payload.get("trigger"),
    }


def _observations(client: Any, row: dict[str, Any], run_id: str, store: Any) -> None:
    """run 的读数（终态、产物、审计、失败）：每次一个全新库 ⇒ 事后可按库复核。"""
    from tests.e2e.manuscript_chain_live_support import (
        artifact_ids,
        content_of,
        failure_events,
    )

    state, resumes = _settle(client, run_id, row["state"])
    row["state"], row["resumes"] = state, resumes
    ids = artifact_ids(client, run_id)
    report = content_of(client, ids, "research_report.md")
    row["report_length"] = 0 if report is None else len(report)
    row["reached_report"] = state == "SUCCEEDED" and bool(report)
    detail = client.get(f"/runs/{run_id}").json()
    phases = detail.get("phases") or []
    states = {str(item.get("phase_id")): str(item.get("state")) for item in phases}
    row["phase_states"] = states
    row["iterations"] = {str(item.get("phase_id")): item.get("iterations") for item in phases}
    row["loop_budget"] = detail.get("loop_budget")
    audits = [
        _audit_of(client, artifact_id)
        for artifact_id in ids
        if ":iteration_audit:" in artifact_id and not artifact_id.endswith(":before")
    ]
    row["iteration_audits"] = audits
    row["iteration_audit_ids"] = [item["artifact_id"] for item in audits]
    row["dangling_verdict_ids"] = [
        item["verdict_id"]
        for item in audits
        if item.get("verdict_id") and store.meta(str(item["verdict_id"])) is None
    ]
    events = failure_events(client, run_id)
    row["failure_events"] = events
    succeeded = [phase for phase in PHASES if states.get(phase) == "SUCCEEDED"]
    row["reached_phase"] = succeeded[-1] if succeeded else ""
    failed = [phase for phase in PHASES if states.get(phase) in {"FAILED", "CANCELLED"}]
    if failed:
        row["failed_phase"] = failed[0]
    elif state != "SUCCEEDED":
        row["death_mode"] = "no_failure_phase"
        position = PHASES.index(row["reached_phase"]) if row["reached_phase"] else -1
        row["failed_phase"] = PHASES[position + 1] if position + 1 < len(PHASES) else ""
    category, evidence = _category(events)
    row["failure_category"] = category if state != "SUCCEEDED" else None
    row["category_evidence"] = evidence


def _drive(client: Any, row: dict[str, Any], direction: dict[str, str], iterations: int) -> None:
    from tests.e2e.manuscript_chain_live_support import unique

    declared = client.put(
        f"/projects/{PROJECT}/direction",
        json={"direction": direction["text"]},
        headers={"Idempotency-Key": f"goal120-{row['index']}-direction-{unique()}"},
    )
    row["direction_status"] = declared.status_code
    draft = client.post(
        f"/projects/{PROJECT}/protocol-drafts",
        json={"name": f"goal120-live-iter{iterations}", "yaml_text": _arm_text(iterations)},
        headers={"Idempotency-Key": f"goal120-{row['index']}-draft-{unique()}"},
    )
    row["draft_status"] = draft.status_code
    body = draft.json() if draft.status_code == 201 else {}
    response = client.post(
        f"/projects/{PROJECT}/runs",
        json={"draft_id": body.get("draft_id"), "draft_revision": body.get("revision")},
        headers={"Idempotency-Key": f"goal120-{row['index']}-run-{unique()}"},
    )
    row["http_status"] = response.status_code
    created = response.json() if response.status_code == 200 else {}
    if response.status_code != 200:
        # GOAL-119 W-18：422 的原因不可读 ⇒ 这里落**响应体**（截断 2000 字符）。
        row["create_error"] = response.text[:2000]
    row["run_id"] = str(created.get("id") or "")
    row["state"] = created.get("state")


def _blank_row(
    index: int, direction: dict[str, str], repetition: int, db_root: Path
) -> dict[str, Any]:
    """一次 run 的初始读数（字段先写全 ⇒ 失败路径也有同一形状）。"""
    return {
        "index": index,
        "direction_id": direction["id"],
        "direction": direction["text"],
        "field": direction["field"],
        "repetition": repetition,
        "protocol_id": PROTOCOL_ID,
        "db_path": str(db_root / f"run-{index:02d}.db"),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "state": None,
        "reached_report": False,
        "reached_phase": "",
        "failed_phase": None,
        "death_mode": None,
        "failure_category": None,
        "category_evidence": [],
        "iteration_audit_ids": [],
        "iteration_audits": [],
        "dangling_verdict_ids": [],
        "error": None,
    }


def one_run(
    index: int, direction_id: int, repetition: int, iterations: int, db_root: Path
) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from services.api.app import create_app
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings
    from tests.e2e.manuscript_chain_live_support import preflight_override, register_credential

    direction = DIRECTION_LOOKUP[direction_id]
    db_root.mkdir(parents=True, exist_ok=True)
    row = _blank_row(index, direction, repetition, db_root)
    deps = assemble(
        ApiSettings(
            db_path=row["db_path"],
            agent_runtime=OPENHANDS_RUNTIME,
            allow_localhost_endpoints=False,
            workspace_allow_host_shell=True,
            experiment_design_source="plan",
            workflow_lease_ttl_seconds=3600,
        )
    )
    register_credential(deps)
    deps.preflight_override = preflight_override(deps)
    started = time.monotonic()
    try:
        with TestClient(create_app(deps)) as client:
            _drive(client, row, direction, iterations)
            if row["run_id"]:
                _observations(client, row, row["run_id"], deps.artifacts)
    except BaseException as error:  # noqa: BLE001 - live 异常是要落的读数
        row["error"] = f"{type(error).__name__}: {error}"
    finally:
        row["elapsed_seconds"] = round(time.monotonic() - started, 1)
        deps.close()
    return row
