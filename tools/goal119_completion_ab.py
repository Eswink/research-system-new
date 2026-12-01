"""GOAL-20261130-119 EC-06/EC-07：`max_iterations` 2 vs 3 的**同源 A/B**（各 15 次）。

**它补哪一格**：GOAL-118 的 4/15 是「首跑被编号不一致判负、再由回边救回」的读数 ——
它测的是掩盖效率，不是重试预算的效应量。编号同源（EC-03）与判词归因（EC-04）修完之后，
两臂才值得比。

**口径（两臂逐字相同，唯一差异是 `max_iterations`）**：

- 15 次 = 3 方向 × 5 轮，`declared_order` **写死**；分母固定 15，永不调整；
- `retmax=20`（`RESEARCHOS_RETMAX`）；每次一个**全新 SQLite 库**；
- 协议正文 = `examples/protocols/direction_to_manuscript_v1.yaml`，只把
  `max_iterations: 2` 那一行改成本臂的值；经 **protocol-draft** 通道装载
  （不在树里写第二份协议文件 —— 那会让「两臂同代码」不可判）；
- `reached_report` / `reached_phase` / `failed_phase` / `failure_category` 定义先写死再开跑；
- `failure_category` 先认 **`VALIDATION_FAILURE`** 的引用闭合签名（GOAL-119 EC-05），
  再按事件里的类别名匹配，最后才是 `UNKNOWN`；
- 每个 audit 的 `verdict_id` 当场用 **canonical store** 解析一次（悬空 ⇒ 记进
  `dangling_verdict_ids`，GOAL-119 EC-02 的真 run 取证）；
- `model_tier` 冻结：四个配置文件的 sha256 + `allow_models` + agent→binding（EC-07）。

**隔离**：本臂 15 次在同一进程里顺序跑（GOAL-118 的 15 次实测可行）；两臂是两次独立
进程调用，跨臂不共享任何残留。逐次落盘（中断后重跑同一命令即从头再来 —— 分母固定）。

跑它（凭据只由操作者注入；本文件不读值、不回显、不落盘）::

    set -a; . ./.env; set +a
    uv run --frozen --no-sync python -B tools/goal119_completion_ab.py \\
        --iterations 2 --out .cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter2.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # 直接以脚本运行 ⇒ sys.path[0] 是 tools/
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("RESEARCHOS_RETMAX", "20")

PROJECT = "example-project"
BASE_PROTOCOL = "examples/protocols/direction_to_manuscript_v1.yaml"
PROTOCOL_ID = "direction_to_manuscript_v1_0_0"
PHASES = (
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
DIRECTIONS = [
    {
        "id": "D1",
        "field": "computer-science",
        "text": "retrieval augmentation for scientific hypothesis generation",
    },
    {
        "id": "D2",
        "field": "materials-science",
        "text": "uncertainty calibration of machine-learned interatomic potentials",
    },
    {
        "id": "D3",
        "field": "bioinformatics",
        "text": "batch effects in single-cell transcriptomics normalization",
    },
]
DECLARED_ORDER = [(index % 3, index // 3 + 1) for index in range(15)]
#: 引用闭合 / 判定失败的**逐字签名**（先认它 ⇒ `VALIDATION_FAILURE`，GOAL-119 EC-05）。
VALIDATION_SIGNATURES = (
    "is never cited in the body",
    "shares no content word",
    "is unusable",
    "is not valid JSON",
)
CONFIG_FILES = {
    "endpoints": "examples/config/llm_endpoints.yaml",
    "models": "examples/config/models.yaml",
    "agents": "examples/config/agents.yaml",
    "team_templates": "examples/config/team_templates.yaml",
}
DEFINITION = {
    "reached_report": (
        "terminal state is SUCCEEDED AND the run-level artifact "
        "'<run_id>:research_report.md' is readable with a non-empty body"
    ),
    "reached_phase": "the last phase in PHASES whose state is SUCCEEDED (empty string when none)",
    "failed_phase": (
        "the first phase in PHASES whose state is FAILED or CANCELLED; when the terminal state "
        "is not SUCCEEDED and no phase reports failure, the phase right after reached_phase "
        "(recorded together with death_mode='no_failure_phase')"
    ),
    "failure_category": (
        "VALIDATION_FAILURE when a failure event carries a reference-closure / unusable-document "
        "signature; otherwise the first domain FailureCategory value found in the events; "
        "UNKNOWN when nothing names a cause (never guessed into a category)"
    ),
    "arrival_rate": "sum(reached_report) / 15 — denominator fixed by the criterion, never adjusted",
}


def _arm_text(iterations: int) -> str:
    """基础协议正文，仅把 `max_iterations` 那一行改成 `iterations`（唯一差异）。

    GOAL-120 EC-09 把出厂默认从 2 改成 3 ⇒ 这里不再写死基准值，只要求**恰好一处**
    `max_iterations:` —— 两臂的差异仍然只有这一行。
    """
    import re

    text = (ROOT / BASE_PROTOCOL).read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    pattern = re.compile(r"^\s*max_iterations:\s*\d+\s*$")
    hits = [index for index, line in enumerate(lines) if pattern.match(line)]
    assert len(hits) == 1, f"基础协议里 max_iterations 不唯一：{len(hits)} 处（口径变了）"
    indent = lines[hits[0]][: len(lines[hits[0]]) - len(lines[hits[0]].lstrip())]
    lines[hits[0]] = f"{indent}max_iterations: {iterations}\n"
    return "".join(lines)


def _digest(path: str) -> str:
    return "sha256:" + hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def _git_state() -> dict[str, Any]:
    def run(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
        ).stdout.strip()

    dirty = [
        line for line in run("status", "--porcelain", "--untracked-files=no").splitlines() if line
    ]
    return {"head": run("rev-parse", "HEAD"), "dirty_files": len(dirty)}


def _tier() -> dict[str, Any]:
    """运行时 tier 的冻结读数（四份配置的 digest + allow_models + agent→binding）。"""
    import yaml

    endpoints = yaml.safe_load((ROOT / CONFIG_FILES["endpoints"]).read_text(encoding="utf-8"))
    agents = yaml.safe_load((ROOT / CONFIG_FILES["agents"]).read_text(encoding="utf-8"))
    # `allow_models` 挂在 `discovery:` 之下（它是发现面声明，不在推理路径上）。
    allow = (endpoints["llm_endpoints"]["main"].get("discovery") or {}).get("allow_models") or []
    bindings = {
        name: {
            "role": spec.get("role"),
            "binding": spec.get("model_binding"),
        }
        for name, spec in (agents.get("agents") or {}).items()
    }
    return {
        "endpoint_id": "main",
        "files": {name: _digest(path) for name, path in CONFIG_FILES.items()},
        "allow_models": list(allow),
        "agent_bindings": bindings,
    }


def _wait_seconds(next_retry_at: Any) -> float:
    """重排到期前等多久（无到期时刻 ⇒ 45s；夹在 5..180s）。"""
    if not next_retry_at:
        return 45.0
    from datetime import datetime, timezone

    try:
        target = datetime.fromisoformat(str(next_retry_at).replace("Z", "+00:00"))
    except ValueError:
        return 45.0
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    delta = (target - datetime.now(timezone.utc)).total_seconds() + 5.0
    return max(5.0, min(180.0, delta))


def _settle(client: Any, run_id: str, state: Any, max_resumes: int = 20) -> tuple[Any, list[Any]]:
    """PAUSED（重排未到期）⇒ 等到达后再 resume；直到终态或用尽恢复次数。"""
    resumes: list[Any] = []
    while state == "PAUSED" and len(resumes) < max_resumes:
        detail = client.get(f"/runs/{run_id}").json()
        retry = (detail.get("dispatch") or {}).get("retry") or {}
        time.sleep(_wait_seconds(retry.get("next_retry_at")))
        response = client.post(
            f"/runs/{run_id}/resume",
            headers={"Idempotency-Key": f"goal119-resume-{uuid.uuid4().hex[:12]}"},
        )
        resumes.append({"status": response.status_code, "body": response.text[:400]})
        state = client.get(f"/runs/{run_id}").json().get("state")
    return state, resumes


def _categories() -> tuple[str, ...]:
    from packages.domain.enums import FailureCategory

    return tuple(item.value for item in FailureCategory)


def _category(events: list[str]) -> tuple[str, list[str]]:
    for signature in VALIDATION_SIGNATURES:
        hits = [event for event in events if signature in event]
        if hits:
            return "VALIDATION_FAILURE", hits[:3]
    for value in _categories():
        hits = [event for event in events if value in event]
        if hits:
            return value, hits[:3]
    return "UNKNOWN", []


def _audit_of(client: Any, artifact_id: str) -> dict[str, Any]:
    response = client.get(f"/artifacts/{artifact_id}/content")
    if response.status_code != 200:
        return {"artifact_id": artifact_id, "error": f"http {response.status_code}"}
    try:
        payload = json.loads(response.content.decode("utf-8", errors="replace"))
    except ValueError:
        return {"artifact_id": artifact_id, "error": "not-json"}
    return {
        "artifact_id": artifact_id,
        "verdict_id": payload.get("verdict_id"),
        "document": payload.get("document"),
        "trigger": payload.get("trigger"),
    }


def _observations(client: Any, row: dict[str, Any], run_id: str, store: Any) -> None:
    """run 的读数（终态、产物、审计、失败）：每次一个全新库 ⇒ 事后可按库复核。"""
    from tests.e2e.manuscript_chain_live_support import (
        artifact_ids,
        content_of,
        failure_events,
    )

    state, resumes = _settle(client, run_id, row["state"])
    row["state"], row["resumes"] = state, resumes
    ids = artifact_ids(client, run_id)
    report = content_of(client, ids, "research_report.md")
    row["report_length"] = 0 if report is None else len(report)
    row["reached_report"] = state == "SUCCEEDED" and bool(report)
    detail = client.get(f"/runs/{run_id}").json()
    phases = detail.get("phases") or []
    states = {str(item.get("phase_id")): str(item.get("state")) for item in phases}
    row["phase_states"] = states
    row["iterations"] = {str(item.get("phase_id")): item.get("iterations") for item in phases}
    row["loop_budget"] = detail.get("loop_budget")
    audits = [
        _audit_of(client, artifact_id)
        for artifact_id in ids
        if ":iteration_audit:" in artifact_id and not artifact_id.endswith(":before")
    ]
    row["iteration_audits"] = audits
    row["iteration_audit_ids"] = [item["artifact_id"] for item in audits]
    row["dangling_verdict_ids"] = [
        item["verdict_id"]
        for item in audits
        if item.get("verdict_id") and store.meta(str(item["verdict_id"])) is None
    ]
    events = failure_events(client, run_id)
    row["failure_events"] = events
    succeeded = [phase for phase in PHASES if states.get(phase) == "SUCCEEDED"]
    row["reached_phase"] = succeeded[-1] if succeeded else ""
    failed = [phase for phase in PHASES if states.get(phase) in {"FAILED", "CANCELLED"}]
    if failed:
        row["failed_phase"] = failed[0]
    elif state != "SUCCEEDED":
        row["death_mode"] = "no_failure_phase"
        position = PHASES.index(row["reached_phase"]) if row["reached_phase"] else -1
        row["failed_phase"] = PHASES[position + 1] if position + 1 < len(PHASES) else ""
    category, evidence = _category(events)
    row["failure_category"] = category if state != "SUCCEEDED" else None
    row["category_evidence"] = evidence


def _drive(client: Any, row: dict[str, Any], direction: dict[str, str], iterations: int) -> None:
    from tests.e2e.manuscript_chain_live_support import unique

    declared = client.put(
        f"/projects/{PROJECT}/direction",
        json={"direction": direction["text"]},
        headers={"Idempotency-Key": f"goal119-{row['index']}-direction-{unique()}"},
    )
    row["direction_status"] = declared.status_code
    draft = client.post(
        f"/projects/{PROJECT}/protocol-drafts",
        json={"name": f"goal119-ab-iter{iterations}", "yaml_text": _arm_text(iterations)},
        headers={"Idempotency-Key": f"goal119-{row['index']}-draft-{unique()}"},
    )
    row["draft_status"] = draft.status_code
    body = draft.json() if draft.status_code == 201 else {}
    response = client.post(
        f"/projects/{PROJECT}/runs",
        json={"draft_id": body.get("draft_id"), "draft_revision": body.get("revision")},
        headers={"Idempotency-Key": f"goal119-{row['index']}-run-{unique()}"},
    )
    row["http_status"] = response.status_code
    created = response.json() if response.status_code == 200 else {}
    row["run_id"] = str(created.get("id") or "")
    row["state"] = created.get("state")


def _blank_row(
    index: int, direction: dict[str, str], repetition: int, db_root: Path
) -> dict[str, Any]:
    """一次 run 的初始读数（字段先写全 ⇒ 失败路径也有同一形状）。"""
    return {
        "index": index,
        "direction_id": direction["id"],
        "direction": direction["text"],
        "field": direction["field"],
        "repetition": repetition,
        "protocol_id": PROTOCOL_ID,
        "db_path": str(db_root / f"run-{index:02d}.db"),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "state": None,
        "reached_report": False,
        "reached_phase": "",
        "failed_phase": None,
        "death_mode": None,
        "failure_category": None,
        "category_evidence": [],
        "iteration_audit_ids": [],
        "iteration_audits": [],
        "dangling_verdict_ids": [],
        "error": None,
    }


def _one_run(
    index: int, direction_id: int, repetition: int, iterations: int, db_root: Path
) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from services.api.app import create_app
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings
    from tests.e2e.manuscript_chain_live_support import preflight_override, register_credential

    direction = DIRECTIONS[direction_id]
    db_root.mkdir(parents=True, exist_ok=True)
    row = _blank_row(index, direction, repetition, db_root)
    deps = assemble(
        ApiSettings(
            db_path=row["db_path"],
            agent_runtime=OPENHANDS_RUNTIME,
            allow_localhost_endpoints=False,
            workspace_allow_host_shell=True,
            experiment_design_source="plan",
            workflow_lease_ttl_seconds=3600,
        )
    )
    register_credential(deps)
    deps.preflight_override = preflight_override(deps)
    started = time.monotonic()
    try:
        with TestClient(create_app(deps)) as client:
            _drive(client, row, direction, iterations)
            if row["run_id"]:
                _observations(client, row, row["run_id"], deps.artifacts)
    except BaseException as error:  # noqa: BLE001 - live 异常是要落的读数
        row["error"] = f"{type(error).__name__}: {error}"
    finally:
        row["elapsed_seconds"] = round(time.monotonic() - started, 1)
        deps.close()
    return row


def _document(iterations: int, runs: list[dict[str, Any]]) -> dict[str, Any]:
    numerator = sum(1 for row in runs if row.get("reached_report"))
    return {
        "schema": "goal119-ab-v1",
        "goal": "GOAL-20261130-119",
        "criterion": "EC-06",
        "arm": {
            "max_iterations": iterations,
            "protocol": BASE_PROTOCOL,
            "protocol_id": PROTOCOL_ID,
            "protocol_sha256": _digest(BASE_PROTOCOL),
            "arm_text_sha256": "sha256:"
            + hashlib.sha256(_arm_text(iterations).encode("utf-8")).hexdigest(),
        },
        "code": _git_state(),
        "model_tier": _tier(),
        "directions": DIRECTIONS,
        "repetitions_per_direction": 5,
        "declared_order": [
            {"index": index + 1, "direction_id": DIRECTIONS[item[0]]["id"], "repetition": item[1]}
            for index, item in enumerate(DECLARED_ORDER)
        ],
        "definition": DEFINITION,
        "retmax": os.environ.get("RESEARCHOS_RETMAX"),
        "runs": runs,
        "numerator": numerator,
        "denominator": 15,
        "arrival_rate": round(numerator / 15, 6),
        "arrival_rate_formula": "sum(reached_report) / 15",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def _write(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GOAL-119 max_iterations A/B (15 runs per arm)")
    parser.add_argument("--iterations", type=int, choices=(2, 3), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    db_root = Path("data/goal119-ab") / f"iter{args.iterations}"
    runs: list[dict[str, Any]] = []
    for index, (direction_id, repetition) in enumerate(DECLARED_ORDER, start=1):
        row = _one_run(index, direction_id, repetition, args.iterations, db_root)
        runs.append(row)
        _write(args.out, _document(args.iterations, runs))
        print(
            json.dumps(
                {
                    "index": index,
                    "state": row.get("state"),
                    "reached_report": row.get("reached_report"),
                    "failed_phase": row.get("failed_phase"),
                    "audits": len(row.get("iteration_audit_ids") or []),
                    "elapsed_seconds": row.get("elapsed_seconds"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
