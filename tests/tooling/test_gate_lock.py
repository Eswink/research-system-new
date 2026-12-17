"""GOAL-20261217-128 EC-04：跨进程门锁的四臂判据（抢锁 / 死 pid 接管 / 释放 / 只读不取锁）。

锁文件落 `.cursor/runtime/<name>.lock`（已被该目录 `.gitignore` 的 `*` 忽略）。判据全部
按真行为取证：真实子进程争抢、真实退出进程的 pid、真实入口脚本的 `--verify-only`。

**四臂**（每条都可单独执行）：

1. 两进程同时抢锁只有一个赢家，输家拒绝消息**点名**持有者 pid 与获取时间；
2. 死 pid 的陈旧锁可接管且**点名**陈旧理由；
3. 正常释放幂等且可再取；
4. 两见证入口的 `--verify-only` 不取锁（锁被本进程持有时照常返回）。

**为什么临时目录**：m0 见证跑 `tests/tooling` 时，外层见证进程可能正持有真实的
`.cursor/runtime/gate.lock` ⇒ 判据必须把锁目录指到 `tmp_path`（经 `gate_lock.RUNTIME_DIR`
注入），否则它会被自己拦住。真实入口脚本同样在子进程里把该模块变量指向临时目录。
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
GATE_LOCK = ROOT / "tools" / "gate_lock.py"
M0_WITNESS = ROOT / "tools" / "run_m0_with_witness.py"
RECORD_WITNESS = ROOT / "tools" / "run_record_witness.py"


def _tool() -> Any:
    name = "gate_lock_under_test"
    module = sys.modules.get(name)
    if module is not None:
        return module
    spec = importlib.util.spec_from_file_location(name, GATE_LOCK)
    assert spec is not None and spec.loader is not None, f"无法加载 {GATE_LOCK}"
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def _dead_pid() -> int:
    process = subprocess.Popen((sys.executable, "-c", "pass"))
    process.wait(timeout=30)
    dead = process.pid
    assert not _tool().pid_alive(dead), f"刚退出的 pid {dead} 仍被判存活 ⇒ 前提不成立"
    return dead


_CONTENDER = """
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import gate_lock
gate_lock.RUNTIME_DIR = Path(sys.argv[2])
gate_file = os.environ.get("GO_FILE")
if gate_file:
    while not Path(gate_file).exists():
        time.sleep(0.01)
try:
    lock = gate_lock.acquire("gate")
except gate_lock.GateLockBusy as busy:
    print(json.dumps({"winner": False, "message": str(busy)}))
    raise SystemExit(3)
print(json.dumps({"winner": True, "pid": lock.payload["pid"]}))
time.sleep(float(sys.argv[3]))
lock.release()
"""


def test_arm_one_winner_among_two_contending_processes(tmp_path: Path) -> None:
    """① 两进程同时抢锁：一个赢家；输家非零退出且点名持有者 pid。

    `GO_FILE` 闸门让两进程**真正同时**起跑（相继启动时前者可能已释放 ⇒ 两赢家
    假红）；赢家被要求**立即**进入 2 秒持锁循环（Windows 的 `O_EXCL` 在删除后有一
    小段未落盘窗口，轮询式「先看再删再建」可能双赢 —— 第一版实测）。
    """
    gate = tmp_path / "go"
    env = {**os.environ, "GO_FILE": str(gate)}
    procs = [
        subprocess.Popen(
            (sys.executable, "-B", "-c", _CONTENDER, str(ROOT / "tools"), str(tmp_path), "3.0"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        for _ in range(2)
    ]
    time.sleep(0.5)
    gate.write_text("go", encoding="utf-8")
    outs = [proc.communicate(timeout=60) for proc in procs]
    results = [json.loads(out[0].strip().splitlines()[-1]) for out in outs]
    winners = [item for item in results if item["winner"]]
    losers = [item for item in results if not item["winner"]]
    assert len(winners) == 1 and len(losers) == 1, results
    assert str(winners[0]["pid"]) in losers[0]["message"], losers[0]["message"]
    assert "acquired_at" in losers[0]["message"], losers[0]["message"]
    assert sorted(proc.returncode for proc in procs) == [0, 3], [proc.returncode for proc in procs]
    assert not (tmp_path / "gate.lock").exists(), "赢家释放后锁文件应清理"


def test_arm_dead_pid_stale_lock_is_taken_over_and_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """② 死 pid 的陈旧锁 ⇒ 自动接管，并点名陈旧理由（pid 已不在）。"""
    dead = _dead_pid()
    lock_path = tmp_path / "gate.lock"
    lock_path.write_text(
        json.dumps({"name": "gate", "pid": dead, "acquired_at": "2026-12-17T00:00:00+00:00"}),
        encoding="utf-8",
    )
    lock = _tool().acquire("gate", directory=tmp_path)
    try:
        captured = capsys.readouterr().out
        assert "stale" in captured, captured
        assert str(dead) in captured, captured
        assert lock.payload["pid"] == os.getpid()
        assert json.loads(lock_path.read_text(encoding="utf-8"))["pid"] == os.getpid()
    finally:
        lock.release()


def test_arm_release_is_idempotent_and_allows_reacquire(tmp_path: Path) -> None:
    """③ 正常释放幂等；释放后可再次获取。"""
    first = _tool().acquire("gate", directory=tmp_path)
    first.release()
    first.release()
    assert not (tmp_path / "gate.lock").exists()
    second = _tool().acquire("gate", directory=tmp_path)
    second.release()
    assert not (tmp_path / "gate.lock").exists()


def test_arm_busy_lock_names_holder_and_refuses(tmp_path: Path) -> None:
    """反证：本进程持锁时再抢 ⇒ `GateLockBusy` 点名持有者 pid 与获取时间。"""
    holder = _tool().acquire("gate", directory=tmp_path)
    try:
        with pytest.raises(_tool().GateLockBusy) as excinfo:
            _tool().acquire("gate", directory=tmp_path)
        message = str(excinfo.value)
        assert str(os.getpid()) in message, message
        assert "acquired_at" in message, message
    finally:
        holder.release()


def _run_with_tmp_runtime(
    script: Path, tmp: Path, extra: tuple[str, ...]
) -> subprocess.CompletedProcess[str]:
    """子进程里把 `gate_lock.RUNTIME_DIR` 指到临时目录后调用入口 `main`。"""
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, {str(ROOT / 'tools')!r})\n"
        "import gate_lock\n"
        f"gate_lock.RUNTIME_DIR = Path({str(tmp)!r})\n"
        f"import importlib.util\n"
        f"spec = importlib.util.spec_from_file_location('entry_under_test', {str(script)!r})\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        f"raise SystemExit(mod.main({list(extra)!r}))\n"
    )
    return subprocess.run(
        (sys.executable, "-B", "-c", code),
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_tool_entries_share_the_real_runtime_lock_directory() -> None:
    """⑦ 两见证入口的取锁**落点**是真实 `.cursor/runtime/gate.lock`（不是各自的私有文件）。

    判法：锁被本进程持有（直接写真实锁目录）时，两个入口的非只读分支都必须拒绝并
    点名本进程 pid。`--verify-only` 那一臂由 ④ 在临时目录上判（真实见证运行中也会走）。
    外层见证进程（m0 / 记录见证）运行时它自己就持有真实锁 ⇒ 本臂**点名跳过**，
    由独立运行时取证（`RESEARCHOS_GATE_LOCK_FROM_WITNESS` 不参与判定）。
    """
    tool = _tool()
    real_dir = ROOT / ".cursor" / "runtime"
    existing = tool.current_holder("gate", directory=real_dir)
    if (
        existing is not None
        and existing.get("pid") != os.getpid()
        and tool.pid_alive(int(existing.get("pid") or 0))
    ):
        pytest.skip(
            f"outer gate witness pid {existing.get('pid')} holds the real lock; "
            "this arm is covered when the suite runs standalone"
        )
    holder = tool.acquire("gate", directory=real_dir)
    try:
        for script in (M0_WITNESS, RECORD_WITNESS):
            completed = _run_with_tmp_runtime(script, real_dir, ())
            combined = (completed.stdout or "") + (completed.stderr or "")
            assert completed.returncode == 3, (script.name, combined[-800:])
            assert "refused" in combined and str(os.getpid()) in combined, combined[-800:]
    finally:
        holder.release()


@pytest.mark.parametrize("script", [M0_WITNESS, RECORD_WITNESS], ids=["m0", "record"])
def test_arm_verify_only_does_not_take_the_lock(script: Path, tmp_path: Path) -> None:
    """④ `--verify-only` 不取锁：锁被本测试进程持有时照常运行（不报 refused/exit 3）。"""
    holder = _tool().acquire("gate", directory=tmp_path)
    try:
        completed = _run_with_tmp_runtime(script, tmp_path, ("--verify-only",))
    finally:
        holder.release()
    combined = (completed.stdout or "") + (completed.stderr or "")
    assert "refused" not in combined, combined[-800:]
    assert completed.returncode != 3, combined[-800:]


@pytest.mark.parametrize("script", [M0_WITNESS, RECORD_WITNESS], ids=["m0", "record"])
def test_the_non_read_only_entries_refuse_when_the_lock_is_held(
    script: Path, tmp_path: Path
) -> None:
    """反证：非只读入口在锁被持有时**立即拒绝**（退出 3、点名持有者 pid）。"""
    holder = _tool().acquire("gate", directory=tmp_path)
    try:
        completed = _run_with_tmp_runtime(script, tmp_path, ())
    finally:
        holder.release()
    combined = (completed.stdout or "") + (completed.stderr or "")
    assert completed.returncode == 3, combined[-800:]
    assert "refused" in combined and str(os.getpid()) in combined, combined[-800:]
