"""GOAL-20261220-131 EC-09 web criteria (offline): allowlist web search/fetch provider."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx

from adapters.fakes import FakeArtifactStore
from adapters.research_tools.web_allowlist import (
    WebAllowlistConfig,
    WebAllowlistProvider,
)
from packages.domain.core import Digest
from packages.domain.enums import (
    EffectClass,
    ProviderType,
    TrustLevel,
)
from packages.domain.tools import ToolCallRecord, ToolProviderSpec

SPEC = ToolProviderSpec(
    id="web_allowlist",
    kind=ProviderType.REST,
    trust_level=TrustLevel.VERIFIED,
    capabilities=["web.search", "web.fetch"],
    effect_class=EffectClass.READ_ONLY,
    network_domains=["html.duckduckgo.com", "example.org"],
    session_exposed=False,
)

_SEARCH_HTML = (
    "<html><body>"
    '<a class="result__a" href="https://example.org/page-one">Allowed page</a>'
    '<a class="result__a" href="https://evil.example.net/bad">Outside page</a>'
    '<a class="result__a" href="//example.org/page-two">Second allowed</a>'
    "</body></html>"
).encode("utf-8")

_PAGE_HTML = (
    b"<html><head><title>T</title><script>var x = 1;</script></head>"
    b"<body><p>" + b"word " * 200 + b"</p></body></html>"
)


def _call(tool_id: str, args: dict[str, object], key: str = "op-1") -> ToolCallRecord:
    raw = json.dumps(args, sort_keys=True).encode("utf-8")
    return ToolCallRecord(
        task_id="task-1",
        attempt=1,
        operation_key=key,
        tool_id=tool_id,
        capability="web.search",
        argument_digest=Digest.of_bytes(raw),
    )


def _put_args(store: FakeArtifactStore, call: ToolCallRecord, args: dict[str, object]) -> None:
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


def _provider(
    transport: Transport,
    *,
    store: FakeArtifactStore | None = None,
    config: WebAllowlistConfig | None = None,
) -> tuple[WebAllowlistProvider, FakeArtifactStore]:
    box = store if store is not None else FakeArtifactStore()
    provider = WebAllowlistProvider(
        box,
        config=config or WebAllowlistConfig(min_request_interval_seconds=0.0, max_attempts=1),
        http_client=transport.client(),
        spill_threshold_bytes=1,
        sleep=lambda _delay: None,
    )
    return provider, box


def _payload(store: FakeArtifactStore, result: Any) -> dict[str, Any]:
    from packages.application.tool_plane.results import fetch_spilled_result

    raw = fetch_spilled_result(store, result)
    assert raw is not None
    data: dict[str, Any] = json.loads(raw.decode("utf-8"))
    return data
