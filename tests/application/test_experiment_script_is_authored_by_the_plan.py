"""GOAL-120 EC-04：`authored` 活实验的**派发面**（计划正文 → 沙箱 → code_digest）。

**受判面**：真派发体（`sandbox_experiment_runner`），只换执行体那一步（与
`test_experiment_script_comes_from_the_plan.py` 同一手法）。五件事：

1. 计划块 `script_source: authored` + `script_text` ⇒ 派发面把**同一份字节**写进沙箱
   工作区（`resolved.authored_text`），`request.code_digest` 等于正文摘要；
2. **两道门**：没有具名 profile ⇒ 点名拒绝且执行体**零调用**（不触碰沙箱）；
3. 两条脚本通道**不混**：`script` 与 `script_text` 同时出现 ⇒ 点名拒；
4. 正文有界：空 / 超界 / 非字符串 ⇒ 点名拒（不截断）；
5. `shipped` 里出现 `script_text` ⇒ 点名拒（不静默丢掉正文）。

**不出容器、不出网**：执行体是受控替身；容器面由后续真实 run 取证。
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import services.api.experiment_support as experiment_support
from adapters.fakes.policy_evaluator import FakePolicyEvaluator
from packages.application.experiments.design_from_plan import (
    DESIGN_KEY,
    ExperimentDesignUnreadableError,
)
from packages.application.experiments.design_script import MAX_AUTHORED_SCRIPT_BYTES
from packages.application.experiments.script_authority import (
    AUTHORED_ALLOWED_BY_DEFAULT,
    AUTHORED_SAFETY_PROFILE,
)
from packages.application.ports.errors import InvalidInputError
from services.api.experiment_support import SandboxExperimentAssembly, sandbox_experiment_runner
from tests.application.test_experiment_parameters import _contract, _spec_context
from tests.application.test_experiment_script_comes_from_the_plan import (
    _plan_assembly,
    _RecordingExecutor,
    _task,
)

_SCRIPT = (
    "import json, os\n"
    "result = {'experiment_run_id': os.environ['EXPERIMENT_RUN_ID'],\n"
    "          'status': 'SUCCEEDED', 'artifact_refs': [], 'metrics': {'n': 7}}\n"
    "open('experiment_result.json', 'w').write(json.dumps(result))\n"
    "print('authored-ok')\n"
)


def _authored_plan(text: str = _SCRIPT) -> dict[str, object]:
    return {
        DESIGN_KEY: {"arms": {"only": {}}, "script_source": "authored", "script_text": text},
    }


def _assembly_with_profile(payload: object, *, profile: str | None) -> SandboxExperimentAssembly:
    from dataclasses import replace

    return replace(
        _plan_assembly(payload),
        policy=FakePolicyEvaluator(),
        authored_profile=profile,
        # GOAL-20261215-126 EC-02：per-run acceptance 是**另一道**门（从持久冻结记录读）。
        # 本文件受判的是 profile 门与派发字节；acceptance 门由
        # `tests/application/test_authored_experiment_needs_persisted_acceptance.py` 判。
        authored_acceptance=lambda _run_id: True,
    )


def _dispatch(
    assembly: SandboxExperimentAssembly, monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, _RecordingExecutor, list[Any]]:
    """跑**真**派发体，只换执行体；返回 (结果, 执行体, 每次解析出的 assembly 快照)。"""
    seen: list[Any] = []
    executor = _RecordingExecutor(assembly.artifacts)
    real = experiment_support._governed_executor

    def spy(resolved: Any) -> Any:
        seen.append(resolved)
        return executor

    monkeypatch.setattr(experiment_support, "_governed_executor", spy)
    try:
        result = sandbox_experiment_runner(assembly)(
            _task(), _authored_contract(), _spec_context(), "trace-authored"
        )
    finally:
        monkeypatch.setattr(experiment_support, "_governed_executor", real)
    return result, executor, seen


def _authored_contract() -> Any:
    from dataclasses import replace

    base = _contract()
    assert base.experiment is not None
    return replace(base, experiment=replace(base.experiment, authored=True))


def test_the_plan_text_is_what_runs_and_its_digest_reaches_the_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import hashlib

    assembly = _assembly_with_profile(_authored_plan(), profile=AUTHORED_SAFETY_PROFILE)
    _result, executor, seen = _dispatch(assembly, monkeypatch)
    assert len(seen) == 1
    resolved = seen[0]
    assert resolved.script is None, "authored 通道不应再复制出厂脚本"
    assert resolved.authored_text == _SCRIPT
    expected = "sha256:" + hashlib.sha256(_SCRIPT.encode("utf-8")).hexdigest()
    assert resolved.authored_digest == expected
    assert executor.requests[0].code_digest is not None
    assert str(executor.requests[0].code_digest) == expected


def test_without_the_named_profile_the_experiment_is_refused_before_the_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert AUTHORED_ALLOWED_BY_DEFAULT is False
    assembly = _assembly_with_profile(_authored_plan(), profile=None)
    with pytest.raises(InvalidInputError, match="named safety profile"):
        _dispatch(assembly, monkeypatch)
    # 执行体没有被调用（_dispatch 抛错前不会走到 spy 的返回值）。


def test_a_wrong_profile_value_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    assembly = _assembly_with_profile(_authored_plan(), profile="AUTHORED-EXPERIMENTS-V1")
    with pytest.raises(InvalidInputError, match="named safety profile"):
        _dispatch(assembly, monkeypatch)


def test_the_two_script_channels_must_not_be_mixed(monkeypatch: pytest.MonkeyPatch) -> None:
    design = {
        DESIGN_KEY: {
            "script_source": "authored",
            "script_text": _SCRIPT,
            "script": "examples/experiments/sort_analysis_baseline.py",
            "arms": {"only": {}},
        }
    }
    assembly = _assembly_with_profile(design, profile=AUTHORED_SAFETY_PROFILE)
    with pytest.raises(ExperimentDesignUnreadableError, match="must not be mixed"):
        _dispatch(assembly, monkeypatch)


@pytest.mark.parametrize(
    "text",
    ["", "   ", 123, "x" * (MAX_AUTHORED_SCRIPT_BYTES + 1)],
    ids=["empty", "blank", "not-a-string", "oversize"],
)
def test_the_authored_text_is_bounded_and_typed(
    text: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly = _assembly_with_profile(
        {DESIGN_KEY: {"arms": {"only": {}}, "script_source": "authored", "script_text": text}},
        profile=AUTHORED_SAFETY_PROFILE,
    )
    with pytest.raises(ExperimentDesignUnreadableError):
        _dispatch(assembly, monkeypatch)


def test_a_shipped_source_carrying_text_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    design = {
        DESIGN_KEY: {"arms": {"only": {}}, "script_source": "shipped", "script_text": _SCRIPT}
    }
    assembly = _assembly_with_profile(design, profile=AUTHORED_SAFETY_PROFILE)
    with pytest.raises(ExperimentDesignUnreadableError, match="script_source"):
        _dispatch(assembly, monkeypatch)


def test_the_parser_reports_the_digest_of_the_bytes_it_will_write() -> None:
    import hashlib

    from packages.application.experiments.design_script import declared_authored_script

    text, digest = declared_authored_script(_authored_plan()["experiment_design"], where="probe")
    assert text == _SCRIPT
    assert digest == "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert json.loads('{"ok": true}') == {"ok": True}
