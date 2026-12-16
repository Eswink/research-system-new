"""GOAL-20261215-127 EC-11：声明候选与硬能力从目录解析到会话 spec。

**它补哪一格**：`SessionSpecContext` 只带 endpoint/model，fallback 候选与硬能力没有来源
⇒ 运行期策略拿不到「按声明回退」的输入。本文件判五件事：

1. `MODEL_PROFILE` 绑定 ⇒ 展开 profile 的 `fallback`（顺序保留、跳过 primary / 重复 /
   缺 endpoint 的候选）；
2. `EXPLICIT_MODEL` 绑定 ⇒ **无候选**（显式模型不声明 fallback）；
3. `INHERIT` 绑定 ⇒ 按 primary 对得上的 profile 展开（与 `review_independence` 同口径）；
4. 硬能力 = Role 的 `hard_model_capabilities.all_of` ∪ profile 的 `hard_capabilities`；
5. 无 profile / 无模型 ⇒ 空元组（既有行为逐字节不变）。
"""

from __future__ import annotations

from packages.application.ports import CatalogSnapshot
from packages.application.run_orchestration.session_fallback import fallback_binding
from packages.domain.enums import (
    ActivationPolicy,
    ModelBindingMode,
    ModelCapability,
    RoleCategory,
    WorkspacePolicy,
)
from packages.domain.models import ModelDefinition, ModelProfile
from packages.domain.roles import (
    AgentBinding,
    AgentSpec,
    ModelCapabilityRequirement,
    RoleDefinition,
)

CHAT = ModelCapability.CHAT


def _model(model_id: str, endpoint_id: str = "main") -> ModelDefinition:
    return ModelDefinition(id=model_id, endpoint_id=endpoint_id, model_name=f"{model_id}-name")


def _catalog(*model_ids: str, profiles: dict[str, ModelProfile] | None = None) -> CatalogSnapshot:
    from tests.contracts.fixtures import endpoint

    models = {model_id: _model(model_id) for model_id in model_ids}
    return CatalogSnapshot(
        models=models,
        model_profiles=profiles or {},
        endpoints={"main": endpoint()},
    )


def _agent(mode: ModelBindingMode, value: str | None) -> AgentSpec:
    return AgentSpec(id="agent-1", role="researcher", model_binding=AgentBinding(mode, value))


def _role(all_of: tuple[str, ...] = ()) -> RoleDefinition:
    return RoleDefinition(
        id="researcher",
        role_type="researcher",
        category=RoleCategory.DISCOVERY,
        activation_default=ActivationPolicy.ALWAYS,
        hard_model_capabilities=ModelCapabilityRequirement(all_of=list(all_of)),
        workspace_policy=WorkspacePolicy.READ_ONLY,
    )


class TestTheProfileFallbackIsExpanded:
    def test_profile_fallback_keeps_declaration_order(self) -> None:
        catalog = _catalog(
            "primary",
            "first",
            "second",
            profiles={
                "prof": ModelProfile(id="prof", primary="primary", fallback=["second", "first"])
            },
        )
        candidates, _caps = fallback_binding(
            catalog, _agent(ModelBindingMode.MODEL_PROFILE, "prof"), _role(), _model("primary")
        )
        assert [model.id for _endpoint, model in candidates] == ["second", "first"]
        assert all(endpoint.id == "main" for endpoint, _model_ in candidates)

    def test_primary_and_duplicates_are_skipped(self) -> None:
        catalog = _catalog(
            "primary",
            "other",
            profiles={
                "prof": ModelProfile(
                    id="prof", primary="primary", fallback=["primary", "other", "other"]
                )
            },
        )
        candidates, _caps = fallback_binding(
            catalog, _agent(ModelBindingMode.MODEL_PROFILE, "prof"), _role(), _model("primary")
        )
        assert [model.id for _endpoint, model in candidates] == ["other"]

    def test_a_candidate_without_its_endpoint_is_skipped(self) -> None:
        catalog = _catalog(
            "primary",
            "orphan",
            profiles={"prof": ModelProfile(id="prof", primary="primary", fallback=["orphan"])},
        )
        orphan_catalog = CatalogSnapshot(
            models={**catalog.models, "orphan": _model("orphan", endpoint_id="ghost")},
            model_profiles=catalog.model_profiles,
            endpoints=catalog.endpoints,
        )
        candidates, _caps = fallback_binding(
            orphan_catalog,
            _agent(ModelBindingMode.MODEL_PROFILE, "prof"),
            _role(),
            _model("primary"),
        )
        assert candidates == ()


class TestTheBindingModeDecides:
    def test_explicit_model_has_no_candidates(self) -> None:
        catalog = _catalog(
            "primary",
            "other",
            profiles={"prof": ModelProfile(id="prof", primary="primary", fallback=["other"])},
        )
        candidates, _caps = fallback_binding(
            catalog, _agent(ModelBindingMode.EXPLICIT_MODEL, "primary"), _role(), _model("primary")
        )
        assert candidates == ()

    def test_inherit_expands_the_profile_matching_the_compiled_primary(self) -> None:
        catalog = _catalog(
            "primary",
            "other",
            profiles={"prof": ModelProfile(id="prof", primary="primary", fallback=["other"])},
        )
        candidates, _caps = fallback_binding(
            catalog, _agent(ModelBindingMode.INHERIT, None), _role(), _model("primary")
        )
        assert [model.id for _endpoint, model in candidates] == ["other"]

    def test_without_a_primary_model_nothing_is_resolved(self) -> None:
        catalog = _catalog(
            "primary",
            profiles={"prof": ModelProfile(id="prof", primary="primary", fallback=["primary"])},
        )
        assert fallback_binding(
            catalog,
            _agent(ModelBindingMode.MODEL_PROFILE, "prof"),
            _role(),
            None,
        ) == ((), ())


class TestTheHardCapabilitiesAreTheRequiredOnes:
    def test_role_and_profile_hard_capabilities_are_unioned(self) -> None:
        catalog = _catalog(
            "primary",
            profiles={
                "prof": ModelProfile(
                    id="prof",
                    primary="primary",
                    hard_capabilities=[ModelCapability.TOOL_CALLING_NATIVE],
                )
            },
        )
        _candidates, caps = fallback_binding(
            catalog,
            _agent(ModelBindingMode.MODEL_PROFILE, "prof"),
            _role((CHAT.value,)),
            _model("primary"),
        )
        assert caps == (CHAT, ModelCapability.TOOL_CALLING_NATIVE)

    def test_no_profile_means_no_hard_capability_from_it(self) -> None:
        catalog = _catalog("primary")
        _candidates, caps = fallback_binding(
            catalog,
            _agent(ModelBindingMode.EXPLICIT_MODEL, "primary"),
            _role((CHAT.value,)),
            _model("primary"),
        )
        assert caps == (CHAT,)
