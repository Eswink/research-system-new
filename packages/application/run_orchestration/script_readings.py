"""审计的**脚本级读数**：计划制品里的 authored 脚本前/后 digest 与行数（GOAL-121 EC-05）。

**为什么单列**：`back_edges_runtime.py` 贴着 450 行硬上限，而「从制品正文里取脚本、
把两版脚本配成一对」是可独立读的一段纯函数（无状态、无 IO、不读时钟）。
它与 `diff_artifacts` 的逐制品条目**并列**：重入写的是**新**计划制品（新 task id），
脚本的「前」与「后」因此落在不同制品里，必须单独配对。

**GOAL-122 EC-04（`W-29`）：配对改用 `supersedes` 链，不再用启发式。**
旧口径是「按计划制品后缀取**只在一侧出现**的那份 + 同 id 时取排序末项」—— 那是两个
启发式叠在一起：① 两侧各有多份计划制品时，`only_here` 会有多份，取末项等于按 id 排序
挑一个；② 同 id 改写时取末项，与「哪一份是新的」无关。两者都可能在**不改链**的情况下
读到错误的 before/after，而读数会照样写成具体 digest（看起来有据）。新口径：

- 只有**一条** `supersedes` 链连着两版计划制品 ⇒ 前 = 链上的父，后 = 链的尖端；
- 没有链（两侧各一份、或同 id）⇒ 按「各自视角里唯一的那一份」取，且**要求两版不同 id**
  或**同 id 内容不同**；不成立就**点名拒绝**（`ScriptPairingError`），不猜；
- 多份且无链 ⇒ 同样点名拒绝（与 `artifact_lineage.chain_tip` 的「歧义 ⇒ None」同一条纪律）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from packages.domain.core import Digest

#: 计划制品的后缀（与 `design_from_plan.PLAN_ARTIFACT_NAME` 同源；函数内取以避环）。
_PLAN_SUFFIX = ":research_plan"


class ScriptPairingError(ValueError):
    """两版脚本**无法确定**前后配对（无链 / 多份无链 / 歧义）—— 点名，不猜。

    继承 `ValueError` 而不是 `InvalidInputError`：这条读数由**审计写入**调用，而
    `InvalidInputError` 会被 API 边界映射成 422（那是给调用方输入用的）。审计读数的
    歧义是**内部事实不可判定**，必须点名到调用栈而不是伪装成「请求不合法」。
    """


def text_digest(text: str) -> str:
    """文本的内容 digest（与 `ExperimentRequest.code_digest` 同一算法）。"""
    return str(Digest.of_bytes(text.encode("utf-8")))


def line_count(text: str) -> int:
    """行数（空文本 0；末尾换行不多算一行 —— 与编辑器读数同口径）。"""
    if not text:
        return 0
    return len(text.splitlines())


def script_in(text: str) -> str | None:
    """制品正文里的**模型撰写脚本**（只有 authored 设计块才有；否则 `None`）。

    复用**既有的**设计块读取口径（`design_from_plan.design_block_in`：直形态与交付物
    信封两种形态都认），不在这里新造第二套解析；函数内 import 只为避免模块级环。
    """
    from packages.application.experiments.design_from_plan import design_block_in
    from packages.application.experiments.design_script import SCRIPT_TEXT_KEY

    try:
        payload: Any = json.loads(text)
    except ValueError:
        return None
    if not isinstance(payload, Mapping):
        return None
    design = design_block_in(payload)
    if not isinstance(design, Mapping):
        return None
    script = design.get(SCRIPT_TEXT_KEY)
    return script if isinstance(script, str) else None


def script_readings(
    before: dict[str, str],
    after: dict[str, str],
    *,
    supersedes: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """**脚本级**前后读数：计划制品的脚本 digest 与行数（GOAL-122 EC-04 新口径）。

    `supersedes` 是 `{制品 id: 它 supersede 的 id}`（**只含本 run 视角里的计划制品**；
    缺省 `None` ⇒ 没有链可跟）。配对规则见模块 docstring：有唯一链 ⇒ 跟链；无链且两侧
    各恰一份（或同 id 内容不同）⇒ 直接配；其余 ⇒ `ScriptPairingError` 点名。

    **取不到脚本**（该制品里没有 authored 正文）不是配对错误：相应字段照旧 `None`
    （「这份计划没写脚本」是事实，不是歧义）。
    """
    old_id, new_id = _pair(before, after, supersedes or {})
    old_script = None if old_id is None else script_in(before[old_id])
    new_script = None if new_id is None else script_in(after[new_id])
    return {
        "plan_before": old_id,
        "plan_after": new_id,
        "digest_before": None if old_script is None else text_digest(old_script),
        "digest_after": None if new_script is None else text_digest(new_script),
        "lines_before": None if old_script is None else line_count(old_script),
        "lines_after": None if new_script is None else line_count(new_script),
        "changed": old_script != new_script,
    }


def _plan_ids(snapshot: Mapping[str, str]) -> list[str]:
    return sorted(item for item in snapshot if item.endswith(_PLAN_SUFFIX))


def _pair(
    before: Mapping[str, str],
    after: Mapping[str, str],
    supersedes: Mapping[str, str],
) -> tuple[str | None, str | None]:
    """`(前, 后)` 两版计划制品 id；无法判定 ⇒ `ScriptPairingError`。"""
    before_ids = _plan_ids(before)
    after_ids = _plan_ids(after)
    if not before_ids and not after_ids:
        return None, None
    chained = _chain_pair(before_ids, after_ids, supersedes)
    if chained is not None:
        return chained
    return _unlinked_pair(before, after, before_ids, after_ids)


def _chain_pair(
    before_ids: list[str], after_ids: list[str], supersedes: Mapping[str, str]
) -> tuple[str, str] | None:
    """唯一 `supersedes` 链的 `(父, 尖端)`；链不在两侧各恰一份 ⇒ `None`（交给无链规则）。"""
    new_side = [item for item in after_ids if supersedes.get(item) in before_ids]
    if len(new_side) != 1:
        return None
    new_id = new_side[0]
    old_id = str(supersedes[new_id])
    if len(before_ids) != 1 or before_ids[0] != old_id:
        return None
    return old_id, new_id


def _unlinked_pair(
    before: Mapping[str, str],
    after: Mapping[str, str],
    before_ids: list[str],
    after_ids: list[str],
) -> tuple[str, str]:
    """无链配对：两侧**各自恰一份**且「id 不同或内容不同」；否则点名拒绝。"""
    if len(before_ids) != 1 or len(after_ids) != 1:
        raise ScriptPairingError(
            "cannot pair the two plan artifacts without a supersedes chain: "
            f"before={before_ids} after={after_ids} "
            "(a chain, or exactly one plan artifact per side, is required)"
        )
    old_id, new_id = before_ids[0], after_ids[0]
    if old_id == new_id and before[old_id] == after[new_id]:
        raise ScriptPairingError(
            f"the plan artifact {old_id!r} is unchanged on both sides: there is no "
            "second version to compare (the re-entry wrote nothing)"
        )
    return old_id, new_id


def plan_ids(snapshot: Mapping[str, str]) -> list[str]:
    """快照里的计划制品 id（公开名：调用方用它取 `supersedes` 链）。"""
    return _plan_ids(snapshot)


def plan_supersedes(store: Any, ids: list[str]) -> dict[str, str]:
    """从制品店取 `{id: supersedes}`（只含有父指针的那些；缺省无指针 ⇒ 不进映射）。"""
    links: dict[str, str] = {}
    for artifact_id in ids:
        meta = store.meta(artifact_id)
        target = getattr(meta, "supersedes", None) if meta is not None else None
        if target:
            links[artifact_id] = str(target)
    return links


__all__ = [
    "ScriptPairingError",
    "line_count",
    "plan_ids",
    "plan_supersedes",
    "script_in",
    "script_readings",
    "text_digest",
]
