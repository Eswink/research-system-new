"""GOAL-20261125-117 EC-02：Europe PMC 的**瞬时失败重试**（一类失败 = 一条判据 + 反证臂）。

**它补哪一格**：EC-01 的基线读数里，15 次失败**全部**落在检索相，类别是
`TOOL_TIMEOUT` / `TOOL_UNAVAILABLE`。真因不是「检索坏了」而是**上游延迟分布**：
同一端点在本机实测 1.6s / 14.3s / 39.5s（2026-11-25），而 provider 的每次 HTTP 请求
**只有一次机会**（30s 上限、零重试），而一个检索相要发 **1 + retmax** 次请求
（`literature_search` 一次、`literature_read` 逐 id 各一次）⇒ 任一次抖动就把整条
十一相链变成终态失败。AGENTS.md §7 早已要求「retry classification + exponential
backoff」；本判据只把那条要求落到**唯一真正出网**的 provider 上。

**判的是什么**：重试**只**作用于瞬时失败（超时 / 429 / 5xx / 传输层异常），且**有界**；
永久失败（4xx）**一次就抛**，类别不变；`max_attempts=1` 与改动前逐字同形。

**不判什么**：不判 Europe PMC 快不快（外部事实）；不判重试能救回多少次
（那是 EC-02 的重跑读数）。

三臂：
- 正向 —— 超时 / 5xx / 429 / 连接失败之后成功 ⇒ 结果正常返回，请求数按重试次数增长；
- 反向 —— 永久 4xx 不重试（请求数 == 1）；预算耗尽时**恰好** `max_attempts` 次且
  抛出的类别不漂移；
- 边界 —— `max_attempts=1` 时零重试（与改动前同形）；退避受上限约束。
"""

from __future__ import annotations

from collections.abc import Sequence

import httpx
import pytest

from adapters.fakes import FakeArtifactStore
from adapters.research_tools.europe_pmc import (
    EUROPE_PMC_BASE_URL,
    EuropePmcConfig,
    EuropePmcProvider,
)
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.errors import (
    PermanentPortError,
    PortTimeoutError,
    TransientPortError,
)
from packages.domain.enums import FailureCategory, ToolResultStatus
from tests.contracts.europe_pmc_support import (
    PROVIDER,
    SEARCH_TOOL,
    call_port,
    make_call,
    put_args,
    real_record,
    search_args,
    search_payload,
)

SCRIPTED = "simulated read timeout"


class ScriptedTransport:
    """按脚本逐次返回响应或抛异常的 MockTransport 宿主（同时记录请求数）。"""

    def __init__(self, script: Sequence[httpx.Response | Exception]) -> None:
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.script:
            return httpx.Response(200, json=search_payload(real_record()))
        action = self.script.pop(0)
        if isinstance(action, Exception):
            raise action
        return action

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))

    @property
    def count(self) -> int:
        return len(self.requests)


def _provider(
    transport: ScriptedTransport,
    *,
    max_attempts: int = 3,
    backoff_seconds: float = 1.0,
    max_backoff_seconds: float = 4.0,
    sleeps: list[float] | None = None,
) -> tuple[EuropePmcProvider, ArtifactStore]:
    """被测 provider + 它与判据**共用**的那个 ArtifactStore（参数制品落在它上面）。"""
    recorded = sleeps if sleeps is not None else []
    store = FakeArtifactStore()
    provider = EuropePmcProvider(
        store,
        config=EuropePmcConfig(
            base_url=EUROPE_PMC_BASE_URL,
            timeout_seconds=30.0,
            min_request_interval_seconds=0.0,
            max_attempts=max_attempts,
            backoff_seconds=backoff_seconds,
            max_backoff_seconds=max_backoff_seconds,
        ),
        http_client=transport.client(),
        url_policy=EndpointUrlPolicy(),
        spill_threshold_bytes=1,
        sleep=lambda seconds: recorded.append(seconds),
    )
    return provider, store


def _run(
    transport: ScriptedTransport,
    **kwargs: object,
) -> object:
    """跑一次 `literature_search` 并把异常原样抛给判据。"""
    provider, store = _provider(transport, **kwargs)  # type: ignore[arg-type]
    args = search_args()
    call = make_call(SEARCH_TOOL, args)
    put_args(store, call, args)
    return call_port(provider, PROVIDER, call)


def test_a_timeout_is_retried_and_the_call_succeeds() -> None:
    """正向：连续两次超时后成功 —— 结果正常返回，且**确实**重试了两次。"""
    transport = ScriptedTransport([
        httpx.ReadTimeout(SCRIPTED),
        httpx.ReadTimeout(SCRIPTED),
        httpx.Response(200, json=search_payload(real_record())),
    ])
    sleeps: list[float] = []
    result = _run(transport, sleeps=sleeps)

    assert getattr(result, "status") is ToolResultStatus.SUCCEEDED
    assert transport.count == 3, f"应当尝试 3 次（首发 + 2 次重试），实测 {transport.count}"
    assert sleeps == [1.0, 2.0], f"退避必须指数增长且受上限约束，实测 {sleeps}"


def test_a_server_error_is_retried_and_the_call_succeeds() -> None:
    """正向：5xx（`TOOL_UNAVAILABLE`）同属瞬时类 ⇒ 也重试。"""
    transport = ScriptedTransport([
        httpx.Response(503, text="upstream busy"),
        httpx.Response(200, json=search_payload(real_record())),
    ])
    result = _run(transport)

    assert getattr(result, "status") is ToolResultStatus.SUCCEEDED
    assert transport.count == 2, f"应当尝试 2 次，实测 {transport.count}"


def test_a_rate_limit_is_retried() -> None:
    """正向：429 走同一条通道（`request_document` 自己归类的瞬时失败）。"""
    transport = ScriptedTransport([
        httpx.Response(429, text="slow down"),
        httpx.Response(200, json=search_payload(real_record())),
    ])
    result = _run(transport)

    assert getattr(result, "status") is ToolResultStatus.SUCCEEDED
    assert transport.count == 2


def test_a_transient_connection_failure_is_retried() -> None:
    """正向：连接层失败（`TOOL_UNAVAILABLE`）也走同一条通道。"""
    transport = ScriptedTransport([
        httpx.ConnectError("simulated connect error"),
        httpx.Response(200, json=search_payload(real_record())),
    ])
    result = _run(transport)

    assert getattr(result, "status") is ToolResultStatus.SUCCEEDED
    assert transport.count == 2


def test_a_permanent_error_is_not_retried() -> None:
    """反证：4xx 是**永久**失败 ⇒ 一次就抛，绝不重试。"""
    transport = ScriptedTransport([httpx.Response(400, text="bad query")])
    with pytest.raises(PermanentPortError):
        _run(transport)

    assert transport.count == 1, f"永久失败必须只发一次请求，实测 {transport.count}"


def test_the_retry_budget_is_finite_and_keeps_the_category() -> None:
    """反证：全部超时 ⇒ **恰好** `max_attempts` 次，且类别仍是 `TOOL_TIMEOUT`。"""
    transport = ScriptedTransport([httpx.ReadTimeout(SCRIPTED) for _ in range(10)])
    with pytest.raises(PortTimeoutError) as error:
        _run(transport, max_attempts=3)

    assert transport.count == 3, f"重试预算必须恰为 3 次，实测 {transport.count}"
    assert error.value.failure_category is FailureCategory.TOOL_TIMEOUT


def test_the_transient_category_is_preserved_after_exhaustion() -> None:
    """反证：预算耗尽时抛**最后一次**的原异常（类别不漂移成别的类）。"""
    transport = ScriptedTransport([httpx.Response(503, text="busy") for _ in range(5)])
    with pytest.raises(TransientPortError) as error:
        _run(transport, max_attempts=2)

    assert transport.count == 2
    assert error.value.failure_category is FailureCategory.TOOL_UNAVAILABLE


def test_the_backoff_is_capped() -> None:
    """边界：退避指数增长但受 `max_backoff_seconds` 约束（不会无限翻倍）。"""
    transport = ScriptedTransport([httpx.ReadTimeout(SCRIPTED) for _ in range(10)])
    sleeps: list[float] = []
    with pytest.raises(PortTimeoutError):
        _run(transport, max_attempts=5, backoff_seconds=1.0, max_backoff_seconds=4.0, sleeps=sleeps)

    assert sleeps == [1.0, 2.0, 4.0, 4.0], f"退避序列应为 1,2,4,4，实测 {sleeps}"


def test_a_single_attempt_has_no_retry() -> None:
    """边界：`max_attempts=1` 与改动前同形（零重试、零等待）。"""
    transport = ScriptedTransport([httpx.ReadTimeout(SCRIPTED)])
    sleeps: list[float] = []
    with pytest.raises(PortTimeoutError):
        _run(transport, max_attempts=1, sleeps=sleeps)

    assert transport.count == 1
    assert sleeps == []
