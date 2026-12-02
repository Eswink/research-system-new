---
id: PLAN-20261202-128
slug: two-phase-commit-and-two-layer-witness
title: GOAL-123 子计划 —— 两段式提交写进散文、死 sha 判据、两层见证
status: DONE
created_at: 2026-12-02
updated_at: 2026-12-02
parent_goal: GOAL-20261202-123
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261202-123-two-phase-commit-and-two-layer-witness.md
memory_entries: []
---

# PLAN-20261202-128

## 背景与靶子

序 91。用户报「一直反复的提交代码」。两处独立成因：

1. **sha 自指**：判据已豁免 HEAD 与 record-only（`goal_commit_chain.py:145-165`、`:126-142`），
   台账 → 日志是单向（`test_goal_ledger_covers_every_commit.py:174-190`）⇒ **两段式机制上合法**；
   但散文没写「回填提交不列自己」⇒ 执行者用 `amend` 让 sha 与内容对上 ⇒ 环。
2. **见证覆盖整个 `.cursor/`**：`run_m0_with_witness.py:53-79` 只排除见证自身两个路径；
   实测受判面 10,762 个文件，其中 `.cursor/plans/**` 2,412 个 ⇒ 任何记录写入让见证失效。

**没有 hook 在提交**（`.git/hooks/` 只有 sample；`snapshot_commit.py` 自陈不提交；
`shell_guard.py` 禁 `git add -A`；治理禁 stop hook 里 `git commit`）。

**建档期抓到的硬约束**：`tests/architecture/python/test_record_face_is_covered_by_the_gate.py`
要求记录面覆盖**按行为**取证且判据**在门里**；framework 八项里只有 `validate_bundle.py` 与
`governance-check/validate.py` 直接读 `.cursor/plans`。⇒ 记录见证的射程不是「tests/tooling +
两个脚本」，必须含那些覆盖者，否则收窄即降覆盖面。

## 交付面（checkbox）

- [x] EC-01 两段式与禁 amend 写进 README + LOCAL_GATE_PROTOCOL；收口顺序把翻终态前移
- [x] EC-02 死 sha 判据（HEAD 祖先）+ 有界豁免表
- [x] EC-03 m0 见证收窄 + 新增 `run_record_witness.py`
- [x] EC-04 收窄不降覆盖面（记录见证按行为覆盖）
- [x] EC-05 dead sha 清账（有则登记，不改写历史）
- [x] EC-06 收口（先终态再 push，两枚见证都新）

## 实施清单

### WP-A 散文（EC-01，先做）

1. `.cursor/plans/goals/README.md`：
   - `## 记账的自我指涉边界` 增第 5、6 条：
     「**两段式**：内容提交不写自己的 sha；回填提交是 record-only、不列自己」与
     「**禁止 amend**：需要补记就追加提交，不改写已落地提交」；
   - `:117`「GOAL 记录 commit 列表」→「记录本 cycle 已落地的提交（**不含**回填提交）」；
   - `:194` 的 `commits` 列契约补「回填提交不列」；
   - `:122-127` 的收口顺序把「翻 GOAL 终态」挪到「全量 m0 + witness」**之前**。
2. `docs/architecture/LOCAL_GATE_PROTOCOL.md:106-115`：两层权威改**三层**
   （产品面 m0 / 记录面 record-witness / 批次 CI），并写清「回填后只重跑记录层」。
3. 判据（文本级）：新增 `tests/tooling/test_two_phase_commit_policy_is_written.py`：
   断言两文件都含「不写自己的 sha」「不列自己」「禁止 amend」三条的机器可读形态，
   且收口顺序里「翻终态」出现在「m0 + witness」之前（按行号比较）。

### WP-B 死 sha 判据（EC-02 / EC-05）

1. 新增 `tests/tooling/test_record_shas_are_ancestors.py`：
   - 扫 `.cursor/plans/**/*.md`，抽 `(?<![0-9a-f])[0-9a-f]{7,40}(?![0-9a-f])`；
   - 逐个 `git merge-base --is-ancestor <sha> HEAD`；非祖先 ⇒ 收集；
   - 浅克隆 ⇒ `pytest.skip` 并点名（与 `goal_commit_chain.is_shallow` 同口径）；
   - 有界豁免 `_DEAD_SHA_EXEMPT: tuple[tuple[str, str], ...]`，理由空 ⇒ `ValueError`。
2. 反证：临时文件塞假 sha ⇒ 红；豁免无理由 ⇒ 红；豁免指向真祖先 ⇒ 红。
3. 清账：把真树里现存的 dead sha 逐条登记（有则写理由，无则空表并显式断言空）。

### WP-C 两层见证（EC-03 / EC-04）

1. `tools/run_m0_with_witness.py:53-69`：`WATCHED_PREFIXES` 去掉 `.cursor/`；
   `:76-79` 的注释改成「记录面已由 `tools/run_record_witness.py` 承担（两层见证）」。
2. 新增 `tools/run_record_witness.py`（复用 `_hash_objects` / `fingerprint_digest` /
   `_record` 的形态；受判面 = `.cursor/`，排除 `M0-WITNESS.*` 与 `RECORD-WITNESS.*`）：
   - `checks` 逐条列出实际运行的 check（EC-04 的读数面）；
   - 跑：`pytest tests/tooling` + `pytest tests/architecture/python`（含记录面覆盖判据）
     + `validate_bundle.py` + `governance-check/validate.py` + `docs_consistency_check.py`；
   - 写 `.cursor/plans/goals/evidence/RECORD-WITNESS.json`（`green` / `terminal_line` /
     `fingerprint_before|after` / `checks`）。
3. 新增 `tests/tooling/test_record_witness_matches_the_tree.py`：三态 + 两条交叉反证
   （只改产品 ⇒ 记录见证绿；只改记录 ⇒ m0 见证绿）。
4. `test_m0_witness_matches_the_tree.py`：docstring 与断言同步（`.cursor/` 不在指纹里），
   并加一条「m0 见证不含 `.cursor/plans` 路径」的显式断言（防止有人悄悄加回去）。
5. `test_record_face_is_covered_by_the_gate.py`：补一条「记录见证的 `checks` 含
   `governance-check` 与 `validate_bundle`」（EC-04 的受判面）。

### WP-D 收口（EC-06）

1. `tools/verify_goal123_closeout.py` + `goal123_closeout_assertions.py`；
   登记 `_VERIFIERS` 与 `IN_SCOPE`。
2. 记录定稿（**含**翻终态 + 复检）→ 全量 m0 + witness → 记录见证 → 一次批次 push →
   record-only 回填 run id（**不列自己**）→ 两树 `sha256`。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest \
  tests/tooling tests/architecture/python -q
uv run --frozen --no-sync python -B -m ruff check <files>
uv run --frozen --no-sync python -B -m ruff format --check <files>
uv run --frozen --no-sync python -B -m mypy <files>

# 两层见证
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py      # 产品面，16-20 分钟
uv run --frozen --no-sync python -B tools/run_record_witness.py       # 记录面，约 2-3 分钟

# 按压
# EC-01：删「禁止 amend」⇒ 文本判据红；收口顺序倒置 ⇒ 红
# EC-02：假 sha ⇒ 红；豁免无理由 ⇒ 红；豁免指向真祖先 ⇒ 红
# EC-03：只改记录 ⇒ m0 见证绿、记录见证红；只改产品 ⇒ 反之
# EC-04：从记录见证 checks 删 governance-check ⇒ 覆盖判据红

# 收口
uv run --frozen --no-sync python -B tools/verify_goal123_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal123_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 三条代码追踪 + 受判面 10,762 文件统计 | 落点已固定 |
| EV-01 | EC-01 | test | `test_two_phase_commit_policy_is_written.py` | **5 passed**；两条按压各恰红一条并逐字节复原 |
| EV-02 | EC-02/05 | test | `test_record_shas_are_ancestors.py` | **6 passed**；真树 1,515 个可解析 token 只有 2 个非祖先，豁免表 3 条 |
| EV-03 | EC-03 | test | `test_record_witness_matches_the_tree.py` | **5 passed + 1 skipped**；交叉反证按真树枚举 |
| EV-04 | EC-04 | test | 记录见证 `checks` 含覆盖者 | **9 passed**（`test_record_face_is_covered_by_the_gate.py`）；删 `governance-check` ⇒ 恰红一条 |
| EV-05 | EC-06 | verifier | `verify_goal123_closeout.py` | **SUMMARY total=59 failed=0** |

## 验收条件

- 六条 EC 全 PASS；
- 两段式与禁 amend 在散文里可机器读；死 sha 判据零误伤（真祖先仍绿）；
- m0 见证不含 `.cursor/`；记录见证按行为覆盖记录面（`test_record_face_is_covered_by_the_gate.py` 仍绿）；
- 两枚见证互不顶替，交叉反证各一条；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-02：建档。按用户两项拍板（两层见证 / 散文 + 判据）+ 建档期抓到的
  「记录面覆盖按行为取证」硬约束；另登记并发写者（`W-28`）。
- 2026-12-02：**DONE**。六 EC 全 PASS；三处实现缺陷只在真跑时暴露（散文臂误判 run id /
  逐 token 子进程 7.5 分钟 / 记录见证被产品面判据拖红），逐条记进 RECHECK-123。

## 影响报告

- **Domain/API/schema**：无。只改散文、见证工具、判据。
- **安全/凭据**：零新增出网面；零新工具。
- **兼容性/迁移**：m0 见证的受判面**变小**（`.cursor/` 移出）；历史见证文件不需要迁移，
  但下一次 m0 必须重跑（旧见证含 `.cursor/` 路径，比对会报「见证里有而当前没有」）。
- **上游版本影响**：无新依赖。
- **无可复用事实**：本轮的产出是机制与散文（见 RECHECK-20261202-123 与 GOAL-20261202-123
  的残余 `W-29`…`W-31`），没有需要沉淀为工程记忆的新事实；三处实现缺陷属「一次性的
  实现细节」，已逐条写进复检记录。
- **如实登记**：两段式仍是两次提交；m0 覆盖面确实变小，由记录见证补；两者合起来才完整。
