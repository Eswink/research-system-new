"""实验脚本 / 镜像 / authored 正文的**解析面**（GOAL-20261201-120 EC-04；自 support 分列）。

`experiment_support.py` 守着 450 行硬上限；本模块把「本次派发实际使用哪个脚本、哪份正文、
哪个镜像」的三件事实收成**一处纯装配**（读计划、过 authored 门、算摘要），派发面只调用。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from packages.application.experiments.design_data import plan_data_artifact
from packages.application.experiments.design_script import (
    plan_authored_script,
    plan_selected_script,
)
from services.api.authored_experiment_support import authorize_authored


def parameters_for(assembly: Any, arm: Any | None) -> dict[str, object]:
    """单臂 ⇒ 装配面参数；某臂 ⇒ 臂参数覆盖装配面参数。"""
    return (
        dict(assembly.parameters)
        if arm is None
        else {**assembly.parameters, **dict(arm.parameters)}
    )


def resolved_assembly(assembly: Any, contract: Any, task: Any, *, script_name: str) -> Any:
    """脚本 / 镜像 / authored 正文三件事实 → 本次派发实际使用的装配（EC-04 的唯一解析点）。"""
    from services.api.experiment_support import declared_or_assembled

    script, image = declared_or_assembled(assembly, contract)
    authored = plan_authored_script(assembly, task)
    if authored is not None:
        # GOAL-20261215-126 EC-02：**每 run acceptance** 从持久冻结记录读回；装配面未接
        # reader（测试/遗留装配）⇒ 视为未接受（fail-closed，点名拒绝）。
        reader = getattr(assembly, "authored_acceptance", None)
        run_accepted = bool(reader(task.run_id.value)) if callable(reader) else False
        authorize_authored(
            assembly,
            contract,
            authored,
            script_name=script_name,
            run_accepted=run_accepted,
        )
        script = None
    else:
        script = plan_selected_script(assembly, task, contract=contract, assembled=script)
    data = plan_data_artifact(assembly, task)
    return replace(
        assembly,
        script=script,
        image=image,
        authored_text=authored[0] if authored is not None else None,
        authored_digest=authored[1] if authored is not None else None,
        data=data,
    )


__all__ = ["parameters_for", "resolved_assembly"]
