"""GOAL-20261125-117 EC-08：`hypothesis_ideation_v1` 的**协议面**判据（三相 + 三份合约）。

**它补哪一格**：域实体与两库表证明「集合能成立、能往返」；本判据证明**协议能把它产出来**：

1. 三相 `ideate → score → select`，顺序即执行序，各相点名自己的合约；
2. `score` 站在 `ideate` 的候选上、`select` 站在前两相上（**跨相输入**，编译期判）；
3. 三份合约各要求**一块**机器可读结果（`hypothesis_candidates` / `hypothesis_scores` /
   `hypothesis_selection`）—— 那三块正是落成 `HypothesisSet` 的原料；
4. 协议编译**零 finding**（角色可解析、能力可用、跨相边成立）。

**不判什么**：不判候选好不好、不判排序高不高明（`NOT_JUDGED` 五项不动）；
「每次 run 自动落库」也**未接线**（`W-13`）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import yaml

from adapters.contracts.protocol_loaders import load_protocol
from packages.application.protocol_compile import compile_protocol
from services.api.catalog import load_catalog_snapshot, load_project_settings

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "examples/protocols/hypothesis_ideation_v1.yaml"
PHASES = ("ideate", "score", "select")
CONTRACTS = {
    "ideate": ("hypothesis_ideation", "hypothesis_candidates"),
    "score": ("hypothesis_scoring", "hypothesis_scores"),
    "select": ("hypothesis_selection", "hypothesis_selection"),
}
#: GOAL-20261220-131 EC-03：GOAL-131 增补的 `deep_analysis` 相（读选中候选做深化）。
DEEP_ANALYSIS = ("hypothesis_deep_analysis", "deep_analysis")


def _raw() -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load((ROOT / PROTOCOL).read_text(encoding="utf-8")))


def test_the_protocol_declares_three_phases_in_order() -> None:
    """正向：三相、顺序即执行序，各相点名自己的合约与产物。

    GOAL-131 EC-03 增补：`deep_analysis` 相接在 `select` 之后（读选中候选做深化）。
    """
    phases = {str(phase["id"]): phase for phase in _raw()["phases"]}
    assert tuple(phases)[:3] == PHASES, tuple(phases)
    assert tuple(phases)[3:] == ("deep_analysis",), tuple(phases)
    for phase_id, (contract, artifact) in CONTRACTS.items():
        assert phases[phase_id]["task_contract"] == contract, phases[phase_id]
        assert artifact in phases[phase_id]["outputs"], phases[phase_id]
    contract, artifact = DEEP_ANALYSIS
    assert phases["deep_analysis"]["task_contract"] == contract
    assert artifact in phases["deep_analysis"]["outputs"]
    assert "select" in phases["deep_analysis"]["depends_on"]


def test_scoring_and_selection_stand_on_the_earlier_phases() -> None:
    """正向（跨相边）：`score` 读候选、`select` 读候选与排序。"""
    phases = {str(phase["id"]): phase for phase in _raw()["phases"]}
    assert "ideate:hypothesis_candidates" in phases["score"]["depends_on"] or phases["score"][
        "depends_on"
    ] == ["ideate"]
    assert phases["score"]["inputs"] == ["ideate:hypothesis_candidates"]
    assert set(phases["select"]["inputs"]) == {
        "ideate:hypothesis_candidates",
        "score:hypothesis_scores",
    }


def test_the_contracts_ask_for_the_three_machine_readable_blocks() -> None:
    """正向：三份合约的 purpose 各自点名它要的那一块（落成 `HypothesisSet` 的原料）。"""
    contracts = yaml.safe_load((ROOT / "examples/contracts/task_contracts.yaml").read_text("utf-8"))
    for contract, artifact in CONTRACTS.values():
        purpose = str(contracts["task_contracts"][contract]["purpose"])
        assert artifact in purpose, (contract, artifact)
    # 发散格的合约必须说出最小候选数，否则「≥ 8」只存在于域层、模型不知道。
    ideation = str(contracts["task_contracts"]["hypothesis_ideation"]["purpose"])
    assert "eight" in ideation, ideation
    # 深度分析合约必须点名它要的那一块（读选中候选深化）。
    deep = str(contracts["task_contracts"]["hypothesis_deep_analysis"]["purpose"])
    assert "deep_analysis" in deep, deep


def test_the_protocol_compiles_with_zero_errors() -> None:
    """正向：角色可解析、跨相边成立、编译零 finding。"""
    protocol = load_protocol(PROTOCOL)
    result = compile_protocol(protocol, load_catalog_snapshot(), load_project_settings())
    errors = [finding.message for finding in result.findings if finding.severity == "ERROR"]
    assert result.plan is not None, errors
    assert errors == [], errors
