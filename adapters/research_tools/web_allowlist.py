"""WebAllowlistProvider：白名单域内的网页搜索 / 抓取（GOAL-20261220-131 EC-09）。

边界：allowlist = `ToolProviderSpec.network_domains`（触网前过共享 egress guard）；
web.search 只返回 allowlist 域内结果并统计越界过滤数；web.fetch 有界 + 截断可见；
重定向每跳重新过 allowlist（越界即永久拒绝、零新增请求）；搜索源不可达 ⇒ 点名；
参数制品 digest 校验；结果 spill 到 ArtifactStore。
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

import httpx

from adapters.research_tools.web_allowlist_parsing import (
    ResultLinks,
    extract_text,
)
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.errors import (
    InvalidInputError,
    PermanentPortError,
    PortTimeoutError,
    TransientPortError,
)
from packages.application.tool_plane.results import spill_large_result
from packages.domain.core import Digest
from packages.domain.enums import EndpointHealth, FailureCategory, ProviderType
from packages.domain.redaction import redact_exception_message
from packages.domain.serialization import digest_of
from packages.domain.tools import (
    ToolCallRecord,
    ToolHealthReport,
    ToolProviderSpec,
    ToolResultRecord,
    ToolSpec,
)

DEFAULT_SEARCH_BASE_URL = "https://html.duckduckgo.com/html/"
ARGS_ARTIFACT_PREFIX = "tool-args:"
DEFAULT_MAX_RESULTS = 5
MAX_RESULTS_LIMIT = 20
DEFAULT_MAX_RESPONSE_BYTES = 256 * 1024
DEFAULT_MAX_TEXT_CHARS = 4000
DEFAULT_MAX_REDIRECTS = 3
_REDIRECT_STATUSES = (301, 302, 303, 307, 308)

_TOOL_DESCRIPTIONS: dict[str, str] = {
    "web_search": (
        "Search the web via the configured allowlist search endpoint; only results "
        "inside the declared allowlist domains are returned."
    ),
    "web_fetch": (
        "Fetch one allowlisted http(s) URL (bounded excerpt; redirects outside the "
        "allowlist are refused)."
    ),
}


@dataclass(frozen=True, slots=True)
class WebAllowlistConfig:
    """网页搜索 / 抓取配置（与其它 REST provider 同角色）。"""

    search_base_url: str = DEFAULT_SEARCH_BASE_URL
    timeout_seconds: float = 20.0
    min_request_interval_seconds: float = 0.0
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    max_backoff_seconds: float = 4.0
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES
    max_text_chars: int = DEFAULT_MAX_TEXT_CHARS
    max_redirects: int = DEFAULT_MAX_REDIRECTS

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.backoff_seconds < 0 or self.max_backoff_seconds < 0:
            raise ValueError("backoff_seconds must not be negative")
        if self.max_response_bytes < 1 or self.max_text_chars < 1:
            raise ValueError("bounds must be >= 1")
        if self.max_redirects < 0:
            raise ValueError("max_redirects must be >= 0")


def tool_ids() -> list[str]:
    return sorted(_TOOL_DESCRIPTIONS)


def describe_tools(provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
    return tuple(
        ToolSpec(
            id=tool_id,
            name=tool_id,
            effect_class=provider.effect_class,
            provider_kind=ProviderType.REST,
            capabilities=list(provider.capabilities),
            description=description,
        )
        for tool_id, description in _TOOL_DESCRIPTIONS.items()
    )


def _declared_set(declared: tuple[str, ...]) -> frozenset[str]:
    return frozenset(item.strip().lower() for item in declared if item.strip())


def assert_url_allowed(url: str, declared_domains: tuple[str, ...]) -> None:
    """触网前 URL 策略（共享 egress guard：仅 http(s) + 保留类 + 声明域名白名单）。"""
    from adapters.network.egress import EgressGuard, assert_url_declared

    declared = _declared_set(declared_domains)
    try:
        assert_url_declared(
            url,
            EgressGuard("web allowlist", declared, EndpointUrlPolicy()),
            declaration_label="declared network_domains allowlist",
        )
    except Exception as error:  # noqa: BLE001 - 统一收敛为永久拒绝（点名原消息）
        raise PermanentPortError(
            str(error), failure_category=FailureCategory.POLICY_DENIED
        ) from error


def _unwrap_result_url(href: str) -> str:
    """搜索页 href → 真实 URL（DuckDuckGo `/l/?uddg=` 壳解包；其余原样）。"""
    text = href.strip()
    if text.startswith("//"):
        text = "https:" + text
    parsed = urlparse(text)
    if parsed.path.endswith("/l/") and parsed.query:
        target = parse_qs(parsed.query).get("uddg")
        if target:
            return target[0].strip()
    return text


def _host_in_allowlist(url: str, declared: tuple[str, ...]) -> bool:
    host = (urlparse(url).hostname or "").strip().lower()
    return bool(host) and host in _declared_set(declared)


def _search_extras(args: dict[str, object]) -> list[str]:
    raw = args.get("domains")
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise InvalidInputError("domains must be a list of strings")
    return [item.strip().lower() for item in raw if item.strip()]


def _matches_extra_domains(url: str, wanted: list[str]) -> bool:
    if not wanted:
        return True
    host = (urlparse(url).hostname or "").lower()
    return any(host == item or host.endswith("." + item) for item in wanted)


class WebAllowlistProvider:
    """allowlist 域内的网页搜索 / 抓取：web.search / web.fetch。"""

    def __init__(  # noqa: PLR0913 - 装配面：传输 / 阈值 / 睡眠口各自可注入
        self,
        artifact_store: ArtifactStore,
        *,
        config: WebAllowlistConfig | None = None,
        http_client: httpx.Client | None = None,
        spill_threshold_bytes: int = 32 * 1024,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._store = artifact_store
        self._config = config or WebAllowlistConfig()
        if http_client is not None:
            self._client = http_client
        else:
            from adapters.network.egress import egress_client, guard_for_urls

            self._client = egress_client(
                egress=guard_for_urls("web allowlist", (self._config.search_base_url,)),
                timeout=self._config.timeout_seconds,
            )
        self._last_request_at = 0.0
        self._spill_threshold = spill_threshold_bytes
        self._sleep = sleep or time.sleep

    def execute(
        self,
        provider: ToolProviderSpec,
        call: ToolCallRecord,
        *,
        context: Any = None,
    ) -> ToolResultRecord:
        del context
        try:
            args = self._read_args(call)
            handlers: dict[str, Callable[[dict[str, object]], dict[str, object]]] = {
                "web_search": lambda a: self._search(provider, a),
                "web_fetch": lambda a: self._fetch(provider, a),
            }
            handler = handlers.get(call.tool_id)
            if handler is None:
                raise InvalidInputError(f"unknown tool id: {call.tool_id}")
            return self._to_record(call, handler(args))
        except (PortTimeoutError, TransientPortError, PermanentPortError):
            raise
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise PortTimeoutError(
                "web request timed out",
                failure_category=FailureCategory.TOOL_TIMEOUT,
            ) from exc
        except (httpx.HTTPError, ConnectionError, OSError) as exc:
            raise TransientPortError(
                f"web search source is unavailable: {redact_exception_message(str(exc))}",
                failure_category=FailureCategory.TOOL_UNAVAILABLE,
            ) from exc
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise PermanentPortError(
                f"web response is malformed: {redact_exception_message(str(exc))}",
                failure_category=FailureCategory.TOOL_SCHEMA_MISMATCH,
            ) from exc

    def list_tools(self, provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
        return describe_tools(provider)

    def check_health(self, provider: ToolProviderSpec) -> ToolHealthReport:
        try:
            assert_url_allowed(self._config.search_base_url, tuple(provider.network_domains))
            response = self._client.get(self._config.search_base_url, params={"q": "health check"})
            if response.status_code >= 400:
                raise InvalidInputError(f"search endpoint status {response.status_code}")
        except Exception:  # noqa: BLE001 - 健康探测失败统一归为 open circuit
            return ToolHealthReport(
                provider_id=provider.id,
                status=EndpointHealth.OPEN_CIRCUIT,
                detail="web search probe failed",
            )
        return ToolHealthReport(
            provider_id=provider.id,
            status=EndpointHealth.HEALTHY,
            observed_schema_digest=digest_of({"tools": tool_ids(), "bytes": len(response.content)}),
            detail=f"{len(tool_ids())} tools, bytes={len(response.content)}",
        )

    def close(self) -> None:
        self._client.close()

    def _read_args(self, call: ToolCallRecord) -> dict[str, object]:
        artifact_id = f"{ARGS_ARTIFACT_PREFIX}{call.task_id}:{call.operation_key}"
        content = self._store.get(artifact_id)
        if Digest.of_bytes(content) != call.argument_digest:
            raise InvalidInputError("tool args digest mismatch")
        parsed = json.loads(content.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise InvalidInputError("tool args must be a JSON object")
        return parsed

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        remaining = self._config.min_request_interval_seconds - elapsed
        if remaining > 0:
            self._sleep(remaining)

    def _request(
        self,
        provider: ToolProviderSpec,
        url: str,
        params: dict[str, str | int] | None = None,
    ) -> tuple[httpx.Response, bytes, bool]:
        """发一个 GET（触网前过 allowlist；带界读回；返回 (响应, 字节, 截断)）。"""
        assert_url_allowed(url, tuple(provider.network_domains))
        self._throttle()
        response = self._client.get(url, params=dict(params or {}))
        self._last_request_at = time.monotonic()
        status = response.status_code
        if status in _REDIRECT_STATUSES:
            return response, b"", False
        if status == 429 or status >= 500:
            raise TransientPortError(
                f"web search source is unavailable: status {status}",
                failure_category=FailureCategory.TOOL_UNAVAILABLE,
            )
        if status >= 400:
            raise PermanentPortError(
                f"web request rejected with status {status}",
                failure_category=FailureCategory.TOOL_UNAVAILABLE,
            )
        content = response.content
        limit = self._config.max_response_bytes
        if len(content) > limit:
            return response, content[:limit], True
        return response, content, False

    def _follow(
        self,
        provider: ToolProviderSpec,
        url: str,
        params: dict[str, str | int] | None = None,
    ) -> tuple[httpx.Response, bytes, bool, int]:
        """跟随重定向（每跳重新过 allowlist；越界 ⇒ PermanentPortError，零新增请求）。"""
        hops = 0
        current, current_params = url, params
        while True:
            response, content, truncated = self._request(provider, current, current_params)
            location = response.headers.get("location")
            if not location or response.status_code not in _REDIRECT_STATUSES:
                return response, content, truncated, hops
            hops += 1
            if hops > self._config.max_redirects:
                raise PermanentPortError(
                    "web redirect chain exceeds the configured maximum "
                    f"({self._config.max_redirects})",
                    failure_category=FailureCategory.POLICY_DENIED,
                )
            target = urljoin(current, location)
            if not _host_in_allowlist(target, tuple(provider.network_domains)):
                raise PermanentPortError(
                    f"web redirect to {target!r} is outside the declared allowlist",
                    failure_category=FailureCategory.POLICY_DENIED,
                )
            assert_url_allowed(target, tuple(provider.network_domains))
            current, current_params = target, None

    def _search(self, provider: ToolProviderSpec, args: dict[str, object]) -> dict[str, object]:
        query = str(args.get("query", "")).strip()
        if not query:
            raise InvalidInputError("web_search requires a non-empty query")
        retmax_raw = args.get("retmax", DEFAULT_MAX_RESULTS)
        if not isinstance(retmax_raw, int) or isinstance(retmax_raw, bool):
            raise InvalidInputError("retmax must be an integer")
        if not 1 <= retmax_raw <= MAX_RESULTS_LIMIT:
            raise InvalidInputError(f"retmax must be between 1 and {MAX_RESULTS_LIMIT}")
        wanted = _search_extras(args)
        declared = tuple(provider.network_domains)
        response, content, truncated = self._request(
            provider, self._config.search_base_url, {"q": query}
        )
        parser = ResultLinks()
        parser.feed(content.decode("utf-8", errors="replace"))
        kept: list[dict[str, str]] = []
        filtered = 0
        for item in parser.items:
            url = _unwrap_result_url(item.get("href", ""))
            if url.startswith("/"):
                url = urljoin(self._config.search_base_url, url)
            if not _host_in_allowlist(url, declared) or not _matches_extra_domains(url, wanted):
                filtered += 1
                continue
            kept.append({"url": url, "title": " ".join(item.get("title", "").split())})
            if len(kept) >= retmax_raw:
                break
        return {
            "query": query,
            "results": kept,
            "count": len(kept),
            "filtered_out": filtered,
            "truncated": truncated,
        }

    def _fetch(self, provider: ToolProviderSpec, args: dict[str, object]) -> dict[str, object]:
        url = str(args.get("url", "")).strip()
        if not url:
            raise InvalidInputError("web_fetch requires a non-empty url")
        if urlparse(url).scheme not in ("http", "https"):
            raise PermanentPortError(
                f"web_fetch only accepts http(s) urls, got {url!r}",
                failure_category=FailureCategory.POLICY_DENIED,
            )
        response, content, truncated, hops = self._follow(provider, url)
        text = extract_text(content)
        limit = self._config.max_text_chars
        excerpt = text[:limit]
        return {
            "url": url,
            "final_url": str(response.url),
            "status": response.status_code,
            "chars": len(text),
            "text": excerpt,
            "truncated": truncated or len(text) > limit,
            "redirects": hops,
        }

    def _to_record(self, call: ToolCallRecord, payload: dict[str, object]) -> ToolResultRecord:
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        spill = spill_large_result(self._store, call, raw, threshold_bytes=self._spill_threshold)
        return spill.record


__all__ = [
    "ARGS_ARTIFACT_PREFIX",
    "DEFAULT_SEARCH_BASE_URL",
    "MAX_RESULTS_LIMIT",
    "WebAllowlistConfig",
    "WebAllowlistProvider",
    "assert_url_allowed",
    "describe_tools",
    "tool_ids",
]
