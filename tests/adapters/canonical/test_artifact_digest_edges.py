"""GOAL-20261215-126 EC-04：`artifact_read` digest 边缘（截断 / 非法 / 同形冲突）。

**它补哪一格**：GOAL-120 EC-06 已认 `sha256:<64hex>` / 裸 64 hex、1:N 点名、未知全摘要
点名；但**任何以 `sha256:` 开头但不足 64 hex 的截断摘要**（日志里常见的 `sha256:999e...`）
匹配不到 ⇒ 回落成旧错误 `not in the canonical store`。另外 64-hex 与 artifact id 同形时
语义未定。

本文件判五件事：

1. **四类输入各有断言且错误消息互不相同**：完整未知 / 截断 / 非 hex / 1:N；
2. **截断与非法 `sha256:` 前缀一律 digest-aware 点名**（含长度说明与「需要完整 64 位或
   artifact id」的出路），绝不回落旧消息；
3. **1:N 仍点名全部 id**；
4. **同形冲突 id 命中优先**（确定性，不猜）：一个 64-hex 的 artifact id 按 id 读得通；
5. **按 id 读的既有路径逐字节不变**；反证（按压真文件）：删掉非法 `sha256:` 前缀的点名
   分支 ⇒ 截断用例判红，按 raw `sha256` 逐字节复原后再次绿。
"""

from __future__ import annotations

import hashlib

import pytest

from adapters.canonical import CanonicalReadProvider
from adapters.canonical.artifact_lookup import digest_alias, resolve_artifact_reference
from adapters.fakes import FakeArtifactStore
from packages.application.ports.errors import InvalidInputError
from tests.adapters.canonical.test_canonical_read_provider import (
    _PROVIDER,
    _RUN_ID,
    _call,
    _spilled_content,
    _write_artifact,
)
from tests.application.subprocess_press_support import press_run

_LOOKUP = "adapters/canonical/artifact_lookup.py"
_TARGET = (
    "tests/adapters/canonical/test_artifact_digest_edges.py"
    "::TestTheDigestEdges::test_a_truncated_sha256_prefix_is_digest_aware"
)
_NEEDLE = (
    "    if body is not None and want is None:\n"
    "        raise InvalidInputError(_invalid_sha256_message(value, body))\n"
)


def _message_for(reference: str, *, two_matches: bool = False) -> str:
    artifacts = FakeArtifactStore()
    if two_matches:
        content = _write_artifact(artifacts, f"{_RUN_ID}:a.json", {"same": 1})
        _write_artifact(artifacts, f"{_RUN_ID}:b.json", {"same": 1})
        reference = "sha256:" + hashlib.sha256(content).hexdigest()
    provider = CanonicalReadProvider(artifacts)
    with pytest.raises(InvalidInputError) as excinfo:
        provider.execute(_PROVIDER, _call("artifact_read", {"artifact_id": reference}, artifacts))
    return str(excinfo.value)


class TestTheDigestEdges:
    def test_a_truncated_sha256_prefix_is_digest_aware(self) -> None:
        message = _message_for("sha256:999e")
        assert "truncated content digest" in message, message
        assert "artifact id" in message, message
        assert "64" in message, message
        assert "not in the canonical store" not in message, message

    def test_a_malformed_sha256_prefix_is_digest_aware(self) -> None:
        message = _message_for("sha256:" + "z" * 64)
        assert "malformed content digest" in message, message
        assert "artifact id" in message, message
        assert "not in the canonical store" not in message, message

    def test_a_full_unknown_digest_keeps_its_digest_aware_message(self) -> None:
        message = _message_for("sha256:" + "0" * 64)
        assert "is a content digest, not an artifact id" in message, message
        assert "not in the canonical store" not in message, message

    def test_one_to_n_names_every_id(self) -> None:
        message = _message_for("", two_matches=True)
        assert "matches 2" in message, message
        assert f"{_RUN_ID}:a.json" in message and f"{_RUN_ID}:b.json" in message, message

    def test_the_four_input_classes_have_distinct_messages(self) -> None:
        messages = {
            "full": _message_for("sha256:" + "0" * 64),
            "truncated": _message_for("sha256:999e"),
            "non_hex": _message_for("sha256:" + "z" * 64),
            "one_to_n": _message_for("", two_matches=True),
        }
        assert len(set(messages.values())) == 4, messages


class TestTheDigestShapedIdCollision:
    def test_a_64_hex_artifact_id_is_read_by_id_priority(self) -> None:
        artifacts = FakeArtifactStore()
        hex_id = "a" * 64
        assert digest_alias(hex_id) is not None, "前提：这个 id 与摘要同形"
        _write_artifact(artifacts, hex_id, {"by": "id"})
        provider = CanonicalReadProvider(artifacts)
        payload = _spilled_content(
            artifacts,
            provider.execute(_PROVIDER, _call("artifact_read", {"artifact_id": hex_id}, artifacts)),
        )
        assert isinstance(payload, dict), payload
        assert payload["artifact_id"] == hex_id
        assert payload["content"] == {"by": "id"}

    def test_a_normal_id_is_returned_verbatim_and_still_reads(self) -> None:
        artifacts = FakeArtifactStore()
        normal = f"{_RUN_ID}:deliverable.json"
        _write_artifact(artifacts, normal, {"ok": True})
        assert resolve_artifact_reference(artifacts, normal) == normal
        provider = CanonicalReadProvider(artifacts)
        payload = _spilled_content(
            artifacts,
            provider.execute(_PROVIDER, _call("artifact_read", {"artifact_id": normal}, artifacts)),
        )
        assert isinstance(payload, dict), payload
        assert payload["artifact_id"] == normal


def test_removing_the_malformed_prefix_branch_turns_the_judge_red() -> None:
    """按压真文件：删掉非法 `sha256:` 前缀的点名分支 ⇒ 截断用例判红、复原后复绿。"""
    result = press_run(_LOOKUP, _NEEDLE, _TARGET)
    assert result.restored_digest_matches, "press restore failed（复原不是同一个字节）"
    assert result.pressed_code != 0, (
        "removing the sha256-prefix branch did not turn the truncated-digest case red"
    )
    assert result.restored_code == 0, "the restored tree did not go green again"
