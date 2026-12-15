"""GOAL-20261215-126 EC-01：旗舰协议的写/执行**会话工具面**。

**受判面**：两个旗舰协议（`direction_to_manuscript_v1` / `direction_to_report_v2`）的
逐相 `required_capabilities` 与 `review` 相的 `session_tool_bindings`。会话工具面 =
整份协议 `tool_requirements` 的 provider 并集 − 本相 run-chain 排除；要让写/执行 provider
只在评审相暴露，必须**每个相**都声明这两条能力（否则未声明的 run-chain 相排不掉它们）。

判四件事（缺一即红）：

1. 文档面：每个相都声明 `workspace.write.code` 与 `code.execute`；`review` 相绑定了
   `authoring_write → workspace.write.code` 与 `code_exec → code.execute`；
2. 结构面：逐**会话相**断言 `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定的 provider 集`；
   `review` 相的面含两个新 provider；其余会话相的面为空；
3. 反证一（真文件按压）：撤掉 `review` 的一条新绑定 ⇒ 面里的 provider 没有绑定被点名；
4. 反证二（真文件按压）：某 run-chain 相漏补一条能力 ⇒ 该相面泄漏 provider 并被点名。
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from adapters.contracts.protocol_loaders import load_protocol
from packages.application.protocol_compile import compile_protocol
from packages.application.run_orchestration.session_resolution import session_tool_face
from packages.domain.protocols import CapabilityExecution, CompiledRunPlan
from packages.domain.tasks import TaskContract
from services.api.catalog import load_catalog_snapshot, load_project_settings

_ROOT = Path(__file__).resolve().parents[3]
_PROTOCOLS = _ROOT / "examples" / "protocols"
_FLAGSHIP = ("direction_to_manuscript_v1.yaml", "direction_to_report_v2.yaml")
_NEW_CAPABILITIES = ("workspace.write.code", "code.execute")
_NEW_BINDINGS = (
    {"provider_id": "authoring_write", "tool_name": "workspace.write.code"},
    {"provider_id": "code_exec", "tool_name": "code.execute"},
)
_NEW_PROVIDERS = ("authoring_write", "code_exec")
_REVIEW = "review"


def _raw(name: str) -> dict[str, Any]:
    raw: Any = yaml.safe_load((_PROTOCOLS / name).read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    return raw


def _phases(name: str) -> dict[str, dict[str, Any]]:
    return {str(item["id"]): dict(item) for item in _raw(name)["phases"]}


def _compiled(name: str) -> tuple[CompiledRunPlan, Mapping[str, TaskContract]]:
    protocol = load_protocol(f"examples/protocols/{name}")
    catalog = load_catalog_snapshot()
    result = compile_protocol(protocol, catalog, load_project_settings())
    assert result.plan is not None, result.findings
    return result.plan, catalog.task_contracts


def _session_phase_ids(plan: CompiledRunPlan, contracts: Mapping[str, TaskContract]) -> set[str]:
    """真的会建会话的相（与 preflight `_session_contract` 同一条判据）。"""
    ids: set[str] = set()
    for phase in plan.phases:
        refs = phase.task_contract_refs
        contract = contracts.get(refs[0]) if refs else None
        if contract is not None and contract.runs_a_session:
            ids.add(phase.id)
    return ids


def _unbound_session_face(
    plan: CompiledRunPlan, contracts: Mapping[str, TaskContract]
) -> list[tuple[str, str]]:
    """会话相面上没有被该相绑定覆盖的 provider（空表 = 绑定覆盖成立）。"""
    session_ids = _session_phase_ids(plan, contracts)
    missing: list[tuple[str, str]] = []
    for phase in plan.phases:
        if phase.id not in session_ids:
            continue
        bound = {item.provider_id for item in phase.session_tool_bindings}
        missing.extend(
            (phase.id, provider_id)
            for provider_id in session_tool_face(plan, phase.id)
            if provider_id not in bound
        )
    return sorted(missing)


def _run_chain_leaks(
    plan: CompiledRunPlan, contracts: Mapping[str, TaskContract]
) -> dict[str, tuple[str, ...]]:
    """run-chain 会话相上非空的面（空表 = 排除仍成立）；点名相与泄漏 provider。"""
    session_ids = _session_phase_ids(plan, contracts)
    leaks: dict[str, tuple[str, ...]] = {}
    for phase in plan.phases:
        if phase.id not in session_ids:
            continue
        if phase.capability_execution is not CapabilityExecution.RUN_CHAIN:
            continue
        face = session_tool_face(plan, phase.id)
        if face:
            leaks[phase.id] = face
    return leaks


def test_every_phase_declares_the_write_and_execute_capabilities() -> None:
    """文档面：两个旗舰协议的每个相都声明两条新能力（不靠产品代码转述）。"""
    for name in _FLAGSHIP:
        phases = _phases(name)
        assert phases, name
        for phase_id, phase in phases.items():
            declared = set(phase.get("required_capabilities") or [])
            missing = set(_NEW_CAPABILITIES) - declared
            assert not missing, (name, phase_id, sorted(missing))


def test_the_review_phase_binds_both_new_providers() -> None:
    """文档面 + 编译面：`review` 相声明并绑定两个新 provider。"""
    for name in _FLAGSHIP:
        declared = _phases(name)[_REVIEW].get("session_tool_bindings") or []
        pairs = {(item["provider_id"], item["tool_name"]) for item in declared}
        expected = {(item["provider_id"], item["tool_name"]) for item in _NEW_BINDINGS}
        assert expected <= pairs, (name, sorted(expected - pairs))
        plan, _contracts = _compiled(name)
        review = next(phase for phase in plan.phases if phase.id == _REVIEW)
        compiled_pairs = {
            (item.provider_id, item.tool_name) for item in review.session_tool_bindings
        }
        assert expected <= compiled_pairs, (name, sorted(expected - compiled_pairs))


def test_the_session_face_is_covered_and_the_review_phase_exposes_write_and_exec() -> None:
    """结构面：逐会话相 `face ⊆ 绑定 provider 集`；评审相含两个新 provider；其余相空面。"""
    for name in _FLAGSHIP:
        plan, contracts = _compiled(name)
        missing = _unbound_session_face(plan, contracts)
        assert missing == [], (name, missing)
        session_ids = _session_phase_ids(plan, contracts)
        assert _REVIEW in session_ids, (name, sorted(session_ids))
        face = set(session_tool_face(plan, _REVIEW))
        assert set(_NEW_PROVIDERS) <= face, (name, sorted(face))
        run_chain_ids = {
            phase.id
            for phase in plan.phases
            if phase.id in session_ids
            and phase.capability_execution is CapabilityExecution.RUN_CHAIN
        }
        assert run_chain_ids, (name, sorted(session_ids))
        for phase_id in sorted(session_ids - {_REVIEW}):
            assert phase_id in run_chain_ids, (name, phase_id)
        assert _run_chain_leaks(plan, contracts) == {}, name


def _press(name: str, old: str, new: str) -> tuple[bytes, str]:
    path = _PROTOCOLS / name
    original = path.read_bytes()
    before = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    assert old in text, (name, old[:80])
    pressed = text.replace(old, new, 1).encode("utf-8")
    assert hashlib.sha256(pressed).hexdigest() != before
    path.write_bytes(pressed)
    return original, before


def test_dropping_a_new_review_binding_is_named() -> None:
    """反证一：撤掉 `review` 的 `authoring_write` 绑定 ⇒ 未绑定的 provider 被点名。"""
    name = "direction_to_manuscript_v1.yaml"
    line = "      - {provider_id: authoring_write, tool_name: workspace.write.code}\n"
    original, before = _press(name, line, "")
    try:
        plan, contracts = _compiled(name)
        missing = _unbound_session_face(plan, contracts)
        assert (_REVIEW, "authoring_write") in missing, missing
        assert any(phase_id == _REVIEW for phase_id, _provider in missing), missing
    finally:
        (_PROTOCOLS / name).write_bytes(original)
    assert hashlib.sha256((_PROTOCOLS / name).read_bytes()).hexdigest() == before


def test_missing_capability_on_a_run_chain_phase_leaks_and_is_named() -> None:
    """反证二：`question` 漏补 `workspace.write.code` ⇒ 该相面泄漏 `authoring_write`。"""
    name = "direction_to_manuscript_v1.yaml"
    old = """      - workspace.read
      # GOAL-20261215-126 EC-01：写/执行能力逐相声明 ⇒ 两个 provider 进本相
      # tool_requirements ⇒ 被 run-chain 排除 ⇒ 会话工具面保持空面。
      - workspace.write.code
      - code.execute
    capability_execution: run_chain
    task_contract: research_question_proposal"""
    new = """      - workspace.read
      # GOAL-20261215-126 EC-01：写/执行能力逐相声明 ⇒ 两个 provider 进本相
      # tool_requirements ⇒ 被 run-chain 排除 ⇒ 会话工具面保持空面。
      - code.execute
    capability_execution: run_chain
    task_contract: research_question_proposal"""
    original, before = _press(name, old, new)
    try:
        plan, contracts = _compiled(name)
        leaks = _run_chain_leaks(plan, contracts)
        assert "question" in leaks, leaks
        assert "authoring_write" in leaks["question"], leaks
    finally:
        (_PROTOCOLS / name).write_bytes(original)
    assert hashlib.sha256((_PROTOCOLS / name).read_bytes()).hexdigest() == before
