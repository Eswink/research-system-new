"""GOAL-120 EC-02：执行日志的**宿主写回**加固（写替目录项、读拒符号链接）。

**威胁形态**：容器可写挂载会话工作区 ⇒ 它可以先造 `stdout.log` 符号链接指向容器内路径
（如 `/etc/passwd`）；若后端在容器结束后对 `workspace/stdout.log` 直接 `write_bytes`，
就会把内容写到**宿主**同名目标上（模型输入 → 宿主文件写）。

判据两条：

1. `write_log_atomically` **从不**对最终路径调用 `write_bytes`（只写临时文件再替换目录项）
   —— 这是跨平台可判的机制事实；平台允许时再端到端验证链接目标未被改写。
2. `read_log_bytes` 遇到符号链接**点名拒绝**（不把宿主文件带进证据链）。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from packages.application.experiments.log_files import read_log_bytes, write_log_atomically
from packages.application.ports.errors import InvalidInputError


def test_the_writer_never_writes_through_the_final_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """机制事实：`write_bytes` 只落在临时文件上，最终路径只经 `replace` 出现。"""
    target = tmp_path / "stdout.log"
    target.write_text("OLD", encoding="utf-8")
    written: list[str] = []
    original = Path.write_bytes

    def _record(self: Path, data: bytes) -> int:
        written.append(self.name)
        return original(self, data)

    monkeypatch.setattr(Path, "write_bytes", _record)
    write_log_atomically(tmp_path, "stdout.log", b"NEW")
    assert written, "写入必须发生"
    assert all(name.startswith(".stdout.log.") for name in written), written
    assert "stdout.log" not in written, "最终路径被直接写入 ⇒ 符号链接会被跟随"
    assert target.read_bytes() == b"NEW"


def test_the_writer_replaces_a_symlink_instead_of_following_it(tmp_path: Path) -> None:
    """端到端（平台允许 symlink 时）：链接目标不被改写，工作区里是普通文件。"""
    secret = tmp_path / "host-secret.txt"
    secret.write_text("HOST-SECRET", encoding="utf-8")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    link = workspace / "stdout.log"
    try:
        link.symlink_to(secret)
    except OSError:
        # 平台不许可创建 symlink：上一条机制判据已经覆盖同一性质（不写最终路径）。
        return
    write_log_atomically(workspace, "stdout.log", b"SAFE\n")
    assert secret.read_text(encoding="utf-8") == "HOST-SECRET"
    assert not link.is_symlink()
    assert link.read_bytes() == b"SAFE\n"


def test_the_reader_refuses_a_symlink_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = tmp_path / "host-secret.txt"
    secret.write_text("HOST-SECRET", encoding="utf-8")
    link = tmp_path / "stdout.log"
    try:
        link.symlink_to(secret)
    except OSError:
        monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "stdout.log")
    with pytest.raises(InvalidInputError, match="symlink"):
        read_log_bytes(tmp_path, "stdout.log")
