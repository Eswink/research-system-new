"""GOAL-20261202-122 EC-05：三列读数的**纯函数 + 续跑**判据（不出网、不建库）。

判什么（都不建库、不出网、不建会话）：

1. **三列由行事实现算**：分母恒 15；`design_block_repaired` 是**子集读数**（不改另两列）；
2. **缺块计数不猜**：只认 plan 相判负 + 消息里**同时**出现两个逐字标记；
   「失败过但消息不提缺块」⇒ 不算；「提到缺块但 plan 没判负」⇒ 不算；
3. **`--resume` 语义沿用 GOAL-121**：已完成行（含被拒行）不再重跑；
4. **对照不进分母**：GOAL-121 的 `12/15`、`14/15` 只出现在 `baseline_goal121` 里。
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_TOOLS = _ROOT / "tools"


@pytest.fixture()
def support() -> Any:
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    return importlib.import_module("goal122_readings_support")


@pytest.fixture()
def collector() -> Any:
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    return importlib.import_module("goal122_authored_readings")


def _row(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "index": 1,
        "state": "FAILED",
        "create_status": 200,
        "phase_states": {},
        "iterations": {},
        "experiment_rows": [],
        "failure_messages": [],
        "first_shot_success": False,
        "after_repair_success": False,
        "design_block_repaired": False,
        "failure_class": None,
    }
    base.update(overrides)
    return base


#: 两条真实形态的消息（读取器 / 重问原因各一条）。
_READER_MESSAGE = (
    "task t failed: the plan artifact 'x:research_plan' carries no 'experiment_design' block "
    "(declare the design in the plan, or do not declare a plan-derived source)"
)
_REASK_MESSAGE = (
    "the reply carries no `experiment_design` block. This task must end with a fenced JSON object"
)


class TestTheThirdColumnComesFromFacts:
    def test_a_missing_block_then_success_counts_as_repaired(self, support: Any) -> None:
        row = _row(
            state="SUCCEEDED",
            phase_states={"plan": "FAILED", "experiment": "SUCCEEDED"},
            failure_messages=[_READER_MESSAGE],
        )
        assert support.design_block_repaired(row) is True

    def test_both_message_shapes_are_recognised(self, support: Any) -> None:
        for message in (_READER_MESSAGE, _REASK_MESSAGE):
            row = _row(
                state="SUCCEEDED",
                phase_states={"plan": "FAILED"},
                failure_messages=[message],
            )
            assert support.design_block_repaired(row) is True, message

    def test_a_failure_without_the_markers_does_not_count(self, support: Any) -> None:
        """失败过但消息不提缺块 ⇒ 不算（**不按失败猜**）。"""
        row = _row(
            state="SUCCEEDED",
            phase_states={"plan": "FAILED"},
            failure_messages=["task t failed: model relay unavailable (503)"],
        )
        assert support.design_block_repaired(row) is False

    def test_the_markers_mentioning_the_block_without_a_plan_failure_does_not_count(
        self, support: Any
    ) -> None:
        """提到缺块但 plan 相没判负 ⇒ 不算（另一相 / 别的原因说的那句话）。"""
        row = _row(
            state="SUCCEEDED",
            phase_states={"plan": "SUCCEEDED", "experiment": "FAILED"},
            failure_messages=[_READER_MESSAGE],
        )
        assert support.design_block_repaired(row) is False

    def test_a_missing_block_that_still_failed_does_not_count(self, support: Any) -> None:
        """缺块判负但最终没成功 ⇒ 没被修复（第三列数的是**修复**，不是「发生过」）。"""
        row = _row(
            state="FAILED",
            phase_states={"plan": "FAILED", "experiment": "FAILED"},
            failure_messages=[_READER_MESSAGE],
        )
        assert support.design_block_repaired(row) is False

    def test_the_markers_are_not_a_single_wide_word(self, support: Any) -> None:
        """空真/宽词守卫：标记必须**同时**出现；单个宽词不算。"""
        assert "block" not in support.MISSING_BLOCK_MARKERS, support.MISSING_BLOCK_MARKERS
        assert len(support.MISSING_BLOCK_MARKERS) == 2, support.MISSING_BLOCK_MARKERS
        row = _row(
            state="SUCCEEDED",
            phase_states={"plan": "FAILED"},
            failure_messages=["nothing about a design here, just a block of text"],
        )
        assert support.design_block_repaired(row) is False


class TestTheThreeColumnsKeepTheDenominator:
    def test_the_denominator_is_fixed_at_fifteen(self, support: Any) -> None:
        result = support.columns([_row(design_block_repaired=True)])
        assert result["denominator"] == 15, result
        assert result["design_block_repaired"] == 1, result
        assert result["design_block_repaired_rate"] == round(1 / 15, 6), result

    def test_an_empty_run_set_is_zero_not_a_division_error(self, support: Any) -> None:
        result = support.columns([])
        assert result == {
            "first_shot_success": 0,
            "after_repair_success": 0,
            "design_block_repaired": 0,
            "denominator": 15,
            "first_shot_rate": 0.0,
            "after_repair_rate": 0.0,
            "design_block_repaired_rate": 0.0,
        }, result

    def test_the_third_column_does_not_alter_the_first_two(self, support: Any) -> None:
        rows = [
            _row(first_shot_success=True, after_repair_success=True),
            _row(after_repair_success=True, design_block_repaired=True),
        ]
        result = support.columns(rows)
        assert result["first_shot_success"] == 1, result
        assert result["after_repair_success"] == 2, result
        assert result["design_block_repaired"] == 1, result

    def test_finalize_row_writes_the_third_column(self, support: Any) -> None:
        row = _row(
            state="SUCCEEDED",
            phase_states={"plan": "FAILED"},
            failure_messages=[_READER_MESSAGE],
        )
        support.finalize_row(row)
        assert row["design_block_repaired"] is True


class TestTheResumeSemanticsAreCarriedOver:
    def test_a_completed_row_is_skipped(self, collector: Any) -> None:
        assert collector._row_is_done({"run_id": "r-1", "state": "SUCCEEDED"}) is True

    def test_a_refused_row_is_also_done(self, collector: Any) -> None:
        """被拒行**也是一次读数**（GOAL-121 的口径逐字沿用）。"""
        assert collector._row_is_done({"create_status": 422, "run_id": "", "state": None}) is True

    def test_a_pending_row_is_not_done(self, collector: Any) -> None:
        assert collector._row_is_done({"create_status": 200, "run_id": "", "state": None}) is False
        assert collector._row_is_done(None) is False


class TestTheBaselineStaysOutOfTheDenominator:
    def test_the_goal121_numbers_live_in_a_separate_field(self, collector: Any) -> None:
        payload = collector._document([_row()], resumed_from=0)
        assert payload["baseline_goal121"] == {
            "first_shot_success": 12,
            "after_repair_success": 14,
            "denominator": 15,
        }, payload["baseline_goal121"]
        assert payload["columns"]["denominator"] == 15, payload["columns"]
        assert "baseline_note" in payload, payload
        assert payload["schema"] == "goal122-authored-k15-v1", payload["schema"]

    def test_the_document_carries_the_marker_vocabulary(self, collector: Any) -> None:
        """口径可复核：证据里写着缺块标记是什么（读者不必读代码）。"""
        payload = collector._document([], resumed_from=0)
        assert payload["markers"]["missing_design_block"] == ["carries no", "experiment_design"]
