"""GOAL-121 EC-03/EC-07：authored k=15 读数的**纯函数 + 续跑**判据。

判什么（都不建库、不出网、不建会话）：

1. 两列由**行事实**现算：分母恒 15；「实验相进入两次」⇒ 首跑成功为假、修复后成功为真；
2. 失败分类只从事实推导：八类各一条正例 + 「事实不足 ⇒ `unknown`」反证；
3. 成本合并：同 `(pricing_version, pricing_digest)` 才求和；`PARTIALLY_METERED` 传播；
4. `--resume` 跳过已完成行、从下一个未完成 index 继续（反证：已完成的 index 不再被调用）。
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_TOOLS = _ROOT / "tools"


@pytest.fixture()
def readings() -> Any:
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    return importlib.import_module("goal121_readings_support")


def _row(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "index": 1,
        "state": "FAILED",
        "create_status": 200,
        "phase_states": {},
        "iterations": {},
        "experiment_rows": [],
        "failure_messages": [],
        "cost": None,
        "tokens": None,
        "first_shot_success": False,
        "after_repair_success": False,
        "failure_class": None,
    }
    base.update(overrides)
    return base


class TestTheTwoColumnsComeFromFacts:
    def test_the_denominator_is_fixed_at_fifteen(self, readings: Any) -> None:
        result = readings.columns([_row(first_shot_success=True, after_repair_success=True)])
        assert result == {
            "first_shot_success": 1,
            "after_repair_success": 1,
            "denominator": 15,
            "first_shot_rate": round(1 / 15, 6),
            "after_repair_rate": round(1 / 15, 6),
        }

    def test_an_empty_batch_reads_as_zero_out_of_fifteen(self, readings: Any) -> None:
        result = readings.columns([])
        assert result["first_shot_success"] == 0
        assert result["denominator"] == 15

    def test_one_experiment_entry_is_first_shot_and_two_entries_is_repair(
        self, readings: Any
    ) -> None:
        first = _row(state="SUCCEEDED", iterations={"experiment": [1]})
        readings.finalize_columns(first)
        assert first["first_shot_success"] is True and first["after_repair_success"] is True
        repaired = _row(state="SUCCEEDED", iterations={"experiment": [1, 2]})
        readings.finalize_columns(repaired)
        assert repaired["first_shot_success"] is False
        assert repaired["after_repair_success"] is True
        assert repaired["experiment_iterations"] == 2

    def test_a_failed_run_fills_neither_column(self, readings: Any) -> None:
        row = _row(state="FAILED", iterations={"experiment": [1]})
        readings.finalize_columns(row)
        assert row["first_shot_success"] is False and row["after_repair_success"] is False


class TestTheFailureClassIsDerivedNotGuessed:
    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            ({"create_status": 422, "state": None}, "create_refused"),
            ({"phase_states": {"plan": "FAILED"}}, "plan_failed"),
            (
                {
                    "phase_states": {"experiment": "FAILED"},
                    "experiment_rows": [{"state": "FAILED", "failure_reason": "execution failed"}],
                },
                "experiment_exit",
            ),
            (
                {
                    "phase_states": {"experiment": "FAILED"},
                    "experiment_rows": [
                        {"state": "TIMED_OUT", "failure_reason": "execution timed out"}
                    ],
                },
                "experiment_timeout",
            ),
            (
                {
                    "phase_states": {"experiment": "FAILED"},
                    "experiment_rows": [
                        {
                            "state": "FAILED",
                            "failure_reason": "missing experiment_result.json (contract)",
                        }
                    ],
                },
                "experiment_missing_result",
            ),
            (
                {
                    "phase_states": {"experiment": "SUCCEEDED"},
                    "experiment_rows": [{"state": "SUCCEEDED", "failure_reason": None}],
                    "failure_messages": ["task x rejected by acceptance gate (TEST_PASSES)"],
                },
                "metrics_invalid",
            ),
            ({"phase_states": {"experiment": "FAILED"}}, "no_tool_call"),
            ({"phase_states": {}, "failure_messages": []}, "unknown"),
        ],
    )
    def test_each_class_comes_from_a_named_fact(
        self, readings: Any, overrides: dict[str, Any], expected: str
    ) -> None:
        assert readings.classify(_row(**overrides)) == expected

    def test_a_successful_run_has_no_failure_class(self, readings: Any) -> None:
        assert readings.classify(_row(state="SUCCEEDED")) is None


class TestTheCostRollupDoesNotDoubleCount:
    def _cost(self, minor: int | None, status: str, version: str = "v1", digest: str = "d1") -> Any:
        return {
            "pricing_version": version,
            "pricing_digest": digest,
            "total": {"status": status, "minor_units": minor, "currency": "USD"},
        }

    def test_one_pricing_table_sums_the_runs(self, readings: Any) -> None:
        rollup = readings.cost_rollup([
            _row(cost=self._cost(1, "ACTUAL")),
            _row(cost=self._cost(2, "ACTUAL")),
        ])
        assert rollup["total_minor"] == 3
        assert rollup["complete"] is True and rollup["worst_status"] is None

    def test_two_pricing_tables_do_not_sum(self, readings: Any) -> None:
        rollup = readings.cost_rollup([
            _row(cost=self._cost(1, "ACTUAL", digest="d1")),
            _row(cost=self._cost(2, "ACTUAL", digest="d2")),
        ])
        assert rollup["total_minor"] is None
        assert len(rollup["pricing_pairs"]) == 2

    def test_partially_metered_propagates_and_blocks_the_total(self, readings: Any) -> None:
        rollup = readings.cost_rollup([
            _row(cost=self._cost(1, "PARTIALLY_METERED")),
            _row(cost=self._cost(None, "MONETARY_UNAVAILABLE")),
        ])
        assert rollup["total_minor"] is None
        assert rollup["worst_status"] in {"PARTIALLY_METERED", "MONETARY_UNAVAILABLE"}
        assert rollup["complete"] is False
        # 可读但**不冒充总额**：已计量小计照给。
        assert rollup["known_subtotal_minor"] == 1
        assert rollup["summed_runs"] == 1

    def test_unknown_cost_is_never_zero(self, readings: Any) -> None:
        rollup = readings.cost_rollup([_row(cost=self._cost(None, "MONETARY_UNAVAILABLE"))])
        assert rollup["total_minor"] is None


class TestTheCollectorResumes:
    def test_resume_skips_completed_rows_and_continues(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        collector = importlib.import_module("goal121_authored_readings")
        out = tmp_path / "readings.json"
        done = {
            "index": 1,
            "run_id": "run-1",
            "state": "SUCCEEDED",
            "failure_class": None,
            "first_shot_success": True,
            "after_repair_success": True,
        }
        out.write_text(
            json.dumps({"schema": "goal121-authored-k15-v1", "runs": [done], "probes": []}),
            encoding="utf-8",
        )
        called: list[int] = []

        def _fake_one_run(index: int, *args: Any, **kwargs: Any) -> dict[str, Any]:
            called.append(index)
            return {
                "index": index,
                "run_id": f"run-{index}",
                "state": "FAILED",
                "failure_class": "unknown",
                "first_shot_success": False,
                "after_repair_success": False,
                "iteration_audits": [],
            }

        monkeypatch.setattr(collector, "one_authored_run", _fake_one_run)
        collector.main(["--out", str(out), "--resume", "--skip-probe"])
        assert 1 not in called, "已完成的 index 不得重跑"
        assert called == list(range(2, 16))
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert len(payload["runs"]) == 15
        assert payload["columns"]["denominator"] == 15


class TestARefusedRowIsAReadingNotARetry:
    """`--resume` 不得重跑**被拒**行（k=15 的分母固定 ⇒ 重摇就是改读数）。"""

    def test_a_create_refused_row_is_skipped_on_resume(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        collector = importlib.import_module("goal121_authored_readings")
        refused = {
            "index": 1,
            "create_status": 422,
            "create_error": "the plan artifact carries no 'experiment_design' block",
            "run_id": "",
            "state": None,
            "failure_class": "create_refused",
            "first_shot_success": False,
            "after_repair_success": False,
        }
        assert collector.row_is_done(refused) is True, "被拒行也是已有读数，不得重跑"
        ok = {
            "index": 2,
            "run_id": "run-2",
            "state": "SUCCEEDED",
            "create_status": 200,
            "failure_class": None,
            "first_shot_success": True,
            "after_repair_success": True,
        }
        assert collector.row_is_done(ok) is True
        paused = dict(ok, state="PAUSED")
        assert collector.row_is_done(paused) is True, "停车态也算已有读数"
        blank = collector.blank_row(3, {"id": "A3", "field": "f", "text": "t"}, 1, tmp_path)
        assert collector.row_is_done(blank) is False
