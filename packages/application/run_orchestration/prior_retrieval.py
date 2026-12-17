"""上一轮检索报告 → 下一轮立题会话的上下文（GOAL-20261217-129 EC-03；阶梯「检索」下一级）。

**它补哪一格**：旗舰 `question` 相没有 inputs；跨 run 材料只能经**读取器**进提示词
（先例：`prior_knowledge.with_prior_knowledge`）。本模块把**同一 program 上一轮** run 的
`retrieval_report` 读成**有界摘录**，装进下一轮立题会话的 spec，由提示词渲染器写进
「PRIOR RETRIEVAL」那一段。

**五条边界**（与 `prior_knowledge` 同形，本模块不越界）：

1. **只读 canonical、零出网**：来源只有 `RunStore` 与 `ArtifactStore`，不建会话、不发请求；
2. **run 作用域**：只读**同一 program 的上一轮** run（`RunStore.for_program` 按
   `program_index` 升序取最后一条前序）—— 别的 program 的检索材料读不到；
3. **内容有界**（AGENTS.md §10）：逐条截断（上限**复用** `retrieval_context` 的
   `DEFAULT_MAX_CHARS` / `DEFAULT_MAX_ITEMS`，**不新造第二份**）+ 条数上限 + 截断标注；
4. **空集合点名**：没有 run store / 没有 program / 没有上一轮 / 上一轮没有检索报告 /
   读不到 / 解不出条目，各有**可读理由**（不是静默空，也不是失败）；
5. **确定性**：同一份持久状态 ⇒ 同一个视图（候选制品按 `(created_at, id)` 取最大，
   条目按报告内顺序，不读进程时钟）。

**只挂立题相**：`wants_prior_retrieval` 按主合约 id（`research_question_proposal`）判，
与 `review_points.RESPONSE_CONTRACT_ID` 同一手法 —— 别的相不因本模块多出一段。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.errors import InvalidInputError

#: 上限**复用** `retrieval_context` 的常量（``不``新造第二份）。
from packages.application.run_orchestration.retrieval_context import (
    DEFAULT_MAX_CHARS,
    DEFAULT_MAX_ITEMS,
)
from packages.domain.artifacts import Artifact


class PriorRunReads(Protocol):
    """只读 run 面（`RunStore` 的子集；本模块只需要这两条查询）。"""

    def get_run(self, run_id: str) -> Any: ...

    def for_program(self, program_id: str) -> tuple[Any, ...]: ...


#: 上一轮检索报告的制品名（模型产出恒为 `{task_id}:{name}`）。
PRIOR_RETRIEVAL_ARTIFACT = "retrieval_report"
#: 立题合约 id：只有它声明的相会拿到上一轮检索材料（GOAL-129 EC-03）。
QUESTION_CONTRACT_ID = "research_question_proposal"
#: 被截断条目的标注（与 `retrieval_prompt.TRUNCATED_MARK` 同一记号）。
TRUNCATED_MARK = "[truncated]"

#: 检索报告里那个 fenced JSON 块（合约要求 `retrieval_report` 键）。
_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass(frozen=True, slots=True)
class PriorRetrievalEntry:
    """进上下文的一条上一轮检索材料（**摘录**，不是原始正文）。"""

    identifier: str
    shown: str
    truncated: bool = False


@dataclass(frozen=True, slots=True)
class PriorRetrievalView:
    """装配结果：逐条读数 + 上一轮 run 标识 + **空集合的理由**（可判事实）。"""

    entries: tuple[PriorRetrievalEntry, ...]
    run_id: str = ""
    prior_run_id: str | None = None
    reason: str | None = None


def wants_prior_retrieval(task: Any) -> bool:
    """本任务的主合约是否立题合约（只有它需要上一轮检索材料）。"""
    return getattr(task, "contract_id", None) == QUESTION_CONTRACT_ID


def build_prior_retrieval(
    runs: PriorRunReads | None,
    artifacts: ArtifactStore | None,
    *,
    run_id: str,
    max_items: int = DEFAULT_MAX_ITEMS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> PriorRetrievalView:
    """同一 program 上一轮 run 的检索报告 → `PriorRetrievalView`（只读 canonical）。"""
    if max_items < 1:
        raise ValueError("max_items must be >= 1")
    if max_chars < 1:
        raise ValueError("max_chars must be >= 1")
    if runs is None or artifacts is None:
        return _empty(run_id, "no run store / artifact store is wired")
    if not run_id:
        return _empty(run_id, "no run id was given")
    previous, reason = _previous_run(runs, run_id)
    if previous is None:
        return _empty(run_id, reason)
    report = _latest_retrieval_report(artifacts, previous.id.value)
    if report is None:
        return _empty(
            run_id,
            f"run {previous.id.value} has no {PRIOR_RETRIEVAL_ARTIFACT} artifact",
            prior_run_id=previous.id.value,
        )
    text, reason = _read_text(artifacts, report)
    if text is None:
        return _empty(run_id, reason, prior_run_id=previous.id.value)
    entries = _entries(text, max_items=max_items, max_chars=max_chars)
    if not entries:
        return _empty(
            run_id,
            f"run {previous.id.value} {PRIOR_RETRIEVAL_ARTIFACT} {report.id} yields no excerpt",
            prior_run_id=previous.id.value,
        )
    return PriorRetrievalView(entries=entries, run_id=run_id, prior_run_id=previous.id.value)


def _empty(
    run_id: str, reason: str | None, *, prior_run_id: str | None = None
) -> PriorRetrievalView:
    """空视图（**点名**理由；空集合不是静默）。"""
    return PriorRetrievalView(
        entries=(),
        run_id=run_id,
        prior_run_id=prior_run_id,
        reason=reason or f"run {run_id} has no prior retrieval material",
    )


def _previous_run(runs: PriorRunReads, run_id: str) -> tuple[Any | None, str | None]:
    """同一 program 内序号最大的前序 run；读不到 ⇒ `(None, 理由)`。"""
    try:
        run = runs.get_run(run_id)
    except (KeyError, InvalidInputError):
        return None, f"run {run_id} is not in the run store"
    program_id = getattr(run, "program_id", None)
    if not program_id:
        return None, f"run {run_id} belongs to no program"
    prior = [item for item in runs.for_program(program_id) if item.id.value != run_id]
    if not prior:
        return None, f"program {program_id} has no earlier run than {run_id}"
    return prior[-1], None


def _latest_retrieval_report(artifacts: ArtifactStore, run_id: str) -> Artifact | None:
    """该 run 的检索报告制品（多个时取 `(created_at, id)` 最大者，确定性）。"""
    candidates = [
        item
        for item in artifacts.list_refs()
        if f"run:{run_id}" in item.source_refs and item.id.endswith(f":{PRIOR_RETRIEVAL_ARTIFACT}")
    ]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda item: (str(item.created_at.value) if item.created_at else "", item.id),
    )


def _read_text(artifacts: ArtifactStore, report: Artifact) -> tuple[str | None, str | None]:
    """制品字节 → 文本；读不到 / 解不开 ⇒ `(None, 理由)`（不伪装成空报告）。"""
    try:
        raw = artifacts.get(report.id)
    except (KeyError, InvalidInputError):
        return None, f"artifact {report.id} is registered but its content is unreadable"
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, f"artifact {report.id} is not utf-8 text"


def _entries(text: str, *, max_items: int, max_chars: int) -> tuple[PriorRetrievalEntry, ...]:
    """报告文本 → 有界条目：先给可引用的标识符，再给结论/理由；无 JSON 块则逐行摘录。"""
    lines: list[tuple[str, str]] = []
    payload = _report_payload(text)
    if payload is not None:
        for cited in _strings(payload.get("cited_ids")):
            lines.append((cited, "cited identifier from the previous retrieval report"))
        decision = str(payload.get("decision") or "").strip()
        if decision:
            lines.append(("retrieval_report.decision", decision))
        rationale = str(payload.get("rationale") or "").strip()
        if rationale:
            lines.append(("retrieval_report.rationale", rationale))
    if not lines:
        lines = [
            (f"line {number}", line.strip())
            for number, line in enumerate(text.splitlines(), start=1)
            if line.strip()
        ]
    entries: list[PriorRetrievalEntry] = []
    for identifier, shown in lines[:max_items]:
        clipped, truncated = _clip(shown, max_chars)
        entries.append(
            PriorRetrievalEntry(identifier=identifier, shown=clipped, truncated=truncated)
        )
    return tuple(entries)


def _report_payload(text: str) -> dict[str, Any] | None:
    """报告里的 `retrieval_report` JSON 块（解析不到 ⇒ None，不猜）。"""
    for match in _JSON_BLOCK.finditer(text):
        try:
            parsed = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("retrieval_report"), dict):
            payload: dict[str, Any] = parsed["retrieval_report"]
            return payload
    return None


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item).strip()]


def _clip(text: str, max_chars: int) -> tuple[str, bool]:
    """有界摘录：超限即截断并**点名**（`truncated=True`）。"""
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars], True


def with_prior_retrieval(deps: Any, task: Any, spec_context: Any) -> Any:
    """把上一轮检索材料装进本任务的 spec（只有立题相需要）。

    未接装配器（`deps.prior_retrieval is None`）或不是立题相 ⇒ **原样返回**
    （既有语义逐字节不变）。接了 ⇒ 把视图放进 spec（空集合也有理由，由渲染器决定是否出段）。
    """
    build = getattr(deps, "prior_retrieval", None)
    if build is None or not wants_prior_retrieval(task):
        return spec_context
    from dataclasses import replace

    view = build(str(task.run_id.value))
    return replace(spec_context, prior_retrieval=view)


def context_payload(view: PriorRetrievalView) -> dict[str, object]:
    """上下文的**载荷**（唯一构造点）。"""
    payload: dict[str, object] = {
        "run_id": view.run_id,
        "prior_run_id": view.prior_run_id,
        "entries": [
            {
                "identifier": entry.identifier,
                "shown": entry.shown,
                "truncated": entry.truncated,
            }
            for entry in view.entries
        ],
    }
    if not view.entries and view.reason:
        payload["reason"] = view.reason
    return payload


__all__ = [
    "DEFAULT_MAX_CHARS",
    "DEFAULT_MAX_ITEMS",
    "PRIOR_RETRIEVAL_ARTIFACT",
    "QUESTION_CONTRACT_ID",
    "TRUNCATED_MARK",
    "PriorRetrievalEntry",
    "PriorRetrievalView",
    "build_prior_retrieval",
    "context_payload",
    "wants_prior_retrieval",
    "with_prior_retrieval",
]
