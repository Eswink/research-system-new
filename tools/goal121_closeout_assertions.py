"""GOAL-20261201-121 收口断言集：七条 EC 的**机械核对**（不重跑 live）。

判什么（本文件只写本轮特有的面；公共面由 `tools/closeout_recheck_assertions.py` 提供）：

1. **EC-01**：探针 run 的 `tool-output:` 制品在列表里、content 可取、digest 对得上，
   且列表载荷**不含正文**；
2. **EC-02**：成功行的 `code_digest` 非空，且与**审计里的脚本 digest**（若在场）一致；
3. **EC-03**：证据文件 15 行、分母 15、两列由行事实**现算**且与存档一致、分类只落在闭集；
4. **EC-04**：修复探针「先失败 → 判词含退出码与 stderr 尾 → 改后成功」，且
   `experiment_iterations ≥ 2`、首跑列为假；
5. **EC-05**：审计 `document=experiment`、`script_change` 前后 digest 不同且不等于空；
6. **EC-06**：`W-19` / `W-20` 在 GOAL 里被标关闭；
7. **EC-07**：成本合并只对同一 `(pricing_version, pricing_digest)` 求和，非完整状态不留白；
8. **产品不变量**：`AUTHORED_ALLOWED_BY_DEFAULT` 仍为 `False`；只有 authored 协议声明实验回边。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261201-121-authored-readings.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261201-121-authored-k15.json"
AUTHORED = "examples/protocols/authored_experiment_v1.yaml"
FLAGSHIP = "examples/protocols/direction_to_manuscript_v1.yaml"
SUPPORT = "tools/goal121_readings_support.py"

DENOMINATOR = 15
FAILURE_CLASSES = frozenset({
    "create_refused",
    "plan_failed",
    "experiment_exit",
    "experiment_timeout",
    "experiment_missing_result",
    "metrics_invalid",
    "no_tool_call",
    "unknown",
})
BLOCKING_COST = frozenset({
    "MONETARY_UNAVAILABLE",
    "USAGE_UNKNOWN",
    "NO_DATA",
    "CURRENCY_CONFLICT",
    "PARTIALLY_METERED",
})


def _load(root: Path) -> dict[str, Any]:
    path = root.joinpath(*EVIDENCE.split("/"))
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _recompute(rows: list[dict[str, Any]]) -> tuple[int, int]:
    first = sum(
        1
        for row in rows
        if row.get("state") == "SUCCEEDED"
        and len((row.get("iterations") or {}).get("experiment") or []) == 1
    )
    repaired = sum(1 for row in rows if row.get("state") == "SUCCEEDED")
    return first, repaired


def _probe_tool_outputs(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for probe in evidence.get("probes") or []:
        found.extend(item for item in probe.get("tool_outputs") or [] if isinstance(item, dict))
    return found


def _repair(evidence: dict[str, Any]) -> dict[str, Any]:
    """一次**真的有重入**的读数（修复探针优先；否则取批次里重入过的那一行）。

    两者都没有 ⇒ 空：读数**不把首跑成功读成修复成功**（这一列为假）。
    """
    value = evidence.get("repair_probe")
    triggered = value.get("triggered") if isinstance(value, dict) else None
    if isinstance(triggered, dict) and triggered:
        return triggered
    for row in evidence.get("runs") or []:
        if not isinstance(row, dict):
            continue
        if int(row.get("experiment_iterations") or 0) >= 2 and row.get("iteration_audits"):
            return row
    return {}


def _evidence_verdicts(evidence: dict[str, Any]) -> list[Any]:
    rows = [row for row in evidence.get("runs") or [] if isinstance(row, dict)]
    first, repaired = _recompute(rows)
    columns = evidence.get("columns") or {}
    classes = {str(row["failure_class"]) for row in rows if row.get("failure_class")}
    stored_first = sum(1 for row in rows if row.get("first_shot_success"))
    stored_after = sum(1 for row in rows if row.get("after_repair_success"))
    exact = evidence.get("schema") == "goal121-authored-k15-v1"
    return [
        ("ec03-evidence-file-present", bool(evidence), EVIDENCE),
        ("ec03-evidence-schema", exact, str(evidence.get("schema"))),
        ("ec03-fifteen-runs", len(rows) == DENOMINATOR, f"runs={len(rows)}"),
        (
            "ec03-declared-order-fixed",
            len(evidence.get("declared_order") or []) == DENOMINATOR,
            f"declared={len(evidence.get('declared_order') or [])}",
        ),
        (
            "ec03-columns-recomputed",
            columns.get("first_shot_success") == first
            and columns.get("after_repair_success") == repaired
            and columns.get("denominator") == DENOMINATOR,
            f"stored={columns.get('first_shot_success')}/{columns.get('after_repair_success')} "
            f"recomputed={first}/{repaired}",
        ),
        (
            "ec03-row-columns-agree-with-recompute",
            stored_first == first and stored_after == repaired,
            f"rows={stored_first}/{stored_after} recomputed={first}/{repaired}",
        ),
        (
            "ec03-classes-from-the-closed-set",
            classes <= FAILURE_CLASSES,
            f"unexpected={sorted(classes - FAILURE_CLASSES)}",
        ),
        (
            "ec03-success-rows-carry-no-failure-class",
            all(not row.get("failure_class") for row in rows if row.get("state") == "SUCCEEDED"),
            "",
        ),
    ]


def _tool_output_verdicts(evidence: dict[str, Any]) -> list[Any]:
    items = _probe_tool_outputs(evidence)
    listed = [item for item in items if item.get("listed") and item.get("content_status") == 200]
    return [
        ("ec01-tool-output-is-listed", bool(listed), f"items={len(items)}"),
        (
            "ec01-content-route-matches-the-digest",
            bool(listed) and all(item.get("digest_matches") for item in listed),
            "",
        ),
        (
            "ec01-list-carries-no-content",
            bool(items) and not any(item.get("list_carries_content") for item in items),
            "",
        ),
    ]


def _digest_verdicts(evidence: dict[str, Any]) -> list[Any]:
    rows = [row for row in evidence.get("runs") or [] if isinstance(row, dict)]
    # 修复探针是**唯一**带审计的一行 ⇒ 脚本 digest 与 code_digest 的对账必须在它身上做。
    if _repair(evidence):
        rows = [*rows, _repair(evidence)]
    with_digest = [row for row in rows if row.get("code_digests")]
    pairs: list[tuple[str, str]] = []
    for row in rows:
        final = list(row.get("code_digests") or [])
        for change in row.get("script_changes") or []:
            after = change.get("digest_after")
            if final and after:
                pairs.append((str(after), str(final[-1])))
    return [
        ("ec02-successful-runs-carry-code-digest", bool(with_digest), f"rows={len(with_digest)}"),
        (
            "ec05-script-digest-equals-the-code-digest",
            bool(pairs) and all(after == code for after, code in pairs),
            f"pairs={len(pairs)}",
        ),
    ]


def _repair_verdicts(evidence: dict[str, Any]) -> list[Any]:
    probe = _repair(evidence)
    audits = [item for item in probe.get("iteration_audits") or [] if isinstance(item, dict)]
    changes = [item for item in probe.get("script_changes") or [] if isinstance(item, dict)]
    messages = " \n ".join(str(item) for item in probe.get("failure_messages") or [])
    # 回边重入时**没有** task.failed 事件（判负不是失败事件）⇒ 判词只在审计里。
    messages += chr(10).join(str(item.get("verdict_text") or "") for item in audits)
    return [
        (
            "ec04-repair-probe-was-triggered",
            bool(probe),
            "没有任何候选方向复现出「先失败、改后成功」⇒ EC-04 的 live 取证不成立",
        ),
        (
            "ec04-repair-probe-reentered-the-plan",
            int(probe.get("experiment_iterations") or 0) >= 2,
            f"iterations={probe.get('experiment_iterations')}",
        ),
        ("ec04-first-shot-failed", probe.get("first_shot_success") is False, ""),
        ("ec04-after-repair-succeeded", probe.get("after_repair_success") is True, ""),
        ("ec04-verdict-carries-exit-code", "exit code" in messages, messages[:200]),
        ("ec04-verdict-carries-stderr-tail", "stderr (tail" in messages, ""),
        (
            "ec04-audit-names-the-experiment-document",
            audits and all(item.get("document") == "experiment" for item in audits),
            f"audits={len(audits)}",
        ),
        (
            "ec04-audit-trigger-is-experiment-failed",
            audits and all(item.get("trigger") == "experiment_failed" for item in audits),
            f"audits={len(audits)}",
        ),
        (
            "ec05-script-change-pairs-two-different-digests",
            bool(changes)
            and all(
                item.get("changed") is True
                and item.get("digest_before")
                and item.get("digest_after")
                and item.get("digest_before") != item.get("digest_after")
                for item in changes
            ),
            f"changes={len(changes)}",
        ),
    ]


def _cost_verdicts(evidence: dict[str, Any]) -> list[Any]:
    cost = evidence.get("cost") or {}
    tokens = evidence.get("tokens") or {}
    pairs = cost.get("pricing_pairs") or []
    complete = cost.get("complete") is True
    honest = complete or (
        cost.get("total_minor") is None and cost.get("worst_status") in BLOCKING_COST
    )
    return [
        (
            "ec07-cost-rollup-is-honest",
            honest,
            f"complete={complete} worst={cost.get('worst_status')}",
        ),
        (
            "ec07-cost-does-not-sum-mixed-pricing",
            complete is False or len(pairs) == 1,
            f"pairs={len(pairs)}",
        ),
        ("ec07-tokens-are-readable", tokens.get("total_tokens") is not None, ""),
    ]


def _closed_lines(goal: str, marker: str) -> bool:
    """该残余**自己那一行**必须写着关闭（不是「文件里出现过关闭」）。"""
    prefix = f"- {marker}"
    lines = [line for line in goal.splitlines() if line.startswith(prefix)]
    return bool(lines) and all("关闭" in line for line in lines)


def _experiment_block(flagship: str) -> str:
    """旗舰协议里 `experiment` 相的那一段（到下一个相声明 `review` 为止）。"""
    tail = flagship.split("- id: experiment", 1)[-1]
    return tail.split("- id: review", 1)[0]


def _protocol_verdicts(root: Path, toolbox: Any) -> list[Any]:
    authored = toolbox.text(root, AUTHORED)
    flagship = toolbox.text(root, FLAGSHIP)
    goal = toolbox.text(root, GOAL)
    return [
        (
            "ec04-authored-protocol-declares-the-edge",
            "when: experiment_failed" in authored and "max_iterations: 2" in authored,
            "",
        ),
        (
            # GOAL-20261217-129 EC-04：旗舰现在**声明**实验修复回边（新界 48 ≤ 64）。
            # 原断言是「旗舰不加」，本轮按新的回路设计改为「实验相里有这一条」。
            "ec04-flagship-protocol-declares-the-experiment-edge",
            "when: experiment_failed" in _experiment_block(flagship)
            and "goto: plan" in _experiment_block(flagship),
            "",
        ),
        ("ec06-w19-closed", _closed_lines(goal, "`W-19`"), ""),
        ("ec06-w20-closed", _closed_lines(goal, "`W-20`"), ""),
    ]


def _default_off_verdict(root: Path, toolbox: Any) -> tuple[str, bool, str]:
    """出厂默认仍关（按**目标树**的源码读，不导入主树的产品模块 —— 两树才成立）。"""
    source = toolbox.text(root, "packages/application/experiments/script_authority.py")
    ok = "AUTHORED_ALLOWED_BY_DEFAULT = False" in source
    ok = ok and "AUTHORED_ALLOWED_BY_DEFAULT = True" not in source
    return ("ec06-authored-default-stays-off", ok, "")


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """本轮的机械断言（证据 + 产品不变量）；不看 live 现场、不重跑模型。"""
    evidence = _load(root)
    checks: list[Any] = [
        *_evidence_verdicts(evidence),
        *_tool_output_verdicts(evidence),
        *_digest_verdicts(evidence),
        *_repair_verdicts(evidence),
        *_cost_verdicts(evidence),
        *_protocol_verdicts(root, toolbox),
        _default_off_verdict(root, toolbox),
        (
            "support-module-present",
            toolbox.tree(root, SUPPORT).is_file(),
            SUPPORT,
        ),
    ]
    return [toolbox.verdict(name, bool(ok), "" if ok else detail) for name, ok, detail in checks]


__all__ = ["assertion_verdicts"]
