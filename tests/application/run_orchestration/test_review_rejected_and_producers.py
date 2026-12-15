"""GOAL-20261215-127 EC-02：**评审回边 + 闭集生产者**。

**它补哪一格**：`BackEdgeWhen` 闭集里的 `audit_incomplete` / `review_unavailable` 此前
全仓无生产者；`COMPLETE_THEN_JUDGE` 面板组末判负直接 `deps.fail`、不进 L2 回边 ⇒
「评审判负 → 改稿重评」在旗舰链上不存在。本文件钉五件事（每条有反证臂）：

1. **闭集**：`BackEdgeWhen.REVIEW_REJECTED` 存在且 schema 闭集含它；未知 `when` 在 loader 被拒；
2. **面板组末判负走 `rejection_for`**：两位评审都跑完、组末判负 ⇒ 命中 `review_rejected`
   回边（含 `max_iterations` 预算）；预算耗尽 ⇒ 既有 fail 路径（判词逐字）。
3. **真实生产者**：`audit_incomplete` 由审计载荷缺必需事实产生；`review_unavailable`
   由评审模型不可用类别（`MODEL_RELAY_UNAVAILABLE`）产生；两者经同一 `classify_rejection`。
4. **旗舰协议**：`direction_to_manuscript_v1.yaml` 的 `review` 相声明
   `on_result(review_rejected → plan, max_iterations: 1)`；`review` 合约声明
   `review_panel: COMPLETE_THEN_JUDGE`（否则面板组末不判负 ⇒ 回边无对象）。
5. **反证**：缺 `audit_incomplete` 生产者（摘掉字段）⇒ 审计失败被分类为 None；
   未知 `when` ⇒ loader/schema 拒；两位评审未跑完（无面板声明）⇒ 逐字 fail-fast。
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest

from adapters.contracts.protocol_loaders import load_protocol
from adapters.contracts.protocol_text_loader import load_protocol_from_text
from adapters.fakes import FakeArtifactStore
from packages.application.protocol_compile import compile_protocol
from packages.application.run_orchestration.audit_task import (
    AuditTaskDeps,
    execute_audit_task,
)
from packages.application.run_orchestration.back_edges_runtime import (
    BackEdgeState,
    classify_rejection,
)
from packages.application.run_orchestration.review_panel_judging import (
    COMPLETE_THEN_JUDGE,
    panel_plan,
    panel_rejection,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import ID, Digest
from packages.domain.enums import ReviewPanelRole
from packages.domain.protocols import BackEdgeWhen, PhaseBackEdge
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState
from packages.domain.tasks import TaskContract
from services.api.catalog import load_catalog_snapshot, load_project_settings
from tests.application.run_orchestration.test_back_edge_execution import (
    _RUN_ID,
    _ctx,
    _deps,
)
from tests.contracts.fixtures import agent_spec, research_task, role_definition, task_contract

#: `reviewer_target` 需要 endpoint/model 两段都取到，否则如实 `unknown`（不猜）。
_REVIEW_VERDICT = (
    "review panel rejected the artifact after every reviewer finished: "
    "2 of 2 reviewer(s) rejected (unknown=REJECT, unknown=REJECT); "
    "panel verdicts: unknown=REJECT, unknown=REJECT"
)


# ─────────────────────────────────────────── 1. 闭集 + schema


def test_the_closed_set_includes_review_rejected() -> None:
    assert BackEdgeWhen.REVIEW_REJECTED.value == "review_rejected"
    schema = json.loads(open("schemas/protocol.schema.json", encoding="utf-8").read())
    when_enum = schema["$defs"]["phaseBackEdge"]["properties"]["when"]["enum"]
    assert "review_rejected" in when_enum, when_enum


def test_an_unknown_when_is_refused_by_the_loader() -> None:
    """反证：未知 `when` ⇒ loader 点名拒绝（闭集不是自由字符串）。"""
    yaml_text = """
id: back_edge_unknown_v0_1_0
version: 0.1.0
phases:
  - id: collect
    strategy: single_agent
  - id: report
    strategy: single_agent
    depends_on: [collect]
    on_result:
      - when: notes_arbitrary
        goto: collect
        max_iterations: 1
"""
    with pytest.raises(ValueError, match="notes_arbitrary"):
        load_protocol_from_text(yaml_text)


# ─────────────────────────────────────────── 2. 面板组末判负走 rejection_for


class _PanelSpec:
    """最小面板组：两位评审者（contract 声明 COMPLETE_THEN_JUDGE），组末判负。"""


def _review_contract() -> TaskContract:
    base = task_contract()
    return replace(
        base, id="multi_role_review", failure_policy={"review_panel": COMPLETE_THEN_JUDGE}
    )


def _review_spec(agent_id: str) -> tuple[Any, Any, Any]:
    task = replace(
        research_task(),
        id=ID.generate(),
        run_id=ID(_RUN_ID),
        assigned_agent_id=agent_id,
        idempotency_key=f"review:{agent_id}",
    )
    from dataclasses import replace as _replace

    role = _replace(
        role_definition(),
        id="scientific_reviewer",
        review_panel_role=ReviewPanelRole.REVIEWER,
    )
    context = SessionSpecContext(
        role=role,
        agent=_replace(agent_spec(), id=agent_id, role="scientific_reviewer"),
        frozen_manifest_digest="manifest-digest",
        phase_id="review",
        phase_strategy="single_agent",
    )
    return (task, _review_contract(), context)


def _panel_state(max_iterations: int) -> BackEdgeState:
    return BackEdgeState(
        declarations={
            "review": (PhaseBackEdge(BackEdgeWhen.REVIEW_REJECTED, "plan", max_iterations),)
        }
    )


def _panel_group() -> tuple[Any, ...]:
    return (_review_spec("reviewer_a"), _review_spec("reviewer_b"))


def _run_record(review_verdicts: tuple[str, str]) -> Any:
    """构造一个 `run`：两位评审者都已记账（COMPLETE_THEN_JUDGE）。"""
    from packages.application.run_orchestration.outcomes import TaskOutcome

    group = _panel_group()

    class _Run:
        outcomes: list[TaskOutcome] = []
        handoffs: dict[str, object] = {}

    run = _Run()
    run.outcomes = [
        TaskOutcome(
            task=task,
            outcome="FAILED",
            verdict=verdict,
            message="acceptance gate rejected",
            failure_policy=COMPLETE_THEN_JUDGE,
        )
        for (task, _contract, _spec_ctx), verdict in zip(group, review_verdicts, strict=True)
    ]
    return run, group


def test_panel_group_rejection_reaches_the_review_rejected_back_edge() -> None:
    """两位评审都跑完、组末判负 ⇒ 走 rejection_for 命中 `review_rejected`（不是直接 fail）。"""
    state = _panel_state(max_iterations=1)
    run, group = _run_record(("REJECT", "REJECT"))
    published: list[tuple[Any, dict[str, object]]] = []
    deps = _deps(published, FakeArtifactStore(), state)
    step = panel_rejection(deps, group, run, _RUN_ID, phase_id="review")
    assert step is not None
    assert step.rejected is not None, (step.failure, step)
    assert step.rejected.trigger is BackEdgeWhen.REVIEW_REJECTED
    assert step.rejected.phase_id == "review"
    assert step.rejected.verdict_text == _REVIEW_VERDICT
    assert "reviewer" in step.rejected.verdict_text
    assert step.failure is None, "命中回边时不得同时落 fail"


def test_panel_group_rejection_exhausted_falls_back_to_existing_fail() -> None:
    """反证：`max_iterations` 耗尽（第二次组末判负）⇒ 走既有 fail（run FAILED、判词逐字）。"""
    state = _panel_state(max_iterations=1)
    state.entries["review"] = 2  # 已经进入 2 次 ⇒ 第 2 次判负超限（回边次数上限 1）
    run, group = _run_record(("REJECT", "REJECT"))
    published: list[tuple[Any, dict[str, object]]] = []
    deps = _deps(published, FakeArtifactStore(), state)
    step = panel_rejection(deps, group, run, _RUN_ID, phase_id="review")
    assert step is not None
    assert step.rejected is None
    assert step.failure is not None
    assert step.failure.state == ResearchRunState.State.FAILED
    assert step.failure.message == _REVIEW_VERDICT


def test_without_panel_declaration_the_contract_is_not_complete_then_judge() -> None:
    """反证：缺 `review_panel` 声明 ⇒ `panel_plan` 为假（逐字回到 fail-fast）。"""
    group = tuple(
        (task, replace(contract, failure_policy={}), spec)
        for task, contract, spec in _panel_group()
    )
    assert panel_plan(group) is False  # type: ignore[arg-type]


# ─────────────────────────────────────────── 3. 生产者


def test_audit_incomplete_is_produced_by_missing_audit_facts() -> None:
    """真实生产者：审计载荷缺 `manifest_digest`（run 无 manifest）⇒ `audit_incomplete`。"""
    store = FakeArtifactStore()
    run = ResearchRun(
        id=ID.generate(),
        project_id="example-project",
        protocol_id="direction_to_manuscript_v1_0_0",
        manifest_digest=None,
    )
    task = replace(research_task(), run_id=run.id)
    context = SessionSpecContext(
        role=_review_spec("reviewer_a")[2].role,
        agent=_review_spec("reviewer_a")[2].agent,
        frozen_manifest_digest="",
        run=run,
    )
    result = execute_audit_task(
        AuditTaskDeps(artifacts=store),
        task,
        replace(task_contract(), id="reproducibility_audit"),
        context,
        "trace-1",
    )
    assert result.outcome == "FAILED"
    assert result.audit_incomplete is True
    when = classify_rejection(
        gate_rejected=False,
        failure_category=str(result.failure_category),
        audit_incomplete=result.audit_incomplete,
    )
    assert when is BackEdgeWhen.AUDIT_INCOMPLETE


def test_audit_incomplete_producer_is_absent_when_facts_present() -> None:
    """反证：审计事实齐全 ⇒ 不标 `audit_incomplete`（正常写产物）。"""
    store = FakeArtifactStore()
    run = ResearchRun(
        id=ID.generate(),
        project_id="example-project",
        protocol_id="direction_to_manuscript_v1_0_0",
        manifest_digest=Digest.parse("sha256:" + "a" * 64),
    )
    task = replace(research_task(), run_id=run.id)
    context = SessionSpecContext(
        role=_review_spec("reviewer_a")[2].role,
        agent=_review_spec("reviewer_a")[2].agent,
        frozen_manifest_digest=str(run.manifest_digest),
        run=run,
    )
    result = execute_audit_task(
        AuditTaskDeps(artifacts=store),
        task,
        replace(task_contract(), id="reproducibility_audit"),
        context,
        "trace-1",
    )
    assert result.outcome == "SUCCEEDED", result.message
    assert result.audit_incomplete is False


def test_review_unavailable_is_produced_by_a_model_unavailable_category() -> None:
    """真实生产者：MODEL_RELAY_UNAVAILABLE 类别 ⇒ classify 映射为 `review_unavailable`。"""
    when = classify_rejection(
        gate_rejected=False,
        failure_category="MODEL_RELAY_UNAVAILABLE",
        review_unavailable=True,
    )
    assert when is BackEdgeWhen.REVIEW_UNAVAILABLE


def test_review_unavailable_does_not_fire_for_other_categories() -> None:
    """反证：非模型不可用的类别（配置 / 校验）⇒ 不映射 review_unavailable。"""
    from packages.application.run_orchestration.phase_failures import _review_unavailable

    assert _review_unavailable(None) is False
    assert _review_unavailable(type("C", (), {"value": "CONFIGURATION"})()) is False
    assert _review_unavailable(type("C", (), {"value": "VALIDATION_FAILURE"})()) is False
    assert _review_unavailable(type("C", (), {"value": "MODEL_RELAY_UNAVAILABLE"})()) is True


def test_audit_incomplete_reaches_rejection_for_through_failure_step() -> None:
    """审计失败（audit_incomplete 事实）⇒ failure_or_deferred 走 rejection_for 命中回边。"""
    from packages.application.run_orchestration.phase_failures import failure_or_deferred

    state = BackEdgeState(
        declarations={
            "audit": (PhaseBackEdge(BackEdgeWhen.AUDIT_INCOMPLETE, "report", max_iterations=1),)
        }
    )
    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    deps = _deps(published, store, state)

    class _Tctx:
        task = replace(research_task(), run_id=ID(_RUN_ID))
        contract = replace(task_contract(), id="reproducibility_audit")
        spec_context = SessionSpecContext(
            role=_review_spec("reviewer_a")[2].role,
            agent=_review_spec("reviewer_a")[2].agent,
            frozen_manifest_digest="manifest-digest",
            phase_id="audit",
        )

        class ctx:
            run_id = _RUN_ID
            trace_id = "trace-1"

    class _Exec:
        retry_deferred = False
        failure_category = type("C", (), {"value": "VALIDATION_FAILURE"})()
        message = "reproducibility audit payload is incomplete: missing manifest_digest"
        audit_incomplete = True
        document = None

    step = failure_or_deferred(deps, _Tctx(), _Exec())
    assert step.rejected is not None, step
    assert step.rejected.trigger is BackEdgeWhen.AUDIT_INCOMPLETE
    assert step.rejected.verdict_text.startswith("task ")


# ───────────────────────── 2b. 全回路：双评审跑完 → 组末判负 → 回边重入 plan


def test_panel_rejected_reenters_the_goto_phase_after_both_reviewers_ran(
    monkeypatch: Any,
) -> None:
    """全回路：两位评审者都跑完才回边；重入的 plan 任务拿到逐字判词；最终成功。

    受控执行体（`_execute_one_task` 替换）：`review` 相的两个任务第 1 遍都交失败
    （COMPLETE_THEN_JUDGE ⇒ 记账不短路），组末聚合判负 ⇒ `review_rejected` 回边到
    `plan` 重入；第 2 遍全过。断言：① 两位评审者在回边前都已执行（不是第一位就短路）；
    ② `plan` 被重入一次、且第二次的 `phase_rejection_prompt` 等于组末判词（逐字）；
    ③ run 收敛 `SUCCEEDED`；④ 非 goto 相（review）不挂判词。
    """
    from packages.application.run_orchestration import phase_runner as pr
    from packages.application.run_orchestration.phase_failures import PhaseStep

    store = FakeArtifactStore()
    published: list[tuple[Any, dict[str, object]]] = []
    state = _panel_state(max_iterations=1)
    review_round = {"n": 0}
    seen: list[tuple[str, str | None]] = []

    def one_task(deps: Any, tctx: Any) -> Any:
        phase = tctx.spec_context.phase_id
        seen.append((phase, tctx.spec_context.phase_rejection_prompt))
        if phase == "review":
            review_round["n"] += 1
            if review_round["n"] <= 2:
                return PhaseStep(failure=deps.fail(_RUN_ID, "gate reject", False), verdict="REJECT")
        return PhaseStep(handoff={"summary": "ok"}, verdict="PASS")

    monkeypatch.setattr(pr, "_execute_one_task", one_task)
    specs = (
        (
            replace(research_task(), id=ID.generate(), run_id=ID(_RUN_ID)),
            task_contract(),
            SessionSpecContext(
                role=role_definition(),
                agent=replace(agent_spec(), id="director", role="researcher"),
                frozen_manifest_digest="m",
                phase_id="plan",
            ),
        ),
        *_panel_group(),
    )
    outcome = pr.execute_phases(_deps(published, store, state), _ctx(specs))

    assert outcome.state == ResearchRunState.State.SUCCEEDED, outcome
    # ① 两位评审者都在回边之前跑过（第 1 轮 review 两个任务、第 2 轮两个任务 = 4 次）
    review_calls = [phase for phase, _prompt in seen if phase == "review"]
    assert len(review_calls) == 4, review_calls
    # ② plan 重入一次；第 2 次带逐字判词（等于组末聚合消息）
    plan_prompts = [prompt for phase, prompt in seen if phase == "plan"]
    assert len(plan_prompts) == 2, plan_prompts
    assert plan_prompts[0] is None
    assert plan_prompts[1] == _REVIEW_VERDICT, plan_prompts
    # ④ 非 goto 相（review）不挂判词
    assert all(prompt is None for phase, prompt in seen if phase == "review")


# ─────────────────────────────────────────── 4. 旗舰协议


def _compile_manuscript() -> Any:
    protocol = load_protocol("examples/protocols/direction_to_manuscript_v1.yaml")
    result = compile_protocol(protocol, load_catalog_snapshot(), load_project_settings())
    assert result.plan is not None, [f.message for f in result.findings]
    return result.plan


def test_the_flagship_review_phase_declares_the_review_rejected_back_edge() -> None:
    plan = _compile_manuscript()
    review = next(phase for phase in plan.phases if phase.id == "review")
    edges = [(edge.when, edge.goto, edge.max_iterations) for edge in review.on_result]
    assert edges == [(BackEdgeWhen.REVIEW_REJECTED, "plan", 1)], edges


def test_the_flagship_review_contract_completes_the_panel_before_judging() -> None:
    plan = _compile_manuscript()
    review = next(phase for phase in plan.phases if phase.id == "review")
    catalog = load_catalog_snapshot()
    contract = catalog.task_contracts[review.task_contract_refs[0]]
    assert contract.failure_policy_view().panel_completes_before_judging is True


def test_the_flagship_review_phase_panel_plan_is_true() -> None:
    """旗舰评审格（两位评审者 + multi_role_review）满足 panel_plan（先评完再判）。"""
    plan = _compile_manuscript()
    catalog = load_catalog_snapshot()
    review = next(phase for phase in plan.phases if phase.id == "review")
    contract = catalog.task_contracts[review.task_contract_refs[0]]
    specs = [
        SessionSpecContext(
            role=role_definition(),
            agent=replace(agent_spec(), id=agent_id, role="researcher"),
            frozen_manifest_digest="d",
            phase_id="review",
        )
        for agent_id in ("a", "b")
    ]
    assignments = [(replace(research_task(), id=ID.generate()), contract, spec) for spec in specs]
    assert panel_plan(tuple(assignments)) is True
