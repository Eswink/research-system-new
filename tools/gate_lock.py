#!/usr/bin/env python3
"""跨进程工作树门锁（GOAL-20261217-128 EC-04）。

**它补哪一格**：两个窗口共用同一棵工作树时，同时跑全量 m0 / 记录见证会互相踩
`.cursor/runtime/evolution_state.json`（WinError 5）与共享 Postgres，产生无法归因的红。
此前只靠纪律（`docs/architecture/LOCAL_GATE_PROTOCOL.md` 「独占运行」）。本模块把
「同时只跑一个门」变成**可判的锁**：

- 锁文件落在 `.cursor/runtime/<name>.lock`（该目录已被 `.cursor/runtime/.gitignore`
  的 `*` 忽略）；
- 内容含 `pid`、`acquired_at`（UTC ISO）与一个持有者 token；
- `acquire(name)` 成功返回持有对象；失败抛 `GateLockBusy`（带持有者 pid 与获取时间）；
- 陈旧锁（pid 不活或超过 `stale_after_seconds`）**自动接管并点名**；
- `release()` 幂等（只删自己的锁——token 不符时不动别人的锁）。

**口径**：`run_m0_with_witness.py` 与 `run_record_witness.py` 的非只读入口共享同一把
`gate` 锁（两者互斥，因为它们会同时写共享 DB/工作树）。只读入口（`--verify-only` /
`--skip-run`）不取锁。
"""

from __future__ import annotations

import json
import os
import socket
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))
from witness_marker import pid_alive  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIR = ROOT / ".cursor" / "runtime"

#: 陈旧阈值（秒）：锁被持有超过这个时长（且 pid 不活）⇒ 可接管。
#: 默认 6 小时：一次全量 m0 约 20 分钟，正常情况下不会撞到；这是兜底。
STALE_AFTER_SECONDS = 6 * 3600


class GateLockBusy(RuntimeError):
    """锁被另一个持有者占着（消息点名持有者 pid 与获取时间）。"""

    def __init__(self, name: str, holder: dict[str, Any]) -> None:
        self.name = name
        self.holder = holder
        pid = holder.get("pid")
        acquired_at = holder.get("acquired_at") or "未知时间"
        host = holder.get("host") or "未知主机"
        super().__init__(
            f"gate lock {name!r} is held by pid {pid} (host {host}, acquired_at {acquired_at}); "
            "refusing to run concurrently"
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _lock_path(name: str, directory: Path | None = None) -> Path:
    base = directory if directory is not None else RUNTIME_DIR
    return base / f"{name}.lock"


def _read(path: Path) -> dict[str, Any] | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _is_stale(payload: dict[str, Any] | None, *, now: datetime | None = None) -> tuple[bool, str]:
    """陈旧判定：缺内容 / pid 不活 / 超时 ⇒ (True, 点名理由)；否则 (False, "")。"""
    if payload is None:
        return True, "lock content unreadable"
    raw_pid = payload.get("pid")
    if isinstance(raw_pid, bool) or not isinstance(raw_pid, int) or raw_pid <= 0:
        return True, f"lock pid is not a positive integer: {raw_pid!r}"
    if not pid_alive(raw_pid):
        return True, f"holder pid {raw_pid} is no longer alive"
    acquired_at = payload.get("acquired_at")
    if isinstance(acquired_at, str) and acquired_at:
        try:
            moment = datetime.fromisoformat(acquired_at)
        except ValueError:
            return True, f"lock acquired_at unparsable: {acquired_at!r}"
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        age = ((now or datetime.now(timezone.utc)) - moment).total_seconds()
        if age > STALE_AFTER_SECONDS:
            return True, (
                f"holder pid {raw_pid} lock is stale: held for {int(age)}s"
                f" (> {STALE_AFTER_SECONDS}s)"
            )
    return False, ""


class GateLock:
    """持有着的锁对象；`release()` 幂等且只删自己的锁。"""

    def __init__(self, name: str, path: Path, token: str, payload: dict[str, Any]) -> None:
        self.name = name
        self.path = path
        self.token = token
        self.payload = payload
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        current = _read(self.path)
        if current is not None and current.get("token") == self.token:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
        self._released = True

    def __enter__(self) -> "GateLock":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.release()


def _try_create(path: Path, payload: dict[str, Any]) -> bool:
    """原子发布：先写临时文件、再 `os.link` 到锁路径（目标已存在 ⇒ 输）。

    为什么不是 `O_CREAT | O_EXCL` 后直接写：写入与创建之间有一个**空文件窗口**，
    并发的输家会读到空内容、把它判成「陈旧」并抢走（实测双赢家）。`os.link`
    在 NTFS/POSIX 上都是「目标存在则失败」的原子操作，读到的永远是完整 JSON。
    """
    temp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        temp.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        try:
            os.link(temp, path)
        except (FileExistsError, PermissionError):
            # PermissionError：Windows 上目标存在时 link 的报错形态（与 POSIX 的
            # FileExistsError 不同）。两者都按「输」处理。
            if path.exists():
                return False
            raise
        return True
    except FileExistsError:
        return False
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass


def acquire(
    name: str = "gate",
    *,
    directory: Path | None = None,
    now: datetime | None = None,
) -> GateLock:
    """获取跨进程锁；忙 ⇒ 抛 `GateLockBusy`（点名持有者）。陈旧锁自动接管并点名。"""
    base = directory if directory is not None else RUNTIME_DIR
    base.mkdir(parents=True, exist_ok=True)
    path = _lock_path(name, base)
    token = uuid.uuid4().hex
    payload: dict[str, Any] = {
        "name": name,
        "pid": os.getpid(),
        "acquired_at": _now_iso() if now is None else now.isoformat(),
        "host": socket.gethostname(),
        "token": token,
    }
    if _try_create(path, payload):
        return GateLock(name, path, token, payload)
    current = _read(path)
    stale, reason = _is_stale(current, now=now)
    if stale:
        holder = current or {}
        print(
            f"gate lock {name!r} is stale ({reason}); taking it over from pid "
            f"{holder.get('pid')} (acquired_at {holder.get('acquired_at')})",
            flush=True,
        )
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        if _try_create(path, payload):
            return GateLock(name, path, token, payload)
        holder = _read(path) or {}
        raise GateLockBusy(name, holder)
    raise GateLockBusy(name, current or {})


def current_holder(name: str = "gate", *, directory: Path | None = None) -> dict[str, Any] | None:
    """当前锁的持有者载荷（无锁 / 不可解析 ⇒ None）。只读，不改锁。"""
    return _read(_lock_path(name, directory))


def main(argv: list[str] | None = None) -> int:
    """最小 CLI：`acquire` / `status`（调试用；门入口直接 import）。"""
    args = list(argv) if argv is not None else sys.argv[1:]
    name = args[1] if len(args) > 1 else "gate"
    if not args or args[0] == "status":
        current = _read(_lock_path(name))
        print(json.dumps(current or {"state": "free"}, ensure_ascii=False, indent=2))
        return 0
    if args[0] == "acquire":
        try:
            lock = acquire(name)
        except GateLockBusy as busy:
            print(str(busy), flush=True)
            return 1
        print(json.dumps(lock.payload, ensure_ascii=False))
        lock.release()
        return 0
    print("usage: gate_lock.py [status|acquire] [name]", flush=True)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
