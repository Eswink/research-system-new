"""RunOrchestrationService 的依赖聚合（composition root 注入面）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.cost.pricing import PricingTable
from packages.application.ports.agent_runtime import AgentRuntime
from packages.application.ports.approval_store import ApprovalStore
from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.budget_ledger import BudgetLedger
from packages.application.ports.event_publisher import EventPublisher
from packages.application.ports.evidence_ledger import EvidenceLedger
from packages.application.ports.pricing_snapshot_store import PricingSnapshotStore
from packages.application.ports.telemetry_sink import TelemetrySink
from packages.application.ports.workflow_engine import WorkflowEngine
from packages.application.run_orchestration.output_schema_check import output_schema_check_for


@dataclass(frozen=True, slots=True)
class OrchestrationDependencies:
    """composition root：全部 Port 显式注入，不直接实例化 adapter。"""

    runtime: AgentRuntime
    workflow: WorkflowEngine
    artifacts: ArtifactStore
    events: EventPublisher
    budget: BudgetLedger | None = None
    ledger: EvidenceLedger | None = None
    telemetry: TelemetrySink | None = None
    # M15 定价冻结(BLOCKER-6):成对注入;缺省 = 冻结的 manifest 不携带
    # 定价引用(遗留行为,投影侧显式表达"pricing 未冻结")。
    pricing: PricingTable | None = None
    pricing_store: PricingSnapshotStore | None = None
    # WP-H：human gate 审批注册面（与 ApiDeps.approvals 同一实例，由 composition
    # root 保证；None 时 human gate 不注入执行循环 → 不会静默暂停）。
    approvals: ApprovalStore | None = None
    # GOAL-011 EC-01：运行链能力步装配面（`phase_capabilities.CapabilityDeps`）。
    # None（缺省）= 该步不启用；注入 = 本装配声明"这些 run-chain 能力由运行链执行"，
    # 而 phase 是否属于运行链执行仍由协议侧 `capability_execution` 决定。
    # 注解取 Any：本模块不因此导入 phase_capabilities（依赖方向单向）。
    capabilities: Any | None = None
    # GOAL-011 EC-03：**沙箱实验**阶段的执行缝（与 `PhaseRunnerDeps.experiment_task` 同型）。
    # None（缺省）= 没接。此时契约里**声明了** `experiment` 的任务以**点名拒绝**收敛
    # （fail-closed，不静默回退到会话——否则"声明了实验"与"真的跑了实验"会分叉）。
    experiment_task: Any | None = None
    # GOAL-20261014-077 EC-02：**报告汇编**阶段的执行缝（与上一行同型同层）。
    # None（缺省）= 没接。此时契约里**声明了** `report` 的任务以**点名拒绝**收敛
    # （fail-closed，不静默回退到会话——否则"声明了汇编"与"真的汇编了"会分叉）。
    report_task: Any | None = None
    #: GOAL-20261125-117 EC-03：复现性审计的执行缝（缺省 None ⇒ 声明了 `audit` 的任务
    #: 点名拒绝；既有装配语义逐字节不变）。
    audit_task: Any | None = None
    # GOAL-20261014-078 EC-01：**检索内容 → 会话上下文**的装配器
    # （`(run_id) -> RetrievalContextView`）。None（缺省）⇒ 会话不带检索上下文
    # （既有语义逐字节不变）；接了 ⇒ 每个任务开始前按**此刻已取回**的内容装配。
    retrieval_context: Any | None = None
    #: GOAL-20261018-082 EC-01：**前序知识** → 会话提示词的装配器（每任务求值）。
    #: None ⇒ 提示词里没有那一段（既有语义逐字不变）。
    prior_knowledge: Any | None = None
    #: GOAL-20261217-129 EC-03：**上一轮检索报告** → 立题会话提示词的装配器
    #: （`(run_id) -> PriorRetrievalView`；每任务求值，只挂立题相）。
    #: None ⇒ 提示词里没有那一段（既有语义逐字不变）。
    prior_retrieval: Any | None = None
    #: GOAL-20261020-091 EC-02：**被评对象** → 评审者提示词的装配器
    #: （`(task, declared_cross_phase_inputs) -> ReviewMaterialView`；每任务求值）。
    #: None（缺省）⇒ 提示词里没有那一段（既有语义逐字不变）。
    review_material: Any | None = None
    #: GOAL-20261022-093：**上一轮评审结论** → 会话提示词的装配器
    #: （`(run_id) -> ReviewOutcomeView`；每任务求值）。None（缺省）⇒ 提示词里没有那一段
    #: （既有语义逐字不变）。读的是**同一程序内序号最大的前序 run** 的落库判词。
    review_outcome: Any | None = None
    #: GOAL-20261019-089 EC-02：**本项目的研究方向**解析器（`(project_id) -> str | None`）。
    #: None（缺省）⇒ 没有方向面，提示词逐字节等于既有形态。解析失败由**调用方**决定：
    #: 本层不吞异常（「读不到方向」与「没有方向」必须分得开）。
    project_direction: Any | None = None
    # GOAL-014 EC-02（A/a）：`SCHEMA_VALID` 的**产品路径**校验回调工厂
    # （`output_schema` 名 → `SchemaCheck`）。缺省就是产品实现（按合约声明的 schema 名从
    # 仓内 `schemas/` 取；见 `output_schema_check`）——装配方可以换，但**不接**不等于
    # 「这项算过」：取不到回调时该判据仍是既有的 `schema validator unavailable`（fail-closed）。
    output_schema_validator: Any | None = output_schema_check_for
    # GOAL-20261008-034 EC-01：**多轮循环**的装配声明（`round_loop.RoundLoop` 元组）。
    # 空元组（缺省）= 既有单遍语义**逐字节不变**；非空 = 这些 phase 按声明重复执行到
    # 停止判据（结论驱动）或上界护栏为止。与 `capabilities` 同层：**装配知识**，
    # 不改协议 schema、不改 `PhaseStrategy` 枚举语义。
    round_loops: tuple[Any, ...] = ()
    # GOAL-20261008-035 EC-01：验收门求值结论的落库面（`ReviewFindingStore`）。
    # None（缺省）= 该装配**不记录**验收结论（读面因此读不到它）——生产组合根总是接上；
    # 与 `ledger` 同层的可选装配面。注解取 Any：本模块不因此导入 ports 的实现类型。
    review_findings: Any | None = None
    #: GOAL-20261220-131 EC-03：假设集存储（选择门确定性任务落库 + 深度分析相读选中候选）。
    #: 缺省 `None` ⇒ 声明了 `hypothesis_selection` 的任务点名拒绝（不伪造）。
    hypothesis_store: Any | None = None
    #: GOAL-20261220-131 EC-04：环境自检读口（`() -> dict`；缺省 None ⇒ 不探测、不写制品）。
    environment_reader: Any | None = None
    #: GOAL-20261220-131 EC-04：可选镜像源声明（`{source_name: base_url}`；缺省空）。
    environment_mirrors: Any = ()
    # GOAL-20261008-038 EC-04：**本 run 的前序结论**读取器（`(run_id) -> (结论, run_id)`）。
    # None（缺省）= 装配不提供前序面 ⇒ 声明了 `cross_run_consumption` 的合约按 fail-closed
    # 点名「没有前序结论」（**不**当作判过）。
    prior_conclusion: Any | None = None
    # GOAL-20261114-113 EC-01：**记忆晋升**的装配面（`MemoryGateDeps`；注解取 Any 与
    # `capabilities` 同理 —— 本模块不因此导入 memory.gate）。
    # None（缺省）⇒ `promote_memory` 直接 return，不晋升（既有语义逐字不变）；
    # 注入 = 本装配声明「写面 gate 全链（schema/provenance/contradiction/policy/curator/
    # sanitize/commit）由该实例承担」—— 晋升本身仍只发生在合约显式声明 `memory_export` 时。
    memory_gate: Any | None = None
    #: GOAL-20261201-120 EC-01：**会话工作区租约分配面**（`SessionWorkspaceAllocator`）。
    #: None（缺省）⇒ 不取租约（既有装配逐字不变）；声明了租约能力的相在会话装配处
    #: 以点名拒绝收敛。注入 = 本装配声明「这次会话真的持有一份活动租约」。
    session_workspaces: Any | None = None
    #: canonical run 行（冻结后写 RUNNING、并发取消 CAS 用）；None = 既有内存/调用方持久化。
    run_store: Any | None = None
    default_actor: str = "system:orchestration"

    def fact_stores(self) -> dict[str, Any]:
        """执行循环要用的**事实存储面**（证据账本 + 验收结论），由组合根注入、原样转交。

        这两件必须是**同一实例**：证据账本是「判据读了什么」的写面，验收结论是「判据判成
        什么」的写面，而读面（`GET /runs/{id}/evidence|reviews`）读的正是它们 —— 两层各自
        取名会让写面与读面分叉（读面永远读不到刚判过的那一条）。
        """
        return {
            "ledger": self.ledger,
            "review_findings": self.review_findings,
            # GOAL-20261008-038 EC-04：跨轮消费的前序结论读取器（同层事实面）。
            "prior_conclusion": self.prior_conclusion,
        }
