---
id: PLAN-20261202-127
slug: prompt-and-plan-integrity
title: GOAL-122 子计划 —— 提示词去重 + 通用守卫、计划缺块可修、判词确定、k=15 三列
status: DONE
created_at: 2026-12-02
updated_at: 2026-12-02
parent_goal: GOAL-20261202-122
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261202-122-prompt-and-plan-integrity.md
memory_entries: []
---

# PLAN-20261202-127

## 背景与靶子

序 90。GOAL-121 收口把 **F-5**（提示词段重复）与 **`W-33`**（缺块 422）登记为「本轮不修」；
本轮修它们，并把两处启发式读数做实。

**建档实测（file:line）**

| 事实 | 落点 |
| --- | --- |
| 方向段返回**已渲染**的段 | `session_prompts.py:57-61` → `render_direction_prompt`（`retrieval_prompt.py:185-195`） |
| `compose_prompt` 再渲染一次 | `retrieval_prompt.py:379` → `prompt_with_direction`（`:198-203`） |
| 另五段走 `_section_of`（认 str） | `retrieval_prompt.py:146-159` |
| 六个段标题常量 | `retrieval_prompt.py:41-60` |
| 缺块抛 `InvalidInputError` ⇒ 422 | `design_from_plan.py:45-46,93-101`；`errors.py:81` |
| 读设计在实验派发 | `experiment_support.py:146,155` |
| 退出码 0 落回旧文案 | `classification.py:38` |
| 配对是启发式 | `script_readings.py:52-89` |
| supersedes 链已有读取 | `artifact_lineage.py`；`manuscript_assembly.py` 的 `chain_tip` |
| 方向段判据不判次数 | `tests/api/test_project_direction.py:211,240` |

## 交付面（checkbox）

- [x] EC-01 方向段走 `_section_of`（去重）
- [x] EC-02 `compose_prompt` 出口的六标题唯一性守卫
- [x] EC-03 计划缺块 → plan 相验收判负（不再建 run 时 422）
- [x] EC-04 退出码 0 进判词；`script_change` 走 supersedes 链
- [x] EC-05 k=15 三列（首跑 / 修复后 / `design_block_repaired`）
- [x] EC-06 记录与收口（先终态再 push）

## 实施清单

### WP-A 提示词去重 + 通用守卫（EC-01 / EC-02，先做）

1. `retrieval_prompt.prompt_with_direction(purpose, value)`：改走
   `_section_of(value, render_direction_prompt)` ——已渲染的 `str` 原样用，
   视图对象才渲染。`compose_prompt` 的 `direction` 形参类型放宽为 `Any`，
   docstring 补一句「与另五段同一条纪律」。
2. 新增 `prompt_section_titles() -> tuple[str, ...]`（六个标题的只读投影），
   守卫与判据共用这一处，避免两套清单漂移。
3. `compose_prompt` 出口加 `_assert_unique_sections(text)`：逐标题 `text.count()`，
   `> 1` 抛 `InvalidInputError`，消息点名标题与次数。
4. 测试：
   - 新增 `tests/application/run_orchestration/test_prompt_sections_are_unique.py`
     （参数化六个标题的人为重复 ⇒ 点名拒；六段全在场 ⇒ 各一次；空真守卫：常量非空且互不相同）；
   - `tests/api/test_project_direction.py` 加「标题**恰好一次**」（今天只判 presence 与顺序）；
   - 反证：把 `_section_of` 的 `str` 分支去掉 ⇒ 方向段消失 ⇒ 红。

### WP-B 计划缺块可修（EC-03）

1. **先钉死 422 的真实来源**（cycle 起点，别猜）：用一次不带设计块的 `POST /runs`
   复现，读 `create_error` 的调用栈路径。候选：`run_from_execution` 之前有 preflight
   读设计；或 `start_run` 的编排在冻结前调了 `_arms_for`。**不确认不动手**。
2. 把「缺块」从抛错改成**结构化事实**：`read_design_from_plan` 返回
   `PlanDerivedDesign | MissingExperimentDesign`（或专门的异常子类，与
   `InvalidInputError` 分开），由调用方分派；`design_from_plan.py:45-46` 的注释同步。
3. `experiment_support._arms_for`：缺块 ⇒ 不抛到 API，而是让实验任务以
   `FAILED` + `VALIDATION_FAILURE` + 点名缺块的 message 结束 ⇒ 走 `gate_rejected` 回边
   ⇒ plan 重入（既有 `max_iterations=2`）。
4. API 边界只留**结构性**拒绝：非法 JSON（`ValueError`）、制品不存在（`KeyError`）。
5. 测试：
   - `tests/application/test_experiment_design_reader.py:175,225,231` 三条按消息匹配的
     判据改成匹配新形态（缺块 vs 畸形 vs 越白名单三类**分开**）；
   - 新增 e2e：计划不带设计块 ⇒ run **存在**且 `plan` FAILED、message 点名缺块；
   - 反证：把验收改成恒真 ⇒ 红；恢复 422 ⇒ 红（run 不存在）。

### WP-C 判词读数确定（EC-04）

1. `classification.py:38`：`exit_code is None` 才落回 `"execution failed"`；
   `0` 写 `"execution failed (exit code 0)"`（既有 `test_execute.py` 的逐字断言同步）。
2. `script_readings._plan_script`：改用 `supersedes` 链求 tip（复用 `artifact_lineage`）；
   两侧都在场但无链 ⇒ 抛 `InvalidInputError` 点名（不取排序末项）。
3. 测试：`test_experiment_task.py` 加 exit-code 0 一条；
   新增 `tests/application/run_orchestration/test_script_change_uses_supersedes.py`
   （正向：链上两版；反证：同后缀无链 ⇒ 点名拒）。

### WP-D k=15 读数（EC-05）

1. 新增 `tools/goal122_authored_readings.py`：复用
   `tools/goal121_readings_support.py`、`tools/goal120_run_support.one_authored_run`、
   `tools/goal120_live_config` 的 `load_rows` / `is_completed` / `atomic_write`。
2. 三列：`first_shot_success`、`after_repair_success`、`design_block_repaired`
   （= plan 相进入 ≥2 次 **且** 首次失败 message 为缺块）。
3. 5 方向 × 3、`declared_order` 写死、独立库、`--resume`、分母 15；
   证据落 `.cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json`。
4. 登记 `IN_SCOPE`；测试：`tests/tooling/test_goal122_readings.py`（三列现算 + resume +
   缺块计数不猜）。

### WP-E 记录与收口（EC-06）

1. `tools/verify_goal122_closeout.py` + `tools/goal122_closeout_assertions.py`；
   主文件含 `progress-records-this-goal` 与 `progress-row-names-the-recheck`。
2. 登记 `_VERIFIERS` 与 `IN_SCOPE`。
3. GOAL-121 的 `F-5` / `W-33` / `W-28` / `W-29` 标关闭（原文保留，加「2026-12-0X 关闭」）。
4. MAINLINE 序 89 行补「F-5/W-33 由 122 收」。
5. 记录定稿 → 全量 m0 + witness → **翻终态** → 一次批次 push → 轮询八 job →
   回填结论 + run id → 两树 `sha256`。

## 验证

```bash
# 每个 cycle（本地，分钟级）
uv run --frozen --no-sync python -B -m pytest \
  tests/application/run_orchestration tests/application/experiments \
  tests/api/test_project_direction.py tests/contracts -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 按压（逐条复原）
# EC-01：去掉 _section_of 的 str 分支 ⇒ 方向段消失（红）；回退修复 ⇒ 标题两次（红）
# EC-02：参数化重复六个标题 ⇒ 各自点名拒
# EC-03：缺块 ⇒ run 存在且 plan FAILED；恢复 422 ⇒ 红
# EC-04：exit code 0 进判词；同后缀无链 ⇒ 点名拒

# k=15（约 31 分钟）
uv run --frozen --no-sync python -B tools/goal122_authored_readings.py \
  --out .cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/verify_goal122_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal122_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 六条 file:line 追踪 | 落点已固定 |
| EV-01 | EC-01 | test | `test_prompt_sections_are_unique.py` 21 passed | 段标题各一次 + 两种形态逐字同形 |
| EV-02 | EC-02 | test | 同上（六标题参数化 + 空真守卫） | 逐个按压都点名拒绝 |
| EV-03 | EC-03 | test | `test_missing_design_block_is_repairable.py` 13 passed（+ 定向 557） | run 存在、`VALIDATION_FAILURE`、畸形与配置错仍穿透 |
| EV-04 | EC-04 | test | `test_readings_are_deterministic.py` 16 passed | 0/非零/缺省/超时 + 链配对 + 无链点名拒 |
| EV-05 | EC-05 | live | `evidence/GOAL-20261202-122-authored-k15.json` | 15 行 · 首跑 15/15 · 修复后 15/15 · `design_block_repaired` 0 |
| EV-06 | EC-06 | verifier | `verify_goal122 --verdict-only` | 77 PASS / 0 FAIL；两树见 CI 台账 |

## 验收条件

- 六条 EC 全 PASS；
- 提示词只去重：段顺序、段正文、各项门逐字不变；
- 缺块变成可修复的判负，且**不**静默回落；非法 JSON / 制品不存在仍是边界拒绝；
- 判词对 `exit code 0` 也可重算；配对无链时点名拒；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态且台账有结论与 run id。

## 工程记忆

- 无可复用事实：本计划的运行事实全部记录于 `RECHECK-20261202-122` 与
  `evidence/GOAL-20261202-122-authored-k15.json`；两处守卫、缺块子类边界、退出码与
  `supersedes` 配对的结构事实已由代码与回归判据承载，不再单独写 `.cursor/memory/`
  （不创建伪记忆）。

## 状态历史

- 2026-12-02：建档。按用户指定聚焦 F-5 / W-33 / W-28 / W-29 + k=15 三列；
  收口顺序沿用「先终态再 push」。
- 2026-12-02：DONE。六条 EC 全 PASS；k=15 首跑 15/15、修复后 15/15、
  `design_block_repaired` 0（该路径本轮未被真实触发，如实登记 `W-27`）。

## 影响报告

- **Domain/API/schema**：`prompt_with_direction` 的入参放宽（行为契约不变）；
  `read_design_from_plan` 的缺块变成结构化事实；`ExperimentRunDto` 不动。
  **无 migration、无新域实体**。
- **安全/凭据**：零新增出网面；零新工具。
- **兼容性/迁移**：`POST /runs` 对缺块计划的响应从 422 变成「201/run + 后续 plan FAILED」
  （`W-26`：调用方需知道）；提示词变短但段序不变。
- **上游版本影响**：无新依赖；k=15 读数依赖 `tier-20261201-v1`。
- **如实登记**：守卫只抓同标题重复；内容级去重不做（`W-25`）。
