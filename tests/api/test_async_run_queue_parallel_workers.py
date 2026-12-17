"""GOAL-20261217-128 EC-07：异步队列**并行消费**（`RunQueueDispatcher(workers>=2)`）。

**它补哪一格**：GOAL-20261215-127 EC-09 的 `RunQueueDispatcher._execute_pass` 每轮只
`claim_ready_run()` 一条并同步派发（单守护线程串行）。本轮让它支持 `workers`（缺省 2）
个线程并发认领/派发 `READY` run —— 认领的原子性不变（store 的条件更新保证同一行只有
一个赢家 ⇒ 不双跑），取消的 READY 仍不被派发，`workers=1` 的旧语义逐字不变。

**四条判据（每条带反证臂）**：

1. **两 READY 行被两个线程同时推进到终态**：`workers=2` 的一轮 `run_once()` 认领两行、
   两条 `QueueOutcome` 的 `run_id` 互不相同、两行都到终态；
2. **同一行两次认领仍只有一个赢家**（原子性未变 —— 并发两认领一赢）；
3. **READY 取消仍生效**：取消的行不被派发（`workers=2` 一轮里没有它，状态保持 CANCELLED）；
4. **`workers=1` 旧语义逐字不变**：一轮最多认领一条（两行 READY 时只剩一行 READY）。
"""

from __future__ import annotations

import uuid
from typing import Any, cast

from fastapi.testclient import TestClient

from packages.domain.run_state import ResearchRunState
from services.api.app import create_app
from services.api.run_queue import DEFAULT_RUN_QUEUE_WORKERS, RunQueueDispatcher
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


def _start_async(client: TestClient, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"protocol_path": _PROTOCOL, "async": True, **overrides}
    response = client.post(
        "/projects/example-project/runs",
        json=body,
        headers={"Idempotency-Key": f"async-par-{uuid.uuid4()}"},
    )
    assert response.status_code == 200, response.text
    return cast(dict[str, Any], response.json())


def test_the_default_worker_count_is_at_least_two() -> None:
    """缺省 `workers` >= 2（写清的默认值）。"""
    assert DEFAULT_RUN_QUEUE_WORKERS >= 2


def test_two_ready_rows_are_claimed_by_different_workers_and_both_reach_terminal() -> None:
    """① workers=2 一轮 ⇒ 两行被认领（不同 run_id）且都到终态。"""
    client, deps = _client()
    first = _start_async(client)["id"]
    second = _start_async(client)["id"]
    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0, workers=2)

    # 认领与执行解耦（GOAL-129 EC-05）：run_once 只返回提交结果，真实结局在 wait_for_idle。
    submitted = cast(list[Any], dispatcher.run_once())
    outcomes = dispatcher.wait_for_idle(timeout=60)

    assert len(submitted) == 2, submitted
    assert {item.run_id for item in outcomes} == {first, second}, outcomes
    assert all(item.started for item in outcomes), outcomes
    for run_id in (first, second):
        assert deps.runs_store.get_run(run_id).state in _TERMINAL, run_id


def test_a_cancelled_ready_row_is_not_dispatched_under_parallel_workers() -> None:
    """③ workers=2：取消的 READY 行不被派发；另一个 READY 行照常到终态。"""
    client, deps = _client()
    cancelled = _start_async(client)["id"]
    ready = _start_async(client)["id"]
    response = client.post(
        f"/runs/{cancelled}/cancel", headers={"Idempotency-Key": f"cancel-{uuid.uuid4()}"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == ResearchRunState.State.CANCELLED

    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0, workers=2)
    submitted = cast(list[Any], dispatcher.run_once())
    dispatcher.wait_for_idle(timeout=60)

    assert [item.run_id for item in submitted] == [ready], submitted
    assert deps.runs_store.get_run(cancelled).state == ResearchRunState.State.CANCELLED
    assert deps.runs_store.get_run(ready).state in _TERMINAL


def test_two_claims_of_the_same_ready_row_still_have_one_winner() -> None:
    """② 原子性未变：同一行的两次认领只有一个赢家（并发两线程各认一次）。"""
    from concurrent.futures import ThreadPoolExecutor

    client, deps = _client()
    _start_async(client)
    store = deps.runs_store

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: store.claim_ready_run(), range(2)))
    winners = [item for item in results if item is not None]
    assert len(winners) == 1, results


def test_workers_one_keeps_the_old_single_claim_semantics() -> None:
    """④ workers=1 ⇒ 一轮最多认领一条（旧语义逐字不变）。"""
    client, deps = _client()
    first = _start_async(client)["id"]
    second = _start_async(client)["id"]
    dispatcher = RunQueueDispatcher(deps, interval_seconds=60.0, workers=1)

    outcomes = cast(list[Any], dispatcher.run_once())

    assert len(outcomes) == 1, outcomes
    assert outcomes[0].run_id in {first, second}, outcomes
    dispatcher.wait_for_idle(timeout=60)
    remaining = [run_id for run_id in (first, second) if run_id != outcomes[0].run_id]
    assert deps.runs_store.get_run(remaining[0]).state == ResearchRunState.State.READY


def test_workers_must_be_at_least_one() -> None:
    """边界：非法 workers 在构造期点名拒绝（不静默改成 1）。"""
    import pytest

    _, deps = _client()
    with pytest.raises(ValueError, match="workers must be >= 1"):
        RunQueueDispatcher(deps, interval_seconds=60.0, workers=0)
