"""GOAL-20261202-122 EC-01 / EC-02：**同一段提示词不得被渲染两次**。

**它补哪一格**（GOAL-121 收口实测的 F-5）：`session_prompts.direction_prompt` 返回的是
**已经带标题**的段（`render_direction_prompt` 的产物），而 `compose_prompt` 又用
`prompt_with_direction` 把它当**原始方向文本**再渲染一次 ⇒ 标题与正文各出现两次。
同一文件的另外五段都走 `_section_of`（已渲染的 `str` 原样用），只有方向段没走。

**判什么**：

1. **真实形态**（`direction` 是已渲染的段 + 其余段在场）⇒ 每个段标题**恰好一次**，
   且提示词与「传原始方向文本」**逐字相同**（两种输入形态同一条纪律）；
2. **通用守卫**：七个段标题**逐个**人为重复 ⇒ `compose_prompt` **点名拒绝**
   （fail-closed，消息含标题与次数）；空真守卫：七个标题常量非空且互不相同；
3. **反证**：把方向段的「认已渲染 str」判别去掉（退回再渲染一次）⇒ 标题出现两次 ⇒ 红。

**边界**：本文件判的是**标题唯一性**；内容级去重不做（GOAL-122 `W-25`）——
同一段正文换一个标题仍会漏过，那是另一件事。
"""

from __future__ import annotations

from typing import Any

import pytest

from packages.application.ports.errors import InvalidInputError
from packages.application.run_orchestration.retrieval_prompt import (
    DIRECTION_SECTION_TITLE,
    PRIOR_RETRIEVAL_SECTION_TITLE,
    PRIOR_SECTION_TITLE,
    PROMPT_SECTION_TITLE,
    REVIEW_MATERIAL_SECTION_TITLE,
    REVIEW_OUTCOME_SECTION_TITLE,
    REVIEW_POINTS_SECTION_TITLE,
    compose_prompt,
    prompt_section_titles,
    render_direction_prompt,
    render_prior_knowledge_prompt,
    render_prior_retrieval_prompt,
    render_retrieval_prompt,
    render_review_material_prompt,
    render_review_outcome_prompt,
    render_review_points_prompt,
)
from packages.application.run_orchestration.session_prompts import direction_prompt

_PURPOSE = "TASK — answer the contract."


class _Entry:
    """一份视图条目：七段渲染器各自取它认识的字段（一处夹具覆盖七段）。"""

    identifier = "PMID:1"
    shown = "an excerpt"
    truncated = False
    memory_id = "mem-1"
    provenance = "run-1"
    review_due = False
    artifact_name = "task-1:research_plan"
    digest = "sha256:abc"
    point_id = "P1"
    severity = "must_fix"
    text = "strengthen the baseline"


class _EntriesView:
    entries = (_Entry(),)


class _OutcomeView:
    empty = False
    prior_run_id = "run-prior"
    advisory = None
    votes: dict[str, int] = {}
    voters = 0
    targets: tuple[str, ...] = ()
    dissent: tuple[Any, ...] = ()
    ineligible: tuple[Any, ...] = ()


def _segments() -> dict[str, Any]:
    """七段**已渲染的 `str`**（真实路径的形态：`session_prompts.*_prompt` 的返回值）。"""
    return {
        "direction": render_direction_prompt("does retrieval help planning?"),
        "prior_knowledge": render_prior_knowledge_prompt(_EntriesView()),
        "prior_retrieval": render_prior_retrieval_prompt(_EntriesView()),
        "retrieval": render_retrieval_prompt(_EntriesView()),
        "review_outcome": render_review_outcome_prompt(_OutcomeView()),
        "review_points": render_review_points_prompt((_Entry(),)),
        "review_material": render_review_material_prompt(_EntriesView()),
    }


class TestTheRealShapeRendersEachSectionOnce:
    """EC-01：真实形态（已渲染段）里每个标题**恰好一次**。"""

    def test_every_section_title_appears_once_and_only_once(self) -> None:
        prompt = compose_prompt(_PURPOSE, **_segments())
        counts = {title: prompt.count(title) for title in prompt_section_titles()}
        assert counts == dict.fromkeys(prompt_section_titles(), 1), counts

    def test_the_direction_segment_is_not_rendered_twice(self) -> None:
        """F-5 的**逐字**形态：标题不得连出两次、正文也不得出现两次。

        走**真实取值面**（`session_prompts.direction_prompt`）而不是自己拼段：F-5 的成因
        正是那个函数返回**已带标题**的段，手拼段会把这条缝绕开。
        """
        segment = direction_prompt(_spec_context("does retrieval help planning?"))
        assert segment is not None, "未声明方向时不会返回段 ⇒ 本判据没有对象"
        prompt = compose_prompt(_PURPOSE, direction=segment)
        assert prompt.count(DIRECTION_SECTION_TITLE) == 1, prompt
        assert prompt.count("does retrieval help planning?") == 1, prompt

    def test_the_rendered_segment_and_the_raw_text_render_identically(self) -> None:
        """两种输入形态**逐字**同一份提示词（真实路径传段、判据/调用方传原文）。"""
        rendered = compose_prompt(_PURPOSE, direction=render_direction_prompt("the direction"))
        raw = compose_prompt(_PURPOSE, direction="the direction")
        assert rendered == raw, (rendered, raw)

    def test_an_absent_direction_still_returns_the_purpose_verbatim(self) -> None:
        """零回归：`None` / 空白 ⇒ 逐字返回 purpose（既有口径不变）。"""
        assert compose_prompt(_PURPOSE, direction=None) == _PURPOSE
        assert compose_prompt(_PURPOSE, direction="   ") == _PURPOSE
        assert compose_prompt(_PURPOSE, direction="") == _PURPOSE


def _spec_context(direction: str | None) -> Any:
    """真实 `SessionSpecContext`（只填取值面用到的字段；其余走缺省）。"""
    from packages.application.run_orchestration.task_executor import SessionSpecContext
    from tests.contracts.fixtures import agent_spec, role_definition

    return SessionSpecContext(
        role=role_definition(),
        agent=agent_spec(),
        frozen_manifest_digest="manifest-digest",
        direction=direction,
    )


class TestTheGuardRefusesDuplicatesForEveryTitle:
    """EC-02：**通用**守卫 —— 七个标题逐个按压都必须点名拒绝。"""

    @pytest.mark.parametrize("title", prompt_section_titles(), ids=lambda t: t[:18])
    def test_a_duplicated_title_is_refused_by_name(self, title: str) -> None:
        """把该段的标题**再**塞进 purpose ⇒ 点名拒绝（消息含标题与次数）。"""
        duplicated = f"{_PURPOSE}\n\n{title}\n\nsecond copy of the same heading"
        with pytest.raises(InvalidInputError) as caught:
            compose_prompt(duplicated, **_segments())
        message = str(caught.value)
        assert title in message, message
        assert "2 times" in message, message

    @pytest.mark.parametrize("slot", sorted(_segments()), ids=str)
    def test_each_segment_duplicated_against_itself_is_refused(self, slot: str) -> None:
        """该段既在 `purpose` 里、又在自己的形参里 ⇒ 同名两次 ⇒ 点名拒绝。"""
        segment = _segments()[slot]
        with pytest.raises(InvalidInputError, match="must be at most once"):
            compose_prompt(f"{_PURPOSE}\n\n{segment}", **{slot: segment})

    def test_a_single_occurrence_is_accepted(self) -> None:
        """正控制：各一次时**不**拒（否则上一条只是「永远拒」）。"""
        prompt = compose_prompt(_PURPOSE, **_segments())
        assert prompt.startswith(_PURPOSE), prompt


class TestTheTitleVocabularyIsNotVacuous:
    """空真守卫：七个标题常量非空且互不相同（否则参数化按压没有对象）。"""

    def test_the_seven_titles_are_non_empty_and_distinct(self) -> None:
        titles = prompt_section_titles()
        assert len(titles) == 7, titles
        assert all(title.strip() for title in titles), titles
        assert len(set(titles)) == 7, titles
        assert titles == (
            PROMPT_SECTION_TITLE,
            PRIOR_SECTION_TITLE,
            PRIOR_RETRIEVAL_SECTION_TITLE,
            DIRECTION_SECTION_TITLE,
            REVIEW_MATERIAL_SECTION_TITLE,
            REVIEW_OUTCOME_SECTION_TITLE,
            REVIEW_POINTS_SECTION_TITLE,
        ), "守卫的标题投影必须就是七个常量本身（两套清单会漂移）"


class TestTheCriterionBites:
    """反证臂：退回「再渲染一次」⇒ 缺陷重现（复现 F-5）。"""

    def test_re_rendering_the_direction_segment_duplicates_the_title(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """按压：把 `_direction_section` 换成「永远按原始文本渲染」⇒ 拼装链产生两次。

        同时把出口守卫换成恒等，**单独**观察拼装机制本身（否则守卫会先拦，看不到缺陷
        形态）；两次是 F-5 的逐字读数。
        """
        import packages.application.run_orchestration.retrieval_prompt as module

        def always_render(value: Any) -> str:
            return module.render_direction_prompt(str(value))

        monkeypatch.setattr(module, "_direction_section", always_render)
        monkeypatch.setattr(module, "_assert_unique_sections", lambda text: text)
        prompt = module.compose_prompt(_PURPOSE, direction=render_direction_prompt("the direction"))
        assert prompt.count(DIRECTION_SECTION_TITLE) == 2, "按压后没有复现两次 ⇒ 这条臂没咬合"

    def test_the_guard_refuses_the_regressed_assembly(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """只回退修复（守卫仍在）⇒ **点名拒绝**（fail-closed，缺陷不得静默进入提示词）。"""
        import packages.application.run_orchestration.retrieval_prompt as module

        def always_render(value: Any) -> str:
            return module.render_direction_prompt(str(value))

        monkeypatch.setattr(module, "_direction_section", always_render)
        with pytest.raises(InvalidInputError, match="must be at most once"):
            module.compose_prompt(_PURPOSE, direction=render_direction_prompt("the direction"))

    def test_the_real_module_deduplicates_the_same_input(self) -> None:
        """正控制：不按压时同一条输入只出现一次（证明上面那条红是按压造成的）。"""
        prompt = compose_prompt(_PURPOSE, direction=render_direction_prompt("the direction"))
        assert prompt.count(DIRECTION_SECTION_TITLE) == 1, prompt
