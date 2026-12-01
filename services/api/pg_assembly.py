"""PG 根的 ApiDeps 装配入口（GOAL-120 EC-01：自 `composition._assemble_postgres` 迁出）。

`composition.py` 与 `pg_composition.py` 都贴着 450 行硬上限；本入口只有一个函数，
放在这里是为了让「PG 装配怎么起」可读而不撑破两边的文件规模门。语义逐字取自原实现。
"""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from services.api.composition import ApiDeps


def assemble_postgres_deps(  # noqa: PLR0913 - composition root 装配参数
    effective: Any,
    connection: sqlite3.Connection,
    endpoint_store: Any,
    model_store: Any,
    pg_dsn: str,
    telemetry: Any,
) -> "ApiDeps":
    """PG 装配 → ApiDeps（`ensure_schema=True` 与原有调用形态逐字一致）。"""
    from services.api.pg_composition import (
        PgAssemblyConfig,
        build_postgres_apideps,
        build_postgres_assembly,
    )

    assembly = build_postgres_assembly(
        PgAssemblyConfig(
            effective=effective,
            connection=connection,
            endpoint_store=endpoint_store,
            model_store=model_store,
            pg_dsn=pg_dsn,
            ensure_schema=True,
            telemetry=telemetry,
            artifact_blob_dir=effective.artifact_blob_dir,
        )
    )
    return build_postgres_apideps(assembly)


__all__ = ["assemble_postgres_deps"]
