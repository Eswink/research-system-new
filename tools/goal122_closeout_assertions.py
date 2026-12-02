"""GOAL-20261202-122 收口断言集：六条 EC 的**机械核对**（不重跑 live）。

公共面（受保护判据 / 规模门 / 产品根 / m0 条数 / 两树入口 / 规范页 / 记录自洽）由
`tools/closeout_recheck_assertions.standard_verdicts` 提供，本文件**一行都不重写**。

本文件只写本轮特有的面：

1. **EC-01**：方向段走**判别式**（已渲染的段原样用）；`compose_prompt` 的方向形参接受
   已渲染 `str`；真实形态下段标题**恰好一次**；
2. **EC-02**：`prompt_section_titles()` 是六个常量的**只读投影**；出口守卫在
   `compose_prompt` 里（`_assert_unique_sections`）且**覆盖全部六个标题**；
3. **EC-03**：缺块是**独立子类**（`MissingExperimentDesignError` ⊂
   `ExperimentDesignUnreadableError`）；派发面只兜这一子类；`design_block_in` 是
   **同一解析器**（两处都走它，不是第二套）；
4. **EC-04**：`execution_failure_reason` 只对 `None` 落回旧文案（`0` 写进判词）；
   `script_readings` 的配对走 `supersedes`（`plan_supersedes` 在树），旧启发式
   （「只在一侧出现」）**不在树**；
5. **EC-05**：证据文件三列由行事实**现算**、分母 15、`baseline_goal121` **单列**
   （不进分母）、缺块标记是两项（不是单个宽词）；
6. **EC-06**：GOAL-121 的 `F-5` / `W-33` / `W-28` / `W-29` 标关闭；产品不变量
   （`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`、protocol 与 contract 未改）。

**如实边界**：本文件不重跑 k=15（那要真凭据与约 31 分钟），只核对**已经落盘的证据**
与产品形态；`verify_goal122_closeout --verdict-only` 的判词逐条可读。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261202-122-prompt-and-plan-integrity.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json"
GOAL_121 = ".cursor/plans/goals/GOAL-20261201-121-authored-readings.md"
#: GOAL-121 的收口复检（F-5 这条**观察**记在这里，GOAL 正文没有它）。
RECHECK_121 = ".cursor/plans/rechecks/RECHECK-20261202-121-authored-readings.md"
RETRIEVAL_PROMPT = "packages/application/run_orchestration/retrieval_prompt.py"
DELIVERABLE_REASK = "packages/application/run_orchestration/deliverable_reask.py"
CLASSIFICATION = "packages/application/experiments/classification.py"
SCRIPT_READINGS = "packages/application/run_orchestration/script_readings.py"
DESIGN_PLAN = "packages/application/experiments/design_from_plan.py"
EXPERIMENT_SUPPORT = "services/api/experiment_support.py"
SUPPORT = "tools/goal122_readings_support.py"
AUTHORED = "examples/protocols/authored_experiment_v1.yaml"
CONTRACTS = "examples/contracts/task_contracts.yaml"

DENOMINATOR = 15
SIX_TITLES = (
    "PROMPT_SECTION_TITLE",
    "PRIOR_SECTION_TITLE",
    "DIRECTION_SECTION_TITLE",
    "REVIEW_MATERIAL_SECTION_TITLE",
    "REVIEW_OUTCOME_SECTION_TITLE",
    "REVIEW_POINTS_SECTION_TITLE",
)


def _load(root: Path) -> dict[str, Any]:
    path = root.joinpath(*EVIDENCE.split("/"))
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _checks(pairs: list[tuple[str, bool, str]]) -> list[tuple[str, bool, str]]:
    return pairs


def _ec01_checks(root: Path, toolbox: Any) -> list[tuple[str, bool, str]]:
    prompt = toolbox.text(root, RETRIEVAL_PROMPT)
    return _checks([
        (
            "ec01-direction-section-discriminator",
            "def _direction_section(value: Any)" in prompt,
            "",
        ),
        (
            "ec01-discriminator-uses-the-title",
            "if text.startswith(DIRECTION_SECTION_TITLE):" in prompt,
            "已渲染的段以段标题开头 ⇒ 原样用（这一句是去重的承重句）",
        ),
        (
            "ec01-prompt-with-direction-renders-once",
            "section = _direction_section(direction)" in prompt,
            "prompt_with_direction 必须走判别式，而不是无条件 render_direction_prompt",
        ),
        (
            "ec01-direction-parameter-is-any",
            "direction: Any = None," in prompt,
            "compose_prompt 的方向形参必须接受已渲染的 str（Any）",
        ),
    ])


def _ec02_checks(root: Path, toolbox: Any) -> list[tuple[str, bool, str]]:
    prompt = toolbox.text(root, RETRIEVAL_PROMPT)
    projection = "def prompt_section_titles() -> tuple[str, ...]:" in prompt
    listed = all(f"        {name}," in prompt for name in SIX_TITLES)
    return _checks([
        ("ec02-title-projection-exists", projection, "prompt_section_titles 是唯一投影"),
        ("ec02-projection-lists-all-six", listed, "投影必须逐条列出六个常量"),
        (
            "ec02-guard-counts-every-title",
            "for title in prompt_section_titles():" in prompt
            and "count = text.count(title)" in prompt,
            "守卫必须遍历投影（参数化覆盖每个标题，不是只钉方向段）",
        ),
        (
            "ec02-guard-is-fail-closed",
            "prompt section title appears {count} times (must be at most once)" in prompt,
            "重复 ⇒ 点名拒绝（消息含标题与次数）",
        ),
        (
            "ec02-guard-at-the-exit",
            "return _assert_unique_sections(text)" in prompt,
            "守卫必须在 compose_prompt 的出口（拼装链上，不是逐段渲染器里）",
        ),
    ])


def _ec03_checks(root: Path, toolbox: Any) -> list[tuple[str, bool, str]]:
    plan = toolbox.text(root, DESIGN_PLAN)
    support = toolbox.text(root, EXPERIMENT_SUPPORT)
    reask = toolbox.text(root, DELIVERABLE_REASK)
    return _checks([
        (
            "ec03-missing-block-has-its-own-subclass",
            "class MissingExperimentDesignError(ExperimentDesignUnreadableError):" in plan,
            "",
        ),
        (
            "ec03-reader-raises-the-subclass",
            "raise MissingExperimentDesignError(" in plan,
            "缺块必须抛子类（畸形 / 越白名单仍抛父类）",
        ),
        (
            "ec03-dispatch-absorbs-only-the-subclass",
            "except MissingExperimentDesignError as error:" in support,
            "派发面只兜缺块；兜父类会放宽畸形与配置错的拒绝语义",
        ),
        (
            "ec03-missing-block-becomes-validation-failure",
            "failure_category=FailureCategory.VALIDATION_FAILURE," in support,
            "任务级失败必须带可回边的类别",
        ),
        (
            "ec03-plan-phase-uses-the-same-parser",
            "design_block_in" in reask and "DESIGN_BLOCK_CONTRACTS" in reask,
            "plan 相的形状检查必须复用实验相那一个解析器（两套会分叉）",
        ),
    ])


def _ec04_checks(root: Path, toolbox: Any) -> list[tuple[str, bool, str]]:
    classification = toolbox.text(root, CLASSIFICATION)
    readings = toolbox.text(root, SCRIPT_READINGS)
    return _checks([
        (
            "ec04-exit-code-none-is-the-only-fallback",
            "if exit_code is None:" in classification,
            "只有 None 落回旧文案（0 必须写进判词）",
        ),
        (
            "ec04-exit-code-is-interpolated",
            'return f"execution failed (exit code {exit_code})"' in classification,
            "",
        ),
        (
            "ec04-pairing-takes-a-supersedes-map",
            "supersedes: Mapping[str, str] | None = None," in readings,
            "配对入参是链，不是「另一侧 id 集」",
        ),
        (
            "ec04-pairing-reads-the-chain-first",
            "def _chain_pair(" in readings and "supersedes.get(item) in before_ids" in readings,
            "",
        ),
        (
            "ec04-unpaired-is-refused-by-name",
            "class ScriptPairingError(ValueError):" in readings
            and "cannot pair the two plan artifacts without a supersedes chain" in readings,
            "无链 ⇒ 点名拒绝（不取排序末项）",
        ),
        (
            "ec04-store-reader-is-in-tree",
            "def plan_supersedes(store: Any, ids: list[str]) -> dict[str, str]:" in readings,
            "",
        ),
        (
            "ec04-old-side-heuristic-is-gone",
            "prefer_absent" not in readings,
            "旧启发式（「只在一侧出现」+ 取末项）必须不在树",
        ),
    ])


def _recompute_columns(rows: list[dict[str, Any]]) -> tuple[int, int, int]:
    first = sum(1 for row in rows if row.get("first_shot_success"))
    repaired = sum(1 for row in rows if row.get("after_repair_success"))
    block = sum(1 for row in rows if row.get("design_block_repaired"))
    return first, repaired, block


def _ec05_checks(evidence: dict[str, Any], toolbox: Any, root: Path) -> list[tuple[str, bool, str]]:
    rows = [row for row in evidence.get("runs") or [] if isinstance(row, dict)]
    stored = evidence.get("columns") or {}
    first, repaired, block = _recompute_columns(rows)
    baseline = evidence.get("baseline_goal121") or {}
    markers = list((evidence.get("markers") or {}).get("missing_design_block") or [])
    return _checks([
        (
            "ec05-evidence-has-fifteen-rows",
            len(rows) == DENOMINATOR,
            f"证据 runs 长度应为 {DENOMINATOR}，实测 {len(rows)}",
        ),
        (
            "ec05-denominator-is-fifteen",
            stored.get("denominator") == DENOMINATOR,
            f"分母恒 15（证据写的是 {stored.get('denominator')!r}）",
        ),
        (
            "ec05-first-column-recomputes",
            stored.get("first_shot_success") == first,
            f"存档 {stored.get('first_shot_success')!r} ≠ 现算 {first}",
        ),
        (
            "ec05-repair-column-recomputes",
            stored.get("after_repair_success") == repaired,
            f"存档 {stored.get('after_repair_success')!r} ≠ 现算 {repaired}",
        ),
        (
            "ec05-third-column-recomputes",
            stored.get("design_block_repaired") == block,
            f"存档 {stored.get('design_block_repaired')!r} ≠ 现算 {block}",
        ),
        (
            "ec05-baseline-is-separate",
            baseline.get("denominator") == DENOMINATOR and "baseline_note" in evidence,
            "GOAL-121 的读数只作对照，单列在 baseline_goal121（不进分母）",
        ),
        (
            "ec05-marker-vocabulary-is-two-parts",
            len(markers) == 2 and "block" not in markers,
            f"缺块标记必须是两项且不含单个宽词 block，实测 {markers}",
        ),
        ("ec05-support-module-present", toolbox.tree(root, SUPPORT).is_file(), SUPPORT),
        (
            "ec05-collector-is-in-tree",
            toolbox.tree(root, "tools/goal122_authored_readings.py").is_file(),
            "",
        ),
    ])


def _closed(text: str, marker: str) -> bool:
    """该残余在 GOAL-121 里被**标关闭**（原文保留 + 出现关闭字样）。

    `marker` 以行内形式出现且同一行带「关闭 / 已修」才算 —— 只把标记写进正文、
    没有关闭事实 ⇒ 不算（那就是「记了但没修」）。
    """
    for line in text.splitlines():
        if marker in line and ("关闭" in line or "已修" in line):
            return True
    return False


def _closed_anywhere(root: Path, toolbox: Any, marker: str) -> bool:
    """GOAL-121 或它的收口复检里任一处标关闭即可（F-5 记在 RECHECK 里）。"""
    for relative in (GOAL_121, RECHECK_121):
        if _closed(toolbox.text(root, relative), marker):
            return True
    return False


def _ec06_checks(root: Path, toolbox: Any, goal: str) -> list[tuple[str, bool, str]]:
    def closed(marker: str) -> bool:
        return _closed_anywhere(root, toolbox, marker)

    return _checks([
        ("ec06-f5-is-closed", closed("F-5"), "GOAL-121 的 F-5 必须标关闭"),
        ("ec06-w33-is-closed", closed("W-33"), "GOAL-121 的 W-33 必须标关闭"),
        ("ec06-w28-is-closed", closed("W-28"), "GOAL-121 的 W-28 必须标关闭"),
        ("ec06-w29-is-closed", closed("W-29"), "GOAL-121 的 W-29 必须标关闭"),
        (
            "ec06-authored-default-still-off",
            "AUTHORED_ALLOWED_BY_DEFAULT = False"
            in toolbox.text(root, "packages/application/experiments/script_authority.py"),
            "出厂默认不得打开",
        ),
        (
            "ec06-authored-protocol-unchanged",
            "authored_experiment_v1_0_0" in toolbox.text(root, AUTHORED),
            "协议仍是同一份（tier 与读数可对照）",
        ),
        (
            "ec06-contracts-still-load",
            "authored_experiment_plan:" in toolbox.text(root, CONTRACTS),
            "",
        ),
        (
            "ec06-goal-records-all-six-ecs",
            all(f"id: EC-{n:02d}" in goal for n in range(1, 7)),
            "GOAL 必须声明 EC-01…EC-06",
        ),
    ])


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """本轮的机械断言（证据 + 产品形态 + 关闭面）；不看 live 现场、不重跑模型。"""
    evidence = _load(root)
    goal = toolbox.text(root, GOAL)
    checks: list[list[tuple[str, bool, str]]] = [
        _ec01_checks(root, toolbox),
        _ec02_checks(root, toolbox),
        _ec03_checks(root, toolbox),
        _ec04_checks(root, toolbox),
        _ec05_checks(evidence, toolbox, root),
        _ec06_checks(root, toolbox, goal),
    ]
    flat = [item for group in checks for item in group]
    return [toolbox.verdict(name, bool(ok), "" if ok else detail) for name, ok, detail in flat]


__all__ = ["assertion_verdicts"]
