"""GOAL-20261217-128 EC-06：**每 run 每 provider 的检索熔断**（复用 domain 熔断状态机）。

**它补哪一格**：检索降级（GOAL-20261215-127 EC-05）已落地，但同一 run 内每次调用仍会先
请求那个已知超时的主源（每次付一次超时代价）。本文件钉五件事（每条带反证臂）：

1. **阈值后零请求**：连续瞬时失败达阈值（2）⇒ 该 provider 在本 run 内进 `OPEN`；下一次
   调用**不请求它**（mock 计数 0）并落 `RETRIEVAL_OPEN_CIRCUIT` 标注；主源 OPEN 时直接
   走 failover 候选；
2. **阈值前行为不变**：未达阈值时仍按既有 failover 语义（每次重试主源）；
3. **成功重置**：成功一次 ⇒ 计数归零（后面的失败重新从 0 数起；不在阈值前打开）；
4. **不声明 ⇒ 行为逐字不变**：`circuit_failure_threshold=None` 时不记状态、不跳过、
   标注为空（与 GOAL-127 的既有判据逐字同形）；
5. **每 run 隔离 + 状态可读**：同一容器里 run A 打开不污染 run B；`snapshot(run_id)` /
   `state_for` 给出 CLOSED/OPEN 读面。

**离线**：两源都用 `httpx.MockTransport` 离线的真 adapter（与 GOAL-127 的 failover 判据
同一套装配）。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from adapters.fakes import FakeArtifactStore, FakeEvidenceLedger, FakePolicyEvaluator
from adapters.research_tools import NcbiEutilsConfig, NcbiEutilsProvider
from adapters.research_tools.europe_pmc import EuropePmcConfig, EuropePmcProvider
from packages.application.run_orchestration.phase_capabilities import (
    CapabilityDeps,
    RunChainCall,
    execute_run_chain_capabilities,
)
from packages.application.run_orchestration.retrieval_circuit import RetrievalCircuitState
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.enums import (
    ActivationPolicy,
    EffectClass,
    ModelBindingMode,
    ProviderType,
    RoleCategory,
    TrustLevel,
)
from packages.domain.roles import AgentBinding, AgentSpec, RoleDefinition
from packages.domain.tasks import ResearchTask
from packages.domain.tools import ToolProviderSpec

_BRIEF = {"retrieval": {"query": "reproducible research"}}
_EPMC_BODY = {
    "hitCount": 1,
    "resultList": {
        "result": [
            {
                "pmid": "39284801",
                "title": "Primary source paper",
                "journalTitle": "J Primary",
                "pubYear": "2024",
                "authorString": "Doe J.",
                "doi": "10.1000/primary",
            }
        ]
    },
}
_NCBI_SEARCH = {"esearchresult": {"count": "1", "idlist": ["38000001"]}}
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
_THRESHOLD = 2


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


def _task(run_id: str | None = None) -> ResearchTask:
    return ResearchTask(
        id=ID.generate(),
        run_id=ID(run_id) if run_id else ID.generate(),
        contract_id="research_task",
    )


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


def _search_call(*, threshold: int | None, failover: bool) -> RunChainCall:
    return RunChainCall(
        provider_id="europe_pmc",
        tool_id="literature_search",
        capability="literature.search",
        arguments_from_input=("retrieval.query",),
        fixed_arguments={"retmax": 3},
        phase_id="retrieval",
        failover_provider_ids=("ncbi_eutils",) if failover else (),
        circuit_failure_threshold=threshold,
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


@dataclass
class _Harness:
    """一次能力步的离线装配（provider 可观察替换；容器/任务按 run 隔离）。"""

    store: FakeArtifactStore
    providers: dict[str, Any]
    deps: CapabilityDeps
    circuit: RetrievalCircuitState = field(default_factory=RetrievalCircuitState)

    def swap_epmc(self, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.providers["europe_pmc"] = _epmc(self.store, handler)


def _harness(
    epmc_handler: Callable[[httpx.Request], httpx.Response],
    ncbi_handler: Callable[[httpx.Request], httpx.Response],
    *,
    threshold: int | None = _THRESHOLD,
    failover: bool = True,
) -> _Harness:
    store = _store()
    providers: dict[str, Any] = {
        "europe_pmc": _epmc(store, epmc_handler),
        "ncbi_eutils": _ncbi(store, ncbi_handler),
    }
    circuit = RetrievalCircuitState()
    deps = CapabilityDeps(
        calls=(_search_call(threshold=threshold, failover=failover),),
        providers=providers,
        provider_specs={"europe_pmc": _EPMC_SPEC, "ncbi_eutils": _NCBI_SPEC},
        policy=FakePolicyEvaluator(),
        artifacts=store,
        ledger=FakeEvidenceLedger(),
        retrieval_circuit=circuit,
    )
    return _Harness(store=store, providers=providers, deps=deps, circuit=circuit)


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.TimeoutException("source timed out", request=request)


def _epmc_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=_EPMC_BODY)


def _ncbi_ok(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("esearch.fcgi"):
        return httpx.Response(200, json=_NCBI_SEARCH)
    if request.url.path.endswith("efetch.fcgi"):
        return httpx.Response(200, content=_NCBI_EFETCH)
    return httpx.Response(404, text="not found")


def _counting(calls: list[str]) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return _epmc_ok(request)

    return handler


class TestTheCircuitOpensAfterTheThresholdAndSkipsWithZeroRequests:
    def test_after_threshold_failures_the_next_call_sends_zero_requests_to_that_provider(
        self,
    ) -> None:
        """① 两次失败（阈值 2）⇒ 第三次调用主源**零请求**，标注点名 OPEN_CIRCUIT。"""
        h = _harness(_timeout, _ncbi_ok)
        run_id = ID.generate().value
        for _ in range(2):
            outcome = execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
            assert outcome.failure_message is None, outcome.failure_message
        assert h.circuit.is_open(run_id, "europe_pmc"), "连续失败达阈值后主源应进 OPEN"
        calls: list[str] = []
        h.swap_epmc(_counting(calls))
        outcome = execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert calls == [], f"OPEN 的 provider 必须零请求，实测 {calls}"
        assert outcome.failure_message is None, outcome.failure_message
        joined = " ".join(outcome.annotations)
        assert "RETRIEVAL_OPEN_CIRCUIT" in joined and "RETRIEVAL_FALLBACK" in joined, (
            outcome.annotations
        )
        assert "europe_pmc" in joined, outcome.annotations

    def test_before_the_threshold_the_existing_failover_behavior_is_unchanged(self) -> None:
        """② 阈值前：每次仍请求主源（失败）再 failover（行为与 GOAL-127 同形）。"""
        h = _harness(_timeout, _ncbi_ok)
        task = _task()
        outcome = execute_run_chain_capabilities(h.deps, task, _spec())
        assert outcome.failure_message is None, outcome.failure_message
        joined = " ".join(outcome.annotations)
        assert "RETRIEVAL_FALLBACK" in joined and "RETRIEVAL_OPEN_CIRCUIT" not in joined
        state = h.circuit.state_for(task.run_id.value, "europe_pmc")
        assert state.state == "CLOSED" and state.consecutive_failures == 1

    def test_a_success_resets_the_failure_count(self) -> None:
        """③ 成功一次 ⇒ 计数归零（后面的失败重新数起，不在阈值前打开）。

        每次调用用**新 task**（同一个 run）——同一 task 重放同一 origin 会在证据账本撞
        `conflicting source registration`（那是证据准入的既有规则，不是熔断语义）。
        """
        h = _harness(_timeout, _ncbi_ok)
        run_id = ID.generate().value
        execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert h.circuit.state_for(run_id, "europe_pmc").consecutive_failures == 1
        h.swap_epmc(_epmc_ok)
        execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert h.circuit.state_for(run_id, "europe_pmc").consecutive_failures == 0
        h.swap_epmc(_timeout)
        execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        state = h.circuit.state_for(run_id, "europe_pmc")
        assert state.state == "CLOSED" and state.consecutive_failures == 1


class TestWithoutDeclarationTheBehaviorIsUnchanged:
    def test_no_threshold_means_no_state_no_skips_no_annotation(self) -> None:
        """④ 不声明熔断 ⇒ 状态不记、标注为空（与 GOAL-127 的既有判据逐字同形）。"""
        h = _harness(_timeout, _ncbi_ok, threshold=None)
        run_id = ID.generate().value
        outcome = execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert outcome.failure_message is None, outcome.failure_message
        for _ in range(2):
            outcome = execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert h.circuit.snapshot(run_id) == {}
        assert not any("RETRIEVAL_OPEN_CIRCUIT" in note for note in outcome.annotations)


class TestPerRunIsolationAndReadability:
    def test_the_same_container_isolates_two_runs(self) -> None:
        """⑤ 同一容器里 run A 打开不污染 run B；`snapshot` 可读。"""
        h = _harness(_timeout, _ncbi_ok)
        run_a = ID.generate().value
        for _ in range(2):
            execute_run_chain_capabilities(h.deps, _task(run_a), _spec())
        assert h.circuit.is_open(run_a, "europe_pmc")
        h.swap_epmc(_epmc_ok)
        task_b = _task()
        outcome = execute_run_chain_capabilities(h.deps, task_b, _spec())
        assert outcome.failure_message is None, outcome.failure_message
        assert not any("RETRIEVAL_OPEN_CIRCUIT" in note for note in outcome.annotations)
        assert h.circuit.snapshot(run_a) == {
            "europe_pmc": "OPEN",
            "ncbi_eutils": "CLOSED",
        }
        assert h.circuit.snapshot(task_b.run_id.value) == {"europe_pmc": "CLOSED"}

    def test_an_open_primary_without_failover_is_named(self) -> None:
        """边界：主源 OPEN 且无 failover 声明 ⇒ 零请求 + 点名 OPEN_CIRCUIT 的失败。"""
        h = _harness(_timeout, _ncbi_ok, threshold=1, failover=False)
        run_id = ID.generate().value
        first = execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert first.failure_message is not None
        assert h.circuit.is_open(run_id, "europe_pmc")
        calls: list[str] = []
        h.swap_epmc(_counting(calls))
        second = execute_run_chain_capabilities(h.deps, _task(run_id), _spec())
        assert calls == [], f"OPEN 的 provider 必须零请求：{calls}"
        assert second.failure_message is not None
        assert "RETRIEVAL_OPEN_CIRCUIT" in second.failure_message
