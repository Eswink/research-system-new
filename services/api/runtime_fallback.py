"""会话 LLM 的**声明候选回退**接线（GOAL-20261215-127 EC-11）。

`session_llm_factory` 在装好主目标 LLM 之后调用本模块：把 `spec.fallback_candidates`
（profile `fallback` 解析出的 `(endpoint, model)`）逐条过**与主目标同一条门链**
（URL 策略 → 凭据存在性），把可用的候选交给 `DeclaredFallbackStrategy`。没有候选时
仍挂上策略（空候选）：主目标瞬时失败时它**点名**主模型与 `no eligible fallback
candidate`，而不是沉默地换一个模型。

边界：本模块不读环境、不选模型；候选的**声明**来自 profile（上层解析），
`allow_session_switch` 恒 False（会话中途不切模型）。
"""

from __future__ import annotations

from typing import Any

from packages.application.model_relay.endpoint_policy import endpoint_url_refusal
from packages.application.ports.agent_runtime import AgentSessionSpec
from packages.application.ports.credential_resolver import CredentialResolver
from packages.application.ports.errors import InvalidInputError


def gated_fallback_candidates(
    spec: AgentSessionSpec,
    credentials: CredentialResolver,
    policy: Any,
) -> tuple[tuple[Any, Any], ...]:
    """候选过门：URL 策略拒绝或凭据不可解析的候选被**跳过**（不阻断主目标装配）。"""
    pairs: list[tuple[Any, Any]] = []
    for endpoint, model in spec.fallback_candidates:
        if endpoint_url_refusal(endpoint.base_url, policy) is not None:
            continue
        try:
            credentials.resolve(endpoint.credential_ref)
        except InvalidInputError:
            continue
        pairs.append((endpoint, model))
    return tuple(pairs)


def attach_session_fallback(
    llm: Any,
    spec: AgentSessionSpec,
    credentials: CredentialResolver,
    policy: Any,
    pricing: Any | None = None,
) -> Any:
    """给主目标 LLM 挂上声明候选策略（无候选也挂：失败时点名）。"""
    from adapters.openhands.llm_factory import build_llm
    from adapters.openhands.llm_fallback import DeclaredFallback, attach_declared_fallback

    if spec.model is None:
        return llm
    candidates = gated_fallback_candidates(spec, credentials, policy)

    def build(endpoint: Any, model: Any) -> Any:
        credential = credentials.resolve(endpoint.credential_ref)
        return build_llm(endpoint, model, credential, pricing=pricing)

    wiring = DeclaredFallback(
        primary=spec.model,
        task_ref=f"research-task:{spec.task_id.value}",
        candidates=candidates,
        hard_capabilities=tuple(spec.fallback_hard_capabilities),
        build=build,
        declared_ids=tuple(model.id for _endpoint, model in spec.fallback_candidates),
    )
    return attach_declared_fallback(llm, wiring)


__all__ = ["attach_session_fallback", "gated_fallback_candidates"]
