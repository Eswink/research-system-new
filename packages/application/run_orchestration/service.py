"""RunOrchestrationService：Compile → Preflight → Freeze → Execute → Complete。

把 M2/M4/M5/M6 与领域产物链串成端到端 ResearchRun 执行。Preflight 不可绕过；
RunManifest 执行前冻结，resume/retry 基于冻结 snapshot；OpenHands Conversation
状态不替代 ResearchRun 状态（AGENTS.md §6）。执行循环见 phase_runner；resume
守卫见 convergence；team resolution 见 session_resolution；多轮循环见
round_loop_runner。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from packages.application.observability.scope import operation
from packages.application.observability.signals import (
    CorrelationRef,
    OperationOutcome,
    OperationScope,
)
from packages.application.ports.errors import InvalidInputError
from packages.application.ports.resource_catalog import (
    CatalogSnapshot,
    PreflightContext,
    ProjectSettings,
)
from packages.application.preflight.preflight import (
    ManifestFreezeError,
    PricingFreeze,
    freeze_manifest,
)
from packages.application.run_orchestration.commands import (
    CancelRunCommand,
    ResumeRunCommand,
    StartRunCommand,
)
from packages.application.run_orchestration.context import RunContext
from packages.application.run_orchestration.convergence import (
    assert_semantics_frozen,
    release_reservation,
)
from packages.application.run_orchestration.dependencies import OrchestrationDependencies
from packages.application.run_orchestration.eventing import (
    EventSink,
    EventTarget,
    publish_event,
    publish_frozen_manifest,
)
from packages.application.run_orchestration.manifest_freeze_events import (
    publish_freeze_refusal,
)
from packages.application.run_orchestration.outcomes import RunOutcome, TaskOutcome
from packages.application.run_orchestration.phase_runner import (
    PhaseContext,
    execute_phases,
)
from packages.application.run_orchestration.reentry_resume import align_specs, resume_specs
from packages.application.run_orchestration.run_terminals import (
    compensate_failed_resume,
    preflight_failure_message,
    publish_compensation_failure,
    publish_degraded_run,
    publish_failed_run,
)
from packages.application.run_orchestration.runner_wiring import (
    RunnerFaces,
    run_context,
    runner_deps,
)
from packages.application.run_orchestration.runtime_fingerprint import (
    RuntimeFingerprintCollector,
)
from packages.application.run_orchestration.session_resolution import resolve_sessions
from packages.application.run_orchestration.start_persistence import (
    build_compilable_run,
    persist_running_start,
    release_unregistered_reservation,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.application.run_orchestration.usage_recording import record_cancelled_usage
from packages.domain.events import EventType
from packages.domain.manifest import RunManifest
from packages.domain.protocols import ProtocolDefinition
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState
from packages.domain.tasks import ResearchTask, TaskContract

SessionSpec = tuple[ResearchTask, TaskContract, SessionSpecContext]

#: 已写 `environment_probe` 的 run（进程内一次性；同 run 重入不重复覆盖）。
_ENVIRONMENT_PROBE_WRITTEN: set[str] = set()


def _record_environment_probe(deps: Any, context: RunContext) -> None:
    """GOAL-20261220-131 EC-04：把本次环境自检作为制品冻结进 canonical（只写一次）。

    读数来自 `context.environment`（由运行期读口构造）；缺省 `None` ⇒ 不写 （既有行为
    逐字节不变）。制品 id `{run_id}:environment_probe`，读面 `GET /runs/{id}/artifacts`
    经 `run:` 证据可达或 `source_refs` 读出。
    """
    view = getattr(context, "environment", None)
    artifacts = getattr(deps, "artifacts", None)
    run_id = context.run.id.value
    if view is None or artifacts is None or run_id in _ENVIRONMENT_PROBE_WRITTEN:
        return
    import json as _json

    from packages.domain.artifacts import Artifact
    from packages.domain.core import Digest, Timestamp
    from packages.domain.enums import ArtifactState

    payload = view.payload()
    payload["run_id"] = run_id
    payload["captured_at"] = payload.get("captured_at") or Timestamp.now().value.isoformat()
    content = _json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    artifact = Artifact(
        id=f"{run_id}:environment_probe",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        storage_uri=None,
        created_by="system:environment-probe",
        source_refs=[f"run:{run_id}"],
        classification="environment_probe",
    )
    try:
        artifacts.put(artifact, content)
        artifacts.mark(artifact.id, ArtifactState.VERIFIED)
    except Exception:  # noqa: BLE001 - 写失败不阻断既有链（读面缺项可点名）
        return
    _ENVIRONMENT_PROBE_WRITTEN.add(run_id)


class RunOrchestrationService:
    """端到端 ResearchRun 编排 Use Case。"""

    def __init__(self, deps: OrchestrationDependencies) -> None:
        self._deps = deps
        self._event_sink = EventSink(deps.events, deps.default_actor)
        # run_id → reservation_ref：进程内记账（M7 同步边界内 run 收敛时释放预算）。
        self._reservation_refs: dict[str, str] = {}
        # WP-H：human gate 暂停暂存（run_id → 上下文与剩余 specs）。in-process 面：
        # 重启后丢失，decide 端点据此诚实 503，绝不伪装恢复了执行。
        self._waiting: dict[str, tuple[RunContext, tuple[SessionSpec, ...]]] = {}
        # PLAN-048：协作式暂停暂存（run_id → 上下文与剩余 specs）。同样是进程内
        # 面：没有它时 resume 只解除暂停（派发恢复），不伪造"继续执行"。
        self._paused: dict[str, tuple[RunContext, tuple[SessionSpec, ...]]] = {}

    def start_run(
        self,
        protocol: ProtocolDefinition,
        catalog: CatalogSnapshot,
        project: ProjectSettings,
        preflight_context: PreflightContext,
        command: StartRunCommand,
    ) -> RunOutcome:
        """执行整条链路；任何阶段失败都收敛到确定的 Run 终态。"""
        with operation(
            self._deps.telemetry,
            scope=OperationScope.RUN,
            name="run",
            correlation=CorrelationRef(
                project_id=command.project_id,
                run_id=command.run_id.value,
                trace_id=command.trace_id,
            ),
        ) as op:
            outcome = self._start_run_impl(protocol, catalog, project, preflight_context, command)
            if outcome.state == ResearchRunState.State.FAILED:
                op.set_outcome(OperationOutcome.FAILED, "run_failed")
            return outcome

    def _start_run_impl(
        self,
        protocol: ProtocolDefinition,
        catalog: CatalogSnapshot,
        project: ProjectSettings,
        preflight_context: PreflightContext,
        command: StartRunCommand,
    ) -> RunOutcome:
        # 懒触发 lease 恢复 + Compile/Preflight：未通过前不写 RUNNING。
        run, plan, report = build_compilable_run(
            deps=self._deps,
            protocol=protocol,
            catalog=catalog,
            project=project,
            preflight_context=preflight_context,
            command=command,
        )
        if plan is None or report.status.value == "FAIL":
            return self._fail_run(run.id.value, preflight_failure_message(report), False)
        try:
            pricing = PricingFreeze(self._deps.pricing, self._deps.pricing_store)
            manifest = freeze_manifest(
                run.id.value, plan, report, preflight_context, pricing_freeze=pricing
            )
        except ManifestFreezeError as refusal:
            # GOAL-20261119-115 EC-03 ③：拒冻必须先落可读事件再结束（原先裸抛 ⇒
            # `outbox_events` 为空、读面「秒失败无原因」，24 次 FAILED 里 5 次是这个形态）。
            # **只走这一条**：它自己发一次 `run.failed` 并返回失败结局；再调 `_fail_run` 会重复。
            release_unregistered_reservation(self._deps.budget, report.reserved_budget_ref)
            return publish_freeze_refusal(self._publish, run.id.value, refusal)
        run = self._started_run(run, manifest)
        persisted = persist_running_start(self._deps, run, manifest, command)
        if persisted.outcome is not None:
            return persisted.outcome
        run = persisted.run
        if manifest.budget_reservation_ref is not None:
            self._reservation_refs[run.id.value] = manifest.budget_reservation_ref
        publish_frozen_manifest(
            self._publish,
            run,
            manifest,
            authored_accepted=preflight_context.authored_experiment_accepted,
            trace_id=command.trace_id,
        )
        ctx = run_context(
            self._deps, protocol, plan, report, run, catalog, project, preflight_context, command
        )
        return self._execute_with_context(ctx, command)

    def _started_run(self, run: ResearchRun, manifest: RunManifest) -> ResearchRun:
        """回填冻结引用并进入 START（逐字段保留定价引用，见 ResearchRun）。"""
        return run.with_manifest(
            manifest.digest(),
            manifest.semantic_digest(),
            pricing_version=manifest.pricing_version,
            pricing_digest=manifest.pricing_digest,
        ).transition(ResearchRunState.Transition.START)

    def cancel_run(self, command: CancelRunCommand) -> None:
        """协作式取消并按 canonical task 归属记录不可计量用量。"""
        run_id = command.run_id.value
        self._deps.workflow.cancel_run(run_id)
        record_cancelled_usage(
            self._deps.budget, run_id, self._deps.workflow.cancelled_task_ids(run_id)
        )
        release_reservation(self._reservation_refs, self._deps.budget, run_id)

    def resume_run(
        self,
        context: RunContext,
        command: ResumeRunCommand,
        pending: tuple[SessionSpec, ...],
    ) -> RunOutcome:
        """恢复：以冻结 manifest 语义继续剩余任务（mismatch 拒绝）。"""
        self._assert_resumable(context, command)
        if context.run.state != ResearchRunState.State.PAUSED:
            raise ValueError(f"cannot resume run in state {context.run.state}")
        resumed = context.run.transition(ResearchRunState.Transition.RESUME)
        context = replace(context, run=resumed)
        return self._execute_with_context(context, None, pending=pending)

    def resume_rebuilt(self, context: RunContext, command: ResumeRunCommand) -> RunOutcome:
        """重启后的续跑：上下文由调用方按 durable 事实重建（GOAL-003 cycle 20）。

        与 `resume_run` 的差别只有一处：canonical 状态迁移**已由控制面完成**并落库
        （先迁 `PAUSED → RUNNING` 再续跑——协作式暂停谓词读的就是 canonical 状态，
        顺序反了续跑会被自己的暂停谓词挡住，cycle 19 的教训）。剩余工作由本服务按
        canonical 任务重算：specs 每次解析都会生成新的 task id，只有 idempotency key
        是稳定身份，所以"已成功的任务不重跑"只能按 key 对齐。

        冻结语义校验与 `resume_run` 完全同一套（digest + 语义 digest），不做任何放宽。
        """
        self._assert_resumable(context, command)
        if context.run.state != ResearchRunState.State.RUNNING:
            raise ValueError(f"cannot continue a rebuilt resume in state {context.run.state}")
        return self._execute_with_context(context, None, pending=self._remaining_specs(context))

    def _assert_resumable(self, context: RunContext, command: ResumeRunCommand) -> None:
        """resume 前置断言：冻结 digest 一致 + 语义未漂移（两个入口共用）。"""
        if str(context.run.manifest_digest or "") != command.frozen_manifest_digest:
            raise ManifestFreezeError("resume manifest digest does not match frozen snapshot")
        assert_semantics_frozen(
            context,
            pricing_version=context.run.pricing_version,
            pricing_digest=context.run.pricing_digest,
        )

    def _remaining_specs(self, context: RunContext) -> tuple[SessionSpec, ...]:
        """重算剩余工作（按 idempotency key 对齐 canonical 任务）。

        已 `SUCCEEDED` 的任务**不重跑**；未成功的任务换成 **canonical task id**（
        `resolve_sessions` 每次解析都生成新 id，而引擎按 idempotency key 去重）。
        GOAL-20261215-126 EC-06：有 pending 重入记录 ⇒ 只续/对齐**同一后缀**（同键、
        同迭代号），已完成不重跑、未完成重跑一次。
        """
        identities = {
            item.idempotency_key: item
            for item in self._deps.workflow.task_identities(context.run.id.value)
        }
        resolved = self._resolve_sessions(context)
        resumed = resume_specs(self._deps.artifacts, context.run.id.value, resolved, identities)
        return resumed if resumed is not None else align_specs(resolved, identities)

    def _execute_with_context(
        self,
        context: RunContext,
        command: StartRunCommand | None,
        *,
        pending: tuple[SessionSpec, ...] = (),
    ) -> RunOutcome:
        collector = RuntimeFingerprintCollector()
        _record_environment_probe(self._deps, context)
        outcome = self._execute(context, command, pending=pending, collector=collector)
        outcome = replace(
            outcome,
            pricing_version=context.run.pricing_version,
            pricing_digest=context.run.pricing_digest,
            manifest_semantic_digest=(
                str(context.run.manifest_semantic_digest)
                if context.run.manifest_semantic_digest is not None
                else None
            ),
        )
        self._release_if_terminal(context.run.id.value, outcome.state)
        # GOAL-010 EC-04：调用后才存在的四要素在**这里**落 canonical（没有观测 ⇒ 不发）。
        collector.publish(self._event_sink, context.run.id.value, context.trace_id, outcome.state)
        return outcome

    def _execute(
        self,
        context: RunContext,
        command: StartRunCommand | None,
        *,
        pending: tuple[SessionSpec, ...] = (),
        collector: RuntimeFingerprintCollector | None = None,
    ) -> RunOutcome:
        """委托 phase_runner 执行；service 负责事件发布、失败收敛与 human-gate 暂存。"""
        paused: list[tuple[SessionSpec, ...]] = []
        run_id = context.run.id.value
        outcome = execute_phases(
            # GOAL-077 EC-02：装配面单列（`runner_wiring`），逐字搬运、零语义变化。
            runner_deps(
                self._deps,
                context,
                run_id,
                faces=RunnerFaces(
                    publish=self._publish_phase_event,
                    fail_run=self._fail_run,
                    degrade_run=self._degrade_run,
                    resolve_sessions=self._resolve_sessions,
                ),
                paused=paused,
                collector=collector,
                pause_requested=lambda: self.pause_requested(run_id),
                # GOAL-126 EC-06：`command is None` = 续跑入口（pause/approval/rebuild）
                # ⇒ 从持久事件恢复回边计数、读 pending 重入记录。
                resuming=command is None,
            ),
            PhaseContext(
                command=command,
                resolve_sessions=lambda: self._resolve_sessions(context),
                frozen_manifest_digest=context.frozen_manifest_digest,
                trace_id=context.trace_id,
                run_id=run_id,
                pending=pending,
            ),
        )
        if outcome.state == ResearchRunState.State.WAITING_FOR_APPROVAL and paused:
            self._waiting[run_id] = (context, paused[0])
        elif outcome.state == ResearchRunState.State.PAUSED and paused:
            self._paused[run_id] = (context, paused[0])
        return outcome

    def pause_requested(self, run_id: str) -> bool:
        """协作式暂停谓词：读 canonical run state（派发/执行面唯一暂停事实）。

        未知 run（行尚未落库）→ False；不靠进程内标志推断。
        """
        return bool(self._deps.workflow.run_state(run_id) == ResearchRunState.State.PAUSED)

    def has_paused_context(self, run_id: str) -> bool:
        """resume 前置探测：无暂存暂停上下文（如进程重启后）不得伪装继续执行。"""
        return run_id in self._paused

    def resume_paused(self, run_id: str, run: ResearchRun) -> RunOutcome:
        """续跑协作式暂停：以控制面已迁移的 canonical run 继续剩余 specs。

        无暂停上下文 → InvalidInputError（调用方据此诚实降级为"只解除暂停"）。

        GOAL-004 cycle 7（EC-06）：执行阶段的**失败**会把上下文留在 pop 之后（不复活），
        调用方必须据 `compensate_failed_resume` 把 canonical 放回停车——不在悬空 RUNNING
        上等一个永远不会来的续跑。
        """
        stashed = self._paused.pop(run_id, None)
        if stashed is None:
            raise InvalidInputError(f"no paused execution context for run {run_id}")
        context, pending = stashed
        return self._execute_with_context(replace(context, run=run), None, pending=pending)

    def compensate_failed_resume(self, run: ResearchRun, failure: BaseException) -> ResearchRun:
        """续跑失败 ⇒ canonical 放回 `PAUSED` 并记原因（GOAL-004 cycle 7 = EC-06）。

        迁移与发事件在 `run_terminals`；调用方负责落库（API 与守护线程两条入口共用）。
        """
        compensated: ResearchRun = compensate_failed_resume(self._publish, run, failure)
        return compensated

    def publish_compensation_failure(self, run_id: str, failure: BaseException, state: Any) -> None:
        """补偿**失败**留痕（GOAL-006 cycle 6 = EC-06 (b)）：静默降级也要在读面可判。"""
        publish_compensation_failure(self._publish, run_id, failure, state)

    def has_waiting_context(self, run_id: str) -> bool:
        """approve 前置探测：无暂存上下文（如进程重启后）不得伪装恢复执行。"""
        return run_id in self._waiting

    def reservation_ref(self, run_id: str) -> str | None:
        """run 的预算预留引用（budget_adjust 的 release 输入；进程内记账，重启即丢）。"""
        return self._reservation_refs.get(run_id)

    def register_reservation_ref(self, run_id: str, ref: str) -> None:
        """budget_adjust 后登记新预留引用（后续收敛释放指向新额度）。"""
        self._reservation_refs[run_id] = ref

    def resume_after_approval(self, run_id: str) -> RunOutcome:
        """审批通过后续跑剩余 specs；再次遇 human gate 会重新暂存 WAITING。"""
        stashed = self._waiting.pop(run_id, None)
        if stashed is None:
            raise InvalidInputError(f"no waiting execution context for run {run_id}")
        context, remaining = stashed
        return self._execute_with_context(context, None, pending=remaining)

    def _resolve_sessions(self, context: RunContext) -> tuple[SessionSpec, ...]:
        """M4 team resolution：phase assignments → ResearchTask + session spec。"""
        return resolve_sessions(context, self._contract_for, self._deps.session_workspaces)

    def _contract_for(self, context: RunContext, refs: tuple[str, ...]) -> TaskContract:
        if not refs:
            raise ValueError("phase declares no task contract")
        contract = context.catalog.task_contracts.get(refs[0])
        if contract is None:
            raise ValueError(f"task contract {refs[0]} is unavailable")
        return contract

    def _fail_run(self, run_id: str, message: str, system_failure: bool) -> RunOutcome:
        release_reservation(self._reservation_refs, self._deps.budget, run_id)
        return publish_failed_run(self._publish, run_id, message, system_failure)

    def _release_if_terminal(self, run_id: str, state: str) -> None:
        if state in ResearchRunState.terminal():
            release_reservation(self._reservation_refs, self._deps.budget, run_id)

    def _degrade_run(
        self,
        ctx: Any,
        tolerated: tuple[Any, ...],
        message: str,
    ) -> RunOutcome:
        """被容忍的失败 ⇒ `run.degraded`（GOAL-004 cycle 3 = EC-03）。

        发事件的动作在 `run_terminals`（450 行上限拆出）；这里只接线。
        """
        return publish_degraded_run(self._publish, ctx, tolerated, message)

    def _publish_phase_event(
        self,
        event_type: EventType,
        payload: dict[str, object],
        run_id: str,
        trace_id: str,
        task_id: str | None,
    ) -> None:
        self._publish(event_type, payload, run_id=run_id, trace_id=trace_id, task_id=task_id)

    def _publish(
        self,
        event_type: EventType,
        payload: dict[str, object],
        *,
        run_id: str,
        trace_id: str,
        task_id: str | None = None,
    ) -> None:
        publish_event(
            self._event_sink,
            event_type,
            payload,
            EventTarget(run_id=run_id, trace_id=trace_id, task_id=task_id),
        )


__all__ = [
    "OrchestrationDependencies",
    "RunOrchestrationService",
    "RunOutcome",
    "SessionSpec",
    "TaskOutcome",
]
