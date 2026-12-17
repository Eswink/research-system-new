"""GOAL-20261215-127 EC-09：异步 run 队列入口（`async: true` → `READY` → 守护线程认领）。

**它补哪一格**：`POST /projects/{id}/runs` 此前只在线程池内同步跑完整条链。本文件
逐条钉住异步入口的四件事（外加同步零回归）：

1. **async 响应快**：`async: true` ⇒ 行落 `READY` 立即返回（< 1s）；随后由
   `RunQueueDispatcher.run_once()` 认领并走到终态；
2. **`READY` 可取消**：`POST /runs/{id}/cancel` ⇒ `CANCELLED`，认领拿不到它 ⇒ 不被启动；
3. **重复认领不双跑**：同一 `READY` 行的两次认领只有一个赢家（含并发两线程）；
4. **同步路径逐字不变**：不带 `async` 的请求照旧同步走到终态（`READY` 不出现）。

判据不跑 lifespan 的守护线程（`TestClient(create_app(deps))` 不进 `with`）⇒ 认领
都显式调用 `run_once()`，测试确定性不依赖 15s 轮询。
"""

from __future__ import annotations

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, cast

from fastapi.testclient import TestClient

from packages.domain.run_state import ResearchRunState
from services.api.app import create_app
from services.api.run_queue import RunQueueDispatcher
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


def _start_async(client: TestClient, **overrides: Any) -> Any:
    body: dict[str, Any] = {"protocol_path": _PROTOCOL, "async": True, **overrides}
    return client.post(
        "/projects/example-project/runs",
        json=body,
        headers={"Idempotency-Key": f"async-{uuid.uuid4()}"},
    )


def _dispatcher(deps: Any) -> RunQueueDispatcher:
    return RunQueueDispatcher(deps, interval_seconds=60.0)


def test_async_start_returns_ready_under_a_second_and_reaches_terminal() -> None:
    client, deps = _client()
    started = time.monotonic()
    response = _start_async(client)
    elapsed = time.monotonic() - started
    assert response.status_code == 200, response.text
    body = cast(dict[str, Any], response.json())
    assert elapsed < 1.0, f"async 入口必须立即返回，实测 {elapsed:.3f}s"
    assert body["state"] == ResearchRunState.State.READY, body
    run_id = body["id"]
    # 落库事实：canonical 行就是 READY（拒绝只活在响应体里的"假异步"）。
    stored = deps.runs_store.get_run(run_id)
    assert stored.state == ResearchRunState.State.READY
    assert stored.protocol_source is not None

    dispatcher = _dispatcher(deps)
    submitted = cast(list[Any], dispatcher.run_once())
    assert len(submitted) == 1, submitted
    assert submitted[0].started is True and submitted[0].run_id == run_id, submitted
    # 认领与执行解耦（GOAL-129 EC-05）：真实结局在 wait_for_idle() 的结果里。
    outcomes = dispatcher.wait_for_idle(timeout=60)
    assert outcomes[0].state in _TERMINAL, outcomes[0]
    assert client.get(f"/runs/{run_id}").json()["state"] in _TERMINAL
    # 认领后行不再 READY ⇒ 再跑一轮没有可认领的。
    assert _dispatcher(deps).run_once() == []


def test_a_ready_run_can_be_cancelled_and_is_never_started() -> None:
    client, deps = _client()
    ready = _start_async(client).json()
    run_id = ready["id"]
    cancelled = client.post(
        f"/runs/{run_id}/cancel", headers={"Idempotency-Key": f"cancel-{uuid.uuid4()}"}
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["state"] == ResearchRunState.State.CANCELLED
    # 取消后不可被认领：派发器什么都不做，行保持 CANCELLED。
    assert _dispatcher(deps).run_once() == []
    assert deps.runs_store.get_run(run_id).state == ResearchRunState.State.CANCELLED


def test_two_claims_on_the_same_ready_row_have_one_winner() -> None:
    client, deps = _client()
    ready = _start_async(client).json()
    store = deps.runs_store
    first = store.claim_ready_run()
    assert first is not None and first.run.id.value == ready["id"]
    assert first.token
    # 认领只保留 READY 行；RUNNING 只能由冻结后的 CAS 提交。
    assert store.get_run(ready["id"]).state == ResearchRunState.State.READY
    assert store.claim_ready_run() is None, "同一行不得被第二次认领（不双跑）"


def test_concurrent_claims_from_two_threads_have_one_winner() -> None:
    client, deps = _client()
    ready = _start_async(client).json()
    store = deps.runs_store

    def claim() -> Any:
        return store.claim_ready_run()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    winners = [item for item in results if item is not None]
    assert len(winners) == 1, results
    assert winners[0].run.id.value == ready["id"]
    assert winners[0].token
    assert store.get_run(ready["id"]).state == ResearchRunState.State.READY


def test_the_sync_path_is_unchanged() -> None:
    client, deps = _client()
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": _PROTOCOL},
        headers={"Idempotency-Key": f"sync-{uuid.uuid4()}"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["state"] != ResearchRunState.State.READY
    assert deps.runs_store.get_run(body["id"]).state != ResearchRunState.State.READY


def test_async_rejects_an_unknown_protocol_before_queueing() -> None:
    client, deps = _client()
    response = _start_async(client, protocol_path="nope.yaml")
    assert response.status_code in (404, 422), response.text
    assert deps.runs_store.list_runs() == []


def test_async_preserves_the_authored_acceptance_flag_and_trace_id() -> None:
    client, deps = _client()
    ready = _start_async(client, accept_authored_experiments=True, trace_id="trace-async-1").json()
    stored = deps.runs_store.get_run(ready["id"])
    assert stored.accept_authored_experiments is True
    assert stored.trace_id == "trace-async-1"
    dispatcher = _dispatcher(deps)
    outcome = cast(list[Any], dispatcher.run_once())[0]
    assert outcome.started is True
    dispatcher.wait_for_idle(timeout=60)
    done = deps.runs_store.get_run(ready["id"])
    assert done.accept_authored_experiments is True
    assert done.trace_id == "trace-async-1"


def test_the_dispatcher_is_wired_as_a_schedule_job_with_an_executor() -> None:
    """`run_queue` 在内置作业词表里；lifespan 启动后读面如实标注执行体已在位。"""
    from packages.domain.schedules import BUILTIN_NAMES, JOB_PURPOSE, ScheduleJob

    assert ScheduleJob.RUN_QUEUE.value == "run_queue"
    assert "run_queue" in BUILTIN_NAMES
    assert JOB_PURPOSE[ScheduleJob.RUN_QUEUE]
    with TestClient(create_app(make_run_ready_deps())) as client:
        payload = client.get("/ops/schedules").json()
        entry = {item["name"]: item for item in payload["schedules"]}["run_queue"]
        assert entry["builtin"] is True
        assert entry["executor_attached"] is True, entry
        assert "run_queue" in {item["job"] for item in payload["jobs"]}


def test_the_store_round_trips_the_launch_fields_and_old_rows_stay_default() -> None:
    """旧 `run_json`（缺启动键）反序列化仍成立：accept=False / trace_id=None。"""
    from adapters.sqlite.run_store import SqliteRunStore
    from packages.domain.core import ID
    from packages.domain.run import ResearchRun

    store = SqliteRunStore(":memory:")
    run = ResearchRun(
        id=ID.generate(),
        project_id="p1",
        protocol_id="proto",
        accept_authored_experiments=True,
        trace_id="trace-9",
    )
    store.save_run(run)
    loaded = store.get_run(run.id.value)
    assert loaded.accept_authored_experiments is True and loaded.trace_id == "trace-9"
    store.close()
    assert cast(Any, loaded).id.value == run.id.value


def test_preflight_failure_never_writes_a_running_row(monkeypatch: Any) -> None:
    from packages.application.preflight import preflight as preflight_module
    from packages.application.run_orchestration import service as service_module

    client, deps = _client()
    seen: list[str] = []
    real_save = deps.runs_store.save_run
    real_cas = deps.runs_store.compare_and_set_run

    def spy_save(run: Any) -> None:
        seen.append(run.state)
        real_save(run)

    def spy_cas(run: Any, expected_state: str, **kwargs: Any) -> bool:
        seen.append(f"{expected_state}->{run.state}")
        return bool(real_cas(run, expected_state, **kwargs))

    monkeypatch.setattr(deps.runs_store, "save_run", spy_save)
    monkeypatch.setattr(deps.runs_store, "compare_and_set_run", spy_cas)
    monkeypatch.setattr(
        service_module,
        "freeze_manifest",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            preflight_module.ManifestFreezeError("forced freeze refusal")
        ),
    )
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": _PROTOCOL},
        headers={"Idempotency-Key": f"preflight-{uuid.uuid4()}"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == ResearchRunState.State.FAILED
    assert "RUNNING" not in seen, seen


def test_a_claim_is_cancelled_in_readiness_and_never_commits_running() -> None:
    client, deps = _client()
    ready = _start_async(client).json()
    store = deps.runs_store
    claim = store.claim_ready_run()
    assert claim is not None
    row = store.get_run(ready["id"])
    running = row.transition(ResearchRunState.Transition.START)
    cancelled = row.transition(ResearchRunState.Transition.CANCEL)
    assert store.compare_and_set_run(cancelled, ResearchRunState.State.READY, clear_claim=True)
    assert store.get_run(ready["id"]).state == ResearchRunState.State.CANCELLED
    assert not store.compare_and_set_run(
        running, ResearchRunState.State.READY, claim_token=claim.token, clear_claim=True
    )
    assert store.get_run(ready["id"]).state == ResearchRunState.State.CANCELLED


def test_freeze_refusal_releases_the_preflight_budget_reservation(monkeypatch: Any) -> None:
    from packages.application.preflight import preflight as preflight_module
    from packages.application.run_orchestration import service as service_module

    client, deps = _client()
    monkeypatch.setattr(
        service_module,
        "freeze_manifest",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            preflight_module.ManifestFreezeError("forced freeze refusal")
        ),
    )
    before = len(deps.budget.snapshot().reservations)
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": _PROTOCOL},
        headers={"Idempotency-Key": f"refund-{uuid.uuid4()}"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == ResearchRunState.State.FAILED
    after = deps.budget.snapshot().reservations
    assert len(after) <= before, (before, len(after))
    assert len(after) == 0, after
