"""上一轮事实 → 验收门要注入的锚点（GOAL-20261218-130 EC-04 / EC-05）。

**它补哪一格**：`prior_retrieval` 与 `review_outcome` 两个装配器已把上一轮材料装进立题
会话的 `spec_context`；但验收门求值发生在会话**之后**，它读到的 `EvaluationInputs` 里
此前**没有**这两个视图的内容 ⇒ 两项新验收判据（`PRIOR_RETRIEVAL_CITED` /
`PRIOR_REVIEW_ADDRESSED`）拿不到「该引用的标识符 / 该回应的锚点」。

**取法（确定性、零出网、零时钟）**：

- `prior_retrieval_identifiers(view)`：`view.entries[*].identifier`，去重后保持原序；
  视图缺席 / 无条目 ⇒ `None`（不是空元组 —— 「没有上一轮」与「上一轮零条目」都按
  **不适用**处理，判词带 `view.reason`）；
- `prior_review_anchors(view)`：把上一轮评审结论里**可归因**的锚点收成一组：
  * 分歧/单评审条目的 `detail` 里的实词（词元，长度 ≥ 4 的拉丁词或数字串）；
  * `advisory` 取值（`PASS` / `REJECT` 等）；
  * 视图的 `targets`（`endpoint/model_name`）；
  * 视图的 `prior_run_id`（可定位上一轮 run）。
  `empty` 视图 / `voters == 0` 且无 `dissent` ⇒ `None`（不适用，带 `reason`）。
  锚点只取**可逐字回指**的字面（判词实词 / 结论 / 目标 / run id），不取泛词。

**边界**：只读视图对象（不 import 视图实现，不重算）；不改既有提示词面；不改任何
`ReviewOutcomeView` / `PriorRetrievalView` 的字段与语义。
"""

from __future__ import annotations

import re
from typing import Any

#: 判词实词的最小长度（太短的词（`the` / `is`）不构成「回应了哪一条」的可判锚点）。
MIN_TOKEN_LEN = 4
#: 实词形态（拉丁字母词 / 数字串；固定字符集避免依赖 `\w` 对 Unicode 的口径差异）。
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_-]*|\d+")


def _tokens(text: str) -> list[str]:
    return [
        match.group(0) for match in _TOKEN.finditer(text) if len(match.group(0)) >= MIN_TOKEN_LEN
    ]


def prior_retrieval_identifiers(view: Any) -> tuple[str, ...] | None:
    """上一轮检索标识符（无视图 / 零条目 ⇒ `None`）。"""
    if view is None:
        return None
    entries = tuple(getattr(view, "entries", ()) or ())
    identifiers: list[str] = []
    for entry in entries:
        identifier = str(getattr(entry, "identifier", "") or "").strip()
        if identifier and identifier not in identifiers:
            identifiers.append(identifier)
    return tuple(identifiers) or None


def prior_retrieval_reason(view: Any) -> str | None:
    """`PriorRetrievalView.reason`（空视图的理由；有材料时为 `None`）。"""
    if view is None:
        return None
    reason = getattr(view, "reason", None)
    return str(reason) if reason else None


def prior_review_anchors(view: Any) -> tuple[str, ...] | None:
    """上一轮可归因评审锚点（空视图 ⇒ `None`）。"""
    if view is None or bool(getattr(view, "empty", True)):
        return None
    anchors: list[str] = []

    def add(value: object) -> None:
        text = str(value or "").strip()
        if text and text not in anchors:
            anchors.append(text)

    dissent = tuple(getattr(view, "dissent", ()) or ())
    for entry in dissent:
        add(getattr(entry, "verdict", ""))
        add(getattr(entry, "speaker", ""))
        for token in _tokens(str(getattr(entry, "detail", "") or "")):
            add(token)
    add(getattr(view, "advisory", ""))
    for target in tuple(getattr(view, "targets", ()) or ()):
        add(target)
    add(getattr(view, "prior_run_id", ""))
    return tuple(anchors) or None


def prior_review_reason(view: Any) -> str | None:
    """`ReviewOutcomeView.reason`（空视图的点名理由）。"""
    if view is None:
        return None
    reason = getattr(view, "reason", None)
    return str(reason) if reason else None
