"""GOAL-20261215-127 EC-05：**检索降级 + 第二源 + 多跳**（W-46）。

**它补哪一格**：出厂只造 `europe_pmc` 一个 provider、无 fallback；主源超时 ⇒ 整条检索腿
直接失败（无第二源可退）。本文件钉四件事（每条带反证臂）：

1. **主源超时 / 不可用 ⇒ 回退第二源**：`RunChainCall.failover_provider_ids` 声明顺序尝试，
   成功即返回，并落 `RETRIEVAL_FALLBACK` 事实（进 `annotations` 通道 → `run.completed` 的
   `annotated`；证据的 `tool_refs` 指向实际回退的那一源）；
2. **两者都不可用 ⇒ 点名 `RETRIEVAL_UNAVAILABLE`**（不是无消息超时）；
3. **无 fallback 声明 ⇒ 行为逐字不变**（主源失败直接抛，标注为空、备用零调用）；
4. **链式一跳**：`ids_from_previous_round` 把上一轮结果的 ids 填进下一轮检索的参数
   （第二轮检索参数带第一轮 ids）。

**如实边界**：本文件只证「有 failover 与点名」，**不**声称外部检索源在任意网络下可用
（`W-49`）。零出网：两源都用 `httpx.MockTransport` 离线的真 adapter。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import httpx
from fastapi.testclient import TestClient

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger, FakePolicyEvaluator
from adapters.research_tools import NcbiEutilsConfig, NcbiEutilsProvider
from adapters.research_tools.europe_pmc import EuropePmcConfig, EuropePmcProvider
from packages.application.run_orchestration.phase_capabilities import (
    CapabilityDeps,
    RunChainCall,
    execute_run_chain_capabilities,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.enums import (
    ActivationPolicy,
    EffectClass,
    ModelBindingMode,
    PolicyDecision,
    ProviderType,
    RoleCategory,
    TrustLevel,
)
from packages.domain.roles import AgentBinding, AgentSpec, RoleDefinition
from packages.domain.tasks import ResearchTask
from packages.domain.tools import ToolProviderSpec
from services.api.app import create_app
from tests.e2e.live_run_support import start_run as _start
from tests.e2e.multi_round_loop_support import (
    ROUND_PMIDS,
    RoundsOfflineNcbi,
    deps_with_loop,
)
from tests.e2e.test_ec03_real_runtime_offline_chain import _read_chain, mock_relay  # noqa: F401
from tests.e2e.two_round_loop_support import PROTOCOL

__all__ = ["mock_relay"]

_BRIEF = {"retrieval": {"query": "reproducible research"}}
_EPMC_IDS = ["39284801"]
_EPMC_BODY = {
    "hitCount": 1,
    "resultList": {
        "result": [
            {
                "pmid": _EPMC_IDS[0],
                "title": "Primary source paper",
                "journalTitle": "J Primary",
                "pubYear": "2024",
                "authorString": "Doe J.",
                "doi": "10.1000/primary",
            }
        ]
    },
}
_NCBI_IDS = ["38000001"]
_NCBI_SEARCH = {"esearchresult": {"count": "1", "idlist": list(_NCBI_IDS)}}
_NCBI_EFETCH = (
    b'<?xml version="1.0" encoding="UTF-8"?><PubmedArticleSet><PubmedArticle>'
    b"<MedlineCitation><PMID>38000001</PMID><Article><ArticleTitle>Second source</ArticleTitle>"
    b"<Journal><Title>J Second</Title></Journal></Article></MedlineCitation>"
    b"</PubmedArticle></PubmedArticleSet>"
)
_EPMC_SPEC = ToolProviderSpec(
    id="europe_pmc",
    kind=ProviderType.REST,
    trust_level=TrustLevel.VERIFIED,
    capabilities=["literature.search", "literature.read"],
    effect_class=EffectClass.READ_ONLY,
    network_domains=["www.ebi.ac.uk"],
)
_NCBI_SPEC = ToolProviderSpec(
    id="ncbi_eutils",
    kind=ProviderType.REST,
    trust_level=TrustLevel.VERIFIED,
    capabilities=["literature.search", "literature.read"],
    effect_class=EffectClass.READ_ONLY,
    network_domains=["eutils.ncbi.nlm.nih.gov"],
)


def _store() -> FakeArtifactStore:
    store = FakeArtifactStore()
    content = json.dumps(_BRIEF).encode("utf-8")
    store.put(
        Artifact(
            id="input-brief:real_research_v1",
            digest=Digest.of_bytes(content),
            size_bytes=len(content),
            media_type="application/json",
            created_by="composition-root",
            classification="declared-input",
        ),
        content,
    )
    return store


def _task() -> ResearchTask:
    return ResearchTask(id=ID.generate(), run_id=ID.generate(), contract_id="research_task")


def _spec() -> SessionSpecContext:
    return SessionSpecContext(
        role=RoleDefinition(
            id="domain_researcher",
            role_type="domain_researcher",
            category=RoleCategory.DISCOVERY,
            activation_default=ActivationPolicy.ALWAYS,
        ),
        agent=AgentSpec(
            id="agent-1",
            role="domain_researcher",
            model_binding=AgentBinding(mode=ModelBindingMode.EXPLICIT_MODEL, value="model-1"),
        ),
        frozen_manifest_digest="manifest-digest",
        frozen_tool_set=("europe_pmc", "ncbi_eutils"),
        declared_input_artifacts=("input-brief:real_research_v1",),
        run_chain_tool_ids=("europe_pmc", "ncbi_eutils"),
        phase_id="retrieval",
    )


def _calls(*, failover: bool) -> tuple[RunChainCall, ...]:
    return (
        RunChainCall(
            provider_id="europe_pmc",
            tool_id="literature_search",
            capability="literature.search",
            arguments_from_input=("retrieval.query",),
            fixed_arguments={"retmax": 3},
            phase_id="retrieval",
            failover_provider_ids=("ncbi_eutils",) if failover else (),
        ),
        RunChainCall(
            provider_id="europe_pmc",
            tool_id="literature_read",
            capability="literature.read",
            ids_from_previous="ids",
            phase_id="retrieval",
            failover_provider_ids=("ncbi_eutils",) if failover else (),
        ),
    )


def _epmc(store: FakeArtifactStore, handler: Callable[[httpx.Request], httpx.Response]) -> Any:
    return EuropePmcProvider(
        store,
        config=EuropePmcConfig(min_request_interval_seconds=0.0, max_attempts=1),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        spill_threshold_bytes=1,
    )


def _ncbi(store: FakeArtifactStore, handler: Callable[[httpx.Request], httpx.Response]) -> Any:
    return NcbiEutilsProvider(
        store,
        config=NcbiEutilsConfig(min_request_interval_seconds=0.0),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        spill_threshold_bytes=1,
    )


def _deps(
    store: FakeArtifactStore,
    *,
    epmc_handler: Callable[[httpx.Request], httpx.Response],
    ncbi_handler: Callable[[httpx.Request], httpx.Response],
    failover: bool,
    policy: Any = None,
) -> CapabilityDeps:
    return CapabilityDeps(
        calls=_calls(failover=failover),
        providers={
            "europe_pmc": _epmc(store, epmc_handler),
            "ncbi_eutils": _ncbi(store, ncbi_handler),
        },
        provider_specs={"europe_pmc": _EPMC_SPEC, "ncbi_eutils": _NCBI_SPEC},
        policy=policy or FakePolicyEvaluator(),
        artifacts=store,
        ledger=FakeEvidenceLedger(),
    )


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.TimeoutException("primary timed out", request=request)


def _epmc_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=_EPMC_BODY)


def _ncbi_ok(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("esearch.fcgi"):
        return httpx.Response(200, json=_NCBI_SEARCH)
    if request.url.path.endswith("efetch.fcgi"):
        return httpx.Response(200, content=_NCBI_EFETCH)
    return httpx.Response(404, text="not found")


def _ncbi_timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.TimeoutException("backup timed out", request=request)


class TestPrimaryTimeoutFallsBackToTheSecondSource:
    def test_primary_timeout_plus_backup_success_records_the_fallback_fact(self) -> None:
        """反证 ①：主源超时 + 备用成功 ⇒ 回退事实可见、证据指向备用源、run 不失败。"""
        store = _store()
        deps = _deps(store, epmc_handler=_timeout, ncbi_handler=_ncbi_ok, failover=True)
        outcome = execute_run_chain_capabilities(deps, _task(), _spec())
        assert outcome.failure_message is None, outcome.failure_message
        assert outcome.annotations, "回退必须落可读事实（annotations 通道）"
        joined = " ".join(outcome.annotations)
        assert "RETRIEVAL_FALLBACK" in joined, outcome.annotations
        assert "europe_pmc" in joined and "ncbi_eutils" in joined, outcome.annotations
        # 证据的 tool_refs 指向实际回退的那一源
        assert all(ev.tool_refs[0] == "ncbi_eutils" for ev in outcome.evidences), [
            ev.tool_refs for ev in outcome.evidences
        ]
        assert len(outcome.evidences) == 2

    def test_without_failover_declaration_the_behavior_is_unchanged(self) -> None:
        """反证 ③：无 fallback 声明 ⇒ 主源失败直接抛、备用零调用、标注为空。"""
        store = _store()
        ncbi_calls: list[str] = []

        def ncbi_recording(request: httpx.Request) -> httpx.Response:
            ncbi_calls.append(request.url.path)
            return _ncbi_ok(request)

        deps = _deps(store, epmc_handler=_timeout, ncbi_handler=ncbi_recording, failover=False)
        outcome = execute_run_chain_capabilities(deps, _task(), _spec())
        assert outcome.failure_message is not None
        assert "RETRIEVAL_FALLBACK" not in outcome.failure_message
        assert outcome.annotations == ()
        assert ncbi_calls == [], "无声明时不得调用备用源"

    def test_both_sources_failing_names_retrieval_unavailable(self) -> None:
        """反证 ②：两者都不可用 ⇒ 点名 `RETRIEVAL_UNAVAILABLE`（不是无消息超时）。"""
        store = _store()
        deps = _deps(store, epmc_handler=_timeout, ncbi_handler=_ncbi_timeout, failover=True)
        outcome = execute_run_chain_capabilities(deps, _task(), _spec())
        assert outcome.failure_message is not None
        assert "RETRIEVAL_UNAVAILABLE" in outcome.failure_message, outcome.failure_message
        assert "europe_pmc" in outcome.failure_message, outcome.failure_message
        assert "ncbi_eutils" in outcome.failure_message, outcome.failure_message
        assert outcome.evidences == ()

    def test_a_permanent_failure_is_not_failed_over(self) -> None:
        """永久失败（策略拒绝）不降级：换一个源不会让策略拒绝变成成功。"""
        store = _store()
        policy = FakePolicyEvaluator()
        policy.set_decision("literature.search", PolicyDecision.DENY)
        deps = _deps(
            store, epmc_handler=_epmc_ok, ncbi_handler=_ncbi_ok, failover=True, policy=policy
        )
        outcome = execute_run_chain_capabilities(deps, _task(), _spec())
        assert outcome.failure_message is not None
        assert "policy denied" in outcome.failure_message, outcome.failure_message
        assert "RETRIEVAL_FALLBACK" not in outcome.failure_message


class TestProductWiringDeclaresBothSourcesAndFailover:
    #: GOAL-20261220-131 EC-08（判据同轮扩表，理由）：出场检索面新增两个**运行链专用**
    #: 学术源 `arxiv` / `openalex`（`session_exposed: false`）；failover 链从
    #: `(ncbi_eutils,)` 扩为 `(ncbi_eutils, arxiv)`（NCBI 为第二源、arXiv 为第三后备）。
    #: 断言强度不降：仍逐字断出精确集合与精确 failover 顺序（不是子集判定）。
    def test_retrieval_providers_builds_both_instances(self) -> None:
        from adapters.research_tools.arxiv import ArxivProvider
        from adapters.research_tools.openalex import OpenAlexProvider
        from adapters.research_tools.web_allowlist import WebAllowlistProvider
        from services.api.retrieval_wiring import retrieval_providers

        providers = retrieval_providers(artifacts=_store(), credentials=None)
        assert set(providers) == {
            "europe_pmc",
            "ncbi_eutils",
            "arxiv",
            "openalex",
            "web_allowlist",
        }, sorted(providers)
        assert isinstance(providers["europe_pmc"], EuropePmcProvider)
        assert isinstance(providers["ncbi_eutils"], NcbiEutilsProvider)
        assert isinstance(providers["arxiv"], ArxivProvider)
        assert isinstance(providers["openalex"], OpenAlexProvider)
        assert isinstance(providers["web_allowlist"], WebAllowlistProvider)

    def test_retrieval_calls_declare_the_second_source_as_failover(self) -> None:
        from services.api.retrieval_wiring import retrieval_calls

        calls = retrieval_calls()
        assert calls, "出厂检索调用表不能为空"
        assert all(call.failover_provider_ids == ("ncbi_eutils", "arxiv") for call in calls), [
            call.failover_provider_ids for call in calls
        ]


class TestChainedHopCarriesPreviousRoundIds:
    def test_the_second_round_search_carries_the_first_round_ids(self, mock_relay: str) -> None:
        """反证 ④：第二轮检索参数带第一轮 ids（`ids_from_previous_round` 链式一跳）。

        做法：同一份两轮协议，给 `RoundLoop` 的第二轮声明改成 `ids_from_previous_round`
        的 `literature_read` 调用（`fixed_arguments` 里的 query 仍按轮；读取步的 `ids`
        由第一轮检索结果填）。读数取各轮 `tool-args:*` 制品的字节（产品读面）。
        """
        offline = RoundsOfflineNcbi()
        deps = deps_with_loop(mock_relay, offline=offline, max_rounds=2)
        service = deps.runs
        base = service._deps
        loop = base.round_loops[0]
        original_second = loop.calls_by_round[1]
        patched_second = tuple(
            replace(call, ids_from_previous_round="ids")
            if call.tool_id == "literature_read"
            else call
            for call in original_second
        )
        loop = replace(
            loop,
            calls_by_round=(loop.calls_by_round[0], patched_second),
        )
        deps = replace(
            deps,
            runs=type(service)(replace(base, round_loops=(loop,))),
        )
        args_ids: set[str] | None = None
        with TestClient(create_app(deps)) as client:
            run = _start(client, PROTOCOL)
            artifacts = client.get(f"/runs/{run['id']}/artifacts").json()
            entries = artifacts["artifacts"] if isinstance(artifacts, dict) else artifacts
            for item in entries:
                artifact_id = str(item.get("id") or "")
                if not artifact_id.startswith("tool-args:"):
                    continue
                if "literature_read" not in artifact_id:
                    continue
                response = client.get(f"/artifacts/{artifact_id}/content")
                if response.status_code != 200 or not response.content:
                    continue
                body = json.loads(response.content.decode("utf-8"))
                ids = body.get("ids")
                if isinstance(ids, list) and ids:
                    args_ids = set(ids)
        assert args_ids, "第二轮读取步的参数制品必须带第一轮的 ids"
        assert set(ROUND_PMIDS[0]) <= args_ids, (args_ids, ROUND_PMIDS[0])
