"""phase 执行循环的依赖与上下文字面（GOAL-20261129-118 拆出）。

**为什么单列**：`phase_runner.py` 贴着 **450 行硬上限**（执行/回边/事件三件事都要在那里
落地）。把这些**纯数据**声明搬到这里后，`phase_runner` 只保留执行原语；对外仍从
`phase_runner` 可见（同 `outcomes.py` 的既有手法，导入方向 phase_runner → phase_deps，无环）。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from packages.application.memory.gate import MemoryGateDeps
from packages.application.model_relay.observation import RunSessionObservation
from packages.application.ports.agent_runtime import AgentRuntime
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.budget_ledger import BudgetLedger
from packages.application.ports.evidence_ledger import EvidenceLedger
from packages.application.ports.telemetry_sink import TelemetrySink
from packages.application.ports.workflow_engine import WorkflowEngine
from packages.application.run_orchestration.commands import StartRunCommand
from packages.application.run_orchestration.outcomes import (
    RunOutcome,
    TaskOutcome,
    handoff_digests,
)
from packages.application.run_orchestration.task_executor import (
    SessionSpecContext,
    TaskExecutionResult,
)
from packages.domain.events import EventType
from packages.domain.failure_policy import OnTaskFailure
from packages.domain.run_state import ResearchRunState
from packages.domain.tasks import ResearchTask, TaskContract

SessionSpec = tuple[ResearchTask, TaskContract, SessionSpecContext]
#: 实验 / 报告两个确定性执行缝的同型签名（GOAL-20261101-103：原本两条逐字重复的长注解，
#: 提成别名以守住本文件的 450 行硬上限；语义未变）。
TaskExecutionFactory = Callable[
    [ResearchTask, TaskContract, SessionSpecContext, str], TaskExecutionResult
]


@dataclass(frozen=True, slots=True)
class PhaseRunnerDeps:
    """执行循环的 Port 组合与发布/失败回调（由 service 注入）。"""

    workflow: WorkflowEngine
    runtime: AgentRuntime
    artifacts: ArtifactStore
    budget: BudgetLedger | None = None
    ledger: EvidenceLedger | None = None
    # GOAL-20261008-035 EC-01：验收门求值结论的落库面（None ⇒ 读面读不到；生产根总是接上）。
    review_findings: Any | None = None
    # GOAL-20261008-038 EC-04：跨轮消费的前序结论读取器（`(run_id) -> (结论, run_id)`）。
    prior_conclusion: Any | None = None
    experiment_task: TaskExecutionFactory | None = None
    #: GOAL-20261014-077 EC-02：**报告汇编**阶段的执行缝（与 `experiment_task` 同型同层）。
    #: None（缺省）= 没接。此时契约里**声明了** `report` 的任务以**点名拒绝**收敛
    #: （fail-closed，不静默回退到会话 —— 否则「声明了汇编」与「真的汇编了」会分叉）。
    report_task: TaskExecutionFactory | None = None
    audit_task: TaskExecutionFactory | None = None  # GOAL-117 EC-03：复现性审计执行缝
    #: GOAL-20261014-078 EC-01：检索内容 → 会话上下文的装配器（每任务求值；
    #: 理由与实现见 `retrieval_context.py`）。None ⇒ 不带检索上下文（逐字节不变）。
    retrieval_context: Callable[[str], Any] | None = None
    #: GOAL-20261018-082 EC-01：前序知识 → 提示词的装配器（与检索同一求值点；None ⇒ 无该段）。
    prior_knowledge: Callable[[str], Any] | None = None
    #: GOAL-20261020-091 EC-02：被评对象 → 评审者提示词的装配器（同上求值点；None ⇒ 无该段）。
    review_material: Callable[[Any, Any], Any] | None = None
    #: GOAL-20261022-093：上一轮评审结论 → 提示词的装配器（同上求值点；None ⇒ 无该段）。
    review_outcome: Callable[[str], Any] | None = None
    output_schema_validator: Any | None = None
    memory_gate: MemoryGateDeps | None = None
    publish: Callable[[EventType, dict[str, object], str, str, str | None], None] | None = None
    fail_run: Callable[[str, str, bool], RunOutcome] | None = None
    # GOAL-004 cycle 3（EC-03）：被容忍的失败收敛到 DEGRADED 的发布回调（service 注入；
    # 未注入时 `degrade` 仍返回正确的 RunOutcome，只是不发 `run.degraded`）。
    degrade_run: Callable[[PhaseContext, tuple[TaskOutcome, ...], str], RunOutcome] | None = None
    telemetry: TelemetrySink | None = None
    # GOAL-011 EC-01：运行链能力步装配面（CapabilityDeps；None ⇒ 该步不启用）。
    capabilities: Any | None = None
    # WP-H：human gate 注册面。approvals 与 human_gated 同源注入（service 仅在
    # store 存在时给出非空 gate 集）；on_pause 把未执行 specs 交回 service 暂存。
    approvals: Any | None = None
    human_gated: frozenset[str] = frozenset()
    on_pause: Callable[[tuple[SessionSpec, ...]], None] | None = None
    # PLAN-048：协作式暂停信号（读 canonical run state）；剩余 specs 经 on_pause 暂存。
    pause_requested: Callable[[], bool] | None = None
    # GOAL-010 EC-04：会话期观测交回方（只在**真有观测**时调用——不发空事实）。
    on_observation: Callable[[RunSessionObservation], None] | None = None
    # GOAL-20261008-034 EC-01：**多轮循环**的驱动面（service 注入；None ⇒ 单遍语义
    # 逐字节不变）：`next_round()` / `resolve(round_index)`（懒展开，该轮的 specs）/ `record(...)`。
    round_driver: Any | None = None
    #: 单遍执行的**原始** specs 解析器（无循环时用它；有循环时由驱动按轮调用）。
    resolve_round: Callable[[int], tuple["SessionSpec", ...]] | None = None
    # GOAL-20261129-118 EC-02：L2 回边的运行状态（声明 + 每相迭代计数 + 判词日志）。
    # None（缺省）⇒ 任何判负都走既有 fail 路径，单遍语义逐字节不变。
    back_edges: Any | None = None
    #: GOAL-20261215-127 EC-03：项目预算策略（`budgets.yaml` 的 `BudgetPolicy`）。`None`
    #: ⇒ 未注入 ⇒ `budget_exhausted` 的硬限无法判；未声明该停止条件的相逐字不受影响。
    budget_policy: Any | None = None
    #: GOAL-20261220-131 EC-03：假设集存储（选择门任务落库 + 深度分析相读选中的候选）。
    hypothesis_store: Any | None = None
    #: GOAL-20261220-131 EC-04：环境自检视图（`environment_check.EnvironmentView`；None ⇒ 无该段）。
    environment_probe: Any | None = None
    #: GOAL-20261215-126 EC-06：本 run **尚未收口**的重入事实（有先写记录、无审计）。
    #: 非 None ⇒ 本遍是 resume 续回同一后缀；结束时写**恰一份** `iteration_audit`。
    pending_reentry: Any | None = None

    def emit(
        self,
        event_type: EventType,
        payload: dict[str, object],
        run_id: str,
        trace_id: str,
        task_id: str | None,
    ) -> None:
        if self.publish is not None:
            self.publish(event_type, payload, run_id, trace_id, task_id)

    def fail(self, run_id: str, message: str, system_failure: bool) -> RunOutcome:
        if self.fail_run is not None:
            return self.fail_run(run_id, message, system_failure)
        return RunOutcome(
            run_id=run_id,
            state=ResearchRunState.State.FAILED,
            message=message,
            system_failure=system_failure,
        )

    def degrade(
        self,
        ctx: PhaseContext,
        tolerated: tuple[TaskOutcome, ...],
        handoffs: dict[str, object],
    ) -> RunOutcome:
        """跑完全部剩余工作、但有被容忍的失败 ⇒ 收敛 `DEGRADED`（EC-03）。

        DEGRADED 是**非终态**："工作做完了，但有几条任务失败且契约声明容忍"——不冒充
        `SUCCEEDED`，也不把整条 run 判成 `FAILED`（那正是 `CONTINUE` 要避免的）。
        """
        message = (
            f"run completed with {len(tolerated)} tolerated failure(s) "
            f"under failure_policy on_task_failure={OnTaskFailure.CONTINUE}"
        )
        if self.degrade_run is not None:
            return self.degrade_run(ctx, tolerated, message)
        return RunOutcome(
            run_id=ctx.run_id,
            state=ResearchRunState.State.DEGRADED,
            message=message,
            tasks=(*tolerated,),
            manifest_digest=ctx.frozen_manifest_digest,
            handoff_digests=handoff_digests(handoffs),
            system_failure=False,
        )


@dataclass(frozen=True, slots=True)
class PhaseContext:
    """执行循环的输入面（参数对象，避免参数爆发）。"""

    command: StartRunCommand | None
    resolve_sessions: Callable[[], tuple[SessionSpec, ...]]
    frozen_manifest_digest: str
    trace_id: str
    run_id: str
    pending: tuple[SessionSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class TaskContext:
    """单任务上下文（参数对象，避免参数爆发）。"""

    task: ResearchTask
    contract: TaskContract
    spec_context: SessionSpecContext
    ctx: PhaseContext


__all__ = [
    "PhaseContext",
    "PhaseRunnerDeps",
    "SessionSpec",
    "TaskContext",
    "TaskExecutionFactory",
]
