"""`artifact_read` 的**引用解析**：artifact id 或内容摘要别名（GOAL-20261201-120 EC-06）。

**它补哪一格**：模型在提示词/读面里拿到的来源常带内容摘要（`sha256:<hex>`），而 artifact
的读取入口只认 id；把摘要当 id 传过去，只会得到 `artifact id is not in the canonical store`
—— 判词既没有说「你给的是摘要」，也没有给出可用的 id。

四条语义：

1. **摘要 → id 是 1:N**：同一内容可以被重复注册成多个 artifact（`ArtifactStore` 按 id
   存储、digest 只是内容寻址字段）⇒ 命中多个时**点名全部 id**，不挑第一个；
2. **零命中**：错误里必须同时说清「这是内容摘要」与「artifact id」，并给出去路；
3. **非摘要形态**：原样返回（按 id 读取的既有路径逐字不变）；
4. **`sha256:` 前缀一律按摘要解释**（GOAL-20261215-126 EC-04）：截断 / 非法长度 / 非 hex
   的输入**不得**回落成 `not in the canonical store` —— 判词必须点名「这是内容摘要」并说清
   需要完整的 64 位十六进制（或改用 artifact id）。**id 命中优先**：若该字符串本身就是一个
   已存在的 artifact id（含 64-hex 与 id 同形的边缘），按 id 解析，绝不猜。

摘要形态认 `sha256:<64 hex>` 与裸 64 位 hex；大小写归一后比较。
"""

from __future__ import annotations

import re
from typing import Any

from packages.application.ports.errors import InvalidInputError

_DIGEST_ALIAS = re.compile(r"^(?:sha256:)?([0-9a-fA-F]{64})$")
_HEX_ONLY = re.compile(r"^[0-9a-fA-F]*$")
_SHA256_PREFIX = "sha256:"


def digest_alias(value: str) -> str | None:
    """`value` 是不是一个内容摘要（返回归一后的裸 hex；不是 ⇒ `None`）。"""
    match = _DIGEST_ALIAS.match(value.strip())
    return None if match is None else match.group(1).lower()


def _sha256_body(value: str) -> str | None:
    """`value` 以 `sha256:` 开头 ⇒ 其后原文（保留大小写）；否则 `None`。"""
    text = value.strip()
    if text[: len(_SHA256_PREFIX)].lower() != _SHA256_PREFIX:
        return None
    return text[len(_SHA256_PREFIX) :]


def _invalid_sha256_message(value: str, body: str) -> str:
    """`sha256:` 前缀但不合摘要形态的**点名**错误（截断 / 非法长度 / 非 hex 各不相同）。"""
    if not _HEX_ONLY.fullmatch(body):
        return (
            f"{value!r} is a malformed content digest, not an artifact id: 'sha256:' must be "
            "followed by 64 hexadecimal digits; pass the full sha256:<64 hex> digest or the "
            "artifact id instead"
        )
    if len(body) < 64:
        return (
            f"{value!r} is a truncated content digest, not an artifact id: a sha256 digest "
            f"needs all 64 hexadecimal digits (got {len(body)}); pass the full "
            "sha256:<64 hex> digest or the artifact id instead"
        )
    return (
        f"{value!r} is a content digest with an invalid length, not an artifact id: a sha256 "
        f"digest needs exactly 64 hexadecimal digits (got {len(body)}); pass the full digest "
        "or the artifact id instead"
    )


def resolve_artifact_reference(artifacts: Any, value: str) -> str:
    """读取入口的引用解析：摘要 ⇒ 唯一 id；1:N / 0 命中 / 非法摘要 ⇒ **点名拒绝**。

    摘要形态的输入先做一次 **id 命中优先**：artifact id 与摘要同形（64-hex）时，按 id
    命中返回该 id（确定性规则，不猜）。非摘要形态**不**多做任何查询（按 id 的既有路径
    逐字节不变）。
    """
    text = value.strip()
    body = _sha256_body(text)
    want = digest_alias(text)
    if (body is not None or want is not None) and artifacts.meta(text) is not None:
        return text
    if body is not None and want is None:
        raise InvalidInputError(_invalid_sha256_message(value, body))
    if want is None:
        return value
    matches = sorted({
        str(meta.id)
        for meta in artifacts.list_refs()
        if str(meta.digest).split(":", 1)[-1].lower() == want
    })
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
