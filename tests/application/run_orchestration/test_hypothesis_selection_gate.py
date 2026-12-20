"""GOAL-20261220-131 EC-03：多候选 idea 选择门（确定性装配 + 选择门 + 深度分析相）。

判什么（每条带反证臂）：

1. **三簇制品 → `HypothesisSet`**：`hypothesis_candidates` / `hypothesis_scores` /
   `hypothesis_selection` 三块制品经 `assemble_hypothesis_set` 落成域实体（N≥8、排序
   1…N 排列、恰一 selected、每候选含 `evidence:` 链接）；候选不足 8 条 ⇒ 点名失败；
2. **选择门 context**：`gate_context` 是 JSON（候选列表 + 默认 selected）；
   `candidate_ids` 可由它读回；用户裁决 `reset_selection` 改 selected ⇒ 保留全部候选，
   未知 id ⇒ 点名拒绝（API 层 422）；
3. **深度分析视图**：`selection_gate_deep_analysis_view` 含选中候选与秩序列（未被选的
   仍在）；深度分析相（`hypothesis_deep_analysis` 合约）挂在协议 `select` 之后；
4. **无 store 点名**：`execute_hypothesis_selection` 在无 `HypothesisStore` 时点名失败
   （不伪装落库）；
5. **缺省零回归**：未声明 `hypothesis_selection` / `hypothesis_deep_analysis` 的协议与
   合约行为逐字不变；现有 `HypothesisStore` 往返与域不变判据不动。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.sqlite.hypothesis_store import SqliteHypothesisStore
from packages.application.run_orchestration.hypothesis_gate import (
    CANDIDATES_ARTIFACT,
    SCORES_ARTIFACT,
    SELECTION_ARTIFACT,
    HypothesisAssemblyError,
    assemble_hypothesis_set,
    candidate_ids,
    gate_context,
    reset_selection,
)
from packages.application.run_orchestration.hypothesis_selection import (
    execute_hypothesis_selection,
    selection_gate_deep_analysis_view,
)
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.hypotheses import MIN_CANDIDATES, HypothesisSet
from packages.domain.tasks import ResearchTask

_RUN = "11111111-1111-4111-8111-111111111111"


def _put(store: FakeArtifactStore, name: str, text: str) -> None:
    content = text.encode("utf-8")
    store.put(
        Artifact(
            id=f"task-{name}:{name}",
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            source_refs=[f"run:{_RUN}", "task:task-1"],
        ),
        content,
    )


def _candidates_json(count: int = 8) -> str:
    items = [
        {
            "id": f"h{index}",
            "statement": f"candidate claim {index}",
            "evidence_refs": [f"evidence:e-{index}"],
        }
        for index in range(1, count + 1)
    ]
    return (
        "```json\n" + json.dumps({"hypothesis_candidates": items}, ensure_ascii=False) + "\n```\n"
    )


def _scores_json(count: int = 8) -> str:
    items = [
        {"id": f"h{index}", "rank": count - index + 1, "rationale": f"rank {index}"}
        for index in range(1, count + 1)
    ]
    return "```json\n" + json.dumps({"hypothesis_scores": items}, ensure_ascii=False) + "\n```\n"


def _selection_json(selected_id: str = "h3") -> str:
    payload = {
        "hypothesis_selection": {
            "selected_id": selected_id,
            "rationale": "the strongest mechanism",
        }
    }
    return "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```\n"


_TASK_ID = "22222222-2222-4222-8222-222222222222"


def _task() -> ResearchTask:
    return ResearchTask(id=ID(_TASK_ID), run_id=ID(_RUN), contract_id="hypothesis_selection")


def _fixture_store(count: int = 8) -> FakeArtifactStore:
    artifacts = FakeArtifactStore()
    _put(artifacts, CANDIDATES_ARTIFACT, _candidates_json(count))
    _put(artifacts, SCORES_ARTIFACT, _scores_json(count))
    _put(artifacts, SELECTION_ARTIFACT, _selection_json())
    return artifacts


@dataclass
class _Ledger:
    ids: tuple[str, ...]
    registered: list[object] | None = None

    def for_run(self, run_id: str) -> tuple[SimpleNamespace, ...]:
        del run_id
        return tuple(SimpleNamespace(id=item) for item in self.ids)

    def register_source(self, source: object) -> None:
        self.registered = (self.registered or []) + [source]

    def register_evidence(self, evidence: object) -> None:
        self.registered = (self.registered or []) + [evidence]

    def register_claim(self, claim: object) -> None:
        self.registered = (self.registered or []) + [claim]

    def attach_relation(self, relation: object) -> None:
        self.registered = (self.registered or []) + [relation]


def _ledger(count: int = 8) -> _Ledger:
    return _Ledger(tuple(f"evidence:e-{index}" for index in range(1, count + 1)))


def test_assembly_builds_a_domain_hypothesis_set_from_the_three_artifacts() -> None:
    admission = assemble_hypothesis_set(
        _fixture_store(), _ledger(), task=_task(), project_id="example-project"
    )
    chosen: HypothesisSet = admission.hypothesis_set
    assert len(chosen.candidates) == MIN_CANDIDATES
    assert [item.rank for item in chosen.ranked] == list(range(1, MIN_CANDIDATES + 1))
    assert chosen.selected_candidate.id == "h3"
    assert all(item.evidence_refs for item in chosen.candidates)
    assert chosen.digest is not None
    ids = candidate_ids(admission.gate_context)
    assert "h3" in ids and "h1" in ids
    assert admission.selected_id == "h3"


def test_fewer_than_eight_candidates_is_refused_by_name() -> None:
    with pytest.raises(HypothesisAssemblyError) as error:
        assemble_hypothesis_set(
            _fixture_store(count=7), _ledger(7), task=_task(), project_id="example-project"
        )
    assert "at least 8" in str(error.value)


def test_reset_selection_moves_the_pick_and_keeps_every_candidate() -> None:
    admission = assemble_hypothesis_set(
        _fixture_store(), _ledger(), task=_task(), project_id="example-project"
    )
    changed = reset_selection(admission.hypothesis_set, "h5", "user picked this one")
    assert changed.selected_candidate.id == "h5"
    assert len(changed.candidates) == len(admission.hypothesis_set.candidates)
    assert changed.selection_rationale == "user picked this one"
    with pytest.raises(HypothesisAssemblyError, match="unknown candidate id"):
        reset_selection(admission.hypothesis_set, "nope")


def test_gate_context_carries_the_candidate_list_for_the_approval() -> None:
    admission = assemble_hypothesis_set(
        _fixture_store(), _ledger(), task=_task(), project_id="example-project"
    )
    parsed = json.loads(gate_context(admission.hypothesis_set))
    assert parsed["kind"] == "hypothesis-selection"
    assert parsed["selected_id"] == "h3"
    ids = [item["id"] for item in parsed["candidates"]]
    assert ids[:3] == ["h8", "h7", "h6"], ids
    assert all(item["evidence_refs"] for item in parsed["candidates"])


def test_the_deep_analysis_view_names_the_selected_and_the_ranked_alternatives() -> None:
    admission = assemble_hypothesis_set(
        _fixture_store(), _ledger(), task=_task(), project_id="example-project"
    )
    text = selection_gate_deep_analysis_view(admission.hypothesis_set)
    assert "SELECTED HYPOTHESIS" in text
    assert "h3" in text
    assert "ranked alternatives" in text
    assert "h1" in text


def test_the_selection_task_saves_the_set_and_registers_the_gate() -> None:
    store = SqliteHypothesisStore(":memory:")
    artifacts = _fixture_store()
    registered: list[object] = []

    class _Approvals:
        def register(self, spec: object) -> None:
            registered.append(spec)

    deps = SimpleNamespace(
        artifacts=artifacts,
        ledger=_ledger(),
        hypothesis_store=store,
        approvals=_Approvals(),
    )
    spec_context = SimpleNamespace(run=SimpleNamespace(project_id="example-project"))
    result = execute_hypothesis_selection(deps, _task(), object(), spec_context)
    assert result.outcome == "SUCCEEDED", result.message
    landed = store.for_run(_RUN)
    assert len(landed) == 1 and landed[0].selected_candidate.id == "h3"
    assert len(registered) == 1
    gate = registered[0]
    assert getattr(gate, "action", "").startswith("hypothesis-select:")


def test_without_a_hypothesis_store_the_selection_task_fails_by_name() -> None:
    deps = SimpleNamespace(
        artifacts=_fixture_store(), ledger=_ledger(), hypothesis_store=None, approvals=None
    )
    spec_context = SimpleNamespace(run=SimpleNamespace(project_id="example-project"))
    result = execute_hypothesis_selection(deps, _task(), object(), spec_context)
    assert result.outcome == "FAILED"
    assert "no hypothesis store is wired" in result.message


def test_the_protocol_declares_the_deep_analysis_phase_after_select() -> None:
    import yaml

    raw = yaml.safe_load(
        Path("examples/protocols/hypothesis_ideation_v1.yaml").read_text(encoding="utf-8")
    )
    ids = [phase["id"] for phase in raw["phases"]]
    assert ids[:3] == ["ideate", "score", "select"]
    assert ids[3:] == ["deep_analysis"]
    deep = raw["phases"][3]
    assert deep["task_contract"] == "hypothesis_deep_analysis"
    assert deep["depends_on"] == ["select"]
    assert "select:hypothesis_selection" in deep["inputs"]


def test_the_deep_analysis_contract_requests_the_selected_candidate_block() -> None:
    import yaml

    contracts = yaml.safe_load(
        Path("examples/contracts/task_contracts.yaml").read_text(encoding="utf-8")
    )["task_contracts"]
    assert "hypothesis_deep_analysis" in contracts
    purpose = str(contracts["hypothesis_deep_analysis"]["purpose"])
    assert "deep_analysis" in purpose
    selection = contracts["hypothesis_selection"]
    assert selection.get("hypothesis_selection") == {"timeout_seconds": 60}
