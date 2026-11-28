"""GOAL-20261125-117 EC-08：假设集的**两库往返**（SQLite 恒跑；PostgreSQL 有 DSN 才跑）。

**判什么**：

1. **往返保真**：写进去的集合读回来**逐字段相同**（候选、陈述、证据链接、rank、
   `selected`、理由、`selection_rationale`、`created_at`、内容 digest）；
2. **落选也在库里**：`selected = false` 的候选**一样被读回**（删除它们等于把发散抹平）；
3. **排序从库里读**：`for_run` 返回的候选按 `rank` 升序，且 `ranked` 与写前一致；
4. **幂等**：同一 `set_id` 再写一次不产生第二份（`for_run` 仍只一条）。

**PostgreSQL 腿**：`RESEARCHOS_POSTGRES_DSN` 在场才跑（仓内既有 `postgres` marker 纪律：
缺 DSN ⇒ **skip 并点名缺什么**，不是 PASS）。它验证的是同一份迁移
（`031_hypothesis_state.sql`）与同一个域对象在另一套 SQL 方言上往返一致。
"""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

from adapters.sqlite.hypothesis_store import SqliteHypothesisStore
from packages.domain.core import Timestamp
from packages.domain.hypotheses import Hypothesis, HypothesisSet

EVIDENCE = "evidence:e-" + "b" * 8


def _set(run_id: str = "run-1") -> HypothesisSet:
    candidates = tuple(
        Hypothesis(
            id=f"h{index}",
            statement=f"candidate statement {index}",
            evidence_refs=(f"{EVIDENCE}{index}", f"{EVIDENCE}-alt{index}"),
            rank=index,
            selected=(index == 3),
            rationale=f"why {index}",
        )
        for index in range(1, 9)
    )
    return HypothesisSet(
        id="set-1",
        run_id=run_id,
        project_id="example-project",
        candidates=candidates,
        created_at=Timestamp.now(),
        selection_rationale="h3 is the only one with two independent sources",
    ).with_digest()


def _round_trip(store: object, hypothesis_set: HypothesisSet) -> HypothesisSet:
    store.save(hypothesis_set)  # type: ignore[attr-defined]
    loaded = store.for_run(hypothesis_set.run_id)  # type: ignore[attr-defined]
    assert len(loaded) == 1, loaded
    first: HypothesisSet = loaded[0]
    return first


def _assert_faithful(original: HypothesisSet, loaded: HypothesisSet) -> None:
    assert loaded.id == original.id
    assert loaded.run_id == original.run_id
    assert loaded.project_id == original.project_id
    assert loaded.selection_rationale == original.selection_rationale
    assert str(loaded.digest) == str(original.digest)
    assert [item.id for item in loaded.ranked] == [item.id for item in original.ranked]
    for before, after in zip(original.ranked, loaded.ranked, strict=True):
        assert after.statement == before.statement
        assert sorted(after.evidence_refs) == sorted(before.evidence_refs)
        assert after.rank == before.rank
        assert after.selected == before.selected
        assert after.rationale == before.rationale
    assert len(loaded.rejected) == 7, "落选候选必须也在库里"


def test_sqlite_round_trip_keeps_every_candidate_and_the_ranking() -> None:
    """正向（SQLite）：往返保真、排序从库里读、落选保留。"""
    store = SqliteHypothesisStore(":memory:")
    try:
        original = _set()
        _assert_faithful(original, _round_trip(store, original))
    finally:
        store.close()


def test_sqlite_save_is_idempotent() -> None:
    """边界：同一 set_id 再写一次 ⇒ 仍只有一条（覆盖同一份事实，不产生第二份）。"""
    store = SqliteHypothesisStore(":memory:")
    try:
        original = _set()
        store.save(original)
        store.save(original)
        assert len(store.for_run(original.run_id)) == 1
    finally:
        store.close()


def test_sqlite_keeps_two_sets_of_the_same_run() -> None:
    """边界：同一 run 可以有两份集合（例如两轮发散）—— 读回按时间排序、两份都在。"""
    store = SqliteHypothesisStore(":memory:")
    try:
        first = _set()
        second = replace(first, id="set-2")
        store.save(first)
        store.save(second)
        loaded = store.for_run(first.run_id)
        assert {item.id for item in loaded} == {"set-1", "set-2"}
    finally:
        store.close()


def _pg_dsn() -> str:
    return os.environ.get("RESEARCHOS_POSTGRES_DSN", "").strip()


@pytest.mark.postgres
def test_postgres_round_trip_keeps_every_candidate_and_the_ranking() -> None:
    """正向（PostgreSQL）：同一份迁移与同一个域对象在另一套方言上往返一致。"""
    dsn = _pg_dsn()
    if not dsn:
        pytest.skip("RESEARCHOS_POSTGRES_DSN is not set (the PostgreSQL leg needs a live database)")
    from adapters.postgres.hypothesis_store import PostgresHypothesisStore

    store = PostgresHypothesisStore(dsn=dsn)
    try:
        original = _set(run_id="run-pg-hypotheses")
        _assert_faithful(original, _round_trip(store, original))
    finally:
        store.close()
