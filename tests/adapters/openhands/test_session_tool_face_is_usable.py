"""GOAL-20261125-117 EC-02：**会话工具面必须可用**（模型看得见参数、同名工具能调第二次）。

**它补哪一格**：EC-02 的重跑里，跑到评审相的会话被 SDK 的 stuck 检测器判死 ⇒ `session.failed`
⇒ 整条链失败。重跑日志逐字给出两处工具面缺陷（GOAL-117 残余 `W-4` 的前两项）：

1. **模型看不到任何参数名**：`SessionToolAction` 此前一个字段都没有 ⇒ SDK 渲染给模型的
   参数 schema 是空的 ⇒ 模型只能不带参数调用（日志：`Arguments:` 之后只有
   `kind: "SessionToolAction"`）⇒ `workspace_read` / `literature_search` /
   `artifact_read` 连续回 `requires a non-empty …` ⇒ 循环 ⇒ stuck。
2. **同名工具的第二次调用必失败**：参数制品的 key 曾是固定的 `session:{tool_id}`
   ⇒ 第二次调用时制品已存在而 `argument_digest` 按新参数算 ⇒ provider 侧
   `tool args digest mismatch` ⇒ 模型无法在同一个会话里「先搜一次、再细化一次」。

**判什么**：
- 正向：模型可见的参数 schema 里有 `query` / `ids` / `artifact_id` / `run_id` 等名字；
  `arguments()` 只回传非空声明字段，额外字段仍可平铺传入（不因白名单缺席而拒收）。
- 正向（端到端）：同一个会话（同一 conversation 上下文）里用**不同**参数调同名工具
  两次，两次都真的到达 provider 且参数各自正确。
- 反证：空 action ⇒ `arguments()` 为空（**不**替模型编造参数）。

**不判什么**：不判模型会不会用对参数（那是模型行为）；不判 provider 的业务语义
（各自契约另有判据）。
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from adapters.fakes import FakeArtifactStore, FakePolicyEvaluator
from adapters.openhands.session_tool_invocation import SessionToolSpec, make_tool_invoker
from adapters.openhands.session_tools import SessionToolAction
from adapters.research_tools.europe_pmc import (
    EUROPE_PMC_BASE_URL,
    EuropePmcConfig,
    EuropePmcProvider,
)
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy
from packages.domain.enums import EffectClass, ProviderType, TrustLevel
from packages.domain.tools import ToolProviderSpec
from tests.contracts.europe_pmc_support import QUERY_KEY, real_record, search_payload

PROVIDER_ID = "europe_pmc"
SEARCH_TOOL = "literature_search"
CAPABILITY = "literature.search"

SPEC = ToolProviderSpec(
    id=PROVIDER_ID,
    kind=ProviderType.REST,
    trust_level=TrustLevel.VERIFIED,
    capabilities=["literature.search", "literature.read"],
    effect_class=EffectClass.READ_ONLY,
    transport="rest",
    network_domains=["www.ebi.ac.uk"],
)


class _RecordingTransport:
    """记录每个请求的检索串（判据读的是**真的发出去了什么**）。"""

    def __init__(self) -> None:
        self.queries: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.queries.append(request.url.params.get(QUERY_KEY, ""))
        return httpx.Response(200, json=search_payload(real_record()))

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))


def _invoker(transport: _RecordingTransport, store: Any) -> Any:
    provider = EuropePmcProvider(
        store,
        config=EuropePmcConfig(base_url=EUROPE_PMC_BASE_URL, min_request_interval_seconds=0.0),
        http_client=transport.client(),
        url_policy=EndpointUrlPolicy(),
        spill_threshold_bytes=1,
        sleep=lambda _seconds: None,
    )
    return make_tool_invoker(
        SessionToolSpec(provider_id=PROVIDER_ID, tool_id=SEARCH_TOOL, capability=CAPABILITY),
        providers={PROVIDER_ID: provider},
        provider_specs={PROVIDER_ID: SPEC},
        artifacts=store,
        policy=FakePolicyEvaluator(),
    )


def test_the_model_visible_schema_names_the_tool_parameters() -> None:
    """正向：模型能看见参数名（此前 schema 是空的 ⇒ 只能空参调用）。"""
    properties = set(SessionToolAction.model_json_schema().get("properties", {}))
    expected = {
        "query",
        "retmax",
        "ids",
        "artifact_id",
        "run_id",
        "path",
        "content",
        "argv",
        "cwd",
        "timeout_seconds",
    }
    missing = expected - properties
    assert not missing, f"模型看不到这些参数名：{sorted(missing)}"


def test_declared_arguments_are_carried_and_extras_still_pass() -> None:
    """正向：声明字段（非空）与额外字段都被传下去。"""
    action = SessionToolAction.model_validate({
        "query": "alpha",
        "retmax": 3,
        "extra_field": "kept",
    })
    assert action.arguments() == {"query": "alpha", "retmax": 3, "extra_field": "kept"}


def test_an_empty_action_does_not_invent_arguments() -> None:
    """反证：模型什么都没给 ⇒ 桥收到的就是空参数（不替它编）。"""
    assert SessionToolAction().arguments() == {}


def test_two_calls_in_one_session_carry_their_own_arguments() -> None:
    """正向（端到端）：同一会话里同名工具用不同参数调两次，两次都到达且参数正确。"""
    transport = _RecordingTransport()
    store = FakeArtifactStore()
    invoker = _invoker(transport, store)

    first = invoker({"query": "alpha"}, None)
    second = invoker({"query": "beta"}, None)

    assert transport.queries == ["alpha", "beta"], (
        "两次调用必须各自带着自己的参数到达 provider；"
        f"实测请求检索串 {transport.queries}（第二次若复用第一次的制品，会在这里或校验处失败）"
    )
    assert "alpha" in first and "beta" in second


def test_a_repeated_identical_call_also_succeeds() -> None:
    """边界：同样的参数调两次也必须成功（幂等不是「第二次报错」）。"""
    transport = _RecordingTransport()
    invoker = _invoker(transport, FakeArtifactStore())

    invoker({"query": "same"}, None)
    invoker({"query": "same"}, None)

    assert transport.queries == ["same", "same"]


def test_a_missing_argument_is_still_refused_by_the_provider() -> None:
    """反证：空参数**不会**被桥补全 —— provider 仍点名拒绝（工具面不替模型猜）。"""
    from packages.application.ports.errors import InvalidInputError

    transport = _RecordingTransport()
    invoker = _invoker(transport, FakeArtifactStore())

    with pytest.raises(InvalidInputError):
        invoker({}, None)


def test_each_tool_description_states_its_purpose_and_parameters() -> None:
    """正向（W-5）：模型看到的是**这个工具**的说明，不是一句通用话。

    实测缺口：通用说明下模型只能逐个试（62 次调用里 57 次无效）。判据钉两件事：
    说明里出现它**必需的参数名**，以及它**不该调**的条件（读面工具）。
    """
    from adapters.openhands.session_tools import _TOOL_DESCRIPTIONS

    expected = {
        "literature.search": ("query",),
        "literature.read": ("ids",),
        "artifact.read": ("id",),
        "workspace.read": ("run id",),
    }
    for capability, needles in expected.items():
        text = _TOOL_DESCRIPTIONS.get(capability, "")
        missing = [needle for needle in needles if needle not in text]
        assert not missing, (capability, "说明里缺少必需的参数/条件", missing, text)

    for capability in ("artifact.read", "workspace.read"):
        text = _TOOL_DESCRIPTIONS[capability].lower()
        assert "only when" in text or "without it" in text, (
            capability,
            "读面工具必须说明**什么时候不该调**（否则模型会把轮次耗在猜 id 上）",
            text,
        )


def test_the_bound_tool_carries_the_specific_description() -> None:
    """正向（W-5）：注册出来的工具实例带的是**该工具**的说明（不是兜底那句）。"""
    from adapters.openhands.session_tools import _TOOL_DESCRIPTIONS, bound_tool_class

    def _echo(_args: dict[str, object], _conversation: object = None) -> str:
        return "ok"

    tool_class = bound_tool_class("literature.search", _echo)
    created = tool_class.create()
    description = created[0].description
    assert description == _TOOL_DESCRIPTIONS["literature.search"], description
    assert "bridged to its provider" not in description, description
