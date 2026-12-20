"""Research Protocol 编译与 Preflight 的 Domain 契约。

来源：docs/architecture/RESEARCH_PROTOCOL.md、docs/architecture/DOMAIN_MODEL.md、
schemas/protocol.schema.json、schemas/compiled-run-plan.schema.json、
schemas/preflight-report.schema.json。
本层只定义不可变值对象与不变量；编译、资源查询和执行属于外层。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from packages.domain.budget import BudgetReservation
from packages.domain.core import Digest, Money, Version
from packages.domain.enums import GateType, ModelCapability, TrustLabel
from packages.domain.serialization import digest_of
from packages.domain.team_plan import PhaseAssignment, RoleActivationRecord


class PreflightStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"


class FindingSeverity(StrEnum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class PhaseStrategy(StrEnum):
    DETERMINISTIC = "deterministic"
    PARALLEL_AGENTS = "parallel_agents"
    MAP_REDUCE = "map_reduce"
    POPULATION_SEARCH = "population_search"
    ITERATIVE_OPTIMIZER = "iterative_optimizer"
    SINGLE_AGENT = "single_agent"


class CapabilityExecution(StrEnum):
    """phase 的能力**由谁执行**（GOAL-011 EC-01）。

    - `SESSION`（缺省）：能力作为**会话工具**暴露给模型——这是既有语义，
      缺省值必须逐字节保持它，否则「文档没写」与「文档写了 session」会分叉。
    - `RUN_CHAIN`：能力由**运行链**执行、**不**暴露为会话工具。它**仍然**进
      `tool_requirements` 与 `frozen_tool_set`（preflight 检查、策略判定、
      冻结面一字不减），只是不进会话的工具列表 ⇒ 这是**声明化排除**，
      不是静默丢弃：声明缺席的名字依旧会因「未注册」被点名拒绝。
    """

    SESSION = "session"
    RUN_CHAIN = "run_chain"


@dataclass(frozen=True, slots=True)
class SessionToolBinding:
    """phase 声明的**会话工具绑定**：某个 provider 的会话工具用哪个 SDK 工具名装配。

    为什么需要显式声明（而不是拿 provider id 直接当工具名）：会话工具名会被 SDK 的
    registry 按名解析，而 registry 里的名字来自**工具实现自己**（`ToolDefinition.name`
    由类名派生）。provider id（如 `m12_artifact`）与 SDK 工具名（如 `artifact_read`）
    是**两个不同的名字空间**；把前者直接当后者用，只会得到「未注册」的点名失败
    ——这正是 GOAL-028 建档时实测到的生产缺口。所以绑定必须是**显式事实**，
    由本声明承载，并在缺声明时**点名失败**而不是猜。

    边界（AGENTS.md §5）：本类型只装**字符串**，OpenHands/sdk 的类型不进 Domain；
    「哪个工具名对应哪个实现」是装配方的事（见 `AdapterDependencies` 的工具实现表）。
    """

    provider_id: str
    tool_name: str

    def __post_init__(self) -> None:
        if not self.provider_id:
            raise ValueError("session tool binding provider_id must not be empty")
        if not self.tool_name:
            raise ValueError("session tool binding tool_name must not be empty")


class CompileFindingCode(StrEnum):
    DAG_MISSING_DEPENDENCY = "DAG_MISSING_DEPENDENCY"
    DAG_FORWARD_REFERENCE = "DAG_FORWARD_REFERENCE"
    DAG_CYCLE = "DAG_CYCLE"
    DAG_ORPHAN_PHASE = "DAG_ORPHAN_PHASE"
    ROLE_CAPACITY = "ROLE_CAPACITY"
    AGENT_MISSING = "AGENT_MISSING"
    MODEL_MISSING = "MODEL_MISSING"
    MODEL_PROFILE_MISSING = "MODEL_PROFILE_MISSING"
    MODEL_ELIGIBILITY = "MODEL_ELIGIBILITY"
    TASK_CONTRACT_MISSING = "TASK_CONTRACT_MISSING"
    TOOL_UNAVAILABLE = "TOOL_UNAVAILABLE"
    SUPPLY_CHAIN_UNPINNED = "SUPPLY_CHAIN_UNPINNED"
    WORKSPACE_UNAVAILABLE = "WORKSPACE_UNAVAILABLE"
    WORKSPACE_POLICY_VIOLATION = "WORKSPACE_POLICY_VIOLATION"
    SELECTION_STRATEGY_DEGRADED = "SELECTION_STRATEGY_DEGRADED"
    PROTOCOL_INVALID = "PROTOCOL_INVALID"
    # GOAL-20261016-081 EC-04：`inputs` 里的**跨相引用**解析不了（phase 不存在 /
    # 引用自己 / 不是上游 / 产物名不在产出方 `outputs` / 产出方不唯一 / 读取方执行体
    # 不消费声明输入）。编译期点名，不留到运行期。
    CROSS_PHASE_INPUT_INVALID = "CROSS_PHASE_INPUT_INVALID"
    # GOAL-20261129-118 EC-01：L2 回边（`on_result`）的五类非法，各自独立点名。
    BACK_EDGE_UNKNOWN_TARGET = "BACK_EDGE_UNKNOWN_TARGET"
    BACK_EDGE_NOT_UPSTREAM = "BACK_EDGE_NOT_UPSTREAM"
    BACK_EDGE_ITERATION_BOUND = "BACK_EDGE_ITERATION_BOUND"
    BACK_EDGE_PHASE_CEILING = "BACK_EDGE_PHASE_CEILING"
    BACK_EDGE_ROUND_LOOP_CONFLICT = "BACK_EDGE_ROUND_LOOP_CONFLICT"


#: 一次 run 的最坏相数上限（含回边展开）。与草稿服务的 `MAX_PHASES` 同值同源
#: （`protocol_authoring.service` 直接复用本常量）。
MAX_PROTOCOL_PHASES = 64


class PreflightFindingCode(StrEnum):
    """Preflight 的稳定、可测试错误分类。

    - POLICY_DENIED / POLICY_APPROVAL_REQUIRED / POLICY_MISSING：策略面
    - POLICY_CONSTRAINTS_INVALID：`allow_with_constraints` 的**约束声明形状不合法**
      （未知键 / 类型错）。GOAL-20261111-112 EC-03：此前只把键名拼成一句话，形状错静默放过。
    - CREDENTIAL_MISSING / ENDPOINT_UNHEALTHY：凭据与端点面
    - ENDPOINT_URL_DENIED：出网 URL 策略面（GOAL-007 EC-02 门链第一环；被拒时同 endpoint
      上不再派生 ENDPOINT_UNHEALTHY——策略没放行就没有可谈的健康事实）
    - MODEL_MISSING / MODEL_ELIGIBILITY / TOOL_UNAVAILABLE / SUPPLY_CHAIN_UNPINNED：
      模型/工具面（与 CompileFindingCode 同名的运行时复检）
    - TOOL_RISK_ELEVATED：工具 effect/risk 分层 HIGH/CRITICAL 提示（M8）
    - TOOL_HEALTH_UNPROVEN / TOOL_HEALTH_DEGRADED：provider 健康三态（WP-D；
      探测不可运行/未声明 health_check = UNKNOWN 只警示不阻断，不伪装健康）
    - WORKSPACE_UNAVAILABLE：工作区面
    - BUDGET_MISSING / BUDGET_EXHAUSTED / BUDGET_LIMIT_UNKNOWN /
      BUDGET_RESOURCE_UNMAPPED：预算面（未映射 ResourceType 表示预算检查不完整）
    - HUMAN_GATE_REQUIRED：人工门
    - ROLE_DISABLED / AGENT_PERMISSION_DENIED / HETEROGENEITY_VIOLATION /
      ROLE_NOT_FOUND / AGENT_NOT_FOUND：Role/Agent/Team 面（M4）
    - SKILL_MISSING / SKILL_DIGEST_MISMATCH / SKILL_DEPRECATED /
      SKILL_RETIRED：Skill Registry 面（M8）
    """

    POLICY_DENIED = "POLICY_DENIED"
    POLICY_APPROVAL_REQUIRED = "POLICY_APPROVAL_REQUIRED"
    POLICY_MISSING = "POLICY_MISSING"
    POLICY_CONSTRAINTS_INVALID = "POLICY_CONSTRAINTS_INVALID"
    CREDENTIAL_MISSING = "CREDENTIAL_MISSING"
    ENDPOINT_UNHEALTHY = "ENDPOINT_UNHEALTHY"
    ENDPOINT_URL_DENIED = "ENDPOINT_URL_DENIED"
    MODEL_MISSING = "MODEL_MISSING"
    MODEL_ELIGIBILITY = "MODEL_ELIGIBILITY"
    TOOL_UNAVAILABLE = "TOOL_UNAVAILABLE"
    SUPPLY_CHAIN_UNPINNED = "SUPPLY_CHAIN_UNPINNED"
    WORKSPACE_UNAVAILABLE = "WORKSPACE_UNAVAILABLE"
    BUDGET_MISSING = "BUDGET_MISSING"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    BUDGET_LIMIT_UNKNOWN = "BUDGET_LIMIT_UNKNOWN"
    BUDGET_RESOURCE_UNMAPPED = "BUDGET_RESOURCE_UNMAPPED"
    HUMAN_GATE_REQUIRED = "HUMAN_GATE_REQUIRED"
    TOOL_RISK_ELEVATED = "TOOL_RISK_ELEVATED"
    TOOL_HEALTH_UNPROVEN = "TOOL_HEALTH_UNPROVEN"
    TOOL_HEALTH_DEGRADED = "TOOL_HEALTH_DEGRADED"
    ROLE_DISABLED = "ROLE_DISABLED"
    AGENT_PERMISSION_DENIED = "AGENT_PERMISSION_DENIED"
    HETEROGENEITY_VIOLATION = "HETEROGENEITY_VIOLATION"
    ROLE_NOT_FOUND = "ROLE_NOT_FOUND"
    AGENT_NOT_FOUND = "AGENT_NOT_FOUND"
    SKILL_MISSING = "SKILL_MISSING"
    SKILL_DIGEST_MISMATCH = "SKILL_DIGEST_MISMATCH"
    SKILL_DEPRECATED = "SKILL_DEPRECATED"
    SKILL_RETIRED = "SKILL_RETIRED"


@dataclass(frozen=True, slots=True)
class RoleRequirement:
    role: str
    min_instances: int
    max_instances: int

    def __post_init__(self) -> None:
        if not self.role:
            raise ValueError("required role must not be empty")
        if self.min_instances < 0:
            raise ValueError("role min_instances must be non-negative")
        if self.max_instances < self.min_instances:
            raise ValueError("role max_instances must be >= min_instances")


@dataclass(frozen=True, slots=True)
class StopConditions:
    max_iterations: int | None = None
    budget_exhausted: bool = False

    def __post_init__(self) -> None:
        if self.max_iterations is not None and self.max_iterations < 1:
            raise ValueError("max_iterations must be >= 1")


class BackEdgeWhen(StrEnum):
    """L2 回边的触发条件**闭集**（GOAL-20261129-118 EC-01）。

    一次失败只命中一条：同一相的多条回边不得声明同一个 `when`
    （`ProtocolPhase.__post_init__` 拒绝；否则同一失败会被回退两次）。
    """

    GATE_REJECTED = "gate_rejected"
    AUDIT_INCOMPLETE = "audit_incomplete"
    REVIEW_UNAVAILABLE = "review_unavailable"
    #: COMPLETE_THEN_JUDGE 面板组末聚合判负（GOAL-20261215-127 EC-02）：同批评审都跑完、
    #: 组末按全体票型判负 ⇒ 回边到上游改稿（判词逐字进重入提示词）。只由面板判负产生，
    #: 单评审 gate 判负仍走 `gate_rejected`。
    REVIEW_REJECTED = "review_rejected"
    #: 声明为**沙箱实验**的相执行失败（非零退出 / 超时 / 缺 `experiment_result.json`；
    #: GOAL-20261201-121 EC-04）。**只由实验相的事实产生**：docker 的 `CONFIGURATION` /
    #: `WORKSPACE_FAILURE` / GPU 异常与 `metrics` 校验失败**不**映射到这里（后者走
    #: `gate_rejected`）。没有声明该 `when` 的相不会因此被回边。
    EXPERIMENT_FAILED = "experiment_failed"
    #: 目标指标不达标（GOAL-20261220-131 EC-05）：`METRIC_TARGET_MET` 判据判负时产生，
    #: 回边到上游相改一版（有界 max_iterations）。
    TARGET_NOT_MET = "target_not_met"


@dataclass(frozen=True, slots=True)
class PhaseBackEdge:
    """相级回边声明（`on_result` 的一项）：判负后跳回哪个上游相、最多几次。

    **只携带、不解释**（与 `run_chain_arguments` 同一纪律）：`goto` 是否上游、
    `max_iterations` 是否合法都在编译期判定（`protocol_compile/back_edges.py`），
    本类型不做范围校验 —— 否则「非法回边」在构造 Domain 时就消失，编译期判据没有
    受判对象。`max_iterations=None` 表示**未声明**（必须在编译期被拒）。
    """

    when: BackEdgeWhen
    goto: str
    max_iterations: int | None = None


@dataclass(frozen=True, slots=True)
class ProtocolPhase:
    id: str
    strategy: PhaseStrategy
    name: str | None = None
    depends_on: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    required_roles: list[RoleRequirement] = field(default_factory=list)
    required_capabilities: list[str] = field(default_factory=list)
    task_contract: str | None = None
    task_contracts: list[str] = field(default_factory=list)
    timeout_seconds: int | None = None
    gate: GateType | None = None
    stop_conditions: StopConditions | None = None
    # GOAL-011 EC-01：本 phase 的能力由谁执行（缺省 = 会话工具，即既有语义）。
    # 见 `CapabilityExecution`：`run_chain` **不**把能力从任何检查面拿掉，
    # 只把它从**会话工具列表**里拿掉。
    capability_execution: CapabilityExecution = CapabilityExecution.SESSION
    # GOAL-028 EC-01：本 phase 的**会话工具绑定**（provider id → SDK 工具名）。
    # 缺省空 ⇒ 会话工具列表逐字等于（冻结集 − run-chain 排除），即既有语义：
    # 未绑定的 provider id 仍直接交给 SDK，未注册时点名失败。
    session_tool_bindings: list[SessionToolBinding] = field(default_factory=list)
    # GOAL-20261103-105 EC-03：本 phase 的**运行链调用参数**（协议相级声明）。
    # 例：`run_chain_arguments: {retmax: 5}` 让**这一相**的检索取 5 条 —— 在此之前
    # `retmax` 只能从项目设置或进程环境来，协议里写不了 ⇒ 同一 run 的两个检索相
    # 不可能取不同深度。**只携带、不解释**：哪个键对应哪个参数、值的合法性都在施加点
    # 判定（`phase_call_arguments` 与 `retrieval_wiring` 的同一套范围规则）。
    # 缺省 `None` = **未声明**（与「声明了空字典」可区分：后者是声明了但没有键）。
    run_chain_arguments: dict[str, object] | None = None
    # GOAL-20261129-118 EC-01：本相的 L2 回边声明（缺省空 = 判负即终态，既有语义
    # 逐字不变）。合法性（目标存在 / 是上游 / 有界）在编译期判定。
    on_result: list[PhaseBackEdge] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("phase id must not be empty")
        if self.timeout_seconds is not None and self.timeout_seconds < 1:
            raise ValueError("phase timeout_seconds must be >= 1")
        if len(self.depends_on) != len(set(self.depends_on)):
            raise ValueError("phase dependencies must be unique")
        if len(self.required_capabilities) != len(set(self.required_capabilities)):
            raise ValueError("phase capabilities must be unique")
        refs = list(self.task_contracts)
        if self.task_contract and self.task_contract not in refs:
            refs.insert(0, self.task_contract)
        if len(refs) != len(set(refs)):
            raise ValueError("phase task contracts must be unique")
        triggers = [edge.when for edge in self.on_result]
        if len(triggers) != len(set(triggers)):
            raise ValueError("phase on_result triggers must be unique (one failure hits one when)")
        object.__setattr__(self, "task_contracts", refs)


@dataclass(frozen=True, slots=True)
class ProtocolDefinition:
    id: str
    version: Version
    phases: list[ProtocolPhase]

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("protocol id must not be empty")
        if not self.phases:
            raise ValueError("protocol must declare at least one phase")
        phase_ids = [phase.id for phase in self.phases]
        if len(phase_ids) != len(set(phase_ids)):
            raise ValueError("phase ids must be unique")


@dataclass(frozen=True, slots=True)
class PreflightFinding:
    code: str
    severity: FindingSeverity
    message: str
    subject_ref: str | None = None

    def __post_init__(self) -> None:
        if not self.code:
            raise ValueError("finding code must not be empty")
        if not self.message:
            raise ValueError("finding message must not be empty")


@dataclass(frozen=True, slots=True)
class ModelEligibilityRecord:
    agent_id: str
    role_id: str
    model_id: str
    eligible: bool
    hard_capabilities: tuple[ModelCapability, ...] = ()
    missing_capabilities: tuple[ModelCapability, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolRequirement:
    phase_id: str
    capability: str
    provider_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkspaceRequirement:
    phase_id: str
    workspace_backend: str
    trust_profile: str
    compute_profile: str | None = None


@dataclass(frozen=True, slots=True)
class CompiledPhase:
    id: str
    strategy: PhaseStrategy
    depends_on: tuple[str, ...] = ()
    task_contract_refs: tuple[str, ...] = ()
    timeout_seconds: int | None = None
    # GOAL-010 EC-02：编译期**原样携带** phase 声明的输入制品 id（`ProtocolPhase.inputs`）。
    # 编译**不**解析它们——解析要 ArtifactStore，属执行期；这里只保证声明不在这步丢掉。
    # GOAL-20261016-081 EC-04：**跨相引用**（`{phase_id}:{artifact_name}`）在这里已经被
    # 拆成 `(产出方 phase, 产物名)`（见 `cross_phase_inputs`）；它们**不**进本字段
    # —— 本字段仍只装组合根种入的制品 id（既有语义与既有判据逐字不变）。
    inputs: tuple[str, ...] = ()
    # GOAL-20261016-081 EC-04：本 phase 从**上游 phase 的产物**读输入。
    # 每项 = `(产出方 phase id, 产物名, 性质)`；编译期已校验「产出方存在 / 是自己的上游 /
    # 该产物在产出方 `outputs` 里 / 产出方唯一」⇒ 非法引用在编译期点名（不入计划）。
    # **第三项是来源性质**（`TrustLabel`）：由**产出方**的编译期事实决定
    # （`capability_execution: run_chain` + 其 provider 声明了 `network_domains`
    # ⇒ `RETRIEVED`，否则 `GENERATED`），**不由读取方自报** —— 否则性质维可被伪造。
    cross_phase_inputs: tuple[tuple[str, str, TrustLabel], ...] = ()
    # GOAL-011 EC-01：编译期**原样携带**「能力由谁执行」。`run_chain` 的 phase，
    # 其能力仍进 `tool_requirements`（preflight/策略/冻结面不减），只是不进会话工具列表。
    capability_execution: CapabilityExecution = CapabilityExecution.SESSION
    # GOAL-028 EC-01：编译期**原样携带**会话工具绑定（编译不解释它；解释在会话解析处）。
    session_tool_bindings: tuple[SessionToolBinding, ...] = ()
    # GOAL-20261103-105 EC-03：编译期**原样携带**本相的运行链调用参数（同上：只搬运）。
    # `None` = 协议未声明这一项 ⇒ 施加点回落到项目/env/默认（既有四级顺序）。
    run_chain_arguments: dict[str, object] | None = None
    # GOAL-20261129-118 EC-01：编译期**原样携带**本相的回边声明（合法性已在
    # `protocol_compile/back_edges.py` 判定；执行面只消费，不重新解释）。
    on_result: tuple[PhaseBackEdge, ...] = ()


@dataclass(frozen=True, slots=True)
class GateRequirement:
    phase_id: str
    gate: GateType


@dataclass(frozen=True, slots=True)
class CompiledStopCondition:
    phase_id: str
    max_iterations: int | None = None
    budget_exhausted: bool = False


@dataclass(frozen=True, slots=True)
class CompiledRunPlan:
    """解析完成的执行计划；它描述执行，不执行 Agent。"""

    protocol_id: str
    protocol_version: Version
    protocol_digest: Digest
    phase_dag: dict[str, list[str]]
    phases: list[CompiledPhase]
    task_contract_refs: list[str]
    role_pools: dict[str, int]
    agent_candidates: dict[str, list[str]]
    resolved_models: dict[str, str]
    model_eligibility: list[ModelEligibilityRecord]
    tool_requirements: list[ToolRequirement]
    workspace_requirements: list[WorkspaceRequirement]
    budget_reservations: list[BudgetReservation]
    tool_pack_digests: dict[str, str]
    gates: list[GateRequirement]
    stop_conditions: list[CompiledStopCondition]
    role_activations: list[RoleActivationRecord] = field(default_factory=list)
    phase_assignments: list[PhaseAssignment] = field(default_factory=list)
    agent_workspace_policies: dict[str, str] = field(default_factory=dict)
    # GOAL-20261129-118 EC-01：最坏相数上界（GOAL-129 起为 goto 感知和式）；无回边时 == 相数。
    # 进 `digest()`（语义摘要）⇒ 改上限 ⇒ 摘要变。
    worst_case_phases: int = 0

    def __post_init__(self) -> None:
        if not self.protocol_id:
            raise ValueError("compiled plan protocol_id must not be empty")
        if not self.phase_dag or not self.phases:
            raise ValueError("compiled plan must contain phases and a phase DAG")
        if len({phase.id for phase in self.phases}) != len(self.phases):
            raise ValueError("compiled plan phase ids must be unique")

    def digest(self) -> Digest:
        return digest_of(self)


@dataclass(frozen=True, slots=True)
class PreflightReport:
    status: PreflightStatus
    findings: list[PreflightFinding] = field(default_factory=list)
    estimated_cost: Money | None = None
    reserved_budget_ref: str | None = None
    unresolved_risks: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        errors = [finding for finding in self.findings if finding.severity is FindingSeverity.ERROR]
        if self.status is PreflightStatus.FAIL and not errors:
            raise ValueError("FAIL preflight must contain at least one ERROR finding")
        if self.status is PreflightStatus.WARN and errors:
            raise ValueError("WARN preflight must not contain ERROR findings")
        if self.status is PreflightStatus.PASS and errors:
            raise ValueError("PASS preflight must not contain ERROR findings")

    @property
    def passed(self) -> bool:
        return self.status is PreflightStatus.PASS
