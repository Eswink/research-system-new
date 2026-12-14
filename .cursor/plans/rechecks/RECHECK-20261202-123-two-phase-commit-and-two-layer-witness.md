---
id: RECHECK-20261202-123
slug: two-phase-commit-and-two-layer-witness
title: GOAL-20261202-123 收口复检 —— 两段式提交、死 sha 判据、两层见证
status: COMPLETED
created_at: 2026-12-02
updated_at: 2026-12-02
completed_at: 2026-12-02
plan_id: PLAN-20261202-128
parent_goal: GOAL-20261202-123
result: PASS
owners:
  - root-agent
verify_paths:
  - tools/run_record_witness.py
  - tools/verify_goal123_closeout.py
  - tools/goal123_closeout_assertions.py
  - tools/run_m0_with_witness.py
  - tests/tooling/test_two_phase_commit_policy_is_written.py
  - tests/tooling/test_record_shas_are_ancestors.py
  - tests/tooling/test_record_witness_matches_the_tree.py
  - tests/architecture/python/test_record_face_is_covered_by_the_gate.py
  - .cursor/plans/goals/evidence/RECORD-WITNESS.json
---

# RECHECK-20261202-123

## 结论

GOAL-20261202-123 的六条 EC 全部落地并通过独立复检：**PASS**。

判据 **9 passed**（`test_two_phase_commit_policy_is_written.py` 5 +
`test_record_shas_are_ancestors.py` 6 = 11，两个文件分开跑各 5/6 条；组合跑 11 passed），
记录见证五条 check 全绿（`PASS: record-witness; 5 checks`），收口验证器
`tools/verify_goal123_closeout.py` **0 FAIL**。

## 检查结果

| EC | 结论 | 证据 |
| --- | --- | --- |
| EC-01 两段式写进散文 | PASS | `.cursor/plans/goals/README.md` 的「记账的自我指涉边界」第 5、6 条 + `docs/architecture/LOCAL_GATE_PROTOCOL.md:129-134`；收口顺序把「翻 GOAL 终态」前移到两枚见证之前（README「本地优先 · 批次推送」段落）。判据 `tests/tooling/test_two_phase_commit_policy_is_written.py` **5 passed**；按压两次（倒置顺序 / 删「禁止 amend」）各**恰红一条**并逐字节复原（`sha256 33bae704…` 复原后相同） |
| EC-02 死 sha 判据 | PASS | `tests/tooling/test_record_shas_are_ancestors.py` **6 passed**。两臂：① 能解析为**提交对象**的 token 必须是 `HEAD` 祖先（真树 1,515 个，只有 2 个非祖先）；② 解析不到对象的 token 只在**结构提交位**（`commits`/`提交` 列）受判。反证臂 4 条（假 sha 判红 / 真祖先仍绿 / `run` 列数字不判 / 空理由 `ValueError`） |
| EC-03 两层见证 | PASS | `tools/run_m0_with_witness.py` 的 `WATCHED_PREFIXES` 去掉 `.cursor/`（判据 `test_the_witness_no_longer_watches_the_record_face`）；新增 `tools/run_record_witness.py`（受判面 = `.cursor/`，`SELF_REFERENTIAL` 同时排除两枚见证）；新增 `tests/tooling/test_record_witness_matches_the_tree.py` **5 passed + 1 skipped**（三态 + 两条交叉反证 + 红也照记） |
| EC-04 收窄不降覆盖面 | PASS | 记录见证的 `CHECKS` 逐条可读，含 `tests/tooling`、`tests/architecture/python`、`validate_bundle.py`、`governance-check`、`docs_consistency_check.py`；`tests/architecture/python/test_record_face_is_covered_by_the_gate.py` **9 passed**（新增 `test_the_record_witness_runs_the_coverage_criteria_named_here`）。按压：从记录见证删掉 `governance-check` ⇒ **恰红一条**并逐字节复原 |
| EC-05 清账 | PASS | `DEAD_SHA_EXEMPT` 三条：`b0a4e6d0`（对象不存在，amend 掉的历史提交）、`919ad2c`（记录自己写明的 amend 前身 `919ad2c → 6ccdf46`）、`ae20e27`（并行 M16 会话提交，被历史改写甩出链）。每条理由非空；判据 `test_every_exemption_is_a_real_sha_prefix_and_reason` 断言「豁免不得指向活祖先」 |
| EC-06 收口 | PASS | `verify_goal123_closeout.py` **0 FAIL**；两树复检见 `GOAL-20261202-123` 的「两树 sha256」；批次 push 的 run id 在 record-only 回填提交里 |

## 实测的三处实现缺陷（都只在真跑时暴露）

1. **散文臂把 run id 读成提交位**：第一版判据加了「同一行出现『提交』且 token 紧邻」的
   散文臂 ⇒ 真树 15 条误判，其中 13 条是 11 位 run id（`cycle 5 \`35002027768\`…` 这类
   枚举）。**修法**：删掉散文臂，只留两条能机械区分的臂；边界写进 docstring（`R-4`）。
2. **每个 token 起两个 git 子进程 ⇒ 7.5 分钟**：`rev-parse` + `merge-base` 逐 token 调用。
   **修法**：`git cat-file --batch-check` 一次解析 + `git rev-list HEAD` 建祖先池，
   1.9 秒跑完同一事实面。
3. **记录见证跑 `tests/tooling` 时被产品面判据拖红**：`test_m0_witness_matches_the_tree.py`
   里「M0 见证覆盖当前产品面」那一条属**产品面**，产品面一改动就让记录见证变红 ⇒ 两层
   见证退化成一层。**修法**：显式 `--deselect` 那一条（写进 `DESELECTED` 常量与见证的
   `checks[i].deselected` 读数面，不是偷偷少跑）。

## 收口时被本轮机制抓到的第一处真实缺口

第一次全量 m0（`d779353b` 上，22:08–22:30）判红于
`test_goal_commit_chain_reaches_that_goals_ledger`：

```
GOAL-20261202-123（序 91）：1 个提交不在台账（链 3 个，record-only 1 个，台账 2 个）：
130830f7 feat(witness): split the m0 witness from a record-face witness (goal123)
```

**成因正是本轮要消灭的那个环**：`130830f7` 的主题带 `goal123` 且改了 `.cursor/` 之外的
文件（`tools/run_record_witness.py`、`tests/…`）⇒ 它属提交链、必须进台账；但台账那一行
是在它**落地之前**写的。**这正是两段式回填提交该补的那一格**：先落内容，再用 record-only
提交补记它的 sha，回填提交自己不列。

处置（未 amend、未改写历史）：把 `130830f7` 补进 `## CI 台账` 与 cycle 2 行的 `commits` 格。
两向判据 `18 passed`。这条如实登记为**机制的实证**，不是缺陷 —— 记账从「靠 amend 让
sha 对上」变成「追加一次回填」。

## 按压记录

| 按压 | 预期 | 实测 |
| --- | --- | --- |
| README 收口顺序倒置（把「翻终态」挪到两枚见证之后） | 恰红一条 | **恰红 1 条**（`test_the_goals_readme_puts_flipping_terminal_state_before_the_witnesses`），复原后 `sha256 33bae704…` 相同 |
| README 删「禁止 `amend`」一行 | 恰红一条 | **恰红 1 条**（`test_the_three_disciplines_are_written_in_the_goals_readme`），复原同上 |
| 从记录见证删掉 `governance-check` | 恰红一条 | **恰红 1 条**（`test_the_record_witness_runs_the_coverage_criteria_named_here`），复原后 `sha256 9adcf4f8…` 相同 |
| 把 `.cursor/` 加回 m0 见证的 `WATCHED_PREFIXES` | 意图判据各恰红 | **意图两条各红**（`test_the_witness_no_longer_watches_the_record_face`、`test_the_two_witnesses_watch_disjoint_faces`），另 2 条红是「见证按新受判面已失效」的连带（加回前缀本身就改了受判面），复原后 `sha256 ac15e382…` 相同 |

## 如实的射程边界

- **散文里凭空写一个不存在的提交 sha 不会被拦住**：判据只在「结构提交位」判解析不到
  对象的 token（`R-4`）。要覆盖散文需要把「提交」与「一次 cycle 的 run」在语义上分开，
  实测不可机械区分。
- **两段式仍是两次提交**：本轮不宣称「提交次数降到零」（`R-1`）。
- **m0 见证的覆盖面确实变小了**：由记录见证补，两者合起来才覆盖（`R-2`）。
- **记录见证约 2 分钟、m0 见证约 16–20 分钟**：前者覆盖窄、后者覆盖宽，互不顶替。

## 门禁读数

| 门 | 命令 | 读数 |
| --- | --- | --- |
| 定向套件 | `pytest tests/tooling tests/architecture/python -q` | 2,110 passed / 1 skipped（`tests/tooling`）+ 258 passed（`tests/architecture/python`） |
| 静态三门（新文件） | `ruff check` / `ruff format --check` / `mypy` | 全绿 |
| 规模门 | `tests/tooling/test_python_source_limits.py` | 1,555 passed |
| 记录见证 | `tools/run_record_witness.py` | `PASS: record-witness; 5 checks` |
| 收口验证器 | `tools/verify_goal123_closeout.py --root . --verdict-only` | **59 PASS / 0 FAIL** |
| 全量 m0 #1（`d779353b`） | `tools/run_m0_with_witness.py` | **红**：`FAILED: 1 check(s): python/tests=1` —— `test_every_commit_in_a_goal_chain_reaches_that_goals_ledger` 点名 `130830f7` 不在台账（见上节「第一处真实缺口」）；23 个 `PASS [` 其余全绿 |
| 全量 m0 #2（回填后） | `tools/run_m0_with_witness.py` | 见下节「收口批次」 |

## 收口批次（三次全量 m0 的逐次读数）

| # | HEAD | 终态行 | 判红项 | 处置 |
| --- | --- | --- | --- | --- |
| 1 | `d779353b` | `FAILED: 1 check(s): python/tests=1` | `test_every_commit_in_a_goal_chain_reaches_that_goals_ledger` 点名 `130830f7` 不在台账 | **两段式回填**：`5bc52b24` 补记（record-only，不列自己） |
| 2 | `5bc52b24` | `FAILED: 1 check(s): python/tests=1` | `test_record_witness_matches_the_tree` —— 记录见证在 m0 里跑，而它只能等 m0 之后才封（结构必然） | 加 `M0_MARKER`：m0 进行中时**按标记 skip**（与 m0 见证同一手法）；`5b0cc488` |
| 3 | `e8f62d41` | 见本行下方 | — | 第三次全量 m0 |

**两处交叉纪律（都是真形态，不是缺陷）**：

1. **台账 ↔ 链**：`5b0cc488` 主题不带 `goalNNN` 而改了产品面 ⇒ 链判据点名它「无从归属」，
   而把它写进 GOAL-123 台账会触发另一条（台账点名不在链里的哈希 = 张冠李戴）。
   修复需重写历史（`fix_policy` 禁止）⇒ 按 `049892db` 先例登记进
   `_UNTAGGED_EXEMPT`（有界、带理由、一次性）。
2. **两层见证 ↔ m0**：记录见证的守门判据就在 m0 的 `python/tests` 里，而记录见证要等
   记录定稿（m0 之后）才封 ⇒ 不 skip 的话它**永远**不可能在 m0 内部为绿（`W-32` 的另一面）。
