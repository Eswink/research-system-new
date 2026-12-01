"""会话工具面的纯函数（GOAL-120 EC-03：从 `run_orchestration/session_resolution` 拆出）。

**为什么单列**：preflight 也要判「这个相真的建会话时，会话工具面上有哪些 provider」，
而 `packages.application.preflight.checks` 不能 import `run_orchestration`（那个包的
`__init__` 会把 `service` / `phase_runner` 一并拉进来，与 preflight 形成导入环）。
本模块只依赖 domain 类型，两面共用**同一份**语义（不给判据造第二套实现）。

`session_resolution` 继续 re-export 这三个名字：既有导入点（十余处判据）逐字不变。
"""

from __future__ import annotations

from packages.domain.protocols import CapabilityExecution, CompiledRunPlan


def flatten_tool_providers(plan: CompiledRunPlan) -> tuple[str, ...]:
    """冻结 Tool Set：各 phase 全部 ToolRequirement 的 provider 并集。"""
    return tuple(
        sorted({provider for tool in plan.tool_requirements for provider in tool.provider_ids})
    )


def run_chain_tool_ids(plan: CompiledRunPlan, phase_id: str) -> tuple[str, ...]:
    """该 phase **由运行链执行**（因而不暴露为会话工具）的 provider id（GOAL-011 EC-01）。

    只对显式声明 `capability_execution: run_chain` 的 phase 生效——声明缺席时返回空，
    会话工具列表因此逐字节等于**冻结集**（既有语义）。

    它**不**缩小任何检查面：这些 provider 仍在 `plan.tool_requirements` 里（preflight 的
    策略/凭据/健康判定一字不减）、仍在 `frozen_tool_set` 里（`require_frozen_tool_set`
    仍拦得住越权执行）——被拿掉的只有「会话工具」这一个面。
    """
    phase = next((item for item in plan.phases if item.id == phase_id), None)
    if phase is None or phase.capability_execution is not CapabilityExecution.RUN_CHAIN:
        return ()
    return tuple(
        sorted({
            provider
            for tool in plan.tool_requirements
            if tool.phase_id == phase_id
            for provider in tool.provider_ids
        })
    )


def session_tool_face(plan: CompiledRunPlan, phase_id: str) -> tuple[str, ...]:
    """本 phase 的**会话工具面** = 冻结集 − run-chain 排除（GOAL-028 EC-01）。

    与 `adapters/openhands/tool_mapping.session_tool_ids` 同一语义，但**不依赖 adapter**
    （application 层不能 import adapter）；adapter 侧对同一输入做同一次减法，
    两处由 `tests/architecture/python/test_session_tool_bindings_exposure.py` 逐字对齐。
    """
    excluded = set(run_chain_tool_ids(plan, phase_id))
    return tuple(name for name in flatten_tool_providers(plan) if name not in excluded)


__all__ = ["flatten_tool_providers", "run_chain_tool_ids", "session_tool_face"]
