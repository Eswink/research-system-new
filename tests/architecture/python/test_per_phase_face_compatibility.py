"""GOAL-20261217-129 EC-02（W-6）：按相会话工具面的跨协议兼容遍历与判据变更登记。

**背景**：GOAL-20261215-127 EC-01 把会话工具面从「整份协议 provider 并集 − 本相 run-chain」
收紧为「本相自己声明的能力所属 provider − 本相 run-chain」。三条既有判据因此被改，
理由写在各自的 docstring 里，但此前**没有机械登记**，也没有跨全部出厂协议的兼容遍历。

判三件事（缺一即红）：

1. **兼容遍历**：全部出厂协议编译后，每个**会话相**的会话工具面
   `set(session_tool_face(plan, phase.id))` ⊆ 该相自己的 provider 集
   `set(phase_tool_providers(plan, phase.id))`。这是按相收紧后的不变量：面只来自本相
   声明，不再拿整份协议并集；实现若回退成并集口径，本判据会点名超出的 provider。
2. **绑定不越面**：对每个相，`{binding.provider_id}` ⊆ 面。越界在运行期
   `session_tool_bindings` 会抛错，这里跨全部协议提前判，并点名 `(相, provider)`。
3. **`CHANGED_CRITERIA` 登记表**：按相收紧时被改的三条判据逐条登记
   `(判据文件, 理由锚点, 测试名)`；每条断言文件存在、理由非空且能在文件里找到、
   测试名能在文件里找到（三处 docstring 是登记来源，逐条可对读）。

**口径说明（如实登记）**：第 1 条的「该相绑定 provider 集」取
`phase_tool_providers`（交给该相会话的冻结集），**不是** `session_tool_bindings`
的显式绑定集：出厂协议里有多份历史协议（demo / probe 类）会话相并不逐条绑定，
依赖 provider id 本身就是已注册工具名。把「面 ⊆ 显式绑定」当判据会在这些协议上
判红，那不是本轮的兼容结论，而是否定既有出厂事实。

**反证臂**：合成一个「会话相绑定了一个本相没有声明的 provider」的协议 ⇒ 第 2 条判红
并点名 `(相, provider)`。方向与 GOAL 原话（声明了能力却未绑定）相反，但同一个判定面：
绑定与面必须互相描述；越界才是装配期错误。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from adapters.contracts.protocol_loaders import load_protocol
from packages.application.protocol_compile import compile_protocol
from packages.application.session_tool_face import (
    phase_tool_providers,
    session_tool_face,
)
from packages.domain.core import Version
from packages.domain.protocols import (
    CompiledRunPlan,
    PhaseStrategy,
    ProtocolDefinition,
    ProtocolPhase,
    SessionToolBinding,
)
from services.api.catalog import load_catalog_snapshot, load_project_settings

_ROOT = Path(__file__).resolve().parents[3]
_PROTOCOLS = _ROOT / "examples" / "protocols"


@dataclass(frozen=True, slots=True)
class ChangedCriterion:
    """一条「因按相收紧而被改」的判据登记。"""

    criterion_file: str
    reason_anchor: str
    test_name: str


#: 登记表：每条 = 判据文件 + 理由锚点（docstring 里的原文片段）+ 对应测试名。
CHANGED_CRITERIA: tuple[ChangedCriterion, ...] = (
    ChangedCriterion(
        criterion_file="tests/architecture/python/test_session_tool_bindings_exposure.py",
        reason_anchor="GOAL-20261215-127 EC-01（W-42）",
        test_name="test_the_session_face_matches_the_adapter_subtraction_exactly",
    ),
    ChangedCriterion(
        criterion_file="tests/architecture/python/test_goal126_flagship_session_tool_face.py",
        reason_anchor="GOAL-20261215-127 EC-01（W-42）语义变更（逐条写理由）",
        test_name="test_the_session_face_is_covered_and_target_phases_expose_write_and_exec",
    ),
    ChangedCriterion(
        criterion_file="tests/application/preflight/test_preflight_session_tool_bindings.py",
        reason_anchor="GOAL-20261215-127 EC-01（按相收紧，逐条写理由）",
        test_name="test_deleting_one_real_binding_is_caught_and_named",
    ),
)


def _shipped_plans() -> list[tuple[str, CompiledRunPlan]]:
    catalog = load_catalog_snapshot()
    project = load_project_settings()
    plans: list[tuple[str, CompiledRunPlan]] = []
    for path in sorted(_PROTOCOLS.glob("*.yaml")):
        protocol = load_protocol(f"examples/protocols/{path.name}")
        result = compile_protocol(protocol, catalog, project)
        assert result.plan is not None, (path.name, [item.message for item in result.findings])
        plans.append((path.name, result.plan))
    return plans


def _session_phase_ids(plan: CompiledRunPlan) -> set[str]:
    """真的会建会话的相（主契约 `runs_a_session`；与 preflight 同一条判据）。"""
    contracts = load_catalog_snapshot().task_contracts
    ids: set[str] = set()
    for phase in plan.phases:
        refs = phase.task_contract_refs
        contract = contracts.get(refs[0]) if refs else None
        if contract is not None and contract.runs_a_session:
            ids.add(phase.id)
    return ids


def _face_outside_own_providers(plan: CompiledRunPlan) -> list[tuple[str, str]]:
    """会话相面上不属于本相 provider 集的 provider（空表 = 按相口径成立）。"""
    session_ids = _session_phase_ids(plan)
    return sorted(
        (phase.id, provider)
        for phase in plan.phases
        if phase.id in session_ids
        for provider in session_tool_face(plan, phase.id)
        if provider not in set(phase_tool_providers(plan, phase.id))
    )


def _bindings_outside_face(plan: CompiledRunPlan) -> list[tuple[str, str]]:
    """绑定了本相面上没有的 provider（空表 = 绑定与面互相描述）。"""
    return sorted(
        (phase.id, binding.provider_id)
        for phase in plan.phases
        for binding in phase.session_tool_bindings
        if binding.provider_id not in set(session_tool_face(plan, phase.id))
    )


def test_every_session_phase_face_is_within_its_own_provider_set() -> None:
    """第 1 条：跨全部出厂协议，会话相的面 ⊆ 本相 provider 集。"""
    offenders = [
        (name, phase_id, provider)
        for name, plan in _shipped_plans()
        for phase_id, provider in _face_outside_own_providers(plan)
    ]
    assert offenders == [], offenders


def test_no_phase_binds_a_provider_outside_its_face() -> None:
    """第 2 条：跨全部出厂协议，绑定 provider ⊆ 本相面。"""
    offenders = [
        (name, phase_id, provider)
        for name, plan in _shipped_plans()
        for phase_id, provider in _bindings_outside_face(plan)
    ]
    assert offenders == [], offenders


def test_changed_criteria_registry_is_verifiable() -> None:
    """第 3 条：登记表逐条可验证（文件存在 / 理由非空且在文件里 / 测试名在文件里）。"""
    problems: list[str] = []
    for entry in CHANGED_CRITERIA:
        path = _ROOT.joinpath(*entry.criterion_file.split("/"))
        if not path.is_file():
            problems.append(f"{entry.criterion_file}: 文件不存在")
            continue
        text = path.read_text(encoding="utf-8")
        if not entry.reason_anchor.strip():
            problems.append(f"{entry.criterion_file}: 理由为空")
        elif entry.reason_anchor not in text:
            problems.append(f"{entry.criterion_file}: 理由锚点不可对读 {entry.reason_anchor!r}")
        if f"def {entry.test_name}(" not in text:
            problems.append(f"{entry.criterion_file}: 测试名找不到 {entry.test_name!r}")
    assert problems == [], problems
    # 三处 docstring 是登记来源：登记表不得少于它们（只增不删）。
    assert len(CHANGED_CRITERIA) >= 3


def _synthetic_plan() -> CompiledRunPlan:
    """会话相声明了 `artifact.read`（provider m12_artifact），却绑定了一个幽灵 provider。"""
    protocol = ProtocolDefinition(
        id="synthetic_face_protocol",
        version=Version("0.1.0"),
        phases=[
            ProtocolPhase(
                id="analysis",
                strategy=PhaseStrategy.SINGLE_AGENT,
                required_capabilities=["artifact.read"],
                session_tool_bindings=[SessionToolBinding("ghost_provider", "ghost.tool")],
            )
        ],
    )
    result = compile_protocol(protocol, load_catalog_snapshot(), load_project_settings())
    assert result.plan is not None, [item.message for item in result.findings]
    return result.plan


def test_a_synthetic_protocol_binding_a_ghost_provider_is_named() -> None:
    """反证臂：合成协议越界绑定 ⇒ 判红，且点名 (相, provider)。"""
    assert _bindings_outside_face(_synthetic_plan()) == [("analysis", "ghost_provider")]
