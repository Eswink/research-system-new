"""`test_audit_task` 的辅助件：把「改过字节的制品」造出来供反证臂读（单列以守规模门）。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any


def tampered_verdicts() -> list[str]:
    """造一份**字节被改过**的审计制品，返回复检脚本的判负行（空 ⇒ 脚本是空转的）。

    手法：先把合法的制品落盘并登记 digest，然后**改写** blob 的一个字节 —— 于是
    「digest 重算」与「size 对拍」两条判据必须变红。这一步不碰任何产品代码。
    """
    import tempfile

    sys.path.insert(0, str(Path("tools").resolve()))
    from verify_run_reproducibility import verify  # type: ignore[import-not-found]

    payload: dict[str, Any] = {
        "run_id": "run-for-tamper",
        "manifest_digest": "sha256:" + "b" * 64,
        "evidence_ids": [],
        "artifact_ids": [],
        "recheck_command": "uv run ... tools/verify_run_reproducibility.py --run-id run-for-tamper",
        "runtime_fingerprint": {"status": "NOT_VERIFIED"},
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        blob_dir = root / "blobs"
        (blob_dir / digest[:2]).mkdir(parents=True)
        blob = blob_dir / digest[:2] / digest
        blob.write_bytes(raw)
        db = root / "run.db"
        conn = sqlite3.connect(db)
        conn.execute(
            "CREATE TABLE artifacts (artifact_id TEXT PRIMARY KEY, digest TEXT, "
            "size_bytes INTEGER, storage_uri TEXT)"
        )
        conn.execute(
            "INSERT INTO artifacts VALUES (?, ?, ?, NULL)",
            ("run-for-tamper:reproducibility_audit", f"sha256:{digest}", len(raw)),
        )
        conn.commit()
        conn.close()
        # 现在改字节：digest 与 size 两条判据必须红。
        blob.write_bytes(raw + b" ")
        return [line for ok, line in verify("run-for-tamper", db, blob_dir) if not ok]
