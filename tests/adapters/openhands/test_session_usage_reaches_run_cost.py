"""GOAL-20261215-126 EC-03：真实会话用量**进得了 run 成本视图**，且 SDK 警告消失。

**建档诊断（2026-12-15，实查 `data/goal124-live/*.db`）**：库里只有**一次**会话的
`default:input-tokens` / `default:output-tokens` / `default:requests` 条目（`run_id=None`），
其余 run 的模型用量一条都没有。根因是 SDK `LLM.usage_id` 出厂恒为 `"default"`：
`usage_mapping` 用它拼 entry_id ⇒ entry_id 是**全局常量**，同库第二次会话起整批记账
撞 `duplicate usage entry`；`record_usage` 的异常被 fail-open 吞掉 ⇒ 成本视图只剩实验
维度。另一条间接依赖是 `run_id` 从不写进会话用量（只靠 task 投影过滤）。

判五件事（缺一即红）：

1. 会话用量带 `run_id`，entry_id 带**会话作用域**（不同会话不撞、同会话重放幂等）；
2. 两个会话可连续记账（旧行为下第二个会话必撞 duplicate）；
3. `build_llm` 从**配置价表**取每 token 费率，SDK telemetry 的成本计算成功且**无
   `Cost calculation failed` 警告**；
4. 真实价表下模型维度是 `ESTIMATED` 且有非空 `minor_units`，run total 不再是
   `MONETARY_UNAVAILABLE`（加上未定价的实验条目后是 `PARTIALLY_METERED`）；
5. 单一来源：同一 model 分组里 `MODEL_COST` 在场时 token 估值**不**参与求和；
   未定价模型仍 `MONETARY_UNAVAILABLE`（不报 0）。
"""

from __future__ import annotations

import warnings
from datetime import datetime, timezone
from typing import Any, cast

from litellm.types.utils import ModelResponse, Usage
from openhands.sdk.conversation.conversation_stats import ConversationStats
from openhands.sdk.llm.utils.metrics import Metrics, ResponseLatency, TokenUsage
from openhands.sdk.llm.utils.telemetry import Telemetry

from adapters.contracts.pricing_loaders import load_pricing_table
from adapters.fakes import FakeBudgetLedger
from adapters.openhands.llm_factory import build_llm
from adapters.openhands.usage_mapping import (
    UsageContext,
    publish_usage,
    usage_entries_from_stats,
)
from packages.application.cost.aggregation import total_cost
from packages.application.cost.projection import project_dimensions, project_entry_cost
from packages.application.ports.credential_resolver import SecretValue
from packages.domain.budget import (
    LedgerCostStatus,
    LedgerQuantityStatus,
    ResourceType,
    UsageLedgerEntry,
)
from packages.domain.models import LLMEndpoint, ModelDefinition

_PRICING = "examples/config/pricing.yaml"
_RUN = "run-126"
_MODEL = "coding_beta"


def _metrics(prompt: int, completion: int, requests: int, cost: float = 0.0) -> Metrics:
    metrics = Metrics(model_name="deepseek-v4.1-flash")
    metrics.accumulated_token_usage = TokenUsage(
        model="deepseek-v4.1-flash", prompt_tokens=prompt, completion_tokens=completion
    )
    metrics.accumulated_cost = cost
    metrics.response_latencies = [
        ResponseLatency(model="deepseek-v4.1-flash", latency=0.5, response_id=f"r{i}")
        for i in range(requests)
    ]
    return metrics


def _stats(prompt: int = 200_000, completion: int = 50_000) -> ConversationStats:
    return ConversationStats(usage_to_metrics={"default": _metrics(prompt, completion, 2)})


def _context(scope: str, **overrides: object) -> UsageContext:
    values: dict[str, object] = {
        "source": "openhands",
        "task_id": "task-1",
        "agent_id": "agent-1",
        "model_id": _MODEL,
        "now": datetime(2026, 12, 15, tzinfo=timezone.utc),
        "run_id": _RUN,
        "usage_scope": scope,
    }
    values.update(overrides)
    return UsageContext(**values)  # type: ignore[arg-type]


def _endpoint() -> LLMEndpoint:
    return LLMEndpoint(
        id="relay-1",
        name="test relay",
        protocol="OPENAI_COMPATIBLE",
        base_url="https://relay.example.test/v1",
        credential_ref="TEST_RELAY_KEY",
        request_timeout_seconds=42,
        max_retries=2,
    )


def _model() -> ModelDefinition:
    return ModelDefinition(id=_MODEL, endpoint_id="main", model_name="deepseek-v4.1-flash")


def _ledger_entry(  # noqa: PLR0913 - 受判条目的字段就这么几件
    *,
    entry_id: str,
    resource_type: ResourceType,
    quantity: int,
    unit: str,
    model_id: str | None = None,
    estimated_cost_minor: int | None = None,
    quantity_status: LedgerQuantityStatus = LedgerQuantityStatus.KNOWN,
) -> UsageLedgerEntry:
    return UsageLedgerEntry(
        entry_id=entry_id,
        resource_type=resource_type,
        quantity=quantity,
        unit=unit,
        cost_status=(
            LedgerCostStatus.KNOWN if estimated_cost_minor is not None else LedgerCostStatus.UNKNOWN
        ),
        source="test",
        occurred_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
        run_id=_RUN,
        model_id=model_id,
        estimated_cost_minor=estimated_cost_minor,
        quantity_status=quantity_status,
    )


def test_session_usage_carries_run_id_and_a_scoped_entry_id() -> None:
    entries = usage_entries_from_stats(_stats(), _context("session-a"))
    assert entries, "非零用量必须产出条目"
    assert {entry.run_id for entry in entries} == {_RUN}
    first = usage_entries_from_stats(_stats(), _context("session-b"))
    assert {entry.entry_id for entry in entries}.isdisjoint({entry.entry_id for entry in first})
    replay = usage_entries_from_stats(_stats(), _context("session-a"))
    assert {entry.entry_id for entry in replay} == {entry.entry_id for entry in entries}


def test_two_sessions_can_record_their_usage_in_one_ledger() -> None:
    ledger = FakeBudgetLedger()
    publish_usage(_stats(), ledger, _context("session-a"))
    publish_usage(_stats(), ledger, _context("session-b"))
    entries = ledger.snapshot().entries
    assert len(entries) == 6, [entry.entry_id for entry in entries]
    assert {entry.run_id for entry in entries} == {_RUN}


def test_the_llm_gets_the_table_rates_and_the_sdk_warning_disappears() -> None:
    pricing = load_pricing_table(_PRICING)
    llm = build_llm(_endpoint(), _model(), SecretValue("sk-test"), pricing=pricing)
    assert llm.input_cost_per_token == 15 / 10**6 / 100
    assert llm.output_cost_per_token == 60 / 10**6 / 100
    telemetry = Telemetry(
        model_name=llm.model,
        input_cost_per_token=llm.input_cost_per_token,
        output_cost_per_token=llm.output_cost_per_token,
        metrics=Metrics(model_name=llm.model),
    )
    response = ModelResponse()
    cast(Any, response).usage = Usage(prompt_tokens=1000, completion_tokens=500, total_tokens=1500)
    response.model = llm.model
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cost = telemetry._compute_cost(response)  # noqa: SLF001 - 受判点是 SDK 的成本路径
    assert cost is not None and cost > 0, cost
    assert not [item for item in caught if "Cost calculation failed" in str(item.message)]


def test_the_model_dimension_is_metered_and_the_total_has_a_number() -> None:
    pricing = load_pricing_table(_PRICING)
    entries = usage_entries_from_stats(_stats(), _context("session-a"))
    turns = _ledger_entry(
        entry_id="usage:task-1:turns",
        resource_type=ResourceType.AGENT_TURNS,
        quantity=1,
        unit="turns",
    )
    dimensions = project_dimensions((*entries, turns), pricing)
    model = [item for item in dimensions if item.dimension == "model"]
    assert len(model) == 1, dimensions
    assert model[0].resource_key == _MODEL
    assert model[0].amount.status.value != "MONETARY_UNAVAILABLE", model[0].amount
    assert model[0].amount.minor_units == 6, model[0].amount
    total = total_cost((*entries, turns), pricing)
    assert total.status.value != "MONETARY_UNAVAILABLE", total
    assert total.minor_units == 6, total


def test_money_is_counted_once_when_the_relay_reports_it() -> None:
    pricing = load_pricing_table(_PRICING)
    entries = (
        *_entries_for("session-a"),
        _ledger_entry(
            entry_id="session-a:default:cost",
            resource_type=ResourceType.MODEL_COST,
            quantity=1,
            unit="usd-cents",
            model_id=_MODEL,
            estimated_cost_minor=2,
        ),
    )
    dimensions = project_dimensions(entries, pricing)
    model = next(item for item in dimensions if item.dimension == "model")
    assert model.amount.minor_units == 2, model.amount


def test_an_unpriced_model_is_unavailable_not_zero() -> None:
    pricing = load_pricing_table(_PRICING)
    entry = _ledger_entry(
        entry_id="session-a:default:input-tokens",
        resource_type=ResourceType.MODEL_TOKENS,
        quantity=1000,
        unit="input-tokens",
        model_id="not_in_the_tier",
    )
    amount = project_entry_cost(entry, pricing)
    assert amount.status.value == "MONETARY_UNAVAILABLE", amount
    assert amount.minor_units is None, amount


def _entries_for(scope: str) -> tuple[UsageLedgerEntry, ...]:
    return usage_entries_from_stats(_stats(), _context(scope))
