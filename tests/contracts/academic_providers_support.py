"""EC-08 arXiv / OpenAlex 判据共享支持件（不含用例；规模门：测试文件 ≤ 450 行）。

常量：真实形态的 Atom feed 与 OpenAlex work 对象 + 两个 provider spec（`session_exposed:
false`）；辅助：`_Transport` 计数宿主、`_call` / `_put_args` 参数制品、`arxiv_provider` /
`openalex_provider` 装配函数。
"""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx

from adapters.fakes import FakeArtifactStore
from adapters.research_tools.arxiv import ArxivConfig, ArxivProvider
from adapters.research_tools.openalex import OpenAlexConfig, OpenAlexProvider
from packages.domain.core import Digest
from packages.domain.enums import EffectClass, ProviderType, TrustLevel
from packages.domain.tools import ToolCallRecord, ToolProviderSpec

ARXIV_SPEC = ToolProviderSpec(
    id="arxiv",
    kind=ProviderType.REST,
    trust_level=TrustLevel.VERIFIED,
    capabilities=["literature.search", "literature.read"],
    effect_class=EffectClass.READ_ONLY,
    network_domains=["export.arxiv.org", "arxiv.org"],
    session_exposed=False,
)
OPENALEX_SPEC = ToolProviderSpec(
    id="openalex",
    kind=ProviderType.REST,
    trust_level=TrustLevel.VERIFIED,
    capabilities=["citation.inspect"],
    effect_class=EffectClass.READ_ONLY,
    network_domains=["api.openalex.org"],
    session_exposed=False,
)

#: 真实形态的 arXiv Atom feed（字段取自 arXiv API 官方文档的响应示例结构）。
ARXIV_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>ArXiv Query</title>
  <entry>
    <id>http://arxiv.org/abs/2301.00001v1</id>
    <published>2023-01-01T00:00:00Z</published>
    <title>Frozen Embeddings for Low-Resource Classification</title>
    <summary>We compare TF-IDF and frozen embeddings.</summary>
    <author><name>Ann Author</name></author>
    <author><name>Bob Builder</name></author>
    <arxiv:journal_ref xmlns:arxiv="http://arxiv.org/schemas/atom">J Test</arxiv:journal_ref>
  </entry>
</feed>"""

EMPTY_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>ArXiv Query</title></feed>"""

OPENALEX_WORK = {
    "id": "https://openalex.org/W2036017706",
    "doi": "https://doi.org/10.1177/0310057x231212211",
    "title": "Exploring anaesthetists' views on the carbon footprint of anaesthesia",
    "publication_year": 2024,
    "type": "article",
    "cited_by_count": 12,
    "referenced_works": ["https://openalex.org/W1", "https://openalex.org/W2"],
    "related_works": ["https://openalex.org/W3"],
    "authorships": [
        {"author": {"display_name": "Ann Author"}},
        {"author": {"display_name": "Bob Builder"}},
    ],
    "primary_location": {"source": {"display_name": "Anaesth Intensive Care"}},
}


def make_call(tool_id: str, args: dict[str, object], key: str = "op-1") -> ToolCallRecord:
    raw = json.dumps(args, sort_keys=True).encode("utf-8")
    return ToolCallRecord(
        task_id="task-1",
        attempt=1,
        operation_key=key,
        tool_id=tool_id,
        capability="literature.search",
        argument_digest=Digest.of_bytes(raw),
    )


def put_args(store: FakeArtifactStore, call: ToolCallRecord, args: dict[str, object]) -> None:
    from packages.domain.artifacts import Artifact

    raw = json.dumps(args, sort_keys=True).encode("utf-8")
    store.put(
        Artifact(
            id=f"tool-args:{call.task_id}:{call.operation_key}",
            digest=Digest.of_bytes(raw),
            size_bytes=len(raw),
            media_type="application/json",
        ),
        raw,
    )


class Transport:
    def __init__(self, responder: Callable[[httpx.Request], httpx.Response]) -> None:
        self.requests: list[httpx.Request] = []
        self._responder = responder

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self._responder(request)

    @property
    def count(self) -> int:
        return len(self.requests)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))


def arxiv_provider(
    transport: Transport,
    *,
    store: FakeArtifactStore | None = None,
    base: str | None = None,
    max_attempts: int = 1,
) -> tuple[ArxivProvider, FakeArtifactStore]:
    from adapters.research_tools.arxiv import ARXIV_BASE_URL

    box = store if store is not None else FakeArtifactStore()
    provider = ArxivProvider(
        box,
        config=ArxivConfig(
            base_url=base or ARXIV_BASE_URL,
            min_request_interval_seconds=0.0,
            max_attempts=max_attempts,
        ),
        http_client=transport.client(),
        spill_threshold_bytes=1,
        sleep=lambda _delay: None,
    )
    return provider, box


def openalex_provider(
    transport: Transport, *, store: FakeArtifactStore | None = None, base: str | None = None
) -> tuple[OpenAlexProvider, FakeArtifactStore]:
    from adapters.research_tools.openalex import OPENALEX_BASE_URL

    box = store if store is not None else FakeArtifactStore()
    provider = OpenAlexProvider(
        box,
        config=OpenAlexConfig(
            base_url=base or OPENALEX_BASE_URL,
            min_request_interval_seconds=0.0,
            max_attempts=1,
        ),
        http_client=transport.client(),
        spill_threshold_bytes=1,
        sleep=lambda _delay: None,
    )
    return provider, box
