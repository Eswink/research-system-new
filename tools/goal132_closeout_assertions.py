#!/usr/bin/env python3
"""GOAL-20261222-132 的本轮断言集（形态与读数面；不重跑 live、不出网）。

公共面由 `tools/closeout_recheck_assertions.py` 的 `standard_verdicts` 承担；本文件只写
本 GOAL 特有的断言（八条 EC 各一组）。判据纪律：判关系不判文笔、判词名不含绝对路径、
不读两树写出的判词做一致性断言。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261222-132-citation-closure-and-live-readout.md"
PLAN = ".cursor/plans/tasks/PLAN-20261222-137-citation-closure-and-live-readout.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261222-132-citation-closure-and-live-readout.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261222-132-live-readings.json"
RUN_DIR = ".cursor/plans/goals/evidence/GOAL-20261222-132-live-run"
SELF = "tools/verify_goal132_closeout.py"
ASSERTIONS = "tools/goal132_closeout_assertions.py"

_LADDER_DOMAINS = ("检索", "报告")
_GROUPS = (
    "ec01_w12_cited_only_references",
    "ec02_quality_failure_attribution",
    "ec03_zero_and_placeholder",
    "ec04_citation_requirement",
    "ec05_arxiv_metadata",
    "ec06_docs_and_ladder",
    "ec07_live_run_archive",
    "ec08_closeout",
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
    manuscript = _text(root, "packages/application/deliverable/manuscript.py")
    refs = _text(root, "packages/application/deliverable/references.py")
    assembler = _text(root, "tests/application/test_manuscript_assembler.py")
    assembly = _text(root, "tests/application/test_manuscript_assembly.py")
    return _rows(
        toolbox,
        [
            (
                "ec01-validate-no-orphan-and-zero-rule",
                "def uncited_reference_indices(" in manuscript
                and "index < 1 or index > total" in manuscript
                and "never cited"
                not in manuscript.split("def validate_manuscript", 1)[1].split(
                    "def validate_manuscript_quality", 1
                )[0],
                "validate_manuscript 删除孤儿拒绝并保留越界与 <1 拒绝",
            ),
            (
                "ec01-references-cited-filter-keeps-numbers",
                "cited: Sequence[int] | None" in refs
                and "def render_references(table: ReferenceTable, cited:" in refs
                and "render_references(table, cited=" in manuscript,
                "render_references 按被引集合过滤并保留原编号",
            ),
            (
                "ec01-uncited-footnote-reading",
                "Uncited retrieved records (reading, not a judgement)" in manuscript
                and "uncited_reference_indices(" in manuscript,
                "未引用记录写入手稿脚注 uncited reading",
            ),
            (
                "ec01-tests-cover-cited-only-uncited-zero",
                _has(
                    assembler,
                    "def test_uncited_reference_is_listed_only_as_a_footnote_reading(",
                    "def test_a_zero_citation_is_refused_by_name(",
                    "def test_partial_citations_keep_original_reference_numbers(",
                )
                or _has(
                    assembly,
                    "def test_an_uncited_reference_is_listed_only_as_a_footnote_reading(",
                ),
                "测试覆盖只列被引 / uncited 读数 / [0] 拒绝 / 部分引用保留编号",
            ),
        ],
    )


def _ec02(root: Path, toolbox: Any) -> list[Any]:
    failure = _text(root, "packages/application/run_orchestration/report_failure.py")
    report = _text(root, "packages/application/run_orchestration/report_task.py")
    revision = _text(root, "packages/application/run_orchestration/revision_assembly.py")
    naming = _text(root, "tests/application/deliverable/test_revision_rejection_is_named.py")
    ok1 = _has(
        failure,
        "def manuscript_failure(",
        "FailureCategory.VALIDATION_FAILURE",
        'document="manuscript"',
    )
    ok2 = _has(
        report,
        "except ManuscriptQualityError as error:",
        "_manuscript_failure(task, error, quality=True)",
    )
    ok3 = _has(
        revision,
        "ManuscriptQualityError",
        "except (ManuscriptError, ManuscriptQualityError) as error:",
        "raise RevisionError(str(error))",
    )
    ok4 = _has(naming, "def test_a_revision_rejection_names_the_revised_manuscript(")
    ok4 = ok4 and _has(naming, "unusable")
    return _rows(
        toolbox,
        [
            (
                "ec02-manuscript-failure-vocabulary",
                ok1,
                "manuscript_failure 归入 VALIDATION_FAILURE",
            ),
            ("ec02-report-task-quality-handler", ok2, "报告任务捕获 ManuscriptQualityError"),
            ("ec02-revision-wraps-quality-error", ok3, "改稿链路包成 RevisionError"),
            ("ec02-revision-quality-named-test", ok4, "改稿质量失败判据在树"),
        ],
    )


def _ec03(root: Path, toolbox: Any) -> list[Any]:
    manuscript = _text(root, "packages/application/deliverable/manuscript.py")
    response = _text(root, "packages/application/deliverable/author_response.py")
    assembler = _text(root, "tests/application/test_manuscript_assembler.py")
    response_test = _text(root, "tests/application/test_author_response.py")
    return _rows(
        toolbox,
        [
            (
                "ec03-zero-is-dangling",
                "index < 1 or index > total" in manuscript,
                "结构化校验把 < 1（含 [0]）判为 dangling",
            ),
            (
                "ec03-placeholder-set-and-filter",
                "PLACEHOLDER_WEAKEST_LINKS" in response
                and "def _is_placeholder(" in response
                and all(
                    token in response
                    for token in ('"-"', '"—"', '"n/a"', '"none"', '"null"', '"tbd"')
                )
                and "not _is_placeholder(weakest)" in response,
                "weakest_link 占位值闭集且被 remarks_of 过滤",
            ),
            (
                "ec03-tests-zero-and-placeholder",
                "def test_a_zero_citation_is_refused_by_name(" in assembler
                and "def test_placeholder_weakest_links_add_nothing(" in response_test
                and "def test_the_weakest_link_becomes_a_point(" in response_test,
                "[0] 拒绝与占位过滤两臂都在树",
            ),
        ],
    )


def _ec04(root: Path, toolbox: Any) -> list[Any]:
    step = _text(root, "packages/application/run_orchestration/citation_requirement_step.py")
    wiring = _text(root, "packages/application/run_orchestration/task_phase_helpers.py")
    test = _text(root, "tests/application/run_orchestration/test_citation_requirement.py")
    ok1 = _has(
        step,
        'RETRIEVAL_CONTRACT_ID = "retrieval_report_from_the_run_chain"',
        'PLAN_CONTRACT_ID = "research_report_plan"',
        'CITATION_CRITERION = "RETRIEVED_IDENTIFIER_CITED"',
        "def citation_verdict(",
        "def with_citation_requirement(",
    )
    ok2 = _has(
        wiring,
        "with_citation_requirement",
        "with_citation_requirement(deps, tctx, gate)",
    )
    ok3 = _has(
        test,
        "def test_a_retrieval_report_with_an_empty_cited_ids_is_named(",
        "def test_a_retrieval_report_citing_no_real_identifier_is_named(",
        "def test_a_plan_citing_a_real_identifier_passes(",
        "def test_a_plan_citing_no_real_identifier_is_named(",
        "def test_without_tool_evidence_the_step_is_not_applicable(",
        "def test_an_unrelated_contract_returns_the_same_gate_object(",
    )
    return _rows(
        toolbox,
        [
            ("ec04-step-in-tree", ok1, "citation_requirement_step 判据与常量在树"),
            ("ec04-wired-into-evaluate-gate", ok2, "evaluate_gate 接上 with_citation_requirement"),
            ("ec04-positive-negative-and-na-arms", ok3, "正例 / 负例 / 不适用 / 零回归用例在树"),
        ],
    )


def _ec05(root: Path, toolbox: Any) -> list[Any]:
    refs = _text(root, "packages/application/deliverable/references.py")
    context = _text(root, "packages/application/run_orchestration/retrieval_context.py")
    facts = _text(root, "packages/application/run_orchestration/report_facts.py")
    test = _text(root, "tests/application/test_manuscript_arxiv_references.py")
    ok1 = _has(
        refs,
        "def identifier_of(",
        '"arxiv_id"',
        "journal_ref",
        'published = _text(article, "published")',
    )
    return _rows(
        toolbox,
        [
            (
                "ec05-arxiv-identifier-and-metadata",
                ok1,
                "标识 / 作者字符串 / 年份 / 期刊 fallback 在树",
            ),
            (
                "ec05-context-and-facts-share-identifier",
                "identifier_of" in context and "identifier_of" in facts,
                "retrieval_context / report_facts 委托 references.identifier_of",
            ),
            (
                "ec05-arxiv-tests-in-tree",
                _has(
                    test,
                    "def test_an_arxiv_record_carries_identifier_and_metadata(",
                    "def test_an_arxiv_record_without_journal_ref_names_the_journal(",
                ),
                "arXiv 元数据与缺字段点名两臂在树",
            ),
        ],
    )


def _ec06_not_judged(manuscript_quality: str, sufficiency: str) -> bool:
    return (
        all(
            token in manuscript_quality
            for token in (
                "whether a citation supports the sentence it is attached to",
                "whether the argument holds",
                "whether the method is appropriate",
                "whether the citation set is sufficient",
                "writing style, readability, grammar",
            )
        )
        and sufficiency.count(": int | None = None") == 3
    )


def _ec06(root: Path, toolbox: Any) -> list[Any]:
    prd = _text(root, "docs/product/PRD.md")
    quality = _text(root, "docs/architecture/MANUSCRIPT_QUALITY.md")
    loops = _text(root, "docs/architecture/NESTED_LOOPS.md")
    handoff = _text(root, "docs/architecture/TASK_HANDOFF.md")
    basis = _ladder_basis(root)
    manuscript_quality = _text(root, "packages/application/deliverable/manuscript_quality.py")
    sufficiency = _text(root, "packages/application/deliverable/citation_sufficiency.py")
    return _rows(
        toolbox,
        [
            (
                "ec06-prd-d3-resolved",
                _has(prd, "只列被引用条目", "GOAL-20261222-132"),
                "PRD D-3 写明 W-12 口径",
            ),
            (
                "ec06-manuscript-quality-doc",
                _has(quality, "uncited reading", "GOAL-20261222-132"),
                "MANUSCRIPT_QUALITY 同步",
            ),
            (
                "ec06-nested-loops-doc",
                _has(loops, "只列被引用条目", "GOAL-20261222-132"),
                "NESTED_LOOPS 同步",
            ),
            (
                "ec06-handoff-w14-doc",
                _has(handoff, "RETRIEVED_IDENTIFIER_CITED", "GOAL-20261222-132"),
                "TASK_HANDOFF 同步",
            ),
            (
                "ec06-ladder-collects-this-goal",
                all("GOAL-20261222-132" in basis.get(domain, "") for domain in _LADDER_DOMAINS),
                "检索 / 报告阶梯行收录本 GOAL",
            ),
            (
                "ec06-not-judged-and-thresholds-untouched",
                _ec06_not_judged(manuscript_quality, sufficiency),
                "NOT_JUDGED 五项与阈值常量未改",
            ),
        ],
    )


def _ec07(root: Path, toolbox: Any) -> list[Any]:
    run_readings_path = f"{RUN_DIR}/readings.json"
    run = json.loads(_text(root, run_readings_path) or "{}")
    groups = _evidence(root)
    ec07 = groups.get("ec07_live_run_archive") or {}
    archive_present = _present(
        root,
        "tools/goal132_live_run.py",
        run_readings_path,
        f"{RUN_DIR}/manuscript.md",
        f"{RUN_DIR}/research_report.md",
    )
    truthful = ec07.get("evidence_dir") == RUN_DIR and ec07.get("run_id") == run.get("run_id")
    truthful = truthful and ec07.get("state") == run.get("state")
    if run.get("state") == "SUCCEEDED":
        reading = run.get("citation_reading") or {}
        manuscript = _text(root, f"{RUN_DIR}/manuscript.md")
        ok_citation = (
            reading.get("manuscript_present") is True
            and reading.get("body_marks")
            and set(reading.get("reference_numbers") or []) <= set(reading.get("body_marks") or [])
            and "## References" in manuscript
        )
    else:
        ok_citation = ec07.get("state") == "FAILED" and ec07.get("truthful_failure") is True
    ok_ids = (
        bool(run.get("run_id"))
        and bool(run.get("direction"))
        and run.get("http_status") is not None
    )
    return _rows(
        toolbox,
        [
            ("ec07-run-tool-and-archive-present", archive_present, "live 工具 + 证据目录文件在树"),
            ("ec07-run-readings-ids", ok_ids, "readings.json 有 run_id / 方向 / 退出码"),
            (
                "ec07-citation-closed-or-truthful-failure",
                bool(ok_citation),
                "手稿引用闭合或失败如实归档",
            ),
            ("ec07-summary-group-truthful", truthful, "live-readings ec07 组与归档读数一致"),
        ],
    )


def _ec08(root: Path, toolbox: Any) -> list[Any]:
    data = _evidence(root)
    basis = _ladder_basis(root)
    goal = _text(root, GOAL)
    close = data.get("ec08_closeout") or {}
    summary = data.get("summary") or {}
    eight = all(group in data for group in _GROUPS) and all(
        summary.get(group) is True for group in _GROUPS
    )
    truthful = close.get("verifier") == SELF and close.get("assertions") == ASSERTIONS
    truthful = truthful and close.get("self_assertions_run_by_verifier") is True
    truthful = truthful and close.get("residual_count") == 6
    ladder_ok = all("GOAL-20261222-132" in basis.get(domain, "") for domain in _LADDER_DOMAINS)
    return _rows(
        toolbox,
        [
            ("ec08-evidence-eight-groups", eight, "八组读数齐全且 summary 全真"),
            ("ec08-closeout-group-truthful", truthful, "ec08 组如实指向树内验证器"),
            ("ec08-ladder-collects-this-goal", ladder_ok, "检索 / 报告阶梯收录本 GOAL"),
            (
                "ec08-verifier-and-assertions-in-tree",
                _present(root, SELF, ASSERTIONS, PLAN, RECHECK),
                "验证器 / 断言集 / 子 PLAN / 复检在树",
            ),
            (
                "ec08-residuals-continuous",
                "W-1" in goal and "W-6" in goal and "W-7" not in goal,
                "残余 W-1…W-6 连续",
            ),
        ],
    )


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    builders = (_ec01, _ec02, _ec03, _ec04, _ec05, _ec06, _ec07, _ec08)
    for builder in builders:
        verdicts.extend(builder(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
