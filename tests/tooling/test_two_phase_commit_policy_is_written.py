"""两段式提交与禁 amend 必须**写进散文**（GOAL-20261202-123 EC-01）。

**它补哪一格**：`tests/tooling/goal_commit_chain.py` 早就豁免了 HEAD 与 record-only
（`:145-165`、`:126-142`），`test_goal_ledger_covers_every_commit.py:174-190` 的
「台账 ⊆ 日志」也是单向的 ⇒ **两段式在机制上已经合法**。缺的是散文没把这个形态写成
**默认**：没有一行说「内容提交不写自己的 sha」「回填提交不列自己」「禁止 amend」。
于是执行者为让记录里的 sha 等于承载它的提交，反复 `git commit --amend` —— 改内容就改
sha，永远差一次。这不是勤勉，是**环**。

本判据把三条纪律变成机器可读的事实，并把**收口顺序**也钉住：翻 GOAL 终态必须出现在
全量 m0 + witness **之前**。理由有两条，都必须同时成立：

1. 先 push 再翻状态 ⇒ 远端 tip 停在 `ACTIVE`（GOAL-118/119 连续两轮的实际形态）；
2. 先封见证再翻状态 ⇒ 见证绑定的内容指纹变了 ⇒ 那枚见证立刻失效，只能重跑全量 m0
   （GOAL-123 要消灭的第二个环）。

**判什么**（缺一即判红）：

- 两个权威文件都含三条纪律的**机器可读锚点**；
- README 的收口顺序小节里，`翻 GOAL 终态` 的**行号早于** `全量 m0 + witness` 与
  `记录见证`；把三者顺序倒置 ⇒ 红；
- 协议文档也有同一顺序，且点名 **record witness** 入口（两层见证不得只写一层）。

**为什么按行号比较而不是按子串**：散文里「不要在 m0 之后翻状态」这类否定句会让子串
判据**恒真**。行号比较问的是**排版顺序**，与被判句的正负措辞无关。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOALS_README = ROOT / ".cursor" / "plans" / "goals" / "README.md"
PROTOCOL = ROOT / "docs" / "architecture" / "LOCAL_GATE_PROTOCOL.md"

#: 三条纪律的机器可读锚点（每条至少一个形态；两个文件都要有）。
#: 用**词组**而不是整句：整句一改标点就红，会逼着人复制禁令字面量（那本身是陷阱）。
REQUIRED_POLICY_ANCHORS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "内容提交不写自己的 sha",
        ("内容提交不写自己的 sha", "内容提交不写自己的 sha"),
    ),
    ("回填提交不列自己", ("回填提交不列自己", "不列自己")),
    ("禁止 amend", ("禁止 amend", "禁止 `amend`", "禁止 amend")),
)

#: 收口顺序的三个锚点（按**出现顺序**要求：翻终态在前，两枚见证在后）。
ORDER_ANCHORS: tuple[str, ...] = ("翻 GOAL 终态", "全量 m0 + witness", "记录见证")

#: 承载收口顺序的段落起始标记（**段落**而不是整节比较：节内的「分层」表也提到
#: `全量 m0 + witness`，按整节取首次出现会把表格行当顺序声明 ⇒ 假红）。
ORDER_PARAGRAPH_MARKER = "**收口顺序"

#: 协议文档里承载收口顺序的引用块锚点（该块内必须提到这些）。
PROTOCOL_ORDER_ANCHORS: tuple[str, ...] = ("收口顺序", "翻 GOAL 终态", "远端 tip")


def _read(path: Path) -> str:
    assert path.is_file(), f"权威文件不在树：{path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def _paragraph(text: str, marker: str) -> str:
    """以 `marker` 开头的段落（到下一个空行为止）。

    为什么按**段落**：README 的「本地优先」小节里还有一张「分层」表，表行也写着
    `全量 m0 + witness`。按整节取首次出现会把**表行**当成顺序声明 ⇒ 判据假红（实测）。
    收口顺序是**一段连续散文**，段落边界就是它的语义边界。
    """
    lines = text.splitlines(keepends=True)
    start: int | None = None
    for index, line in enumerate(lines):
        if marker in line:
            start = index
            break
    if start is None:
        return ""
    body: list[str] = []
    for line in lines[start:]:
        if not line.strip() and body:
            break
        body.append(line)
    return "".join(body)


def _offset(text: str, needle: str) -> int:
    """首次出现的字符偏移（-1 = 不存在）。

    协议文档把整条顺序写在**同一行**（`→ 翻 GOAL 终态 → 全量 m0 + witness → 记录见证 →
    批次 push`）⇒ 行号比较会把它们判成「同时出现」。字符偏移是同一行内也可判的形态。
    """
    return text.find(needle)


def test_the_three_disciplines_are_written_in_the_goals_readme() -> None:
    """README 是 GOAL 循环的语义权威 ⇒ 三条纪律必须在这里机器可读。"""
    text = _read(GOALS_README)
    missing: list[str] = []
    for label, anchors in REQUIRED_POLICY_ANCHORS:
        if not any(anchor in text for anchor in anchors):
            missing.append(label)
    assert not missing, (
        f"`.cursor/plans/goals/README.md` 缺少纪律：{missing}。"
        "两段式与禁 amend 必须写成默认形态 —— 缺了它，执行者会继续用 amend 让记录里的 "
        "sha 与承载它的提交对上（那正是 GOAL-123 建档实测的环）。"
    )


def test_the_three_disciplines_are_written_in_the_gate_protocol() -> None:
    """协议文档是「本地门怎么跑」的权威 ⇒ 同一三条纪律必须也在。"""
    text = _read(PROTOCOL)
    missing: list[str] = []
    for label, anchors in REQUIRED_POLICY_ANCHORS:
        if not any(anchor in text for anchor in anchors):
            missing.append(label)
    assert not missing, (
        f"`docs/architecture/LOCAL_GATE_PROTOCOL.md` 缺少纪律：{missing}（与 README 同口径）"
    )


def test_the_goals_readme_puts_flipping_terminal_state_before_the_witnesses() -> None:
    """收口顺序：**翻 GOAL 终态** 必须排在 `全量 m0 + witness` 与 `记录见证` 之前。

    两条独立理由（缺一都不足以说明这条顺序）：
    ① 先 push 再翻状态 ⇒ 远端 tip 停在 `ACTIVE`（GOAL-118/119）；
    ② 先封见证再翻状态 ⇒ 内容指纹变了 ⇒ 见证失效 ⇒ 再跑一次全量 m0（GOAL-123）。
    """
    section = _paragraph(_read(GOALS_README), ORDER_PARAGRAPH_MARKER)
    assert section, f"README 缺少收口顺序段落（标记 {ORDER_PARAGRAPH_MARKER!r}）—— 条款不得悬空"
    positions = {anchor: _offset(section, anchor) for anchor in ORDER_ANCHORS}
    missing = [anchor for anchor, line in positions.items() if line < 0]
    assert not missing, (
        f"收口顺序段落里缺这些锚点：{missing}。"
        "顺序必须是「记录定稿（含翻终态 + 复检定稿）→ 全量 m0 + witness → 记录见证 → push」。"
    )
    flip = positions["翻 GOAL 终态"]
    for later in ("全量 m0 + witness", "记录见证"):
        assert flip < positions[later], (
            f"收口顺序倒置：`{later}`（段内偏移 {positions[later]}）出现在 `翻 GOAL 终态`"
            f"（段内偏移 {flip}）之前。翻状态改内容 ⇒ 先封的见证立刻失效 ⇒ 白跑一次全量 m0；"
            "先 push 再翻状态则让远端 tip 停在 ACTIVE。"
        )


def test_the_protocol_states_the_same_order_and_the_record_witness_entry() -> None:
    """协议文档必须写同一顺序，并点名**记录见证入口**（两层见证不得只写一层）。"""
    text = _read(PROTOCOL)
    for anchor in PROTOCOL_ORDER_ANCHORS:
        assert anchor in text, f"协议文档缺少收口顺序锚点 {anchor!r}"
    assert "tools/run_record_witness.py" in text, (
        "协议文档没有点名记录见证入口 `tools/run_record_witness.py` ⇒ 收窄 m0 见证之后，"
        "记录面在权威文书里就没有覆盖者了（两层见证必须两层都写）"
    )
    # 收口顺序在协议里的排版：翻状态在「批次 push」之前（整条顺序在同一行 ⇒ 比字符偏移）。
    flip = _offset(text, "翻 GOAL 终态")
    push = _offset(text, "批次 push")
    assert flip > 0 and push > 0 and flip < push, (
        f"协议文档的收口顺序倒置：`翻 GOAL 终态` 偏移 {flip}、`批次 push` 偏移 {push}"
    )


def test_the_policy_names_both_criteria_so_the_clause_is_not_dangling() -> None:
    """纪律条款必须点名**执行它的判据**（改名即判红，条款不得悬空）。"""
    readme = _read(GOALS_README)
    for name in (
        "tests/tooling/test_two_phase_commit_policy_is_written.py",
        "tests/tooling/test_record_shas_are_ancestors.py",
    ):
        assert name in readme, f"README 的纪律条款没有点名 {name} ⇒ 条款悬空"
        assert (ROOT / name).is_file(), f"条款点名的判据不存在：{name}"
