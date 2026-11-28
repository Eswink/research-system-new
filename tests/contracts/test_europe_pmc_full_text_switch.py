"""GOAL-20261125-117 EC-07：**PMC OA 全文开关**（缺省关；开了才抓）。

**它补哪一格**：本仓的检索只有元数据与摘要 ⇒ References 天然很短（协议注释已如实登记）。
EC-07 要一个**开关**：缺省**关**（既有读数与成本逐字节不变），开了才为带 **PMCID** 的记录
再取一次 `fullTextXML`。

**判据的四条臂**：

1. **默认关 = 零额外请求**：同一份响应下，`include_full_text=False` 只发「检索 + 逐 id 读取」
   的请求数，`full_text` 键一个都不出现；
2. **开了才抓**：`include_full_text=True` ⇒ 带 PMCID 的记录各多一次 `fullTextXML` 请求，
   结果里 `full_text_status == "fetched"` 且 `full_text_chars > 0`；
3. **没有 PMCID 不抓**：记录缺 PMCID ⇒ `full_text_status == "no_pmcid"`、零额外请求；
4. **截断可见**：超过 `full_text_max_chars` 时以 `…` 结尾（不静默丢内容）。

**不判什么**：不判全文质量、不判 XML 语义（那是下游读者的事）；本判据只判「开关真的在控制
一次网络请求」，以及「关着时行为逐字不变」。
"""

from __future__ import annotations

import httpx
import pytest

from adapters.fakes import FakeArtifactStore
from adapters.research_tools.europe_pmc import (
    EUROPE_PMC_BASE_URL,
    EuropePmcConfig,
    EuropePmcProvider,
)
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy
from packages.application.ports.errors import InvalidInputError
from packages.domain.enums import ToolResultStatus
from tests.contracts.europe_pmc_support import (
    PROVIDER,
    READ_TOOL,
    call_port,
    make_call,
    put_args,
    read_args,
    real_record,
    search_payload,
    spilled_payload,
)

PMCID = "PMC1000000"
FULL_TEXT = "<article><body><p>" + ("full text body " * 40) + "</p></body></article>"


class _Transport:
    """记录每个请求的 URL；`fullTextXML` 腿返回 XML，检索腿返回 JSON。"""

    def __init__(self, *, pmcid: str = PMCID, full_text: str = FULL_TEXT) -> None:
        self.urls: list[str] = []
        self._pmcid = pmcid
        self._full_text = full_text

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        if request.url.path.endswith("/fullTextXML"):
            return httpx.Response(200, text=self._full_text)
        record = real_record()
        if self._pmcid:
            record["pmcid"] = self._pmcid
        return httpx.Response(200, json=search_payload(record))

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))

    @property
    def full_text_requests(self) -> list[str]:
        return [url for url in self.urls if url.endswith("/fullTextXML")]


def _provider(
    transport: _Transport, *, include_full_text: bool, max_chars: int = 20000
) -> tuple[EuropePmcProvider, FakeArtifactStore]:
    store = FakeArtifactStore()
    provider = EuropePmcProvider(
        store,
        config=EuropePmcConfig(
            base_url=EUROPE_PMC_BASE_URL,
            min_request_interval_seconds=0.0,
            include_full_text=include_full_text,
            full_text_max_chars=max_chars,
        ),
        http_client=transport.client(),
        url_policy=EndpointUrlPolicy(),
        spill_threshold_bytes=1,
        sleep=lambda _seconds: None,
    )
    return provider, store


def _read(provider: object, store: object) -> dict[str, object]:
    args = read_args()
    call = make_call(READ_TOOL, args)
    put_args(store, call, args)  # type: ignore[arg-type]
    result = call_port(provider, PROVIDER, call)
    assert getattr(result, "status") is ToolResultStatus.SUCCEEDED
    return spilled_payload(store, result, READ_TOOL)  # type: ignore[arg-type]


def test_the_switch_is_off_by_default_and_costs_no_extra_request() -> None:
    """反证（缺省关）：零额外请求，结果里没有全文键。"""
    transport = _Transport()
    provider, store = _provider(transport, include_full_text=False)
    payload = _read(provider, store)

    assert transport.full_text_requests == [], transport.urls
    articles = payload["articles"]
    assert isinstance(articles, list) and articles
    assert all("full_text" not in article for article in articles), articles[0]


def test_turning_the_switch_on_fetches_full_text_for_pmc_records() -> None:
    """正向（开了才抓）：多一次 `fullTextXML` 请求，全文挂在同一条 article 上。"""
    transport = _Transport()
    provider, store = _provider(transport, include_full_text=True)
    payload = _read(provider, store)

    assert len(transport.full_text_requests) == 1, transport.urls
    article = payload["articles"][0]  # type: ignore[index]
    assert article["full_text_status"] == "fetched", article
    assert article["full_text_chars"] == len(FULL_TEXT), article
    assert "full text body" in str(article["full_text"])


def test_a_record_without_a_pmcid_is_not_fetched() -> None:
    """边界：没有 PMCID ⇒ 不抓、状态点名 `no_pmcid`、零额外请求。"""
    transport = _Transport(pmcid="")
    provider, store = _provider(transport, include_full_text=True)
    payload = _read(provider, store)

    assert transport.full_text_requests == [], transport.urls
    article = payload["articles"][0]  # type: ignore[index]
    assert article["full_text_status"] == "no_pmcid", article
    assert "full_text" not in article


def test_the_truncation_is_visible() -> None:
    """边界：超过上限 ⇒ 以 `…` 结尾（截断可见，不静默丢）。"""
    transport = _Transport()
    provider, store = _provider(transport, include_full_text=True, max_chars=50)
    payload = _read(provider, store)

    text = str(payload["articles"][0]["full_text"])  # type: ignore[index]
    assert text.endswith("…"), text[-10:]
    assert len(text) == 51, len(text)


def test_the_full_text_url_is_the_same_host_and_never_takes_a_host_from_the_record() -> None:
    """反证（安全面）：全文 URL 的主机来自 `base_url`，PMCID 只作**路径段**。

    标识里塞进 `../` 或别的 URL 都不会改变主机 —— 非法字符在建 URL 时就被剔掉，
    空标识则点名拒绝（不构造一个指向别处的请求）。
    """
    from urllib.parse import urlsplit

    from adapters.research_tools.europe_pmc_runtime import full_text_endpoint

    url = full_text_endpoint(EUROPE_PMC_BASE_URL, "../../evil.example.com/PMC1")
    parsed = urlsplit(url)
    assert parsed.netloc == urlsplit(EUROPE_PMC_BASE_URL).netloc, url
    assert "evil" not in parsed.netloc

    with pytest.raises(InvalidInputError):
        full_text_endpoint(EUROPE_PMC_BASE_URL, "   ")
