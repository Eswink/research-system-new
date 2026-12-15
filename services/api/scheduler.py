"""Periodic self-healing for expired leases (M14 Production).

WP2 requirement: `recover_expired_leases` must run periodically, not only
lazily in `RunOrchestrationService.start_run`.

This module provides lightweight background-thread schedulers that start
in the composition root's lifespan. No APScheduler dependency — stdlib only.

Idempotent, `FOR UPDATE SKIP LOCKED` in engine, concurrent-safe.

M15 观测:per-pass `operation()` span(LEASE_RECOVERY / OUTBOX_RELAY),
异常不再静默吞掉——outcome=FAILED 可见(ADR-0026)。

GOAL-003 EC-03: every daemon now extends `PeriodicDaemon`, so the same daemon
loop is both the **only** executor and the thing `POST /ops/schedules/{name}/trigger`
calls (via `ScheduleRegistry.trigger`) — enable/disable and interval come from the
writable schedule definitions, and each pass is reported back as runtime facts.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from typing import Any

from packages.application.observability.scope import operation
from packages.application.observability.signals import (
    OperationOutcome,
    OperationScope,
)
from packages.application.ops.schedule_registry import OUTCOME_FAILED, OUTCOME_OK
from packages.application.ports.telemetry_sink import TelemetrySink
from packages.application.ports.worker_registry import WorkerRegistry
from packages.domain.run_state import ResearchRunState
from packages.domain.schedules import ScheduleJob
from services.api.run_resume import RebuildRefused, continue_from_rebuild


class PeriodicDaemon:
    """守护线程公共循环：每轮向 `ScheduleRegistry` 要该作业到点的定义并执行。

    - **执行体仍是这里**：注册的 pass 函数与定时执行的 pass 是同一个（EC-03 口径）；
    - 无 `control`（未装配调度写面）时退化为原行为：固定 interval 一直跑；
    - 每个 pass 的结果写回 registry（run_count / last_run_at / last_outcome）。
    """

    #: 子类覆盖：本守护线程执行的作业类型（None = 不接入调度写面）。
    job: ScheduleJob | None = None
    thread_name = "periodic-daemon"

    def __init__(
        self,
        *,
        interval_seconds: float,
        control: Any = None,
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be > 0")
        self._interval = interval_seconds
        self._control = control
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ── 生命周期 ──

    def start(self) -> None:
        if self._thread is not None:
            return
        self._register_executor()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=self.thread_name, daemon=True)
        self._thread.start()

    def stop(self, *, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _register_executor(self) -> None:
        """把**同一条** pass 注册进调度写面（trigger 走它，不另开执行路径）。"""
        if self._control is not None and self.job is not None:
            self._control.register_executor(self.job, self._execute_pass)

    # ── 循环 ──

    def _run(self) -> None:
        while not self._stop.wait(self._next_wait()):
            for name in self._due_names():
                outcome, error = OUTCOME_OK, None
                try:
                    self._execute_pass()
                except Exception as exc:  # noqa: BLE001 — 失败要留痕，不能让守护线程消失
                    outcome, error = OUTCOME_FAILED, str(exc)
                self._record(name, outcome, error)

    def _record(self, name: str | None, outcome: str, error: str | None) -> None:
        """回写运行事实。

        记账失败（读面/存储抖动、定义刚被删）**不得**让守护线程消失：这条自愈线程
        比它写的事实更重要，事实滞后会在读面如实可见（`last_outcome` 停在旧值）。
        """
        if name is None or self._control is None:
            return
        try:
            self._control.record(name, outcome=outcome, error=error)
        except Exception:  # noqa: BLE001
            return

    def _due_names(self) -> list[str | None]:
        """到点的定义名；无调度写面时返回 `[None]`（原固定 interval 行为）。"""
        if self._control is None or self.job is None:
            return [None]
        try:
            return [definition.name for definition in self._control.due(self.job)]
        except Exception:  # noqa: BLE001 — 读面故障时本轮不跑，下一轮重试（不退出）
            return []

    def _next_wait(self) -> float:
        if self._control is None or self.job is None:
            return self._interval
        try:
            return float(self._control.next_wait_seconds(self.job, self._interval))
        except Exception:  # noqa: BLE001 — 同上：退化为自身 interval
            return self._interval

    # ── 子类实现 ──

    def _execute_pass(self) -> object:
        raise NotImplementedError

    # 兼容既有调用面（某些测试/装配直接用 run_once）
    def run_once(self) -> object:
        return self._execute_pass()


class OutboxRelayScheduler(PeriodicDaemon):
    """Background daemon that drains PG outbox via PgOutboxRelay (WP-E).

    Periodically calls `PgOutboxRelay.run_once()` to forward PG workflow
    events to the control-plane publisher. At-least-once semantics: partial
    passes are safe, consumer deduplicates by event_id.
    """

    job = ScheduleJob.OUTBOX_RELAY
    thread_name = "outbox-relay"

    def __init__(
        self,
        engine: Any,
        sink: Any,
        *,
        interval_seconds: float = 5.0,
        telemetry: TelemetrySink | None = None,
        control: Any = None,
    ) -> None:
        super().__init__(interval_seconds=interval_seconds, control=control)
        self._engine = engine
        self._sink = sink
        self._telemetry = telemetry
        self._relay: Any = None

    def _relay_instance(self) -> Any:
        if self._relay is None:
            from adapters.postgres.outbox_relay import PgOutboxRelay

            self._relay = PgOutboxRelay(self._engine, self._sink, telemetry=self._telemetry)
        return self._relay

    def _execute_pass(self) -> None:
        with operation(
            self._telemetry,
            scope=OperationScope.OUTBOX_RELAY,
            name="outbox.relay_pass",
        ) as op:
            try:
                self._relay_instance().run_once()
            except Exception:
                op.set_outcome(OperationOutcome.FAILED, "outbox_relay_failed")
                raise


class RetentionScheduler(PeriodicDaemon):
    """Background daemon that applies artifact retention on interval (M14 DS-2).

    Calls `apply_retention(store)` periodically. No new Port — it operates on
    the existing ArtifactStore port. Single-artifact failures are already
    skipped inside apply_retention (InvalidInputError → skipped), so a pass
    never aborts mid-scan.
    """

    job = ScheduleJob.RETENTION
    thread_name = "retention"

    def __init__(
        self,
        store: Any,
        *,
        interval_seconds: float = 3600.0,
        control: Any = None,
    ) -> None:
        super().__init__(interval_seconds=interval_seconds, control=control)
        self._store = store
        self.last_report: Any = None

    def _execute_pass(self) -> Any:
        from packages.application.artifacts.retention import apply_retention

        report = apply_retention(self._store)
        self.last_report = report
        return report


class WorkerReaperScheduler(PeriodicDaemon):
    """Background daemon that marks heartbeat-expired workers LOST (M16 WP1).

    Server time is the sole authority: `registry.list_stale()` compares each
    worker's `last_heartbeat` against the database clock. The reaper only
    flips worker state to LOST; releasing the lost worker's leases stays the
    job of `recover_expired_leases` (single lease authority, M16 §5).

    Shape mirrors `LeaseRecoveryScheduler`: stdlib daemon thread, telemetry
    fail-open (a metric error must never kill the reaper loop).
    """

    job = ScheduleJob.WORKER_REAPER
    thread_name = "worker-reaper"

    def __init__(
        self,
        registry: WorkerRegistry,
        *,
        stale_threshold_seconds: float = 30.0,
        interval_seconds: float = 15.0,
        telemetry: TelemetrySink | None = None,
        control: Any = None,
    ) -> None:
        if stale_threshold_seconds <= 0:
            raise ValueError("stale_threshold_seconds must be > 0")
        super().__init__(interval_seconds=interval_seconds, control=control)
        self._registry = registry
        self._stale = stale_threshold_seconds
        self._telemetry = telemetry

    def _execute_pass(self) -> int:
        """One reap pass: mark every stale worker LOST; return the count."""
        with operation(
            self._telemetry,
            scope=OperationScope.WORKER_SESSION,
            name="worker.reaper_pass",
        ) as op:
            try:
                lost = self._registry.list_stale(self._stale)
            except Exception:
                op.set_outcome(OperationOutcome.FAILED, "worker_reap_failed")
                raise
            for worker_id in lost:
                try:
                    self._registry.mark_lost(worker_id)
                except Exception:
                    # A concurrent transition (e.g. worker re-registered) is not a
                    # reaper failure; the next pass re-evaluates from server time.
                    continue
            return len(lost)


@dataclass(frozen=True, slots=True)
class RetryDispatchDeps:
    """派发所需的三个只读面（参数对象，避免参数爆发）。

    `rebuild` 是本进程**没有**续跑上下文时的第二入口（GOAL-003 cycle 20）：按 run 记下的
    装配来源重建上下文并续跑（composition root 注入 `run_resume.rebuild_and_resume`）。
    None ⇒ 重启后的停车 run 只能等人工——诚实降级，不假装有派发方。
    """

    runs: Any
    runs_store: Any
    workflow: Any
    rebuild: Any = None


class RetryDispatchScheduler(PeriodicDaemon):
    """把**重排已到期**的停车 run 自动续跑（GOAL-003 cycle 19）。

    cycle 18 之后，"退避 > 0"的任务失败会把 run 停在 `PAUSED`（而不是终态 FAILED），
    失败任务与后续 specs 交回 service 暂存——但**没有人自动来按 resume**：worker 的
    `claim_next` 只派发 EXECUTION 任务，lease 恢复面也不管这件事（探针实测）。

    本守护线程就是那个派发方：扫到期的停车 run 并续跑一次。判定"到期"只问
    `WorkflowEngine.due_retry_task_ids(run_id)`（adapter 内用权威时钟比较，与写
    `retry_at` 同源），本类不自己拿墙钟去比。

    诚实边界（写进读面事实，不假装成功）：

    - 只有**本进程**持有续跑上下文（`has_paused_context`）时才动手——进程重启后
      上下文的缺席是诚实的，跳过并计数，等人工/控制面处理；
    - 用户手动暂停的 run 没有到期的重排 ⇒ 本守护线程不会碰它（区分靠任务面，
      不靠猜测）；
    - 单个 run 的失败不影响整轮（下一个 pass 重新评估）。
    """

    job = ScheduleJob.RETRY_DISPATCH
    thread_name = "retry-dispatch"

    def __init__(
        self,
        deps: RetryDispatchDeps,
        *,
        interval_seconds: float = 15.0,
        telemetry: TelemetrySink | None = None,
        control: Any = None,
    ) -> None:
        super().__init__(interval_seconds=interval_seconds, control=control)
        self._runs = deps.runs
        self._runs_store = deps.runs_store
        self._workflow = deps.workflow
        self._rebuild = deps.rebuild
        self._telemetry = telemetry
        # GOAL-20261215-126 EC-05：落盘失败**不得**留下「RUNNING 且无人续跑」的悬空态。
        # 一次写失败先就地重试；仍失败 ⇒ 把「这一版 canonical 应该是什么」记在这里，
        # 每个 pass 开头/结尾各重试一次（存储恢复后自动抹平）。事件链同时点名失败原因。
        self._pending_saves: dict[str, Any] = {}

    def _execute_pass(self) -> int:
        """One dispatch pass: resume every parked run whose retry is due.

        `dispatched` 是本轮真的被续跑的 run 数——读面据此区分"跑过但没有可派发的"
        与"跑过并推进了工作"。
        """
        with operation(
            self._telemetry,
            scope=OperationScope.WORKFLOW_QUEUE,
            name="retry.dispatch_pass",
        ) as op:
            try:
                self._retry_pending_saves()
                dispatched = self._dispatch_due()
                self._retry_pending_saves()
            except Exception:
                op.set_outcome(OperationOutcome.FAILED, "retry_dispatch_failed")
                raise
            return dispatched

    def _dispatch_due(self) -> int:
        dispatched = 0
        for run in self._runs_store.list_runs():
            if run.state != ResearchRunState.State.PAUSED:
                continue
            run_id = run.id.value
            local = self._runs.has_paused_context(run_id)
            if not local and not self._can_rebuild(run):
                continue  # 没有续跑能力（既有：上下文不在本进程；cycle 20 起：也无可重建来源）
            try:
                if not self._workflow.due_retry_task_ids(run_id):
                    continue  # 没有到期的重排（含用户手动暂停）：不是本守护线程的事
            except Exception:
                continue  # 读面失败：下一个 pass 重新评估，不因为一个 run 中断整轮
            dispatched += self._resume(run_id, run, local=local)
        return dispatched

    def _can_rebuild(self, run: Any) -> bool:
        """重建入口可用性：本进程装了重建函数 **且** run 记下了装配来源。

        来源缺失（早于来源登记的旧 run）时不翻转 canonical 状态——不把"没有入口"
        伪装成"派发过一次"。
        """
        return self._rebuild is not None and getattr(run, "protocol_source", None) is not None

    def _resume(self, run_id: str, run: Any, *, local: bool) -> int:
        """续跑一个到期的停车 run：先迁 canonical 状态，再续跑，最后写回结果。

        顺序不是随意的：协作式暂停谓词读的就是 canonical run 状态（`pause_requested`），
        所以"还停在 PAUSED"就是"继续暂停"——必须先按状态机迁到 RUNNING 并落库，续跑才
        真的会执行任务（与 `POST /runs/{id}/resume` 同序）。续跑又停回 PAUSED（例如
        durable 侧其实还没到期）时如实写回 PAUSED。

        两种续跑来源（GOAL-003 cycle 20）：本进程持有上下文 ⇒ `resume_paused`；否则按
        run 记下的装配来源重建。**重建被诚实拒绝**时把 canonical 放回停车状态（本进程
        一个任务都没执行，留 RUNNING 就不是事实）；**执行期失败**走同一处补偿
        （GOAL-004 cycle 7 = EC-06：`compensate_failed_resume` 放回 PAUSED + 记原因），
        不留悬空 RUNNING——两条入口的失败语义由此一致。状态机不允许（并发迁移）时返回
        0 且**不动** canonical（那条迁移不是本守护线程做的，不该替别人改状态）。
        """
        try:
            resumed = run.transition(ResearchRunState.Transition.RESUME)
        except Exception:
            return 0  # 状态机不允许（并发迁移）——不是本守护线程该处理的
        try:
            self._runs_store.save_run(resumed)
            outcome = (
                self._runs.resume_paused(run_id, resumed)
                if local
                else continue_from_rebuild(self._rebuild, resumed)
            )
        except RebuildRefused:
            # 重建被拒：本进程一个任务都没执行 ⇒ 必须回到停车态；写失败也进重试队列
            # （GOAL-20261215-126 EC-05：不得停在「RUNNING 且无人续跑」）。
            self._park(resumed.transition(ResearchRunState.Transition.PAUSE))
            return 0
        except Exception as exc:  # noqa: BLE001 - 续跑失败 ⇒ 补偿，不吞掉
            self._compensate_failed_resume(run_id, resumed, exc)
            return 0
        final = replace(resumed, state=outcome.state)
        if self._save_or_queue(final) is not None:
            return 0
        return 1

    def _compensate_failed_resume(self, run_id: str, resumed: Any, failure: BaseException) -> None:
        """失败补偿：canonical 放回 PAUSED + 事件链记原因（EC-06）。

        补偿本身也只在守护线程的能力圈内做：补偿失败（例如 store 不可用）时本 pass 放弃，
        下一轮重新评估——不因为一条 run 的补偿失败中断整轮（既有约定）。

        GOAL-006 cycle 6（EC-06 (b)）：放弃**不等于静默**——补偿失败本身要在 canonical 事件链
        留一条 `run.resume_compensation_failed`（读面可判），然后才吸收异常。地板：连这条事件
        都发不出去（发布面也挂了）时只剩遥测，这条边界写在 `run_terminals` 的 docstring 里。

        GOAL-20261215-126 EC-05：**落盘失败不再留悬空态**。写 `PAUSED` 先就地重试一次；
        仍失败 ⇒ 那一版 canonical **进重试队列**（每个 pass 开头/结尾再写），事件的
        `failure_type` / `message` 点名的是**这次写失败**。补偿计算本身失败（事件发布
        失败）时状态迁移仍可独立完成 —— 直接重算停车态并落库，而不是把 run 留在 RUNNING。
        """
        compensated: Any | None = None
        try:
            compensated = self._runs.compensate_failed_resume(resumed, failure)
        except Exception as exc:  # noqa: BLE001 - 补偿本身失败：状态迁移仍可独立完成
            # EC-05：补偿的事件发布失败不等于 run 该留在 RUNNING —— 迁移是确定性的，
            # 直接重算停车态；事件失败另记（下面统一留痕）。
            compensated = resumed.transition(ResearchRunState.Transition.PAUSE)
            self._save_or_queue(compensated)
            try:
                self._runs.publish_compensation_failure(run_id, exc, resumed.state)
            except Exception:  # noqa: BLE001 - 地板：只剩遥测，仍不拖垮整轮
                pass
            return
        save_error = self._save_or_queue(compensated)
        if save_error is not None:
            try:
                self._runs.publish_compensation_failure(run_id, save_error, resumed.state)
            except Exception:  # noqa: BLE001 - 地板：只剩遥测，仍不拖垮整轮
                pass

    def _park(self, parked: Any) -> None:
        """把 run 落回停车态（写失败进重试队列，不静默丢掉这一版 canonical）。"""
        self._save_or_queue(parked)

    def _save_or_queue(self, run: Any) -> BaseException | None:
        """写 canonical：成功返回 `None`；重试用尽 ⇒ 排队并返回**这次写失败**。

        返回值就是「点名原因」的来源：调用方据此发 `run.resume_compensation_failed`
        （或至少不把失败读成成功）。
        """
        error = self._save_error(run)
        if error is not None:
            self._pending_saves[run.id.value] = run
        return error

    def _save_error(self, run: Any, *, attempts: int = 2) -> BaseException | None:
        """就地重试写 canonical（一次抖动不该把 run 留在 RUNNING）。"""
        last: BaseException | None = None
        for _ in range(attempts):
            try:
                self._runs_store.save_run(run)
            except Exception as exc:  # noqa: BLE001 - 存储抖动：重试一次，之后进队列
                last = exc
                continue
            return None
        return last

    def _retry_pending_saves(self) -> None:
        """重试上一轮没写成功的 canonical 版本（存储恢复后自动抹平）。"""
        for run_id, run in list(self._pending_saves.items()):
            if self._save_error(run) is not None:
                continue
            self._pending_saves.pop(run_id, None)
