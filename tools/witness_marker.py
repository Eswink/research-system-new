#!/usr/bin/env python3
"""见证「进行中标记」的存活判定（GOAL-20261214-124 EC-01）。

**它补哪一格**：两枚见证各自在入口里写一个 `.in-progress` 标记，判据看到标记就
`pytest.skip`（「门正在跑，见证要等跑完才写」）。但标记只写了 `pid` 与 `head`，
**从不判定那个进程还在不在**。2026-12-02 23:23 写下的 `pid 51148` 早已不在，标记
留在树里 12 天，于是 **7 条判据永久 `skip`** —— skip 在 `-q` 输出里只是一个 `s`，
被读成了「门没问题」。这正是「把读不到读成通过」的同族缺陷。

**口径**（四态，必须分得开）：

| 标记文件 | 内容 | 判定 |
| --- | --- | --- |
| 不存在 | — | `absent` ⇒ 不 skip（走正常判据路径） |
| 在场 | pid 存活 | `live` ⇒ 仍 skip（不误报为陈旧） |
| 在场 | pid 不活 / 缺 pid / 非正整数 / JSON 不可解析 | `stale` ⇒ **不** skip，并**点名** |

「点名」是打印到 stdout（`忽略陈旧见证标记：…`），因为 `skip` 的可见性只到理由行；
把陈旧当成「正在跑」会让一次真实的红被吞掉。

**平台差异**：Windows 的 `os.kill(pid, 0)` 不可用（只接受控制台事件），所以走
`tasklist /FI "PID eq <pid>" /FO CSV /NH`，按 CSV 里的 pid 字段判定；POSIX 用
`os.kill(pid, 0)`（`ProcessLookupError` ⇒ 不活，`PermissionError` ⇒ 活着但不可发信号）。
两平台都必须能跑：本地 Windows、CI Linux。

**时间戳**（GOAL-20261215-126 EC-10，收 `W-34`）：写标记的一方现在补 `started_at`
（UTC ISO，见 `marker_payload`）。它**只是元数据**：存活判定仍按 pid（旧标记没有这个
字段也照样按 pid 判 —— 向后兼容），不按时间判；把时间当成「过期」会误杀一次仍在跑的门。
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

#: 三态（`absent` / `stale` / `live`）。字符串而不是枚举：判据侧只做比较，
#: 不需要序列化；同时避免在 `tools/` 里引入域类型。
ABSENT = "absent"
STALE = "stale"
LIVE = "live"


def marker_payload(
    *,
    pid: int,
    head: str,
    now: "object | None" = None,
) -> dict[str, object]:
    """写标记的统一载荷：`pid` / `head` / `started_at`（UTC ISO）。

    `now` 只给判据注入固定时刻（产品调用不传）。**不参与存活判定**（见模块 docstring）。
    """
    from datetime import datetime, timezone

    moment = now if now is not None else datetime.now(timezone.utc)
    started_at = moment.isoformat() if hasattr(moment, "isoformat") else str(moment)
    return {"pid": pid, "head": head, "started_at": started_at}


def read_marker(path: Path) -> dict[str, Any] | None:
    """读标记；不存在或不可解析 ⇒ `None`（调用方必须把 `None` 当「没有可靠标记」）。"""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


def pid_alive(pid: int) -> bool:
    """该 pid 是否仍有一个进程。

    非正整数 ⇒ `False`（pid 0 在 POSIX 是进程组，不能当「正在跑」）。
    任何工具缺失 / 输出不可解析 ⇒ `False`：**读不到存活就不算活着**，宁可重跑门，
    也不让一条判据被一个无法证明的标记永久压住。
    """
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # 进程在，只是不归我们发信号。
        return True
    except OSError:
        return False
    return True


def _pid_alive_windows(pid: int) -> bool:
    """`tasklist /FO CSV /NH`：无匹配时输出一行 `INFO:`，匹配时是 CSV 行。

    不按文案判（`INFO:` 是本地化过的），只按 CSV 的 pid 字段判：`"name","1234",…`。
    **必须按本地代码页解码**：本机 `tasklist` 输出是 cp936，`text=True` 会按 UTF-8
    解码并在读取线程里抛 `UnicodeDecodeError`（实测），拿不到任何行。我们只读 pid 字段
    （纯数字与逗号），所以 `errors="replace"` 不会影响判定。
    """
    try:
        completed = subprocess.run(
            ("tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"),
            capture_output=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if completed.returncode != 0:
        return False
    decoded = completed.stdout.decode(_local_encoding(), "replace")
    for row in csv.reader(io.StringIO(decoded)):
        if len(row) >= 2 and row[1].strip() == str(pid):
            return True
    return False


def _local_encoding() -> str:
    import locale

    return locale.getpreferredencoding(False) or "utf-8"


def marker_state(path: Path) -> tuple[str, str]:
    """返回 `(state, reason)`；`reason` 只在 `stale` 时非空，供判据点名。"""
    parsed = read_marker(path)
    if parsed is None:
        if not path.is_file():
            return ABSENT, ""
        return STALE, f"标记不可解析：{path}"
    raw_pid = parsed.get("pid")
    if raw_pid is None:
        return STALE, f"标记缺 pid 字段：{path}"
    if isinstance(raw_pid, bool) or not isinstance(raw_pid, int):
        if isinstance(raw_pid, str) and re.fullmatch(r"\d+", raw_pid.strip()):
            raw_pid = int(raw_pid.strip())
        else:
            return STALE, f"标记的 pid 不是正整数：{raw_pid!r}"
    if raw_pid <= 0:
        return STALE, f"标记的 pid 不是正整数：{raw_pid!r}"
    if not pid_alive(raw_pid):
        return STALE, f"标记的 pid {raw_pid} 已不在"
    return LIVE, ""


def is_stale(path: Path) -> tuple[bool, str]:
    """`marker_state` 的布尔视图：**标记缺失也算陈旧**（没有可靠标记）。

    判据侧要用「在场但陈旧」来打印点名，所以它通常直接调 `marker_state`；
    本函数是给「只想问能不能信任这个标记」的调用方。
    """
    state, reason = marker_state(path)
    if state == LIVE:
        return False, ""
    return True, reason or f"标记不存在：{path}"
