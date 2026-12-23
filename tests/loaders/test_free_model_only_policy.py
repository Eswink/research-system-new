"""EC-01：**零价集合 ∪ 用户显式授权的计价模型**，且端点指向新站。

**它补哪一格**（GOAL-20261119-115 建档实测）：换站之后「我们只用免费模型」这条纪律
只写在 YAML 注释里 —— 往 `models.yaml` 加一个收费模型名，全仓没有任何判据会红，
而后果是**真实扣费**。这不是一条"好看的门"，它是钱包边界。

**2026-12-01 变更（用户拍板）**：上游下线 `hy4-flash-free` 与 `hungerg-free`（均 410
`ModelDeprecated`）⇒ 零价集合只剩 `beam-free` / `iceman-contributor-free`，四个独立
角色（写作组 / 评审 A / 评审 B / 创新点作者）排不出来。用户当日拍板**解禁**
`deepseek-v4.1-flash` 与 `muse-ember-1.1`（两者计价；后者 2026-12-23 替代已 410 下架的
`muse-spark-1.3-contributor`）。规则因此从
「只允许零价」收紧为「**零价集合 ∪ 这两个显式授权的计价模型**」；其它任何收费名
（例如 `deepseek-v4-pro`）仍判红并点名。

**判什么**（每条都指向具体字节或具体名字）：

1. `models.yaml` 的每个 `model_name` ∈ **零价集合 ∪ `AUTHORIZED_PAID_MODELS`**；零价集合
   由 `GET https://opencode.ai/inference/go/v1/models` 的 `cost.text.*.price == 0` 推出。
   判据读**离线夹具**（`tests/fixtures/free_models_catalog.json`，2026-12-01 实查裁剪），
   因此**默认零出网**；`test_the_live_catalog_still_agrees` 是那条显式开关的真查用例。
2. `main.base_url` = `/inference/go/openai/v1`、`agnes-anthropic.base_url` =
   `/inference/go/anthropic/v1`（**不是** `/inference/v1` 那棵另一棵树，也不是旧站）。
3. `main.discovery.allow_models` 恰是「零价集合 ∪ 授权集合」（声明面与实测面逐字相同）。
4. 两个端点都带 `x-opencode-session` 静态头：新站的推理面缺它即 400
   （2026-11-20 实测），没有它整条运行链不可用。

**反证臂**（本文件自带，不靠外部脚本）：把任一 `model_name` 换成夹具里的**未授权**收费名
（`deepseek-v4-pro`）⇒ 判据必须红且**点名**该模型；把 `extra_headers` 摘掉 ⇒ 判红。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from adapters.contracts.models_loaders import load_llm_endpoints, load_models
from tests.e2e.live_switch_support import (
    live_e2e_switch_enabled,
    live_run_switch_off_reason,
)

_ROOT = Path(__file__).resolve().parents[2]
_MODELS = "examples/config/models.yaml"
_ENDPOINTS = "examples/config/llm_endpoints.yaml"
_CATALOG = _ROOT / "tests" / "fixtures" / "free_models_catalog.json"

#: 新站的 OpenAI 兼容面（run 腿只能走这条）。
_OPENAI_BASE_URL = "https://opencode.ai/inference/go/openai/v1"
#: 新站的 Anthropic 面（probe 腿）。
_ANTHROPIC_BASE_URL = "https://opencode.ai/inference/go/anthropic/v1"
#: 推理面必填的会话路由头（实测 400 `MissingSessionID`）。
_SESSION_HEADER = "x-opencode-session"

#: 用户 2026-12-01 拍板解禁的两个**计价**模型（上游下线两个零价模型后，四个独立角色
#: 排不出来）。除它们之外的收费名一律判红 —— 这是钱包边界的**唯一**例外，理由与日期
#: 写在这里，不许扩大：加名字属用户决策，不是测试可以自行放宽的面。
AUTHORIZED_PAID_MODELS: frozenset[str] = frozenset({
    "deepseek-v4.1-flash",
    "muse-ember-1.1",
})


def catalog() -> dict[str, Any]:
    # `cast` 而不是 `# type: ignore`：strict 配置下后者是 syntax error（既有纪律）。
    return cast(dict[str, Any], json.loads(_CATALOG.read_text(encoding="utf-8")))


def zero_price_models(payload: dict[str, Any]) -> set[str]:
    """从 `/models` 响应里挑出**零价**模型 id。

    判法：把 `cost.text` 下所有 `price` 数字取出来，**全部为 0** 才算零价。
    `cost.text.input.cache.read` 也算（缓存读价非零的模型不是"免费"）。
    一个没有 `price` 字段的模型**不**算零价（缺证据 ≠ 免费）。
    """
    free: set[str] = set()
    for item in payload.get("data", []):
        prices = _prices((item.get("cost") or {}).get("text") or {})
        if prices and all(price == 0 for price in prices):
            free.add(str(item["id"]))
    return free


def _prices(node: Any) -> list[float]:
    found: list[float] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "price" and isinstance(value, (int, float)):
                found.append(float(value))
            else:
                found.extend(_prices(value))
    return found


def declared_model_names(path: Path | None = None) -> list[str]:
    """`models.yaml` 的 `model_name` 行（只读**声明行**，不读注释）。

    注释里写旧模型名不会让判据变绿，也不会让它变红 —— 判据要判的是"配了什么"。
    """
    target = path or (_ROOT / _MODELS)
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return [str(item["model_name"]) for item in (raw.get("models") or {}).values()]


#: Command Code 本地代理的模型闭集（GOAL-20261217-128 EC-02）：**恰五个** `:free` 模型，
#: 逐字来自用户 2026-12-17 拍板（`examples/config/models.yaml` 的 `commandcode` 目录）。
COMMANDCODE_MODELS: frozenset[str] = frozenset({
    "commandcode-plan/recursive/flint-v1.1:free",
    "commandcode-plan/reflection/beam-contributor:free",
    "commandcode-plan/stealth/glyph-cluster:free",
    "commandcode-plan/stealth/crux-alpha:free",
    "commandcode-plan/subquadratic/subq-savant-1.4:free",
})
#: Command Code 本地代理的 loopback 声明前缀（只读探测确认 OpenAI 面在 `/v1`）。
COMMANDCODE_BASE_URL = "http://127.0.0.1:3425"
#: opencode 端点的域前缀（既有判定）。
_OPENCODE_DOMAIN_PREFIX = "https://opencode.ai/inference/go/"


class TestOnlyFreeModelsAreConfigured:
    """受判面：`models.yaml` 的九个 `model_name` 落在零价集合 ∪ 授权集合里。"""

    def test_the_catalog_reading_is_non_vacuous(self) -> None:
        """零价集合**非空**，且是 2026-12-17 实查的三个（空集合会让下面那条断言空转成永久绿）。

        **2026-12-17 实查刷新**（GOAL-128 EC-01，`GET /models` 37 条，由
        `tools/refresh_free_model_catalog.py` 落盘）：`muse-ember-1.1-free` 已下架 ⇒ 零价集合 =
        `beam-contributor` / `iceman-contributor-free` / `subq-savant-1.4-free`。
        **下架的免费模型逐个点名**（govern 420/410 的先例）：
        `hy4-flash-free`（2026-12-01 410）、`hungerg-free`（2026-12-01 410）、
        `beam-free`（2026-12-14 目录中消失）、`muse-ember-1.1-free`（2026-12-17 目录中消失）。
        """
        free = zero_price_models(catalog())
        assert free == {
            "beam-contributor",
            "iceman-contributor-free",
            "subq-savant-1.4-free",
        }, sorted(free)

    def test_retired_free_models_are_not_in_the_zero_set(self) -> None:
        """**反证臂**：把已下架的免费名留在集合里 ⇒ 红（保留即假装它还免费可用）。"""
        free = zero_price_models(catalog())
        retired = sorted(
            {"hy4-flash-free", "hungerg-free", "beam-free", "muse-ember-1.1-free"} & free
        )
        assert not retired, f"这些下架的免费模型仍在零价集合里：{retired}"

    def test_the_new_free_models_are_really_zero_price_in_the_fixture(self) -> None:
        """**反证臂**：仍零价的 free 名字必须在夹具里**带零价事实**，不是只出现在 allow_models。"""
        free = zero_price_models(catalog())
        for name in ("subq-savant-1.4-free",):
            assert name in free, f"{name} 不在夹具推出的零价集合里：{sorted(free)}"
        # 反向：它在夹具里有 `cost.text` 的 price 事实（缺字段 ≠ 免费）。
        rows = {
            str(item.get("id")): item
            for item in catalog().get("data", [])
            if isinstance(item, dict)
        }
        for name in ("subq-savant-1.4-free",):
            assert name in rows, f"夹具没有 {name} 这一行"
            assert _prices((rows[name].get("cost") or {}).get("text") or {}), (
                f"{name} 在夹具里没有 price 事实 ⇒ 零价判定空转"
            )

    def test_every_mentioned_refresh_tool_exists(self) -> None:
        """**修「假修法」**（GOAL-124 EC-06）：判词点名的 `tools/*.py` 必须真实存在。

        此前本文件的失败消息让用户跑 `tools/refresh_free_model_catalog.py`，而该文件
        **从未存在**。判词给出不可执行的修法，与「判据绿但读面空」同族：把这条消息
        当入口的用户只会得到「找不到文件」。现在那个文件由本 GOAL 写出来，并在这里
        **按路径存在性**钉住 —— 将来改消息或改文件名，任何一侧都会红。
        """
        import re

        text = (_ROOT / "tests" / "loaders" / "test_free_model_only_policy.py").read_text(
            encoding="utf-8"
        )
        mentioned = sorted(set(re.findall(r"tools/[A-Za-z0-9_-]+\.py", text)))
        assert mentioned, "本文件没有再点名任何刷新入口 ⇒ EC-06 的受判对象消失"
        missing = [item for item in mentioned if not (_ROOT / item).is_file()]
        assert not missing, f"判词点名了不存在的 tools 脚本：{missing}"

    def test_the_refresh_tool_is_idempotent(self) -> None:
        """**EC-06 反证**：刷新工具的序列化必须幂等（同一输入两次字节相同）。"""
        import importlib.util
        import sys

        name = "refresh_free_model_catalog"
        module = sys.modules.get(name)
        if module is None:
            path = _ROOT / "tools" / "refresh_free_model_catalog.py"
            spec = importlib.util.spec_from_file_location(name, path)
            assert spec is not None and spec.loader is not None, f"无法加载 {path}"
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
        payload = catalog()
        first = module._render(module.build_catalog(payload, "2026-12-14"))
        second = module._render(module.build_catalog(payload, "2026-12-14"))
        assert first == second, "刷新工具不幂等：同一输入两次渲染字节不同"
        # 也钉住它与现有夹具同构：重渲染既有夹具的行集合 = 夹具自身的行集合。
        rebuilt = json.loads(first)
        assert [row.get("id") for row in rebuilt["data"]] == sorted(
            str(row.get("id")) for row in payload["data"]
        )

    def test_every_configured_model_name_is_zero_price(self) -> None:
        """默认 `main` 目录的每个 `model_name` ∈ 零价集合 ∪ 授权集合；`commandcode` 目录
        只允许五元 `:free` 闭集（GOAL-128 EC-02）。"""
        free = zero_price_models(catalog())
        allowed = free | AUTHORIZED_PAID_MODELS
        models = yaml.safe_load((_ROOT / _MODELS).read_text(encoding="utf-8")) or {}
        main_names = [
            str(item["model_name"])
            for item in (models.get("models") or {}).values()
            if item.get("endpoint") != "commandcode"
        ]
        assert main_names, "models.yaml 里没有任何非 commandcode model_name ⇒ 受判面不成立"
        paid = sorted({name for name in main_names if name not in allowed})
        assert not paid, f"这些收费模型名出现在 models.yaml 里（会真实扣费）：{paid}"
        commandcode_names = {
            str(item["model_name"])
            for item in (models.get("models") or {}).values()
            if item.get("endpoint") == "commandcode"
        }
        assert commandcode_names == COMMANDCODE_MODELS, sorted(
            commandcode_names ^ COMMANDCODE_MODELS
        )
        assert all(name.endswith(":free") for name in commandcode_names), sorted(commandcode_names)

    def test_the_press_naming_a_paid_model_is_refused(self, tmp_path: Path) -> None:
        """**反证臂**：把任一 model_name 换成夹具里的**未授权**收费名 ⇒ 判据红且点名。"""
        text = (_ROOT / _MODELS).read_text(encoding="utf-8")
        pressed = text.replace("model_name: deepseek-v4.1-flash", "model_name: deepseek-v4-pro", 1)
        assert pressed != text, "按压前提失效：配置里没有 deepseek-v4.1-flash"
        target = tmp_path / "models.yaml"
        target.write_text(pressed, encoding="utf-8")
        allowed = zero_price_models(catalog()) | AUTHORIZED_PAID_MODELS
        raw = yaml.safe_load(pressed) or {}
        main_names = [
            str(item["model_name"])
            for item in (raw.get("models") or {}).values()
            if item.get("endpoint") != "commandcode"
        ]
        paid = sorted({name for name in main_names if name not in allowed})
        assert paid == ["deepseek-v4-pro"], paid

    def test_a_paid_model_really_is_absent_from_the_zero_set(self) -> None:
        """反证的**前提**也要判：`deepseek-v4-pro` 确实是收费的（否则上面那条空转）。"""
        assert "deepseek-v4-pro" not in zero_price_models(catalog())


class TestTheEndpointsPointAtTheNewStation:
    """受判面：两个 `base_url` 是新站的两张脸，且都带会话头。"""

    def test_the_run_leg_sits_on_the_openai_face(self) -> None:
        endpoints = load_llm_endpoints(_ENDPOINTS)
        assert endpoints["main"].base_url == _OPENAI_BASE_URL
        assert endpoints["main"].protocol == "OPENAI_COMPATIBLE"

    def test_the_probe_leg_sits_on_the_anthropic_face(self) -> None:
        endpoints = load_llm_endpoints(_ENDPOINTS)
        assert endpoints["agnes-anthropic"].base_url == _ANTHROPIC_BASE_URL
        assert endpoints["agnes-anthropic"].protocol == "ANTHROPIC"

    def test_neither_face_is_the_other_inference_tree(self) -> None:
        """`/inference/v1` 是**另一棵树**（模型集不同），别混用。

        **2026-12-17 改签（GOAL-128 EC-02）**：新增 `commandcode` 本地代理端点（loopback，
        不在 opencode 域）。原断言要求**所有**端点 `base_url` 在 opencode 域 —— 现改为
        「opencode 端点（`main` / `agnes-anthropic`）必须在 opencode 域 + `commandcode`
        必须是 loopback 声明」。判法强度不变：opencode 端点仍逐字在 go 树、`commandcode`
        逐字在 `http://127.0.0.1:3425`；闭集外的任何地址仍判红。
        """
        endpoints = load_llm_endpoints(_ENDPOINTS)
        for endpoint_id in ("main", "agnes-anthropic"):
            endpoint = endpoints[endpoint_id]
            assert "/inference/v1" not in endpoint.base_url, endpoint.base_url
            assert endpoint.base_url.startswith(_OPENCODE_DOMAIN_PREFIX), (
                f"{endpoint.id} 不在新站的 go 树里：{endpoint.base_url}"
            )
        commandcode = endpoints["commandcode"]
        assert commandcode.base_url.startswith(COMMANDCODE_BASE_URL), (
            f"commandcode 端点必须是 loopback 声明（{COMMANDCODE_BASE_URL}）："
            f"{commandcode.base_url}"
        )
        assert commandcode.base_url == f"{COMMANDCODE_BASE_URL}/v1", (
            f"commandcode 的 OpenAI 兼容面实测在 /v1：{commandcode.base_url}"
        )

    @pytest.mark.parametrize("endpoint_id", ["main", "agnes-anthropic"])
    def test_both_faces_declare_the_session_header(self, endpoint_id: str) -> None:
        """缺这个头 ⇒ 推理面 400（2026-11-20 实测，鉴权通过也拒）。"""
        endpoint = load_llm_endpoints(_ENDPOINTS)[endpoint_id]
        names = {name.lower() for name, _value in endpoint.extra_headers}
        assert _SESSION_HEADER in names, (
            f"{endpoint_id} 没有声明 {_SESSION_HEADER}："
            "新站的 chat/completions 会 400 MissingSessionID"
        )

    def test_the_session_header_is_not_a_credential(self) -> None:
        """反向：这条缝**不得**被用来携带凭据（域构造期就拒，这里判配置面没绕）。"""
        for endpoint in load_llm_endpoints(_ENDPOINTS).values():
            names = {name.lower() for name, _value in endpoint.extra_headers}
            assert not (names & {"authorization", "x-api-key"}), names


class TestTheDiscoveryDeclarationMatchesTheReading:
    """`allow_models` 是「零价 ∪ 授权」的**可读声明**；它必须与实测集合逐字相同。"""

    def test_allow_models_is_exactly_the_allowed_set(self) -> None:
        endpoints = load_llm_endpoints(_ENDPOINTS)
        assert endpoints["main"].discovery is not None
        declared = set(endpoints["main"].discovery.allow_models)
        allowed = zero_price_models(catalog()) | AUTHORIZED_PAID_MODELS
        assert declared == allowed, sorted(declared ^ allowed)


@pytest.mark.requires_live_llm
class TestTheLiveCatalogStillAgrees:
    """**显式开关**才跑的真查：夹具读数与当下的 `/models` 是否仍然一致。

    默认 skip 是**如实**的：本判据的零出网契约要求 CI 不依赖外部服务。
    `requires_live_llm` 只**允许**出网，它本身不跳过 —— 所以这里显式 `skip`，
    理由点名缺的开关。换站/换模型之后跑它来刷新夹具
    （`tools/refresh_free_model_catalog.py`）。
    """

    def test_the_live_catalog_still_agrees(self) -> None:
        if not live_e2e_switch_enabled():
            pytest.skip(live_run_switch_off_reason())
        import httpx

        response = httpx.get("https://opencode.ai/inference/go/v1/models", timeout=60.0)
        response.raise_for_status()
        live = zero_price_models(response.json())
        recorded = zero_price_models(catalog())
        assert live == recorded, (
            "零价集合与夹具读数不同：夹具已陈旧，用 tools/refresh_free_model_catalog.py 刷新"
            f"（live={sorted(live)} recorded={sorted(recorded)}）"
        )
        live_ids = {str(item.get("id")) for item in response.json().get("data", [])}
        missing = sorted(AUTHORIZED_PAID_MODELS - live_ids)
        assert not missing, f"授权的计价模型已不在站点目录里：{missing}"


def test_the_loader_points_at_the_file_this_judge_reads() -> None:
    """受判面自检：本文件判的是 `load_models` 读的那份文件（防止判据盯错路径）。"""
    loaded = load_models(_MODELS)
    allowed = zero_price_models(catalog()) | AUTHORIZED_PAID_MODELS
    assert loaded, "load_models 读出空目录 ⇒ 受判面不成立"
    by_endpoint: dict[str, list[str]] = {}
    for item in loaded.values():
        by_endpoint.setdefault(item.endpoint_id, []).append(item.model_name)
    for name in by_endpoint.get("main", []):
        assert name in allowed, name
    assert set(by_endpoint.get("commandcode", [])) == COMMANDCODE_MODELS, sorted(
        by_endpoint.get("commandcode", [])
    )


class TestTheCommandCodeLocalProxyEndpoint:
    """GOAL-20261217-128 EC-02：本地代理端点只做目录面，凭据只走 `credential_ref`。"""

    def test_the_commandcode_endpoint_is_loopback_and_carries_its_own_credential_ref(self) -> None:
        endpoint = load_llm_endpoints(_ENDPOINTS)["commandcode"]
        assert endpoint.protocol == "OPENAI_COMPATIBLE"
        assert endpoint.base_url == f"{COMMANDCODE_BASE_URL}/v1"
        assert endpoint.credential_ref == "COMMANDCODE_API_KEY"
        assert endpoint.enabled is True
        names = {name.lower() for name, _value in endpoint.extra_headers}
        assert not (names & {"authorization", "x-api-key"}), names

    def test_the_commandcode_models_stay_out_of_agents_and_review_profiles(self) -> None:
        """GOAL-129 EC-06 收紧后的绑定面：只在非评审回退池里，不进 agent / 评审 profile。

        GOAL-128 时这条是「完全不绑定」；GOAL-129 把五个模型接进 `commandcode_free`
        与 `research_fast.fallback`（非评审）⇒ 本条保留两条边界事实：agents.yaml 不引用；
        除 `commandcode_free` / `research_fast` 之外的 profile 不引用。评审角色链的
        逐条判据在 `tests/loaders/test_commandcode_fallback_pool.py`。

        **GOAL-20261220-131 EC-01 射程扩大（带理由）**：2026-12-20 只读 probe 实测
        `crux-alpha` / `flint-v1.1` / `beam-contributor` / `glyph-cluster` 通过工具调用，
        按 EC-01 把通过实测的模型加入**工具类** profile `research_fast_tools` 候选。
        断言强度不变：除三个非评审池 profile（`commandcode_free` / `research_fast` /
        `research_fast_tools`）之外任何 profile（尤其评审）引用 commandcode 仍判红。
        """
        agents_text = (_ROOT / "examples" / "config" / "agents.yaml").read_text(encoding="utf-8")
        assert "commandcode" not in agents_text, agents_text
        profiles_text = (_ROOT / "examples" / "config" / "model_profiles.yaml").read_text(
            encoding="utf-8"
        )
        profiles = (yaml.safe_load(profiles_text) or {}).get("model_profiles") or {}
        assert "commandcode_free" in profiles, sorted(profiles)
        allowed_pool_profiles = ("commandcode_free", "research_fast", "research_fast_tools")
        leaking = sorted(
            profile_id
            for profile_id, profile in profiles.items()
            if profile_id not in allowed_pool_profiles
            and "commandcode" in json.dumps(profile, ensure_ascii=False)
        )
        assert not leaking, f"这些 profile 仍引用 commandcode（只允许非评审回退池）：{leaking}"
        # 反证臂：评审 profile 合成带 commandcode 候选 ⇒ 同一判法必点名。
        injected = dict(profiles)
        injected["critic_independent"] = {"primary": "commandcode_crux_alpha"}
        offenders = sorted(
            profile_id
            for profile_id, profile in injected.items()
            if profile_id not in allowed_pool_profiles
            and "commandcode" in json.dumps(profile, ensure_ascii=False)
        )
        assert offenders == ["critic_independent"], offenders

    def test_the_default_url_policy_still_denies_localhost(self) -> None:
        """本地代理不改默认姿态：默认 `EndpointUrlPolicy` 仍拒 `http://127.0.0.1:3425/v1`。"""
        from packages.application.model_relay.endpoint_policy import (
            EndpointUrlPolicy,
            endpoint_url_refusal,
        )

        refusal = endpoint_url_refusal(f"{COMMANDCODE_BASE_URL}/v1", EndpointUrlPolicy())
        assert refusal is not None and "localhost base_url not allowed" in refusal, refusal
