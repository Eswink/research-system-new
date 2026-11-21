"""PolicyEnforcingAgent：SDK agent loop 工具执行点的 Research OS 策略门禁。

背景（R-03 / M6 DoD AC-04）：SDK v1.42.0 无进程内 public 工具级策略注入面
（hook 仅 command/agent 类型，confirmation policy 只支持整体挂起且
Conversation.execute_tool 后门可绕过，官方文档明确警告）。唯一能同时覆盖
agent loop 与 direct execution 的执行点是 Agent._execute_action_event（单
下划线方法）。本模块是该 internal symbol 的必要使用边界：SDK 周更可能调整
内部签名，Upgrade Gate 必须重跑 contract suite 与本模块测试。

- **SDK 循环控制动词不走能力策略**（GOAL-20261015-080 EC-04 实测）：`think` / `finish`
  是 SDK 内置的**循环控制**（`readOnlyHint=True` / `destructiveHint=False` /
  `openWorldHint=False`，且 SDK 文档逐字写着 these are *required* for the agent to work）；
  它们**不是能力**（不在能力词表 / 不触达环境 / 无副作用）⇒ 拿能力策略去评它们是**范畴错误**。
  实测后果（真实 run）：`think` 与 `finish` 双双落 `default_effect: DENY` ⇒ 模型**无法思考、
  无法收尾**（自陈「even `think` is being denied」）⇒ 会话永远产不出最终答复。
  **豁免面恰是这两个名字**（`LOOP_CONTROL_VERBS`，判据逐字钉住）；
  **其余一切动词照旧全门禁**（未放行的能力仍 DENY，见 `test_session_tool_reaches_executor`）。
- DENY：返回 AgentErrorEvent 拒绝反馈（agent loop 可转向），不抛 SDK 异常；
- REQUIRE_APPROVAL：队列 APPROVAL_REQUESTED RuntimeEvent（M6 无审批通道，
  由 adapter 冲刷到会话事件流）并返回拒绝反馈；
- ALLOW / ALLOW_WITH_CONSTRAINTS：委托 SDK 原执行路径。

策略上下文序列化：SDK fork() 通过 model_validate 重建 agent（fork 源码），
非 pydantic 字段的依赖会丢失。因此 evaluator 经模块级注册表按 context_id
查找（简单字符串字段随序列化保留）；actor/scope 为普通字符串字段。
注册表缺失时默认 DENY（安全侧默认拒绝）。
"""

from __future__ import annotations

import os
import uuid
from threading import Lock
from typing import Any

import openhands.sdk.agent.base as _sdk_agent_base
from openhands.sdk.agent.agent import Agent as OpenHandsAgent
from openhands.sdk.event.error_classification import AGENT_OUTCOME
from openhands.sdk.event.llm_convertible import ActionEvent
from openhands.sdk.event.llm_convertible.observation import AgentErrorEvent
from pydantic import Field, PrivateAttr

from adapters.openhands.tool_names import capability_name
from packages.application.ports.agent_runtime import RuntimeEvent, RuntimeEventKind
from packages.application.ports.policy_evaluator import PolicyEvaluator, PolicyRequest
from packages.application.preflight.policy_check import policy_scope_for
from packages.domain.enums import PolicyDecision

#: SDK 循环控制动词（**唯一**豁免能力策略的动词集合；判据逐字钉住这两个名字）。
#: 它们由 SDK 定义为「不与环境交互」的内置工具（见模块 docstring 的实测理由）。
LOOP_CONTROL_VERBS: frozenset[str] = frozenset({"think", "finish"})

_POLICY_REGISTRY: dict[str, PolicyEvaluator] = {}


def register_policy_context(evaluator: PolicyEvaluator) -> str:
    """注册 evaluator，返回 context_id（adapter 创建 agent 时调用）。"""
    context_id = str(uuid.uuid4())
    _POLICY_REGISTRY[context_id] = evaluator
    return context_id


def unregister_policy_context(context_id: str) -> None:
    """注销 evaluator（adapter close 时调用）。"""
    _POLICY_REGISTRY.pop(context_id, None)


class PolicyEnforcingAgent(OpenHandsAgent):
    """在工具执行点强制 PolicyEvaluator 裁决的 SDK Agent 子类。"""

    policy_context_id: str = Field(default="")
    policy_actor: str = Field(default="")
    policy_scope: str = Field(default="")

    _ros_policy_lock: Lock = PrivateAttr(default_factory=Lock)
    _ros_pending_events: list[RuntimeEvent] = PrivateAttr(default_factory=list)

    @property
    def prompt_dir(self) -> str:
        # SDK 默认按类模块定位 prompts/；子类位于 adapter 包，这里显式指回
        # SDK 内置 prompts 目录，避免复制模板造成升级漂移。
        return os.path.join(os.path.dirname(_sdk_agent_base.__file__), "prompts")

    def drain_policy_events(self) -> tuple[RuntimeEvent, ...]:
        """取走待投影的策略事件（adapter 在事件同步时冲刷）。"""
        with self._ros_policy_lock:
            events, self._ros_pending_events = self._ros_pending_events, []
        return tuple(events)

    def _queue_approval(self, tool_name: str) -> None:
        with self._ros_policy_lock:
            self._ros_pending_events.append(
                RuntimeEvent(
                    session_id=self.policy_scope,
                    kind=RuntimeEventKind.APPROVAL_REQUESTED,
                    message=tool_name,
                    payload={"tool_name": tool_name},
                )
            )

    def _denied_event(self, action_event: ActionEvent, reason: str) -> AgentErrorEvent:
        return AgentErrorEvent(
            tool_name=action_event.tool_name,
            tool_call_id=action_event.tool_call_id,
            error=f"policy denied tool execution: {reason}",
            classification=AGENT_OUTCOME,
        )

    def _evaluate(self, tool_name: str) -> PolicyDecision:
        evaluator = _POLICY_REGISTRY.get(self.policy_context_id)
        if evaluator is None:
            # 注册表缺失（极端状态）→ 安全侧默认拒绝
            return PolicyDecision.DENY
        request = PolicyRequest(
            actor=self.policy_actor,
            capability=tool_name,
            action="execute",
            # 求值 scope 取**能力自己的声明 scope**（与 preflight / 运行链
            # `ScopedPolicy` / 沙箱实验同**一张**表 `policy_scope_for`）。
            #
            # 曾经的形态是把 `self.policy_scope`（= 会话 id）当 scope 传进来：带 scope 的
            # allow 规则要求 scope **相等**才匹配，而会话 id 永不等于 `project` /
            # `run` / `approved_tool_providers` ⇒ **每一条**会话工具调用都落
            # `default_effect: DENY`，工具 executor **一次也不会被触达**（实测：
            # 连已放行的 `artifact.read` 都是 `executor_reached=[]`）。会话 id 仍是
            # 会话身份的真相（见 `_queue_approval` 的 `session_id`），但它**不是**求值
            # scope —— 两者混用会让「preflight 放行」与「会话期执行」永远分叉。
            scope=policy_scope_for(tool_name),
            resource=tool_name,
        )
        with self._ros_policy_lock:
            evaluation = evaluator.evaluate(request)
        return evaluation.decision

    def _execute_action_event(self, conversation: Any, action_event: ActionEvent) -> list[Any]:
        """策略裁决后委托 SDK 执行；拒绝不触达工具 executor。

        **循环控制动词直接委托**（`LOOP_CONTROL_VERBS`）：它们不是能力（模块 docstring
        逐条写明理由与实测后果）⇒ 不进入能力策略求值。**其余动词一律照旧裁决**
        —— 本分支是**名字相等**的白名单，不是「放过某类工具」的规则。
        """
        # 模型可见名 → 能力名（GOAL-116 EC-03：推理面不允许点号，策略面认点号）。
        # 事件里的 `tool_name` 保持模型名交给 SDK 关联，裁决/审批/文本用能力名。
        capability = capability_name(action_event.tool_name)
        if capability in LOOP_CONTROL_VERBS:
            return super()._execute_action_event(conversation, action_event)
        decision = self._evaluate(capability)
        if decision is PolicyDecision.DENY:
            return [self._denied_event(action_event, "denied by Research OS policy")]
        if decision is PolicyDecision.REQUIRE_APPROVAL:
            self._queue_approval(capability)
            return [self._denied_event(action_event, f"approval required ({capability})")]
        return super()._execute_action_event(conversation, action_event)


__all__ = [
    "LOOP_CONTROL_VERBS",
    "PolicyEnforcingAgent",
    "register_policy_context",
    "unregister_policy_context",
]
