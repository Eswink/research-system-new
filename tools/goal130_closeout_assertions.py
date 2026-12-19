#!/usr/bin/env python3
"""GOAL-20261218-130 的本轮断言集（形态与读数面；不重跑 live、不出网）。

与 GOAL-023…129 的断言集同形：公共面由 `tools/closeout_recheck_assertions.py` 的
`standard_verdicts` 承担；本文件**只写本 GOAL 特有的断言**（八条 EC 各一组）。

**判据纪律**：一律判**关系**（源码里的真实调用 / 声明 / 结构），不判文笔；判词名不含
绝对路径；不读两树写出的判词做一致性断言（输入即输出）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261218-130-witness-truth-and-agent-leap.md"
PLAN = ".cursor/plans/tasks/PLAN-20261218-135-witness-truth-and-agent-leap.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261218-130-witness-truth-and-agent-leap.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261218-130-live-readings.json"
PROBE_EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json"
SELF = "tools/verify_goal130_closeout.py"
ASSERTIONS = "tools/goal130_closeout_assertions.py"

_LADDER_DOMAINS = ("检索", "实验", "复检", "迭代")


def _text(root: Path, relative: str) -> str:
    path = root / relative
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _present(root: Path, *paths: str) -> bool:
    return all((root / item).is_file() for item in paths)


def _evidence(root: Path) -> dict[str, Any]:
    raw = _text(root, EVIDENCE)
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _ladder_basis(root: Path) -> dict[str, str]:
    """阶梯表四个域的「依据 GOAL」格（只取该小节）。"""
    text = _text(root, ".cursor/plans/goals/MAINLINE.md")
    basis: dict[str, str] = {}
    for line in text.splitlines():
        if not line.startswith("| "):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0] in _LADDER_DOMAINS and len(cells) >= 3:
            basis[cells[0]] = cells[2]
    return basis


def _ec01(root: Path, toolbox: Any) -> list[Any]:
    """EC-01：红见证修复（豁免登记 + 重跑真绿 + 防手改判据）。"""
    ledger_test = _text(root, "tests/tooling/test_goal_commit_chain_reaches_the_ledger.py")
    hand_edit = _text(root, "tests/tooling/test_witness_fingerprints_match_their_head_tree.py")
    evidence = _evidence(root).get("ec01_record_witness_truth") or {}
    after = evidence.get("after") or {}
    return [
        toolbox.verdict(
            "ec01-readme-commits-exempted",
            "79c0ae32" in ledger_test and "26129fec" in ledger_test,
            "两条 README-only 远端提交必须按先例登记豁免",
        ),
        toolbox.verdict(
            "ec01-record-witness-truly-green",
            after.get("green") is True
            and after.get("terminal_line") == "PASS: record-witness; 5 checks",
            "记录见证必须是重跑得到的真绿（不是手改）",
        ),
        toolbox.verdict(
            "ec01-hand-edit-criterion-in-tree",
            "def test_a_hand_edited_witness_fingerprint_is_refused(" in hand_edit
            and "def test_a_pass_terminal_line_implies_green_in_both_witnesses(" in hand_edit,
            "防手改判据（改 digest / head 判红；PASS 行 ⇒ green 必真）必须在树",
        ),
    ]


def _ec02(root: Path, toolbox: Any) -> list[Any]:
    """EC-02：见证绿成为收口硬门。"""
    standard = _text(root, "tools/closeout_recheck_assertions.py")
    pin_test = _text(root, "tests/tooling/test_closeout_assertions_are_in_tree.py")
    return [
        toolbox.verdict(
            "ec02-standard-verdicts-carry-witness-green",
            '"record-witness-is-green"' in standard and '"m0-witness-is-green"' in standard,
            "standard_verdicts 必须含两条见证绿判词",
        ),
        toolbox.verdict(
            "ec02-witness-green-verdicts-pinned",
            "WITNESS_GREEN_VERDICTS" in pin_test
            and "def test_a_synthetic_red_witness_fails_the_green_verdict(" in pin_test,
            "判据必须钉住两条判词并带 green:false 反证臂",
        ),
    ]


def _ec03(root: Path, toolbox: Any) -> list[Any]:
    """EC-03：W-15 精确记忆化 DP 作封顶值。"""
    module = _text(root, "packages/application/protocol_compile/back_edges.py")
    back_test = _text(root, "tests/contracts/test_protocol_back_edges.py")
    nested = _text(root, "docs/architecture/NESTED_LOOPS.md")
    evidence = _evidence(root).get("ec03_exact_dp_ceiling") or {}
    return [
        toolbox.verdict(
            "ec03-worst-case-is-exact-dp",
            "def exact_worst_case_phases(" in module
            and "return exact_worst_case_phases(protocol, ordered_phase_ids)" in module,
            "worst_case_phases 必须直接返回精确记忆化 DP",
        ),
        toolbox.verdict(
            "ec03-upper-bound-kept-as-reading",
            "def upper_bound(" in module and "upper_bound" in module,
            "闭式上界必须保留为旁证读数 upper_bound",
        ),
        toolbox.verdict(
            "ec03-flagship-dp-32-pinned",
            "worst_case_phases(protocol) == 32" in back_test
            and "worst_case_phases == 32"
            in _text(root, "tests/contracts/test_direction_to_manuscript_protocol.py"),
            "旗舰精确 DP 32 必须在两处判据里钉住",
        ),
        toolbox.verdict(
            "ec03-tighter-than-closed-reverse-arm",
            "def test_the_ceiling_uses_the_exact_dp_not_the_closed_form(" in back_test,
            "闭式 >64 但 DP ≤64 仍接受的反证臂必须在树",
        ),
        toolbox.verdict(
            "ec03-nested-loops-synced",
            "精确记忆化 DP" in nested and "旗舰闭式 48 / 精确 DP 32" in nested,
            "NESTED_LOOPS §5 必须同步为精确 DP 封顶 + 旁证 48/32",
        ),
        toolbox.verdict(
            "ec03-evidence-32",
            evidence.get("exact_dp") == 32 and evidence.get("upper_bound_closed_form") == 48,
            "证据 JSON 必须记 32 / 48",
        ),
    ]


def _ec04(root: Path, toolbox: Any) -> list[Any]:
    """EC-04：PRIOR_RETRIEVAL_CITED 验收判据 + 合约声明 + 两向按压。"""
    acceptance = _text(root, "packages/domain/acceptance.py")
    enums = _text(root, "packages/domain/enums.py")
    contracts = _text(root, "examples/contracts/task_contracts.yaml")
    test = _text(root, "tests/application/run_orchestration/test_prior_round_criteria.py")
    return [
        toolbox.verdict(
            "ec04-enum-and-evaluator-in-tree",
            "PRIOR_RETRIEVAL_CITED" in enums and "_evaluate_prior_retrieval_cited" in acceptance,
            "枚举成员 + 求值器必须在树",
        ),
        toolbox.verdict(
            "ec04-contract-declares-it",
            "type: PRIOR_RETRIEVAL_CITED" in contracts,
            "research_question_proposal 必须声明 PRIOR_RETRIEVAL_CITED",
        ),
        toolbox.verdict(
            "ec04-two-way-press",
            "def test_prior_retrieval_cited_rejects_zero_citation" in test
            and "def test_prior_retrieval_cited_is_not_applicable_without_prior_material" in test
            and "def test_prior_retrieval_cited_changes_when_the_upstream_identifier_changes"
            in test,
            "两向按压 + 不适用带理由 + 改标识符判负变化 必须在树",
        ),
    ]


def _ec05(root: Path, toolbox: Any) -> list[Any]:
    """EC-05：PRIOR_REVIEW_ADDRESSED 验收判据 + 合约声明 + 两向按压。"""
    acceptance = _text(root, "packages/domain/acceptance.py")
    enums = _text(root, "packages/domain/enums.py")
    contracts = _text(root, "examples/contracts/task_contracts.yaml")
    test = _text(root, "tests/application/run_orchestration/test_prior_round_criteria.py")
    anchors = _text(root, "packages/application/run_orchestration/prior_round_anchors.py")
    return [
        toolbox.verdict(
            "ec05-enum-and-evaluator-in-tree",
            "PRIOR_REVIEW_ADDRESSED" in enums and "_evaluate_prior_review_addressed" in acceptance,
            "枚举成员 + 求值器必须在树",
        ),
        toolbox.verdict(
            "ec05-contract-declares-it",
            "type: PRIOR_REVIEW_ADDRESSED" in contracts,
            "research_question_proposal 必须声明 PRIOR_REVIEW_ADDRESSED",
        ),
        toolbox.verdict(
            "ec05-anchor-extraction-in-tree",
            "def prior_review_anchors(" in anchors
            and "def prior_retrieval_identifiers(" in anchors,
            "上一轮锚点 / 标识符提取必须同源在树",
        ),
        toolbox.verdict(
            "ec05-two-way-press",
            "def test_prior_review_addressed_rejects_zero_response" in test
            and "def test_prior_review_addressed_is_not_applicable_without_prior_verdicts" in test
            and "def test_prior_review_addressed_changes_when_the_verdict_anchor_changes" in test,
            "两向按压 + 不适用带理由 + 改锚点判负变化 必须在树",
        ),
    ]


def _ec06(root: Path, toolbox: Any) -> list[Any]:
    """EC-06：Command Code 能力只读 probe + 声明与实测一致 + 评审不引用。"""
    probe_tool = _text(root, "tools/probe_commandcode_capabilities.py")
    test = _text(root, "tests/loaders/test_commandcode_capability_probe.py")
    probe = _evidence(root).get("ec06_commandcode_capability_probe") or {}
    return [
        toolbox.verdict(
            "ec06-probe-tool-in-tree",
            "def probe(" in probe_tool and "COMMANDCODE_API_KEY" in probe_tool,
            "只读 probe 工具必须在树",
        ),
        toolbox.verdict(
            "ec06-probe-evidence-in-tree",
            _present(root, PROBE_EVIDENCE) and probe.get("reachable") in (True, False),
            "probe 证据必须落盘（不可达也照记 reachable=false）",
        ),
        toolbox.verdict(
            "ec06-declaration-matches-reading",
            "def test_capability_declarations_match_the_probe_evidence(" in test,
            "能力声明与实测一致判据必须在树",
        ),
        toolbox.verdict(
            "ec06-reviewer-not-referencing",
            "def test_review_profiles_do_not_reference_commandcode(" in test,
            "评审 profile 不引用 commandcode 的判据必须在树",
        ),
    ]


def _ec07(root: Path, toolbox: Any) -> list[Any]:
    """EC-07：跨 run data_artifact（同 program 上一轮 run 制品）。"""
    module = _text(root, "packages/application/experiments/design_data.py")
    test = _text(root, "tests/application/test_experiment_data_artifact_cross_run.py")
    evidence = _evidence(root).get("ec07_cross_run_data_artifact") or {}
    return [
        toolbox.verdict(
            "ec07-cross-run-resolution-in-tree",
            "def _cross_run_artifact(" in module and "def _cross_run_target(" in module,
            "跨 run 解析必须在 design_data 里",
        ),
        toolbox.verdict(
            "ec07-same-program-other-program-arms",
            "def test_a_prior_runs_artifact_resolves_with_digest_verification(" in test
            and "def test_an_artifact_from_another_program_is_refused_by_name(" in test,
            "同 program 解析 + 他 program 点名拒 两臂必须在树",
        ),
        toolbox.verdict(
            "ec07-digest-and-zero-regression-arms",
            "def test_a_bad_digest_is_refused_by_name(" in test
            and "def test_no_declaration_returns_none(" in test,
            "坏 digest 点名拒 + 无声明零回归 必须在树",
        ),
        toolbox.verdict(
            "ec07-evidence-present",
            evidence.get("other_program_refused_by_name") is True,
            "证据必须记跨 program 拒",
        ),
    ]


def _ec08(root: Path, toolbox: Any) -> list[Any]:
    """EC-08：收口证据 JSON 六组 + 阶梯四域收本 GOAL + 验证器/断言集在树 + 残余连续。"""
    data = _evidence(root)
    groups = (
        "ec01_record_witness_truth",
        "ec02_witness_green_gate",
        "ec03_exact_dp_ceiling",
        "ec04_prior_retrieval_cited",
        "ec05_prior_review_addressed",
        "ec06_commandcode_capability_probe",
        "ec07_cross_run_data_artifact",
        "ec08_closeout",
    )
    basis = _ladder_basis(root)
    goal = _text(root, GOAL)
    return [
        toolbox.verdict(
            "ec08-evidence-six-plus-groups",
            all(group in data for group in groups),
            "证据 JSON 必须六组读数齐全（+ 收口组）",
        ),
        toolbox.verdict(
            "ec08-ladder-collects-this-goal",
            all("GOAL-20261218-130" in basis.get(domain, "") for domain in _LADDER_DOMAINS),
            f"阶梯四域都必须收录本 GOAL（读到 {sorted(basis)}）",
        ),
        toolbox.verdict("ec08-verifier-and-assertions-in-tree", _present(root, SELF, ASSERTIONS)),
        toolbox.verdict(
            "ec08-residuals-registered",
            "W-15" in goal and "W-16" in goal and "W-14" in goal,
            "残余 W-1…W-16 连续登记",
        ),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    for builder in (_ec01, _ec02, _ec03, _ec04, _ec05, _ec06, _ec07, _ec08):
        verdicts.extend(builder(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
