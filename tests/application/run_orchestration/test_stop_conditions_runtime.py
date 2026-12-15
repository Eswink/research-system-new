"""GOAL-20261215-127 EC-03：`StopConditions` 的**运行期消费**（W-6）。

**它补哪一格**：`StopConditions`（`max_iterations` / `budget_exhausted`）此前在解析 /
编译 / preflight 三段落里都有，运行期零消费（GOAL-118 `W-6`）⇒ 声明是装饰。

**判五件事**（每条有反证臂）：

1. `stop_conditions: max_iterations` 生效：声明 `max_iterations: 1` 的相在第二次重入被
   拒（run `FAILED`，消息逐字点名 `stop_conditions max_iterations exhausted` 与该相）；
2. `stop_conditions: budget_exhausted: true` 生效：`BudgetLedger` 本 run 用量触及
   `budgets.yaml` 的 `hard_limits` ⇒ 拒重入，消息点名 `stop_conditions budget_exhausted`
   与触顶键；
3. 反证：未触发硬限（用量低于硬限 / 未声明 budget_exhausted / 无策略）⇒ 照常重入；
4. 未声明 `stop_conditions` 的协议/相行为逐字节不变（既有回边行为照旧，无新增拒绝）；
5. 读面语义：`run_loop_budget` 的 `stop_reason` 仍只在终态非成功且达上限时报
   `budget_exhausted`（成功 run 不用满不报，既有判据不撒谎）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeBudgetLedger
from packages.application.run_orchestration.phase_runner import execute_phases
from packages.application.run_orchestration.stop_conditions_runtime import (
    stop_condition_refusal,
    usage_at_hard_limit,
)
from packages.domain.budget import (
    BudgetPolicy,
    LedgerCostStatus,
    LedgerQuantityStatus,
    ResourceType,
    UsageLedgerEntry,
)
from packages.domain.core import Timestamp
from packages.domain.protocols import CompiledStopCondition
from packages.domain.run_state import ResearchRunState
from tests.application.run_orchestration.test_back_edge_execution import (
    _RUN_ID,
    _ctx,
    _deps,
    _scripted_runner,
    _spec,
    _state,
)


def _policy(**hard_limits: int) -> BudgetPolicy:
    return BudgetPolicy(id="low_cost", hard_limits=dict(hard_limits))


def _usage_entry(
    *, run_id: str = _RUN_ID, resource_type: ResourceType, quantity: int, entry_id: str
) -> UsageLedgerEntry:
    return UsageLedgerEntry(
        entry_id=entry_id,
        resource_type=resource_type,
        quantity=quantity,
        unit="tokens",
        cost_status=LedgerCostStatus.UNKNOWN,
        source="test:usage",
        occurred_at=Timestamp.now().value,
        run_id=run_id,
    )


def _ledger_with(*entries: UsageLedgerEntry) -> FakeBudgetLedger:
    ledger = FakeBudgetLedger()
    for entry in entries:
        ledger.record_usage(entry)
    return ledger


# ─────────────────────────────── 1. max_iterations 消费


def test_max_iterations_one_refuses_the_second_reentry_with_a_named_reason(
    monkeypatch: Any,
) -> None:
    """`stop_conditions: max_iterations: 1` ⇒ 首次判负后想重入被拒，消息点名该相与理由。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    state = _state(max_iterations=1)
    state.stop_conditions = {
        "report": CompiledStopCondition(phase_id="report", max_iterations=1, budget_exhausted=False)
    }
    outcome = execute_phases(
        _deps(published, store, state),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )
    assert outcome.state == ResearchRunState.State.FAILED
    assert "stop_conditions max_iterations exhausted" in outcome.message, outcome.message
    assert "phase report" in outcome.message, outcome.message
    assert "max_iterations 1" in outcome.message, outcome.message


def test_without_stop_conditions_the_same_reentry_still_completes(monkeypatch: Any) -> None:
    """反证：同一协议/同一状态但**未声明** stop_conditions ⇒ 重入照常、run SUCCEEDED。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    outcome = execute_phases(
        _deps(published, store, _state(max_iterations=1)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )
    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome


# ─────────────────────────────── 2. budget_exhausted 硬限


def test_budget_exhausted_refuses_reentry_when_usage_reaches_a_hard_limit(
    monkeypatch: Any,
) -> None:
    """用量触及 `hard_limits` ⇒ 拒重入，消息点名 `budget_exhausted` 与触顶键。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    state = _state(max_iterations=1)
    state.stop_conditions = {
        "report": CompiledStopCondition(
            phase_id="report", max_iterations=None, budget_exhausted=True
        )
    }
    ledger = _ledger_with(
        _usage_entry(resource_type=ResourceType.TOOL_REQUESTS, quantity=100, entry_id="e-1")
    )
    deps = replace(
        _deps(published, store, state),
        budget=ledger,
        budget_policy=_policy(tool_requests=100),
    )
    outcome = execute_phases(deps, _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))))
    assert outcome.state == ResearchRunState.State.FAILED
    assert "stop_conditions budget_exhausted" in outcome.message, outcome.message
    assert "tool_requests" in outcome.message, outcome.message


def test_budget_exhausted_does_not_fire_below_the_hard_limit(monkeypatch: Any) -> None:
    """反证：用量低于硬限 ⇒ 不触顶，重入照常（run SUCCEEDED）。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [4]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    state = _state(max_iterations=1)
    state.stop_conditions = {
        "report": CompiledStopCondition(
            phase_id="report", max_iterations=None, budget_exhausted=True
        )
    }
    ledger = _ledger_with(
        _usage_entry(resource_type=ResourceType.TOOL_REQUESTS, quantity=99, entry_id="e-1")
    )
    deps = replace(
        _deps(published, store, state),
        budget=ledger,
        budget_policy=_policy(tool_requests=100),
    )
    outcome = execute_phases(deps, _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))))
    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome


def test_budget_exhausted_without_a_policy_does_not_refuse(monkeypatch: Any) -> None:
    """反证：未注入策略（无硬限可判）⇒ 不拒（不猜默认值）。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [5]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    state = _state(max_iterations=1)
    state.stop_conditions = {
        "report": CompiledStopCondition(
            phase_id="report", max_iterations=None, budget_exhausted=True
        )
    }
    ledger = _ledger_with(
        _usage_entry(resource_type=ResourceType.TOOL_REQUESTS, quantity=1000, entry_id="e-1")
    )
    deps = replace(_deps(published, store, state), budget=ledger)
    outcome = execute_phases(deps, _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))))
    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome


def test_budget_exhausted_not_declared_ignores_hard_limit(monkeypatch: Any) -> None:
    """反证：相声明了 stop_conditions 但 `budget_exhausted: false` ⇒ 硬限触顶也不拒。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [6]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    state = _state(max_iterations=2)
    state.stop_conditions = {
        "report": CompiledStopCondition(
            phase_id="report", max_iterations=None, budget_exhausted=False
        )
    }
    ledger = _ledger_with(
        _usage_entry(resource_type=ResourceType.TOOL_REQUESTS, quantity=1000, entry_id="e-1")
    )
    deps = replace(
        _deps(published, store, state),
        budget=ledger,
        budget_policy=_policy(tool_requests=100),
    )
    outcome = execute_phases(deps, _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))))
    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome


# ─────────────────────────────── 3. 纯函数判据


def test_usage_at_hard_limit_aggregates_per_run_only() -> None:
    """硬限只看**本 run** 的条目；别的 run 的用量不算进来。"""
    other_run = "00000000-0000-4000-8000-000000000000"
    ledger = _ledger_with(
        _usage_entry(resource_type=ResourceType.TOOL_REQUESTS, quantity=100, entry_id="e-1"),
        _usage_entry(
            run_id=other_run,
            resource_type=ResourceType.TOOL_REQUESTS,
            quantity=10,
            entry_id="e-2",
        ),
    )
    policy = _policy(tool_requests=100)
    assert usage_at_hard_limit(ledger, run_id=_RUN_ID, policy=policy)
    assert not usage_at_hard_limit(ledger, run_id=other_run, policy=policy)
    assert not usage_at_hard_limit(ledger, run_id="no-such-run", policy=policy)


def test_usage_at_hard_limit_ignores_unknown_quantity_entries() -> None:
    """`UNKNOWN` 量（无法计量）按 0 不计 —— 不把「无法计量」伪装成已达上限。"""
    entry = UsageLedgerEntry(
        entry_id="e-u",
        resource_type=ResourceType.TOOL_REQUESTS,
        quantity=0,
        unit="requests",
        cost_status=LedgerCostStatus.UNKNOWN,
        source="test:usage",
        occurred_at=Timestamp.now().value,
        run_id=_RUN_ID,
        quantity_status=LedgerQuantityStatus.UNKNOWN,
        unavailable_reason="not observable",
    )
    ledger = _ledger_with(entry)
    assert not usage_at_hard_limit(ledger, run_id=_RUN_ID, policy=_policy(tool_requests=1))


def test_stop_condition_refusal_names_which_condition_tripped() -> None:
    """纯函数：max_iterations / budget_exhausted 各自点名（互不混淆）。"""
    maxed = stop_condition_refusal(
        phase_id="report",
        max_iterations=1,
        entries=1,
        budget_exhausted=False,
        at_hard_limit=(),
    )
    assert maxed is not None and "max_iterations exhausted" in maxed, maxed
    assert "report" in maxed
    assert (
        stop_condition_refusal(
            phase_id="report",
            max_iterations=2,
            entries=1,
            budget_exhausted=False,
            at_hard_limit=(),
        )
        is None
    )
    budgeted = stop_condition_refusal(
        phase_id="report",
        max_iterations=None,
        entries=1,
        budget_exhausted=True,
        at_hard_limit=("tool_requests (used 100 >= hard limit 100)",),
    )
    assert budgeted is not None and "budget_exhausted" in budgeted, budgeted
    assert "tool_requests" in budgeted


# ─────────────────────────────── 4. 读面语义不撒谎


def test_successful_run_does_not_report_budget_exhausted() -> None:
    """成功 run 即使恰好用满 phase 迭代次数，`stop_reason` 也不报 `budget_exhausted`。"""

    from services.api.run_loop_budget import STOP_BUDGET_EXHAUSTED, _stopped

    assert _stopped(3, 3, "SUCCEEDED") is None
    assert _stopped(3, 3, "FAILED") == STOP_BUDGET_EXHAUSTED
    assert _stopped(3, 2, "FAILED") is None
