"""GOAL-120 采集器的**常量与文档面**（EC-04/05/07 的读数口径）。

**为什么单列**：`tools/goal120_live_experiments.py` 要同时守 450 行规模门；
把「方向 / 轮转表 / 定义 / tier 冻结读数 / 文档拼装 + 断点读写」放这里，
主脚本只剩「跑一次 → 落一次盘 → 决定下一个 index」。

**判据口径先写死再开跑**：`DEFINITION` 的每一项都是**读数定义**；空 `runs` 的
`numerator=0` 是「没跑」而不是「全失败」（`arrival_rate_formula` 逐字给出分母）。
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:  # 直接以脚本运行 ⇒ 同级 import 可用
    sys.path.insert(0, str(_TOOLS_DIR))

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # 直接以脚本运行 ⇒ sys.path[0] 是 tools/
    sys.path.insert(0, str(ROOT))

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
#: 方向 id → 方向（`_one_run` 用；显式一张表，避免每处重算索引）。
DIRECTION_LOOKUP = {index: direction for index, direction in enumerate(DIRECTIONS)}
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

    GOAL-120 EC-09 把出厂默认从 2 改成 3 ⇒ 这里不再写死基准值。
    GOAL-20261215-127 EC-02 给 `review` 加了 `on_result` 回边（`max_iterations: 1`）⇒
    基础协议里现在有**两处** `max_iterations:`（`review` 与 `report`）；两臂的差异
    仍然只改 L2 回边那一处（`report` 的 `goto: manuscript` 块，即最后一处）。
    """
    import re

    text = (ROOT / BASE_PROTOCOL).read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    pattern = re.compile(r"^\s*max_iterations:\s*\d+\s*$")
    hits = [index for index, line in enumerate(lines) if pattern.match(line)]
    assert len(hits) >= 1, f"基础协议里没有 max_iterations：{len(hits)} 处（口径变了）"
    target = _l2_back_edge_hit(lines, hits)
    indent = lines[target][: len(lines[target]) - len(lines[target].lstrip())]
    lines[target] = f"{indent}max_iterations: {iterations}\n"
    return "".join(lines)


def _l2_back_edge_hit(lines: list[str], hits: list[int]) -> int:
    """定位 `report` 相 `goto: manuscript` 那一处（L2 回边）；找不到就退回唯一一处。"""
    for index in reversed(hits):
        window = "".join(lines[max(0, index - 4) : index])
        if "goto: manuscript" in window:
            return index
    assert len(hits) == 1, f"基础协议里 max_iterations 不唯一：{len(hits)} 处（口径变了）"
    return hits[0]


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


def document(
    iterations: int, runs: list[dict[str, Any]], *, resumed_from: int = 0
) -> dict[str, Any]:
    numerator = sum(1 for row in runs if row.get("reached_report"))
    return {
        "schema": "goal120-ab-v1",
        "goal": "GOAL-20261201-120",
        "criterion": "EC-07",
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
        "resumed_from": resumed_from,
        "runs": runs,
        "numerator": numerator,
        "denominator": 15,
        "arrival_rate": round(numerator / 15, 6),
        "arrival_rate_formula": "sum(reached_report) / 15",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def atomic_write(path: Path, document_payload: dict[str, Any]) -> None:
    """**每 run 完成即落盘且原子替换**：中断后磁盘上是完整 JSON，不是半个。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    text = json.dumps(document_payload, ensure_ascii=False, indent=2, default=str) + "\n"
    staged.write_text(text, encoding="utf-8", newline="\n")
    staged.replace(path)


def load_rows(path: Path) -> dict[int, dict[str, Any]]:
    """已有读数文件 → {index: row}（不存在/不可读 ⇒ 空：resume 从 index 1 开始）。"""
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    rows = payload.get("runs") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return {}
    return {
        int(row["index"]): row
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("index"), int)
    }


def is_completed(row: dict[str, Any] | None) -> bool:
    """一行是否**已跑完**（终态 + run id 在场）：只有这样的行才允许被 `--resume` 跳过。"""
    if not row:
        return False
    return bool(row.get("run_id")) and str(row.get("state")) in {
        "SUCCEEDED",
        "FAILED",
        "CANCELLED",
    }
