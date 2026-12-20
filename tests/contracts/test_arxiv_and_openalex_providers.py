"""GOAL-20261220-131 EC-08：arXiv 与 OpenAlex 学术源判据（离线；真解析）。

覆盖：arXiv Atom 解析 / 请求与 digest 防篡改 / 触网前 URL 白名单 / 失败分类 /
健康；OpenAlex 元数据 + 引用图计数 / 两形态 / 白名单；声明↔实现（loader 读入
`session_exposed: false`、pin 同集、retrieval_wiring 接线、会话面零泄漏）。
"""

from __future__ import annotations

import json

import httpx
import pytest

from adapters.fakes import FakeArtifactStore
from adapters.research_tools.arxiv_parsing import extract_id_of, parse_atom_feed
from packages.application.ports.errors import (
    PermanentPortError,
    PortTimeoutError,
    TransientPortError,
)
from packages.domain.core import Digest
from packages.domain.enums import EndpointHealth, FailureCategory, ToolResultStatus
from tests.contracts.academic_providers_support import (
    ARXIV_FEED,
    ARXIV_SPEC,
    EMPTY_FEED,
    OPENALEX_SPEC,
    OPENALEX_WORK,
    Transport,
    arxiv_provider,
    make_call,
    openalex_provider,
    put_args,
)

# ---------------------------------------------------------------- arXiv


class TestArxiv:
    def test_atom_feed_parses_real_fields(self) -> None:
        entries = parse_atom_feed(ARXIV_FEED)
        assert len(entries) == 1
        entry = entries[0]
        assert entry["arxiv_id"] == "2301.00001v1"
        assert entry["title"] == "Frozen Embeddings for Low-Resource Classification"
        assert entry["authors"] == "Ann Author, Bob Builder"
        assert entry["published"] == "2023-01-01T00:00:00Z"
        assert entry["journal_ref"] == "J Test"

    def test_search_issues_one_request_and_returns_records(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=ARXIV_FEED))
        provider, store = arxiv_provider(transport)
        call = make_call("literature_search", {"query": "frozen embeddings", "retmax": 5})
        put_args(store, call, {"query": "frozen embeddings", "retmax": 5})
        result = provider.execute(ARXIV_SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        assert transport.count == 1
        assert transport.requests[0].url.params.get("max_results") == "5"
        assert "frozen embeddings" in str(transport.requests[0].url.params.get("search_query"))
        raw = json.dumps(
            {
                "query": "frozen embeddings",
                "count": 1,
                "ids": ["2301.00001v1"],
                "articles": parse_atom_feed(ARXIV_FEED),
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
        assert result.output_digest == Digest.of_bytes(raw)

    def test_read_uses_id_list_and_normalizes(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=ARXIV_FEED))
        provider, store = arxiv_provider(transport)
        call = make_call("literature_read", {"ids": ["arXiv:2301.00001"]})
        put_args(store, call, {"ids": ["arXiv:2301.00001"]})
        result = provider.execute(ARXIV_SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        assert transport.requests[0].url.params.get("id_list") == "2301.00001"
        assert extract_id_of("arXiv:2301.00001") == "2301.00001"
        assert extract_id_of(" 2301.00001 ") == "2301.00001"

    def test_empty_feed_is_a_legitimate_empty_result(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=EMPTY_FEED))
        provider, store = arxiv_provider(transport)
        call = make_call("literature_search", {"query": "nothing"})
        put_args(store, call, {"query": "nothing"})
        result = provider.execute(ARXIV_SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED

    def test_args_digest_mismatch_is_refused_before_network(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=ARXIV_FEED))
        provider, store = arxiv_provider(transport)
        call = make_call("literature_search", {"query": "one"})
        put_args(store, call, {"query": "two"})
        with pytest.raises(PermanentPortError) as exc_info:
            provider.execute(ARXIV_SPEC, call)
        assert exc_info.value.failure_category is FailureCategory.VALIDATION_FAILURE
        assert transport.count == 0

    def test_unknown_tool_id_is_permanent(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=ARXIV_FEED))
        provider, store = arxiv_provider(transport)
        call = make_call("ghost", {})
        put_args(store, call, {})
        with pytest.raises(PermanentPortError):
            provider.execute(ARXIV_SPEC, call)

    @pytest.mark.parametrize("status", [429, 500, 503])
    def test_transient_status_maps_to_retryable(self, status: int) -> None:
        transport = Transport(lambda request: httpx.Response(status, text="could not be displayed"))
        provider, store = arxiv_provider(transport)
        call = make_call("literature_search", {"query": "x"})
        put_args(store, call, {"query": "x"})
        with pytest.raises(TransientPortError):
            provider.execute(ARXIV_SPEC, call)

    def test_timeout_maps_to_port_timeout(self) -> None:
        def boom(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("timed out", request=request)

        provider, store = arxiv_provider(Transport(boom))
        call = make_call("literature_search", {"query": "x"})
        put_args(store, call, {"query": "x"})
        with pytest.raises(PortTimeoutError):
            provider.execute(ARXIV_SPEC, call)

    def test_malformed_xml_is_permanent(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text="<not-a-feed"))
        provider, store = arxiv_provider(transport)
        call = make_call("literature_search", {"query": "x"})
        put_args(store, call, {"query": "x"})
        with pytest.raises(PermanentPortError):
            provider.execute(ARXIV_SPEC, call)

    def test_undeclared_domain_is_refused_before_network(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=ARXIV_FEED))
        provider, store = arxiv_provider(transport, base="https://evil.example.net/api/query")
        call = make_call("literature_search", {"query": "x"})
        put_args(store, call, {"query": "x"})
        with pytest.raises(PermanentPortError):
            provider.execute(ARXIV_SPEC, call)
        assert transport.count == 0

    def test_reserved_address_is_refused_before_network(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, text=ARXIV_FEED))
        provider, store = arxiv_provider(transport, base="https://127.0.0.1/api/query")
        call = make_call("literature_search", {"query": "x"})
        put_args(store, call, {"query": "x"})
        with pytest.raises(PermanentPortError):
            provider.execute(ARXIV_SPEC, call)
        assert transport.count == 0

    def test_check_health_healthy_and_open_circuit(self) -> None:
        ok = arxiv_provider(Transport(lambda request: httpx.Response(200, text=ARXIV_FEED)))[0]
        assert ok.check_health(ARXIV_SPEC).status is EndpointHealth.HEALTHY
        broken = arxiv_provider(Transport(lambda request: httpx.Response(503, text="down")))[0]
        assert broken.check_health(ARXIV_SPEC).status is EndpointHealth.OPEN_CIRCUIT

    def test_list_tools_is_the_two_literature_tools(self) -> None:
        provider = arxiv_provider(Transport(lambda request: httpx.Response(200, text=ARXIV_FEED)))[
            0
        ]
        assert {tool.id for tool in provider.list_tools(ARXIV_SPEC)} == {
            "literature_search",
            "literature_read",
        }


# ---------------------------------------------------------------- OpenAlex


class TestOpenAlex:
    def test_inspect_returns_metadata_and_citation_graph(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, json=OPENALEX_WORK))
        provider, store = openalex_provider(transport)
        call = make_call("citation_inspect", {"id": "10.1177/0310057x231212211"})
        put_args(store, call, {"id": "10.1177/0310057x231212211"})
        result = provider.execute(OPENALEX_SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        assert transport.count == 1
        assert transport.requests[0].url.path == "/works/doi:10.1177/0310057x231212211"
        # 结果经 spill 落盘（threshold=1）：从读面按 ToolResultRecord 取回字节。
        from packages.application.tool_plane.results import fetch_spilled_result

        raw = fetch_spilled_result(store, result)
        assert raw is not None
        body = json.loads(raw.decode("utf-8"))
        article = body["article"]
        assert article["doi"] == "https://doi.org/10.1177/0310057x231212211"
        assert article["cited_by_count"] == 12
        assert article["referenced_works_count"] == 2
        assert article["authors"] == "Ann Author, Bob Builder"
        assert body["identifier"] == "10.1177/0310057x231212211"

    def test_search_returns_work_list(self) -> None:
        payload = {"meta": {"count": 1}, "results": [OPENALEX_WORK]}
        transport = Transport(lambda request: httpx.Response(200, json=payload))
        provider, store = openalex_provider(transport)
        call = make_call("literature_search", {"query": "anaesthesia carbon", "retmax": 3})
        put_args(store, call, {"query": "anaesthesia carbon", "retmax": 3})
        result = provider.execute(OPENALEX_SPEC, call)
        assert result.status is ToolResultStatus.SUCCEEDED
        assert transport.requests[0].url.params.get("search") == "anaesthesia carbon"
        assert transport.requests[0].url.params.get("per-page") == "3"

    def test_missing_results_list_is_permanent(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, json={"meta": {}}))
        provider, store = openalex_provider(transport)
        call = make_call("literature_search", {"query": "x"})
        put_args(store, call, {"query": "x"})
        with pytest.raises(PermanentPortError):
            provider.execute(OPENALEX_SPEC, call)

    def test_undeclared_domain_is_refused_before_network(self) -> None:
        transport = Transport(lambda request: httpx.Response(200, json=OPENALEX_WORK))
        provider, store = openalex_provider(transport, base="https://evil.example.net")
        call = make_call("citation_inspect", {"id": "W1"})
        put_args(store, call, {"id": "W1"})
        with pytest.raises(PermanentPortError):
            provider.execute(OPENALEX_SPEC, call)
        assert transport.count == 0

    def test_check_health_healthy(self) -> None:
        transport = Transport(
            lambda request: httpx.Response(200, json={"results": [OPENALEX_WORK]})
        )
        provider, _ = openalex_provider(transport)
        assert provider.check_health(OPENALEX_SPEC).status is EndpointHealth.HEALTHY

    def test_list_tools_are_search_and_citation_inspect(self) -> None:
        provider = openalex_provider(Transport(lambda request: httpx.Response(200, json={})))[0]
        assert {tool.id for tool in provider.list_tools(OPENALEX_SPEC)} == {
            "literature_search",
            "citation_inspect",
        }


# ---------------------------------------------------------------- declaration <-> implementation


class TestDeclarationMatchesImplementation:
    def test_the_two_new_providers_are_declared_with_session_exposed_false(self) -> None:
        from adapters.contracts.resource_loaders import load_tool_providers

        providers = load_tool_providers("examples/config/tool_providers.yaml")
        assert providers["arxiv"].session_exposed is False
        assert providers["openalex"].session_exposed is False
        assert providers["arxiv"].network_domains == ["export.arxiv.org", "arxiv.org"]
        assert providers["openalex"].network_domains == ["api.openalex.org"]
        assert providers["arxiv"].capabilities == ["literature.search", "literature.read"]
        assert providers["openalex"].capabilities == ["citation.inspect"]

    def test_existing_providers_keep_default_session_exposed_true(self) -> None:
        from adapters.contracts.resource_loaders import load_tool_providers

        providers = load_tool_providers("examples/config/tool_providers.yaml")
        assert providers["europe_pmc"].session_exposed is True
        assert providers["ncbi_eutils"].session_exposed is True

    def test_network_domains_match_the_pin_contracts(self) -> None:
        from pathlib import Path

        import yaml

        root = Path(__file__).resolve().parents[2]
        for name, provider in (("arxiv", "arxiv"), ("openalex", "openalex")):
            pin = yaml.safe_load(
                (root / f"examples/contracts/toolpack_{name}.yaml").read_text(encoding="utf-8")
            )
            assert pin["id"] == f"{name}_v1"
            assert Digest.parse(str(pin["digest"])).hex_value == str(pin["digest"]).split(":")[1]
            from adapters.contracts.resource_loaders import load_tool_providers

            declared = load_tool_providers("examples/config/tool_providers.yaml")[provider]
            assert set(declared.network_domains) == set(pin["network_domains"])

    def test_retrieval_wiring_includes_the_new_sources_and_failover(self) -> None:
        from services.api.retrieval_wiring import retrieval_calls, retrieval_providers

        providers = retrieval_providers(artifacts=FakeArtifactStore(), credentials=None)
        assert {"arxiv", "openalex"} <= set(providers)
        calls = retrieval_calls()
        assert all(call.failover_provider_ids == ("ncbi_eutils", "arxiv") for call in calls)
        assert any(
            call.provider_id == "europe_pmc" and call.capability == "literature.search"
            for call in calls
        )

    def test_run_chain_only_providers_do_not_enter_session_phases(self) -> None:
        """反证（会话面）：`session_exposed: false` 的 provider 不进任何会话相的工具面。"""
        from pathlib import Path

        from adapters.contracts.protocol_loaders import load_protocol
        from packages.application.protocol_compile import compile_protocol
        from packages.application.run_orchestration.session_resolution import session_tool_face
        from services.api.catalog import load_catalog_snapshot, load_project_settings

        catalog = load_catalog_snapshot()
        project = load_project_settings()
        root = Path(__file__).resolve().parents[3] / "examples" / "protocols"
        leaked: list[str] = []
        for path in sorted(root.glob("*.yaml")):
            result = compile_protocol(
                load_protocol(f"examples/protocols/{path.name}"), catalog, project
            )
            if result.plan is None:
                continue
            for phase in result.plan.phases:
                if "arxiv" in session_tool_face(result.plan, phase.id):
                    leaked.append(f"{path.name}:{phase.id}:arxiv")
                if "openalex" in session_tool_face(result.plan, phase.id):
                    leaked.append(f"{path.name}:{phase.id}:openalex")
        assert leaked == [], leaked
