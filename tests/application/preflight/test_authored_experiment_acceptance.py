"""GOAL-120 EC-04：`authored` 的**冻结前门**（无每 run acceptance ⇒ 拒冻）。

**它补哪一格**：`experiment.authored: true` 是契约事实；「这次 run 同意模型写代码进沙箱」
是**每 run** 的决定。两者都在场才允许冻结 —— 否则运行到实验相才发现没人接受过，
那时已经建过会话、花过预算（GOAL 的 EC 明确要求「拒冻」）。

两条：无 acceptance ⇒ `ManifestFreezeError` 点名 `accept_authored_experiments`；
有 acceptance ⇒ 冻结可完成（同一 plan、同一 report）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from packages.application.preflight.preflight import (
    ManifestFreezeError,
    freeze_manifest,
    run_preflight,
)
from packages.application.protocol_compile.compiler import compile_protocol
from packages.domain.protocols import PreflightStatus
from packages.domain.tasks import ExperimentExecutionSpec
from tests.application.protocol_fixtures import catalog, context, protocol


def _authored_plan_and_context(accepted: bool) -> tuple[Any, Any, Any]:
    snapshot = catalog()
    contracts = dict(snapshot.task_contracts)
    contracts["research"] = replace(
        contracts["research"], experiment=ExperimentExecutionSpec(authored=True)
    )
    snapshot = replace(snapshot, task_contracts=contracts)
    result = compile_protocol(protocol(), snapshot, context(snapshot).project)
    assert result.plan is not None, result.findings
    ctx = replace(context(snapshot), authored_experiment_accepted=accepted)
    report = run_preflight(result.plan, ctx, result.findings)
    return result.plan, report, ctx


def test_without_the_per_run_acceptance_the_manifest_is_not_frozen() -> None:
    plan, report, ctx = _authored_plan_and_context(accepted=False)
    assert report.status is not PreflightStatus.FAIL, report.findings
    with pytest.raises(ManifestFreezeError, match="accept_authored_experiments"):
        freeze_manifest("run-authored-refused", plan, report, ctx)


def test_with_the_per_run_acceptance_the_manifest_freezes() -> None:
    plan, report, ctx = _authored_plan_and_context(accepted=True)
    manifest = freeze_manifest("run-authored-accepted", plan, report, ctx)
    assert manifest.frozen_at is not None


def test_a_contract_without_the_flag_does_not_need_any_acceptance() -> None:
    snapshot = catalog()
    result = compile_protocol(protocol(), snapshot, context(snapshot).project)
    assert result.plan is not None, result.findings
    ctx = context(snapshot)
    report = run_preflight(result.plan, ctx, result.findings)
    manifest = freeze_manifest("run-no-authored", result.plan, report, ctx)
    assert manifest.frozen_at is not None
