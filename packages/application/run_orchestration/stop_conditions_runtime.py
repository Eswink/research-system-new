"""`StopConditions` 的**运行期消费**（GOAL-20261215-127 EC-03；收 GOAL-118 `W-6`）。

**它补哪一格**：`StopConditions`（`max_iterations` / `budget_exhausted`）在解析、
编译、preflight 三段落里都有，但**运行期零消费**（GOAL-118 建档实测）⇒ 声明是装饰。
本模块把两件事变成运行期可判的**回边拒绝理由**：

1. `max_iterations`：本相声明的迭代上限；已进入次数达到上限 ⇒ 拒重入并**点名**理由；
2. `budget_exhausted: true`：声明了预算硬停的相，在 `BudgetLedger` 的**本 run 用量**
   触及 `budgets.yaml` 硬限（`BudgetPolicy.hard_limits`）时 ⇒ 拒重入并**点名**理由。

**为什么要点名的理由**：「拒重入」不能只表现为「又一次普通失败」——读面（`run.failed`
的 message）必须能区分「回边次数用尽」（`on_result.max_iterations`）与
「停止条件触顶」（`StopConditions`）与「预算触顶」。这条理由逐字进失败消息。

**为什么不改读面语义**：`run_loop_budget` 的 `stop_reason` 只由**算术事实**产生
（`budget_exhausted` 只在终态非成功且达上限时给出；成功 run 不用满不报）。本模块只
产出**拒重入的理由**，不改 `run_loop_budget` 的既有判定。

**度量口径（`usage_at_hard_limit`）**：只读 `BudgetLedger.snapshot().entries` 中
**本 run**（`entry.run_id == run_id`）的条目，按 `ResourceType` 聚合后与策略的
`hard_limits` 比较（键名用 `budgets.yaml` 加载器给出的那套：`model_input_tokens` /
`model_output_tokens` / `model_requests` / `model_cost_minor` / `cpu_seconds` /
`gpu_seconds` / `tool_requests` / `wall_clock_seconds` / `agent_sessions`）。
`UNKNOWN` 量（`quantity_status is UNKNOWN`）按 0 不计——不把「无法计量」伪装成 0 已达上限。
"""

from __future__ import annotations

from typing import Any

from packages.domain.budget import BudgetPolicy, LedgerQuantityStatus, ResourceType

#: `ResourceType` → 它在 `BudgetPolicy.hard_limits` 里的键（与 `resource_loaders` 同源）。
_RESOURCE_LIMIT_KEYS: dict[ResourceType, tuple[str, ...]] = {
    ResourceType.MODEL_TOKENS: ("model_input_tokens", "model_output_tokens"),
    ResourceType.MODEL_REQUESTS: ("model_requests",),
    ResourceType.MODEL_COST: ("model_cost_minor",),
    ResourceType.TOOL_REQUESTS: ("tool_requests",),
    ResourceType.CPU_TIME: ("cpu_seconds",),
    ResourceType.GPU_TIME: ("gpu_seconds",),
    ResourceType.WALL_CLOCK: ("wall_clock_seconds",),
    ResourceType.PARALLELISM: ("agent_sessions",),
}


def _run_entries(ledger: Any, run_id: str) -> tuple[Any, ...]:
    if ledger is None:
        return ()
    snapshot = ledger.snapshot()
    entries = getattr(snapshot, "entries", ())
    return tuple(entry for entry in entries if str(getattr(entry, "run_id", "") or "") == run_id)


def _usage_totals(entries: tuple[Any, ...]) -> dict[ResourceType, float]:
    """本 run 各类资源的累计用量（`UNKNOWN` 量不计——不把「无法计量」当 0）。"""
    totals: dict[ResourceType, float] = {}
    for entry in entries:
        if getattr(entry, "quantity_status", LedgerQuantityStatus.KNOWN) is (
            LedgerQuantityStatus.UNKNOWN
        ):
            continue
        resource_type = getattr(entry, "resource_type", None)
        if not isinstance(resource_type, ResourceType):
            continue
        quantity = getattr(entry, "quantity", 0)
        try:
            value = float(quantity)
        except (TypeError, ValueError):
            continue
        totals[resource_type] = totals.get(resource_type, 0.0) + value
    return totals


def usage_at_hard_limit(
    ledger: Any, *, run_id: str, policy: BudgetPolicy | None
) -> tuple[str, ...]:
    """本 run 用量已达 `BudgetPolicy.hard_limits` 的键（空 = 未触顶 / 无策略）。

    只判**已达**（`>=`）——预算是「最多可以用这么多」，用满即触顶。
    返回触顶的键名（排序、逐字可读），供点名理由使用。
    """
    if policy is None or not policy.hard_limits:
        return ()
    totals = _usage_totals(_run_entries(ledger, run_id))
    reached: list[str] = []
    for resource_type, quantity in totals.items():
        keys = _RESOURCE_LIMIT_KEYS.get(resource_type)
        if not keys:
            continue
        for key in keys:
            limit = policy.hard_limits.get(key)
            if limit is None:
                continue
            if limit <= 0:
                # `0` 上限：任何正用量即触顶（`budgets.yaml` 里 `max_gpu_hours: 0` 就是
                # 「此配置不允许用 GPU」的声明形态）。
                if quantity > 0:
                    reached.append(f"{key} (used {quantity:g} > hard limit {limit})")
                continue
            if quantity >= limit:
                reached.append(f"{key} (used {quantity:g} >= hard limit {limit})")
    return tuple(sorted(reached))


def stop_condition_refusal(
    *,
    phase_id: str,
    max_iterations: int | None,
    entries: int,
    budget_exhausted: bool,
    at_hard_limit: tuple[str, ...],
) -> str | None:
    """根该相的 `StopConditions` 判定「能否再重入」；不可 ⇒ 点名的理由（否则 `None`）。

    `entries` = 本相已经进入的次数（含首次执行，1-based）；「再重入一次」会变成
    `entries + 1`。`max_iterations` 是**进入次数上限**（不只是回边数）：`max_iterations: 1`
    表示只允许进入 1 次 ⇒ 第二次重入被拒（GOAL-20261215-127 EC-03 的 verify 臂）。
    """
    if max_iterations is not None and entries + 1 > max_iterations:
        return (
            f"stop_conditions max_iterations exhausted for phase {phase_id}: "
            f"next entry {entries + 1} would exceed max_iterations {max_iterations}"
        )
    if budget_exhausted and at_hard_limit:
        detail = "; ".join(at_hard_limit)
        return (
            f"stop_conditions budget_exhausted for phase {phase_id}: budget hard limit "
            f"reached ({detail})"
        )
    return None


__all__ = ["stop_condition_refusal", "usage_at_hard_limit"]
