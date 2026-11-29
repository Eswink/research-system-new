"""GOAL-20261129-118 EC-04：三层预算同账读面。

判什么：

- 三层（L1 任务重试 / L2 相迭代 / L3 程序轮次）的上限与消耗**同时**可读，
  且每一项都点名来源；
- 消耗等于实际发生次数（用**不同**的 L1/L2/L3 读数构造，防止一层冒充另一层）；
- `stop_reason` 只取 `budget_exhausted`（本面按算术事实给出）；词汇表里的另外三条
  是不同面的事实，不得在这里混用；
- **零新资源类型 / 零端口变更 / 零新计数器类**：`ResourceType` 成员集合与
  `BudgetLedger` 端口签名逐字钉住；本模块不定义任何类。
"""

from __future__ import annotations

import importlib
import inspect
from types import SimpleNamespace
from typing import Any

from packages.application.ports.budget_ledger import BudgetLedger, LedgerSnapshot
from packages.domain.budget import (
    LedgerCostStatus,
    ResourceType,
    UsageLedgerEntry,
)
from packages.domain.core import ID
from packages.domain.protocol_source import ProtocolBody
from packages.domain.tasks import RetryPolicy
from services.api.dto.runs import LoopLayerDto, PhaseProgressDto
from services.api.run_loop_budget import (
    LAYER_PHASE_ITERATION,
    LAYER_PROGRAM_RUN,
    LAYER_TASK_RETRY,
    STOP_REASONS,
    run_loop_budget_dto,
)

_RUN_ID = "5b6c7d8e-9f0a-4b1c-8d2e-3f4a5b6c7d8e"

_PROTOCOL = """
id: loop_budget_probe_v0_1_0
version: 0.1.0
phases:
  - id: collect
    strategy: single_agent
  - id: report
    strategy: single_agent
    depends_on: [collect]
    on_result:
      - when: gate_rejected
        goto: collect
        max_iterations: 2
"""


class _Task:
    def __init__(self, task_id: str, attempt: int) -> None:
        self.id = ID(task_id)
        self.status = "SUCCEEDED"
        self.attempt = attempt


class _Contract:
    def __init__(self, contract_id: str, max_attempts: int | None) -> None:
        self.id = contract_id
        self.retry_policy = None if max_attempts is None else RetryPolicy(max_attempts=max_attempts)


class _Projection:
    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self._rows = rows

    def list_tasks(self, run_id: str) -> tuple[tuple[Any, Any], ...]:
        assert run_id == _RUN_ID
        return tuple(self._rows)

    def events(self, run_id: str) -> tuple[Any, ...]:
        return ()


class _Budget:
    def __init__(self, attempts: list[int]) -> None:
        self._entries = tuple(
            UsageLedgerEntry(
                entry_id=f"entry-{index}",
                resource_type=ResourceType.AGENT_TURNS,
                quantity=1,
                unit="turn",
                cost_status=LedgerCostStatus.KNOWN,
                source="test",
                occurred_at=__import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc
                ),
                estimated_cost_minor=0,
                run_id=_RUN_ID,
                attempt=attempt,
            )
            for index, attempt in enumerate(attempts, start=1)
        )

    def snapshot(self) -> LedgerSnapshot:
        return LedgerSnapshot(entries=self._entries)


class _Program:
    max_runs = 3


class _ProgramStore:
    def get(self, program_id: str) -> _Program:
        assert program_id == "prog-1"
        return _Program()


def _body() -> ProtocolBody:
    from packages.domain.core import Digest

    return ProtocolBody(text=_PROTOCOL, digest=Digest.of_bytes(_PROTOCOL.encode("utf-8")))


def _run(*, program: bool = True, state: str = "FAILED") -> Any:
    return SimpleNamespace(
        id=ID(_RUN_ID),
        state=state,
        protocol_body=_body(),
        program_id="prog-1" if program else None,
        program_index=3 if program else None,
    )


def _deps(*, attempts: list[int] | None = None) -> Any:
    rows = [
        (_Task(str(ID.generate().value), 1), _Contract("research", 2)),
        (_Task(str(ID.generate().value), 2), _Contract("review", 2)),
    ]
    return SimpleNamespace(
        projection=_Projection(rows),
        budget=_Budget(attempts if attempts is not None else [1, 2]),
        program_store=_ProgramStore(),
    )


def _phases() -> list[PhaseProgressDto]:
    return [PhaseProgressDto(phase_id="report", iterations=[1, 2, 3])]


def _layers(dto: Any) -> dict[str, LoopLayerDto]:
    return {layer.layer: layer for layer in dto.layers}


def _problems(dto: Any) -> list[str]:
    """三层读数与**各自事实**对账（同一谓词用于正例与反向按压）。"""
    layers = _layers(dto)
    if set(layers) != {LAYER_TASK_RETRY, LAYER_PHASE_ITERATION, LAYER_PROGRAM_RUN}:
        return [f"三层不齐：{sorted(layers)}"]
    expected = {
        LAYER_TASK_RETRY: (2, 2),  # retry_policy.max_attempts=2；usage 的最大 attempt=2
        LAYER_PHASE_ITERATION: (2, 2),  # max_iterations=2；iteration [1,2,3] ⇒ 重入 2 次
        LAYER_PROGRAM_RUN: (3, 3),  # program.max_runs=3；run 序号 3
    }
    problems: list[str] = []
    for name, (limit, consumed) in expected.items():
        layer = layers[name]
        if (layer.limit, layer.consumed) != (limit, consumed):
            actual = (layer.limit, layer.consumed)
            problems.append(f"{name} 读数不对：limit/consumed={actual}，期望 {(limit, consumed)}")
        if layer.stop_reason != "budget_exhausted":
            problems.append(f"{name} 已达上限却没点名 budget_exhausted：{layer.stop_reason!r}")
        if not layer.source:
            problems.append(f"{name} 没点名来源")
    return problems


def test_three_layers_are_read_from_their_own_facts() -> None:
    dto = run_loop_budget_dto(_deps(), _run(), _phases())
    assert _problems(dto) == []


def test_a_run_without_a_program_reads_none_not_zero() -> None:
    dto = run_loop_budget_dto(_deps(), _run(program=False), _phases())
    program = _layers(dto)[LAYER_PROGRAM_RUN]
    assert program.limit is None and program.consumed is None
    assert program.stop_reason is None
    assert "not part of a program" in program.source


def test_no_frozen_protocol_body_names_the_gap_instead_of_guessing() -> None:
    run = _run()
    run.protocol_body = None
    phase = _layers(run_loop_budget_dto(_deps(), run, None))[LAYER_PHASE_ITERATION]
    assert phase.limit is None and phase.consumed is None
    assert "no parseable frozen protocol body" in phase.source


def test_l2_consumed_never_reads_l1_usage_attempts() -> None:
    """按压：把 L1/L2 的消耗互换 ⇒ 同一条对账谓词判红（一层冒充另一层被抓）。"""
    dto = run_loop_budget_dto(_deps(), _run(), _phases())
    assert _problems(dto) == []
    layers = _layers(dto)
    swapped = SimpleNamespace(
        layers=[
            layers[LAYER_TASK_RETRY].model_copy(update={"consumed": 2}),
            layers[LAYER_PHASE_ITERATION].model_copy(update={"consumed": 1}),
            layers[LAYER_PROGRAM_RUN],
        ]
    )
    problems = _problems(swapped)
    assert any(LAYER_PHASE_ITERATION in problem for problem in problems), problems


def test_the_resource_type_members_are_unchanged() -> None:
    """EC-04 反证臂：新增一个 `ResourceType` 成员 ⇒ 本条红（三层消耗只做聚合）。"""
    assert tuple(item.value for item in ResourceType) == (
        "MODEL_TOKENS",
        "MODEL_REQUESTS",
        "MODEL_COST",
        "EVALUATION_SCORER",
        "TOOL_REQUESTS",
        "TOOL_COST",
        "CPU_TIME",
        "GPU_TIME",
        "MEMORY",
        "STORAGE",
        "NETWORK",
        "WALL_CLOCK",
        "AGENT_TURNS",
        "PARALLELISM",
    )


def test_the_budget_ledger_port_signatures_are_unchanged() -> None:
    """EC-04 反证臂：改 `BudgetLedger` 端口签名 ⇒ 本条红。"""
    assert str(inspect.signature(BudgetLedger.reserve)) == (
        "(self, reservations: 'tuple[BudgetReservation, ...]', policy: 'BudgetPolicy') -> 'str'"
    )
    assert str(inspect.signature(BudgetLedger.release)) == (
        "(self, reservation_ref: 'str') -> 'None'"
    )
    assert str(inspect.signature(BudgetLedger.record_usage)) == (
        "(self, entry: 'UsageLedgerEntry') -> 'None'"
    )
    assert str(inspect.signature(BudgetLedger.record_usage_batch)) == (
        "(self, entries: 'tuple[UsageLedgerEntry, ...]') -> 'tuple[str, ...]'"
    )
    assert str(inspect.signature(BudgetLedger.snapshot)) == "(self) -> 'LedgerSnapshot'"


def test_this_module_opens_no_counter_class() -> None:
    """EC-04 反证臂：在聚合面新开计数器类 ⇒ 本条红（三层消耗只做聚合）。"""
    module = importlib.import_module("services.api.run_loop_budget")
    defined = [
        name
        for name, value in vars(module).items()
        if isinstance(value, type) and value.__module__ == module.__name__
    ]
    assert defined == []


def test_a_successful_run_is_not_reported_as_budget_exhausted() -> None:
    """真跑实测（EC-07 第 1 次）：成功 run 在最后一次重入里通过 ⇒ 不是「耗尽停跑」。"""
    dto = run_loop_budget_dto(_deps(), _run(state="SUCCEEDED"), _phases())
    layers = _layers(dto)
    assert layers[LAYER_TASK_RETRY].stop_reason is None
    assert layers[LAYER_PHASE_ITERATION].stop_reason is None
    assert layers[LAYER_PHASE_ITERATION].consumed == 2


def test_the_stop_reason_vocabulary_keeps_the_other_three_distinct() -> None:
    """预算耗尽与「无进展 / 人工闸门 / 判负终止」是**四个**不同的事实。"""
    assert STOP_REASONS == ("budget_exhausted", "no_progress", "human_gate", "gate_rejected")
    dto = run_loop_budget_dto(_deps(), _run(), _phases())
    assert {layer.stop_reason for layer in dto.layers} <= {None, "budget_exhausted"}


#: 两个相各声明一条回边（上限 2 + 1）。**上限与消耗都取和**：
#: 取 max 会把「两相各重入一次」读成「一次」（GOAL-118 独立复检抓到的口径缺陷）。
_SUM_PROTOCOL = """
id: loop_budget_sum_probe_v0_1_0
version: 0.1.0
phases:
  - id: collect
    strategy: single_agent
  - id: draft
    strategy: single_agent
    depends_on: [collect]
    on_result:
      - when: gate_rejected
        goto: collect
        max_iterations: 2
  - id: report
    strategy: single_agent
    depends_on: [draft]
    on_result:
      - when: gate_rejected
        goto: draft
        max_iterations: 1
"""


def _sum_run(state: str = "FAILED") -> Any:
    from packages.domain.core import Digest

    return SimpleNamespace(
        id=ID(_RUN_ID),
        state=state,
        protocol_body=ProtocolBody(
            text=_SUM_PROTOCOL, digest=Digest.of_bytes(_SUM_PROTOCOL.encode("utf-8"))
        ),
        program_id=None,
        program_index=None,
    )


def test_l2_sums_every_declared_back_edge_instead_of_taking_the_max() -> None:
    phases = [
        PhaseProgressDto(phase_id="draft", iterations=[1, 2, 3]),
        PhaseProgressDto(phase_id="report", iterations=[1, 2]),
    ]

    layer = _layers(run_loop_budget_dto(_deps(), _sum_run(), phases))[LAYER_PHASE_ITERATION]

    # 上限 = 2 + 1；消耗 = (3−1) + (2−1) = 3。取 max 会得到 (2, 2)。
    assert (layer.limit, layer.consumed) == (3, 3)
    assert "total reentries=3" in layer.source
    assert layer.stop_reason == "budget_exhausted"


def test_l2_sum_is_not_exhausted_before_the_sum_is_reached() -> None:
    phases = [
        PhaseProgressDto(phase_id="draft", iterations=[1, 2]),
        PhaseProgressDto(phase_id="report", iterations=[1, 2]),
    ]

    layer = _layers(run_loop_budget_dto(_deps(), _sum_run(), phases))[LAYER_PHASE_ITERATION]

    assert (layer.limit, layer.consumed) == (3, 2)
    assert layer.stop_reason is None
