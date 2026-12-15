"""GOAL-20261215-126 EC-01 / GOAL-20261215-127 EC-01：旗舰协议的写/执行**按相会话工具面**。

**受判面**：两个旗舰协议（`direction_to_manuscript_v1` / `direction_to_report_v2`）的
逐相 `required_capabilities`、`session_tool_bindings` 与按相会话工具面。

**GOAL-20261215-127 EC-01（W-42）语义变更（逐条写理由）**：`session_tool_face` 从
「整份协议 `tool_requirements` provider 并集 − 本相 run-chain 排除」收紧为
「**本相自己声明的能力所属 provider** − 本相 run-chain 排除」。由此：

- 原判据「每个相都声明写/执行」「除 `review` 外会话相为空面」被两条新事实取代
  （这是**按相收紧**的直接后果，不是放宽）：
  1. `plan` / `manuscript` / `submission` 是会话相且**拿到**写/执行（逐相绑定
     `authoring_write → workspace.write.code` 与 `code_exec → code.execute`）；
  2. `editorial` / `revision` 保持**只读面**（只声明读能力，不暴露写/执行），
     `question` / `retrieval` / `novelty` 仍是 run-chain 相且面为空。
- 断言强度不减反增：目标相逐条要求写/执行 **且** 绑定覆盖；`editorial` 不得出现
  写/执行 provider；反证臂按新语义重写（漏绑 / 撤绑 / 给 editorial 加写能力）。

判六件事（缺一即红）：

1. 文档面：旗舰 `plan` / `manuscript` / `submission` 声明并绑定写/执行；`review` 保留
   六个绑定；`editorial` / `revision` 不声明也不暴露写/执行；
2. 结构面：逐**会话相** `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定 provider 集`；
3. 目标相面含两个写/执行 provider；`editorial` / `revision` 面不含它们；
4. run-chain 相（`question` / `retrieval` / `novelty`）面为空且无泄漏；
5. 反证一（真文件按压）：撤掉 `plan` 的 `authoring_write` 绑定 ⇒ 该相未绑定被点名；
6. 反证二（真文件按压）：把 `workspace.write.code` 加进 `editorial` 能力列表 ⇒
   `editorial` 面泄漏 `authoring_write` 并被点名（「editorial 有面 ⇒ 红」）。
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
#: 两个旗舰协议的相集不同（十二相 vs 七相）：目标/只读/run-chain 三组按协议分别成立。
_MANUSCRIPT = "direction_to_manuscript_v1.yaml"
_V2 = "direction_to_report_v2.yaml"
_WRITE_EXEC_CAPABILITIES = ("workspace.write.code", "code.execute")
_WRITE_EXEC_BINDINGS = (
    {"provider_id": "authoring_write", "tool_name": "workspace.write.code"},
    {"provider_id": "code_exec", "tool_name": "code.execute"},
)
_WRITE_EXEC_PROVIDERS = ("authoring_write", "code_exec")
#: GOAL-20261215-127 EC-01：写/执行扩到的旗舰会话相（逐相绑定；按协议列出实际存在相）。
_TARGET_PHASES = {
    "direction_to_manuscript_v1.yaml": ("plan", "manuscript", "submission"),
    "direction_to_report_v2.yaml": ("plan",),
}
#: 旗舰协议里**只读**的会话相（不暴露写/执行）。
_READ_ONLY_PHASES = {
    "direction_to_manuscript_v1.yaml": ("editorial", "revision"),
    "direction_to_report_v2.yaml": (),
}
#: 旗舰协议里由 run-chain 执行的相（面必须为空）。
_RUN_CHAIN_PHASES = {
    "direction_to_manuscript_v1.yaml": ("question", "retrieval", "novelty"),
    "direction_to_report_v2.yaml": ("question", "retrieval", "novelty"),
}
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


def test_target_phases_declare_and_bind_write_and_execute() -> None:
    """文档面 + 编译面：旗舰 `plan` / `manuscript` / `submission` 拿到写/执行并逐相绑定。"""
    for name in _FLAGSHIP:
        phases = _phases(name)
        for phase_id in _TARGET_PHASES[name]:
            declared = set(phases[phase_id].get("required_capabilities") or [])
            assert set(_WRITE_EXEC_CAPABILITIES) <= declared, (
                name,
                phase_id,
                sorted(set(_WRITE_EXEC_CAPABILITIES) - declared),
            )
            pairs = {
                (item["provider_id"], item["tool_name"])
                for item in phases[phase_id].get("session_tool_bindings") or []
            }
            expected = {(item["provider_id"], item["tool_name"]) for item in _WRITE_EXEC_BINDINGS}
            assert expected <= pairs, (name, phase_id, sorted(expected - pairs))
            plan, _contracts = _compiled(name)
            compiled = next(phase for phase in plan.phases if phase.id == phase_id)
            compiled_pairs = {
                (item.provider_id, item.tool_name) for item in compiled.session_tool_bindings
            }
            assert expected <= compiled_pairs, (name, phase_id, sorted(expected - compiled_pairs))


def test_the_review_phase_binds_both_new_providers() -> None:
    """文档面 + 编译面：`review` 相声明并绑定两个新 provider（保留六个绑定）。"""
    for name in _FLAGSHIP:
        declared = _phases(name)[_REVIEW].get("session_tool_bindings") or []
        pairs = {(item["provider_id"], item["tool_name"]) for item in declared}
        expected = {(item["provider_id"], item["tool_name"]) for item in _WRITE_EXEC_BINDINGS}
        assert expected <= pairs, (name, sorted(expected - pairs))
        plan, _contracts = _compiled(name)
        review = next(phase for phase in plan.phases if phase.id == _REVIEW)
        compiled_pairs = {
            (item.provider_id, item.tool_name) for item in review.session_tool_bindings
        }
        assert expected <= compiled_pairs, (name, sorted(expected - compiled_pairs))


def test_the_session_face_is_covered_and_target_phases_expose_write_and_exec() -> None:
    """结构面：逐会话相 `face ⊆ 绑定 provider 集`；目标相含写/执行；只读相不含。"""
    for name in _FLAGSHIP:
        plan, contracts = _compiled(name)
        missing = _unbound_session_face(plan, contracts)
        assert missing == [], (name, missing)
        session_ids = _session_phase_ids(plan, contracts)
        for phase_id in _TARGET_PHASES[name]:
            assert phase_id in session_ids, (name, phase_id, sorted(session_ids))
            face = set(session_tool_face(plan, phase_id))
            assert set(_WRITE_EXEC_PROVIDERS) <= face, (name, phase_id, sorted(face))
        assert _REVIEW in session_ids, (name, sorted(session_ids))
        face = set(session_tool_face(plan, _REVIEW))
        assert set(_WRITE_EXEC_PROVIDERS) <= face, (name, sorted(face))
        for phase_id in _READ_ONLY_PHASES[name]:
            assert phase_id in session_ids, (name, phase_id, sorted(session_ids))
            face = set(session_tool_face(plan, phase_id))
            assert not (set(_WRITE_EXEC_PROVIDERS) & face), (name, phase_id, sorted(face))
        for phase_id in _RUN_CHAIN_PHASES[name]:
            assert phase_id in session_ids, (name, phase_id, sorted(session_ids))
        assert _run_chain_leaks(plan, contracts) == {}, name


def test_editorial_and_revision_do_not_declare_write_or_execute() -> None:
    """文档面：`editorial` / `revision` 的能力列表不含写/执行。"""
    for name in _FLAGSHIP:
        phases = _phases(name)
        for phase_id in _READ_ONLY_PHASES[name]:
            declared = set(phases[phase_id].get("required_capabilities") or [])
            leaked = set(_WRITE_EXEC_CAPABILITIES) & declared
            assert not leaked, (name, phase_id, sorted(leaked))


def _press(name: str, old: str, new: str) -> tuple[bytes, str]:
    """真文件按压（EOL 无关：按 LF 归一匹配，写回时保留原文件的 EOL 形态）。"""
    path = _PROTOCOLS / name
    original = path.read_bytes()
    before = hashlib.sha256(original).hexdigest()
    crlf = b"\r\n" in original
    text = original.decode("utf-8").replace("\r\n", "\n")
    check_old = old.replace("\r\n", "\n")
    check_new = new.replace("\r\n", "\n")
    assert check_old in text, (name, old[:80])
    pressed_text = text.replace(check_old, check_new, 1)
    pressed_bytes = (pressed_text.replace("\n", "\r\n") if crlf else pressed_text).encode("utf-8")
    assert hashlib.sha256(pressed_bytes).hexdigest() != before
    path.write_bytes(pressed_bytes)
    return original, before


def test_dropping_a_target_phase_binding_is_named() -> None:
    """反证一：撤掉 `plan` 的 `authoring_write` 绑定 ⇒ 未绑定 provider 被点名且点名该相。"""
    name = "direction_to_manuscript_v1.yaml"
    line = "      - {provider_id: authoring_write, tool_name: workspace.write.code}\n"
    original, before = _press(name, line, "")
    try:
        plan, contracts = _compiled(name)
        missing = _unbound_session_face(plan, contracts)
        assert ("plan", "authoring_write") in missing, missing
        assert any(phase_id == "plan" for phase_id, _provider in missing), missing
    finally:
        (_PROTOCOLS / name).write_bytes(original)
    assert hashlib.sha256((_PROTOCOLS / name).read_bytes()).hexdigest() == before


def test_adding_write_to_editorial_leaks_and_is_named() -> None:
    """反证二：把 `workspace.write.code` 加进 `editorial` 能力列表 ⇒ 面泄漏并被点名。

    按相收紧后 `editorial` 只声明读能力；给它加一条写能力会让 `authoring_write` 进本相
    面而没有绑定（绑定不存在）⇒ `_unbound_session_face` 点名 (editorial, authoring_write)。
    没有这一臂，「editorial 不暴露写/执行」可能只是碰巧为真。
    """
    name = "direction_to_manuscript_v1.yaml"
    old = """    required_capabilities:
      - artifact.read
      - evidence.read
      - deliverable.read
      - literature.search
      - literature.read
      - workspace.read
    # GOAL-20261215-127 EC-01：按相会话工具面 + 编辑相**只读**（不暴露写/执行）："""
    new = """    required_capabilities:
      - artifact.read
      - evidence.read
      - deliverable.read
      - literature.search
      - literature.read
      - workspace.read
      - workspace.write.code
    # GOAL-20261215-127 EC-01：按相会话工具面 + 编辑相**只读**（不暴露写/执行）："""
    original, before = _press(name, old, new)
    try:
        plan, contracts = _compiled(name)
        missing = _unbound_session_face(plan, contracts)
        assert ("editorial", "authoring_write") in missing, missing
    finally:
        (_PROTOCOLS / name).write_bytes(original)
    assert hashlib.sha256((_PROTOCOLS / name).read_bytes()).hexdigest() == before


def test_removing_run_chain_execution_from_a_run_chain_phase_leaks_and_is_named() -> None:
    """反证三：把 `question` 的 `capability_execution: run_chain` 去掉 ⇒ 面泄漏并被点名。"""
    name = "direction_to_manuscript_v1.yaml"
    old = """      - workspace.write.code
      - code.execute
    capability_execution: run_chain
    task_contract: research_question_proposal"""
    new = """      - workspace.write.code
      - code.execute
    task_contract: research_question_proposal"""
    original, before = _press(name, old, new)
    try:
        plan, contracts = _compiled(name)
        missing = _unbound_session_face(plan, contracts)
        assert any(
            phase_id == "question" and provider == "authoring_write"
            for phase_id, provider in missing
        ), missing
    finally:
        (_PROTOCOLS / name).write_bytes(original)
    assert hashlib.sha256((_PROTOCOLS / name).read_bytes()).hexdigest() == before
