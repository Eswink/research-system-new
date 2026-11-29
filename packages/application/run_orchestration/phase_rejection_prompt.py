"""L2 回边的**逐字判词 → 提示词那一段**（GOAL-20261129-118 EC-05；自 `retrieval_prompt` 拆出）。

**为什么单列**：`retrieval_prompt.py` 贴着 450 行硬上限，而这一段渲染与既有的六段并列
（顺序由 `compose_prompt` **唯一**决定，本模块只负责单段的形状）。

**有界**：判词可能很长（手稿两向闭合的错误会列出全部未被引用的编号），提示词只装前
`MAX_PHASE_REJECTION_CHARS` 个字符并**显式标注截断**；全文留在同次重入的
`iteration_audit` 制品里（`verdict_text` 逐字）。「逐字」说的是没有被改写/摘要
—— 截断是**有界**要求的可见代价，不是静默丢失。
"""

from __future__ import annotations

from typing import Any

#: 逐字判词进提示词的**有界**上限（超出部分截断并显式标注；全文在审计制品里）。
MAX_PHASE_REJECTION_CHARS = 8000

_TRUNCATION_NOTE = "\n[... truncated; the full verdict text is in this iteration's iteration_audit]"


def prompt_with_phase_rejection(purpose: str, rejection: Any) -> str:
    """合约 purpose + **本相上一版被判负的原因**（空 ⇒ 逐字返回 purpose；有界）。

    `rejection` 可以是已渲染的 `str`（与 `_section_of` 同一条纪律：**不得二次渲染**）。
    """
    reason = (rejection if isinstance(rejection, str) else str(rejection or "")).strip()
    if not reason:
        return purpose
    if len(reason) > MAX_PHASE_REJECTION_CHARS:
        reason = reason[:MAX_PHASE_REJECTION_CHARS] + _TRUNCATION_NOTE
    return f"""{purpose}

THE ACCEPTANCE GATE REJECTED THE PREVIOUS PASS OF THIS PHASE:
{reason}
Rewrite the output so the named rejection no longer holds. Every hard rule above
still applies; nothing else changed."""


__all__ = ["MAX_PHASE_REJECTION_CHARS", "prompt_with_phase_rejection"]
