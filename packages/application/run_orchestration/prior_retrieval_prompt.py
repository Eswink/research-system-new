"""上一轮检索报告 → 提示词那一段（GOAL-20261217-129 EC-03；自 `retrieval_prompt` 拆出）。

拆出的理由与 `review_outcome_prompt.py` 相同：`retrieval_prompt.py` 贴着 450 行硬上限。
公开名字由 `retrieval_prompt` re-export，既有导入点逐字不变。

**两形态口径**（与 `retrieval_prompt._section_of` 同一条纪律）：已渲染的 `str` 原样用，
视图对象交给本模块的渲染器 —— 真实路径把 `session_prompts.*_prompt` 的返回值（已是文本）
再交回拼装链，只认对象会把那一段静默丢弃（GOAL-122 F-5）。
"""

from __future__ import annotations

from typing import Any

#: 那一段的标题（**唯一声明点**；`retrieval_prompt` 从本模块导入后进标题投影）。
PRIOR_RETRIEVAL_SECTION_TITLE = (
    "PRIOR RETRIEVAL (the previous round's retrieval report; cite at least one identifier)"
)


def render_prior_retrieval_prompt(view: Any) -> str:
    """`PriorRetrievalView` → **上一轮检索报告**那一段（**空集合 ⇒ 空串**）。

    逐条给 **标识符（逐字）+ 摘录**：标识符是下一轮立题要引用的锚点，摘录是被有界
    截断过的材料（截断逐条标注）。
    """
    from packages.application.run_orchestration.retrieval_prompt import TRUNCATED_MARK

    entries = tuple(getattr(view, "entries", ()) or ())
    if not entries:
        return ""
    lines = [PRIOR_RETRIEVAL_SECTION_TITLE, ""]
    for entry in entries:
        identifier = str(getattr(entry, "identifier", "") or "")
        shown = str(getattr(entry, "shown", "") or "")
        mark = f" {TRUNCATED_MARK}" if getattr(entry, "truncated", False) else ""
        lines.append(f"- {identifier}{mark}: {shown}")
    lines.append("")
    return "\n".join(lines)


def prompt_with_prior_retrieval(purpose: str, view: Any) -> str:
    """合约 purpose + **上一轮检索报告**那一段（**无条目 ⇒ 逐字返回 purpose**）。"""
    section = view if isinstance(view, str) else render_prior_retrieval_prompt(view)
    if not section:
        return purpose
    return f"{purpose}\n\n{section}"


__all__ = [
    "PRIOR_RETRIEVAL_SECTION_TITLE",
    "prompt_with_prior_retrieval",
    "render_prior_retrieval_prompt",
]
