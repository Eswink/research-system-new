"""PostgreSQL composition helpers (M14).

Kept out of `services/api/composition.py` to honor the 300-line source
limit while remaining inside the allowed composition boundary (adapters
imports permitted only here and in composition root).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from adapters.relay.registry_credential_resolver import RegistryCredentialResolver
from adapters.sqlite.approval_store import SqliteApprovalStore
from adapters.sqlite.event_publisher import SqliteOutboxEventPublisher
from packages.application.run_orchestration.context import RunContext  # noqa: F401 (re-export)
from packages.application.run_orchestration.service import (
    OrchestrationDependencies,
    RunOrchestrationService,
)
from services.api.assembly import _endpoint_url_policy, _load_pricing, policy_bindings
from services.api.composition import ApiDeps
from services.api.demo import seed_declared_inputs
from services.api.memory_gate_support import pg_memory_gate
from services.api.prior_knowledge_support import prior_knowledge_builder
from services.api.retrieval_context_support import retrieval_context_builder
from services.api.review_material_support import review_material_builder
from services.api.review_outcome_support import review_outcome_builder
from services.api.runtime_support import build_agent_runtime, resolve_runtime_selection


@dataclass(frozen=True, slots=True)
class PostgresAssembly:
    """Postgres 路径装配所需依赖聚合（避免超参数阈值）。"""

    effective: Any
    connection: sqlite3.Connection
    endpoint_store: Any
    model_store: Any
    pg_conn: Any
    workflow: Any
    events: Any
    projection: Any
    ledger: Any
    budget: Any
    orchestration: RunOrchestrationService
    approvals_store: Any = None
    runs_store_pg: Any = None
    artifacts_pg: Any = None
    experiment_store: Any = None
    memory_store: Any = None
    eval_report_store: Any = None
    pricing_snapshot_store: Any = None
    worker_registry: Any = None
    review_findings_store: Any = None
    # GOAL-20261008-037 EC-01：研究程序的声明与推进决策（canonical）。
    program_store: Any = None
    hypothesis_store: Any = None
    gateway_override: Any = None
    credentials_override: Any = None
    preflight_override: Any = None
    telemetry: Any = None
    # PLAN-20260919-107（EC-01）：runtime 与 ApiDeps 共用的凭据/policy 面——同一个
    # `RegistryCredentialResolver` 实例必须两处共享（有状态：API 注册的 Key 只活在实例内存里）。
    runtime_inputs: Any = None
    #: GOAL-20261026-097：出厂检索 provider 实例（同一批同时给编排与预检健康探测）。
    tool_providers: Any = None
    #: GOAL-120 EC-01：会话工作区租约分配面（runtime / 编排 / 会话工具 / 预检共用）。
    session_workspaces: Any = None


@dataclass(frozen=True, slots=True)
class _PgRuntimeInputs:
    """PG 根里 runtime 装配与 ApiDeps 共享的输入（单实例，见 PostgresAssembly 注）。"""

    credentials: Any
    policy_bindings: dict[str, Any]
    selection: Any


def _pg_runtime_inputs(config: PgAssemblyConfig) -> _PgRuntimeInputs:
    """凭据解析面、policy 装载面与 runtime 选择只解析一次，两处复用（不各建一套）。"""
    return _PgRuntimeInputs(
        credentials=config.credentials_override or RegistryCredentialResolver(),
        policy_bindings=policy_bindings(),
        selection=resolve_runtime_selection(config.effective),
    )


def _pg_components(
    pg_dsn: str,
    connection: sqlite3.Connection,
    events_sink: Any,
    artifact_blob_dir: str | None = None,
) -> dict[str, Any]:
    """Instantiate PG connection + workflow + domain stores (helper, <50 lines)."""
    from adapters.postgres.approval_store import PostgresApprovalStore
    from adapters.postgres.artifact_store import PostgresArtifactStore
    from adapters.postgres.budget_ledger import PostgresBudgetLedger
    from adapters.postgres.db import connect as pg_connect
    from adapters.postgres.eval_report_store import PostgresEvalReportStore
    from adapters.postgres.evidence_ledger import PostgresEvidenceLedger
    from adapters.postgres.experiment_store import PostgresExperimentStore
    from adapters.postgres.hypothesis_store import PostgresHypothesisStore
    from adapters.postgres.memory_store import PostgresMemoryStore
    from adapters.postgres.pricing_snapshot_store import PostgresPricingSnapshotStore
    from adapters.postgres.program_store import PostgresProgramStore
    from adapters.postgres.review_finding_store import PostgresReviewFindingStore
    from adapters.postgres.run_projection import PostgresRunProjection
    from adapters.postgres.run_store import PostgresRunStore
    from adapters.postgres.worker_registry import PostgresWorkerRegistry
    from adapters.postgres.workflow_engine import PostgresWorkflowEngine
    from adapters.sqlite.project_store import SqliteProjectStore  # GOAL-089 EC-02

    pg_conn = pg_connect(pg_dsn)
    workflow: Any = PostgresWorkflowEngine(connection=pg_conn)
    events_sink = events_sink or SqliteOutboxEventPublisher(connection=connection)
    projection: Any = PostgresRunProjection(connection=pg_conn)
    projection.bind_events(events_sink)
    return {
        "pg_conn": pg_conn,
        "workflow": workflow,
        "events": events_sink,
        "projection": projection,
        "ledger": PostgresEvidenceLedger(connection=pg_conn),
        "budget": PostgresBudgetLedger(connection=pg_conn),
        "approvals": PostgresApprovalStore(connection=pg_conn),
        "runs_store": PostgresRunStore(connection=pg_conn),
        "artifacts": PostgresArtifactStore(connection=pg_conn, blob_dir=artifact_blob_dir),
        "experiment_store": PostgresExperimentStore(connection=pg_conn),
        "memory": PostgresMemoryStore(connection=pg_conn),
        "eval_store": PostgresEvalReportStore(connection=pg_conn),
        "pricing_store": PostgresPricingSnapshotStore(connection=pg_conn),
        "worker_registry": PostgresWorkerRegistry(connection=pg_conn),
        # GOAL-035 EC-01：验收门结论（写面=编排、读面=API，同一实例）
        "review_findings": PostgresReviewFindingStore(connection=pg_conn),
        # GOAL-037 EC-01：程序声明 + 推进决策（canonical）
        "program_store": PostgresProgramStore(connection=pg_conn),
        "hypothesis_store": PostgresHypothesisStore(connection=pg_conn),
        "project_store": SqliteProjectStore(connection=connection),  # GOAL-089 EC-02
    }


@dataclass(frozen=True, slots=True)
class PgAssemblyConfig:
    """Inputs for build_postgres_assembly (arg-count hygiene)."""

    effective: Any
    connection: sqlite3.Connection
    endpoint_store: Any
    model_store: Any
    pg_dsn: str
    ensure_schema: bool = True
    events_sink: Any = None
    gateway_override: Any = None
    credentials_override: Any = None
    preflight_override: Any = None
    telemetry: Any = None
    artifact_blob_dir: str | None = None


def _pg_allocator(effective: Any) -> Any:
    """会话租约分配面（GOAL-120 EC-01；与 SQLite 根同一份决策）。"""
    from services.api.workspace_wiring import session_workspace_allocator

    return session_workspace_allocator(effective)


def build_postgres_assembly(config: PgAssemblyConfig) -> PostgresAssembly:
    """Assemble PG stores + workflow + orchestration (composition root calls this)."""
    effective = config.effective
    connection = config.connection
    endpoint_store = config.endpoint_store
    model_store = config.model_store
    pg_dsn = config.pg_dsn
    if config.ensure_schema:
        from adapters.postgres.db import migrate as pg_migrate

        pg_migrate(pg_dsn)

    c = _pg_components(pg_dsn, connection, config.events_sink, config.artifact_blob_dir)
    seed_declared_inputs(c["artifacts"])  # GOAL-010 EC-02：声明输入必须在库（同 SQLite 根）。
    runtime_inputs = _pg_runtime_inputs(config)
    providers = retrieval_providers(
        artifacts=c["artifacts"], credentials=runtime_inputs.credentials
    )
    c["tool_providers"] = providers
    allocator = _pg_allocator(effective)
    orchestration = _build_pg_orchestration(c, config, runtime_inputs, providers, allocator)
    return PostgresAssembly(
        effective=effective,
        connection=connection,
        endpoint_store=endpoint_store,
        model_store=model_store,
        pg_conn=c["pg_conn"],
        workflow=c["workflow"],
        events=c["events"],
        projection=c["projection"],
        ledger=c["ledger"],
        budget=c["budget"],
        orchestration=orchestration,
        approvals_store=c["approvals"],
        runs_store_pg=c["runs_store"],
        artifacts_pg=c["artifacts"],
        experiment_store=c["experiment_store"],
        memory_store=c["memory"],
        eval_report_store=c["eval_store"],
        pricing_snapshot_store=c["pricing_store"],
        worker_registry=c["worker_registry"],
        review_findings_store=c["review_findings"],
        program_store=c["program_store"],
        hypothesis_store=c["hypothesis_store"],
        gateway_override=getattr(config, "gateway_override", None),
        credentials_override=getattr(config, "credentials_override", None),
        preflight_override=getattr(config, "preflight_override", None),
        runtime_inputs=runtime_inputs,
        tool_providers=providers,
        session_workspaces=allocator,
    )


from packages.application.run_orchestration.declared_consumption import (  # noqa: E402
    prior_conclusion_reader,
)
from services.api.executor_wiring import pg_executor_seams  # noqa: E402
from services.api.project_direction_support import project_direction_builder  # noqa: E402
from services.api.retrieval_wiring import retrieval_providers  # noqa: E402
from services.api.round_loop_wiring import configured_round_loops  # noqa: E402
from services.api.session_tool_support import session_tool_face  # noqa: E402


def _pg_runtime(
    c: dict[str, Any],
    config: PgAssemblyConfig,
    inputs: _PgRuntimeInputs,
    allocator: Any = None,
) -> Any:
    """PG 根的 runtime 装配（单列守 50 行函数门；与 SQLite 根只差 Port 实例）。"""
    providers = c.get("tool_providers")
    return build_agent_runtime(
        config.effective,
        selection=inputs.selection,
        credentials=inputs.credentials,
        policy_evaluator=inputs.policy_bindings["policy_evaluator"],
        budget_ledger=c["budget"],
        register_session_tools=session_tool_face(
            c["artifacts"],
            c["ledger"],
            inputs.policy_bindings.get("policy_evaluator"),
            c["budget"],
            c["experiment_store"],
            c["runs_store"],
            # GOAL-20261008-036 EC-02：`review.read` 的来源（与 ApiDeps 同一实例）。
            c["review_findings"],
            # GOAL-20261008-037 EC-03：`research_state.read` 的程序面来源。
            c["program_store"],
            # GOAL-20261009-042 EC-02：`memory.read` 的来源（与 ApiDeps 同一实例）。
            c["memory"],
            session_workspaces=allocator,
            extra_providers=providers if isinstance(providers, dict) else None,
            run_state_reader=getattr(c["workflow"], "run_state", None),
        ),
        telemetry=config.telemetry,  # GOAL-113 EC-07：会话终态只读读数落槽
        session_workspaces=allocator,
        # GOAL-20261215-126 EC-03：与 SQLite 根同一份价表来源（`_load_pricing()`）。
        pricing=_load_pricing(),
    )


def _pg_environment_reader() -> Any:
    """GOAL-20261220-131 EC-04：环境自检读口（与 SQLite 根同一份 adapter；零依赖）。"""
    from adapters.execution.environment_probe import read_environment

    return read_environment


def _build_pg_orchestration(
    c: dict[str, Any],
    config: PgAssemblyConfig,
    inputs: _PgRuntimeInputs,
    providers: dict[str, Any],
    allocator: Any = None,
) -> RunOrchestrationService:
    """PG 编排服务装配；与 ApiDeps 共享同一 approvals 实例（decide 读、执行循环写）。

    PLAN-20260919-107（EC-01）：runtime 不再在此硬编码——与 SQLite 根同侧，经
    选择面 `build_agent_runtime(...)` 装配；凭据/policy 面经 `inputs` 与 ApiDeps 共用
    （见 `PostgresAssembly.runtime_inputs`）。

    GOAL-20261004-029 EC-01(b)：**会话工具实现注册面**与 SQLite 根同侧（同一份
    `session_tool_support` 装配决策，只差 Port 实例）—— 收 GOAL-028 `W-1` 装配缺口。
    """
    return RunOrchestrationService(
        OrchestrationDependencies(
            runtime=_pg_runtime(c, config, inputs, allocator),
            workflow=c["workflow"],
            artifacts=c["artifacts"],
            events=c["events"],
            budget=c["budget"],
            ledger=c["ledger"],
            review_findings=c["review_findings"],
            hypothesis_store=c["hypothesis_store"],
            run_store=c["runs_store"],
            **pg_executor_seams(c, inputs, config, providers),
            # GOAL-20261008-038 EC-04：前序结论读取器（与 SQLite 根同侧，同一实现）。
            prior_conclusion=prior_conclusion_reader(c["runs_store"], c["review_findings"]),
            memory_gate=pg_memory_gate(c, inputs),  # EC-01：晋升 gate（同一 store 实例）
            retrieval_context=retrieval_context_builder(
                artifacts=c["artifacts"], ledger=c["ledger"]
            ),
            # GOAL-20261018-082 EC-01：前序知识 → 会话提示词（与检索同一求值点）。
            prior_knowledge=prior_knowledge_builder(memory_store=c["memory"]),
            # GOAL-20261020-091 EC-02：**被评对象** → 评审者提示词（与 SQLite 根同侧）。
            review_material=review_material_builder(c),
            # GOAL-20261022-093：上一轮评审结论 → 下一轮提示词（与 SQLite 根同侧）。
            review_outcome=review_outcome_builder(c),
            environment_reader=_pg_environment_reader(),
            project_direction=project_direction_builder(project_store=c["project_store"]),
            telemetry=config.telemetry,
            pricing=_load_pricing(),
            pricing_store=c["pricing_store"],
            approvals=c["approvals"],
            # GOAL-120 EC-01：会话租约分配面（runtime / 会话工具同一实例）。
            session_workspaces=allocator,
            round_loops=configured_round_loops(),  # GOAL-127 EC-04：与 SQLite 根同链。
        )
    )


def _pg_config_stores(connection: sqlite3.Connection) -> dict[str, Any]:
    """配置面 store（WP-B PLAN-040 / WP-A PLAN-041：SQLite 两组成同侧）。

    PLAN-064（GOAL-003 / EC-02）：ToolPack 供应链状态与 tool provider 注册表同侧
    ——PG 路径的配置面同样是 SQLite，写面语义不因后端切换而分叉。

    PLAN-066（GOAL-003 / EC-03）：调度定义同理；`schedule_registry` 由同一 store
    构建，守护线程与 HTTP 写面共用（trigger 才找得到执行体）。
    """
    from adapters.sqlite.agent_store import SqliteAgentStore
    from adapters.sqlite.catalog_override_store import SqliteCatalogOverrideStore
    from adapters.sqlite.library_store import SqliteLibraryStore
    from adapters.sqlite.notification_read_store import SqliteNotificationReadStore
    from adapters.sqlite.ops_store import SqliteOpsStore
    from adapters.sqlite.project_settings_store import SqliteProjectSettingsStore
    from adapters.sqlite.project_store import SqliteProjectStore  # GOAL-089 EC-02
    from adapters.sqlite.schedule_store import SqliteScheduleStore
    from adapters.sqlite.tool_pack_store import SqliteToolPackStore
    from adapters.sqlite.tool_provider_registry import SqliteToolProviderRegistry
    from services.api.schedule_support import build_registry

    schedule_store = SqliteScheduleStore(connection=connection)
    return {
        "agent_store": SqliteAgentStore(connection=connection),
        "catalog_overrides": SqliteCatalogOverrideStore(connection=connection),
        "project_settings_store": SqliteProjectSettingsStore(connection=connection),
        "project_store": SqliteProjectStore(connection=connection),
        "notification_reads": SqliteNotificationReadStore(connection=connection),
        "library_store": SqliteLibraryStore(connection=connection),
        "ops_store": SqliteOpsStore(connection=connection),
        "tool_provider_registry": SqliteToolProviderRegistry(connection=connection),
        "tool_pack_store": SqliteToolPackStore(connection=connection),  # EC-02 ToolPack 写面
        "schedule_store": schedule_store,  # EC-03 调度写面
        "schedule_registry": build_registry(schedule_store),
    }


def build_postgres_apideps(assembly: PostgresAssembly) -> ApiDeps:
    """PG assembly -> ApiDeps（composition root 装配点唯一）。

    PLAN-20260919-107：凭据/policy 面沿用 `assembly.runtime_inputs` 的**同一实例**。
    """
    from adapters.fakes.artifact_store import FakeArtifactStore

    credentials, bindings = _apideps_shared_faces(assembly)
    deps = ApiDeps(
        endpoint_store=assembly.endpoint_store,
        model_store=assembly.model_store,
        credentials=credentials,
        gateway=_pg_gateway(assembly),
        events=assembly.events,
        projection=assembly.projection,
        approvals=assembly.approvals_store or SqliteApprovalStore(connection=assembly.connection),
        runs=assembly.orchestration,
        workflow=assembly.workflow,
        artifacts=assembly.artifacts_pg or FakeArtifactStore(),
        experiment_store=assembly.experiment_store,
        ledger=assembly.ledger,
        budget=assembly.budget,
        review_findings=assembly.review_findings_store,
        program_store=assembly.program_store,
        memory=assembly.memory_store,
        preflight_override=assembly.preflight_override,
        tool_providers=assembly.tool_providers or {},
        session_workspaces=assembly.session_workspaces,
        telemetry=assembly.telemetry,
        eval_report_store=assembly.eval_report_store,
        pricing_snapshot_store=assembly.pricing_snapshot_store,
        worker_registry=assembly.worker_registry,
        **_pg_apideps_stores(assembly),
        **_pg_config_stores(assembly.connection),
        endpoint_url_policy=_endpoint_url_policy(assembly.effective),
        runtime_selection=assembly.runtime_inputs.selection
        if assembly.runtime_inputs is not None
        else None,
        protocol_draft_service=_build_pg_draft_service(assembly.pg_conn),
        **bindings,
        _connection=assembly.connection,
        _pg_connection=assembly.pg_conn,
    )
    deps.outbox_relay_enabled = True
    return deps


def _pg_gateway(assembly: PostgresAssembly) -> Any:
    """relay 网关（GOAL-20261215-126 EC-07：声明主机 = 本次请求 endpoint 的 base_url）。"""
    from adapters.relay.gateway import OpenAIChatGateway

    if assembly.gateway_override is not None:
        return assembly.gateway_override
    return OpenAIChatGateway(
        default_timeout_seconds=assembly.effective.endpoint_timeout_seconds,
        telemetry=assembly.telemetry,
        egress_policy=_endpoint_url_policy(assembly.effective),
    )


def _pg_apideps_stores(assembly: PostgresAssembly) -> dict[str, Any]:
    """PG ApiDeps 的 store 面（helper 控制 `build_postgres_apideps` 长度）。"""
    from adapters.sqlite.idempotency_store import SqliteIdempotencyStore
    from adapters.sqlite.run_store import SqliteRunStore

    return {
        "idempotency": SqliteIdempotencyStore(connection=assembly.connection),
        "runs_store": assembly.runs_store_pg or SqliteRunStore(connection=assembly.connection),
        "hypothesis_store": assembly.hypothesis_store,
    }


def _apideps_shared_faces(assembly: PostgresAssembly) -> tuple[Any, dict[str, Any]]:
    """ApiDeps 与 runtime 共用的凭据/policy 面（缺失时按既有口径各建一套）。

    `build_postgres_assembly` 总会填 `runtime_inputs`；这里保留回落是为了让
    手工构造 `PostgresAssembly` 的调用方（测试夹具）行为不变。
    """
    inputs = assembly.runtime_inputs
    if inputs is not None:
        return inputs.credentials, inputs.policy_bindings
    from adapters.relay.registry_credential_resolver import RegistryCredentialResolver

    credentials = assembly.credentials_override or RegistryCredentialResolver()
    return credentials, policy_bindings()


def _build_pg_draft_service(pg_conn: Any) -> Any:
    """构建协议草稿服务（PostgreSQL 生产路径；同一 Port/服务契约）。"""
    from adapters.contracts.protocol_text_loader import load_protocol_from_text
    from adapters.postgres.protocol_draft_store import PgProtocolDraftStore
    from packages.application.protocol_authoring.service import DraftService
    from services.api.routers.protocol_drafts import default_templates

    store = PgProtocolDraftStore(connection=pg_conn)
    return DraftService(store, default_templates(), text_loader=load_protocol_from_text)
