"""重入后缀的**续回对齐**（GOAL-20261215-126 EC-06）：纯函数，service 与判据共用。

**它补哪一格**：`resume_rebuilt` 以前的剩余工作按**初始**幂等键对齐（`resolve_sessions`
产生的是不带 `@iteration` 的 key）⇒ 进程在重入后缀里崩溃后，整个后缀被当成从未存在，
迭代计数也从 plan 重建归零（`max_iterations` 可被重启绕过）。

三条规则（缺一即回到旧缺陷）：

1. 有 **pending 重入记录**（先写事实、无 `iteration_audit`）⇒ 剩余工作 = 同一
   `@iteration` 后缀（同键、同迭代号）；
2. 已 `SUCCEEDED` 的后缀任务**不重跑**；未完成的重跑一次（换 canonical task id）；
3. 没有 pending 记录 ⇒ 回到既有的全量对齐（逐字不变）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from packages.application.run_orchestration.phase_deps import SessionSpec
from packages.application.run_orchestration.reentry_groups import group_specs, reentry_suffix
from packages.application.run_orchestration.reentry_persistence import pending_reentry
from packages.domain.core import ID
from packages.domain.task_state import ResearchTaskState


def align_specs(
    specs: tuple[SessionSpec, ...],
    identities: dict[str, Any],
) -> tuple[SessionSpec, ...]:
    """把一份规格表对齐到 canonical 任务身份（已成功跳过、未成功的换成真 id）。"""
    remaining: list[SessionSpec] = []
    for task, contract, spec_context in specs:
        identity = identities.get(task.idempotency_key or "")
        if identity is None:
            remaining.append((task, contract, spec_context))
            continue
        if identity.status == ResearchTaskState.State.SUCCEEDED:
            continue
        remaining.append((replace(task, id=ID(identity.task_id)), contract, spec_context))
    return tuple(remaining)


def resume_specs(
    artifacts: Any,
    run_id: str,
    resolved: tuple[SessionSpec, ...],
    identities: dict[str, Any],
) -> tuple[SessionSpec, ...] | None:
    """若有 pending 重入 ⇒ 返回**同一后缀**的对齐结果；否则 `None`（走既有全量对齐）。"""
    record = pending_reentry(artifacts, run_id)
    if record is None:
        return None
    suffix = reentry_suffix(
        group_specs(resolved),
        str(record["goto"]),
        int(record["iteration"]),
        str(record["verdict_text"]),
    )
    return align_specs(suffix, identities)


__all__ = ["align_specs", "resume_specs"]
