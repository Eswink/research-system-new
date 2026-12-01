"""`artifact_read` 的**引用解析**：artifact id 或内容摘要别名（GOAL-20261201-120 EC-06）。

**它补哪一格**：模型在提示词/读面里拿到的来源常带内容摘要（`sha256:<hex>`），而 artifact
的读取入口只认 id；把摘要当 id 传过去，只会得到 `artifact id is not in the canonical store`
—— 判词既没有说「你给的是摘要」，也没有给出可用的 id。

三条语义：

1. **摘要 → id 是 1:N**：同一内容可以被重复注册成多个 artifact（`ArtifactStore` 按 id
   存储、digest 只是内容寻址字段）⇒ 命中多个时**点名全部 id**，不挑第一个；
2. **零命中**：错误里必须同时说清「这是内容摘要」与「artifact id」，并给出去路；
3. **非摘要形态**：原样返回（按 id 读取的既有路径逐字不变）。

摘要形态认 `sha256:<64 hex>` 与裸 64 位 hex；大小写归一后比较。
"""

from __future__ import annotations

import re
from typing import Any

from packages.application.ports.errors import InvalidInputError

_DIGEST_ALIAS = re.compile(r"^(?:sha256:)?([0-9a-fA-F]{64})$")


def digest_alias(value: str) -> str | None:
    """`value` 是不是一个内容摘要（返回归一后的裸 hex；不是 ⇒ `None`）。"""
    match = _DIGEST_ALIAS.match(value.strip())
    return None if match is None else match.group(1).lower()


def resolve_artifact_reference(artifacts: Any, value: str) -> str:
    """读取入口的引用解析：摘要 ⇒ 唯一 id；1:N / 0 命中 ⇒ **点名拒绝**。"""
    want = digest_alias(value)
    if want is None:
        return value
    matches = sorted(
        {
            str(meta.id)
            for meta in artifacts.list_refs()
            if str(meta.digest).split(":", 1)[-1].lower() == want
        }
    )
    if not matches:
        raise InvalidInputError(
            f"{value!r} is a content digest, not an artifact id: no artifact in the canonical "
            "store carries this digest; pass the artifact id instead"
        )
    if len(matches) > 1:
        raise InvalidInputError(
            f"content digest {value!r} matches {len(matches)} artifacts: {matches}; "
            "pass one artifact id instead"
        )
    return matches[0]


__all__ = ["digest_alias", "resolve_artifact_reference"]
