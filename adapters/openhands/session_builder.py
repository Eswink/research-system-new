"""会话装配：Agent/Conversation 构建、fork override、usage 记录。

职责：把 AgentSessionSpec 装配为 OpenHands Conversation 会话（含策略门禁
Agent）；ForkSpec override 重建 LLM/工具集；run() 终态后 usage 归一化写
BudgetLedger。所有 SDK 类型只存在于本包。
"""

from __future__ import annotations

from typing import Any

from openhands.sdk.agent.agent import Agent as OpenHandsAgent
from openhands.sdk.context.condenser.llm_summarizing_condenser import LLMSummarizingCondenser
from openhands.sdk.conversation.conversation import Conversation
from openhands.sdk.event.conversation_error import ConversationErrorEvent
from openhands.sdk.tool.spec import Tool

from adapters.openhands.policy_enforcing_agent import (
    PolicyEnforcingAgent,
    register_policy_context,
)
from adapters.openhands.session_tool_invocation import register_conversation_run
from adapters.openhands.session_types import _SessionEntry
from adapters.openhands.tool_mapping import bind_session_tools, session_tool_ids
from adapters.openhands.tool_names import model_tool_name
from adapters.openhands.usage_mapping import (
    UsageContext,
    observed_model_names,
    publish_usage,
)
from packages.application.observability.attributes import MetricKind, MetricName, MetricSample
from packages.application.ports.agent_runtime import (
    AgentSessionSpec,
    ForkSpec,
    RuntimeEvent,
    RuntimeEventKind,
)
from packages.application.ports.errors import InvalidInputError
from packages.application.ports.policy_evaluator import PolicyEvaluator
from packages.application.run_orchestration.retrieval_prompt import compose_prompt


def _headline(spec: AgentSessionSpec) -> str:
    """会话首条消息：合约文本 + 各段（拼法与顺序由 `compose_prompt` **唯一**决定）。

    各段的在场性由调用方经 `spec` 声明（缺省 `None` ⇒ 逐字回到既有形态）；
    本函数只把**已渲染好的 str** 交进去 —— 不在 adapter 里做检索/记忆解释。
    """
    return compose_prompt(
        spec.task_contract.purpose,
        direction=spec.direction_prompt,
        prior_knowledge=spec.prior_knowledge_prompt,
        prior_retrieval=spec.prior_retrieval_prompt,
        retrieval=spec.retrieval_prompt,
        review_outcome=spec.review_outcome_prompt,
        review_points=spec.review_points_prompt,
        review_material=spec.review_material_prompt,
        selection=spec.selection_prompt,
        environment=spec.environment_prompt,
        skill=spec.skill_prompt,
        correction=spec.correction_prompt,
        phase_rejection=spec.phase_rejection_prompt,
    )


class SessionBuilder:
    """adapter 的会话装配面（依赖经构造注入，避免 adapter 参数爆炸）。"""

    def __init__(self, deps: Any) -> None:
        self._policy_evaluator: PolicyEvaluator = deps.policy_evaluator
        self._build_llm = deps.build_llm
        self._build_llm_for_fork = deps.build_llm_for_fork
        self._build_workspace = deps.build_workspace
        self._register_tools = deps.register_tools or (lambda spec: None)
        self._use_default_agent = deps.build_agent is None
        self._build_agent = deps.build_agent
        self._budget_ledger = deps.budget_ledger
        self._usage_reporter = deps.usage_reporter
        self._telemetry = deps.telemetry
        self._persistence_dir = deps.persistence_dir
        self._callbacks = deps.callbacks
        self._policy_context_ids: set[str] = set()

    def release_policy_contexts(self) -> None:
        from adapters.openhands.policy_enforcing_agent import unregister_policy_context
        from adapters.openhands.session_tool_invocation import forget_conversation_runs

        for context_id in self._policy_context_ids:
            unregister_policy_context(context_id)
        self._policy_context_ids.clear()
        # 会话 → run 归属与策略上下文同一条清理路径（GOAL-20261201-121 EC-01）。
        forget_conversation_runs()

    def build_session(self, session_id: str, spec: AgentSessionSpec) -> _SessionEntry:
        workspace = self._build_workspace(spec.workspace_lease, session_id)
        # GOAL-011 EC-01：会话工具列表 = 冻结集 −「由运行链执行」的 provider。
        # 未声明时逐字节等于冻结集（既有语义）；冻结集本身**不变**——它仍是 manifest
        # 的冻结事实，`require_frozen_tool_set` 照旧拦住越权执行。
        tool_ids = session_tool_ids(spec.frozen_tool_set, spec.run_chain_tool_ids)
        # GOAL-028 EC-01：按声明把 provider id 翻译成 SDK 工具名（缺声明 ⇒ 逐字不变）。
        # 名字能不能解析由**下一步的注册面 + SDK registry** 决定：没实现的名字
        # 照样点名失败（`ToolDefinition '<名>' is not registered`），不静默丢工具。
        tool_ids = bind_session_tools(tool_ids, spec.session_tool_bindings)
        self._register_tools(tool_ids)
        llm = self._build_llm(spec)
        agent = self.assemble_agent(llm, spec, session_id, tool_ids)
        # SDK v1.42.0 Conversation.__new__ 工厂返回 LocalConversation，但 mypy
        # 无法解析其实例方法签名（上游类型标注缺陷）；此处用 Any 承载 SDK 对象。
        conversation: Any = Conversation(
            agent=agent,
            workspace=workspace,
            persistence_dir=self._persistence_dir,
            callbacks=self._callbacks,
        )
        headline = _headline(spec)
        conversation.send_message(headline)
        # GOAL-20261201-121 EC-01：会话 → run 归属登记（桥在调用期按 conversation.id 取回，
        # 制品来源因此能写 `run:<id>`）。spec.run_id 缺省 None ⇒ 不登记（既有语义不变）。
        register_conversation_run(str(conversation.id), spec.run_id)
        return _SessionEntry(
            session_id=session_id,
            spec=spec,
            conversation=conversation,
            conversation_id=str(conversation.id),
            events=[RuntimeEvent(session_id, RuntimeEventKind.SESSION_CREATED)],
        )

    def assemble_agent(
        self,
        llm: Any,
        spec: AgentSessionSpec,
        session_id: str,
        tool_ids: tuple[str, ...] | None = None,
    ) -> Any:
        """装配带策略门禁的 Agent（evaluator 经注册表随序列化传递）。

        `tool_ids` 缺省回落到冻结集（既有调用点不变）。
        """
        session_tools = tuple(spec.frozen_tool_set) if tool_ids is None else tool_ids
        context_id = register_policy_context(self._policy_evaluator)
        self._policy_context_ids.add(context_id)
        if self._use_default_agent:
            return PolicyEnforcingAgent(
                llm=llm,
                tools=[Tool(name=model_tool_name(name)) for name in session_tools],
                condenser=_context_guardrail(llm),
                policy_context_id=context_id,
                policy_actor=spec.agent.id,
                policy_scope=session_id,
            )
        agent = self._build_agent(llm, [model_tool_name(name) for name in session_tools])
        if isinstance(agent, OpenHandsAgent) and not isinstance(agent, PolicyEnforcingAgent):
            tools = list(getattr(agent, "tools", None) or session_tools)
            return PolicyEnforcingAgent(
                llm=llm,
                tools=tools,
                condenser=_context_guardrail(llm),
                policy_context_id=context_id,
                policy_actor=spec.agent.id,
                policy_scope=session_id,
            )
        return agent

    def fork_conversation(self, entry: _SessionEntry, spec: ForkSpec, new_id: str) -> Any:
        """fork：按 override 重建 LLM/Agent（无 override 时 SDK 默认深拷贝）。"""
        if spec.model_override is None and spec.tool_set_override is None:
            return entry.conversation.fork()
        if spec.model_override is not None:
            if self._build_llm_for_fork is None:
                raise InvalidInputError(
                    "fork model_override requires AdapterDependencies.build_llm_for_fork"
                )
            llm = self._build_llm_for_fork(entry.spec, spec.model_override)
        else:
            llm = getattr(entry.conversation.agent, "llm", None)
        # 有效 Tool Set 冻结（EC-05）：改它必须显式声明 Manifest Revision；且重建 agent 时
        # 必须用**改写后**的 spec，否则 override 只落到记录里、落不到真在跑的工具集上。
        effective = self.spec_with_overrides(entry.spec, spec)
        tool_ids = session_tool_ids(effective.frozen_tool_set, effective.run_chain_tool_ids)
        self._register_tools(tool_ids)
        agent = self.assemble_agent(llm, effective, new_id, tool_ids)
        forked = entry.conversation.fork(agent=agent)
        # fork 也是同一 run 的会话：新会话 id 单独登记（GOAL-121 EC-01）。
        register_conversation_run(str(forked.id), effective.run_id)
        return forked

    @staticmethod
    def spec_with_overrides(spec: AgentSessionSpec, fork: ForkSpec) -> AgentSessionSpec:
        if fork.tool_set_override is not None and fork.manifest_revision_ref is None:
            raise InvalidInputError(
                "fork tool_set_override requires ForkSpec.manifest_revision_ref:"
                " the effective tool set is frozen and may only change under an"
                " explicit manifest revision"
            )
        if fork.tool_set_override is None and fork.manifest_revision_ref is None:
            return spec
        return AgentSessionSpec(
            task_id=spec.task_id,
            task_contract=spec.task_contract,
            role=spec.role,
            agent=spec.agent,
            frozen_tool_set=(
                tuple(fork.tool_set_override)
                if fork.tool_set_override is not None
                else spec.frozen_tool_set
            ),
            # GOAL-011 EC-01：fork 不改「谁执行能力」的声明——它随 spec 一起被继承。
            # 若 override 把某个 run-chain provider 移出冻结集，`session_tool_ids`
            # 会点名拒绝（fail-closed），而不是让一份过期的排除名单悄悄生效。
            run_chain_tool_ids=spec.run_chain_tool_ids,
            workspace_lease=spec.workspace_lease,
            context_snapshot=spec.context_snapshot,
            retrieval_prompt=spec.retrieval_prompt,
            budget_reservation=spec.budget_reservation,
            manifest_ref=fork.manifest_revision_ref or spec.manifest_ref,
            # GOAL-20261201-121 EC-01：run 归属是**本次 run 的事实**，fork 不改它
            # （逐字段重建 spec 时漏掉它 ⇒ 分叉会话的制品又没了归属）。
            run_id=spec.run_id,
            # GOAL-20261215-127 EC-11：声明候选随 fork 继承（与 run_id 同一条纪律）。
            fallback_candidates=spec.fallback_candidates,
            fallback_hard_capabilities=spec.fallback_hard_capabilities,
        )

    def record_usage(self, entry: _SessionEntry, on_failure: Any) -> None:
        """run() 终态后把 SDK usage 归一化写入 BudgetLedger（signal 语义）。"""
        self._record_context_readings(entry, on_failure)
        if self._budget_ledger is None and self._usage_reporter is None:
            return
        try:
            stats = entry.conversation.state.stats
            context = UsageContext(
                source="openhands",
                task_id=entry.spec.task_id.value,
                agent_id=entry.spec.agent.id,
                # EC-03：用量要能归因到**实际跑的那个 model**（AGENTS.md §4 同名漂移
                # 必须可见）。spec 现在携带执行目标，这个事实在 adapter 侧可见；缺目标
                # 时保持 None——不猜、不回填别的 model。
                model_id=entry.spec.model.id if entry.spec.model is not None else None,
                # GOAL-20261215-126 EC-03：run 归属 + **会话作用域**。SDK 的 usage_id
                # 出厂是 `"default"` ⇒ 不带作用域时 entry_id 是全局常量，同库第二次会话
                # 起整批记账撞 duplicate（fail-open 吞掉 ⇒ 成本视图看不到新 run 的模型
                # 用量）。作用域用 adapter 自己的 session_id：**每条会话唯一**、同一会话
                # 内重放仍幂等。
                run_id=entry.spec.run_id,
                usage_scope=entry.session_id,
            )
            entries = publish_usage(stats, self._budget_ledger, context)
            if self._usage_reporter is not None:
                self._usage_reporter(entries)
        except Exception:  # noqa: BLE001  记账失败不阻断 run 结果
            on_failure(entry.session_id)

    def _record_context_readings(self, entry: _SessionEntry, on_failure: Any) -> None:
        """会话终态的**只读**上下文读数（GOAL-20261114-113 EC-07）。

        两个采样（**只读**，不设阈值、不改 condenser 行为）：view event 数与
        prompt token 累计 —— 回答「有没有会话接近护栏的 `max_size=80`」用生产
        读数而不是估算。sink 缺省 None ⇒ 不采样（既有语义逐字不变）；采样失败
        不阻断 run 结果（与记账同一条 fail-open 纪律）。
        """
        if self._telemetry is None:
            return
        try:
            self._telemetry.record_metric(
                MetricSample(
                    name=MetricName.SESSION_VIEW_EVENTS,
                    kind=MetricKind.COUNTER,
                    value=len(entry.conversation.state.view),
                )
            )
            self._telemetry.record_metric(
                MetricSample(
                    name=MetricName.SESSION_PROMPT_TOKENS_TOTAL,
                    kind=MetricKind.COUNTER,
                    value=sum(
                        token.prompt_tokens
                        for metrics in entry.conversation.state.stats.usage_to_metrics.values()
                        for token in metrics.token_usages
                    ),
                )
            )
        except Exception:  # noqa: BLE001  观测失败不阻断 run 结果
            on_failure(entry.session_id)

    def observed_model_identifiers(self, entry: _SessionEntry) -> tuple[str, ...]:
        """本次会话观测到的 model 名（GOAL-010 EC-04）；读不到 ⇒ 空元组，不抛错。

        与 `record_usage` 同一条边界：观测失败不阻断 run 结果；但**也不冒充**已观测
        ——空元组在读面上就是「缺项」，不是「无漂移」。
        """
        try:
            return observed_model_names(entry.conversation.state.stats)
        except Exception:  # noqa: BLE001  观测失败 ⇒ 如实空手而归
            return ()

    def fallback_audits(self, entry: _SessionEntry) -> tuple[Any, ...]:
        """本次会话的回退审计（GOAL-20261215-127 EC-11）；无策略 / 无审计 ⇒ 空元组。"""
        llm = getattr(getattr(entry.conversation, "agent", None), "llm", None)
        strategy = getattr(llm, "fallback_strategy", None)
        return tuple(getattr(strategy, "audits", ()) or ())

    @staticmethod
    def find_error_event(entry: _SessionEntry) -> Any:
        """从 SDK 事件树取最后一个 ConversationErrorEvent（双通道映射用）。"""
        last_error: Any = None
        for event in entry.conversation.state.events:
            if isinstance(event, ConversationErrorEvent):
                last_error = event
        return last_error


def _context_guardrail(llm: Any) -> LLMSummarizingCondenser:
    """上下文压缩**护栏**（GOAL-20261114-113 EC-06）：默认永不触发，装上只为兜底。

    三个参数逐条有实测（GOAL-113 建档读数），改任何一个都要先回 GOAL 记录：

    1. **复用 agent 的同一个 `llm` 对象**：`usage_id`/`Metrics` 与会话共享 ⇒ 不产生
       第二条 observed model name ⇒ `runtime_fingerprint._single()` 仍单值、
       `REPEATABLE_CONFIGURATION` 不受影响。换一个摘要模型会让指纹静默掉成
       `NOT_VERIFIED`（无红判据的破坏面，最尖锐的一条）。
    2. **`keep_first=4` 是承重的**：SDK 的 hard context reset 从 `summary_offset=0`
       起**摘要包括用户消息在内的一切** ⇒ 合约的 fenced-JSON 应答指令会丢。
       `keep_first>=2` 是唯一护栏（首条是 user 消息本身）。
    3. **不设 `max_tokens`**（类默认 `None`）：不设 token 阈值 ⇒ 不触发 HARD 路径
       ⇒ 不走 hard context reset。`max_message_chars` 在 openhands-sdk==1.42.0 是
       **死字段**（全包 6 处声明、零读取），不设。

    实测当前 shape（11 份真实包络 `message_count` 2×9 / 1×2 ≈ 5–12 个 view event）
    距 `max_size=80` 差一个数量级 ⇒ 本护栏**不改变当前行为**；EC-07 的
    `research_os.session.view_events` 读数回答「有没有会话真的接近它」。
    """
    return LLMSummarizingCondenser(llm=llm, max_size=80, keep_first=4)


__all__ = ["SessionBuilder"]
