"""GOAL-20261215-126 EC-02：产品入口的 acceptance 事实随**冻结记录**落盘。

`POST /projects/{id}/runs` 的 `accept_authored_experiments` 此前只进冻结期上下文；
现在它必须出现在 `MANIFEST_FROZEN` 事件的 payload 里（接受时带 `true`，缺省不带键），
运行期的 authored 门因此有一个**持久**的事实来源。
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from packages.domain.events import EventType


def test_the_run_creation_flag_reaches_the_frozen_event(run_ready_client: TestClient) -> None:
    for accepted in (True, False):
        response = run_ready_client.post(
            "/projects/example-project/runs",
            json={
                "protocol_path": "m12_reference_research_v1.yaml",
                "accept_authored_experiments": accepted,
            },
            headers={"Idempotency-Key": f"authored-accept-{accepted}"},
        )
        assert response.status_code == 200, response.text
        run_id = str(response.json()["id"])
        events = run_ready_client.get(f"/runs/{run_id}/events").json()
        frozen = [item for item in events if item.get("type") == EventType.MANIFEST_FROZEN.value]
        assert frozen, events
        payload = frozen[-1]["payload"]
        assert ("authored_experiments_accepted" in payload) is accepted, payload
