"""**进程内出网白名单**：共享 guard（httpx 传输层 + OTel 端点校验）。

GOAL-20261215-126 EC-07。今天出网是进程级无约束：relay 共享 client 不查主机；
Europe PMC 有唯一真执行的 `network_domains` 判定；NCBI 声明了域名却不执行；MCP /
worker / OTel exporter 不查。本模块把「声明了什么域名」变成**触网前的判定**：

- 判定只有一处：`EndpointUrlPolicy`（保留类 / localhost / 私有）**加上**本进程声明的
  主机白名单（endpoint `base_url` / `ToolProviderSpec.network_domains` / worker / MCP /
  OTel 配置的 URL 主机）；
- 未声明 ⇒ `EgressRefusedError`（点名 host 与被点名目标），**在 socket 之前**；
- 空白名单 ⇒ 全拒（不回落成「无约束」）；
- `EgressGuard` 缺省 `None` = 该装配未声明这一面（测试/遗留路径逐字不变）；产品组合根
  显式传入。

`Guard` 包装的是 `httpx.BaseTransport` / `httpx.AsyncBaseTransport`：任何经该 client
发出的请求都先过同一判定 —— 这也让「重定向到未声明主机」在传输层被拦（本仓默认不跟随
重定向，但 guard 不依赖那个缺省）。
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from packages.application.model_relay.endpoint_policy import (
    EndpointUrlPolicy,
    endpoint_url_refusal,
)
from packages.application.ports.errors import InvalidInputError


class EgressRefusedError(InvalidInputError):
    """未声明/被策略拒绝的出网目标（触网前抛出，零 socket）。"""


@dataclass(frozen=True, slots=True)
class EgressGuard:
    """一次装配的声明式出网面：目标名 + 策略 + 主机白名单。"""

    name: str
    declared_hosts: frozenset[str]
    policy: EndpointUrlPolicy = EndpointUrlPolicy()

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("egress guard name must not be empty")


def _host_of(url: str) -> str:
    return (urlparse(url).hostname or "").strip().lower()


def guard_for_urls(
    name: str,
    urls: tuple[str, ...],
    *,
    policy: EndpointUrlPolicy | None = None,
) -> EgressGuard:
    """从**配置 URL** 取声明主机（去重、小写）；空白名单 ⇒ 全拒。"""
    hosts = frozenset(host for url in urls if (host := _host_of(url)))
    return EgressGuard(name=name, declared_hosts=hosts, policy=policy or EndpointUrlPolicy())


def assert_url_declared(
    url: str,
    guard: EgressGuard | None,
    *,
    target: str | None = None,
    declaration_label: str = "declared whitelist",
) -> None:
    """触网前判定：策略 + 声明主机白名单；`guard is None` ⇒ 不判（未声明该面）。"""
    if guard is None:
        return
    label = target or guard.name
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise EgressRefusedError(
            f"{label}: egress URL scheme must be http(s): {url!r}; no socket was opened"
        )
    host = _host_of(url)
    if not host:
        raise EgressRefusedError(f"{label}: egress URL carries no host: {url!r}")
    refusal = endpoint_url_refusal(url, guard.policy)
    if refusal is not None:
        raise EgressRefusedError(
            f"{label}: egress host {host!r} refused by the endpoint URL policy "
            f"({refusal}); no socket was opened"
        )
    declared = {item.strip().lower() for item in guard.declared_hosts if item.strip()}
    if host not in declared:
        raise EgressRefusedError(
            f"{label}: egress host {host!r} is outside the {declaration_label} "
            f"{sorted(declared)}; no socket was opened"
        )


class GuardedTransport(httpx.BaseTransport):
    """同步 httpx 传输层包装：每个请求先过 guard，再交给内层传输。"""

    def __init__(self, inner: httpx.BaseTransport, guard: EgressGuard) -> None:
        self._inner = inner
        self._guard = guard

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        assert_url_declared(str(request.url), self._guard)
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class GuardedAsyncTransport(httpx.AsyncBaseTransport):
    """异步 httpx 传输层包装（MCP streamable HTTP 用）。"""

    def __init__(self, inner: httpx.AsyncBaseTransport, guard: EgressGuard) -> None:
        self._inner = inner
        self._guard = guard

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        assert_url_declared(str(request.url), self._guard)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def egress_client(
    *,
    egress: EgressGuard | None = None,
    transport: httpx.BaseTransport | None = None,
    **kwargs: object,
) -> httpx.Client:
    """构造同步 client；给了 guard 就把（内层）传输包一层白名单。"""
    inner = transport if transport is not None else httpx.HTTPTransport()
    guarded = GuardedTransport(inner, egress) if egress is not None else transport
    return httpx.Client(transport=guarded, **kwargs)  # type: ignore[arg-type]


def egress_async_client(
    *,
    egress: EgressGuard | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    **kwargs: object,
) -> httpx.AsyncClient:
    """构造异步 client；给了 guard 就包一层白名单。"""
    inner = transport if transport is not None else httpx.AsyncHTTPTransport()
    guarded = GuardedAsyncTransport(inner, egress) if egress is not None else transport
    return httpx.AsyncClient(transport=guarded, **kwargs)  # type: ignore[arg-type]


__all__ = [
    "EgressGuard",
    "EgressRefusedError",
    "GuardedAsyncTransport",
    "GuardedTransport",
    "assert_url_declared",
    "egress_async_client",
    "egress_client",
    "guard_for_urls",
]
