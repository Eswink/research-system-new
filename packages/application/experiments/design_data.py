"""沙箱实验真数据面的解析与校验（GOAL-20261215-127 EC-06）。

**它补哪一格**：白名单脚本自备固定 seed 数据（`analysis_group_comparison._observations()`）；
`experiment_design` 没有数据制品声明 ⇒ 实验与「真实数据」无关。本模块让设计块可以**声明**
一个本 run 的数据制品：

- 取值形态：**artifact id**（精确）或**本 run 制品后缀**（在 run 视角的制品里按后缀匹配
  恰好一条）；
- run 作用域：只在**本 run** 的可读制品（经 claim → relation 投影，与
  `design_from_plan._run_artifact_ids` 同一口径）里找；他 run 的制品 ⇒ **点名拒绝**；
- digest 校验：读取字节后**重算 digest** 与制品声明比对，不匹配 ⇒ **点名拒绝**；
- 拒绝一律 `ExperimentDesignUnreadableError`（fail closed，不回落成「无数据」）。

**零回归**：设计块没有 `data_artifact` 键 ⇒ 本模块返回 `None`，请求与脚本行为逐字不变。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from packages.application.experiments.design_from_plan import (
    ExperimentDesignUnreadableError,
    _run_artifact_ids,
)
from packages.application.ports.artifact_store import ArtifactStore
from packages.domain.core import Digest

#: 设计块里的数据制品声明键（与 `arms` / `script` 并列）。
DATA_ARTIFACT_KEY = "data_artifact"

#: 沙箱数据文件的相对目录（容器工作区 = `/workspace` 挂载点 ⇒ 实际落在 `/workspace/data/`）。
DATA_DIRECTORY = "data"

#: 容器环境里数据文件路径的键（脚本读它；与 `EXPERIMENT_PARAM_*` 参数面并列）。
DATA_PATH_ENV = "EXPERIMENT_PARAM_DATA_PATH"

#: 文件名里允许保留的字符（其余替换成下划线；扩展名里的点保留）。
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")


@dataclass(frozen=True, slots=True)
class ResolvedExperimentData:
    """解析并校验通过的数据制品：制品 id / 字节 / 声明摘要 / 沙箱文件名。"""

    artifact_id: str
    content: bytes
    digest: str
    filename: str


def declared_data_artifact(design: object, *, where: str) -> str | None:
    """设计块 → 数据制品声明（缺键 ⇒ `None`；值非法 ⇒ 点名拒绝）。"""
    if not isinstance(design, Mapping) or DATA_ARTIFACT_KEY not in design:
        return None
    raw = design[DATA_ARTIFACT_KEY]
    if not isinstance(raw, str) or not raw.strip():
        raise ExperimentDesignUnreadableError(
            f"the {DATA_ARTIFACT_KEY!r} entry in the experiment design of {where} must be a "
            f"non-empty string (got {type(raw).__name__}); omit the key for no data artifact"
        )
    return raw.strip()


def safe_data_filename(artifact_id: str) -> str:
    """制品 id → 沙箱数据文件名（单段、无路径分隔符、确定性）。"""
    tail = artifact_id.rsplit(":", 1)[-1].strip()
    cleaned = _SAFE_NAME.sub("_", tail).lstrip(".")
    return cleaned or "dataset"


def _meta_or_none(artifacts: ArtifactStore, artifact_id: str) -> Any | None:
    try:
        return artifacts.meta(artifact_id)
    except Exception:  # noqa: BLE001 - 存储缺失按「不在场」收敛，最终点名在调用方
        return None


def _cross_run_target(declared: str, runs: Any) -> tuple[str, str] | None:
    """`prior_run_id:artifact_id` 形态的解析（GOAL-20261218-130 EC-07）。

    只有 `runs` 可用（装配面接了 RunStore 读面）且声明首段 = 一个**已知 run id** 时
    才认作跨 run 引用；否则返回 `None`，走既有本 run 口径（**零回归**：runs 缺席时
    不会把 `task-id:dataset.csv` 误判成跨 run）。
    """
    if runs is None or ":" not in declared:
        return None
    head, _, rest = declared.partition(":")
    head, rest = head.strip(), rest.strip()
    if not head or not rest:
        return None
    try:
        runs.get_run(head)
    except Exception:  # noqa: BLE001 - 非 run 前缀 ⇒ 不是跨 run 引用形态
        return None
    return head, rest


def _resolve_cross_run_artifact_id(
    artifacts: ArtifactStore,
    ledger: Any,
    runs: Any,
    target: tuple[str, str, str, str],
) -> str:
    """跨 run 声明 → 已通过 program 归属校验的制品 id（任何问题点名拒）。"""
    run_id, prior_run_id, declared_rest, where = target
    if runs is None:
        raise ExperimentDesignUnreadableError(
            f"data artifact {declared_rest!r} declared in {where} references prior run "
            f"{prior_run_id!r} but this assembly has no run store to verify program ownership"
        )
    current = runs.get_run(run_id)
    program_id = getattr(current, "program_id", None)
    if not program_id:
        raise ExperimentDesignUnreadableError(
            f"data artifact {declared_rest!r} declared in {where} references prior run "
            f"{prior_run_id!r}, but run {run_id!r} belongs to no program (cross-run reading "
            "needs the same program)"
        )
    same_program = [item.id.value for item in runs.for_program(program_id)]
    if prior_run_id not in same_program or prior_run_id == run_id:
        raise ExperimentDesignUnreadableError(
            f"data artifact {declared_rest!r} declared in {where} references run "
            f"{prior_run_id!r}, which is not an earlier run of program {program_id!r} "
            "(cross-run data artifacts are limited to the same program's previous run)"
        )
    if ledger is None:
        raise ExperimentDesignUnreadableError(
            f"data artifact {declared_rest!r} declared in {where} needs an evidence ledger "
            "to verify ownership of the prior run's artifact (this assembly has none)"
        )
    prior_view = _run_artifact_ids(ledger, prior_run_id)
    if not prior_view:
        raise ExperimentDesignUnreadableError(
            f"prior run {prior_run_id!r} has no registered artifacts in the evidence ledger"
        )
    return _select_from_view(artifacts, prior_view, prior_run_id, declared_rest, where=where)


def _verify_and_load(
    artifacts: ArtifactStore, artifact_id: str, *, where: str
) -> ResolvedExperimentData:
    """制品 id → 读取字节并重算 digest（不匹配 ⇒ 点名拒）。"""
    meta = _meta_or_none(artifacts, artifact_id)
    if meta is None:
        raise ExperimentDesignUnreadableError(
            f"data artifact {artifact_id!r} declared in {where} has no artifact record"
        )
    content = artifacts.get(artifact_id)
    recomputed = Digest.of_bytes(content)
    if str(meta.digest) != str(recomputed):
        raise ExperimentDesignUnreadableError(
            f"data artifact {artifact_id!r} declared in {where} failed digest verification: "
            f"declared {meta.digest}, recomputed {recomputed}"
        )
    return ResolvedExperimentData(
        artifact_id=artifact_id,
        content=content,
        digest=str(recomputed),
        filename=safe_data_filename(artifact_id),
    )


def _cross_run_artifact(
    artifacts: ArtifactStore,
    ledger: Any,
    runs: Any,
    target: tuple[str, str, str, str],
) -> ResolvedExperimentData:
    """同一 program 上一轮 run 的已落库制品（跨 run；他 program 点名拒）。

    `target = (current_run_id, prior_run_id, declared_rest, where)`。
    """
    where = target[3]
    artifact_id = _resolve_cross_run_artifact_id(artifacts, ledger, runs, target)
    return _verify_and_load(artifacts, artifact_id, where=where)


def _select_from_view(
    artifacts: ArtifactStore,
    run_view: set[str],
    run_id: str,
    declared: str,
    *,
    where: str,
) -> str:
    exact = _meta_or_none(artifacts, declared)
    if exact is not None:
        if declared not in run_view:
            raise ExperimentDesignUnreadableError(
                f"data artifact {declared!r} declared in {where} is not registered for run "
                f"{run_id!r} (it belongs to another run or was never admitted to this run)"
            )
        return declared
    matches = sorted(item for item in run_view if item.endswith(declared))
    if not matches:
        raise ExperimentDesignUnreadableError(
            f"data artifact {declared!r} declared in {where} is unknown: no artifact "
            f"registered for run {run_id!r} matches it"
        )
    if len(matches) > 1:
        raise ExperimentDesignUnreadableError(
            f"data artifact declaration {declared!r} in {where} is ambiguous: "
            f"multiple run artifacts match ({matches})"
        )
    return matches[0]


def resolve_experiment_data(  # noqa: PLR0913 - 既有签名 + 可选 runs（GOAL-130 EC-07）
    artifacts: ArtifactStore,
    ledger: Any,
    *,
    run_id: str,
    design: object,
    where: str,
    runs: Any | None = None,
) -> ResolvedExperimentData | None:
    """设计块 → 已校验的数据制品（未声明 ⇒ `None`；任何问题 ⇒ 点名拒）。

    GOAL-20261218-130 EC-07：`data_artifact` 也接受 `prior_run_id:artifact_id` 跨 run 形态
    （同一 program 上一轮 run 的已落库制品；他 program 点名拒；digest 校验照旧）。
    """
    declared = declared_data_artifact(design, where=where)
    if declared is None:
        return None
    cross = _cross_run_target(declared, runs)
    if cross is not None:
        return _cross_run_artifact(
            artifacts,
            ledger,
            runs,
            (run_id, cross[0], cross[1], where),
        )
    if ledger is None:
        raise ExperimentDesignUnreadableError(
            f"data artifact {declared!r} declared in {where} needs an evidence ledger to "
            "verify that the artifact belongs to this run (this assembly has none)"
        )
    run_view = _run_artifact_ids(ledger, run_id)
    artifact_id = _select_from_view(artifacts, run_view, run_id, declared, where=where)
    meta = _meta_or_none(artifacts, artifact_id)
    if meta is None:
        raise ExperimentDesignUnreadableError(
            f"data artifact {artifact_id!r} declared in {where} has no artifact record"
        )
    content = artifacts.get(artifact_id)
    recomputed = Digest.of_bytes(content)
    if str(meta.digest) != str(recomputed):
        raise ExperimentDesignUnreadableError(
            f"data artifact {artifact_id!r} declared in {where} failed digest verification: "
            f"declared {meta.digest}, recomputed {recomputed}"
        )
    return ResolvedExperimentData(
        artifact_id=artifact_id,
        content=content,
        digest=str(recomputed),
        filename=safe_data_filename(artifact_id),
    )


def plan_data_artifact(assembly: object, task: object) -> ResolvedExperimentData | None:
    """`design_source == "plan"` 时读本 run 计划里的 `data_artifact`（否则 `None`）。"""
    if getattr(assembly, "design_source", None) != "plan":
        return None
    from packages.application.experiments.design_from_plan import (
        plan_artifact_id,
        plan_design_block,
    )

    task_id = getattr(getattr(task, "id", None), "value", None)
    preferred = None if task_id is None else plan_artifact_id(str(task_id))
    run_id = str(getattr(getattr(task, "run_id"), "value"))
    artifact_id, design = plan_design_block(
        getattr(assembly, "artifacts"),
        getattr(assembly, "ledger"),
        run_id=run_id,
        preferred_id=preferred,
    )
    return resolve_experiment_data(
        getattr(assembly, "artifacts"),
        getattr(assembly, "ledger"),
        run_id=run_id,
        design=design,
        where=artifact_id,
        runs=getattr(assembly, "runs", None),
    )


__all__ = [
    "DATA_ARTIFACT_KEY",
    "DATA_DIRECTORY",
    "DATA_PATH_ENV",
    "ResolvedExperimentData",
    "declared_data_artifact",
    "plan_data_artifact",
    "resolve_experiment_data",
    "safe_data_filename",
]
