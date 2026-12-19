"""GOAL-20261218-130 EC-07：跨 run `data_artifact`（同 program 上一轮 run 制品）。

`experiment_design.data_artifact` 此前只接**本 run** 已落库制品（GOAL-20261215-127 `W-7`）。
本轮允许引用**同一 program 上一轮 run** 的已落库制品，形态 `prior_run_id:artifact_id`
（或同一 run 上的制品后缀），执行前 digest 校验 + 跨 run 归属点名：

1. **同 program 上一轮**：解析得到制品、重算 digest 与声明比对；结果进
   `ExperimentRunSpec.input_digest`（经既有 `data_digest` 通路，不改）。
2. **他 program ⇒ 点名拒**：引用的 run 不在同 program ⇒ `ExperimentDesignUnreadableError`。
3. **未知 / 坏 digest ⇒ 点名拒**：未知制品、digest 不匹配逐一命名。
4. **无声明零回归**：缺键 ⇒ `None`，既有本 run 路径逐字不变（含 `prior_run_id` 是
   artifact id 前缀时不被误判为跨 run）。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.evidence_ledger import FakeEvidenceLedger
from packages.application.experiments.design_data import (
    DATA_ARTIFACT_KEY,
    ResolvedExperimentData,
    resolve_experiment_data,
)
from packages.application.experiments.design_from_plan import (
    DESIGN_KEY,
    ExperimentDesignUnreadableError,
)
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest, Timestamp
from packages.domain.enums import ArtifactState
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
)
from packages.domain.run import ResearchRun

_CURRENT = "33333333-3333-4333-8333-333333333333"
_PRIOR = "22222222-2222-4222-8222-222222222222"
_OTHER = "44444444-4444-4444-8444-444444444444"
_OTHER_RUN = "55555555-5555-4555-8555-555555555555"
_TASK = "11111111-1111-4111-8111-111111111111"
_DATA_ID = f"{_TASK}:dataset.csv"
_DATA_BYTES = b"group,value\ncontrol,10.0\ntreatment,12.0\n"


class _Runs:
    def __init__(self, runs: tuple[ResearchRun, ...]) -> None:
        self._runs = {run.id.value: run for run in runs}

    def get_run(self, run_id: str) -> ResearchRun:
        if run_id not in self._runs:
            raise KeyError(run_id)
        return self._runs[run_id]

    def for_program(self, program_id: str) -> tuple[ResearchRun, ...]:
        return tuple(
            sorted(
                (run for run in self._runs.values() if run.program_id == program_id),
                key=lambda run: run.program_index or 0,
            )
        )


def _run(run_id: str, *, program_id: str | None, index: int | None = None) -> ResearchRun:
    return ResearchRun(
        id=ID(run_id),
        project_id="project",
        protocol_id="p",
        program_id=program_id,
        program_index=index,
    )


def _put(store: FakeArtifactStore, artifact_id: str, content: bytes) -> None:
    store.put(
        Artifact(
            id=artifact_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="text/csv",
            source_refs=[f"task:{_TASK}"],
            classification="execution_result",
        ),
        content,
    )
    store.mark(artifact_id, ArtifactState.VERIFIED)


def _register(ledger: FakeEvidenceLedger, *, run_id: str, artifact_id: str, tag: str) -> None:
    evidence = Evidence(
        id=f"evidence:{tag}",
        source_ref=f"tool:{artifact_id}",
        content_digest="0" * 64,
        extracted_by="agent:research_director",
        captured_at=Timestamp.now(),
        artifact_id=artifact_id,
        run_id=run_id,
    )
    claim = Claim(
        id=f"claim:{tag}",
        statement=f"artifact {artifact_id}",
        status=ClaimStatus.PROPOSED,
        author="agent:research_director",
    )
    ledger.register_evidence(evidence)
    ledger.register_claim(claim)
    ledger.attach_relation(
        EvidenceRelation(
            claim_id=claim.id,
            evidence_id=evidence.id,
            relation=EvidenceRelationType.SUPPORTS,
        )
    )


def _seed(
    *,
    prior_program: str | None = "program",
    current_program: str | None = "program",
    artifact_id: str = _DATA_ID,
    content: bytes = _DATA_BYTES,
) -> tuple[FakeArtifactStore, FakeEvidenceLedger, _Runs]:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    _put(store, artifact_id, content)
    _register(ledger, run_id=_PRIOR, artifact_id=artifact_id, tag="data")
    runs = _Runs((
        _run(_PRIOR, program_id=prior_program, index=1),
        _run(_CURRENT, program_id=current_program, index=2),
    ))
    return store, ledger, runs


def _resolve(
    store: FakeArtifactStore,
    ledger: FakeEvidenceLedger,
    runs: _Runs | None,
    declared: object,
) -> ResolvedExperimentData | None:
    design = {DESIGN_KEY: {"arms": {"control": {}}, DATA_ARTIFACT_KEY: declared}}
    return resolve_experiment_data(
        store,
        ledger,
        run_id=_CURRENT,
        design=design[DESIGN_KEY],
        where="test-plan",
        runs=runs,
    )


class TestCrossRunDataArtifactFromTheSameProgram:
    def test_a_prior_runs_artifact_resolves_with_digest_verification(self) -> None:
        store, ledger, runs = _seed()
        found = _resolve(store, ledger, runs, f"{_PRIOR}:{_DATA_ID}")
        assert found is not None
        assert found.artifact_id == _DATA_ID
        assert found.content == _DATA_BYTES
        assert found.digest == str(Digest.of_bytes(_DATA_BYTES))

    def test_a_prior_run_suffix_resolves_within_that_runs_view(self) -> None:
        store, ledger, runs = _seed()
        found = _resolve(store, ledger, runs, f"{_PRIOR}:dataset.csv")
        assert found is not None and found.artifact_id == _DATA_ID

    def test_an_artifact_from_another_program_is_refused_by_name(self) -> None:
        store, ledger, runs = _seed(prior_program="other-program")
        with pytest.raises(ExperimentDesignUnreadableError, match="not an earlier run of program"):
            _resolve(store, ledger, runs, f"{_PRIOR}:{_DATA_ID}")

    def test_a_bad_digest_is_refused_by_name(self) -> None:
        store, ledger, runs = _seed()
        meta = store.meta(_DATA_ID)
        assert meta is not None
        store._metadata[_DATA_ID] = replace(meta, digest=Digest.of_bytes(b"different"))  # noqa: SLF001
        with pytest.raises(ExperimentDesignUnreadableError, match="digest verification"):
            _resolve(store, ledger, runs, f"{_PRIOR}:{_DATA_ID}")

    def test_an_unknown_prior_artifact_is_refused_by_name(self) -> None:
        store, ledger, runs = _seed()
        with pytest.raises(ExperimentDesignUnreadableError, match="unknown"):
            _resolve(store, ledger, runs, f"{_PRIOR}:no-such.csv")

    def test_without_a_run_store_the_cross_run_form_is_not_recognized(self) -> None:
        """无 run 读面 ⇒ 不把 `run:artifact` 当跨 run：按本 run 口径点名 unknown（不静默）。"""
        store, ledger, _runs = _seed()
        with pytest.raises(ExperimentDesignUnreadableError, match="unknown"):
            _resolve(store, ledger, None, f"{_PRIOR}:{_DATA_ID}")

    def test_a_non_run_prefix_still_uses_the_same_run_path(self) -> None:
        """零回归：`task-id:dataset.csv` 的 `task-id` 不是已知 run ⇒ 走本 run 路径。"""
        store = FakeArtifactStore()
        ledger = FakeEvidenceLedger()
        _put(store, _DATA_ID, _DATA_BYTES)
        _register(ledger, run_id=_CURRENT, artifact_id=_DATA_ID, tag="data-current")
        runs = _Runs((
            _run(_PRIOR, program_id="program", index=1),
            _run(_CURRENT, program_id="program", index=2),
        ))
        found = _resolve(store, ledger, runs, _DATA_ID)
        assert found is not None and found.artifact_id == _DATA_ID

    def test_no_declaration_returns_none(self) -> None:
        store, ledger, runs = _seed()
        block: dict[str, object] = {"arms": {"control": {}}}
        assert (
            resolve_experiment_data(
                store, ledger, run_id=_CURRENT, design=block, where="t", runs=runs
            )
            is None
        )
