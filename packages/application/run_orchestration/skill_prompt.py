"""SKILL 提示词段（GOAL-20261220-131 EC-07）：按本任务引用的 skill 注入有界指令文本。

**它补哪一格**：`SkillSpec` 此前只有声明面（id / version / capabilities / description），
skill 只过 preflight 的存在性 / digest / 能力并集，**不进会话提示词** —— 用户写了方法
指令模型也看不见。

**三条纪律**：

1. **有界**：总字符数封顶 `MAX_SKILL_PROMPT_CHARS`；超限截断并逐字标注 `TRUNCATED_MARK`
   （截断可见，不静默变短）；
2. **只声明不授权**：本模块只渲染文本；skill 的 capability 仍只走既有 preflight 能力面
   检查（越权仍被 `AGENT_PERMISSION_DENIED` / policy 拒）；
3. **零回归**：没有任何被引用 skill 带 `instruction` ⇒ 渲染成空串，调用方据此不加那一段
   （提示词逐字节等于既有形态）。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

#: 提示词里那一段的标题（**逐字**；判据按它定位）。
SKILL_SECTION_TITLE = (
    "SKILL INSTRUCTIONS (method guidance for this task; declares capabilities only)"
)

#: 整段文本（标题之外正文）的字符上限。
MAX_SKILL_PROMPT_CHARS = 4000

#: 截断标注（**逐字**）。
TRUNCATED_MARK = "[truncated]"


def referenced_skill_ids(role: Any, agent: Any) -> tuple[str, ...]:
    """本任务引用的 skill id（agent.skill_refs ∪ role.default_skills；去重保序）。"""
    ordered: list[str] = []
    sources = (getattr(agent, "skill_refs", ()) or (), getattr(role, "default_skills", ()) or ())
    for source in sources:
        for item in source:
            text = str(item)
            if text and text not in ordered:
                ordered.append(text)
    return tuple(ordered)


def render_skill_prompt(
    skills: Mapping[str, Any] | Iterable[Any],
    *,
    max_chars: int = MAX_SKILL_PROMPT_CHARS,
) -> str:
    """被引用 skill 的 `instruction` → **SKILL** 提示词段（**无任何指令 ⇒ 空串**）。"""
    specs = skills.values() if isinstance(skills, Mapping) else tuple(skills)
    lines: list[str] = []
    for spec in specs:
        instruction = getattr(spec, "instruction", None)
        if not isinstance(instruction, str) or not instruction.strip():
            continue
        version = getattr(spec, "version", None)
        version_text = getattr(version, "text", str(version) if version is not None else "")
        lines.append(f"- {getattr(spec, 'id', '')} ({version_text}): {instruction.strip()}")
    if not lines:
        return ""
    header = [SKILL_SECTION_TITLE, ""]
    body = "\n".join(lines)
    budget = max(0, max_chars)
    if len(body) > budget:
        body = body[:budget]
        if lines and not body.endswith(TRUNCATED_MARK):
            suffix = f" {TRUNCATED_MARK}"
            body = body[: max(0, budget - len(suffix))] + suffix
    return "\n".join([*header, body, ""])


def skill_prompt_for(role: Any, agent: Any, skills: Mapping[str, Any]) -> str | None:
    """本任务引用的 skill（按 `referenced_skill_ids` 取）→ 已渲染段 / `None`（缺省不变）。"""
    selected = [
        skills[skill_id] for skill_id in referenced_skill_ids(role, agent) if skill_id in skills
    ]
    rendered = render_skill_prompt(selected)
    return rendered or None


__all__ = [
    "MAX_SKILL_PROMPT_CHARS",
    "SKILL_SECTION_TITLE",
    "TRUNCATED_MARK",
    "referenced_skill_ids",
    "render_skill_prompt",
    "skill_prompt_for",
]
