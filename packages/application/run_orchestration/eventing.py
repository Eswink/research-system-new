"""Run orchestration event publishing helper（控制 service.py 文件长度）。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from packages.application.ports.event_publisher import EventPublisher
from packages.application.principal_context import current_principal
from packages.application.run_orchestration.comparison_digest import comparison_digest
from packages.domain.core import Timestamp
from packages.domain.events import EventEnvelope, EventType, digest_of_payload
from packages.domain.manifest import RunManifest
from packages.domain.run import ResearchRun


class EventSink:
    """Publish target bundle built once from orchestration dependencies."""

    __slots__ = ("_events", "_actor")

    def __init__(self, events: EventPublisher, actor: str) -> None:
        self._events = events
        self._actor = actor


@dataclass(frozen=True, slots=True)
class EventTarget:
    """事件关联目标（run/trace/task）；参数对象规避 max-args。"""

    run_id: str
    trace_id: str
    task_id: str | None = None


def _event_actor(sink: EventSink) -> str:
    """本次事件的 actor：**请求级主体优先，缺则回退 `sink._actor`**（GOAL-019 EC-01）。

    `sink._actor` 来自 `OrchestrationDependencies.default_actor`（缺省
    `"system:orchestration"`）。`None` 主体**必须**被解释为「本次调用没有请求主体」
    并沿用该常量 ⇒ **未启用认证时行为与基线逐字一致**（向后兼容硬约束；
    这条路径不是「请求」时——如后台派发线程——主体本就缺失，回退是**正确**语义）。
    """
    principal = current_principal()
    return principal.actor if principal is not None else sink._actor


def publish_event(
    sink: EventSink,
    event_type: EventType,
    payload: dict[str, object],
    target: EventTarget,
) -> None:
    """Publish a domain event envelope through the injected publisher."""
    envelope = EventEnvelope(
        event_id=str(uuid.uuid4()),
        event_type=event_type,
        schema_version="1",
        occurred_at=Timestamp.now(),
        actor=_event_actor(sink),
        scope=f"run:{target.run_id}" + (f" task:{target.task_id}" if target.task_id else ""),
        payload=payload,
        payload_digest=digest_of_payload(payload),
        run_id=target.run_id,
        task_id=target.task_id,
        trace_id=target.trace_id,
    )
    sink._events.publish(envelope)


def frozen_payload(
    run: ResearchRun,
    manifest: RunManifest,
    *,
    authored_experiments_accepted: bool = False,
) -> dict[str, object]:
    """MANIFEST_FROZEN 事件 payload（含 pricing 冻结引用与语义 digest）。

    `digest` 覆盖 `frozen_at`（这份快照的字节级标识），`semantic_digest` 排除冻结时刻
    （resume 漂移校验的输入）。两者都要进 payload：失败收敛路径没有 `RunOutcome` 可读，
    只能从事件链把 run 行的冻结引用补回来（GOAL-004 cycle 4 / RECHECK-083 W-1+W-2）。

    **`comparison_digest`**（GOAL-20261117-114 EC-03）：配对消融的**可比键**。它和上面两个
    digest 不是同一件事 —— 那两个是「这一份快照」的身份（覆盖/排除冻结时刻），这个是
    「这份装配与其他 run 可比吗」的键（排除 run 身份与冻结时刻，含例外表的语义内容）。
    为什么要进事件：**完整 `RunManifest` 不落库**（run 行只有 digest，`run_execution_view`
    的读面只认本 payload），事后无从复算 ⇒ 没有这一格，「两次 run 可比」这个事实只能在
    内存里成立、不能审计。写入时**现算**（不另存副本，少一处可漂移的面）。
    """
    return {
        "run_id": run.id.value,
        "digest": str(manifest.digest()),
        "semantic_digest": str(manifest.semantic_digest()),
        # GOAL-20261117-114 EC-03：两臂配对的依据。与 `digest` / `semantic_digest` 同源
        # 现算，读面回读的仍是本 payload。
        "comparison_digest": str(comparison_digest(manifest).digest),
        "pricing_version": manifest.pricing_version,
        "pricing_digest": manifest.pricing_digest,
        # PLAN-20260919-107（EC-01）：执行基质随冻结快照进读面。EC-01 时读面只走
        # `GET /runs/{id}/events`；EC-04 起同一事实另有 `GET /runs/{id}` 的 `execution`
        # 读面——**回读的仍是本 payload**，不另存一份（少一处可漂移的副本）。
        # None = 冻结时未声明（M7 不伪填充口径），不得读作某一个具体执行体。
        "execution_backend": manifest.execution_backend,
        # PLAN-20260919-110（EC-04）：指纹槽位的**诚实状态**（AGENTS.md §4）随冻结快照
        # 进读面。空 dict = 冻结时未声明该面，与 `execution_backend` 的 None 同口径；
        # 有值时是 `{substrate, status, reason}` 的**状态**记录，不是指纹值本身。
        "runtime_fingerprint": dict(manifest.model_runtime_fingerprints),
        # GOAL-20260923-012 EC-01：冻结门走**显式策略通道**时的留痕，与 manifest 的
        # `accepted_policy_exceptions` **同源同值**（读面回读的仍是本 payload）。
        # 空列表 = 未走该通道；有值时逐条给出「哪条策略 / 哪个能力 / 何时」。
        "accepted_policy_exceptions": [dict(item) for item in manifest.accepted_policy_exceptions],
        # GOAL-20261215-126 EC-02：**per-run authored acceptance 事实**随冻结记录落盘。
        # 只在接受时出现（缺键 = 未接受，fail-closed）；这样未接受 run 的 payload 字节与
        # 既有读面逐字不变。
        **({"authored_experiments_accepted": True} if authored_experiments_accepted else {}),
    }


def publish_frozen_manifest(
    publish: Any,
    run: ResearchRun,
    manifest: RunManifest,
    *,
    authored_accepted: bool,
    trace_id: str,
) -> None:
    """发布 `MANIFEST_FROZEN`（payload 同源记录 per-run authored acceptance；GOAL-126 EC-02）。"""
    publish(
        EventType.MANIFEST_FROZEN,
        frozen_payload(run, manifest, authored_experiments_accepted=authored_accepted),
        run_id=run.id.value,
        trace_id=trace_id,
    )


__all__ = ["EventSink", "EventTarget", "frozen_payload", "publish_frozen_manifest", "publish_event"]
