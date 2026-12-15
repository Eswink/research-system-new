"""调度器的 canonical 写盘重试队列（GOAL-20261215-126 EC-05；自 `scheduler.py` 拆出）。

**为什么单列**：`services/api/scheduler.py` 卡在 450 行硬上限；「写失败先就地重试、
仍失败进队列、下一轮再写」是独立的一段策略，收在这里保持 `RetryDispatchScheduler`
本身可读。它保证的是：补偿落盘失败**不会**留下「RUNNING 且无人续跑」的悬空态。
"""

from __future__ import annotations

from typing import Any

DEFAULT_SAVE_ATTEMPTS = 2


def save_error(
    store: Any, run: Any, *, attempts: int = DEFAULT_SAVE_ATTEMPTS
) -> BaseException | None:
    """就地重试写 canonical；成功返回 `None`，重试用尽返回**最后一次**写异常。"""
    last: BaseException | None = None
    for _ in range(attempts):
        try:
            store.save_run(run)
        except Exception as exc:  # noqa: BLE001 - 存储抖动：重试一次，之后进队列
            last = exc
            continue
        return None
    return last


def save_or_queue(store: Any, pending: dict[str, Any], run: Any) -> BaseException | None:
    """写 canonical：成功返回 `None`；失败 ⇒ 记进 `pending` 并返回这次写失败。"""
    error = save_error(store, run)
    if error is not None:
        pending[run.id.value] = run
    return error


def retry_pending(store: Any, pending: dict[str, Any]) -> None:
    """重试上一轮没写成功的 canonical 版本（存储恢复后自动抹平）。"""
    for run_id, run in list(pending.items()):
        if save_error(store, run) is not None:
            continue
        pending.pop(run_id, None)


__all__ = ["DEFAULT_SAVE_ATTEMPTS", "retry_pending", "save_error", "save_or_queue"]
