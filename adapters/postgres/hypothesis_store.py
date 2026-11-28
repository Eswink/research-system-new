"""PostgresHypothesisStore：假设集的 PostgreSQL 实现（GOAL-20261125-117 EC-08）。

表结构见 `migrations/031_hypothesis_state.sql`（与 SQLite 的
`hypothesis_sets` / `hypotheses` **逐列同形**）。一次 `save` 在**同一个事务**里写
集合头与全部候选（含落选）：半份集合比没有集合更糟 —— 读者无法区分「只有 3 条候选」
与「有 8 条但写到一半」。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from adapters.postgres.base import PostgresAdapterBase
from packages.domain.core import Digest, Timestamp
from packages.domain.hypotheses import Hypothesis, HypothesisSet


class PostgresHypothesisStore(PostgresAdapterBase):
    """假设集的写入与读回（`save` 幂等：同一 set_id 重复写只是覆盖同一份事实）。"""

    def __init__(self, *, dsn: str | None = None, connection: Any | None = None) -> None:
        from psycopg.rows import dict_row

        from adapters.postgres.db import connect as pg_connect
        from adapters.postgres.db import dsn_from_env

        super().__init__("hypothesis_store")
        self._owns_connection = connection is None
        if connection is not None:
            self._conn: Any = connection
        else:
            resolved = dsn or dsn_from_env()
            if not resolved:
                raise ValueError("PostgresHypothesisStore requires dsn or connection")
            self._conn = pg_connect(resolved)
        try:
            self._conn.row_factory = dict_row
        except Exception:  # noqa: BLE001 - 行工厂在测试替身上可能不可设
            pass

    def save(self, hypothesis_set: HypothesisSet) -> None:
        self._ensure_open()
        stamped = (
            hypothesis_set if hypothesis_set.digest is not None else hypothesis_set.with_digest()
        )
        with self._conn.transaction():
            self._conn.execute(
                "INSERT INTO hypothesis_sets "
                "(set_id, run_id, project_id, selection_rationale, content_digest, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (set_id) DO UPDATE SET run_id = EXCLUDED.run_id, "
                "project_id = EXCLUDED.project_id, "
                "selection_rationale = EXCLUDED.selection_rationale, "
                "content_digest = EXCLUDED.content_digest, created_at = EXCLUDED.created_at",
                (
                    stamped.id,
                    stamped.run_id,
                    stamped.project_id,
                    stamped.selection_rationale,
                    str(stamped.digest),
                    stamped.created_at.value,
                ),
            )
            self._conn.execute("DELETE FROM hypotheses WHERE set_id = %s", (stamped.id,))
            for item in stamped.candidates:
                self._conn.execute(
                    "INSERT INTO hypotheses "
                    "(set_id, hypothesis_id, statement, evidence_refs_json, rank, selected, "
                    "rationale) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (
                        stamped.id,
                        item.id,
                        item.statement,
                        json.dumps(list(item.evidence_refs), ensure_ascii=False),
                        item.rank,
                        item.selected,
                        item.rationale,
                    ),
                )

    def for_run(self, run_id: str) -> tuple[HypothesisSet, ...]:
        self._ensure_open()
        rows = self._conn.execute(
            "SELECT set_id, project_id, selection_rationale, content_digest, created_at "
            "FROM hypothesis_sets WHERE run_id = %s ORDER BY created_at, set_id",
            (run_id,),
        ).fetchall()
        return tuple(self._load(run_id, row) for row in rows)

    def close(self) -> None:
        if getattr(self, "_owns_connection", False):
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
        super().close()

    def _load(self, run_id: str, row: Any) -> HypothesisSet:
        set_id = row["set_id"]
        candidates = tuple(
            Hypothesis(
                id=item["hypothesis_id"],
                statement=item["statement"],
                evidence_refs=tuple(str(ref) for ref in json.loads(item["evidence_refs_json"])),
                rank=int(item["rank"]),
                selected=bool(item["selected"]),
                rationale=item["rationale"],
            )
            for item in self._conn.execute(
                "SELECT hypothesis_id, statement, evidence_refs_json, rank, selected, rationale "
                "FROM hypotheses WHERE set_id = %s ORDER BY rank",
                (set_id,),
            ).fetchall()
        )
        created = row["created_at"]
        return HypothesisSet(
            id=set_id,
            run_id=run_id,
            project_id=row["project_id"],
            candidates=candidates,
            created_at=Timestamp(created if isinstance(created, datetime) else _parse(created)),
            selection_rationale=row["selection_rationale"],
            digest=Digest.parse(row["content_digest"]),
        )


def _parse(value: Any) -> datetime:
    return datetime.fromisoformat(str(value))


__all__ = ["PostgresHypothesisStore"]
