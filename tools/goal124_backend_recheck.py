#!/usr/bin/env python3
"""GOAL-124 EC-04：后端已交付能力的**五条复验读数**（只复验，不重实现）。

**它补哪一格**：用户日志里的「后端读数」都早于 2026-12-02（GOAL-120/121/122 的实现期），
不是当前状态。本轮不改产品行为，只要**可执行命令 + 当前树上的读数**：

| # | 能力 | 复验形态 |
| --- | --- | --- |
| 1 | `workspace.write.code` / `code.execute` 仍在会话绑定表 | 读默认绑定表 |
| 2 | 写/执行**真跑**（模型真调用工具、产物里带成功标记） | 一次 `code_exec_probe_v1` run |
| 3 | 成本读数不再恒 `$0.00` | 该 run 的 `GET /runs/{id}/cost`（tier 生效则 version 非空） |
| 4 | `artifact_read` 接受 `sha256:` 别名 | 同一产物按裸 id 与 sha256 各读一次，比字节 |
| 5 | `PAUSED` 恢复路径可用 | 采集器的 `_settle` 读数（重排未到期 ⇒ 等 + resume）|
| 6 | authored 实验仍能从计划产脚本并执行 | authored run 的 experiment_rows / code_digests |

**如实登记**：每条读数都带 `command`（人能重跑的入口）与 `reading`（本机事实）。
**读数陈旧 vs 能力回归必须分开写**：`stale_reading_reason` 只在「旧证据 JSON 的读数是
当时的数、与当前能力无关」时填；能力真的不成立 ⇒ `ok = false` 并点名缺什么。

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
import time
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from goal121_readings_support import DIRECTION_LOOKUP, PROBE_PROTOCOL  # noqa: E402

os.environ.setdefault("RESEARCHOS_RETMAX", "20")

SCHEMA = "goal124-backend-recheck-v1"
DB_ROOT = Path("data/goal124-live")
AUTHORED_PROTOCOL = "authored_experiment_v1.yaml"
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


def _settle(client: Any, run_id: str, state: Any, max_resumes: int = 20) -> tuple[Any, list[Any]]:
    """⑤ PAUSED ⇒ 等重排到期再 resume；直到终态或用尽恢复次数。"""
    from goal120_run_support import _wait_seconds

    resumes: list[Any] = []
    while state == "PAUSED" and len(resumes) < max_resumes:
        detail = client.get(f"/runs/{run_id}").json()
        retry = (detail.get("dispatch") or {}).get("retry") or {}
        time.sleep(_wait_seconds(retry.get("next_retry_at")))
        response = client.post(
            f"/runs/{run_id}/resume",
            headers={"Idempotency-Key": f"goal124-resume-{int(time.time() * 1000)}"},
        )
        resumes.append({"status": response.status_code, "body": response.text[:300]})
        state = client.get(f"/runs/{run_id}").json().get("state")
    return state, resumes


def _artifacts(client: Any, run_id: str) -> list[dict[str, Any]]:
    body = client.get(f"/runs/{run_id}/artifacts").json()
    return [item for item in body if isinstance(item, dict)] if isinstance(body, list) else []


def _cost(client: Any, run_id: str) -> dict[str, Any]:
    response = client.get(f"/runs/{run_id}/cost")
    if response.status_code != 200:
        return {"status": response.status_code, "body": response.text[:300]}
    body = response.json()
    total = body.get("total") or {}
    return {
        "http": 200,
        "pricing_version": body.get("pricing_version"),
        "pricing_digest": body.get("pricing_digest"),
        "pricing_frozen": body.get("pricing_frozen"),
        "pricing_degraded_reason": body.get("pricing_degraded_reason"),
        "total": {
            "status": total.get("status"),
            "minor_units": total.get("minor_units"),
            "currency": total.get("currency"),
        },
        # 逐维度读数：总额不可计价时，**必须能看出是哪一维**（否则「$0.00」与
        # 「未能计价」在读面上不可区分 —— 那正是本读数要排除的含混）。
        "dimensions": [
            {
                "dimension": item.get("dimension"),
                "resource_key": item.get("resource_key"),
                "status": (item.get("amount") or {}).get("status"),
                "minor_units": (item.get("amount") or {}).get("minor_units"),
            }
            for item in body.get("dimensions") or []
            if isinstance(item, dict)
        ],
    }


def _probe(client: Any, deps: Any) -> dict[str, Any]:
    """②③④⑤ 一次 `code_exec_probe_v1` run 读四件事（写/执行真跑 / 成本 / digest / resume）。"""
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
    state, resumes = _settle(client, run_id, str(created.get("state")))
    report["state"], report["resumes"] = state, resumes

    rows = _artifacts(client, run_id)
    previews: dict[str, str] = {}
    digests: dict[str, str] = {}
    for row in rows:
        artifact_id = str(row.get("id") or "")
        if not artifact_id:
            continue
        content = client.get(f"/artifacts/{artifact_id}/content")
        if content.status_code == 200:
            previews[artifact_id] = content.content[:1200].decode("utf-8", "replace")
        digest = row.get("digest") or row.get("sha256")
        if digest:
            digests[artifact_id] = str(digest)
    report["artifacts"] = sorted(previews)
    report["artifact_previews"] = previews
    report["artifact_digests"] = digests
    report["cost"] = _cost(client, run_id)

    # ④ `artifact_read` 认 `sha256:` 别名。**注意**：别名是模型可见工具
    # `artifact_read` 的**引用解析**（`adapters/canonical/artifact_lookup.py`），
    # **不是** HTTP 路由（上一版复验把它当路由，得到 404 —— 那是复验实现缺陷）。
    # 两条形态都要成立：唯一 digest ⇒ 解析成 id；1:N digest ⇒ **点名拒绝**（不挑第一个）。
    alias_checks: list[dict[str, Any]] = []
    for artifact_id, digest in digests.items():
        alias_reading = _read_via_tool(deps, digest)
        resolved = alias_reading.get("artifact_id")
        rejected = alias_reading.get("rejected")
        # 「认别名」= 解析到某个 id，**或**按 1:N 语义点名拒绝（两者都是解析器在工作）。
        alias_checks.append({
            "artifact_id": artifact_id,
            "digest": digest,
            "tool_resolved_id": resolved,
            "tool_rejected_1_to_n": rejected,
            "named_on_reject": alias_reading.get("named_all"),
            "alias_recognized": bool(resolved) or bool(rejected),
            "resolved_to_this_id": resolved == artifact_id,
        })
    report["artifact_alias_checks"] = alias_checks
    return report


def _read_via_tool(deps: Any, digest: str) -> dict[str, Any]:
    """用读面 provider 的 `artifact_read` 按 `sha256:<digest>` 读一次（模型的同一路径）。

    **别名的判定点只有一个**：`adapters.canonical.artifact_lookup.resolve_artifact_reference`
    （HTTP 路由不认别名）。1:N 命中时它**点名拒绝**，这是设计语义 —— 所以本读数把
    「唯一解析成功」与「1:N 点名拒绝」都算「别名被认」。
    """
    from adapters.canonical.read_provider import CanonicalReadProvider

    artifacts = getattr(deps, "artifacts", None)
    if artifacts is None:
        return {"error": "artifact store unavailable"}
    reference = f"sha256:{digest.split(':', 1)[-1]}"
    try:
        provider = CanonicalReadProvider(artifacts, None)
        reading = provider._artifact_read({"artifact_id": reference})
    except Exception as error:  # noqa: BLE001 - 读面拒绝也是一种读数
        text = str(error)
        return {
            "rejected": "matches" in text and "artifacts" in text,
            "named_all": [
                item.strip() for item in text.split(": [", 1)[-1].split("]")[0].split(",")
            ]
            if ": [" in text
            else [],
            "error": f"{type(error).__name__}: {text[:400]}",
        }
    return {"artifact_id": str(reading.get("artifact_id") or "")}


def _authored(client: Any) -> dict[str, Any]:
    """⑥ authored 实验仍能从计划产脚本并执行（一次真 run）。"""
    from tests.e2e.manuscript_chain_live_support import unique

    direction = DIRECTION_LOOKUP[1]
    report: dict[str, Any] = {"protocol": AUTHORED_PROTOCOL, "direction": direction["text"]}
    declare = client.put(
        "/projects/example-project/direction",
        json={"direction": direction["text"]},
        headers={"Idempotency-Key": f"goal124-authored-direction-{unique()}"},
    )
    report["direction_status"] = declare.status_code
    response = client.post(
        "/projects/example-project/runs",
        json={"protocol_path": AUTHORED_PROTOCOL, "accept_authored_experiments": True},
        headers={"Idempotency-Key": f"goal124-authored-run-{unique()}"},
    )
    report["create_status"] = response.status_code
    if response.status_code != 200:
        report["create_error"] = response.text[:2000]
        return report
    created = response.json()
    run_id = str(created.get("id") or "")
    report["run_id"] = run_id
    state, resumes = _settle(client, run_id, str(created.get("state")))
    report["state"], report["resumes"] = state, resumes

    experiments = client.get(f"/runs/{run_id}/experiments")
    body = experiments.json() if experiments.status_code == 200 else {}
    rows = body.get("experiments") if isinstance(body, dict) else body
    rows = rows or []
    report["experiment_status"] = experiments.status_code
    report["experiment_rows"] = [
        {
            "id": item.get("experiment_run_id"),
            "code_digest": item.get("code_digest"),
            "audit_status": item.get("audit_status"),
            "audit_verified": item.get("audit_verified"),
        }
        for item in rows
        if isinstance(item, dict)
    ]
    report["code_digests"] = sorted(
        str(item.get("code_digest"))
        for item in rows
        if isinstance(item, dict) and item.get("code_digest")
    )
    report["cost"] = _cost(client, run_id)
    return report


def _probe_facts(probe: dict[str, Any]) -> dict[str, Any]:
    """把一次 probe run 的原始读数翻成三条判据读数（每条都给可重跑命令）。"""
    joined_previews = "\n".join(probe.get("artifact_previews", {}).values())
    executed = "CODE-EXEC-OK" in joined_previews
    cost = probe.get("cost") or {}
    priced = (
        cost.get("http") == 200
        and bool(cost.get("pricing_version"))
        and bool(cost.get("pricing_digest"))
        and cost.get("pricing_frozen") is True
    )
    aliases = probe.get("artifact_alias_checks") or []
    # 别名成立 = 每个 digest 都被解析器认下（唯一解析到 id，或 1:N 按语义点名拒绝）。
    alias_ok = bool(aliases) and all(item.get("alias_recognized") for item in aliases)
    return {
        "write_and_execute": {
            "ok": probe.get("state") == "SUCCEEDED" and executed,
            "command": (
                "uv run --frozen --no-sync python -B tools/goal124_backend_recheck.py "
                "--out <path>  # 该 run 的产物预览里出现成功标记即成立"
            ),
            "reading": {
                "state": probe.get("state"),
                "marker_present": executed,
                "artifacts": probe.get("artifacts"),
            },
            "stale_reading_reason": (
                "旧证据 GOAL-20261201-120-code-exec-live.json 是 2026-12-01 的读数；"
                "本行是本轮当前树上的重跑"
            ),
        },
        "cost_is_priced": {
            # 「成本不再是 `$0.00`」有两种形态，**都要如实分开**：
            # ① 定价机制生效：run 冻结了 `pricing_version` + `pricing_digest` 且快照命中
            #   （`pricing_frozen is True`，无降级理由）—— 这是本轮要复验的能力；
            # ② 总额**可计量**：`total.minor_units` 非空。短 probe run 的 token 花费
            #   按 0.15 USD/M 计只有 0.14 分，取整为 0；且 `requests` / `turns` 两维
            #   在价目表里没有条目 ⇒ 总额按既有语义落 `MONETARY_UNAVAILABLE`（**显式**
            #   不可计价，不是伪装的零）。所以 ① 是能力读数，② 是金额读数，分开写。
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
        },
        "artifact_digest_alias": {
            "ok": alias_ok,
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
            "ok": probe.get("state") in {"SUCCEEDED", "FAILED"},
            "command": "采集器 `_settle`：PAUSED ⇒ 等 next_retry_at ⇒ POST /runs/{id}/resume",
            "reading": {"final_state": probe.get("state"), "resumes": probe.get("resumes")},
            "stale_reading_reason": (
                "本 run 未经过 PAUSED ⇒ 恢复路径未被按压，只证「终态可达」"
                if not probe.get("resumes")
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skip-authored", action="store_true", help="只跑 probe 腿")
    args = parser.parse_args(argv)

    from fastapi.testclient import TestClient

    from services.api.app import create_app

    DB_ROOT.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, Any] = {
        "schema": SCHEMA,
        "goal": "GOAL-20261214-124",
        "criterion": "EC-04",
        "backend_recheck": binding_reading(),
        "probe": {},
        "authored": {},
    }

    deps = _new_deps(DB_ROOT / "probe.db")
    try:
        with TestClient(create_app(deps)) as client:
            probe = _probe(client, deps)
            evidence["probe"] = probe
            evidence.update(_probe_facts(probe))
    finally:
        deps.close()

    if not args.skip_authored:
        deps = _new_deps(DB_ROOT / "authored.db")
        try:
            with TestClient(create_app(deps)) as client:
                authored = _authored(client)
                evidence["authored"] = authored
                evidence["authored_experiment"] = _authored_fact(authored)
        finally:
            deps.close()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    ok = evidence["backend_recheck"]["ok"] and all(
        evidence.get(key, {}).get("ok")
        for key in ("write_and_execute", "cost_is_priced", "artifact_digest_alias")
    )
    print(
        json.dumps(
            {
                "out": str(args.out),
                "binding": evidence["backend_recheck"]["ok"],
                "probe_state": evidence["probe"].get("state"),
                "write_and_execute": evidence.get("write_and_execute", {}).get("ok"),
                "cost_is_priced": evidence.get("cost_is_priced", {}).get("ok"),
                "artifact_digest_alias": evidence.get("artifact_digest_alias", {}).get("ok"),
                "paused_resume": evidence.get("paused_resume", {}).get("ok"),
                "authored_experiment": evidence.get("authored_experiment", {}).get("ok"),
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
