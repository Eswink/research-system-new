"""GOAL-20261215-127 EC-06：**实验真数据面**（`experiment_design.data_artifact`）。

**它补哪一格**：白名单脚本自备固定 seed 数据（`analysis_group_comparison._observations()`），
`experiment_design` 没有数据制品声明 ⇒ 实验与「真实数据」无关。本文件钉四件事：

1. **解析与校验**：设计块 `data_artifact`（artifact id 或本 run 制品后缀）在**本 run 的
   可读制品**里按后缀匹配恰好一条，读取字节并**重算 digest** 与制品声明比对；
2. **拒绝点名**：未知 / 他 run / 歧义 / digest 不匹配 ⇒ `ExperimentDesignUnreadableError`
   点名（不回落成「无数据」）；
3. **执行面**：请求 `data_digest` 进 `ExperimentRunSpec.input_digest`；数据字节写进沙箱
   工作区 `data/<filename>`；容器环境带 `EXPERIMENT_PARAM_DATA_PATH=/workspace/data/…`；
4. **零回归**：无 `data_artifact` ⇒ 请求环境与既有逐字相同、`input_digest` 逐字不变。

**分析脚本数据面**由容器镜像判据（真 docker、不在此文件）与脚本行为覆盖；本文件判
**不跑容器**的那一层（确定性、零出网、零模型）。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

import services.api.experiment_support as experiment_support
from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.fakes.evidence_ledger import FakeEvidenceLedger
from packages.application.experiments.design_data import (
    DATA_ARTIFACT_KEY,
    DATA_PATH_ENV,
    plan_data_artifact,
    resolve_experiment_data,
    safe_data_filename,
)
from packages.application.experiments.design_from_plan import (
    DESIGN_KEY,
    ExperimentDesignUnreadableError,
)
from packages.domain.artifacts import Artifact
from packages.domain.core import Digest, Timestamp
from packages.domain.enums import ArtifactState
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
)

_TASK = "11111111-1111-4111-8111-111111111111"
_RUN = "33333333-3333-4333-8333-333333333333"
_OTHER_RUN = "44444444-4444-4444-8444-444444444444"
_DATA_ID = "task-data:dataset.csv"
_OTHER_ID = "task-other:dataset.csv"
_DATA_BYTES = b"group,value\ncontrol,10.0\ntreatment,12.0\n"


def _put(store: FakeArtifactStore, artifact_id: str, content: bytes) -> str:
    store.put(
        Artifact(
            id=artifact_id,
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="text/csv",
            storage_uri=None,
            created_by="agent:research_director",
            source_refs=[f"task:{_TASK}"],
            classification="execution_result",
        ),
        content,
    )
    store.mark(artifact_id, ArtifactState.VERIFIED)
    return artifact_id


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


def _design(data_artifact: object) -> dict[str, object]:
    return {DESIGN_KEY: {"arms": {"control": {}}, DATA_ARTIFACT_KEY: data_artifact}}


def _seed(
    *,
    run_id: str = _RUN,
    artifact_id: str = _DATA_ID,
    content: bytes = _DATA_BYTES,
) -> tuple[FakeArtifactStore, FakeEvidenceLedger]:
    store = FakeArtifactStore()
    ledger = FakeEvidenceLedger()
    _put(store, artifact_id, content)
    _register(ledger, run_id=run_id, artifact_id=artifact_id, tag="data")
    return store, ledger


def _resolve(store: FakeArtifactStore, ledger: FakeEvidenceLedger, design: object) -> Any:
    block = design[DESIGN_KEY] if isinstance(design, dict) else design
    return resolve_experiment_data(store, ledger, run_id=_RUN, design=block, where="test-plan")


class TestTheDataArtifactIsResolvedAndVerified:
    def test_an_exact_artifact_id_resolves_with_its_content_and_digest(self) -> None:
        store, ledger = _seed()
        found = _resolve(store, ledger, _design(_DATA_ID))
        assert found is not None
        assert found.artifact_id == _DATA_ID
        assert found.content == _DATA_BYTES
        assert found.digest == str(Digest.of_bytes(_DATA_BYTES))
        assert found.filename == "dataset.csv"

    def test_a_run_artifact_suffix_matches_exactly_one(self) -> None:
        """声明后缀（如 `dataset.csv`）⇒ 在**本 run** 可读制品里匹配恰好一条。"""
        store, ledger = _seed()
        found = _resolve(store, ledger, _design("dataset.csv"))
        assert found is not None and found.artifact_id == _DATA_ID

    def test_no_data_artifact_declaration_returns_none(self) -> None:
        """零回归：缺键 ⇒ `None`（请求与脚本行为逐字不变）。"""
        store, ledger = _seed()
        assert _resolve(store, ledger, {DESIGN_KEY: {"arms": {"control": {}}}}) is None

    def test_safe_filename_strips_path_characters(self) -> None:
        assert safe_data_filename("task:dataset.csv") == "dataset.csv"
        assert "/" not in safe_data_filename("task:a/b.csv")
        assert safe_data_filename("task:") == "dataset"
        assert safe_data_filename("task:") == "dataset"


class TestUnknownOrForeignOrTamperedDataIsRefusedByName:
    def test_an_unknown_artifact_is_named(self) -> None:
        store, ledger = _seed()
        with pytest.raises(ExperimentDesignUnreadableError, match="unknown"):
            _resolve(store, ledger, _design("no-such-suffix"))

    def test_an_artifact_from_another_run_is_named(self) -> None:
        """他 run 的制品**不**在本 run 的视角里 ⇒ 点名拒绝（跨 run 不认）。"""
        store, ledger = _seed(run_id=_OTHER_RUN, artifact_id=_OTHER_ID)
        with pytest.raises(ExperimentDesignUnreadableError, match="not registered for run"):
            _resolve(store, ledger, _design(_OTHER_ID))

    def test_a_digest_mismatch_is_named(self) -> None:
        """制品字节被篡改（与声明 digest 不一致）⇒ 点名拒绝。"""
        store, ledger = _seed()
        meta = store.meta(_DATA_ID)
        assert meta is not None
        store._metadata[_DATA_ID] = replace(meta, digest=Digest.of_bytes(b"different"))  # noqa: SLF001
        with pytest.raises(ExperimentDesignUnreadableError, match="digest verification"):
            _resolve(store, ledger, _design(_DATA_ID))

    def test_an_empty_declaration_is_refused(self) -> None:
        store, ledger = _seed()
        with pytest.raises(ExperimentDesignUnreadableError, match="non-empty string"):
            _resolve(store, ledger, _design("  "))

    def test_ambiguous_suffix_matches_are_named(self) -> None:
        store, ledger = _seed()
        second = "task-two:dataset.csv"
        _put(store, second, _DATA_BYTES)
        _register(ledger, run_id=_RUN, artifact_id=second, tag="data-two")
        with pytest.raises(ExperimentDesignUnreadableError, match="ambiguous"):
            _resolve(store, ledger, _design("dataset.csv"))


class TestTheRequestAndSandboxCarryTheData:
    def _plan_assembly_with_data(self, payload: object, task_run_id: str) -> Any:
        from tests.application.test_experiment_script_comes_from_the_plan import (
            _plan_assembly as base_plan_assembly,
        )

        assembly = base_plan_assembly(payload)
        ledger = assembly.ledger
        assert ledger is not None
        _put(assembly.artifacts, _DATA_ID, _DATA_BYTES)
        _register(ledger, run_id=task_run_id, artifact_id=_DATA_ID, tag="data")
        return assembly

    def test_the_resolved_assembly_carries_the_data_and_writes_it(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """声明 `data_artifact` ⇒ 请求带 DATA_PATH/data_digest；沙箱 `data/` 有字节。"""
        from tests.application.test_experiment_script_comes_from_the_plan import (
            RUN_ID as _HARNESS_RUN,
        )

        assembly = self._plan_assembly_with_data(_design(_DATA_ID), _HARNESS_RUN)
        from services.api.experiment_script_resolution import resolved_assembly
        from tests.application.test_experiment_parameters import _contract
        from tests.application.test_experiment_script_comes_from_the_plan import _task

        resolved = resolved_assembly(assembly, _contract(), _task(), script_name="experiment.py")
        assert resolved.data is not None
        assert resolved.data.artifact_id == _DATA_ID
        assert resolved.data.content == _DATA_BYTES
        # 沙箱工作区写入：同一条 `_governed_executor` 路径（数据字节落 data/<filename>）。
        real = experiment_support._governed_executor
        root = tmp_path / "sandbox"
        root.mkdir()
        try:
            from services.api.experiment_support import _write_data_artifact

            _write_data_artifact(resolved, root)
        finally:
            del real
        assert (root / "data" / "dataset.csv").read_bytes() == _DATA_BYTES

    def test_without_the_declaration_the_resolved_assembly_has_no_data(self) -> None:
        from tests.application.test_experiment_script_comes_from_the_plan import RUN_ID as _R

        assembly = self._plan_assembly_with_data({DESIGN_KEY: {"arms": {"control": {}}}}, _R)
        from services.api.experiment_script_resolution import resolved_assembly
        from tests.application.test_experiment_parameters import _contract
        from tests.application.test_experiment_script_comes_from_the_plan import _task

        resolved = resolved_assembly(assembly, _contract(), _task(), script_name="experiment.py")
        assert resolved.data is None

    def test_plan_data_artifact_only_reads_plan_design_source(self) -> None:
        assembly = experiment_support.SandboxExperimentAssembly(
            execution=object(),
            artifacts=FakeArtifactStore(),
            policy=object(),
            image="x",
        )
        assert plan_data_artifact(assembly, object()) is None


class TestTheRequestBuilderCarriesDataDigestAndPath:
    def test_data_digest_and_path_appear_in_the_request(self, tmp_path: Path) -> None:
        from packages.application.experiments.design_data import ResolvedExperimentData
        from services.api.experiment_request_support import _request_builder
        from services.api.experiment_support import SandboxExperimentAssembly
        from tests.application.test_experiment_parameters import _contract, _spec_context
        from tests.application.test_experiment_parameters import _task as param_task

        data = ResolvedExperimentData(
            artifact_id=_DATA_ID,
            content=_DATA_BYTES,
            digest=str(Digest.of_bytes(_DATA_BYTES)),
            filename="dataset.csv",
        )
        assembly = SandboxExperimentAssembly(
            execution=object(),
            artifacts=FakeArtifactStore(),
            policy=object(),
            image="x",
            script="examples/experiments/exact_match_index_benchmark.py",
            data=data,
        )
        request = _request_builder(assembly)(param_task(), _contract(), _spec_context())
        assert request.environment.get(DATA_PATH_ENV) == "/workspace/data/dataset.csv"
        assert request.data_digest == Digest.of_bytes(_DATA_BYTES)

    def test_no_data_keeps_the_request_environment_unchanged(self) -> None:
        from services.api.experiment_request_support import _request_builder
        from services.api.experiment_support import SandboxExperimentAssembly
        from tests.application.test_experiment_parameters import _contract, _spec_context
        from tests.application.test_experiment_parameters import _task as param_task

        assembly = SandboxExperimentAssembly(
            execution=object(),
            artifacts=FakeArtifactStore(),
            policy=object(),
            image="x",
            script="examples/experiments/exact_match_index_benchmark.py",
        )
        request = _request_builder(assembly)(param_task(), _contract(), _spec_context())
        assert DATA_PATH_ENV not in request.environment
        assert request.data_digest is None


class TestTheInputDigestCarriesTheDataDigest:
    def test_data_digest_changes_the_run_spec_input_digest(self, tmp_path: Path) -> None:
        from adapters.fakes import FakeExecutionBackend
        from tests.application.experiments.test_execute import (
            _executor,
            _request,
            _write_result,
        )

        _write_result(tmp_path)
        executor = _executor(tmp_path, FakeExecutionBackend())
        base = _request()
        first = executor.execute(base)
        second = executor.execute(replace(base, data_digest=Digest.of_bytes(_DATA_BYTES)))
        assert first.run.spec is not None and second.run.spec is not None
        assert first.run.spec.input_digest != second.run.spec.input_digest
        assert first.run.spec.input_digest == digest_without_data(base.command, base.seed)


def digest_without_data(command: str, seed: int | None) -> Any:
    from packages.domain.serialization import digest_of

    return digest_of({
        "experiment_spec": command,
        "hypothesis": "merge sort outperforms bubble sort",
        "seed": seed,
    })
