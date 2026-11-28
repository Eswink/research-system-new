"""GOAL-117 `W-8`：DTO 层的方向长度上限必须与域常量**同值**。

**它防什么**：`services/api/dto/projects.py` 曾 import
`packages.domain.projects.MAX_PROJECT_DIRECTION_LENGTH`，被 `importlinter.api`
（「DTO 不得 import packages」）判负。修法是 DTO 层放**自己的字面量**——代价是
可能出现两处真源，所以本判据把「相等」钉住：任何一侧改动 ⇒ 另一侧必须同步。
"""

from __future__ import annotations

from services.api.dto.projects import _MAX_PROJECT_DIRECTION_LENGTH as DTO_LIMIT


def test_the_dto_limit_matches_the_domain_constant() -> None:
    from packages.domain.projects import MAX_PROJECT_DIRECTION_LENGTH

    assert DTO_LIMIT == MAX_PROJECT_DIRECTION_LENGTH
