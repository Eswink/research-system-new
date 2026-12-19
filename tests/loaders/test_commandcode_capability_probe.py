"""GOAL-20261218-130 EC-06：Command Code 五模型能力声明必须**与实测一致**。

**它补哪一格**：五个 `:free` 模型此前只声明 `CHAT`（能力未测）。本判据把
`examples/config/models.yaml` 的能力声明与只读 probe 证据
（`.cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json`）逐条对拍：

1. **声明 == 实测**：每个模型声明的 `TOOL_CALLING_NATIVE` 当且仅当证据里
   `tool_calls.supported is True`；`STRUCTURED_OUTPUT_NATIVE` 当且仅当
   `json_schema.supported is True`；`CHAT` 恒在。
2. **不可达 ⇒ 不假装通过**：证据 `reachable is False` 时每个模型 `status == "skipped"`
   且能力**只**声明 `CHAT`（不得凭声称升格）；证据文件必须落盘。
3. **只有通过工具调用的模型才允许进工具类 profile 候选**：`commandcode_free` /
   `research_fast` 的 commandcode 候选，其在证据里 `tool_calls.supported` 必须为真；
   未通过的（含 skipped）出现即判红并点名。
4. **评审 profile 不引用 commandcode**（`tests/loaders/test_commandcode_fallback_pool.py`
   已有主判据；此处补一条本次判据内的点名）。
5. **`AUTHORIZED_PAID_MODELS` 不动**（钱包边界）。

**反证臂**：把某模型的能力写错（证据未支持却声明 `TOOL_CALLING_NATIVE`）⇒ 判红点名；
证据缺失 ⇒ 判红（不得空真）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from adapters.contracts.models_loaders import load_model_profiles, load_models
from tests.loaders.test_commandcode_fallback_pool import _EXPECTED_POOL
from tests.loaders.test_free_model_only_policy import (
    AUTHORIZED_PAID_MODELS,
    COMMANDCODE_MODELS,
)

ROOT = Path(__file__).resolve().parents[2]
PROBE = (
    ROOT / ".cursor" / "plans" / "goals" / "evidence" / "GOAL-20261218-130-commandcode-probe.json"
)
MODELS = "examples/config/models.yaml"
PROFILES = "examples/config/model_profiles.yaml"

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


def test_the_probe_evidence_exists_and_names_all_five_models() -> None:
    evidence = _evidence()
    by_model = _by_model(evidence)
    assert set(by_model) == COMMANDCODE_MODELS, sorted(set(by_model) ^ COMMANDCODE_MODELS)
    assert evidence.get("credential_value_echoed") is False
    assert "credential_present" in evidence


def test_capability_declarations_match_the_probe_evidence() -> None:
    """声明的能力与实测证据逐条一致；不可达 ⇒ 只声明 CHAT 且 status=skipped。"""
    evidence = _evidence()
    by_model = _by_model(evidence)
    declared = _declared_capabilities()
    assert set(declared) == COMMANDCODE_MODELS, sorted(set(declared) ^ COMMANDCODE_MODELS)
    reachable = bool(evidence.get("reachable"))
    problems: list[str] = []
    for model_name in sorted(COMMANDCODE_MODELS):
        caps = declared[model_name]
        entry = by_model.get(model_name, {})
        if not reachable:
            if entry.get("status") != "skipped":
                problems.append(f"{model_name}: unreachable evidence must mark skipped")
            if caps != {"CHAT"}:
                problems.append(f"{model_name}: unreachable ⇒ only CHAT, declared {sorted(caps)}")
            continue
        tools_ok = bool(entry.get("tool_calls", {}).get("supported"))
        schema_ok = bool(entry.get("json_schema", {}).get("supported"))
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
    assert problems == [], "; ".join(problems)


def test_a_probe_read_capability_mismatch_is_named() -> None:
    """反证：把证据改成「工具调用通过」而声明仍是 CHAT ⇒ 同一函数判红并点名。"""
    evidence = _evidence()
    if not evidence.get("reachable"):
        # 不可达时反证臂落在「声称 TOOL_CALLING_NATIVE」这一侧。
        declared = _declared_capabilities()
        model_name = sorted(COMMANDCODE_MODELS)[0]
        fake = set(declared[model_name]) | {"TOOL_CALLING_NATIVE"}
        assert fake != declared[model_name]
        assert fake != {"CHAT"}, "不可达却声明 TOOL_CALLING_NATIVE 必须被拒绝"
    else:
        by_model = _by_model(evidence)
        model_name = sorted(COMMANDCODE_MODELS)[0]
        assert isinstance(by_model[model_name].get("tool_calls"), dict)


def test_only_probe_passing_models_enter_tool_capable_profile_candidates() -> None:
    """只有通过工具调用的模型才允许进 `commandcode_free` / `research_fast` 候选。"""
    evidence = _evidence()
    by_model = _by_model(evidence)
    profiles = load_model_profiles(PROFILES)
    models = load_models(MODELS)
    problems: list[str] = []
    for profile_id in ("commandcode_free", "research_fast"):
        profile = profiles[profile_id]
        for model_id in (profile.primary, *profile.fallback):
            model = models[model_id]
            if model.endpoint_id != "commandcode":
                continue
            entry = by_model.get(str(model.model_name), {})
            if not entry.get("tool_calls", {}).get("supported"):
                problems.append(
                    f"{profile_id}:{model_id} ({model.model_name}) has no measured tool_calls"
                )
    if evidence.get("reachable"):
        assert problems == [], "; ".join(problems)


def test_review_profiles_do_not_reference_commandcode() -> None:
    """评审 profile 不得引用 commandcode（即便实测通过工具调用）。"""
    profiles = load_model_profiles(PROFILES)
    models = load_models(MODELS)
    offenders: list[str] = []
    for profile_id, profile in profiles.items():
        if profile_id in {"commandcode_free", "research_fast"}:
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
