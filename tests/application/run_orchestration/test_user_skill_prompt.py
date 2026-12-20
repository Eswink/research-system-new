"""GOAL-20261220-131 EC-07：用户自定义 skill（`instruction` + 用户目录 + SKILL 提示词段）。

判什么（每条带反证臂）：

1. **`SkillSpec.instruction`**：可选有界文本（> `MAX_SKILL_INSTRUCTION_CHARS` ⇒ ValueError）；
   digest 随 `instruction` 变化、缺省 `None` 时 digest 与旧口径逐字相同（零回归）；
   `schemas/skill.schema.json` 接受 `instruction`；loader 读入（出厂 skills.yaml 带指令）。
2. **用户目录扫描** `scan_user_skills`：白名单后缀（`*.md` frontmatter / `*.yaml`）才读；
   其它后缀忽略；带 `skill_content_digest`；与出厂 skill 冲突点名；格式错 / 重复 id 点名；
   缺目录 ⇒ 空结果；**反证**：删文件 ⇒ 该 skill 不再出现。
3. **SKILL 提示词段** `render_skill_prompt` / `skill_prompt_for`：按引用注入 instruction
   （缺 instruction ⇒ 空串）；超 `MAX_SKILL_PROMPT_CHARS` ⇒ 截断可见（`[truncated]`）。
4. **槽位接线**：`compose_prompt(skill=...)` 出现那段；缺省 ⇒ 提示词逐字等于 purpose；
   `session_prompts.skill_prompt` / `run_session` → `AgentSessionSpec.skill_prompt`；
   `_spec_context` 按 role/agent 引用的 skill 装配；重复 SKILL 标题 ⇒ 点名拒绝。
5. **只声明不授权**：带越权 capability 的自定义 skill 仍被 preflight 拒
   （`AGENT_PERMISSION_DENIED`），策略不因 skill 放宽。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from adapters.contracts.roles_loaders import load_skills
from adapters.contracts.user_skills import UserSkillProblem, scan_user_skills
from packages.application.ports.agent_runtime import AgentSessionResult
from packages.application.preflight.role_checks import check_agent_permissions
from packages.application.protocol_compile import compile_protocol
from packages.application.run_orchestration.retrieval_prompt import compose_prompt
from packages.application.run_orchestration.session_prompts import skill_prompt
from packages.application.run_orchestration.session_run import run_session
from packages.application.run_orchestration.skill_prompt import (
    SKILL_SECTION_TITLE,
    TRUNCATED_MARK,
    referenced_skill_ids,
    render_skill_prompt,
    skill_prompt_for,
)
from packages.application.run_orchestration.task_executor import SessionSpecContext
from packages.domain.core import Version
from packages.domain.enums import (
    ActivationPolicy,
    ModelBindingMode,
    RoleCategory,
    WorkspacePolicy,
)
from packages.domain.protocols import (
    PhaseStrategy,
    ProtocolDefinition,
    ProtocolPhase,
    RoleRequirement,
)
from packages.domain.roles import (
    AgentBinding,
    AgentSpec,
    ModelCapabilityRequirement,
    RoleDefinition,
)
from packages.domain.tools import (
    MAX_SKILL_INSTRUCTION_CHARS,
    SkillSpec,
    skill_content_digest,
)

_ROOT = Path(__file__).resolve().parents[3]


def _skill(
    skill_id: str = "custom_method",
    *,
    instruction: str | None = "write the method as numbered steps",
    capabilities: tuple[str, ...] = ("literature.search",),
) -> SkillSpec:
    return SkillSpec(
        id=skill_id,
        version=Version("1.0.0"),
        capabilities=list(capabilities),
        description="custom method",
        instruction=instruction,
    )


# ---------------------------------------------------------------- 1. domain + loader


def test_instruction_is_bounded_and_digest_tracks_it() -> None:
    base = _skill()
    changed = _skill(instruction="a different instruction")
    assert skill_content_digest(base) != skill_content_digest(changed)
    with pytest.raises(ValueError):
        SkillSpec(
            id="too-long",
            version=Version("1.0.0"),
            capabilities=["literature.search"],
            instruction="x" * (MAX_SKILL_INSTRUCTION_CHARS + 1),
        )


def test_absent_instruction_keeps_the_old_digest() -> None:
    """零回归：未声明 instruction 的 skill digest 与旧口径（不含该键）一致。"""
    from packages.domain.serialization import digest_of

    spec = _skill(instruction=None)
    legacy = digest_of({
        "id": spec.id,
        "version": spec.version.text,
        "capabilities": sorted(spec.capabilities),
        "description": spec.description,
    })
    assert skill_content_digest(spec) == legacy


def test_the_shipped_skills_carry_instructions() -> None:
    skills = load_skills("examples/config/skills.yaml")
    assert all(item.instruction for item in skills.values())


# ---------------------------------------------------------------- 2. user directory


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_scan_reads_markdown_frontmatter_and_yaml_with_digest(tmp_path: Path) -> None:
    _write(
        tmp_path / "method.md",
        "---\nid: my_method\nversion: 1.0.0\ndescription: my method\n"
        "capabilities: [literature.search]\n---\nFollow the checklist step by step.\n",
    )
    _write(
        tmp_path / "other.yaml",
        "id: other_skill\nversion: 1.0.0\ncapabilities: [evidence.read]\n"
        "instruction: summarize with citations\n",
    )
    scan = scan_user_skills(tmp_path)
    assert scan.problems == ()
    assert set(scan.skills) == {"my_method", "other_skill"}
    method = scan.skills["my_method"]
    assert method.instruction == "Follow the checklist step by step."
    assert method.digest == skill_content_digest(replace(method, digest=None))
    assert scan.skills["other_skill"].instruction == "summarize with citations"


def test_scan_ignores_non_whitelisted_suffixes(tmp_path: Path) -> None:
    _write(tmp_path / "notes.txt", "id: sneaky\nversion: 1.0.0\ncapabilities: [x]\n")
    _write(tmp_path / "data.json", '{"id": "sneaky2"}')
    scan = scan_user_skills(tmp_path)
    assert scan.skills == {} and scan.problems == ()


def test_scan_names_conflict_malformed_and_duplicates(tmp_path: Path) -> None:
    _write(
        tmp_path / "a.yaml",
        "id: literature_scouting\nversion: 1.0.0\ncapabilities: [literature.search]\n",
    )
    _write(tmp_path / "b.md", "---\nid: broken\n---\nno version\n")
    _write(
        tmp_path / "c.yaml",
        "id: dup\nversion: 1.0.0\ncapabilities: [literature.search]\n",
    )
    _write(
        tmp_path / "d.yaml",
        "id: dup\nversion: 1.0.0\ncapabilities: [literature.search]\n",
    )
    scan = scan_user_skills(tmp_path, builtin_ids=("literature_scouting",))
    reasons = {problem.source: problem.reason for problem in scan.problems}
    assert "conflicts with built-in skill" in reasons["a.yaml"]
    assert "version" in reasons["b.md"]
    assert "duplicate user skill id" in reasons["d.yaml"]
    assert "dup" in scan.skills and "literature_scouting" not in scan.skills
    assert all(isinstance(problem, UserSkillProblem) for problem in scan.problems)


def test_scan_returns_empty_for_a_missing_directory(tmp_path: Path) -> None:
    scan = scan_user_skills(tmp_path / "does-not-exist")
    assert scan.skills == {} and scan.problems == ()


def test_deleting_the_file_removes_the_skill(tmp_path: Path) -> None:
    target = tmp_path / "method.yaml"
    _write(target, "id: gone_soon\nversion: 1.0.0\ncapabilities: [literature.search]\n")
    assert "gone_soon" in scan_user_skills(tmp_path).skills
    target.unlink()
    assert "gone_soon" not in scan_user_skills(tmp_path).skills


# ---------------------------------------------------------------- 3. prompt rendering


def test_render_skill_prompt_emits_title_and_instruction() -> None:
    text = render_skill_prompt({"custom_method": _skill()})
    assert SKILL_SECTION_TITLE in text
    assert "write the method as numbered steps" in text
    assert "custom_method (1.0.0)" in text


def test_render_skill_prompt_is_empty_without_instructions() -> None:
    assert render_skill_prompt({"plain": _skill("plain", instruction=None)}) == ""
    assert (
        skill_prompt_for(
            RoleDefinition(
                id="r",
                role_type="r",
                category=RoleCategory.DISCOVERY,
                activation_default=ActivationPolicy.REQUIRED_BY_PROTOCOL,
            ),
            AgentSpec(id="a", role="r", model_binding=AgentBinding(ModelBindingMode.INHERIT)),
            {"plain": _skill("plain", instruction=None)},
        )
        is None
    )


def test_render_skill_prompt_truncates_visibly() -> None:
    long_instruction = "x" * (MAX_SKILL_INSTRUCTION_CHARS - 10)
    text = render_skill_prompt(
        {"long_skill": _skill("long_skill", instruction=long_instruction)},
        max_chars=200,
    )
    assert TRUNCATED_MARK in text
    assert len(text) < len(long_instruction)
    assert long_instruction[:150] in text


def test_skill_prompt_for_only_injects_referenced_skills() -> None:
    role = RoleDefinition(
        id="r",
        role_type="r",
        category=RoleCategory.DISCOVERY,
        activation_default=ActivationPolicy.REQUIRED_BY_PROTOCOL,
        default_skills=["from_role"],
    )
    agent = AgentSpec(
        id="a",
        role="r",
        model_binding=AgentBinding(ModelBindingMode.INHERIT),
        skill_refs=["from_agent"],
    )
    assert referenced_skill_ids(role, agent) == ("from_agent", "from_role")
    skills = {
        "from_agent": _skill("from_agent", instruction="agent instruction"),
        "from_role": _skill("from_role", instruction="role instruction"),
        "unused": _skill("unused", instruction="never injected"),
    }
    text = skill_prompt_for(role, agent, skills)
    assert text is not None
    assert "agent instruction" in text and "role instruction" in text
    assert "never injected" not in text


# ---------------------------------------------------------------- 4. prompt slot wiring


def test_compose_prompt_renders_skill_section_and_absence_is_byte_identical() -> None:
    rendered = render_skill_prompt({"custom_method": _skill()})
    prompt = compose_prompt("PURPOSE", skill=rendered)
    assert prompt.startswith("PURPOSE\n\n")
    assert prompt.count(SKILL_SECTION_TITLE) == 1
    assert compose_prompt("PURPOSE") == "PURPOSE"
    assert compose_prompt("PURPOSE", skill=None) == "PURPOSE"


def test_duplicated_skill_title_is_refused_by_name() -> None:
    from packages.application.ports.errors import InvalidInputError

    rendered = render_skill_prompt({"custom_method": _skill()})
    with pytest.raises(InvalidInputError, match="must be at most once") as caught:
        compose_prompt(f"PURPOSE\n\n{rendered}", skill=rendered)
    assert SKILL_SECTION_TITLE in str(caught.value)


class _Runtime:
    def __init__(self) -> None:
        self.spec: Any = None

    def create_session(self, spec: Any) -> Any:
        self.spec = spec
        return type("Handle", (), {"session_id": "s-1"})()

    def run(self, session_id: str) -> AgentSessionResult:
        return AgentSessionResult(session_id=session_id, status="SUCCEEDED")

    def pause(self, session_id: str) -> None: ...
    def cancel(self, session_id: str) -> None: ...


def test_skill_prompt_reaches_the_agent_session_spec() -> None:
    from tests.contracts.fixtures import agent_spec, research_task, role_definition, task_contract

    rendered = render_skill_prompt({"custom_method": _skill()})
    context = SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        phase_id="plan",
        skill_prompt=rendered,
    )
    assert skill_prompt(context) == rendered
    assert (
        skill_prompt(
            SessionSpecContext(
                role=role_definition(), agent=agent_spec(), frozen_manifest_digest="d"
            )
        )
        is None
    )
    runtime = _Runtime()
    run_session(
        runtime,  # type: ignore[arg-type]
        research_task("11111111-1111-4111-8111-111111111111"),
        task_contract(),
        context,
        "trace",
    )
    assert runtime.spec.skill_prompt == rendered


def _catalog_context(skills: dict[str, Any]) -> Any:
    from tests.application import protocol_fixtures as fixtures

    plan = type(
        "P",
        (),
        {
            "tool_requirements": [],
            "phase_assignments": [],
            "phases": [],
            "protocol_id": "ec07",
        },
    )()
    return type(
        "Ctx",
        (),
        {
            "catalog": replace(fixtures.catalog(), skills=skills),
            "frozen_manifest_digest": "d",
            "plan": plan,
            "run": None,
            "direction": None,
            "environment": None,
        },
    )()


def test_spec_context_assembles_the_skill_prompt_from_the_catalog() -> None:
    from packages.application.run_orchestration.session_resolution import _spec_context
    from packages.domain.protocols import CompiledPhase

    role = RoleDefinition(
        id="r",
        role_type="r",
        category=RoleCategory.DISCOVERY,
        activation_default=ActivationPolicy.REQUIRED_BY_PROTOCOL,
        requested_capabilities=["literature.search"],
        default_skills=["custom_method"],
    )
    agent = AgentSpec(
        id="a",
        role="r",
        model_binding=AgentBinding(ModelBindingMode.INHERIT),
        skill_refs=["custom_method"],
    )
    context = _catalog_context({"custom_method": _skill()})
    phase = CompiledPhase(id="plan", strategy=PhaseStrategy.SINGLE_AGENT)
    spec_ctx = _spec_context(
        context,  # type: ignore[arg-type]
        phase=phase,
        agent=agent,
        role=role,
        endpoint=None,
        model=None,
    )
    assert spec_ctx.skill_prompt is not None
    assert SKILL_SECTION_TITLE in spec_ctx.skill_prompt
    assert "write the method as numbered steps" in spec_ctx.skill_prompt


# ---------------------------------------------------------------- 5. declaration, not authorization


def test_an_overreaching_custom_skill_is_still_denied_by_preflight() -> None:
    from tests.application import protocol_fixtures as fixtures

    role = RoleDefinition(
        id="researcher",
        role_type="researcher",
        category=RoleCategory.DISCOVERY,
        activation_default=ActivationPolicy.REQUIRED_BY_PROTOCOL,
        requested_capabilities=["literature.search"],
        hard_model_capabilities=ModelCapabilityRequirement(all_of=["CHAT"]),
        workspace_policy=WorkspacePolicy.READ_ONLY,
    )
    agent = AgentSpec(
        id="agent-1",
        role="researcher",
        model_binding=AgentBinding(mode=ModelBindingMode.EXPLICIT_MODEL, value="model-1"),
        skill_refs=["overreach"],
    )
    overreach = _skill("overreach", capabilities=("code.execute",))
    catalog = replace(
        fixtures.catalog(),
        roles={"researcher": role},
        agents={"agent-1": agent},
        skills={"overreach": overreach},
    )
    protocol = ProtocolDefinition(
        id="ec07_overreach_v1",
        version=Version("0.4.0"),
        phases=[
            ProtocolPhase(
                id="collect",
                strategy=PhaseStrategy.PARALLEL_AGENTS,
                required_roles=[RoleRequirement("researcher", 1, 1)],
                required_capabilities=["literature.search"],
            )
        ],
    )
    compiled = compile_protocol(protocol, catalog, fixtures.context().project)
    assert compiled.plan is not None
    findings = check_agent_permissions(compiled.plan, fixtures.context(catalog))
    assert any(item.code == "AGENT_PERMISSION_DENIED" for item in findings)
    assert any("code.execute" in item.message for item in findings)


def test_catalog_snapshot_includes_user_skills_via_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.api.catalog import load_skills_with_user_dir

    _write(
        tmp_path / "mine.yaml",
        "id: my_user_skill\nversion: 1.0.0\ncapabilities: [literature.search]\n"
        "instruction: cite every source\n",
    )
    merged = load_skills_with_user_dir(str(tmp_path))
    assert "my_user_skill" in merged
    assert "literature_scouting" in merged
    assert len(merged) >= 7, "included builtin skills are kept alongside the user skill"
