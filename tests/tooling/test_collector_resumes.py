"""GOAL-120 EC-07：采集器**可断点续跑** + 创建失败落响应体。

**它补哪一格**：GOAL-119 的采集器一次跑 15 个 run（每个几分钟），中途失败只能**从头再跑**
（分母固定 15，重跑会把已完成的 1..N 再做一遍 —— 既浪费时间，也让「这次中断丢了多少」
看不见）。本判据钉三件事：

1. `--resume` 读已有 JSON，**跳过已完成行**（终态 + run id），从下一个未完成 index 继续；
2. 反证：已完成的 index **不会**再被调用一次（记录调用序号断言）；
3. `POST /runs` 非 200 ⇒ `create_error` 落**响应体**（截断 2000 字符；GOAL-119 `W-18`）。

**判据是纯函数 + 记录型替身**：不建 SQLite、不建会话、不出网。
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_TOOLS = _ROOT / "tools"


@pytest.fixture()
def collector() -> Any:
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    return importlib.import_module("goal120_live_experiments")


def _row(index: int) -> dict[str, Any]:
    return {
        "index": index,
        "run_id": f"run-{index}",
        "state": "FAILED",
        "reached_report": False,
        "iteration_audit_ids": [],
        "elapsed_seconds": 0.1,
    }


def test_resume_skips_completed_rows_and_continues_from_the_next_one(
    collector: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "collector.json"
    out.write_text(
        json.dumps({"schema": "goal120-ab-v1", "runs": [_row(1), _row(2)]}),
        encoding="utf-8",
    )
    called: list[int] = []

    def _fake_one_run(index: int, *args: Any, **kwargs: Any) -> dict[str, Any]:
        called.append(index)
        return _row(index)

    monkeypatch.setattr(collector, "one_run", _fake_one_run)
    assert collector.main(["--out", str(out), "--resume"]) == 0
    assert called == list(range(3, 16)), called
    assert 1 not in called and 2 not in called, "已完成的 index 不得重跑"
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert [row["index"] for row in payload["runs"]] == list(range(1, 16))
    assert [row["run_id"] for row in payload["runs"][:2]] == ["run-1", "run-2"]
    assert payload["resumed_from"] == 2


def test_without_resume_every_row_runs(
    collector: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "collector.json"
    out.write_text(
        json.dumps({"schema": "goal120-ab-v1", "runs": [_row(1), _row(2)]}),
        encoding="utf-8",
    )
    called: list[int] = []

    def _fake_one_run(index: int, *args: Any, **kwargs: Any) -> dict[str, Any]:
        called.append(index)
        return _row(index)

    monkeypatch.setattr(collector, "one_run", _fake_one_run)
    assert collector.main(["--out", str(out)]) == 0
    assert called == list(range(1, 16)), called


class _Response:
    def __init__(
        self, status_code: int, body: dict[str, Any] | None = None, text: str = ""
    ) -> None:
        self.status_code = status_code
        self._body = body or {}
        self.text = text

    def json(self) -> dict[str, Any]:
        return self._body


class _Client:
    """最小驾驶面：direction/draft 成功，`POST /runs` 返回 422 正文。"""

    def put(self, *args: Any, **kwargs: Any) -> _Response:
        return _Response(200)

    def post(self, url: str, *args: Any, **kwargs: Any) -> _Response:
        if url.endswith("/runs"):
            return _Response(422, text='{"detail":"run creation refused: budget"}')
        return _Response(201, {"draft_id": "d-1", "revision": 1})


def test_a_refused_run_creation_records_the_response_body() -> None:
    if str(_TOOLS) not in sys.path:
        sys.path.insert(0, str(_TOOLS))
    support = importlib.import_module("goal120_run_support")

    row: dict[str, Any] = {"index": 7}
    support._drive(_Client(), row, {"text": "a direction"}, 3)
    assert row["http_status"] == 422
    assert "run creation refused" in row["create_error"], row
    assert len(row["create_error"]) <= 2000
