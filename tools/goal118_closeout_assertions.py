"""GOAL-20261129-118 的收口断言集（产品面 + 读数面；与主文件的记录面分工）。

**它判什么**（每条对应一条 EC 的可执行事实，不重跑 live）：

1. EC-01：出厂手稿协议声明 `report.on_result → manuscript`；Domain 有五类 finding code 与
   `MAX_PROTOCOL_PHASES = 64`；编译期判据文件在场。
2. EC-02/EC-03：`iteration_audit` 的字段与 `iteration` 事件/读面各有判据文件在场；DTO 与
   `types.ts` 真的声明了 `iterations`。
3. EC-04：`ResourceType` 成员集合与 `BudgetLedger` 端口签名**逐字不变**；读面文件在场。
4. EC-05：前向真跑 `SUCCEEDED` 且 `report` 被重入（`iterations` ≥ 2）、审计带逐字判词与
   改动清单；反向（摘掉 `on_result`）`FAILED` 且失败相是 `report`、无审计。
5. EC-06：出厂只有 `research_manuscript` 声明 `reask.max_retries: 2`。
6. EC-07：完成率 JSON 的 15 条读数自洽、分母固定 15、`definition` 与 GOAL-117 的
   `rerun2` **逐字相同**、`retmax` 为 20。
7. EC-08：对照文档与逆向包结构证据在场（文档在场 ≠ 结构声明已核对；后者由定向判据判）。

**不判什么**：不判「更聪明」、不判评审质量、不重跑任何 live（读数在证据文件里）。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

EC05_FORWARD = ".cursor/plans/goals/evidence/GOAL-20261129-118-ec05-forward.json"
EC05_REVERSE = ".cursor/plans/goals/evidence/GOAL-20261129-118-ec05-reverse.json"
EC07 = ".cursor/plans/goals/evidence/GOAL-20261129-118-completion.json"
GOAL117_RERUN2 = ".cursor/plans/goals/evidence/GOAL-20261125-117-completion-rerun2.json"
STRUCTURE = ".cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md"
LANDSCAPE = "docs/research/nested-loop-landscape-2026-11-29.md"
CONTRACTS = "examples/contracts/task_contracts.yaml"
MANUSCRIPT_PROTOCOL = "examples/protocols/direction_to_manuscript_v1.yaml"

CRITERIA: tuple[tuple[str, str], ...] = (
    ("ec01-back-edges", "tests/contracts/test_protocol_back_edges.py"),
    ("ec02-audit", "tests/application/run_orchestration/test_back_edge_execution.py"),
    ("ec03-events", "tests/application/run_orchestration/test_phase_progress_events.py"),
    ("ec03-read-face", "tests/api/test_run_detail_phases.py"),
    ("ec04-budget", "tests/api/test_run_loop_budget.py"),
    (
        "ec05-prompt",
        "tests/application/run_orchestration/test_phase_rejection_reaches_the_prompt.py",
    ),
    ("ec06-reask", "tests/application/run_orchestration/test_reask_bounded_and_enumerated.py"),
    ("ec08-landscape", "tests/tooling/test_goal118_loop_landscape_sources.py"),
)

_RESOURCE_TYPES: tuple[str, ...] = (
    "MODEL_TOKENS",
    "MODEL_REQUESTS",
    "MODEL_COST",
    "EVALUATION_SCORER",
    "TOOL_REQUESTS",
    "TOOL_COST",
    "CPU_TIME",
    "GPU_TIME",
    "MEMORY",
    "STORAGE",
    "NETWORK",
    "WALL_CLOCK",
    "AGENT_TURNS",
    "PARALLELISM",
)

PHASE_ORDER: tuple[str, ...] = (
    "question",
    "retrieval",
    "novelty",
    "plan",
    "experiment",
    "review",
    "manuscript",
    "editorial",
    "revision",
    "submission",
    "report",
    "audit",
)

_PORT_SIGNATURES: dict[str, str] = {
    "reserve": (
        "(self, reservations: 'tuple[BudgetReservation, ...]', policy: 'BudgetPolicy') -> 'str'"
    ),
    "release": "(self, reservation_ref: 'str') -> 'None'",
    "record_usage": "(self, entry: 'UsageLedgerEntry') -> 'None'",
    "record_usage_batch": "(self, entries: 'tuple[UsageLedgerEntry, ...]') -> 'tuple[str, ...]'",
    "snapshot": "(self) -> 'LedgerSnapshot'",
}


def _read(root: Path, relative: str) -> str:
    return (root / relative).read_text(encoding="utf-8")


def _json(root: Path, relative: str) -> dict[str, Any]:
    """读数文件 → 字典；**缺席 ⇒ 空字典**（由 `_exists_verdicts` 点名，不在此抛栈）。"""
    path = root / relative
    if not path.is_file():
        return {}
    payload: object = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict), relative
    return payload


def _exists_verdicts(toolbox: Any, root: Path) -> list[Any]:
    verdicts: list[Any] = []
    for name, relative in CRITERIA:
        verdicts.append(
            toolbox.verdict(
                f"criterion-file-{name}", toolbox.tree(root, relative).is_file(), relative
            )
        )
    for name, relative in (
        ("landscape", LANDSCAPE),
        ("reverse-pack-structure", STRUCTURE),
        ("ec05-forward-evidence", EC05_FORWARD),
        ("ec05-reverse-evidence", EC05_REVERSE),
        ("ec07-completion-evidence", EC07),
    ):
        verdicts.append(
            toolbox.verdict(f"artifact-{name}", toolbox.tree(root, relative).is_file(), relative)
        )
    return verdicts


def _ec01_verdicts(toolbox: Any, root: Path) -> list[Any]:
    import yaml

    protocol = yaml.safe_load(_read(root, MANUSCRIPT_PROTOCOL))
    report = next(phase for phase in protocol["phases"] if phase["id"] == "report")
    edges = report.get("on_result")
    domain = _read(root, "packages/domain/protocols.py")
    codes = (
        "BACK_EDGE_UNKNOWN_TARGET",
        "BACK_EDGE_NOT_UPSTREAM",
        "BACK_EDGE_ITERATION_BOUND",
        "BACK_EDGE_PHASE_CEILING",
        "BACK_EDGE_ROUND_LOOP_CONFLICT",
    )
    return [
        toolbox.verdict(
            "ec01-protocol-declares-the-report-back-edge",
            # GOAL-20261201-120 EC-09：默认回边上限 2 → 3（依据 GOAL-119 同源 A/B）。
            edges == [{"when": "gate_rejected", "goto": "manuscript", "max_iterations": 3}],
            f"on_result={edges}",
        ),
        toolbox.verdict(
            "ec01-five-finding-codes-exist",
            all(code in domain for code in codes),
            ",".join(code for code in codes if code not in domain),
        ),
        toolbox.verdict(
            "ec01-phase-ceiling-is-64",
            "MAX_PROTOCOL_PHASES = 64" in domain,
            "MAX_PROTOCOL_PHASES 必须是 64",
        ),
    ]


def _ec02_ec03_verdicts(toolbox: Any, root: Path) -> list[Any]:
    dto = _read(root, "services/api/dto/runs.py")
    types = _read(root, "apps/web/src/api/types.ts")
    progress = _read(root, "packages/application/run_orchestration/phase_progress.py")
    audit = _read(root, "packages/application/run_orchestration/back_edges_runtime.py")
    return [
        toolbox.verdict(
            "ec02-audit-carries-the-declared-fields",
            all(
                token in audit
                for token in ("verdict_id", "verdict_text", "changes", "basis", "trigger")
            ),
        ),
        toolbox.verdict("ec03-phase-events-carry-iteration", '"iteration": iteration' in progress),
        toolbox.verdict("ec03-dto-declares-iterations", "iterations: list[int]" in dto),
        toolbox.verdict("ec03-types-declare-iterations", "iterations: number[];" in types),
    ]


def _ec04_verdicts(toolbox: Any, root: Path) -> list[Any]:
    sys.path.insert(0, str(root))
    from inspect import signature

    from packages.application.ports.budget_ledger import BudgetLedger
    from packages.domain.budget import ResourceType

    members = tuple(item.value for item in ResourceType)
    actual = {name: str(signature(getattr(BudgetLedger, name))) for name in _PORT_SIGNATURES}
    return [
        toolbox.verdict(
            "ec04-resource-type-members-unchanged", members == _RESOURCE_TYPES, f"{members}"
        ),
        toolbox.verdict(
            "ec04-budget-ledger-port-unchanged",
            actual == _PORT_SIGNATURES,
            ",".join(name for name, text in actual.items() if _PORT_SIGNATURES[name] != text),
        ),
        toolbox.verdict(
            "ec04-three-layer-read-face-exists",
            (root / "services/api/run_loop_budget.py").is_file()
            and "loop_budget" in _read(root, "services/api/dto/runs.py"),
        ),
    ]


def _failed_phase(phases: dict[str, dict[str, Any]]) -> str:
    """GOAL-117 同口径：第一个 FAILED/CANCELLED；否则 `reached_phase` 的下一相。"""
    failed = [
        phase
        for phase in PHASE_ORDER
        if (phases.get(phase) or {}).get("state") in {"FAILED", "CANCELLED"}
    ]
    if failed:
        return failed[0]
    succeeded = [
        phase for phase in PHASE_ORDER if (phases.get(phase) or {}).get("state") == "SUCCEEDED"
    ]
    if not succeeded:
        return ""
    position = PHASE_ORDER.index(succeeded[-1]) + 1
    return PHASE_ORDER[position] if position < len(PHASE_ORDER) else ""


def _ec05_verdicts(toolbox: Any, root: Path) -> list[Any]:
    forward = _json(root, EC05_FORWARD)
    reverse = _json(root, EC05_REVERSE)
    phases = {row["phase_id"]: row for row in (forward.get("detail") or {}).get("phases") or []}
    iterations = phases.get("report", {}).get("iterations") or []
    audits = [row.get("payload") or {} for row in forward.get("audit_rows") or []]
    triggered = [item for item in audits if item.get("trigger") == "gate_rejected"]
    verbatim = any(re.search(r"\[\d", str(item.get("verdict_text") or "")) for item in triggered)
    reverse_phases = {
        row["phase_id"]: row for row in (reverse.get("detail") or {}).get("phases") or []
    }
    return [
        toolbox.verdict(
            "ec05-forward-succeeded", forward.get("state") == "SUCCEEDED", f"{forward.get('state')}"
        ),
        toolbox.verdict(
            "ec05-retmax-is-20",
            str(forward.get("retmax_env")) == "20",
            f"{forward.get('retmax_env')}",
        ),
        toolbox.verdict(
            "ec05-report-was-reentered",
            len(iterations) >= 2 and max(iterations) >= 2,
            f"report iterations={iterations}",
        ),
        toolbox.verdict("ec05-audit-carries-the-verbatim-verdict", bool(triggered) and verbatim),
        toolbox.verdict(
            "ec05-audit-carries-changes", any(item.get("changes") for item in triggered)
        ),
        toolbox.verdict(
            "ec05-reverse-failed",
            reverse.get("state") == "FAILED",
            f"{reverse.get('state')}",
        ),
        toolbox.verdict(
            "ec05-reverse-fails-at-report",
            _failed_phase(reverse_phases) == "report",
            f"failed_phase={_failed_phase(reverse_phases)!r}",
        ),
        toolbox.verdict(
            "ec05-reverse-has-no-iteration-audit",
            bool(reverse.get("run_id"))
            and not [row for row in reverse.get("audit_rows") or [] if row.get("payload")],
        ),
        toolbox.verdict(
            "ec05-reverse-is-a-report-validation-failure",
            any("is unusable" in str(item) for item in reverse.get("failure_events") or []),
        ),
    ]


def _ec06_verdicts(toolbox: Any, root: Path) -> list[Any]:
    import yaml

    contracts = yaml.safe_load(_read(root, CONTRACTS))["task_contracts"]
    declared = {key: value.get("reask") for key, value in contracts.items() if value.get("reask")}
    return [
        toolbox.verdict(
            "ec06-only-the-manuscript-declares-reask",
            declared == {"research_manuscript": {"max_retries": 2}},
            f"{declared}",
        )
    ]


def _ec07_verdicts(toolbox: Any, root: Path) -> list[Any]:
    document = _json(root, EC07)
    rerun2 = _json(root, GOAL117_RERUN2)
    runs = document.get("runs") or []
    numerator = sum(1 for row in runs if row.get("reached_report"))
    expected_order = [(f"D{index % 3 + 1}", index // 3 + 1) for index in range(15)]
    order = [
        (row.get("direction_id"), row.get("repetition"))
        for row in document.get("declared_order") or []
    ]
    per_run = all(
        bool(row.get("reached_report"))
        == (row.get("state") == "SUCCEEDED" and int(row.get("report_length") or 0) > 0)
        for row in runs
    )
    return [
        toolbox.verdict("ec07-has-fifteen-runs", len(runs) == 15, f"{len(runs)}"),
        toolbox.verdict("ec07-denominator-is-fifteen", document.get("denominator") == 15),
        toolbox.verdict(
            "ec07-numerator-recomputes", document.get("numerator") == numerator, f"{numerator}"
        ),
        toolbox.verdict(
            "ec07-arrival-rate-recomputes",
            abs(float(document.get("arrival_rate") or 0) - numerator / 15) < 1e-6,
        ),
        toolbox.verdict(
            "ec07-definition-is-the-same-as-goal117",
            document.get("definition") == rerun2.get("definition"),
            "口径逐字相同（改口径 ⇒ 红）",
        ),
        toolbox.verdict("ec07-declared-order-is-fixed", order == expected_order, f"{order}"),
        toolbox.verdict(
            "ec07-retmax-is-20", str(document.get("retmax")) == "20", f"{document.get('retmax')}"
        ),
        toolbox.verdict("ec07-reached-report-is-recomputable", per_run),
    ]


def _ec08_verdicts(toolbox: Any, root: Path) -> list[Any]:
    landscape = _read(root, LANDSCAPE)
    structure = _read(root, STRUCTURE)
    objects = ("ApevonScience", "Sakana AI Scientist v2", "Anthropic", "本仓")
    return [
        toolbox.verdict(
            "ec08-four-objects-are-present",
            all(name in landscape for name in objects),
            ",".join(name for name in objects if name not in landscape),
        ),
        toolbox.verdict(
            "ec08-reverse-pack-structure-has-paths",
            "包内相对路径" in structure and "未执行包内任何脚本" in structure,
        ),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    verdicts.extend(_exists_verdicts(toolbox, root))
    verdicts.extend(_ec01_verdicts(toolbox, root))
    verdicts.extend(_ec02_ec03_verdicts(toolbox, root))
    verdicts.extend(_ec04_verdicts(toolbox, root))
    verdicts.extend(_ec05_verdicts(toolbox, root))
    verdicts.extend(_ec06_verdicts(toolbox, root))
    verdicts.extend(_ec07_verdicts(toolbox, root))
    verdicts.extend(_ec08_verdicts(toolbox, root))
    return verdicts


__all__ = ["assertion_verdicts"]
