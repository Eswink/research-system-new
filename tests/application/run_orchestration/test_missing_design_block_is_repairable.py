"""GOAL-20261202-122 EC-03：计划缺设计块 ⇒ **plan 相判负**，不是 `POST /runs` 的 422。

**它补哪一格**（GOAL-121 收口实测的 `W-33`）：计划制品没写出 `experiment_design` 块时，
实验相的读取器抛 `ExperimentDesignUnreadableError`（`InvalidInputError` 子类）⇒ 冒到
API 边界 ⇒ HTTP **422** ⇒ **run 从未创建** ⇒ 回边无从触发（k=15 里出现过一次）。

**判什么**（三层，缺一即判红）：

1. **plan 相的形状事实**：`authored_experiment_plan` 的交付物**读不出设计块** ⇒
   `structural_violation` 点名缺的键（走既有 `reask_if_unusable` 面 ⇒ 有界重问 / 判负）；
   带设计块（直形态或交付物信封）⇒ 不违约；
2. **实验相不穿透**：`sandbox_experiment_runner` 遇到 **`MissingExperimentDesignError`**
   （缺块，`ExperimentDesignUnreadableError` 的子类）⇒ 返回 **`FAILED` +
   `VALIDATION_FAILURE`** 的任务结果（run 存在、相判负、消息点名），**不**抛到 API 边界；
   而**畸形**设计（两条通道混用 / 超界 / 非字符串 / 越白名单）与**配置类**
   `InvalidInputError`（未知来源 / 两条来源并存）照旧穿透 —— 那些不是「计划写漏了」，
   降级它们等于放宽拒绝语义（`test_experiment_script_is_authored_by_the_plan.py`
   六条判据把守着畸形那一面）；
3. **回边可触发**：`VALIDATION_FAILURE` 命中既有的 `gate_rejected` 分类 ⇒ 计划相可重入。

**反证**：把第 2 层的收敛去掉 ⇒ 缺块重新抛错（run 建不出来）⇒ 判据红；
把第 1 层的判据改成恒真 ⇒ 缺块不再点名 ⇒ 判据红。

**边界**：本文件判「缺块可修」这条**结构**事实；它不判模型拿到重问后是否真的改对了
（那是 k=15 读数，EC-05）。
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import services.api.experiment_support as experiment_support
from packages.application.experiments.design_from_plan import (
    DESIGN_KEY,
    ExperimentDesignUnreadableError,
    MissingExperimentDesignError,
)
from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration.back_edges_runtime import classify_rejection
from packages.application.run_orchestration.deliverable_reask import (
    DESIGN_BLOCK_CONTRACTS,
    structural_violation,
    structural_violations,
)
from packages.domain.enums import FailureCategory
from services.api.experiment_support import (
    DESIGN_SOURCE_PLAN,
    sandbox_experiment_runner,
)
from tests.application.test_experiment_design_decides import RUN_ID, TASK_ID, _seed_plan
from tests.application.test_experiment_parameters import _contract, _spec_context
from tests.e2e.test_two_arm_experiment_offline import _assembly

_PLAN_CONTRACT = "authored_experiment_plan"
_GOOD_DESIGN = {
    DESIGN_KEY: {"arms": {"only": {}}, "script_source": "authored", "script_text": "print(1)"}
}


def _envelope(body: str) -> dict[str, Any]:
    """真实交付物形态：`{<artifact>: {content, message_count, ...}}`。"""
    return {"research_plan": {"content": body, "message_count": 1}}


def _fenced(payload: dict[str, Any]) -> str:
    return "Here is the plan.\n\n```json\n" + json.dumps(payload) + "\n```\n"


class TestThePlanPhaseSeesTheMissingBlock:
    """第 1 层：plan 相的形状事实（缺块 ⇒ 点名；带块 ⇒ 不违约）。"""

    def test_the_contract_is_declared(self) -> None:
        """空真守卫：没有这条声明，下面的判据全是空转。"""
        assert DESIGN_BLOCK_CONTRACTS.get(_PLAN_CONTRACT) == DESIGN_KEY, DESIGN_BLOCK_CONTRACTS

    def test_a_reply_without_the_block_is_named(self) -> None:
        violation = structural_violation(_PLAN_CONTRACT, _envelope("prose only, no block"))
        assert violation is not None
        assert f"`{DESIGN_KEY}`" in violation, violation
        assert "no shipped script will be substituted" in violation, violation

    def test_a_fenced_block_inside_the_envelope_satisfies_it(self) -> None:
        assert structural_violation(_PLAN_CONTRACT, _envelope(_fenced(_GOOD_DESIGN))) is None

    def test_a_direct_payload_satisfies_it_too(self) -> None:
        """直形态（受控夹具）与信封形态**都认** —— 两种都不得假红。"""
        assert structural_violation(_PLAN_CONTRACT, dict(_GOOD_DESIGN)) is None

    def test_an_empty_deliverable_is_named_not_crashed(self) -> None:
        violation = structural_violation(_PLAN_CONTRACT, None)
        assert violation is not None and DESIGN_KEY in violation, violation

    def test_other_contracts_are_untouched(self) -> None:
        """零回归：不是这份契约 ⇒ 本模块不新增任何违约（既有两条形状判据逐字不变）。"""
        assert structural_violations("experiment_execution", None) == ()
        assert structural_violation("author_response", None) is not None, (
            "既有 author_response 的缺块判据必须仍在（本 GOAL 没动它）"
        )


class TestTheExperimentPhaseFailsInsteadOfRaising:
    """第 2 层：读不出来 ⇒ 任务级 `FAILED`（run 存在），不穿透到 API。"""

    def _assembly_without_design(self, monkeypatch: pytest.MonkeyPatch) -> Any:
        """声明了计划来源，但计划里**没有**设计块。"""
        from adapters.fakes.evidence_ledger import FakeEvidenceLedger

        assembly = _assembly(design_source=DESIGN_SOURCE_PLAN, ledger=FakeEvidenceLedger())
        _seed_plan(assembly, {"question": "no design here"})
        executor = _RecordingExecutor()
        monkeypatch.setattr(experiment_support, "_governed_executor", lambda _a: executor)
        return assembly, executor

    def test_a_missing_block_becomes_a_failed_task_not_an_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from packages.domain.core import ID
        from packages.domain.tasks import ResearchTask

        assembly, executor = self._assembly_without_design(monkeypatch)
        task = ResearchTask(id=ID(TASK_ID), run_id=ID(RUN_ID))
        result = sandbox_experiment_runner(assembly)(task, _contract(), _spec_context(), "t")
        assert result.outcome == "FAILED", result
        assert result.failure_category is FailureCategory.VALIDATION_FAILURE, result
        assert DESIGN_KEY in result.message, result.message
        assert executor.requests == [], "读不出设计时**一个实验都不该跑**（不回落装配面脚本）"

    def test_the_failure_is_classified_as_a_repairable_rejection(self) -> None:
        """第 3 层：这条失败类别命中既有 `gate_rejected` ⇒ 计划相可重入（回边可触发）。"""
        assert (
            classify_rejection(
                gate_rejected=False,
                failure_category=FailureCategory.VALIDATION_FAILURE.value,
            )
            is not None
        )

    def test_a_configuration_error_still_propagates(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """**不得放宽拒绝语义**：两条来源并存（配置错）照旧抛到 API 边界。"""
        from adapters.fakes.evidence_ledger import FakeEvidenceLedger
        from packages.domain.core import ID
        from packages.domain.tasks import ResearchTask

        assembly = _assembly(
            design_source=DESIGN_SOURCE_PLAN,
            arms={"explicit": {}},
            ledger=FakeEvidenceLedger(),
        )
        # 设计块不带 authored 正文（装配面的 policy 是受控替身，authored 门另有一组判据）。
        _seed_plan(assembly, {DESIGN_KEY: {"arms": {"from_plan": {}}}})
        task = ResearchTask(id=ID(TASK_ID), run_id=ID(RUN_ID))
        with pytest.raises(InvalidInputError, match="would be undecidable"):
            sandbox_experiment_runner(assembly)(task, _contract(), _spec_context(), "t")

    def test_a_malformed_design_still_propagates(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """**不得放宽拒绝语义**：畸形设计（越白名单）照旧抛到 API 边界。

        与上一条（缺块 ⇒ 任务失败）成对：只有**缺块**被收敛。把子类改成父类兜住 ⇒ 这条红。
        """
        from adapters.fakes.evidence_ledger import FakeEvidenceLedger
        from packages.domain.core import ID
        from packages.domain.tasks import ResearchTask

        assembly = _assembly(design_source=DESIGN_SOURCE_PLAN, ledger=FakeEvidenceLedger())
        _seed_plan(assembly, {DESIGN_KEY: {"arms": {"treatment": {"learning_rate": 0.1}}}})
        task = ResearchTask(id=ID(TASK_ID), run_id=ID(RUN_ID))
        with pytest.raises(ExperimentDesignUnreadableError, match="learning_rate"):
            sandbox_experiment_runner(assembly)(task, _contract(), _spec_context(), "t")

    def test_the_subclass_is_only_for_a_missing_block(self) -> None:
        """子类关系是**单向**的：缺块是 unreadable 的一种，unreadable 不都是缺块。"""
        assert issubclass(MissingExperimentDesignError, ExperimentDesignUnreadableError)
        assert not issubclass(ExperimentDesignUnreadableError, MissingExperimentDesignError)


class _RecordingExecutor:
    """受控执行体：只要被调用就记录下来（本文件判「该不该跑」，不判跑出什么）。"""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    def execute(self, request: Any) -> Any:
        self.requests.append(request)
        raise AssertionError("本判据不该真的执行实验")


class TestTheCriterionBites:
    """反证臂：把两层的修复各自回退 ⇒ 判据必须红。"""

    def test_removing_the_plan_phase_check_makes_the_missing_block_silent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """回退第 1 层（恒真）⇒ 缺块**不再点名** ⇒ plan 相不会判负。"""
        import packages.application.run_orchestration.deliverable_reask as module

        monkeypatch.setattr(module, "_design_block_violation", lambda *_a: None)
        assert module.structural_violation(_PLAN_CONTRACT, _envelope("prose")) is None, (
            "按压后仍点名 ⇒ 这条臂没咬合"
        )

    def test_removing_the_experiment_boundary_lets_the_error_escape(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """回退第 2 层 ⇒ 读取器的异常重新穿透派发面（`W-33` 的原形态）。

        按压手法：把**收敛函数**换成「原样抛回」—— 这就是「边界不存在」的等价形态
        （异常不再被转成任务结果）。不能只让 `_arms_for` 抛错：那个类正是被兜住的那一类，
        它会被边界接住（那恰好证明边界在工作）。
        """
        from adapters.fakes.evidence_ledger import FakeEvidenceLedger
        from packages.domain.core import ID
        from packages.domain.tasks import ResearchTask

        assembly = _assembly(design_source=DESIGN_SOURCE_PLAN, ledger=FakeEvidenceLedger())
        _seed_plan(assembly, {"question": "no design here"})

        def rethrow(_task: Any, error: Exception) -> Any:
            raise error

        monkeypatch.setattr(experiment_support, "_unreadable_design_result", rethrow)
        task = ResearchTask(id=ID(TASK_ID), run_id=ID(RUN_ID))
        with pytest.raises(ExperimentDesignUnreadableError):
            sandbox_experiment_runner(assembly)(task, _contract(), _spec_context(), "t")
