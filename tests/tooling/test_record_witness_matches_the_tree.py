"""记录面见证必须覆盖**当前这棵树**，且两枚见证**互不顶替**（GOAL-20261202-123 EC-03）。

**它补哪一格**：`tools/run_record_witness.py` 把「记录面门跑的是哪棵树」写成树内见证。
没有它的时候，m0 见证覆盖整个 `.cursor/` ⇒ 每写一次记录（补台账、回填 run id、
翻终态）那枚见证立刻失效，必须再跑一次 16–20 分钟的全量 m0。收窄之后 m0 见证只看
产品面，记录面由本判据管。

**三态语义（与 m0 见证判据逐条对应）**：

* 见证不存在 ⇒ **判红**（点名该跑哪个入口）。「没跑过」不得被读成「覆盖当前树」。
* 见证存在但指纹不等 ⇒ **判红**，逐条点名差在哪个文件。
* 指纹相等 ⇒ 判过；`green` 为 `False` 时照实报告「最后一次记录见证是红的」。

**两条交叉反证（射程互不顶替，按真树的**实际枚举**取证，不靠读文案）**：

* 产品面路径：`m0._watched(p) is True` 且 `record._watched(p) is False`；
* 记录面路径：`record._watched(p) is True` 且 `m0._watched(p) is False`；
* 两边的受判面**零交集** —— 交集意味着同一处改动同时让两枚见证失效，无法归因。

**EC-04 的读数面**：`checks` 逐条列出实际运行的 check，且必须含
`test_record_face_is_covered_by_the_gate.py` 点名的覆盖者（`validate_bundle`、
`governance-check`）。这条与那份覆盖判据**互为守卫**：删掉任何一侧，另一侧会红。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
WITNESS = ROOT / ".cursor" / "plans" / "goals" / "evidence" / "RECORD-WITNESS.json"
MARKER = ROOT / ".cursor" / "plans" / "goals" / "evidence" / "RECORD-WITNESS.in-progress"
TOOL = ROOT / "tools" / "run_record_witness.py"
M0_TOOL = ROOT / "tools" / "run_m0_with_witness.py"
#: **产品面见证的进行中标记**（与 `run_m0_with_witness.py` 的 `MARKER` 逐字同路径）。
#: 它在场 ⇒ 全量 m0 正由见证入口运行，而本判据就在那次 m0 的 `python/tests` 里跑：
#: 那时记录见证还没重封（记录要在 m0 之后才定稿）⇒ 判红会是「判据成了它自己的反例」。
#: 与 `MARKER` 同手法：**skip 并点名**，不静默通过。
M0_MARKER = ROOT / ".cursor" / "plans" / "goals" / "evidence" / "M0-WITNESS.in-progress"

#: EC-04 要求的覆盖者（`checks` 名或命令里必须出现）。
REQUIRED_CHECKS: tuple[str, ...] = (
    "tests/tooling",
    "tests/architecture/python",
    "validate_bundle.py",
    "governance-check",
    "docs_consistency_check.py",
)


def _load(name: str, path: Path) -> Any:
    """按**路径**加载（`tools/` 没有 `__init__.py`；先写 `sys.modules` 再 `exec_module`）。"""
    import importlib.util

    module = sys.modules.get(name)
    if module is not None:
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"无法加载 {path}"
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def _record_tool() -> Any:
    _marker_module()
    return _load("run_record_witness", TOOL)


def _m0_tool() -> Any:
    return _load("run_m0_with_witness_cross", M0_TOOL)


def _marker_module() -> Any:
    """与 `test_m0_witness_matches_the_tree.py` **同一份**陈旧判定（GOAL-124 EC-01）。

    两处各写一套会让「死 pid 标记」在一边被判陈旧、另一边仍 skip —— 那正是要消灭的
    不可归因形态；判定只有一个来源 `tools/witness_marker.py`。
    """
    name = "witness_marker"
    module = sys.modules.get(name)
    if module is not None:
        return module
    import importlib.util

    path = ROOT / "tools" / "witness_marker.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"无法加载 {path}"
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def _running(path: Path, label: str) -> bool:
    """标记**在场且 pid 存活** ⇒ 真（调用方 skip）；陈旧 ⇒ 点名并返回假。"""
    state, reason = _marker_module().marker_state(path)
    if state == "live":
        return True
    if state == "stale":
        print(f"忽略陈旧{label}（{reason}）⇒ 不当作「正在跑」，走正常覆盖判据。")
    return False


def _witness() -> dict[str, Any]:
    if _running(MARKER, "记录见证标记"):
        pytest.skip(
            "记录见证正由入口运行（标记在场）⇒ 见证要等门跑完才写。"
            "本次覆盖由**跑完后写下的见证**证明，不在门内部自证。"
        )
    if _running(M0_MARKER, " m0 见证标记"):
        pytest.skip(
            "全量 m0 正由见证入口运行（`M0-WITNESS.in-progress` 在场）⇒ 本判据在 m0 的 "
            "`python/tests` 里跑，而记录见证只在记录定稿后才封。**这不是静默通过**："
            "记录面的覆盖由 `tools/run_record_witness.py` 在 m0 之后单独取证，"
            "与 m0 是两层、互不顶替（GOAL-20261202-123 EC-03）。"
        )
    assert WITNESS.is_file(), (
        f"记录见证不在树：{WITNESS.relative_to(ROOT)}。**「没跑过」不是「覆盖当前树」** —— "
        "用 `uv run --frozen --no-sync python -B tools/run_record_witness.py` 跑一次记录面门，"
        "它会在**跑完后**写见证（顺序必须是「记录写完 → 跑门 → 不再改树」）。"
    )
    parsed: dict[str, Any] = json.loads(WITNESS.read_text(encoding="utf-8"))
    return parsed


def _rows(fingerprint: Any) -> set[tuple[str, str]]:
    files = fingerprint.get("files", []) if isinstance(fingerprint, dict) else []
    return {(str(item.get("path")), str(item.get("sha256"))) for item in files}


def test_the_witness_is_for_the_tree_we_are_looking_at() -> None:
    """核心：见证覆盖的**文件内容** == 当前树的文件内容（不比 git 状态、不比 HEAD）。"""
    tool = _record_tool()
    recorded = _witness()
    before = _rows(recorded.get("fingerprint_after"))
    now = _rows(tool.tree_fingerprint())
    if before == now:
        return
    added = sorted(now - before)
    removed = sorted(before - now)
    pytest.fail(
        "记录见证覆盖的文件内容与当前树不一致 ⇒ 最后一次记录面门跑的不是这份内容"
        "（典型成因：跑完门之后又改了记录）。\n"
        f"  见证记录的 HEAD: {recorded.get('ran_at_head')}\n"
        f"  内容变了/新增（{len(added)} 项）：{added[:10]}\n"
        f"  见证里有而当前没有（{len(removed)} 项）：{removed[:10]}\n"
        "  修法：把记录推到最后一个动作，然后重跑 "
        "`uv run --frozen --no-sync python -B tools/run_record_witness.py`，之后**不再改树**。"
    )


def test_the_witness_records_the_checks_it_actually_ran() -> None:
    """EC-04：`checks` 逐条可读，且必须含记录面的覆盖者（**不得靠删判据达成收窄**）。"""
    recorded = _witness()
    checks = recorded.get("checks")
    assert isinstance(checks, list) and checks, (
        f"记录见证里没有 `checks` 读数面（`{WITNESS.name}` 的 checks 为空）⇒ "
        "「记录面被哪些门覆盖」不可读，EC-04 失去受判对象"
    )
    rendered = " ".join(
        f"{item.get('name', '')} {item.get('command', '')}"
        for item in checks
        if isinstance(item, dict)
    )
    missing = [needle for needle in REQUIRED_CHECKS if needle not in rendered]
    assert not missing, (
        f"记录见证没有跑这些覆盖者：{missing}。"
        "`test_record_face_is_covered_by_the_gate.py` 要求记录面覆盖**按行为**取证，"
        "而这些判据**在门里**；少跑一条就是收窄降覆盖面。"
    )
    for item in checks:
        assert isinstance(item, dict), item
        assert set(item) >= {"name", "command", "exit_code", "passed"}, item


def test_the_two_witnesses_watch_disjoint_faces() -> None:
    """两条交叉反证：产品面/记录面**互不顶替**（按真树的实际枚举取证）。

    判据问的是**分区**，不是文案：
    - 存在产品面路径只由 m0 见证看着（记录见证不看它）；
    - 存在记录面路径只由记录见证看着（m0 见证不看它）；
    - 两边的受判面交集为空（交集 ⇒ 同一处改动让两枚同时失效 ⇒ 无法归因）。
    """
    record = _record_tool()
    m0 = _m0_tool()
    tracked = [line for line in m0._git("ls-files", "-z").split("\0") if line]
    assert tracked, "取不到被跟踪文件清单 —— 交叉反证失去对象"

    product_only: list[str] = []
    record_only: list[str] = []
    overlap: list[str] = []
    for relative in tracked:
        watched_by_m0 = m0._watched(relative)
        watched_by_record = record._watched(relative)
        if watched_by_m0 and watched_by_record:
            overlap.append(relative)
        elif watched_by_m0:
            product_only.append(relative)
        elif watched_by_record:
            record_only.append(relative)

    assert product_only, "没有任何路径只由 m0 见证覆盖 ⇒ 产品面射程空了"
    assert record_only, "没有任何路径只由记录见证覆盖 ⇒ 记录面射程空了"
    assert not overlap, (
        f"两枚见证的受判面有 {len(overlap)} 个交集（示例 {overlap[:5]}）⇒ 同一处改动会让两枚"
        "同时失效，与「互不顶替」矛盾"
    )
    # 反向：记录见证必须看一眼就知道是 `.cursor/`，m0 见证不得含该前缀。
    assert all(item.startswith(".cursor/") for item in record_only), record_only[:5]
    assert not any(item.startswith(".cursor/") for item in product_only), product_only[:5]


def test_the_witness_full_states_are_three_and_readable() -> None:
    """三态：见证在位 ⇒ `0` 或 `1`；见证搬走 ⇒ `2` 且不凭空创建。"""
    tool = _record_tool()
    if not WITNESS.is_file():
        pytest.skip("见证不在位 ⇒ 本用例第一段无对象可测（覆盖关系由另一用例负责）")
    before = WITNESS.read_bytes()
    code = tool.verify_only()
    assert code in (0, 1), code
    assert WITNESS.read_bytes() == before, "`--verify-only` 不得写见证（它是纯读的一面）"

    import shutil
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        moved = Path(directory) / "witness.json"
        shutil.copyfile(WITNESS, moved)
        original = tool.WITNESS
        tool.WITNESS = Path(directory) / "absent.json"
        try:
            assert tool.verify_only() == 2, "见证缺失 ⇒ 必须报第三态（2）"
            assert not tool.WITNESS.exists(), "缺失态下不得凭空创建见证"
        finally:
            tool.WITNESS = original


def test_the_record_witness_reports_red_honestly_instead_of_hiding_it() -> None:
    """**红也照记**：`green` 必须与终态行一致（不允许把红写成「没跑」）。"""
    recorded = _witness()
    terminal = str(recorded.get("terminal_line", "")).strip()
    assert terminal, "见证里没有终态行（`terminal_line` 为空）⇒ 那次运行不能作为覆盖证据"
    expected_green = terminal == "PASS: record-witness; 5 checks"
    assert recorded.get("green") is expected_green, (
        f"见证的 `green`={recorded.get('green')!r} 与终态行 {terminal!r} 不一致"
    )
    if not expected_green:
        pytest.skip(f"最后一次本地记录见证不是全绿（覆盖关系仍成立）：{terminal}")


def test_the_record_witness_is_committed_not_scratch() -> None:
    """见证必须**进树**（`scratch/` 在 gitignore 里 ⇒ 放那里不算证据）。"""
    import subprocess

    relative = WITNESS.relative_to(ROOT).as_posix()
    result = subprocess.run(
        ("git", "check-ignore", "--quiet", relative),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0, f"{relative} 被 gitignore 忽略 ⇒ 不算树内证据"
