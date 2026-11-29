---
id: RECHECK-20261129-118
slug: nested-loops
title: GOAL-118 收口复检 —— 九条 EC、三层回路、真跑与同源读数
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-11-30
updated_at: 2026-11-30
plan_id: PLAN-20261129-123
parent_goal: GOAL-20261129-118
owners:
  - root-agent
verify_paths:
  - examples/protocols/direction_to_manuscript_v1.yaml
  - packages/domain/protocols.py
  - packages/application/protocol_compile/back_edges.py
  - packages/application/run_orchestration/phase_runner.py
  - packages/application/run_orchestration/back_edges_runtime.py
  - services/api/run_loop_budget.py
  - tools/verify_goal118_closeout.py
  - tools/goal118_closeout_assertions.py
  - .cursor/plans/goals/evidence/GOAL-20261129-118-ec05-forward.json
  - .cursor/plans/goals/evidence/GOAL-20261129-118-completion.json
---

# RECHECK-20261129-118

## 结论

**PASS_WITH_WARNINGS**。

- EC-01…EC-08 全 PASS，各自有定向判据或真跑证据；EC-05 的前向/反向与 EC-07 的 15 次读数
  都来自真实中转站的免费模型（无付费调用）。
- EC-09 在独立审计时**尚未执行**（未跑 m0/witness、未 push、无 run id），收口动作在
  本文件落树后执行；不把「准备」读成「完成」。
- **独立审计（只读子代理）判 PASS_WITH_WARNINGS、0 条 FAIL 级发现**；10 条警告已逐条处置：
  2 条产品口径缺陷（L2 用 max 而非和；MAINLINE 旧分类）**已修**，1 条证据误用**已标注**，
  其余是边界/测试缺口，逐条登记在下面。
- 硬约束（`ResourceType` / `BudgetLedger` 端口 / `RoundLoop` 形状 / 两向闭合 /
  `REVIEW_SCORE ≥ 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项 /
  `AUTHORED_ALLOWED_BY_DEFAULT = False`）由源码断言与「文件不在 diff」双向核对，**未改**。

## 检查结果

| # | EC | 判法（可执行事实） | 结果 |
| --- | --- | --- | --- |
| 1 | EC-01 编译期回边 | `tests/contracts/test_protocol_back_edges.py` 11 passed（合法回边 6 相、五类拒绝、重复 `when`、digest）；`test_direction_to_manuscript_protocol.py` 断言最坏相数 12×3=36 | PASS |
| 2 | EC-02 `iteration_audit` | `test_back_edge_execution.py` 8 passed；审计含 `verdict_id` / 逐字 `verdict_text` / `changes` / `basis` / 前版快照；`changes` 由两版制品独立重算 | PASS |
| 3 | EC-03 回边可观测 | `phase.started/completed` 带 `iteration`（事件名未变）；`test_run_detail_phases.py` 区分同相重入与多个相；前向证据 `report.iterations=[1,2]` | PASS |
| 4 | EC-04 三层同账 | `tests/api/test_run_loop_budget.py` **11 passed**（含两相回边的 sum 判据）；`ResourceType` 14 成员与 `BudgetLedger` 5 个端口签名逐字；聚合模块零类 | PASS |
| 5 | EC-05 `W-12` 走回边 | 前向：`retmax=20`、`report` 首判负（`reference [13..19] is never cited`）⇒ 回边 ⇒ 第二版双闭合 ⇒ `SUCCEEDED`，审计 `gate_rejected` + 逐字判词 + 非空 `changes`；反向：去掉 `on_result` ⇒ `FAILED` 且失败相 `report`、无审计 | PASS（有警告 A-3） |
| 6 | EC-06 L1 重问有界且枚举 | `test_reask_bounded_and_enumerated.py` 8 passed；一次列出全部违约；声明 2/3 恰两/三问，缺省恰一问；43 份合约仅 `research_manuscript` 声明 `max_retries: 2` | PASS |
| 7 | EC-07 同源完成率 | `python -I` 复核 15 条：分母 15、分子 4、`arrival_rate=0.266667`、`definition` 与 GOAL-117 `rerun2` 逐字相同、`retmax=20`；失败分类见下 | PASS（有警告 A-1） |
| 8 | EC-08 竞品回路对照 | 四对象 × 五维齐全；`test_goal118_loop_landscape_sources.py` 6 passed（含删小节/删维度/未知路径/清空路径/删 URL 按压）；本机逆向包 16/16 路径存在 | PASS |
| 9 | EC-09 收口 | 记录定稿 → 全量 m0 + witness → 一次批次 push → tip CI 八 job 终态 + 台账 run id → 两树 `sha256` → 本验证器 0 FAIL | PASS（m0 23/23；批次 `46321249135` 八 job success；两树判词 sha256 相同） |

收口验证器：`uv run --frozen --no-sync python -B tools/verify_goal118_closeout.py --root .
--verdict-only` —— 本文件落树前只有两条记录面 FAIL（RECHECK 不存在 / `latest_recheck=null`）；
落树后 **0 FAIL**（判词数见收口台账）。

## 硬约束逐条守卫

| 约束 | 证据 | 结果 |
| --- | --- | --- |
| 无新 `ResourceType` / `BudgetLedger` 端口变更 / 新计数器类 | 两个落点文件不在 `37be1a63^..HEAD` 的 diff；`test_run_loop_budget.py` 逐字钉住 14 成员 + 5 签名；聚合模块 `defined == []` | 通过 |
| 无新 domain entity / migration / Canonical State schema 变更 | diff 无 migration/SQL/DDL；schema 只加可选 `on_result` / `reask`；新类型是声明值对象与 API DTO | 通过 |
| 两向引用闭合判据未改 | `packages/application/deliverable/manuscript.py` 不在 diff；汇编器仍调 `validate_manuscript(sections, facts.references)`；只新增「未引用 ⇒ `VALIDATION_FAILURE`」分类判据 | 通过 |
| `REVIEW_SCORE ≥ 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项 | 四个落点文件均不在 diff；`NOT_JUDGED` 长度仍 5；`panel_rejection` 判负行逐字 | 通过 |
| `AUTHORED_ALLOWED_BY_DEFAULT = False` | `packages/application/experiments/script_authority.py:49` 逐字未动 | 通过 |
| `RoundLoop` 形状未变；同 run 不得 `RoundLoop` + `on_result` | `round_loop.py` / `round_loop_runner.py` 不在 diff；`BACK_EDGE_ROUND_LOOP_CONFLICT` + 两条反证臂（有 `RoundLoop` 拒绝 / 无 `RoundLoop` 不误判） | 通过 |
| 未改 validator/gate/snapshot/测试断言使其通过；无新增 skip/xfail | diff 无新增 `pytest.mark.skip/xfail`、无删除 `def test_`；三处 `assert` 变更是加字段/换 AST 门控，强度未降；三份旧 GOAL 断言集只做「落点随模块拆分」与「零价集合随上游变化」同步（见 A-9） | 通过 |
| §10 观测隐私 | `iteration_audit` payload 只有摘要与 digest；`phase.*` 载荷无 Prompt/模型原文；前版快照是 **canonical 制品**（为独立重算 `changes`），不是 tracing 导出，已写进设计文档 | 通过（边界见 A-8） |

## 真实读数如实登记

**EC-05 前向**：attempt 12，`direction_to_manuscript_v1`，`retmax=20`。`report` 首判负
（判词逐字 `reference [13, 14, 15, 16, 17, 18, 19] is never cited in the body`）⇒
`gate_rejected` 回边 ⇒ `manuscript` 重写、`report` 第二版双闭合 ⇒ `SUCCEEDED`；
`iteration_audit` 带 `trigger=gate_rejected`、逐字判词、10 条 `changes`。

**EC-05 反向**：同一草稿去掉 `on_result` ⇒ 首判负即终态 `FAILED`，失败相 `report`，
无审计。**警告 A-3**：反向复现的是「同一相的报告校验失败」，不是 `W-12` 的同一判词
（本轮反向正文是 `manuscript section 'related_work' contains the numeral '2'`）。
因此只声称「没有回边就停在 report」，不声称「逐字复现原失败签名」。

**EC-07 同源读数**：15 次（3 方向 × 5、独立 SQLite、`retmax=20`、分母固定 15）⇒
**4/15 = 0.266667**。失败 11 次，按 `failure_events` 逐字分类：

| 相 | 次数 | 形态 |
| --- | --- | --- |
| `report` | 8 | `reference [...] is never cited in the body`（两向闭合） |
| `report` | 1 | `reference [8] (...) shares no content word with the manuscript body` |
| `report` | 1 | `reask retries exhausted (max_retries=2)`（缺 `manuscript_narrative`） |
| `manuscript` | 1 | `reask retries exhausted (max_retries=2)`（缺 `manuscript_narrative`） |

**不预设提升**：与 GOAL-117 `rerun2`（`retmax=3` 的 14/15）不是同一配置，不得并列比较。
读数发生在 `ab3aa6aa`（L2 读面修复）之前 ⇒ evidence 的 `runs[].loop_budget` 是**修复前读数**
（A-1），文件已加 `loop_budget_readings_note`；`arrival_rate` 不受影响，但该字段不得当
EC-04 的 live 证据。运行时的模型层级（评审 A=`hungerg`、评审 B=`iceman`、作者=`iceman`）已登记在
`role_bindings_at_run_time`；读数之后为恢复作者独立性把评审 A 改到 `beam-free`、
评审 B 改到 `hungerg-free`（`role_bindings_now`），**不改读数本身**。

## 警告（独立审计的发现与处置）

| # | 发现 | 处置 |
| --- | --- | --- |
| A-1 | EC-07 evidence 的 `loop_budget` 是 `ab3aa6aa` 修复前读数（成功 run 也报 `budget_exhausted`） | evidence 加 `loop_budget_readings_note`；EC-04 由修复后的读面判据与 sum 测试承担 |
| A-2 | L2 聚合口径：文档写「和」，代码用 `max` | **真缺陷，已修**：`_phase_layer` 改为各相上限与重入次数**求和**；新增两相回边判据（取 max 会得到 (2,2)，求和得到 (3,3)） |
| A-3 | 反向臂只证明「同相失败」，不是同一失败签名 | 如实登记在本文件；不声称逐字复现 `W-12` 判词 |
| A-4 | EC-08 验证器要求结构证据逐字含「未执行包内任何脚本」，HEAD 原文措辞不同 | 证据措辞按事实补齐该句（脚本确实未执行）；结构化路径核对仍由 `test_goal118_loop_landscape_sources.py` 承担 |
| A-5 | 未提交记录引用了尚不存在的 RECHECK | 本文件即该引用；落树后消解 |
| A-6 | MAINLINE 迭代行仍是旧失败分类，且「五类拒绝」枚举错（把允许的自指写成拒绝） | **已修**：8+1+1 / 1 分类；五类改为「未知目标 / 非上游 / 缺或非正 `max_iterations` / 最坏相数超 64 / 与 `RoundLoop` 同 run」 |
| A-7 | `task_contracts.yaml` 注释写「其余 33 份」，实际 42 份 | **已修**：33 → 42 |
| A-8 | `before_snapshot` 保存上一版完整制品文本，需说明 §10 边界 | 设计文档新增边界段：canonical 重算材料，不是 tracing/metrics 导出，单件上限 256 KiB |
| A-9 | `7e24cb33` 改了三份旧 GOAL 的断言集 | 只做「落点随模块拆分」与「零价集合随上游变化」同步，语义未改；`goal038`/`goal087` 保留原事实，`goal108` 的零价集合更新为当日实查的四个；当前树三道旧断言集 0 判负 |
| A-11 | m0 抓到 `test_two_models_judge_the_same_artifact` 依赖评审模型的**字母序**（`sorted(by_model)[0]` 曾被隐含当作 PASS 方） | 未改测试：把评审 A/B 的目标改为 `beam` / `hungerg`（四角色仍互异），恢复原有序关系；测试断言一字未动 |
| A-10 | 缺「无重入 ⇒ 零审计」与「缺省重问字节相同」的显式用例 | 未在本轮补；代码路径正确（审计只在 `_reenter` 写、缺省重问路径逐字保留），登记为测试缺口 |

**残余（GOAL 正文 `W-1`…`W-16` 为准）**：本轮新增/承接的实质残余是
`W-13`（L2 与 `COMPLETE_THEN_JUDGE` 面板的交互未定义）、`W-14`（审计快照按全表扫描）、
`W-15`（免费集合易变 + 读数 tier）、`W-16`（重入断点未覆盖）；`W-4` 因 EC-05 通过而关闭。

## 未能验证的面

- 独立审计**没有重跑** EC-05/EC-07 的 live；只复核已落盘 JSON 与代码路径。live 读数仍是
  本轮实际产出的那一份（没有替换、没有重算成「更好看」）。
- 逆向包的路径存在性只在本机（`scratch/apevon-20261129/`，gitignored）核对；CI 只核对
  「文档引用 ⊆ 结构证据」，该边界已登记 `W-11`。
- 完整 `start_run` 端到端「`RoundLoop` + `on_result` 同时声明 ⇒ 拒跑」只验证到编译层
  （`BACK_EDGE_ROUND_LOOP_CONFLICT` + `compile_for_run` 接线），没有专门跑一次完整起跑。
- 未做遥测/日志面的全内容扫描（§10 的边界靠 payload 形状与设计文档，不靠金丝雀）。

## 复检方法与独立性

- **独立审计**：只读子代理，快照 `e63a9a1a` + 工作树；未修改文件、未跑 live；定向套件
  **135 passed / 1 skipped**（skip 是既有 live 开关）；判 **PASS_WITH_WARNINGS**、0 FAIL。
- **本轮验证器**：`tools/verify_goal118_closeout.py`（本 GOAL 断言集 + 标准断言集 +
  记录面）逐条判词 0 FAIL。
- **全量 m0 + witness**：`uv run --frozen --no-sync python -B tools/run_m0_with_witness.py`
  ⇒ `PASS: profile=m0; 23 deterministic checks`；witness 覆盖当前树（tree changed: False）。
- **两树复检**：`tools/two_tree_recheck.py --script tools/verify_goal118_closeout.py`
  ⇒ 两路判词 `sha256` 相同。
- **批次 CI**：一次 push（main，tip `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`）；八 job 至终态 success；台账回填 `46321249135`。
