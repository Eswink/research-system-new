"""GOAL-20261222-132 EC-07：run-chain 刚取回、会话还没开始时的同任务上下文刷新。

为什么需要（2026-12-23 旗舰链 live run 实测）：`retrieval` 相的检索由运行链在 spec 装配
之后、会话开始之前执行；工具证据已登记为 Evidence + `RETRIEVED` 来源，但 claim relation
要到会话结果注册时才挂。`build_retrieval_context` 只经 claim relation 读证据 ⇒ 该相
会话拿到空上下文与空提示词 ⇒ 模型回「没有 RETRIEVED RECORDS」⇒ W-14 判负。

判什么（每条独立取证）：

1. `extra_evidence` 被接纳的条件逐条成立：同 run、`tool-result:` 前缀、来源 `RETRIEVED`；
   任一条不满足都不进（不绕开性质判据）；
2. `with_in_task_retrieval` 只对 `retrieval_report_from_the_run_chain` 生效；其它合约
   原样返回（零回归）；
3. `refresh_task_context` 对非会话任务/无证据任务原样返回，对声明合约返回替换后的
   上下文（上下文对象与 spec 一起换，原对象不变）。
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger
from packages.application.run_orchestration.in_task_retrieval import (
    IN_TASK_RETRIEVAL_CONTRACTS,
    refresh_task_context,
    with_in_task_retrieval,
)
from packages.application.run_orchestration.phase_deps import TaskContext
from packages.application.run_orchestration.retrieval_context import build_retrieval_context
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import AcceptanceCriterionType, ArtifactState, TrustLabel
from packages.domain.evidence import Evidence, SourceRecord
from packages.domain.tasks import AcceptanceCriterion, TaskContract
from tests.contracts.fixtures import agent_spec, role_definition

_RUN_ID = "6f1c2a9e-0b4d-4c8e-9a11-2b3c4d5e6f70"
_TASK_ID = "7a2b3c4d-5e6f-4a5b-9c0d-1e2f3a4b5c61"
_CONTRACT_ID = "retrieval_report_from_the_run_chain"


def _assets(
    *, trust: TrustLabel = TrustLabel.RETRIEVED, run_id: str = _RUN_ID
) -> tuple[FakeArtifactStore, FakeEvidenceLedger, Evidence]:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    artifact_id = f"tool-result:{_TASK_ID}:literature_read:39284801:literature_read"
    payload = {"articles": [{"pmid": "39284801", "title": "A retrieved paper"}]}
    content = json.dumps(payload, sort_keys=True).encode("utf-8")
    artifact = Artifact(
        id=artifact_id,
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        created_by="tool:literature_read",
    )
    store.put(artifact, content)
    store.mark(artifact_id, ArtifactState.VERIFIED)
    origin = f"tool:literature_read:{_TASK_ID}"
    ledger.register_source(
        SourceRecord(
            origin=origin,
            content_digest=str(artifact.digest),
            trust_label=trust,
            access_time=Timestamp.now(),
        )
    )
    evidence = Evidence(
        id=f"evidence:{artifact_id}",
        source_ref=origin,
        content_digest=str(artifact.digest),
        run_id=run_id,
        artifact_id=artifact_id,
    )
    ledger.register_evidence(evidence)
    return store, ledger, evidence


def _context() -> Any:
    from packages.application.run_orchestration.task_executor import SessionSpecContext

    return SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id="retrieval",
    )


def _task(run_id: str = _RUN_ID) -> Any:
    return SimpleNamespace(run_id=SimpleNamespace(value=run_id), id=SimpleNamespace(value=_TASK_ID))


def test_extra_evidence_from_the_same_run_enters_the_context() -> None:
    store, ledger, evidence = _assets()
    view = build_retrieval_context(store, ledger, _RUN_ID, extra_evidence=(evidence,))
    assert [entry.identifier for entry in view.entries] == ["39284801"]


def test_extra_evidence_of_another_run_is_rejected() -> None:
    store, ledger, evidence = _assets(run_id="run-other-0002")
    view = build_retrieval_context(store, ledger, _RUN_ID, extra_evidence=(evidence,))
    assert view.entries == ()


def test_extra_evidence_with_generated_trust_is_rejected() -> None:
    store, ledger, evidence = _assets(trust=TrustLabel.GENERATED)
    view = build_retrieval_context(store, ledger, _RUN_ID, extra_evidence=(evidence,))
    assert view.entries == ()


def test_extra_evidence_with_non_tool_result_artifact_is_rejected() -> None:
    store, ledger, evidence = _assets()
    from dataclasses import replace

    renamed = replace(evidence, artifact_id=f"answer:{_TASK_ID}:retrieval_report")
    view = build_retrieval_context(store, ledger, _RUN_ID, extra_evidence=(renamed,))
    assert view.entries == ()


def test_only_the_declared_contract_gets_the_in_task_refresh() -> None:
    store, ledger, evidence = _assets()
    deps = SimpleNamespace(
        retrieval_context=lambda value: build_retrieval_context(store, ledger, value),
        artifacts=store,
        ledger=ledger,
    )
    base = _context()
    other = with_in_task_retrieval(
        deps, _task(), base, contract_id="research_report_plan", evidences=(evidence,)
    )
    assert other is base, "其它合约必须逐字节不变"
    assert _CONTRACT_ID in IN_TASK_RETRIEVAL_CONTRACTS
    refreshed = with_in_task_retrieval(
        deps, _task(), base, contract_id=_CONTRACT_ID, evidences=(evidence,)
    )
    assert refreshed is not base
    assert [entry.identifier for entry in refreshed.retrieval_context.entries] == ["39284801"]


def test_refresh_task_context_skips_non_session_and_no_evidence() -> None:
    store, ledger, evidence = _assets()
    deps = SimpleNamespace(
        retrieval_context=lambda value: build_retrieval_context(store, ledger, value),
        artifacts=store,
        ledger=ledger,
    )
    from packages.domain.core import ID

    task = SimpleNamespace(run_id=ID(_RUN_ID), id=ID(_TASK_ID))
    contract = TaskContract(
        id=_CONTRACT_ID,
        version="1.0.0",
        purpose="p",
        acceptance_criteria=[
            AcceptanceCriterion(type=AcceptanceCriterionType.ARTIFACT_EXISTS, artifact="x")
        ],
    )
    tctx = SimpleNamespace(contract=contract, spec_context=_context())
    assert refresh_task_context(deps, task, tctx, ()) is tctx
    from dataclasses import replace

    non_session = replace(contract, report=object())  # type: ignore[arg-type]
    assert (
        refresh_task_context(
            deps, task, SimpleNamespace(contract=non_session, spec_context=_context()), (evidence,)
        ).spec_context.retrieval_context
        is None
    )


def test_refresh_task_context_replaces_the_context_for_the_declared_contract() -> None:
    store, ledger, evidence = _assets()
    deps = SimpleNamespace(
        retrieval_context=lambda value: build_retrieval_context(store, ledger, value),
        artifacts=store,
        ledger=ledger,
    )
    from packages.domain.core import ID

    task = SimpleNamespace(run_id=ID(_RUN_ID), id=ID(_TASK_ID))
    contract = TaskContract(
        id=_CONTRACT_ID,
        version="1.0.0",
        purpose="p",
        acceptance_criteria=[
            AcceptanceCriterion(type=AcceptanceCriterionType.ARTIFACT_EXISTS, artifact="x")
        ],
    )
    tctx = TaskContext(task=task, contract=contract, spec_context=_context(), ctx=SimpleNamespace())  # type: ignore[arg-type]
    refreshed = refresh_task_context(deps, task, tctx, (evidence,))
    assert refreshed.spec_context.retrieval_context is not None
    assert [entry.identifier for entry in refreshed.spec_context.retrieval_context.entries] == [
        "39284801"
    ]
    assert tctx.spec_context.retrieval_context is None
