"""会话工具面的纯函数（GOAL-120 EC-03：从 `run_orchestration/session_resolution` 拆出）。

**为什么单列**：preflight 也要判「这个相真的建会话时，会话工具面上有哪些 provider」，
而 `packages.application.preflight.checks` 不能 import `run_orchestration`（那个包的
`__init__` 会把 `service` / `phase_runner` 一并拉进来，与 preflight 形成导入环）。
本模块只依赖 domain 类型，两面共用**同一份**语义（不给判据造第二套实现）。

`session_resolution` 继续 re-export 这些名字：既有导入点（十余处判据）逐字不变。

**GOAL-20261215-127 EC-01（W-42）**：`session_tool_face` 从「整份协议 provider 并集 −
本相 run-chain 排除」收紧为「**本相自己声明的能力所属 provider** − 本相 run-chain 排除」。
按相口径因此由该相 `required_capabilities`（与它所引合约的能力）决定，而不是整份协议；
新增能力不会出现在未声明它的会话相。
"""

from __future__ import annotations

from packages.domain.protocols import CapabilityExecution, CompiledRunPlan


def flatten_tool_providers(plan: CompiledRunPlan) -> tuple[str, ...]:
    """冻结 Tool Set：各 phase 全部 ToolRequirement 的 provider 并集。"""
    return tuple(
        sorted({provider for tool in plan.tool_requirements for provider in tool.provider_ids})
    )


def phase_tool_providers(plan: CompiledRunPlan, phase_id: str) -> tuple[str, ...]:
    """本 phase **自己声明**的能力所属 provider（GOAL-20261215-127 EC-01）。

    按相会话工具面的原料：只读**本 phase** 的 `tool_requirements`（能力 → 承载 provider），
    不取整份协议的并集。
    """
    return tuple(
        sorted({
            provider
            for tool in plan.tool_requirements
            if tool.phase_id == phase_id
            for provider in tool.provider_ids
        })
    )


def run_chain_tool_ids(plan: CompiledRunPlan, phase_id: str) -> tuple[str, ...]:
    """该 phase **由运行链执行**（因而不暴露为会话工具）的 provider id（GOAL-011 EC-01）。

    只对显式声明 `capability_execution: run_chain` 的 phase 生效——声明缺席时返回空，
    会话工具面因此等于「本相自己声明的 provider」（既有语义：会话相的面非空）。

    它**不**缩小任何检查面：这些 provider 仍在 `plan.tool_requirements` 里（preflight 的
    策略/凭据/健康判定一字不减）、仍在协议冻结面里（`require_frozen_tool_set` 仍拦得住
    越权执行）——被拿掉的只有「会话工具」这一个面。
    """
    phase = next((item for item in plan.phases if item.id == phase_id), None)
    if phase is None or phase.capability_execution is not CapabilityExecution.RUN_CHAIN:
        return ()
    return phase_tool_providers(plan, phase_id)


def session_tool_face(plan: CompiledRunPlan, phase_id: str) -> tuple[str, ...]:
    """本 phase 的**会话工具面** = 本相自己声明的 provider − 本相 run-chain 排除。

    GOAL-20261215-127 EC-01 把口径从「整份协议 provider 并集 − 本相排除」收紧为按相
    （`W-42`）：非 run-chain 相的面由该相声明决定，run-chain 相的面为空。

    与 `adapters/openhands/tool_mapping.session_tool_ids` 同一语义（同一减法），但**不依赖
    adapter**（application 层不能 import adapter）；`session_resolution` 把本相的
    `phase_tool_providers` 交给 spec 的 `frozen_tool_set`，adapter 侧对同一输入做同一次
    减法，两处由 `tests/architecture/python/test_session_tool_bindings_exposure.py` 逐字对齐。
    """
    excluded = set(run_chain_tool_ids(plan, phase_id))
    return tuple(name for name in phase_tool_providers(plan, phase_id) if name not in excluded)


__all__ = [
    "flatten_tool_providers",
    "phase_tool_providers",
    "run_chain_tool_ids",
    "session_tool_face",
]
