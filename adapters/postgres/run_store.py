"""PostgreSQL adapter for RunStore (M14 domain state)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, cast

from adapters.postgres.base import PostgresAdapterBase
from adapters.postgres.db import connect as pg_connect
from adapters.postgres.db import dsn_from_env, now_iso
from packages.application.ports.run_store import RunClaim
from packages.domain.core import ID, Digest, Timestamp
from packages.domain.protocol_source import ProtocolBody, ProtocolSource
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState


class PostgresRunStore(PostgresAdapterBase):
    """PostgreSQL RunStore; list/get/save port: run_id -> JSONB row."""

    def __init__(
        self,
        *,
        dsn: str | None = None,
        connection: Any | None = None,
    ) -> None:
        super().__init__("run_store")
        self._owns_connection = connection is None
        if connection is not None:
            self._conn: Any = connection
        else:
            resolved = dsn or dsn_from_env()
            if not resolved:
                raise ValueError("PostgresRunStore requires dsn or connection")
            self._conn = pg_connect(resolved)

    def close(self) -> None:
        if self._owns_connection:
            try:
                self._conn.close()
            except Exception:
                pass
        super().close()

    def list_runs(self, project_id: str | None = None) -> list[ResearchRun]:
        self._ensure_open()
        if project_id is None:
            rows: Any = self._conn.execute(
                "SELECT run_json FROM runs ORDER BY created_at DESC, run_id"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT run_json FROM runs WHERE project_id = %s ORDER BY created_at DESC, run_id",
                (project_id,),
            ).fetchall()
        runs = [_decode(_json_of(row["run_json"])) for row in rows]
        self._record("list_runs", project_id or "", result=str(len(runs)))
        return runs

    def get_run(self, run_id: str) -> ResearchRun:
        self._ensure_open()
        row: Any = self._conn.execute(
            "SELECT run_json FROM runs WHERE run_id = %s", (run_id,)
        ).fetchone()
        if row is None:
            self._record("get_run", run_id, error="KeyError")
            raise KeyError(f"run not found: {run_id!r}")
        self._record("get_run", run_id, result=run_id)
        return _decode(_json_of(row["run_json"]))

    def save_run(self, run: ResearchRun) -> None:
        self._ensure_open()
        payload = _encode(run)
        with self._conn.transaction():
            self._conn.execute(
                "INSERT INTO runs (run_id, project_id, run_json, created_at)"
                " VALUES (%s, %s, %s::jsonb, %s)"
                " ON CONFLICT (run_id) DO UPDATE SET project_id=EXCLUDED.project_id,"
                " run_json=EXCLUDED.run_json, created_at=EXCLUDED.created_at",
                (
                    run.id.value,
                    run.project_id,
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    now_iso(None),
                ),
            )
        self._record("save_run", run.id.value)

    def for_program(self, program_id: str) -> tuple[ResearchRun, ...]:
        """某程序的全部 run，按 program_index 升序（GOAL-20261008-037 EC-01）。

        关联就在 run 载荷（JSONB）的 `program_id` / `program_index` 上（与 run 同一
        次落库），查询走 JSONB 抽取 —— 不另设「程序 → run」侧表（避免第二套真相）。
        """
        self._ensure_open()
        rows: list[Any] = self._conn.execute(
            "SELECT run_json FROM runs WHERE run_json->>'program_id' = %s"
            " ORDER BY (run_json->>'program_index')::int, run_id",
            (program_id,),
        ).fetchall()
        runs = tuple(_decode(_json_of(row["run_json"])) for row in rows)
        self._record("for_program", program_id, result=str(len(runs)))
        return runs

    def claim_ready_run(self) -> RunClaim | None:
        """原子保留一条 READY 的 run（写入不透明 token，state 仍为 READY）。"""
        self._ensure_open()
        ready = ResearchRunState.State.READY
        token = uuid.uuid4().hex
        with self._conn.transaction():
            row: Any = self._conn.execute(
                "SELECT run_id, run_json FROM runs"
                " WHERE run_json ->> 'state' = %s"
                " AND NOT (run_json ? '_claim_token')"
                " ORDER BY created_at, run_id LIMIT 1 FOR UPDATE SKIP LOCKED",
                (ready,),
            ).fetchone()
            if row is None:
                self._record("claim_ready_run", "-", result="none")
                return None
            run_id = row["run_id"]
            payload = _json_of(row["run_json"])
            payload["_claim_token"] = token
            cursor: Any = self._conn.execute(
                "UPDATE runs SET run_json = %s::jsonb"
                " WHERE run_id = %s AND run_json ->> 'state' = %s"
                " AND NOT (run_json ? '_claim_token')",
                (
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    run_id,
                    ready,
                ),
            )
            if cursor.rowcount != 1:
                self._record("claim_ready_run", str(run_id), result="lost")
                return None
            claimed = _decode(payload)
        self._record("claim_ready_run", claimed.id.value, result="claimed")
        return RunClaim(run=claimed, token=token)

    def compare_and_set_run(
        self,
        run: ResearchRun,
        expected_state: str,
        *,
        claim_token: str | None = None,
        clear_claim: bool = False,
    ) -> bool:
        """条件写 run 行；状态（及可选 token）匹配才更新。"""
        self._ensure_open()
        encoded = json.dumps(_encode(run), ensure_ascii=False, sort_keys=True)
        with self._conn.transaction():
            if clear_claim:
                sql = (
                    "UPDATE runs SET run_json = %s::jsonb"
                    " WHERE run_id = %s AND run_json ->> 'state' = %s"
                )
                params: list[Any] = [encoded, run.id.value, expected_state]
                if claim_token is not None:
                    sql += " AND run_json ->> '_claim_token' = %s"
                    params.append(claim_token)
            else:
                sql = (
                    "UPDATE runs SET run_json = CASE"
                    " WHEN run_json ? '_claim_token' THEN jsonb_set("
                    " %s::jsonb, '{_claim_token}', run_json->'_claim_token', true)"
                    " ELSE %s::jsonb END"
                    " WHERE run_id = %s AND run_json ->> 'state' = %s"
                )
                params = [encoded, encoded, run.id.value, expected_state]
                if claim_token is not None:
                    sql += " AND run_json ->> '_claim_token' = %s"
                    params.append(claim_token)
            cursor: Any = self._conn.execute(sql, tuple(params))
            ok = bool(cursor.rowcount == 1)
        self._record("compare_and_set_run", run.id.value, result="updated" if ok else "lost")
        return ok


def _json_of(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return cast(dict[str, Any], json.loads(value))
    if isinstance(value, dict):
        return value
    return cast(dict[str, Any], json.loads(json.dumps(value)))


def _encode(run: ResearchRun) -> dict[str, Any]:
    return {
        "id": run.id.value,
        "project_id": run.project_id,
        "protocol_id": run.protocol_id,
        "state": run.state,
        "manifest_digest": str(run.manifest_digest) if run.manifest_digest else None,
        "manifest_semantic_digest": (
            str(run.manifest_semantic_digest) if run.manifest_semantic_digest else None
        ),
        "pricing_version": run.pricing_version,
        "pricing_digest": run.pricing_digest,
        "protocol_source": _encode_source(run.protocol_source),
        "protocol_body": _encode_body(run.protocol_body),
        "program_id": run.program_id,
        "program_index": run.program_index,
        # GOAL-20261215-127 EC-09：异步 READY 行的启动参数（旧行缺键 ⇒ 默认值）。
        "accept_authored_experiments": run.accept_authored_experiments,
        "trace_id": run.trace_id,
        "created_at": run.created_at.value.isoformat(),
        "updated_at": run.updated_at.value.isoformat(),
    }


def _encode_source(source: ProtocolSource | None) -> dict[str, Any] | None:
    """装配来源（GOAL-003 cycle 20）：None = 该 run 早于来源登记，显式保留空值。"""
    if source is None:
        return None
    return {
        "protocol_path": source.protocol_path,
        "draft_id": source.draft_id,
        "draft_revision": source.draft_revision,
    }


def _decode_source(record: dict[str, Any] | None) -> ProtocolSource | None:
    if not record:
        return None
    return ProtocolSource(
        protocol_path=record.get("protocol_path"),
        draft_id=record.get("draft_id"),
        draft_revision=record.get("draft_revision"),
    )


def _encode_body(body: ProtocolBody | None) -> dict[str, Any] | None:
    """冻结正文（GOAL-004 cycle 1）：None = 该 run 早于正文冻结，显式保留空值。"""
    if body is None:
        return None
    return {"text": body.text, "digest": str(body.digest)}


def _decode_body(record: dict[str, Any] | None) -> ProtocolBody | None:
    """解码冻结正文；digest 与正文不符时构造即失败（值对象不变量，不静默修）。"""
    if not record:
        return None
    text = record.get("text")
    digest = record.get("digest")
    if not isinstance(text, str) or not isinstance(digest, str):
        return None
    return ProtocolBody(text=text, digest=Digest.parse(digest))


def _decode(record: dict[str, Any]) -> ResearchRun:
    return ResearchRun(
        id=ID(record["id"]),
        project_id=record["project_id"],
        protocol_id=record["protocol_id"],
        state=record["state"],
        manifest_digest=Digest.parse(record["manifest_digest"])
        if record.get("manifest_digest")
        else None,
        manifest_semantic_digest=Digest.parse(record["manifest_semantic_digest"])
        if record.get("manifest_semantic_digest")
        else None,
        pricing_version=record.get("pricing_version"),
        pricing_digest=record.get("pricing_digest"),
        protocol_source=_decode_source(record.get("protocol_source")),
        protocol_body=_decode_body(record.get("protocol_body")),
        program_id=record.get("program_id"),
        program_index=record.get("program_index"),
        accept_authored_experiments=bool(record.get("accept_authored_experiments", False)),
        trace_id=record.get("trace_id"),
        created_at=Timestamp(datetime.fromisoformat(record["created_at"])),
        updated_at=Timestamp(datetime.fromisoformat(record["updated_at"])),
    )
