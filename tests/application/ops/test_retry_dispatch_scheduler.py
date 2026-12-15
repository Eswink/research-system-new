"""重排派发守护线程（GOAL-003 cycle 19 / PLAN-20260915-082）。

覆盖"派发方真的会来取"这件事的可证伪断言：

1. 到期的停车 run ⇒ 续跑并把结果写回 canonical run（store 被 save）；
2. 没到期 ⇒ 一次都不动（判定由 adapter 的权威时钟做，本类不自己拿墙钟比）；
3. 用户手动暂停（没有到期的重排）⇒ 不碰（区分"重排停车"与"用户暂停"）；
4. 本进程没有续跑上下文（重启后）⇒ 跳过，不假装能续跑；
5. 单个 run 抛错不影响整轮（下一个 pass 重新评估）。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from packages.domain.core import ID
from packages.domain.protocol_source import ProtocolSource
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState
from services.api.scheduler import RetryDispatchDeps, RetryDispatchScheduler

_RUN_ID = "3a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


@dataclass
class _RunStore:
    runs: list[ResearchRun] = field(default_factory=list)
    saved: list[tuple[str, str]] = field(default_factory=list)
    #: GOAL-20261215-126 EC-05：按 canonical 状态注入写失败次数（模拟存储抖动）。
    fail_states: dict[str, int] = field(default_factory=dict)

    def list_runs(self) -> list[ResearchRun]:
        return list(self.runs)

    def save_run(self, run: ResearchRun) -> None:
        remaining = self.fail_states.get(run.state, 0)
        if remaining > 0:
            self.fail_states[run.state] = remaining - 1
            raise RuntimeError("store write failed")
        self.saved.append((run.id.value, run.state))


@dataclass
class _Workflow:
    due: dict[str, tuple[str, ...]] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)
    boom: bool = False

    def due_retry_task_ids(self, run_id: str) -> tuple[str, ...]:
        self.asked.append(run_id)
        if self.boom:
            raise RuntimeError("read face down")
        return self.due.get(run_id, ())


@dataclass
class _Runs:
    contexts: set[str] = field(default_factory=set)
    resumed: list[str] = field(default_factory=list)
    outcome_state: str = ResearchRunState.State.SUCCEEDED
    boom: bool = False
    compensations: list[tuple[str, str]] = field(default_factory=list)
    compensation_failures: list[tuple[str, str, str]] = field(default_factory=list)
    compensation_raises: bool = False
    failure_event_raises: bool = False
    boom_only: set[str] | None = None

    def has_paused_context(self, run_id: str) -> bool:
        return run_id in self.contexts

    def resume_paused(self, run_id: str, run: Any) -> Any:
        if self.boom and (self.boom_only is None or run_id in self.boom_only):
            raise RuntimeError("resume exploded")
        self.resumed.append(run_id)
        return replace(run, state=self.outcome_state)

    def compensate_failed_resume(self, run: Any, failure: BaseException) -> Any:
        """与真实现同形：放回 PAUSED（迁移 + 记原因在真实现里发事件）。"""
        if self.compensation_raises:
            raise RuntimeError("compensation exploded")
        self.compensations.append((run.id.value, type(failure).__name__))
        return run.transition(ResearchRunState.Transition.PAUSE)

    def publish_compensation_failure(self, run_id: str, failure: BaseException, state: Any) -> None:
        """补偿失败留痕（EC-06 (b)）；真实现里这一步是发 canonical 事件。"""
        if self.failure_event_raises:
            raise RuntimeError("even the event cannot be published")
        self.compensation_failures.append((run_id, type(failure).__name__, str(state)))


def _run(
    state: str = ResearchRunState.State.PAUSED,
    *,
    protocol_source: ProtocolSource | None = None,
) -> ResearchRun:
    return ResearchRun(
        id=ID(_RUN_ID),
        project_id="project-1",
        protocol_id="protocol-1",
        state=state,
        protocol_source=protocol_source,
    )


def _scheduler(
    *,
    run: ResearchRun | None = None,
    due: tuple[str, ...] = ("task-1",),
    context: bool = True,
) -> tuple[RetryDispatchScheduler, _Workflow, _Runs, _RunStore]:
    workflow = _Workflow(due={_RUN_ID: due} if due else {})
    runs = _Runs(contexts={_RUN_ID} if context else set())
    store = _RunStore(runs=[run or _run()])
    scheduler = RetryDispatchScheduler(
        RetryDispatchDeps(runs=runs, runs_store=store, workflow=workflow)
    )
    return scheduler, workflow, runs, store


def test_a_due_retry_is_dispatched_and_the_run_state_is_saved() -> None:
    scheduler, _, runs, store = _scheduler()

    dispatched = scheduler._execute_pass()

    assert dispatched == 1
    assert runs.resumed == [_RUN_ID]
    assert store.saved == [
        (_RUN_ID, ResearchRunState.State.RUNNING),
        (_RUN_ID, ResearchRunState.State.SUCCEEDED),
    ], "先迁到 RUNNING（暂停谓词读的就是它），再把续跑结果写回"


def test_nothing_due_means_no_dispatch() -> None:
    """没到期（`due_retry_task_ids` 为空）⇒ 一次都不动。"""
    scheduler, workflow, runs, store = _scheduler(due=())

    assert scheduler._execute_pass() == 0
    assert runs.resumed == []
    assert store.saved == []
    assert workflow.asked == [_RUN_ID], "到期判定必须真的问过 workflow 读面"


def test_a_user_paused_run_is_left_alone() -> None:
    """用户手动暂停没有到期的重排 ⇒ 不碰它（本进程有上下文也不行）。"""
    scheduler, _, runs, store = _scheduler(due=(), context=True)

    assert scheduler._execute_pass() == 0
    assert runs.resumed == []
    assert store.saved == []


def test_a_run_without_local_context_is_skipped() -> None:
    """本进程没有续跑上下文（重启后）⇒ 跳过；并如实问过读面之前先看上下文。"""
    scheduler, workflow, runs, store = _scheduler(context=False)

    assert scheduler._execute_pass() == 0
    assert runs.resumed == []
    assert store.saved == []
    assert workflow.asked == [], "没有上下文就不该去问有没有到期的重排"


def test_a_run_in_another_state_is_not_touched() -> None:
    scheduler, workflow, runs, _ = _scheduler(run=_run(ResearchRunState.State.RUNNING))

    assert scheduler._execute_pass() == 0
    assert runs.resumed == []
    assert workflow.asked == []


def test_one_bad_run_does_not_break_the_pass() -> None:
    """单个 run 的读面失败 ⇒ 本轮跳过它（返回 0），不把异常抛出守护线程。"""
    scheduler, workflow, runs, store = _scheduler()
    workflow.boom = True

    assert scheduler._execute_pass() == 0
    assert runs.resumed == []
    assert store.saved == [], "读面失败连状态都不该动"


def test_a_failed_resume_is_compensated_back_to_paused() -> None:
    """续跑失败不留悬空 RUNNING（GOAL-004 cycle 7 = EC-06）：放回 PAUSED 并记原因。"""
    scheduler, workflow, runs, store = _scheduler()
    workflow.boom = False
    runs.boom = True

    assert scheduler._execute_pass() == 0, "失败的那条不算派发成功"

    assert runs.compensations == [(_RUN_ID, "RuntimeError")], "补偿必须真的发生（带原因类型）"
    assert store.saved == [
        (_RUN_ID, ResearchRunState.State.RUNNING),
        (_RUN_ID, ResearchRunState.State.PAUSED),
    ], "先迁 RUNNING（续跑需要），失败后补偿回 PAUSED——不留悬空 RUNNING"


def test_a_failed_compensation_is_recorded_and_the_pass_survives() -> None:
    """补偿**本身**失败也要留痕（GOAL-006 cycle 6 = EC-06 (b)）——但整轮不因此中断。"""
    scheduler, _, runs, store = _scheduler()
    runs.boom = True
    runs.compensation_raises = True

    assert scheduler._execute_pass() == 0, "补偿都没做成的 run 不算派发成功（也不抛出去）"

    assert runs.compensation_failures == [
        (_RUN_ID, "RuntimeError", ResearchRunState.State.RUNNING)
    ], "留痕要带上补偿失败的类型与当时 canonical 仍停的状态"
    assert store.saved == [
        (_RUN_ID, ResearchRunState.State.RUNNING),
        (_RUN_ID, ResearchRunState.State.PAUSED),
    ], "GOAL-126 EC-05：补偿事件发布失败不妨碍状态迁移落库 ⇒ 不留悬空 RUNNING"


def test_one_bad_run_does_not_break_the_compensation_of_another() -> None:
    """一条 run 的补偿失败不影响同轮其它 run（既有约定不变）。"""
    scheduler, workflow, runs, store = _scheduler()
    runs.boom = True
    runs.boom_only = {_RUN_ID}
    runs.compensation_raises = True
    second = _run()
    second_id = "5b2c3d4e-6f70-4a8b-9c0d-1e2f3a4b5c6d"
    store.runs.append(replace(second, id=ID(second_id)))
    workflow.due[second_id] = ("task-2",)
    runs.contexts.add(second_id)

    assert scheduler._execute_pass() == 1, "同轮里另一条 run 照常被续跑"

    assert runs.compensation_failures == [(_RUN_ID, "RuntimeError", ResearchRunState.State.RUNNING)]
    assert store.saved[-1] == (second_id, ResearchRunState.State.SUCCEEDED)


def test_even_an_unpublishable_failure_event_does_not_break_the_pass() -> None:
    """地板（RECHECK-090 W-4 的诚实边界）：连留痕事件都发不出去时仍有既有语义——不中断整轮。"""
    scheduler, _, runs, store = _scheduler()
    runs.boom = True
    runs.compensation_raises = True
    runs.failure_event_raises = True

    assert scheduler._execute_pass() == 0

    assert runs.compensation_failures == [], "发布面也挂了 ⇒ 只剩遥测（这条边界是显式登记的）"
    assert store.saved == [
        (_RUN_ID, ResearchRunState.State.RUNNING),
        (_RUN_ID, ResearchRunState.State.PAUSED),
    ], "GOAL-126 EC-05：事件发不出去也要把停车态写下去（不留悬空 RUNNING）"


def test_a_compensated_run_can_be_resumed_on_the_next_pass() -> None:
    """补偿后可重入：同一入口下一轮 pass 真的能把它续起来（不是把它钉死在停车态）。"""
    scheduler, _, runs, store = _scheduler()
    runs.boom = True
    assert scheduler._execute_pass() == 0
    assert store.saved[-1] == (_RUN_ID, ResearchRunState.State.PAUSED)

    runs.boom = False
    assert scheduler._execute_pass() == 1, "补偿只是回到可重试的状态，不是终局"

    assert store.saved[-1] == (_RUN_ID, ResearchRunState.State.SUCCEEDED)
    assert runs.resumed == [_RUN_ID]


# --- GOAL-003 cycle 20：本进程没有上下文时按 durable 来源重建续跑 ---

_SOURCE = ProtocolSource(protocol_path="examples/protocols/sort_analysis_v1.yaml")


@dataclass
class _Outcome:
    state: str


@dataclass
class _Attempt:
    outcome: _Outcome | None = None
    refusal: str | None = None


@dataclass
class _Rebuilder:
    attempts: list[str] = field(default_factory=list)
    refusal: str | None = None

    def __call__(self, run: Any) -> _Attempt:
        self.attempts.append(run.id.value)
        if self.refusal is not None:
            return _Attempt(refusal=self.refusal)
        return _Attempt(outcome=_Outcome(state=ResearchRunState.State.SUCCEEDED))


def _scheduled_for_rebuild(
    *, source: ProtocolSource | None = _SOURCE
) -> tuple[RetryDispatchScheduler, _RunStore, _Rebuilder, _Runs]:
    workflow = _Workflow(due={_RUN_ID: ("task-1",)})
    runs = _Runs(contexts=set())  # 重启后：本进程没有续跑上下文
    store = _RunStore(runs=[_run(protocol_source=source)])
    rebuilder = _Rebuilder()
    scheduler = RetryDispatchScheduler(
        RetryDispatchDeps(runs=runs, runs_store=store, workflow=workflow, rebuild=rebuilder)
    )
    return scheduler, store, rebuilder, runs


def test_without_a_local_context_a_recorded_source_is_rebuilt_and_resumed() -> None:
    """重启后没有上下文 ⇒ 按 run 记下的来源重建续跑（cycle 20 的新入口）。"""
    scheduler, store, rebuilder, _ = _scheduled_for_rebuild()

    dispatched = scheduler._execute_pass()

    assert dispatched == 1
    assert rebuilder.attempts == [_RUN_ID], "重建入口必须被真的调用"
    assert store.saved == [
        (_RUN_ID, ResearchRunState.State.RUNNING),
        (_RUN_ID, ResearchRunState.State.SUCCEEDED),
    ]


def test_a_refused_rebuild_puts_the_run_back_to_parked() -> None:
    """重建被诚实拒绝 ⇒ 放回停车状态（本进程一个任务都没执行，不假装 RUNNING）。"""
    scheduler, store, rebuilder, _ = _scheduled_for_rebuild()
    rebuilder.refusal = "run has no recorded protocol source"

    assert scheduler._execute_pass() == 0
    assert store.saved == [
        (_RUN_ID, ResearchRunState.State.RUNNING),
        (_RUN_ID, ResearchRunState.State.PAUSED),
    ], "拒绝之后 canonical 必须回到 PAUSED"


def test_a_run_without_a_recorded_source_is_not_even_considered() -> None:
    """没有来源可重建 ⇒ 连 canonical 都不碰（不把"没有入口"伪装成"派发过一次"）。"""
    scheduler, store, rebuilder, runs = _scheduled_for_rebuild(source=None)

    assert scheduler._execute_pass() == 0
    assert store.saved == []
    assert rebuilder.attempts == []
    assert runs.resumed == []


# --- GOAL-20261215-126 EC-05：补偿落盘失败不得留悬空 RUNNING -------------------


def test_a_single_compensation_write_failure_is_absorbed_within_the_pass() -> None:
    """一次写抖动：就地重试就够 —— 同一轮 pass 结束时 canonical 是 PAUSED。"""
    scheduler, _, runs, store = _scheduler()
    runs.boom = True
    store.fail_states[ResearchRunState.State.PAUSED] = 1

    assert scheduler._execute_pass() == 0

    assert store.saved[-1] == (_RUN_ID, ResearchRunState.State.PAUSED), (
        "补偿写失败一次仍须在同一轮内落成停车态"
    )


def test_a_persistent_compensation_write_failure_is_retried_on_the_next_pass() -> None:
    """持续写失败：那一版 canonical 进重试队列；存储恢复后下一轮必须抹平。"""
    scheduler, _, runs, store = _scheduler()
    runs.boom = True
    store.fail_states[ResearchRunState.State.PAUSED] = 99

    assert scheduler._execute_pass() == 0
    assert store.saved == [(_RUN_ID, ResearchRunState.State.RUNNING)], "写不进去时不得伪造 PAUSED"
    assert scheduler._pending_saves, "这一版 canonical 必须在重试队列里（可重试的停车态）"

    store.fail_states[ResearchRunState.State.PAUSED] = 0
    scheduler._execute_pass()

    assert store.saved[-1] == (_RUN_ID, ResearchRunState.State.PAUSED), (
        "存储恢复后下一轮把停车态写平"
    )
    assert not scheduler._pending_saves, "写平之后队列必须清空"


def test_a_failed_compensation_write_names_the_write_failure() -> None:
    """点名原因：补偿失败事件说的是**写失败**，不是最初那次续跑失败。"""
    scheduler, _, runs, store = _scheduler()
    runs.boom = True
    store.fail_states[ResearchRunState.State.PAUSED] = 99

    scheduler._execute_pass()

    assert runs.compensation_failures == [
        (_RUN_ID, "RuntimeError", ResearchRunState.State.RUNNING)
    ], runs.compensation_failures
