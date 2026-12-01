"""审计的**脚本级读数**：计划制品里的 authored 脚本前/后 digest 与行数（GOAL-121 EC-05）。

**为什么单列**：`back_edges_runtime.py` 贴着 450 行硬上限，而「从制品正文里取脚本、
把两版脚本配成一对」是可独立读的一段纯函数（无状态、无 IO、不读时钟）。
它与 `diff_artifacts` 的逐制品条目**并列**：重入写的是**新**计划制品（新 task id），
脚本的「前」与「后」因此落在不同制品里，必须单独配对。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from packages.domain.core import Digest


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


def script_readings(before: dict[str, str], after: dict[str, str]) -> dict[str, object]:
    """**脚本级**前后读数：计划制品的脚本 digest 与行数。

    为什么不能只看逐制品 `changes`：L2 重入是**新任务**写**新**计划制品（id 不同）⇒
    改动会拆成「增新」一条（旧制品仍在场），脚本的「前」与「后」因此落在不同制品里。
    本函数按**计划制品的后缀**把两版脚本配成一对：优先取**只在一侧出现**的那份
    （前 = 只在 before、后 = 只在 after 的计划制品），两侧同 id 时退回该 id 的各自正文。
    取不到 ⇒ 相应字段 `None`（不猜；解析口径与 `script_in` 同一份）。
    """
    old_id, old_script = _plan_script(before, prefer_absent=set(after))
    new_id, new_script = _plan_script(after, prefer_absent=set(before))
    return {
        "plan_before": old_id,
        "plan_after": new_id,
        "digest_before": None if old_script is None else text_digest(old_script),
        "digest_after": None if new_script is None else text_digest(new_script),
        "lines_before": None if old_script is None else line_count(old_script),
        "lines_after": None if new_script is None else line_count(new_script),
        "changed": old_script != new_script,
    }


def _plan_script(
    snapshot: dict[str, str], *, prefer_absent: set[str]
) -> tuple[str | None, str | None]:
    from packages.application.experiments.design_from_plan import PLAN_ARTIFACT_NAME

    found: list[tuple[str, str]] = []
    for artifact_id in sorted(snapshot):
        if not artifact_id.endswith(f":{PLAN_ARTIFACT_NAME}"):
            continue
        script = script_in(snapshot[artifact_id])
        if script is not None:
            found.append((artifact_id, script))
    # 优先「只在这一侧出现」的计划制品（重入换 id 的常态）；同 id 改写时退回最后一份。
    only_here = [item for item in found if item[0] not in prefer_absent]
    candidates = only_here or found
    return candidates[-1] if candidates else (None, None)


__all__ = ["line_count", "script_in", "script_readings", "text_digest"]
