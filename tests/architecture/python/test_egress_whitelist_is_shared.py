"""GOAL-20261215-126 EC-07：出网白名单是**共享 guard**，且全树构造都走它。

判四件事：

1. **结构**：产品根（adapters / packages / services）里没有裸 `httpx.Client` /
   `httpx.AsyncClient` 构造 —— 唯一的构造点在 `adapters/network/egress.py`；
2. **OTLP**：两个 exporter 的构造只在 `adapters/otel/provider.py`，且端点先过
   `assert_url_declared`（构造顺序可判）；
3. **行为**：未声明主机 ⇒ 点名拒且内层传输 `count == 0`（零 socket）；声明主机 ⇒
   `count == 1`（正控制）；空白名单 ⇒ 全拒；
4. **同判**：Europe PMC / NCBI / relay 都用同一个 `assert_url_declared`（文本面钉住，
   防止某个点偷偷换回自己的第二套 host 判定）。
"""

from __future__ import annotations

import ast
from pathlib import Path

import httpx
import pytest

from adapters.network.egress import (
    EgressGuard,
    EgressRefusedError,
    GuardedTransport,
    assert_url_declared,
    guard_for_urls,
)
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy

_ROOT = Path(__file__).resolve().parents[3]
_PRODUCT_ROOTS = ("adapters", "packages", "services")
_CLIENT_FACTORY = "adapters/network/egress.py"


class _CountingTransport(httpx.BaseTransport):
    """只记录调用次数的传输（不触网）。"""

    def __init__(self) -> None:
        self.count = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.count += 1
        return httpx.Response(200, json={"ok": True})


def _calls(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name in {
                "httpx.Client",
                "httpx.AsyncClient",
                "OTLPSpanExporter",
                "OTLPMetricExporter",
            }:
                found.append(name)
    return found


def test_no_raw_httpx_client_is_constructed_outside_the_guard() -> None:
    offenders: list[str] = []
    for root in _PRODUCT_ROOTS:
        for path in _ROOT.joinpath(root).rglob("*.py"):
            relative = path.relative_to(_ROOT).as_posix()
            if relative == _CLIENT_FACTORY:
                continue
            offenders.extend(
                f"{relative}: {name}"
                for name in _calls(path)
                if name in {"httpx.Client", "httpx.AsyncClient"}
            )
    assert offenders == [], offenders


def test_otlp_exporters_are_built_only_after_the_endpoint_guard() -> None:
    offenders: list[str] = []
    for root in _PRODUCT_ROOTS:
        for path in _ROOT.joinpath(root).rglob("*.py"):
            relative = path.relative_to(_ROOT).as_posix()
            names = _calls(path)
            if not any(name.startswith("OTLP") for name in names):
                continue
            text = path.read_text(encoding="utf-8")
            if relative != "adapters/otel/provider.py" or text.index(
                "assert_url_declared("
            ) > text.index("OTLPSpanExporter("):
                offenders.append(relative)
    assert offenders == [], offenders


def test_an_undeclared_host_is_refused_before_any_socket() -> None:
    inner = _CountingTransport()
    client = httpx.Client(
        transport=GuardedTransport(inner, EgressGuard("probe", frozenset({"declared.example"})))
    )
    with pytest.raises(EgressRefusedError) as excinfo:
        client.get("https://undeclared.example/v1/models")
    message = str(excinfo.value)
    assert "undeclared.example" in message, message
    assert "no socket was opened" in message, message
    assert inner.count == 0, "未声明主机不得产生任何传输层调用"


def test_a_declared_host_is_admitted() -> None:
    inner = _CountingTransport()
    client = httpx.Client(
        transport=GuardedTransport(inner, EgressGuard("probe", frozenset({"declared.example"})))
    )
    assert client.get("https://declared.example/v1/models").status_code == 200
    assert inner.count == 1


def test_an_empty_whitelist_refuses_everything() -> None:
    guard = guard_for_urls("empty", ())
    with pytest.raises(EgressRefusedError):
        assert_url_declared("https://declared.example/x", guard)


def test_the_three_provider_paths_use_the_same_judge() -> None:
    for relative in (
        "adapters/research_tools/europe_pmc_runtime.py",
        "adapters/research_tools/ncbi.py",
        "adapters/relay/gateway.py",
    ):
        text = _ROOT.joinpath(relative).read_text(encoding="utf-8")
        assert "assert_url_declared" in text, relative


def test_a_local_mcp_target_is_declared_but_other_hosts_are_not() -> None:
    guard = guard_for_urls(
        "mcp", ("http://127.0.0.1:8080/mcp",), policy=EndpointUrlPolicy(allow_localhost=True)
    )
    assert_url_declared("http://127.0.0.1:8080/mcp", guard)
    with pytest.raises(EgressRefusedError):
        assert_url_declared("http://127.0.0.2:8080/mcp", guard)
