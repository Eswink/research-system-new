"""假设集读面 DTO（GOAL-20261220-131 EC-03）。

**边界**：本模块**只**用 pydantic 定义 DTO 形状，**不** import
`packages.*`（`services.api.dto` 不得 import domain/application/adapters —— 见
`test_control_plane_dto_does_not_import_domain`）。域实体 → DTO 的投影函数放在 router
侧（那里已经在解包 domain 字段）。
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class HypothesisCandidateDto(BaseModel):
    id: str
    statement: str
    evidence_refs: list[str] = Field(default_factory=list)
    rank: int
    selected: bool = False
    rationale: str = ""


class HypothesisSetDto(BaseModel):
    id: str
    run_id: str
    project_id: str
    selection_rationale: str = ""
    digest: str | None = None
    created_at: str
    candidates: list[HypothesisCandidateDto] = Field(default_factory=list)


__all__ = ["HypothesisCandidateDto", "HypothesisSetDto"]
