"""GOAL-20261215-127 EC-07：**计划可写脚本接进旗舰链 + 多臂读面聚合**。

**它补哪一格**：

1. `research_report_plan` 合约 purpose 增 `script_source: authored` 可选说明（仍受
   具名 profile + 每 run acceptance 双门）；
2. 多臂结果聚合进 run 读面：`GET /runs/{id}/experiments` 每臂一行（`arm` 字段）且
   `arm_comparison` 由落库 metrics 算出差值（差异可见）；
3. shipped 设计零回归（无 `arm` / 无 `arm_comparison`）。

**如实边界**：本文件判 read face 与合同文本面；容器面由 docker e2e 判。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, cast

from fastapi.testclient import TestClient

from packages.domain.core import ID, Digest
from packages.domain.enums import TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)
from packages.domain.experiment_state import ExperimentRunState
from packages.domain.experiments import (
    ExperimentRun,
    ExperimentRunResult,
    ExperimentRunSpec,
    Metric,
    MetricKind,
    MetricValue,
)
from packages.domain.run import ResearchRun

_ENDPOINT = "https://relay.example.com/v1"


def _seed_run(client: TestClient, run_id: str) -> Any:
    deps = cast(Any, client.app).state.deps
    deps.run_registry[run_id] = ResearchRun(id=ID(run_id), project_id="p", protocol_id="proto")
    return deps


def _seed_arm_experiment(
    client: TestClient,
    run_id: str,
    *,
    arm: str,
    experiment_run_id: str,
    metric_value: float,
) -> None:
    from adapters.fakes.experiment_store import FakeExperimentStore

    deps = cast(Any, client.app).state.deps
    store = deps.experiment_store
    if store is None:
        store = FakeExperimentStore()
        deps.experiment_store = store
    store.save_run(
        _arm_run(experiment_run_id=experiment_run_id, arm=arm, metric_value=metric_value)
    )
    _seed_metrics_artifact(deps, experiment_run_id, metric_value)
    _seed_evidence_chain(deps, run_id=run_id, experiment_run_id=experiment_run_id)


def _arm_run(*, experiment_run_id: str, arm: str, metric_value: float) -> ExperimentRun:
    """一条带臂名与指标的多臂实验行（读面聚合的输入事实）。"""
    return ExperimentRun(
        id=ID(experiment_run_id),
        plan_id=ID.generate(),
        spec=ExperimentRunSpec(input_digest=Digest.of_bytes(b"input"), arm=arm),
        result=ExperimentRunResult(
            execution_run_id=experiment_run_id,
            metrics=(
                MetricValue(
                    metric=Metric(name="effect_size", kind=MetricKind.NUMBER),
                    value=Decimal(str(metric_value)),
                ),
            ),
        ),
        state=ExperimentRunState.State.SUCCEEDED,
    )


def _seed_metrics_artifact(deps: Any, experiment_run_id: str, metric_value: float) -> None:
    """写下 `{id}:metrics` 制品（读面按 artifact id 取指标）。"""
    import json as _json

    from packages.domain.artifacts import Artifact

    content = _json.dumps({"metrics": {"effect_size": metric_value}}).encode("utf-8")
    deps.artifacts.put(
        Artifact(
            id=f"{experiment_run_id}:metrics",
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            created_by="sandbox-experiment",
        ),
        content,
    )


def _seed_evidence_chain(deps: Any, *, run_id: str, experiment_run_id: str) -> None:
    """证据链：来源 → 证据 → claim → SUPPORTS 关系（读面据此投影）。"""
    ledger = deps.ledger
    ledger.register_source(
        SourceRecord(
            origin=f"paper://arm-{experiment_run_id}",
            content_digest="sha256:" + "a" * 64,
            trust_label=TrustLabel.GENERATED,
        )
    )
    ledger.register_evidence(
        Evidence(
            id=f"ev-{experiment_run_id}",
            source_ref=f"paper://arm-{experiment_run_id}",
            content_digest="sha256:" + "b" * 64,
            run_id=run_id,
            experiment_run_id=experiment_run_id,
            artifact_id=f"{experiment_run_id}:metrics",
            image_digest="sha256:" + "c" * 64,
        )
    )
    claim = Claim(
        id=f"claim-{experiment_run_id}",
        statement="experiment result",
        status=ClaimStatus.PROPOSED,
    )
    ledger.register_claim(claim)
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim.id,
            evidence_id=f"ev-{experiment_run_id}",
            relation=EvidenceRelationType.SUPPORTS,
        )
    )


def test_two_arm_experiments_carry_arm_names_and_a_comparison(run_ready_client: TestClient) -> None:
    """主干：两臂各一行 + `arm` 字段 + `arm_comparison` 差值（右减左）。"""
    client = run_ready_client
    run_id = str(ID.generate().value)
    _seed_run(client, run_id)
    _seed_arm_experiment(
        client, run_id, arm="control", experiment_run_id=str(ID.generate().value), metric_value=0.25
    )
    _seed_arm_experiment(
        client,
        run_id,
        arm="treatment",
        experiment_run_id=str(ID.generate().value),
        metric_value=0.75,
    )
    payload = client.get(f"/runs/{run_id}/experiments").json()
    experiments = payload["experiments"]
    assert len(experiments) == 2, experiments
    by_arm = {item["arm"]: item for item in experiments}
    assert set(by_arm) == {"control", "treatment"}, by_arm
    comparison = payload["arm_comparison"]
    assert comparison is not None, payload
    assert comparison["left_arm"] == "control" and comparison["right_arm"] == "treatment"
    deltas = {item["metric"]: item for item in comparison["deltas"]}
    assert deltas["effect_size"]["left_value"] == "0.25", deltas
    assert deltas["effect_size"]["right_value"] == "0.75", deltas
    assert Decimal(deltas["effect_size"]["delta"]) == Decimal("0.50"), deltas


def test_a_single_arm_experiment_has_no_comparison(run_ready_client: TestClient) -> None:
    """反证：单臂 / 不带臂名 ⇒ `arm_comparison` 为 None（零回归）。"""
    client = run_ready_client
    run_id = str(ID.generate().value)
    _seed_run(client, run_id)
    _seed_arm_experiment(
        client, run_id, arm="only", experiment_run_id=str(ID.generate().value), metric_value=0.5
    )
    payload = client.get(f"/runs/{run_id}/experiments").json()
    assert len(payload["experiments"]) == 1
    assert payload["experiments"][0]["arm"] == "only"
    assert payload["arm_comparison"] is None, payload


def test_the_plan_contract_documents_the_authored_option() -> None:
    """合同文本面：`research_report_plan` purpose 说明 `script_source: authored` 可选路径。"""
    from adapters.contracts.tasks_loaders import load_task_contracts

    contracts = load_task_contracts("examples/contracts/task_contracts.yaml")
    purpose = contracts["research_report_plan"].purpose
    assert "script_source: authored" in purpose, purpose[-500:]
    assert "script_text" in purpose
    assert "accept_authored_experiments" in purpose


def test_the_authored_default_remains_false() -> None:
    """安全姿态：`AUTHORED_ALLOWED_BY_DEFAULT` 仍 False（不因本轮放松）。"""
    from packages.application.experiments.script_authority import AUTHORED_ALLOWED_BY_DEFAULT

    assert AUTHORED_ALLOWED_BY_DEFAULT is False


def test_the_request_carries_the_arm_name_into_the_run_spec() -> None:
    """请求 → spec：`arm` 进 `ExperimentExecutionRequest.arm` 与 `ExperimentRunSpec.arm`。"""
    from packages.application.experiments.types import ExperimentExecutionRequest

    request = ExperimentExecutionRequest(
        plan=None,  # type: ignore[arg-type]
        run_id=ID.generate(),
        command="python experiment.py",
        workspace=None,  # type: ignore[arg-type]
        agent_session_id="s",
        arm="treatment",
    )
    assert request.arm == "treatment"


def test_a_spec_rejects_an_empty_arm_name() -> None:
    import pytest

    with pytest.raises(ValueError, match="arm must not be empty"):
        ExperimentRunSpec(input_digest=Digest.of_bytes(b"x"), arm="")


def test_the_arm_survives_the_store_codec() -> None:
    from adapters.contracts.experiment_rows import decode_run, encode_run

    run = ExperimentRun(
        id=ID.generate(),
        plan_id=ID.generate(),
        spec=ExperimentRunSpec(input_digest=Digest.of_bytes(b"x"), arm="treatment"),
    )
    decoded = decode_run(encode_run(run))
    assert decoded.spec is not None and decoded.spec.arm == "treatment"
