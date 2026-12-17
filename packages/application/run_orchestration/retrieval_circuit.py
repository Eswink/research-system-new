"""每 run 每 provider 的检索熔断状态（GOAL-20261217-128 EC-06）。

**它补哪一格**：检索降级（`RETRIEVAL_FALLBACK` / `RETRIEVAL_UNAVAILABLE`）已在运行链
落地，但同一 run 内每次调用仍会先请求那个已知超时的主源（每次付一次超时代价）。
本模块复用 `packages/domain/circuit_breaker.py` 的纯状态机，给每个 `(run_id, provider_id)`
一对独立状态：连续瞬时失败达阈值 ⇒ `OPEN` ⇒ 本 run 内该 provider 的后续调用**零请求**
直接跳过（并记录可读标注）；成功一次即重置为 `CLOSED`。

**口径**：

- 状态按 `(run_id, provider_id)` 分键 ⇒ 同一进程里不同 run 互不影响（「每 run」语义）；
- 只在调用方**声明** `RunChainCall.circuit_failure_threshold` 时启用（缺省 `None` ⇒
  调用路径逐字不变，见 `phase_call_execution.execute_one`）；
- 状态迁移只用 domain 的 `apply_failure` / `apply_success`；本模块不新写规则；
- `OPEN` 在本 run 内保持（不 tick 半开）：run 结束即失去意义，跨 run 不继承；
- 状态可读：`state_for` / `snapshot` 返回当前状态，调用方把跳过事实写进 `annotations`。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from packages.domain.circuit_breaker import (
    CircuitBreakerConfig,
    CircuitBreakerState,
    apply_failure,
    apply_success,
    initial_state,
)


@dataclass
class RetrievalCircuitState:
    """每 `(run_id, provider_id)` 一个熔断状态（可变容器；frozen deps 里持引用）。"""

    _states: dict[tuple[str, str], CircuitBreakerState] = field(default_factory=dict)

    def is_open(self, run_id: str, provider_id: str) -> bool:
        state = self._states.get((run_id, provider_id))
        return state is not None and state.is_open

    def record_failure(self, run_id: str, provider_id: str, threshold: int) -> bool:
        """记一次瞬时失败；返回**本次是否转入 OPEN**（已在 OPEN ⇒ 保持并返回 True）。"""
        if threshold < 1:
            raise ValueError("circuit_failure_threshold must be >= 1")
        config = CircuitBreakerConfig(failure_threshold=threshold)
        state = self._states.get((run_id, provider_id), initial_state())
        if state.is_open:
            return True
        new_state = apply_failure(state, config)
        self._states[(run_id, provider_id)] = new_state
        return new_state.is_open

    def record_success(self, run_id: str, provider_id: str) -> None:
        """一次成功 ⇒ 重置为 CLOSED（domain `apply_success`）；OPEN 状态不因成功改变。"""
        state = self._states.get((run_id, provider_id), initial_state())
        if state.is_open:
            return
        config = CircuitBreakerConfig()
        self._states[(run_id, provider_id)] = apply_success(state, config)

    def state_for(self, run_id: str, provider_id: str) -> CircuitBreakerState:
        """某 run 某 provider 的当前状态（无记录 ⇒ 初始 CLOSED）。"""
        return self._states.get((run_id, provider_id), initial_state())

    def snapshot(self, run_id: str) -> dict[str, str]:
        """该 run 的状态读面：`{provider_id: CLOSED|OPEN}`（无记录的不出现）。"""
        return {
            provider_id: state.state
            for (key_run, provider_id), state in sorted(self._states.items())
            if key_run == run_id
        }


__all__ = ["RetrievalCircuitState"]
