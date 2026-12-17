"""GOAL-20261215-127 EC-11 的产品路径判据：瞬时失败 ⇒ 按声明候选回退、审计进事件链。

（GOAL-20261217-128 EC-05 起回退链按声明顺序逐个候选尝试、每候选至多一次；本文件的
单候选用例语义不变。）

**它补哪一格**：策略单测（`tests/adapters/openhands/test_llm_fallback.py`）证明 SDK 层的
「一次回退 + 审计」，本文件证明它在**产品路径**上被接起来：`session_resolution` 把 profile
的 `fallback` 解析进 spec → `session_llm_factory` 挂上策略 → 真 adapter 真会话 → 审计随
`model.resolved` 落 canonical 事件链。

**成对两臂**（同一装配，只改 profile 有没有声明候选）：

- **有候选**：主目标对 mock 端点 5xx、候选成功 ⇒ run 照样 `SUCCEEDED`，事件链有一条
  `model.resolved`，审计 `from_model=research_alpha / to_model=fallback_model /
  session_switched=False`，候选端点**恰被请求一次**；
- **无候选**：同一 5xx ⇒ run `FAILED`，失败正文**点名**主模型与
  `no eligible fallback candidate`（不是被历史的 `retry budget exhausted` 抹掉），
  候选模型**零请求**。

**离线**：本机 threading HTTP mock 端点（不出公网），localhost 由测试装配显式放行。
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient

from packages.domain.enums import (
    CapabilitySource,
    CapabilityStatus,
    ModelBindingMode,
    ModelCapability,
)
from packages.domain.models import CapabilityAssertion, ModelDefinition
from packages.domain.roles import AgentBinding
from tests.e2e.live_run_support import openhands_deps as _openhands_deps
from tests.e2e.live_run_support import run_failures as _failures
from tests.e2e.live_run_support import start_run as _start

#: 主目标模型名（目录里 `research_strong.primary` = `research_alpha` 的 model_name）。
_PRIMARY_MARKER = "deepseek-v4.1-flash"
#: 候选模型名（本文件新增的目录条目；与主目标**不同名**，端点才能区分两条腿）。
_FALLBACK_MARKER = "fallback-model-x"
_FALLBACK_ID = "fallback_model"


class _Relay(BaseHTTPRequestHandler):
    """主目标先 5xx、候选成功之后全部 200 的最小 OpenAI-compatible 端点。"""

    seen: list[str] = []
    fail_primary: bool = True
    fallback_seen: int = 0

    def do_GET(self) -> None:  # noqa: N802
        payload = json.dumps({"data": [{"id": "relay-model", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        model = str(body.get("model", ""))
        _Relay.seen.append(model)
        failing = _Relay.fail_primary and _PRIMARY_MARKER in model and _Relay.fallback_seen == 0
        if failing:
            data = json.dumps({"error": {"message": "upstream exploded"}}).encode()
            self.send_response(500)
        else:
            if _FALLBACK_MARKER in model:
                _Relay.fallback_seen += 1
            data = json.dumps({
                "id": "chatcmpl-mock",
                "object": "chat.completion",
                "created": 1755000000,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "Done."},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
            }).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


@pytest.fixture
def relay() -> Iterator[str]:
    _Relay.seen = []
    _Relay.fail_primary = True
    _Relay.fallback_seen = 0
    server = HTTPServer(("127.0.0.1", 0), _Relay)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _fallback_model() -> ModelDefinition:
    """候选模型：声明 Role 要求的硬能力（CHAT + 原生工具调用）。"""
    supported = {
        capability: CapabilityAssertion(
            status=CapabilityStatus.SUPPORTED,
            confidence=1.0,
            source=CapabilitySource.USER_DECLARED,
        )
        for capability in (ModelCapability.CHAT, ModelCapability.TOOL_CALLING_NATIVE)
    }
    return ModelDefinition(
        id=_FALLBACK_ID, endpoint_id="main", model_name=_FALLBACK_MARKER, capabilities=supported
    )


def _deps_with_declaration(relay: str, *, declare: bool) -> Any:
    """同一装配，只改 `research_strong` 有没有声明候选（其余字段逐字不变）。"""
    deps = _openhands_deps(relay, map_tools=True)
    context = deps.preflight_override
    assert context is not None
    catalog = context.catalog
    profile = replace(
        catalog.model_profiles["research_strong"],
        fallback=[_FALLBACK_ID] if declare else [],
    )
    rebound = replace(
        catalog.agents["domain_a"],
        model_binding=AgentBinding(ModelBindingMode.MODEL_PROFILE, "research_strong"),
    )
    deps.preflight_override = replace(
        context,
        catalog=replace(
            catalog,
            endpoints={
                **catalog.endpoints,
                "main": replace(catalog.endpoints["main"], max_retries=0),
            },
            models={**catalog.models, _FALLBACK_ID: _fallback_model()},
            model_profiles={**catalog.model_profiles, "research_strong": profile},
            agents={**catalog.agents, "domain_a": rebound},
        ),
    )
    return deps


def _run(deps: Any) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    from services.api.app import create_app

    with TestClient(create_app(deps)) as client:
        run = _start(client)
        failures = _failures(client, run["id"])
        events: list[dict[str, Any]] = client.get(f"/runs/{run['id']}/events").json()
    return run, failures, events


def test_a_transient_primary_failure_falls_back_once_and_the_audit_is_canonical(
    relay: str,
) -> None:
    deps = _deps_with_declaration(relay, declare=True)

    run, failures, events = _run(deps)

    assert run["state"] == "SUCCEEDED", (run, failures)
    resolved = [event for event in events if event["type"] == "model.resolved"]
    assert resolved, [event["type"] for event in events]
    audits = resolved[-1]["payload"]["fallback_audits"]
    assert audits[0]["from_model"] == "research_alpha", audits
    assert audits[0]["to_model"] == _FALLBACK_ID, audits
    assert audits[0]["session_switched"] is False, audits
    assert audits[0]["manifest_policy"] == ("fallback_allowed_when_hard_capabilities_satisfied"), (
        audits
    )
    fallback_requests = [model for model in _Relay.seen if _FALLBACK_MARKER in model]
    assert len(fallback_requests) == 1, ("回退只允许一次", _Relay.seen)


def test_without_a_declared_candidate_the_primary_failure_is_named(relay: str) -> None:
    deps = _deps_with_declaration(relay, declare=False)

    run, failures, _events = _run(deps)

    assert run["state"] == "FAILED", run
    joined = "\n".join(failures)
    assert "no eligible fallback candidate" in joined, joined
    assert "research_alpha" in joined, joined
    assert not any(_FALLBACK_MARKER in model for model in _Relay.seen), _Relay.seen
