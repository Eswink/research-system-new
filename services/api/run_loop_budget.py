"""三层预算的**只读聚合面**（GOAL-20261129-118 EC-04）。

三层的上限与消耗都来自**既有事实**，本模块只聚合、不记账：

| 层 | 上限 | 消耗 |
| --- | --- | --- |
| L1 `task_retry` | 任务行上合约的 `retry_policy.max_attempts` | usage 条目的 `attempt` |
| L2 `phase_iteration` | `max_iterations` 之和 | `phase.started` 的 `iteration` − 1 |
| L3 `program_run` | `ResearchProgram.max_runs` | run 的 `program_index` |

**硬约束**：不新增 `ResourceType` 成员、不改 `BudgetLedger` 端口、不新建计数器类。
`stop_reason` 只由**算术事实**产生（该层已达/超上限 ⇒ `budget_exhausted`）；
`no_progress` / `human_gate` / `gate_rejected` 是另外三条**不同**的停止理由，
由它们的自有面产生 —— 本面不拿它们表示预算耗尽（判据钉住词汇表与来源）。
"""

from __future__ import annotations

from typing import Any

from services.api.dto.runs import LoopBudgetDto, LoopLayerDto

LAYER_TASK_RETRY = "task_retry"
LAYER_PHASE_ITERATION = "phase_iteration"
LAYER_PROGRAM_RUN = "program_run"

STOP_BUDGET_EXHAUSTED = "budget_exhausted"
STOP_NO_PROGRESS = "no_progress"
STOP_HUMAN_GATE = "human_gate"
STOP_GATE_REJECTED = "gate_rejected"
#: 停止理由的**闭集**（本面只产出 `budget_exhausted`；其余三条各有其面）。
STOP_REASONS: tuple[str, ...] = (
    STOP_BUDGET_EXHAUSTED,
    STOP_NO_PROGRESS,
    STOP_HUMAN_GATE,
    STOP_GATE_REJECTED,
)


def _exhausted(limit: int | None, consumed: int | None) -> str | None:
    """该层已达上限 ⇒ `budget_exhausted`（**层本身**的事实；L1/L2 另由终态收窄）。"""
    if limit is not None and limit > 0 and consumed is not None and consumed >= limit:
        return STOP_BUDGET_EXHAUSTED
    return None


def _stopped(limit: int | None, consumed: int | None, state: str | None) -> str | None:
    """L1/L2：只有**终态非成功**且达上限才是「预算耗尽停跑」。

    成功 run 也可能恰好用满某相的重入次数（在最后一次重入里通过了）——那不是「耗尽
    停跑」。GOAL-118 EC-07 第 1 次真跑实测：`phase_iteration` 在 `SUCCEEDED` 上报了
    `budget_exhausted`，是读面在撒谎。
    """
    if state in (None, "SUCCEEDED", "RUNNING", "PAUSED"):
        return None
    return _exhausted(limit, consumed)


def _task_layer(deps: Any, run_id: str, state: str | None) -> LoopLayerDto:
    rows = deps.projection.list_tasks(run_id) if deps.projection is not None else ()
    declared = [(contract.id, getattr(contract, "retry_policy", None)) for _task, contract in rows]
    limits = [
        (contract_id, policy.max_attempts) for contract_id, policy in declared if policy is not None
    ]
    limit = max((value for _cid, value in limits), default=None)
    consumed = _usage_attempts(deps, run_id, {task.id.value for task, _c in rows})
    source = "contracts=" + ",".join(f"{cid}:{value}" for cid, value in limits)
    if not limits:
        source = "contracts=no declared retry_policy"
    source += "; usage=" + ("none" if consumed is None else f"max attempt={consumed}")
    return LoopLayerDto(
        layer=LAYER_TASK_RETRY,
        limit=limit,
        consumed=consumed,
        source=source,
        stop_reason=_stopped(limit, consumed, state),
    )


def _usage_attempts(deps: Any, run_id: str, task_ids: set[str]) -> int | None:
    budget = getattr(deps, "budget", None)
    if budget is None:
        return None
    entries = [
        entry
        for entry in budget.snapshot().entries
        if entry.run_id == run_id or entry.task_id in task_ids
    ]
    return max((entry.attempt for entry in entries), default=None)


def _declared_phase_limits(run: Any) -> list[tuple[str, int]] | None:
    if run.protocol_body is None:
        return None
    from services.api.protocol_source import parse_frozen_protocol

    try:
        protocol = parse_frozen_protocol(run.protocol_body)
    except (ValueError, KeyError):
        return None
    return [
        (phase.id, int(edge.max_iterations))
        for phase in protocol.phases
        for edge in phase.on_result
        if edge.max_iterations is not None
    ]


def _phase_layer(run: Any, phases: list[Any] | None) -> LoopLayerDto:
    declared = _declared_phase_limits(run)
    if declared is None:
        return LoopLayerDto(
            layer=LAYER_PHASE_ITERATION,
            source="no parseable frozen protocol body",
        )
    # 多相各声明回边时，整次 run 的 L2 上限是**各声明之和**（每条回边独立有界），
    # 消耗是**各相实际重入次数之和**。取 max 会把「两相各重入一次」读成「一次」，
    # 违反 EC-04「消耗等于实际发生次数」。
    limit = sum(value for _pid, value in declared)
    consumed = None
    if phases is not None and any(item.iterations for item in phases):
        consumed = sum(max(item.iterations) - 1 for item in phases if item.iterations)
    source = "on_result=" + (",".join(f"{pid}<={value}" for pid, value in declared) or "none")
    source += f"; total reentries={consumed}"
    return LoopLayerDto(
        layer=LAYER_PHASE_ITERATION,
        limit=limit,
        consumed=consumed,
        source=source,
        stop_reason=_stopped(limit, consumed, getattr(run, "state", None)),
    )


def _program_layer(deps: Any, run: Any) -> LoopLayerDto:
    if not run.program_id:
        return LoopLayerDto(layer=LAYER_PROGRAM_RUN, source="run is not part of a program")
    store = getattr(deps, "program_store", None)
    if store is None:
        return LoopLayerDto(
            layer=LAYER_PROGRAM_RUN,
            source=f"program store unavailable (program {run.program_id})",
        )
    try:
        program = store.get(run.program_id)
    except Exception:  # noqa: BLE001 - 程序行可能已删；读面如实点名「读不到」
        return LoopLayerDto(
            layer=LAYER_PROGRAM_RUN,
            source=f"program {run.program_id} not found",
        )
    limit = int(program.max_runs)
    consumed = run.program_index
    return LoopLayerDto(
        layer=LAYER_PROGRAM_RUN,
        limit=limit,
        consumed=consumed,
        source=f"program {run.program_id} max_runs={limit}; run_index={consumed}",
        stop_reason=_exhausted(limit, consumed),
    )


def run_loop_budget_dto(deps: Any, run: Any, phases: list[Any] | None) -> LoopBudgetDto:
    """一次 run 的三层上限与消耗（只读；`phases` 复用同一次详情读面的结果）。"""
    run_id, state = run.id.value, getattr(run, "state", None)
    return LoopBudgetDto(
        layers=[
            _task_layer(deps, run_id, state),
            _phase_layer(run, phases),
            _program_layer(deps, run),
        ]
    )


__all__ = [
    "LAYER_PHASE_ITERATION",
    "LAYER_PROGRAM_RUN",
    "LAYER_TASK_RETRY",
    "STOP_REASONS",
    "run_loop_budget_dto",
]
