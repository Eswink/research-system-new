"""假设集域实体（GOAL-20261125-117 EC-08）：**发散**要成为可判的结构事实。

**它补哪一格**：本仓此前没有「假设」这个概念 —— 一次 run 产出一个研究问题、一个创新点声明，
但没有一组**并列的候选**让读者比较。外部基准与竞品都把「发散 + 排序」当作科研 agent 的
核心动作；没有它，「模型提出了什么可能性」在结构上不可回答。

**本模块只判结构，不判质量**（与 `NOT_JUDGED` 五项同一姿态）：

- **候选数 N ≥ 8**：少于 8 条就不是发散，是一次单选（常量 `MIN_CANDIDATES` 是唯一权威）。
- **每候选 ≥ 1 条证据链接**：链接指向本 run 已登记的证据（`evidence:` 前缀）；空链接的
  候选**从构造起就非法** —— 「凭直觉想到的」不是本实体要建模的东西。
- **排序可读**：`rank` 是 1…N 的**排列**（不重复、不跳号），且只有一个 `selected`。
- **落选保留**：`selected=False` 的候选**不会被丢掉**（这是实体本身的形状：集合持有全部候选，
  选中只是其中一个布尔位）。

**它不做什么**：不判哪个假设更好、不判证据是否支持该候选（那是「引用支持判定」，属
`NOT_JUDGED` 第 1 项，未授权）。`HypothesisSet.digest` 只证明**同一份内容**可复核。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from packages.domain.core import Digest, Timestamp
from packages.domain.serialization import digest_of

#: 一次发散至少要给出多少个候选。**唯一权威**：判据与构造校验都读它。
MIN_CANDIDATES = 8

#: 证据链接的前缀（指向 `EvidenceLedger` 里已登记的证据 id）。
EVIDENCE_PREFIX = "evidence:"


class HypothesisSetError(ValueError):
    """一个假设集**结构上不成立**（点名哪一条不成立，不静默丢弃）。"""


@dataclass(frozen=True, slots=True)
class Hypothesis:
    """一条候选假设：陈述 + 至少一条证据链接 + 排序位 + 是否被选中。"""

    id: str
    statement: str
    evidence_refs: tuple[str, ...]
    rank: int
    selected: bool = False
    #: 模型给出的**理由**（为什么这一条排在这里）。可空：排序仍然可读（`rank` 是结构）。
    rationale: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            raise HypothesisSetError("hypothesis id must not be empty")
        if not self.statement.strip():
            raise HypothesisSetError(f"hypothesis {self.id!r} has an empty statement")
        if not self.evidence_refs:
            raise HypothesisSetError(
                f"hypothesis {self.id!r} carries no evidence link: a candidate without a source "
                "is an intuition, not a hypothesis this system can account for"
            )
        for ref in self.evidence_refs:
            if not str(ref).startswith(EVIDENCE_PREFIX):
                raise HypothesisSetError(
                    f"hypothesis {self.id!r} links {ref!r}, which is not an evidence id "
                    f"(expected the {EVIDENCE_PREFIX!r} prefix)"
                )
        if self.rank < 1:
            raise HypothesisSetError(f"hypothesis {self.id!r} has rank {self.rank} (< 1)")

    def canonical(self) -> dict[str, object]:
        return {
            "id": self.id,
            "statement": self.statement,
            "evidence_refs": sorted(self.evidence_refs),
            "rank": self.rank,
            "selected": self.selected,
            "rationale": self.rationale,
        }


@dataclass(frozen=True, slots=True)
class HypothesisSet:
    """一次 run 的**假设集**：全部候选 + 排序 + 唯一选中项。

    构造即校验（`__post_init__`）：N ≥ 8、排序是 1…N 的排列、**恰好一个** `selected`。
    这三条是实体不变量，不是调用方的自律 —— 判据与写入路径读同一份校验。
    """

    id: str
    run_id: str
    project_id: str
    candidates: tuple[Hypothesis, ...]
    created_at: Timestamp
    #: 选中那一条的**理由**（为什么是它而不是别的）。可空；选中与否本身由 `selected` 表达。
    selection_rationale: str = ""
    digest: Digest | None = field(default=None)

    def __post_init__(self) -> None:
        if not self.id:
            raise HypothesisSetError("hypothesis set id must not be empty")
        if not self.run_id:
            raise HypothesisSetError("hypothesis set must belong to a run")
        if len(self.candidates) < MIN_CANDIDATES:
            raise HypothesisSetError(
                f"a hypothesis set needs at least {MIN_CANDIDATES} candidates to count as "
                f"divergence, got {len(self.candidates)}"
            )
        ids = [item.id for item in self.candidates]
        if len(set(ids)) != len(ids):
            raise HypothesisSetError("hypothesis ids must be unique within a set")
        ranks = sorted(item.rank for item in self.candidates)
        expected = list(range(1, len(self.candidates) + 1))
        if ranks != expected:
            raise HypothesisSetError(
                f"ranks must be a permutation of 1…{len(self.candidates)}, got {ranks}"
            )
        selected = [item for item in self.candidates if item.selected]
        if len(selected) != 1:
            raise HypothesisSetError(f"exactly one candidate must be selected, got {len(selected)}")

    @property
    def ranked(self) -> tuple[Hypothesis, ...]:
        """按 `rank` 升序的候选（**读面的排序口径**：只有这一处）。"""
        return tuple(sorted(self.candidates, key=lambda item: item.rank))

    @property
    def selected_candidate(self) -> Hypothesis:
        return next(item for item in self.candidates if item.selected)

    @property
    def rejected(self) -> tuple[Hypothesis, ...]:
        """落选候选（**保留**，不是删除）：读面据此能看见「没被选的那些是什么」。"""
        return tuple(item for item in self.ranked if not item.selected)

    def canonical(self) -> dict[str, object]:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "project_id": self.project_id,
            "selection_rationale": self.selection_rationale,
            "created_at": self.created_at.value.isoformat(),
            "candidates": [item.canonical() for item in self.ranked],
        }

    def with_digest(self) -> "HypothesisSet":
        """封存内容 digest（canonical 载荷的 sha256；同一份内容 ⇒ 同一 digest）。"""
        return HypothesisSet(
            id=self.id,
            run_id=self.run_id,
            project_id=self.project_id,
            candidates=self.candidates,
            created_at=self.created_at,
            selection_rationale=self.selection_rationale,
            digest=digest_of(self.canonical()),
        )


__all__ = [
    "EVIDENCE_PREFIX",
    "MIN_CANDIDATES",
    "Hypothesis",
    "HypothesisSet",
    "HypothesisSetError",
]
