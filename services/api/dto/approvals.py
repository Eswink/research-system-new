"""Approvals / Interventions DTO。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from services.api.dto.common import StrictRequestDto


class ApprovalDto(BaseModel):
    id: str
    run_id: str
    action: str
    risk: str
    context: str
    policy_source: str
    status: str
    version: str


class ApprovalDecideDto(StrictRequestDto):
    """审批裁决：`approve` / `deny` 二值，加上选择门的可选 `selected_candidate`。

    GOAL-20261220-131 EC-03：选择门（`action` 以 `hypothesis-select:` 开头）的候选
    列表附在审批 `context` 里；用户在 `approve` 时可指定 `selected_candidate`
    （`Hypothesis` 的 id）。缺省不指定 ⇒ 既有 `approve`/`deny` 二值语义逐字不变。
    """

    decision: str = Field(pattern="^(approve|deny)$")
    selected_candidate: str | None = Field(default=None, min_length=1, max_length=200)


class BudgetAdjustLineDto(BaseModel):
    """budget_adjust 的单条调整：资源类型 + 目标额度（整个 run，非增量）。"""

    resource_type: str
    quantity: int = Field(ge=0)
    unit: str = Field(min_length=1, max_length=64)


class InterventionDto(StrictRequestDto):
    """干预请求（pause/resume 走状态机；budget_adjust 走 BudgetLedger；
    语义变更 replace_agent 保持 501）。"""

    kind: str = Field(pattern="^(pause|resume|budget_adjust|replace_agent)$")
    detail: str | None = None
    adjustments: list[BudgetAdjustLineDto] = Field(default_factory=list)
