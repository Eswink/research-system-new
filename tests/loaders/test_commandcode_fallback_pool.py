"""GOAL-20261217-129 EC-06：Command Code 模型接入**回退池**（不做主目标）。

**它补哪一格**：五个 `:free` 模型已在目录（`examples/config/models.yaml`）、`commandcode`
端点已在，但 GOAL-128 时**零 profile / agent 引用**。本轮新增 `commandcode_free` profile
并接到非评审的 `research_fast.fallback`（追加，主目标不动）。

**判据（每条带反证臂）**：

1. `commandcode_free` 的目标**恰是**五个 `:free` 模型（primary `crux-alpha`，fallback
   依次 flint / beam / glyph / subq）—— 出现第六个或换名即红；
2. `research_fast` 主目标不变（`coding_beta`），原有候选在前，commandcode 五个追加在后；
3. **评审 profile 不引用 commandcode**：`review_panel_role: REVIEWER` 的角色链
   （role 默认 profile + agent 绑定 profile + team template 池的 profile）逐条展开
   primary/fallback，任何一条落到 commandcode 端点即红并点名；
4. `AUTHORIZED_PAID_MODELS` **逐字不动**（钱包边界，需用户单独拍板才可变）；
5. 本地代理可达时 smoke，不可达时**点名 skip**（不伪装通过）。
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from adapters.contracts.models_loaders import (
    load_llm_endpoints,
    load_model_profiles,
    load_models,
)
from adapters.contracts.roles_loaders import (
    load_agents,
    load_roles,
    load_team_templates,
)
from packages.domain.enums import ModelBindingMode, ReviewPanelRole
from packages.domain.models import ModelDefinition, ModelProfile
from tests.e2e.live_switch_support import (
    live_e2e_switch_enabled,
    live_run_switch_off_reason,
)
from tests.loaders.test_free_model_only_policy import (
    AUTHORIZED_PAID_MODELS,
    COMMANDCODE_BASE_URL,
    COMMANDCODE_MODELS,
)

_MODELS = "examples/config/models.yaml"
_ENDPOINTS = "examples/config/llm_endpoints.yaml"
_PROFILES = "examples/config/model_profiles.yaml"
_ROLES = "examples/config/roles.yaml"
_AGENTS = "examples/config/agents.yaml"
_TEAMS = "examples/config/team_templates.yaml"

#: `commandcode_free` 的声明顺序（primary 在首）。
_EXPECTED_POOL: tuple[str, ...] = (
    "commandcode_crux_alpha",
    "commandcode_flint_v1_1",
    "commandcode_beam_contributor",
    "commandcode_glyph_cluster",
    "commandcode_subq_savant_1_4",
)


def _profiles() -> dict[str, ModelProfile]:
    return load_model_profiles(_PROFILES)


def _models() -> dict[str, ModelDefinition]:
    return load_models(_MODELS)


def _reviewer_profile_ids() -> set[str]:
    """REVIEWER 角色的全部可落 profile（默认 profile + agent 绑定 + team 池）。"""
    roles = load_roles(_ROLES)
    agents = load_agents(_AGENTS)
    teams = load_team_templates(_TEAMS)
    reviewer_ids = {
        role.id for role in roles.values() if role.review_panel_role is ReviewPanelRole.REVIEWER
    }
    profile_ids: set[str] = set()
    for role_id in reviewer_ids:
        if roles[role_id].default_model_profile:
            profile_ids.add(str(roles[role_id].default_model_profile))
        for agent in agents.values():
            binding = agent.model_binding
            if (
                agent.role == role_id
                and binding.mode is ModelBindingMode.MODEL_PROFILE
                and binding.value
            ):
                profile_ids.add(str(binding.value))
        for template in teams.values():
            pool = template.roles.get(role_id)
            if pool is not None and pool.model_profile:
                profile_ids.add(str(pool.model_profile))
    return profile_ids


def _commandcode_hits(
    profile_ids: set[str],
    profiles: Mapping[str, ModelProfile],
    models: Mapping[str, ModelDefinition],
) -> list[tuple[str, str]]:
    """这些 profile 的 primary/fallback 里落到 commandcode 端点的 (profile, model)。"""
    hits: list[tuple[str, str]] = []
    for profile_id in sorted(profile_ids):
        profile = profiles.get(profile_id)
        if profile is None:
            continue
        for model_id in (profile.primary, *profile.fallback):
            model = models.get(model_id)
            if model is not None and model.endpoint_id == "commandcode":
                hits.append((profile_id, model_id))
    return hits


def test_the_commandcode_free_profile_is_exactly_the_five_free_models() -> None:
    """① 目标闭环：恰五个 `:free` 模型，顺序逐字（primary crux-alpha）。"""
    profile = _profiles()["commandcode_free"]
    assert (profile.primary, *profile.fallback) == _EXPECTED_POOL
    models = _models()
    names = {models[model_id].model_name for model_id in _EXPECTED_POOL}
    assert names == COMMANDCODE_MODELS, sorted(names ^ COMMANDCODE_MODELS)


def test_research_fast_keeps_its_primary_and_appends_the_pool() -> None:
    """② 主目标不动；原有候选在前；五个 commandcode 候选追加在后。"""
    profile = _profiles()["research_fast"]
    assert profile.primary == "coding_beta"
    assert profile.fallback[0] == "research_alpha"
    assert tuple(profile.fallback[1:]) == _EXPECTED_POOL


def test_research_fast_tools_carries_only_measured_passing_commandcode_candidates() -> None:
    """GOAL-131 EC-01：工具类 profile 候选 ⊆ 通过工具调用实测的模型（`subq` 未实测不在列）。"""
    evidence = json.loads(
        (
            Path(__file__).resolve().parents[2]
            / ".cursor"
            / "plans"
            / "goals"
            / "evidence"
            / "GOAL-20261220-131-commandcode-probe.json"
        ).read_text(encoding="utf-8")
    )
    by_model = {
        str(item["model"]): item for item in evidence.get("models", []) if isinstance(item, dict)
    }
    profile = _profiles()["research_fast_tools"]
    models = _models()
    assert profile.primary == "coding_beta"
    assert profile.fallback[:1] == ["research_alpha"]
    candidates = [
        model_id
        for model_id in profile.fallback[1:]
        if models[model_id].endpoint_id == "commandcode"
    ]
    assert candidates, "research_fast_tools 里没有任何 commandcode 候选 ⇒ 受判面消失"
    problems: list[str] = []
    for model_id in candidates:
        model_name = models[model_id].model_name
        entry = by_model.get(model_name, {})
        if not (entry.get("tool_calls") or {}).get("supported"):
            problems.append(f"{model_id} ({model_name}) has no measured tool_calls")
    assert problems == [], "; ".join(problems)
    # 未实测（skipped）的 subq-savant-1.4 不得出现在工具类候选里。
    assert "commandcode_subq_savant_1_4" not in profile.fallback, profile.fallback
    skipped = sorted(
        name
        for name, entry in by_model.items()
        if not (entry.get("tool_calls") or {}).get("supported")
    )
    assert skipped, "证据里应有 skipped 模型（subq-savant-1.4 不在 /models）"


def test_no_reviewer_role_chain_reaches_commandcode() -> None:
    """③ 评审角色链逐条展开后零 commandcode；且受判面非空（有 REVIEWER 角色可判）。"""
    reviewer_profiles = _reviewer_profile_ids()
    assert reviewer_profiles, "没有解析出任何 REVIEWER 角色 profile ⇒ 判据空转"
    hits = _commandcode_hits(reviewer_profiles, _profiles(), _models())
    assert hits == [], f"评审角色链落到 commandcode：{hits}"


def test_a_reviewer_profile_that_reaches_commandcode_is_named() -> None:
    """③ 反证臂：把评审 profile 的 primary 换成 commandcode ⇒ 判据红并点名。"""
    profiles = dict(_profiles())
    profiles["critic_independent"] = ModelProfile(
        id="critic_independent", primary="commandcode_crux_alpha"
    )
    hits = _commandcode_hits({"critic_independent"}, profiles, _models())
    assert hits == [("critic_independent", "commandcode_crux_alpha")]


def test_authorized_paid_models_are_unchanged() -> None:
    """④ 钱包边界逐字不动（改它属用户决策，不是实现可以自行放宽的面）。"""
    assert AUTHORIZED_PAID_MODELS == frozenset({
        "deepseek-v4.1-flash",
        "muse-spark-1.3-contributor",
    })


@pytest.mark.requires_live_llm
def test_the_commandcode_proxy_smoke_or_a_named_skip() -> None:
    """⑤ 代理可达 ⇒ 一次最小 smoke 读数；不可达 / 无凭据 ⇒ **点名 skip**，不伪装通过。"""
    if not live_e2e_switch_enabled():
        pytest.skip(live_run_switch_off_reason())
    endpoint = load_llm_endpoints(_ENDPOINTS)["commandcode"]
    key = os.environ.get(endpoint.credential_ref or "")
    if not key:
        pytest.skip(f"{endpoint.credential_ref} is not set (gitignored .env) ⇒ no smoke reading")
    import httpx

    try:
        response = httpx.post(
            f"{endpoint.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": "commandcode-plan/stealth/crux-alpha:free",
                "messages": [{"role": "user", "content": "Reply with the single word: pong"}],
                "max_tokens": 8,
            },
            timeout=30.0,
        )
    except Exception as error:  # noqa: BLE001 - 不可达是环境事实，skip 点名
        pytest.skip(
            f"commandcode local proxy is unreachable at {COMMANDCODE_BASE_URL}: "
            f"{type(error).__name__}"
        )
    if response.status_code >= 500:
        pytest.skip(f"commandcode proxy answered {response.status_code} for the smoke call")
    assert response.status_code == 200, response.text[:200]
    payload: dict[str, Any] = response.json()
    assert payload["choices"][0]["message"].get("content"), payload
