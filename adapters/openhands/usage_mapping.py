"""Usage 归一化：SDK ConversationStats → Research OS UsageLedgerEntry。

用量原始数据从 OpenHands 采集（ConversationStats.usage_to_metrics 结构化
Metrics：accumulated_token_usage/accumulated_cost/response_latencies），
记账/归账由 Research OS BudgetLedger 拥有（M5_PORT_COMPATIBILITY_MATRIX §11）；
SDK 不是预算真值源。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from openhands.sdk.conversation.conversation_stats import ConversationStats

from packages.domain.budget import LedgerCostStatus, ResourceType, UsageLedgerEntry


@dataclass(frozen=True, slots=True)
class UsageContext:
    """记账上下文（避免参数爆炸）。

    `usage_scope`（GOAL-20261215-126 EC-03）：**一次会话**的稳定作用域（adapter 的
    `session_id`）。SDK 的 `LLM.usage_id` 出厂恒为 `"default"` ⇒ 若用它直接拼 entry_id，
    同一 SQLite 库里**第二次会话起**每一条都会撞 `duplicate entry_id`（记账被 fail-open
    吞掉，成本视图因此永远看不到新 run 的模型用量）。作用域进 entry_id 前缀后，每条
    会话的条目全局唯一，重复调用（同一次会话重放）仍然幂等。

    `run_id`：会话用量**直接**归到 run（`UsageLedgerEntry.run_id`），不依赖
    「task ⊆ 本 run 任务投影」这条间接过滤。
    """

    source: str
    task_id: str | None = None
    agent_id: str | None = None
    model_id: str | None = None
    now: datetime | None = None
    run_id: str | None = None
    usage_scope: str | None = None


def _entry_id(context: UsageContext, usage_id: str, suffix: str) -> str:
    """entry_id：有会话作用域时前置它（缺省逐字保持既有形态）。"""
    scope = f"{context.usage_scope}:" if context.usage_scope else ""
    return f"{scope}{usage_id}:{suffix}"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


#: SDK `MetricsSnapshot.model_name` 的默认值。它**不是**模型名（GOAL-010 EC-04 E-14）：
#: 取到它只能当「没有观测到」处理——当成已观测值等于把哨兵洗成指纹事实。
_MODEL_NAME_SENTINEL = "default"


def observed_model_names(stats: ConversationStats) -> tuple[str, ...]:
    """provider 侧 usage 度量**报告的** model 名（去重、排序；无观测 ⇒ 空元组）。

    GOAL-010 EC-04：来源就是 adapter 已经在读的那个 `ConversationStats`（同一次调用里
    取 token/cost），所以这是**零额外调用**的观测——不改 SDK 交互面、不另发 probe。

    注意这里拿的是「**返回的** model 名」：与 `UsageContext.model_id`（请求里写的那个 id）
    是两件事，同名漂移（AGENTS.md §4）正是靠两者的差才可见。
    """
    names: set[str] = set()
    for metrics in stats.usage_to_metrics.values():
        name = getattr(metrics, "model_name", None)
        if isinstance(name, str) and name.strip() and name.strip() != _MODEL_NAME_SENTINEL:
            names.add(name.strip())
    return tuple(sorted(names))


def _tokens_entry(usage_id: str, count: int, context: UsageContext, unit: str) -> UsageLedgerEntry:
    """一类 token 的用量条目（GOAL-120 EC-05：输入/输出分开，计价按 unit 精确匹配）。"""
    return UsageLedgerEntry(
        entry_id=_entry_id(context, usage_id, unit),
        resource_type=ResourceType.MODEL_TOKENS,
        quantity=count,
        unit=unit,
        cost_status=LedgerCostStatus.UNKNOWN,
        source=context.source,
        occurred_at=context.now or _utc_now(),
        run_id=context.run_id,
        task_id=context.task_id,
        agent_id=context.agent_id,
        model_id=context.model_id,
    )


def _requests_entry(usage_id: str, count: int, context: UsageContext) -> UsageLedgerEntry:
    return UsageLedgerEntry(
        entry_id=_entry_id(context, usage_id, "requests"),
        resource_type=ResourceType.MODEL_REQUESTS,
        quantity=count,
        unit="requests",
        cost_status=LedgerCostStatus.UNKNOWN,
        source=context.source,
        occurred_at=context.now or _utc_now(),
        run_id=context.run_id,
        task_id=context.task_id,
        agent_id=context.agent_id,
        model_id=context.model_id,
    )


def _cost_entry(usage_id: str, cost_cents: int, context: UsageContext) -> UsageLedgerEntry:
    return UsageLedgerEntry(
        entry_id=_entry_id(context, usage_id, "cost"),
        resource_type=ResourceType.MODEL_COST,
        quantity=1,
        unit="usd-cents",
        cost_status=LedgerCostStatus.KNOWN,
        source=context.source,
        occurred_at=context.now or _utc_now(),
        run_id=context.run_id,
        task_id=context.task_id,
        agent_id=context.agent_id,
        model_id=context.model_id,
        estimated_cost_minor=cost_cents,
    )


def usage_entries_from_stats(
    stats: ConversationStats,
    context: UsageContext,
) -> tuple[UsageLedgerEntry, ...]:
    """ConversationStats → 归一化 UsageLedgerEntry 元组（token/request/cost）。

    entry_id 使用 usage_id 前缀 + 资源类型，保证幂等可去重。
    """
    entries: list[UsageLedgerEntry] = []
    for usage_id, metrics in stats.usage_to_metrics.items():
        usage = getattr(metrics, "accumulated_token_usage", None)
        prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion = int(getattr(usage, "completion_tokens", 0) or 0)
        # GOAL-120 EC-05：拆成两项 —— 价目表按 unit 精确匹配（输入/输出价不同）。
        if prompt > 0:
            entries.append(_tokens_entry(usage_id, prompt, context, "input-tokens"))
        if completion > 0:
            entries.append(_tokens_entry(usage_id, completion, context, "output-tokens"))
        requests = len(getattr(metrics, "response_latencies", []) or [])
        if requests > 0:
            entries.append(_requests_entry(usage_id, requests, context))
        cost = float(getattr(metrics, "accumulated_cost", 0.0) or 0.0)
        if cost > 0:
            entries.append(_cost_entry(usage_id, max(1, round(cost * 100)), context))
    return tuple(entries)


def publish_usage(
    stats: ConversationStats,
    ledger: Any,
    context: UsageContext,
) -> tuple[UsageLedgerEntry, ...]:
    """归一化并写入 BudgetLedger（Research OS 拥有最终业务记录）。

    usage 是 signal：ledger 为 None 或写入失败时返回已归一化条目但不抛错，
    run() 结果不受影响（记账失败由调用方从返回值/审计日志发现）。
    """
    entries = usage_entries_from_stats(stats, context)
    if ledger is None:
        return entries
    for entry in entries:
        ledger.record_usage(entry)
    return entries


__all__ = ["UsageContext", "observed_model_names", "usage_entries_from_stats", "publish_usage"]
