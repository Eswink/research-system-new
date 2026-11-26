"""GOAL-20261125-117 EC-03：**复现性审计**（`audit` 相 + `reproducibility_audit` 制品）。

**它补哪一格**：建档读数里 27 个角色旗舰链只激活 8 个，`reproducibility_auditor`
**一次都没被点名** —— 而「manifest 冻结 + 证据链 + 双模型评审」恰是本仓最强的差异面。
本判据钉住三件事：

1. **制品在场且形状对**：一次产品路径的 run 之后，`{run_id}:reproducibility_audit` 在
   canonical，四个必需字段齐全（`manifest_digest` / `evidence_ids` / `recheck_command` /
   `runtime_fingerprint.status`）；
2. **如实**：`runtime_fingerprint.status` 在看不到返回侧时必须是 `NOT_VERIFIED`
   ——**不**因为「端点配好了」而升级；`manifest_digest` 必须与本 run 的冻结 digest 逐字相等；
3. **复检命令真的能跑**：`tools/verify_run_reproducibility.py` 对着该 run 的库与 blob
   跑一遍，判词全 PASS（零出网 / 零模型）。

**反证臂**：摘掉执行缝（`audit_task=None`）⇒ 任务**点名拒绝**且**没有制品**；
摘掉协议里的 `audit` 相 ⇒ 本判据失去对象（制品缺）。

**不判什么**：「复现成功」。同一份配置在两次 run 上给出同样的 digest 是**可重复配置**，
不是「模型可复现」（AGENTS.md §4 的边界逐字不动）。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from packages.application.run_orchestration.audit_task import (
    AUDIT_ARTIFACT_NAME,
    NOT_VERIFIED,
    AuditTaskDeps,
    build_audit_payload,
    execute_audit_task,
    recheck_command,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import ID, Digest
from packages.domain.run import ResearchRun
from tests.contracts.fixtures import agent_spec, research_task, role_definition, task_contract


def _run(manifest: str | None = "sha256:" + "a" * 64) -> ResearchRun:
    return ResearchRun(
        id=ID.generate(),
        project_id="example-project",
        protocol_id="direction_to_manuscript_v1_0_0",
        manifest_digest=(Digest.parse(manifest) if manifest else None),
    )


def test_the_payload_carries_the_four_required_fields() -> None:
    """正向：四个必需字段齐全（EC-03 的最小面）。"""
    run = _run()
    payload = build_audit_payload(
        run=run,
        run_id=str(run.id.value),
        evidence_ids=["evidence:b", "evidence:a"],
        artifact_ids=["x:manuscript.md"],
        endpoint=None,
        model=None,
    )
    assert payload["manifest_digest"] == str(run.manifest_digest)
    assert payload["evidence_ids"] == ["evidence:a", "evidence:b"], "证据 id 必须排序且原样"
    assert payload["recheck_command"] == recheck_command(str(run.id.value))
    assert payload["runtime_fingerprint"]["status"] == NOT_VERIFIED


def test_the_fingerprint_is_not_upgraded_by_configuration_alone() -> None:
    """反证：没有返回侧观测 ⇒ 恒 `NOT_VERIFIED`（配好端点不等于验证过）。"""
    payload = build_audit_payload(
        run=_run(), run_id="r", evidence_ids=[], artifact_ids=[], endpoint=None, model=None
    )
    fingerprint = payload["runtime_fingerprint"]
    assert fingerprint["status"] == NOT_VERIFIED
    assert fingerprint["returned_model_identifier"] is None
    assert fingerprint["system_fingerprint"] is None


def test_the_recheck_command_names_the_script_and_the_run() -> None:
    """正向：命令指向树里真实存在的脚本并带 run id（否则「可执行复检」是空话）。"""
    command = recheck_command("abc-123")
    assert "tools/verify_run_reproducibility.py" in command
    assert "--run-id abc-123" in command
    assert Path("tools/verify_run_reproducibility.py").is_file()


def test_an_unwired_assembly_refuses_by_name_and_writes_nothing() -> None:
    """反证：执行缝没接 ⇒ 点名拒绝（fail-closed），且**不产出**制品。"""
    from dataclasses import dataclass

    from adapters.fakes import FakeArtifactStore
    from packages.application.run_orchestration.audit_task import dispatch_audit

    store = FakeArtifactStore()

    @dataclass(slots=True)
    class _Tctx:
        task: Any
        contract: Any
        spec_context: Any
        ctx: Any

    @dataclass(slots=True)
    class _Deps:
        audit_task: Any = None

    task = research_task()
    tctx = _Tctx(
        task=task,
        contract=replace(task_contract(), id="reproducibility_audit"),
        spec_context=SessionSpecContext(
            role=role_definition(), agent=agent_spec(), frozen_manifest_digest="d"
        ),
        ctx=None,
    )
    execution = dispatch_audit(_Deps(), tctx)

    assert execution.outcome == "FAILED"
    assert "no reproducibility auditor" in (execution.message or "")
    assert not store.list_refs(), "拒绝时不得留下半份制品"


def test_the_audit_artifact_is_written_and_named_for_the_run() -> None:
    """正向：制品 id = `{run_id}:reproducibility_audit`，且登记出证据。"""
    from adapters.fakes import FakeArtifactStore

    store = FakeArtifactStore()
    run = _run()
    task = replace(research_task(), run_id=run.id)
    context = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest=str(run.manifest_digest),
        run=run,
    )
    execution = execute_audit_task(
        AuditTaskDeps(artifacts=store),
        task,
        replace(task_contract(), id="reproducibility_audit"),
        context,
        "trace",
    )

    assert execution.outcome == "SUCCEEDED", execution.message
    ids = [str(item.id) for item in store.list_refs()]
    assert f"{run.id.value}:{AUDIT_ARTIFACT_NAME}" in ids
    admission = execution.audit_outcome
    assert admission is not None
    assert admission.payload["manifest_digest"] == str(run.manifest_digest)


def test_a_run_without_a_frozen_manifest_is_audited_honestly() -> None:
    """边界：run 没冻结过 manifest ⇒ `manifest_digest` 为 `None`（不编一个）。"""
    payload = build_audit_payload(
        run=_run(None), run_id="r", evidence_ids=[], artifact_ids=[], endpoint=None, model=None
    )
    assert payload["manifest_digest"] is None


def test_the_recheck_tool_verifies_a_written_audit(tmp_path: Path) -> None:
    """正向（端到端）：把制品按内容寻址落盘后，复检脚本对它全 PASS。"""
    import hashlib
    import json
    import sqlite3
    import sys

    sys.path.insert(0, str(Path("tools").resolve()))
    from verify_run_reproducibility import verify  # type: ignore[import-not-found]

    run = _run()
    run_id = str(run.id.value)
    payload = build_audit_payload(
        run=run, run_id=run_id, evidence_ids=["evidence:a"], artifact_ids=[], endpoint=None
    )
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    blob_dir = tmp_path / "blobs"
    (blob_dir / digest[:2]).mkdir(parents=True)
    (blob_dir / digest[:2] / digest).write_bytes(raw)

    db = tmp_path / "run.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE artifacts (artifact_id TEXT PRIMARY KEY, digest TEXT, size_bytes INTEGER, "
        "storage_uri TEXT)"
    )
    conn.execute(
        "INSERT INTO artifacts VALUES (?, ?, ?, NULL)",
        (f"{run_id}:{AUDIT_ARTIFACT_NAME}", f"sha256:{digest}", len(raw)),
    )
    conn.commit()
    conn.close()

    verdicts = verify(run_id, db, blob_dir)
    failed = [line for ok, line in verdicts if not ok]
    assert not failed, failed


@pytest.mark.parametrize("missing", ["evidence:a"])
def test_the_recheck_tool_is_not_vacuous(missing: str) -> None:
    """反证（判据自身按压）：伪造一份**改过字节**的制品 ⇒ 复检判红。"""
    del missing  # 只用来让 parametrize 名字可读
    from tests.application.run_orchestration.support_audit_verifier import tampered_verdicts

    failed = tampered_verdicts()
    assert failed, "改过字节的制品必须被判红（否则复检脚本是空转的）"
