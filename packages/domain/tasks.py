"""Task / Handoff 域实体定义。

来源：docs/architecture/TASK_HANDOFF.md、docs/architecture/DOMAIN_MODEL.md、
schemas/task-contract.schema.json、schemas/handoff-bundle.schema.json。
LLM 不能自行宣布验收通过；副作用绑定 task_id + attempt + operation_key。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from packages.domain.core import ID, Digest, Timestamp
from packages.domain.enums import (
    AcceptanceCriterionType,
    ComparisonOperator,
    FailureAction,
    FailureCategory,
    MemoryTier,
    MemoryType,
    TaskKind,
)
from packages.domain.failure_policy import FailurePolicyView, failure_policy_view
from packages.domain.state_machines import ResearchTaskState

# 失败处置 → 落库状态（RETRY 走 RETRY_SCHEDULED，不在这张表里）。
_FAILURE_STATUS = {
    FailureAction.FAIL: ResearchTaskState.State.FAILED,
    FailureAction.DEAD_LETTER: ResearchTaskState.State.DEAD_LETTER,
}


@dataclass(frozen=True, slots=True)
class FailureDisposition:
    """一次完成的落库处置：写成什么状态、做了什么动作、要不要重排。"""

    status: str
    action: FailureAction
    retrying: bool


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int
    retryable_categories: list[FailureCategory] = field(default_factory=list)
    # 退避（PLAN-20260915-079）：`backoff_seconds` 是指数退避的**基数**，第 n 次尝试失败后
    # 等 `min(base * 2^(n-1), max_backoff_seconds)`。两个字段都可空 —— 不写就是"立即重排"，
    # 与退避字段出现之前完全一致（既有契约不受影响）。
    backoff_seconds: int | None = None
    max_backoff_seconds: int | None = None

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.backoff_seconds is not None and self.backoff_seconds < 0:
            raise ValueError("backoff_seconds must be >= 0")
        if self.max_backoff_seconds is not None and self.max_backoff_seconds < 0:
            raise ValueError("max_backoff_seconds must be >= 0")
        if (
            self.backoff_seconds is not None
            and self.max_backoff_seconds is not None
            and self.max_backoff_seconds < self.backoff_seconds
        ):
            # 否则 cap 会静默压低基数（写的是 30s 上限、5s 基数却得到 5s 上限）。
            raise ValueError("max_backoff_seconds must be >= backoff_seconds")


@dataclass(frozen=True, slots=True)
class AcceptanceCriterion:
    """验收标准；结构化参数与 schemas/task-contract.schema.json 的 acceptanceCriterion 对齐。

    `description`/`target` 为向后兼容的展示字段；求值语义以 type 与结构化参数为准
    （见 packages/domain/acceptance.py）。
    """

    type: AcceptanceCriterionType
    description: str = ""
    target: str | None = None
    artifact: str | None = None
    minimum_sources: int | None = None
    # 「满足覆盖的来源里，至少要有几条是**系统取得**（`TrustLabel.RETRIEVED`）」
    # （GOAL-011 EC-02）。缺省 `None` ⇒ 不加这条要求，`EVIDENCE_COVERAGE` 的既有行为
    # **逐字不变**；声明了才会多受一条**更严**的性质判据——判的是**性质分类下的计数**，
    # 不是总数 ⇒「计数 ≥ 1」不能代替来源性质。
    minimum_retrieved_sources: int | None = None
    # 「本任务**自己的**工具证据至少要有几条」（GOAL-20261020-090）。缺省 `None` ⇒ 不加
    # 这条要求，`EVIDENCE_COVERAGE` 的既有行为**逐字不变**。
    #
    # 与前两维**正交**（判的是另一个面）：
    # * `minimum_sources` 数「非自身来源」—— 跨相输入也算（它确实非自产）；
    # * `minimum_retrieved_sources` 数这些来源里**性质**为 `RETRIEVED` 的条数，而跨相输入的
    #   `trust_label` 由**产出方**的声明推导（`producer_trust_label`）⇒ 一个「声明了
    #   run_chain、但本次并未真的执行任何检索调用」的会话格会被推成 `RETRIEVED`
    #   （GOAL-089 `W-6` 实测）⇒ 性质边**可能**被一条与被测能力无关的跨相边喂饱；
    # * 本维度只数**带 `tool_refs` 的证据**（工具证据登记时必然带 provider/tool 引用，
    #   跨相输入的 `tool_refs` 为空）⇒ 它问的是「**本任务**真的调用过工具吗」。
    #
    # 因此它是「检索真的发生了」这件事**不被间接满足**的那一维。
    minimum_tool_evidences: int | None = None
    metric: str | None = None
    operator: ComparisonOperator | None = None
    threshold: Decimal | None = None
    evaluator: str | None = None

    def __post_init__(self) -> None:
        if self.minimum_sources is not None and self.minimum_sources < 0:
            raise ValueError("minimum_sources must be >= 0")
        if self.minimum_retrieved_sources is not None and self.minimum_retrieved_sources < 0:
            raise ValueError("minimum_retrieved_sources must be >= 0")
        if self.minimum_tool_evidences is not None and self.minimum_tool_evidences < 0:
            raise ValueError("minimum_tool_evidences must be >= 0")


@dataclass(frozen=True, slots=True)
class ExperimentExecutionSpec:
    """契约声明：本任务的工作**不是一次会话**，而是由**既有沙箱实验后端**跑一次实验。

    GOAL-011 EC-03。与 phase 级的 `CapabilityExecution`（「能力由谁执行」）同形，这里声明的
    是**任务级**的同一个问题：「这件工作由谁执行」。**声明缺席 = 会话**（既有语义逐字保持）。

    声明是**承诺**，不是提示：派发方读到它就**不得**把该任务交给模型会话；装配方没把实验
    执行链接进来时，该任务以**点名拒绝**收敛（fail-closed），**不**静默回退到会话——
    否则「声明了实验」与「真的做了实验」会分叉。

    字段只放**装配方无法自行决定**的量（跑哪个脚本、用哪个已 pin 的镜像）；工作区、会话
    id、种子属于装配上下文，不进契约。`script` / `image` 允许为空：**非空的声明本身就是**
    「本任务由沙箱实验后端执行」这条事实，具体脚本可由装配上下文给出——但给了就**必须**照用
    （装配方不得覆盖契约 pin 的量）。
    """

    script: str = ""
    image: str = ""
    command: str = "python experiment.py"
    timeout_seconds: int = 180
    #: GOAL-20261201-120 EC-04：本合约**接受计划撰写的脚本**（`script_source: authored`）。
    #: 这是**冻结前的门**：声明了它而本 run 没有显式 acceptance ⇒ 拒冻（`freeze_manifest`）。
    #: 缺省 `False` ⇒ 既有契约逐字不变。
    authored: bool = False

    def __post_init__(self) -> None:
        if not self.command:
            raise ValueError("experiment command must not be empty")
        if self.timeout_seconds < 1:
            raise ValueError("experiment timeout_seconds must be >= 1")


@dataclass(frozen=True, slots=True)
class AuditSpec:
    """契约声明：本任务的工作**不是一次会话**，而是由**复现性审计器**按持久事实产出审计。

    GOAL-20261125-117 EC-03。与 `ReportAssemblySpec` **同形同层**（都是任务级的「这件工作
    由谁执行」），但**另立一个类型**：报告汇编说的是「把本 run 的事实装成报告」，审计说的是
    「为本 run 出一份**可复检**的复现性凭证（manifest digest / 证据 id / 复检命令 / 指纹
    状态）」。两者产出不同、判定不同，共用类型会让读面分不清拿到了哪一种。

    本类型刻意**不带输入字段**：审计的输入是本 run 已落库的事实，装配方无从在契约里写死。

    声明是**承诺**：派发方读到它就**不得**把该任务交给模型会话；装配方没把审计器接进来时
    该任务以**点名拒绝**收敛（fail-closed），不静默回退到会话。
    """

    declared: bool = True
    timeout_seconds: int | None = None

    def __post_init__(self) -> None:
        if not self.declared:
            raise ValueError("an audit declaration must be declared (empty mapping means 'audit')")
        if self.timeout_seconds is not None and self.timeout_seconds < 1:
            raise ValueError("audit timeout_seconds must be >= 1")


@dataclass(frozen=True, slots=True)
class ReportAssemblySpec:
    """契约声明：本任务的工作**不是一次会话**，而是由**报告汇编器**按持久事实汇出报告。

    GOAL-20261014-077 EC-02。与 `ExperimentExecutionSpec` **同形同层**（都是任务级的
    「这件工作由谁执行」），但**另立一个类型**而不是复用它：那个类型的字段名（`script` /
    `image` / `command`）说的是**沙箱实验**，拿它来声明「汇编一份报告」是语义错配 ——
    读者会以为跑了容器。本类型刻意**不带任何字段**：报告的输入是**本 run 已落库的事实**
    （来源 / 指标 / 判词），全部经既有读面取得，装配方**无从**在契约里写死它们。

    声明是**承诺**，不是提示：派发方读到它就**不得**把该任务交给模型会话；装配方没把
    汇编器接进来时，该任务以**点名拒绝**收敛（fail-closed），**不**静默回退到会话 ——
    否则「声明了汇编」与「真的汇编了」会分叉，而 run 仍会显示成功（与实验侧同一条纪律）。
    """

    #: 本类型**不承载报告输入**是刻意的：见 docstring。只留一个**已声明**哨兵
    #: （`ExperimentExecutionSpec` 的 `{}` 同形）与一个可选的执行上界。
    declared: bool = True
    timeout_seconds: int | None = None

    def __post_init__(self) -> None:
        if not self.declared:
            raise ValueError("report assembly declaration must not be empty")
        if self.timeout_seconds is not None and self.timeout_seconds < 1:
            raise ValueError("report assembly timeout_seconds must be >= 1")


@dataclass(frozen=True, slots=True)
class HypothesisSelectionSpec:
    """契约声明：本任务把本 run 的假设集**落库**并把候选挂到**选择门**（GOAL-131 EC-03）。

    与 `report` / `audit` 同形同层（任务级「谁执行」）：`hypothesis_selection` 选中那一步
    由**确定性装配面**记录 `HypothesisSet`（读本 run 的 `hypothesis_candidates` /
    `hypothesis_scores` / `hypothesis_selection` 三块制品 → `HypothesisStore.save`），
    并把它登记为选择门（审批上下文列出候选；用户裁决可指定 `selected_id`）。
    """

    declared: bool = True
    timeout_seconds: int | None = None
    #: 本任务被**显式声明为选择门相位**（协议/合约面读它）；缺省 `True` 与 declared 同义。
    requires_user_selection: bool = True

    def __post_init__(self) -> None:
        if not self.declared:
            raise ValueError("hypothesis_selection declaration must not be empty")
        if self.timeout_seconds is not None and self.timeout_seconds < 1:
            raise ValueError("hypothesis_selection timeout_seconds must be >= 1")


@dataclass(frozen=True, slots=True)
class MemoryExportSpec:
    """契约声明：本任务的产出**可晋升进治理记忆档**（GOAL-20261114-113 EC-02）。

    与 `experiment` / `report` **不同类**：那两个是**排他执行体**槽位（「这件工作由谁
    执行」），本字段是**授权声明**（「本任务的产出可进长期记忆」）—— 不是执行体，
    **不参与**两者的排他校验，可与其中任一同场声明。

    缺省 `None` ⇒ **不晋升**（既有合约的行为逐字不变 —— 「没声明就没这条通道」，
    不是「拒绝」）。声明在场也**不放宽**记忆门（`gate.py` 的 `_CURATOR_TIERS` 与
    curator 判定逐字保留）：编排层读到声明后以 `curator_approved=True` **代表合约**
    提交，授权来源就是本声明。

    `confidence` 用 **`Decimal`**（不是 float）：本声明随 `TaskContract` 进入
    CompiledRunPlan 与 RunManifest，canonical 序列化（`domain.serialization`）
    **拒绝 float** —— GOAL-113 实测 `float is not allowed in canonical serialization`
    让整条链的 manifest digest 判红；`Decimal` 是既有 canonical 词表的一员
    （`budget` 同型）。
    """

    tier: MemoryTier = MemoryTier.PROJECT
    kind: MemoryType = MemoryType.FACT
    confidence: Decimal = Decimal("0.8")

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0, 1]")


@dataclass(frozen=True, slots=True)
class ReaskSpec:
    """交付物**形状违约**时的有界重问声明（GOAL-20261129-118 EC-06）。

    缺省（`reask is None`）⇒ 既有行为：**恰一次**重问，第二次仍违约就原样返回、由下游
    验收门判负（逐字不变）。声明在场 ⇒ 上限 = `max_retries`（重问次数，`>= 1`），
    每次重问**一次列出全部**形状违约，用尽后以「重试耗尽」点名失败（与「无进展」分开）。
    """

    max_retries: int = 1

    def __post_init__(self) -> None:
        if self.max_retries < 1:
            raise ValueError("reask max_retries must be >= 1")


@dataclass(frozen=True, slots=True)
class TaskContract:
    id: str
    version: str
    purpose: str
    required_capabilities: list[str] = field(default_factory=list)
    input_schema: str | None = None
    output_schema: str | None = None
    required_artifacts: list[str] = field(default_factory=list)
    acceptance_criteria: list[AcceptanceCriterion] = field(default_factory=list)
    budget: dict[str, Decimal | None] = field(default_factory=dict)
    timeout_seconds: int | None = None
    retry_policy: RetryPolicy | None = None
    failure_policy: dict[str, str | bool | int | list[str]] = field(default_factory=dict)
    idempotency_scope: str = "task"
    #: GOAL-011 EC-03：非空 ⇒ 本任务交给**沙箱实验后端**执行（`ExperimentExecutionSpec`）。
    #: 缺省 `None` ⇒ 会话语义（既有行为逐字不变）。
    experiment: ExperimentExecutionSpec | None = None
    #: GOAL-20261014-077 EC-02：非空 ⇒ 本任务交给**报告汇编器**执行
    #: （`ReportAssemblySpec`）。它必须是**排他**的：两个执行体声明同时在场会让
    #: 「谁执行」不可判（派发方只能猜一个）—— `__post_init__` 点名拒绝。
    #: 缺省 `None` ⇒ 会话语义（既有行为逐字不变）。
    report: ReportAssemblySpec | None = None
    #: GOAL-20261125-117 EC-03：非空 ⇒ 本任务交给**复现性审计器**执行（`AuditSpec`）。
    #: 与 `experiment` / `report` 三向互斥（见 `__post_init__`）：三个执行体同时在场会让
    #: 「谁执行」不可判。缺省 `None` ⇒ 会话语义（既有行为逐字不变）。
    audit: AuditSpec | None = None
    #: GOAL-20261114-113 EC-02：非空 ⇒ 本任务的产出可晋升进治理记忆档
    #: （`MemoryExportSpec`）。这是**授权声明**而非执行体：不参与 `experiment` /
    #: `report` 的排他校验；声明只给编排层「以 `curator_approved=True` 代表合约提交」
    #: 的授权，记忆门本身不放宽。缺省 `None` ⇒ 不晋升（既有行为逐字不变）。
    memory_export: MemoryExportSpec | None = None
    #: GOAL-20261129-118 EC-06：交付物形状违约的有界重问（缺省 `None` ⇒ 既有的一次）。
    reask: ReaskSpec | None = None
    #: GOAL-20261220-131 EC-03：非空 ⇒ 本任务由**假设选择门装配面**执行（把选中的
    #: `HypothesisSet` 落库并登记选择门审批）；缺省 `None` ⇒ 会话语义（既有行为逐字不变）。
    hypothesis_selection: HypothesisSelectionSpec | None = None

    @property
    def runs_a_session(self) -> bool:
        """三个执行体声明**全缺席** ⇒ 本任务由**会话**执行（GOAL-120 EC-03）。

        这是 `task_dispatch.dispatch_task_execution` 最后那条分支的**同一判据**：报告 /
        实验 / 审计任一在场都由对应执行体接管，会话只是缺省。预检读它来回答「这个相
        真的会建会话吗」—— 不真的建会话的相，其会话工具面不构成运行期风险面。
        """
        return (
            self.report is None
            and self.experiment is None
            and self.audit is None
            and self.hypothesis_selection is None
        )

    def failure_policy_view(self) -> FailurePolicyView:
        """这份契约声明的失败策略**实际被消费**的部分（GOAL-004 cycle 3 = EC-03）。

        自由 dict 的代价是"写了没人消费也没人知道"；这里把它收敛成冻结视图：
        能消费的键给取值（本轮只有 run 级 `on_task_failure`），不能消费的键进
        `unhonored` 由文档点名。取值非法 ⇒ `ValueError`（响亮，不静默回退）。
        """
        return failure_policy_view(self.failure_policy)

    def disposition(
        self, *, outcome: str, attempt: int, category: FailureCategory | None
    ) -> FailureDisposition:
        """一次完成的**落库处置**：写成什么状态、做了什么动作、要不要重排。

        成功/失败只在这里分叉一次，两个 adapter 直接用结果写库，各自不再有第二套 if。
        """
        if outcome == "SUCCEEDED":
            return FailureDisposition(
                status=ResearchTaskState.State.SUCCEEDED, action=FailureAction.FAIL, retrying=False
            )
        action = self.decide_failure(attempt=attempt, category=category)
        if action is FailureAction.RETRY:
            return FailureDisposition(
                status=ResearchTaskState.State.RETRY_SCHEDULED, action=action, retrying=True
            )
        return FailureDisposition(status=_FAILURE_STATUS[action], action=action, retrying=False)

    def decide_failure(self, *, attempt: int, category: FailureCategory | None) -> FailureAction:
        """一次**失败**的完成该被怎么处置（纯函数，两个 adapter 共用同一判据）。

        规则（顺序即优先级）：

        1. 没有 `retry_policy`，或本次完成**没有给出失败类别** ⇒ `FAIL`。
           没有类别就无从判断"这类失败可不可重试"，默认不重试（保守）。
        2. 类别不在 `retryable_categories` 里 ⇒ `FAIL`。
        3. 类别可重试且 `attempt < max_attempts` ⇒ `RETRY`。
        4. 类别可重试但次数已用尽 ⇒ `DEAD_LETTER`（不再自动重试，等人工恢复）。

        `attempt` 是**本次**尝试的序号（从 1 开始）。退避时延不在这里：见
        `retry_delay`（同一份策略，纯函数）。
        """
        policy = self.retry_policy
        if policy is None or category is None:
            return FailureAction.FAIL
        if category not in policy.retryable_categories:
            return FailureAction.FAIL
        if attempt < policy.max_attempts:
            return FailureAction.RETRY
        return FailureAction.DEAD_LETTER

    def retry_delay(self, *, attempt: int) -> timedelta:
        """第 `attempt` 次尝试失败、决定重排后，**等多久**再交付下一次（纯函数）。

        规则：`min(backoff_seconds * 2^(attempt-1), max_backoff_seconds)`；
        没有 `retry_policy`、没写 `backoff_seconds`、或基数为 0 ⇒ 零时延
        （= 退避字段出现之前的行为）。上限只封顶、不压低基数。

        时延由 Domain 算、由 adapter 落库（`tasks.retry_at`）：两个 adapter 各自
        "什么时候能再 claim"的判断必须来自同一个数，否则 SQLite 与 PG 会漂移。
        """
        policy = self.retry_policy
        if policy is None or not policy.backoff_seconds:
            return timedelta(0)
        if attempt < 1:
            raise ValueError("attempt must be >= 1")
        seconds = policy.backoff_seconds * (2 ** (attempt - 1))
        if policy.max_backoff_seconds is not None:
            seconds = min(seconds, policy.max_backoff_seconds)
        return timedelta(seconds=seconds)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("task contract id must not be empty")
        if not self.version:
            raise ValueError("task contract version must not be empty")
        if not self.purpose:
            raise ValueError("task contract purpose must not be empty")
        if not self.acceptance_criteria:
            raise ValueError("task contract must declare at least one acceptance criterion")
        if self.timeout_seconds is not None and self.timeout_seconds < 1:
            raise ValueError("timeout_seconds must be >= 1")
        bodies = [
            name
            for name, present in (
                ("experiment", self.experiment is not None),
                ("report", self.report is not None),
                ("audit", self.audit is not None),
                ("hypothesis_selection", self.hypothesis_selection is not None),
            )
            if present
        ]
        if len(bodies) > 1:
            # 多个执行体声明同时在场 ⇒ 「谁执行」不可判。点名拒绝，不猜一个：
            # 猜错的方向（挑实验去代表报告）会让 run「成功」而报告根本没被汇编。
            raise ValueError(
                "task contract must not declare more than one execution body "
                f"({', '.join(bodies)}): 'which body executes this work' would be undecidable"
            )


@dataclass(frozen=True, slots=True)
class ResearchTask:
    id: ID
    run_id: ID
    phase_run_id: ID | None = None
    contract_id: str | None = None
    assigned_agent_id: str | None = None
    status: str = ResearchTaskState.State.CREATED
    priority: int = 0
    attempt: int = 1
    idempotency_key: str | None = None
    lease_id: str | None = None
    # M16（ADR-0027）：默认 AGENT_SESSION 向后兼容；EXECUTION 为远程 worker
    # 可 claim 的一次性执行作业。partition/required_capability 是 claim 过滤
    # 投影（所有权权威仍是 leases 行），非分区权威。
    kind: TaskKind = TaskKind.AGENT_SESSION
    partition: int | None = None
    required_capability: str | None = None

    def __post_init__(self) -> None:
        if self.priority < 0:
            raise ValueError("priority must be non-negative")
        if self.attempt < 1:
            raise ValueError("attempt must be >= 1")
        if self.attempt > 1 and self.lease_id is None:
            raise ValueError("retried task must carry a lease_id")
        if not isinstance(self.kind, TaskKind):
            object.__setattr__(self, "kind", TaskKind(self.kind))
        if self.partition is not None and self.partition < 0:
            raise ValueError("partition must be non-negative")
        if self.required_capability is not None and not self.required_capability.strip():
            raise ValueError("required_capability must be non-empty when present")


@dataclass(frozen=True, slots=True)
class HandoffBundle:
    task_id: ID
    producer: str
    summary: str
    digest: Digest
    created_at: Timestamp = field(default_factory=Timestamp.now)
    producer_agent_id: str | None = None
    producer_role_id: str | None = None
    structured_output: dict[str, object] = field(default_factory=dict)
    artifact_refs: list[str] = field(default_factory=list)
    claim_refs: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    decision_refs: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    known_failures: list[str] = field(default_factory=list)
    recommended_next_actions: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.producer:
            raise ValueError("handoff producer must not be empty")
        if not self.summary:
            raise ValueError("handoff summary must not be empty")
