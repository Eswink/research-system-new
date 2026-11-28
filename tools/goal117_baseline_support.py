"""GOAL-20261125-117 EC-01 的**装配与取数**支持件（15 次完成率基线）。

**为什么单列**：`tools/` 只对有界射程跑产品同款四道门（`tests/tooling/
test_tooling_scripts_meet_product_gates.py` 的 `IN_SCOPE`），其中规模门是**文件 ≤ 450 行、
函数 ≤ 50 行**。一次 run 的装配 + 四个读面的取数 + 失败分类是三段独立可读的东西，
留在 CLI 里会必然撞线。本模块**不含**调度、不落证据文件。

**它守的纪律**（与 `tests/e2e/manuscript_chain_live_support.py` 同一套）：

1. **`assemble()` 之后不补任何缝** —— 只注入凭据与既有 `preflight_override` 运维上下文
   （目录 + provider 健康）。`ApiSettings` 各项与 live 判据逐项同源；唯一差别是库路径
   由调用方按 index 指定，好让每次 run 有自己的库可事后复核。
2. **读数只从产品读面取** —— 相归属读 `RunDetailDto.phases`（不从制品 id 的段猜）；
   报告字节读 `GET /artifacts/{id}/content`。
3. **失败分类只按消息文本** —— 命中的证据串一并返回；没有点名原因就 `UNKNOWN`，
   不猜测、不把「没找到原因」写成某类失败。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PHASES: tuple[str, ...] = (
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
)

#: 失败信号 → 域 `FailureCategory`（先具体后一般；只匹配**消息文本**，不做推测）。
_SIGNALS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("MODEL_AUTH", ("401", "403", "unauthorized", "invalid api key", "authentication")),
    ("MODEL_RATE_LIMIT", ("ratelimit", "rate limit", "429", "too many requests")),
    ("MODEL_TIMEOUT", ("timeout", "timed out", "readtimeout", "deadline exceeded")),
    ("BUDGET_EXHAUSTED", ("retry budget", "budget exhausted", "budget_exhausted", "exhausted")),
    ("POLICY_DENIED", ("policy denied", "denied by policy", "not allowed by policy")),
    ("APPROVAL_REJECTED", ("approval rejected", "rejected by approver")),
    ("TOOL_SCHEMA_MISMATCH", ("schema mismatch", "invalid arguments for tool")),
    ("TOOL_UNAVAILABLE", ("tool unavailable", "no registered implementation", "tool not found")),
    ("WORKSPACE_FAILURE", ("workspace",)),
    ("EXECUTION_FAILURE", ("sandbox", "experiment execution", "container", "exit code")),
    ("VALIDATION_FAILURE", ("validation", "schema violation", "refus")),
    ("MODEL_RELAY_UNAVAILABLE", ("503", "502", "504", "connection", "unavailable", "upstream")),
    ("MODEL_INCOMPATIBLE", ("incompatible", "unsupported parameter")),
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def allow_local_endpoints() -> bool:
    """与产品**同一个**环境开关（`ApiSettings.from_env` 读的那一个）。"""
    import os

    raw = os.environ.get("RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS", "")
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def assemble_product(db_path: Path) -> Any:
    """产品组合根；`ApiSettings` 与 live 判据的 `assembled_product()` 逐项同源。"""
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings

    return assemble(
        ApiSettings(
            db_path=str(db_path),
            agent_runtime=OPENHANDS_RUNTIME,
            allow_localhost_endpoints=allow_local_endpoints(),
            # 真实会话要能建工作区（§9 的 host shell 默认 deny 不变：显式开发开关）。
            workspace_allow_host_shell=True,
            # 实验设计来自本 run 的计划产物（GOAL-080 的机制，装配面声明）。
            experiment_design_source="plan",
            # 真实会话常超 300 秒 ⇒ 租约过期（GOAL-097 实测反复出现）。
            workflow_lease_ttl_seconds=3600,
        )
    )


def register_credential(deps: Any) -> None:
    """把部署凭据注册进产品根自己那个解析器（值只从环境来，不读、不回显、不落盘）。"""
    import os

    value = os.environ.get("LLM_MAIN_KEY")
    if not value:
        return
    register = getattr(deps.credentials, "register", None)
    if callable(register):
        register("LLM_MAIN_KEY", value)


def preflight_override(deps: Any, project: str) -> Any:
    """既有运维上下文（非缝）：目录 + provider 健康。"""
    from packages.application.ports.resource_catalog import PreflightContext
    from packages.domain.enums import EndpointHealth
    from services.api.catalog_merge import merged_catalog_snapshot, merged_project_settings

    catalog = merged_catalog_snapshot(deps)
    override = PreflightContext(
        catalog=catalog,
        project=merged_project_settings(deps, project),
        credentials=deps.credentials,
        policy_evaluator=deps.policy_evaluator,
        endpoint_health={endpoint_id: EndpointHealth.HEALTHY for endpoint_id in catalog.endpoints},
        provider_health={
            provider_id: EndpointHealth.HEALTHY for provider_id in catalog.tool_providers
        },
    )
    return override


def budget_reasons(db_path: Path) -> list[str]:
    """该 run 自己的库里的 `unavailable_reason`（`retry budget exhausted` 会盖住根因）。"""
    try:
        from adapters.sqlite.budget_ledger import SqliteBudgetLedger

        ledger = SqliteBudgetLedger(db_path)
        try:
            entries = ledger.snapshot().entries
        finally:
            ledger.close()
    except Exception:  # noqa: BLE001 - 取证失败不得掩盖读数
        return []
    reasons: list[str] = []
    for entry in entries:
        reason = getattr(entry, "unavailable_reason", None)
        if reason:
            reasons.append(f"{entry.entry_id}: {reason}")
    return reasons[-12:]


def classify_tool_face(haystack: str) -> tuple[str, list[str]] | None:
    """工具面（能力步骤）的失败形态；不是工具面 ⇒ `None`。"""
    if "capability step failed" not in haystack:
        return None
    for needle in ("timed out", "readtimeout", "deadline exceeded", "timeout"):
        if needle in haystack:
            return "TOOL_TIMEOUT", ["capability step failed", needle]
    for needle in ("unavailable", "connection", "429", "502", "503", "504", "5xx"):
        if needle in haystack:
            return "TOOL_UNAVAILABLE", ["capability step failed", needle]
    return None


def classify(events: list[str], state: str | None) -> tuple[str, list[str]]:
    """把失败事件文本映射到域枚举；返回 `(category, 命中的证据串)`。

    **先分「工具面」还是「模型面」**：`run-chain capability step failed: …` 是能力（工具）
    步骤的失败，同一条文本里的 `timed out` 属于 `TOOL_TIMEOUT`（不是 `MODEL_TIMEOUT`）、
    `temporarily unavailable` 属于 `TOOL_UNAVAILABLE`（不是 `MODEL_RELAY_UNAVAILABLE`）。
    这个区分必须由证据串点名，不能靠猜 —— 所以命中串里会带上 `capability step failed`。
    """
    haystack = " || ".join(events).lower()
    tool_face = classify_tool_face(haystack)
    if tool_face is not None:
        return tool_face
    # 交付物**结构校验**被拒（手稿汇编的点名拒绝）：不是上游坏，也不是判负，
    # 而是「产物不符合它自己的形状」⇒ 域枚举里最近的类是 `VALIDATION_FAILURE`。
    for needle in ("report assembly", "is unusable", "carries no", "structur"):
        if needle in haystack:
            return "VALIDATION_FAILURE", [needle]
    for category, needles in _SIGNALS:
        hits = [needle for needle in needles if needle in haystack]
        if hits:
            return category, hits
    if state == "CANCELLED":
        return "UNKNOWN", ["state=CANCELLED (no cause in events)"]
    return "UNKNOWN", []


def phase_verdict(reading: dict[str, Any]) -> None:
    """由 `phase_states` 现算 `reached_phase` / `failed_phase` / `death_mode`。

    静默停滞（终态非 `SUCCEEDED` 且没有任何相报失败）不是「上游坏」，是代码路径崩溃的
    形态 ⇒ 单列 `death_mode="no_failure_phase"`，不伪装成某一相失败。
    """
    states = reading.get("phase_states") or {}
    succeeded = [phase for phase in PHASES if states.get(phase) == "SUCCEEDED"]
    reading["reached_phase"] = succeeded[-1] if succeeded else ""
    failed = [p for p in PHASES if states.get(p) in {"FAILED", "CANCELLED"}]
    if failed:
        reading["failed_phase"] = failed[0]
        reading["death_mode"] = "phase_failed"
        return
    if reading.get("state") == "SUCCEEDED":
        reading["failed_phase"] = None
        reading["death_mode"] = None
        return
    reading["death_mode"] = "no_failure_phase"
    if not succeeded:
        reading["failed_phase"] = PHASES[0]
        return
    position = PHASES.index(succeeded[-1])
    reading["failed_phase"] = PHASES[position + 1] if position + 1 < len(PHASES) else None


def collect_readings(client: Any, run_id: str, reading: dict[str, Any]) -> None:
    """四个读面：run 详情 / 制品 id 与报告字节 / 相级进度 / 失败事件。"""
    from tests.e2e.manuscript_chain_live_support import (
        artifact_ids,
        content_of,
        failure_events,
        phase_progress,
    )

    detail = client.get(f"/runs/{run_id}").json()
    for key in ("manifest_digest", "manifest_semantic_digest", "protocol_body_digest"):
        reading[key] = detail.get(key)
    ids = artifact_ids(client, run_id)
    reading["artifact_count"] = len(ids)
    report = content_of(client, ids, "research_report.md")
    reading["report_bytes"] = 0 if report is None else len(report)
    reading["reached_report"] = bool(detail.get("state") == "SUCCEEDED" and reading["report_bytes"])
    progress = phase_progress(client, run_id)
    reading["phase_states"] = {str(row.get("phase_id")): row.get("state") for row in progress}
    reading["failure_events"] = failure_events(client, run_id)
    phase_verdict(reading)


def finish(reading: dict[str, Any], db_path: Path) -> dict[str, Any]:
    """一次 run 收尾：预算取证 + 分类（成功路径的 `failure_category` 保持 `None`）。"""
    reading["budget_unavailable_reasons"] = budget_reasons(db_path) if db_path.exists() else []
    if reading.get("failure_category") is None:
        evidence = list(reading.get("failure_events") or [])
        evidence += list(reading["budget_unavailable_reasons"])
        error = reading.get("error")
        if error:
            evidence.append(str(error).strip().splitlines()[-1])
        category, hits = classify(evidence, reading.get("state"))
        reading["failure_category"] = None if reading["reached_report"] else category
        reading["category_evidence"] = hits
    return reading


__all__ = [
    "PHASES",
    "allow_local_endpoints",
    "assemble_product",
    "budget_reasons",
    "CRITERION_BY_TAG",
    "classify",
    "classify_tool_face",
    "collect_readings",
    "finish",
    "now_iso",
    "phase_verdict",
    "preflight_override",
    "register_credential",
]


#: 读数标签 → 它服务的退出标准（证据文件里那个 `criterion` 字段的唯一来源）。
CRITERION_BY_TAG: dict[str, str] = {
    "baseline": "EC-01",
    "rerun": "EC-02",
    "rerun2": "EC-02",
    "audit": "EC-03",
    "ec07": "EC-07",
}
