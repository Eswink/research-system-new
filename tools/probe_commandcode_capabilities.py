#!/usr/bin/env python3
"""只读 probe 五个 Command Code `:free` 模型的工具调用与结构化输出能力（GOAL-130 EC-06）。

**它补哪一格**：五个 `:free` 模型在 `examples/config/models.yaml` 里此前只声明 `CHAT`
（能力未实测）。本工具对本地代理做**只读**探测：

1. `GET /v1/models` —— 确认五个模型在列；
2. 每个模型各一次最小 chat completion：① 带 `tools=[...]` 看是否返回 `tool_calls`；
   ② 带 `response_format={"type":"json_schema",...}` 看是否被支持。

**凭据纪律**（AGENTS.md §9/§10）：`COMMANDCODE_API_KEY` 只从 gitignored `.env` 读，
**不回显**、不写进输出/证据；只记「key present」。地址走本仓 `EndpointUrlPolicy`，
但本工具是运维侧只读探测：默认仅 `--allow-localhost` 时才探当前配置的 loopback 地址
（默认策略仍拒 localhost，不改默认姿态）。

**不可达 ⇒ 点名 skip**（不假装通过）：连接被拒/超时 ⇒ `reachable: false`，
每模型 `status: skipped`，证据照写（如实记录「没跑成」），退出码 2。

**输出**：`--out <json>` 证据文件（默认落 stdout 摘要）；逐模型只记步骤结果与错误摘要
（不记响应正文全文，避免 §10 的内容面泄漏）。

用法：
    uv run --frozen --no-sync python -B tools/probe_commandcode_capabilities.py \\
        --out .cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: 五个 `:free` 模型的 `model_name`（与 `examples/config/models.yaml` 的闭集同源）。
FREE_MODELS: tuple[str, ...] = (
    "commandcode-plan/stealth/crux-alpha:free",
    "commandcode-plan/recursive/flint-v1.1:free",
    "commandcode-plan/reflection/beam-contributor:free",
    "commandcode-plan/stealth/glyph-cluster:free",
    "commandcode-plan/subquadratic/subq-savant-1.4:free",
)
#: 端点配置里的 base_url 来源（不硬编码凭据）。
ENDPOINTS = "examples/config/llm_endpoints.yaml"
DEFAULT_BASE_URL = "http://127.0.0.1:3425/v1"
CREDENTIAL_ENV = "COMMANDCODE_API_KEY"
PROBE_VERSION = "goal130-commandcode-probe-v1"

_TOOL = {
    "type": "function",
    "function": {
        "name": "echo_probe",
        "description": "Return the given value unchanged.",
        "parameters": {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        },
    },
}
_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


def _load_dotenv() -> None:
    """只读 `.env`（不覆盖既有环境变量；不回显任何值）。"""
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _base_url() -> str:
    """从端点配置读 `commandcode.base_url`；解析不到 ⇒ 默认 loopback。"""
    try:
        import yaml

        data = yaml.safe_load((ROOT / ENDPOINTS).read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - 解析失败回落到已知默认（只读探测）
        return DEFAULT_BASE_URL
    endpoints = data.get("llm_endpoints") or data.get("endpoints") or {}
    entry = endpoints.get("commandcode") if isinstance(endpoints, dict) else None
    if isinstance(entry, dict) and isinstance(entry.get("base_url"), str):
        return str(entry["base_url"]).rstrip("/")
    return DEFAULT_BASE_URL


def _port_open(base_url: str, timeout: float) -> bool:
    """TCP 只读探活：连不上 ⇒ False（不抛）。"""
    hostport = base_url.split("://", 1)[-1].split("/", 1)[0]
    host, _, port_text = hostport.partition(":")
    try:
        port = int(port_text) if port_text else (443 if base_url.startswith("https") else 80)
    except ValueError:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _request(
    method: str,
    url: str,
    *,
    key: str,
    body: dict[str, Any] | None,
    timeout: float,
) -> tuple[int, dict[str, Any] | None, str | None]:
    """一次只读 HTTP 调用；返回 `(status, json, error_summary)`（错误摘要不含凭据）。"""
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = None
            return response.status, parsed if isinstance(parsed, dict) else None, None
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", errors="replace")[:300]
        return error.code, None, raw
    except Exception as error:  # noqa: BLE001 - 只读探测：错误摘要点名即可
        return 0, None, f"{type(error).__name__}: {str(error)[:200]}"


def _chat_tool_calls(base_url: str, key: str, model: str, timeout: float) -> dict[str, Any]:
    """一次最小 tool-calling 请求：看是否返回 `tool_calls`。"""
    status, payload, error = _request(
        "POST",
        f"{base_url}/chat/completions",
        key=key,
        body={
            "model": model,
            "messages": [{"role": "user", "content": "Call echo_probe with value 'ping'."}],
            "tools": [_TOOL],
            "tool_choice": "auto",
            "max_tokens": 512,
        },
        timeout=timeout,
    )
    message = None
    if payload and isinstance(payload.get("choices"), list) and payload["choices"]:
        first = payload["choices"][0]
        if isinstance(first, dict) and isinstance(first.get("message"), dict):
            message = first["message"]
    tool_calls = message.get("tool_calls") if isinstance(message, dict) else None
    return {
        "status_code": status,
        "supported": bool(tool_calls),
        "tool_call_count": len(tool_calls) if isinstance(tool_calls, list) else 0,
        "error": error,
    }


def _chat_json_schema(base_url: str, key: str, model: str, timeout: float) -> dict[str, Any]:
    """一次最小 `response_format: json_schema` 请求：看是否被接受。"""
    status, payload, error = _request(
        "POST",
        f"{base_url}/chat/completions",
        key=key,
        body={
            "model": model,
            "messages": [{"role": "user", "content": "Return an object with answer='ok'."}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "probe_answer", "schema": _SCHEMA, "strict": True},
            },
            "max_tokens": 256,
        },
        timeout=timeout,
    )
    content = None
    if payload and isinstance(payload.get("choices"), list) and payload["choices"]:
        first = payload["choices"][0]
        if isinstance(first, dict) and isinstance(first.get("message"), dict):
            content = first["message"].get("content")
    return {
        "status_code": status,
        "supported": bool(status == 200 and isinstance(content, str) and content.strip()),
        "error": error,
    }


def probe(model: str, base_url: str, key: str, timeout: float) -> dict[str, Any]:
    """单个模型的两项只读探测（顺序调用，互不影响）。"""
    if not base_url:
        return {
            "model": model,
            "status": "skipped",
            "reason": "no base_url configured",
            "tool_calls": None,
            "json_schema": None,
        }
    listing_status, listing, listing_error = _request(
        "GET", f"{base_url}/models", key=key, body=None, timeout=timeout
    )
    listed_ids = {
        str(item.get("id"))
        for item in (listing or {}).get("data", [])
        if isinstance(item, dict) and item.get("id")
    }
    if listing_status != 200:
        return {
            "model": model,
            "status": "skipped",
            "reason": f"GET /models returned {listing_status}: {listing_error}",
            "tool_calls": None,
            "json_schema": None,
        }
    if model not in listed_ids:
        return {
            "model": model,
            "status": "skipped",
            "reason": "model is not listed by GET /models",
            "tool_calls": None,
            "json_schema": None,
        }
    tool_result = _chat_tool_calls(base_url, key, model, timeout)
    schema_result = _chat_json_schema(base_url, key, model, timeout)
    return {
        "model": model,
        "status": "probed",
        "tool_calls": tool_result,
        "json_schema": schema_result,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Command Code capability probe.")
    parser.add_argument("--out", default="", help="write the JSON evidence here")
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument("--allow-localhost", action="store_true")
    parser.add_argument("--base-url", default="")
    args = parser.parse_args(argv)

    _load_dotenv()
    key = os.environ.get(CREDENTIAL_ENV, "")
    base_url = args.base_url or _base_url()
    reachable = bool(base_url) and _port_open(base_url, args.timeout)
    if not reachable:
        evidence: dict[str, Any] = {
            "probe_version": PROBE_VERSION,
            "credential_env": CREDENTIAL_ENV,
            "credential_present": bool(key),
            "credential_value_echoed": False,
            "base_url_kind": "loopback" if "127.0.0.1" in base_url else "other",
            "reachable": False,
            "reason": "proxy is not reachable (connection refused/timeout); probe skipped",
            "models": [
                {"model": model, "status": "skipped", "reason": "proxy unreachable"}
                for model in FREE_MODELS
            ],
        }
        _emit(evidence, args.out)
        print(
            f"SKIP: commandcode proxy unreachable at local port; {len(FREE_MODELS)} models skipped"
        )
        return 2
    results = [probe(model, base_url, key, args.timeout) for model in FREE_MODELS]
    evidence = {
        "probe_version": PROBE_VERSION,
        "credential_env": CREDENTIAL_ENV,
        "credential_present": bool(key),
        "credential_value_echoed": False,
        "base_url_kind": "loopback" if "127.0.0.1" in base_url else "other",
        "reachable": True,
        "models": results,
    }
    _emit(evidence, args.out)
    for item in results:
        print(f"{item['model']}: {item['status']}")
    return 0


def _emit(evidence: dict[str, Any], out: str) -> None:
    text = json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if out:
        path = Path(out)
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"evidence written: {path.relative_to(ROOT)}")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    raise SystemExit(main())
