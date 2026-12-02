#!/usr/bin/env python3
"""GOAL-20261202-123 的本轮断言集（**形态与读数面**，不重跑 live、不出网）。

它补的三格，都是「散文写了但机器没看」：

1. **两段式与禁 amend 在散文里可机器读**（EC-01）—— 抄一次判据会与
   `tests/tooling/test_two_phase_commit_policy_is_written.py` 分叉，所以这里
   **只**断言「那条判据存在且在树」，不重复它的规则本身。
2. **两层见证的射程真的分开**（EC-03/EC-04）—— 读两个入口的常量与 `CHECKS`：
   m0 见证不含 `.cursor/`、记录见证含它，且记录见证点名了那五个覆盖者。
3. **死 sha 判据带的是有界豁免表**（EC-02/EC-05）—— 读 `DEAD_SHA_EXEMPT` 的
   条目数与理由非空；**不**重算祖先（那要 git 历史，属判据自己的职责）。

**为什么不在验证器里重跑这些判据**：收口验证器要能在**任意树**（两树复检的干净
worktree）上跑，且判词行必须纯净；把 pytest 拉进来会让它变成第二个门。断言集问的是
「机制在不在位、形状对不对」，判据问的是「真树过不过」——两者分工，互不顶替。
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261202-123-two-phase-commit-and-two-layer-witness.md"
POLICY_JUDGE = "tests/tooling/test_two_phase_commit_policy_is_written.py"
SHA_JUDGE = "tests/tooling/test_record_shas_are_ancestors.py"
WITNESS_JUDGE = "tests/tooling/test_record_witness_matches_the_tree.py"
M0_TOOL = "tools/run_m0_with_witness.py"
RECORD_TOOL = "tools/run_record_witness.py"
README = ".cursor/plans/goals/README.md"
PROTOCOL = "docs/architecture/LOCAL_GATE_PROTOCOL.md"

#: 记录见证必须跑到的覆盖者（与 `test_record_face_is_covered_by_the_gate.py` 同源）。
REQUIRED_RECORD_CHECKS: tuple[str, ...] = (
    "tests/tooling",
    "tests/architecture/python",
    "validate_bundle.py",
    "governance-check",
    "docs_consistency_check.py",
)


def _constant_strings(source: str, name: str) -> list[str]:
    """某个模块级常量的**全部字符串字面量**（AST，不执行；`AnnAssign` 也认）。"""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        target: ast.expr | None = None
        value: ast.expr | None = None
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and node.targets:
            target, value = node.targets[0], node.value
        if isinstance(target, ast.Name) and target.id == name and value is not None:
            return [
                str(inner.value)
                for inner in ast.walk(value)
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str)
            ]
    return []


def _exempt_entry_count(source: str) -> int:
    """`DEAD_SHA_EXEMPT` 的条目数（每个条目是一个 `(前缀, 理由)` 二元组）。"""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        target: ast.expr | None = None
        value: ast.expr | None = None
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and node.targets:
            target, value = node.targets[0], node.value
        if isinstance(target, ast.Name) and target.id == "DEAD_SHA_EXEMPT" and value is not None:
            return len(getattr(value, "elts", []))
    return -1


def _ec01(toolbox: Any, root: Path) -> list[Any]:
    readme = toolbox.text(root, README)
    protocol = toolbox.text(root, PROTOCOL)
    return [
        toolbox.verdict(
            "ec01-readme-two-phase",
            "内容提交不写自己的 sha" in readme and "回填提交不列自己" in readme,
            "README 必须明写两段式的两条（不写自己的 sha / 回填不列自己）",
        ),
        toolbox.verdict(
            "ec01-readme-forbids-amend",
            "禁止 `amend`" in readme or "禁止 amend" in readme,
            "README 必须禁止 amend",
        ),
        toolbox.verdict(
            "ec01-readme-order-flips-first",
            _order_ok(readme, "翻 GOAL 终态", "全量 m0 + witness"),
            "README 的收口顺序：翻终态必须在全量 m0 + witness 之前",
        ),
        toolbox.verdict(
            "ec01-protocol-mirrors-the-rule",
            all(
                needle in protocol
                for needle in ("内容提交不写自己的 sha", "回填提交不列自己", "禁止 amend")
            ),
            "协议文档必须与 README 同口径",
        ),
    ]


def _order_ok(text: str, first: str, second: str) -> bool:
    """`first` 在 `second` 之前出现（按段落内的**字符偏移**，同一行也可判）。"""
    marker = "**收口顺序"
    start = text.find(marker)
    if start == -1:
        return False
    rest = text[start:]
    end = rest.find("\n\n")
    paragraph = rest if end == -1 else rest[:end]
    a, b = paragraph.find(first), paragraph.find(second)
    return a != -1 and b != -1 and a < b


def _ec02_ec05(toolbox: Any, root: Path) -> list[Any]:
    source = toolbox.text(root, SHA_JUDGE)
    return [
        toolbox.verdict("ec02-judge-in-tree", bool(source), f"{SHA_JUDGE} 必须在树"),
        toolbox.verdict(
            "ec02-judge-walks-git-ancestry",
            "rev-list" in source and "cat-file" in source and "HEAD" in source,
            "死 sha 判据必须用 git 的祖先关系（rev-list HEAD 做池 + cat-file 解析 token，"
            "不是自己数对象）",
        ),
        toolbox.verdict(
            "ec02-shallow-clone-skips-by-name",
            "is_shallow" in source and "pytest.skip" in source,
            "浅克隆必须点名 skip（与 goal_commit_chain 同口径）",
        ),
        toolbox.verdict(
            "ec02-exempt-table-is-bounded",
            0 <= _exempt_entry_count(source) <= 8,
            "豁免表必须是有界的（实测真树只有 3 条；>8 说明判据打偏了）",
        ),
        toolbox.verdict(
            "ec05-exempt-table-has-entries",
            _exempt_entry_count(source) >= 1,
            "EC-05 要求真 dead 逐条登记（本轮实测 3 条）",
        ),
        toolbox.verdict(
            "ec05-history-not-rewritten",
            "不改写历史" in source or "不批量改写" in source,
            "豁免表必须写明「只登记不改写」",
        ),
    ]


def _ec03_ec04(toolbox: Any, root: Path) -> list[Any]:
    m0 = toolbox.text(root, M0_TOOL)
    record_source = toolbox.text(root, RECORD_TOOL)
    m0_prefixes = _constant_strings(m0, "WATCHED_PREFIXES")
    record_prefixes = _constant_strings(record_source, "WATCHED_PREFIXES")
    record_checks = _constant_strings(record_source, "CHECKS") + _constant_strings(
        record_source, "DESELECTED"
    )
    joined = " ".join(record_checks)
    return [
        toolbox.verdict(
            "ec03-m0-witness-excludes-the-record-face",
            bool(m0_prefixes) and not any(item.startswith(".cursor") for item in m0_prefixes),
            f"m0 见证的受判面不得含 .cursor/（实际 {m0_prefixes}）",
        ),
        toolbox.verdict(
            "ec03-record-witness-entry-in-tree",
            bool(record_source),
            f"{RECORD_TOOL} 必须在树",
        ),
        toolbox.verdict(
            "ec03-record-witness-watches-the-record-face",
            record_prefixes == [".cursor/"],
            f"记录见证的受判面必须恰是 .cursor/（实际 {record_prefixes}）",
        ),
        toolbox.verdict(
            "ec04-record-witness-runs-the-coverers",
            all(needle in joined for needle in REQUIRED_RECORD_CHECKS),
            f"记录见证必须跑到这些覆盖者：{REQUIRED_RECORD_CHECKS}",
        ),
        toolbox.verdict(
            "ec04-product-judge-is-deselected-not-deleted",
            any("test_m0_witness_matches_the_tree.py" in item for item in record_checks),
            "产品面见证判据在记录见证里必须**显式 deselect**（不是悄悄少跑）",
        ),
        toolbox.verdict(
            "ec03-cross-witness-judge-in-tree",
            bool(toolbox.text(root, WITNESS_JUDGE)),
            f"{WITNESS_JUDGE} 必须在树（两枚见证互不顶替的判据）",
        ),
        toolbox.verdict(
            "ec03-both-witnesses-exclude-each-other",
            "M0-WITNESS.json" in record_source and "RECORD-WITNESS.json" in m0,
            "两枚见证的自我指涉边界必须都排除彼此的见证文件",
        ),
    ]


def _ec06(toolbox: Any, root: Path) -> list[Any]:
    goal = toolbox.text(root, GOAL)
    return [
        toolbox.verdict(
            "ec06-goal-records-both-witnesses",
            "全量 m0 + witness" in goal and "记录见证" in goal,
            "EC-06 的收口条件必须同时要求两枚见证",
        ),
        toolbox.verdict(
            "ec06-goal-flips-before-push",
            "翻终态" in goal and "push" in goal,
            "EC-06 必须写明「先翻终态再 push」",
        ),
        toolbox.verdict(
            "ec06-two-tree-sha-required",
            "sha256" in goal and "两树" in goal,
            "EC-06 必须要求两树 sha256",
        ),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    verdicts.extend(_ec01(toolbox, root))
    verdicts.extend(_ec02_ec05(toolbox, root))
    verdicts.extend(_ec03_ec04(toolbox, root))
    verdicts.extend(_ec06(toolbox, root))
    return verdicts


__all__ = ["assertion_verdicts"]
