"""GOAL-20261222-132 EC-04（W-14）：**本 run 真实检索标识的引用验收**（编排层）。

**它补哪一格**：`retrieval_report_from_the_run_chain` 与 `research_report_plan` 的合约
purpose 要求引用本 run 真实检索到的标识，但 `acceptance_criteria` 只有产物存在与
`EVIDENCE_COVERAGE` ⇒ 零引用照样过门。本模块在**验收门内**追加一条判据（与
`novelty_claim_step` 同形）：不改 `AcceptanceCriterionType` 词表、不动 `evaluate_contract`。

判什么（缺一即点名判负）：

- `retrieval_report_from_the_run_chain`：本 run 的 `retrieval_report` 块里 `cited_ids`
  必须是非空列表，且至少一条（去前缀、大小写不敏感）命中**本 run canonical tool
  evidence 里真实出现的标识**（`sources_of`，与 `novelty_claim` / 事实表同一抽取口径）；
- `research_report_plan`：`research_plan` 的交付物正文（模型全文；信封形态取 `content`）
  必须至少出现一条本 run 真实检索标识（逐字、大小写不敏感）。

**边界**：无工具检索证据 ⇒ 不适用（判过并点名理由，不空真判负）；其它合约 ⇒ 返回
`None`（既有行为逐字不变）；本 run 制品缺失 / 读不出 ⇒ fail-closed 判负并点名。
**只判「引了真实标识」，不判引用是否相关或支持主张**（`NOT_JUDGED` 逐字不动）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration.phase_input_material import declared_object
from packages.application.run_orchestration.report_facts import (
    evidence_of_run,
    sources_of,
)

#: 受判合约 id（与 `examples/contracts/task_contracts.yaml` 的键逐字一致）。
RETRIEVAL_CONTRACT_ID = "retrieval_report_from_the_run_chain"
PLAN_CONTRACT_ID = "research_report_plan"
#: 判据在门里的名字（判词前缀；读面按它归组）。
CITATION_CRITERION = "RETRIEVED_IDENTIFIER_CITED"
#: 标识前缀（`PMID:` / `DOI:` / `arXiv:`）；命中时先剥前缀再比。
_PREFIXES: tuple[str, ...] = ("PMID:", "DOI:", "ARXIV:")
#: 交付物信封的正文键（`real_research_deliverable_v1`）。
_ENVELOPE_CONTENT_KEY = "content"


def bare_identifier(item: str) -> str:
    """`PMID:123` → `123`（只剥闭集前缀；其余形态原样，不猜）。"""
    text = str(item).strip()
    upper = text.upper()
    for prefix in _PREFIXES:
        if upper.startswith(prefix):
            return text[len(prefix) :].strip()
    return text


def _retrieved_identifiers(deps: Any, run_id: str) -> tuple[tuple[str, ...], str | None]:
    """本 run 的 canonical 工具证据 → 真实检索标识（去重、稳定序）与失败原因。"""
    artifacts = getattr(deps, "artifacts", None)
    ledger = getattr(deps, "ledger", None)
    if artifacts is None or ledger is None:
        return (), "retrieval evidence is unreadable (artifacts or ledger is not wired)"
    try:
        sources = sources_of(artifacts, evidence_of_run(ledger, run_id))
    except Exception as error:  # noqa: BLE001 - 判据自身失败必须判负，不静默放行
        return (), f"retrieval evidence is unreadable: {error}"
    return tuple(dict.fromkeys(str(item["identifier"]) for item in sources)), None


def _deliverable(
    artifacts: Any, task_id: str, key: str
) -> tuple[Mapping[str, Any] | None, str, str | None]:
    """会话结果里的指定块；返回 `(块对象, 模型全文, 失败原因)`。

    模型全文优先取信封 `content`（W-14 对 `research_plan` 判的是**正文**里出现真实检索
    标识 —— 只判 JSON 块会丢掉正文里的标识）；直形态退回块对象 JSON 文本。
    """
    artifact_id = f"{task_id}:{key}"
    meta = artifacts.meta(artifact_id)
    if meta is None:
        return None, "", f"the run carries no {key} deliverable to judge"
    try:
        raw = json.loads(artifacts.get(artifact_id).decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        return None, "", f"{key} artifact is not valid JSON: {error}"
    if not isinstance(raw, Mapping):
        return None, "", f"{key} artifact is not a JSON object"
    content = raw.get(_ENVELOPE_CONTENT_KEY)
    if isinstance(content, str):
        envelope = {"content": content, "declared_artifact": key}
        try:
            payload = declared_object(envelope, key=key)
        except InvalidInputError as error:
            return None, "", str(error)
        return payload, content, None
    return raw, json.dumps(raw, ensure_ascii=False, sort_keys=True), None


def _cited_ids(payload: Mapping[str, Any]) -> tuple[list[str], str | None]:
    """`retrieval_report` 块 → `cited_ids` 列表（空 / 缺失 / 非列表 ⇒ 原因）。"""
    block = payload.get("retrieval_report")
    if not isinstance(block, Mapping):
        return [], "retrieval_report block is missing"
    cited = block.get("cited_ids")
    if not isinstance(cited, list) or not cited:
        return [], "cited_ids is empty or not a list"
    items = [str(item).strip() for item in cited if str(item).strip()]
    if not items:
        return [], "cited_ids carries no non-empty identifier"
    return items, None


def _cites_any(
    identifiers: tuple[str, ...], *, cited: list[str] | None = None, text: str | None = None
) -> bool:
    if cited is not None:
        known = {item.casefold() for item in identifiers}
        return any(bare_identifier(item).casefold() in known for item in cited)
    if text is None:
        return False
    lowered = text.casefold()
    return any(identifier.casefold() in lowered for identifier in identifiers)


def _reject(reason: str) -> str:
    return f"{CITATION_CRITERION} rejected: {reason}"


def _retrieval_verdict(deps: Any, task_id: str, identifiers: tuple[str, ...]) -> str | None:
    artifacts = getattr(deps, "artifacts", None)
    if artifacts is None:
        return _reject("artifacts store is not wired")
    payload, _text, reason = _deliverable(artifacts, task_id, "retrieval_report")
    if payload is None:
        return _reject(reason or "retrieval_report is missing")
    cited, reason = _cited_ids(payload)
    if reason is not None:
        return _reject(reason)
    if _cites_any(identifiers, cited=cited):
        return None
    return _reject(
        f"retrieval_report cites none of this run's retrieved identifiers "
        f"({sorted(identifiers)[:5]})"
    )


def _plan_verdict(deps: Any, task_id: str, identifiers: tuple[str, ...]) -> str | None:
    artifacts = getattr(deps, "artifacts", None)
    if artifacts is None:
        return _reject("artifacts store is not wired")
    payload, text, reason = _deliverable(artifacts, task_id, "research_plan")
    if payload is None:
        return _reject(reason or "research_plan is missing")
    if _cites_any(identifiers, text=text):
        return None
    return _reject(
        f"research_plan cites none of this run's retrieved identifiers ({sorted(identifiers)[:5]})"
    )


def citation_verdict(deps: Any, tctx: Any) -> str | None:
    """本任务若受 W-14 判据约束，返回判词（`None` = 通过、不适用或其它合约）。"""
    contract_id = str(getattr(getattr(tctx, "contract", None), "id", "") or "")
    if contract_id not in {RETRIEVAL_CONTRACT_ID, PLAN_CONTRACT_ID}:
        return None
    task = getattr(tctx, "task", None)
    run_id = str(getattr(getattr(task, "run_id", None), "value", ""))
    task_id = str(getattr(getattr(task, "id", None), "value", ""))
    identifiers, error = _retrieved_identifiers(deps, run_id)
    if error is not None:
        return _reject(error)
    if not identifiers:
        return None
    if contract_id == RETRIEVAL_CONTRACT_ID:
        return _retrieval_verdict(deps, task_id, identifiers)
    return _plan_verdict(deps, task_id, identifiers)


def _attribution_of(gate: Any) -> Any:
    """从既有 `GateOutcome` 取回归因面（不重算）。"""
    from packages.application.run_orchestration.evaluation_gate import GateAttribution

    finding = gate.review_finding
    return GateAttribution(
        reviewer=str(finding.reviewed_by or ""),
        reviewer_model=getattr(finding, "reviewer_model", None),
    )


def with_citation_requirement(deps: Any, tctx: Any, gate: Any) -> Any:
    """W-14 判据并入门（不通过 ⇒ 门不过；其它合约/无检索标识 ⇒ 原 gate 逐字返回）。"""
    rejection = citation_verdict(deps, tctx)
    if rejection is None:
        return gate
    from packages.application.run_orchestration.evaluation_gate import _gate_outcome
    from packages.domain.acceptance import CriterionEvaluation
    from packages.domain.enums import AcceptanceCriterionType

    evaluations = (
        *gate.evaluations,
        CriterionEvaluation(
            criterion_type=AcceptanceCriterionType.CUSTOM_EVALUATOR,
            passed=False,
            reason=rejection,
        ),
    )
    return _gate_outcome(tctx.task, evaluations, False, _attribution_of(gate))


__all__ = [
    "CITATION_CRITERION",
    "PLAN_CONTRACT_ID",
    "RETRIEVAL_CONTRACT_ID",
    "bare_identifier",
    "citation_verdict",
    "with_citation_requirement",
]
