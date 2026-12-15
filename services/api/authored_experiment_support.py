"""`authored` 实验脚本的**执行侧装配面**（GOAL-20261201-120 EC-04；自 `experiment_support` 分列）。

**为什么单列**：`experiment_support.py` 贴着 450 行硬上限；本 GOAL 的 authored 通道要在
它上面加「两道门 + 每 run acceptance 判定 + 按字节写正文 + 摘要进请求」四件事。判定与
写入是**独立的一段**（只依赖契约、策略与文件系统），落在这里，派发面只调用。

**边界（逐条）**：

- **不改出厂默认**：`AUTHORED_ALLOWED_BY_DEFAULT` 仍是 `False`；本模块的
  `authorize_authored` 显式传 `authored_allowed=True` —— 但**只**在调用方已经确认
  「本 run 的 `script_source` 是 `authored`」之后（`plan_authored_script` 的返回值）。
- **两道门一个不少**：显式 allow（本函数）＋具名 safety profile（组合根从设置传入；
  应用层不读环境）。
- **不发明约束**：`sandbox_required` / `max_seconds` 取自**策略**对 `code.execute` 的
  `allow_with_constraints` 声明（唯一来源），判定用 `constraint_table.violations`。
- **不截断**：正文按**同一份字节**写进沙箱并计算摘要（截断会改变要执行的脚本）。
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from packages.application.experiments.script_authority import (
    AuthorityError,
    ExecutionRequest,
    check_constraints,
)
from packages.application.ports.errors import InvalidInputError
from packages.domain.events import EventType


def acceptance_reader(events: Any | None) -> Callable[[str], bool]:
    """从**持久冻结记录**读取某 run 的 authored acceptance（缺 ⇒ `False`，fail-closed）。

    GOAL-20261215-126 EC-02：`accept_authored_experiments` 此前只活在冻结期的
    `PreflightContext` 里，运行期读不到 ⇒ 旗舰实验相可以绕过它跑模型脚本。冻结事实现在
    随 `MANIFEST_FROZEN` payload 落库（`authored_experiments_accepted: true`，见
    `eventing.frozen_payload`），本 reader 从事件面把它读回来（SQLite 根的
    `published` 直接读 outbox 表，重启后仍可读）。缺事件 / 缺键 ⇒ 未接受。
    """
    target = EventType.MANIFEST_FROZEN.value

    def accepted(run_id: str) -> bool:
        if events is None:
            return False
        published = getattr(events, "published", ())
        if callable(published):
            published = published()
        for envelope in published:
            if str(getattr(envelope, "run_id", "") or "") != run_id:
                continue
            if str(getattr(envelope, "event_type", "")) != target:
                continue
            payload = getattr(envelope, "payload", None) or {}
            return payload.get("authored_experiments_accepted") is True
        return False

    return accepted


def authorize_authored(
    assembly: Any,
    contract: Any,
    authored: tuple[str, str],
    *,
    script_name: str,
    run_accepted: bool,
) -> None:
    """本 run 的 authored 正文是否允许执行；不允许 ⇒ **点名拒绝**（不回落 shipped）。

    GOAL-20261215-126 EC-02：**双门** —— 具名 profile（`authored-experiments-v1`，由
    `check_constraints` 判）**且**该 run 的**持久化** per-run acceptance。缺任一 ⇒ 点名拒。
    """
    declaration = contract.experiment
    if declaration is not None and declaration.script:
        raise InvalidInputError(
            f"contract {contract.id} pins the experiment script {declaration.script!r}; "
            "the plan's authored script would be ignored (drop one of the two)"
        )
    if not run_accepted:
        raise InvalidInputError(
            f"contract {contract.id}: the plan declares a model-authored experiment script "
            f"(code digest {authored[1]}), but this run has no persisted per-run acceptance "
            "(create the run with accept_authored_experiments=true); refusing to execute it "
            "(no fallback to a shipped script)"
        )
    constraints = execution_constraints(assembly.policy)
    try:
        check_constraints(
            ExecutionRequest(
                script_path=script_name,
                digest=authored[1],
                authored=True,
                constraints=constraints,
                write_path=script_name,
                requested_seconds=(
                    declaration.timeout_seconds if declaration is not None else None
                ),
                sandboxed=True,
            ),
            authored_allowed=True,
            declared_profile=getattr(assembly, "authored_profile", None),
        )
    except AuthorityError as exc:
        raise InvalidInputError(str(exc)) from exc


def execution_constraints(policy: Any) -> dict[str, object]:
    """`code.execute` 的 `allow_with_constraints` 声明（策略面是唯一来源）。"""
    from packages.application.ports.policy_evaluator import PolicyRequest
    from packages.application.preflight.policy_check import policy_scope_for

    capability = "code.execute"
    evaluation = policy.evaluate(
        PolicyRequest(
            actor="system:experiment",
            capability=capability,
            action="execute",
            scope=policy_scope_for(capability),
        )
    )
    return dict(evaluation.constraints)


def write_authored_script(assembly: Any, root: Path, *, script_name: str) -> bool:
    """把模型撰写的正文按字节写进沙箱工作区；`False` = 本装配没有 authored 正文。"""
    text = getattr(assembly, "authored_text", None)
    if text is None:
        return False
    (Path(root) / script_name).write_bytes(text.encode("utf-8"))
    return True


__all__ = [
    "acceptance_reader",
    "authorize_authored",
    "execution_constraints",
    "write_authored_script",
]
