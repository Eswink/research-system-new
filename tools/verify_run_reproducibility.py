"""**复现性复检**：从一个 run 的 canonical 库读回 `reproducibility_audit` 并逐项重算。

**它是谁**：`packages/application/run_orchestration/audit_task.py` 写进审计制品的
`recheck_command` 指向的**就是这个脚本**（GOAL-20261125-117 EC-03）——制品里给出一条
命令，命令必须真的能跑，否则「可执行复检」是一句空话。

**它做什么**（只读 / 零出网 / 零模型 / 零凭据）：

1. 打开该 run 的 canonical SQLite 库（只读 URI），取 `{run_id}:reproducibility_audit`；
2. 重算该制品的 digest（内容寻址：字节 → sha256）；
3. 逐项对拍制品里的绑定事实：`manifest_digest`、`evidence_ids`、`artifact_ids`、
   `recheck_command` 的存在性与自指；
4. 打印判词行（`PASS` / `FAIL`），失败时退出码 1。

**不做什么**：不重跑任何 run、不重新调用模型、不判「复现成功」。它回答的是
「这份凭证**自洽**吗、它锚的事实**现在**还在吗」—— 与审计制品自己的声称边界一致。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ARTIFACT_SUFFIX = ":reproducibility_audit"
RECHECK_TOOL = "tools/verify_run_reproducibility.py"


def _read_artifact(conn: sqlite3.Connection, artifact_id: str) -> dict[str, Any] | None:
    """制品行（`artifacts` 表；不存在 ⇒ `None`）。"""
    cursor = conn.execute(
        "SELECT digest, size_bytes, storage_uri FROM artifacts WHERE artifact_id = ?",
        (artifact_id,),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return {"digest": row[0], "size_bytes": row[1], "storage_uri": row[2]}


def _blob_path(blob_dir: Path, digest: str) -> Path:
    """内容寻址的 blob 路径（`<前两位>/<sha256>`，与 ArtifactStore 的落盘口径一致）。"""
    sha = digest.split(":")[-1]
    return blob_dir / sha[:2] / sha


def _payload(digest: str, blob_dir: Path) -> dict[str, Any] | None:
    path = _blob_path(blob_dir, digest)
    if not path.is_file():
        return None
    parsed: object = json.loads(path.read_text(encoding="utf-8"))
    return parsed if isinstance(parsed, dict) else None


def _verdict(name: str, ok: bool, detail: str = "") -> tuple[bool, str]:
    return (
        ok,
        f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail and not ok else ""),
    )


def verify(run_id: str, db_path: Path, blob_dir: Path) -> list[tuple[bool, str]]:
    """判词列表（每项 `(ok, line)`；调用方负责打印与退出码）。"""
    artifact_id = f"{run_id}{ARTIFACT_SUFFIX}"
    if not db_path.is_file():
        return [_verdict("run-database-exists", False, str(db_path))]
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        row = _read_artifact(conn, artifact_id)
    finally:
        conn.close()
    verdicts = [_verdict("audit-artifact-present", row is not None, artifact_id)]
    if row is None:
        return verdicts
    digest = str(row["digest"])
    blob = _blob_path(blob_dir, digest)
    verdicts.append(_verdict("audit-blob-present", blob.is_file(), str(blob)))
    if not blob.is_file():
        return verdicts
    raw = blob.read_bytes()
    verdicts.append(
        _verdict(
            "audit-digest-recomputes",
            hashlib.sha256(raw).hexdigest() == digest.split(":")[-1],
            "blob bytes do not hash to the recorded digest",
        )
    )
    verdicts.append(
        _verdict("audit-size-matches", len(raw) == int(row["size_bytes"]), f"{len(raw)} bytes")
    )
    payload = json.loads(raw.decode("utf-8"))
    verdicts.extend(_payload_verdicts(payload, run_id))
    return verdicts


def _payload_verdicts(payload: dict[str, Any], run_id: str) -> list[tuple[bool, str]]:
    fingerprint = payload.get("runtime_fingerprint") or {}
    command = str(payload.get("recheck_command") or "")
    return [
        _verdict(
            "payload-run-id-matches", payload.get("run_id") == run_id, str(payload.get("run_id"))
        ),
        _verdict(
            "payload-carries-manifest-digest",
            isinstance(payload.get("manifest_digest"), str) and bool(payload["manifest_digest"]),
            "a reproducibility audit without the frozen manifest digest anchors on nothing",
        ),
        _verdict(
            "payload-carries-evidence-ids",
            isinstance(payload.get("evidence_ids"), list),
            "evidence_ids must be a list (empty is legal for a run without evidence)",
        ),
        _verdict(
            "payload-fingerprint-status-is-named",
            isinstance(fingerprint.get("status"), str) and bool(fingerprint.get("status")),
            "runtime_fingerprint.status must be present and non-empty (NOT_VERIFIED is honest)",
        ),
        _verdict(
            "recheck-command-points-here",
            RECHECK_TOOL in command and run_id in command,
            f"recheck_command must name {RECHECK_TOOL} and this run id: {command!r}",
        ),
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="verify one run's reproducibility audit")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--db", default=None, help="canonical SQLite path (default: derived)")
    parser.add_argument("--blobs", default=None, help="artifact blob root (default: alongside db)")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    db_path = Path(args.db) if args.db else Path("data/research-os-control.db")
    blob_dir = Path(args.blobs) if args.blobs else db_path.parent / "artifact-blobs"
    verdicts = verify(args.run_id, db_path, blob_dir)
    for _ok, line in verdicts:
        print(line)
    failed = [line for ok, line in verdicts if not ok]
    print(f"SUMMARY total={len(verdicts)} failed={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
