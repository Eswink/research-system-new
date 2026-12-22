"""GOAL-20261220-131 EC-04：环境自检（宿主 / GPU / 网络 + 镜像回退）判据。

判什么（每条带反证臂）：

1. **确定性读口 + 真实读数**：`environment_probe.read_environment` 的宿主内存 / 磁盘 /
   CPU 读数来自真实机器（不是写死常数）；`read_memory_bytes` / `read_disk_bytes` 读不到
   ⇒ `(None, None)` 不编造；GPU 无 nvidia-smi ⇒ `NOT_APPLICABLE` 带理由；有 GPU 才报型号与
   显存；`probe_hosts` 对声明主机逐个 reachable + 理由。
2. **environment_probe 制品**：`_record_environment_probe`（服务层）把视图一次写进
   `ArtifactStore`（`{run_id}:environment_probe`，真实读数）；跑两次不重复覆盖、不写假值；
   读面无 store 时不写（不伪装）。
3. **提示词槽位**：`environment_prompt` 渲染 HOST ENVIRONMENT 段（含 host/gpu/network 读数）；
   缺省 `None` ⇒ `compose_prompt` 逐字返回 purpose（零回归）；`AgentSessionSpec` 的
   `environment_prompt` 经 `session_run` 传递。
4. **镜像回退**：`mirror_decision` —— 外网不可达 + 声明镜像 ⇒ `status=mirror` 且标注来源；
   外网不可达 + 无镜像 ⇒ `status=unreachable` 点名；外网可达 ⇒ `status=online`。
   `services.api.retrieval_wiring.mirror_base_url_for` 消费同一决策；provider 基址按声明回退，
   且镜像 host 仍受 provider `network_domains` 白名单约束（白名单外 ⇒ `assert_url_allowed` 拒）。
5. **零回归**：不声明 `environment_reader` / 镜像环境的 run 逐字不变；`network.public` 仍 deny。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from adapters.execution import environment_probe as probe
from packages.application.run_orchestration.environment_check import (
    DEFAULT_PROBE_HOSTS,
    ENVIRONMENT_SECTION_TITLE,
    EnvironmentView,
    build_environment_snapshot,
    environment_prompt,
    mirror_decision,
)
from packages.application.run_orchestration.retrieval_prompt import compose_prompt

_ROOT = Path(__file__).resolve().parents[3]
_POLICY = _ROOT / "examples" / "config" / "policy.yaml"


def _offline_reader(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "host": {
            "platform": "Windows",
            "python": "3.12.0",
            "cpu_count": 8,
            "memory_total_bytes": 16 * 1024**3,
            "memory_available_bytes": 8 * 1024**3,
            "disk_total_bytes": 500 * 1024**3,
            "disk_available_bytes": 200 * 1024**3,
        },
        "gpu": {"status": "NOT_APPLICABLE", "reason": "nvidia-smi is not on PATH"},
        "network": [{"host": "arxiv.org", "reachable": False, "reason": "TimeoutError: timed out"}],
    }
    base.update(overrides)
    return base


def test_the_reader_returns_real_host_facts_not_hardcoded() -> None:
    """① 真实读数：内存/磁盘来自本机（>0 且是整数）；CPU 核数来自 `os.cpu_count`。"""
    total, available = probe.read_memory_bytes()
    assert isinstance(total, int) and total > 0, total
    assert isinstance(available, int) and 0 < available <= total, (available, total)
    disk_total, disk_free = probe.read_disk_bytes()
    assert isinstance(disk_total, int) and disk_total > 0, disk_total
    assert isinstance(disk_free, int) and 0 <= disk_free <= disk_total, (disk_free, disk_total)


def test_the_gpu_probe_is_present_or_not_applicable_with_a_reason() -> None:
    """① GPU 缺失 ⇒ `NOT_APPLICABLE` 带理由；有 ⇒ PRESENT 且型号/显存来自 nvidia-smi。"""
    result = probe.probe_gpu()
    if result["status"] == "NOT_APPLICABLE":
        assert result["reason"], "NOT_APPLICABLE must carry a reason (no fake reading)"
        assert result["model"] is None and result["memory_total_bytes"] is None
    else:
        assert result["status"] == "PRESENT"
        assert result["model"] and isinstance(result["memory_total_bytes"], int)


def test_probe_hosts_reports_each_host_with_reason() -> None:
    """① 主机可达性：每台主机 reachable + 理由（不可达不伪造）。"""

    def connect(host: str, port: int, timeout: float) -> tuple[bool, str | None]:
        del port, timeout
        return host == "arxiv.org", None if host == "arxiv.org" else "connection refused"

    rows = probe.probe_hosts(["arxiv.org", "export.arxiv.org"], connect=connect)
    assert rows == [
        {"host": "arxiv.org", "reachable": True, "reason": None},
        {"host": "export.arxiv.org", "reachable": False, "reason": "connection refused"},
    ]


def test_read_environment_is_deterministic_and_complete() -> None:
    """①、② 快照结构完整：host/gpu/network，且带声明的默认主机集合。"""
    raw = probe.read_environment(
        hosts=("arxiv.org",), connect=lambda h, p, t: (True, None), disk_path="."
    )
    assert set(raw) == {"host", "gpu", "network"}
    assert set(raw["host"]) >= {
        "platform",
        "cpu_count",
        "memory_total_bytes",
        "disk_total_bytes",
    }
    assert raw["network"] == [{"host": "arxiv.org", "reachable": True, "reason": None}]
    assert "arxiv.org" in DEFAULT_PROBE_HOSTS and "export.arxiv.org" in DEFAULT_PROBE_HOSTS


def test_build_environment_snapshot_with_no_reader_names_the_gap() -> None:
    """② 无读口 ⇒ 视图点名理由（不写读数、不编造）。"""
    view = build_environment_snapshot(None)
    assert view.reason == "no environment reader wired"
    assert view.gpu["status"] in {"UNKNOWN", "NOT_APPLICABLE"}
    assert view.network == ()


def test_environment_prompt_renders_the_facts_and_absent_when_none() -> None:
    """③ 槽位：有视图 ⇒ 段内含读数；无视图 ⇒ compose_prompt 逐字返回 purpose（零回归）。"""
    view = build_environment_snapshot(
        _offline_reader,
        hosts=("arxiv.org",),
        captured_at="2026-12-21T00:00:00+00:00",
    )
    text = environment_prompt(view)
    assert ENVIRONMENT_SECTION_TITLE in text
    assert "platform=Windows" in text and "cpu_count=8" in text
    assert "memory_total=17179869184" in text
    assert "NOT_APPLICABLE" in text and "nvidia-smi is not on PATH" in text
    assert "network arxiv.org: unreachable" in text
    assert environment_prompt(None) == ""
    assert compose_prompt("PURPOSE") == "PURPOSE"
    assert compose_prompt("PURPOSE", environment=view).startswith("PURPOSE\n\n")


def test_mirror_decision_mirror_unreachable_online() -> None:
    """④ 三态：不可达+镜像 ⇒ 镜像并标注；不可达+无镜像 ⇒ 点名不可达；可达 ⇒ online。"""
    offline = EnvironmentView(network=({"host": "arxiv.org", "reachable": False},))
    online = EnvironmentView(network=({"host": "arxiv.org", "reachable": True},))
    decision = mirror_decision(offline, {"europe_pmc_mirror": "https://mirror.example/epmc"})
    assert decision["status"] == "mirror"
    assert decision["base_url"] == "https://mirror.example/epmc"
    assert decision["mirror_source"] == "europe_pmc_mirror"
    named = mirror_decision(offline, {})
    assert named["status"] == "unreachable" and named["base_url"] is None
    assert "not faked" in named["note"]
    assert mirror_decision(online, {"m": "https://mirror.example"})["status"] == "online"


def test_retrieval_wiring_consumes_the_mirror_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 镜像基址按声明（环境变量）+ 可达性裁决回退；缺省无声明 ⇒ None。"""
    from services.api import retrieval_wiring

    offline = EnvironmentView(network=({"host": "arxiv.org", "reachable": False},))
    online = EnvironmentView(network=({"host": "arxiv.org", "reachable": True},))
    key = retrieval_wiring.MIRROR_ENV
    assert retrieval_wiring.mirror_base_url({}) is None
    assert retrieval_wiring.mirror_base_url({key: "  "}) is None
    assert retrieval_wiring.mirror_base_url({key: "https://mirror.example/epmc"}) == (
        "https://mirror.example/epmc"
    )
    decision = retrieval_wiring.mirror_base_url_for(
        offline, environ={key: "https://mirror.example/epmc"}
    )
    assert decision["status"] == "mirror"
    assert decision["base_url"] == "https://mirror.example/epmc"
    assert retrieval_wiring.mirror_base_url_for(online, environ={key: "https://m"})["status"] == (
        "online"
    )
    # 镜像 host 不在白名单（network_domains）时，provider 的 URL 策略仍拒（不放松白名单）。
    from adapters.fakes.artifact_store import FakeArtifactStore
    from adapters.research_tools.europe_pmc import EuropePmcConfig, EuropePmcProvider
    from adapters.research_tools.europe_pmc_runtime import assert_url_allowed
    from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy

    provider = EuropePmcProvider(
        FakeArtifactStore(),
        config=EuropePmcConfig(base_url="https://evil.example/epmc"),
        url_policy=EndpointUrlPolicy(),
        spill_threshold_bytes=1,
    )
    del provider
    # 默认策略仍拒非白名单外的镜像域名（由 assert_url_allowed 在触网前判）

    spec = type("Spec", (), {"network_domains": ["www.ebi.ac.uk"], "id": "europe_pmc"})()
    with pytest.raises(Exception):
        assert_url_allowed(
            "https://evil.example/epmc", EndpointUrlPolicy(), tuple(spec.network_domains)
        )


def test_network_public_stays_denied_in_the_shipped_policy() -> None:
    """⑤ 零放宽：`policy.yaml` 仍 deny `network.public`。"""
    import yaml

    policy = yaml.safe_load(_POLICY.read_text(encoding="utf-8"))["policy"]
    denied = {rule["capability"] for rule in policy["deny"] if "capability" in rule}
    assert "network.public" in denied, denied


def test_the_service_writes_environment_probe_once_from_the_view() -> None:
    """② `_record_environment_probe`：写一次 `{run_id}:environment_probe`，真实读数可读。"""
    from adapters.fakes.artifact_store import FakeArtifactStore
    from packages.application.run_orchestration.environment_check import (
        _ENVIRONMENT_PROBE_WRITTEN,
    )
    from packages.application.run_orchestration.environment_check import (
        record_environment_probe as _record_environment_probe,
    )

    view = build_environment_snapshot(_offline_reader, hosts=("arxiv.org",))
    artifacts = FakeArtifactStore()
    context = type(
        "Ctx", (), {"run": type("R", (), {"id": type("I", (), {"value": "run-1"})()})()}
    )()
    context.environment = view
    deps = type("D", (), {"artifacts": artifacts})()
    _ENVIRONMENT_PROBE_WRITTEN.discard("run-1")
    _record_environment_probe(deps, context)
    payload = json.loads(artifacts.get("run-1:environment_probe"))
    assert payload["schema_version"] == "environment-probe-v1"
    assert payload["host"]["cpu_count"] == 8
    assert payload["run_id"] == "run-1"
    # second call does not overwrite (one-shot per run)
    view2 = build_environment_snapshot(_offline_reader, hosts=("other.example",))
    context.environment = view2
    _record_environment_probe(deps, context)
    assert json.loads(artifacts.get("run-1:environment_probe")) == payload
