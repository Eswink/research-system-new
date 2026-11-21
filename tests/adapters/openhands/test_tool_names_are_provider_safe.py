"""判据：**送给模型的工具名必须是推理面合法的函数名**（GOAL-20261120-116 EC-03 实测）。

**它补哪一格**：`session_tool_bindings` 的 `tool_name` 是能力名（`artifact.read`），
策略求值与 canonical 事件都按能力名。而 OpenAI 兼容推理面的 `tools[].function.name`
只允许 `^[a-zA-Z0-9_-]+$` —— 实测 `beam-free` 对 `artifact.read` 直接 400：

```text
Invalid 'tools[0].function.name': string does not match pattern.
Expected a string that matches the pattern '^[a-zA-Z0-9_-]+$'.
```

失败点在**会话的第一次模型调用**（run 已过 preflight、会话已建），症状看起来像
「评审相失败」。本判据把「模型可见名合法」与「能力名可逆」两件事钉死：

1. 出厂绑定表里**每一个**能力名，其模型可见名都匹配推理面规范；
2. 反查回能力名**逐字**等于原值（策略/事件/审批读的都是能力名）；
3. 已经合法的名字（`think` / `finish` 这类循环控制动词）**逐字不变**。

反证臂：把 `model_tool_name` 改成恒等函数 ⇒ 第 1 条对 `artifact.read` 立刻判红；
把反查表去掉 ⇒ 第 2 条判红。
"""

from __future__ import annotations

import re

from adapters.openhands.tool_names import capability_name, model_tool_name
from services.api.session_tool_support import DEFAULT_SESSION_TOOL_BINDINGS

#: 推理面对 `tools[].function.name` 的要求（与 OpenAI 兼容面文档同一模式）。
PROVIDER_SAFE = re.compile(r"^[A-Za-z0-9_-]+$")


def test_every_shipped_session_tool_name_is_provider_safe() -> None:
    unsafe = [
        capability
        for capability, _provider, _tool_id in DEFAULT_SESSION_TOOL_BINDINGS
        if not PROVIDER_SAFE.match(model_tool_name(capability))
    ]
    assert not unsafe, f"这些能力名的模型可见形态仍含非法字符：{unsafe}"


def test_the_model_name_translates_back_to_the_capability() -> None:
    for capability, _provider, _tool_id in DEFAULT_SESSION_TOOL_BINDINGS:
        assert capability_name(model_tool_name(capability)) == capability


def test_loop_control_verbs_are_unchanged() -> None:
    for verb in ("think", "finish"):
        assert model_tool_name(verb) == verb
        assert capability_name(verb) == verb
