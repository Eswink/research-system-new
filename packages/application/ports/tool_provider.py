"""ToolProvider Port：执行工具调用（docs/architecture/TOOL_RUNTIME.md）。

职责：按 ToolProviderSpec 执行 ToolCallRecord 对应的工具，返回归一化
ToolResultRecord（输出只保存 digest，内容经 ArtifactStore 持久化）；
枚举 provider 可用的 ToolSpec schema（list_tools）；健康探测
（check_health，schema digest 供漂移检测）。
非职责：Skill/Capability 装配（ToolResolver）；frozen tool set 约束由
调用方（AgentSessionSpec.frozen_tool_set）执行；Tool credential 属于独立
信任域（ADR-0012、DoD：tool credential 与 LLM credential 隔离），本 Port
不解析凭据。

错误消息必须 redaction；高风险工具（EffectClass）由 PolicyEvaluator 在
调用前裁决，本 Port 不承担策略判断。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Protocol, runtime_checkable

from packages.domain.tools import (
    ToolCallRecord,
    ToolHealthReport,
    ToolProviderSpec,
    ToolResultRecord,
    ToolSpec,
)


@dataclass(frozen=True, slots=True)
class ToolExecutionContext:
    """一次工具调用的**执行期上下文**（GOAL-120 EC-01/EC-02）。

    它承载两件此前**在门链上被丢掉**的事实：

    - `constraints`：`PolicyEvaluation.constraints`（`ALLOW_WITH_CONSTRAINTS` 声明）。
      此前 `execute_tool_call` 只分支 DENY / REQUIRE_APPROVAL，约束**静默丢失**
      （`tool_plane/execution.py` 建档实测）⇒ 写/执行工具无从判定前缀、沙箱与秒数。
    - `session_id` / `workspace_root`：会话级事实（哪个会话、工作区根在哪）。写入工具
      需要它把「租约」与「真正被写进去的目录」对上；缺省 `None` ⇒ 调用方未声明
      （非会话路径，既有语义逐字不变）。

    **默认值全是「未声明」**：不传它 = 既有调用路径逐字节不变（读 provider、REST
    provider、MCP provider 都不读这些字段）。
    """

    session_id: str | None = None
    workspace_root: str | None = None
    constraints: Mapping[str, object] = field(default_factory=dict)
    #: 本会话**属于哪个 run**（GOAL-20261201-121 EC-01）。会话工具调用由此把 run 归属
    #: 带进 `ToolCallRecord.run_id`，制品来源因此能写 `run:<id>` —— 读面靠它把同一 run 的
    #: `tool-output:` / `tool-result:` 制品列出来。缺省 `None` ⇒ 不声明归属（不伪造）。
    run_id: str | None = None


@runtime_checkable
class ToolProvider(Protocol):
    """工具执行契约；operation_key 幂等由调用方保证。"""

    def execute(
        self,
        provider: ToolProviderSpec,
        call: ToolCallRecord,
        *,
        context: ToolExecutionContext | None = None,
    ) -> ToolResultRecord: ...

    def list_tools(self, provider: ToolProviderSpec) -> tuple[ToolSpec, ...]: ...

    def check_health(self, provider: ToolProviderSpec) -> ToolHealthReport: ...

    def close(self) -> None: ...
