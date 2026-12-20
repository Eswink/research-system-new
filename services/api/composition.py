"""Control Plane API composition root。

仅本模块装配具体 adapter（services/api → packages/application → packages/domain；具体实现只由
此处注入，routers 只消费 Port）。SQLite 配置存储与 outbox 共享连接；凭据永不落盘。M14:
`database_url` 为 postgresql 时自动选 Postgres 引擎。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from adapters.relay.gateway import OpenAIChatGateway
from adapters.relay.registry_credential_resolver import RegistryCredentialResolver
from adapters.sqlite.approval_store import SqliteApprovalStore
from adapters.sqlite.artifact_store import SqliteArtifactStore
from adapters.sqlite.budget_ledger import SqliteBudgetLedger
from adapters.sqlite.endpoint_store import SqliteEndpointStore
from adapters.sqlite.eval_report_store import SqliteEvalReportStore
from adapters.sqlite.event_publisher import SqliteOutboxEventPublisher
from adapters.sqlite.evidence_ledger import SqliteEvidenceLedger
from adapters.sqlite.experiment_store import SqliteExperimentStore
from adapters.sqlite.hypothesis_store import SqliteHypothesisStore
from adapters.sqlite.idempotency_store import SqliteIdempotencyStore
from adapters.sqlite.memory_store import SqliteMemoryStore
from adapters.sqlite.model_store import SqliteModelStore
from adapters.sqlite.pricing_snapshot_store import SqlitePricingSnapshotStore
from adapters.sqlite.program_store import SqliteProgramStore
from adapters.sqlite.project_store import SqliteProjectStore
from adapters.sqlite.review_finding_store import SqliteReviewFindingStore
from adapters.sqlite.run_store import SqliteRunStore
from adapters.sqlite.workflow_engine import SqliteWorkflowEngine
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy
from packages.application.ports import (
    AgentStore,
    ApprovalStore,
    CatalogOverrideStore,
    LibraryStore,
    ProjectSettingsStore,
    ProjectStore,
    RunStore,
    WorkflowEngine,
)
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.budget_ledger import BudgetLedger
from packages.application.ports.credential_resolver import CredentialResolver
from packages.application.ports.endpoint_store import EndpointStore
from packages.application.ports.event_publisher import EventPublisher
from packages.application.ports.evidence_ledger import EvidenceLedger
from packages.application.ports.model_gateway import ModelGateway
from packages.application.ports.model_store import ModelStore
from packages.application.ports.nudge_sink import NudgeSink, NullNudgeSink
from packages.application.ports.ops_store import OpsStore
from packages.application.ports.policy_evaluator import PolicyEvaluator
from packages.application.ports.resource_catalog import PreflightContext
from packages.application.ports.run_projection import RunProjection
from packages.application.ports.schedule_store import ScheduleStore
from packages.application.ports.telemetry_sink import NullTelemetrySink, TelemetrySink
from packages.application.ports.tool_pack_store import ToolPackStore
from packages.application.ports.tool_provider_registry import ToolProviderRegistry
from packages.application.ports.worker_registry import WorkerRegistry
from packages.application.ports.workspace_snapshot import WorkspaceSnapshotReader
from packages.application.run_orchestration.context import RunContext
from packages.application.run_orchestration.declared_consumption import prior_conclusion_reader
from packages.application.run_orchestration.service import (
    OrchestrationDependencies,
    RunOrchestrationService,
)
from packages.domain.policy import PolicyDefinition
from packages.domain.run import ResearchRun
from services.api.assembly import (
    _endpoint_url_policy,
    _is_postgres_dsn,
    _load_pricing,
    _open_sqlite,
    build_sqlite_draft_service,
    policy_bindings,
    sqlite_artifact_blob_dir,
)
from services.api.config_store_parts import config_store_parts
from services.api.demo import _default_events, seed_declared_inputs
from services.api.executor_wiring import sqlite_executor_seams
from services.api.idempotency import IdempotencyStore
from services.api.memory_gate_support import sqlite_memory_gate
from services.api.prior_knowledge_support import prior_knowledge_builder
from services.api.project_direction_support import project_direction_builder
from services.api.retrieval_context_support import retrieval_context_builder
from services.api.retrieval_wiring import retrieval_providers
from services.api.review_material_support import review_material_builder
from services.api.review_outcome_support import review_outcome_builder
from services.api.round_loop_wiring import configured_round_loops
from services.api.runtime_support import (
    RuntimeSelection,
    build_agent_runtime,
    resolve_runtime_selection,
)
from services.api.session_tool_support import sqlite_session_tools
from services.api.settings import ApiSettings
from services.api.telemetry import build_api_telemetry, exporter_config_digest


@dataclass
class ApiDeps:
    """控制面依赖聚合（Port 面；由 composition root 注入具体实现）。"""

    endpoint_store: EndpointStore
    model_store: ModelStore
    credentials: CredentialResolver
    gateway: ModelGateway
    idempotency: IdempotencyStore
    events: EventPublisher = field(default_factory=_default_events)
    projection: RunProjection | None = field(default=None, repr=False)
    ledger: EvidenceLedger | None = field(default=None, repr=False)
    budget: BudgetLedger | None = field(default=None, repr=False)
    runs: RunOrchestrationService | None = None
    workflow: WorkflowEngine | None = field(default=None, repr=False)
    run_registry: dict[str, ResearchRun] = field(default_factory=dict)
    runs_store: RunStore | None = field(default=None, repr=False)
    run_contexts: dict[str, RunContext] = field(default_factory=dict)
    artifacts: ArtifactStore | None = field(default=None, repr=False)
    agent_store: AgentStore | None = field(default=None, repr=False)
    # WP-B（PLAN-040）：Role/TeamTemplate 覆盖（未配置 ⇒ 无 overrides、custom POST 诚实 503）。
    catalog_overrides: CatalogOverrideStore | None = field(default=None, repr=False)
    project_settings_store: ProjectSettingsStore | None = field(default=None, repr=False)
    # WP-A（PLAN-041）：项目注册表（单用户；SQLite 配置面，两组成同侧）。
    project_store: ProjectStore | None = field(default=None, repr=False)
    approvals: ApprovalStore | None = field(default=None, repr=False)
    memory: Any | None = field(default=None, repr=False)
    # WP-E（PLAN-037）：ExperimentStore（PG canonical state；PLAN-040 WP-A 起 SQLite 开发路径
    # 同 Port 实现，消灭 dev 路径诚实 503）。
    experiment_store: Any | None = field(default=None, repr=False)
    notification_reads: Any | None = field(default=None, repr=False)  # WP-G：通知已读 view-state
    # WP-A（PLAN-044）：库目录（prompts/datasets/notebooks；配置面，两组成同侧）。
    library_store: LibraryStore | None = field(default=None, repr=False)
    # WP-D：provider_id → ToolProvider port 实例注册表（生产未注册时空 dict，
    # build_provider_health 对非 NATIVE provider 诚实返回 UNKNOWN）。
    tool_providers: Mapping[str, Any] = field(default_factory=dict, repr=False)
    # GOAL-120 EC-01：会话工作区租约分配面（None = 该装配不提供租约面 ⇒ 写/执行工具
    # 点名拒绝；两个产品组合根总是注入）。预检的「已实现会话工具」集合也读它。
    session_workspaces: Any | None = field(default=None, repr=False)
    preflight_override: PreflightContext | None = field(default=None, repr=False)
    endpoint_url_policy: EndpointUrlPolicy | None = field(default=None, repr=False)
    # PLAN-20260919-107（EC-01）：runtime 选择结果（选择面解析一次，两组合根同侧）。
    # None = 该装配未经过选择面（历史上没有这个面）；读面按「未声明」处理。
    runtime_selection: RuntimeSelection | None = field(default=None, repr=False)
    telemetry: TelemetrySink = field(default_factory=NullTelemetrySink, repr=False)
    exporter_config_digest: str | None = field(default=None, repr=False)
    eval_report_store: Any | None = field(default=None, repr=False)
    pricing_snapshot_store: Any | None = field(default=None, repr=False)
    pricing: Any | None = field(default=None, repr=False)
    worker_registry: WorkerRegistry | None = field(default=None, repr=False)
    protocol_draft_service: Any | None = field(default=None, repr=False)
    # WP-B（PLAN-049）：policy 面（examples/config/policy.yaml）与控制面求值器。两组成同侧装配；
    # 加载失败/缺文件时保持 None（调用方须按诚实缺口处理，不得假装存在默认策略）。
    policy: PolicyDefinition | None = field(default=None, repr=False)
    policy_evaluator: PolicyEvaluator | None = field(default=None, repr=False)
    # PLAN-059（EC-04）：ops 写面 store（告警规则 CRUD + 事故处置）。两组成同侧；
    # 缺失时 ops 读面 rules_available/workflow_available=False + 原因，写面诚实 503。
    ops_store: OpsStore | None = field(default=None, repr=False)
    # PLAN-060（EC-05）：tool provider 注册表（注册/更新/批准/吊销/健康复核）。
    # 两组成同侧；缺失时写面 503，读面目录只反映 examples 契约。
    tool_provider_registry: ToolProviderRegistry | None = field(default=None, repr=False)
    # PLAN-064（GOAL-003 / EC-02）：ToolPack 供应链状态（install/approve-update/revoke）。
    # 两组成同侧；缺失时 `/tool-packs` 读面给不可用原因、写面诚实 503。
    tool_pack_store: ToolPackStore | None = field(default=None, repr=False)
    # PLAN-066（GOAL-003 / EC-03）：调度定义（可写配置）与读/写共用 registry。
    # 两组成同侧；缺失时 `/ops/schedules` 回落静态事实、写面诚实 503。
    schedule_store: ScheduleStore | None = field(default=None, repr=False)
    schedule_registry: Any | None = field(default=None, repr=False)
    # PLAN-058：工作区快照只读读取器（仅 `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT`
    # 显式配置时构建；None → 快照端点诚实 503，不猜默认路径、不冒充空树）。
    workspace_snapshots: WorkspaceSnapshotReader | None = field(default=None, repr=False)
    # GOAL-20261008-035 EC-01：验收门求值结论的读面（写面在编排侧，同一实例）。
    review_findings: Any | None = field(default=None, repr=False)
    # GOAL-20261008-037 EC-01：研究程序的声明与推进决策（canonical；两组成同侧）。
    program_store: Any | None = field(default=None, repr=False)
    # GOAL-20261220-131 EC-03：假设集（HypothesisStore；只读面 + 选择门读它；缺省读取 503 点名）。
    hypothesis_store: Any | None = field(default=None, repr=False)
    # GOAL-20261012-059 EC-03：**超期信号的出口**（进程内 seam，与 `telemetry` 同形）。
    # 缺省 `NullNudgeSink` ⇒ 未注入时静默（既有行为逐字不变）；**不**做真实外发。
    nudges: NudgeSink = field(default_factory=NullNudgeSink, repr=False)
    outbox_relay_enabled: bool = False
    _connection: sqlite3.Connection | None = field(default=None, repr=False)
    _pg_connection: Any | None = field(default=None, repr=False)

    def close(self) -> None:
        """关闭自持连接（app shutdown 钩子；注入连接不关闭）。

        每线程连接池（GOAL-004 cycle 5）要关**全部**线程的连接：`close()` 只关本线程
        那条，shutdown 时其余线程的连接会留在登记表里。
        """
        if self._connection is not None:
            close_all = getattr(self._connection, "close_all", None)
            if callable(close_all):
                close_all()
            else:
                self._connection.close()
        if self._pg_connection is not None:
            try:
                self._pg_connection.close()
            except Exception:
                pass


@dataclass(frozen=True, slots=True)
class _ControlFaces:
    """控制面装配的共享输入面（settings + 有状态凭据面 + policy 求值面）。

    PLAN-20260919-107（EC-01）：三件必须**同一实例**贯穿 runtime 装配与 ApiDeps。"""

    settings: ApiSettings
    credentials: RegistryCredentialResolver
    policy_evaluator: PolicyEvaluator | None
    #: 已解析的 runtime 选择（装配与读面披露共用同一对象）。
    selection: RuntimeSelection


@dataclass(frozen=True, slots=True)
class _SqliteStoreParts:
    """SQLite 共享连接的 Port 面（编排另经 `_sqlite_orchestration`）。"""

    events: SqliteOutboxEventPublisher
    workflow: SqliteWorkflowEngine
    projection: RunProjection
    ledger: EvidenceLedger
    budget: BudgetLedger
    pricing: Any
    pricing_store: SqlitePricingSnapshotStore
    artifacts: Any
    approvals: Any
    experiment_store: Any  # GOAL-029：experiment(.plan).read 的来源
    runs_store: Any  # GOAL-030：run.read 的来源（与 ApiDeps.runs_store 同一实例）
    review_findings: Any  # GOAL-035：验收门结论的写面与读面同一实例
    program_store: Any  # GOAL-037：研究程序声明 + 推进决策（canonical）
    hypothesis_store: Any  # GOAL-131 EC-03：假设集（选择门 / 读面）
    memory_store: Any  # GOAL-042：`memory.read` 的来源（与 ApiDeps.memory 同一实例）
    project_store: Any  # GOAL-089：方向提示词的来源（与 ApiDeps 同一实例）
    #: GOAL-097：出厂检索实例（只给运行链执行面；预检探测面仍为空）。
    tool_providers: dict[str, Any] = field(default_factory=dict)


def _sqlite_store_parts(  # noqa: PLR0913 - 装配面：四件输入
    connection: sqlite3.Connection,
    telemetry: TelemetrySink,
    blob_dir: str,
    lease_ttl_seconds: int = 300,
) -> _SqliteStoreParts:
    """SQLite 共享连接的 store 部分（helper 控长度；实例**共享**给编排与会话工具）。"""
    events = SqliteOutboxEventPublisher(connection=connection)
    workflow = SqliteWorkflowEngine(
        connection=connection, telemetry=telemetry, lease_ttl_seconds=lease_ttl_seconds
    )
    from adapters.sqlite.run_projection import SqliteRunProjection

    projection = SqliteRunProjection(connection, events)
    ledger = SqliteEvidenceLedger(connection=connection)
    budget = SqliteBudgetLedger(connection=connection)
    pricing, pricing_store = _load_pricing(), SqlitePricingSnapshotStore(connection=connection)
    artifacts = SqliteArtifactStore(connection=connection, blob_dir=blob_dir)  # WP-A
    approvals = SqliteApprovalStore(connection=connection)  # WP-H：与 decide/GET 同一实例
    return _SqliteStoreParts(
        events=events,
        workflow=workflow,
        projection=projection,
        ledger=ledger,
        budget=budget,
        pricing=pricing,
        pricing_store=pricing_store,
        artifacts=artifacts,
        approvals=approvals,
        experiment_store=SqliteExperimentStore(connection=connection),
        runs_store=SqliteRunStore(connection=connection),
        review_findings=SqliteReviewFindingStore(connection=connection),
        program_store=SqliteProgramStore(connection=connection),
        hypothesis_store=SqliteHypothesisStore(connection=connection),
        memory_store=SqliteMemoryStore(connection=connection),
        project_store=SqliteProjectStore(connection=connection),
        tool_providers=retrieval_providers(artifacts=artifacts, credentials=None),
    )


def _environment_reader() -> Any:
    """GOAL-20261220-131 EC-04：环境自检读口（adapter `read_environment`；零依赖）。"""
    from adapters.execution.environment_probe import read_environment

    return read_environment


def _sqlite_orchestration(
    faces: _ControlFaces, ports: _SqliteStoreParts, telemetry: TelemetrySink, allocator: Any = None
) -> RunOrchestrationService:
    """编排服务装配：runtime 经选择面（EC-01），其余 Port 显式注入。

    PLAN-107 / GOAL-029：runtime 经 `build_agent_runtime(...)`；GOAL-097：三道缝由
    `sqlite_executor_seams` 给。GOAL-113 EC-07：会话终态读数落同一 sink。
    GOAL-120 EC-01：会话租约分配面同时交给 runtime / 编排 / 会话工具注册面。"""
    runtime = build_agent_runtime(
        faces.settings,
        selection=faces.selection,
        credentials=faces.credentials,
        policy_evaluator=faces.policy_evaluator,
        budget_ledger=ports.budget,
        register_session_tools=sqlite_session_tools(faces, ports, allocator=allocator),
        telemetry=telemetry,
        session_workspaces=allocator,
        # GOAL-20261215-126 EC-03：会话 LLM 的 token 费率来自同一张配置价表（投影同源去重）。
        pricing=ports.pricing,
    )
    return RunOrchestrationService(
        OrchestrationDependencies(
            runtime=runtime,
            workflow=ports.workflow,
            artifacts=ports.artifacts,
            events=ports.events,
            budget=ports.budget,
            ledger=ports.ledger,
            review_findings=ports.review_findings,
            hypothesis_store=ports.hypothesis_store,
            run_store=ports.runs_store,
            **sqlite_executor_seams(faces, ports, dict(ports.tool_providers)),
            prior_conclusion=prior_conclusion_reader(ports.runs_store, ports.review_findings),
            memory_gate=sqlite_memory_gate(faces, ports),  # EC-01：晋升 gate（同一 store 实例）
            retrieval_context=retrieval_context_builder(
                artifacts=ports.artifacts, ledger=ports.ledger
            ),
            prior_knowledge=prior_knowledge_builder(memory_store=ports.memory_store),
            environment_reader=_environment_reader(),
            review_material=review_material_builder(ports),  # 被评对象（只挂 REVIEWER）
            review_outcome=review_outcome_builder(ports),  # GOAL-093：判词 → 下一轮
            project_direction=project_direction_builder(project_store=ports.project_store),
            telemetry=telemetry,
            pricing=ports.pricing,
            pricing_store=ports.pricing_store,
            approvals=ports.approvals,
            session_workspaces=allocator,
            # GOAL-20261215-127 EC-04：配置面声明的 RoundLoop（项目/配置，不由代码硬编码）；
            # 本 run 只消费 protocol_id 匹配的那几条（`runner_wiring._loops_for`）。
            round_loops=configured_round_loops(),
        )
    )


def _assemble_sqlite(
    effective: ApiSettings,
    connection: sqlite3.Connection,
    endpoint_store: EndpointStore,
    model_store: ModelStore,
    telemetry: TelemetrySink,
) -> ApiDeps:
    bindings = policy_bindings()
    credentials = RegistryCredentialResolver()
    parts = _sqlite_store_parts(
        connection,
        telemetry,
        sqlite_artifact_blob_dir(effective),
        effective.workflow_lease_ttl_seconds,
    )
    seed_declared_inputs(parts.artifacts)  # GOAL-010 EC-02：声明输入必须真的在库里
    return _sqlite_apideps(
        effective,
        connection,
        endpoint_store,
        model_store,
        telemetry,
        _ControlFaces(
            settings=effective,
            credentials=credentials,
            policy_evaluator=bindings["policy_evaluator"],
            selection=resolve_runtime_selection(effective),
        ),
        parts,
        bindings,
    )


def _sqlite_apideps(  # noqa: PLR0913 - composition root 装配参数
    effective: ApiSettings,
    connection: sqlite3.Connection,
    endpoint_store: EndpointStore,
    model_store: ModelStore,
    telemetry: TelemetrySink,
    faces: _ControlFaces,
    parts: _SqliteStoreParts,
    bindings: dict[str, Any],
) -> ApiDeps:
    """ApiDeps 构造（helper 控制 `_assemble_sqlite` 长度）。"""
    from services.api.workspace_wiring import session_workspace_allocator

    allocator = session_workspace_allocator(effective)
    return ApiDeps(
        endpoint_store=endpoint_store,
        model_store=model_store,
        credentials=faces.credentials,
        eval_report_store=SqliteEvalReportStore(connection=connection),
        pricing_snapshot_store=parts.pricing_store,
        pricing=parts.pricing,
        gateway=OpenAIChatGateway(
            default_timeout_seconds=effective.endpoint_timeout_seconds,
            telemetry=telemetry,
            # GOAL-20261215-126 EC-07：relay 的声明主机 = 本次请求 endpoint 的 base_url。
            egress_policy=_endpoint_url_policy(effective),
        ),
        idempotency=SqliteIdempotencyStore(connection=connection),
        events=parts.events,
        projection=parts.projection,
        approvals=parts.approvals,
        runs=_sqlite_orchestration(faces, parts, telemetry, allocator),
        workflow=parts.workflow,
        runs_store=parts.runs_store,
        artifacts=parts.artifacts,
        ledger=parts.ledger,
        review_findings=parts.review_findings,
        program_store=parts.program_store,
        hypothesis_store=parts.hypothesis_store,
        budget=parts.budget,
        **config_store_parts(connection),
        protocol_draft_service=build_sqlite_draft_service(connection),
        endpoint_url_policy=_endpoint_url_policy(effective),
        runtime_selection=faces.selection,
        session_workspaces=allocator,
        telemetry=telemetry,
        **bindings,
        _connection=connection,
    )


def assemble(settings: ApiSettings | None = None) -> ApiDeps:
    """装配控制面（SQLite 配置 + 可选 Postgres workflow；M14 见 `effective_database_url`）。"""
    from services.api.workspace_wiring import snapshot_reader

    effective = settings if settings is not None else ApiSettings.from_env()
    pg_dsn = effective.effective_database_url()
    use_pg = _is_postgres_dsn(pg_dsn)
    connection = _open_sqlite(effective.db_path)
    endpoint_store = SqliteEndpointStore(connection=connection)
    model_store = SqliteModelStore(connection=connection)
    telemetry = build_api_telemetry(effective)
    if use_pg:
        assert pg_dsn is not None
        from services.api.pg_assembly import assemble_postgres_deps

        deps = assemble_postgres_deps(
            effective, connection, endpoint_store, model_store, pg_dsn, telemetry
        )
    else:
        deps = _assemble_sqlite(effective, connection, endpoint_store, model_store, telemetry)
    deps.pricing = _load_pricing()
    deps.exporter_config_digest = exporter_config_digest(effective)
    deps.workspace_snapshots = snapshot_reader(effective)
    return deps
