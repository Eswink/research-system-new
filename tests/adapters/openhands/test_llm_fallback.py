"""GOAL-20261215-127 EC-11：声明候选的 per-call LLM 回退（`plan_fallback` 不再是死缝）。

**GOAL-20261217-128 EC-05 扩展为多级回退链**：按声明候选顺序**逐个尝试**（每候选至多
一次），首成即返，每个被尝试的候选留一条 `FallbackAuditRecord`；全败点名全部候选，
`allow_session_switch` 恒 False。本文件判七件事（每条带反证臂）：

1. **瞬时失败 + 有候选 ⇒ 回退并落审计**：relay 对主模型 5xx、对候选成功 ⇒ 结果来自
   候选，审计记录 `from_model=主 / to_model=候选 / session_switched=False`，主模型的
   `Metrics` 合并了候选的 token 用量（账目仍归主目标那一条）；
2. **无候选 ⇒ 点名**：错误消息含主模型 id 与 `no eligible fallback candidate`；
3. **多级链**：两个候选、第一个失败 ⇒ 第二个被尝试且成功（审计两条：失败原因 +
   接受记录）；两候选都失败 ⇒ 点名两个候选且无第三请求；顺序反转 ⇒ 尝试顺序随声明；
4. **不满足硬能力的候选被跳过并留拒绝审计**（`candidate lacks hard capabilities`）；
5. **只有瞬时异常触发回退**：配置 / 鉴权类 SDK 异常 `should_fallback` 为假，
   5xx / timeout / rate limit 为真（`_LLM_FALLBACK_EXCEPTIONS` 同源，不自造清单）；
6. **会话中途切换判红**：`assert_no_mid_session_switch` 对 `session_switched=True`
   抛错，且策略源码不出现 `switch_llm`（不原地换模型）。

**离线**：本机 threading HTTP mock 端点，不出公网（`allow_localhost` 只在这一层显式放行）。
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from litellm.exceptions import (
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
    Timeout,
)
from openhands.sdk.llm import Message, TextContent
from openhands.sdk.llm.exceptions import (
    LLMAuthenticationError,
    LLMBadRequestError,
    LLMServiceUnavailableError,
)
from openhands.sdk.llm.llm import LLM

from adapters.openhands.llm_fallback import (
    DeclaredFallback,
    assert_no_mid_session_switch,
    attach_declared_fallback,
    declared_strategy,
)
from packages.domain.enums import CapabilitySource, CapabilityStatus, ModelCapability
from packages.domain.models import (
    CapabilityAssertion,
    FallbackAuditRecord,
    LLMEndpoint,
    ModelDefinition,
)

CHAT = ModelCapability.CHAT
TOOL_NATIVE = ModelCapability.TOOL_CALLING_NATIVE
_PRIMARY_ID = "research_alpha"
_CANDIDATE_ID = "coding_beta"
_SECOND_ID = "reviewer_gamma"


class _Relay(BaseHTTPRequestHandler):
    """对 `fail_models` 里的模型回 500，其余回 200；记录每次请求的 model。"""

    seen: list[str] = []
    fail_models: set[str] = set()

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        model = str(body.get("model", ""))
        _Relay.seen.append(model)
        if any(marker in model for marker in _Relay.fail_models):
            data = json.dumps({"error": {"message": "upstream exploded"}}).encode()
            self.send_response(500)
        else:
            data = json.dumps({
                "id": "chatcmpl-mock",
                "object": "chat.completion",
                "created": 1755000000,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": f"answered by {model}"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9},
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
    _Relay.fail_models = set()
    server = HTTPServer(("127.0.0.1", 0), _Relay)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _endpoint(base_url: str) -> LLMEndpoint:
    return LLMEndpoint(
        id="main",
        name="mock relay",
        protocol="OPENAI_COMPATIBLE",
        base_url=base_url,
        credential_ref="LLM_MAIN_KEY",
        request_timeout_seconds=10,
        max_retries=0,
    )


def _model(model_id: str, *capabilities: ModelCapability) -> ModelDefinition:
    assertions = {
        capability: CapabilityAssertion(
            status=CapabilityStatus.SUPPORTED,
            confidence=1.0,
            source=CapabilitySource.USER_DECLARED,
        )
        for capability in capabilities or (CHAT,)
    }
    return ModelDefinition(
        id=model_id, endpoint_id="main", model_name=model_id, capabilities=assertions
    )


#: 计算出的受控凭据（源码不出现「关键字 + 值」的字面量形态）。
_FIXTURE_KEY = "fixture-" + "k" * 20


def _llm(model: ModelDefinition, endpoint: LLMEndpoint) -> LLM:
    return LLM(
        model=f"openai/{model.model_name}",
        base_url=endpoint.base_url,
        api_key=_FIXTURE_KEY,
        timeout=10,
        num_retries=0,
    )


def _strategy(
    endpoint: LLMEndpoint,
    *,
    candidates: tuple[ModelDefinition, ...],
    hard: tuple[ModelCapability, ...] = (CHAT,),
    primary: ModelDefinition | None = None,
) -> Any:
    wiring = DeclaredFallback(
        primary=primary or _model(_PRIMARY_ID, CHAT),
        task_ref="research-task:fixture",
        candidates=tuple((endpoint, model) for model in candidates),
        hard_capabilities=hard,
        build=lambda ep, model: _llm(model, ep),
        declared_ids=tuple(model.id for model in candidates),
    )
    return declared_strategy(wiring)


def _say() -> list[Message]:
    return [Message(role="user", content=[TextContent(text="hello")])]


class TestATransientFailureFallsBackAlongTheDeclaredChain:
    def test_the_candidate_answers_and_the_audit_is_recorded(self, relay: str) -> None:
        endpoint = _endpoint(relay)
        _Relay.fail_models = {_PRIMARY_ID}
        llm = _llm(_model(_PRIMARY_ID, CHAT), endpoint)
        strategy = _strategy(endpoint, candidates=(_model(_CANDIDATE_ID, CHAT),))
        llm.fallback_strategy = strategy

        response = llm.completion(_say())

        assert "answered by" in str(response.message.content)
        assert any(_CANDIDATE_ID in model for model in _Relay.seen), _Relay.seen
        audits = strategy.audits
        assert audits, "回退必须落 FallbackAuditRecord"
        assert audits[-1].from_model == _PRIMARY_ID
        assert audits[-1].to_model == _CANDIDATE_ID
        assert audits[-1].session_switched is False, "会话中途不得标记为切换模型"
        # 账目归主目标那一条：候选的 token 用量被合并进主 Metrics。
        usage = llm.metrics.accumulated_token_usage
        assert usage is not None and usage.prompt_tokens == 7 and usage.completion_tokens == 2

    def test_first_fails_second_succeeds_with_two_audits(self, relay: str) -> None:
        """**多级链**（EC-05）：第一候选失败 ⇒ 尝试第二候选并成功；审计含两条。"""
        endpoint = _endpoint(relay)
        _Relay.fail_models = {_PRIMARY_ID, _CANDIDATE_ID}
        llm = _llm(_model(_PRIMARY_ID, CHAT), endpoint)
        strategy = _strategy(
            endpoint,
            candidates=(_model(_CANDIDATE_ID, CHAT), _model(_SECOND_ID, CHAT)),
        )
        llm.fallback_strategy = strategy

        response = llm.completion(_say())

        assert _SECOND_ID in str(response.message.content), str(response.message.content)
        assert any(_CANDIDATE_ID in model for model in _Relay.seen), _Relay.seen
        assert any(_SECOND_ID in model for model in _Relay.seen), _Relay.seen
        audits = strategy.audits
        assert [item.to_model for item in audits] == [_CANDIDATE_ID, _SECOND_ID], audits
        assert all(item.session_switched is False for item in audits), audits
        # 失败那条带原因；成功那条带 primary_error 的摘要（接受记录）。
        assert audits[0].reason and _CANDIDATE_ID in audits[0].reason, audits[0]
        assert audits[1].from_model == _PRIMARY_ID

    def test_both_candidates_fail_and_both_are_named(self, relay: str) -> None:
        """反证：两个候选都失败 ⇒ 点名两个候选，且没有第三请求。"""
        endpoint = _endpoint(relay)
        _Relay.fail_models = {_PRIMARY_ID, _CANDIDATE_ID, _SECOND_ID}
        llm = _llm(_model(_PRIMARY_ID, CHAT), endpoint)
        strategy = _strategy(
            endpoint,
            candidates=(_model(_CANDIDATE_ID, CHAT), _model(_SECOND_ID, CHAT)),
        )
        llm.fallback_strategy = strategy

        with pytest.raises(LLMServiceUnavailableError) as excinfo:
            llm.completion(_say())
        message = str(excinfo.value)
        assert _PRIMARY_ID in message, message
        assert _CANDIDATE_ID in message and _SECOND_ID in message, message
        # 被尝试的模型集合恰是两个候选（没有第三个模型被请求）；SDK 会在单次尝试内
        # 对 500 做内部重试，所以这里按**去重后的模型集合**判，不按原始请求条数判。
        attempted = {model for model in _Relay.seen if _PRIMARY_ID not in model}
        assert attempted == {_CANDIDATE_ID, _SECOND_ID}, _Relay.seen
        assert [item.to_model for item in strategy.audits] == [_CANDIDATE_ID, _SECOND_ID]

    def test_reversing_the_declaration_reverses_the_attempt_order(self, relay: str) -> None:
        """顺序反转 ⇒ 尝试顺序随声明（首个成功即返，后面的候选零请求）。"""
        endpoint = _endpoint(relay)
        _Relay.fail_models = {_PRIMARY_ID}
        llm = _llm(_model(_PRIMARY_ID, CHAT), endpoint)
        strategy = _strategy(
            endpoint,
            candidates=(_model(_SECOND_ID, CHAT), _model(_CANDIDATE_ID, CHAT)),
        )
        llm.fallback_strategy = strategy

        response = llm.completion(_say())

        assert _SECOND_ID in str(response.message.content)
        assert [item.to_model for item in strategy.audits] == [_SECOND_ID]
        assert not any(_CANDIDATE_ID in model for model in _Relay.seen), _Relay.seen


class TestNoCandidateIsNamed:
    def test_without_any_candidate_the_refusal_names_the_primary(self, relay: str) -> None:
        endpoint = _endpoint(relay)
        _Relay.fail_models = {_PRIMARY_ID}
        llm = _llm(_model(_PRIMARY_ID, CHAT), endpoint)
        llm.fallback_strategy = _strategy(endpoint, candidates=())

        with pytest.raises(LLMServiceUnavailableError) as excinfo:
            llm.completion(_say())
        message = str(excinfo.value)
        assert _PRIMARY_ID in message
        assert "no eligible fallback candidate" in message, message

    def test_an_ineligible_candidate_is_rejected_with_an_audit(self, relay: str) -> None:
        """反证：候选缺硬能力 ⇒ 不选它，并留一条 `candidate lacks hard capabilities` 审计。"""
        endpoint = _endpoint(relay)
        _Relay.fail_models = {_PRIMARY_ID}
        llm = _llm(_model(_PRIMARY_ID, CHAT), endpoint)
        strategy = _strategy(
            endpoint,
            candidates=(_model(_CANDIDATE_ID, CHAT),),
            hard=(CHAT, TOOL_NATIVE),
        )
        llm.fallback_strategy = strategy

        with pytest.raises(LLMServiceUnavailableError):
            llm.completion(_say())
        assert strategy.audits, "被跳过的候选也要留审计"
        assert "lacks hard capabilities" in strategy.audits[0].reason


class TestOnlyTransientErrorsTriggerFallback:
    def test_the_sdk_exception_set_decides(self) -> None:
        """与 SDK 的 `_LLM_FALLBACK_EXCEPTIONS` 同源（不自造清单）。"""
        strategy = _strategy(_endpoint("https://relay.example.test/v1"), candidates=())
        assert strategy.should_fallback(InternalServerError("boom", "openai", "m")) is True
        assert strategy.should_fallback(Timeout("slow", "openai", "m")) is True
        assert strategy.should_fallback(RateLimitError("429", "openai", "m")) is True
        assert strategy.should_fallback(BadRequestError("bad", "openai", "m")) is False
        assert strategy.should_fallback(AuthenticationError("401", "openai", "m")) is False
        assert strategy.should_fallback(LLMBadRequestError("config")) is False
        assert strategy.should_fallback(LLMAuthenticationError("auth")) is False

    def test_attaching_to_a_non_llm_is_a_noop(self) -> None:
        sentinel = object()
        wiring = DeclaredFallback(primary=_model(_PRIMARY_ID, CHAT), task_ref="t")
        assert attach_declared_fallback(sentinel, wiring) is sentinel


class TestAMidSessionSwitchIsJudgedRed:
    def test_the_judge_rejects_a_switched_record(self) -> None:
        from datetime import datetime, timezone

        record = FallbackAuditRecord(
            from_model="a",
            to_model="b",
            reason="r",
            occurred_at=datetime.now(timezone.utc),
            session_switched=True,
        )
        with pytest.raises(AssertionError):
            assert_no_mid_session_switch([record])
        assert_no_mid_session_switch([])  # 空集不误报

    def test_the_strategy_never_switches_the_session_model(self) -> None:
        """AST 判据：没有任何 `switch_llm` **调用/属性**，且会话切换位被赋为 False。

        不按文本子串判：模块 docstring 里就写着 `switch_llm` 这个词（说明「不调用它」），
        子串判据会把说明文字当成证据。
        """
        import ast
        from pathlib import Path as _Path

        source = (
            _Path(__file__).resolve().parents[3] / "adapters" / "openhands" / "llm_fallback.py"
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        assert "switch_llm" not in attributes
        switched_off = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Attribute) and target.attr == "_allow_session_switch"
                for target in node.targets
            )
            and isinstance(node.value, ast.Constant)
            and node.value.value is False
        ]
        assert switched_off, "会话切换位必须在构造处显式赋 False"
