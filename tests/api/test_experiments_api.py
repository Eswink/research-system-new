"""M13-R1 WP-S4：Experiment 只读视图来自 persisted truth。"""

from __future__ import annotations

from typing import Any, cast

from fastapi.testclient import TestClient

from packages.domain.enums import TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)


def _seed_experiment_truth(
    client: TestClient, run_id: str, experiment_run_id: str = "exp-run-1"
) -> None:
    deps = cast(Any, client.app).state.deps
    ledger = deps.ledger
    ledger.register_source(
        SourceRecord(
            origin=f"paper://experiment-{run_id}",
            content_digest="sha256:" + "a" * 64,
            trust_label=TrustLabel.GENERATED,
        )
    )
    ledger.register_evidence(
        Evidence(
            id="ev-exp-1",
            source_ref=f"paper://experiment-{run_id}",
            content_digest="sha256:" + "b" * 64,
            run_id=run_id,
            experiment_run_id=experiment_run_id,
            artifact_id=f"{run_id}:experiment_result.json",
            image_digest="sha256:" + "c" * 64,
            environment_digest="sha256:" + "d" * 64,
        )
    )
    ledger.register_claim(
        Claim(id="claim-exp-1", statement="experiment result", status=ClaimStatus.PROPOSED)
    )
    ledger.attach_relation(
        EvidenceRelation(
            claim_id="claim-exp-1",
            evidence_id="ev-exp-1",
            relation=EvidenceRelationType.SUPPORTS,
        )
    )


def test_experiment_view_from_persisted_truth(client: TestClient) -> None:
    """experiments 端点聚合 evidence 关联的 experiment run；页面只读。"""
    from packages.domain.core import ID
    from packages.domain.run import ResearchRun

    deps = cast(Any, client.app).state.deps
    run_id = str(ID.generate().value)
    deps.run_registry[run_id] = ResearchRun(id=ID(run_id), project_id="p", protocol_id="proto")
    _seed_experiment_truth(client, run_id)

    response = client.get(f"/runs/{run_id}/experiments")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload["experiments"]) == 1
    experiment = payload["experiments"][0]
    assert experiment["experiment_run_id"] == "exp-run-1"
    assert f"{run_id}:experiment_result.json" in experiment["artifact_ids"]
    assert experiment["image_digest"].startswith("sha256:")
    assert experiment["reproduction_available"] is False
    assert "unavailable" in payload["reproduction_note"]


def test_experiment_view_isolated_per_run(client: TestClient) -> None:
    """experiment 视图按 run 隔离（他 run evidence 不泄漏）。"""
    from packages.domain.core import ID
    from packages.domain.run import ResearchRun

    deps = cast(Any, client.app).state.deps
    run_a = str(ID.generate().value)
    run_b = str(ID.generate().value)
    for run_id in (run_a, run_b):
        deps.run_registry[run_id] = ResearchRun(id=ID(run_id), project_id="p", protocol_id="proto")
    _seed_experiment_truth(client, run_b)
    payload_a = client.get(f"/runs/{run_a}/experiments").json()
    assert payload_a["experiments"] == []
    payload_b = client.get(f"/runs/{run_b}/experiments").json()
    assert len(payload_b["experiments"]) == 1


def _save_run_with_script(
    client: TestClient, experiment_run_id: str, script: str, *, with_digest: bool = True
) -> str:
    """把一条实验行落进 FakeExperimentStore；`code_digest` = 正文 `sha256`（或未声明）。"""
    from adapters.fakes.experiment_store import FakeExperimentStore
    from packages.domain.core import ID, Digest
    from packages.domain.experiments import ExperimentRun, ExperimentRunSpec

    deps = cast(Any, client.app).state.deps
    store = deps.experiment_store
    if store is None:
        store = FakeExperimentStore()
        deps.experiment_store = store
    store.save_run(
        ExperimentRun(
            id=ID(experiment_run_id),
            plan_id=ID.generate(),
            spec=ExperimentRunSpec(
                input_digest=Digest.of_bytes(b"input"),
                code_digest=Digest.of_bytes(script.encode()) if with_digest else None,
            ),
            state="SUCCEEDED",
        )
    )
    return experiment_run_id


def test_the_read_face_carries_the_code_digest_equal_to_the_script_sha256(
    client: TestClient,
) -> None:
    """GOAL-121 EC-02：主读面与项目行的 `code_digest` 都是脚本正文的 `sha256`。"""
    import hashlib

    from packages.domain.core import ID
    from packages.domain.run import ResearchRun

    deps = cast(Any, client.app).state.deps
    run_id = str(ID.generate().value)
    experiment_run_id = str(ID.generate().value)
    deps.run_registry[run_id] = ResearchRun(id=ID(run_id), project_id="p", protocol_id="proto")
    _seed_experiment_truth(client, run_id, experiment_run_id)
    script = "print('hello from the authored script')\n"
    _save_run_with_script(client, experiment_run_id, script)
    expected = f"sha256:{hashlib.sha256(script.encode()).hexdigest()}"
    experiment = client.get(f"/runs/{run_id}/experiments").json()["experiments"][0]
    assert experiment["code_digest"] == expected
    row = client.get("/projects/p/experiments").json()["experiments"][0]
    assert row["code_digest"] == expected


def test_a_run_without_a_declared_digest_reads_none_not_a_guess(client: TestClient) -> None:
    """反证臂：旧行 / 非 authored 实验没有 `code_digest` ⇒ 读面 `None`（不拿别的摘要顶）。"""
    from packages.domain.core import ID
    from packages.domain.run import ResearchRun

    deps = cast(Any, client.app).state.deps
    run_id = str(ID.generate().value)
    experiment_run_id = str(ID.generate().value)
    deps.run_registry[run_id] = ResearchRun(id=ID(run_id), project_id="p", protocol_id="proto")
    _seed_experiment_truth(client, run_id, experiment_run_id)
    _save_run_with_script(client, experiment_run_id, "ignored\n", with_digest=False)
    experiment = client.get(f"/runs/{run_id}/experiments").json()["experiments"][0]
    assert experiment["code_digest"] is None
    assert client.get("/projects/p/experiments").json()["experiments"][0]["code_digest"] is None


# ── WP-E：项目级视图 + 计划预注册/归档 ─────────────────────────────────────


def _seed_project_truth(client: TestClient, run_id: str, seq: int) -> None:
    deps = cast(Any, client.app).state.deps
    ledger = deps.ledger
    ledger.register_source(
        SourceRecord(
            origin=f"paper://proj-{seq}",
            content_digest=f"sha256:{seq:064x}",
            trust_label=TrustLabel.GENERATED,
        )
    )
    ledger.register_evidence(
        Evidence(
            id=f"ev-proj-{seq}",
            source_ref=f"paper://proj-{seq}",
            content_digest="sha256:" + "b" * 64,
            run_id=run_id,
            experiment_run_id=f"exp-proj-{seq}",
            artifact_id=f"{run_id}:out.json",
        )
    )
    ledger.register_claim(Claim(id=f"claim-proj-{seq}", statement="x", status=ClaimStatus.PROPOSED))
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=f"claim-proj-{seq}",
            evidence_id=f"ev-proj-{seq}",
            relation=EvidenceRelationType.SUPPORTS,
        )
    )


def _make_run(client: TestClient, project_id: str) -> str:
    from packages.domain.core import ID
    from packages.domain.run import ResearchRun

    deps = cast(Any, client.app).state.deps
    run_id = str(ID.generate().value)
    deps.run_registry[run_id] = ResearchRun(
        id=ID(run_id), project_id=project_id, protocol_id="proto"
    )
    return run_id


def test_project_experiments_aggregates_across_runs(client: TestClient) -> None:
    from packages.domain.core import ID  # noqa: F401 - parity with file style

    run_a = _make_run(client, "wp-e")
    run_b = _make_run(client, "wp-e")
    _make_run(client, "other-project")
    _seed_project_truth(client, run_a, 1)
    _seed_project_truth(client, run_b, 2)
    response = client.get("/projects/wp-e/experiments")
    assert response.status_code == 200, response.text
    rows = response.json()["experiments"]
    assert {row["run_id"] for row in rows} == {run_a, run_b}
    assert {row["experiment_run_id"] for row in rows} == {"exp-proj-1", "exp-proj-2"}


def test_create_plan_sqlite_store_missing_is_503(client: TestClient) -> None:
    response = client.post(
        "/projects/wp-e/experiments",
        json={"name": "alpha"},
        headers={"Idempotency-Key": "plan-1"},
    )
    assert response.status_code == 503


def test_create_requires_idempotency_key(client: TestClient) -> None:
    response = client.post("/projects/wp-e/experiments", json={"name": "alpha"})
    assert response.status_code == 422


def test_create_preregisters_plan_and_archive_flow(client: TestClient) -> None:
    from adapters.fakes.experiment_store import FakeExperimentStore

    cast(Any, client.app).state.deps.experiment_store = FakeExperimentStore()
    created = client.post(
        "/projects/wp-e/experiments",
        json={"name": "sort-hypo", "hypothesis": "h"},
        headers={"Idempotency-Key": "plan-2"},
    )
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["state"] == "PREREGISTERED"
    assert plan["name"] == "sort-hypo"
    archived = client.post(
        f"/experiments/{plan['id']}/archive", headers={"Idempotency-Key": "plan-3"}
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["state"] == "ARCHIVED"
    again = client.post(f"/experiments/{plan['id']}/archive", headers={"Idempotency-Key": "plan-4"})
    assert again.status_code == 409
    unknown = client.post("/experiments/nope/archive", headers={"Idempotency-Key": "plan-5"})
    assert unknown.status_code == 404
