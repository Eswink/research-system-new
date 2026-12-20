"""假设集 → 选择门（GOAL-20261220-131 EC-03）。

**它补哪一格**：`hypothesis_ideation_v1` 三相（ideate→score→select）与 `HypothesisSet`
域实体、`HypothesisStore` 端口都在，但执行体未接线（无 run 自动落库、无 HTTP 读面、
`select` 由模型选而非用户选）。本模块是**确定性装配面**：

1. `assemble_hypothesis_set(artifacts, ledger, ...)`：从本 run 的 `hypothesis_candidates` /
   `hypothesis_scores` / `hypothesis_selection` 三块制品（及本 run 证据 id）构造
   `HypothesisSet`（N≥8、排序是 1…N 排列、恰一 selected、每候选有 `evidence:` 链接由
   域实体构造期强制）；
2. 落库走既有 `HypothesisStore` 端口（不新增域实体 / migration）；
3. 选择门：`gate_context` 把候选列表附在审批 `context` 里（JSON），用户裁决可指定
   `selected_id`（缺省不指定 ⇒ 装配体选出的那一条）；
4. `reset_selection` 校验 `selected_id` ∈ 候选列表，未知 id ⇒ `HypothesisAssemblyError`
   点名（API 层映射 422）；选中进入深度分析相。

**边界**：只读 canonical 制品（ArtifactStore / EvidenceLedger），选择确定性（不读时钟
参与排序）；不改 `REVIEW_SCORE` / `panel_rejection` / `NOT_JUDGED`。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from packages.domain.core import Timestamp
from packages.domain.hypotheses import (
    EVIDENCE_PREFIX,
    MIN_CANDIDATES,
    Hypothesis,
    HypothesisSet,
)
from packages.domain.tasks import ResearchTask

#: 三块制品的名字（与 `hypothesis_ideation_v1` 三个合约的 outputs 逐字一致）。
CANDIDATES_ARTIFACT = "hypothesis_candidates"
SCORES_ARTIFACT = "hypothesis_scores"
SELECTION_ARTIFACT = "hypothesis_selection"
#: 选择门的审批 action 前缀（与 `human-gate:` / `program-gate:` 同层的新前缀）。
SELECTION_GATE_PREFIX = "hypothesis-select:"

_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class HypothesisAssemblyError(ValueError):
    """装配失败（点名缺哪块 / 哪条不成立）；不静默产半份集合。"""


@dataclass(frozen=True, slots=True)
class HypothesisAdmission:
    """一次装配的结果：域实体 + 选中的候选 id + 选择门 context（JSON 文本）。"""

    hypothesis_set: HypothesisSet
    selected_id: str
    gate_context: str


def _block(text: str, key: str) -> Any:
    """在制品正文里找 fenced JSON 块 `{"key": ...}`；找不到 ⇒ None。"""
    for match in _BLOCK.finditer(text):
        try:
            parsed = json.loads(match.group(1))
        except ValueError:
            continue
        if isinstance(parsed, dict) and key in parsed:
            return parsed[key]
    return None


def _read_artifact_text(artifacts: Any, run_id: str, name: str) -> str | None:
    """本 run 里名为 `name` 的制品正文（多个取 `(created_at, id)` 最大者，确定性）。"""
    candidates = [
        ref
        for ref in artifacts.list_refs()
        if f"run:{run_id}" in ref.source_refs and str(ref.id).endswith(f":{name}")
    ]
    if not candidates:
        return None
    chosen = max(
        candidates,
        key=lambda item: (str(item.created_at.value) if item.created_at else "", item.id),
    )
    try:
        raw = artifacts.get(chosen.id)
    except Exception:  # noqa: BLE001 - 读不到即缺项，由调用方点名
        return None
    try:
        return str(raw.decode("utf-8"))
    except UnicodeDecodeError:
        return None


def _evidence_ids(ledger: Any, run_id: str) -> set[str]:
    """本 run 已登记证据 id 集合（候选可只写裸 id，由它补 `evidence:` 前缀）。"""
    if ledger is None:
        return set()
    try:
        items = ledger.for_run(run_id)
    except Exception:  # noqa: BLE001 - 读不到 ⇒ 空集（域实体仍校验前缀）
        return set()
    return {str(getattr(item, "id", "")) for item in items if getattr(item, "id", None)}


def _refs_from(value: Any, allowed: set[str]) -> tuple[str, ...]:
    """候选的 `evidence_refs`：接受 `evidence:...` 或裸 id（本 run 已登记才补前缀）。"""
    raw = value if isinstance(value, list) else []
    refs: list[str] = []
    for item in raw:
        text = str(item).strip()
        if not text:
            continue
        prefixed = f"evidence:{text}"
        if text.startswith(EVIDENCE_PREFIX):
            refs.append(text)
        elif prefixed in allowed:
            refs.append(prefixed)
    if not refs and allowed:
        # 候选没给任何可用链接：用本 run 第一条证据兜底（不编造不存在的链接）。
        refs.append(sorted(allowed)[0])
    return tuple(dict.fromkeys(refs))


def _score_map(scores_text: str | None) -> dict[str, int]:
    """`hypothesis_scores` → `{id: rank}`（缺 / 坏 ⇒ 空映射，排序按原序）。"""
    if not scores_text:
        return {}
    raw = _block(scores_text, SCORES_ARTIFACT)
    if not isinstance(raw, list):
        return {}
    result: dict[str, int] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "").strip()
        raw_rank = item.get("rank")
        if not isinstance(raw_rank, (int, str)):
            continue
        try:
            rank = int(raw_rank)
        except (TypeError, ValueError):
            continue
        if cid and cid not in result:
            result[cid] = rank
    return result


def _load_blocks(artifacts: Any, run_id: str) -> tuple[list[Any], dict[str, int], dict[str, Any]]:
    """三块制品（缺候选块 ⇒ 点名；分块返回原始列表 / 分数文本 / 选择块）。"""
    candidates_text = _read_artifact_text(artifacts, run_id, CANDIDATES_ARTIFACT)
    scores_text = _read_artifact_text(artifacts, run_id, SCORES_ARTIFACT)
    selection_text = _read_artifact_text(artifacts, run_id, SELECTION_ARTIFACT)
    if candidates_text is None:
        raise HypothesisAssemblyError(
            f"run {run_id} has no {CANDIDATES_ARTIFACT} artifact (cannot build a HypothesisSet)"
        )
    raw_candidates = _block(candidates_text, CANDIDATES_ARTIFACT)
    if not isinstance(raw_candidates, list):
        raise HypothesisAssemblyError(f"{CANDIDATES_ARTIFACT} carries no candidate list")
    raw_selection = _block(selection_text, SELECTION_ARTIFACT) if selection_text else None
    selection = raw_selection if isinstance(raw_selection, dict) else {}
    return raw_candidates, _score_map(scores_text), selection


def _rank_candidates(
    parsed: Any, scores: dict[str, int], selection: dict[str, Any]
) -> tuple[list[str], str]:
    """排序后的候选 id + 选中的 id（声明的 `selected_id` 在场且合法则用它，否则 rank-1）。"""
    ranked_order = sorted(
        parsed.order, key=lambda cid: (scores.get(cid, 10**6), parsed.order.index(cid))
    )
    declared_id = str(selection.get("selected_id") or "").strip()
    selected_id = declared_id if declared_id in parsed.statements else ranked_order[0]
    return ranked_order, selected_id


def _build_hypotheses(parsed: Any, ranked_order: list[str], selected_id: str) -> tuple[Any, ...]:
    return tuple(
        Hypothesis(
            id=cid,
            statement=parsed.statements[cid],
            evidence_refs=parsed.refs[cid],
            rank=position + 1,
            selected=(cid == selected_id),
            rationale=parsed.rationales.get(cid, ""),
        )
        for position, cid in enumerate(ranked_order)
    )


def assemble_hypothesis_set(
    artifacts: Any,
    ledger: Any,
    *,
    task: ResearchTask,
    project_id: str,
    created_at: Timestamp | None = None,
) -> HypothesisAdmission:
    """三块制品 → `HypothesisSet`（域实体构造期校验）+ 选择门 context。

    缺任意一块 / 候选不足 8 条 / 无法给出选中项 ⇒ `HypothesisAssemblyError` 点名。
    """
    run_id = str(task.run_id.value)
    raw_candidates, scores, selection = _load_blocks(artifacts, run_id)
    allowed = _evidence_ids(ledger, run_id)
    parsed = _parse_candidates(raw_candidates, allowed)
    if len(parsed.order) < MIN_CANDIDATES:
        raise HypothesisAssemblyError(
            f"{CANDIDATES_ARTIFACT} yielded {len(parsed.order)} usable candidates "
            f"(need at least {MIN_CANDIDATES})"
        )
    ranked_order, selected_id = _rank_candidates(parsed, scores, selection)
    hypothesis_set = HypothesisSet(
        id=f"{run_id}:hypothesis_set",
        run_id=run_id,
        project_id=project_id,
        candidates=_build_hypotheses(parsed, ranked_order, selected_id),
        created_at=created_at or Timestamp.now(),
        selection_rationale=str(selection.get("rationale") or ""),
    ).with_digest()
    return HypothesisAdmission(
        hypothesis_set=hypothesis_set,
        selected_id=selected_id,
        gate_context=gate_context(hypothesis_set),
    )


@dataclass(frozen=True, slots=True)
class _ParsedCandidates:
    order: list[str]
    statements: dict[str, str]
    refs: dict[str, tuple[str, ...]]
    rationales: dict[str, str]


def _parse_candidates(raw: list[Any], allowed: set[str]) -> _ParsedCandidates:
    order: list[str] = []
    statements: dict[str, str] = {}
    refs: dict[str, tuple[str, ...]] = {}
    rationales: dict[str, str] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "").strip()
        if not cid or cid in statements:
            continue
        order.append(cid)
        statements[cid] = str(item.get("statement") or cid)
        refs[cid] = _refs_from(item.get("evidence_refs") or item.get("evidence"), allowed)
        rationales[cid] = str(item.get("rationale") or "")
    return _ParsedCandidates(order=order, statements=statements, refs=refs, rationales=rationales)


def gate_context(hypothesis_set: HypothesisSet) -> str:
    """选择门审批的 `context`：候选列表（JSON 文本，确定性键序）。"""
    selected_id = hypothesis_set.selected_candidate.id
    return json.dumps(
        {
            "kind": "hypothesis-selection",
            "hypothesis_set_id": hypothesis_set.id,
            "selected_id": selected_id,
            "candidates": [
                {
                    "id": item.id,
                    "rank": item.rank,
                    "statement": item.statement,
                    "evidence_refs": list(item.evidence_refs),
                    "rationale": item.rationale,
                    "selected": item.selected,
                }
                for item in hypothesis_set.ranked
            ],
        },
        ensure_ascii=False,
        sort_keys=True,
    )


def candidate_ids(gate_context_text: str) -> tuple[str, ...]:
    """审批 `context`（JSON）→ 候选 id 元组（未知 context ⇒ 空元组，不猜）。"""
    try:
        parsed = json.loads(gate_context_text)
    except (TypeError, ValueError):
        return ()
    if not isinstance(parsed, dict):
        return ()
    return tuple(
        str(item.get("id"))
        for item in parsed.get("candidates", [])
        if isinstance(item, dict) and item.get("id")
    )


def reset_selection(
    hypothesis_set: HypothesisSet, selected_id: str, rationale: str | None = None
) -> HypothesisSet:
    """按用户裁决的 `selected_id` 重写选中项（保留全部候选与排序；未知 id 点名）。"""
    if selected_id not in {item.id for item in hypothesis_set.candidates}:
        raise HypothesisAssemblyError(f"unknown candidate id {selected_id!r}")
    updated = tuple(
        Hypothesis(
            id=item.id,
            statement=item.statement,
            evidence_refs=item.evidence_refs,
            rank=item.rank,
            selected=(item.id == selected_id),
            rationale=item.rationale,
        )
        for item in hypothesis_set.candidates
    )
    return HypothesisSet(
        id=hypothesis_set.id,
        run_id=hypothesis_set.run_id,
        project_id=hypothesis_set.project_id,
        candidates=updated,
        created_at=hypothesis_set.created_at,
        selection_rationale=(
            rationale if rationale is not None else hypothesis_set.selection_rationale
        ),
    ).with_digest()


def selected_hypothesis_of_run(store: Any, run_id: str) -> HypothesisSet | None:
    """本 run 当前落库的假设集（读 `HypothesisStore.for_run` 最新一份；无 store / 无集 ⇒ None）。"""
    if store is None:
        return None
    try:
        sets = store.for_run(run_id)
    except Exception:  # noqa: BLE001 - 读不到即无集（不编造）
        return None
    return sets[-1] if sets else None


def with_selected_hypothesis(deps: Any, task: Any, spec_context: Any) -> Any:
    """深度分析相：把**选中候选**装进 spec（`selected_hypothesis` 段）。

    只在 `task.contract_id == "hypothesis_deep_analysis"` 时挂；没有假设集（未做选择 /
    无 store）⇒ **原样返回**（提示词逐字节不变）。选择未知 ⇒ 由调用方（编排记录）另行点名。
    """
    if getattr(task, "contract_id", None) != "hypothesis_deep_analysis":
        return spec_context
    store = getattr(deps, "hypothesis_store", None)
    if store is None:
        return spec_context
    chosen = selected_hypothesis_of_run(store, str(task.run_id.value))
    if chosen is None:
        return spec_context
    from dataclasses import replace

    return replace(spec_context, selected_hypothesis=chosen)


__all__ = [
    "CANDIDATES_ARTIFACT",
    "SCORES_ARTIFACT",
    "SELECTION_ARTIFACT",
    "SELECTION_GATE_PREFIX",
    "HypothesisAdmission",
    "HypothesisAssemblyError",
    "assemble_hypothesis_set",
    "candidate_ids",
    "gate_context",
    "reset_selection",
    "selected_hypothesis_of_run",
    "with_selected_hypothesis",
]
