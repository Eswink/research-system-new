"""SqliteHypothesisStore：假设集的 SQLite 持久化（GOAL-20261125-117 EC-08）。

**两张表**：`hypothesis_sets`（集合头：run / project / 选中理由 / 内容 digest）与
`hypotheses`（**每条候选一行**：陈述 / 证据链接 JSON / 排序 / 是否选中 / 理由）。

**为什么拆两张而不是一个大 JSON**：EC-08 要求「排序与落选候选**可读**」——
一行一候选让「第 3 名是谁、它的证据是什么、它落选了没有」成为可查询的行，而不是要
先解析一整块 JSON。落选候选**一样入库**（`selected = 0`），删除它们等于把发散抹平。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from adapters.sqlite.base import SqliteAdapterBase
from adapters.sqlite.db import connect
from packages.domain.core import Digest, Timestamp
from packages.domain.hypotheses import Hypothesis, HypothesisSet

_SCHEMA = """
CREATE TABLE IF NOT EXISTS hypothesis_sets (
    set_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    selection_rationale TEXT NOT NULL DEFAULT '',
    content_digest TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hypothesis_sets_run ON hypothesis_sets(run_id);

CREATE TABLE IF NOT EXISTS hypotheses (
    set_id TEXT NOT NULL,
    hypothesis_id TEXT NOT NULL,
    statement TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL,
    rank INTEGER NOT NULL,
    selected INTEGER NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (set_id, hypothesis_id)
);
CREATE INDEX IF NOT EXISTS idx_hypotheses_rank ON hypotheses(set_id, rank);
"""


class SqliteHypothesisStore(SqliteAdapterBase):
    """假设集的写入与读回（`save` 幂等：同一 set_id 重复写只是覆盖同一份事实）。"""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        super().__init__("hypothesis_store")
        self._owns_connection = connection is None
        self._conn = connection if connection is not None else connect(str(db_path))
        self._conn.executescript(_SCHEMA)

    def save(self, hypothesis_set: HypothesisSet) -> None:
        stamped = (
            hypothesis_set if hypothesis_set.digest is not None else hypothesis_set.with_digest()
        )
        self._conn.execute(
            "INSERT OR REPLACE INTO hypothesis_sets "
            "(set_id, run_id, project_id, selection_rationale, content_digest, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                stamped.id,
                stamped.run_id,
                stamped.project_id,
                stamped.selection_rationale,
                str(stamped.digest),
                stamped.created_at.value.isoformat(),
            ),
        )
        self._conn.execute("DELETE FROM hypotheses WHERE set_id = ?", (stamped.id,))
        for item in stamped.candidates:
            self._conn.execute(
                "INSERT INTO hypotheses "
                "(set_id, hypothesis_id, statement, evidence_refs_json, rank, selected, rationale) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    stamped.id,
                    item.id,
                    item.statement,
                    json.dumps(list(item.evidence_refs), ensure_ascii=False),
                    item.rank,
                    1 if item.selected else 0,
                    item.rationale,
                ),
            )
        self._conn.commit()

    def for_run(self, run_id: str) -> tuple[HypothesisSet, ...]:
        rows = self._conn.execute(
            "SELECT set_id, project_id, selection_rationale, content_digest, created_at "
            "FROM hypothesis_sets WHERE run_id = ? ORDER BY created_at, set_id",
            (run_id,),
        ).fetchall()
        return tuple(self._load(run_id, row) for row in rows)

    def close(self) -> None:
        if self._owns_connection:
            self._conn.close()

    def _load(self, run_id: str, row: Any) -> HypothesisSet:
        set_id, project_id, rationale, digest, created_at = row
        candidates = tuple(
            Hypothesis(
                id=item[0],
                statement=item[1],
                evidence_refs=tuple(str(ref) for ref in json.loads(item[2])),
                rank=int(item[3]),
                selected=bool(item[4]),
                rationale=item[5],
            )
            for item in self._conn.execute(
                "SELECT hypothesis_id, statement, evidence_refs_json, rank, selected, rationale "
                "FROM hypotheses WHERE set_id = ? ORDER BY rank",
                (set_id,),
            ).fetchall()
        )
        return HypothesisSet(
            id=set_id,
            run_id=run_id,
            project_id=project_id,
            candidates=candidates,
            created_at=Timestamp(_parse(created_at)),
            selection_rationale=rationale,
            digest=Digest.parse(digest),
        )


def _parse(value: str) -> Any:
    from datetime import datetime

    return datetime.fromisoformat(value)


__all__ = ["SqliteHypothesisStore"]
