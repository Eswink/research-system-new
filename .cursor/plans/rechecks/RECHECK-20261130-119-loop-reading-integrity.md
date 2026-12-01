---
id: RECHECK-20261130-119
slug: loop-reading-integrity
title: GOAL-119 收口复检 —— 读数可信、判词可复算、重试预算的效应量
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-12-01
updated_at: 2026-12-01
plan_id: PLAN-20261130-124
parent_goal: GOAL-20261130-119
owners:
  - root-agent
verify_paths:
  - tools/charter_parse.py
  - tools/next_round_charter.py
  - tools/goal119_completion_ab.py
  - tools/goal119_closeout_assertions.py
  - tools/verify_goal119_closeout.py
  - packages/application/run_orchestration/back_edges_runtime.py
  - packages/application/run_orchestration/report_failure.py
  - packages/application/run_orchestration/revision_assembly.py
  - packages/application/run_orchestration/retrieval_context.py
  - .cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter2.json
  - .cursor/plans/goals/evidence/GOAL-20261130-119-ab-iter3.json
---

# RECHECK-20261130-119

## 结论

**PASS_WITH_WARNINGS**。

- 九条 EC 的验收面**全部落地**：EC-01…EC-05、EC-08 有定向判据与真 run 取证；
  EC-06 的两臂 15+15 在同代码（`869c0990`）、同 tier、同 15 题、`retmax=20`、分母 15 下
  跑完；EC-07 的免费/独立性判据绿、tier 已冻结进两臂证据；EC-09 的收口动作已完成：
  全量 m0 + witness（`PASS: profile=m0; 23 deterministic checks`，tree changed: False）
  → 一次批次 push `0616bf4c..8b749e7e`（含 `58531c9e`、`ee3e9cf4`）→ 该批 tip 的 CI
  `46569285819` **八 job 全 success**（Push/CodeQL `46569283227` 三 job success）→
  台账回填 run id 与结论 → 两树复检在收口提交上复跑。
- **读数**：`max_iterations=2` ⇒ **7/15 = 0.466667**；`3` ⇒ **14/15 = 0.933333**
  （同 tier，差异 +7 次；n=15/臂，不宣称稳定率、不宣称更聪明）。
- **tier 中途变更（用户拍板）**：上游在臂 A 之后下线 `hy4-flash-free` 与 `hungerg-free`
  ⇒ 零价只剩两个，四独立角色排不满。用户 2026-12-01 解禁 `deepseek-v4.1-flash` 与
  `muse-spark-1.3-contributor` 并接受两臂全部重跑；旧臂 A 的 7/15 只作已退役 tier 的
  部分读数（`W-17`）。
- 硬约束（两向闭合 / `REVIEW_SCORE >= 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项 /
  `AUTHORED_ALLOWED_BY_DEFAULT` / 无新域实体与 migration）逐字未动。

## 检查结果

## EC 逐条

| EC | 判据 | 真 run / 证据 | 结论 |
| --- | --- | --- | --- |
| EC-01 | 零绿行不返回全绿；有链接空结论点名 | `charter_parse` 三条用例（全 `—` / 091 / 链接空）+ 两条按压；GOAL-118 25 行按批 tip `46321249135` 补 success | PASS |
| EC-02 | 每个 `verdict_id` 可解析 | 26 条审计（两臂）零悬空；`phase_rejection` 记录写在同 id 下 | PASS |
| EC-03 | 提示词编号集 == 参考表 | 19 条夹具映射逐字相等；真 run 提示词含 `[1]..[19]`（诊断 run 日志）；新 tier 唯一一次引用类拒绝可由落盘制品重算 | PASS |
| EC-04 | 修订稿正名 + 判词可复算 | 审计 `document=revision`；判词逐字「revised manuscript for run … is unusable」；`GOAL-20261130-119-ec04-recompute.json`：新 tier 1 次引用类拒绝（verdict `[18]` == recomputed `[18]`）；retired tier 9 次引用类修订稿拒绝全部逐字相等（归档） | PASS |
| EC-05 | 审计经 ledger 登记；采集器进 `tools/`；`failure_category` 认 VALIDATION_FAILURE | 读面判据 3 条（含删登记反证 2 红）；`tools/goal119_completion_ab.py`（444 行，`IN_SCOPE`）；臂 A 3 次 `VALIDATION_FAILURE` | PASS |
| EC-06 | 2 vs 3，各 15，同 tier/同题/分母 15 | iter2 7/15、iter3 14/15；两臂 `code.head` 相同、`model_tier` 逐字相同、`declared_order` 相同、`arm.protocol_sha256` 相同 | PASS |
| EC-07 | 模型层允许集 / 独立性 / live 常量 | 免费与独立性判据 56 passed；live 常量 `{beam, iceman}`；tier 冻结（配置 digest + allow_models + agent bindings）两臂相同；`hungerg-free` 子句被上游下线否决（`W-17`，用户拍板） | PASS（含记录偏离） |
| EC-08 | GOAL-118 记录修复 | `W-4` 改「部分缓解」；两条 cycle 日志移出残余节；台账结论补（真全绿；EC-08 的「非全绿」子句被证据否决，用户拍板 `W-16`） | PASS |
| EC-09 | 收口 | m0+witness 23/23；批次 push `0616bf4c..8b749e7e`；CI `46569285819` 八 job success；台账已回填；`verify_goal119_closeout.py` 0 FAIL；两树 sha256 在收口提交上复跑 | PASS |

## 发现（按严重度）

- **W-A（tier，已由用户决策处置）**：两臂之间上游下线两个零价模型（均 410
  `ModelDeprecated`）；`step-5` 也不在目录里。严格零价只剩 `beam-free` /
  `iceman-contributor-free` ⇒ 四独立角色在「只用零价」下不可满足。用户解禁
  `deepseek-v4.1-flash` / `muse-spark-1.3-contributor`；判据改为「零价 ∪ 这两个显式授权」，
  其它收费名仍红。两臂全部重跑（旧臂 A 作废）。
- **W-B（读数噪声）**：两臂各有 1 次 `POST /runs` 422（臂 A run 4、臂 B run 6），
  采集器只记状态码、不落响应体 ⇒ 原因不可读（`W-18`）。它们按「未到达报告」计入分母。
- **W-C（失败签名）**：新 tier 的 `report` 拒绝主签名是「正文含数字」（3 次）与
  「review point P1 carries no comparable content word ('-')」（评审决定的 `weakest_link`
  为 `-`，使改稿引用检查不可比），另有重问耗尽与检索超时；**引用孤儿类**只出现 1 次
  （臂 B 的 `69a98154`），其判词已由落盘正文重算（`[18]`）。
- **W-D（能力声明）**：`muse-spark-1.3-contributor` 的 `tool_calls` 在「system 声明为
  工具型 agent」时实测成立、普通提示下不调用 ⇒ 已在配置注释里写明触发条件；未声明
  `STRUCTURED_OUTPUT_NATIVE`（未测）。
- **W-E（记录偏离）**：EC-08 的 `verdict != 全绿` 子句与批 tip 取证互斥；用户拍板
  「如实全绿 + 记录偏离」（`W-16`）。EC-07 的 `hungerg-free` 子句被上游下线否决
  （`W-17`）。

## 硬约束核对

- 未新增域实体 / migration / `ResourceType` / 预算端口；未改两向闭合 / `REVIEW_SCORE >= 0.8`
  / `panel_rejection()` / `NOT_JUDGED` 五项 / `AUTHORED_ALLOWED_BY_DEFAULT`。
- 零价纪律的唯一例外是用户 2026-12-01 点名的两个计价模型（判据里逐字登记）。
- 两臂同代码：`code.head` 均为 `869c0990ebd18e6099dbde432242a2efd7d07540`；唯一差异是
  `max_iterations`（arm text digest 不同、基础协议 digest 相同）。

## 残余

见 GOAL 的 `W-1…W-19`；本文件新增/更新的是 `W-17`（tier 失效与授权）、`W-18`（创建期
响应体未落盘）、`W-19`（新 tier 的拒绝签名与「评审点 `-` 使引用检查不可比」）。
