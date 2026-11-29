"""GOAL-20261129-118 EC-08 判据：竞品回路对照文档齐、Apevon 结构声明可按路径核对。

判据口径（GOAL-118 EC-08）：

- 四个对象小节齐全：ApevonScience 逆向包 / Sakana AI Scientist v2 / Anthropic 模式语汇 / 本仓；
- 每个对象小节内五个维度都在场：回路层数 / 回边依据 / 预算 / 停止语义 / 可观测；
- Apevon 小节里的每条结构声明都引用**逆向包内相对路径**（`skills*/…`），
  且这些路径必须能在结构证据文件里逐字找到（证据文件由包内实测生成，判据只读树内文件，
  因此不需要解压包也能在 CI 成立）；
- 外部两个对象必须带 URL。

反证臂（删小节 / 删维度 / 换成不存在的路径 / 清空路径 / 删 URL）用文本变体检查，
而不是只对现状断言 —— 否则判据被删空后仍然会绿。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/research/nested-loop-landscape-2026-11-29.md"
EVIDENCE = ROOT / ".cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md"

OBJECT_MARKERS = {
    "ApevonScience": "ApevonScience",
    "Sakana AI Scientist v2": "Sakana AI Scientist v2",
    "Anthropic 模式语汇": "Anthropic",
    "本仓": "本仓",
}
DIMENSIONS = ("回路层数", "回边依据", "预算", "停止语义", "可观测")
URL_SOURCES = {
    "Sakana AI Scientist v2": "github.com/SakanaAI/AI-Scientist-v2",
    "Anthropic 模式语汇": "anthropic.com/research/building-effective-agents",
}
PACK_PREFIXES = ("skills/", "skills-core/", "skills-office/", "skills-agent-browser/")
MIN_APEVON_PATHS = 8

_BACKTICK = re.compile(r"`([^`]+)`")
_SECTION = re.compile(r"^## (.+?)$", re.M)


def _sections(text: str) -> dict[str, str]:
    matches = list(_SECTION.finditer(text))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1)] = text[match.end() : end]
    return sections


def _object_bodies(sections: dict[str, str]) -> dict[str, str]:
    bodies: dict[str, str] = {}
    for heading, body in sections.items():
        for name, marker in OBJECT_MARKERS.items():
            if marker in heading:
                bodies[name] = body
    return bodies


def _pack_paths(body: str) -> list[str]:
    return [token for token in _BACKTICK.findall(body) if token.startswith(PACK_PREFIXES)]


def _problems(doc_text: str, evidence_text: str) -> list[str]:
    sections = _sections(doc_text)
    bodies = _object_bodies(sections)
    problems: list[str] = []
    missing_objects = sorted(set(OBJECT_MARKERS) - set(bodies))
    if missing_objects:
        problems.append(f"四对象小节不齐：缺 {missing_objects}")
    for name, body in bodies.items():
        missing = [dimension for dimension in DIMENSIONS if dimension not in body]
        if missing:
            problems.append(f"{name} 缺维度：{missing}")
    apevon = bodies.get("ApevonScience", "")
    paths = _pack_paths(apevon)
    if len(paths) < MIN_APEVON_PATHS:
        problems.append(f"Apevon 小节只引用 {len(paths)} 条包内路径，少于 {MIN_APEVON_PATHS} 条")
    unverifiable = sorted({path for path in paths if path not in evidence_text})
    if unverifiable:
        problems.append(f"Apevon 小节的路径不在结构证据文件里：{unverifiable}")
    for name, expected in URL_SOURCES.items():
        if name in bodies and expected not in bodies[name]:
            problems.append(f"{name} 小节缺来源 URL（{expected}）")
    return problems


def _mutated_problems(mutate: object, expect: str) -> list[str]:
    doc = DOC.read_text(encoding="utf-8")
    mutated = mutate(doc)  # type: ignore[operator]
    assert mutated != doc, "变体构造失败：没有改动任何内容"
    problems = _problems(mutated, EVIDENCE.read_text(encoding="utf-8"))
    assert problems, f"变体未被判红（期望含「{expect}」）"
    assert any(expect in problem for problem in problems), problems
    return problems


def _drop_sakana_section(text: str) -> str:
    return re.sub(r"^## 2\. Sakana[^\n]*\n.*?(?=^## 3\.)", "", text, flags=re.M | re.S)


def _rename_budget_in_anthropic(text: str) -> str:
    pattern = re.compile(r"^## 3\. Anthropic[^\n]*\n.*?(?=^## 4\.)", re.M | re.S)
    return pattern.sub(lambda match: match.group(0).replace("预算", "开销"), text, count=1)


def _strip_backticks_in_apevon(text: str) -> str:
    pattern = re.compile(r"^## 1\. ApevonScience[^\n]*\n.*?(?=^## 2\.)", re.M | re.S)
    return pattern.sub(lambda match: re.sub(r"`[^`]+`", "（略）", match.group(0)), text, count=1)


def test_landscape_covers_four_objects_and_five_dimensions() -> None:
    problems = _problems(DOC.read_text(encoding="utf-8"), EVIDENCE.read_text(encoding="utf-8"))
    assert problems == [], "EC-08 判据不满足：" + "；".join(problems)


def test_missing_object_section_is_red() -> None:
    _mutated_problems(_drop_sakana_section, "四对象小节不齐")


def test_missing_dimension_is_red() -> None:
    _mutated_problems(_rename_budget_in_anthropic, "缺维度")


def test_unknown_pack_path_is_red() -> None:
    _mutated_problems(
        lambda text: text.replace(
            "`skills-core/domain-check/SKILL.md`", "`skills-core/does-not-exist/SKILL.md`", 1
        ),
        "不在结构证据文件里",
    )


def test_no_pack_paths_is_red() -> None:
    _mutated_problems(_strip_backticks_in_apevon, "少于")


def test_missing_source_url_is_red() -> None:
    _mutated_problems(
        lambda text: text.replace("github.com/SakanaAI/AI-Scientist-v2", "example.invalid", 1),
        "缺来源 URL",
    )
