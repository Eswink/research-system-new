"""并列提示词段的渲染器（GOAL-131 EC-03/EC-04；自 `retrieval_prompt` 拆出守 450 行）。

- `render_selection_prompt` / `prompt_with_selection`：**选中的假设**那一段（深度分析相读它）；
- `render_environment_prompt` / `prompt_with_environment`：**环境自检**那一段；
- `render_review_points_prompt` / `prompt_with_review_points`：**本次评审逐条点表**那一段。

两段与另七段**并列**、不替换：`retrieval_prompt.compose_prompt` 按同一条拼法合成，
`retrieval_prompt` 仍**公开这些名字**（判据与 `session_prompts` 按原名取）。
"""

from __future__ import annotations

from typing import Any


def _with_section(purpose: str, section: str) -> str:
    """purpose + 一段（**空段 ⇒ 逐字返回 purpose**）。"""
    return purpose if not section else f"{purpose}\n\n{section}"


def _section_of(value: Any, render: Any) -> str:
    """一段的值 → 那段文本（已渲染的 `str` 原样用，视图对象交给 `render`）。"""
    if isinstance(value, str):
        return value
    return str(render(value) or "")


def render_selection_prompt(view: Any) -> str:
    """`HypothesisSet`（或已渲染 `str`）→ **选中的假设**那一段（空 ⇒ 空串）。"""
    if isinstance(view, str):
        return view
    from packages.application.run_orchestration.hypothesis_selection import (
        selection_gate_deep_analysis_view,
    )

    return str(selection_gate_deep_analysis_view(view))


def prompt_with_selection(purpose: str, view: Any) -> str:
    """合约 purpose + **选中的假设**那一段（空 ⇒ 逐字返回 purpose）。"""
    return _with_section(purpose, _section_of(view, render_selection_prompt))


def render_environment_prompt(view: Any) -> str:
    """`EnvironmentView`（或已渲染 `str`）→ **环境自检**那一段（空 ⇒ 空串）。"""
    if isinstance(view, str):
        return view
    from packages.application.run_orchestration.environment_check import (
        environment_prompt as _render,
    )

    return str(_render(view) or "")


def prompt_with_environment(purpose: str, view: Any) -> str:
    """合约 purpose + **环境自检**那一段（空 ⇒ 逐字返回 purpose）。"""
    return _with_section(purpose, _section_of(view, render_environment_prompt))


#: **本次评审的逐条点表**那一段的标题（**逐字**；判据按它定位）。
REVIEW_POINTS_SECTION_TITLE = "REVIEW POINTS (answer every id below, one entry each)"


def render_review_points_prompt(points: Any) -> str:
    """本 run 的**评审点表** → 提示词那一段（**空 ⇒ 空串**）。

    逐条 `- P1 (must_fix): <text>`：编号在前、严重性在括号里、原文在后。编号由
    `author_response.points_of` 给出（**唯一**构造点），本渲染器不再造第二套编号。
    """
    items = tuple(points or ())
    if not items:
        return ""
    lines = [REVIEW_POINTS_SECTION_TITLE, ""]
    for point in items:
        point_id = str(getattr(point, "point_id", "") or "")
        severity = str(getattr(point, "severity", "") or "")
        text = str(getattr(point, "text", "") or "")
        lines.append(f"- {point_id} ({severity}): {text}")
    lines.append("")
    return chr(10).join(lines)


def prompt_with_review_points(purpose: str, points: Any) -> str:
    """合约 purpose + **评审点表**那一段（**无点 ⇒ 逐字返回 purpose**）。

    已渲染的 `str` 原样用（与 `_section_of` 同一条缝、同一个理由）：会话创建点把
    `session_prompts.review_points_prompt(...)` 的**返回值**放进 `AgentSessionSpec`，
    `compose_prompt` 又把它交回本函数 —— 若这里只按点对象渲染，字符串会被按字符迭代。
    """
    return _with_section(
        purpose, points if isinstance(points, str) else render_review_points_prompt(points)
    )


def render_skill_prompt(view: Any) -> str:
    """`str`（已渲染的 skill 段）→ 原样；其余视图对象 ⇒ 空串（不猜）。"""
    if isinstance(view, str):
        return view
    from packages.application.run_orchestration.skill_prompt import render_skill_prompt as _render

    return _render(view) if view is not None else ""


def prompt_with_skill(purpose: str, view: Any) -> str:
    """合约 purpose + **SKILL 指令**那一段（空 ⇒ 逐字返回 purpose）。"""
    return _with_section(purpose, _section_of(view, render_skill_prompt))


__all__ = [
    "REVIEW_POINTS_SECTION_TITLE",
    "prompt_with_environment",
    "prompt_with_review_points",
    "prompt_with_selection",
    "render_environment_prompt",
    "render_review_points_prompt",
    "render_selection_prompt",
    "render_skill_prompt",
    "prompt_with_skill",
]
