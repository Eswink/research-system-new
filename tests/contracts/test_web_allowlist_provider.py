"""GOAL-20261220-131 EC-09 web criteria: allowlist web search / fetch provider (offline)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from adapters.fakes import FakeArtifactStore
from adapters.research_tools.web_allowlist import (
    WebAllowlistConfig,
    WebAllowlistProvider,
)
from packages.application.ports.errors import PermanentPortError, TransientPortError
from packages.domain.core import Digest
from packages.domain.enums import EndpointHealth, ToolResultStatus
from tests.contracts.web_allowlist_support import (
    _PAGE_HTML,
    _SEARCH_HTML,
    SPEC,
    Transport,
    _call,
    _payload,
    _provider,
    _put_args,
)


class TestDeclarationAndPolicy:
    def test_capabilities_are_in_vocabulary_and_policy_rules(self) -> None:
        import yaml

        root = Path(__file__).resolve().parents[2]
        vocab = yaml.safe_load(
            (root / "examples/config/capabilities.yaml").read_text(encoding="utf-8")
        )
        assert {"web.search", "web.fetch"} <= set(vocab["capabilities"])
        policy = yaml.safe_load((root / "examples/config/policy.yaml").read_text(encoding="utf-8"))[
            "policy"
        ]
        allow = {rule["capability"]: rule.get("scope") for rule in policy["allow"]}
        assert allow["web.search"] == "approved_domains"
        assert allow["web.fetch"] == "approved_domains"
        denied = {rule["capability"] for rule in policy["deny"] if rule.get("capability")}
        assert "network.public" in denied

    def test_provider_declaration_matches_pin_and_session_exposed_false(self) -> None:
        import yaml

        from adapters.contracts.resource_loaders import load_tool_providers

        root = Path(__file__).resolve().parents[2]
        provider = load_tool_providers("examples/config/tool_providers.yaml")["web_allowlist"]
        assert provider.session_exposed is False
        assert provider.capabilities == ["web.search", "web.fetch"]
        assert provider.effect_class.value == "READ_ONLY"
        pin = yaml.safe_load(
            (root / "examples/contracts/toolpack_web_allowlist.yaml").read_text(encoding="utf-8")
        )
        assert set(provider.network_domains) == set(pin["network_domains"])
        assert Digest.parse(str(pin["digest"])) is not None

    def test_retrieval_wiring_builds_the_web_provider(self) -> None:
        from services.api.retrieval_wiring import retrieval_providers

        providers = retrieval_providers(artifacts=FakeArtifactStore(), credentials=None)
        assert "web_allowlist" in providers
        assert isinstance(providers["web_allowlist"], WebAllowlistProvider)


class TestFetchAllowlist:
    def test_allowed_url_fetches_with_bounded_truncated_excerpt(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_PAGE_HTML))
        provider, store = _provider(
            transport,
            config=WebAllowlistConfig(
                min_request_interval_seconds=0.0, max_attempts=1, max_text_chars=50
            ),
        )
        call = _call("web_fetch", {"url": "https://example.org/page"})
        _put_args(store, call, {"url": "https://example.org/page"})
        result = provider.execute(SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        assert transport.count == 1
        payload = _payload(store, result)
        assert payload["truncated"] is True
        assert len(payload["text"]) <= 50
        assert "var x" not in payload["text"]

    def test_out_of_allowlist_url_refused_before_network(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_PAGE_HTML))
        provider, store = _provider(transport)
        call = _call("web_fetch", {"url": "https://evil.example.net/x"})
        _put_args(store, call, {"url": "https://evil.example.net/x"})
        with pytest.raises(PermanentPortError):
            provider.execute(SPEC, call)
        assert transport.count == 0

    def test_reserved_and_non_http_refused_before_network(self) -> None:
        for url in ("http://127.0.0.1/x", "file:///etc/passwd", "ftp://example.org/x"):
            transport = Transport(lambda request: httpx.Response(200, content=_PAGE_HTML))
            provider, store = _provider(transport)
            call = _call("web_fetch", {"url": url})
            _put_args(store, call, {"url": url})
            with pytest.raises(PermanentPortError):
                provider.execute(SPEC, call)
            assert transport.count == 0, url

    def test_redirect_to_outside_allowlist_is_refused_without_following(self) -> None:
        def responder(request: httpx.Request) -> httpx.Response:
            if str(request.url).startswith("https://example.org/start"):
                return httpx.Response(302, headers={"location": "https://evil.example.net/x"})
            return httpx.Response(200, content=_PAGE_HTML)

        transport = Transport(responder)
        provider, store = _provider(transport)
        call = _call("web_fetch", {"url": "https://example.org/start"})
        _put_args(store, call, {"url": "https://example.org/start"})
        with pytest.raises(PermanentPortError) as caught:
            provider.execute(SPEC, call)
        assert "outside the declared allowlist" in str(caught.value)
        assert transport.count == 1, "must not issue a second hop after out-of-allowlist redirect"

    def test_allowed_redirect_is_followed_and_counted(self) -> None:
        def responder(request: httpx.Request) -> httpx.Response:
            if str(request.url).startswith("https://example.org/start"):
                return httpx.Response(302, headers={"location": "https://example.org/final"})
            return httpx.Response(200, content=_PAGE_HTML)

        transport = Transport(responder)
        provider, store = _provider(transport)
        call = _call("web_fetch", {"url": "https://example.org/start"})
        _put_args(store, call, {"url": "https://example.org/start"})
        result = provider.execute(SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        assert transport.count == 2
        assert _payload(store, result)["redirects"] == 1

    def test_transport_failure_names_unavailable_source(self) -> None:
        def boom(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("down", request=request)

        transport = Transport(boom)
        provider, store = _provider(transport)
        call = _call("web_search", {"query": "q"})
        _put_args(store, call, {"query": "q"})
        with pytest.raises(TransientPortError) as caught:
            provider.execute(SPEC, call)
        assert "web search source is unavailable" in str(caught.value)

    def test_5xx_is_transient_and_names_unavailable(self) -> None:
        transport = Transport(lambda request: httpx.Response(503, text="down"))
        provider, store = _provider(transport)
        call = _call("web_search", {"query": "q"})
        _put_args(store, call, {"query": "q"})
        with pytest.raises(TransientPortError) as caught:
            provider.execute(SPEC, call)
        assert "unavailable" in str(caught.value)


class TestSearch:
    def test_search_filters_outside_domains_and_counts_them(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_SEARCH_HTML))
        provider, store = _provider(transport)
        call = _call("web_search", {"query": "repro", "retmax": 5})
        _put_args(store, call, {"query": "repro", "retmax": 5})
        result = provider.execute(SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        payload = _payload(store, result)
        urls = [item["url"] for item in payload["results"]]
        assert urls == ["https://example.org/page-one", "https://example.org/page-two"]
        assert payload["filtered_out"] == 1
        assert payload["count"] == 2

    def test_search_extra_domains_filter_stays_inside_allowlist(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_SEARCH_HTML))
        provider, store = _provider(transport)
        call = _call("web_search", {"query": "q", "domains": ["example.org"]})
        _put_args(store, call, {"query": "q", "domains": ["example.org"]})
        result = provider.execute(SPEC, call)
        payload = _payload(store, result)
        assert payload["count"] == 2

    def test_empty_query_and_bad_retmax_are_permanent(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_SEARCH_HTML))
        provider, store = _provider(transport)
        cases: tuple[dict[str, object], ...] = (
            {"query": ""},
            {"query": "q", "retmax": 0},
            {"query": "q", "retmax": 999},
        )
        for args in cases:
            call = _call("web_search", args)
            _put_args(store, call, args)
            with pytest.raises(PermanentPortError):
                provider.execute(SPEC, call)
        assert transport.count == 0

    def test_args_digest_mismatch_is_refused_before_network(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_SEARCH_HTML))
        provider, store = _provider(transport)
        call = _call("web_search", {"query": "one"})
        _put_args(store, call, {"query": "two"})
        with pytest.raises(PermanentPortError):
            provider.execute(SPEC, call)
        assert transport.count == 0

    def test_unknown_tool_id_is_permanent(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, content=_SEARCH_HTML))
        provider, store = _provider(transport)
        call = _call("ghost", {})
        _put_args(store, call, {})
        with pytest.raises(PermanentPortError):
            provider.execute(SPEC, call)

    def test_health_reports_healthy_and_open_circuit(self) -> None:
        ok = _provider(Transport(lambda request: httpx.Response(200, content=_SEARCH_HTML)))[0]
        assert ok.check_health(SPEC).status is EndpointHealth.HEALTHY
        broken = _provider(Transport(lambda request: httpx.Response(503, text="down")))[0]
        assert broken.check_health(SPEC).status is EndpointHealth.OPEN_CIRCUIT


class TestSessionFace:
    def test_run_chain_only_web_provider_never_enters_session_phases(self) -> None:
        from adapters.contracts.protocol_loaders import load_protocol
        from packages.application.protocol_compile import compile_protocol
        from packages.application.run_orchestration.session_resolution import session_tool_face
        from services.api.catalog import load_catalog_snapshot, load_project_settings

        catalog = load_catalog_snapshot()
        project = load_project_settings()
        root = Path(__file__).resolve().parents[3] / "examples" / "protocols"
        leaked: list[str] = []
        for path in sorted(root.glob("*.yaml")):
            protocol = load_protocol(f"examples/protocols/{path.name}")
            result = compile_protocol(protocol, catalog, project)
            if result.plan is None:
                continue
            for phase in result.plan.phases:
                if "web_allowlist" in session_tool_face(result.plan, phase.id):
                    leaked.append(f"{path.name}:{phase.id}")
        assert leaked == [], leaked
