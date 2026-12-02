"""实验执行结果分类（纯函数，M9）。

NEGATIVE_RESULT 语义（DoD）：科学负结论 ≠ 执行失败。
- exit 0 + 声明 NEGATIVE_RESULT/FAILED → NEGATIVE_RESULT（科学结论）；
- 非零退出 / timeout / crash → FAILED / TIMED_OUT（执行失败），即使
  输出自称 NEGATIVE_RESULT 也不采信；
- exit 0 但缺 experiment_result.json → 输出契约违约 → FAILED。
"""

from __future__ import annotations

from packages.application.experiments.types import RESULT_FILE
from packages.domain.enums import FailureCategory
from packages.domain.experiment_state import ExperimentRunState
from packages.domain.workspace import ExecutionRun, ExecutionStatus


def image_digest_from_run(execution_run: ExecutionRun) -> str | None:
    """从 ExecutionRun.compute_usage_summary 提取实际镜像 digest。"""
    image_digest = execution_run.compute_usage_summary.get("image_digest")
    return str(image_digest) if isinstance(image_digest, str) and image_digest else None


def execution_failure_reason(status: ExecutionStatus, exit_code: int | None = None) -> str | None:
    """执行终态 → 可读原因；**非零退出码在场时点名它**（GOAL-20261201-121 EC-04）。

    为什么要带退出码：失败脚本要能被**改一版**，判词里必须有一个可核对的数
    （「`execution failed`」不说明是语法错、缺依赖还是断言失败）。两个「不写」的边界：

    - `exit_code is None`（provider 没有真正跑起来）⇒ 逐字回到既有文本，不编一个数；
    - 超时 ⇒ 逐字回到「execution timed out」：被杀掉的进程的退出码不是脚本的状态读数，
      写进去反而误导。

    **GOAL-122 EC-04（`W-28`）**：`0` 也写进判词。此前 `0` 落回 `"execution failed"`，
    于是「判词可由落盘事实重算」对成功退出**不成立** —— 读到 `exit code 0` 与读到
    「没有退出码」是两件不同的事（前者说明进程正常退出，失败在输出契约那一侧）。
    """
    if status is ExecutionStatus.TIMED_OUT:
        return "execution timed out"
    if status is ExecutionStatus.FAILED:
        if exit_code is None:
            return "execution failed"
        return f"execution failed (exit code {exit_code})"
    return None


def gpu_failure_reason(category: FailureCategory | None) -> str | None:
    """M17 WP4a 映射点：GPU 执行失败分类 → 可读 failure_reason。

    只处理新增的 GPU_UNAVAILABLE / GPU_OOM；其他分类返回 None（沿用
    既有 generic 原因），保持 M9/M16 语义不变。
    """
    if category is FailureCategory.GPU_OOM:
        return "execution failed: gpu out of memory (GPU_OOM)"
    if category is FailureCategory.GPU_UNAVAILABLE:
        return "execution failed: gpu device unavailable (GPU_UNAVAILABLE)"
    return None


def classify_outcome(
    execution_status: ExecutionStatus, declared_status: str | None
) -> tuple[str, str | None]:
    """execution 终态 + 声明科学结论 → (ExperimentRun event, failure_reason)。"""
    if execution_status is ExecutionStatus.TIMED_OUT:
        return ExperimentRunState.Transition.COMPLETE_TIMED_OUT, None
    if execution_status is ExecutionStatus.CANCELLED:
        return ExperimentRunState.Transition.CANCEL, None
    if execution_status is ExecutionStatus.FAILED:
        return ExperimentRunState.Transition.COMPLETE_FAILED, None
    if declared_status is None:
        return (
            ExperimentRunState.Transition.COMPLETE_FAILED,
            f"missing {RESULT_FILE} (experiment output contract violation)",
        )
    if declared_status == "SUCCEEDED":
        return ExperimentRunState.Transition.COMPLETE_SUCCESS, None
    return (
        ExperimentRunState.Transition.COMPLETE_NEGATIVE,
        f"declared scientific outcome: {declared_status}",
    )
