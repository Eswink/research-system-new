"""用户自定义 skill 目录扫描（GOAL-20261220-131 EC-07）。

**它补哪一格**：`examples/config/skills.yaml` 是出厂 skill 目录；用户要加自己的方法
skill 时需要一个**声明目录**（`data/user-skills/` 或 `RESEARCHOS_USER_SKILLS_DIR`，
gitignored）。本模块扫描该目录并入 skill 目录：

- **白名单后缀**：只读 `*.md` / `*.yaml`（其它后缀忽略，不读）；
- **`*.md`**：文件头 YAML frontmatter（`---` 包围）声明 `id` / `version` /
  `description` / `capabilities` / `instruction`；正文作为 `instruction` 缺省；
- **`*.yaml`**：顶层 mapping 直接声明同一组字段；
- **点名问题**：格式错 / 缺必填字段 / instruction 超界 / 与内置 skill 冲突 /
  用户目录内重复 id ⇒ 逐条 `UserSkillProblem`（source + reason），不静默吞；
- **幂等 + 带 digest**：每个用户 skill 的 `digest = skill_content_digest(spec)`；
  skill 仍只声明 capability，不授予权限（授权面在 preflight / policy）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from packages.domain.core import Version
from packages.domain.enums import SkillStatus
from packages.domain.tools import SkillSpec, skill_content_digest

#: 用户 skill 目录的环境变量名（显式声明优先于默认目录）。
USER_SKILLS_DIR_ENV = "RESEARCHOS_USER_SKILLS_DIR"
#: 缺省用户 skill 目录（位于 gitignored 的 `data/` 下）。
DEFAULT_USER_SKILLS_DIR = "data/user-skills"
#: 白名单后缀（只读这两类文件）。
ALLOWED_SUFFIXES: tuple[str, ...] = (".md", ".yaml")


@dataclass(frozen=True, slots=True)
class UserSkillProblem:
    """一条被点名的用户 skill 问题（source = 文件相对名；reason = 原因原文）。"""

    source: str
    reason: str


@dataclass(frozen=True, slots=True)
class UserSkillScan:
    """一次扫描的结果：可用 skill（带 digest）+ 被点名的问题。"""

    skills: dict[str, SkillSpec]
    problems: tuple[UserSkillProblem, ...]


def _frontmatter(text: str) -> tuple[dict[str, Any], str] | None:
    """`---` 包围的 YAML frontmatter → (mapping, 正文)；没有 frontmatter ⇒ None。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            raw = "\n".join(lines[1:index])
            body = "\n".join(lines[index + 1 :]).strip()
            try:
                parsed: Any = yaml.safe_load(raw) if raw.strip() else {}
            except yaml.YAMLError:
                return {}, body
            if not isinstance(parsed, dict):
                return {}, body
            mapping: dict[str, Any] = dict(parsed)
            return mapping, body
    return None


def _document_of(path: Path) -> tuple[dict[str, Any], str] | None:
    """文件 → (声明 mapping, 正文)；无法解析 / 非 mapping ⇒ None。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    if path.suffix == ".md":
        parsed = _frontmatter(text)
        if parsed is None:
            return None
        return parsed
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    return (data, "") if isinstance(data, dict) else None


def _spec_from_document(
    document: Mapping[str, Any], body: str
) -> tuple[SkillSpec | None, str | None]:
    """声明 → `SkillSpec`（带 digest）或点名原因。"""
    skill_id = str(document.get("id") or "").strip()
    if not skill_id:
        return None, "missing required field: id"
    raw_version = str(document.get("version") or "").strip()
    try:
        version = Version(raw_version)
    except ValueError:
        return None, f"invalid or missing version: {raw_version!r}"
    capabilities = document.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities:
        return None, "missing required field: capabilities (non-empty list)"
    if not all(isinstance(item, str) and item.strip() for item in capabilities):
        return None, "capabilities must contain non-empty strings"
    raw_instruction = document.get("instruction")
    if raw_instruction is None and body:
        raw_instruction = body
    instruction = str(raw_instruction) if isinstance(raw_instruction, str) else None
    status_raw = str(document.get("status") or SkillStatus.ACTIVE.value)
    try:
        status = SkillStatus(status_raw)
    except ValueError:
        return None, f"invalid status: {status_raw!r}"
    try:
        spec = SkillSpec(
            id=skill_id,
            version=version,
            capabilities=[str(item).strip() for item in capabilities],
            description=str(document.get("description") or ""),
            status=status,
            instruction=instruction if instruction and instruction.strip() else None,
        )
    except ValueError as error:
        return None, str(error)
    return SkillSpec(
        id=spec.id,
        version=spec.version,
        capabilities=spec.capabilities,
        description=spec.description,
        status=spec.status,
        digest=skill_content_digest(spec),
        instruction=spec.instruction,
    ), None


def scan_user_skills(
    directory: str | Path | None,
    *,
    builtin_ids: tuple[str, ...] | set[str] = (),
) -> UserSkillScan:
    """扫描用户 skill 目录（缺目录 ⇒ 空结果；幂等；问题逐条点名）。"""
    if directory is None:
        return UserSkillScan(skills={}, problems=())
    root = Path(directory)
    if not root.is_dir():
        return UserSkillScan(skills={}, problems=())
    known_builtin = set(builtin_ids)
    skills: dict[str, SkillSpec] = {}
    problems: list[UserSkillProblem] = []
    for path in sorted(root.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.suffix not in ALLOWED_SUFFIXES:
            continue
        document = _document_of(path)
        if document is None:
            problems.append(UserSkillProblem(path.name, "unreadable or malformed frontmatter"))
            continue
        spec, reason = _spec_from_document(*document)
        if spec is None:
            problems.append(UserSkillProblem(path.name, reason or "invalid skill document"))
            continue
        if spec.id in known_builtin:
            problems.append(
                UserSkillProblem(path.name, f"conflicts with built-in skill id: {spec.id}")
            )
            continue
        if spec.id in skills:
            problems.append(UserSkillProblem(path.name, f"duplicate user skill id: {spec.id}"))
            continue
        skills[spec.id] = spec
    return UserSkillScan(skills=skills, problems=tuple(problems))


__all__ = [
    "ALLOWED_SUFFIXES",
    "DEFAULT_USER_SKILLS_DIR",
    "USER_SKILLS_DIR_ENV",
    "UserSkillProblem",
    "UserSkillScan",
    "scan_user_skills",
]
