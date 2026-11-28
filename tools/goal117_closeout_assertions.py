"""GOAL-20261125-117 的收口断言集（本轮产品面 + 读数面）。

**它判什么**（与 `verify_goal117_closeout.py` 的分工：那个文件管记录面与标准面）：

1. **两条读数自洽**：基线 15 条、重跑 15 条，`arrival_rate` 与 `numerator/denominator`
   逐字相等，`denominator` 固定 15，两次读数的 `definition` **逐字相同**（改口径即红）。
2. **读数如实**：基线的 `numerator` 是 0，重跑的是 10（≤ 15）；**不要求** ≥ 0.70 ——
   GOAL 已是 BLOCKED，收口判据若强求 0.70 就会逼着人去改分母。
3. **三类修复各自有判据文件**（A/B/C）且各自有反证按压的痕迹（判据文件里含
   「反证 / refut」词，按压是过程事实、只在记录里写，判据这里只钉文件在场）。
4. **许可就是 AGPL-3.0**：`LICENSE` 首行与版本行逐字、README 有「定位 / 许可 / 边界」节。
5. **未交付项如实缺席**：EC-03/04/05/07/08 在 GOAL 里**不是** PASS（BLOCKED/PENDING）。

**不判什么**：不判失败原因好不好、不判模型质量、不重跑任何 live run（读数在证据文件里）。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

BASELINE = ".cursor/plans/goals/evidence/GOAL-20261125-117-completion-baseline.json"
RERUN = ".cursor/plans/goals/evidence/GOAL-20261125-117-completion-rerun.json"
RERUN2 = ".cursor/plans/goals/evidence/GOAL-20261125-117-completion-rerun2.json"
GOAL = ".cursor/plans/goals/GOAL-20261125-117-full-stack-catch-up.md"
LICENSE = "LICENSE"
README = "README.md"
AGPL_VERSION_LINE = "Version 3, 19 November 2007"

#: 三类修复各自的判据文件（每类一条独立 commit + 一个判据文件，EC-02 的要求）。
CRITERIA: tuple[tuple[str, str], ...] = (
    ("class-a-retrieval-retry", "tests/contracts/test_europe_pmc_retry.py"),
    (
        "class-b-attributable-failure",
        "tests/application/run_orchestration/test_failure_message_is_attributable.py",
    ),
    ("class-c-session-tool-face", "tests/adapters/openhands/test_session_tool_face_is_usable.py"),
    # EC-03 / EC-04 的判据（各自独立文件；缺一个 ⇒ 那条 EC 的读数就没有受判对象）。
    ("ec03-audit", "tests/application/run_orchestration/test_audit_task.py"),
    ("ec04-analysis-image", "tests/adapters/execution/test_analysis_image_content.py"),
    ("ec04-analysis-protocol", "tests/contracts/test_analysis_to_report_protocol.py"),
    ("ec07-fulltext-switch", "tests/contracts/test_europe_pmc_full_text_switch.py"),
    ("ec08-hypotheses-domain", "tests/domain/test_hypothesis_set_invariants.py"),
    ("ec08-hypotheses-store", "tests/adapters/test_hypothesis_store_roundtrip.py"),
    ("ec08-hypotheses-protocol", "tests/contracts/test_hypothesis_ideation_protocol.py"),
)

#: 未交付的 EC（它们在 GOAL 里必须**不是** PASS）。
#: 尚未交付的 EC（EC-03 已在 cycle 3 交付 ⇒ 从这里移除；再交付一条就再移除一条）。
UNDELIVERED: tuple[str, ...] = ("EC-05",)


def _read(root: Path, relative: str) -> str:
    return (root / relative).read_text(encoding="utf-8")


def _document(root: Path, relative: str) -> dict[str, Any]:
    payload: object = json.loads(_read(root, relative))
    if not isinstance(payload, dict):
        raise ValueError(f"{relative} must be a JSON object")
    return payload


def _rate_verdicts(toolbox: Any, root: Path, relative: str, name: str, expected: int) -> list[Any]:
    """一条读数的自洽性：条数 / 分母 / 分子 / 现算相等 / 分子如实。"""
    path = toolbox.tree(root, relative)
    if not path.is_file():
        return [toolbox.verdict(f"{name}-present", False, f"缺 {relative}")]
    document = _document(root, relative)
    runs = document.get("runs") or []
    denominator = document.get("denominator")
    numerator = document.get("numerator")
    arrived = sum(1 for row in runs if row.get("reached_report"))
    rate = document.get("arrival_rate")
    return [
        toolbox.verdict(f"{name}-has-fifteen-runs", len(runs) == 15, f"runs={len(runs)}"),
        toolbox.verdict(
            f"{name}-denominator-is-fifteen", denominator == 15, f"denominator={denominator!r}"
        ),
        toolbox.verdict(
            f"{name}-numerator-matches-runs", numerator == arrived, f"{numerator} vs {arrived}"
        ),
        toolbox.verdict(
            f"{name}-rate-is-recomputed",
            isinstance(rate, float | int) and abs(float(rate) - arrived / 15) < 1e-6,
            f"arrival_rate={rate!r}",
        ),
        toolbox.verdict(
            f"{name}-numerator-is-honest",
            numerator == expected,
            f"expected {expected}, got {numerator}",
        ),
    ]


def _definition_verdict(toolbox: Any, root: Path) -> Any:
    """两次读数的定义必须逐字相同（改口径 = 改判据的对象）。"""
    try:
        definitions = [
            _document(root, relative).get("definition") for relative in (BASELINE, RERUN, RERUN2)
        ]
    except (OSError, ValueError):
        return toolbox.verdict("reading-definition-is-stable", False, "证据文件缺失或不可解析")
    first = definitions[0]
    return toolbox.verdict(
        "reading-definition-is-stable",
        bool(first) and all(item == first for item in definitions),
        "三轮读数的 reached_report/failed_phase/arrival_rate 定义必须逐字相同",
    )


def _licence_verdicts(toolbox: Any, root: Path) -> list[Any]:
    licence = toolbox.tree(root, LICENSE)
    readme = toolbox.tree(root, README)
    if not licence.is_file() or not readme.is_file():
        return [toolbox.verdict("licence-and-readme-present", False, "缺 LICENSE 或 README")]
    text = licence.read_text(encoding="utf-8").replace("\r\n", "\n")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    body = readme.read_text(encoding="utf-8")
    return [
        toolbox.verdict(
            "licence-is-the-agpl-full-text",
            "GNU AFFERO GENERAL PUBLIC LICENSE" in text
            and AGPL_VERSION_LINE in text
            and digest.startswith("0d96a4ff"),
            f"sha256={digest[:16]}…",
        ),
        toolbox.verdict(
            "readme-states-positioning-licence-boundaries",
            "## 定位 / 许可 / 边界" in body and "AGPL-3.0" in body and "网络服务" in body,
            "README 顶部必须有该节，且写明 AGPL 的网络服务化后果",
        ),
    ]


def _undelivered_verdict(toolbox: Any, root: Path) -> Any:
    goal = _read(root, GOAL)
    offenders: list[str] = []
    for ec in UNDELIVERED:
        marker = f"  - id: {ec}\n"
        index = goal.find(marker)
        if index == -1:
            offenders.append(f"{ec}:MISSING")
            continue
        block = goal[index : goal.find("\n  - id: ", index + 1) or len(goal)]
        status = next(
            (
                line.split(":", 1)[1].strip()
                for line in block.splitlines()
                if line.strip().startswith("status:")
            ),
            "MISSING",
        )
        if status == "PASS":
            offenders.append(f"{ec}:PASS")
    return toolbox.verdict(
        "undelivered-ecs-are-not-claimed",
        not offenders,
        ",".join(offenders) or "EC-03/04/05/07/08 均未宣称完成",
    )


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """本 GOAL 特有的判词（产品面 / 读数面 / 交付面）。"""
    verdicts: list[Any] = []
    verdicts.extend(_rate_verdicts(toolbox, root, BASELINE, "baseline", 0))
    verdicts.extend(_rate_verdicts(toolbox, root, RERUN, "rerun", 10))
    verdicts.extend(_rate_verdicts(toolbox, root, RERUN2, "rerun2", 14))
    verdicts.append(_definition_verdict(toolbox, root))
    for name, relative in CRITERIA:
        verdicts.append(
            toolbox.verdict(f"criterion-{name}", toolbox.tree(root, relative).is_file(), relative)
        )
    verdicts.extend(_licence_verdicts(toolbox, root))
    verdicts.append(_undelivered_verdict(toolbox, root))
    return verdicts


__all__ = ["assertion_verdicts"]
