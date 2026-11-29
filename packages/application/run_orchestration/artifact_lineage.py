"""同一文档多版本的**谱系选择**（GOAL-20261129-118 EC-05；自两份汇编器共用）。

L2 回边会重写上游相 ⇒ 同一 run 的证据里可能出现同一名字的多件制品。它们的可判读法只有
一种：各版经 `Artifact.supersedes` 连成**一条**链（新版指向上一版），最新一版是唯一尖端。
没有链 / 成环 / 分叉 ⇒ `None`（调用方按各自的「无法裁决」点名拒绝，守卫强度不变）。
"""

from __future__ import annotations

from typing import Any


def chain_tip(artifacts: Any, matches: list[str]) -> str | None:
    """多条同名字制品若连成一条 `supersedes` 链 ⇒ 尖端；否则 `None`。"""
    matched = set(matches)
    superseded_by: dict[str, list[str]] = {}
    for artifact_id in matches:
        meta = artifacts.meta(artifact_id)
        target = getattr(meta, "supersedes", None) if meta is not None else None
        if target in matched:
            superseded_by.setdefault(str(target), []).append(artifact_id)
    tips = [artifact_id for artifact_id in matches if artifact_id not in superseded_by]
    if len(tips) != 1:
        return None
    seen: list[str] = []
    current: str | None = tips[0]
    while current is not None and current in matched:
        if current in seen:
            return None
        seen.append(current)
        meta = artifacts.meta(current)
        parent = getattr(meta, "supersedes", None) if meta is not None else None
        current = str(parent) if parent in matched else None
    return tips[0] if set(seen) == matched else None


def latest_artifact_id(artifacts: Any, evidence: Any, suffix: str) -> str | None:
    """证据里以 `suffix` 结尾的制品 → **唯一可裁决的那一件**（零 ⇒ `None`；歧义 ⇒ `None`）。"""
    matches = sorted({
        str(item.artifact_id)
        for item in evidence
        if item.artifact_id and str(item.artifact_id).endswith(suffix)
    })
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    return chain_tip(artifacts, matches)


def digest_tag(digest: Any) -> str:
    """digest → 短标签（`sha256:<hex>` 的后 12 位；用于**同一制品多版本**的登记命名）。"""
    return str(digest).rsplit(":", 1)[-1][:12]


def versioned_origin(prefix: str, run_id: str, name: str, digest: Any) -> str:
    """装配产物的**版本化 origin**（同源不同 digest 会撞登记冲突 ⇒ 版本进名字）。"""
    return f"{prefix}:{run_id}:{name}:{digest_tag(digest)}"


def versioned_evidence_id(artifact_id: str, digest: Any) -> str:
    """装配产物的**版本化 evidence id**（同一 id 换内容以新证据登记，不覆盖旧事实）。"""
    return f"evidence:{artifact_id}:{digest_tag(digest)}"


def versioned_claim_id(prefix: str, run_id: str, name: str, digest: Any) -> str:
    """装配产物的**版本化 claim id**（与 evidence 同版本，relation 才对得上）。"""
    return f"claim:{prefix}:{run_id}:{name}:{digest_tag(digest)}"


__all__ = [
    "chain_tip",
    "digest_tag",
    "latest_artifact_id",
    "versioned_claim_id",
    "versioned_evidence_id",
    "versioned_origin",
]
