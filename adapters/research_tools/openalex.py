"""OpenAlexProvider：OpenAlex REST API 元数据 / 引用图 ToolProvider（REST）。

来源：https://docs.openalex.org/（OpenAlex API 官方文档）。
许可：OpenAlex 数据 CC0（公共领域）；本 provider 只读元数据与引用图（不抓正文）。

工具面：

- `citation_inspect`：按 DOI / OpenAlex id 取作品元数据 + 引用计数 + 被引 / 引用
  关系（`cited_by_count` / `referenced_works_count` / `related_works` 的计数与
  少量标识）；
- `literature_search`：按检索词取 OpenAlex 作品元数据列表（标题 / DOI / 年份 /
  作者 / 刊名）。

与 `EuropePmcProvider` 同形：参数制品防篡改、结果经 spill 落 ArtifactStore、
无凭据（OpenAlex 匿名可用；可选的 `mailto` 属礼貌参数，本 provider 不注入任何
用户凭据值）、触网前过共享 egress guard（声明 `network_domains` 白名单）、
错误映射沿既有 transient/permanent 分类。
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from adapters.research_tools.openalex_parsing import normalize_single_work, normalize_work_list
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.errors import (
    InvalidInputError,
    PermanentPortError,
    PortTimeoutError,
    TransientPortError,
)
from packages.application.tool_plane.results import spill_large_result
from packages.domain.core import Digest
from packages.domain.enums import EndpointHealth, FailureCategory
from packages.domain.redaction import redact_exception_message
from packages.domain.serialization import digest_of
from packages.domain.tools import (
    ToolCallRecord,
    ToolHealthReport,
    ToolProviderSpec,
    ToolResultRecord,
    ToolSpec,
)

OPENALEX_BASE_URL = "https://api.openalex.org"
ARGS_ARTIFACT_PREFIX = "tool-args:"
SEARCH_PAGE_SIZE = 10

_TOOL_DESCRIPTIONS: dict[str, str] = {
    "literature_search": "Search OpenAlex works by query (metadata: title/doi/year/authors).",
    "citation_inspect": (
        "Inspect OpenAlex work metadata and citation graph counters by DOI or OpenAlex id."
    ),
}


@dataclass(frozen=True, slots=True)
class OpenAlexConfig:
    """OpenAlex API 连接配置（与 `EuropePmcConfig` 同角色）。"""

    base_url: str = OPENALEX_BASE_URL
    timeout_seconds: float = 30.0
    min_request_interval_seconds: float = 0.2
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    max_backoff_seconds: float = 4.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.backoff_seconds < 0 or self.max_backoff_seconds < 0:
            raise ValueError("backoff_seconds must not be negative")


def tool_ids() -> list[str]:
    return sorted(_TOOL_DESCRIPTIONS)


def describe_tools(provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
    from packages.domain.enums import ProviderType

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


def assert_url_allowed(url: str, declared_domains: tuple[str, ...]) -> None:
    from adapters.network.egress import EgressGuard, assert_url_declared

    declared = frozenset(domain for domain in declared_domains if domain.strip()) or frozenset({
        urlparse(url).hostname or ""
    })
    assert_url_declared(
        url,
        EgressGuard("openalex", declared),
        declaration_label="declared network_domains",
    )


def _work_path(identifier: str) -> str:
    """作品路径：DOI（`10.xxx/...`）→ `/works/<doi:...>`；其余按 id 拼（常量前缀）。"""
    text = str(identifier).strip()
    if text.lower().startswith("https://doi.org/") or text.lower().startswith("doi:"):
        doi = text.split(":", 1)[1] if text.lower().startswith("doi:") else text[16:]
        return "/works/doi:" + quote(doi, safe="/")
    if text.lower().startswith("https://openalex.org/"):
        return "/works/" + quote(text.rsplit("/", 1)[-1], safe="")
    if text.upper().startswith("W") and text[1:].isdigit():
        return "/works/" + text
    return "/works/doi:" + quote(text, safe="/")


class OpenAlexProvider:
    """OpenAlex 学术元数据 / 引用图：citation.inspect / literature.search。"""

    def __init__(  # noqa: PLR0913 - 装配面：传输 / 阈值 / 睡眠口各自可注入
        self,
        artifact_store: ArtifactStore,
        *,
        config: OpenAlexConfig | None = None,
        http_client: httpx.Client | None = None,
        spill_threshold_bytes: int = 32 * 1024,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._store = artifact_store
        self._config = config or OpenAlexConfig()
        if http_client is not None:
            self._client = http_client
        else:
            from adapters.network.egress import egress_client, guard_for_urls

            self._client = egress_client(
                egress=guard_for_urls("openalex", (self._config.base_url,)),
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
                "literature_search": lambda a: self._search(provider, a),
                "citation_inspect": lambda a: self._inspect(provider, a),
            }
            handler = handlers.get(call.tool_id)
            if handler is None:
                raise InvalidInputError(f"unknown tool id: {call.tool_id}")
            return self._to_record(call, handler(args))
        except (PortTimeoutError, TransientPortError, PermanentPortError):
            raise
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise PortTimeoutError(
                "openalex request timed out",
                failure_category=FailureCategory.TOOL_TIMEOUT,
            ) from exc
        except (httpx.HTTPError, ConnectionError, OSError) as exc:
            raise TransientPortError(
                f"openalex connection failure: {redact_exception_message(str(exc))}",
                failure_category=FailureCategory.TOOL_UNAVAILABLE,
            ) from exc
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise PermanentPortError(
                f"openalex malformed response: {redact_exception_message(str(exc))}",
                failure_category=FailureCategory.TOOL_SCHEMA_MISMATCH,
            ) from exc

    def list_tools(self, provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
        return describe_tools(provider)

    def check_health(self, provider: ToolProviderSpec) -> ToolHealthReport:
        try:
            payload = self._get(provider, "/works", {"per-page": 1})
            results = payload.get("results")
            if not isinstance(results, list):
                raise InvalidInputError("openalex probe results must be a list")
        except Exception:  # noqa: BLE001 - 健康探测失败统一归为 open circuit
            return ToolHealthReport(
                provider_id=provider.id,
                status=EndpointHealth.OPEN_CIRCUIT,
                detail="openalex probe failed",
            )
        return ToolHealthReport(
            provider_id=provider.id,
            status=EndpointHealth.HEALTHY,
            observed_schema_digest=digest_of({"tools": tool_ids(), "results": len(results)}),
            detail=f"{len(tool_ids())} tools, results={len(results)}",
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

    def _get(
        self, provider: ToolProviderSpec, path: str, params: dict[str, str | int]
    ) -> dict[str, object]:
        url = self._config.base_url.rstrip("/") + path
        assert_url_allowed(url, tuple(provider.network_domains))

        def attempt() -> dict[str, object]:
            self._throttle()
            response = self._client.get(url, params=params)
            status = response.status_code
            if status == 429 or status >= 500:
                raise TransientPortError(
                    "openalex temporarily unavailable",
                    failure_category=FailureCategory.TOOL_UNAVAILABLE,
                )
            if status >= 400:
                raise PermanentPortError(
                    f"openalex request rejected with status {status}",
                    failure_category=FailureCategory.TOOL_UNAVAILABLE,
                )
            parsed: object = response.json()
            if not isinstance(parsed, dict):
                raise InvalidInputError("openalex response must be a JSON object")
            return parsed

        document = self._with_retry(attempt)
        self._last_request_at = time.monotonic()
        return document

    def _with_retry[T](self, action: Callable[[], T]) -> T:
        config = self._config
        attempt = 1
        while True:
            try:
                return action()
            except (TransientPortError, httpx.HTTPError, OSError):
                if attempt >= config.max_attempts:
                    raise
                delay = min(config.backoff_seconds * 2 ** (attempt - 1), config.max_backoff_seconds)
                self._sleep(delay)
                attempt += 1

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        remaining = self._config.min_request_interval_seconds - elapsed
        if remaining > 0:
            self._sleep(remaining)

    def _search(self, provider: ToolProviderSpec, args: dict[str, object]) -> dict[str, object]:
        term = str(args.get("query", "")).strip()
        if not term:
            raise InvalidInputError("literature_search requires a non-empty query")
        retmax_raw = args.get("retmax", SEARCH_PAGE_SIZE)
        if not isinstance(retmax_raw, int) or isinstance(retmax_raw, bool):
            raise InvalidInputError("retmax must be an integer")
        payload = self._get(provider, "/works", {"search": term, "per-page": retmax_raw, "page": 1})
        return normalize_work_list(payload, term)

    def _inspect(self, provider: ToolProviderSpec, args: dict[str, object]) -> dict[str, object]:
        identifier = args.get("id")
        if identifier is None or not str(identifier).strip():
            raise InvalidInputError("citation_inspect requires an id")
        payload = self._get(provider, _work_path(str(identifier)), {})
        return normalize_single_work(payload, str(identifier))

    def _to_record(self, call: ToolCallRecord, payload: dict[str, object]) -> ToolResultRecord:
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        spill = spill_large_result(self._store, call, raw, threshold_bytes=self._spill_threshold)
        return spill.record


__all__ = [
    "ARGS_ARTIFACT_PREFIX",
    "OPENALEX_BASE_URL",
    "OpenAlexConfig",
    "OpenAlexProvider",
    "assert_url_allowed",
    "describe_tools",
    "tool_ids",
]
