"""Control Plane API 测试：Artifact 浏览/元数据/下载（PLAN-20260910-037 WP-C）。

诚实边界：store 缺失 503、未知 404、tombstone 410、超限 413；
ledger 是 run→artifact 的正式关联来源。
"""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace
from typing import Any, cast

from fastapi.testclient import TestClient

from adapters.fakes.artifact_store import FakeArtifactStore
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.enums import ArtifactState, TrustLabel
from packages.domain.evidence import (
    Claim,
    ClaimStatus,
    Evidence,
    EvidenceRelation,
    EvidenceRelationType,
    SourceRecord,
)
from packages.domain.run import ResearchRun


def _deps(client: TestClient) -> Any:
    return cast(Any, client.app).state.deps


def _seed_run(client: TestClient) -> str:
    """注册一个存在的 run（ID 为合法 UUID，与域不变量一致）。"""
    run_id = str(ID.generate().value)
    deps = _deps(client)
    deps.run_registry[run_id] = ResearchRun(id=ID(run_id), project_id="p", protocol_id="proto")
    return run_id


def _content() -> bytes:
    return b'{"result": "ok"}'


def _artifact(artifact_id: str, payload: bytes, size_bytes: int | None = None) -> Artifact:
    return Artifact(
        id=artifact_id,
        digest=Digest.of_bytes(payload),
        size_bytes=size_bytes if size_bytes is not None else len(payload),
        media_type="application/json",
        source_refs=["task:t-1"],
        classification="execution_result",
    )


def _put_report_version(store: FakeArtifactStore, run_id: str, text: str) -> None:
    """写一版 run 作用域报告（`source_refs` 带 run ⇒ 进入快照面）。"""
    payload = text.encode("utf-8")
    store.put(
        Artifact(
            id=f"{run_id}:research_report",
            digest=Digest.of_bytes(payload),
            size_bytes=len(payload),
            media_type="text/markdown",
            source_refs=[f"run:{run_id}"],
            classification="research_report",
        ),
        payload,
    )


def _seed_evidence(client: TestClient, run_id: str, artifact_id: str) -> None:
    deps = _deps(client)
    deps.ledger.register_source(
        SourceRecord(
            origin="paper://wp-c",
            content_digest="sha256:" + "a" * 64,
            trust_label=TrustLabel.VERIFIED_SOURCE,
        )
    )
    deps.ledger.register_evidence(
        Evidence(
            id="ev-wpc",
            source_ref="paper://wp-c",
            content_digest="sha256:" + "b" * 64,
            run_id=run_id,
            artifact_id=artifact_id,
        )
    )
    deps.ledger.register_claim(Claim(id="claim-wpc", statement="x", status=ClaimStatus.PROPOSED))
    deps.ledger.attach_relation(
        EvidenceRelation(
            claim_id="claim-wpc", evidence_id="ev-wpc", relation=EvidenceRelationType.SUPPORTS
        )
    )


def test_run_artifacts_store_missing_is_503(client: TestClient) -> None:
    run_id = _seed_run(client)
    assert _deps(client).artifacts is None
    response = client.get(f"/runs/{run_id}/artifacts")
    assert response.status_code == 503


def test_run_artifacts_unknown_run_is_404(client: TestClient) -> None:
    _deps(client).artifacts = FakeArtifactStore()
    response = client.get("/runs/run-does-not-exist/artifacts")
    assert response.status_code == 404


def test_list_metadata_and_content_flow(client: TestClient) -> None:
    payload = _content()
    _deps(client).artifacts = FakeArtifactStore()
    _deps(client).artifacts.put(_artifact("t-1:result.json", payload), payload)
    run_id = _seed_run(client)
    _seed_evidence(client, run_id, "t-1:result.json")
    listed = client.get(f"/runs/{run_id}/artifacts")
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert [row["id"] for row in rows] == ["t-1:result.json"]
    assert rows[0]["verified"] is None  # 列表不做内容校验（不伪装已验证）
    meta = client.get("/artifacts/t-1:result.json")
    assert meta.status_code == 200
    assert meta.json()["verified"] is True
    content = client.get("/artifacts/t-1:result.json/content")
    assert content.status_code == 200
    assert content.content == payload
    assert content.headers["x-content-type-options"] == "nosniff"
    assert content.headers["content-disposition"].startswith("inline;")
    assert content.headers["etag"] == f'"sha256:{hashlib.sha256(payload).hexdigest()}"'


def test_unknown_artifact_is_404(client: TestClient) -> None:
    _deps(client).artifacts = FakeArtifactStore()
    assert client.get("/artifacts/nope").status_code == 404
    assert client.get("/artifacts/nope/content").status_code == 404


def _tool_output(run_refs: list[str], stream: str = "stdout") -> Artifact:
    body = f"line from the sandbox {stream}\n".encode()
    return Artifact(
        id=f"tool-output:session-abc:code_execute:1:{stream}",
        digest=Digest.of_bytes(body),
        size_bytes=len(body),
        media_type="text/plain",
        source_refs=run_refs,
        classification="tool-output",
    )


def test_tool_output_is_listed_by_run_ownership_and_content_is_not_inlined(
    client: TestClient,
) -> None:
    """GOAL-121 EC-01：会话工具输出靠 `run:<id>` 归属进列表；全文仍只走 content 路由。

    会话工具调用的 `task_id` 是 `session-<conversation>`（参数制品命名空间），不是投影
    task ⇒ 没有 run 归属时这份 stdout 制品在读面上**不可见**（旧行为）。列表只回元数据：
    正文里的沙箱文本不得出现在列表响应里。
    """
    store = FakeArtifactStore()
    _deps(client).artifacts = store
    run_id = _seed_run(client)
    artifact = _tool_output(["task:session-abc", f"run:{run_id}"])
    store.put(artifact, b"line from the sandbox stdout\n")
    rows = client.get(f"/runs/{run_id}/artifacts").json()
    assert [row["id"] for row in rows] == [artifact.id]
    assert rows[0]["classification"] == "tool-output"
    assert f"run:{run_id}" in rows[0]["source_refs"]
    assert "line from the sandbox" not in json.dumps(rows)
    content = client.get(f"/artifacts/{artifact.id}/content")
    assert content.status_code == 200
    assert content.content == b"line from the sandbox stdout\n"


def test_tool_output_without_run_ownership_is_not_listed(client: TestClient) -> None:
    """反证臂：同一制品去掉 `run:` 归属 ⇒ 列表里没有它（旧缺陷的形态）。"""
    store = FakeArtifactStore()
    _deps(client).artifacts = store
    run_id = _seed_run(client)
    artifact = _tool_output(["task:session-abc"])
    store.put(artifact, b"line from the sandbox stdout\n")
    assert client.get(f"/runs/{run_id}/artifacts").json() == []


def test_a_non_tool_artifact_with_a_run_ref_still_needs_registration(
    client: TestClient,
) -> None:
    """`run:` 面**只为工具产物**开（GOAL-119 EC-05 的契约不因此放宽）。

    审计 / 报告一类的制品带 `run:` 引用是常态（它们本来就这么写来源）；若列表仅凭
    `run:` 就放行它们，「可见性来自证据登记」那条既有契约会静默失效 ⇒ 这里钉住：
    没有登记 ⇒ 不可见。
    """
    store = FakeArtifactStore()
    _deps(client).artifacts = store
    run_id = _seed_run(client)
    payload = b'{"note": "audit"}'
    store.put(
        Artifact(
            id=f"{run_id}:iteration_audit:report:2",
            digest=Digest.of_bytes(payload),
            size_bytes=len(payload),
            media_type="application/json",
            source_refs=[f"run:{run_id}", "phase:report"],
            classification="iteration_audit",
        ),
        payload,
    )
    assert client.get(f"/runs/{run_id}/artifacts").json() == []


def test_tool_output_second_segment_task_is_recognized(client: TestClient) -> None:
    """`tool-output:{task_id}:…` 的**第二段**是本 run 的投影任务 ⇒ 也进列表。"""
    store = FakeArtifactStore()
    _deps(client).artifacts = store
    run_id = _seed_run(client)
    task_id = str(ID.generate().value)
    _deps(client).projection = _Projection([task_id])
    payload = b"stdout of a run-chain tool\n"
    artifact = Artifact(
        id=f"tool-output:{task_id}:code_execute:stdout",
        digest=Digest.of_bytes(payload),
        size_bytes=len(payload),
        media_type="text/plain",
        classification="tool-output",
    )
    store.put(artifact, payload)
    rows = client.get(f"/runs/{run_id}/artifacts").json()
    assert [row["id"] for row in rows] == [artifact.id]


class _Projection:
    """只回答 `list_tasks`：路由只读 `task.id.value`（`_run_task_ids`）。"""

    def __init__(self, task_ids: list[str]) -> None:
        self._task_ids = task_ids

    def list_tasks(self, run_id: str) -> list[tuple[Any, Any]]:
        return [(SimpleNamespace(id=ID(task_id)), None) for task_id in self._task_ids]


def test_tombstoned_artifact_content_is_410(client: TestClient) -> None:
    store = FakeArtifactStore()
    payload = _content()
    store.put(_artifact("t-2:gone", payload), payload)
    _deps(client).artifacts = store
    # 合法流转：STAGED→VERIFIED→ACTIVE→DELETED_TOMBSTONE（retention 路径同构）
    store.mark("t-2:gone", ArtifactState.VERIFIED)
    store.mark("t-2:gone", ArtifactState.ACTIVE)
    store.delete("t-2:gone")
    meta = client.get("/artifacts/t-2:gone")
    assert meta.json()["state"] == "DELETED_TOMBSTONE"
    content = client.get("/artifacts/t-2:gone/content")
    assert content.status_code == 410


def test_oversized_artifact_is_413(client: TestClient) -> None:
    store = FakeArtifactStore()
    payload = _content()
    oversized = _artifact("t-3:big", payload, size_bytes=10 * 1024 * 1024 + 1)
    store.put(oversized, payload)
    _deps(client).artifacts = store
    response = client.get("/artifacts/t-3:big/content")
    assert response.status_code == 413


def test_binary_media_downloads_not_inline(client: TestClient) -> None:
    store = FakeArtifactStore()
    payload = b"\x89PNG fake"
    artifact = Artifact(
        id="t-4:blob",
        digest=Digest.of_bytes(payload),
        size_bytes=len(payload),
        media_type="application/octet-stream",
    )
    store.put(artifact, payload)
    _deps(client).artifacts = store
    response = client.get("/artifacts/t-4:blob/content")
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["content-type"].startswith("application/octet-stream")


def _put_text(store: FakeArtifactStore, artifact_id: str, text: str) -> None:
    payload = text.encode("utf-8")
    store.put(_artifact(artifact_id, payload), payload)


def test_artifact_diff_reports_line_changes(client: TestClient) -> None:
    """两侧都是 persisted 制品：文本变更给出行级 diff（PLAN-047）。"""
    store = FakeArtifactStore()
    _put_text(store, "t-5:v1", '{"a": 1}\n')
    _put_text(store, "t-5:v2", '{"a": 2}\n{"b": 3}\n')
    _deps(client).artifacts = store
    response = client.get("/artifacts/t-5:v1/diff/t-5:v2")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["available"] is True
    assert body["identical"] is False
    assert body["comparison"] == "ARTIFACT_CONTENT"
    assert body["stats"]["added"] >= 1 and body["stats"]["removed"] >= 1
    assert any(line["kind"] == "ADDED" and '"b": 3' in line["text"] for line in body["lines"])


def test_artifact_diff_same_digest_is_identical(client: TestClient) -> None:
    store = FakeArtifactStore()
    _put_text(store, "t-6:v1", "same\n")
    _put_text(store, "t-6:v2", "same\n")
    _deps(client).artifacts = store
    body = client.get("/artifacts/t-6:v1/diff/t-6:v2").json()
    assert body["identical"] is True
    assert body["lines"] == []
    assert body["reason"] is None


def test_artifact_diff_binary_is_unavailable_with_reason(client: TestClient) -> None:
    """二进制不是错误：200 + available=false + reason（不伪造"看起来一样"）。"""
    store = FakeArtifactStore()
    payload = b"\x00\x01PNG\xff"
    store.put(_artifact("t-7:blob-a", payload), payload)
    store.put(_artifact("t-7:blob-b", payload + b"\x02"), payload + b"\x02")
    _deps(client).artifacts = store
    body = client.get("/artifacts/t-7:blob-a/diff/t-7:blob-b").json()
    assert body["available"] is False
    assert body["reason"] == "NOT_TEXT"
    assert body["lines"] == []


def test_artifact_diff_unknown_side_is_404_and_missing_store_503(client: TestClient) -> None:
    store = FakeArtifactStore()
    _put_text(store, "t-8:v1", "x\n")
    _deps(client).artifacts = store
    assert client.get("/artifacts/t-8:v1/diff/ghost").status_code == 404
    assert client.get("/artifacts/ghost/diff/t-8:v1").status_code == 404
    _deps(client).artifacts = None
    assert client.get("/artifacts/t-8:v1/diff/t-8:v1").status_code == 503


def test_iteration_audit_is_retrievable_from_the_artifact_read_face(client: TestClient) -> None:
    """GOAL-118 EC-02：真实重入写出的 `iteration_audit` 能从制品读面取回（元数据 + 正文）。

    这条补的是「制品在场但读面取不回来」：审计由执行面写进同一个 ArtifactStore，
    读面按 id 直接取；分类、触发词与逐字判词都必须可读。
    """
    from packages.application.run_orchestration.back_edges_runtime import (
        PhaseRejection,
        write_iteration_audit,
    )
    from packages.domain.protocols import BackEdgeWhen

    store = FakeArtifactStore()
    _deps(client).artifacts = store
    run_id = _seed_run(client)
    report_id = f"{run_id}:research_report"
    before = {report_id: "the body cites [1] only"}
    _put_report_version(store, run_id, "the body cites [1] and [2]")
    rejection = PhaseRejection(
        phase_id="report",
        trigger=BackEdgeWhen.GATE_REJECTED,
        verdict_id=f"{run_id}:phase_rejection:report:1",
        verdict_text="reference [2] is never cited in the body",
        task_id="t-1",
    )
    artifact = write_iteration_audit(
        store,
        run_id=run_id,
        rejection=rejection,
        iteration=2,
        goto="manuscript",
        before=before,
    )

    meta = client.get(f"/artifacts/{artifact.id}")
    assert meta.status_code == 200, meta.text
    assert meta.json()["classification"] == "iteration_audit"
    body = client.get(f"/artifacts/{artifact.id}/content").json()
    assert body["trigger"] == "gate_rejected"
    assert body["verdict_text"] == "reference [2] is never cited in the body"
    assert body["changes"], "重入必须带可复核的改动清单"
    assert body["changes"][0]["added_citations"] == [2]
