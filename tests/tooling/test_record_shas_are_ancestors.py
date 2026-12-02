"""记录面里的 sha 必须是 `HEAD` 的祖先（GOAL-20261202-123 EC-02 / EC-05）。

**它补哪一格**：`tests/tooling/goal_commit_chain.py` 的两个豁免（HEAD 与 record-only）
让**两段式**在机制上合法，但没有任何判据检查「记录里写的 sha 在**这个仓库里真的存在**」。
实测（本轮建档）的失败形态有三种，全部落在这条缝上：

1. `b0a4e6d0`（`GOAL-20261125-117` 的 cycle 2 `commits` 格）—— 对象库里**根本没有**
   这个提交：它是 `amend` 之前的版本，被改写掉之后只在记录里留下了影子。
2. `919ad2c`（`GOAL-20260923-012`）与 `ae20e27`（`RECHECK-20260831-026`）—— 对象还在，
   但**不是 `HEAD` 的祖先**：前者是记录自己写明的 amend 前身（`919ad2c` → `6ccdf46`），
   后者是并行会话的提交，已被历史改写甩出本链。
3. 反之，任何人往记录里塞一个不存在的 sha（打错一位、凭空编号）也不会被任何门拦住。

**判什么**（缺一即判红）：

- 记录面（`.cursor/plans/**/*.md` + `.cursor/memory/entries/**/*.md`）里**每个能解析为
  提交对象**的反引号 sha（7–40 位十六进制）都必须是 `HEAD` 的祖先；
- 解析不到任何对象、但落在**结构提交位**（`commits` / `提交` 列的表格单元）的 token
  同样受判（这是 `b0a4e6d0` 那一档）；
- 失败 ⇒ 点名判红，附**有界豁免表** `(sha 前缀, 理由)`；理由为空 ⇒ `ValueError`
  （与 `goal_commit_chain.untagged_code_commits_exempt` 同一纪律：只认「清单 + 理由」）；
- 浅克隆 ⇒ **点名 `pytest.skip`**（与 `goal_commit_chain.is_shallow` 同口径，不静默通过）。

**射程为什么这样取（本轮实测的取舍，如实登记）**：

「所有 7–40 位十六进制串都必须是祖先」这一字面口径在真树里有 **502** 个非祖先命中，但
其中 **477** 个是 GitHub run id / 文章编号 / `mtime_ns` / 测试哨兵 —— 它们**不是提交**，
要求给数百条历史记录写豁免既无信息量也会淹掉真信号。所以本判据取**可判定性**优先，
只判两条**能机械区分**的臂：

1. **能解析为提交对象** ⇒ 一律受判（真树 1515 个，只有 2 个非祖先）；
2. **解析不到对象** ⇒ 只在**结构提交位**受判 —— `commits` / `提交` 列的表格单元
   （列名含 run / 运行的不算）。

**散文臂被实测淘汰**（第一版曾加过「同一行出现『提交』且 token 紧邻」）：真树里
「cycle 5 / cycle 6 各自带一个 run id」这类枚举会把 11 位 run id 读成提交位（实测 15 条
误判，其中 13 条是 run id）。散文无法把「提交」与「一次 cycle 的 run」分开 ⇒ 该臂删掉，
边界写在这里，不假装覆盖。代价如实登记：散文里凭空写一个不存在的提交 sha 不会被本判据
拦住（`R-4`）。

`b0a4e6d0` 落在第 2 臂：它在 `commits` 列里 ⇒ 受判 ⇒ 进豁免表（EC-05 的清账）。
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

#: 记录面（与 `test_record_face_is_covered_by_the_gate.RECORD_FACE_ROOTS` 同源）。
RECORD_FACE_ROOTS: tuple[str, ...] = (".cursor/plans", ".cursor/memory/entries")

#: 反引号包住的十六进制 token（与台账判据 `_COMMIT` 同形态）。
_TOKEN = re.compile(r"`([0-9a-f]{7,40})`")

#: 表格里算「结构提交位」的列名：包含 commit / 提交，但**不含** run / 运行（run 列放 run id）。
_COMMIT_COLUMN_HINTS: tuple[str, ...] = ("commit", "提交")
_RUN_COLUMN_HINTS: tuple[str, ...] = ("run", "运行")

#: **有界豁免表**：`(sha 前缀, 理由)`。理由必须非空（空理由 ⇒ `ValueError`）。
#: 只用于**真 dead**（对象不存在或不是 HEAD 祖先）的历史记录 —— 本轮不改写历史，只登记。
DEAD_SHA_EXEMPT: tuple[tuple[str, str], ...] = (
    (
        "b0a4e6d0",
        "GOAL-20261125-117 的 cycle 2 `commits` 格：amend 之前的提交，对象已不存在；"
        "不改写历史，按 EC-05 只登记。",
    ),
    (
        "919ad2c",
        "GOAL-20260923-012 / RECHECK-20260923-146：记录自己写明的 amend 前身"
        "（`919ad2c` → `6ccdf46`），对象在但已被历史改写甩出链；登记不改写。",
    ),
    (
        "ae20e27",
        "RECHECK-20260831-026：并行 M16 会话的提交，被后续历史改写甩出本链；"
        "该记录引用它是为了说明文件被裹挟提交，不改写。",
    ),
)


def _git(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ("git", *args),
        cwd=ROOT,
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def is_shallow() -> bool:
    """工作副本是否浅克隆（历史被截断 ⇒ 祖先判定不成立）。"""
    return _git("rev-parse", "--is-shallow-repository").stdout.strip() == "true"


def head() -> str:
    return _git("rev-parse", "HEAD").stdout.strip()


def commit_records() -> list[Path]:
    """记录面的 markdown 文件（缺 `.cursor/plans` ⇒ 判据失去对象，显式断言）。"""
    plans = ROOT / ".cursor" / "plans"
    assert plans.is_dir(), ".cursor/plans 不在树 —— 判据失去受判对象"
    paths = sorted(plans.rglob("*.md"))
    memory = ROOT / ".cursor" / "memory" / "entries"
    if memory.is_dir():
        paths.extend(sorted(memory.rglob("*.md")))
    return paths


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _commit_columns(header: Sequence[str]) -> list[int]:
    """表头里属于「提交位」的列下标（含 commit/提交，且不含 run/运行）。"""
    return [
        position
        for position, name in enumerate(header)
        if any(hint in name.lower() for hint in _COMMIT_COLUMN_HINTS)
        and not any(hint in name.lower() for hint in _RUN_COLUMN_HINTS)
    ]


def _table_commit_tokens(text: str) -> set[str]:
    """所有「提交位」表格单元里的 token（按列名结构判定，不看散文）。"""
    lines = text.splitlines()
    found: set[str] = set()
    index = 0
    while index < len(lines):
        if not lines[index].lstrip().startswith("|"):
            index += 1
            continue
        block: list[str] = []
        while index < len(lines) and lines[index].lstrip().startswith("|"):
            block.append(lines[index])
            index += 1
        if len(block) < 2:
            continue
        columns = _commit_columns(_cells(block[0]))
        if not columns:
            continue
        for row in block[2:]:
            cells = _cells(row)
            for position in columns:
                if position < len(cells):
                    found.update(_TOKEN.findall(cells[position]))
    return found


def _iter_tokens(path: Path) -> Iterable[tuple[str, str, bool]]:
    """`(token, 位置标签, 是否结构提交位)`：记录面里每个反引号 hex token。

    **去重按 `(token, 是否提交位)`** 而不是只按 token：同一个 sha 可能既出现在散文里
    又出现在 `commits` 列里；若按 token 去重并且先撞到散文那一处，`b0a4e6d0` 就会
    丢掉「它在提交位」这个事实 —— 实测踩到过（去重后假绿）。
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    relative = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
    cell_tokens = _table_commit_tokens(text)
    seen: set[tuple[str, bool]] = set()
    for lineno, line in enumerate(text.splitlines(), start=1):
        for match in _TOKEN.finditer(line):
            token = match.group(1)
            in_cell = token in cell_tokens
            if (token, in_cell) in seen:
                continue
            seen.add((token, in_cell))
            suffix = " [commit-cell]" if in_cell else ""
            yield token, f"{relative}:{lineno}{suffix}", in_cell


def classify(tokens: Sequence[str]) -> dict[str, str]:
    """token → `commit` / `other` / `missing`（**一次** git 调用决定）。"""
    unique = sorted(set(tokens))
    if not unique:
        return {}
    payload = "".join(f"{token}\n" for token in unique)
    result = _git("cat-file", "--batch-check=%(objectname) %(objecttype)", stdin=payload)
    if result.returncode != 0:
        raise RuntimeError(f"git cat-file failed: {result.stderr.strip()[:200]}")
    output = result.stdout.splitlines()
    if len(output) != len(unique):
        raise RuntimeError(f"cat-file 返回 {len(output)} 行，期望 {len(unique)} 行")
    kinds: dict[str, str] = {}
    for token, line in zip(unique, output, strict=True):
        parts = line.split()
        if len(parts) == 2 and parts[1] == "missing":
            kinds[token] = "missing"
        elif len(parts) == 2 and parts[1] == "commit":
            kinds[token] = "commit"
        elif len(parts) == 2:
            kinds[token] = "other"
        else:
            raise RuntimeError(f"cat-file 输出形态不认识：{line!r}")
    return kinds


def ancestors() -> tuple[str, ...]:
    """`HEAD` 的全部祖先（完整 sha；源是 `git rev-list HEAD`，一次调用）。"""
    result = _git("rev-list", "HEAD")
    if result.returncode != 0:
        raise RuntimeError(f"git rev-list failed: {result.stderr.strip()[:200]}")
    return tuple(result.stdout.split())


def _prefix_hits(token: str, pool: Sequence[str]) -> list[str]:
    return [sha for sha in pool if sha.startswith(token)]


def dead_shas(
    paths: Sequence[Path],
    exempt: Sequence[tuple[str, str]] = DEAD_SHA_EXEMPT,
) -> list[tuple[str, str]]:
    """受判面里的**真 dead**：`[(token, 位置)]`（豁免表在这里被消费）。

    判定分两档（见模块 docstring 的射程登记）：
    1. token 解析为**提交对象** ⇒ 必须是 `HEAD` 祖先（精确或唯一前缀）；
    2. token 解析不到对象 ⇒ 只在**结构提交位**受判（`_iter_tokens` 的第三个分量）。

    解析为**非提交对象**（blob / tree）不算 dead：那是文件内容哈希，不是提交声明。
    """
    empty = [prefix for prefix, reason in exempt if not reason.strip()]
    if empty:
        raise ValueError(f"豁免必须给出理由：{empty}")
    prefixes = tuple(prefix.lower() for prefix, _ in exempt)
    pool = ancestors()

    occurrences: list[tuple[str, str, bool]] = []
    for path in paths:
        occurrences.extend(_iter_tokens(path))
    kinds = classify([token for token, _, _ in occurrences])

    found: list[tuple[str, str]] = []
    for token, where, in_commit_cell in occurrences:
        kind = kinds.get(token, "missing")
        if kind == "commit":
            if not _prefix_hits(token, pool):
                found.append((token, where))
        elif kind == "missing" and in_commit_cell:
            found.append((token, where))
    return [
        (token, where)
        for token, where in found
        if not any(token.lower().startswith(prefix) for prefix in prefixes)
    ]


def test_the_record_face_has_no_dead_sha() -> None:
    """真树：记录面里每个能判定为「提交」的 sha 都是 `HEAD` 祖先。"""
    if is_shallow():
        pytest.skip(
            "浅克隆：取不到完整历史 ⇒ 祖先判定不成立（与 goal_commit_chain.is_shallow 同口径，"
            "点名跳过而非静默通过）"
        )
    assert head(), "取不到 HEAD —— 判据失去对象"
    found = dead_shas(commit_records())
    assert not found, (
        f"记录面里有 {len(found)} 个 sha 不是 HEAD 的祖先（或对象不存在）：{found[:10]}。"
        "这是「记录里写着、历史里没有」的影子提交 —— 典型成因是 amend 掉了承载提交。"
        "修法：**不要**改写历史；把该条登记进 DEAD_SHA_EXEMPT（前缀 + 非空理由）。"
    )


def test_the_exemption_table_requires_a_reason() -> None:
    """空理由不算豁免（反证臂：直接调用 `dead_shas` 观察 `ValueError`）。"""
    with pytest.raises(ValueError):
        dead_shas(commit_records()[:1], exempt=(("0000000", ""),))
    with pytest.raises(ValueError):
        dead_shas(commit_records()[:1], exempt=(("0000000", "   "),))


def test_every_exemption_is_a_real_sha_prefix_and_reason() -> None:
    """豁免表自身可读：前缀形态对、理由非空、且**不是** HEAD 祖先。

    最后一条是 EC-05 的硬约束：豁免**只**用于真 dead —— 把一个真祖先写进豁免表会永久
    遮住那条记录，判据必须自己能看见这种「顺手放过」。
    """
    for prefix, reason in DEAD_SHA_EXEMPT:
        assert re.fullmatch(r"[0-9a-f]{7,40}", prefix), f"豁免前缀形态不对：{prefix!r}"
        assert reason.strip(), f"豁免缺理由：{prefix}"
        if classify([prefix]).get(prefix) != "commit":
            continue  # 对象不存在 = 真 dead，豁免合法
        assert not _prefix_hits(prefix, ancestors()), (
            f"{prefix} 是 HEAD 的祖先 ⇒ 不该进豁免表（豁免只用于真 dead）"
        )


def test_a_fake_sha_is_caught(tmp_path: Path) -> None:
    """反证臂：往记录面塞一个不存在的 sha ⇒ 判红（临时目录，不动真树）。"""
    fake = tmp_path / "GOAL-99999999-999-fake.md"
    fake.write_text(
        "| # | commits | 本地验证 |\n| --- | --- | --- |\n| 1 | `deadbeef` | — |\n",
        encoding="utf-8",
    )
    found = dead_shas([fake], exempt=())
    assert found and found[0][0] == "deadbeef", (
        f"塞进 `commits` 列的假 sha 没有被判红：{found}（提交位必须受判）"
    )


def test_a_real_ancestor_is_not_caught(tmp_path: Path) -> None:
    """反证臂的另一半：一个**真祖先** sha 仍绿（不误伤）。"""
    ancestor = _git("rev-list", "--max-parents=0", "HEAD").stdout.strip()
    assert ancestor, "取不到根提交 —— 反证臂失去对象"
    record = tmp_path / "GOAL-99999999-999-real.md"
    record.write_text(
        f"| # | commits | 本地验证 |\n| --- | --- | --- |\n| 1 | `{ancestor[:8]}` | — |\n",
        encoding="utf-8",
    )
    assert dead_shas([record], exempt=()) == [], "真祖先被误判成 dead（判据打偏了）"


def test_a_run_id_in_a_run_column_is_not_treated_as_a_commit(tmp_path: Path) -> None:
    """边界臂：`CI run` 列里的数字**不是**提交 ⇒ 不判（否则整片台账都成噪声）。"""
    record = tmp_path / "GOAL-99999999-999-run.md"
    record.write_text(
        "| # | commits | CI run |\n| --- | --- | --- |\n| 1 | `deadbeef` | `34960364156` |\n",
        encoding="utf-8",
    )
    found = dead_shas([record], exempt=())
    assert [token for token, _ in found] == ["deadbeef"], (
        f"run 列的数字被误判成提交：{found}（列名含 run ⇒ 不是提交位）"
    )
