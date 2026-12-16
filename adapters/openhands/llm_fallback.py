"""声明候选的 per-call fallback 策略（GOAL-20261215-127 EC-11）。

`plan_fallback`（`packages/application/model_relay/fallback.py`）此前是死缝：有实现、
被 preflight 读，运行期从不消费。本模块把 SDK 的 per-call `FallbackStrategy` 接到它：

- 只在**主目标瞬时失败**（relay 5xx / timeout 等 SDK 可回退异常）时触发；
- 按声明候选（profile `fallback` 经目录解析、再过 URL/凭据门）调用 `plan_fallback`，
  由它按硬能力选**一个**候选并产出 `FallbackAuditRecord`；
- 只尝试**一个**候选一次（`call_fn` 调一次）；候选也失败 ⇒ 点名失败，不链式再退；
- 没有可用候选 ⇒ **点名**拒绝（消息含主模型 id 与 `no eligible fallback candidate`）；
- `allow_session_switch=False` 写死：不调用 `switch_llm`、不改会话绑定的模型，
  每次调用仍以主目标开始（SDK per-call 语义），审计记录 `session_switched=False`。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from openhands.sdk.llm.exceptions import LLMServiceUnavailableError
from openhands.sdk.llm.fallback_strategy import FallbackStrategy
from openhands.sdk.llm.llm import LLM
from pydantic import Field, PrivateAttr

from packages.application.model_relay.fallback import (
    FALLBACK_UNAVAILABLE_MARKER,
    FallbackContext,
    plan_fallback,
)
from packages.domain.enums import ModelCapability
from packages.domain.models import FallbackAuditRecord, LLMEndpoint, ModelDefinition
from packages.domain.redaction import redact_exception_message

#: 审计记录里的 manifest policy 标签（与契约 fixture 的声明同源）。
MANIFEST_POLICY = "fallback_allowed_when_hard_capabilities_satisfied"


def _failure_reason(error: Exception) -> str:
    """瞬时失败原因（脱敏、有界；审计记录要求非空）。"""
    text = redact_exception_message(str(error) or type(error).__name__)
    return f"{type(error).__name__}: {text[:300]}"


def assert_no_mid_session_switch(audits: Iterable[FallbackAuditRecord]) -> None:
    """判据面：任何 `session_switched=True` 的记录都判红（会话中途默认不切模型）。"""
    for record in audits:
        if record.session_switched:
            raise AssertionError(f"fallback record marks a mid-session switch: {record}")


@dataclass(frozen=True, slots=True)
class DeclaredFallback:
    """装配面交给策略的声明事实（参数对象：守住参数上限）。"""

    primary: ModelDefinition
    task_ref: str
    candidates: tuple[tuple[LLMEndpoint, ModelDefinition], ...] = ()
    hard_capabilities: tuple[ModelCapability, ...] = ()
    build: Callable[[LLMEndpoint, ModelDefinition], Any] | None = None
    #: 声明面（过门**之前**的候选模型 id）：拒绝消息要能区分「没声明」与「声明了但不可用」。
    declared_ids: tuple[str, ...] = ()


class DeclaredFallbackStrategy(FallbackStrategy):
    """按声明候选回退一次的 per-call 策略（`allow_session_switch` 固定 False）。"""

    fallback_llms: list[str] = Field(default_factory=list)
    _primary: Any = PrivateAttr(default=None)
    _candidates: tuple[tuple[LLMEndpoint, ModelDefinition], ...] = PrivateAttr(default=())
    _hard_capabilities: set[Any] = PrivateAttr(default_factory=set)
    _task_ref: str | None = PrivateAttr(default=None)
    _build: Callable[[LLMEndpoint, ModelDefinition], Any] | None = PrivateAttr(default=None)
    _audits: list[FallbackAuditRecord] = PrivateAttr(default_factory=list)
    _allow_session_switch: bool = PrivateAttr(default=False)
    _declared_ids: tuple[str, ...] = PrivateAttr(default=())

    @property
    def audits(self) -> tuple[FallbackAuditRecord, ...]:
        """本次会话产生的审计记录（按发生顺序；适配器在终态时取走）。"""
        return tuple(self._audits)

    @property
    def candidate_ids(self) -> tuple[str, ...]:
        """过门之后真正可用的候选模型 id（顺序即声明顺序）。"""
        return tuple(model.id for _endpoint, model in self._candidates)

    def should_fallback(self, error: Exception) -> bool:
        """只对 SDK 的可回退瞬时异常（5xx / timeout / rate limit / 连接错误）触发。"""
        return bool(super().should_fallback(error))

    def try_fallback(
        self,
        primary_model: str,
        primary_error: Exception,
        primary_metrics: Any,
        call_fn: Callable[[Any], Any],
    ) -> Any | None:
        """按 `plan_fallback` 选一个候选，只调用一次；无候选 / 候选失败 ⇒ 点名拒绝。"""
        del primary_model  # 主模型身份取自 self._primary（ModelDefinition，不是 runtime 名）
        models = [model for _endpoint, model in self._candidates]
        context = FallbackContext(
            primary_model=self._primary,
            hard_capabilities=set(self._hard_capabilities),
            failure_reason=_failure_reason(primary_error),
            task_ref=self._task_ref,
            manifest_policy=MANIFEST_POLICY,
            allow_session_switch=self._allow_session_switch,
            occurred_at=datetime.now(timezone.utc),
        )
        plan = plan_fallback(context=context, candidates=models)
        self._audits.extend(plan.audits)
        if not plan.should_fallback or plan.target_model_id is None:
            raise LLMServiceUnavailableError(self._refusal(plan.reason, models))
        chosen = next(
            (item for item in self._candidates if item[1].id == plan.target_model_id), None
        )
        if chosen is None or self._build is None:
            raise LLMServiceUnavailableError(self._refusal(plan.reason, models))
        endpoint, target = chosen
        try:
            fallback_llm = self._build(endpoint, target)
        except Exception as error:  # noqa: BLE001 - 候选装配失败 ⇒ 点名（只回退一次）
            raise LLMServiceUnavailableError(
                f"fallback model {target.id} cannot be built: {_failure_reason(error)}"
            ) from error
        before = fallback_llm.metrics.deep_copy()
        try:
            result = call_fn(fallback_llm)
        except Exception as error:  # noqa: BLE001 - 候选失败 ⇒ 点名（只回退一次）
            raise LLMServiceUnavailableError(
                f"fallback model {target.id} also failed: {_failure_reason(error)}"
            ) from error
        primary_metrics.merge(fallback_llm.metrics.diff(before))
        return result

    def _refusal(self, reason: str, models: list[ModelDefinition]) -> str:
        primary_id = getattr(self._primary, "id", "<unknown>")
        declared = ", ".join(self._declared_ids) or "<none>"
        usable = ", ".join(item.id for item in models) or "<none>"
        return (
            f"primary model {primary_id} failed with a transient error and "
            f"{FALLBACK_UNAVAILABLE_MARKER} was available (reason: {reason}; declared "
            f"candidates: {declared}; usable after gating: {usable})"
        )


def declared_strategy(wiring: DeclaredFallback) -> DeclaredFallbackStrategy:
    """按声明事实构造策略（`attach_declared_fallback` 与判据共用这一处）。"""
    strategy = DeclaredFallbackStrategy()
    strategy._primary = wiring.primary
    strategy._candidates = wiring.candidates
    strategy._hard_capabilities = set(wiring.hard_capabilities)
    strategy._task_ref = wiring.task_ref
    strategy._build = wiring.build
    strategy._allow_session_switch = False
    strategy._declared_ids = wiring.declared_ids
    return strategy


def attach_declared_fallback(llm: Any, wiring: DeclaredFallback) -> Any:
    """把声明候选策略装到 SDK LLM 上（非 LLM 测试替身原样返回）。"""
    if not isinstance(llm, LLM):
        return llm
    llm.fallback_strategy = declared_strategy(wiring)
    return llm


__all__ = [
    "DeclaredFallback",
    "DeclaredFallbackStrategy",
    "MANIFEST_POLICY",
    "assert_no_mid_session_switch",
    "attach_declared_fallback",
    "declared_strategy",
]
