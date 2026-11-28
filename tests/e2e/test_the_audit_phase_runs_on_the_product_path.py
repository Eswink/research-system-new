"""GOAL-20261125-117 EC-03：**审计相在产品路径上真的被激活**（十二相里的 `audit`）。

**判据的两半**：

1. **产品路径**：走 `create_app(deps)` 跑一次完整链（离线 mock 中转站，与手稿 e2e 同一
   夹具），断言 `{run_id}:reproducibility_audit` 落在 canonical、内容可从
   `/artifacts/{id}/content` 取回，且四个必需字段齐全、`manifest_digest` 与本 run 的
   冻结 digest 逐字相等、`runtime_fingerprint.status` 是 `NOT_VERIFIED`（看不到返回侧）。
2. **反证（协议面）**：旗舰协议必须**点名**该相与 `reproducibility_auditor` 角色 ——
   摘掉相或摘掉角色名，本判据红（`audit` 就不是"被激活"，只是"存在过"）。

执行缝未接时的行为由
`test_audit_task.py` 里的 `test_an_unwired_assembly_refuses_by_name_and_writes_nothing`
钉住（点名拒绝 + 不产制品），与本判据合起来覆盖「摘掉它 ⇒ 制品缺」。

**不判什么**：「复现成功」（同一配置两次同 digest 是**可重复配置**，不是模型可复现）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.e2e.direction_to_manuscript_support import (
    VARIANT_A,
    ManuscriptRelayFixture,
    deps_for,
)
from tests.e2e.test_direction_to_manuscript_product_path import _run_once

PROTOCOL = Path("examples/protocols/direction_to_manuscript_v1.yaml")

pytestmark = pytest.mark.requires_docker
AUDIT = "reproducibility_audit"


def _protocol() -> dict[str, Any]:
    parsed: Any = yaml.safe_load(PROTOCOL.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict), "protocol YAML must be a mapping"
    return dict(parsed)


def test_the_flagship_protocol_names_the_auditor_and_the_phase() -> None:
    """反证（协议面）：`audit` 相在场、点名 `reproducibility_auditor`、产出审计制品。"""
    phases = {phase["id"]: phase for phase in _protocol()["phases"]}
    assert "audit" in phases, "旗舰协议必须新增 `audit` 相（GOAL-117 EC-03）"
    phase = phases["audit"]
    roles = {item["role"] for item in phase["required_roles"]}
    assert "reproducibility_auditor" in roles, roles
    assert AUDIT in phase.get("outputs", []), phase.get("outputs")
    assert phase.get("strategy") == "deterministic", (
        "审计必须是确定性执行体：内容全是事实，模型来写会引入不可核的散文"
    )
    # 相集顺序：`audit` 必须在 `report` 之后（它审的是整条 run 的终态事实）。
    ids = [item["id"] for item in _protocol()["phases"]]
    assert ids.index("audit") == len(ids) - 1 and ids.index("report") < ids.index("audit")


def test_the_audit_artifact_comes_out_of_the_product_entry() -> None:
    """正向：产品路径的一次 run 里审计制品在场、字段齐全、值如实。"""
    with ManuscriptRelayFixture() as relay:
        deps, _offline = deps_for(relay, (VARIANT_A[1],), VARIANT_A[0])
        run = _run_once(deps, "goal117-audit")
        run_id = str(run["id"])
        ids = [str(item) for item in run["artifact_ids"]]
        assert any(item.endswith(f":{AUDIT}") for item in ids), sorted(ids)
        body = run[f"body:{AUDIT}"]
        assert body is not None, "审计制品必须能从 `/artifacts/{id}/content` 取回"
        payload = json.loads(body)
        assert payload["manifest_digest"] == run.get("manifest_digest"), (
            "审计必须锚在本 run 冻结的 manifest digest 上",
            payload.get("manifest_digest"),
            run.get("manifest_digest"),
        )
        assert isinstance(payload["evidence_ids"], list)
        assert payload["recheck_command"].endswith(f"--run-id {run_id}")
        assert payload["runtime_fingerprint"]["status"] == "NOT_VERIFIED", (
            "看不到返回侧就必须如实写 NOT_VERIFIED（不得升级成已验证）"
        )


def test_a_run_state_is_succeeded_so_the_audit_phase_really_ran() -> None:
    """边界：`audit` 之后的终态是 `SUCCEEDED`（相被真的执行过，不是被跳过）。"""
    with ManuscriptRelayFixture() as relay:
        deps, _offline = deps_for(relay, (VARIANT_A[1],), VARIANT_A[0])
        run = _run_once(deps, "goal117-audit-state")
    assert run["state"] == "SUCCEEDED", (run["state"], run.get("message"))


if __name__ == "__main__":  # pragma: no cover - 手工复跑入口
    raise SystemExit(pytest.main([__file__]))
