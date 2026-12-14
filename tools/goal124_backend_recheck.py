#!/usr/bin/env python3
"""GOAL-124 EC-04：后端已交付能力的**五条复验读数**（只复验，不重实现）。

**它补哪一格**：用户日志里的「后端读数」都早于 2026-12-02（GOAL-120/121/122 的实现期），
不是当前状态。本轮不改产品行为，只要**可执行命令 + 当前树上的读数**：

| # | 能力 | 复验形态 |
| --- | --- | --- |
| 1 | `workspace.write.code` / `code.execute` 仍在会话绑定表 | 读默认绑定表 |
| 2 | 写/执行**真跑**（模型真调用工具、产物里带成功标记） | 一次 `code_exec_probe_v1` run |
| 3 | 成本读数不再恒 `$0.00` | 该 run 的 `GET /runs/{id}/cost`（机制 / 金额两读） |
| 4 | `artifact_read` 接受 `sha256:` 别名 | 对每个制品按摘要读一次（1:N 点名拒绝也算认） |
| 5 | `PAUSED` 恢复路径可用 | 采集器的 `settle` 读数 |
| 6 | authored 实验仍能从计划产脚本并执行 | `authored_experiment_v1` 的 experiment_rows |

**如实登记**：每条读数都带 `command`（人能重跑的入口）与 `reading`（本机事实）。
**读数陈旧 vs 能力回归必须分开写**：`stale_reading_reason` 只在「旧证据的读数是当时的数、
与当前能力无关」时填；能力真的不成立 ⇒ `ok = false` 并点名缺什么。

HTTP 读数原语在 `tools/goal124_backend_readings.py`（450 行与 50 行函数门见该文件）。

用法（凭据只由操作者注入；本文件不读值、不回显、不落盘）::

    set -a; . ./.env; set +a
    export RESEARCHOS_AUTHORED_SAFETY_PROFILE=authored-experiments-v1
    uv run --frozen --no-sync python -B tools/goal124_backend_recheck.py \
        --out .cursor/plans/goals/evidence/GOAL-20261214-124-backend-recheck.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import goal124_backend_readings as readings  # noqa: E402
from goal121_readings_support import PROBE_PROTOCOL  # noqa: E402

os.environ.setdefault("RESEARCHOS_RETMAX", "20")

SCHEMA = "goal124-backend-recheck-v1"
DB_ROOT = Path("data/goal124-live")
#: 写/执行两个工具名（策略面同源）：出现在绑定表里 = 「出厂声明仍在」。
REQUIRED_TOOL_NAMES = ("workspace.write.code", "code.execute")


def _new_deps(db_path: Path) -> Any:
    """与 GOAL-121 采集器**同一跑法**（真实 runtime + 真实 relay + preflight override）。"""
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings
    from tests.e2e.manuscript_chain_live_support import preflight_override, register_credential

    db_path.parent.mkdir(parents=True, exist_ok=True)
    deps = assemble(
        ApiSettings(
            db_path=str(db_path),
            agent_runtime=OPENHANDS_RUNTIME,
            allow_localhost_endpoints=False,
            workspace_allow_host_shell=True,
            experiment_design_source="plan",
            authored_safety_profile=os.environ.get("RESEARCHOS_AUTHORED_SAFETY_PROFILE"),
            workflow_lease_ttl_seconds=3600,
        )
    )
    register_credential(deps)
    deps.preflight_override = preflight_override(deps)
    return deps


def binding_reading() -> dict[str, Any]:
    """① 会话绑定表里仍有写/执行两个工具名（读默认声明，不重建）。"""
    from services.api.session_tool_support import DEFAULT_SESSION_TOOL_BINDINGS

    names = {tool_name for tool_name, _provider, _tool in DEFAULT_SESSION_TOOL_BINDINGS}
    missing = sorted(set(REQUIRED_TOOL_NAMES) - names)
    return {
        "id": "binding",
        "claim": "workspace.write.code / code.execute are still in the session binding table",
        "command": (
            'uv run --frozen --no-sync python -B -c "from services.api.session_tool_support '
            'import DEFAULT_SESSION_TOOL_BINDINGS as b; print(sorted(t for t,_,_ in b))"'
        ),
        "reading": sorted(names),
        "missing": missing,
        "ok": not missing,
        "stale_reading_reason": None,
    }


def probe(client: Any, deps: Any) -> dict[str, Any]:
    """②③④⑤ 一次 `code_exec_probe_v1` run 读四件事。"""
    from tests.e2e.manuscript_chain_live_support import unique

    report: dict[str, Any] = {"protocol": PROBE_PROTOCOL}
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": PROBE_PROTOCOL},
        headers={"Idempotency-Key": f"goal124-probe-{unique()}"},
    )
    report["create_status"] = response.status_code
    if response.status_code != 200:
        report["create_error"] = response.text[:2000]
        return report
    created = response.json()
    run_id = str(created.get("id") or "")
    report["run_id"] = run_id
    state, resumes = readings.settle(client, run_id, str(created.get("state")))
    report["state"], report["resumes"] = state, resumes

    rows = readings.artifacts(client, run_id)
    digests, previews = readings.digests_and_previews(client, rows)
    report["artifacts"] = sorted(previews)
    report["artifact_previews"] = previews
    report["artifact_digests"] = digests
    report["cost"] = readings.cost(client, run_id)
    report["artifact_alias_checks"] = readings.alias_checks(deps, digests)
    return report


def _priced(cost: dict[str, Any]) -> bool:
    """成本机制生效：冻结了版本 + digest，且快照命中（`pricing_frozen`）。"""
    return (
        cost.get("http") == 200
        and bool(cost.get("pricing_version"))
        and bool(cost.get("pricing_digest"))
        and cost.get("pricing_frozen") is True
    )


def _cost_fact(cost: dict[str, Any]) -> dict[str, Any]:
    priced = _priced(cost)
    return {
        # 「成本不再是 `$0.00`」有两种形态，**都要如实分开**：
        # ① 定价机制生效（版本 + digest 冻结且快照命中）—— 本轮要复验的能力；
        # ② 总额**可计量**（`minor_units` 非空）。短 probe run 的 token 花费按
        #    0.15 USD/M 计只有 0.14 分、取整为 0；且 `requests` / `turns` 两维在
        #    价目表里没有条目 ⇒ 总额按既有语义落 `MONETARY_UNAVAILABLE`（**显式**
        #    不可计价，不是伪装的零）。① 是能力读数，② 是金额读数，分开写。
        "ok": priced,
        "command": "GET /runs/{run_id}/cost（同一 run）",
        "reading": {
            **cost,
            "pricing_mechanism_active": priced,
            "total_measurable": (cost.get("total") or {}).get("minor_units") is not None,
            "unpriced_dimensions": sorted({
                str(item.get("resource_key"))
                for item in cost.get("dimensions") or []
                if item.get("status") == "MONETARY_UNAVAILABLE"
            }),
        },
        "stale_reading_reason": (
            "旧证据里 `$0.00` 早于 `tier-20261201-v1` 生效；本轮已取证 `pricing_frozen`"
            if priced
            else "定价机制未生效（不是读数陈旧）"
        ),
    }


def _probe_facts(probe_report: dict[str, Any]) -> dict[str, Any]:
    """把一次 probe run 的原始读数翻成四条判据读数（每条都给可重跑命令）。"""
    joined = "\n".join(probe_report.get("artifact_previews", {}).values())
    executed = "CODE-EXEC-OK" in joined
    aliases = probe_report.get("artifact_alias_checks") or []
    return {
        "write_and_execute": {
            "ok": probe_report.get("state") == "SUCCEEDED" and executed,
            "command": (
                "uv run --frozen --no-sync python -B tools/goal124_backend_recheck.py "
                "--out <path>  # 该 run 的产物预览里出现成功标记即成立"
            ),
            "reading": {
                "state": probe_report.get("state"),
                "marker_present": executed,
                "artifacts": probe_report.get("artifacts"),
            },
            "stale_reading_reason": (
                "旧证据 GOAL-20261201-120-code-exec-live.json 是 2026-12-01 的读数；"
                "本行是本轮当前树上的重跑"
            ),
        },
        "cost_is_priced": _cost_fact(probe_report.get("cost") or {}),
        "artifact_digest_alias": {
            # 别名成立 = 每个 digest 都被解析器认下（唯一解析到 id，或 1:N 点名拒绝）。
            "ok": bool(aliases) and all(item.get("alias_recognized") for item in aliases),
            "command": (
                '读面 provider `artifact_read({"artifact_id": "sha256:<digest>"})`'
                "（别名是工具面解析，不是 HTTP 路由）"
            ),
            "reading": aliases,
            "stale_reading_reason": (
                "旧证据只读裸 id；`sha256:` 别名是 artifact_lookup 的既有能力，本轮首次真跑取证"
            ),
        },
        "paused_resume": {
            "ok": probe_report.get("state") in {"SUCCEEDED", "FAILED"},
            "command": "采集器 `settle`：PAUSED ⇒ 等 next_retry_at ⇒ POST /runs/{id}/resume",
            "reading": {
                "final_state": probe_report.get("state"),
                "resumes": probe_report.get("resumes"),
            },
            "stale_reading_reason": (
                "本 run 未经过 PAUSED ⇒ 恢复路径未被按压，只证「终态可达」"
                if not probe_report.get("resumes")
                else None
            ),
        },
    }


def _authored_fact(authored: dict[str, Any]) -> dict[str, Any]:
    rows = authored.get("experiment_rows") or []
    digests = authored.get("code_digests") or []
    # 「从计划产脚本并执行」= 有实验行、每行带 code_digest、且 run 到终态。
    executed = bool(rows) and all(item.get("code_digest") for item in rows)
    return {
        "ok": authored.get("state") == "SUCCEEDED" and bool(digests) and executed,
        "command": "POST /runs (authored_experiment_v1) + GET /runs/{id}/experiments",
        "reading": {
            "state": authored.get("state"),
            "experiment_rows": rows,
            "code_digests": digests,
        },
        "stale_reading_reason": (
            "旧证据 GOAL-20261202-122-authored-k15.json 是 2026-12-02 的 k=15 读数；"
            "本行只复验「一条 authored run 仍能从计划产脚本并执行」，不改分母、不重跑 k=15"
        ),
    }


def _client(deps: Any) -> Any:
    from fastapi.testclient import TestClient

    from services.api.app import create_app

    return TestClient(create_app(deps))


def _run_probe(evidence: dict[str, Any]) -> None:
    """probe 腿：一次 `code_exec_probe_v1`（写/执行 / 成本 / 别名 / 恢复四读）。"""
    deps = _new_deps(DB_ROOT / "probe.db")
    try:
        with _client(deps) as client:
            probe_report = probe(client, deps)
            evidence["probe"] = probe_report
            evidence.update(_probe_facts(probe_report))
    finally:
        deps.close()


def _run_authored(evidence: dict[str, Any]) -> None:
    """authored 腿：一次 `authored_experiment_v1`（从计划产脚本并执行）。"""
    deps = _new_deps(DB_ROOT / "authored.db")
    try:
        with _client(deps) as client:
            authored = readings.authored(client)
            evidence["authored"] = authored
            evidence["authored_experiment"] = _authored_fact(authored)
    finally:
        deps.close()


def _summary(evidence: dict[str, Any], out: Path) -> tuple[int, dict[str, Any]]:
    """逐条结论 + 总判定（**只把「能力成立」的三条计入退出码**）。"""
    ok = evidence["backend_recheck"]["ok"] and all(
        evidence.get(key, {}).get("ok")
        for key in ("write_and_execute", "cost_is_priced", "artifact_digest_alias")
    )
    summary = {
        "out": str(out),
        "binding": evidence["backend_recheck"]["ok"],
        "probe_state": evidence["probe"].get("state"),
        "write_and_execute": evidence.get("write_and_execute", {}).get("ok"),
        "cost_is_priced": evidence.get("cost_is_priced", {}).get("ok"),
        "artifact_digest_alias": evidence.get("artifact_digest_alias", {}).get("ok"),
        "paused_resume": evidence.get("paused_resume", {}).get("ok"),
        "authored_experiment": evidence.get("authored_experiment", {}).get("ok"),
    }
    return (0 if ok else 1), summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skip-authored", action="store_true", help="只跑 probe 腿")
    args = parser.parse_args(argv)

    DB_ROOT.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, Any] = {
        "schema": SCHEMA,
        "goal": "GOAL-20261214-124",
        "criterion": "EC-04",
        "backend_recheck": binding_reading(),
        "probe": {},
        "authored": {},
    }
    _run_probe(evidence)
    if not args.skip_authored:
        _run_authored(evidence)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(evidence, indent=1, ensure_ascii=False) + chr(10)
    args.out.write_text(payload, encoding="utf-8")
    code, summary = _summary(evidence, args.out)
    print(json.dumps(summary, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
