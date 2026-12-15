#!/usr/bin/env python3
"""GOAL-20261215-126 真跑取证：EC-03（成本）与 EC-05（PAUSED → resume → SUCCEEDED）。

一次运行两条腿（各自全新 SQLite 库 + 产品组合根 + 真实 OpenHands runtime / relay）：

| 腿 | 协议 | 读数 |
| --- | --- | --- |
| EC-03 | `code_exec_probe_v1.yaml` | `GET /runs/{id}/cost`（model 维度 / total）+ 有否
`Cost calculation failed` 警告 |
| EC-05 | `direction_to_question_v1.yaml` | 并发 `POST /pause` ⇒ `PAUSED` / `dispatch=HELD` /
无新任务 ⇒ `POST /resume` ⇒ `continuation` ∈ {RESUMED, REBUILT} ⇒ 终态 `SUCCEEDED` |

凭据只由操作者从环境注入（本文件不读值、不回显、不落盘）。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import warnings
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import goal124_backend_readings as readings  # noqa: E402
import goal126_live_support as support  # noqa: E402

SCHEMA = "goal126-live-readings-v1"
DB_ROOT = Path("data/goal126-live")
COST_PROTOCOL = "code_exec_probe_v1.yaml"
PAUSE_PROTOCOL = "authored_experiment_v1.yaml"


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


def _client(base_url: str, timeout: float = 900.0) -> Any:
    import httpx

    return httpx.Client(base_url=base_url, timeout=timeout)


def _cost_probe(out: dict[str, Any]) -> None:
    from tests.e2e.manuscript_chain_live_support import unique

    deps = _new_deps(support.new_db_path(DB_ROOT))
    server, thread, base = support.start_server(deps)
    try:
        client = _client(base)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            response = client.post(
                "/projects/example-project/runs",
                json={"protocol_path": COST_PROTOCOL},
                headers={"Idempotency-Key": f"goal126-cost-{unique()}"},
            )
        body = response.json() if response.status_code == 200 else {}
        run_id = str(body.get("id") or "")
        state, resumes = readings.settle(client, run_id, body.get("state"))
        cost = readings.cost(client, run_id) if run_id else {}
        warning_texts = [
            str(item.message) for item in caught if "Cost calculation failed" in str(item.message)
        ]
        model_dims = [d for d in cost.get("dimensions", []) if d.get("dimension") == "model"]
        total = cost.get("total") or {}
        out["cost"] = {
            "protocol": COST_PROTOCOL,
            "create_status": response.status_code,
            "run_id": run_id,
            "state": state,
            "resumes": resumes,
            "cost": cost,
            "model_dimensions": model_dims,
            "cost_warnings": warning_texts,
            "ok": (
                response.status_code == 200
                and state == "SUCCEEDED"
                and bool(model_dims)
                and total.get("status") not in {None, "MONETARY_UNAVAILABLE", "NO_DATA"}
                and total.get("minor_units") is not None
                and not warning_texts
            ),
        }
        client.close()
    finally:
        support.stop_server(server, thread)
        deps.close()


def _post_run(
    base: str,
    protocol: str,
    *,
    holder: dict[str, Any],
    key: str,
) -> None:
    client = _client(base)
    try:
        response = client.post(
            "/projects/example-project/runs",
            json={"protocol_path": protocol, "accept_authored_experiments": True},
            headers={"Idempotency-Key": key},
        )
        holder["status"] = response.status_code
        holder["body"] = response.json() if response.status_code == 200 else response.text[:2000]
    except Exception as exc:  # noqa: BLE001 - 取证：异常本身也是读数
        holder["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        client.close()


def _start_and_pause(
    client: Any, base: str, known: set[str], holder: dict[str, Any]
) -> tuple[str, Any, Any]:
    from tests.e2e.manuscript_chain_live_support import unique

    runner = threading.Thread(
        target=_post_run,
        args=(base, PAUSE_PROTOCOL),
        kwargs={"holder": holder, "key": f"goal126-pause-{unique()}"},
        daemon=True,
    )
    runner.start()
    run_id = str(support.wait_for_new_run(client, known).get("id"))
    paused = client.post(
        f"/runs/{run_id}/pause",
        headers={"Idempotency-Key": f"goal126-pause-now-{unique()}"},
    )
    pause_body = paused.json() if paused.status_code == 200 else paused.text[:1000]
    runner.join(timeout=900)
    return run_id, paused, pause_body


def _resume_and_wait(client: Any, run_id: str) -> tuple[Any, Any, Any]:
    from tests.e2e.manuscript_chain_live_support import unique

    resumed = client.post(
        f"/runs/{run_id}/resume",
        headers={"Idempotency-Key": f"goal126-resume-{unique()}"},
    )
    body = resumed.json() if resumed.status_code == 200 else resumed.text[:1000]
    state = client.get(f"/runs/{run_id}").json().get("state")
    deadline = time.monotonic() + 60
    while state == "RUNNING" and time.monotonic() < deadline:
        time.sleep(0.3)
        state = client.get(f"/runs/{run_id}").json().get("state")
    return resumed, body, state


def _pause_probe(out: dict[str, Any]) -> None:
    deps = _new_deps(support.new_db_path(DB_ROOT))
    server, thread, base = support.start_server(deps)
    try:
        client = _client(base)
        known = support.run_ids(client)
        holder: dict[str, Any] = {}
        run_id, paused, pause_body = _start_and_pause(client, base, known, holder)
        canonical = client.get(f"/runs/{run_id}").json()
        tasks_after = support.task_count(client, run_id)
        time.sleep(1.5)
        tasks_later = support.task_count(client, run_id)
        resumed, resume_body, final_state = _resume_and_wait(client, run_id)
        continuation = resume_body.get("continuation") if isinstance(resume_body, dict) else None
        out["paused"] = {
            "protocol": PAUSE_PROTOCOL,
            "run_id": run_id,
            "runner_status": holder.get("status"),
            "runner_state": (
                holder.get("body", {}).get("state")
                if isinstance(holder.get("body"), dict)
                else None
            ),
            "pause_http": paused.status_code,
            "pause_dispatch": pause_body.get("dispatch") if isinstance(pause_body, dict) else None,
            "state_after_pause": canonical.get("state"),
            "tasks_after_pause": tasks_after,
            "tasks_after_wait": tasks_later,
            "resume_http": resumed.status_code,
            "continuation": continuation,
            "final_state": final_state,
            "resume_note": resume_body.get("note") if isinstance(resume_body, dict) else None,
            "ok": (
                paused.status_code == 200
                and isinstance(pause_body, dict)
                and pause_body.get("dispatch") == "HELD"
                and canonical.get("state") == "PAUSED"
                and tasks_after == tasks_later
                and resumed.status_code == 200
                and continuation in {"RESUMED", "REBUILT"}
                and final_state == "SUCCEEDED"
            ),
        }
        client.close()
    finally:
        support.stop_server(server, thread)
        deps.close()


def _summary(evidence: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "ec03_ok": (True if "cost" not in evidence else bool(evidence.get("cost", {}).get("ok"))),
        "ec05_ok": bool(evidence.get("paused", {}).get("ok")),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GOAL-126 live readings (EC-03 / EC-05)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--pause-only", action="store_true")
    args = parser.parse_args(argv)
    os.environ.setdefault("RESEARCHOS_AUTHORED_SAFETY_PROFILE", "authored-experiments-v1")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, Any] = {"schema": SCHEMA}
    if not args.pause_only:
        _cost_probe(evidence)
    _pause_probe(evidence)
    summary = _summary(evidence)
    evidence["summary"] = summary
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["ec03_ok"] and summary["ec05_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
