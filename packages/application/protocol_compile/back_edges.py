"""L2 回边（`on_result`）的编译期判定（GOAL-20261129-118 EC-01）。

判什么（五类非法各自点名；合法回边零 finding）：

1. `goto` 指向不存在的相；
2. `goto` 不是本相的上游（自身重跑算合法上游）；
3. `max_iterations` 缺失或 `< 1`；
4. 最坏相数 `基线相数 × Π(1 + max_iterations)` 超 `MAX_PROTOCOL_PHASES`（64）；
5. 与装配面 `RoundLoop` 覆盖同一相集（两套回路不得同时驱动一次 run）。

**为什么上限要能算**：不声明界就无法判断这次 run 的预算够不够，也无法证明协议不会挂死
（`docs/architecture/NESTED_LOOPS.md` §5）。`worst_case_phases` 随编译产物进语义摘要。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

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


def worst_case_phases(protocol: ProtocolDefinition) -> int:
    """`基线相数 × (1 + Σ max_iterations)`；无回边 ⇒ 相数（既有语义）。

    GOAL-20261215-127 EC-02 更正：原公式把多条**独立**回边按乘积相乘
    （`基线 × Π(1+max_iterations)`），旗舰协议在 `report`（k=3）之外再声明
    `review→plan`（k=1）后被算成 96（>64）而拒编译。每相每次进入至多消费一个
    `max_iterations`（`entries` 按相计），故总回边事件数 ≤ Σ max_iterations、每次
    重入至多再跑整份协议 ⇒ `基线 × (1 + Σ k)` 是上界；单回边时它与旧式**逐字相同**
    （2 相 k=2 ⇒ 6；2 相 k=31 ⇒ 64）。非法界（None / <1）不参与求和。
    """
    total = 0
    for phase in protocol.phases:
        for edge in phase.on_result:
            if edge.max_iterations is not None and edge.max_iterations >= 1:
                total += edge.max_iterations
    return len(protocol.phases) * (1 + total)


def validate_back_edges(
    protocol: ProtocolDefinition,
    phase_dag: dict[str, list[str]],
    round_loops: tuple[RoundLoop, ...] = (),
) -> tuple[list[PreflightFinding], int]:
    """五类非法 → findings；同时返回最坏相数（超限时附加 `BACK_EDGE_PHASE_CEILING`）。"""
    findings = _edge_findings(protocol, phase_dag, round_loops)
    worst = worst_case_phases(protocol)
    if worst > MAX_PROTOCOL_PHASES:
        findings.append(
            _finding(
                CompileFindingCode.BACK_EDGE_PHASE_CEILING.value,
                f"worst case {worst} phases exceeds MAX_PHASES ({MAX_PROTOCOL_PHASES})",
                "protocol",
            )
        )
    return findings, worst


__all__ = ["validate_back_edges", "worst_case_phases"]
