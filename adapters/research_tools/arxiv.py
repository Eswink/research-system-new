"""ArxivProvider：arXiv Atom API 真实学术检索 ToolProvider（REST）。

来源：https://info.arxiv.org/help/api/user-manual.html（arXiv API User's Manual）。
许可：arXiv 元数据按 arXiv 条款可检索引用（稿件正文按作者许可，本 provider 只读
元数据，不抓正文）。

与 `EuropePmcProvider` / `NcbiEutilsProvider` 同形（AGENTS.md §1 Tools / M8 Port）：

- 工具参数经 ArtifactStore 传递（`tool-args:{task_id}:{operation_key}` JSON），
  读回并校验内容 digest == `call.argument_digest`；
- 结果经 `spill_large_result` 落 ArtifactStore，`ToolResultRecord` 只留 digest；
- **无凭据**：arXiv API 匿名可用 ⇒ 不声明 `credential_ref`，不解析任何凭据；
- **URL 策略在触网之前**：复用共享 egress guard（仅 http(s) + 保留类拒绝 + 声明
  `network_domains` 白名单）；不新造 host 谓词；
- 错误映射：超时 → `PortTimeoutError(TOOL_TIMEOUT)`；429/5xx/连接失败 →
  `TransientPortError(TOOL_UNAVAILABLE)`；永久失败 → `PermanentPortError`；
- 检索结果只是来源材料，不直接成为可信 Evidence。
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from adapters.research_tools.arxiv_parsing import (
    ext_id_query,
    normalize_feed,
    parse_atom_feed,
)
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

ARXIV_BASE_URL = "https://export.arxiv.org/api/query"
ARGS_ARTIFACT_PREFIX = "tool-args:"
SEARCH_PAGE_SIZE = 10

_TOOL_DESCRIPTIONS: dict[str, str] = {
    "literature_search": "Search arXiv metadata via the Atom query API.",
    "literature_read": "Fetch arXiv records by id via the Atom query API.",
}


@dataclass(frozen=True, slots=True)
class ArxivConfig:
    """arXiv API 连接配置（与 `EuropePmcConfig` 同角色）。"""

    base_url: str = ARXIV_BASE_URL
    timeout_seconds: float = 30.0
    #: arXiv 建议调用间隔 3s；本机判据注入 0 间隔。
    min_request_interval_seconds: float = 3.0
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    max_backoff_seconds: float = 4.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.backoff_seconds < 0 or self.max_backoff_seconds < 0:
            raise ValueError("backoff_seconds must not be negative")


def describe_tools(provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
    """声明的工具面 → `ToolSpec` 元组（与 `europe_pmc_runtime.describe_tools` 同形）。"""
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


def tool_ids() -> list[str]:
    return sorted(_TOOL_DESCRIPTIONS)


def assert_url_allowed(
    url: str,
    declared_domains: tuple[str, ...],
) -> None:
    """触网前 URL 策略（共享 egress guard；保留类判据仍只有 `endpoint_url_refusal`）。"""
    from adapters.network.egress import EgressGuard, assert_url_declared

    declared = frozenset(domain for domain in declared_domains if domain.strip()) or frozenset({
        urlparse(url).hostname or ""
    })
    assert_url_declared(
        url,
        EgressGuard("arxiv", declared),
        declaration_label="declared network_domains",
    )


class ArxivProvider:
    """arXiv 学术检索：literature.search / literature.read。"""

    def __init__(  # noqa: PLR0913 - 装配面：传输 / 阈值 / 睡眠口各自可注入
        self,
        artifact_store: ArtifactStore,
        *,
        config: ArxivConfig | None = None,
        http_client: httpx.Client | None = None,
        spill_threshold_bytes: int = 32 * 1024,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._store = artifact_store
        self._config = config or ArxivConfig()
        if http_client is not None:
            self._client = http_client
        else:
            from adapters.network.egress import egress_client, guard_for_urls

            self._client = egress_client(
                egress=guard_for_urls("arxiv", (self._config.base_url,)),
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
                "literature_read": lambda a: self._read(provider, a),
            }
            handler = handlers.get(call.tool_id)
            if handler is None:
                raise InvalidInputError(f"unknown tool id: {call.tool_id}")
            return self._to_record(call, handler(args))
        except (PortTimeoutError, TransientPortError, PermanentPortError):
            raise
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise PortTimeoutError(
                "arxiv request timed out",
                failure_category=FailureCategory.TOOL_TIMEOUT,
            ) from exc
        except (httpx.HTTPError, ConnectionError, OSError) as exc:
            raise TransientPortError(
                f"arxiv connection failure: {redact_exception_message(str(exc))}",
                failure_category=FailureCategory.TOOL_UNAVAILABLE,
            ) from exc
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise PermanentPortError(
                f"arxiv malformed response: {redact_exception_message(str(exc))}",
                failure_category=FailureCategory.TOOL_SCHEMA_MISMATCH,
            ) from exc

    def list_tools(self, provider: ToolProviderSpec) -> tuple[ToolSpec, ...]:
        return describe_tools(provider)

    def check_health(self, provider: ToolProviderSpec) -> ToolHealthReport:
        try:
            document = self._get(provider, {"search_query": "all:electron", "max_results": 1})
            entries = parse_atom_feed(str(document["content"]))
        except Exception:  # noqa: BLE001 - 健康探测失败统一归为 open circuit
            return ToolHealthReport(
                provider_id=provider.id,
                status=EndpointHealth.OPEN_CIRCUIT,
                detail="arxiv probe failed",
            )
        return ToolHealthReport(
            provider_id=provider.id,
            status=EndpointHealth.HEALTHY,
            observed_schema_digest=digest_of({"tools": tool_ids(), "entries": len(entries)}),
            detail=f"{len(tool_ids())} tools, entries={len(entries)}",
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

    def _get(self, provider: ToolProviderSpec, params: dict[str, str | int]) -> dict[str, object]:
        assert_url_allowed(self._config.base_url, tuple(provider.network_domains))

        def attempt() -> dict[str, object]:
            self._throttle()
            response = self._client.get(self._config.base_url, params=params)
            status = response.status_code
            if status == 429 or status >= 500:
                raise TransientPortError(
                    "arxiv temporarily unavailable",
                    failure_category=FailureCategory.TOOL_UNAVAILABLE,
                )
            if status >= 400:
                raise PermanentPortError(
                    f"arxiv request rejected with status {status}",
                    failure_category=FailureCategory.TOOL_UNAVAILABLE,
                )
            return {"content": response.text}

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
        document = self._get(provider, {"search_query": f"all:{term}", "max_results": retmax_raw})
        return normalize_feed(str(document["content"]), term)

    def _read(self, provider: ToolProviderSpec, args: dict[str, object]) -> dict[str, object]:
        ids = args.get("ids")
        if not isinstance(ids, list) or not ids:
            raise InvalidInputError("literature_read requires a non-empty ids list")
        id_list = ",".join(ext_id_query(str(item)) for item in ids[:50])
        document = self._get(provider, {"id_list": id_list, "max_results": len(ids[:50])})
        return normalize_feed(str(document["content"]), id_list)

    def _to_record(self, call: ToolCallRecord, payload: dict[str, object]) -> ToolResultRecord:
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        spill = spill_large_result(self._store, call, raw, threshold_bytes=self._spill_threshold)
        return spill.record


__all__ = [
    "ARGS_ARTIFACT_PREFIX",
    "ARXIV_BASE_URL",
    "ArxivConfig",
    "ArxivProvider",
    "assert_url_allowed",
    "describe_tools",
    "tool_ids",
]
