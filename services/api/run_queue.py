"""异步 run 队列入口（GOAL-20261215-127 EC-09）。

**它补哪一格**：`POST /projects/{id}/runs` 此前只在线程池内同步跑完整条链。本模块
补上「`async: true` ⇒ 落一条 `READY` 行立即返回 run_id，由控制面守护线程认领并
启动」的异步入口 —— 同步路径逐字不变。

- **入口**（`enqueue_async_run`）：解析协议来源与项目设置（与同步链同一解析器，
  坏来源照旧 404/422，不让坏引用排队），把 run 落 `READY`（含冻结正文 / 来源 /
  每 run acceptance / trace id），**不**跑 preflight、**不**执行业务链；
- **消费者**（`RunQueueDispatcher`）：`PeriodicDaemon` 线程每轮调用
  `RunStore.claim_ready_run()` 原子保留一条 `READY`（写不透明 claim token；state 仍为
  `READY`，重复认领拿不到），再用**同一条** `execution_inputs` / `run_from_execution`
  装配链启动；编排服务在 Compile / Preflight / Freeze 通过后才用 token 做 CAS 写入
  `RUNNING`（带两个 manifest digest）并落终态；启动失败 ⇒ 该行 `FAILED` 如实落库；
- **取消**：`READY` 行走既有 `POST /runs/{id}/cancel`（状态机已有 `READY → CANCELLED`）；
  被取消的行不再是 `READY` ⇒ 不会被认领、不会被启动；
- **不双跑**：重复认领同一行只有第一个赢家；第二次 `claim_ready_run()` 拿不到
  `READY` 行 ⇒ `None`。

**边界**：不引入新域实体 / migration / 新状态；异步入口不做执行面扩容或 worker
分发（W-51）。

**并行消费（GOAL-20261217-128 EC-07）**：`RunQueueDispatcher` 支持 `workers`（缺省 2）
个线程并发认领/派发 `READY` run：每轮 `workers` 个工作线程各自调用原子
`claim_ready_run()`（认领不双跑由 store 的原子认领保证，不依赖本模块加锁），并把各自
的 `QueueOutcome` 合起来返回；`workers=1` 的旧语义（每轮认领一条）逐字不变。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import Any

from packages.application.observability.scope import operation
from packages.application.observability.signals import OperationOutcome, OperationScope
from packages.application.ports.telemetry_sink import TelemetrySink
from packages.domain.core import ID
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState
from packages.domain.schedules import ScheduleJob
from packages.domain.state_base import InvalidTransitionError
from services.api.catalog_merge import merged_project_settings
from services.api.composition import ApiDeps
from services.api.dto.runs import RunStartDto
from services.api.errors import ApiError
from services.api.protocol_source import (
    draft_ref_of,
    load_protocol_with_body,
    protocol_source_of,
)
from services.api.run_access import save_run
from services.api.run_execution import ExecutionRequest, execution_inputs, run_from_execution
from services.api.scheduler import PeriodicDaemon


@dataclass(frozen=True, slots=True)
class QueueOutcome:
    """一次认领派发的结果（测试与读面可核；不落库）。"""

    run_id: str
    started: bool
    state: str | None = None
    reason: str | None = None


def enqueue_async_run(
    deps: ApiDeps,
    project_id: str,
    run_id: ID,
    payload: RunStartDto,
) -> ResearchRun:
    """异步入口：只解析来源并落一条 `READY` 行（不跑 preflight、不执行）。

    来源 / 项目校验与同步链同源（坏来源 422/404、未注册项目 404 都在这里先拒，
    不让坏引用进队列）；`payload` 的 `async` 开关由路由分派，不在这里再判。
    """
    draft_ref = draft_ref_of(payload.draft_id, payload.draft_revision)
    protocol, protocol_body = load_protocol_with_body(deps, payload.protocol_path, draft_ref)
    project = merged_project_settings(deps, project_id)
    source = protocol_source_of(payload.protocol_path, draft_ref)
    run = ResearchRun(
        id=run_id,
        project_id=project.project_id,
        protocol_id=protocol.id,
        state=ResearchRunState.State.READY,
        protocol_source=source,
        protocol_body=protocol_body,
        accept_authored_experiments=payload.accept_authored_experiments,
        trace_id=payload.trace_id,
    )
    save_run(deps, run)
    return run


#: 队列派发器的缺省并发工作线程数（GOAL-20261217-128 EC-07：>= 2）。
DEFAULT_RUN_QUEUE_WORKERS = 2


class RunQueueDispatcher(PeriodicDaemon):
    """认领 `READY` run 并用同一条装配链启动的控制面守护线程。"""

    job = ScheduleJob.RUN_QUEUE
    thread_name = "run-queue"

    def __init__(
        self,
        deps: ApiDeps,
        *,
        interval_seconds: float = 15.0,
        telemetry: TelemetrySink | None = None,
        control: Any = None,
        workers: int = DEFAULT_RUN_QUEUE_WORKERS,
    ) -> None:
        if workers < 1:
            raise ValueError("workers must be >= 1")
        super().__init__(interval_seconds=interval_seconds, control=control)
        self._deps = deps
        self._telemetry = telemetry
        self._workers = int(workers)

    def _execute_pass(self) -> list[QueueOutcome]:
        """一轮：`workers` 个线程各原子认领一条 READY run 并启动。

        - `workers=1` ⇒ 与 GOAL-127 的既有单线程语义逐字一致（每轮最多认领一条）；
        - `workers>=2` ⇒ 多个线程并发 `claim_ready_run()`；认领原子性由 store 保证
          （SQLite 条件更新 / Postgres `FOR UPDATE SKIP LOCKED`），同一行只有一个赢家；
        - 返回**实际产生的结果**（没认到行的线程贡献空）。
        """
        with operation(
            self._telemetry,
            scope=OperationScope.WORKFLOW_QUEUE,
            name="run_queue.dispatch_pass",
        ) as op:
            store = self._deps.runs_store
            if store is None or self._deps.runs is None:
                return []
            if self._workers == 1:
                outcome = self._claim_and_dispatch()
                if outcome is not None and not outcome.started:
                    op.set_outcome(OperationOutcome.FAILED, "dispatch_failed")
                return [] if outcome is None else [outcome]
            outcomes = self._parallel_claims()
            if any(not item.started for item in outcomes):
                op.set_outcome(OperationOutcome.FAILED, "dispatch_failed")
            return outcomes

    def _parallel_claims(self) -> list[QueueOutcome]:
        """并发认领/派发：每个线程独立走一次 `_claim_and_dispatch`。"""
        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            results = list(pool.map(lambda _: self._claim_and_dispatch(), range(self._workers)))
        return [item for item in results if item is not None]

    def _claim_and_dispatch(self) -> QueueOutcome | None:
        """原子认领一条 READY run 并启动（没有可认领行 ⇒ None）。"""
        store = self._deps.runs_store
        if store is None or self._deps.runs is None:
            return None
        try:
            claim = store.claim_ready_run()
        except Exception:  # noqa: BLE001 - 认领失败不能拖垮守护线程
            return None
        if claim is None:
            return None
        claimed = claim.run
        self._deps.run_registry[claimed.id.value] = claimed
        return self._dispatch(claimed, claim_token=claim.token)

    def _dispatch(self, claimed: ResearchRun, *, claim_token: str) -> QueueOutcome:
        """用同一条 `execution_inputs` / `run_from_execution` 链启动已认领的 run。"""
        source = claimed.protocol_source
        try:
            inputs = execution_inputs(
                ExecutionRequest(
                    self._deps,
                    source.protocol_path if source is not None else None,
                    claimed.id,
                    claimed.trace_id,
                    source.draft_ref if source is not None else None,
                    claimed.project_id,
                    protocol_body=claimed.protocol_body,
                    accept_authored_experiments=claimed.accept_authored_experiments,
                    claim_token=claim_token,
                )
            )
            run = run_from_execution(
                self._deps, claimed.id, claimed.project_id, inputs.protocol.id, inputs
            )
        except Exception as exc:  # noqa: BLE001 - 启动失败要落成终态，不留 READY 悬空行
            return self._fail(claimed, exc, claim_token=claim_token)
        # 启动参数是行的冻结事实：终态行继续带着（accept / trace id 不因完成而丢）。
        run = replace(
            run,
            accept_authored_experiments=claimed.accept_authored_experiments,
            trace_id=claimed.trace_id,
        )
        save_run(self._deps, run)
        return QueueOutcome(run_id=run.id.value, started=True, state=run.state)

    def _fail(self, claimed: ResearchRun, exc: Exception, *, claim_token: str) -> QueueOutcome:
        reason = str(exc).strip() or exc.__class__.__name__
        if isinstance(exc, ApiError):
            reason = f"{exc.title}: {exc.detail}"
        failed = claimed
        try:
            failed = claimed.transition(ResearchRunState.Transition.FAIL)
            store = self._deps.runs_store
            cas = getattr(store, "compare_and_set_run", None)
            if callable(cas) and store is not None:
                ok = cas(
                    failed,
                    ResearchRunState.State.READY,
                    claim_token=claim_token,
                    clear_claim=True,
                )
                if not ok:
                    current = store.get_run(claimed.id.value)
                    return QueueOutcome(
                        run_id=claimed.id.value,
                        started=False,
                        state=current.state,
                        reason=reason,
                    )
                self._deps.run_registry[claimed.id.value] = failed
            else:
                save_run(self._deps, failed)
        except InvalidTransitionError:
            pass
        return QueueOutcome(
            run_id=claimed.id.value, started=False, state=failed.state, reason=reason
        )


__all__ = [
    "DEFAULT_RUN_QUEUE_WORKERS",
    "QueueOutcome",
    "RunQueueDispatcher",
    "enqueue_async_run",
]
