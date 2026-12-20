"""AgentRuntime Port：AgentSession 生命周期（docs/architecture/AGENT_RUNTIME.md）。

职责：create/run/pause/cancel/stream_events/fork 会话生命周期；输出归一化
runtime event 与终端结果；状态必须来自 domain AgentSessionState。
非职责：不编排 run/phase/task（WorkflowEngine）；不选择模型（ModelGateway）；
不记账（BudgetLedger）；runtime event 不替代 Domain Event（EventPublisher）。

本 Port 不预设任何上游 Runtime（OpenHands 等）的 Conversation/Event 类型；
上游状态由 adapter 显式映射到 domain 状态（AGENT_RUNTIME.md §5）。
M5 决策 D2：Port 为同步语义；cancellation 为协作式。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable

from packages.domain.budget import BudgetReservation
from packages.domain.core import ID
from packages.domain.enums import ModelCapability
from packages.domain.memory import ContextSnapshot
from packages.domain.models import (
    FallbackAuditRecord,
    LLMEndpoint,
    ModelDefinition,
)
from packages.domain.roles import AgentSpec, RoleDefinition
from packages.domain.session_state import AgentSessionState
from packages.domain.tasks import TaskContract
from packages.domain.workspace import WorkspaceLease


@dataclass(frozen=True, slots=True)
class AgentSessionSpec:
    """会话创建规格（AGENT_RUNTIME.md §2）。

    `endpoint` / `model` 是 **EC-03（PLAN-20260919-109）** 补上的**执行目标**：谁被调用。
    runtime 的职责是执行既定目标，不是自己挑目标（不选模型是本 Port 的既有边界，
    AGENT_RUNTIME.md 第 5 行），所以目标必须由上层解析后随 spec 传入。`None` 表示
    上层未解析出目标，真实 runtime 必须**点名拒绝**而不是猜一个。
    """

    task_id: ID
    task_contract: TaskContract
    role: RoleDefinition
    agent: AgentSpec
    frozen_tool_set: tuple[str, ...] = ()
    # GOAL-011 EC-01：冻结集里**由运行链执行**、因此不作为会话工具装配的 provider id。
    # 必须是 `frozen_tool_set` 的子集（越界即装配期错误，见 adapter 的 `session_tool_ids`）。
    # 缺省空 ⇒ 会话工具列表 == 冻结集（既有语义，逐字节不变）。
    run_chain_tool_ids: tuple[str, ...] = ()
    # GOAL-028 EC-01：本 phase 的**会话工具绑定** `(provider_id, tool_name)`。冻结集里的
    # provider id 与 SDK 工具名是**两个名字空间**；本字段是二者之间的**显式声明**
    # （缺声明时 provider id 直接交给 SDK、未注册即点名失败 —— 既有语义）。
    # 「工具名对应哪个实现」不在这里：那是装配方经 `AdapterDependencies` 提供的。
    session_tool_bindings: tuple[tuple[str, str], ...] = ()
    workspace_lease: WorkspaceLease | None = None
    context_snapshot: ContextSnapshot | None = None
    # GOAL-20261016-081 EC-01：**进提示词的那一段**（检索摘录的有界渲染）。
    # 与 `context_snapshot` 的分工：快照是**结构化事实**（refs / digest / token 额度），
    # 本字段是**给人/模型看的文本**（逐条摘录，截断可见）。缺省 `None` ⇒ 提示词
    # **逐字节**等于 `task_contract.purpose`（既有语义不变）。
    retrieval_prompt: str | None = None
    #: GOAL-20261125-117 EC-02 / W-6：**一次有界重问**的修正说明（缺省 `None` ⇒ 提示词
    #: 逐字节不变）。只在「上一轮交付物违反它自己的声明形状」时给出：重问是**同一个任务**、
    #: 同一个角色/模型，唯一差别是模型被告知上一版被拒的**原因**。
    correction_prompt: str | None = None
    # GOAL-20261018-082 EC-01：**前序知识那一段**（跨 run 受治记忆的有界渲染）。
    # 与 `retrieval_prompt` **并列**（不是替换）：前者是「这次系统取回了什么」，
    # 后者是「前几轮已经知道什么」。缺省 `None` ⇒ 提示词逐字节等于既有形态。
    prior_knowledge_prompt: str | None = None
    #: GOAL-20261217-129 EC-03：**上一轮检索报告那一段**（同一 program 上一轮 run 的
    #: 有界摘录；只挂立题相）。缺省 `None` ⇒ 提示词逐字节等于既有形态。
    prior_retrieval_prompt: str | None = None
    #: GOAL-20261019-089 EC-02：**研究方向那一段**（项目的声明事实；缺省 `None` ⇒ 逐字节不变）。
    #: 与另两段**并列**：方向是「被要求研究什么」，不是「系统取回了什么」。
    direction_prompt: str | None = None
    #: GOAL-20261020-091 EC-02：**被评对象那一段**（本 phase 声明的上游产物的有界摘录）。
    #: 与另三段**并列**：前几段说「被要求做什么 / 已经知道什么 / 取回了什么」，这一段说
    #: 「你要判的是这一件东西」。缺省 `None` ⇒ 提示词逐字节等于既有形态。
    review_material_prompt: str | None = None
    #: GOAL-20261022-093：**上一轮评审结论那一段**（前序 run 的落库判词：面板结论 +
    #: 逐条分歧）。与另四段**并列**：那几段说的是「做什么 / 知道什么 / 取回什么 /
    #: 要判什么」，这一段说「**上一轮被判成什么**」—— 下一轮据此修订。缺省 `None` ⇒
    #: 提示词逐字节等于既有形态。
    review_outcome_prompt: str | None = None
    #: GOAL-20261220-131 EC-03：**选中的假设**那一段（深度分析相读它；缺省 None ⇒ 不变）。
    selection_prompt: str | None = None
    #: GOAL-20261220-131 EC-04：**本 run 环境自检**那一段（缺省 None ⇒ 提示词逐字不变）。
    environment_prompt: str | None = None
    #: GOAL-20261220-131 EC-07：**本任务引用 skill 的指令段**（缺省 None ⇒ 逐字不变）。
    skill_prompt: str | None = None
    #: GOAL-20261029-100 EC-03：**本次评审的逐条点表那一段**（`P1…Pn` + 严重性 + 原文）。
    #: 与 `review_outcome_prompt` **并列**且**不同**：那一段是「上一轮被判成什么」，
    #: 这一段是「这一轮的评审提出了哪几条」—— 应答相要逐条回应就必须看到编号。
    #: 缺省 `None` ⇒ 提示词逐字节等于既有形态。
    review_points_prompt: str | None = None
    #: GOAL-20261129-118 EC-05：**本相上一次被判负的逐字正文**（L2 回边重入时才有；
    #: 缺省 `None` ⇒ 提示词逐字节不变）。有界由渲染器负责（截断可见）。
    phase_rejection_prompt: str | None = None
    budget_reservation: BudgetReservation | None = None
    manifest_ref: str | None = None
    endpoint: LLMEndpoint | None = None
    model: ModelDefinition | None = None
    #: GOAL-20261215-127 EC-11：**声明候选**（profile `fallback` 解析出的 `(endpoint, model)`，
    #: 已过 URL 策略与凭据存在性门）。主目标瞬时失败时按 `plan_fallback` 回退一次；
    #: 缺省空 ⇒ 无候选 ⇒ 主目标失败时点名（既有行为逐字节不变）。
    fallback_candidates: tuple[tuple[LLMEndpoint, ModelDefinition], ...] = ()
    #: 本 agent 的**硬能力**（Role 的 `hard_model_capabilities.all_of` ∪ profile 的
    #: `hard_capabilities`）：候选必须满足它们才可回退（`plan_fallback` 的判定输入）。
    fallback_hard_capabilities: tuple[ModelCapability, ...] = ()
    #: 本会话**属于哪个 run**（GOAL-20261201-121 EC-01）。任务投影带 `run_id`，会话
    #: 此前只带 `task_id` ⇒ 会话工具写下的制品没有 run 归属，读面列不出来。
    #: 缺省 `None` ⇒ 不声明归属（既有路径逐字节不变，制品来源只写 `task:`）。
    run_id: str | None = None


@dataclass(frozen=True, slots=True)
class AgentSessionHandle:
    session_id: str
    status: str = AgentSessionState.State.CREATED

    def __post_init__(self) -> None:
        if not self.session_id:
            raise ValueError("session_id must not be empty")


@dataclass(frozen=True, slots=True)
class AgentSessionResult:
    session_id: str
    status: str
    message: str = ""
    structured_output: dict[str, object] = field(default_factory=dict)
    # GOAL-010 EC-04：本次会话里 **provider 侧报告的** model 名（去重、排序；无观测 ⇒ 空）。
    # 它是**观测**不是**配置**：与 spec 里请求的 model id 是两件事，同名漂移（AGENTS.md §4）
    # 正是靠「请求的」与「返回的」两个事实的差才可见。runtime 读不到就留空——
    # **不得**拿请求值回填，空值在读面就是「缺项」，不是「无漂移」。
    observed_model_identifiers: tuple[str, ...] = ()
    #: GOAL-20261215-127 EC-11：**回退审计**（主目标瞬时失败、按声明候选回退一次时产生）。
    #: 缺省空 ⇒ 没有发生回退（既有语义逐字节不变）；`session_switched` 恒 False
    #: （会话中途默认不切模型）。由编排层落进 canonical 事实（`model.resolved` 事件）。
    fallback_audits: tuple[FallbackAuditRecord, ...] = ()

    def __post_init__(self) -> None:
        if not self.session_id:
            raise ValueError("session_id must not be empty")
        if self.status not in AgentSessionState.terminal():
            raise ValueError(f"session result status must be terminal, got {self.status!r}")


class RuntimeEventKind(StrEnum):
    """归一化 runtime event（AGENT_RUNTIME.md §5 状态映射的流式投影）。

    属于 AgentRuntime 输出契约，不替代 Domain Event（EVENT_MODEL.md）。
    MESSAGE 由 M6 增补：OpenHands MessageEvent 是会话消息投影（M5R 审计
    确认；M6_ADAPTER_DESIGN_NOTES §2 要求 message 覆盖）。
    """

    SESSION_CREATED = "session.created"
    SESSION_STARTED = "session.started"
    MESSAGE = "message"
    STEP_COMPLETED = "step.completed"
    TOOL_CALL_REQUESTED = "tool_call.requested"
    APPROVAL_REQUESTED = "approval.requested"
    SESSION_PAUSED = "session.paused"
    SESSION_STUCK = "session.stuck"
    SESSION_SUCCEEDED = "session.succeeded"
    SESSION_FAILED = "session.failed"
    SESSION_CANCELLED = "session.cancelled"


@dataclass(frozen=True, slots=True)
class RuntimeEvent:
    session_id: str
    kind: RuntimeEventKind
    message: str = ""
    payload: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.session_id:
            raise ValueError("session_id must not be empty")


@dataclass(frozen=True, slots=True)
class ForkSpec:
    session_id: str
    reason: str
    model_override: str | None = None
    tool_set_override: tuple[str, ...] | None = None
    manifest_revision_ref: str | None = None

    def __post_init__(self) -> None:
        if not self.session_id:
            raise ValueError("session_id must not be empty")
        if not self.reason:
            raise ValueError("fork reason must not be empty")


@runtime_checkable
class AgentRuntime(Protocol):
    """AgentSession 生命周期（同步语义，D2）。"""

    def create_session(self, spec: AgentSessionSpec) -> AgentSessionHandle: ...

    def run(self, session_id: str) -> AgentSessionResult: ...

    def pause(self, session_id: str) -> None: ...

    def cancel(self, session_id: str) -> None: ...

    def stream_events(self, session_id: str) -> tuple[RuntimeEvent, ...]: ...

    def fork(self, session_id: str, spec: ForkSpec) -> AgentSessionHandle: ...
