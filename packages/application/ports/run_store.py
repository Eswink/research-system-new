"""RunStore Port：ResearchRun 状态存储（M13-R1 引入）。

职责：run 生命周期状态的持久化（M13-R1 WP-M1：API 重启后 run 状态
可恢复，Timeline 事件端点不再被内存注册表 gate 挡住）。
非职责：不做任务/事件存储（WorkflowEngine/Outbox 负责）；不决定
状态机语义（domain ResearchRunState 唯一权威）。
M14 PostgreSQL canonical state 落地后走同一 Port。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from packages.domain.run import ResearchRun


@runtime_checkable
class RunStore(Protocol):
    """ResearchRun 存储；CRUD 语义由实现保证。"""

    def list_runs(self, project_id: str | None = None) -> list[ResearchRun]: ...

    def get_run(self, run_id: str) -> ResearchRun: ...

    def save_run(self, run: ResearchRun) -> None: ...

    def for_program(self, program_id: str) -> tuple[ResearchRun, ...]: ...

    def claim_ready_run(self) -> ResearchRun | None: ...

    """原子认领一条 `READY` 的 run（GOAL-20261215-127 EC-09）。

    认领 = 条件更新 `READY → START → RUNNING`（只对仍处 `READY` 的行生效）并返回
    迁移后的 run 行；没有可认领行 / 竞争失败 ⇒ `None`。并发认领同一行只有一个赢家
    （SQLite 条件更新 `rowcount == 1` / PG `FOR UPDATE SKIP LOCKED` + 条件更新），
    因此「两次认领同一条 ⇒ 只执行一次」由存储层仲裁，不靠调用方互斥。
    """

    """某研究程序的全部 run，按 `program_index` **升序**（GOAL-20261008-037 EC-01）。

    它是「程序推进到第几轮」的唯一 canonical 查询面：驱动据此判序号与去重，
    不依赖任何侧表（关联就在 run 自身的 `program_id` / `program_index` 上）。
    """
