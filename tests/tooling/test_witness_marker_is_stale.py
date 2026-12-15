"""见证标记的存活判定必须**四臂都成立**（GOAL-20261214-124 EC-01）。

**它补哪一格**：`M0-WITNESS.in-progress` 写着 `{"pid": 51148, "head": "e8f62d41…"}`
（2026-12-02 23:23），那个进程早已不在，但两处判据只判**文件在不在** ⇒ 7 条判据永久
`skip`。skip 在 `-q` 里只是一个 `s`，被读成了「门没问题」。本判据钉住共用判定
`tools/witness_marker.py` 的三种状态，并**按真行为**取证（临时目录写真标记、跑判据）。

**四臂（每条都要能单独执行，不得靠另一条盖住）**：

| 臂 | 标记 | 期望 |
| --- | --- | --- |
| ① 活 pid | `{pid: os.getpid()}`（就是本进程，必然活） | `live` ⇒ 调用方仍 skip |
| ② 死 pid | `{pid: <刚退出进程的 pid>}` | `stale` ⇒ **不** skip 且点名 |
| ③ 缺失 | 无文件 | `absent` ⇒ 正常判据路径（不 skip） |
| ④ 缺字段/不可解析 | `{"head": …}` / 非 JSON | `stale` ⇒ 按陈旧（**不能因解析失败就 skip**） |

**为什么死 pid 不用写死常数**：写死 `999999` 在某些平台可能恰好是合法 pid（Windows
的 pid 是 4 的倍数，回绕后可能命中）。所以现场起一个 `sys.executable -c pass` 子进程、
等它退出，用它真实的 pid —— 那才是「刚刚不在的进程」。

**交叉守卫**：两个判据文件都必须真实调用 `witness_marker.marker_state`（AST 判据，
不靠文本包含）；否则共用判定被绕开而本判据仍绿。
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
MARKER_TOOL = ROOT / "tools" / "witness_marker.py"
M0_TEST = ROOT / "tests" / "tooling" / "test_m0_witness_matches_the_tree.py"
RECORD_TEST = ROOT / "tests" / "tooling" / "test_record_witness_matches_the_tree.py"


def _tool() -> Any:
    """按路径加载（`tools/` 没有 `__init__.py`；先写 `sys.modules` 再 `exec_module`）。"""
    name = "witness_marker"
    module = sys.modules.get(name)
    if module is not None:
        return module
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, MARKER_TOOL)
    assert spec is not None and spec.loader is not None, f"无法加载 {MARKER_TOOL}"
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def _write(path: Path, payload: object) -> None:
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")


def _dead_pid() -> int:
    """现场起一个短命进程，等它退出 —— 它的 pid 才是「千真万确已不在」。

    **不写死常数**：`999999` 这类值在 Windows 上可能恰好是合法 pid（pid 是 4 的倍数，
    回绕后可能命中），那会让「死 pid 臂」假绿。等进程真的退出再取它的 pid。
    """
    process = subprocess.Popen((sys.executable, "-c", "import time; time.sleep(0)"))
    process.wait(timeout=30)
    dead = process.pid
    assert not _tool().pid_alive(dead), f"刚退出的 pid {dead} 仍被判为存活 ⇒ 用例前提不成立"
    return dead


def test_arm_live_pid_is_still_in_progress(tmp_path: Path) -> None:
    """① 活 pid（本进程）⇒ `live`：不得误报为陈旧（误报会让门跑期间的 skip 失效）。"""
    marker = tmp_path / "M0-WITNESS.in-progress"
    _write(marker, {"pid": os.getpid(), "head": "0" * 40})
    state, reason = _tool().marker_state(marker)
    assert state == "live", f"本进程 pid 应判活，实际 {state!r}（{reason}）"
    assert reason == "", "活标记不得给陈旧理由"
    assert _tool().is_stale(marker) == (False, "")


def test_arm_dead_pid_is_stale_and_named(tmp_path: Path) -> None:
    """② 死 pid ⇒ `stale` 且理由**点名**该 pid（不静默 skip）。"""
    pid = _dead_pid()
    marker = tmp_path / "M0-WITNESS.in-progress"
    _write(marker, {"pid": pid, "head": "0" * 40})
    state, reason = _tool().marker_state(marker)
    assert state == "stale", f"已退出的 pid {pid} 应判陈旧，实际 {state!r}"
    assert str(pid) in reason, f"陈旧理由必须点名 pid {pid}：{reason!r}"
    stale, fallback = _tool().is_stale(marker)
    assert stale is True and str(pid) in fallback


def test_arm_absent_marker_is_not_stale(tmp_path: Path) -> None:
    """③ 标记缺失 ⇒ `absent`（不 skip，走正常判据路径）。"""
    marker = tmp_path / "M0-WITNESS.in-progress"
    assert _tool().marker_state(marker) == ("absent", "")
    assert _tool().read_marker(marker) is None


@pytest.mark.parametrize(
    "payload",
    [
        {"head": "0" * 40},  # 缺 pid
        {"pid": 0, "head": "0" * 40},  # 非正整数
        {"pid": -7, "head": "0" * 40},  # 非正整数
        {"pid": True, "head": "0" * 40},  # bool 不是 pid
        {"pid": "abc", "head": "0" * 40},  # 不可解析成 pid
        "not-json{",  # 整个文件不可解析
        "[]",  # JSON 但是数组，不是对象
    ],
)
def test_arm_missing_or_unparsable_fields_are_stale(tmp_path: Path, payload: object) -> None:
    """④ 缺字段 / 不可解析 ⇒ `stale`：**不能因解析失败就 skip**。"""
    marker = tmp_path / "M0-WITNESS.in-progress"
    _write(marker, payload)
    state, reason = _tool().marker_state(marker)
    assert state == "stale", f"{payload!r} 应按陈旧处理，实际 {state!r}"
    assert reason, "陈旧必须给出点名理由"


def test_numeric_string_pid_is_accepted_when_alive(tmp_path: Path) -> None:
    """边界：`"pid": "<本进程>"`（字符串数字）唯一可接受的宽容形态 ⇒ 仍 `live`。"""
    marker = tmp_path / "M0-WITNESS.in-progress"
    _write(marker, {"pid": str(os.getpid()), "head": "0" * 40})
    assert _tool().marker_state(marker)[0] == "live"


def _called_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }


@pytest.mark.parametrize("target", [M0_TEST, RECORD_TEST], ids=["m0", "record"])
def test_both_criteria_really_call_the_shared_judge(target: Path) -> None:
    """交叉守卫：两处判据必须真实调用 `witness_marker.marker_state`（AST，不靠文本包含）。"""
    assert "marker_state" in _called_names(target), (
        f"{target.name} 没有调用共用判定 `marker_state` ⇒ 死 pid 标记仍会永久 skip"
    )
    source = target.read_text(encoding="utf-8")
    assert 'state == "stale"' in source, f"{target.name} 没有陈旧分支（必须点名并走正常路径）"
    assert 'state == "live"' in source, f"{target.name} 没有存活分支（活 pid 必须仍可 skip）"


def test_a_new_marker_carries_started_at_and_judges_by_pid(tmp_path: Path) -> None:
    """GOAL-20261215-126 EC-10：新标记补 `started_at`；存活判定仍只看 pid。"""
    marker = tmp_path / "M0-WITNESS.in-progress"
    payload = _tool().marker_payload(pid=os.getpid(), head="0" * 40)
    assert payload["pid"] == os.getpid()
    assert isinstance(payload.get("started_at"), str) and payload["started_at"]
    _write(marker, payload)
    assert _tool().marker_state(marker) == ("live", "")

    # 旧标记没有时间戳 ⇒ 仍按 pid 判（向后兼容）。
    legacy = tmp_path / "legacy.in-progress"
    _write(legacy, {"pid": os.getpid(), "head": "0" * 40})
    assert _tool().marker_state(legacy) == ("live", "")

    # 死 pid + 有 started_at ⇒ 仍 stale（时间戳不掩盖死进程）。
    dead = _dead_pid()
    stale_marker = tmp_path / "stale.in-progress"
    _write(stale_marker, _tool().marker_payload(pid=dead, head="0" * 40))
    state, reason = _tool().marker_state(stale_marker)
    assert state == "stale" and str(dead) in reason


def test_both_witness_entrypoints_write_the_started_at_payload() -> None:
    """两枚见证入口都经 `marker_payload` 写标记（不是手写 `{pid, head}`）。"""
    for relative in ("tools/run_m0_with_witness.py", "tools/run_record_witness.py"):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "from witness_marker import marker_payload" in source, relative
        assert "marker_payload(pid=os.getpid()" in source, relative
        assert '{"pid": os.getpid(), "head"' not in source, relative
