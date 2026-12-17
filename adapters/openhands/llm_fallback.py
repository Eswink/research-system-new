"""声明候选的 per-call fallback 策略（GOAL-20261215-127 EC-11；GOAL-20261217-128 EC-05 多级链）。

`plan_fallback`（`packages/application/model_relay/fallback.py`）此前是死缝：有实现、
被 preflight 读，运行期从不消费。本模块把 SDK 的 per-call `FallbackStrategy` 接到它：

- 只在**主目标瞬时失败**（relay 5xx / timeout 等 SDK 可回退异常）时触发；
- 按声明顺序逐个尝试候选（每个候选至多一次）：每个候选先过 `plan_fallback` 的硬能力
  门槛，再调用 `call_fn`；**首个成功即返回**，并把它自己的 `plan_fallback` 审计并入；
- 每个被尝试的候选留一条 `FallbackAuditRecord`（成功=接受记录；失败=失败原因记录），
  `session_switched` 恒 False；
- 全部失败（或无可尝试候选）⇒ `LLMServiceUnavailableError` **点名主模型 + 每个候选
  的失败摘要**；无候选时消息仍含 `no eligible fallback candidate`；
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
        """按声明候选顺序逐个尝试（每候选至多一次），首成即返；全败点名拒绝。"""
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
        failures: list[str] = []
        for endpoint, target in self._candidates:
            plan = plan_fallback(context=context, candidates=[target])
            if not plan.should_fallback or plan.target_model_id is None:
                self._audits.extend(plan.audits)
                failures.append(f"{target.id}: {FALLBACK_UNAVAILABLE_MARKER}")
                continue
            if self._build is None:
                failures.append(f"{target.id}: no builder configured")
                continue
            outcome = self._attempt_candidate(context, endpoint, target, call_fn, primary_metrics)
            if outcome.result_ok:
                self._audits.extend(plan.audits)
                return outcome.value
            failures.append(outcome.summary or target.id)
        if not failures:
            raise LLMServiceUnavailableError(self._refusal(FALLBACK_UNAVAILABLE_MARKER, models))
        raise LLMServiceUnavailableError(self._all_failed(failures))

    def _attempt_candidate(
        self,
        context: FallbackContext,
        endpoint: LLMEndpoint,
        target: ModelDefinition,
        call_fn: Callable[[Any], Any],
        primary_metrics: Any,
    ) -> "_AttemptOutcome":
        """试一个候选一次：成功返回结果；失败留一条审计并返回失败摘要。"""
        assert self._build is not None
        try:
            fallback_llm = self._build(endpoint, target)
        except Exception as error:  # noqa: BLE001 - 候选装配失败 ⇒ 留审计、继续下一个
            summary = f"{target.id}: cannot be built: {_failure_reason(error)}"
            self._record_failure(context, target, summary)
            return _AttemptOutcome(False, None, summary)
        before = fallback_llm.metrics.deep_copy()
        try:
            result = call_fn(fallback_llm)
        except Exception as error:  # noqa: BLE001 - 候选失败 ⇒ 留审计、继续下一个
            summary = f"{target.id}: {_failure_reason(error)}"
            self._record_failure(context, target, summary)
            return _AttemptOutcome(False, None, summary)
        primary_metrics.merge(fallback_llm.metrics.diff(before))
        return _AttemptOutcome(True, result, None)

    def _record_failure(
        self, context: FallbackContext, target: ModelDefinition, summary: str
    ) -> None:
        """候选尝试失败 ⇒ 一条 `FallbackAuditRecord`（`session_switched=False`）。"""
        self._audits.append(
            FallbackAuditRecord(
                from_model=context.primary_model.id,
                to_model=target.id,
                reason=summary,
                occurred_at=context.occurred_at or datetime.now(timezone.utc),
                task_ref=context.task_ref,
                manifest_policy=context.manifest_policy,
                session_switched=False,
            )
        )

    def _all_failed(self, failures: list[str]) -> str:
        primary_id = getattr(self._primary, "id", "<unknown>")
        return (
            f"primary model {primary_id} failed with a transient error; "
            f"all declared fallback candidates failed: {'; '.join(failures)}"
        )

    def _refusal(self, reason: str, models: list[ModelDefinition]) -> str:
        primary_id = getattr(self._primary, "id", "<unknown>")
        declared = ", ".join(self._declared_ids) or "<none>"
        usable = ", ".join(item.id for item in models) or "<none>"
        return (
            f"primary model {primary_id} failed with a transient error and "
            f"{FALLBACK_UNAVAILABLE_MARKER} was available (reason: {reason}; declared "
            f"candidates: {declared}; usable after gating: {usable})"
        )


@dataclass(frozen=True, slots=True)
class _AttemptOutcome:
    """单候选尝试的结果（`summary` 只在失败时非空）。"""

    result_ok: bool
    value: Any
    summary: str | None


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
