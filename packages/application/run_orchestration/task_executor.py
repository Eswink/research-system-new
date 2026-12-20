"""单任务执行循环：lease 获取、heartbeat、会话执行、完成/取消。

at-least-once + idempotency（PORTS.md §1）：submit 由 WorkflowEngine
去重；retry 仅限 TransientPortError 且受 TaskContract.retry_policy 约束
（permanent 失败不重试——retry boundary）。

M7 恢复边界（诚实声明）：Port 为同步语义（M5 D2），run() 阻塞期间
进程内不产生心跳；心跳在会话执行前/后发送。lease TTL 必须大于单任务
执行上限，超出后由 recover_expired_leases 收敛（重启恢复路径）。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any

from packages.application.experiments.evidence_admission import ExperimentEvidenceResult
from packages.application.experiments.types import ExperimentExecutionOutcome
from packages.application.ports.agent_runtime import (
    AgentRuntime,
    AgentSessionResult,
)
from packages.application.ports.budget_ledger import BudgetLedger
from packages.application.ports.errors import (
    PermanentPortError,
    PortError,
    RetryNotDueError,
    TransientPortError,
)
from packages.application.ports.workflow_engine import (
    TaskCompletion,
    TaskLease,
    WorkflowEngine,
)
from packages.application.run_orchestration.session_run import (
    # `as` 同形 = 显式 re-export（mypy strict 只认这个形态；下游从本模块取这个名字）。
    ResumeManifestMismatchError as ResumeManifestMismatchError,
)
from packages.application.run_orchestration.session_run import (
    reask_if_unusable,
    run_session,
)
from packages.application.run_orchestration.usage_recording import record_attempt_usage
from packages.domain.enums import FailureCategory, TrustLabel
from packages.domain.models import LLMEndpoint, ModelDefinition
from packages.domain.roles import AgentSpec, RoleDefinition
from packages.domain.run import ResearchRun
from packages.domain.tasks import ResearchTask, RetryPolicy, TaskContract
from packages.domain.workspace import WorkspaceLease


@dataclass(frozen=True, slots=True)
class TaskExecutionResult:
    task: ResearchTask
    outcome: str
    session_result: AgentSessionResult | None = None
    experiment_outcome: ExperimentExecutionOutcome | None = None
    experiment_admission: ExperimentEvidenceResult | None = None
    #: GOAL-20261014-077 EC-02：契约声明 `report` 时，本任务由**报告汇编器**执行 ⇒
    #: 这里装它的产物（`report_task.ReportAdmission`；注解取 `Any` 以免 application 层
    #: 两个模块互相 import 成环）。缺省 `None` ⇒ 该任务不是报告汇编。
    report_outcome: Any | None = None
    #: GOAL-20261125-117 EC-03：契约声明 `audit` 时，本任务由**复现性审计器**执行 ⇒
    #: 这里装它的产物（`audit_task.AuditAdmission`；注解取 `Any` 避免 application
    #: 层两模块互相 import 成环）。缺省 `None` ⇒ 该任务不是审计。
    audit_outcome: Any | None = None
    #: GOAL-20261220-131 EC-03：契约声明 `hypothesis_selection` 时，本任务由确定性选择门
    #: 装配面执行 ⇒ 这里装它的产物（`hypothesis_selection.HypothesisSelectionAdmission`）。
    hypothesis_outcome: Any | None = None
    attempts: int = 1
    failure_category: FailureCategory | None = None
    message: str = ""
    #: 被拒文档（`manuscript` / `revision`；GOAL-119 EC-04）：判词「说谁就点谁」，
    #: 回边拒绝把这同一个值带进 `iteration_audit.document`。缺省 `None` ⇒ 无文档归属。
    document: str | None = None
    # 这次失败**不是终局**：durable 侧已经是 RETRY_SCHEDULED，下一次尝试要等
    # deadline，由派发方（run 级：resume / 控制面；worker 级：claim）再来取。
    # run 级据此把 run 停在 PAUSED 而不是判失败——FAILED 是终态，会把声明的重排
    # 变成孤儿（PLAN-20260915-081）。
    retry_deferred: bool = False
    #: GOAL-20261215-127 EC-02：审计执行体判「审计 payload 缺必需事实」时置真 ——
    #: `failure_or_deferred` 据此把这一失败映射为 `audit_incomplete`（有真生产者）。
    audit_incomplete: bool = False
    #: GOAL-20261215-127 EC-02：评审执行失败且类别是「评审模型不可用」时由
    #: `failure_or_deferred` 判出（不需要这里另置字段说）。
    #: GOAL-20261215-127 EC-11：本次尝试的回退审计（会话终态带回；无回退 ⇒ 空）。
    fallback_audits: tuple[Any, ...] = ()

    @property
    def succeeded(self) -> bool:
        return self.outcome == "SUCCEEDED"


@dataclass(frozen=True, slots=True)
class SessionSpecContext:
    """create_session 所需的领域装配（由 orchestration 层填充）。"""

    role: RoleDefinition
    agent: AgentSpec
    frozen_manifest_digest: str
    frozen_tool_set: tuple[str, ...] = field(default_factory=tuple)
    # EC-03（PLAN-20260919-109）：**执行目标**——这次会话要调用哪个 endpoint / 哪个
    # model。它此前只存在于 preflight 与 manifest，spec 不携带，于是真实 adapter 无从
    # 装配 LLM（生产把 3 参工厂塞给按 1 参调用的 SessionBuilder ⇒ 一调用就 TypeError）。
    # 在 catalog 在手的 orchestration 层解析，adapter 只消费、不反向依赖 catalog。
    # 凭据**值**不进 spec：只带 endpoint 自带的 `credential_ref`，值由 adapter 侧经
    # CredentialResolver 取。未解析出时保持 None ⇒ 真实 adapter **点名拒绝**，不静默
    # 拿空目标去装配；Fake 侧不看这两个字段，默认路径逐字节不变。
    endpoint: LLMEndpoint | None = None
    model: ModelDefinition | None = None
    # M15 债务清偿:phase 归属(观测 PHASE span 分组/父子链接用);缺省 "" 表示
    # 来源不携带 phase 信息(如 resume 重建路径)——此时 TASK 落回 RUN 父
    phase_id: str = ""
    # GOAL-20261101-103 EC-01：本相的**策略**（`ProtocolPhase.strategy` 的编译期原样透传）。
    # `phase.started` 的 payload 带它 ⇒ 读面知道「这一相是单智能体还是并行/映射归约」，
    # 不必回查协议正文。缺省 "" = 来源不携带相信息（与 `phase_id` 同一条语义）。
    phase_strategy: str = ""
    # GOAL-010 EC-02：本 phase **声明的输入制品 id**（源头是 `ProtocolPhase.inputs`，
    # 一个此前无消费者的槽位）。它随 spec 走到会话结果注册处，在那里被登记成
    # 「**非**模型自述」的来源：内容由 ArtifactStore 复核、digest 可重算。
    # 缺省空 = 该 phase 未声明输入 ⇒ 不产生来源 ⇒ `EVIDENCE_COVERAGE` **不会**被满足
    # （这是如实的失败，不是缺陷）。命名空间与模型产出**不相交**：模型产出恒为
    # `{task_id}:{name}`，工具结果是 `tool-result:...`，本处由组合根以独立前缀种入。
    declared_input_artifacts: tuple[str, ...] = field(default_factory=tuple)
    #: GOAL-20261125-117 EC-02 / W-6：**一次有界重问**的修正说明（缺省 None ⇒ 提示词
    #: 逐字节不变）。它随 spec 走，所以重问只是 `replace(spec_context, ...)` ——
    #: `run_session` 的形参个数不变。
    correction_prompt: str | None = None
    #: GOAL-20261129-118 EC-05：本相上一次被判负的**逐字正文**（L2 回边重入时由执行循环
    #: 注入；缺省 None ⇒ 提示词逐字节不变）。与 `correction_prompt` 不同：那是同一任务
    #: 的 L1 重问，这是相判负后重入上游相的 L2 判词。
    phase_rejection_prompt: str | None = None
    #: GOAL-20261129-118 EC-02/EC-05：本任务重入时**上一版任务的 owner id**。
    #: 非空 ⇒ 本任务产出的会话制品把 `supersedes` 指向上一次的同名制品（同一文档的新版），
    #: 报告相因此能沿链取到最新正文，而不是把两条制品判成「无法裁决」。
    #: 缺省 `None` ⇒ 既有语义（无父指针）。
    reentry_previous_owner: str | None = None
    #: GOAL-20261129-118 EC-05：本次会话的**检索上下文条数上限**（缺省 `None` ⇒ 装配器
    #: 的默认上限，§10 逐字不变）。L2 重入时由执行循环设为
    #: `retrieval_context.WIDE_RETRIEVAL_ITEMS` —— 判词点名了首跑窗口中看不到的条目。
    retrieval_max_items: int | None = None
    # GOAL-20261016-081 EC-04：跨相输入 `(产出方, 产物名, 性质)`；性质由产出方决定。
    cross_phase_inputs: tuple[tuple[str, str, TrustLabel], ...] = field(default_factory=tuple)
    # GOAL-011 EC-01：run-chain 能力所属 provider id（不进会话工具列表；缺省空 = 不变）。
    run_chain_tool_ids: tuple[str, ...] = field(default_factory=tuple)
    # GOAL-028 EC-01：会话工具绑定 `(provider_id, tool_name)`；缺省空 = 未声明。
    session_tool_bindings: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    # GOAL-20261008-034 EC-01：**本轮**的运行链调用声明（多轮循环按轮替换；空 = 沿用
    # 装配面那一批，既有语义逐字节不变）。
    round_calls: tuple[Any, ...] = field(default_factory=tuple)
    #: **上一轮**任务的制品前缀（`artifact_from_previous_round` 的收窄条件；执行期才知道）。
    previous_round_task_prefixes: tuple[str, ...] = field(default_factory=tuple)
    #: **上一轮**结果的可观察标识（`ids_from_previous_round` 的取值来源；GOAL-20261215-127
    #: EC-05 链式一跳）。缺省空 ⇒ 不注入（既有行为逐字节不变）。
    previous_round_ids: tuple[str, ...] = field(default_factory=tuple)
    #: GOAL-20261014-077 EC-02：本次 run 的领域实体（在场事实；缺省 None 不变）。
    run: "ResearchRun | None" = None
    #: GOAL-20261019-089 EC-02：本 run 所属项目的**研究方向**（canonical 声明事实）。
    #: 缺省 `None` = 未声明 ⇒ 提示词里没有那一段（既有形态逐字节不变）。
    direction: str | None = None
    #: GOAL-20261014-078 EC-01：检索内容进会话上下文（缺省 None ⇒ 不变）。
    retrieval_context: Any | None = None
    #: GOAL-20261018-082 EC-01：前序知识的装配结果（与 `retrieval_context` 并列；None ⇒ 无该段）。
    prior_knowledge: Any | None = None
    #: GOAL-20261217-129 EC-03：同一 program **上一轮**检索报告的有界摘录
    #: （`prior_retrieval.PriorRetrievalView`；只挂立题相，None ⇒ 无该段）。
    prior_retrieval: Any | None = None
    #: GOAL-20261020-091 EC-02：**被评对象**的装配结果（`review_material.ReviewMaterialView`）。
    #: 与前三段**并列**：前几段说「被要求做什么 / 已经知道什么 / 取回了什么」，这一段说
    #: 「你要判的是这一件东西」。缺省 `None` ⇒ 提示词逐字节等于既有形态。
    review_material: Any | None = None
    #: GOAL-20261022-093：上一轮评审结论（缺省 None ⇒ 提示词逐字节不变）。
    review_outcome: Any | None = None
    #: GOAL-20261029-100 EC-03：本次评审的逐条点表（缺省 None ⇒ 逐字不变）。
    review_points: Any | None = None
    #: GOAL-20261220-131 EC-03：选择门选中的假设集（深度分析相读它；缺省 None ⇒ 不变）。
    selected_hypothesis: Any | None = None
    #: GOAL-20261220-131 EC-04：本 run 环境自检视图（缺省 None ⇒ 提示词逐字不变）。
    environment: Any | None = None
    #: GOAL-105 EC-03：本相的**运行链调用参数**（源头是协议 phase 的 `run_chain_arguments`，
    #: 编译期原样透传）。`None` = 未声明 ⇒ 施加点回落到项目声明 / env / 默认。
    #: 本层只搬运；键的解释在 `phase_capabilities` 的施加点。
    run_chain_arguments: dict[str, object] | None = None
    #: GOAL-120 EC-01：本会话的**工作区租约**（装配前由组合根注入的分配面取得）。
    #: `None` = 本装配没有租约面 ⇒ 写/执行工具会点名拒绝（不静默创建）；
    #: `run_session` 在 `workspace_lease_required` 为真时**装配即拒**，不等到工具调用。
    workspace_lease: WorkspaceLease | None = None
    #: 本相是否声明了**需要租约**的能力（由策略 `requires_workspace_lease` 推出）。
    workspace_lease_required: bool = False
    #: GOAL-20261215-127 EC-11：**声明候选**（profile `fallback` 解析出的 `(endpoint, model)`）
    #: 与硬能力。缺省空 ⇒ 无候选 ⇒ 主目标瞬时失败时点名（既有行为逐字节不变）。
    fallback_candidates: tuple[tuple[Any, Any], ...] = field(default_factory=tuple)
    fallback_hard_capabilities: tuple[Any, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class ExecutionDeps:
    """执行循环所需的 Port 组合（composition root 注入）。"""

    engine: WorkflowEngine
    runtime: AgentRuntime
    # M15:失败路径记账需要 BudgetLedger;None 时失败不落账(既有行为)
    budget: BudgetLedger | None = None


def _retry_policy(contract: TaskContract) -> RetryPolicy:
    return contract.retry_policy or RetryPolicy(max_attempts=1)


def _retryable(error: PortError, policy: RetryPolicy) -> bool:
    if not isinstance(error, TransientPortError):
        return False
    if error.failure_category is None:
        return False
    if policy.retryable_categories and error.failure_category not in policy.retryable_categories:
        return False
    return True


def execute_task(
    deps: ExecutionDeps,
    task: ResearchTask,
    contract: TaskContract,
    spec_context: SessionSpecContext,
    trace_id: str,
) -> TaskExecutionResult:
    """执行单个任务：submit → lease → heartbeat → session → complete。

    返回 TaskExecutionResult；业务失败（会话 FAILED / 验收拒绝）以
    outcome=FAILED 表达，不是系统异常。系统级 permanent 失败直接抛出。

    **一次尝试一套账**（PLAN-20260915-080）：尝试序号取 durable 的交付代次
    （`lease.fence`），每一次尝试失败都先 `complete(FAILED, category)` 落账，再由 durable
    判据决定重排/死信。收口前这里用局部计数、每次交付都能"再来一遍预算"——实测
    `max_attempts=3` 在 3 次交付下执行了 9 次，退避声明也管不住这个循环。
    """
    engine = deps.engine
    engine.submit(task, contract)
    policy = _retry_policy(contract)
    while True:
        acquired = _acquire_or_fail(engine, task)
        if isinstance(acquired, _AcquireFailure):
            return _refused(task, acquired)
        lease = acquired
        attempt = max(lease.fence, 1)
        current = _with_attempt(task, attempt, lease.lease_id)
        outcome = _attempt_once(
            _AttemptInputs(deps, contract, spec_context, trace_id), current, lease
        )
        if isinstance(outcome, TaskExecutionResult):
            return outcome
        if attempt >= policy.max_attempts:
            # 不在此处记账：`_attempt_once` 已为这一次 attempt 记过账（同 attempt 号 →
            # 同 entry_id；再记会撞 duplicate usage entry，M15 BLOCKER-5）。
            # 耗尽这一事实由返回值的 message 表达，不需要第二条 ledger entry。
            return _task_failed(
                current, attempt, outcome.category, outcome.message or "retry budget exhausted"
            )
        if contract.retry_delay(attempt=attempt) > timedelta(0):
            # 声明了退避 ⇒ **不**在这个进程里等，把下一次尝试交回派发方
            # （PLAN-20260915-080）：deadline 是 durable 的事实，进程内自旋会绕过它。
            return _task_failed(
                current,
                attempt,
                outcome.category,
                "retry deferred to the dispatcher",
                deferred=True,
            )


@dataclass(frozen=True, slots=True)
class _Retryable:
    """这次尝试以可重试的失败结束（已经落账）；调用方决定还要不要再试一次。

    `message` 非空 = 这次失败带**必须保留的可归因文本**（回退拒绝 / 回退审计）：
    预算耗尽时用它而不是历史的 `retry budget exhausted`，否则「无候选 ⇒ 点名」
    会在执行层被抹掉。普通瞬时失败保持 `None`（既有消息逐字不变）。
    """

    category: FailureCategory | None
    message: str | None = None


@dataclass(frozen=True, slots=True)
class _AttemptInputs:
    """单次尝试的输入面（参数对象）。"""

    deps: ExecutionDeps
    contract: TaskContract
    spec_context: SessionSpecContext
    trace_id: str


def _attempt_once(
    inputs: _AttemptInputs,
    task: ResearchTask,
    lease: TaskLease,
) -> TaskExecutionResult | _Retryable:
    """单次尝试：heartbeat → session → complete。

    失败一律先落账（`complete` 带上失败类别），再返回 `_Retryable` 表示"还可以再试"。
    收口前这条路径直接返回 None 且**从不 complete**：任务停在 LEASED，durable 的重排/
    死信/退避判据一个都够不着（PLAN-20260915-080）。
    """
    engine = inputs.deps.engine
    live = lease
    try:
        live = engine.heartbeat(lease)
        result = run_session(
            inputs.deps.runtime, task, inputs.contract, inputs.spec_context, inputs.trace_id
        )
        result = reask_if_unusable(
            inputs.deps.runtime, task, inputs.contract, inputs.spec_context, inputs.trace_id, result
        )
        outcome = "SUCCEEDED" if result.status == "SUCCEEDED" else "FAILED"
        engine.complete(live, TaskCompletion(task_id=task.id.value, outcome=outcome))
        return TaskExecutionResult(
            task=task,
            outcome=outcome,
            session_result=result,
            attempts=task.attempt,
            message=result.message or "",  # EC-02（117）：消息必须往上传，否则失败不可归因
            fallback_audits=tuple(getattr(result, "fallback_audits", ()) or ()),
        )
    except TransientPortError as error:
        return _transient_outcome(inputs, task, live, error)
    except PermanentPortError as error:
        return _permanent_outcome(inputs, task, live, error)


def _audits_of(error: PortError) -> tuple[Any, ...]:
    """失败错误上挂的回退审计（GOAL-20261215-127 EC-11；无审计 ⇒ 空元组）。"""
    return tuple(getattr(error, "fallback_audits", ()) or ())


def _transient_outcome(
    inputs: _AttemptInputs, task: ResearchTask, live: TaskLease, error: TransientPortError
) -> TaskExecutionResult | _Retryable:
    """瞬时失败的落账与处置（可重试 ⇒ `_Retryable`，否则点名失败）。"""
    record_attempt_usage(
        inputs.deps.budget, task, task.attempt, _failure_reason(error.failure_category)
    )
    if not _retryable(error, _retry_policy(inputs.contract)):
        _complete_attempt(inputs, live, error.failure_category)
        return _task_failed(
            task,
            task.attempt,
            error.failure_category,
            str(error),
            fallback_audits=_audits_of(error),
        )
    # 可重试：把这次失败**落账**（带类别），让 durable 判据决定重排/死信——
    # 是否在同一次调用里继续下一轮由 execute_task 按处置结果决定。
    _complete_attempt(inputs, live, error.failure_category)
    return _Retryable(category=error.failure_category, message=_kept_failure_text(error))


def _kept_failure_text(error: PortError) -> str | None:
    """回退相关失败的原文（其它瞬时失败 ⇒ `None`，消息逐字不变）。"""
    from packages.application.model_relay.fallback import FALLBACK_UNAVAILABLE_MARKER

    if _audits_of(error) or FALLBACK_UNAVAILABLE_MARKER in str(error):
        return str(error)
    return None


def _permanent_outcome(
    inputs: _AttemptInputs, task: ResearchTask, live: TaskLease, error: PermanentPortError
) -> TaskExecutionResult:
    """永久失败的落账与点名失败（带回退审计，若有）。"""
    record_attempt_usage(
        inputs.deps.budget, task, task.attempt, _failure_reason(error.failure_category)
    )
    _complete_attempt(inputs, live, error.failure_category)
    return _task_failed(
        task,
        task.attempt,
        error.failure_category,
        str(error),
        fallback_audits=_audits_of(error),
    )


def _complete_attempt(
    inputs: _AttemptInputs, lease: TaskLease, category: FailureCategory | None
) -> None:
    """把这次失败的尝试落账（失败类别交给 durable 判据）。

    收口前失败路径**从不** complete：任务停在 LEASED、durable 侧看不到失败，
    `RETRY_SCHEDULED`/`DEAD_LETTER`/退避一个都够不着（PLAN-20260915-080）。

    传进来的必须是**当前**租约：heartbeat 会轮换 `lease_id`（M14 fencing），失败发生在
    心跳之后 ⇒ 手里的旧租约已经作废。
    """
    inputs.deps.engine.complete(
        lease,
        TaskCompletion(task_id=lease.task_id, outcome="FAILED", failure_category=category),
    )


def _failure_reason(category: FailureCategory | None) -> str | None:
    """failure category → ledger `unavailable_reason`；None 保持 None（不写字面量）。"""
    return category.value if category is not None else None


@dataclass(frozen=True, slots=True)
class _AcquireFailure:
    """拿不到 lease 的两种情形：**还没到期**（可以再停）与真的交付不了。"""

    message: str
    not_due: bool = False


def _refused(task: ResearchTask, failure: _AcquireFailure) -> TaskExecutionResult:
    """acquire 被拒：没到 deadline ⇒ 交回派发方停车；其余安全收敛（不传播崩溃）。"""
    if failure.not_due:
        return _task_failed(task, max(task.attempt, 1), None, failure.message, deferred=True)
    return _task_failed(
        task, max(task.attempt, 1), None, failure.message or "task already delivered"
    )


def _acquire_or_fail(engine: WorkflowEngine, task: ResearchTask) -> TaskLease | _AcquireFailure:
    """获取 lease 或把拒绝原因交回调用方；**不在这里**决定 run 的生死。"""
    try:
        return engine.acquire_lease(task.id.value)
    except RetryNotDueError as error:
        return _AcquireFailure(str(error), not_due=True)
    except PermanentPortError as error:
        return _AcquireFailure(str(error))


def _task_failed(  # noqa: PLR0913 - 失败事实逐项来自调用方（+ 回退审计）
    task: ResearchTask,
    attempts: int,
    failure_category: FailureCategory | None,
    message: str,
    *,
    deferred: bool = False,
    fallback_audits: tuple[Any, ...] = (),
) -> TaskExecutionResult:
    return TaskExecutionResult(
        task=task,
        outcome="FAILED",
        attempts=attempts,
        failure_category=failure_category,
        message=message,
        retry_deferred=deferred,
        fallback_audits=fallback_audits,
    )


def _with_attempt(task: ResearchTask, attempt: int, lease_id: str) -> ResearchTask:
    return replace(task, attempt=attempt, lease_id=lease_id)
