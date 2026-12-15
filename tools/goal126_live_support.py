#!/usr/bin/env python3
"""GOAL-20261215-126 真跑取证的**装配与驱动原语**（HTTP over a local uvicorn）。

与 `goal124_backend_readings` 的分工：那边是「读面原语 + 两次真跑」；本模块只提供
**能并发 pause 的服务器**（TestClient 的 blocking portal 无法在一次 in-flight POST 期间
从别的线程发第二个请求）与「等 run 出现」的小工具。

服务器跑在 `127.0.0.1:<ephemeral>`；deps 是**产品组合根**（`assemble()`），不补缝。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any


def start_server(deps: Any, *, timeout: float = 30.0) -> tuple[Any, threading.Thread, str]:
    """在后台线程跑 uvicorn（ephemeral 端口）；返回 `(server, thread, base_url)`。"""
    import uvicorn

    from services.api.app import create_app

    app = create_app(deps)
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="off")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="goal126-live-server", daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    while not server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            raise RuntimeError("uvicorn thread exited before it started")
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("uvicorn did not start within the timeout")
    sockets = getattr(server, "servers", [])
    if not sockets:
        raise RuntimeError("uvicorn reported started without a server socket")
    port = sockets[0].sockets[0].getsockname()[1]
    return server, thread, f"http://127.0.0.1:{port}"


def stop_server(server: Any, thread: threading.Thread) -> None:
    server.should_exit = True
    thread.join(timeout=20)


def run_ids(client: Any, project_id: str = "example-project") -> set[str]:
    response = client.get(f"/projects/{project_id}/runs")
    response.raise_for_status()
    rows = response.json()
    return {str(item.get("id")) for item in rows if isinstance(item, dict)}


def wait_for_new_run(
    client: Any,
    known: set[str],
    *,
    timeout: float = 120.0,
    project_id: str = "example-project",
) -> dict[str, Any]:
    """等一个新 run 出现在读面上（返回那一行）；超时 ⇒ 点名失败。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rows = client.get(f"/projects/{project_id}/runs").json()
        fresh = [
            item for item in rows if isinstance(item, dict) and str(item.get("id")) not in known
        ]
        if fresh:
            return fresh[0]
        time.sleep(0.1)
    raise TimeoutError("no new run appeared on the read face")


def task_count(client: Any, run_id: str) -> int:
    rows = client.get(f"/runs/{run_id}/tasks").json()
    return len(rows) if isinstance(rows, list) else 0


def wait_state(client: Any, run_id: str, state: str, *, timeout: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = client.get(f"/runs/{run_id}").json()
        if str(row.get("state")) == state:
            return dict(row)
        time.sleep(0.1)
    raise TimeoutError(f"run {run_id} did not reach {state}")


def new_db_path(root: Path) -> Path:
    from tests.e2e.manuscript_chain_live_support import unique

    root.mkdir(parents=True, exist_ok=True)
    return root / f"goal126-live-{unique()}.db"


__all__ = [
    "new_db_path",
    "run_ids",
    "start_server",
    "stop_server",
    "task_count",
    "wait_for_new_run",
    "wait_state",
]
