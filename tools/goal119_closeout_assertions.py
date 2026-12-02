#!/usr/bin/env python3
"""GOAL-20261130-119 的**读数面断言集**：九条 EC 逐条核对（不重跑 live、不出网）。

由 `tools/verify_goal119_closeout.py` 按路径加载；只读树与两份 A/B 证据文件。
公共面（受保护判据 / 规模门 / 产品根 / m0 条数 / 两树入口 / 规范页 / 记录自洽）**不在
本文件** —— 那是 `tools/closeout_recheck_assertions.standard_verdicts` 的职责。
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

GOAL = ".cursor/plans/goals/GOAL-20261130-119-loop-reading-integrity.md"
GOAL_118 = ".cursor/plans/goals/GOAL-20261129-118-nested-research-loops.md"
GOAL_091 = ".cursor/plans/goals/GOAL-20261020-091-two-models-judge-the-same-artifact.md"
#: 见证入口的**进行中**标记（与 `tools/run_m0_with_witness.MARKER` 同一路径）。
#: 在场 ⇒ 本判据按既有纪律判「跳过」（理由见 `_witness_sealed`）。
MARKER = ".cursor/plans/goals/evidence/M0-WITNESS.in-progress"
EVIDENCE_2 = ".cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter2.json"
EVIDENCE_3 = ".cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter3.json"
LIVE_TEST = "tests/e2e/test_two_models_judge_the_same_artifact_live.py"
CHARTER_PARSE = "tools/charter_parse.py"
BACK_EDGES = "packages/application/run_orchestration/back_edges_runtime.py"
RETRIEVAL = "packages/application/run_orchestration/retrieval_context.py"
COLLECTOR = "tools/goal119_completion_ab.py"
SCOPE_JUDGE = "tests/tooling/test_tooling_scripts_meet_product_gates.py"
RECOMPUTE = ".cursor/plans/goals/evidence/GOAL-20261130-119-ec04-recompute.json"

#: 「首跑只看到前 12 条」的旧签名：孤儿集合恰是**从 13 起的连续段**（≥5 条）。
_ORPHANS = re.compile(r"reference \[([\d, ]+)\] is never cited in the body")
_ALL_DASHES = "## CI 台账\n\n| 提交 | run | 结论 |\n| --- | --- | --- |\n| `a` | — | — |\n"
_LINK_EMPTY = (
    "## CI 台账\n\n| 提交 | run | 结论 |\n| --- | --- | --- |\n"
    "| `a` | [1](https://github.com/o/r/actions/runs/1) | — |\n"
)


def _load_charter_parse() -> Any:
    path = Path(__file__).resolve().parent / "charter_parse.py"
    spec = importlib.util.spec_from_file_location("goal119_charter_parse", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules["goal119_charter_parse"] = module
    spec.loader.exec_module(module)
    return module


def _read(root: Path, relative: str) -> str:
    path = root.joinpath(*relative.split("/"))
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _json(root: Path, relative: str) -> dict[str, Any]:
    text = _read(root, relative)
    if not text:
        return {}
    try:
        loaded: Any = json.loads(text)
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _runs(document: dict[str, Any]) -> list[dict[str, Any]]:
    rows = document.get("runs")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _audits(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for document in documents
        for row in _runs(document)
        for item in row.get("iteration_audits") or []
    ]


def _orphan_signature_is_gone(documents: list[dict[str, Any]]) -> tuple[bool, str]:
    """没有任何失败判词呈现「孤儿恰是 13 起的连续段」这一旧签名。"""
    offenders: list[str] = []
    for document in documents:
        for row in _runs(document):
            for event in row.get("failure_events") or []:
                match = _ORPHANS.search(str(event))
                if match is None:
                    continue
                numbers = sorted({int(item) for item in re.findall(r"\d+", match.group(1))})
                if len(numbers) >= 5 and numbers == list(range(13, 13 + len(numbers))):
                    offenders.append(str(event))
    return (not offenders, "; ".join(offenders[:2]))


def _ec01(root: Path, toolbox: Any) -> list[Any]:
    parse = _load_charter_parse()
    goal118 = parse.ci_summary(_read(root, GOAL_118))
    goal091 = parse.ci_summary(_read(root, GOAL_091))
    all_dashes = parse.ci_summary(_ALL_DASHES)
    link_empty = parse.ci_summary(_LINK_EMPTY)
    return [
        toolbox.verdict(
            "ec01-zero-green-is-not-all-green",
            all_dashes.verdict != "全绿" and "无判绿行" in all_dashes.verdict,
            all_dashes.verdict,
        ),
        toolbox.verdict(
            "ec01-linked-empty-row-is-unrecorded",
            len(link_empty.unrecorded) == 1 and link_empty.verdict != "全绿",
            link_empty.verdict,
        ),
        toolbox.verdict(
            "ec01-goal091-still-reads-all-green",
            (goal091.green, goal091.no_run, goal091.unrecorded) == (5, 1, ()),
            f"green={goal091.green} no_run={goal091.no_run} unrecorded={len(goal091.unrecorded)}",
        ),
        toolbox.verdict(
            "ec01-goal118-rows-all-concluded",
            (goal118.green, goal118.no_run, goal118.unrecorded) == (25, 1, ()),
            f"green={goal118.green} no_run={goal118.no_run} unrecorded={len(goal118.unrecorded)}",
        ),
    ]


def _ec02(documents: list[dict[str, Any]], toolbox: Any) -> list[Any]:
    audits = _audits(documents)
    dangling = [
        item
        for document in documents
        for row in _runs(document)
        for item in row.get("dangling_verdict_ids") or []
    ]
    return [
        toolbox.verdict(
            "ec02-real-run-has-iteration-audits",
            bool(audits),
            f"audits={len(audits)}（两臂合计；零条则判据失去真 run 对象）",
        ),
        toolbox.verdict(
            "ec02-every-verdict-id-is-named",
            bool(audits) and all(item.get("verdict_id") for item in audits),
            f"{sum(1 for item in audits if not item.get('verdict_id'))} 条 audit 没有 verdict_id",
        ),
        toolbox.verdict(
            "ec02-no-dangling-verdict-ids",
            not dangling,
            f"悬空 {len(dangling)} 条：{dangling[:3]}",
        ),
    ]


def _ec03(root: Path, documents: list[dict[str, Any]], toolbox: Any) -> list[Any]:
    source = _read(root, RETRIEVAL)
    signature_gone, detail = _orphan_signature_is_gone(documents)
    return [
        toolbox.verdict(
            "ec03-prompt-window-is-the-table-window",
            "window = WIDE_RETRIEVAL_ITEMS if requested is None" in source,
            "首跑必须与参考表同窗口（提示词侧加宽是 EC-03 的唯一修法）",
        ),
        toolbox.verdict(
            "ec03-no-thirteen-onward-orphans",
            signature_gone,
            detail or "没有任何失败判词的孤儿集恰是 13 起的连续段",
        ),
    ]


def _ec04(root: Path, documents: list[dict[str, Any]], toolbox: Any) -> list[Any]:
    audits = _audits(documents)
    named = [item for item in audits if item.get("document") in ("manuscript", "revision")]
    revision = [item for item in audits if item.get("document") == "revision"]
    events = [
        str(event)
        for document in documents
        for row in _runs(document)
        for event in row.get("failure_events") or []
    ]
    named_events = [event for event in events if "revised manuscript for run" in event]
    mislabelled = [event for event in events if "narrative for run" in event]
    recompute = _json(root, RECOMPUTE)
    return [
        toolbox.verdict(
            "ec04-audit-carries-a-document",
            bool(named),
            f"带 document 的 audit {len(named)} 条 / 共 {len(audits)} 条",
        ),
        toolbox.verdict(
            "ec04-revision-is-named-as-revision",
            bool(revision) and bool(named_events) and not mislabelled,
            (
                f"revision={len(revision)} named_events={len(named_events)} "
                f"mislabelled={len(mislabelled)}"
            ),
        ),
        toolbox.verdict(
            "ec04-verdict-recomputes-from-persisted-artifacts",
            int(recompute.get("citation_checks") or 0) >= 1 and recompute.get("all_equal") is True,
            f"citation_checks={recompute.get('citation_checks')!r} "
            f"all_equal={recompute.get('all_equal')!r} "
            f"revision_checked={recompute.get('revision_checked')!r}",
        ),
        toolbox.verdict(
            "ec04-fixture-judge-present",
            (root / "tests/application/deliverable/test_revision_rejection_is_named.py").is_file(),
            "重算判据文件必须在树",
        ),
    ]


def _ec05(root: Path, documents: list[dict[str, Any]], toolbox: Any) -> list[Any]:
    runtime = _read(root, BACK_EDGES)
    collector = _read(root, COLLECTOR)
    scope = _read(root, SCOPE_JUDGE)
    with_audits = [
        row for document in documents for row in _runs(document) if row.get("iteration_audit_ids")
    ]
    validation = [
        row
        for document in documents
        for row in _runs(document)
        if row.get("failure_category") == "VALIDATION_FAILURE"
    ]
    return [
        toolbox.verdict(
            "ec05-audit-registers-into-the-ledger",
            "_register_audit_evidence(ledger" in runtime,
            "write_iteration_audit 必须经 ledger 登记（不只是 store.put/mark）",
        ),
        toolbox.verdict(
            "ec05-real-run-reads-iteration-audit-ids",
            bool(with_audits),
            f"包含审计的 run {len(with_audits)} 个（读面空 ⇒ 采集器看不到）",
        ),
        toolbox.verdict(
            "ec05-failure-category-recognizes-validation",
            "is never cited in the body" in collector and bool(validation),
            f"VALIDATION_FAILURE 读数 {len(validation)} 个",
        ),
        toolbox.verdict(
            "ec05-collector-is-in-scope",
            COLLECTOR in scope,
            "采集脚本必须在 IN_SCOPE",
        ),
    ]


def _arm_facts(documents: list[dict[str, Any]]) -> dict[str, Any]:
    """两臂证据的公共读法（行数 / 顺序 / tier / HEAD / arm 声明 / 到达率重算）。"""
    return {
        "counts": [len(_runs(item)) for item in documents],
        "order": [item.get("declared_order") for item in documents],
        "tiers": [item.get("model_tier") for item in documents],
        "heads": [(item.get("code") or {}).get("head") for item in documents],
        "arms": [item.get("arm") or {} for item in documents],
        "rates_ok": all(
            abs(
                float(item.get("arrival_rate") or -1)
                - round(len([r for r in _runs(item) if r.get("reached_report")]) / 15, 6)
            )
            < 1e-9
            for item in documents
        ),
    }


def _ec06(documents: list[dict[str, Any]], toolbox: Any) -> list[Any]:
    facts = _arm_facts(documents)
    counts, order, tiers = facts["counts"], facts["order"], facts["tiers"]
    heads, arms = facts["heads"], facts["arms"]
    return [
        toolbox.verdict(
            "ec06-both-arms-present", len(documents) == 2 and all(documents), "两份证据"
        ),
        toolbox.verdict(
            "ec06-fifteen-runs-each",
            len(counts) == 2 and counts == [15, 15],
            f"{counts}",
        ),
        toolbox.verdict(
            "ec06-denominator-is-fifteen",
            all(d.get("denominator") == 15 for d in documents),
            "分母 15",
        ),
        toolbox.verdict(
            "ec06-retmax-is-twenty",
            all(str(d.get("retmax")) == "20" for d in documents),
            "retmax=20",
        ),
        toolbox.verdict(
            "ec06-declared-order-is-identical",
            len(order) == 2 and order[0] == order[1] and bool(order[0]),
            "两臂同题同序",
        ),
        toolbox.verdict(
            "ec06-tier-is-frozen-and-identical",
            len(tiers) == 2 and tiers[0] == tiers[1] and bool(tiers[0]),
            "两臂 model_tier 逐字相同",
        ),
        toolbox.verdict(
            "ec06-same-code",
            len(heads) == 2 and heads[0] == heads[1] and bool(heads[0]),
            str(heads),
        ),
        toolbox.verdict(
            "ec06-only-max-iterations-differs",
            len(arms) == 2
            and {arms[0].get("max_iterations"), arms[1].get("max_iterations")} == {2, 3}
            and arms[0].get("protocol_sha256") == arms[1].get("protocol_sha256")
            and arms[0].get("arm_text_sha256") != arms[1].get("arm_text_sha256"),
            f"arms={[a.get('max_iterations') for a in arms]}",
        ),
        toolbox.verdict(
            "ec06-arrival-rate-recomputes", facts["rates_ok"], "sum(reached_report)/15"
        ),
    ]


def _ec07(root: Path, documents: list[dict[str, Any]], toolbox: Any) -> list[Any]:
    endpoints = yaml.safe_load(_read(root, "examples/config/llm_endpoints.yaml")) or {}
    allow = ((endpoints.get("llm_endpoints") or {}).get("main") or {}).get("discovery", {}).get(
        "allow_models"
    ) or []
    live = _read(root, LIVE_TEST)
    tiers = [(item.get("model_tier") or {}).get("allow_models") for item in documents]
    # EC-07 的原文断言 `hungerg-free` 保持允许；**2026-12-01 上游把它下线**（410）⇒ 用户拍板
    # 解禁 deepseek/muse。判据改为「四个允许目标恰是当前 tier」+ 旧两模型**不得**回流
    # （回流意味着配置又指向已下线模型）。偏离登记在 GOAL 的 `W-17` 与 RECHECK。
    authorized = {"deepseek-v4.1-flash", "muse-spark-1.3-contributor"}
    return [
        toolbox.verdict(
            "ec07-authorized-tier-is-allowed",
            authorized <= set(allow)
            and "hungerg-free" not in allow
            and "hy4-flash-free" not in allow,
            str(allow),
        ),
        toolbox.verdict(
            "ec07-live-targets-match-the-directory",
            '{"main/beam-free", "main/iceman-contributor-free"}' in live,
            "live 常量必须是 {beam, iceman}",
        ),
        toolbox.verdict(
            "ec07-tier-records-the-authorized-pair",
            len(tiers) == 2 and all(authorized <= set(tier or ()) for tier in tiers),
            str(tiers),
        ),
        toolbox.verdict(
            "ec07-independence-judges-present",
            (root / "tests/contracts/test_direction_to_report_v2_independence.py").is_file()
            and (root / "tests/loaders/test_free_model_only_policy.py").is_file(),
            "独立性 + 免费集合判据必须在树",
        ),
    ]


def _ec08(root: Path, toolbox: Any) -> list[Any]:
    parse = _load_charter_parse()
    text = _read(root, GOAL_118)
    residual = text[text.find("### 残余") : text.find("### 未覆盖范围")]
    items = parse.residual_section(text)
    return [
        toolbox.verdict(
            "ec08-w4-says-partially-mitigated",
            "部分缓解" in text and "EC-03 修" in text,
            "W-4 必须写「部分缓解（首跑仍 12 条，EC-03 修）」",
        ),
        toolbox.verdict(
            "ec08-residual-section-holds-only-w-items",
            "- 2026-11-30（cycle" not in residual,
            "残余节里不得再有 cycle 日志",
        ),
        toolbox.verdict(
            "ec08-w-numbering-is-continuous",
            [item.number for item in items] == list(range(1, len(items) + 1)),
            str([item.number for item in items]),
        ),
    ]


def _goal_status(text: str) -> str:
    """GOAL frontmatter 的 `status:`（`---` 之间那一份）。"""
    body = text.split("---", 2)
    if len(body) < 3:
        return "MISSING"
    for line in body[1].splitlines():
        if line.startswith("status:"):
            return line.split(":", 1)[1].strip()
    return "MISSING"


def _witness_sealed(root: Path, toolbox: Any, witness: dict[str, Any], terminal: str) -> Any:
    """`M0-WITNESS.json` 是否封印了一次全绿 m0（GOAL-122 补上**进行中**这一态）。

    **为什么需要第三种状态**（与 `tests/tooling/test_m0_witness_matches_the_tree.py`
    的同名判据同一条理由，本文件此前漏了它）：见证在门**跑完之后**才写，而本判据
    **本身就在门里**跑 ⇒ 「本次运行里见证还是上一轮那份」是**结构必然**。上一轮若因
    别的 check 判红，本判据就会在下一轮里读到一个**过时的红见证**，把「跑一次门」
    变成永远无法自证 —— 那是把判据变成它自己的反例（GOAL-122 收口实测撞上）。

    区分方式不靠猜：见证入口在 `subprocess.run` 之前写下标记、在 `finally` 里删除
    ⇒ 标记在场 = 正由见证入口跑着，判据**按既有纪律判「跳过」**（判词点名原因，
    不静默通过；`green` 仍如实记在判词里）。标记不在场 ⇒ 照旧要求绿见证。
    """
    marker = root.joinpath(*MARKER.split("/"))
    if marker.is_file():
        return toolbox.verdict(
            "ec09-m0-witness-is-sealed",
            True,
            f"skipped: the witness entry is running this gate (marker present); "
            f"previous witness green={witness.get('green')!r} terminal={terminal!r}",
        )
    return toolbox.verdict(
        "ec09-m0-witness-is-sealed",
        bool(witness.get("green")) and "23 deterministic checks" in terminal,
        f"green={witness.get('green')!r} terminal={terminal!r}",
    )


def _ec09(root: Path, toolbox: Any) -> list[Any]:
    text = _read(root, GOAL)
    status = _goal_status(text)
    linked = [
        line for line in text.splitlines() if "actions/runs/" in line and line.startswith("| `")
    ]
    unfinished = [line for line in linked if re.search(r"\|\s*—\s*\|\s*$", line)]
    recheck = ""
    for line in text.splitlines():
        if line.startswith("latest_recheck:"):
            recheck = line.split(":", 1)[1].strip().strip("'\"")
    witness = _json(root, ".cursor/plans/goals/evidence/M0-WITNESS.json")
    terminal = str(witness.get("terminal_line") or "")
    # 台账要 run id + 结论是**终态**义务：未终态时（m0/witness 在推送前跑）只要求台账存在。
    ledger_ok = (bool(linked) and not unfinished) if status == "ACHIEVED" else "## CI 台账" in text
    return [
        toolbox.verdict(
            "ec09-ledger-rows-carry-a-run-and-a-conclusion",
            ledger_ok,
            f"status={status}；带链接 {len(linked)} 行；未结论 {len(unfinished)} 行",
        ),
        toolbox.verdict(
            "ec09-latest-recheck-resolves",
            bool(recheck) and root.joinpath(*recheck.split("/")).is_file(),
            recheck or "latest_recheck 为空",
        ),
        _witness_sealed(root, toolbox, witness, terminal),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    documents = [_json(root, EVIDENCE_2), _json(root, EVIDENCE_3)]
    documents = [document for document in documents if document]
    verdicts: list[Any] = []
    verdicts.extend(_ec01(root, toolbox))
    verdicts.extend(_ec02(documents, toolbox))
    verdicts.extend(_ec03(root, documents, toolbox))
    verdicts.extend(_ec04(root, documents, toolbox))
    verdicts.extend(_ec05(root, documents, toolbox))
    verdicts.extend(_ec06(documents, toolbox))
    verdicts.extend(_ec07(root, documents, toolbox))
    verdicts.extend(_ec08(root, toolbox))
    verdicts.extend(_ec09(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
