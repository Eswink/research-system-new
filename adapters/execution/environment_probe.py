"""宿主环境探测的**adapter 读口**（GOAL-20261220-131 EC-04）。

**它补哪一格**：此前只有 worker 侧 GPU probe（`gpu_probe.py`）与模型端点连通探测
（`preflight_support.py`）；无宿主内存 / 磁盘 / CPU / GPU 显存 / 外网可达性读数。
本模块用**已有标准库**（`os` / `shutil` / `sys` / `socket` / `subprocess` / `ctypes`）
做一次只读快照 —— 不增依赖、不写盘、不读凭据：

- 内存总量 / 可用：Windows 走 `GlobalMemoryStatusEx`，Linux 走 `/proc/meminfo`
  （缺项 ⇒ `None` 带理由，不编造）；
- 磁盘总量 / 可用：`shutil.disk_usage(path)`（真实读数）；
- CPU 核数：`os.cpu_count()`；
- GPU 型号 / 显存：`nvidia-smi --query-gpu=name,memory.total`（可得才报；不可得 ⇒
  `status=NOT_APPLICABLE` + 理由，不编造）；
- 外网 / 镜像可达性：对声明主机集合做 TCP 443 连接探测（`socket.create_connection`），
  每台主机 `reachable: true/false` + 理由（超时 / 拒绝 / 解析失败）。
"""

from __future__ import annotations

import os
import platform
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable, Iterable
from typing import Any

#: GPU 探测状态闭集（与 EC-04 的反证措辞同源）。
GPU_PRESENT = "PRESENT"
GPU_NOT_APPLICABLE = "NOT_APPLICABLE"

#: 默认探测超时（秒）。
DEFAULT_CONNECT_TIMEOUT = 2.0
#: GPU 探测命令超时（秒）。
GPU_COMMAND_TIMEOUT = 5.0


def _windows_memory() -> tuple[int | None, int | None]:
    """Windows `GlobalMemoryStatusEx`（stdlib ctypes；失败 ⇒ `(None, None)`）。"""
    try:
        import ctypes

        class _MemoryStatusEx(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None, None
        return int(status.ullTotalPhys), int(status.ullAvailPhys)
    except Exception:  # noqa: BLE001 - 读不到 ⇒ 缺项，不编造
        return None, None


def _linux_memory() -> tuple[int | None, int | None]:
    """Linux `/proc/meminfo` 的 MemTotal / MemAvailable（kB → bytes）。"""
    try:
        text = open("/proc/meminfo", encoding="utf-8").read()  # noqa: SIM115
    except OSError:
        return None, None
    total = available = None
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if not parts:
            continue
        try:
            value = int(parts[0]) * 1024
        except ValueError:
            continue
        if key == "MemTotal":
            total = value
        elif key == "MemAvailable":
            available = value
    return total, available


def read_memory_bytes() -> tuple[int | None, int | None]:
    """内存总量 / 可用（bytes）；读不到 ⇒ `(None, None)`（不编造）。"""
    if sys.platform.startswith("win"):
        return _windows_memory()
    return _linux_memory()


def read_disk_bytes(path: str | None = None) -> tuple[int | None, int | None]:
    """磁盘总量 / 可用（bytes）；`shutil.disk_usage` 读不到 ⇒ `(None, None)`。"""
    try:
        usage = shutil.disk_usage(path or os.getcwd())
        return int(usage.total), int(usage.free)
    except OSError:
        return None, None


def probe_gpu() -> dict[str, Any]:
    """GPU 型号 / 显存：`nvidia-smi` 可得才报；不可得 ⇒ `NOT_APPLICABLE` 带理由。"""
    executable = shutil.which("nvidia-smi")
    if executable is None:
        return {
            "status": GPU_NOT_APPLICABLE,
            "reason": "nvidia-smi is not on PATH (no NVIDIA driver / no GPU)",
            "model": None,
            "memory_total_bytes": None,
        }
    try:
        completed = subprocess.run(
            [
                executable,
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=GPU_COMMAND_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return {
            "status": GPU_NOT_APPLICABLE,
            "reason": f"nvidia-smi failed: {type(error).__name__}",
            "model": None,
            "memory_total_bytes": None,
        }
    if completed.returncode != 0:
        return {
            "status": GPU_NOT_APPLICABLE,
            "reason": f"nvidia-smi exited {completed.returncode}",
            "model": None,
            "memory_total_bytes": None,
        }
    rows = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if not rows:
        return {
            "status": GPU_NOT_APPLICABLE,
            "reason": "nvidia-smi listed no GPU",
            "model": None,
            "memory_total_bytes": None,
        }
    model, _, memory = rows[0].partition(",")
    memory_mib: int | None = None
    try:
        memory_mib = int(memory.strip())
    except ValueError:
        memory_mib = None
    return {
        "status": GPU_PRESENT,
        "reason": None,
        "model": model.strip() or None,
        "memory_total_bytes": memory_mib * 1024 * 1024 if memory_mib is not None else None,
    }


def probe_hosts(
    hosts: Iterable[str],
    *,
    timeout: float = DEFAULT_CONNECT_TIMEOUT,
    connect: Callable[[str, int, float], tuple[bool, str | None]] | None = None,
) -> list[dict[str, Any]]:
    """对声明主机集合做 TCP 443 可达性探测（每台主机 `reachable` + 理由）。"""
    connector = connect or _tcp_connect
    results: list[dict[str, Any]] = []
    for host in hosts:
        name = str(host).strip()
        if not name:
            continue
        reachable, reason = connector(name, 443, timeout)
        results.append({"host": name, "reachable": bool(reachable), "reason": reason})
    return results


def _tcp_connect(host: str, port: int, timeout: float) -> tuple[bool, str | None]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, None
    except socket.gaierror as error:
        return False, f"DNS resolution failed: {error}"
    except (TimeoutError, OSError) as error:
        return False, f"{type(error).__name__}: {error}"


def read_environment(
    *,
    hosts: Iterable[str] = (),
    disk_path: str | None = None,
    timeout: float = DEFAULT_CONNECT_TIMEOUT,
    connect: Callable[[str, int, float], tuple[bool, str | None]] | None = None,
) -> dict[str, Any]:
    """一次性宿主快照（真实读数；缺失项带理由，不写死、不编造）。"""
    memory_total, memory_available = read_memory_bytes()
    disk_total, disk_available = read_disk_bytes(disk_path)
    return {
        "host": {
            "platform": platform.system(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "memory_total_bytes": memory_total,
            "memory_available_bytes": memory_available,
            "disk_total_bytes": disk_total,
            "disk_available_bytes": disk_available,
        },
        "gpu": probe_gpu(),
        "network": probe_hosts(hosts, timeout=timeout, connect=connect),
    }


__all__ = [
    "DEFAULT_CONNECT_TIMEOUT",
    "GPU_NOT_APPLICABLE",
    "GPU_PRESENT",
    "probe_gpu",
    "probe_hosts",
    "read_disk_bytes",
    "read_environment",
    "read_memory_bytes",
]
