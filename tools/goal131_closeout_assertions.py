#!/usr/bin/env python3
"""GOAL-20261220-131 的本轮断言集（形态与读数面；不重跑 live、不出网）。

公共面由 `tools/closeout_recheck_assertions.py` 的 `standard_verdicts` 承担；本文件只写
本 GOAL 特有的断言（十条 EC 各一组）。判据纪律：判关系不判文笔、判词名不含绝对路径、
不读两树写出的判词做一致性断言。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261220-131-residuals-and-user-journey.md"
PLAN = ".cursor/plans/tasks/PLAN-20261220-136-residuals-and-user-journey.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261220-131-residuals-and-user-journey.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261220-131-live-readings.json"
PROBE = ".cursor/plans/goals/evidence/GOAL-20261220-131-commandcode-probe.json"
SELF = "tools/verify_goal131_closeout.py"
ASSERTIONS = "tools/goal131_closeout_assertions.py"

_LADDER_DOMAINS = ("检索", "计划", "实验", "复检", "迭代")
_SKIPPED_MODEL = "commandcode-plan/subquadratic/subq-savant-1.4:free"
_GROUPS = (
    "ec01_commandcode_probe_upgrade",
    "ec02_prior_rounds_scope",
    "ec03_hypothesis_selection_gate",
    "ec04_environment_probe_and_mirror",
    "ec05_metric_target_loop",
    "ec06_program_goal_target",
    "ec07_user_skill_prompt",
    "ec08_arxiv_openalex_providers",
    "ec09_web_allowlist_and_figure_tex_export",
    "ec10_closeout",
)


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


def _has(text: str, *needles: str) -> bool:
    return all(needle in text for needle in needles)


def _rows(toolbox: Any, items: list[tuple[str, bool, str]]) -> list[Any]:
    return [toolbox.verdict(name, bool(ok), detail) for name, ok, detail in items]


def _ladder_basis(root: Path) -> dict[str, str]:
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
    """EC-01：probe 重跑 + 能力按实测升格 + 评审不引用。"""
    data = _evidence(root).get("ec01_commandcode_probe_upgrade") or {}
    probe = json.loads(_text(root, PROBE) or "{}")
    models = _text(root, "examples/config/models.yaml")
    tests = _text(root, "tests/loaders/test_commandcode_capability_probe.py")
    skip_ok = any(
        item.get("model") == _SKIPPED_MODEL and item.get("status") == "skipped"
        for item in probe.get("models", [])
    )
    ok1 = probe.get("reachable") is True and probe.get("credential_value_echoed") is False
    n_pass = len(data.get("passed_tool_calls_and_json_schema") or [])
    ok4 = models.count("TOOL_CALLING_NATIVE: *user_declared_supported") >= 9
    ok5 = _has(tests, "def test_capability_declarations_match_the_probe_evidence(")
    ok5 = ok5 and _has(tests, "def test_review_profiles_do_not_reference_commandcode(")
    return _rows(
        toolbox,
        [
            ("ec01-probe-reachable", ok1 and _present(root, PROBE), "probe 证据可达"),
            (
                "ec01-four-models-passed",
                n_pass == 4 and data.get("models_probed") == 5,
                "四模型通过",
            ),
            (
                "ec01-skipped-model-name-exact",
                data.get("skipped") == [_SKIPPED_MODEL] and skip_ok,
                "skipped 模型与 probe 逐字同名",
            ),
            ("ec01-declarations-and-profile-promoted", ok4, "四模型补声明并进工具类候选"),
            ("ec01-criteria-and-reviewer-arm", ok5, "能力 == 实测与评审不引用两臂在树"),
        ],
    )


def _ec02(root: Path, toolbox: Any) -> list[Any]:
    """EC-02：W-14 扩大到同 program 全部更早轮次。"""
    reader = _text(root, "packages/application/run_orchestration/prior_rounds.py")
    retrieval = _text(root, "packages/application/run_orchestration/prior_retrieval.py")
    review = _text(root, "packages/application/run_orchestration/review_outcome.py")
    test = _text(root, "tests/application/run_orchestration/test_prior_rounds_scope.py")
    data = _evidence(root).get("ec02_prior_rounds_scope") or {}
    ok1 = (
        "def resolve_earlier_runs(" in reader
        and _has(retrieval, "resolve_earlier_runs")
        and _has(review, "resolve_earlier_runs")
    )
    ok3 = _has(test, "def test_a_round_before_the_immediately_previous_one_is_visible(")
    ok3 = ok3 and _has(test, "def test_another_programs_earlier_material_stays_unreadable(")
    ok4 = _has(test, "def test_no_earlier_round_still_reports_not_applicable_with_a_reason(")
    return _rows(
        toolbox,
        [
            ("ec02-earlier-rounds-reader", ok1, "更早轮次读取器在树并被两项读取器消费"),
            (
                "ec02-prior-retrieval-aggregates",
                _has(retrieval, "prior_run_ids") and _has(review, "prior_run_ids"),
                "跨轮聚合去重有界",
            ),
            ("ec02-earlier-round-visible-arm", ok3, "更早轮次可见 + 跨 program 不可读"),
            (
                "ec02-not-applicable-with-reason-arm",
                ok4 and data.get("no_earlier_rounds_not_applicable_with_reason") is True,
                "无更早轮次不适用且理由非空",
            ),
        ],
    )


def _ec03(root: Path, toolbox: Any) -> list[Any]:
    """EC-03：多候选 idea 选择门（落库 + 读面 + 审批指定 + 深度分析相）。"""
    gate = _text(root, "packages/application/run_orchestration/hypothesis_gate.py")
    sel = _text(root, "packages/application/run_orchestration/hypothesis_selection.py")
    runs = _text(root, "services/api/routers/runs.py")
    approvals = _text(root, "services/api/routers/approvals.py")
    proto = _text(root, "examples/protocols/hypothesis_ideation_v1.yaml")
    gtest = _text(root, "tests/application/run_orchestration/test_hypothesis_selection_gate.py")
    atest = _text(root, "tests/api/test_hypothesis_selection_api.py")
    data = _evidence(root).get("ec03_hypothesis_selection_gate") or {}
    ok1 = _has(gate, "def assemble_hypothesis_set(")
    ok1 = ok1 and _has(sel, "def register_and_gate_hypothesis(")
    ok1 = ok1 and data.get("hypothesis_store_wired") is True
    ok3 = "selected_candidate" in approvals
    ok3 = ok3 and _has(atest, "def test_decide_with_unknown_candidate_is_422(")
    ok3 = ok3 and _has(
        atest, "def test_decide_without_selected_candidate_keeps_the_binary_semantics("
    )
    ok4 = "- id: deep_analysis" in proto and _has(
        gtest, "def test_the_deep_analysis_contract_requests_the_selected_candidate_block("
    )
    return _rows(
        toolbox,
        [
            ("ec03-assembly-and-store", ok1, "确定性装配 + HypothesisStore 落库接线"),
            (
                "ec03-read-face",
                _has(runs, '@router.get("/{run_id}/hypotheses"')
                and _has(atest, "def test_hypotheses_endpoint_names_503_without_a_store("),
                "hypotheses 读面 + 无 store 503",
            ),
            ("ec03-selected-candidate", ok3, "审批可指定 selected_candidate；未知 422；缺省不变"),
            ("ec03-deep-analysis-phase", ok4, "deep_analysis 相 + 深度分析合约"),
        ],
    )


def _ec04(root: Path, toolbox: Any) -> list[Any]:
    """EC-04：环境自检（真实读数 + 制品 + 提示词槽位 + 镜像回退）。"""
    adapter = _text(root, "adapters/execution/environment_probe.py")
    check = _text(root, "packages/application/run_orchestration/environment_check.py")
    wiring = _text(root, "services/api/retrieval_wiring.py")
    test = _text(root, "tests/application/run_orchestration/test_environment_probe.py")
    data = _evidence(root).get("ec04_environment_probe_and_mirror") or {}
    reader_ok = str(data.get("adapter_reader", "")).startswith(
        "adapters/execution/environment_probe.py"
    )
    ok4 = _has(test, "def test_the_reader_returns_real_host_facts_not_hardcoded(")
    ok4 = ok4 and _has(test, "def test_the_gpu_probe_is_present_or_not_applicable_with_a_reason(")
    ok4 = ok4 and _has(test, "def test_network_public_stays_denied_in_the_shipped_policy(")
    return _rows(
        toolbox,
        [
            (
                "ec04-reader-in-tree",
                _has(adapter, "def read_environment(")
                and _has(adapter, "def probe_gpu(")
                and reader_ok,
                "环境探测读口在树",
            ),
            (
                "ec04-artifact-and-prompt-slot",
                _has(
                    check,
                    "def record_environment_probe(",
                    "ENVIRONMENT_SECTION_TITLE",
                    "def environment_prompt(",
                ),
                "制品 + 提示词槽位",
            ),
            (
                "ec04-mirror-fallback",
                _has(check, "def mirror_decision(") and _has(wiring, "mirror_decision"),
                "镜像回退接线",
            ),
            ("ec04-not-hardcoded-and-no-gpu-arm", ok4, "不写死 / 无 GPU 带理由 / public 仍 deny"),
        ],
    )


def _ec05(root: Path, toolbox: Any) -> list[Any]:
    """EC-05：协议级目标循环（METRIC_TARGET_MET + target_not_met 回边 + 有界）。"""
    enums = _text(root, "packages/domain/enums.py")
    acc = _text(root, "packages/domain/acceptance.py")
    proto = _text(root, "packages/domain/protocols.py")
    helpers = _text(root, "packages/application/run_orchestration/task_phase_helpers.py")
    test = _text(root, "tests/application/run_orchestration/test_metric_target_loop.py")
    data = _evidence(root).get("ec05_metric_target_loop") or {}
    ok3 = _has(test, "def test_the_target_loop_is_bounded_by_max_iterations(")
    ok3 = ok3 and _has(test, "def test_a_protocol_without_declarations_is_unchanged(")
    ok4 = data.get("flagship_worst_case_phases") == 32 and data.get("ceiling") == 64
    ok4 = ok4 and _has(test, "def test_exact_dp_ceiling_for_the_target_loop_stays_within_64(")
    return _rows(
        toolbox,
        [
            (
                "ec05-criterion-and-evaluator",
                "METRIC_TARGET_MET" in enums and _has(acc, "def _evaluate_metric_target_met("),
                "枚举 + 求值器",
            ),
            (
                "ec05-back-edge-when-and-producer",
                _has(proto, 'TARGET_NOT_MET = "target_not_met"')
                and _has(helpers, "def metric_target_not_met("),
                "新回边成员 + 生产者",
            ),
            (
                "ec05-bounded-and-change-arm",
                ok3 and data.get("max_iterations_bounded") is True,
                "有界 + 未声明目标协议不变",
            ),
            ("ec05-flagship-ceiling", ok4, "旗舰最坏相数 ≤ 64"),
        ],
    )


def _ec06(root: Path, toolbox: Any) -> list[Any]:
    """EC-06：程序级 goal target（域字段 + 决策 + API + 零 migration）。"""
    program = _text(root, "packages/domain/program.py")
    decision = _text(root, "packages/application/run_orchestration/program_goal_target.py")
    dto = _text(root, "services/api/dto/programs.py")
    router = _text(root, "services/api/routers/programs.py")
    test = _text(root, "tests/application/run_orchestration/test_program_goal_target.py")
    e2e = _text(root, "tests/e2e/test_program_goal_target_on_the_run_path.py")
    ok4 = _has(test, "def test_no_new_domain_entity_or_migration_for_goal_target(")
    ok4 = ok4 and _has(test, "def test_without_a_goal_target_behaviour_is_unchanged(")
    ok4 = ok4 and _has(test, "def test_goal_not_met_at_the_round_cap_stops_on_guardrail_by_name(")
    ok4 = ok4 and _has(e2e, "def test_goal_met_stops_the_program_by_rule_with_the_reading_cited(")
    return _rows(
        toolbox,
        [
            (
                "ec06-domain-target-optional",
                _has(program, "class ResearchGoalTarget")
                and _has(program, "goal_target: ResearchGoalTarget | None = None"),
                "ResearchProgram 可选 goal_target",
            ),
            ("ec06-decision-in-tree", _has(decision, "def goal_target_decision("), "决策函数在树"),
            (
                "ec06-api-accepts-and-echoes",
                "goal_target:" in dto and "goal_target=" in router,
                "API 接受并回显",
            ),
            ("ec06-no-migration-arm", ok4, "零 migration + 零回归 + guardrail + 达标即停"),
        ],
    )


def _ec07(root: Path, toolbox: Any) -> list[Any]:
    """EC-07：用户自定义 skill（instruction + 用户目录 + SKILL 提示词段）。"""
    tools = _text(root, "packages/domain/tools.py")
    uskills = _text(root, "adapters/contracts/user_skills.py")
    prompt = _text(root, "packages/application/run_orchestration/skill_prompt.py")
    extra = _text(root, "packages/application/run_orchestration/extra_prompt_sections.py")
    test = _text(root, "tests/application/run_orchestration/test_user_skill_prompt.py")
    data = _evidence(root).get("ec07_user_skill_prompt") or {}
    ok3 = _has(prompt, "SKILL_SECTION_TITLE", "TRUNCATED_MARK")
    ok3 = ok3 and _has(extra, "def prompt_with_skill(")
    ok3 = ok3 and _has(
        test, "def test_compose_prompt_renders_skill_section_and_absence_is_byte_identical("
    )
    ok4 = _has(test, "def test_an_overreaching_custom_skill_is_still_denied_by_preflight(")
    ok4 = ok4 and _has(test, "def test_deleting_the_file_removes_the_skill(")
    return _rows(
        toolbox,
        [
            (
                "ec07-instruction-bounded",
                _has(tools, "MAX_SKILL_INSTRUCTION_CHARS", "instruction: str | None = None")
                and data.get("capability_declaration_only") is True,
                "instruction 有界且不授权",
            ),
            (
                "ec07-user-directory",
                _has(uskills, "def scan_user_skills(", "USER_SKILLS_DIR_ENV")
                and _has(test, "def test_scan_names_conflict_malformed_and_duplicates("),
                "用户目录扫描",
            ),
            ("ec07-prompt-section", ok3, "SKILL 提示词段 + 截断 + 缺省不变"),
            ("ec07-overreach-denied", ok4, "越权仍拒 + 删除点名"),
        ],
    )


def _ec08(root: Path, toolbox: Any) -> list[Any]:
    """EC-08：学术源（arXiv + OpenAlex，运行链专用 + failover）。"""
    providers = _text(root, "examples/config/tool_providers.yaml")
    wiring = _text(root, "services/api/retrieval_wiring.py")
    test = _text(root, "tests/contracts/test_arxiv_and_openalex_providers.py")
    data = _evidence(root).get("ec08_arxiv_openalex_providers") or {}
    two_decl = "test_the_two_new_providers_are_declared_with_session_exposed_false("
    return _rows(
        toolbox,
        [
            (
                "ec08-providers-in-tree",
                _present(
                    root, "adapters/research_tools/arxiv.py", "adapters/research_tools/openalex.py"
                )
                and _has(providers, "arxiv:", "openalex:"),
                "adapter 与 provider 声明在树",
            ),
            (
                "ec08-run-chain-only",
                "session_exposed" in providers
                and data.get("session_exposed") is False
                and two_decl in test,
                "运行链专用",
            ),
            (
                "ec08-failover-and-domains",
                "arxiv" in wiring
                and data.get("failover_order") == ["ncbi_eutils", "arxiv"]
                and data.get("domains", {}).get("arxiv") == ["export.arxiv.org", "arxiv.org"],
                "failover 与域名白名单",
            ),
            (
                "ec08-offline-arms",
                _has(test, "def test_undeclared_domain_is_refused_before_network(")
                and _has(test, "def test_timeout_maps_to_port_timeout("),
                "白名单外零请求 + 超时分类",
            ),
        ],
    )


def _ec09(root: Path, toolbox: Any) -> list[Any]:
    """EC-09：allowlist 网页搜索/抓取 + 插图管线 + 可选 .tex 导出。"""
    caps = _text(root, "examples/config/capabilities.yaml")
    policy = _text(root, "examples/config/policy.yaml")
    wtest = _text(root, "tests/contracts/test_web_allowlist_provider.py")
    figure = _text(root, "packages/application/run_orchestration/figure_pipeline.py")
    export = _text(root, "packages/application/run_orchestration/manuscript_export.py")
    ftest = _text(root, "tests/application/run_orchestration/test_figure_pipeline.py")
    etest = _text(root, "tests/application/run_orchestration/test_manuscript_export.py")
    data = _evidence(root).get("ec09_web_allowlist_and_figure_tex_export") or {}
    ok1 = _has(caps, "web.search", "web.fetch")
    ok1 = ok1 and _has(policy, "capability: web.search", "capability: web.fetch")
    ok1 = ok1 and data.get("network_public_still_denied") is True
    ok2 = _present(root, "adapters/research_tools/web_allowlist.py")
    ok2 = ok2 and _has(wtest, "def test_out_of_allowlist_url_refused_before_network(")
    ok2 = ok2 and "test_redirect_to_outside_allowlist_is_refused_without_following(" in wtest
    ok3 = _has(figure, "def assemble_figures(")
    ok3 = ok3 and _has(ftest, "def test_no_figure_manuscript_is_byte_identical(")
    ok3 = ok3 and _has(ftest, "def test_figure_pipeline_copies_registers_and_renders(")
    ok4 = _has(export, "MISSING_TEX_DEPENDENCY")
    ok4 = ok4 and _has(etest, "def test_no_engine_writes_tex_only_and_names_dependency(")
    ok4 = ok4 and _has(etest, "def test_failed_compile_does_not_produce_pdf(")
    return _rows(
        toolbox,
        [
            ("ec09-web-capabilities-and-policy", ok1, "能力 + 策略白名单域，public 仍 deny"),
            ("ec09-allowlist-provider", ok2, "白名单外 / 越界重定向两臂"),
            ("ec09-figure-pipeline", ok3, "figure.png 进手稿 + 无图逐字不变"),
            ("ec09-tex-export-no-fake-pdf", ok4, "无 TeX 只产源码并点名，不产假 PDF"),
        ],
    )


def _ec10(root: Path, toolbox: Any) -> list[Any]:
    """EC-10：证据十组 + 阶梯五域收本 GOAL + 验证器与断言集在树 + 残余连续。"""
    data = _evidence(root)
    basis = _ladder_basis(root)
    goal = _text(root, GOAL)
    close = data.get("ec10_closeout") or {}
    ladder_ok = all("GOAL-20261220-131" in basis.get(domain, "") for domain in _LADDER_DOMAINS)
    ten = all(group in data for group in _GROUPS)
    ten = ten and all(data.get(group) is True for group in _GROUPS[:9])
    truthful = close.get("verifier") == SELF and close.get("assertions") == ASSERTIONS
    truthful = truthful and close.get("self_assertions_run_by_verifier") is True
    truthful = truthful and close.get("residuals_continuous_from") == "W-1"
    truthful = truthful and close.get("residual_count") == 22
    return _rows(
        toolbox,
        [
            ("ec10-evidence-ten-groups", ten, "十组读数齐全且 summary 全真"),
            ("ec10-closeout-group-truthful", truthful, "ec10 组如实指向树内验证器"),
            (
                "ec10-ladder-collects-this-goal",
                ladder_ok,
                "阶梯五域都必须收录本 GOAL（读到 " + ",".join(sorted(basis)) + "）",
            ),
            (
                "ec10-verifier-and-assertions-in-tree",
                _present(root, SELF, ASSERTIONS, PLAN, RECHECK),
                "验证器 / 断言集 / 子 PLAN / 复检在树",
            ),
            (
                "ec10-residuals-continuous",
                "W-1" in goal and "W-22" in goal and "W-23" not in goal,
                "残余 W-1…W-22 连续",
            ),
        ],
    )


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    builders = (_ec01, _ec02, _ec03, _ec04, _ec05, _ec06, _ec07, _ec08, _ec09, _ec10)
    for builder in builders:
        verdicts.extend(builder(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
