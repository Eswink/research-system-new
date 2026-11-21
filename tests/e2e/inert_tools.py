"""惰性会话工具替身（从 `live_run_support` 拆出，守 450 行硬上限）。

**为什么单列**：`live_run_support.py` 是真实 runtime 的共享装配，贴着规模门；
惰性工具替身是**独立的一组件**（只服务「冻结集里的名字要能解析」），拆开后两份文件
各在自己的射程内可读。**导入面不变**：`live_run_support` 仍 re-export 这些名字。

**GOAL-20261120-116 EC-03 的一处实测**：`ToolDefinition.name` 是 SDK 匹配模型调用的
依据，而推理面要求函数名匹配 `^[a-zA-Z0-9_-]+$` ⇒ 替身的定义名也必须是
`model_tool_name(能力名)`，与注册键、`Tool(name=…)` 同源。
"""

from __future__ import annotations

from typing import Any

from openhands.sdk.tool.schema import Action, Observation
from openhands.sdk.tool.tool import ToolDefinition, ToolExecutor

from adapters.openhands.tool_names import model_tool_name


class InertAction(Action):
    """惰性工具的动作（无副作用）；模块级定义的原因见 `inert_tool_class()`。"""

    note: str = ""


class InertExecutor(ToolExecutor[Any, Observation]):
    def __call__(self, action: Any, conversation: Any = None) -> Observation:
        return Observation.from_text("inert")


class InertTool(ToolDefinition[Any, Observation]):
    """测试侧惰性工具：只为让冻结集里的 provider id 在 SDK 注册表里可解析。"""

    @classmethod
    def create(cls, conv_state: Any = None, **params: Any) -> list[Any]:
        return [
            cls(
                description="Inert test tool",
                action_type=InertAction,
                observation_type=None,
                executor=InertExecutor(),
            )
        ]


def inert_tool_class() -> Any:
    """惰性 SDK 工具（无副作用）：只为让 provider id 在 SDK 注册表里可解析。

    类定义在**模块级**：SDK 会枚举 `Action` 的全部具体子类来构建判别联合，遇到
    `<locals>` 限定名直接抛 "Local classes not supported!" ⇒ 函数内局部类会**毒化
    同进程后续任何事件 round-trip**（fork 路径就会走它）。同族的第二种毒化是
    **同一文件被两个模块名导入**（`test_x` 与 `tests.e2e.test_x`）：类被定义两次，
    报 "Duplicate class definition" —— 本模块的存在就是为了让共享装配只有一个名字。
    """
    return InertTool


def inert_tool_class_for(registry_name: str) -> Any:
    """按**注册名**给一个**独有类名**的惰性工具类（`name` 由类名派生，见下）。

    为什么必须按名分：一个会话的冻结集里可以有多件 provider（`sort_analysis_v1` 的 review
    阶段有两件：`openhands_workspace` + `m12_artifact`），而 SDK 的 `ToolDefinition.name`
    是**类名派生的常量**（`InertTool` ⇒ `inert`）——两件同名会在 agent 初始化时直接抛
    `Duplicate tool names found: {'inert'}`。这是**本惰性替身自己的命名问题**，不是产品缺陷：
    真实的 provider→SDK 映射由 EC-05 承担。

    类只造一次并放进模块全局（`type()` + 显式 `__qualname__`/`__module__`）：SDK 会枚举
    `Action` 的具体子类来构建判别联合，`<locals>` 限定名会毒化同进程后续事件 round-trip
    （见 `inert_tool_class()`）；重复造类则触发 "Duplicate class definition"。
    """
    class_name = "Inert" + "".join(part.title() for part in registry_name.split("_")) + "Tool"
    existing = globals().get(class_name)
    if existing is not None:
        return existing
    created = type(
        class_name,
        (InertTool,),
        {
            "__module__": __name__,
            "__qualname__": class_name,
            # 定义名 = 模型可见名（与注册键、`Tool(name=…)` 同源；GOAL-116 EC-03）。
            "name": model_tool_name(registry_name),
        },
    )
    globals()[class_name] = created
    return created


def register_inert_tools(frozen: tuple[str, ...]) -> None:
    """把冻结 Tool Set 按名注册为惰性工具（测试侧替代 EC-05 的 provider→SDK 映射）。"""
    from openhands.sdk.tool.registry import register_tool

    # 模型解析 registry 时用的是**模型可见名**（点号 → 下划线；GOAL-116 EC-03）。
    for name in frozen:
        register_tool(model_tool_name(name), inert_tool_class_for(name))
