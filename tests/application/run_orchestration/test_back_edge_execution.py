"""GOAL-20261129-118 EC-02/EC-03：L2 回边的执行面判据。

判什么：

- 判负命中 `on_result` ⇒ 重入 goto 相及其下游，run 继续（不被判死）；
- `phase.started` / `phase.completed` 的 `iteration` 逐次递增（同一相两次 = 1/2）；
- 每次重入产 `iteration_audit`，`verdict_text` 逐字、`changes` 与两版制品差异对得上
  （快照制品使差异可独立重算）；
- 回边次数用尽 ⇒ 走既有 fail 路径（消息逐字保留本次判词），**不**再产第二条审计；
- 没有 `on_result` 声明 ⇒ 判负分类为 `None`（既有语义）。"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from adapters.fakes import FakeArtifactStore, FakeWorkflowEngine
from packages.application.run_orchestration.back_edges_runtime import (
    BackEdgeState,
    classify_rejection,
    rejection_for,
)
from packages.application.run_orchestration.phase_deps import (
    PhaseContext,
    PhaseRunnerDeps,
    TaskContext,
)
from packages.application.run_orchestration.phase_failures import PhaseStep, failure_step
from packages.application.run_orchestration.phase_runner import execute_phases
from packages.domain.artifacts import Artifact
from packages.domain.core import ID, Digest
from packages.domain.enums import ArtifactState
from packages.domain.events import EventType
from packages.domain.protocols import BackEdgeWhen, PhaseBackEdge
from packages.domain.run_state import ResearchRunState
from tests.contracts.fixtures import research_task, task_contract

_RUN_ID = "5b6c7d8e-9f0a-4b1c-8d2e-3f4a5b6c7d8e"
_VERDICT = "reference [3] is never cited in the body: every listed work must be a cited work"
_REPORT_ID = f"{_RUN_ID}:research_report"


class _Runtime:
    def create_session(self, spec: Any) -> Any:
        return type("Handle", (), {"session_id": f"s-{spec.task_id.value}"})()

    def run(self, session_id: str) -> Any:
        raise AssertionError("本判据不该真的跑会话（执行器被替换）")

    def pause(self, session_id: str) -> None: ...
    def cancel(self, session_id: str) -> None: ...


def _context(phase_id: str) -> Any:
    from packages.application.run_orchestration.task_executor import SessionSpecContext
    from tests.contracts.fixtures import agent_spec, role_definition

    return SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id=phase_id,
        phase_strategy="single_agent",
    )


def _spec(phase_id: str) -> tuple[Any, Any, Any]:
    task = replace(
        research_task(),
        id=ID.generate(),
        run_id=ID(_RUN_ID),
        assigned_agent_id=f"agent-{phase_id}",
        idempotency_key=f"{phase_id}:{phase_id}",
    )
    return (task, task_contract(), _context(phase_id))


def _ctx(specs: tuple[Any, ...]) -> PhaseContext:
    return PhaseContext(
        command=None,
        resolve_sessions=lambda: specs,
        frozen_manifest_digest="manifest-digest",
        trace_id="trace-1",
        run_id=_RUN_ID,
    )


def _deps(
    published: list[tuple[EventType, dict[str, object]]],
    store: FakeArtifactStore,
    state: BackEdgeState | None,
    ledger: Any = None,
) -> PhaseRunnerDeps:
    def publish(
        event_type: EventType,
        payload: dict[str, object],
        run_id: str,
        trace_id: str,
        task_id: str | None,
    ) -> None:
        _ = (run_id, trace_id, task_id)
        published.append((event_type, payload))

    return PhaseRunnerDeps(
        workflow=FakeWorkflowEngine(),
        runtime=_Runtime(),  # type: ignore[arg-type]
        artifacts=store,
        publish=publish,
        back_edges=state,
        ledger=ledger,
    )


def _put_report(store: FakeArtifactStore, text: str) -> None:
    content = text.encode("utf-8")
    artifact = Artifact(
        id=_REPORT_ID,
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="text/markdown",
        created_by="system:test",
        source_refs=[f"run:{_RUN_ID}"],
        classification="research_report",
        state=ArtifactState.VERIFIED,
    )
    store.put(artifact, content)


def _state(max_iterations: int) -> BackEdgeState:
    return BackEdgeState(
        declarations={
            "report": (PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "manuscript", max_iterations),)
        }
    )


def _rejecting_runner(store: FakeArtifactStore, texts: list[str]) -> Any:
    """`report` 每次都判负（按 `rejection_for` 的**真实**预算判定）；其余相成功。"""

    def run(deps: Any, tctx: Any) -> Any:
        phase_id = tctx.spec_context.phase_id
        if phase_id != "report":
            return PhaseStep(handoff={"summary": phase_id}, verdict="PASS")
        _put_report(store, texts.pop(0))
        rejection = rejection_for(
            deps.back_edges,
            run_id=_RUN_ID,
            phase_id=phase_id,
            task_id=tctx.task.id.value,
            verdict_text=_VERDICT,
            gate_rejected=True,
        )
        if rejection is not None:
            return PhaseStep(rejected=rejection, verdict="REJECT")
        return PhaseStep(failure=deps.fail(_RUN_ID, _VERDICT, False), verdict="REJECT")

    return run


def _scripted_runner(store: FakeArtifactStore, texts: list[str]) -> Any:
    """`report` 第 1 次判负、第 2 次成功（其余相成功）。"""
    attempts = {"report": 0}

    def run(deps: Any, tctx: Any) -> Any:
        phase_id = tctx.spec_context.phase_id
        if phase_id != "report":
            return PhaseStep(handoff={"summary": phase_id}, verdict="PASS")
        attempts["report"] += 1
        _put_report(store, texts.pop(0))
        if attempts["report"] > 1:
            return PhaseStep(handoff={"summary": "report"}, verdict="PASS")
        rejection = rejection_for(
            deps.back_edges,
            run_id=_RUN_ID,
            phase_id=phase_id,
            task_id=tctx.task.id.value,
            verdict_text=_VERDICT,
            gate_rejected=True,
        )
        return PhaseStep(rejected=rejection, verdict="REJECT")

    return run


def _starts(published: list[tuple[EventType, dict[str, object]]], phase_id: str) -> list[Any]:
    return [
        payload["iteration"]
        for event_type, payload in published
        if event_type is EventType.PHASE_STARTED and payload["phase_id"] == phase_id
    ]


def test_a_rejection_reenters_the_goto_phase_and_completes(monkeypatch: Any) -> None:
    """回边重入 manuscript（及其下游 report）；run 最终 SUCCEEDED。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[EventType, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."]
    monkeypatch.setattr(pr, "_execute_one_task", _scripted_runner(store, texts))
    state = _state(max_iterations=1)
    specs = (_spec("plan"), _spec("manuscript"), _spec("report"))
    outcome = execute_phases(_deps(published, store, state), _ctx(specs))

    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome
    assert _starts(published, "manuscript") == [1, 2]
    assert _starts(published, "report") == [1, 2]
    completed = [
        payload for event_type, payload in published if event_type is EventType.PHASE_COMPLETED
    ]
    assert [item["iteration"] for item in completed if item["phase_id"] == "report"] == [2]


def test_the_iteration_audit_matches_the_two_versions_of_the_artifact(
    monkeypatch: Any,
) -> None:
    """`iteration_audit` 在场、判词逐字、`changes` 可由快照 + 现制品独立重算。"""
    import json
    import re

    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[EventType, dict[str, object]]] = []
    texts = ["# Report\n\nSee [1] and [2].", "# Report\n\nSee [1], [2] and [3]."]
    monkeypatch.setattr(pr, "_execute_one_task", _rejecting_runner(store, texts))
    execute_phases(
        _deps(published, store, _state(max_iterations=1)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )

    audit_id = f"{_RUN_ID}:iteration_audit:report:2"
    audit = json.loads(store.get(audit_id))
    assert audit["trigger"] == "gate_rejected"
    assert audit["verdict_text"] == _VERDICT
    assert audit["iteration"] == 2
    assert audit["before_snapshot_id"] == audit_id + ":before"
    snapshot = json.loads(store.get(audit["before_snapshot_id"]))["artifacts"]
    after = store.get(_REPORT_ID).decode("utf-8")
    citation = re.compile(r"\[(\d+)\]")
    before_text = snapshot[_REPORT_ID]
    before_marks = {int(n) for n in citation.findall(before_text)}
    after_marks = {int(n) for n in citation.findall(after)}
    recomputed = {
        "added": sorted(after_marks - before_marks),
        "removed": sorted(before_marks - after_marks),
    }
    (entry,) = [item for item in audit["changes"] if item["artifact_id"] == _REPORT_ID]
    assert entry["added_citations"] == recomputed["added"] == [3]
    assert entry["removed_citations"] == recomputed["removed"] == []


def test_the_reentry_budget_is_exhausted_through_the_existing_fail_path(
    monkeypatch: Any,
) -> None:
    """`max_iterations=1`：第二次判负不再重入 ⇒ FAILED，且只产一条审计（逐字判词）。"""
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[EventType, dict[str, object]]] = []
    monkeypatch.setattr(
        pr,
        "_execute_one_task",
        _rejecting_runner(store, ["v1 [1]", "v2 [1]", "v3 [1]"]),
    )
    outcome = execute_phases(
        _deps(published, store, _state(max_iterations=1)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )

    assert outcome.state == ResearchRunState.State.FAILED
    assert outcome.message == _VERDICT
    assert [
        item["iteration"]
        for item in (
            json_payload for event, json_payload in published if event is EventType.PHASE_STARTED
        )
        if item["phase_id"] == "report"
    ] == [1, 2]
    assert store.meta(f"{_RUN_ID}:iteration_audit:report:2") is not None
    assert store.meta(f"{_RUN_ID}:iteration_audit:report:3") is None


def test_without_a_declaration_nothing_reenters() -> None:
    """没有回边状态 ⇒ 分类器恒 `None`（既有 fail 路径逐字不变）。"""
    rejection = rejection_for(
        None,
        run_id=_RUN_ID,
        phase_id="report",
        task_id="task-1",
        verdict_text=_VERDICT,
        gate_rejected=True,
    )
    assert rejection is None


def test_empty_verdict_text_never_triggers() -> None:
    state = _state(max_iterations=1)
    assert (
        rejection_for(
            state,
            run_id=_RUN_ID,
            phase_id="report",
            task_id="task-1",
            verdict_text="   ",
            gate_rejected=True,
        )
        is None
    )


def test_the_trigger_vocabulary_maps_the_four_closed_values() -> None:
    assert (
        classify_rejection(gate_rejected=True, failure_category=None) is BackEdgeWhen.GATE_REJECTED
    )
    assert (
        classify_rejection(gate_rejected=False, failure_category="VALIDATION_FAILURE")
        is BackEdgeWhen.GATE_REJECTED
    )
    assert (
        classify_rejection(gate_rejected=False, failure_category=None, audit_incomplete=True)
        is BackEdgeWhen.AUDIT_INCOMPLETE
    )
    assert (
        classify_rejection(gate_rejected=False, failure_category=None, review_unavailable=True)
        is BackEdgeWhen.REVIEW_UNAVAILABLE
    )
    assert classify_rejection(gate_rejected=False, failure_category="MODEL_TIMEOUT") is None


def test_experiment_failure_triggers_only_on_the_declared_execution_failure() -> None:
    """GOAL-121 EC-04：`experiment_failed` = **声明了实验** 且 类别是 `EXECUTION_FAILURE`。

    反证臂逐条：不传声明事实 ⇒ 不触发（旧的「只改分类器」形态）；docker 的配置/工作区
    失败与 GPU 异常 ⇒ 不触发（环境坏了不是脚本写错了）；`VALIDATION_FAILURE`
    （metrics 校验失败）⇒ 仍走 `gate_rejected`（既有回边，语义不变）。
    """
    assert (
        classify_rejection(
            gate_rejected=False,
            failure_category="EXECUTION_FAILURE",
            experiment_failed=True,
        )
        is BackEdgeWhen.EXPERIMENT_FAILED
    )
    assert classify_rejection(gate_rejected=False, failure_category="EXECUTION_FAILURE") is None, (
        "没有「本相声明了实验」这一事实 ⇒ 不得映射成实验回边"
    )
    for category in ("CONFIGURATION", "WORKSPACE_FAILURE", "GPU_UNAVAILABLE", "GPU_OOM"):
        assert (
            classify_rejection(
                gate_rejected=False, failure_category=category, experiment_failed=True
            )
            is None
        ), category
    assert (
        classify_rejection(
            gate_rejected=False,
            failure_category="VALIDATION_FAILURE",
            experiment_failed=True,
        )
        is BackEdgeWhen.GATE_REJECTED
    )


def test_an_experiment_back_edge_does_not_fire_on_a_phase_that_did_not_declare_it() -> None:
    """闭集新增值**不误触发**：只声明 `gate_rejected` 的相同样拒绝实验失败。"""
    state = BackEdgeState(
        declarations={
            "experiment": (PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "plan", max_iterations=2),)
        }
    )
    assert (
        rejection_for(
            state,
            run_id=_RUN_ID,
            phase_id="experiment",
            task_id="task-1",
            verdict_text="experiment run failed: execution failed (exit code 2)",
            failure_category="EXECUTION_FAILURE",
            experiment_failed=True,
        )
        is None
    )


def test_failure_step_returns_the_rejection_instead_of_failing_the_run() -> None:
    """`failure_step` 的**唯一分叉**：可回边 ⇒ `rejected`（`failure is None`）。"""
    state = _state(max_iterations=1)
    deps = _deps([], FakeArtifactStore(), state)
    tctx = TaskContext(
        task=research_task(),
        contract=task_contract(),
        spec_context=_context("report"),
        ctx=_ctx((_spec("report"),)),
    )
    step = failure_step(deps, tctx, _VERDICT, False, verdict="REJECT", gate_rejected=True)
    assert step.rejected is not None and step.rejected.verdict_text == _VERDICT
    assert step.failure is None


def test_a_reentry_runs_as_new_tasks_not_terminal_ones(monkeypatch: Any) -> None:
    """真跑实测的缺陷：重入若复用第 1 次的 task 身份，durable 引擎拒再租约。

    判据：同一相第二次进入的任务 **id 不同、幂等键带 `@{iteration}` 后缀**；
    phase id 逐字不变（运行链的相级过滤按它查表）。
    """
    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[EventType, dict[str, object]]] = []
    inner = _scripted_runner(store, ["v1 [1]", "v2 [1] [2]"])
    seen: list[tuple[str, str, str | None]] = []

    def run(deps: Any, tctx: Any) -> Any:
        seen.append((tctx.spec_context.phase_id, tctx.task.id.value, tctx.task.idempotency_key))
        return inner(deps, tctx)

    monkeypatch.setattr(pr, "_execute_one_task", run)
    execute_phases(
        _deps(published, store, _state(max_iterations=1)),
        _ctx((_spec("plan"), _spec("manuscript"), _spec("report"))),
    )

    reports = [item for item in seen if item[0] == "report"]
    manuscripts = [item for item in seen if item[0] == "manuscript"]
    assert len(reports) == 2 and len(manuscripts) == 2
    assert reports[0][1] != reports[1][1], "重入必须是新 task id"
    assert manuscripts[0][1] != manuscripts[1][1], "下游相重入同样是新 task id"
    assert reports[1][2] is not None and reports[1][2].endswith("@2"), reports[1][2]
    assert manuscripts[1][2] is not None and manuscripts[1][2].endswith("@2")


# ── GOAL-20261201-121 EC-05：脚本改动的读数与文档归属 ─────────────────────────


def _write_plan(
    store: FakeArtifactStore, task: Any, script: str, *, with_run_ref: bool = True
) -> None:
    """用**产品的**结构化输出写法落一份计划制品（`research_plan` 含 authored 脚本）。"""
    import json as _json
    from dataclasses import replace as _replace

    from packages.application.run_orchestration.result_handler import _artifact_for_output

    payload = {
        "content": _json.dumps({
            "experiment_design": {"script_source": "authored", "script_text": script}
        })
    }
    artifact, content = _artifact_for_output(task, "research_plan", payload, "agent:director")
    if not with_run_ref:
        # 反证臂：补 `run:` 来源**之前**的形态（只有 task:）—— `changes` 必然为空。
        artifact = _replace(artifact, source_refs=[f"task:{task.id.value}"])
    store.put(artifact, content)
    store.mark(artifact.id, ArtifactState.VERIFIED)


def _experiment_runner(store: FakeArtifactStore, scripts: list[str], *, with_run_ref: bool) -> Any:
    """plan 每次写下一版脚本；experiment 第 1 次按实验失败回边，之后成功。"""
    seen: list[str] = []
    attempts = {"experiment": 0, "plan": 0}

    def run(deps: Any, tctx: Any) -> Any:
        phase_id = tctx.spec_context.phase_id
        if phase_id == "plan":
            _write_plan(
                store, tctx.task, scripts[min(attempts["plan"], 1)], with_run_ref=with_run_ref
            )
            attempts["plan"] += 1
            return PhaseStep(handoff={"summary": "plan"}, verdict="PASS")
        attempts["experiment"] += 1
        seen.append(phase_id)
        if attempts["experiment"] > 1:
            return PhaseStep(handoff={"summary": "experiment"}, verdict="PASS")
        rejection = rejection_for(
            deps.back_edges,
            run_id=_RUN_ID,
            phase_id=phase_id,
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


def _experiment_state() -> BackEdgeState:
    return BackEdgeState(
        declarations={
            "experiment": (PhaseBackEdge(BackEdgeWhen.EXPERIMENT_FAILED, "plan", max_iterations=1),)
        }
    )


def test_the_audit_carries_the_script_change_and_the_experiment_document(
    monkeypatch: Any,
) -> None:
    """真 run 的 `changes` 非空：脚本前后 digest/行数与写进计划的正文一致；`document` 在场。"""
    import json

    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[EventType, dict[str, object]]] = []
    scripts = ["print('v1')", "print('v2')\nprint('more')"]
    monkeypatch.setattr(
        pr, "_execute_one_task", _experiment_runner(store, scripts, with_run_ref=True)
    )
    execute_phases(
        _deps(published, store, _experiment_state()),
        _ctx((_spec("plan"), _spec("experiment"))),
    )
    audit = json.loads(store.get(f"{_RUN_ID}:iteration_audit:experiment:2"))
    assert audit["document"] == "experiment"
    assert audit["trigger"] == "experiment_failed"
    # 逐制品 changes：重入写的是**新**计划制品 ⇒ 一条「新增」条目（旧制品仍在，故不算删除）。
    entries = [item for item in audit["changes"] if item["artifact_id"].endswith(":research_plan")]
    assert len(entries) == 1, audit["changes"]
    assert entries[0]["script_digest_after"] == str(Digest.of_bytes(scripts[1].encode("utf-8")))
    # 制品正文是**紧凑 JSON**（一行）；脚本自身的行数由 script_lines_* 报。
    assert entries[0]["lines_after"] == 1
    assert entries[0]["script_lines_after"] == 2
    # 脚本级配对读数（重入写的是**新**制品 ⇒ 前/后不在同一条里）。
    script = audit["script_change"]
    assert script["digest_before"] == str(Digest.of_bytes(scripts[0].encode("utf-8")))
    assert script["digest_after"] == str(Digest.of_bytes(scripts[1].encode("utf-8")))
    assert script["lines_before"] == 1
    assert script["lines_after"] == 2
    assert script["changed"] is True
    assert script["plan_before"] != script["plan_after"]


def test_without_the_run_source_the_audit_has_no_changes(monkeypatch: Any) -> None:
    """反证臂（EC-05 的判据靶子）：计划制品只带 `task:` ⇒ `changes` 为空。"""
    import json

    from packages.application.run_orchestration import phase_runner as pr

    store = FakeArtifactStore()
    published: list[tuple[EventType, dict[str, object]]] = []
    monkeypatch.setattr(
        pr,
        "_execute_one_task",
        _experiment_runner(store, ["print('v1')", "print('v2')"], with_run_ref=False),
    )
    execute_phases(
        _deps(published, store, _experiment_state()),
        _ctx((_spec("plan"), _spec("experiment"))),
    )
    audit = json.loads(store.get(f"{_RUN_ID}:iteration_audit:experiment:2"))
    assert audit["changes"] == []
    # 脚本级读数在反证臂上也如实为空（不拿旧快照猜）。
    assert audit["script_change"]["digest_before"] is None
    assert audit["script_change"]["digest_after"] is None
