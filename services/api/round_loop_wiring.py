"""配置面：`examples/config/round_loops.yaml` 加载（GOAL-20261215-127 EC-04）。

**它补哪一格**：`RoundLoop` 是装配声明（`OrchestrationDependencies.round_loops`），但
两个产品组合根都不注入（`deps.round_loops = ()`）⇒ 多轮循环只在测试里存在。本模块让
「哪条协议按几轮、按哪个判据」成为**配置文件里的声明**，两个组合根同链读取并注入。

**为什么按 `protocol_id` 过滤**：循环覆盖 `phases`，若不分协议地塞进组合根，任何协议
都会被套上同一循环。声明里带 `protocol_id`，由 `loops_for_protocol` 只挑出本协议那
几条（`protocol_id is None` 的条目视为通用——缺省不写协议即适用全部，但本配置不放）。

**如实边界**：只做「读文件 → RoundLoop 元组」；合法性（`max_rounds >= 2` / 判据词表）
由 `RoundLoop.__post_init__` 判定、编译期共存守卫由 `validate_back_edges` 判定，本模块
不复制规则。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from packages.application.run_orchestration.round_loop import RoundLoop

#: 出厂配置文件（仓库相对路径）。
ROUND_LOOPS_PATH = "examples/config/round_loops.yaml"

#: 允许的条目键（闭集；未知键点名拒绝，不静默忽略）。
_ALLOWED_KEYS = frozenset({
    "protocol_id",
    "phases",
    "max_rounds",
    "stop_when",
    "ids_path",
    "calls_by_round",
})


def _max_rounds(name: str, raw: object) -> int:
    """`max_rounds` 必须是整数（缺 / 非整数点名拒绝，不静默取默认）。"""
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"{ROUND_LOOPS_PATH}: round_loop {name} is missing integer max_rounds")
    return raw


def _entry_loop(name: str, body: Mapping[str, Any]) -> RoundLoop:
    unknown = sorted(set(body) - _ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"{ROUND_LOOPS_PATH}: round_loop {name} has unknown key(s): {unknown}")
    phases = tuple(str(item) for item in (body.get("phases") or ()))
    protocol_id = body.get("protocol_id")
    return RoundLoop(
        phases=phases,
        max_rounds=_max_rounds(name, body.get("max_rounds")),
        stop_when=str(body.get("stop_when", "converged_no_new_ids")),
        ids_path=str(body.get("ids_path", "ids")),
        calls_by_round=tuple(
            tuple(tuple(item) for item in (entry or ()))
            for entry in (body.get("calls_by_round") or ())
        ),
        protocol_id=None if protocol_id is None else str(protocol_id),
    )


def configured_round_loops(path: str = ROUND_LOOPS_PATH) -> tuple[RoundLoop, ...]:
    """读配置文件 → `RoundLoop` 元组（缺文件 ⇒ 空元组：既有单遍语义逐字不变）。"""
    from adapters.contracts.base import load_yaml

    if not Path(path).is_file():
        return ()
    raw = load_yaml(path) or {}
    section = raw.get("round_loops") if isinstance(raw, Mapping) else None
    if not section:
        return ()
    if not isinstance(section, Mapping):
        raise ValueError(f"{path}: `round_loops` must be a mapping of name -> declaration")
    return tuple(_entry_loop(str(name), dict(body)) for name, body in section.items())


def loops_for_protocol(loops: Sequence[RoundLoop], protocol_id: str) -> tuple[RoundLoop, ...]:
    """只保留**本协议**适用的循环（`protocol_id is None` ⇒ 通用，原样保留）。"""
    return tuple(
        loop for loop in loops if loop.protocol_id is None or loop.protocol_id == protocol_id
    )


__all__ = ["ROUND_LOOPS_PATH", "configured_round_loops", "loops_for_protocol"]
