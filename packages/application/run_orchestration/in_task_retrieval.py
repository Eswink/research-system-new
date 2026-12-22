"""Run-chain 刚取回、同任务会话还没开始时的检索上下文刷新（GOAL-20261222-132 EC-07）。

**它补哪一格**（2026-12-23 旗舰链 live run 实测）：`retrieval` 相的检索由运行链执行，
执行在 spec 装配**之后**、会话开始**之前**；`register_tool_evidence` 已登记证据与
`RETRIEVED` 来源，但 claim relation 要等会话结果注册时才挂。`build_retrieval_context`
只经 claim relation 读证据 ⇒ 该相会话拿到了空上下文与空提示词，模型如实回「没有
RETRIEVED RECORDS」，W-14 判据（`RETRIEVED_IDENTIFIER_CITED`）随即判负。

只对**合约 purpose 明确承诺**「本任务自己的检索记录列在任务正文前」的合约生效
（`IN_TASK_RETRIEVAL_CONTRACTS`）；其它相位与无 run-chain 证据的路径逐字节不变。
证据仍逐条按 run_id / `tool-result:` 前缀 / 来源 `RETRIEVED` 过滤（不绕开性质判据）。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from packages.application.run_orchestration.retrieval_context import with_retrieval_context
from packages.domain.evidence import Evidence

#: 合约 id → 「本任务自己的 run-chain 检索记录必须进本任务会话上下文」。
IN_TASK_RETRIEVAL_CONTRACTS = frozenset({"retrieval_report_from_the_run_chain"})


def with_in_task_retrieval(
    deps: Any,
    task: Any,
    spec_context: Any,
    *,
    contract_id: str,
    evidences: tuple[Evidence, ...],
) -> Any:
    """把本任务 run-chain 刚取回的证据并进会话上下文（只对声明该语义的合约）。"""
    if not evidences or contract_id not in IN_TASK_RETRIEVAL_CONTRACTS:
        return spec_context
    return with_retrieval_context(deps, task, spec_context, extra_evidence=evidences)


def refresh_task_context(deps: Any, task: Any, tctx: Any, evidences: tuple[Evidence, ...]) -> Any:
    """任务上下文刷新：run-chain 取回证据且本任务会建会话时，重算同任务检索上下文。"""
    if not evidences or not tctx.contract.runs_a_session:
        return tctx
    refreshed = with_in_task_retrieval(
        deps, task, tctx.spec_context, contract_id=tctx.contract.id, evidences=evidences
    )
    return tctx if refreshed is tctx.spec_context else replace(tctx, spec_context=refreshed)


__all__ = [
    "IN_TASK_RETRIEVAL_CONTRACTS",
    "refresh_task_context",
    "with_in_task_retrieval",
]
