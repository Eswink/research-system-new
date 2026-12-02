"""审计流的**测试夹具**（GOAL-121 EC-05）：真计划制品 + 会失败的 experiment 相。

单列的原因：`test_back_edge_execution.py` 贴着 450 行硬上限，而这两个夹具是可复用
「写计划 → 跑 plan/experiment 两相」的最小形态。
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from adapters.fakes import FakeArtifactStore
from packages.application.run_orchestration.back_edges_runtime import (
    BackEdgeState,
    rejection_for,
)
from packages.application.run_orchestration.phase_failures import PhaseStep
from packages.application.run_orchestration.result_handler import _artifact_for_output
from packages.domain.enums import ArtifactState
from packages.domain.protocols import BackEdgeWhen, PhaseBackEdge

#: 修复取证用的 run id（审计 id 由 PhaseContext 决定；两边必须同一个值）。
RUN_ID = "5b6c7d8e-9f0a-4b1c-8d2e-3f4a5b6c7d8e"


def write_plan(
    store: FakeArtifactStore,
    task: Any,
    script: str,
    *,
    with_run_ref: bool = True,
    previous: str | None = None,
) -> None:
    """用**产品的**结构化输出写法落一份计划制品（`research_plan` 含 authored 脚本）。

    `previous` 非空 ⇒ 挂 `supersedes` 父指针（与产品 `result_handler._with_supersedes`
    同形）：GOAL-122 EC-04 之后脚本配对**只认这条链**，夹具必须按产品形态造。
    """
    payload = {
        "content": json.dumps({
            "experiment_design": {"script_source": "authored", "script_text": script}
        })
    }
    artifact, content = _artifact_for_output(task, "research_plan", payload, "agent:director")
    if previous is not None:
        artifact = replace(artifact, supersedes=previous)
    if not with_run_ref:
        # 反证臂：补 `run:` 来源**之前**的形态（只有 task:）—— `changes` 必然为空。
        artifact = replace(artifact, source_refs=[f"task:{task.id.value}"])
    store.put(artifact, content)
    store.mark(artifact.id, ArtifactState.VERIFIED)


def experiment_runner(store: FakeArtifactStore, scripts: list[str], *, with_run_ref: bool) -> Any:
    """plan 每次写下一版脚本；experiment 第 1 次按实验失败回边，之后成功。

    第二版计划**挂在第一版之后**（`supersedes` 父指针）—— 与产品重入路径同形
    （`reentry_previous_owner` → `_with_supersedes`）。GOAL-122 EC-04：没有这条链时
    配对会**点名拒绝**（不再按 id 后缀猜）。
    """
    attempts = {"experiment": 0, "plan": 0}
    written: list[str] = []

    def run(deps: Any, tctx: Any) -> Any:
        if tctx.spec_context.phase_id == "plan":
            script = scripts[min(attempts["plan"], 1)]
            write_plan(
                store,
                tctx.task,
                script,
                with_run_ref=with_run_ref,
                previous=written[-1] if written else None,
            )
            written.append(f"{tctx.task.id.value}:research_plan")
            attempts["plan"] += 1
            return PhaseStep(handoff={"summary": "plan"}, verdict="PASS")
        attempts["experiment"] += 1
        if attempts["experiment"] > 1:
            return PhaseStep(handoff={"summary": "experiment"}, verdict="PASS")
        rejection = rejection_for(
            deps.back_edges,
            run_id=RUN_ID,
            phase_id="experiment",
            task_id=tctx.task.id.value,
            verdict_text=(
                "task t failed: experiment run failed: execution failed (exit code 2)"
                "\n--- stderr (tail, redacted) ---\nValueError: metric 'p' is missing"
            ),
            failure_category="EXECUTION_FAILURE",
            document="experiment",
            experiment_failed=True,
        )
        return PhaseStep(rejected=rejection, verdict="FAIL")

    return run


def experiment_state() -> BackEdgeState:
    return BackEdgeState(
        declarations={
            "experiment": (PhaseBackEdge(BackEdgeWhen.EXPERIMENT_FAILED, "plan", max_iterations=1),)
        }
    )


__all__ = ["RUN_ID", "experiment_runner", "experiment_state", "write_plan"]
