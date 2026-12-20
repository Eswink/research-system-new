"""GOAL-20261218-130 EC-06 / GOAL-20261220-131 EC-01：Command Code 能力声明必须**与实测一致**。

**它补哪一格**：五个 `:free` 模型此前只声明 `CHAT`（能力未测）。GOAL-131 在本机代理可达后
重跑只读 probe（证据 `.cursor/plans/goals/evidence/GOAL-20261220-131-commandcode-probe.json`；
旧 GOAL-130 证据保留为历史、不删除），本判据把 `examples/config/models.yaml` 的能力声明与
该证据逐条对拍：

1. **声明 == 实测**：每个模型声明的 `TOOL_CALLING_NATIVE` 当且仅当证据里
   `tool_calls.supported is True`；`STRUCTURED_OUTPUT_NATIVE` 当且仅当
   `json_schema.supported is True`；`CHAT` 恒在。
2. **不可达 ⇒ 不假装通过**：证据 `reachable is False` 时每个模型 `status == "skipped"`
   且能力**只**声明 `CHAT`（不得凭声称升格）；证据文件必须落盘。
3. **只有通过工具调用的模型才允许进工具类 profile 候选**：`research_fast_tools` /
   `research_fast` / `commandcode_free` 的 commandcode 候选，其在证据里
   `tool_calls.supported` 必须为真；未通过的（含 skipped，如 `subq-savant-1.4`）出现即判红并点名。
4. **评审 profile 不引用 commandcode**（`tests/loaders/test_commandcode_fallback_pool.py`
   已有主判据；此处补一条本次判据内的点名）。
5. **`AUTHORIZED_PAID_MODELS` 不动**（钱包边界）。

**反证臂**：声明的能力与证据不符（少声明 / 不可达却声明 `TOOL_CALLING_NATIVE` / 把
`skipped` 模型塞进工具类候选）⇒ 判红点名；证据缺失 ⇒ 判红（不得空真）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from adapters.contracts.models_loaders import load_model_profiles, load_models
from adapters.contracts.roles_loaders import load_roles
from packages.domain.models import ModelProfile
from tests.loaders.test_commandcode_fallback_pool import _EXPECTED_POOL
from tests.loaders.test_free_model_only_policy import (
    AUTHORIZED_PAID_MODELS,
    COMMANDCODE_MODELS,
)

ROOT = Path(__file__).resolve().parents[2]
PROBE = (
    ROOT / ".cursor" / "plans" / "goals" / "evidence" / "GOAL-20261220-131-commandcode-probe.json"
)
#: 上一轮（GOAL-130）证据保留为历史；本判据不读取它。
HISTORY_PROBE = (
    ROOT / ".cursor" / "plans" / "goals" / "evidence" / "GOAL-20261218-130-commandcode-probe.json"
)
MODELS = "examples/config/models.yaml"
PROFILES = "examples/config/model_profiles.yaml"
ROLES = "examples/config/roles.yaml"

#: 实测证据支持 → models.yaml 应当声明的能力键。
_TOOL_KEY = "TOOL_CALLING_NATIVE"
_SCHEMA_KEY = "STRUCTURED_OUTPUT_NATIVE"


def _evidence() -> dict[str, Any]:
    assert PROBE.is_file(), f"probe 证据不在树：{PROBE.relative_to(ROOT)}（不得空真）"
    parsed = json.loads(PROBE.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)
    return parsed


def _by_model(evidence: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(item["model"]): item for item in evidence.get("models", []) if isinstance(item, dict)
    }


def _declared_capabilities() -> dict[str, set[str]]:
    """model_name → 已声明能力键集合（只取 commandcode 端点的模型）。"""
    result: dict[str, set[str]] = {}
    for model in load_models(MODELS).values():
        if getattr(model, "endpoint_id", None) == "commandcode":
            caps = model.capabilities
            declared = {
                str(key)
                for key, value in (
                    caps.items() if isinstance(caps, dict) else getattr(caps, "items", lambda: [])()
                )
                if str(getattr(value, "status", value)).upper() in {"SUPPORTED"}
                or str(value).upper() == "SUPPORTED"
            }
            result[str(model.model_name)] = declared
    return result


def _capability_problems(evidence: dict[str, Any], declared: dict[str, set[str]]) -> list[str]:
    """声明 vs 证据的逐条差异（空 = 一致）；反证用例传不同输入即验证同一判法。"""
    by_model = _by_model(evidence)
    reachable = bool(evidence.get("reachable"))
    problems: list[str] = []
    for model_name in sorted(COMMANDCODE_MODELS):
        caps = declared.get(model_name, set())
        entry = by_model.get(model_name, {})
        if not reachable:
            if entry.get("status") != "skipped":
                problems.append(f"{model_name}: unreachable evidence must mark skipped")
            if caps != {"CHAT"}:
                problems.append(f"{model_name}: unreachable ⇒ only CHAT, declared {sorted(caps)}")
            continue
        tools_ok = bool((entry.get("tool_calls") or {}).get("supported"))
        schema_ok = bool((entry.get("json_schema") or {}).get("supported"))
        if ("TOOL_CALLING_NATIVE" in caps) != tools_ok:
            problems.append(
                f"{model_name}: {_TOOL_KEY} declared={_TOOL_KEY in caps} measured={tools_ok}"
            )
        if ("STRUCTURED_OUTPUT_NATIVE" in caps) != schema_ok:
            problems.append(
                f"{model_name}: {_SCHEMA_KEY} declared={_SCHEMA_KEY in caps} measured={schema_ok}"
            )
        if "CHAT" not in caps:
            problems.append(f"{model_name}: CHAT missing")
    return problems


def _tool_class_profile_ids() -> set[str]:
    """要求 `TOOL_CALLING_NATIVE` 的角色所用默认 profile（工具类候选面）。"""
    roles = load_roles(ROLES)
    tool_class: set[str] = set()
    for role in roles.values():
        if "TOOL_CALLING_NATIVE" in set(role.hard_model_capabilities.all_of):
            if role.default_model_profile:
                tool_class.add(str(role.default_model_profile))
    return tool_class


def _unmeasured_commandcode_in_profiles(
    profile_ids: set[str],
    evidence: dict[str, Any],
    profiles_override: dict[str, Any] | None = None,
) -> list[str]:
    """这些 profile 里出现、但证据未证明 `tool_calls` 的 commandcode 模型。"""
    by_model = _by_model(evidence)
    profiles = profiles_override if profiles_override is not None else load_model_profiles(PROFILES)
    models = load_models(MODELS)
    problems: list[str] = []
    for profile_id in sorted(profile_ids):
        profile = profiles.get(profile_id)
        if profile is None:
            continue
        for model_id in (profile.primary, *profile.fallback):
            model = models.get(model_id)
            if model is None or model.endpoint_id != "commandcode":
                continue
            entry = by_model.get(str(model.model_name), {})
            if not (entry.get("tool_calls") or {}).get("supported"):
                problems.append(
                    f"{profile_id}:{model_id} ({model.model_name}) has no measured tool_calls"
                )
    return problems


def test_the_probe_evidence_exists_and_names_all_five_models() -> None:
    evidence = _evidence()
    by_model = _by_model(evidence)
    assert set(by_model) == COMMANDCODE_MODELS, sorted(set(by_model) ^ COMMANDCODE_MODELS)
    assert evidence.get("credential_value_echoed") is False
    assert "credential_present" in evidence
    assert HISTORY_PROBE.is_file(), "上一轮 probe 证据必须保留为历史"


def test_capability_declarations_match_the_probe_evidence() -> None:
    """声明的能力与实测证据逐条一致；不可达 ⇒ 只声明 CHAT 且 status=skipped。"""
    evidence = _evidence()
    declared = _declared_capabilities()
    assert set(declared) == COMMANDCODE_MODELS, sorted(set(declared) ^ COMMANDCODE_MODELS)
    problems = _capability_problems(evidence, declared)
    assert problems == [], "; ".join(problems)


def test_a_probe_read_capability_mismatch_is_named() -> None:
    """反证：声明与证据不符（少声明 / 不可达却声明工具能力 / 把 skipped 说成通过）⇒ 红并点名。"""
    evidence = _evidence()
    declared = _declared_capabilities()
    assert _capability_problems(evidence, declared) == []
    model_name = sorted(COMMANDCODE_MODELS)[0]
    if evidence.get("reachable"):
        # 反向①：实测支持工具调用却只声明 CHAT（少声明）⇒ 红并点名。
        downgraded = {name: set(caps) for name, caps in declared.items()}
        downgraded[model_name] = {"CHAT"}
        problems = _capability_problems(evidence, downgraded)
        assert any(item.startswith(model_name) for item in problems), problems
        # 反向②：证据把某 skipped 模型说成通过工具调用，但声明仍只 CHAT ⇒ 红并点名。
        by_model = _by_model(evidence)
        skipped = sorted(
            name for name, entry in by_model.items() if entry.get("status") == "skipped"
        )
        assert skipped, "证据里应有未通过（skipped）的模型（如 subq-savant-1.4 不在 /models）"
        inflated_evidence = json.loads(json.dumps(evidence))
        for entry in inflated_evidence.get("models", []):
            if entry.get("model") == skipped[0]:
                entry["status"] = "probed"
                entry["tool_calls"] = {"supported": True, "status_code": 200, "error": None}
        problems = _capability_problems(inflated_evidence, declared)
        assert any(item.startswith(skipped[0]) for item in problems), problems
    else:
        # 不可达时证据必须标 skipped；声称通过或声明工具能力均红并点名。
        fake_evidence = json.loads(json.dumps(evidence))
        for entry in fake_evidence.get("models", []):
            if entry.get("model") == model_name:
                entry["status"] = "probed"
                entry["tool_calls"] = {"supported": True, "status_code": 200, "error": None}
        problems = _capability_problems(fake_evidence, declared)
        assert any(item.startswith(model_name) for item in problems), problems
        inflated = {name: set(caps) for name, caps in declared.items()}
        inflated[model_name] = {"CHAT", _TOOL_KEY}
        problems = _capability_problems(evidence, inflated)
        assert any(item.startswith(model_name) for item in problems), problems


def test_only_probe_passing_models_enter_tool_capable_profile_candidates() -> None:
    """只有通过工具调用的模型才允许进工具类 profile（`research_fast_tools` 类）候选。"""
    evidence = _evidence()
    tool_class = _tool_class_profile_ids()
    assert "research_fast_tools" in tool_class, (
        f"工具类 profile 面缺 research_fast_tools：{sorted(tool_class)}"
    )
    problems = _unmeasured_commandcode_in_profiles(tool_class, evidence)
    assert problems == [], "; ".join(problems)
    # 受判面非空：非评审回退池里的 commandcode 候选仍在（否则上面空转）。
    profiles = load_model_profiles(PROFILES)
    models = load_models(MODELS)
    for profile_id in ("commandcode_free", "research_fast", "research_fast_tools"):
        names = {
            models[model_id].model_name
            for model_id in (profiles[profile_id].primary, *profiles[profile_id].fallback)
            if models[model_id].endpoint_id == "commandcode"
        }
        assert names, f"{profile_id} 没有 commandcode 候选 ⇒ 受判面消失"


def test_a_skipped_model_in_a_tool_class_profile_is_named() -> None:
    """反证：任一未通过工具调用实测的模型出现在工具类 profile ⇒ 判红并点名。"""
    evidence = _evidence()
    by_model = _by_model(evidence)
    skipped = sorted(
        name
        for name, entry in by_model.items()
        if not (entry.get("tool_calls") or {}).get("supported")
    )
    assert skipped, "证据里应有未通过工具调用实测的模型（skipped）"
    # 构造一份把 skipped 模型塞进工具类 profile 的反证配置，用同一判法判红并点名。
    models = load_models(MODELS)
    skipped_ids = sorted(
        model_id
        for model_id, model in models.items()
        if model.endpoint_id == "commandcode" and str(model.model_name) in skipped
    )
    assert skipped_ids, "skipped 模型必须能对应到 commandcode 目录里的 model id"
    pressed = dict(load_model_profiles(PROFILES))
    pressed["research_fast_tools"] = ModelProfile(
        id="research_fast_tools", primary="coding_beta", fallback=["research_alpha", *skipped_ids]
    )
    problems = _unmeasured_commandcode_in_profiles(
        {"research_fast_tools"}, evidence, profiles_override=pressed
    )
    assert problems and all(
        any(model_id in item for item in problems) for model_id in skipped_ids
    ), problems


def test_review_profiles_do_not_reference_commandcode() -> None:
    """评审 profile 不得引用 commandcode（即便实测通过工具调用）。"""
    profiles = load_model_profiles(PROFILES)
    models = load_models(MODELS)
    offenders: list[str] = []
    for profile_id, profile in profiles.items():
        if profile_id in {"commandcode_free", "research_fast", "research_fast_tools"}:
            continue
        if profile_id.startswith("review"):
            for model_id in (profile.primary, *profile.fallback):
                if models[model_id].endpoint_id == "commandcode":
                    offenders.append(f"{profile_id}:{model_id}")
    assert offenders == [], f"评审 profile 引用了 commandcode：{offenders}"


def test_authorized_paid_models_are_unchanged() -> None:
    assert AUTHORIZED_PAID_MODELS == frozenset({
        "deepseek-v4.1-flash",
        "muse-spark-1.3-contributor",
    })


def test_the_expected_pool_is_still_five_models() -> None:
    assert len(_EXPECTED_POOL) == 5
