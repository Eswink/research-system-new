"""实验的**臂（arm）声明**（GOAL-20261015-079 EC-02）。

**它补哪一环**：实验今天**一次 run 一个实验**（`experiment_run_id_of(run_id)` 从 run id
派生 ⇒ 一 run 一实验 id）。于是「对照」只能靠**再跑一次 run** —— 而两次 run 的模型、
协议、甚至时钟都不同 ⇒ 差异**不可归因**。本模块把「一次 run 里跑几个臂、每个臂用什么
参数」做成**声明事实**。

**为什么臂声明在装配面**：与 `plan_parameters` 同一层理由 —— 「这次跑什么」是装配知识，
不是「这件工作由谁执行」的契约事实（契约的 docstring 逐字把「跑哪个脚本 / 哪个镜像」
留给装配上下文）。

**命名与派生**（本模块唯一的确定性）：

- 每个臂有**名字**（声明的键，如 `control` / `treatment`）；
- 臂的**实验 id** 由 `derived_id("experiment-arm", f"{run_id}:{arm}")` 派生
  ⇒ ① 合法 UUID4 布局（`ID` 的域不变量）；② **按 run + 臂确定性**（同一次 run 重跑得同一个
  id，重启后可复算）；③ **不与** `experiment_run_id_of(run_id)` 相撞（那个是「整条 run 的
  单个实验 id」，既有语义保留给**非多臂**路径）。

**零回归**：没有声明臂时，本模块产出的臂列表**为空** ⇒ 走既有单臂路径（`experiment_run_id_of`
+ 今天的参数环境），逐字不变。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from packages.application.ports.errors import InvalidInputError

#: 臂 id 的确定性命名空间（与 `derived_id` 的既有用法同形：`kind` + `seed` 字符串）。
_ARM_KIND = "experiment-arm"

#: 一个臂的默认名（声明只给参数、不给名字时用它 —— 单臂形态）。
DEFAULT_ARM = "default"


@dataclass(frozen=True, slots=True)
class ArmDeclaration:
    """一个实验臂的声明：**名字** + 它的**参数**（参数按 `plan_parameters` 的白名单校验）。

    `parameters` 为空 ⇒ 该臂用脚本的既有缺省（那时它通常是**对照**臂）。
    """

    name: str
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("arm name must not be empty")


def parse_arms(raw: object) -> tuple[ArmDeclaration, ...]:
    """装配声明 → 臂列表（**两种形态**，都点名拒绝非法输入）。

    - `None` / 空 ⇒ **空元组**（零回归：走既有单臂路径）；
    - `Mapping[str, Mapping]`：`{臂名: {参数}}`（planner 友好的紧凑形）；
    - `Sequence[Mapping]`：`[{name: ..., parameters: {...}}, ...]`（显式形，可携带顺序）。

    **不猜**：形态不符 / 臂名为空 / 臂名重复 ⇒ `InvalidInputError` 点名（不静默取其 一）。
    """
    if raw is None:
        return ()
    if isinstance(raw, Mapping):
        arms = tuple(
            ArmDeclaration(name=str(name), parameters=dict(params or {}))
            for name, params in raw.items()
        )
    elif isinstance(raw, (list, tuple)):
        arms = tuple(_arm_from_mapping(item) for item in raw)
    else:
        raise InvalidInputError(
            "arms declaration must be a mapping of name to parameters, or a list of "
            f"{{name, parameters}} entries; got {type(raw).__name__}"
        )
    if not arms:
        return ()
    names = [arm.name for arm in arms]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise InvalidInputError(f"duplicate arm names in the declaration: {', '.join(duplicates)}")
    return arms


def _arm_from_mapping(item: object) -> ArmDeclaration:
    if not isinstance(item, Mapping):
        raise InvalidInputError(f"arm entry must be a mapping, got {type(item).__name__}")
    name = str(item.get("name") or "").strip()
    if not name:
        raise InvalidInputError("arm entry must carry a non-empty 'name'")
    parameters = item.get("parameters") or {}
    if not isinstance(parameters, Mapping):
        raise InvalidInputError(f"arm {name!r} parameters must be a mapping")
    return ArmDeclaration(name=name, parameters=dict(parameters))


def arm_experiment_id(run_id: str, arm: str) -> str:
    """旧版臂实验 id（按 run + 臂派生；保留已有 API 与语义）。

    新的沙箱请求必须用 `task_arm_experiment_id`，令同一 run 上的 L2 新 task / attempt
    不会覆盖已持久化的实验及证据。此函数留给既有调用方和只要求 run/臂稳定性的场景。
    """
    from packages.application.m12_reference.clean_run_stages import derived_id

    return derived_id(_ARM_KIND, f"{run_id}:{arm}")


def task_arm_experiment_id(task_id: str, attempt: int, arm: str) -> str:
    """具名臂实验 id（按 task + attempt + arm 确定性派生）。

    同 task + attempt 的 resume 重算稳定；L2 新 task 与 task retry 的 attempt 递增
    均得到独立 id，连带隔离实验、产物和 evidence/claim 命名。计划 id 已含 task + arm。
    """
    from packages.application.m12_reference.clean_run_stages import derived_id

    return derived_id(_ARM_KIND, f"{task_id}:{int(attempt)}:{arm}")


#: 契约声明实验的**实验 id**命名域（与臂 / M12 参考路径都不同域）。
_TASK_EXPERIMENT_KIND = "task-experiment"


def task_experiment_id(task_id: str, attempt: int = 1) -> str:
    """契约声明实验的**实验 id**（按 task id + 尝试序号确定性派生；GOAL-121 EC-04）。

    为什么不再由 run id 派生：L2 回边重入会**重跑**同一个 experiment 相（新 task id、
    同一个 run id）。若 id 仍只由 run 派生，第二次实验会覆盖第一次的 `stdout.log` /
    `stderr.log`（制品 id = `{experiment_id}:{文件名}`）且 `save_run` 覆盖旧行 ⇒
    「改一版再跑」的两次尝试在读面上只剩一次（含失败的第一次）。task id 在重入时是新
    生成的，attempt 在重试时递增 ⇒ 两者一起构成**每次执行**的身份。

    确定性（同 task id + attempt ⇒ 同 id）保住 resume：重启后重算得出同一个实验 id。
    """
    from packages.application.m12_reference.clean_run_stages import derived_id

    return derived_id(_TASK_EXPERIMENT_KIND, f"{task_id}:{int(attempt)}")


def declare_arms(assembly: Any) -> tuple[ArmDeclaration, ...]:
    """装配面声明的臂（缺省空 ⇒ 零回归）。"""
    return parse_arms(getattr(assembly, "arms", None))


__all__ = [
    "DEFAULT_ARM",
    "ArmDeclaration",
    "arm_experiment_id",
    "declare_arms",
    "parse_arms",
    "task_arm_experiment_id",
    "task_experiment_id",
]
