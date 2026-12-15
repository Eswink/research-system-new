"""ResearchRun 域实体。

ResearchRun 是 Project 下的一次研究执行单元，持有运行生命周期状态。
状态集合与迁移表来自 packages.domain.run_state.ResearchRunState
（docs/reliability/RUN_STATE_MACHINE.md）；实体不可变，状态迁移通过
transition() 构造新实例，旧实例保留历史证据。

Canonical State 边界：ResearchRun 状态是业务真相，OpenHands
Conversation / runtime checkpoint / logs 均不是（AGENTS.md §6）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from packages.domain.core import ID, Digest, Timestamp
from packages.domain.protocol_source import ProtocolBody, ProtocolSource
from packages.domain.run_state import ResearchRunState


@dataclass(frozen=True, slots=True)
class ResearchRun:
    """Project 下的一次研究执行单元。

    manifest_digest 在 RunManifest 冻结后写入；为空表示尚未冻结。
    manifest_semantic_digest 是排除 frozen_at 的语义 digest，供 resume 时
    校验 plan/catalog/契约未漂移（WORKFLOW_RELIABILITY.md §8）；为空表示
    旧快照无语义校验能力，resume 必须拒绝而非静默放行。
    protocol_source 是"这份 run 由哪份协议装配"的冻结事实（路径或草稿修订）；
    为空表示该 run 早于来源登记（旧快照）——重启后的续跑**必须拒绝**，因为
    没有来源就无法重建 plan（GOAL-003 cycle 20）。
    protocol_body 是**被解析的那份协议正文**（含 sha256）：有它则重建只用它，
    外部来源文件消失/漂移都不再影响这条 run；为空表示该 run 早于正文冻结，
    重启续跑仍依赖来源可解析（GOAL-004 cycle 1 / RECHECK-083 W-3）。
    """

    id: ID
    project_id: str
    protocol_id: str
    state: str = ResearchRunState.State.DRAFT
    manifest_digest: Digest | None = None
    manifest_semantic_digest: Digest | None = None
    # M15 定价冻结引用（BLOCKER-6）：RunManifest 冻结时写入；None = 该 run
    # 未冻结 pricing 引用（遗留 run 显式表达，投影绝不回落当期价表）。
    pricing_version: str | None = None
    pricing_digest: str | None = None
    # GOAL-003 cycle 20：装配来源。逐字段复制必须包含——漏掉任何一个字段都会
    # 在状态迁移时静默丢失冻结语义（本字段丢失 ⇒ 重启后续跑失去唯一装配入口）。
    protocol_source: ProtocolSource | None = None
    # GOAL-004 cycle 1：被解析的协议正文（自足续跑的输入）。同一纪律：三个显式
    # 重建函数都必须复制它，否则迁移一次就静默退回"依赖外部文件"。
    protocol_body: ProtocolBody | None = None
    # GOAL-20261008-037 EC-01：研究程序归属（多轮 run 的程序级编排）。
    # 两者**同生同灭**：program_id 为 None ⇒ 独立 run（既有语义，零回归）；
    # program_id 非空 ⇒ program_index 必须 ≥ 1（程序内第几轮，从 1 起）。
    # 归属必须与 run 的写入**同一次**落 canonical（不设「先起 run 后绑定」的窗口）。
    program_id: str | None = None
    program_index: int | None = None
    # GOAL-20261215-127 EC-09：**异步启动**行的 durable 参数（`POST /runs` 带
    # `async: true` 时先把 run 落 `READY`，由控制面守护线程认领后启动）。
    # 全部缺省 `None`/`False` ⇒ 既有行（同步与旧行）逐字不变；它们随 run 落
    # canonical（`RunStore` 编解码），守护线程认领时据此重建同一装配链。
    # `trace_id` 保留调用方给的关联 id；`accept_authored_experiments` 保留每 run
    # 接受位（与冻结期的 acceptance 同一事实，冻结期照旧按它写事件）。
    accept_authored_experiments: bool = False
    trace_id: str | None = None
    created_at: Timestamp = field(default_factory=Timestamp.now)
    updated_at: Timestamp = field(default_factory=Timestamp.now)

    def __post_init__(self) -> None:
        if not self.project_id:
            raise ValueError("project_id must not be empty")
        if not self.protocol_id:
            raise ValueError("protocol_id must not be empty")
        if (self.program_id is None) != (self.program_index is None):
            raise ValueError("program_id and program_index must be set together")
        if self.program_id is not None:
            if not self.program_id:
                raise ValueError("program_id must not be empty when set")
            assert self.program_index is not None
            if self.program_index < 1:
                raise ValueError("program_index must be >= 1")

    def transition(self, event: str) -> ResearchRun:
        """应用状态机迁移，返回携带新状态的新实例。

        非法迁移抛 InvalidTransitionError；terminal 状态无出边，
        天然不可回退。逐字段复制必须包含定价冻结引用——漏掉任何一个
        字段都会在状态迁移时静默丢失冻结语义。
        """
        next_state = ResearchRunState.transition(self.state, event)
        return ResearchRun(
            id=self.id,
            project_id=self.project_id,
            protocol_id=self.protocol_id,
            state=next_state,
            manifest_digest=self.manifest_digest,
            manifest_semantic_digest=self.manifest_semantic_digest,
            pricing_version=self.pricing_version,
            pricing_digest=self.pricing_digest,
            protocol_source=self.protocol_source,
            protocol_body=self.protocol_body,
            program_id=self.program_id,
            program_index=self.program_index,
            accept_authored_experiments=self.accept_authored_experiments,
            trace_id=self.trace_id,
            created_at=self.created_at,
            updated_at=Timestamp.now(),
        )

    def with_manifest(
        self,
        digest: Digest,
        semantic_digest: Digest | None = None,
        *,
        pricing_version: str | None = None,
        pricing_digest: str | None = None,
    ) -> ResearchRun:
        """记录冻结后的 Manifest digest（含语义 digest），状态不变。

        定价引用参数缺省时**保留本实例已有引用**（不静默丢弃）；冻结路径
        显式传入 manifest 携带的引用。
        """
        return ResearchRun(
            id=self.id,
            project_id=self.project_id,
            protocol_id=self.protocol_id,
            state=self.state,
            manifest_digest=digest,
            manifest_semantic_digest=semantic_digest,
            pricing_version=(
                pricing_version if pricing_version is not None else self.pricing_version
            ),
            pricing_digest=pricing_digest if pricing_digest is not None else self.pricing_digest,
            protocol_source=self.protocol_source,
            protocol_body=self.protocol_body,
            program_id=self.program_id,
            program_index=self.program_index,
            accept_authored_experiments=self.accept_authored_experiments,
            trace_id=self.trace_id,
            created_at=self.created_at,
            updated_at=Timestamp.now(),
        )

    def with_protocol_source(self, source: ProtocolSource | None) -> ResearchRun:
        """登记/保留装配来源（状态与其他冻结引用不变）；None 表示不覆盖既有值。"""
        return ResearchRun(
            id=self.id,
            project_id=self.project_id,
            protocol_id=self.protocol_id,
            state=self.state,
            manifest_digest=self.manifest_digest,
            manifest_semantic_digest=self.manifest_semantic_digest,
            pricing_version=self.pricing_version,
            pricing_digest=self.pricing_digest,
            protocol_source=source if source is not None else self.protocol_source,
            protocol_body=self.protocol_body,
            program_id=self.program_id,
            program_index=self.program_index,
            accept_authored_experiments=self.accept_authored_experiments,
            trace_id=self.trace_id,
            created_at=self.created_at,
            updated_at=Timestamp.now(),
        )

    @property
    def is_terminal(self) -> bool:
        return self.state in ResearchRunState.terminal()
