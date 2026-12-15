"""起跑编译的装配缝合点（GOAL-20261129-118 EC-01）。

**为什么单列**：`RunOrchestrationService` 恰在 450 行硬上限，而「编译时要看见装配面
的循环声明」这一件事需要同时拿到 `OrchestrationDependencies` 与编译入口。把这两者缝在
一个只做转发的小函数里，既保持 `service.py` 在硬上限内，也让「共存守卫的输入从哪来」
只有一处答案（`start_run` 与将来的起跑入口共用它，不各读一份）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from packages.application.preflight.preflight import compile_and_preflight

if TYPE_CHECKING:
    from packages.application.ports import CatalogSnapshot, ProjectSettings
    from packages.application.ports.resource_catalog import PreflightContext
    from packages.application.run_orchestration.dependencies import OrchestrationDependencies
    from packages.domain.protocols import CompiledRunPlan, PreflightReport, ProtocolDefinition


def compile_for_run(
    deps: OrchestrationDependencies,
    protocol: ProtocolDefinition,
    catalog: CatalogSnapshot,
    project: ProjectSettings,
    context: PreflightContext,
) -> tuple[CompiledRunPlan | None, PreflightReport]:
    """编译 + 预检；把装配面的 `round_loops` 带进编译期共存守卫（缺省空 ⇒ 既有行为）。"""
    from services.api.round_loop_wiring import loops_for_protocol

    loop_declarations: tuple[Any, ...] = loops_for_protocol(
        tuple(deps.round_loops), str(protocol.id)
    )
    return compile_and_preflight(protocol, catalog, project, context, round_loops=loop_declarations)
