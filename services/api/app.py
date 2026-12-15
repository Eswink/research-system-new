"""Control Plane API 应用工厂（inbound entry adapter）。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import Depends, FastAPI

from services.api.composition import ApiDeps, assemble
from services.api.errors import register_error_handlers
from services.api.experiment_queue import ExperimentQueueDispatcher
from services.api.lease_recovery import LeaseRecoveryScheduler
from services.api.middleware import (
    IdempotencyMiddleware,
    PrincipalAuthMiddleware,
    auth_disabled_warning,
    control_plane_auth_from_env,
)
from services.api.program_advance_scheduler import ProgramAdvanceScheduler
from services.api.query_param_guard import reject_unknown_query_params
from services.api.routers import (
    approvals,
    artifacts,
    budget_forecast,
    deliverable,
    experiment_queue,
    experiments,
    inspection,
    library,
    lineage,
    llm_endpoints,
    memory,
    memory_conflicts,
    models,
    notifications,
    operations,
    ops_control,
    ops_schedules,
    ops_view,
    policy,
    programs,
    project_cost_forecast,
    projects,
    protocol_drafts,
    run_events,
    runs,
    tasks,
    team_custom,
    team_protocol,
    tool_packs,
    tool_providers,
    tool_registrations,
    workspace_snapshots,
)
from services.api.run_queue import RunQueueDispatcher
from services.api.run_resume import rebuild_and_resume
from services.api.scheduler import (
    OutboxRelayScheduler,
    RetentionScheduler,
    RetryDispatchDeps,
    RetryDispatchScheduler,
    WorkerReaperScheduler,
)
from services.api.settings import ApiSettings

_log = logging.getLogger(__name__)


def _install_write_face_auth(app: FastAPI) -> None:
    """写面认证（GOAL-019 EC-02）：注册在 `IdempotencyMiddleware` **之后**。

    Starlette 1.6 的 `build_middleware_stack` **逆序**包裹 `user_middleware` ⇒
    后注册者在**外层**先执行 ⇒ 未认证的写请求**不**消耗 `Idempotency-Key` 槽位、
    **不**写响应缓存。配置在装配期快照（不随进程内环境变化）。
    """
    config = control_plane_auth_from_env()
    app.state.control_plane_auth = config
    app.add_middleware(PrincipalAuthMiddleware, config=config)


def _register_health_route(app: FastAPI, deps: ApiDeps, version: str) -> None:
    """WP-A（PLAN-040）：`GET /health` 组成摘要（无秘密、无内容采样）。

    composition: canonical state 落点（postgres=PG 组成 / sqlite=开发组成）；
    pricing_degraded: 定价表加载降级可见（M15 可观测原则：配置损坏不得零信号）。
    """

    @app.get("/health", tags=["health"], include_in_schema=True)
    async def health() -> dict[str, str | bool]:
        from services.api.assembly import last_pricing_error

        return {
            "status": "ok",
            "version": version,
            "composition": "postgres" if getattr(deps, "_pg_connection", None) else "sqlite",
            "pricing_degraded": last_pricing_error() is not None,
        }


def _schedule_control(deps: ApiDeps) -> Any:
    """调度读/写面共用的 registry（EC-03）。

    未装配（没有 schedule store）→ None：守护线程退化为原来的固定 interval 行为，
    写面诚实 503——两条路径都不会"假装有调度面"。
    """
    return getattr(deps, "schedule_registry", None)


def _start_lease_scheduler(deps: ApiDeps) -> LeaseRecoveryScheduler | None:
    try:
        workflow = deps.runs._deps.workflow  # type: ignore[union-attr]
        sched = LeaseRecoveryScheduler(
            workflow,
            interval_seconds=30.0,
            telemetry=getattr(deps, "telemetry", None),
            control=_schedule_control(deps),
        )
        sched.start()
        return sched
    except Exception:
        return None


def _start_outbox_scheduler(deps: ApiDeps) -> "OutboxRelayScheduler | None":
    try:
        if not getattr(deps, "outbox_relay_enabled", False):
            return None

        sched = OutboxRelayScheduler(
            deps.runs._deps.workflow,  # type: ignore[union-attr]
            deps.events,
            interval_seconds=5.0,
            telemetry=getattr(deps, "telemetry", None),
            control=_schedule_control(deps),
        )
        sched.start()
        return sched
    except Exception:
        return None


def _start_retention_scheduler(deps: ApiDeps) -> "RetentionScheduler | None":
    if deps.artifacts is None:
        return None
    try:
        sched = RetentionScheduler(
            deps.artifacts, interval_seconds=3600.0, control=_schedule_control(deps)
        )
        sched.start()
        return sched
    except Exception:
        return None


def _start_worker_reaper(deps: ApiDeps) -> "WorkerReaperScheduler | None":
    """M16 re-audit F-3: LOST detection must run in the production Control Plane.

    Gated on `deps.worker_registry`（PLAN-040 WP-A 起两条组成都提供：PG 与
    SQLite 开发路径）；the reaper flips heartbeat-expired workers to LOST from
    server time — it does not release leases (that stays
    `recover_expired_leases`, single authority).
    """
    registry = getattr(deps, "worker_registry", None)
    if registry is None:
        return None
    try:
        sched = WorkerReaperScheduler(
            registry,
            stale_threshold_seconds=30.0,
            interval_seconds=15.0,
            telemetry=getattr(deps, "telemetry", None),
            control=_schedule_control(deps),
        )
        sched.start()
        return sched
    except Exception:
        return None


def _start_experiment_queue(deps: ApiDeps) -> "ExperimentQueueDispatcher | None":
    """G14: the queue needs a consumer — the dispatcher is that consumer.

    Gated on an experiment store (both compositions provide one) and on the run
    orchestration service (dispatch reuses the `POST /runs` assembly). It claims
    due entries atomically, starts runs and records the outcome back on the entry.
    """
    if getattr(deps, "experiment_store", None) is None or deps.runs is None:
        return None
    try:
        dispatcher = ExperimentQueueDispatcher(
            deps,
            interval_seconds=15.0,
            claim_ttl_seconds=300.0,
        )
        dispatcher.start()
        return dispatcher
    except Exception:
        return None


def _start_retry_dispatch(deps: ApiDeps) -> "RetryDispatchScheduler | None":
    """GOAL-003 cycle 19: 重排到期的停车 run 由本进程的守护线程自动续跑。

    Gated on the run store (需要按 canonical run 状态扫 PAUSED)——没有 store 就没有
    "哪些 run 在停车"的事实，宁可不启（不假装有派发方）。

    cycle 20：本进程没有续跑上下文（重启后）时，守护线程按 run 记下的装配来源**重建**
    上下文再续跑（与 `POST /runs/{id}/resume` 同一条重建链，不建第二套）。
    """
    store = getattr(deps, "runs_store", None)
    if deps.runs is None or store is None:
        return None

    def _rebuild(run: Any) -> Any:
        return rebuild_and_resume(deps, run)

    try:
        sched = RetryDispatchScheduler(
            RetryDispatchDeps(
                runs=deps.runs,
                runs_store=store,
                workflow=deps.runs._deps.workflow,
                rebuild=_rebuild,
            ),
            interval_seconds=15.0,
            telemetry=getattr(deps, "telemetry", None),
            control=_schedule_control(deps),
        )
        sched.start()
        return sched
    except Exception:
        return None


def _start_program_advance(deps: ApiDeps) -> "ProgramAdvanceScheduler | None":
    """GOAL-20261019-089 EC-03：**周期推进研究程序**（与 `POST /programs/{id}/advance` 同一条链）。

    Gated on the program store（没有它就没有「有哪些程序」的事实 ⇒ 不启执行体；
    读面因此如实给出 `executor_attached=false`）。

    **为什么**：`advance_program` 早就有、程序域也齐备，但唯一入口是人工点一次 ——
    程序在第 N 轮终态后就停在那里。本守护线程让「进入第 N+1 轮」成为**无人工**的事，
    而闸门语义（停在哪、为什么停）仍由既有判定原样给出。
    """
    if getattr(deps, "program_store", None) is None:
        return None
    try:
        sched = ProgramAdvanceScheduler(
            deps,
            interval_seconds=30.0,
            telemetry=getattr(deps, "telemetry", None),
            control=_schedule_control(deps),
        )
        sched.start()
        return sched
    except Exception:
        return None


def _start_run_queue(deps: ApiDeps) -> "RunQueueDispatcher | None":
    """GOAL-20261215-127 EC-09：异步 run 队列的消费者。

    Gated on the run store and the orchestration service (dispatch reuses
    `execution_inputs` / `run_from_execution`, the same assembly chain as the
    synchronous POST). Without them there is nothing to claim or start.
    """
    if getattr(deps, "runs_store", None) is None or deps.runs is None:
        return None
    try:
        dispatcher = RunQueueDispatcher(
            deps,
            interval_seconds=15.0,
            telemetry=getattr(deps, "telemetry", None),
            control=_schedule_control(deps),
        )
        dispatcher.start()
        return dispatcher
    except Exception:
        return None


def _stop_schedulers(*schedulers: Any) -> None:
    """Reverse-order daemon shutdown; a failing stop must not block the rest."""
    for sched in schedulers:
        if sched is None:
            continue
        try:
            sched.stop()
        except Exception:
            pass


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Start/stop schedulers if workflow available (WP-E: lease recovery + PG outbox relay).

    M15: shutdown 时有界 flush/停 telemetry provider(FailSafe 吞错,不阻断停机)。
    M16 re-audit F-3: the worker reaper daemon joins the production lifecycle.
    GOAL-003 cycle 19: the retry-dispatch daemon joins it too（停车中的 run 需要
    一个派发方，否则声明的重排只能等人工）。
    GOAL-019 EC-02：控制面写面认证在**启动时**自报状态——认证关闭时打印**显式警告**
    （文案明确说「无认证，任何人可写」，见 `auth_disabled_warning`）；认证开启时不打印
    该警告（也不回显 token）。
    """
    auth = getattr(app.state, "control_plane_auth", None)
    if auth is not None and not auth.enabled:
        _log.warning("%s", auth_disabled_warning())
    deps: ApiDeps | None = getattr(app.state, "deps", None)
    lease_sched: LeaseRecoveryScheduler | None = None
    outbox_sched: OutboxRelayScheduler | None = None
    retention_sched: RetentionScheduler | None = None
    reaper_sched: WorkerReaperScheduler | None = None
    dispatch_sched: RetryDispatchScheduler | None = None
    queue_dispatcher: ExperimentQueueDispatcher | None = None
    run_queue_dispatcher: RunQueueDispatcher | None = None
    program_advance: ProgramAdvanceScheduler | None = None
    telemetry = getattr(deps, "telemetry", None) if deps is not None else None
    if deps is not None and deps.runs is not None:
        lease_sched = _start_lease_scheduler(deps)
        outbox_sched = _start_outbox_scheduler(deps)
        retention_sched = _start_retention_scheduler(deps)
        reaper_sched = _start_worker_reaper(deps)
        dispatch_sched = _start_retry_dispatch(deps)
    if deps is not None:
        queue_dispatcher = _start_experiment_queue(deps)
        # GOAL-20261215-127 EC-09：异步 run 队列的认领消费者。
        run_queue_dispatcher = _start_run_queue(deps)
        # GOAL-20261019-089 EC-03：程序的**周期**推进（与手动端点同一条装配链）。
        program_advance = _start_program_advance(deps)
    yield
    _stop_schedulers(
        reaper_sched,
        retention_sched,
        outbox_sched,
        queue_dispatcher,
        run_queue_dispatcher,
        program_advance,
        dispatch_sched,
        lease_sched,
    )
    if telemetry is not None:
        shutdown = getattr(telemetry, "shutdown", None)
        if callable(shutdown):
            try:
                shutdown()
            except Exception:
                pass


def create_app(deps: ApiDeps | None = None) -> FastAPI:
    """创建控制面应用；deps 注入（生产 assemble()；测试注入 Fakes）。

    应用级依赖 `reject_unknown_query_params`（GOAL-069 EC-02）在**构造期**声明 ——
    **实测**：依赖在**路由匹配之后**解析 ⇒ 能读到该路由自己的 `dependant.query_params`
    （已知集**从签名导出**）；事后 `router.dependencies.append` **不**生效
    （装配顺序 = 契约的一部分，`Z-1` 反证臂钉住）。
    """
    version = (
        Path(__file__).resolve().parents[2].joinpath("VERSION").read_text(encoding="utf-8").strip()
    )
    app = FastAPI(
        title="Research OS Control Plane API",
        description="Research Console 控制面：配置 / 探测 / 运行 / 审批 / 审计",
        version=version,
        lifespan=_lifespan,
        dependencies=[Depends(reject_unknown_query_params)],
    )
    resolved = deps if deps is not None else assemble(ApiSettings.from_env())
    app.state.deps = resolved
    _register_health_route(app, resolved, version)
    register_error_handlers(app)
    app.add_middleware(IdempotencyMiddleware)
    _install_write_face_auth(app)
    _register_routers(app)
    return app


def _register_routers(app: FastAPI) -> None:
    """挂载控制面路由（逐条显式；`programs` 的读写两个面同挂）。"""
    app.include_router(llm_endpoints.router)
    app.include_router(models.router)
    app.include_router(team_protocol.router)
    app.include_router(team_custom.router)
    app.include_router(runs.router)
    app.include_router(runs.projects_router)
    app.include_router(programs.router)
    app.include_router(programs.projects_router)
    app.include_router(tasks.router)
    app.include_router(projects.router)
    app.include_router(run_events.router)
    app.include_router(approvals.router)
    app.include_router(inspection.router)
    app.include_router(operations.router)
    app.include_router(experiments.router)
    app.include_router(experiment_queue.router)
    app.include_router(protocol_drafts.router)
    app.include_router(artifacts.router)
    app.include_router(memory.router)
    app.include_router(memory_conflicts.router)
    app.include_router(notifications.router)
    app.include_router(tool_providers.router)
    app.include_router(tool_registrations.router)
    app.include_router(tool_packs.router)
    app.include_router(deliverable.router)
    app.include_router(lineage.router)
    app.include_router(library.router)
    app.include_router(ops_view.router)
    app.include_router(ops_control.router)
    app.include_router(ops_schedules.router)
    app.include_router(budget_forecast.router)
    app.include_router(project_cost_forecast.router)
    app.include_router(policy.router)
    app.include_router(workspace_snapshots.router)
