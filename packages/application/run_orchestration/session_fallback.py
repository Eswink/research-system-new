"""声明候选的解析面（GOAL-20261215-127 EC-11）。

会话解析层把「这个 agent 声明的 fallback 候选 + 硬能力」算成纯事实随 `SessionSpecContext`
走到会话装配：

- `MODEL_PROFILE` 绑定 ⇒ 展开该 profile 的 `fallback`（顺序保留、去重、跳过 primary）；
- `INHERIT` 绑定 ⇒ 找出 primary 对得上的 profile（与 `review_independence` 同一口径）；
- `EXPLICIT_MODEL` 绑定 ⇒ **无候选**（显式模型没有声明 fallback）；
- 硬能力 = Role 的 `hard_model_capabilities.all_of` ∪ 相关 profile 的 `hard_capabilities`。

候选的 `(endpoint, model)` 都在目录里取到才进表；缺 endpoint / 缺 model 的候选被跳过
（不会编造 endpoint）。凭据值不进 spec：值由 `session_llm_factory` 在构造期解析。
"""

from __future__ import annotations

from packages.application.ports.resource_catalog import CatalogSnapshot
from packages.domain.enums import ModelBindingMode, ModelCapability
from packages.domain.models import LLMEndpoint, ModelDefinition
from packages.domain.roles import AgentSpec, RoleDefinition

FallbackCandidates = tuple[tuple[LLMEndpoint, ModelDefinition], ...]


def _profile_ids(agent: AgentSpec, catalog: CatalogSnapshot, primary_id: str) -> tuple[str, ...]:
    """该 agent 的声明 profile id 序列（`EXPLICIT_MODEL` ⇒ 空）。"""
    binding = agent.model_binding
    if binding.mode is ModelBindingMode.EXPLICIT_MODEL:
        return ()
    if binding.mode is ModelBindingMode.MODEL_PROFILE:
        return (str(binding.value),) if binding.value else ()
    return tuple(
        sorted(
            profile_id
            for profile_id, profile in catalog.model_profiles.items()
            if str(profile.primary) == primary_id
        )
    )


def _candidates_for(
    catalog: CatalogSnapshot, profile_ids: tuple[str, ...], primary_id: str
) -> FallbackCandidates:
    """按 profile 声明顺序展开候选（跳过 primary / 缺模型 / 缺 endpoint / 重复）。"""
    pairs: list[tuple[LLMEndpoint, ModelDefinition]] = []
    seen = {primary_id} if primary_id else set()
    for profile_id in profile_ids:
        profile = catalog.model_profiles.get(profile_id)
        if profile is None:
            continue
        for model_id in profile.fallback:
            model = catalog.models.get(str(model_id))
            if model is None or model.id in seen:
                continue
            endpoint = catalog.endpoints.get(model.endpoint_id)
            if endpoint is None:
                continue
            seen.add(model.id)
            pairs.append((endpoint, model))
    return tuple(pairs)


def fallback_binding(
    catalog: CatalogSnapshot,
    agent: AgentSpec,
    role: RoleDefinition,
    primary_model: ModelDefinition | None,
) -> tuple[FallbackCandidates, tuple[ModelCapability, ...]]:
    """`(声明候选, 硬能力)`；无候选 / 无硬能力 ⇒ 空元组（既有行为逐字节不变）。

    主目标未解析出模型 ⇒ **不展开任何候选**：此时无从判断谁是 primary，
    展开会把 primary 自己当成「候选」（那正是静默换模型要防的形态）。
    """
    if primary_model is None:
        return (), ()
    primary_id = primary_model.id
    profile_ids = _profile_ids(agent, catalog, primary_id)
    candidates = _candidates_for(catalog, profile_ids, primary_id)
    values = [ModelCapability(item) for item in role.hard_model_capabilities.all_of]
    for profile_id in profile_ids:
        profile = catalog.model_profiles.get(profile_id)
        if profile is not None:
            values.extend(profile.hard_capabilities)
    return candidates, tuple(dict.fromkeys(values))


__all__ = ["FallbackCandidates", "fallback_binding"]
