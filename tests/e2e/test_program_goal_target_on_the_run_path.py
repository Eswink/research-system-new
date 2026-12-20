"""GOAL-20261220-131 EC-06：程序级 goal target 经**既有 HTTP 面**推进（e2e 实跑）。

判什么（每条带反证臂）：

1. **建程序回显**：`POST /projects/{id}/programs` 带 `goal_target` ⇒ 回执与读面
   (`GET /programs/{id}`) 都披露 `goal_target` 声明；
2. **达标停**：第 1 轮落库读数满足 goal target ⇒ 第 2 次推进落 `STOP_RULE`，理由与
   `cited_facts` 逐字带读数（`accuracy=0.92`）与比较式；不再起第 2 轮；
3. **未达标续**：读数不满足目标且轮次未尽 ⇒ 落 `CONTINUE` 并起第 2 轮；
4. **无读数 ⇒ 点名未达标**：不种 `experiment_result.json` ⇒ `accuracy=missing` 进
   `cited_facts`（不伪装达标），与未达标同路径；
5. **零回归**：不声明 `goal_target` ⇒ 既有结论面（`CONTINUE` / `cited_facts=["verdict PASS"]`）
   逐字不变。

**如实边界**：读数来自落库证据链（`experiment_result.json` 的 `metrics`，与
`GET /runs/{id}/experiments` 同源），由本文件种入受控装配；它不声称真实容器跑了实验。
"""

from __future__ import annotations

from typing import Any, cast

from fastapi.testclient import TestClient

from services.api.app import create_app
from tests.e2e.program_advance_support import (
    advance,
    create_program,
    program_deps,
    read_program,
    seed_metric_reading,
)

_START = "START"
_CONTINUE = "CONTINUE"
_STOP_RULE = "STOP_RULE"

_TARGET: dict[str, object] = {
    "metric": "accuracy",
    "operator": "GTE",
    "threshold": 0.8,
    "max_rounds": 3,
}


def _program_id(recent: dict[str, Any]) -> str:
    return str(recent["id"])


def _deps(client: TestClient) -> Any:
    return cast(Any, client.app).state.deps


def test_goal_met_stops_the_program_by_rule_with_the_reading_cited() -> None:
    """达标 ⇒ 第 2 次推进落 `STOP_RULE`（读数逐字进 cited_facts），不起第 2 轮。"""
    deps = program_deps()
    with TestClient(create_app(deps)) as client:
        program = create_program(client, max_runs=3, goal_target=_TARGET)
        assert program["goal_target"]["metric"] == "accuracy", program
        pid = _program_id(program)
        first = advance(client, pid)
        assert first["decision"]["kind"] == _START, first
        run_id = first["started_run_id"]
        seed_metric_reading(deps, run_id=run_id, metric="accuracy", value="0.92")
        second = advance(client, pid)
        assert second["decision"]["kind"] == _STOP_RULE, second
        assert second["started_run_id"] is None
        facts = second["decision"]["cited_facts"]
        assert any("accuracy=0.92" in item for item in facts), facts
        assert any("GTE 0.8" in item for item in facts), facts
        assert read_program(client, pid)["run_count"] == 1
        detail = read_program(client, pid)
        assert detail["goal_target"]["operator"] == "GTE", detail


def test_goal_not_met_continues_and_starts_the_next_round() -> None:
    """未达标且轮次未尽 ⇒ `CONTINUE` 起第 2 轮，读数逐字进 cited_facts。"""
    deps = program_deps()
    with TestClient(create_app(deps)) as client:
        program = create_program(client, max_runs=3, goal_target=_TARGET)
        pid = _program_id(program)
        first = advance(client, pid)
        seed_metric_reading(deps, run_id=first["started_run_id"], metric="accuracy", value="0.5")
        second = advance(client, pid)
        assert second["decision"]["kind"] == _CONTINUE, second
        assert second["started_run_id"]
        facts = second["decision"]["cited_facts"]
        assert any("accuracy=0.5" in item for item in facts), facts
        assert any("max_rounds=3" in item for item in facts), facts
        assert read_program(client, pid)["run_count"] == 2


def test_missing_reading_is_named_and_treated_as_not_met() -> None:
    """无读数 ⇒ `accuracy=missing` 点名，按未达标走（不伪装达标）。"""
    deps = program_deps()
    with TestClient(create_app(deps)) as client:
        program = create_program(client, max_runs=3, goal_target=_TARGET)
        pid = _program_id(program)
        advance(client, pid)
        second = advance(client, pid)
        assert second["decision"]["kind"] == _CONTINUE, second
        facts = second["decision"]["cited_facts"]
        assert any("accuracy=missing" in item for item in facts), facts


def test_without_a_goal_target_the_existing_conclusion_face_is_unchanged() -> None:
    """零回归：不发 goal_target ⇒ 既有结论面逐字不变（`CONTINUE` + `verdict PASS`）。"""
    with TestClient(create_app(program_deps())) as client:
        program = create_program(client, max_runs=3)
        assert program["goal_target"] is None, program
        pid = _program_id(program)
        advance(client, pid)
        second = advance(client, pid)
        assert second["decision"]["kind"] == _CONTINUE, second
        assert second["decision"]["cited_facts"] == ["verdict PASS"], second["decision"]
        assert read_program(client, pid)["goal_target"] is None
