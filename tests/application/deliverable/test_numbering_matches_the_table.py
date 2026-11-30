"""GOAL-20261130-119 EC-03：提示词的编号集 == 参考表的编号集（同一份输入序列）。

**它补哪一格**：GOAL-118 的 4/15 全部先经历 `report` 首判负「reference [13..19] is never
cited」。根因不是模型不听话，而是**两处看到的东西不同**：参考表从全部 tool evidence 取
条目（19 条），提示词只渲染 `RetrievalContextView` 的前 12 条 ⇒ 13…19 在提示词里根本
不存在。两处都调 `references.numbered_records`，但输入集不同 —— 同源只到函数一级。

判什么：

1. **产品路径首跑**（`with_retrieval_context`，不声明 `retrieval_max_items`）⇒ 19 条全进
   上下文（`WIDE_RETRIEVAL_ITEMS`）；
2. 表侧 `(编号, 标识)` 映射 == 提示词侧映射（逐条相等，不是集合相等）；
3. **反证**：把窗口压回 12（GOAL-118 的形态）⇒ 差集恰是第 13…19 条。
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger
from packages.application.deliverable.references import ReferenceTable, reference_table
from packages.application.run_orchestration.report_facts import tool_evidence
from packages.application.run_orchestration.retrieval_context import (
    DEFAULT_MAX_ITEMS,
    build_retrieval_context,
    with_retrieval_context,
)
from packages.application.run_orchestration.retrieval_prompt import render_retrieval_prompt
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest, Timestamp
from packages.domain.enums import ArtifactState, TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)
from tests.contracts.fixtures import agent_spec, role_definition

#: `retmax=20` 的实测规模（GOAL-118 run-05/06：19 条检索记录）。
_RECORDS = 19
_MARK = re.compile(r"^- \[(\d+)\] (\S+?)(?: \[truncated\])?: ", re.MULTILINE)


def _assets() -> tuple[FakeArtifactStore, FakeEvidenceLedger, str, Evidence]:
    """19 条检索记录 + 一条 RETRIEVED 工具证据（claim→relation 投影走完整条链）。"""
    store, ledger = FakeArtifactStore(), FakeEvidenceLedger()
    run_id, task_id = str(ID.generate().value), str(ID.generate().value)
    articles = [
        {"pmid": str(40000000 + index), "title": f"Record {index}"} for index in range(_RECORDS)
    ]
    content = json.dumps({"articles": articles}, sort_keys=True).encode("utf-8")
    artifact = Artifact(
        id=f"tool-result:{task_id}:literature_read",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        source_refs=[f"run:{run_id}"],
        classification="tool_result",
        state=ArtifactState.VERIFIED,
    )
    store.put(artifact, content)
    origin = f"tool:europe_pmc:{artifact.id}"
    ledger.register_source(
        SourceRecord(
            origin=origin,
            content_digest=str(artifact.digest),
            trust_label=TrustLabel.RETRIEVED,
            access_time=Timestamp.now(),
        )
    )
    evidence = Evidence(
        id=f"evidence:{artifact.id}",
        source_ref=origin,
        content_digest=str(artifact.digest),
        run_id=run_id,
        artifact_id=artifact.id,
    )
    ledger.register_evidence(evidence)
    claim = Claim(
        id=f"claim:{artifact.id}",
        statement="fixture",
        status=ClaimStatus.PROPOSED,
        evidence_relations=[(evidence.id, EvidenceRelationType.SUPPORTS)],
    )
    ledger.register_claim(claim)
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim.id, evidence_id=evidence.id, relation=EvidenceRelationType.SUPPORTS
        )
    )
    return store, ledger, run_id, evidence


def _first_pass_view(store: FakeArtifactStore, ledger: FakeEvidenceLedger, run_id: str) -> Any:
    """产品路径的首跑上下文（不声明 `retrieval_max_items`）。"""
    task = SimpleNamespace(run_id=ID(run_id), id=ID(str(ID.generate().value)), contract=None)
    context = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
    )
    deps = SimpleNamespace(
        retrieval_context=lambda value: build_retrieval_context(store, ledger, value),
        artifacts=store,
        ledger=ledger,
    )
    return with_retrieval_context(deps, task, context).retrieval_context


def _marks(view: Any) -> dict[str, int]:
    return {
        identifier: int(number)
        for number, identifier in _MARK.findall(render_retrieval_prompt(view))
    }


def _table_map(table: ReferenceTable) -> dict[str, int]:
    return {entry.identifier: number for number, entry in enumerate(table.entries, start=1)}


def test_the_first_pass_prompt_carries_every_numbered_reference() -> None:
    """正向：产品路径首跑 ⇒ 19 条全进提示词，表侧与提示词侧的编号映射逐条相等。"""
    store, ledger, run_id, evidence = _assets()

    view = _first_pass_view(store, ledger, run_id)
    prompt_map = _marks(view)
    table_map = _table_map(reference_table(store, tool_evidence((evidence,))))

    assert len(view.entries) == _RECORDS == 19
    assert prompt_map == table_map, (prompt_map, table_map)
    assert sorted(table_map.values()) == list(range(1, _RECORDS + 1))


def test_a_twelve_item_window_hides_exactly_the_numbers_past_twelve() -> None:
    """**反证**：GOAL-118 的 12 条窗口 ⇒ 差集恰是第 13…19 条（判据真的咬得住这个形态）。"""
    store, ledger, run_id, evidence = _assets()

    narrow = build_retrieval_context(store, ledger, run_id, max_items=DEFAULT_MAX_ITEMS)
    narrow_map = _marks(narrow)
    table_map = _table_map(reference_table(store, tool_evidence((evidence,))))

    missing = set(table_map) - set(narrow_map)
    assert [table_map[identifier] for identifier in sorted(missing)] == list(range(13, 20))
    assert sorted(narrow_map.values()) == list(range(1, 13))
