"""HypothesisStore Port：假设集的持久化（GOAL-20261125-117 EC-08）。

**职责**：把 `HypothesisSet` 连同它的候选、排序与证据链接落 canonical，并能按 run 读回。

**非职责（边界写进 Port，防第二套真相）**：

- **不**判哪个假设更好（那是未授权的人评 / NLI 面）；
- **不**替调用方校验结构 —— `HypothesisSet` 在**构造期**就已成立（N ≥ 8 / 每候选有链接 /
  排序是排列 / 恰好一个 selected）；本 Port 只做持久化与读回；
- **不**做跨 run 聚合（`for_run` 只按 run 取；跨 run 的「哪类假设更常见」不在本轮）。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from packages.domain.hypotheses import HypothesisSet


@runtime_checkable
class HypothesisStore(Protocol):
    """假设集的写入与读回。"""

    def save(self, hypothesis_set: HypothesisSet) -> None: ...

    def for_run(self, run_id: str) -> tuple[HypothesisSet, ...]: ...

    def close(self) -> None: ...


__all__ = ["HypothesisStore"]
