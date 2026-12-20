"""更早轮次检索报告 → 下一轮立题会话的上下文（GOAL-20261217-129 EC-03；GOAL-131 EC-02 扩口径）。

**它补哪一格**：旗舰 `question` 相没有 inputs；跨 run 材料只能经**读取器**进提示词
（先例：`prior_knowledge.with_prior_knowledge`）。本模块把**同一 program 的全部更早轮次**
（`program_index < current`，升序）run 的 `retrieval_report` 读成**有界摘录**（去重、有界），
装进下一轮立题会话的 spec，由提示词渲染器写进「PRIOR RETRIEVAL」那一段。

**五条边界**（与 `prior_knowledge` 同形，本模块不越界）：

1. **只读 canonical、零出网**：来源只有 `RunStore` 与 `ArtifactStore`，不建会话、不发请求；
2. **run 作用域**：只读**同一 program 的全部更早轮次**（`prior_rounds.resolve_earlier_runs`
   按 `program_index < current` 过滤并升序，去重）—— 别的 program 的检索材料读不到；
3. **内容有界**（AGENTS.md §10）：逐条截断（上限**复用** `retrieval_context` 的
   `DEFAULT_MAX_CHARS` / `DEFAULT_MAX_ITEMS`，**不新造第二份**）+ 条数上限 + 截断标注；
4. **空集合点名**：没有 run store / 没有 program / 没有更早轮次 / 更早轮次都没有检索报告 /
   读不到 / 解不出条目，各有**可读理由**（不是静默空，也不是失败）；
5. **确定性**：同一份持久状态 ⇒ 同一个视图（候选制品按 `(created_at, id)` 取最大，
   条目按更早轮次升序聚合、去重，不读进程时钟）。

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
from packages.application.run_orchestration.prior_rounds import (
    MISSING,
    NO_EARLIER,
    NO_PROGRAM,
    resolve_earlier_runs,
)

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


#: 更早轮次检索报告的制品名（模型产出恒为 `{task_id}:{name}`）。
PRIOR_RETRIEVAL_ARTIFACT = "retrieval_report"
#: 立题合约 id：只有它声明的相会拿到更早轮次检索材料（GOAL-129 EC-03）。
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
    """装配结果：逐条读数 + 更早轮次 run 标识 + **空集合的理由**（可判事实）。"""

    entries: tuple[PriorRetrievalEntry, ...]
    run_id: str = ""
    #: 最近一个**贡献了条目**的更早轮次 run（空集合时为最近更早轮次，兼容既有口径）。
    prior_run_id: str | None = None
    reason: str | None = None
    #: 全部贡献了条目的更早轮次 run（`program_index` 升序，GOAL-131 EC-02）。
    prior_run_ids: tuple[str, ...] = ()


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
    """同一 program **全部更早轮次** run 的检索报告 → `PriorRetrievalView`（只读 canonical）。

    口径（GOAL-131 EC-02 / W-14）：`program_index < current` 的全部更早 run 按升序聚合，
    逐条去重、总条数不超过 `max_items`；跨 program 仍在 `for_program` 之外读不到。
    """
    if max_items < 1:
        raise ValueError("max_items must be >= 1")
    if max_chars < 1:
        raise ValueError("max_chars must be >= 1")
    if runs is None or artifacts is None:
        return _empty(run_id, "no run store / artifact store is wired")
    if not run_id:
        return _empty(run_id, "no run id was given")
    status, earlier = resolve_earlier_runs(runs, run_id)
    failure = _status_reason(runs, run_id, status)
    if failure is not None:
        return _empty(run_id, failure)
    entries, contributing, failures = _collect_entries(
        earlier, artifacts, max_items=max_items, max_chars=max_chars
    )
    if not entries:
        return _empty(
            run_id, _empty_reason(failures, earlier[-1].id.value), prior_run_id=earlier[-1].id.value
        )
    return PriorRetrievalView(
        entries=tuple(entries),
        run_id=run_id,
        prior_run_id=contributing[-1],
        prior_run_ids=tuple(contributing),
    )


def _status_reason(runs: PriorRunReads, run_id: str, status: str) -> str | None:
    """`resolve_earlier_runs` 的状态 → 点名理由（OK ⇒ None）。"""
    if status == MISSING:
        return f"run {run_id} is not in the run store"
    if status == NO_PROGRAM:
        return f"run {run_id} belongs to no program"
    if status == NO_EARLIER:
        program_id = getattr(runs.get_run(run_id), "program_id", "")
        return f"program {program_id} has no earlier run than {run_id}"
    return None


def _collect_entries(
    earlier: tuple[Any, ...],
    artifacts: ArtifactStore,
    *,
    max_items: int,
    max_chars: int,
) -> tuple[list[PriorRetrievalEntry], list[str], list[str]]:
    """逐更早轮次读检索报告 → 去重后的条目、贡献标识、缺项理由。"""
    collected: list[PriorRetrievalEntry] = []
    contributing: list[str] = []
    failures: list[str] = []
    for prior in earlier:
        prior_id = prior.id.value
        report = _latest_retrieval_report(artifacts, prior_id)
        if report is None:
            failures.append(f"run {prior_id} has no {PRIOR_RETRIEVAL_ARTIFACT} artifact")
            continue
        text, reason = _read_text(artifacts, report)
        if text is None:
            failures.append(reason or f"run {prior_id} report is unreadable")
            continue
        found = _entries(text, max_items=max_items, max_chars=max_chars)
        if not found:
            failures.append(
                f"run {prior_id} {PRIOR_RETRIEVAL_ARTIFACT} {report.id} yields no excerpt"
            )
            continue
        contributing.append(prior_id)
        collected.extend(found)
    return _dedupe_entries(collected)[:max_items], contributing, failures


def _empty_reason(failures: list[str], latest_run_id: str) -> str:
    return failures[-1] if failures else f"run {latest_run_id} has no retrieval material"


def _dedupe_entries(entries: list[PriorRetrievalEntry]) -> list[PriorRetrievalEntry]:
    """跨更早轮次去重：引用标识符按标识符去重，合成键按 `(identifier, shown)` 去重。"""
    seen: set[tuple[str, str]] = set()
    kept: list[PriorRetrievalEntry] = []
    for entry in entries:
        synthetic = entry.identifier.startswith(("retrieval_report.", "line "))
        key = (entry.identifier, entry.shown if synthetic else "")
        if key in seen:
            continue
        seen.add(key)
        kept.append(entry)
    return kept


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
        "prior_run_ids": list(view.prior_run_ids),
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
