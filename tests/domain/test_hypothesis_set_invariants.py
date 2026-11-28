"""GOAL-20261125-117 EC-08：**假设集**的结构判据（N ≥ 8 / 每条有链接 / 排序可读 / 落选保留）。

**它补哪一格**：本仓此前没有「假设」这个概念 —— 一次 run 产出研究问题与创新点声明，却没有
一组**并列候选**让读者比较。本判据只判**结构**（哪一条更好不在射程内，`NOT_JUDGED` 五项不动）：

1. **N ≥ 8**：`MIN_CANDIDATES` 是唯一权威，构造期与判据读同一常量；
2. **每候选 ≥ 1 条证据链接**，且链接形如 `evidence:…`（不是自由文本）；
3. **排序可读**：`rank` 是 1…N 的排列、唯一、可读（`ranked` 是唯一排序口径）；
4. **落选保留**：`selected=False` 的候选**仍在集合里**且可枚举（`rejected`）。

**反证三条**（各自只该红一条）：N−1 ⇒ 红；某候选去掉链接 ⇒ 红；两条候选同 rank ⇒ 红。

**不判什么**：不判哪个假设更好、不判证据是否支持该候选 —— 那是「引用支持判定」，
属 `NOT_JUDGED` 第 1 项，未授权。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from packages.domain.core import Timestamp
from packages.domain.hypotheses import (
    MIN_CANDIDATES,
    Hypothesis,
    HypothesisSet,
    HypothesisSetError,
)

EVIDENCE = "evidence:e-" + "a" * 8


def _hypothesis(index: int, *, rank: int | None = None, selected: bool = False) -> Hypothesis:
    return Hypothesis(
        id=f"h{index}",
        statement=f"candidate statement {index}",
        evidence_refs=(f"{EVIDENCE}{index}",),
        rank=index if rank is None else rank,
        selected=selected,
        rationale=f"why {index}",
    )


def _set(count: int = MIN_CANDIDATES, *, selected_index: int = 1) -> HypothesisSet:
    candidates = tuple(
        _hypothesis(index, selected=(index == selected_index)) for index in range(1, count + 1)
    )
    return HypothesisSet(
        id="set-1",
        run_id="run-1",
        project_id="example-project",
        candidates=candidates,
        created_at=Timestamp.now(),
    ).with_digest()


def test_a_set_with_eight_candidates_is_valid_and_keeps_its_losers() -> None:
    """正向：8 条候选成立；落选 7 条**仍在集合里**且可枚举。"""
    hypothesis_set = _set()

    assert len(hypothesis_set.candidates) == 8
    assert [item.rank for item in hypothesis_set.ranked] == list(range(1, 9))
    assert hypothesis_set.selected_candidate.id == "h1"
    assert len(hypothesis_set.rejected) == 7
    assert {item.id for item in hypothesis_set.rejected} | {"h1"} == {
        item.id for item in hypothesis_set.candidates
    }


def test_fewer_than_the_minimum_is_refused_by_name() -> None:
    """反证 ①：N−1 条 ⇒ 构造期点名拒绝。"""
    with pytest.raises(HypothesisSetError) as error:
        _set(MIN_CANDIDATES - 1)
    assert "at least" in str(error.value)


def test_a_candidate_without_an_evidence_link_is_refused() -> None:
    """反证 ②：某候选没有证据链接 ⇒ 拒绝（**在候选构造期**就拒绝，不是等到集合）。"""
    with pytest.raises(HypothesisSetError) as error:
        replace(_hypothesis(3), evidence_refs=())
    assert "no evidence link" in str(error.value)


def test_a_link_that_is_not_an_evidence_id_is_refused() -> None:
    """边界：链接必须是 `evidence:` 前缀（自由文本不是链接）。"""
    with pytest.raises(HypothesisSetError) as error:
        replace(_hypothesis(4), evidence_refs=("https://example.org/paper",))
    assert "evidence id" in str(error.value)


def test_duplicate_ranks_are_refused() -> None:
    """反证 ③：两条候选同一 rank ⇒ 排序不可读 ⇒ 拒绝。"""
    candidates = [_hypothesis(index, selected=(index == 1)) for index in range(1, 9)]
    candidates[1] = replace(candidates[1], rank=1)
    with pytest.raises(HypothesisSetError) as error:
        HypothesisSet(
            id="set-1",
            run_id="run-1",
            project_id="p",
            candidates=tuple(candidates),
            created_at=Timestamp.now(),
        )
    assert "permutation" in str(error.value)


def test_two_selected_candidates_are_refused() -> None:
    """边界：**恰好一个**选中项（两个 = 「选了哪条」不可判）。"""
    candidates = [_hypothesis(index, selected=(index in (1, 2))) for index in range(1, 9)]
    with pytest.raises(HypothesisSetError) as error:
        HypothesisSet(
            id="set-1",
            run_id="run-1",
            project_id="p",
            candidates=tuple(candidates),
            created_at=Timestamp.now(),
        )
    assert "exactly one" in str(error.value)


def test_the_digest_is_content_addressed_and_stable() -> None:
    """边界：同一份内容 ⇒ 同一 digest；改一个陈述 ⇒ digest 变（可复核）。"""
    first = _set()
    assert first.digest is not None
    frozen = replace(first, created_at=first.created_at)
    assert frozen.canonical() == first.canonical()

    candidates = list(first.candidates)
    candidates[0] = replace(candidates[0], statement="a different claim")
    changed = HypothesisSet(
        id="set-1",
        run_id="run-1",
        project_id="example-project",
        candidates=tuple(candidates),
        created_at=first.created_at,
    ).with_digest()
    assert changed.digest != first.digest
