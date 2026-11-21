"""会话工具的**模型可见名字**与**能力名**之间的翻译（GOAL-20261120-116 EC-03 实测缺口）。

**它补哪一格**：`session_tool_bindings` 里的 `tool_name` 是**能力名**（`artifact.read`
这种带点号的名字），因为策略求值按能力名裁决（`PolicyEnforcingAgent._evaluate`），
事件读面也按能力名汇总。但 OpenAI 兼容的推理面**不接受点号**：函数名必须匹配
`^[a-zA-Z0-9_-]+$`。

实测（2026-11-21，本机中转站）：

| 模型 | `tools[0].function.name = "artifact.read"` |
| --- | --- |
| `beam-free`（评审 A） | **400**：`Invalid 'tools[0].function.name'`（不匹配 pattern） |
| `longcat-2.5-free` | 200 |
| `hy4-flash-free` | 200 |

⇒ 这不是某一个模型的怪癖，而是**协议层面的可移植性缺口**：只要上游按 OpenAI 的
函数名规范校验，带点号的工具名就会在**会话第一次模型调用**时被拒（而 run 已经过了
preflight、会话已经建起来 —— 失败点在评审相，看起来像「评审失败」）。

**边界（名字空间必须成对）**：

- 模型/registry 侧用 `model_tool_name(能力名)`（点号 → 下划线）；
- 策略求值、审批事件、canonical 事件、读面**一律用能力名**（`capability_name` 翻回来）；
- 已经是合法名的工具（`think` / `finish` 这类循环控制动词）**逐字不变**。

表是进程级的（与 `_POLICY_REGISTRY` 同族），只在 `model_tool_name` 被调用时写入；
反向查不到就按原样返回（宁可让策略按原名裁决，也不伪造一个别名）。
"""

from __future__ import annotations

import re

#: OpenAI 兼容推理面的函数名规范（`tools[].function.name`）。
_SAFE_TOOL_NAME = re.compile(r"[^A-Za-z0-9_-]")

#: 模型可见名 → 能力名（只登记**被真正生成过**的别名，避免猜）。
_CAPABILITY_BY_MODEL_NAME: dict[str, str] = {}


def model_tool_name(capability: str) -> str:
    """能力名 → 模型可见的工具名（幂等；合法名逐字返回）。"""
    safe = _SAFE_TOOL_NAME.sub("_", capability)
    if safe != capability:
        _CAPABILITY_BY_MODEL_NAME[safe] = capability
    return safe


def capability_name(model_name: str) -> str:
    """模型可见名 → 能力名（未登记过 ⇒ 原样返回，不猜）。"""
    return _CAPABILITY_BY_MODEL_NAME.get(model_name, model_name)


def safe_tool_name_pattern() -> str:
    """推理面要求的函数名规范（判据用它断言，避免两处各写一份）。"""
    return _SAFE_TOOL_NAME.pattern


__all__ = ["capability_name", "model_tool_name", "safe_tool_name_pattern"]
