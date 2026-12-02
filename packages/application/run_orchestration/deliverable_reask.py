"""GOAL-20261125-117 EC-02 / `W-6`：交付物**结构违约的一次有界重问**（判据面）。

**它补哪一格**（重跑实测，14 次失败里的 3 次）：模型写出的交付物**违反它自己的声明形状** ——
`revised_manuscript` 的 `results` 段**一个引用标记都没有**（同一条硬规则在 `manuscript`
相已写明），以及 `author_responses` 块整个缺失。汇编器据此**点名拒绝**（那是对的：静默改写
会让「这段是谁说的」不可判），但拒绝发生在**报告相** —— 那时写正文的会话早已结束，run 只剩
一次终态失败。

**本模块只回答一个问题**：这次会话的交付物**是否违反它自己声明的形状**；是 ⇒ 返回一句
可交给模型的**原因**（`None` ⇒ 不违约）。**重问的动作**（再起一次会话、把原因放进提示词）
在 `task_executor` 里，因为那里才有 runtime 与 spec。

**边界（写死）**：
- 只检查**两种**契约的**两个**形状事实：正文块在场 + `results` 段带至少一个 `[n]`。
  **不**判论证、不判文风、不判引用是否支持那句话（`NOT_JUDGED` 五项逐字不动）。
- 判的是「模型的回复里有没有这个形状」，**不**替它补内容；重问仍违约 ⇒ 原样失败并点名。
- 块名与键名取自合约正文（`manuscript_narrative` / 八键 / `author_responses` /
  `revised_manuscript`），与 `manuscript.MANUSCRIPT_KEYS` 同源引用，不复制一份。
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from packages.application.deliverable.manuscript import MANUSCRIPT_KEYS

#: 会话交付物信封里装模型全文的那个键（与 adapter 的 `_deliverable` 同源）。
_CONTENT_KEY = "content"
#: 围栏 JSON 块（允许 ```json / ```JSON / 无语言标记）。
_FENCED = re.compile(r"```(?:json)?[ \t]*\r?\n(.*?)```", re.DOTALL)
#: 引用标记（与 `manuscript_quality._CITATION` 同一形态；本模块只判「有没有」）。
_CITATION = re.compile(r"\[(\d+)\]")

#: 契约 id → 该契约**声明**的正文块名（缺省 ⇒ 本模块不管这个契约）。
REQUIRED_BLOCKS: dict[str, tuple[str, ...]] = {
    "research_manuscript": ("manuscript_narrative",),
    "author_response": ("author_responses", "revised_manuscript"),
}

#: 契约 id → 交付物里**必须能读出实验设计块**（GOAL-122 EC-03 / `W-33`）。
#:
#: **为什么放在 plan 相而不是 API 边界**：缺块今天抛 `InvalidInputError` 子类 ⇒ HTTP 422
#: ⇒ run 从未创建 ⇒ 回边无从触发（`W-33` 的实测形态）。把它变成**本相的形状事实**之后，
#: 缺块的 run 会**存在**、plan 判负、走既有的有界重问 / 回边 —— 「模型没写」从此可修。
#: 判据用的解析器是**实验相同一个** `design_block_in`：两处若各写一套，「plan 说缺块」
#: 与「实验读得到」会分叉，而那正是最难查的一类缺陷。
DESIGN_BLOCK_CONTRACTS: dict[str, str] = {
    "authored_experiment_plan": "experiment_design",
}

#: 契约 id → 需要「Results 段至少一个引用标记」的那个块（缺省 ⇒ 不检查）。
RESULTS_MUST_CITE: dict[str, str] = {
    "research_manuscript": "manuscript_narrative",
    "author_response": "revised_manuscript",
}


def _blocks(text: str) -> list[dict[str, Any]]:
    """回复正文里的围栏 JSON 对象（解析失败的那些**跳过**：形状由各自的解析器点名）。"""
    found: list[dict[str, Any]] = []
    for match in _FENCED.finditer(text):
        try:
            payload = json.loads(match.group(1))
        except ValueError:
            continue
        if isinstance(payload, dict):
            found.append(payload)
    return found


def _model_text(structured_output: Mapping[str, Any] | None) -> str:
    """会话交付物 → 模型全文（信封形状 `{name: {content: ...}}`；直形态取 `content`）。"""
    if not structured_output:
        return ""
    for value in structured_output.values():
        if isinstance(value, Mapping) and isinstance(value.get(_CONTENT_KEY), str):
            return str(value[_CONTENT_KEY])
    text = structured_output.get(_CONTENT_KEY)
    return text if isinstance(text, str) else ""


def _block_value(blocks: Sequence[Mapping[str, Any]], name: str) -> Any:
    """按块名取**块本身**（顶层键；不存在 ⇒ `None`）。

    值可以是对象（`manuscript_narrative` / `revised_manuscript`）也可以是**数组**
    （`author_responses` 按合约就是一个列表）—— 存在性判定不能要求它是 Mapping，
    否则「带了空应答表」会被误判成「块缺失」（本模块第一版就是这样错的）。
    """
    for block in blocks:
        if name in block:
            return block[name]
    return None


def _block_payload(blocks: Sequence[Mapping[str, Any]], name: str) -> Mapping[str, Any] | None:
    """按块名取**正文对象**（需要读 `results` 时才用它；非对象 ⇒ `None`）。"""
    value = _block_value(blocks, name)
    return value if isinstance(value, Mapping) else None


def _cite_violation(name: str, payload: Mapping[str, Any]) -> str | None:
    results = str(payload.get("results") or "")
    if _CITATION.search(results):
        return None
    return (
        f"the Results section of `{name}` carries no citation mark: a measured or reported "
        "claim that cites nothing cannot be checked by a reader. Put at least one numbered "
        "citation mark such as [1] inside the Results section itself (the marks are the ones "
        "listed for you), and keep every other hard rule unchanged."
    )


def structural_violations(
    contract_id: str, structured_output: Mapping[str, Any] | None
) -> tuple[str, ...]:
    """交付物违反声明形状 ⇒ **全部**违约原因（GOAL-118 EC-06：一次点名全部）。

    缺块与「Results 无引用」是两条独立事实：两块都缺时两件都要点名（只报首个会让
    下一次重问又撞同一堵墙 —— GOAL-117 的 `W-9`）。
    """
    violations: list[str] = []
    required = REQUIRED_BLOCKS.get(contract_id)
    blocks = _blocks(_model_text(structured_output))
    if required is not None:
        missing = [name for name in required if _block_value(blocks, name) is None]
        if missing:
            names = ", ".join(f"`{name}`" for name in missing)
            violations.append(
                f"the reply is missing these required blocks: {names}. Every task in this phase "
                "has to end with fenced JSON blocks with exactly those names, in the shape the "
                "task text shows."
            )
    design_violation = _design_block_violation(contract_id, structured_output)
    if design_violation is not None:
        violations.append(design_violation)
    cite_block = RESULTS_MUST_CITE.get(contract_id)
    if cite_block is not None:
        payload = _block_payload(blocks, cite_block)
        if payload is not None:
            violation = _cite_violation(cite_block, payload)
            if violation is not None:
                violations.append(violation)
    return tuple(violations)


def _model_envelope(structured_output: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    """会话交付物 → **内层信封**（`{content: ...}`；与 `_model_text` 同一个取法）。

    真实形态是 `{<artifact name>: {content, message_count, ...}}`，而设计块解析器
    （`design_block_in`）认的是**信封这一层**（它自己在里面找 `content` 或顶层键）。
    直接把外层映射交进去会让它找错层级 ⇒ 明明写了设计块也被判「缺块」。
    """
    if not structured_output:
        return None
    for value in structured_output.values():
        if isinstance(value, Mapping) and isinstance(value.get(_CONTENT_KEY), str):
            return value
    return structured_output if isinstance(structured_output.get(_CONTENT_KEY), str) else None


def _design_block_violation(
    contract_id: str, structured_output: Mapping[str, Any] | None
) -> str | None:
    """交付物**读不出实验设计块** ⇒ 一句点名原因（GOAL-122 EC-03）。

    走**实验相同一个**解析器（`design_from_plan.design_block_in`）：直形态与交付物信封
    两种形态都认。读不出 ⇒ 点名缺的键与「计划必须自己写出设计块」，**不**回落装配面脚本
    （回落会把「模型没写」伪装成「写了」）。本模块只判**在场性**：臂/白名单/脚本形态由
    实验相的读取器判（那里才有 run 视角与白名单）。
    """
    key = DESIGN_BLOCK_CONTRACTS.get(contract_id)
    if key is None:
        return None
    from packages.application.experiments.design_from_plan import design_block_in

    envelope = _model_envelope(structured_output)
    candidates = (envelope, structured_output) if envelope is not None else (structured_output,)
    if any(item is not None and design_block_in(item) is not None for item in candidates):
        return None
    return (
        f"the reply carries no `{key}` block. This task must end with a fenced JSON object "
        f"whose key `{key}` holds the experiment design; without it nothing can be run and "
        "no shipped script will be substituted for it."
    )


def structural_violation(
    contract_id: str, structured_output: Mapping[str, Any] | None
) -> str | None:
    """一次性可交给模型的**全部**原因（以 `; ` 连接）；不违约 / 本模块不管 ⇒ `None`。"""
    violations = structural_violations(contract_id, structured_output)
    return "; ".join(violations) if violations else None


def manuscript_keys_are_the_contract_keys() -> tuple[str, ...]:
    """本模块用来判形状的键集（与合约同源；判据拿它断言，不另写一份）。"""
    return tuple(MANUSCRIPT_KEYS)


__all__ = [
    "DESIGN_BLOCK_CONTRACTS",
    "REQUIRED_BLOCKS",
    "RESULTS_MUST_CITE",
    "manuscript_keys_are_the_contract_keys",
    "structural_violation",
    "structural_violations",
]
