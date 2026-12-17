"""GOAL-20261217-129 EC-05：执行面扩容（有界执行池 + 排队期控制 + 读面）。

**它补哪一格**：GOAL-127/128 的 `RunQueueDispatcher` 在守护线程里**同步**跑完整条 run
（`workers` 只决定并发数，线程被整条 run 占住；队列无深度读数、无排队期控制）。

**判据（每条带反证臂）**：

1. **两 run 同行、不双跑**：两个 READY 行在同一轮被认领并**并发**执行（执行池两条线程），
   `run_id` 互不相同，两行都到终态；同一 run 不出现两次。
2. **排队期取消 ⇒ 不启动**：已认领但尚未开始的 run 被 `POST /runs/{id}/cancel` 后，
   执行线程启动前重读 canonical ⇒ 放弃启动，按事实返回 `CANCELLED`。
3. **`execution_slots=1` 旧语义**：执行严格串行（同时最多一条在跑），一轮至多认领一条。
4. **读面**：`GET /run-queue` 给出队列深度、在跑数与槽位；没有派发器时三个数都是 0。
5. **配置**：`execution_slots` 来自 env（缺省 >= 2；非法值点名拒绝）。
"""

from __future__ import annotations

import threading
import uuid
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from packages.domain.run_state import ResearchRunState
from services.api.app import create_app
from services.api.run_queue import (
    DEFAULT_EXECUTION_SLOTS,
    EXECUTION_SLOTS_ENV,
    RunQueueDispatcher,
    execution_slots_from_env,
)
from tests.api.run_fixtures import make_run_ready_deps

_PROTOCOL = "m12_reference_research_v1.yaml"
_TERMINAL = {
    ResearchRunState.State.SUCCEEDED,
    ResearchRunState.State.FAILED,
    ResearchRunState.State.CANCELLED,
}


def _client() -> tuple[TestClient, Any]:
    deps = make_run_ready_deps()
    return TestClient(create_app(deps)), deps


def _start_async(client: TestClient) -> str:
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": _PROTOCOL, "async": True},
        headers={"Idempotency-Key": f"async-pool-{uuid.uuid4()}"},
    )
    assert response.status_code == 200, response.text
    return cast(str, response.json()["id"])


def _gated(dispatcher: RunQueueDispatcher, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """把执行线程卡在闸门上，并记录同时在跑的峰值。"""
    gate = threading.Event()
    peak = {"active": 0, "max": 0}
    lock = threading.Lock()
    real = dispatcher._start_claimed

    def slow(claimed: Any, claim_token: str) -> Any:
        with lock:
            peak["active"] += 1
            peak["max"] = max(peak["max"], peak["active"])
        try:
            gate.wait(10)
            return real(claimed, claim_token)
        finally:
            with lock:
                peak["active"] -= 1

    monkeypatch.setattr(dispatcher, "_start_claimed", slow)
    return {"gate": gate, "peak": peak}


def test_two_ready_runs_execute_concurrently_and_reach_terminal() -> None:
    """① 两个 READY 行同一轮并发执行（不同 run_id），都到终态，不双跑。"""
    client, deps = _client()
    first, second = _start_async(client), _start_async(client)
    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0, execution_slots=2)

    submitted = cast(list[Any], dispatcher.run_once())
    outcomes = dispatcher.wait_for_idle(timeout=60)

    assert len(submitted) == 2, submitted
    assert {item.run_id for item in outcomes} == {first, second}, outcomes
    assert all(item.started for item in outcomes), outcomes
    for run_id in (first, second):
        assert deps.runs_store.get_run(run_id).state in _TERMINAL, run_id


def test_a_claimed_then_cancelled_run_is_not_started() -> None:
    """② 认领后取消 ⇒ 启动前重读 canonical ⇒ 放弃启动，状态保持 CANCELLED。"""
    client, deps = _client()
    run_id = _start_async(client)
    store = deps.runs_store
    claim = store.claim_ready_run()
    assert claim is not None and claim.run.id.value == run_id
    cancelled = claim.run.transition(ResearchRunState.Transition.CANCEL)
    assert store.compare_and_set_run(cancelled, ResearchRunState.State.READY, clear_claim=True)
    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0)

    outcome = dispatcher._start_claimed(claim.run, claim.token)

    assert outcome.started is False, outcome
    assert outcome.state == ResearchRunState.State.CANCELLED, outcome
    assert "CANCELLED" in (outcome.reason or ""), outcome
    assert store.get_run(run_id).state == ResearchRunState.State.CANCELLED


def test_execution_slots_one_serializes_the_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """③ `execution_slots=1` ⇒ 旧语义：同时最多一条在跑，一轮至多认领一条。"""
    client, deps = _client()
    _start_async(client)
    _start_async(client)
    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0, execution_slots=1)
    gated = _gated(dispatcher, monkeypatch)

    assert len(cast(list[Any], dispatcher.run_once())) == 1
    assert cast(list[Any], dispatcher.run_once()) == [], "槽位被占 ⇒ 不再认领"
    gated["gate"].set()
    dispatcher.wait_for_idle(timeout=60)
    assert gated["peak"]["max"] == 1, gated["peak"]
    # 第一条结束后才轮到第二条。
    assert len(cast(list[Any], dispatcher.run_once())) == 1
    dispatcher.wait_for_idle(timeout=60)


def test_the_read_face_reports_depth_in_flight_and_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 读面：队列深度 / 在跑数 / 槽位；没有派发器时三数全 0。"""
    client, deps = _client()
    _start_async(client)
    _start_async(client)
    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0, execution_slots=2)
    gated = _gated(dispatcher, monkeypatch)
    client.app.state.run_queue = dispatcher  # type: ignore[attr-defined]

    assert dispatcher.queue_depth() == 2
    dispatcher.run_once()
    assert dispatcher.in_flight == 2
    payload = client.get("/run-queue").json()
    assert payload == {"depth": 2, "in_flight": 2, "execution_slots": 2}, payload
    gated["gate"].set()
    dispatcher.wait_for_idle(timeout=60)
    assert dispatcher.in_flight == 0

    fresh, _ = _client()
    assert fresh.get("/run-queue").json() == {
        "depth": 0,
        "in_flight": 0,
        "execution_slots": 0,
    }


def test_execution_slots_are_configurable_with_a_safe_default() -> None:
    """⑤ 缺省 >= 2；env 可配；非法值点名拒绝。"""
    assert DEFAULT_EXECUTION_SLOTS >= 2
    assert execution_slots_from_env({}) == DEFAULT_EXECUTION_SLOTS
    assert execution_slots_from_env({EXECUTION_SLOTS_ENV: "4"}) == 4
    for bad in ("0", "-1", "abc"):
        with pytest.raises(ValueError, match=EXECUTION_SLOTS_ENV):
            execution_slots_from_env({EXECUTION_SLOTS_ENV: bad})
