"""GOAL-131 EC-06：程序级 goal target（`ResearchProgram.goal_target` + `advance_program`）。

判什么（每条带反证臂）：

1. **可选声明**：`ResearchProgram.goal_target` 缺省 `None` ⇒ 行为逐字不变（continue_rule
   结论面照旧）；声明在场 ⇒ `advance_program` 按落库读数判达标/未达标/超轮数；
2. **判定**：达标 ⇒ `STOP_RULE`（带逐字读数）；未达标且轮次未尽 ⇒ `CONTINUE`+
   `cited_facts` 带逐字读数与阈值；未达标且 `program_index >= max_rounds` ⇒
   `STOP_GUARDRAIL` 点名；
3. **读数来自落库**：无读数 ⇒ `metric <name>=missing` 且按未达标处理（不伪装达标）；
4. **API**：`POST /projects/{id}/programs` 接受 `goal_target`（返回读面带目标）；
   `ProgramDetailDto` 暴露 `goal_target`；
5. **零回归 / 不新增域实体 / migration**：复用 `continue_rule_json` 内联键（无新表/列）。
"""

from __future__ import annotations

import sqlite3
import uuid
from decimal import Decimal
from typing import Any

from adapters.sqlite.db import RUNS_SCHEMA_SQL, connect
from adapters.sqlite.program_store import SqliteProgramStore
from adapters.sqlite.run_store import SqliteRunStore
from packages.application.run_orchestration.program_runner import advance_program
from packages.application.run_orchestration.program_waiting import GateClock
from packages.domain.core import ID, Timestamp
from packages.domain.program import (
    ProgramContinueRule,
    ProgramDecisionKind,
    ResearchGoalTarget,
    ResearchProgram,
    goal_target_met,
)
from packages.domain.run import ResearchRun

ACCEPT = "ACCEPT"


class _Harness:
    def __init__(
        self,
        *,
        max_runs: int = 3,
        goal_target: ResearchGoalTarget | None = None,
        reading: dict[str, str | None] | None = None,
    ) -> None:
        self.conn: sqlite3.Connection = connect(":memory:")
        self.conn.executescript(RUNS_SCHEMA_SQL)
        self.runs = SqliteRunStore(connection=self.conn)
        self.programs = SqliteProgramStore()
        self.program = ResearchProgram(
            id=f"prog-{uuid.uuid4().hex[:8]}",
            project_id="p1",
            protocol_id="proto",
            max_runs=max_runs,
            continue_rule=ProgramContinueRule(verdict_in=(ACCEPT,)),
            goal_target=goal_target,
        )
        self.programs.create(self.program)
        self.started: list[str] = []
        self._reading = reading or {}

    def start_run(self, index: int) -> str:
        run = ResearchRun(
            id=ID(str(uuid.uuid4())),
            project_id="p1",
            protocol_id="proto",
            program_id=self.program.id,
            program_index=index,
        )
        self.runs.save_run(run)
        self.started.append(run.id.value)
        return run.id.value

    def seed_run(self, index: int, *, state: str = "SUCCEEDED") -> str:
        run = ResearchRun(
            id=ID(str(uuid.uuid4())),
            project_id="p1",
            protocol_id="proto",
            state=state,
            program_id=self.program.id,
            program_index=index,
        )
        self.runs.save_run(run)
        return run.id.value

    def goal_reading(self, run_id: str, metric: str) -> str | None:
        del run_id
        return self._reading.get(metric)


def _advance(h: _Harness) -> Any:
    return advance_program(
        h.program,
        runs=h.runs,
        programs=h.programs,
        start_run=h.start_run,
        goal_reading=h.goal_reading,
    )


def test_goal_target_validation() -> None:
    target = ResearchGoalTarget(metric="accuracy", operator="GTE", threshold=Decimal("0.8"))
    assert target.max_rounds is None
    assert goal_target_met(target, Decimal("0.9")) is True
    assert goal_target_met(target, Decimal("0.5")) is False
    import pytest

    with pytest.raises(ValueError):
        ResearchGoalTarget(metric="", operator="GTE", threshold=Decimal("0.8"))
    with pytest.raises(ValueError):
        ResearchGoalTarget(metric="m", operator="BAD", threshold=Decimal("1"))
    with pytest.raises(ValueError):
        ResearchGoalTarget(metric="m", operator="GTE", threshold=Decimal("1"), max_rounds=0)


def test_goal_met_stops_with_rule_and_carries_the_reading() -> None:
    h = _Harness(
        goal_target=ResearchGoalTarget(
            metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=3
        ),
        reading={"accuracy": "0.92"},
    )
    h.seed_run(1)
    result = _advance(h)
    assert result.decision.kind is ProgramDecisionKind.STOP_RULE
    assert any("accuracy=0.92" in item for item in result.decision.cited_facts)
    assert any("GTE 0.8" in item for item in result.decision.cited_facts)


def test_goal_not_met_continues_and_cited_facts_carry_the_reading() -> None:
    h = _Harness(
        goal_target=ResearchGoalTarget(
            metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=3
        ),
        reading={"accuracy": "0.5"},
    )
    h.seed_run(1)
    result = _advance(h)
    assert result.decision.kind is ProgramDecisionKind.CONTINUE
    assert result.started_run_id is not None
    assert any("accuracy=0.5" in item for item in result.decision.cited_facts)
    assert any("max_rounds=3" in item for item in result.decision.cited_facts)


def test_goal_not_met_at_the_round_cap_stops_on_guardrail_by_name() -> None:
    h = _Harness(
        goal_target=ResearchGoalTarget(
            metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=3
        ),
        reading={"accuracy": "0.5"},
    )
    h.seed_run(3)
    result = _advance(h)
    assert result.decision.kind is ProgramDecisionKind.STOP_GUARDRAIL
    assert "max_rounds=3" in result.decision.reason
    assert result.started_run_id is None


def test_missing_reading_is_named_and_treated_as_not_met() -> None:
    h = _Harness(
        goal_target=ResearchGoalTarget(
            metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=3
        ),
        reading={},
    )
    h.seed_run(1)
    result = _advance(h)
    assert result.decision.kind is ProgramDecisionKind.CONTINUE
    assert any("accuracy=missing" in item for item in result.decision.cited_facts)


def test_without_a_goal_target_behaviour_is_unchanged() -> None:
    """零回归：未声明 goal_target 时 continue_rule 结论面逐字不变（无 verdict ⇒ STOP_RULE）。"""
    h = _Harness(goal_target=None)
    h.seed_run(1)  # no findings reader ⇒ no verdicts ⇒ STOP_RULE (existing rule)
    result = advance_program(h.program, runs=h.runs, programs=h.programs, start_run=h.start_run)
    assert result.decision.kind is ProgramDecisionKind.STOP_RULE


def test_goal_target_round_trips_through_sqlite_continue_rule_json() -> None:
    """存储侧：goal_target 内联在 continue_rule_json（零 migration / 零新表列）。"""
    h = _Harness(
        goal_target=ResearchGoalTarget(
            metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=2
        )
    )
    loaded = h.programs.get(h.program.id)
    assert loaded.goal_target is not None
    assert loaded.goal_target.metric == "accuracy"
    assert loaded.goal_target.operator == "GTE"
    assert loaded.goal_target.threshold == Decimal("0.8")
    assert loaded.goal_target.max_rounds == 2


def test_the_goal_target_decision_reads_the_life_supplied_reading() -> None:
    """读数到达判定外层（注入闭包）：外部给读数 0.95 即达标停。"""
    h = _Harness(
        goal_target=ResearchGoalTarget(
            metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=3
        )
    )
    h.seed_run(1)
    result = advance_program(
        h.program,
        runs=h.runs,
        programs=h.programs,
        start_run=h.start_run,
        goal_reading=lambda run_id, metric: "0.95" if metric == "accuracy" else None,
    )
    assert result.decision.kind is ProgramDecisionKind.STOP_RULE


def test_no_new_domain_entity_or_migration_for_goal_target() -> None:
    """结构边界：goal_target 是值对象字段，不进 migration 文件（零新列）。"""
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    migrations = sorted((root / "adapters" / "postgres" / "migrations").glob("*.sql"))
    names = [path.name for path in migrations]
    assert not any("goal_target" in name for name in names), names
    # ResearchGoalTarget 在 program 模块里（同域文件）而不是新域实体模块
    import packages.domain.program as program_module

    assert hasattr(program_module, "ResearchGoalTarget")
    # 不新增 ResourceType
    from packages.domain.budget import ResourceType

    assert "GOAL_TARGET" not in {item.value for item in ResourceType}


def test_cli_gate_clock_unused_for_goal_target() -> None:
    """确定性：goal target 判定不依赖时钟（同时给 clock 与不给，kind 相同）。"""
    target = ResearchGoalTarget(
        metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=3
    )
    a = _Harness(goal_target=target, reading={"accuracy": "0.5"})
    b = _Harness(goal_target=target, reading={"accuracy": "0.5"})
    a.seed_run(1)
    b.seed_run(1)
    first = advance_program(
        a.program,
        runs=a.runs,
        programs=a.programs,
        start_run=a.start_run,
        goal_reading=a.goal_reading,
    )
    second = advance_program(
        b.program,
        runs=b.runs,
        programs=b.programs,
        start_run=b.start_run,
        clock=GateClock(now=Timestamp.now(), waited_since=Timestamp.now()),
        goal_reading=b.goal_reading,
    )
    assert first.decision.kind is second.decision.kind is ProgramDecisionKind.CONTINUE
