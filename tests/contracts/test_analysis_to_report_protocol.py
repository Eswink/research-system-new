"""GOAL-20261125-117 EC-04：**分析能力**的三条声明面判据（协议 / 放行口 / 图像 pin）。

**它补哪一格**：EC-04 要三件东西同时成立，而三件都不是「代码里写了就算」：

1. **新协议 `analysis_to_report_v1`** 真的把「勘察 → 计划 → 沙盒分析 → 校验 → 报告」串起来，
   且**执行格把镜像与脚本 pin 进契约**（换镜像要改契约 ⇒ 读数可归因）；
2. **`AUTHORED` 仍只经具名 profile 放行**：`AUTHORED_ALLOWED_BY_DEFAULT` 逐字 `False`；
   无 profile 时即便显式传 `authored_allowed=True` 也被拒；profile 在场时仍要显式传；
3. **分析镜像与通用沙盒镜像分开**：`ANALYSIS_IMAGE` 是一个**独立的**常量
   （把科学栈塞进通用实验镜像会扩大每一次实验的攻击面）。

**不判什么**：不判分析结论对不对（那是统计问题）；镜像的**内容**由
`tests/adapters/execution/test_analysis_image_content.py` 真跑容器判。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from adapters.contracts.protocol_loaders import load_protocol
from packages.application.experiments.script_authority import (
    AUTHORED_ALLOWED_BY_DEFAULT,
    AUTHORED_SAFETY_PROFILE,
    AuthorityError,
    ExecutionAuthority,
    ExecutionRequest,
    authority_for,
)
from packages.application.protocol_compile import compile_protocol
from services.api.catalog import load_catalog_snapshot, load_project_settings
from services.api.executor_wiring import ANALYSIS_IMAGE, DEFAULT_EXPERIMENT_IMAGE

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "examples/protocols/analysis_to_report_v1.yaml"
PHASES = ("survey", "plan", "execute", "validate", "report")


def _raw() -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load((ROOT / PROTOCOL).read_text(encoding="utf-8")))


def test_the_analysis_protocol_declares_its_five_phases_in_order() -> None:
    """正向：五相、顺序即执行序，且每一相都点名合约。"""
    phases = _raw()["phases"]
    assert tuple(str(phase["id"]) for phase in phases) == PHASES
    for phase in phases:
        assert phase.get("task_contract"), phase


def test_the_execution_phase_pins_the_analysis_image_and_script() -> None:
    """正向（可归因）：执行格把**镜像与脚本** pin 进契约，不是一个装配期兜底。"""
    contracts = yaml.safe_load((ROOT / "examples/contracts/task_contracts.yaml").read_text("utf-8"))
    contract = contracts["task_contracts"]["analysis_execution"]
    experiment = contract["experiment"]
    assert experiment["image"] == ANALYSIS_IMAGE, experiment
    assert experiment["script"] == "examples/experiments/analysis_group_comparison.py"
    assert experiment["script"] in (ROOT / experiment["script"]).as_posix()


def test_the_analysis_image_is_separate_from_the_generic_sandbox() -> None:
    """反证：分析镜像**不是**通用实验镜像（把科学栈塞进通用镜像会扩大攻击面）。"""
    assert ANALYSIS_IMAGE != DEFAULT_EXPERIMENT_IMAGE
    assert "analysis" in ANALYSIS_IMAGE


def test_the_analysis_protocol_compiles_with_zero_errors() -> None:
    """正向：协议能编译（能力名 / 角色 / 跨相输入 / 合约全部可解析）。"""
    protocol = load_protocol(PROTOCOL)
    result = compile_protocol(protocol, load_catalog_snapshot(), load_project_settings())
    errors = [finding.message for finding in result.findings if finding.severity == "ERROR"]
    assert result.plan is not None, errors
    assert errors == [], errors


def test_authored_stays_closed_by_default_and_opens_only_through_the_profile() -> None:
    """反证（安全面，四向）：默认拒 / 显式但无 profile 拒 / 具名 profile 才放行。"""
    authored = ExecutionRequest(
        script_path="ws/model.py", digest="sha256:" + "a" * 64, authored=True
    )
    shipped = ExecutionRequest(
        script_path="examples/experiments/analysis_group_comparison.py",
        digest="sha256:" + "b" * 64,
    )
    assert AUTHORED_ALLOWED_BY_DEFAULT is False, "这一行逐字不动（硬约束 3）"
    assert authority_for(shipped) is ExecutionAuthority.SHIPPED, "出厂脚本不需要任何放行"

    with pytest.raises(AuthorityError):
        authority_for(authored)  # 缺省：拒

    with pytest.raises(AuthorityError):
        authority_for(authored, authored_allowed=True)  # 显式放行但**没有 profile**：仍拒

    granted = authority_for(
        authored, authored_allowed=True, declared_profile=AUTHORED_SAFETY_PROFILE
    )
    assert granted is ExecutionAuthority.AUTHORED

    with pytest.raises(AuthorityError):
        authority_for(authored, authored_allowed=None, declared_profile=AUTHORED_SAFETY_PROFILE)
