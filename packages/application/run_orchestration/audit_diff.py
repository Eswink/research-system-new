"""重入审计的**改动快照与差异**（GOAL-20261129-118；GOAL-20261215-126 拆出）。

**为什么单列**：`back_edges_runtime.py` 守 450 行硬上限。本模块只做两件纯事：
run 作用域制品文本快照（跳过二进制/超限/记账制品）与两版之间的结构化改动清单。
"""

from __future__ import annotations

import re
from typing import Any

from packages.application.run_orchestration import script_readings as readings

AUDIT_CLASSIFICATION = "iteration_audit"
REJECTION_CLASSIFICATION = "phase_rejection"
REENTRY_CLASSIFICATION = "iteration_reentry"
MAX_SNAPSHOT_BYTES = 262_144

_CITATION = re.compile(r"\[(\d+)\]")
_HEADING = re.compile(r"^#{1,3} .+$", re.M)

#: 审计自己的**记账制品**：不得参与 `changes` 的 diff（否则第二次重入会把第一份审计
#: 当成「研究改动」；更糟的是重入先写记录，after 快照会把它读成一条新增）。
_BOOKKEEPING_CLASSIFICATIONS = frozenset({
    REENTRY_CLASSIFICATION,
    AUDIT_CLASSIFICATION,
    REJECTION_CLASSIFICATION,
    "iteration_audit_snapshot",
})


def _citations(text: str) -> set[int]:
    return {int(mark) for mark in _CITATION.findall(text)}


def _sections(text: str) -> set[str]:
    return set(_HEADING.findall(text))


def diff_artifacts(before: dict[str, str], after: dict[str, str]) -> list[dict[str, object]]:
    """两版 run 制品文本 → 结构化改动清单（引用编号 / 小节标题 / 内容变化）。"""
    changes: list[dict[str, object]] = []
    for artifact_id in sorted(set(before) | set(after)):
        old, new = before.get(artifact_id), after.get(artifact_id)
        if old == new:
            continue
        old_text, new_text = old or "", new or ""
        old_script, new_script = readings.script_in(old_text), readings.script_in(new_text)
        entry: dict[str, object] = {
            "artifact_id": artifact_id,
            "digest_before": None if old is None else readings.text_digest(old),
            "digest_after": None if new is None else readings.text_digest(new),
            "script_digest_before": (
                None if old_script is None else readings.text_digest(old_script)
            ),
            "script_digest_after": (
                None if new_script is None else readings.text_digest(new_script)
            ),
            "script_lines_before": None if old_script is None else readings.line_count(old_script),
            "script_lines_after": None if new_script is None else readings.line_count(new_script),
            "added_citations": sorted(_citations(new_text) - _citations(old_text)),
            "removed_citations": sorted(_citations(old_text) - _citations(new_text)),
            "added_sections": sorted(_sections(new_text) - _sections(old_text)),
            "removed_sections": sorted(_sections(old_text) - _sections(new_text)),
        }
        structural = ("added_citations", "removed_citations", "added_sections", "removed_sections")
        if not any(entry[key] for key in structural):
            entry["content_changed"] = True
        changes.append(entry)
    return changes


def run_artifact_snapshot(store: Any, run_id: str) -> dict[str, str]:
    """run 作用域制品的文本快照（`source_refs` 含 `run:<id>`；二进制/超限/记账**跳过**）。"""
    snapshot: dict[str, str] = {}
    for meta in store.list_refs():
        if f"run:{run_id}" not in meta.source_refs:
            continue
        if str(getattr(meta, "classification", "")) in _BOOKKEEPING_CLASSIFICATIONS:
            continue
        if meta.size_bytes > MAX_SNAPSHOT_BYTES:
            continue
        try:
            snapshot[meta.id] = store.get(meta.id).decode("utf-8")
        except Exception:  # noqa: BLE001 - 二进制/已删/缺 blob：不参与 diff（不猜内容）
            continue
    return snapshot


__all__ = [
    "AUDIT_CLASSIFICATION",
    "MAX_SNAPSHOT_BYTES",
    "REENTRY_CLASSIFICATION",
    "REJECTION_CLASSIFICATION",
    "diff_artifacts",
    "run_artifact_snapshot",
]
