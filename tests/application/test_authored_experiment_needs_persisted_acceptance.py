"""GOAL-20261215-126 EC-02：authored 实验的**每 run acceptance 双门**。

**它补哪一格**：`authorize_authored` 此前恒传 `authored_allowed=True`、只判具名 profile；
`accept_authored_experiments` 只活在冻结期的 `PreflightContext` 里（`preflight.py` 只对
声明了 `experiment.authored` 的契约判）⇒ 旗舰链的 `experiment_execution`（`experiment: {}`）
可以在**没有**每 run acceptance 的情况下跑模型撰写的脚本。

判四臂（缺一即红）：

1. **只给 profile 不给 acceptance** ⇒ 点名拒，沙箱零调用（不回落 shipped）；
2. **只给 acceptance 不给 profile** ⇒ 点名拒（具名门未过）；
3. **两者都有** ⇒ authored 执行，`code_digest == sha256(script_text)`；
4. **shipped 设计无 acceptance** ⇒ 照常执行，行为逐字不变（authored 门不参与）。

另判两件持久化事实：`MANIFEST_FROZEN` payload 只在接受时带
`authored_experiments_accepted: true`（缺键 = 未接受）；`acceptance_reader` 能从**持久
事件**读回来（这是运行期门的数据来源，不是内存上下文）。
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from packages.application.experiments.design_from_plan import DESIGN_KEY
from packages.application.experiments.script_authority import AUTHORED_SAFETY_PROFILE
from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration.eventing import frozen_payload
from packages.domain.events import EventType
from services.api.authored_experiment_support import acceptance_reader
from services.api.experiment_support import SandboxExperimentAssembly, sandbox_experiment_runner
from tests.application.run_orchestration.test_frozen_payload_semantic_digest import (
    _manifest,
    _run,
)
from tests.application.test_experiment_parameters import _contract, _spec_context
from tests.application.test_experiment_script_comes_from_the_plan import (
    _SCRIPT_A,
    _plan_assembly,
    _RecordingExecutor,
    _task,
)

_SCRIPT = (
    "import json, os\n"
    "result = {'experiment_run_id': os.environ['EXPERIMENT_RUN_ID'],\n"
    "          'status': 'SUCCEEDED', 'artifact_refs': [], 'metrics': {'n': 11}}\n"
    "open('experiment_result.json', 'w').write(json.dumps(result))\n"
)


def _authored_plan() -> dict[str, object]:
    return {
        DESIGN_KEY: {"arms": {"only": {}}, "script_source": "authored", "script_text": _SCRIPT},
    }


def _assembly(
    payload: object, *, profile: str | None, acceptance: Any = None
) -> SandboxExperimentAssembly:
    from adapters.fakes.policy_evaluator import FakePolicyEvaluator

    return replace(
        _plan_assembly(payload),
        policy=FakePolicyEvaluator(),
        authored_profile=profile,
        authored_acceptance=acceptance,
    )


def _dispatch(
    assembly: SandboxExperimentAssembly, monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, _RecordingExecutor, list[Any]]:
    import services.api.experiment_support as support

    seen: list[Any] = []
    executor = _RecordingExecutor(assembly.artifacts)

    def spy(resolved: Any) -> Any:
        seen.append(resolved)
        return executor

    real = support._governed_executor
    monkeypatch.setattr(support, "_governed_executor", spy)
    try:
        result = sandbox_experiment_runner(assembly)(
            _task(), _contract(), _spec_context(), "trace-126"
        )
    finally:
        monkeypatch.setattr(support, "_governed_executor", real)
    return result, executor, seen


def test_profile_without_persisted_acceptance_is_refused_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assembly = _assembly(_authored_plan(), profile=AUTHORED_SAFETY_PROFILE, acceptance=None)
    with pytest.raises(InvalidInputError, match="persisted per-run acceptance"):
        _dispatch(assembly, monkeypatch)


def test_acceptance_without_profile_is_refused_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assembly = _assembly(_authored_plan(), profile=None, acceptance=lambda _run: True)
    with pytest.raises(InvalidInputError, match="named safety profile"):
        _dispatch(assembly, monkeypatch)


def test_both_gates_admit_the_authored_script(monkeypatch: pytest.MonkeyPatch) -> None:
    assembly = _assembly(
        _authored_plan(), profile=AUTHORED_SAFETY_PROFILE, acceptance=lambda _run: True
    )
    _result, executor, seen = _dispatch(assembly, monkeypatch)
    assert len(seen) == 1, seen
    assert seen[0].authored_text == _SCRIPT
    expected = "sha256:" + hashlib.sha256(_SCRIPT.encode("utf-8")).hexdigest()
    assert str(executor.requests[0].code_digest) == expected


def test_a_shipped_design_runs_without_any_acceptance(monkeypatch: pytest.MonkeyPatch) -> None:
    assembly = _assembly(
        {DESIGN_KEY: {"arms": {"only": {}}, "script": _SCRIPT_A}},
        profile=None,
        acceptance=None,
    )
    _result, executor, seen = _dispatch(assembly, monkeypatch)
    assert len(seen) == 1, seen
    assert seen[0].script == _SCRIPT_A
    assert seen[0].authored_text is None
    assert executor.requests, "shipped 设计必须照常执行"


def test_the_frozen_payload_carries_the_acceptance_only_when_accepted() -> None:
    manifest = _manifest()
    assert "authored_experiments_accepted" not in frozen_payload(_run(), manifest)
    accepted = frozen_payload(_run(), manifest, authored_experiments_accepted=True)
    assert accepted["authored_experiments_accepted"] is True


def test_the_reader_comes_from_persisted_events_not_memory() -> None:
    accepted = SimpleNamespace(
        run_id="run-1",
        event_type=EventType.MANIFEST_FROZEN,
        payload={"authored_experiments_accepted": True},
    )
    plain = SimpleNamespace(run_id="run-2", event_type=EventType.MANIFEST_FROZEN, payload={})
    reader = acceptance_reader(SimpleNamespace(published=(accepted, plain)))
    assert reader("run-1") is True
    assert reader("run-2") is False
    assert reader("run-3") is False
    assert acceptance_reader(None)("run-1") is False
