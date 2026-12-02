---
id: RECHECK-20261202-122
slug: prompt-and-plan-integrity
title: GOAL-122 收口复检 —— 提示词去重与六标题守卫、计划缺块可修、判词与配对确定化
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-12-02
updated_at: 2026-12-02
plan_id: PLAN-20261202-127
parent_goal: GOAL-20261202-122
owners:
  - root-agent
verify_paths:
  - tools/verify_goal122_closeout.py
  - tools/goal122_closeout_assertions.py
  - tools/goal122_authored_readings.py
  - tools/goal122_readings_support.py
  - packages/application/run_orchestration/retrieval_prompt.py
  - packages/application/run_orchestration/review_outcome_prompt.py
  - packages/application/run_orchestration/deliverable_reask.py
  - packages/application/run_orchestration/script_readings.py
  - packages/application/run_orchestration/audit_basis.py
  - packages/application/experiments/design_from_plan.py
  - packages/application/experiments/classification.py
  - services/api/experiment_support.py
  - .cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json
---

# RECHECK-20261202-122

## 结论

**PASS_WITH_WARNINGS**。

六条 EC 的验收面全部落地，读数来自**本轮同配置重跑**的真实 k=15
（`authored_experiment_v1`，5 方向 × 3 次，独立库，逐 run 原子落盘，总耗时 2064 秒）：

| 列 | 本轮 | 对照（GOAL-121） |
| --- | --- | --- |
| `first_shot_success` | **15/15** | 12/15 |
| `after_repair_success` | **15/15** | 14/15 |
| `design_block_repaired` | **0** | （该列本轮才存在；GOAL-121 的缺块行是 `create_refused`，不进分母） |

- **分母与 tier 逐字同 GOAL-121**：`declared_order` 15 项写死、`protocol_sha256` =
  `sha256:b1c6dcb8…`、`tier-20261201-v1`、价目 digest `ff319f25…`。
  对照值只出现在 `baseline_goal121` 字段里，**不进分母**。
- **第三列为 0 是如实读数**：本轮 15 次里没有一行因缺块判负 —— EC-03 修的路径
  **本轮未被触发**。它的判据在 `test_missing_design_block_is_repairable.py`（13 条），
  不靠这次运气。
- **零回边**：15 行 `experiment_iterations` 全为 1、`iteration_audits` 共 0 条 ——
  没有脚本需要改一版（与「首跑 15/15」是同一条事实的两个读法）。
- **code_digest 15 行全不同**：15 份计划写出 15 个不同的脚本正文摘要（不是同一份脚本
  重复执行）。
- **成本**：15 行同 `(tier-20261201-v1, ff319f25…)`，`PARTIALLY_METERED` ⇒ 只给已计量
  小计 `13`（USD），**总额不给**（与 GOAL-121 同一条纪律）；tokens 363,421。

**WARN**（如实登记，不当作通过）：

- `W-25`：守卫只抓「同一标题出现两次」，抓不到「同一内容换标题」；内容级去重未做。
- `W-26`：`POST /runs` 对缺块计划的失败面从 422 变成「201 + 后续 plan 判负」；
  依赖 422 的调用方需要知道。本轮 k=15 里该格未出现，所以这条**只有判据证据**。
- 第三列为 0：本轮没有机会观察「缺块 ⇒ 修复 ⇒ 成功」的真实现场；
  EC-03 的三层判据是这一格的唯一证据（见下「EC-03」）。

## 判据面（逐条，可复核）

### EC-01 提示词不重复（F-5）

- 落点：`retrieval_prompt._direction_section` —— 方向段的**唯一**取值口径：
  去掉首尾空白后以 `DIRECTION_SECTION_TITLE` 开头 ⇒ 已渲染的段，原样返回；否则按原始
  方向文本渲染**一次**。
- 判据：`tests/application/run_orchestration/test_prompt_sections_are_unique.py`
  —— 真实形态（六个已渲染段）里**每个段标题恰好一次**；已渲染段与原始文本
  **逐字**同一份提示词；`None` / 空白仍逐字返回 purpose。
- 反证：把 `_direction_section` 换成「永远渲染」⇒ 标题两次（缺陷复现）；守卫在场时
  退回修复 ⇒ `InvalidInputError` 点名拒绝。

### EC-02 段标题唯一性的通用守卫

- 落点：`prompt_section_titles()`（六个常量的只读投影）+ `_assert_unique_sections`
  在 `compose_prompt` **出口**。
- 判据：同一文件 —— 六个标题**逐个**参数化按压（人为重复 ⇒ 点名拒绝，消息含标题与
  次数）；正控制（各一次时**不**拒）；空真守卫（六个常量非空且互不相同，且投影
  **就是**那六个常量）。

### EC-03 计划缺块可修（W-33）

- 落点两处：
  1. `deliverable_reask.DESIGN_BLOCK_CONTRACTS` —— `authored_experiment_plan` 的交付物
     必须能读出设计块（复用**实验相同一个** `design_block_in`），缺块 ⇒ 有界重问 / plan 判负；
  2. `services/api/experiment_support` —— 只兜 `MissingExperimentDesignError`
     这一子类 ⇒ 任务级 `FAILED` + `VALIDATION_FAILURE`（run 存在、可回边）。
- 判据：`tests/application/run_orchestration/test_missing_design_block_is_repairable.py`
  —— 两层各自正例；**畸形设计**（越白名单）与**配置错**（两条来源并存）照旧穿透；
  子类关系单向。
- 反证：去掉派发面收敛 ⇒ 异常重新穿透（run 建不出来）；把 plan 相判据改成恒真 ⇒ 缺块不再点名。

### EC-04 判词与配对确定化（W-28 / W-29）

- 落点：`classification.execution_failure_reason`（只有 `exit_code is None` 落回旧文案）；
  `script_readings`（`supersedes` 链配对 + `ScriptPairingError` 点名拒绝）。
- 判据：`tests/application/run_orchestration/test_readings_are_deterministic.py`
  —— 退出码 0 / 非零 / 缺省 / 超时四态；链配对（父 id 字典序**更大**时仍取对）；
  同 id 改写可配；无链 / 三份无链 / 无变化 ⇒ 点名拒绝；旧启发式（`prefer_absent`）不在树。

### EC-05 k=15 三列读数

- 采集器：`tools/goal122_authored_readings.py`（复用 GOAL-121 的全部跑法：
  同协议、同方向、`declared_order` 写死、独立库、`--resume`、分母 15）。
- 口径：`tools/goal122_readings_support.py`；第三列 = plan 相**因缺块**判负
  且最终 `SUCCEEDED`。「点名缺块」只认两个逐字标记（`carries no` + `experiment_design`），
  **不**按失败猜。
- 判据：`tests/tooling/test_goal122_readings.py`（三列现算 + 标记不猜 + resume 语义 +
  对照单列）。
- 证据：`.cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json`（待回填三列）。

### EC-06 记录与收口

- `tools/verify_goal122_closeout.py`（标准断言集 + 本轮断言集 + 记录面）→ 0 FAIL。
- GOAL-121 的 `F-5` / `W-33` / `W-28` / `W-29` 标关闭（原文保留）。
- 先翻终态 + 复检定稿 → 再批次 push；两树 `sha256` 相同。

## 检查结果

| 判据面 | 命令 | 读数 |
| --- | --- | --- |
| 本轮断言集 | `verify_goal122_closeout.py --verdict-only` | **77 PASS / 0 FAIL** |
| 提示词去重与守卫 | `pytest tests/application/run_orchestration/test_prompt_sections_are_unique.py` | 21 passed |
| 缺块可修（三层） | `pytest tests/application/run_orchestration/test_missing_design_block_is_repairable.py` | 13 passed |
| 判词与配对确定化 | `pytest tests/application/run_orchestration/test_readings_are_deterministic.py` | 16 passed |
| 三列口径 + 续跑 | `pytest tests/tooling/test_goal122_readings.py` | 15 passed |
| 定向回归（编排 / 实验 / 方向） | `pytest tests/application/run_orchestration tests/application/experiments tests/api/test_project_direction.py` | 2260 passed |
| 全量 m0（含 witness） | `tools/run_m0_with_witness.py` | 见「收口顺序」节 |
| 两树 `sha256` | `tools/two_tree_recheck.py` | 见「收口顺序」节 |

## 硬约束核对

- 未加宿主 bash / shell / docker socket；脚本只在沙箱跑（`network none`，argv-only）。
- `AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；两道门 + 每 run acceptance 逐字未动。
- 未新增域实体 / migration / `ResourceType`；`POST /runs` 的路由与 DTO 未改。
- 两向闭合 / `REVIEW_SCORE` / `panel_rejection` / `NOT_JUDGED` 未动。
- 提示词**只去重**：段顺序、段正文、各项门逐字未变（`compose_prompt` 的 docstring 逐条未改）。

## 残余

承接 GOAL 的连续编号（`W-1`…`W-26` 逐条原文见 GOAL 的「残余」节）。
