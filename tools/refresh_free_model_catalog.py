#!/usr/bin/env python3
"""实查 `GET /models` 生成/刷新零价夹具（GOAL-20261214-124 EC-05 / EC-06）。

**它补哪一格**：`tests/loaders/test_free_model_only_policy.py:208` 的失败消息点名
`tools/refresh_free_model_catalog.py`，而**该文件从未存在** —— 判词给出的是不可执行的
修法。与「判据绿但读面空」同族：用户照判词去跑，只会得到「找不到文件」。本工具把那条
消息变成立即可以执行的修法。

**口径（与判据同源，不另写一套）**：

- 零价判定复用 `tests/loaders/test_free_model_only_policy.zero_price_models`：把
  `cost.text` 下所有 `price` 取出来，**全部为 0** 才算零价；缺 `price` ≠ 免费。
- 夹具只保留 `id` / `cost` / `limit`（判据离线判定用得到的最小面），并写
  `source` / `read_at` / `object` 元数据（与既有夹具同构）。
- 出网走**本仓的端点 URL 策略**（`packages.application.model_relay.endpoint_policy`），
  不绕开：地址类判定仍然只有一份。

**幂等**：同一份 live 响应跑两次，输出**字节相同**（`sort_keys` + 稳定排序 + 递增
文件首尾换行）；`read_at` 默认取 `SOURCE_READ_AT`，显式 `--read-at` 可覆盖。

**如实登记**：把「本次实查的零价集合」与「已落盘的夹具」并列打印；下架的免费模型
逐个点名（不静默丢弃）。刷新**不**改 `examples/config/llm_endpoints.yaml` 与
`AUTHORIZED_PAID_MODELS` —— 前者由人工按实查结果更新（模型能力未实测前不接线）,
后者是用户 2026-12-01 拍板的边界，工具不得触碰。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "tests" / "fixtures" / "free_models_catalog.json"
SOURCE = "https://opencode.ai/inference/go/v1/models"
KEEP_KEYS: tuple[str, ...] = ("id", "cost", "limit")

#: `tools/` 脚本按路径跑时仓库根不在 `sys.path`（没有 `__init__.py` 的包布局）；
#: 判据与端点策略都是**仓库内**模块，显式把根放前面，而不是依赖 cwd。
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _policy() -> Any:
    """按路径加载端点策略（`packages/` 可静态 import；保持与本仓同一份判定）。"""
    from packages.application.model_relay.endpoint_policy import (
        EndpointUrlPolicy,
        endpoint_url_refusal,
    )

    return EndpointUrlPolicy(), endpoint_url_refusal


def zero_price_ids(payload: dict[str, Any]) -> list[str]:
    """复用判据的 `zero_price_models`（唯一口径；不在工具里另写一份）。"""
    sys.path.insert(0, str(ROOT))
    from tests.loaders.test_free_model_only_policy import zero_price_models

    return sorted(zero_price_models(payload))


def fetch() -> dict[str, Any]:
    """真查一次 `/models`；地址先过本仓策略（拒绝类地址不触网）。"""
    import httpx

    policy, refusal = _policy()
    refused = refusal(SOURCE, policy)
    assert refused is None, f"端点被 URL 策略拒绝（不该发生）：{refused}"
    response = httpx.get(SOURCE, timeout=60.0)
    response.raise_for_status()
    parsed = response.json()
    assert isinstance(parsed, dict), f"`/models` 响应不是对象：{type(parsed).__name__}"
    return parsed


def build_catalog(payload: dict[str, Any], read_at: str) -> dict[str, Any]:
    """把 live 响应裁剪成与既有夹具同构的 JSON（只留判定需要的键）。"""
    rows: list[dict[str, Any]] = []
    for item in payload.get("data", []):
        if not isinstance(item, dict):
            continue
        rows.append({key: item[key] for key in KEEP_KEYS if key in item})
    rows.sort(key=lambda row: str(row.get("id")))
    free = zero_price_ids(payload)
    return {
        "_comment": (
            f"裁剪自 {read_at} 实查 GET {SOURCE}。Kept: id + cost + limit only, "
            "so the free-model policy judge can decide offline. "
            f"零价集合（本次实查）：{', '.join(free)}。"
            "刷新入口：tools/refresh_free_model_catalog.py。"
        ),
        "source": SOURCE,
        "read_at": read_at,
        "object": "list",
        "data": rows,
    }


def _recorded_free() -> list[str]:
    if not CATALOG.is_file():
        return []
    parsed = json.loads(CATALOG.read_text(encoding="utf-8"))
    return zero_price_ids(parsed)


def _render(catalog: dict[str, Any]) -> str:
    """稳定序列化：`indent=1` + `sort_keys=False`（保持元数据在前）+ 尾换行。

    幂等要求「同一输入两次字节相同」，所以**不**用 datetime 之类随时间变化的字段；
    `read_at` 来自参数（默认当天常量）。
    """
    return json.dumps(catalog, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-at", default="2026-12-14", help="夹具的 `read_at`（幂等键）")
    parser.add_argument("--check", action="store_true", help="只比较不写盘（live == recorded）")
    parsed = parser.parse_args(argv)

    payload = fetch()
    live = zero_price_ids(payload)
    recorded = _recorded_free()
    rendered = _render(build_catalog(payload, parsed.read_at))

    print(f"live 零价（{len(live)}）：{live}")
    print(f"夹具零价（{len(recorded)}）：{recorded}")
    gone = sorted(set(recorded) - set(live))
    if gone:
        print(f"**下架的免费模型**（{len(gone)}）：{gone}")
    added = sorted(set(live) - set(recorded))
    if added:
        print(f"**新出现的免费模型**（{len(added)}）：{added}")

    if parsed.check:
        current = CATALOG.read_text(encoding="utf-8") if CATALOG.is_file() else ""
        if current == rendered:
            print("PASS: 夹具与 live 一致（字节相同）")
            return 0
        print("FAILED: 夹具与 live 不一致 ⇒ 跑一次不带 --check 的刷新")
        return 1

    CATALOG.write_text(rendered, encoding="utf-8", newline="\n")
    print(f"wrote {CATALOG.relative_to(ROOT)}（{len(rendered.encode('utf-8'))} bytes）")
    print("PASS: 夹具已按实查重写（llm_endpoints.yaml 的 allow_models 需人工按实查更新）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
