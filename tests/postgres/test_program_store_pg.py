"""PG 程序面存储（GOAL-20261008-037 EC-01）：程序往返、决策 append-only、run 归属查询。

跑在 live PG 上（`postgres` 标记）；语义与 `SqliteProgramStore` / `SqliteRunStore`
同一份口径（两边都实现同一 Port）。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from adapters.postgres.db import migrate
from adapters.postgres.program_store import PostgresProgramStore
from adapters.postgres.run_store import PostgresRunStore
from packages.domain.core import ID, Timestamp
from packages.domain.program import (
    ProgramContinueRule,
    ProgramDecision,
    ProgramDecisionKind,
    ResearchProgram,
)
from packages.domain.run import ResearchRun

pytestmark = pytest.mark.postgres


def _dsn() -> str:
    import os

    return os.environ.get(
        "RESEARCHOS_POSTGRES_DSN",
        "postgresql://research_os:research_os_m14_test@localhost:15432/research_os",
    )


def _clean() -> None:
    import psycopg

    migrate(_dsn())
    conn = psycopg.connect(_dsn(), autocommit=True)
    conn.execute("TRUNCATE research_programs, program_decisions CASCADE")
    conn.execute("TRUNCATE runs CASCADE")
    conn.commit()
    conn.close()


def test_program_and_decisions_round_trip_on_pg() -> None:
    _clean()
    store = PostgresProgramStore(dsn=_dsn())
    program_id = f"prog-{uuid.uuid4().hex[:8]}"
    store.create(
        ResearchProgram(
            id=program_id,
            project_id="p1",
            protocol_id="proto",
            max_runs=2,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
        )
    )
    loaded = store.get(program_id)
    assert loaded.max_runs == 2
    assert loaded.continue_rule.verdict_in == ("ACCEPT",)

    at = Timestamp(datetime(2026, 10, 8, 12, 0, 0, tzinfo=timezone.utc))
    first = ProgramDecision(
        program_id=program_id,
        after_index=1,
        kind=ProgramDecisionKind.CONTINUE,
        reason="verdict ACCEPT 命中规则",
        cited_run_id="run-1",
        cited_facts=("verdict ACCEPT",),
        decided_at=at,
    )
    store.record_decision(first)
    store.record_decision(first)  # 自然键重复 ⇒ 幂等空操作
    decisions = store.decisions_of(program_id)
    assert len(decisions) == 1
    assert decisions[0].cited_facts == ("verdict ACCEPT",)
    store.close()


def test_human_gate_round_trips_and_defaults_to_no_gate_on_pg() -> None:
    """GOAL-20261010-046 EC-02：**PG 侧**的闸门往返 —— 与 SQLite 同一份契约。

    两臂逐条（与 SQLite 那份逐字同形）：声明的 `human_gate_at_index=2` 读回来的就是 2；
    未声明的读回 `None`（`NULL` = **不设闸门**，不是被回填出来的某个序号）。
    """
    _clean()
    store = PostgresProgramStore(dsn=_dsn())
    gated = f"prog-gated-{uuid.uuid4().hex[:8]}"
    ungated = f"prog-ungated-{uuid.uuid4().hex[:8]}"
    store.create(
        ResearchProgram(
            id=gated,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
            human_gate_at_index=2,
        )
    )
    store.create(
        ResearchProgram(
            id=ungated,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
        )
    )
    assert store.get(gated).human_gate_at_index == 2
    assert store.get(ungated).human_gate_at_index is None
    store.close()


def test_the_multi_point_gate_round_trips_and_defaults_to_no_gate_on_pg() -> None:
    """GOAL-20261011-055 EC-02：**PG 侧**的多点闸门往返 —— 与 SQLite 同一份契约。

    两臂逐条（与 SQLite 那份逐字同形）：声明的 `human_gate_at_indexes=(1, 3)`
    读回来的就是那一组（**顺序保持**）；未声明的读回 `None`
    （`NULL` = **未声明**，不是被回填出来的空数组 —— 后者与「坏声明」在落库层分不开）。
    """
    _clean()
    store = PostgresProgramStore(dsn=_dsn())
    declared = f"prog-multi-{uuid.uuid4().hex[:8]}"
    undeclared = f"prog-ungated-{uuid.uuid4().hex[:8]}"
    store.create(
        ResearchProgram(
            id=declared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
            human_gate_at_indexes=(1, 3),
        )
    )
    store.create(
        ResearchProgram(
            id=undeclared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
        )
    )
    assert store.get(declared).human_gate_at_indexes == (1, 3)
    assert store.get(undeclared).human_gate_at_indexes is None
    store.close()


def test_run_program_association_queries_on_pg() -> None:
    _clean()
    store = PostgresRunStore(dsn=_dsn())
    program_id = f"prog-{uuid.uuid4().hex[:8]}"

    def _run(index: int) -> ResearchRun:
        return ResearchRun(
            id=ID(str(uuid.uuid4())),
            project_id="p1",
            protocol_id="proto",
            program_id=program_id,
            program_index=index,
        )

    second, first = _run(2), _run(1)
    store.save_run(second)
    store.save_run(first)
    ordered = store.for_program(program_id)
    assert [r.program_index for r in ordered] == [1, 2]
    assert store.for_program("prog-missing") == ()
    store.close()


def test_the_nudge_bound_round_trips_and_defaults_to_undeclared_on_pg() -> None:
    """GOAL-20261012-059 EC-02：**PG 侧**的超期界往返 —— 与 SQLite 同一份契约。

    两臂逐条（与 SQLite 那份逐字同形）：声明的 `gate_nudge_after_seconds=60`
    读回来的就是 60；未声明的读回 `None`（`NULL` = **未声明**，不是被回填出来的 `0`
    —— 域层把「未声明」与「坏界」分成两件事，落库层必须分得开）。
    """
    _clean()
    store = PostgresProgramStore(dsn=_dsn())
    declared = f"prog-bound-{uuid.uuid4().hex[:8]}"
    undeclared = f"prog-nobound-{uuid.uuid4().hex[:8]}"
    store.create(
        ResearchProgram(
            id=declared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
            gate_nudge_after_seconds=60,
        )
    )
    store.create(
        ResearchProgram(
            id=undeclared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
        )
    )
    assert store.get(declared).gate_nudge_after_seconds == 60
    assert store.get(undeclared).gate_nudge_after_seconds is None
    store.close()


def test_the_hybrid_gate_round_trips_on_pg() -> None:
    """GOAL-20261012-060 EC-02：**PG 侧**的混合式往返 —— 与 SQLite 同一份契约。

    两臂逐条（与 SQLite 那份逐字同形）：声明了 ⇒ 两维原样读回；未声明 ⇒ `None`
    （两列 `NULL` = **未声明**，不是空对象）。
    """
    from packages.domain.program import HybridGateDeclaration

    _clean()
    store = PostgresProgramStore(dsn=_dsn())
    declared = f"prog-hybrid-{uuid.uuid4().hex[:8]}"
    undeclared = f"prog-nohybrid-{uuid.uuid4().hex[:8]}"
    store.create(
        ResearchProgram(
            id=declared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
            human_gate_hybrid=HybridGateDeclaration(at_indexes=(1, 3), on_verdicts=("REJECT",)),
        )
    )
    store.create(
        ResearchProgram(
            id=undeclared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
        )
    )
    back = store.get(declared)
    assert back.human_gate_hybrid is not None
    assert back.human_gate_hybrid.at_indexes == (1, 3)
    assert back.human_gate_hybrid.on_verdicts == ("REJECT",)
    assert store.get(undeclared).human_gate_hybrid is None
    store.close()


def test_goal_target_round_trips_on_pg() -> None:
    """GOAL-20261220-131 EC-06：PG 侧 goal target 内联在 `continue_rule_json`（零 migration）。"""
    from decimal import Decimal

    from packages.domain.program import ResearchGoalTarget

    _clean()
    store = PostgresProgramStore(dsn=_dsn())
    declared = f"prog-goal-{uuid.uuid4().hex[:8]}"
    undeclared = f"prog-nogoal-{uuid.uuid4().hex[:8]}"
    store.create(
        ResearchProgram(
            id=declared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
            goal_target=ResearchGoalTarget(
                metric="accuracy", operator="GTE", threshold=Decimal("0.8"), max_rounds=2
            ),
        )
    )
    store.create(
        ResearchProgram(
            id=undeclared,
            project_id="p1",
            protocol_id="proto",
            max_runs=3,
            continue_rule=ProgramContinueRule(verdict_in=("ACCEPT",)),
        )
    )
    back = store.get(declared).goal_target
    assert back is not None
    assert (back.metric, back.operator, back.threshold, back.max_rounds) == (
        "accuracy",
        "GTE",
        Decimal("0.8"),
        2,
    )
    assert store.get(undeclared).goal_target is None
    store.close()
