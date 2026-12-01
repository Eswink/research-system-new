"""GOAL-120 EC-06：`artifact_read` 接受内容摘要别名（且 1:N 时**点名拒绝**）。

**它补哪一格**：模型在提示词里拿到的来源常带内容摘要（`sha256:…`）而**不是** artifact id；
此前的读面只认 id ⇒ 一个摘要被当成未知 id，报 `not in the canonical store`（用户无法从
判词看出「你给的是摘要，不是 id」）。本判据三条：

1. **唯一命中**：`sha256:<hex>` 与裸 64 位 hex 都按摘要反查到唯一 id 并读出内容；
2. **1:N fail-closed**：同一内容可重复注册（不同 id 同 digest）⇒ **点名全部 id**，
   让调用方用 id 重试；不得挑第一个；
3. **未知摘要**：错误里必须同时点名「这是内容摘要」与「artifact id」。
"""

from __future__ import annotations

import hashlib

import pytest

from adapters.canonical import CanonicalReadProvider
from adapters.fakes import FakeArtifactStore
from packages.application.ports.errors import InvalidInputError
from tests.adapters.canonical.test_canonical_read_provider import (
    _PROVIDER,
    _RUN_ID,
    _call,
    _spilled_content,
    _write_artifact,
)


def _digest_of(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def test_a_unique_digest_reads_the_artifact() -> None:
    artifacts = FakeArtifactStore()
    content = _write_artifact(artifacts, f"{_RUN_ID}:deliverable.json", {"ok": True})
    provider = CanonicalReadProvider(artifacts)
    payload = _spilled_content(
        artifacts,
        provider.execute(
            _PROVIDER, _call("artifact_read", {"artifact_id": _digest_of(content)}, artifacts)
        ),
    )
    assert isinstance(payload, dict), payload
    assert payload["artifact_id"] == f"{_RUN_ID}:deliverable.json"
    assert payload["content"] == {"ok": True}


def test_a_bare_hex_digest_is_accepted_too() -> None:
    artifacts = FakeArtifactStore()
    content = _write_artifact(artifacts, f"{_RUN_ID}:deliverable.json", {"ok": True})
    bare = _digest_of(content).split(":", 1)[1]
    provider = CanonicalReadProvider(artifacts)
    payload = _spilled_content(
        artifacts,
        provider.execute(_PROVIDER, _call("artifact_read", {"artifact_id": bare}, artifacts)),
    )
    assert isinstance(payload, dict), payload
    assert payload["artifact_id"] == f"{_RUN_ID}:deliverable.json"


def test_a_digest_with_matches_names_every_artifact_id() -> None:
    artifacts = FakeArtifactStore()
    content = _write_artifact(artifacts, f"{_RUN_ID}:a.json", {"same": 1})
    _write_artifact(artifacts, f"{_RUN_ID}:b.json", {"same": 1})
    provider = CanonicalReadProvider(artifacts)
    with pytest.raises(InvalidInputError) as excinfo:
        provider.execute(
            _PROVIDER, _call("artifact_read", {"artifact_id": _digest_of(content)}, artifacts)
        )
    message = str(excinfo.value)
    assert "matches 2" in message, message
    assert f"{_RUN_ID}:a.json" in message and f"{_RUN_ID}:b.json" in message, message


def test_an_unknown_digest_names_that_it_is_a_digest_not_an_id() -> None:
    artifacts = FakeArtifactStore()
    provider = CanonicalReadProvider(artifacts)
    with pytest.raises(InvalidInputError) as excinfo:
        provider.execute(
            _PROVIDER,
            _call("artifact_read", {"artifact_id": "sha256:" + "0" * 64}, artifacts),
        )
    message = str(excinfo.value)
    assert "digest" in message, message
    assert "artifact id" in message, message


def test_reading_by_id_still_works() -> None:
    artifacts = FakeArtifactStore()
    _write_artifact(artifacts, f"{_RUN_ID}:deliverable.json", {"ok": True})
    provider = CanonicalReadProvider(artifacts)
    payload = _spilled_content(
        artifacts,
        provider.execute(
            _PROVIDER,
            _call("artifact_read", {"artifact_id": f"{_RUN_ID}:deliverable.json"}, artifacts),
        ),
    )
    assert isinstance(payload, dict), payload
    assert payload["artifact_id"] == f"{_RUN_ID}:deliverable.json"
