"""GOAL-20261129-118 EC-02/EC-05：L2 重入的**制品谱系**（同一文档的新版，不是两条竞争事实）。

判什么：

- 重入任务的会话制品把 `supersedes` 指向上一次的同名制品（上一版不存在 ⇒ 不挂指针）；
- 报告相取正文时：多版**连成一条链** ⇒ 取尖端（最新一版）；**没有链 / 成环 / 分叉** ⇒
  仍按「无法裁决」点名拒绝（既有守卫一字未改）。
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from adapters.fakes import FakeArtifactStore
from packages.application.deliverable.manuscript import ManuscriptError
from packages.application.run_orchestration.manuscript_assembly import _narrative_artifact_id
from packages.application.run_orchestration.result_handler import (
    RegistrationDeps,
    register_session_result,
)
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from tests.contracts.fixtures import research_task, task_contract

_NAME = "manuscript_narrative"


def _put(
    store: FakeArtifactStore, artifact_id: str, text: str, supersedes: str | None = None
) -> None:
    content = text.encode("utf-8")
    store.put(
        Artifact(
            id=artifact_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            created_by="system:test",
            supersedes=supersedes,
        ),
        content,
    )


def _evidence(*artifact_ids: str) -> tuple[Any, ...]:
    return tuple(SimpleNamespace(artifact_id=item) for item in artifact_ids)


def test_a_chained_revision_resolves_to_the_tip() -> None:
    store = FakeArtifactStore()
    old, new = f"task-1:{_NAME}", f"task-2:{_NAME}"
    _put(store, old, "v1")
    _put(store, new, "v2", supersedes=old)

    assert _narrative_artifact_id(store, _evidence(old, new)) == new


def test_unchained_versions_stay_undecidable() -> None:
    store = FakeArtifactStore()
    old, new = f"task-1:{_NAME}", f"task-2:{_NAME}"
    _put(store, old, "v1")
    _put(store, new, "v2")

    with pytest.raises(ManuscriptError, match="undecidable"):
        _narrative_artifact_id(store, _evidence(old, new))


def test_a_cycle_is_still_refused() -> None:
    store = FakeArtifactStore()
    old, new = f"task-1:{_NAME}", f"task-2:{_NAME}"
    _put(store, old, "v1", supersedes=new)
    _put(store, new, "v2", supersedes=old)

    with pytest.raises(ManuscriptError, match="undecidable"):
        _narrative_artifact_id(store, _evidence(old, new))


def test_reentry_outputs_carry_the_parent_pointer() -> None:
    store = FakeArtifactStore()
    previous_owner = str(ID.generate().value)
    _put(store, f"{previous_owner}:{_NAME}", "v1")
    task = research_task(str(ID.generate().value))
    deps = RegistrationDeps(store=store, agent_id="writer", previous_owner_id=previous_owner)

    register_session_result(deps, task, task_contract(), {_NAME: {"title": "v2"}})

    meta = store.meta(f"{task.id.value}:{_NAME}")
    assert meta is not None
    assert meta.supersedes == f"{previous_owner}:{_NAME}"


def test_a_missing_previous_version_gets_no_pointer() -> None:
    store = FakeArtifactStore()
    task = research_task(str(ID.generate().value))
    deps = RegistrationDeps(
        store=store, agent_id="writer", previous_owner_id=str(ID.generate().value)
    )

    register_session_result(deps, task, task_contract(), {_NAME: {"title": "v2"}})

    meta = store.meta(f"{task.id.value}:{_NAME}")
    assert meta is not None and meta.supersedes is None


def test_response_content_follows_the_chain() -> None:
    from packages.application.deliverable.author_response import RESPONSE_ARTIFACT_NAME
    from packages.application.run_orchestration.manuscript_assembly import (
        response_artifact_content,
    )

    store = FakeArtifactStore()
    old = f"task-1:{RESPONSE_ARTIFACT_NAME}"
    new = f"task-2:{RESPONSE_ARTIFACT_NAME}"
    _put(store, old, '{"responses": "v1"}')
    _put(store, new, '{"responses": "v2"}', supersedes=old)

    assert response_artifact_content(store, _evidence(old, new)) == '{"responses": "v2"}'


def test_unchained_response_versions_are_refused() -> None:
    from packages.application.deliverable.author_response import (
        RESPONSE_ARTIFACT_NAME,
        ResponseError,
    )
    from packages.application.run_orchestration.manuscript_assembly import (
        response_artifact_content,
    )

    store = FakeArtifactStore()
    old = f"task-1:{RESPONSE_ARTIFACT_NAME}"
    new = f"task-2:{RESPONSE_ARTIFACT_NAME}"
    _put(store, old, '{"responses": "v1"}')
    _put(store, new, '{"responses": "v2"}')

    with pytest.raises(ResponseError, match="exactly one"):
        response_artifact_content(store, _evidence(old, new))


def test_submission_content_follows_the_chain() -> None:
    from packages.application.run_orchestration.submission_assembly import (
        _submission_artifact_content,
    )
    from packages.application.run_orchestration.submission_renderers import (
        SUBMISSION_ARTIFACT_NAME,
    )

    store = FakeArtifactStore()
    old = f"task-1:{SUBMISSION_ARTIFACT_NAME}"
    new = f"task-2:{SUBMISSION_ARTIFACT_NAME}"
    _put(store, old, "package v1")
    _put(store, new, "package v2", supersedes=old)

    assert _submission_artifact_content(store, _evidence(old, new)) == "package v2"


class _Workflow:
    def __init__(self, identities: list[tuple[str, str]]) -> None:
        self._identities = [
            SimpleNamespace(task_id=task_id, idempotency_key=key) for task_id, key in identities
        ]

    def task_identities(self, run_id: str) -> tuple[Any, ...]:
        return tuple(self._identities)


def test_a_cross_phase_reader_uses_the_latest_iteration_of_the_producer() -> None:
    from dataclasses import replace

    from packages.application.run_orchestration.cross_phase_inputs import producer_task_id

    run_id = ID.generate()
    task = replace(research_task(), run_id=run_id)
    prefix = f"{run_id.value}:manuscript:"
    workflow = _Workflow([
        (str(ID.generate().value), prefix + "writer"),
        (str(ID.generate().value), prefix + "writer@2"),
    ])

    resolved = producer_task_id(workflow, task, "manuscript")  # type: ignore[arg-type]

    assert workflow.task_identities(run_id.value)[-1].task_id == resolved


def test_two_unsuffixed_producers_stay_ambiguous() -> None:
    from dataclasses import replace

    import pytest

    from packages.application.run_orchestration.cross_phase_inputs import producer_task_id

    run_id = ID.generate()
    task = replace(research_task(), run_id=run_id)
    prefix = f"{run_id.value}:manuscript:"
    workflow = _Workflow([
        (str(ID.generate().value), prefix + "writer"),
        (str(ID.generate().value), prefix + "writer"),
    ])

    with pytest.raises(Exception, match="ambiguous"):
        producer_task_id(workflow, task, "manuscript")  # type: ignore[arg-type]


def test_versioned_registration_accepts_two_versions_without_conflict() -> None:
    from adapters.fakes import FakeEvidenceLedger
    from packages.application.run_orchestration.artifact_lineage import (
        versioned_evidence_id,
        versioned_origin,
    )
    from packages.domain.core import Digest, Timestamp
    from packages.domain.enums import TrustLabel
    from packages.domain.evidence import Evidence, SourceRecord

    ledger = FakeEvidenceLedger()
    run_id = str(ID.generate().value)
    artifact_id = f"{run_id}:research_report.md"
    digests = [Digest.of_bytes(b"v1"), Digest.of_bytes(b"v2")]
    origins: list[str] = []
    for digest in digests + [digests[0]]:  # 再来一次同版本 ⇒ 幂等
        origin = versioned_origin("report", run_id, "research_report.md", digest)
        origins.append(origin)
        ledger.register_source(
            SourceRecord(
                origin=origin,
                content_digest=str(digest),
                trust_label=TrustLabel.GENERATED,
                access_time=Timestamp.now(),
                parser_version="test",
            )
        )
        ledger.register_evidence(
            Evidence(
                id=versioned_evidence_id(artifact_id, digest),
                source_ref=origin,
                content_digest=str(digest),
                run_id=run_id,
                artifact_id=artifact_id,
            )
        )

    assert len(set(origins)) == 2, origins
    assert all(ledger.has_source(origin) for origin in origins)
