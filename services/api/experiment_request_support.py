"""沙箱实验的**执行请求装配**（GOAL-20261201-121 从 `experiment_support.py` 拆出）。

为什么单列：`experiment_support.py` 贴着 450 行硬上限，而「请求怎么构造」是可独立读的
一段装配（预注册计划 + 实验 id 派生 + 环境与参数 + 研究 run 归属）。**行为逐字不变**。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from packages.application.experiments import (
    ExperimentExecutionRequest,
    ExperimentProvenance,
)
from packages.application.experiments.arms import task_arm_experiment_id, task_experiment_id
from packages.application.experiments.design_data import DATA_DIRECTORY, DATA_PATH_ENV
from packages.application.experiments.plan_parameters import parameter_environment
from packages.application.m12_reference.clean_run_stages import derived_id
from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import ID, Digest
from packages.domain.experiment_state import ExperimentPlanState
from packages.domain.experiments import ExperimentPlan
from packages.domain.tasks import ResearchTask, TaskContract
from packages.domain.workspace import Workspace
from services.api.experiment_script_resolution import parameters_for

if TYPE_CHECKING:  # 只为类型：support 反过来导入本模块（运行期不成环）
    from services.api.experiment_support import SandboxExperimentAssembly

SCRIPT_NAME = "experiment.py"
#: 实验计划/运行的确定性命名空间（同一次 run 的实验 id 可复算）。
PLAN_NAME = "sandboxed-experiment"
#: 实验沙箱工作区的 workspace id（与会话工作区**不是**同一个）。
SANDBOX_WORKSPACE_ID = "sandbox-experiment"


def _request_builder(
    assembly: SandboxExperimentAssembly,
    *,
    arm: Any | None = None,
) -> Callable[[ResearchTask, TaskContract, SessionSpecContext], ExperimentExecutionRequest]:
    """本装配（或**某个臂**）的执行请求构造器。

    `arm is None` ⇒ **单臂**：实验 id 由 `task_experiment_id(task.id, task.attempt)` 派生
    （GOAL-121 EC-04 —— 不再由 run id 派生：L2 重入会重跑同一相，run 派生会撞同 id 制品
    与同 id 实验行），参数取 `assembly.parameters`；
    `arm` 非空 ⇒ 该臂的实验 id 由 `task_arm_experiment_id(task.id, task.attempt, arm.name)` 派生、
    参数取该臂声明的（`params = {**assembly.parameters, **arm.parameters}` —— 臂可覆盖装配
    缺省，也可只给差异）。同 task/attempt resume 稳定，新 task 或 attempt 则隔离证据。
    """

    def build(
        task: ResearchTask, contract: TaskContract, spec_context: SessionSpecContext
    ) -> ExperimentExecutionRequest:
        _ = spec_context  # 请求只依赖 task/contract；保留与派发面同形的签名
        return _build_request(assembly, arm, task, contract)

    return build


def _build_request(
    assembly: SandboxExperimentAssembly, arm: Any | None, task: ResearchTask, contract: TaskContract
) -> ExperimentExecutionRequest:
    declaration = contract.experiment
    if declaration is None:  # 派发方只在声明非空时调用本函数；这里挡住装配期误用。
        raise InvalidInputError(f"contract {contract.id} declares no sandboxed experiment")
    run_id_text = str(task.run_id.value)
    experiment_run_id = (
        task_arm_experiment_id(task.id.value, task.attempt, arm.name)
        if arm is not None
        else task_experiment_id(task.id.value, task.attempt)
    )
    parameters = parameters_for(assembly, arm)
    return ExperimentExecutionRequest(
        plan=_preregistered_plan(task, arm=arm),
        run_id=ID(experiment_run_id),
        command=declaration.command,
        workspace=_sandbox_workspace(),
        agent_session_id=f"session-{task.id.value}",
        seed=7,
        # 实验脚本要能在 `experiment_result.json` 里回声**执行器期望的**那个 id
        # （解析器逐字比对，不等即 `InvalidInputError`）⇒ 由装配面交进去，不靠猜。
        # GOAL-20261015-079 EC-01：**声明的参数**一并进容器（白名单校验；缺省空
        # ⇒ 与今天逐字相同）。参数值因此是**声明事实**，不是脚本里的常量。
        environment={
            "EXPERIMENT_RUN_ID": experiment_run_id,
            **assembly.environment,
            **parameter_environment(parameters),
            **_data_environment(assembly),
        },
        timeout_seconds=declaration.timeout_seconds,
        # GOAL-120 EC-04：正文摘要进请求（`ExperimentRunSpec.code_digest` 此前从未被设置）。
        code_digest=(Digest.parse(assembly.authored_digest) if assembly.authored_digest else None),
        # GOAL-121 EC-05：研究 run 归属（只用于给日志制品打 `run:` 来源，
        # 使 `iteration_audit` 的前后快照看得到实验日志；不参与制品命名）。
        research_run_id=run_id_text,
        # GOAL-20261215-127 EC-06：真数据制品摘要进可复现性锚点（缺省 None ⇒ 既有不变）。
        data_digest=_data_digest(assembly),
        # GOAL-20261215-127 EC-07：臂名进 run spec（多臂读面聚合用；单臂 None）。
        arm=None if arm is None else str(arm.name),
    )


def _data_environment(assembly: SandboxExperimentAssembly) -> dict[str, str]:
    """声明并校验通过的数据制品 → 容器环境里的数据文件路径（缺省空映射）。"""
    data = getattr(assembly, "data", None)
    if data is None:
        return {}
    return {DATA_PATH_ENV: f"/workspace/{DATA_DIRECTORY}/{data.filename}"}


def _data_digest(assembly: SandboxExperimentAssembly) -> Any:
    data = getattr(assembly, "data", None)
    return None if data is None else Digest.parse(str(data.digest))


def _sandbox_workspace() -> Workspace:
    return Workspace(id=SANDBOX_WORKSPACE_ID, name=PLAN_NAME)


def _preregistered_plan(task: ResearchTask, *, arm: Any | None = None) -> ExperimentPlan:
    """本次任务的实验计划（预注册态）；**每个臂一份**（计划 id 含臂名 ⇒ 不复用同一个计划）。

    id 必须**合法 UUID** 且**按任务确定性派生**（同一任务重跑得同一个 id，重启后可复算）。
    这里此前是 `experiment_run_id_of(f"plan-{task.id.value}")`：那个函数要求输入本身是
    UUID（`UUID(ID(x).value)`），而 `plan-<uuid>` 不是 ⇒ **任何一次真实派发都在这一行抛**
    `ValueError: invalid UUID`（GOAL-011 cycle 9 实测；cycle 6 接缝时该路径从未被派发过）。
    改用同一个模块里既有的确定性派生 `derived_id`（审计 id 用的就是它），不新造第二套命名。

    GOAL-20261015-079 EC-02：`arm` 非空时**种子的字符串带上臂名** ⇒ 各臂的计划 id 不同
    （同一个计划 id 被两个臂复用会让「哪个计划属于哪个臂」不可判）；`arm is None` ⇒
    逐字沿用既有种子（零回归）。
    """
    seed = str(task.id.value) if arm is None else f"{task.id.value}:{arm.name}"
    plan = ExperimentPlan(
        id=ID(derived_id("sandbox-plan", seed)),
        name=PLAN_NAME if arm is None else f"{PLAN_NAME}:{arm.name}",
        hypothesis=f"sandboxed experiment for task {task.id.value}",
    )
    return plan.transition(ExperimentPlanState.Transition.PREREGISTER)


def _provenance_builder(task: ResearchTask) -> ExperimentProvenance:
    return ExperimentProvenance(run_id=str(task.run_id.value), manifest_digest=None)
