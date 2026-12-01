"""执行工作区里的日志文件读写（GOAL-20261201-120 EC-02 的**宿主写回**加固）。

**它补哪一格**：`code.execute` 让模型能在容器里执行任意命令，而容器**可写**挂载的正是
会话工作区。容器因此可以在工作区里造一个 `stdout.log` **符号链接**指向容器内路径
（例如 `/etc/passwd`）；在执行结束、后端把 stdout 写回工作区时，`write_bytes` 会**跟随**
这个链接，把内容写到**宿主**的同名路径上 —— 一条从模型输入到宿主文件写的通路。

两条纪律：

- **写**：先写同目录的临时文件，再 `replace` **目录项** —— 被替换的是链接本身，链接
  目标永远不被跟随（POSIX rename 与 Windows MoveFileEx 都替换目录项）。
- **读**：读到符号链接直接点名拒绝（不跟随）。读取面只应当看到后端自己写下的普通文件。

纯文件系统操作，不读环境、不判策略；调用方决定失败如何收敛。
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from packages.application.ports.errors import InvalidInputError


def write_log_atomically(workspace: Path | str, name: str, data: bytes) -> Path:
    """把日志写成工作区里一个**普通文件**（替换目录项，不跟随符号链接）。"""
    target = Path(workspace) / name
    staged = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    staged.write_bytes(data)
    staged.replace(target)
    return target


def read_log_bytes(workspace: Path | str, name: str) -> bytes:
    """读日志字节；符号链接 **点名拒绝**（不把宿主文件带进证据链）。"""
    target = Path(workspace) / name
    if target.is_symlink():
        raise InvalidInputError(
            f"{name} is a symlink; refusing to follow it out of the execution workspace"
        )
    if not target.is_file():
        return b""
    return target.read_bytes()


__all__ = ["read_log_bytes", "write_log_atomically"]
