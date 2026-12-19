#!/usr/bin/env python3
"""GOAL-20261217-129 的本轮断言集（形态与读数面；不重跑 live、不出网）。

与 GOAL-023…128 的断言集同形：公共面由 `tools/closeout_recheck_assertions.py` 的
`standard_verdicts` 承担；本文件**只写本 GOAL 特有的断言**（七条 EC 各一组）。

**判据纪律**：一律判**关系**（源码里的真实调用 / 声明 / 结构），不判文笔；判词名不含
绝对路径；不读两树写出的判词做一致性断言（输入即输出）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261217-129-loop-bounds-and-capability-leap.md"
PLAN = ".cursor/plans/tasks/PLAN-20261217-134-loop-bounds-and-capability-leap.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261217-129-loop-bounds-and-capability-leap.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261217-129-live-readings.json"
SELF = "tools/verify_goal129_closeout.py"
ASSERTIONS = "tools/goal129_closeout_assertions.py"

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


def _experiment_block(flagship: str) -> str:
    """旗舰协议里 `experiment` 相的那一段（到下一个相声明 `review` 为止）。"""
    return flagship.split("- id: experiment", 1)[-1].split("- id: review", 1)[0]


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
    """EC-01：goto 感知上界 + 精确 DP 交叉验证（含如实登记的差额）。"""
    module = _text(root, "packages/application/protocol_compile/back_edges.py")
    flagship_test = _text(root, "tests/contracts/test_direction_to_manuscript_protocol.py")
    nested = _text(root, "docs/architecture/NESTED_LOOPS.md")
    reading = _evidence(root).get("ec01_worst_case") or {}
    return [
        toolbox.verdict(
            "ec01-goto-aware-bound-and-dp",
            "suffix" in module and "def exact_worst_case_phases(" in module,
            "back_edges 必须同时给 goto 感知上界与精确 DP",
        ),
        toolbox.verdict(
            "ec01-flagship-bound-pinned",
            "worst_case_phases == 32" in flagship_test,
            "旗舰测试必须钉住精确 DP 32（GOAL-130 EC-03 改封顶口径；闭式 48 为旁证）",
        ),
        toolbox.verdict(
            "ec01-old-product-formula-gone",
            "基线相数 × Π(1 + max_iterations)" not in nested,
            "NESTED_LOOPS 不得残留旧乘积公式",
        ),
        toolbox.verdict(
            "ec01-dp-gap-is-recorded-not-faked",
            reading.get("goto_aware_bound") == 48
            and reading.get("exact_dp") == 32
            and reading.get("dp_equals_closed") is False,
            "闭式 48 与精确 DP 32 必须如实并列（不得写成相等）",
        ),
    ]


def _ec02(root: Path, toolbox: Any) -> list[Any]:
    """EC-02：按相工具面兼容遍历 + CHANGED_CRITERIA 登记表 + 合成反证。"""
    criterion = "tests/architecture/python/test_per_phase_face_compatibility.py"
    text = _text(root, criterion)
    sources = (
        "test_session_tool_bindings_exposure.py",
        "test_goal126_flagship_session_tool_face.py",
        "test_preflight_session_tool_bindings.py",
    )
    return [
        toolbox.verdict(
            "ec02-compatibility-traversal",
            "session_tool_face" in text and "phase_tool_providers" in text,
            "兼容遍历必须比对会话面与本相 provider 集",
        ),
        toolbox.verdict(
            "ec02-changed-criteria-registered",
            text.count("ChangedCriterion(") == 3,
            "三条被改判据必须逐条登记",
        ),
        toolbox.verdict(
            "ec02-three-source-docstrings-named",
            all(name in text for name in sources),
            "登记来源必须是三处 docstring",
        ),
        toolbox.verdict(
            "ec02-synthetic-counter-arm",
            "ghost_provider" in text,
            "必须有一条合成不兼容协议的反证臂",
        ),
    ]


def _ec03(root: Path, toolbox: Any) -> list[Any]:
    """EC-03：prior_retrieval 读取器 + 只挂立题相 + 两向按压 + 合约要求引用。"""
    module = _text(root, "packages/application/run_orchestration/prior_retrieval.py")
    test = _text(root, "tests/application/run_orchestration/test_prior_retrieval.py")
    contracts = _text(root, "examples/contracts/task_contracts.yaml")
    return [
        toolbox.verdict(
            "ec03-reader-in-tree",
            "def build_prior_retrieval(" in module and "def with_prior_retrieval(" in module,
            "读取器与 spec 装配都必须存在",
        ),
        toolbox.verdict(
            "ec03-only-question-phase",
            'QUESTION_CONTRACT_ID = "research_question_proposal"' in module,
            "只有立题相挂上一轮检索材料",
        ),
        toolbox.verdict(
            "ec03-two-way-press",
            "def test_changing_the_upstream_report_changes_the_next_prompt(" in test
            and "def test_removing_the_report_or_the_reader_leaves_a_named_absence(" in test,
            "两向按压必须逐条在树",
        ),
        toolbox.verdict(
            "ec03-contract-requires-citation",
            "cite at least one of its identifiers" in contracts,
            "立题合约 purpose 必须要求引用上一轮检索标识符",
        ),
    ]


def _ec04(root: Path, toolbox: Any) -> list[Any]:
    """EC-04：旗舰实验修复回边 + 分类器 + 换一版两臂。"""
    flagship = _text(root, "examples/protocols/direction_to_manuscript_v1.yaml")
    block = _experiment_block(flagship)
    classifier = _text(root, "packages/application/run_orchestration/back_edges_runtime.py")
    audit_test = _text(root, "tests/application/run_orchestration/test_experiment_reentry_audit.py")
    return [
        toolbox.verdict(
            "ec04-flagship-experiment-edge",
            "when: experiment_failed" in block and "goto: plan" in block,
            "旗舰 experiment 相必须声明 experiment_failed → plan",
        ),
        toolbox.verdict(
            "ec04-bound-and-ceiling",
            "result.plan.worst_case_phases == 32"
            in _text(root, "tests/contracts/test_direction_to_manuscript_protocol.py"),
            "精确 DP 32 必须被判据钉住（GOAL-130 EC-03；闭式 48 为旁证）",
        ),
        toolbox.verdict(
            "ec04-classifier-maps-execution-failure",
            "EXPERIMENT_FAILED" in classifier and "EXECUTION_FAILURE" in classifier,
            "执行失败必须映射到实验回边（metrics 校验失败仍走 gate_rejected）",
        ),
        toolbox.verdict(
            "ec04-new-version-arms",
            "_reentry_wrote_a_new_plan" in audit_test,
            "重入换一版必须有两臂（换 / 未换）",
        ),
    ]


def _ec05(root: Path, toolbox: Any) -> list[Any]:
    """EC-05：执行池 + 槽位可配 + 启动前重读 + 读面。"""
    queue = _text(root, "services/api/run_queue.py")
    openapi = _text(root, "docs/api/openapi.m13.json")
    pool_test = _text(root, "tests/api/test_async_run_queue_execution_pool.py")
    return [
        toolbox.verdict(
            "ec05-execution-pool",
            "ThreadPoolExecutor(" in queue and "DEFAULT_EXECUTION_SLOTS = 2" in queue,
            "执行必须有界且缺省 >= 2",
        ),
        toolbox.verdict(
            "ec05-slots-configurable",
            "EXECUTION_SLOTS_ENV" in queue and "execution_slots_from_env" in queue,
            "槽位必须可配",
        ),
        toolbox.verdict(
            "ec05-queue-time-reread",
            "canonical state changed before start" in queue,
            "启动前必须重读 canonical 状态",
        ),
        toolbox.verdict("ec05-read-face", "/run-queue" in openapi, "读面必须暴露队列读数"),
        toolbox.verdict(
            "ec05-pool-criteria",
            "def test_execution_slots_one_serializes_the_runs(" in pool_test,
            "slots=1 旧语义必须被判据钉住",
        ),
    ]


def _ec06(root: Path, toolbox: Any) -> list[Any]:
    """EC-06：commandcode_free 回退池 + 评审链排除 + 授权集合不动 + smoke。"""
    profiles = _text(root, "examples/config/model_profiles.yaml")
    pool_test = _text(root, "tests/loaders/test_commandcode_fallback_pool.py")
    return [
        toolbox.verdict(
            "ec06-profile-in-tree",
            "commandcode_free:" in profiles and "commandcode_crux_alpha" in profiles,
            "commandcode_free 必须以 crux-alpha 为主目标存在",
        ),
        toolbox.verdict(
            "ec06-research-fast-primary-unchanged",
            "research_fast:\n    primary: coding_beta" in profiles,
            "research_fast 的主目标不得改",
        ),
        toolbox.verdict(
            "ec06-review-chain-excluded",
            "def test_no_reviewer_role_chain_reaches_commandcode(" in pool_test,
            "评审角色链必须逐条判 commandcode 排除",
        ),
        toolbox.verdict(
            "ec06-authorized-paid-models-pinned",
            "def test_authorized_paid_models_are_unchanged(" in pool_test,
            "AUTHORIZED_PAID_MODELS 不得被改",
        ),
        toolbox.verdict(
            "ec06-smoke-or-named-skip",
            "requires_live_llm" in pool_test and "pytest.skip(" in pool_test,
            "代理可达时 smoke、不可达时点名 skip",
        ),
    ]


def _ec07(root: Path, toolbox: Any) -> list[Any]:
    """EC-07：证据七组 + 阶梯四域收本 GOAL + 验证器与断言集在树 + 残余登记。"""
    data = _evidence(root)
    groups = (
        "ec01_worst_case",
        "ec02_face_compatibility",
        "ec03_prior_retrieval",
        "ec04_experiment_reentry",
        "ec05_execution_pool",
        "ec06_commandcode",
        "ec07_closeout",
    )
    basis = _ladder_basis(root)
    goal = _text(root, GOAL)
    return [
        toolbox.verdict(
            "ec07-evidence-seven-groups",
            all(group in data for group in groups),
            "证据 JSON 必须七组齐全",
        ),
        toolbox.verdict(
            "ec07-ladder-collects-this-goal",
            all("GOAL-20261217-129" in basis.get(domain, "") for domain in _LADDER_DOMAINS),
            f"阶梯四域都必须收录本 GOAL（读到 {sorted(basis)}）",
        ),
        toolbox.verdict("ec07-verifier-and-assertions-in-tree", _present(root, SELF, ASSERTIONS)),
        toolbox.verdict(
            "ec07-residuals-registered", "W-15" in goal and "W-16" in goal, "本轮新残余必须登记"
        ),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    for builder in (_ec01, _ec02, _ec03, _ec04, _ec05, _ec06, _ec07):
        verdicts.extend(builder(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
