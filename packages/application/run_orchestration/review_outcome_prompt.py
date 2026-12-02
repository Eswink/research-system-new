"""上一轮评审结论 → **提示词的一段**（自 `retrieval_prompt` 拆出：GOAL-122 规模门）。

**为什么单列**：`retrieval_prompt.py` 贴着 450 行硬上限，而这一段渲染与既有的六段并列
（顺序由 `compose_prompt` **唯一**决定，本模块只负责单段的形状）。

**标题与截断标记留在 `retrieval_prompt`**：它们是段词表的一部分（`prompt_section_titles`
与判据都按它们定位），拆走会让「段标题常量住在哪」变成两处。故本模块在**调用期**取它们
（函数级导入）—— 与 `session_prompts` 的取值面同一条纪律，避免与拼装面形成导入环。

**分歧优先**：面板有分歧时逐条列出**每一位**的 verdict（含未被采纳的那些），并在抬头
写明建议性结论 —— 只报多数票会把上一轮刚做出来的「分歧可读」压回一个数字，那正是
GOAL-087 修掉的那件事。无分歧时只报结论与票型。
"""

from __future__ import annotations

from typing import Any


def render_review_outcome_prompt(view: Any) -> str:
    """`ReviewOutcomeView` → **上一轮评审结论**那一段（**无可搬运内容 ⇒ 空串**）。

    与另四段**并列**、各有语义：方向 = 被要求研究什么；前序知识 = 已经知道什么；
    检索 = 这一轮取回了什么；被评对象 = 你要判的那件东西；**本段 = 上一轮被判成什么**。

    逐条带**发言者 + 执行目标**：前者让「谁说的」可追（`gate:<agent>`），后者让「哪个
    模型说的」可追（`endpoint/model_name`）—— 两者缺一，读者就无法判断这条分歧是不是
    同一个模型自言自语。
    """
    from packages.application.run_orchestration.retrieval_prompt import (
        REVIEW_OUTCOME_SECTION_TITLE,
        TRUNCATED_MARK,
    )

    if getattr(view, "empty", True):
        return ""
    lines = [REVIEW_OUTCOME_SECTION_TITLE, ""]
    prior = str(getattr(view, "prior_run_id", "") or "")
    advisory = getattr(view, "advisory", None)
    votes = dict(getattr(view, "votes", {}) or {})
    voters = int(getattr(view, "voters", 0) or 0)
    lines.append(f"- carried from prior run: {prior}")
    lines.append(f"- reviewers who voted: {voters}")
    targets = tuple(getattr(view, "targets", ()) or ())
    if targets:
        # **谁判的**与**判成什么**分两行：只看票数时，「两个模型分歧」与「一个模型
        # 自言自语」不可区分 —— 目标集合把归因面钉在提示词里（与 `PanelVerdict.targets`
        # 同源）。
        lines.append(f"- reviewer targets: {', '.join(targets)}")
    lines.append(f"- advisory verdict: {advisory or 'none (tie or no eligible vote)'}")
    if votes:
        tally = ", ".join(f"{key}={votes[key]}" for key in sorted(votes))
        lines.append(f"- votes: {tally}")
    dissent = tuple(getattr(view, "dissent", ()) or ())
    lines.extend(_dissent_lines(dissent, TRUNCATED_MARK))
    ineligible = tuple(getattr(view, "ineligible", ()) or ())
    if ineligible:
        lines.append("- findings that could not vote (named, not folded into any tally):")
        lines.extend(f"  - {item}" for item in ineligible)
    lines.append("")
    return "\n".join(lines)


def _dissent_lines(dissent: tuple[Any, ...], truncated_mark: str) -> list[str]:
    """分歧逐条（**每位**未采纳者的 verdict + 执行目标 + 它自己写的正文）。

    单列的理由是**可读性 + 规模门**：这一段的形状（发言者 / 目标 / 截断标记 / 正文
    缩进）与上半段的票型是两件事，混在一个函数里会同时撞 50 行门与可读性。
    """
    if not dissent:
        return []
    lines = ["- dissent (every verdict that is not the advisory; read these):"]
    for item in dissent:
        speaker = str(getattr(item, "speaker", "") or "")
        verdict = str(getattr(item, "verdict", "") or "")
        target = str(getattr(item, "target", "") or "unknown target")
        detail = str(getattr(item, "detail", "") or "")
        mark = f" {truncated_mark}" if getattr(item, "truncated", False) else ""
        lines.append(f"  - {speaker} on {target}: {verdict}{mark}")
        if detail:
            lines.append(f"    {detail}")
    return lines


__all__ = ["render_review_outcome_prompt"]
