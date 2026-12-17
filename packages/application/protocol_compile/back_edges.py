"""L2 回边（`on_result`）的编译期判定（GOAL-20261129-118 EC-01）。

判什么（五类非法各自点名；合法回边零 finding）：

1. `goto` 指向不存在的相；
2. `goto` 不是本相的上游（自身重跑算合法上游）；
3. `max_iterations` 缺失或 `< 1`；
4. 最坏相数 `基线相数 + Σ k × 后缀(goto)` 超 `MAX_PROTOCOL_PHASES`（64）；
5. 与装配面 `RoundLoop` 覆盖同一相集（两套回路不得同时驱动一次 run）。

**为什么上限要能算**：不声明界就无法判断这次 run 的预算够不够，也无法证明协议不会挂死
（`docs/architecture/NESTED_LOOPS.md` §5）。`worst_case_phases` 随编译产物进语义摘要。

**上界怎么读（GOAL-20261217-129 EC-01）**：`max_iterations` 是**回边次数**上限而不是进入
次数上限（`BackEdgeState.can_reenter`：`entries − 1 < k`）⇒ 单条回边至多触发 k 次。运行期
重入的重跑面是 `reentry_suffix`：`goto` 在**执行序**中的整个后缀（`groups[start:]`，不只是
DAG 后代）。于是「首次执行 n 相 + 每个重入事件至多重跑一次后缀」给出
`n + Σ_e k_e × 后缀(goto_e)`；精确值由 `exact_worst_case_phases` 的 DP 交叉验证。
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from packages.application.protocol_compile.dag import compile_dag
from packages.domain.protocols import (
    MAX_PROTOCOL_PHASES,
    CompileFindingCode,
    FindingSeverity,
    PreflightFinding,
    ProtocolDefinition,
)

if TYPE_CHECKING:  # 只为类型：编译器与执行装配面不因此形成运行期依赖
    from packages.application.run_orchestration.round_loop import RoundLoop


def _finding(code: str, message: str, subject: str | None = None) -> PreflightFinding:
    return PreflightFinding(code, FindingSeverity.ERROR, message, subject)


def _upstream(phase_dag: dict[str, list[str]], phase_id: str) -> set[str]:
    """本相的**传递上游**（不含自身；自查重跑由调用方单独放行）。"""
    seen: set[str] = set()
    stack = list(phase_dag.get(phase_id, ()))
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(phase_dag.get(current, ()))
    return seen


def _edge_findings(
    protocol: ProtocolDefinition,
    phase_dag: dict[str, list[str]],
    round_loops: tuple[RoundLoop, ...],
) -> list[PreflightFinding]:
    known = {phase.id for phase in protocol.phases}
    findings: list[PreflightFinding] = []
    for phase in protocol.phases:
        upstream = _upstream(phase_dag, phase.id)
        for edge in phase.on_result:
            subject = f"phase:{phase.id}"
            if edge.goto not in known:
                findings.append(
                    _finding(
                        CompileFindingCode.BACK_EDGE_UNKNOWN_TARGET.value,
                        f"phase {phase.id} on_result goto unknown phase {edge.goto}",
                        subject,
                    )
                )
                continue
            if edge.goto != phase.id and edge.goto not in upstream:
                findings.append(
                    _finding(
                        CompileFindingCode.BACK_EDGE_NOT_UPSTREAM.value,
                        f"phase {phase.id} on_result goto {edge.goto} is not an upstream phase "
                        "(a back edge may only jump to itself or an ancestor)",
                        subject,
                    )
                )
            if edge.max_iterations is None or edge.max_iterations < 1:
                findings.append(
                    _finding(
                        CompileFindingCode.BACK_EDGE_ITERATION_BOUND.value,
                        f"phase {phase.id} on_result requires max_iterations >= 1, got "
                        f"{edge.max_iterations!r}",
                        subject,
                    )
                )
    findings.extend(_loop_conflict_findings(protocol, round_loops))
    return findings


def _loop_conflict_findings(
    protocol: ProtocolDefinition, round_loops: tuple[RoundLoop, ...]
) -> list[PreflightFinding]:
    """回边相集与装配面循环相集有交集 ⇒ 拒绝（两套回路不得同时驱动一次 run）。"""
    if not round_loops:
        return []
    involved = {edge.goto for phase in protocol.phases for edge in phase.on_result} | {
        phase.id for phase in protocol.phases if phase.on_result
    }
    findings: list[PreflightFinding] = []
    for index, loop in enumerate(round_loops):
        overlap = sorted(set(loop.phases) & involved)
        if overlap:
            findings.append(
                _finding(
                    CompileFindingCode.BACK_EDGE_ROUND_LOOP_CONFLICT.value,
                    f"round loop #{index} covers phases that declare on_result: {overlap} "
                    "(a run may be driven by one loop mechanism only)",
                    f"phase:{overlap[0]}",
                )
            )
    return findings


def _execution_order(
    protocol: ProtocolDefinition, ordered_phase_ids: tuple[str, ...] | None
) -> tuple[str, ...]:
    """执行序：调用方给的拓扑序，否则现算（`compile_dag` 与编译器同源）；无效 DAG 退回声明序。"""
    if ordered_phase_ids:
        return ordered_phase_ids
    computed = compile_dag(protocol).ordered_phase_ids
    return computed or tuple(phase.id for phase in protocol.phases)


def _legal_edges(
    protocol: ProtocolDefinition, order_index: dict[str, int]
) -> list[tuple[int, int, int]]:
    """`(声明相下标, goto 下标, 额度)`；非法额度 / 未知目标不参与界计算（已各自点名）。"""
    edges: list[tuple[int, int, int]] = []
    for phase in protocol.phases:
        for edge in phase.on_result:
            if edge.max_iterations is None or edge.max_iterations < 1:
                continue
            if phase.id not in order_index or edge.goto not in order_index:
                continue
            edges.append((order_index[phase.id], order_index[edge.goto], edge.max_iterations))
    return edges


def worst_case_phases(
    protocol: ProtocolDefinition, ordered_phase_ids: tuple[str, ...] | None = None
) -> int:
    """`基线相数 + Σ k × 后缀(goto)`；无回边 ⇒ 相数（既有语义）。

    后缀 = goto 及其在**执行序**中的全部后继（`len(order) - index(goto)`）：运行期
    `reentry_suffix` 重跑的就是 `groups[start:]`。它**不是** DAG 传递闭包的后代集：
    拓扑序里后代必在 goto 之后，但 goto 之后还有与它无依赖关系的相，运行期同样会重跑
    它们 ⇒ 只有执行序后缀才覆盖真实重跑面。

    历史：GOAL-127 EC-02 先把乘积式改成 `基线 × (1 + Σ k)`（多条独立回边不再相乘）；
    GOAL-129 EC-01 再收紧为 goto 感知的和式（每条回边只重跑自己的后缀）。单回边时三种
    写法**逐字相同**（2 相 k=2 ⇒ 6；2 相 k=31 ⇒ 64）。
    """
    order = _execution_order(protocol, ordered_phase_ids)
    order_index = {phase_id: position for position, phase_id in enumerate(order)}
    total = len(order)
    for _, goto, bound in _legal_edges(protocol, order_index):
        total += bound * (len(order) - goto)
    return total


def exact_worst_case_phases(
    protocol: ProtocolDefinition, ordered_phase_ids: tuple[str, ...] | None = None
) -> int:
    """记忆化精确 DP（GOAL-20261217-129 EC-01②）：按运行期语义的最坏相数真值。

    状态 `(相下标 i, 各回边剩余额度 b)` = 「从执行序第 i 相起、各回边还可触发 b_e 次时，
    至多还要执行多少相」：

        F(i, b) = 1 + max( F(i + 1, b),                      # 第 i 相不再触发回边
                          max_{e 声明在 i 且 b_e > 0} F(goto_e, b − e) )
        F(n, b) = 0                                         # 执行序走完

    **为什么精确**：同一相的 `when` 互不相同 ⇒ 一次失败至多命中一条回边。命中时运行期
    从 `goto` 重跑整个后缀（`reentry_suffix`），之后的相在那一遍里再执行；未命中则前进
    一相。两种可能互斥，取最大即最坏。

    **终止性**：度量 `(Σ b_e, n − i)` 按字典序严格下降 —— 前进分支 `n − i` 减一，回边分支
    `Σ b_e` 减一；状态有限 ⇒ 记忆化递归必停。

    **与闭式的关系（如实登记，不冒充相等）**：闭式假设每个重入事件都重跑一次完整后缀、
    且当前遍不被打断，所以它是**上界**。运行期在判负相直接 `return _reenter(...)`，当前遍
    在判负相之后的剩余相被截断（它们在重入后缀里补跑一次），因此精确值可能更小：
    旗舰闭式 39 / 精确 30。单回边时两者相等（最后一次重入跑完后缀即完成）。
    """
    order = _execution_order(protocol, ordered_phase_ids)
    order_index = {phase_id: position for position, phase_id in enumerate(order)}
    edges = _legal_edges(protocol, order_index)

    @lru_cache(maxsize=None)
    def worst(position: int, remaining: tuple[int, ...]) -> int:
        if position >= len(order):
            return 0
        best = worst(position + 1, remaining)
        for edge, (declared_at, goto, _bound) in enumerate(edges):
            if declared_at != position or remaining[edge] == 0:
                continue
            consumed = list(remaining)
            consumed[edge] -= 1
            best = max(best, worst(goto, tuple(consumed)))
        return 1 + best

    return worst(0, tuple(bound for _, _, bound in edges))


def validate_back_edges(
    protocol: ProtocolDefinition,
    phase_dag: dict[str, list[str]],
    round_loops: tuple[RoundLoop, ...] = (),
    ordered_phase_ids: tuple[str, ...] | None = None,
) -> tuple[list[PreflightFinding], int]:
    """五类非法 → findings；同时返回最坏相数（超限时附加 `BACK_EDGE_PHASE_CEILING`）。"""
    findings = _edge_findings(protocol, phase_dag, round_loops)
    worst = worst_case_phases(protocol, ordered_phase_ids)
    if worst > MAX_PROTOCOL_PHASES:
        findings.append(
            _finding(
                CompileFindingCode.BACK_EDGE_PHASE_CEILING.value,
                f"worst case {worst} phases exceeds MAX_PHASES ({MAX_PROTOCOL_PHASES})",
                "protocol",
            )
        )
    return findings, worst


__all__ = ["exact_worst_case_phases", "validate_back_edges", "worst_case_phases"]
