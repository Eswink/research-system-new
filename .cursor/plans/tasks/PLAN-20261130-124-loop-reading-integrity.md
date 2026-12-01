---
id: PLAN-20261130-124
slug: loop-reading-integrity
title: GOAL-119 子计划 —— 台账诚实、判词可解析可复算、编号同源、A/B 效应量
status: DONE
created_at: 2026-11-30
updated_at: 2026-11-30
parent_goal: GOAL-20261130-119
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261130-119-loop-reading-integrity.md
memory_entries:
  - MEM-20261201-246
---

# PLAN-20261130-124

## 背景与靶子

序 87。设计背景 `docs/architecture/NESTED_LOOPS.md`（§12 本轮新增）；
GOAL 见 `../goals/GOAL-20261130-119-loop-reading-integrity.md`。

**建档实测（file:line，全部 2026-11-30）**

| 缺陷 | 落点 |
| --- | --- |
| 零绿行也报「全绿」 | `tools/charter_parse.py:84-90`（`CiSummary.verdict`）；消费方 `tools/next_round_charter.py:239-251` |
| `verdict_id` 是合成标签、无写者 | `packages/application/run_orchestration/back_edges_runtime.py:133`；记录只写 `{run}:iteration_audit:{phase}:{n}`（`:227,245-252`） |
| 判词断言只到 token | `tests/application/run_orchestration/test_back_edge_execution.py:230-248`；`tools/goal118_closeout_assertions.py:172` |
| 参考表与提示词编号不同源 | 表：`packages/application/deliverable/manuscript_facts.py:47-50`（全部 tool evidence）；提示词：`retrieval_context.py:48`（默认 12，宽 128）、`retrieval_prompt.py:98-104` |
| 修订稿失败被记成 narrative | 校验：`revision_assembly.py:275-276`；文案：`packages/application/run_orchestration/report_task.py:182-191` |
| 审计读面不可见 | `write_iteration_audit` 只 `store.put`/`mark`（`back_edges_runtime.py:210-211`）；读面优先证据投影（`services/api/routers/artifacts.py:75-88`） |
| 过期 live 常量 | `tests/e2e/test_two_models_judge_the_same_artifact_live.py:63`（写 `{hungerg, iceman}`，目录已 `{beam, hungerg}`） |

## 交付面（checkbox）

- [x] EC-01 台账不许假绿（`CiSummary` 分支 + `unrecorded` + GOAL-118 取证补结论）
- [x] EC-02 `verdict_id` 可解析（落记录或改指真实 id）
- [x] EC-03 编号同源（表 == 提示词 numbered set）
- [x] EC-04 判词归因（修订稿正名）+ 可复算
- [x] EC-05 采集器经 ledger 可见 + 进 `tools/`
- [x] EC-06 A/B 15+15（同 tier、同题、分母 15）
- [x] EC-07 模型层（tier 变更经用户拍板；冻结 tier；修 live 常量）
- [x] EC-08 记录修复（GOAL-118 三处）
- [x] EC-09 收口（含两个未推提交）

## 实施清单

### WP-A 台账诚实性（EC-01）

1. `tools/charter_parse.py` 的 `CiSummary` 加字段 `unrecorded: tuple[str, ...]`：
   行里 run 列含 `actions/runs/` 而结论为 `—`/空 ⇒ 计入。
2. `verdict` 顺序：`red` → `unknown` → **`green == 0` ⇒ 「无判绿行（N 行）」** → 全绿。
   `green > 0 and red == 0` 仍「全绿」（允许个别 no_run）。
3. `next_round_charter._ci_lines` 增一行「未记录结论：…」；行数统计含 `unrecorded`。
4. `tests/tooling/test_next_round_charter.py`：
   - 既有 091 case（5 success + 1 no_run）仍「全绿」；
   - 新增全 `—` ⇒ 不是全绿；链接 + 空结论 ⇒ `unrecorded` 点名；
   - 反证：把 `green == 0` 分支删掉 ⇒ 新用例红。
5. **先取证** GOAL-118 的 run（GitHub REST API；凭据走既有 `git credential fill` 或
   `scratch/poll_ci_all.sh` 的形态），把 26 行结论补成 `success`（八 job）或 `未取证`。
   **取不到证据不得写 success**。

### WP-B `verdict_id` 可解析（EC-02）

1. 在 `back_edges_runtime.py` 的拒绝点，把判负事实落成一条**可查记录**：键用现有
   `verdict_id`（`{run}:phase_rejection:{phase}:{n}`），内容是 `phase_id` / `iteration` /
   `verdict_text`（逐字）/ 失败任务 id / 时间。复用 `iteration_audit` 的同一 `store` 路径。
2. 或者（更小）：把 `verdict_id` 改成可解析的既有 id（失败任务 id + attempt），
   并同步 `docs/architecture/NESTED_LOOPS.md` §8。二选一，**在迭代日志写明**。
3. `tests/application/run_orchestration/test_verdict_id_resolves.py`：真 run 库上解析
   **全部** audit 的 `verdict_id`，零悬空；反证：删记录 ⇒ 红。
4. 升级 `tools/goal119_closeout_assertions.py`：断言从「token 在场」→「可解析」（在 EC-09 落）。

### WP-C 编号同源（EC-03）

1. 先定位两侧输入集：`manuscript_facts.py:47-50`（表）与 `retrieval_context.py:48`
   （提示词 cap）。建议**加宽提示词侧**到全部检索条目（`retmax=20` 本来就是为了深度），
   并在日志写明「动了提示词侧」。
2. 两侧都必须走 `packages/application/deliverable/references.py:276` 的 `numbered_records`，
   且**输入同一个序列**（不是两个过滤后的集合）。
3. `tests/application/deliverable/test_numbering_matches_the_table.py`：
   表 entries 的编号集合 == 提示词渲染的编号集合；反证：让表多一条 ⇒ 红。
4. 真 run 取证：首跑不再出现「表里有、提示词里没有」的编号；若仍拒，逐字记原因。

### WP-D 判词归因 + 可复算（EC-04）

1. `revision_assembly.py` 的拒绝文案点名「修订稿」（如 `revised manuscript ...`），
   不再复用 `narrative ... is unusable`；`report_task.py:182-191` 的 catch 按来源分派。
2. `iteration_audit` 增 `document` 字段（`manuscript` / `revision`），进 payload；
   读面与采集器都能看到。
3. `tests/application/deliverable/test_revision_rejection_is_named.py`：
   修订稿失败 ⇒ 文案与 `document` 都是 revision；反证：改回 `narrative` ⇒ 红。
4. 真 run 重算：对一次拒绝，按落盘制品重算孤儿集合，与 `verdict_text` 逐字相等。

### WP-E 采集器 + 读面（EC-05）

1. `write_iteration_audit` 经 ledger 注册（照 `report_task.py:288-340` 的
   `_register_report_evidence` / `_register_report_claim` 形态），使证据投影可见；
   或让 `services/api/routers/artifacts.py:84` 的 fallback 认 `run:` ref（audit 的
   `source_refs` 已有 `run:<id>`）。二选一，日志写明。
2. 采集脚本 `scratch/goal118_completion_15.py` → `tools/goal119_completion_ab.py`：
   `--iterations {2,3}`、`--out`、独立 SQLite 库、`declared_order` 写死、分母 15。
   `iteration_audit_ids` 按 classification 读；`failure_category` 至少把
   `reference ... is never cited` 认成 `VALIDATION_FAILURE`。
3. 登记 `tests/tooling/test_tooling_scripts_meet_product_gates.py` 的 `IN_SCOPE`
   （文件 ≤450 行、函数 ≤50 行、ruff/mypy）。
4. 判据：fixture DB 上 `iteration_audit_ids` 非空；反证：删审计 ⇒ 空且红。

### WP-F A/B（EC-06）

1. **前置**：EC-01/03/04 全 PASS（否则测的是不可信台账和判词）。
2. 冻结 tier：把运行时的 `(endpoint, model)` 分派写进两份证据的 `model_tier`；
   两臂逐字相同。
3. 同一 15 题、同一 `declared_order`、`retmax=20`、`max_iterations` 仅 2 vs 3。
4. 证据：`evidence/GOAL-20261130-119-ab-iter2.json`、`-ab-iter3.json`。
   读数由文件现算（`arrival_rate = sum(reached_report) / 15`）。
5. **不预设提升**；若两臂无差别，如实记，并给出「首跑通过率」这一更直接的列。

### WP-G 模型层（EC-07）

1. 确认 `hungerg-free` 在 `llm_endpoints.yaml:39`、`models.yaml:73/107`、`agents.yaml:54`；
   **不改配置**。
2. 修 `tests/e2e/test_two_models_judge_the_same_artifact_live.py:63` 的
   `_EXPECTED_TARGETS`（改 `{main/beam-free, main/hungerg-free}` 或从目录解析）。
3. 跑 `tests/loaders/test_free_model_only_policy.py` 与
   `tests/contracts/test_direction_to_report_v2_independence.py`，必须全绿。

### WP-H 记录修复（EC-08）

1. GOAL-118 的 `W-4`：改为「部分缓解（回边让重入看到全量；首跑仍 12 条，EC-03 修）」。
2. 把残余节里混入的两条 cycle 日志（cycle 6/7）移回迭代日志区；残余节只留 `W-NN`。
3. GOAL-118 的 CI 台账 26 行补结论（与 WP-A 同一次取证）；结论列不得留 `—`。
4. MAINLINE 序 86 行注明「4/15 是 `retmax=20`、修复前读数」与运行时 tier。

### WP-I 收口（EC-09）

1. `tools/verify_goal119_closeout.py` + `tools/goal119_closeout_assertions.py`；
   主文件含 `progress-records-this-goal` 与 `progress-row-names-the-recheck`。
2. 登记 `_VERIFIERS`（`tests/tooling/test_closeout_verifiers_run_their_own_assertions.py`）
   与 `IN_SCOPE`。
3. 记录定稿 → 全量 m0 + witness → 一次批次 push（含 `58531c9e`、`ee3e9cf4`）→
   轮询 tip 的八 job → **回填结论 + run id** → 两树 `sha256`。

## 验证

```bash
# 每个 cycle（本地，分钟级）
uv run --frozen --no-sync python -B -m pytest \
  tests/tooling/test_next_round_charter.py \
  tests/application/deliverable tests/application/run_orchestration -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# A/B（修复后，手动；两臂各 15 次）
uv run --frozen --no-sync python -B tools/goal119_completion_ab.py --iterations 2 \
  --out .cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter2.json
uv run --frozen --no-sync python -B tools/goal119_completion_ab.py --iterations 3 \
  --out .cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter3.json

# 里程碑 / 批次推送前
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py

# 收口
uv run --frozen --no-sync python -B tools/verify_goal119_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal119_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | test | `charter_parse.ci_summary(GOAL-118)` | `green=0 / no_run=26` ⇒ 「全绿」（待修） |
| EV-01 | EC-01 | test | 三条 CI 台账用例 + GitHub 取证 | `23 passed`；两条按压各恰 1 红；GOAL-118 ⇒ green=25 / no_run=1 / unrecorded=0（`46321249135` 八 job success，head_sha `0616bf4c`） |
| EV-02 | EC-02 | test | `test_verdict_id_resolves.py` | `11 passed`（含反证：删 writer ⇒ 3 红）；真 run 零悬空随采集器 `dangling_verdict_ids` |
| EV-03 | EC-03 | test | `test_numbering_matches_the_table.py` | 19 条夹具：提示词映射 == 表映射；12 条窗口差集 = 13…19（反证）；`1881 passed` |
| EV-04 | EC-04 | test | `test_revision_rejection_is_named.py` + 真 run 重算 | 判词 `revised manuscript` / `document=revision` / 孤儿集由落盘正文重算相等；`24 passed` |
| EV-05 | EC-05 | test | 采集器 fixture + `IN_SCOPE` | 读面可见（3 passed；删登记 ⇒ 2 红）；`tools/goal119_completion_ab.py` 444 行；`VALIDATION_FAILURE` 签名先认 |
| EV-06 | EC-06 | live | `evidence/GOAL-20261130-119-ab-iter{2,3}.json` | 同 HEAD `869c0990` / 同 tier / 同序 / retmax=20 / 分母 15：**7/15 vs 14/15** |
| EV-07 | EC-07 | test | 免费集合 + 独立性 + live 常量 | `56 passed / 1 skipped`；live 常量 `{beam, iceman}`；两臂 `model_tier` 逐字相同；tier 变更（`W-17`）经用户拍板 |
| EV-08 | EC-08 | doc | GOAL-118 三处修复 | `W-4` 部分缓解 / 两条 cycle 日志移出残余节 / 台账 25 行真全绿（`W-16`） |
| EV-09 | EC-09 | verifier | `tools/verify_goal119_closeout.py` | 本地 0 FAIL（收口批次后复跑） |

## 验收条件

- 九条 EC 全 PASS；
- 两臂同 tier、同 15 题、分母 15，唯一差异是 `max_iterations`；
- 台账结论与实际取证一致（无证据不得 success）；
- `ResourceType` / `BudgetLedger` 端口 / 两向闭合 / `REVIEW_SCORE` / `panel_rejection()` /
  `NOT_JUDGED` / `AUTHORED_ALLOWED_BY_DEFAULT` 逐字不变；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 收口批次台账结论与 run id 都在。

## 状态历史

- 2026-11-30：建档（按用户四项拍板：15+15 / 与修复批一起推 / hungerg 不改配置 / 提示词 ≤4000）。
- 2026-11-30（cycle 1）：WP-A 完成、EC-01 PASS（判据 + 54 行取证补结论）。EC-08 的
  `verdict != 全绿` 子句与取证互斥，用户拍板「如实全绿 + 记录偏离」（GOAL 的 `W-16`）。
- 2026-11-30（cycle 2–5）：WP-B/C/D/E/G/H 落地。**EC-03 动的提示词侧**（首跑与重入同一
  `WIDE_RETRIEVAL_ITEMS` 窗口；表侧与 `numbered_records` 一字未改）；**EC-02 选「写记录」**
  （`phase_rejection` 制品落在 `verdict_id` 键下，不改 id 语义）；**EC-04 用错误类的
  `document` 属性**贯通报告任务 → `TaskExecutionResult` → `PhaseRejection` →
  `iteration_audit`（无新域实体、无 migration）；**EC-05** 审计登记为 GENERATED 证据 + claim
  + relation；采集器移入 `tools/goal119_completion_ab.py`（444 行，`IN_SCOPE`）。
- 2026-12-01（cycle 6–7）：tier 中途失效（上游下线两个零价模型）⇒ 用户拍板解禁
  `deepseek-v4.1-flash` / `muse-spark-1.3-contributor`；判据改「零价 ∪ 两个显式授权」，
  两臂全部重跑。A/B：**7/15 vs 14/15**（同 HEAD / 同 tier / 分母 15）。收口验证器
  与断言集入树并注册（`IN_SCOPE` + `_VERIFIERS`）。

## 影响报告

- **Domain/API/schema**：`CiSummary` 加字段（tooling 面）；`iteration_audit` payload 加
  `document`（制品面）；`verdict_id` 语义收紧。**无 migration、无新域实体**。
- **安全/凭据**：GitHub 取证只用本机已存凭据读 run 状态；零新增出网面；judge 凭据不动。
- **兼容性/迁移**：旧 `iteration_audit` 没有 `document` ⇒ 读面按 `manuscript` 缺省，
  并在文档写明；旧 GOAL 台账补结论不改变判据。
- **上游版本影响**：无新依赖；`hungerg-free` 是限时免费，tier 变更会使两臂失效。
- **如实登记**：A/B 可能显示无差别；EC-03 可能改变首跑通过率（那是读数，不是调参）。
