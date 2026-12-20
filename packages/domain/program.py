"""研究程序域实体（GOAL-20261008-037 EC-01/EC-02）。

「研究程序」= 一个项目下、按**结论驱动**顺次推进的**多轮 run** 的编排单位
（MAINLINE 程序表序 5：多轮 run + 跨 run 知识累积）。

两条硬约束（写进类型与校验，而不是靠调用方自律）：

1. **关联落 canonical**：程序 ↔ run 的关联记在 `ResearchRun.program_id` /
   `program_index` 上（与 run 的写入同一次落库），**不**记在日志 / 侧表 / 时间推断里。
2. **决策是事实**：每次推进（含 WAIT / STOP / DEDUP）都落一条
   `ProgramDecision`，其 `cited_facts` 是被引 canonical 事实的**原文**（逐字），
   读面据此能回答「第 N 轮：为何继续 / 为何停」。

**两个边界**（不越界）：

- 本模块**不**定义 run 的状态机（那是 `ResearchRunState` 的权威）；
  「上一轮是否终态」由调用方按 run 事实判定。
- 本模块**不**读存储（纯值对象）；读取与写入由 `ProgramStore` 端口承担。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from packages.domain.core import Timestamp


class ProgramDecisionKind(StrEnum):
    """一次推进的判定种类（**可区分**：结论面与护栏面不混用同一种类）。"""

    START = "START"
    """程序内还没有 run ⇒ 起第 1 轮。"""

    CONTINUE = "CONTINUE"
    """上一轮落库结论命中声明式规则 ⇒ 起下一轮。"""

    STOP_RULE = "STOP_RULE"
    """上一轮落库结论**不**命中规则 ⇒ 按结论停（不是护栏停）。"""

    STOP_GUARDRAIL = "STOP_GUARDRAIL"
    """结论面判「续」，但下一轮序号超过 `max_runs` ⇒ 按**上界护栏**停（可区分）。"""

    WAIT = "WAIT"
    """上一轮**尚未终止** ⇒ 本轮不推进（不重复起 run、不伪造结论）。"""

    DEDUP = "DEDUP"
    """目标序号的 run **已存在** ⇒ 幂等命中：不产生第二个 run，只留一条去重事实。"""

    # GOAL-20261008-040 EC-02：**失败面与取消面各归各的**（「没有结论」不得被读成
    # 「结论说停」—— 前者是执行面故障，后者是科学判断，处置相反）。
    STOP_RUN_FAILED = "STOP_RUN_FAILED"
    """上一轮**执行失败**（`state == FAILED`）：**没有结论可依** ⇒ 失败停（点名「未获结论」）。"""

    STOP_CANCELLED = "STOP_CANCELLED"
    """上一轮被**取消**（`state == CANCELLED`）：取消是**人的决定** ⇒ 停，且**不**自动重试。"""

    RETRY_FAILED_RUN = "RETRY_FAILED_RUN"
    """上一轮失败但**声明允许重试且未用尽** ⇒ 重试**同序号**（有界：计数落决策、超界点名）。"""

    # GOAL-20261009-041 EC-02：**失败重试面的崩溃窗口**（认领了同序号却未落库）。
    # 与结论面的 `DEDUP` **同类不同面**：那里认领的是**下一序号**的新 run，这里认领的是
    # **同一序号**的重试；两者都**不产生第二个 run**，但读面必须分得清是哪一面。
    DEDUP_FAILED_RUN = "DEDUP_FAILED_RUN"
    """上一条重试已认领本序号（run id 记在决策里）但该 run **未落库** ⇒ 幂等命中：
    不再起第二个同序号 run，点名认领的 run 与已认领数；该**认领**同样**计入**尝试数
    （否则声明的上界可被反复的崩溃窗口无限绕过）。"""

    # GOAL-20261010-044 EC-02：**非终态面的两类等待必须可区分**（「等人」≠「等机器」）。
    # 序 8 消灭的是「没有结论 vs 结论说停」；本条是同一病在非终态面：`WAIT` 此前把
    # 「这一轮还在跑」与「停在人工闸门等人拍板」混成一体 ⇒ 恢复路径无法回答「该等谁」。
    WAIT_FOR_APPROVAL = "WAIT_FOR_APPROVAL"
    """上一轮**停在人工闸门**（`state == WAITING_FOR_APPROVAL` / `PAUSED`）⇒ 等**人**拍板：
    与 `WAIT`（等**机器**跑完）**互不混用**；判词点名待审批的标识（查不到也点名）。"""


@dataclass(frozen=True, slots=True)
class ProgramContinueRule:
    """声明式的续跑规则：读上一轮**落库**的评审判词（先结论）。

    `verdict_in` 命中上一轮任一落库评审结论的 `verdict` ⇒ 结论面判「续」；
    否则结论面判「停」。**判词逐字**进决策的 `cited_facts`（读面原文，不再加工）。
    """

    verdict_in: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.verdict_in:
            raise ValueError("continue rule needs at least one verdict")
        if any(not item for item in self.verdict_in):
            raise ValueError("continue rule verdicts must not be empty")


@dataclass(frozen=True, slots=True)
class HybridGateDeclaration:
    """**混合式**人工闸门的声明（GOAL-20261012-060 EC-02）—— 两个维度**同时生效**。

    为什么是一个值对象而不是两个并列字段：两个维度**缺一不可**（只给一半就不是混合式 ——
    那是序 23 的多点或序 16 的条件式），把它们放进同一个对象 ⇒ 「只声明一半」在**构造上**
    写不出来（`__post_init__` 拒，不是靠调用方自律）。

    **两个维度**：

    - `at_indexes`：**这一组**序号各自跑完之后停下等人（与序 23 的多点**同一语义**）；
    - `on_verdicts`：上一轮落库判词命中其中之一时停下等人（与序 16 的条件式**同一语义**）。

    任一命中即停，判词**各自点名**是哪一维（或两维）命中的 —— 这是本形态成立的前提。
    """

    at_indexes: tuple[int, ...]
    on_verdicts: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.at_indexes:
            raise ValueError("hybrid gate at_indexes must name at least one index when declared")
        if not self.on_verdicts:
            raise ValueError("hybrid gate on_verdicts must name at least one verdict when declared")
        if any(not item for item in self.on_verdicts):
            raise ValueError("hybrid gate on_verdicts must not be empty strings")


@dataclass(frozen=True, slots=True)
class ResearchGoalTarget:
    """程序级目标声明（GOAL-20261220-131 EC-06）：指标 + 阈值 + 最大轮数。

    结构化声明：`metric`（指标名，来自本 run 落库读数）/ `operator`（GT/GTE/EQ/LTE/LT）/
    `threshold`（数值，Decimal，canonical JSON 友好）/ `max_rounds`（最大轮数，可选：
    缺省 `None` = 用程序的 `max_runs` 作上界）。缺省 `None`（程序未声明 goal target）
    ⇒ 行为逐字不变（既有 `continue_rule` 语义）。
    """

    metric: str
    operator: str
    threshold: Decimal
    max_rounds: int | None = None

    def __post_init__(self) -> None:
        if not self.metric:
            raise ValueError("goal target metric must not be empty")
        if self.operator not in ("GT", "GTE", "EQ", "LTE", "LT"):
            raise ValueError(
                f"goal target operator must be one of GT/GTE/EQ/LTE/LT, got {self.operator!r}"
            )
        if self.max_rounds is not None and self.max_rounds < 1:
            raise ValueError("goal target max_rounds must be >= 1")


def goal_target_met(target: ResearchGoalTarget, value: Decimal) -> bool:
    """目标指标是否达标（确定性比较；与 `acceptance._compare` 同口径）。"""
    op = target.operator
    if op == "GT":
        return value > target.threshold
    if op == "GTE":
        return value >= target.threshold
    if op == "EQ":
        return value == target.threshold
    if op == "LTE":
        return value <= target.threshold
    if op == "LT":
        return value < target.threshold
    return False


@dataclass(frozen=True, slots=True)
class ResearchProgram:
    """一次「研究程序」的声明（项目内、按协议推进的多轮 run 编排单位）。"""

    id: str
    project_id: str
    protocol_id: str
    max_runs: int
    continue_rule: ProgramContinueRule
    # GOAL-20261008-040 EC-02：**每个序号允许的尝试数**（失败后可按声明重试）。
    # 缺省 `1` = **不重试**（既有行为逐字不变）；>1 = 允许同序号重起，**有界**
    # （计数由 `for_program` 的同序号 run 数算，不落第二套计数存储）。
    max_attempts_per_index: int = 1
    # GOAL-20261010-046 EC-02：**程序级人工闸门**（可选声明；缺省 `None` = **不设闸门**
    # ⇒ 既有行为逐字不变）。语义 = 「第 N 轮**跑完之后**的推进停下等人看结果」——
    # 与 phase 面的 `HUMAN_GATE` 同一件事（那里是 phase 维度，这里是**程序轮次**维度）。
    # 为什么是程序自己声明：此前「人在环」只能由**别人**（协议 phase 闸门 / 外部操作）制造，
    # 编排能力里没有它 ⇒「中断后可接回」缺了**中断可声明**这一半。
    human_gate_at_index: int | None = None
    # GOAL-20261010-048 EC-02：**条件式人工闸门**（可选声明；缺省 `None` = **不设**
    # ⇒ 既有行为逐字不变）。语义 = 「上一轮落库的**判词取值命中其中之一**时，停下等人看结果」
    # —— 与 `continue_rule.verdict_in` **同一族**（那里是「命中 ⇒ 续」，这里是「命中 ⇒ 停」），
    # 形态**照抄**它：**可机检的取值集合**，不是自由文本、不引入表达式引擎。
    # 与 `human_gate_at_index` **互斥**（同时声明 ⇒ 点名拒绝）：两条闸门声明各有各的
    # 求值时序（按序号 / 按落库事实），并存会让「为什么停」读不出是哪一条**要求**的。
    human_gate_on_verdicts: tuple[str, ...] | None = None
    # GOAL-20261011-055 EC-02：**多点人工闸门**（可选声明；缺省 `None` = **不设**
    # ⇒ 既有行为逐字不变）。语义 = 「**这一组**序号**各自**跑完之后，推进停下等人看结果」
    # —— 序 14 的单点形态只能声明**一个**点（类型是单个可选整数），本形态让它成为**一组**
    # （`Z-1`：此前**结构上**做不到「第 1 轮与第 3 轮各停一次」）。
    # 与另外两条声明**互斥**（同时声明 ⇒ 点名拒绝）：一次只用一种闸门形态，
    # 「为什么停」才读得出是**哪一条**要求的。
    human_gate_at_indexes: tuple[int, ...] | None = None
    # GOAL-20261011-056 EC-03：**等待的时限界**（可选声明；缺省 `None` = **不催、不报超期**
    # ⇒ 既有行为逐字不变）。语义 = 「本轮等人拍板**超过**这么多秒 ⇒ 判词**点名**它等太久了」。
    # **与三种闸门声明正交**（那三条决定「停在哪」，本条决定「停多久要说话」）——
    # 因此**不参与互斥**：单点 / 条件式 / 多点都能配它。
    # **只点名，不自动放行 / 不自动拒绝**（决定权仍在人）。
    gate_nudge_after_seconds: int | None = None
    # GOAL-20261012-060 EC-02：**混合式人工闸门**（可选声明；缺省 `None` = **不设**
    # ⇒ 既有行为逐字不变）。语义 = 「**这一组**序号各自跑完之后停下等人」**且**「上一轮落库
    # 判词命中其中之一时也停下等人」—— 两个维度**同时生效**（任一命中即停，判词**各自点名**
    # 是哪一维命中的）。
    # 为什么单列一个形态而不是解除互斥：三条既有声明各有各的**语义**（序 14 按序号 / 048 按
    # 落库事实 / 055 按一组序号），把它们**同时声明**会让「为什么停」读不出是哪一条要求的
    # —— 那条互斥是**同一维度**上的重复声明纪律，**本轮不解除**（承 GOAL-20261011-055 的
    # `_validate_gate_exclusivity`）。本形态是**一维组合**：序号组 × 取值集合，两种触发
    # 分开点名 ⇒ 「为什么停」仍读得出。
    # 与另外三条声明**互斥**（同时声明 ⇒ 点名拒绝，理由同上）。
    human_gate_hybrid: HybridGateDeclaration | None = None
    #: GOAL-20261220-131 EC-06：程序级 goal target（可选；缺省 `None` ⇒ 逐字不变）。
    goal_target: ResearchGoalTarget | None = None
    created_at: Timestamp = field(default_factory=Timestamp.now)
    updated_at: Timestamp = field(default_factory=Timestamp.now)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("program id must not be empty")
        if not self.project_id:
            raise ValueError("program project_id must not be empty")
        if not self.protocol_id:
            raise ValueError("program protocol_id must not be empty")
        if self.max_runs < 1:
            raise ValueError("max_runs must be >= 1")
        if self.max_attempts_per_index < 1:
            raise ValueError("max_attempts_per_index must be >= 1")
        _validate_gate_declarations(self)

    @property
    def condition_gate_hit(self) -> bool:
        """是否声明了**条件式**闸门（读面 / 判定面用来区分两条声明的**来源**）。"""
        return self.human_gate_on_verdicts is not None

    @property
    def multi_point_gate_hit(self) -> bool:
        """是否声明了**多点**闸门（GOAL-20261011-055；同 `condition_gate_hit` 的用途）。"""
        return self.human_gate_at_indexes is not None

    @property
    def hybrid_gate_hit(self) -> bool:
        """是否声明了**混合式**闸门（GOAL-20261012-060；同 `condition_gate_hit` 的用途）。"""
        return self.human_gate_hybrid is not None


def _validate_gate_declarations(program: ResearchProgram) -> None:
    """三条闸门声明的校验（序 14 的序号 / 048 的条件 / 055 的**多点**）——**坏声明必须点名**。

    抽出成模块级函数是为了守住**函数 ≤ 50 行 / 复杂度 ≤ 10** 两道门（`__post_init__`
    此前已 8 个分支）；三条声明各自单列**再加**互斥校验，是同一手法（语义未变）。
    """
    _validate_single_point_gate(program)
    _validate_nudge_bound(program)
    _validate_condition_gate(program)
    _validate_multi_point_gate(program)
    _validate_hybrid_gate(program)
    _validate_gate_exclusivity(program)


def _validate_single_point_gate(program: ResearchProgram) -> None:
    """序 14 的单点声明：序号必须在 `1..max_runs`（越界 ⇒ 点名）。"""
    if program.human_gate_at_index is not None and not (
        1 <= program.human_gate_at_index <= program.max_runs
    ):
        raise ValueError(
            "human_gate_at_index must be within 1..max_runs when declared "
            f"(got {program.human_gate_at_index}, max_runs={program.max_runs})"
        )


def _validate_nudge_bound(program: ResearchProgram) -> None:
    """GOAL-20261011-056 EC-03：**时限界**必须是**正整数**（零 / 负 ⇒ 点名拒绝）。

    坏界**点名**而不是静默当成「不催」—— 后者会让「我声明了界但没生效」变成看不见的故障。
    """
    bound = program.gate_nudge_after_seconds
    if bound is None:
        return
    if bound <= 0:
        raise ValueError(
            f"gate_nudge_after_seconds must be a positive integer when declared (got {bound})"
        )


def _validate_condition_gate(program: ResearchProgram) -> None:
    """GOAL-20261010-048 的条件式声明：至少一个取值、且都不是空串（坏值 ⇒ 点名）。"""
    declared = program.human_gate_on_verdicts
    if declared is None:
        return
    if not declared:
        raise ValueError("human_gate_on_verdicts must name at least one verdict when declared")
    if any(not item for item in declared):
        raise ValueError("human_gate_on_verdicts must not be empty strings")


def _validate_multi_point_gate(program: ResearchProgram) -> None:
    """GOAL-20261011-055 EC-02 的**多点**声明：非空、逐点都在 `1..max_runs`、**不得重复**。

    **越界与重复都点名**（不静默截断、不静默去重 —— 「点名而非静默降级」）：
    越界点**永远不会触发**（那一轮不存在），重复点会让「这一轮为什么停」看起来像声明了两次。
    """
    declared = program.human_gate_at_indexes
    if declared is None:
        return
    if not declared:
        raise ValueError("human_gate_at_indexes must name at least one index when declared")
    out_of_range = [item for item in declared if not (1 <= item <= program.max_runs)]
    if out_of_range:
        raise ValueError(
            "human_gate_at_indexes entries must be within 1..max_runs when declared "
            f"(got {out_of_range}, max_runs={program.max_runs})"
        )
    repeated = sorted({item for item in declared if list(declared).count(item) > 1})
    if repeated:
        raise ValueError(f"human_gate_at_indexes must not repeat an index (got {repeated})")


def _validate_hybrid_gate(program: ResearchProgram) -> None:
    """GOAL-20261012-060 EC-02 的**混合式**声明：逐点都在 `1..max_runs`、**不得重复**。

    两个维度各自的**非空**由 `HybridGateDeclaration.__post_init__` 保证（值对象在构造上
    就写不出「只声明一半」）；这里补**与 `max_runs` 有关**的那一半校验（值对象看不见它）。
    越界与重复**都点名**（与序 23 的多点声明**同一理由**）：越界点**永远不会触发**，
    重复点会让「这一轮为什么停」看起来像声明了两次。
    """
    declared = program.human_gate_hybrid
    if declared is None:
        return
    out_of_range = [item for item in declared.at_indexes if not (1 <= item <= program.max_runs)]
    if out_of_range:
        raise ValueError(
            "human_gate_hybrid at_indexes entries must be within 1..max_runs when declared "
            f"(got {out_of_range}, max_runs={program.max_runs})"
        )
    repeated = sorted({
        item for item in declared.at_indexes if list(declared.at_indexes).count(item) > 1
    })
    if repeated:
        raise ValueError(f"human_gate_hybrid must not repeat an index (got {repeated})")


def _validate_gate_exclusivity(program: ResearchProgram) -> None:
    """四条闸门声明**互斥**：一次只用一种形态（并用 ⇒ 点名拒绝）。

    理由与序 16 立这条时**逐字相同**：各条声明的**求值时序**不同（按序号 / 按落库事实 /
    按一组序号 / 按**一组序号 × 取值集合**），并存会让「为什么停」读不出是**哪一条**要求的。
    **055 的多点与 048 的条件式同样互斥**（本轮**不**解除既有互斥，也不把它放宽）；
    **060 的混合式**同列其中 —— 它**本身**就是「两维同时生效」的那一种形态，
    再叠别的声明同样会让「为什么停」读不出。
    """
    declared_forms = [
        name
        for name, value in (
            ("human_gate_at_index", program.human_gate_at_index),
            ("human_gate_on_verdicts", program.human_gate_on_verdicts),
            ("human_gate_at_indexes", program.human_gate_at_indexes),
            ("human_gate_hybrid", program.human_gate_hybrid),
        )
        if value is not None
    ]
    if len(declared_forms) > 1:
        raise ValueError(
            f"{' and '.join(declared_forms)} are mutually exclusive "
            "(more than one gate declaration would make 'why did it stop' unreadable)"
        )


@dataclass(frozen=True, slots=True)
class ProgramDecision:
    """一次推进的 canonical 事实（含被引事实的**原文**）。"""

    program_id: str
    after_index: int
    """本决策发生在第几轮之后（0 = 起第 1 轮之前）。"""

    kind: ProgramDecisionKind
    reason: str
    cited_run_id: str | None = None
    cited_facts: tuple[str, ...] = ()
    decided_at: Timestamp = field(default_factory=Timestamp.now)

    def __post_init__(self) -> None:
        if not self.program_id:
            raise ValueError("decision program_id must not be empty")
        if self.after_index < 0:
            raise ValueError("after_index must be >= 0")
        if not self.reason:
            raise ValueError("decision reason must not be empty")
