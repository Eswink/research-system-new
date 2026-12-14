#!/usr/bin/env python3
"""GOAL-20261214-124 EC-04 的**读数原语**（HTTP 驱动一侧；判据构造在另一文件）。

**为什么单列**：`tools/goal124_backend_recheck.py` 有 450 行硬上限与 50 行函数上限
（`tests/tooling/test_tooling_scripts_meet_product_gates.py`）。「怎么读」与「怎么判」
拆开后两边都保持在可读长度内 —— 与 `tools/closeout_recheck_tools.py` 同一个理由。

本模块只做只读的 HTTP 动作 + 两次真跑的驱动，**不含**任何 GOAL 特有的判据。
"""

from __future__ import annotations

import time
from typing import Any

AUTHORED_PROTOCOL = "authored_experiment_v1.yaml"


def settle(client: Any, run_id: str, state: Any, max_resumes: int = 20) -> tuple[Any, list[Any]]:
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


def artifacts(client: Any, run_id: str) -> list[dict[str, Any]]:
    body = client.get(f"/runs/{run_id}/artifacts").json()
    return [item for item in body if isinstance(item, dict)] if isinstance(body, list) else []


def cost(client: Any, run_id: str) -> dict[str, Any]:
    """成本视图：**机制读数**（版本 / digest / 冻结）与**金额读数**（总额 + 逐维）分开。"""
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
        # 逐维度读数：总额不可计价时**必须能看出是哪一维**（否则「$0.00」与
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


def digests_and_previews(
    client: Any, artifacts_rows: list[dict[str, Any]]
) -> tuple[dict[str, str], dict[str, str]]:
    """逐制品的（摘要, 内容预览）。预览只留 1200 字符：证据要可读，不是转储。"""
    previews: dict[str, str] = {}
    digests: dict[str, str] = {}
    for row in artifacts_rows:
        artifact_id = str(row.get("id") or "")
        if not artifact_id:
            continue
        content = client.get(f"/artifacts/{artifact_id}/content")
        if content.status_code == 200:
            previews[artifact_id] = content.content[:1200].decode("utf-8", "replace")
        digest = row.get("digest") or row.get("sha256")
        if digest:
            digests[artifact_id] = str(digest)
    return digests, previews


def alias_checks(deps: Any, digests: dict[str, str]) -> list[dict[str, Any]]:
    """④ `artifact_read` 认 `sha256:` 别名的两条形态（见 `_read_via_tool`）。"""
    checks: list[dict[str, Any]] = []
    for artifact_id, digest in digests.items():
        reading = read_via_tool(deps, digest)
        resolved = reading.get("artifact_id")
        checks.append({
            "artifact_id": artifact_id,
            "digest": digest,
            "tool_resolved_id": resolved,
            "tool_rejected_1_to_n": reading.get("rejected"),
            "named_on_reject": reading.get("named_all"),
            "alias_recognized": bool(resolved) or bool(reading.get("rejected")),
            "resolved_to_this_id": resolved == artifact_id,
        })
    return checks


def read_via_tool(deps: Any, digest: str) -> dict[str, Any]:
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
        reading = CanonicalReadProvider(artifacts, None)._artifact_read({"artifact_id": reference})
    except Exception as error:  # noqa: BLE001 - 读面拒绝也是一种读数
        text = str(error)
        named = (
            [item.strip() for item in text.split(": [", 1)[-1].split("]")[0].split(",")]
            if ": [" in text
            else []
        )
        return {
            "rejected": "matches" in text and "artifacts" in text,
            "named_all": named,
            "error": f"{type(error).__name__}: {text[:400]}",
        }
    return {"artifact_id": str(reading.get("artifact_id") or "")}


def authored(client: Any) -> dict[str, Any]:
    """⑥ authored 实验仍能从计划产脚本并执行（一次真 run）。"""
    from goal121_readings_support import DIRECTION_LOOKUP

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
    state, resumes = settle(client, run_id, str(created.get("state")))
    report["state"], report["resumes"] = state, resumes
    rows = _experiment_rows(client, run_id, report)
    report["cost"] = cost(client, run_id)
    report["code_digests"] = sorted(
        str(item.get("code_digest"))
        for item in rows
        if isinstance(item, dict) and item.get("code_digest")
    )
    return report


def _experiment_rows(client: Any, run_id: str, report: dict[str, Any]) -> list[Any]:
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
    return rows


__all__ = [
    "AUTHORED_PROTOCOL",
    "alias_checks",
    "artifacts",
    "authored",
    "cost",
    "digests_and_previews",
    "read_via_tool",
    "settle",
]
