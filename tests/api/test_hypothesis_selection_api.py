"""GOAL-20261220-131 EC-03：假设集读面与选择门 API 判据。

判什么：

1. `GET /runs/{id}/hypotheses`：`HypothesisStore.for_run` 的只读投影（候选 / 排序 /
   理由 / 证据链接）；无 store ⇒ **503 点名**；未知 run ⇒ 404；空集 ⇒ 空列表；
2. 选择门 API：选择门审批（`action` 以 `hypothesis-select:` 开头）的 `context` 是
   候选列表 JSON；`decision=approve` + 可选 `selected_candidate`：
   - 指定合法候选 ⇒ 500? 不：204/200 且 store 的 selected 改为该候选；
   - 未知候选 ⇒ **422 点名**；
   - 缺省不指定 ⇒ 二值 approve/deny 语义不变（status 仍 APPROVED/DENIED）。
3. 无 store 时指定 `selected_candidate` ⇒ 503 点名。
"""

from __future__ import annotations

from typing import Any, cast

from fastapi.testclient import TestClient

from adapters.sqlite.hypothesis_store import SqliteHypothesisStore
from packages.application.run_orchestration.hypothesis_gate import (
    SELECTION_GATE_PREFIX,
    gate_context,
)
from packages.domain.core import ID, Timestamp
from packages.domain.hypotheses import Hypothesis, HypothesisSet
from services.api.approvals import ApprovalSpec
from services.api.composition import ApiDeps

_RUN = "11111111-1111-4111-8111-111111111111"


def _hypothesis_set(run_id: str = _RUN, selected: str = "h1") -> HypothesisSet:
    candidates = tuple(
        Hypothesis(
            id=f"h{index}",
            statement=f"candidate {index}",
            evidence_refs=(f"evidence:e-{index}",),
            rank=index,
            selected=(f"h{index}" == selected),
            rationale=f"why {index}",
        )
        for index in range(1, 9)
    )
    return HypothesisSet(
        id=f"{run_id}:hypothesis_set",
        run_id=run_id,
        project_id="example-project",
        candidates=candidates,
        created_at=Timestamp.now(),
    ).with_digest()


def _register_selection_gate(deps: ApiDeps, run_id: str, context: str) -> tuple[str, str]:
    assert deps.approvals is not None
    approval = deps.approvals.register(
        ApprovalSpec(
            run_id=run_id,
            action=f"{SELECTION_GATE_PREFIX}select",
            risk="HUMAN_GATE",
            context=context,
            policy_source="hypothesis-selection",
            requested_event_id="",
        )
    )
    return approval.id, approval.version


def _make_run(deps: ApiDeps, run_id: str) -> None:
    from packages.domain.run import ResearchRun
    from packages.domain.run_state import ResearchRunState

    running = ResearchRun(
        id=ID(run_id),
        project_id="example-project",
        protocol_id="test_protocol",
        state=ResearchRunState.State.RUNNING,
    )
    deps.run_registry[run_id] = running.transition(ResearchRunState.Transition.REQUEST_APPROVAL)


def _stub_resume(deps: ApiDeps) -> None:
    """让选择门 approve 能在单测里续跑（不建真实编排上下文）。"""
    assert deps.runs is not None
    from packages.application.run_orchestration.outcomes import RunOutcome

    def _has_waiting(_run_id: str) -> bool:
        return True

    def _resume(run_id: str) -> RunOutcome:
        return RunOutcome(run_id=run_id, state="RUNNING")

    setattr(deps.runs, "has_waiting_context", _has_waiting)
    setattr(deps.runs, "resume_after_approval", _resume)


def _decide(client: TestClient, approval_id: str, decision: str, version: str, **extra: Any) -> Any:
    body = {"decision": decision, **extra}
    return client.post(
        f"/approvals/{approval_id}/decide",
        json=body,
        headers={"If-Match": version, "Idempotency-Key": f"decide-{approval_id}-{decision}"},
    )


def test_hypotheses_endpoint_returns_the_persisted_set(run_ready_client: TestClient) -> None:
    deps = cast(ApiDeps, run_ready_client.app.state.deps)  # type: ignore[attr-defined]
    store = SqliteHypothesisStore(":memory:")
    store.save(_hypothesis_set())
    deps.hypothesis_store = store
    _make_run(deps, _RUN)
    response = run_ready_client.get(f"/runs/{_RUN}/hypotheses")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload) == 1
    candidates = payload[0]["candidates"]
    assert [item["rank"] for item in candidates] == list(range(1, 9))
    assert candidates[0]["selected"] is True
    assert candidates[0]["evidence_refs"] == ["evidence:e-1"]


def test_hypotheses_endpoint_names_503_without_a_store(run_ready_client: TestClient) -> None:
    deps = cast(ApiDeps, run_ready_client.app.state.deps)  # type: ignore[attr-defined]
    deps.hypothesis_store = None
    _make_run(deps, _RUN)
    response = run_ready_client.get(f"/runs/{_RUN}/hypotheses")
    assert response.status_code == 503, response.text
    assert "hypothesis store" in response.text.lower()


def test_decide_with_unknown_candidate_is_422(run_ready_client: TestClient) -> None:
    deps = cast(ApiDeps, run_ready_client.app.state.deps)  # type: ignore[attr-defined]
    store = SqliteHypothesisStore(":memory:")
    chosen = _hypothesis_set()
    store.save(chosen)
    deps.hypothesis_store = store
    _make_run(deps, _RUN)
    approval_id, version = _register_selection_gate(deps, _RUN, gate_context(chosen))
    response = _decide(run_ready_client, approval_id, "approve", version, selected_candidate="nope")
    assert response.status_code == 422, response.text
    assert "nope" in response.text


def test_decide_with_selected_candidate_updates_the_store(run_ready_client: TestClient) -> None:
    deps = cast(ApiDeps, run_ready_client.app.state.deps)  # type: ignore[attr-defined]
    store = SqliteHypothesisStore(":memory:")
    chosen = _hypothesis_set()
    store.save(chosen)
    deps.hypothesis_store = store
    _make_run(deps, _RUN)
    _stub_resume(deps)
    approval_id, version = _register_selection_gate(deps, _RUN, gate_context(chosen))
    response = _decide(run_ready_client, approval_id, "approve", version, selected_candidate="h5")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "APPROVED"
    latest = store.for_run(_RUN)[-1]
    assert latest.selected_candidate.id == "h5"


def test_decide_without_selected_candidate_keeps_the_binary_semantics(
    run_ready_client: TestClient,
) -> None:
    deps = cast(ApiDeps, run_ready_client.app.state.deps)  # type: ignore[attr-defined]
    store = SqliteHypothesisStore(":memory:")
    chosen = _hypothesis_set()
    store.save(chosen)
    deps.hypothesis_store = store
    _make_run(deps, _RUN)
    _stub_resume(deps)
    approval_id, version = _register_selection_gate(deps, _RUN, gate_context(chosen))
    response = _decide(run_ready_client, approval_id, "approve", version)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "APPROVED"
    # 缺省不指定 ⇒ selected 保持原样（既有二值语义逐字不变）
    assert store.for_run(_RUN)[-1].selected_candidate.id == "h1"
