#!/usr/bin/env python3
"""GOAL-20261215-127 的本轮断言集（形态与读数面；不重跑 live、不出网）。

与 GOAL-023…126 的断言集同形：公共面由 `tools/closeout_recheck_assertions.py` 的
`standard_verdicts` 承担；本文件**只写本 GOAL 特有的断言**（十二条 EC 各一组）。

**判据纪律**：一律判**关系**（源码里的真实调用 / 声明 / 结构），不判文笔；判词名不含
绝对路径；不读两树写出的判词做一致性断言（输入即输出）。
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261215-127-research-code-orchestration-leap.md"
PLAN = ".cursor/plans/tasks/PLAN-20261215-132-research-code-orchestration-leap.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261216-127-research-code-orchestration-leap.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261215-127-live-readings.json"
SELF = "tools/verify_goal127_closeout.py"
ASSERTIONS = "tools/goal127_closeout_assertions.py"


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


def _points(root: Path, toolbox: Any, group: str, points: tuple[tuple[str, str], ...]) -> list[Any]:
    """`(文件, 必须出现的锚点)` 逐条判——锚点是关系，不是文案。"""
    return [
        toolbox.verdict(
            f"{group}-{index:02d}",
            needle in _text(root, relative),
            f"{relative} 缺 {needle!r}",
        )
        for index, (relative, needle) in enumerate(points, start=1)
    ]


def _ec01_verdicts(root: Path, toolbox: Any) -> list[Any]:
    manuscript = _text(root, "examples/protocols/direction_to_manuscript_v1.yaml")
    return [
        *_points(
            root,
            toolbox,
            "ec01",
            (
                ("packages/application/session_tool_face.py", "def session_tool_face("),
                (
                    "examples/protocols/direction_to_manuscript_v1.yaml",
                    "provider_id: authoring_write",
                ),
                ("examples/protocols/direction_to_manuscript_v1.yaml", "provider_id: code_exec"),
                ("examples/protocols/direction_to_report_v2.yaml", "provider_id: authoring_write"),
                ("examples/protocols/direction_to_report_v2.yaml", "provider_id: code_exec"),
            ),
        ),
        toolbox.verdict(
            "ec01-write-exec-declared",
            "workspace.write.code" in manuscript and "code.execute" in manuscript,
        ),
        toolbox.verdict(
            "ec01-criterion-is-in-tree",
            _present(root, "tests/architecture/python/test_goal126_flagship_session_tool_face.py"),
        ),
    ]


def _ec02_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec02",
            (
                ("packages/domain/protocols.py", "REVIEW_REJECTED"),
                ("schemas/protocol.schema.json", "review_rejected"),
                ("packages/application/run_orchestration/review_panel_judging.py", "rejection_for"),
                ("examples/protocols/direction_to_manuscript_v1.yaml", "when: review_rejected"),
                ("examples/protocols/direction_to_manuscript_v1.yaml", "goto: plan"),
                ("packages/application/run_orchestration/audit_task.py", "audit_incomplete=True"),
                ("packages/application/run_orchestration/phase_failures.py", "review_unavailable="),
            ),
        ),
        toolbox.verdict(
            "ec02-criterion-is-in-tree",
            _present(
                root, "tests/application/run_orchestration/test_review_rejected_and_producers.py"
            ),
        ),
    ]


def _ec03_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec03",
            (
                (
                    "packages/application/run_orchestration/stop_conditions_runtime.py",
                    "def stop_condition_refusal(",
                ),
                (
                    "packages/application/run_orchestration/stop_conditions_runtime.py",
                    "stop_conditions max_iterations exhausted",
                ),
                (
                    "packages/application/run_orchestration/stop_conditions_runtime.py",
                    "stop_conditions budget_exhausted",
                ),
                (
                    "packages/application/run_orchestration/runner_wiring.py",
                    "budget_policy=_budget_policy_of(context)",
                ),
                (
                    "packages/application/run_orchestration/phase_pause.py",
                    "stop_conditions_runtime",
                ),
            ),
        ),
        toolbox.verdict(
            "ec03-criterion-is-in-tree",
            _present(root, "tests/application/run_orchestration/test_stop_conditions_runtime.py"),
        ),
    ]


def _ec04_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec04",
            (
                ("services/api/round_loop_wiring.py", "def configured_round_loops("),
                ("services/api/composition.py", "round_loops=configured_round_loops()"),
                ("services/api/pg_composition.py", "round_loops=configured_round_loops()"),
                ("packages/application/run_orchestration/runner_wiring.py", "_loops_for"),
            ),
        ),
        toolbox.verdict(
            "ec04-criterion-is-in-tree",
            _present(root, "tests/application/run_orchestration/test_round_loop_product_wiring.py"),
        ),
    ]


def _ec05_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec05",
            (
                (
                    "packages/application/run_orchestration/phase_call_execution.py",
                    "RETRIEVAL_FALLBACK",
                ),
                (
                    "packages/application/run_orchestration/phase_call_execution.py",
                    "RETRIEVAL_UNAVAILABLE",
                ),
                ("services/api/retrieval_wiring.py", "europe_pmc"),
                ("services/api/retrieval_wiring.py", "ncbi_eutils"),
                (
                    "packages/application/run_orchestration/phase_capabilities.py",
                    "ids_from_previous_round",
                ),
            ),
        ),
        toolbox.verdict(
            "ec05-criterion-is-in-tree",
            _present(
                root, "tests/application/run_orchestration/test_retrieval_failover_and_hop.py"
            ),
        ),
    ]


def _ec06_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec06",
            (
                (
                    "packages/application/experiments/design_data.py",
                    'DATA_ARTIFACT_KEY = "data_artifact"',
                ),
                (
                    "packages/application/experiments/design_data.py",
                    "EXPERIMENT_PARAM_DATA_PATH",
                ),
                ("examples/experiments/analysis_group_comparison.py", "data"),
            ),
        ),
        toolbox.verdict(
            "eb06-criterion-is-in-tree",
            _present(root, "tests/application/test_experiment_data_artifact.py"),
        ),
    ]


def _ec07_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec07",
            (
                ("examples/contracts/task_contracts.yaml", "script_source: authored"),
                (
                    "packages/application/experiments/script_authority.py",
                    "AUTHORED_ALLOWED_BY_DEFAULT = False",
                ),
                ("services/api/dto/inspection.py", "arm"),
            ),
        ),
        toolbox.verdict(
            "ec07-criterion-is-in-tree",
            _present(root, "tests/api/test_arm_read_face_and_authored_plan_option.py"),
        ),
    ]


def _ec08_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec08",
            (
                ("adapters/canonical/authoring_read_provider.py", "workspace.read.code"),
                ("examples/config/policy.yaml", "workspace.read.code"),
                ("adapters/canonical/authoring_write_provider.py", "append"),
                ("adapters/execution/code_exec_provider.py", "PREVIEW_MAX_LINES"),
            ),
        ),
        toolbox.verdict(
            "ec08-criterion-is-in-tree",
            _present(root, "tests/application/test_session_read_code_and_append.py"),
        ),
    ]


def _ec09_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec09",
            (
                ("services/api/dto/runs.py", 'alias="async"'),
                ("packages/application/ports/run_store.py", "def claim_ready_run("),
                ("services/api/run_queue.py", "class RunQueueDispatcher"),
                ("services/api/app.py", "_start_run_queue("),
            ),
        ),
        toolbox.verdict(
            "ec09-criterion-is-in-tree", _present(root, "tests/api/test_async_run_queue_api.py")
        ),
    ]


def _ec10_verdicts(root: Path, toolbox: Any) -> list[Any]:
    return [
        *_points(
            root,
            toolbox,
            "ec10",
            (
                ("adapters/execution/code_exec_provider.py", "cancelled=probe"),
                ("adapters/execution/code_exec_provider.py", '"interrupt_reason"'),
                ("packages/application/workspace/session_workspaces.py", "def revoke("),
            ),
        ),
        toolbox.verdict(
            "ec10-criterion-is-in-tree",
            _present(
                root,
                "tests/application/test_session_exec_interrupt.py",
                "tests/adapters/execution/test_docker_backend_unit.py",
            ),
        ),
    ]


def _no_session_switch(root: Path) -> bool:
    """策略里没有 `switch_llm` 属性访问，且会话切换位被赋为 False（AST）。"""
    source = _text(root, "adapters/openhands/llm_fallback.py")
    if not source:
        return False
    tree = ast.parse(source)
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    switched_off = any(
        isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Attribute) and target.attr == "_allow_session_switch"
            for target in node.targets
        )
        and isinstance(node.value, ast.Constant)
        and node.value.value is False
        for node in ast.walk(tree)
    )
    return "switch_llm" not in attributes and switched_off


def _ec11_verdicts(root: Path, toolbox: Any) -> list[Any]:
    strategy = _text(root, "adapters/openhands/llm_fallback.py")
    return [
        *_points(
            root,
            toolbox,
            "ec11",
            (
                ("adapters/openhands/llm_fallback.py", "plan_fallback("),
                ("services/api/runtime_support.py", "attach_session_fallback(llm, spec"),
                (
                    "services/api/runtime_fallback.py",
                    "def gated_fallback_candidates(",
                ),
                (
                    "packages/application/run_orchestration/fallback_audit_events.py",
                    "EventType.MODEL_RESOLVED",
                ),
                (
                    "packages/application/run_orchestration/session_fallback.py",
                    "def fallback_binding(",
                ),
            ),
        ),
        toolbox.verdict(
            "ec11-no-mid-session-switch",
            _no_session_switch(root),
            "策略不得调用 switch_llm，且切换位必须显式为 False",
        ),
        toolbox.verdict(
            "ec11-single-attempt",
            strategy.count("call_fn(") == 1,
            "回退只允许尝试一个候选一次",
        ),
        toolbox.verdict(
            "ec11-criterion-is-in-tree",
            _present(root, "tests/e2e/test_declared_fallback_on_the_run_path.py"),
        ),
    ]


def _residual_numbers(goal: str) -> list[int]:
    """`### 残余` 小节里逐条 `- `W-N`` 的编号（读取器要求的连续序列）。"""
    start = goal.find("### 残余")
    end = goal.find("### 未覆盖范围")
    if start == -1 or end == -1:
        return []
    return [int(match) for match in __import__("re").findall(r"(?m)^- `W-(\d+)`", goal[start:end])]


def _ladder_rows(root: Path, toolbox: Any) -> dict[str, str]:
    """宪章「科研能力阶梯」表里本 GOAL 要前进的四域的 `依据 GOAL` 格。"""
    charter = _text(root, ".cursor/plans/goals/MAINLINE.md")
    rows: dict[str, str] = {}
    for line in charter.splitlines():
        if not line.startswith("|"):
            continue
        cells = [
            cell.replace("**", "").replace("`", "").strip() for cell in line.strip("|").split("|")
        ]
        if len(cells) >= 4 and cells[0] in {"检索", "实验", "复检", "迭代"}:
            rows[cells[0]] = cells[2]
    return rows


def _ec12_verdicts(root: Path, toolbox: Any) -> list[Any]:
    ladder = _ladder_rows(root, toolbox)
    evidence = _evidence(root)
    raw_summary = evidence.get("summary")
    summary: dict[str, Any] = raw_summary if isinstance(raw_summary, dict) else {}
    readings_ok = bool(summary) and all(
        value is True for key, value in summary.items() if key != "schema"
    )
    goal = _text(root, GOAL)
    residuals = _residual_numbers(goal)
    return [
        toolbox.verdict(
            "ec12-four-domains-cite-this-goal",
            all(
                "GOAL-20261215-127" in ladder.get(domain, "")
                for domain in ("检索", "实验", "复检", "迭代")
            ),
            f"阶梯四域的依据格必须引用本 GOAL：{sorted(ladder)}",
        ),
        toolbox.verdict(
            "ec12-evidence-readings-are-complete",
            readings_ok,
            f"证据 JSON 的读数必须齐全：{summary}",
        ),
        toolbox.verdict(
            "ec12-residual-numbers-are-continuous",
            len(residuals) >= 10 and residuals == list(range(1, len(residuals) + 1)),
            f"残余必须从 W-1 起连续（读到 {residuals}）",
        ),
        toolbox.verdict(
            "ec12-ladder-criterion-is-in-tree",
            _present(root, "tests/tooling/test_mainline_research_ladder_advances.py"),
        ),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """本轮全部特有断言（十二条 EC 逐组）。"""
    verdicts: list[Any] = []
    for group in (
        _ec01_verdicts,
        _ec02_verdicts,
        _ec03_verdicts,
        _ec04_verdicts,
        _ec05_verdicts,
        _ec06_verdicts,
        _ec07_verdicts,
        _ec08_verdicts,
        _ec09_verdicts,
        _ec10_verdicts,
        _ec11_verdicts,
        _ec12_verdicts,
    ):
        verdicts.extend(group(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
