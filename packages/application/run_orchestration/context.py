"""RunOrchestration 的执行上下文 DTO（trace 关联 + 冻结快照）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.application.ports.resource_catalog import (
    CatalogSnapshot,
    PreflightContext,
    ProjectSettings,
)
from packages.domain.protocols import (
    CompiledRunPlan,
    PreflightReport,
    ProtocolDefinition,
)
from packages.domain.run import ResearchRun


@dataclass(frozen=True, slots=True)
class RunContext:
    """单次执行的上下文（trace 关联 + 冻结快照）。"""

    protocol: ProtocolDefinition
    plan: CompiledRunPlan
    report: PreflightReport
    run: ResearchRun
    catalog: CatalogSnapshot
    project: ProjectSettings
    preflight: PreflightContext
    trace_id: str
    #: GOAL-20261019-089 EC-02：本 run 所属项目的**研究方向**（canonical 的
    #: `ProjectDefinition.direction`，由组合根在执行前解析）。缺省 `None` = 未声明
    #: ⇒ 会话提示词里**没有**那一段（既有形态逐字节不变）。
    direction: str | None = None
    #: GOAL-20261220-131 EC-04：本 run 的一次性环境自检视图（`environment_check.EnvironmentView`）。
    #: 由 `runner_wiring.run_context` 在冻结后经注入的读口构造；缺省 `None` ⇒ 不写制品、提示词不变。
    environment: Any | None = None

    @property
    def frozen_manifest_digest(self) -> str:
        assert self.run.manifest_digest is not None
        return str(self.run.manifest_digest)
