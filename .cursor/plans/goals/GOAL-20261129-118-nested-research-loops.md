---
id: GOAL-20261129-118
slug: nested-research-loops
title: 嵌套回路——一个 run 内的「评估 → 改 → 再评」，三层预算同账且回边可观测
status: ACHIEVED
created_at: 2026-11-29
updated_at: 2026-11-30
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261129-118-nested-loops.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 86（GOAL 号 118）。用户 2026-11-29 四项拍板：
    ① **三层固定回路**（L3 program 推进 / **L2 run 内评改重跑** / L1 任务重试），
    **不引入树搜索**；
    ② **协议/合约声明式落地**（深零 migration：**不新增域实体、不改 Canonical State 表结构**；
    只在协议/合约上加**带缺省值的可选声明字段**，旧文档解码后行为逐字不变）；
    ③ 成功 = **结构成立 + 同源真实读数**，**不预设分数提升**（低了如实记，不调阈值）；
    ④ **ApevonScience 逆向包允许引用片段**（但只解到 gitignored 的 `scratch/`、
    **不执行其中任何脚本**、引用逐条标源、**不复制可执行代码**）。
    沿用用户 2026-10-29 全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，
    push 与 CI 只在收口时做**一次**批次并**回填 run id**（上轮 `P3` 不得重演）。
    push-to-main-for-CI：只推 main、不 force、不重写历史、不推旁支。
  prior_goal: GOAL-20261125-117
  design_doc: docs/architecture/NESTED_LOOPS.md
  reverse_pack: .cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md（只记结构，不放入原文）
objective: >-
  给系统补上缺失的中间回路：让一个 run 在**验收判负之后**能拿判词回去改一次再评，
  把「三层预算（L1 任务重试 / L2 迭代 / L3 跨 run）」记进同一本账，并把「这是第几次」
  做成可观测事实；同时用 `W-12`（引用闭合失败）作为第一个真实受益场景。
exit_criteria:
  - id: EC-01
    criterion: >-
      **回边声明进编译期**：协议 YAML 支持 `on_result: {when, goto, max_iterations}`；
      `when` 只接受闭集（`gate_rejected` / `audit_incomplete` / `review_unavailable`），
      且一次失败只命中一条；`max_iterations >= 1`；编译产物带 `worst_case_phases` 并进语义摘要；
      **五类非法逐一点名拒绝**：未知目标 / 非上游目标 / 缺或非法的 `max_iterations` /
      最坏相数超 `MAX_PHASES`（64）/ 与装配面 `RoundLoop` 共存。
      既有 `RoundLoop` 是**前向重复**（`converged_no_new_ids`，覆盖全部相、不可嵌套），
      本轮不把它改成回边，也不让两套回路同时驱动一次 run。
    verify: >-
      `tests/contracts/` 新增编译期判据：合法回边编译零 finding 且 `worst_case_phases`
      与手算一致；五类非法各一条反证臂，按压后恰红并点名；`RoundLoop` 的既有判据全绿
      （行为逐字不变）。
    status: PASS
  - id: EC-02
    criterion: >-
      **`iteration_audit` 制品**：每次 L2 迭代产出 `iteration_audit`（JSON 落 canonical）：
      `phase_id` / `iteration` / `trigger` / `verdict_id` / `verdict_text`（逐字原文）/
      `changes`（本轮改动的段落与引用）/ `basis`。
      **判的是「改动可复核」，不是「改对了」**。
    verify: >-
      一次真实 L2 迭代后制品在场且可从读面取回；`changes` 与两次制品的内容差异对得上；
      反证：摘掉制品 ⇒ 判据红；把 `changes` 恒置空 ⇒ 红。
    status: PASS
  - id: EC-03
    criterion: >-
      **回边可观测**：`phase.started` / `phase.completed` 载荷增加 `iteration`（从 1 开始），
      **不新造事件名**；读面能把「同一相进入 3 次」与「3 个不同相」区分开。
    verify: >-
      定向判据：同一 `phase_id` 回边一次 ⇒ 两条 `phase.started`，`iteration` 分别为 1 / 2；
      反证：把 `iteration` 写成常量 ⇒ 判据红。
    status: PASS
  - id: EC-04
    criterion: >-
      **三层预算同一本账**：一次 run 的读面能同时读到 L1（任务 `max_attempts`）/
      L2（相 `max_iterations`）/ L3（程序 `max_runs`）**三层上限与消耗**；消耗从既有事实
      聚合（L1 = usage 的 `attempt`；L2 = `phase.started` 的 `iteration`；L3 = 程序 run 序号），
      **不新增 `ResourceType`、不改 `BudgetLedger` 端口**；任一层超限时停止理由逐层点名，
      且与「无进展」「人工闸门」「判负终止」不混用。
    verify: >-
      读面判据断言三层字段在场且消耗等于实际发生次数；
      反证：新增 `ResourceType` 成员 ⇒ 红；新开计数器类 ⇒ 红；
      把 L2 消耗记到 L1 ⇒ 红。
    status: PASS
  - id: EC-05
    criterion: >-
      **GOAL-117 `W-12` 的结构性解法**：在同一 `retmax=20` 下，手稿的引用闭合失败**走 L2 回边**
      （`report` 相以 `VALIDATION_FAILURE` 终态结束且失败正文逐字非空 ⇒ `when: gate_rejected`
      ⇒ `goto: manuscript` ⇒ 重写并补齐未引条目，或按回边声明删减参考表），run 到 `report` 成功；
      **不得放宽汇编器的两向闭合判据**。
    verify: >-
      一次真实 run：`failed_phase` 不再是 `report`，且 `iteration_audit` 里 `trigger`
      为 `gate_rejected`、`verdict_text` 逐字含未被引用的编号；
      反证：去掉回边 ⇒ 复现原 `FAILED`；把闭合判据改松 ⇒ 判据红。
    status: PASS
  - id: EC-06
    criterion: >-
      **L1 重问有界且枚举**：重问次数由**合约声明**给出（`reask.max_retries >= 2`；
      缺省 `1` 逐字保持既有行为）；重问时**一次列出该契约的全部形状违约**（修 GOAL-117 的 `W-9`，
      不再只说首个）；超限停止理由是「重试耗尽」而非「无进展」。
    verify: >-
      定向判据：第一版同时缺两块 ⇒ 重问文本同时点名两块；
      反证：重问仍只说首个违约 ⇒ 红；声明 `max_retries: 3` 却允许第 4 次重问 ⇒ 红；
      缺省合约行为逐字不变（旧快照字节相同）。
    status: PASS
  - id: EC-07
    criterion: >-
      **同源完成率读数**：在**当前默认**（`retmax=20`）下跑**同一 3 方向 × 5 次**；
      `arrival_rate` 与 GOAL-117 的 `rerun2` **同口径**、分母固定 15；
      **不预设提升**，低于或高于都如实记。
    verify: >-
      证据 JSON `.cursor/plans/goals/evidence/GOAL-20261129-118-completion.json`：
      `runs` 长度 == 15、`arrival_rate` 由文件现算；
      反证：换任务 / 改分母 / 改 `reached_report` 口径 ⇒ 红。
    status: PASS
  - id: EC-08
    criterion: >-
      **竞品回路对照**：`docs/research/nested-loop-landscape-2026-11-29.md`，
      至少四个对象（Apevon 逆向包 / Sakana AI Scientist v2 / Anthropic 模式语汇 / 本仓），
      逐条对照「回路层数 / 回边依据 / 预算 / 停止语义 / 可观测」，每条带来源路径或 URL。
      **引用片段逐条标源，不复制可执行代码**。
    verify: >-
      定向判据：四对象小节齐全；Apevon 一节的每条结构声明都能在逆向包的实际文件路径里
      被指认（按路径核对）；引用块标注来源路径。
    status: PASS
  - id: EC-09
    criterion: >-
      **收口**：记录定稿 → 全量 m0 + witness → **一次**批次 push → 该批 tip 的
      CI 八 job 至终态并**回填台账 run id** → 两树 `sha256` 相同 →
      `tools/verify_goal118_closeout.py` 0 FAIL。
      **同轮清上一轮仍然成立的记录债**：`P1`（本轮 EC-07 补 `retmax=20` 读数）、
      `P3`（台账必须有 run id）、`P4` 的剩余项（`W-8` 残余与 `d4b75b10` 矛盾；
      `GOAL-116` 台账写「未推送」而 `2022ba42` / `9d514178` 的 CI 已绿）。
      注：`P4` 里的「进展表超 3 行」在 2026-11-28 已按归档惯例收回 3 行，不再欠。
    verify: >-
      `uv run ... python -B tools/run_m0_with_witness.py` ⇒
      `PASS: profile=m0; 23 deterministic checks`；`verify_goal118_closeout.py` 0 FAIL；
      两树复检两路同 `sha256`；台账每行含 `actions/runs/<id>`。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git push --force / 重写历史 / 推非 main 分支触发 CI
    - 伪造或夸大验证证据（未实跑不得记 PASS）
    - git add -A（并发工作树；只加显式路径）
    - 把两向闭合判据改松（`W-12` 只能靠回边解决）
    - 把 L2 回边写成无限循环（无 `max_iterations` 一律拒绝）
    - 把既有 `RoundLoop` 改成回边形态；或让 `RoundLoop` 与 `on_result` 同时驱动一次 run
    - 新增 `ResourceType` 成员或改 `BudgetLedger` 端口（三层消耗只做聚合）
    - 改 `REVIEW_SCORE ≥ 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项
    - 把逆向包的正文或代码复制进仓库；或执行其中任何脚本
    - 宣称「更聪明」而不给同源读数
escalation_triggers:
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
  - 最坏相数在任何合法回边下都超 `MAX_PHASES`（说明该层设计不成立）
  - 真实 run 里回边逸出预算且无法归因
child_plans:
  - .cursor/plans/tasks/PLAN-20261129-123-nested-research-loops.md
memory_entries: []
---

# GOAL-20261129-118 — 嵌套回路

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。设计见 `docs/architecture/NESTED_LOOPS.md`。

**建档依据（GOAL-117 的三条实测）**

| 现象 | 根因 |
| --- | --- |
| GOAL-117 的 `W-12`：`retmax=20` ⇒ 参考表 19 条、正文引 12 条 ⇒ 汇编拒绝 ⇒ run `FAILED` | 没有「拿判负理由改一次再评」的回路 |
| GOAL-117 的 `W-9`：重问只说首个违约 ⇒ 第二次违约又被拒 | 重问无次数声明、不枚举全部形状要求 |
| `6/15` 那次：完成率 14/15 是 `retmax=3` 的读数 | 改一个默认值就回退 ⇒ 缺自修正层 |
| 既有 `RoundLoop` 只做**前向重复**（`converged_no_new_ids`；覆盖全部相、不可嵌套、产品零接线） | 它不消费「判负理由」，回边是另一条轴 |

**如实登记（不得读成已完成）**：

- **「变聪明」不保证体现在分数上**：三层回路能减少「一次判负就死」，但不保证 RCB 分数上升。
  EC-07 只要求**同源读数**，不要求提升。
- **L2 不是反思**：它只做「拿判词回去改」这一件可判的事，不做开放式自我批评。
- **回边必须有界**：编译期就要算最坏相数；超出 `MAX_PHASES` 一律拒绝。
- **逆向包是第三方的**：只解到 `scratch/`（gitignored）、**不执行其中脚本**、
  引用标源、不复制代码；对照文档只写机制归纳。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界**：只改 `.cursor/` 的 record-only 提交不进台账义务；
记账提交主题**不带** `goal118`。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门（触及时加快照门）；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次；推送只在 GOAL 收口时做**一次**，
且**台账必须回填 run id**。

## 单 cycle SOP

① derive：从剩余 EC + 上一轮「剩余差距」圈定最小可独立验收主题 → 写子 PLAN →
② 执行（每 WP 独立 commit，**只加显式路径**）→ ③ **本地验证（cycle 门，分钟级）**：
定向套件 + `ruff check` / `ruff format --check` / `mypy` + 规模门（50 行/450 行）
+ 触及时的快照门 → ④ 本地 commit（**不 push**）→
⑤ 本地收口：回写 EC 状态 / 迭代日志 / `child_plans` / `latest_recheck` / 状态历史 →
⑥ 未达终态则回到 ①（cycle+1）；**GOAL 收口时**才做**一次**批次：
记录定稿 → 全量 m0 + witness → `git pull --ff-only` → `git push origin main`
（只推 main）→ 轮询该批 tip 的 run 至终态 → **回填 run id** →
⑦ CI 纠错：修复落本地 commit，与后续提交合成**同一批次**再推。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑 `tools/run_m0_with_witness.py`
→ 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；**不改产品迁就判据** |
| (ii) 环境资源型（超时 / flake / RSS 阈值） | `rerun-failed-jobs`；**绝不动阈值** |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal118` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：九条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + 两树 `sha256` 相同 +
  **收口批次 push 的 tip run 八 job 至终态且台账有 run id** + 本文件收口。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`；
  或 EC-05 去掉回边仍复现同一失败（说明回边没咬住）。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 树搜索 / 多分支探索 | 需新状态（分支表）与新预算模型 |
| 2 | 把 L2 扩成开放式反思/自我批评 | 不可判，会退化成叙事 |
| 3 | 提高 RCB 分数阈值作为成功判据 | 容易变成调参；本轮只取同源读数 |
| 4 | 引用支持判定（NLI） | 需人工标注与阈值拍板 |
| 5 | 长时程 / 中途 steering | 重写编排语义 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `37be1a63` `144136dc`；其余见「CI 台账」 | 治理 `validate.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…09 全 PENDING | cycle 1 = 逆向包结构 + EC-08 素材 |
| 1 | PLAN-20261129-123（WP-A、WP-I） | `2dd22c4f` `76d0dd61` `3219416b` | `pytest tests/tooling/test_goal118_loop_landscape_sources.py -q` ⇒ 6 passed；`ruff check` / `ruff format --check` / `mypy` 均绿；Apevon 小节引用的 16 条包内路径在本机解压包内 16/16 存在 | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-08 PASS**；EC-01…07、EC-09 仍 PENDING | cycle 2 = WP-B 编译期回边（EC-01 地基） |
| 2 | PLAN-20261129-123（WP-B） | `ce76416f` `7379e717` | `pytest tests/contracts/test_protocol_back_edges.py -q` ⇒ 11 passed（五类拒绝各一条反证臂 + 最坏相数手算 + digest）；`pytest tests/contracts tests/application/run_orchestration -q` ⇒ 1127 passed / 72 skipped；ruff / format / mypy / 规模门全绿 | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-01 PASS**；EC-02…07、EC-09 仍 PENDING | cycle 3 = WP-C 回边执行 + `iteration_audit`（EC-02） |
| 3 | PLAN-20261129-123（WP-C、WP-D） | `04aa2277` `82278f07` `712ce906` | `pytest tests/application/run_orchestration/test_back_edge_execution.py -q` ⇒ 7 passed；`pytest tests/api/test_run_detail_phases.py tests/api/test_artifacts_api.py -q` ⇒ 44 passed；`pytest tests/application tests/api -q` ⇒ 2612 passed / 5 skipped；`tsc --noEmit` 绿；ruff / format / mypy / 规模门全绿 | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-02 + EC-03 PASS**；EC-04…07、EC-09 仍 PENDING；`W-12` 两个触发值暂无生产者 | cycle 4 = WP-E 三层同账读面（EC-04） |
| 4 | PLAN-20261129-123（WP-E） | `246f372a` `ae59e401` | `pytest tests/api/test_run_loop_budget.py -q` ⇒ 8 passed（三层各自事实 + L1/L2 互换判红 + `ResourceType`/端口逐字 + 零计数器类）；`pytest tests/api -q` ⇒ 2288 passed / 4 skipped；`tsc --noEmit` 绿；ruff / format / mypy / 规模门全绿 | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-04 PASS**；EC-05…07、EC-09 仍 PENDING | cycle 5 = WP-F L1 重问有界且枚举（EC-06） |
| 5 | PLAN-20261129-123（WP-F） | `763ef2e8` `b8c4b114` | `pytest tests/application/run_orchestration/test_reask_bounded_and_enumerated.py -q` ⇒ 8 passed（全部违约一次点名 / 声明 2 恰两问、声明 3 恰三问 / 缺省恰一问且原样返回 / 出厂唯一声明者）；`pytest tests/application/run_orchestration tests/contracts -q` ⇒ 2645 passed / 72 skipped；ruff / format / mypy / 规模门 / `validate_bundle` 全绿 | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-06 PASS**；EC-05、EC-07、EC-09 仍 PENDING | cycle 6 = WP-G `W-12` 真跑（EC-05） |
| 6 | PLAN-20261129-123（WP-G） | `dd4dbb1a` `d6247f3d` `1a24e477` `8f826f58` `a9758e53` `8dd1d3ca` `af7ce9df` `71262799` `51a43be0` `6c65a966` `c6233d83` | 真跑前向（attempt 12）`SUCCEEDED`：`report` 首判负 `reference [13..19] is never cited` ⇒ 回边 ⇒ 第二版闭合 ⇒ SUCCEEDED；`iteration_audit:report:2` trigger=`gate_rejected`、判词逐字、changes 非空；反向（草稿去掉 `on_result`）`FAILED`，失败相 `report`、无审计。定向套件：`tests/application/run_orchestration` 等 2000+ passed；ruff / format / mypy / 规模门全绿 | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-05 PASS**；EC-07、EC-09 仍 PENDING；真跑抓到并修复三处真实缺陷（终态任务复用 / 多版制品裁决 / 装配登记冲突）+ 检索窗口与模型层级适配 | cycle 7 = WP-H 同源 15 次读数（EC-07） |
| 7 | PLAN-20261129-123（WP-H） | `ab3aa6aa` `b5e81168` | `pytest scratch` 不适用；读数脚本 `scratch/goal118_completion_15.py`（独立库、`retmax=20`、`declared_order` 写死、分母 15）⇒ **4/15 = 0.266667**；失败 11 次：`report` 10（8 次「reference … is never cited」+ 1 次「shares no content word」+ 1 次 `reask retries exhausted`）、`manuscript` 1（`reask retries exhausted`，缺 `manuscript_narrative`）—— 逐字判词在 `failure_events`；读数由 `scratch/fix_completion_reached.py` 按 `state + report_length` 重算（采集脚本 v1 把「报告制品在场」误当 reached，已修）；`verify_goal118_closeout.py` 的 EC-07 断言全 PASS | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-07 PASS**（读数 4/15，不预设提升；较 GOAL-117 `rerun2` 的 14/15 是**不同 retmax**，不可直接比）；EC-09 收口中 | cycle 8 = 收口（RECHECK + m0/witness + 批次 push + CI + 台账） |
| 8 | PLAN-20261129-123（收口） | `7e24cb33` `83cdd706` `e63a9a1a` `c970332b` `fb576c1f` `ad29ecbc` `07a8e913` `55918e36` `223ad87f` `2cea2cb2` `b4e21066` `8138e6c6`；批次 tip `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb` | 全量 m0 + witness：`PASS: profile=m0; 23 deterministic checks`（tree changed: False）；`verify_goal118_closeout.py` 78 PASS / 0 FAIL；两树判词 sha256 相同；批次 CI `46321249135` 八 job 终态 success | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | **EC-09 PASS** ⇒ 九条 EC 全 PASS | 无（GOAL 收口） |

## 状态历史

- 2026-11-29：建档（序 86）。四项拍板写进 `authorization.ref`（三层固定回路 /
  协议声明式 / 结构+真实读数 / 允许引用逆向片段）；设计文档
  `docs/architecture/NESTED_LOOPS.md` 同轮落树。
- 2026-11-29（cycle 1）：EC-08 PASS。逆向包只解到 `scratch/apevon-20261129/`
  （gitignored，未执行包内脚本），结构事实落
  `.cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md`；
  对照文档 `docs/research/nested-loop-landscape-2026-11-29.md`（四对象 × 五维）
  与定向判据 `tests/tooling/test_goal118_loop_landscape_sources.py` 同轮落树。
- 2026-11-29（cycle 2）：EC-01 PASS。`ProtocolPhase.on_result` + schema `$defs.phaseBackEdge`；
  编译期五类拒绝（未知目标 / 非上游 / 缺或非正 `max_iterations` / 最坏相数超
  `MAX_PROTOCOL_PHASES` / 与装配面 `RoundLoop` 共存）；`worst_case_phases` 进
  `CompiledRunPlan` 与语义摘要；起跑链把 `deps.round_loops` 带进编译守卫。
- 2026-11-29（cycle 3）：EC-02 + EC-03 PASS。`failure_step` 在 `deps.fail` 之前查回边
  （容忍 → 可回边 → 既有失败三分叉）；重入 goto 相及其下游（有界，按相计数）；
  `iteration_audit` + 改动前快照使 `changes` 可由两版制品独立重算；
  `phase.started/completed` 带 `iteration`，`RunDetailDto.phases[].iterations` 同轮同步
  （OpenAPI 快照 + `types.ts` + e2e 夹具）。
- 2026-11-29（cycle 4）：EC-04 PASS。`RunDetailDto.loop_budget` 三层各一行
  `{layer, limit, consumed, source, stop_reason}`（仅详情路径；读不到 ⇒ `None` 并点名来源）；
  L1 = 合约 `max_attempts` / usage `attempt`，L2 = `max_iterations` 之和 / `iteration`−1，
  L3 = 程序 `max_runs` / run 序号；`ResourceType` 成员与 `BudgetLedger` 端口签名逐字钉住；
  本面零新类、零新计数器。
- 2026-11-29（cycle 5）：EC-06 PASS。`TaskContract.reask`（缺省 `None` ⇒ 既有一次重问
  逐字不变）；声明的上限按「重问次数」计，每次一次列出**全部**违约；用尽后以
  `reask retries exhausted (max_retries=n)` 判失败（与「无进展」分开）。出厂只有
  `research_manuscript` 声明 `max_retries: 2`（目录当前 43 份合约，其余 42 份无声明）。
- 2026-11-30（cycle 6）：EC-05 PASS（真跑）。前向 attempt 12：`retmax=20`、`report` 首判负
  （引用闭合，未引 `[13..19]`）⇒ `gate_rejected` 回边 ⇒ 第二版双闭合 ⇒ `SUCCEEDED`；
  反向：草稿修订去掉 `on_result` ⇒ 首判负即终态 `FAILED`（无审计）。真跑抓到并修复三处产品
  缺陷（终态任务复用 / 多版制品谱系 / 装配登记冲突）与两处结构适配（重入窗口加宽 / 模型层级）。
- 2026-11-30（cycle 7）：EC-07 PASS（同源读数）。15 次（3 方向 × 5、独立 SQLite、`retmax=20`、
  分母固定 15）⇒ **4/15 = 0.266667**；失败 11 次 = `report` 10（8 引用闭合 + 1 引用不相关 +
  1 重问耗尽）+ `manuscript` 1（重问耗尽）。不预设提升（与 GOAL-117 的 `retmax=3` 读数不可比）。
- 2026-11-30（收口准备）：EC-01…08 全 PASS、EC-09 收口中。收口前修三处**跨轮失配**（均为
  「代码/配置演进、判据语义不变」）：① `goal038` / `goal087` 的资产标记随 `phase_runner`
  模块拆分改指 `phase_deps` / `phase_failures`；② `goal108` 的零价集合由 `longcat` 更新为
  `hungerg`（2026-11-30 实查），并因 `beam-free` 恢复可用把评审 B 从 `iceman` 改到 `beam`
  —— 恢复「创新点作者独立于两位评审」这条未放宽的不变量（最终 A=beam / B=hungerg）；
  ③ 收口验证器的阶梯行从「复检」
  改指「迭代」域（初版按上一轮形状误指）。另修正 EC-07 evidence 的 `model_tier`
  （采集脚本抄了旧名单；按运行时配置改正并登记 `role_bindings_at_run_time`）。
- 2026-11-30（收口审计后）：独立只读审计判 **PASS_WITH_WARNINGS、0 FAIL**；按发现修
  `A-2`（L2 聚合由 `max` 改为**求和** —— 两相各重入一次曾被读成一次，违反「消耗等于
  实际发生次数」；新增两相回边判据）、`A-6`（MAINLINE 旧失败分类与「五类拒绝」枚举）、
  `A-7`（合约注释 33→42）；`A-1`（EC-07 evidence 的 `loop_budget` 是修复前读数）加
  `loop_budget_readings_note`；`A-3`（反向臂同相不同签名）原样登记；`A-8`（前版快照的
  §10 边界）写进设计文档。

- 2026-11-30（收口）：**ACHIEVED**。九条 EC 全 PASS；全量 m0 + witness
  `PASS: profile=m0; 23 deterministic checks`（witness 覆盖当前树）；一次批次 push
  （tip `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`）的 CI run `46321249135` 八 job 终态 success；两树复检两路判词
  `sha256` 相同；`verify_goal118_closeout.py` 78 PASS / 0 FAIL。独立复检
  `RECHECK-20261129-118-nested-loops.md` 为 PASS_WITH_WARNINGS。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接）采集器仍是判据侧驱动，产品面没有「从 run 库自动汇总」的命令。
- `W-2`（承接）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-3`（承接）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-4`（承接 GOAL-117 的 `W-12`）**`retmax=20` 与两向闭合相互挤压** —— 本轮的 EC-05 是它的
  结构性解法。**2026-11-30：EC-05 已过（前向真跑 + 反向失败）⇒ 本条关闭**：`retmax=20` 的
  闭合失败由回边解决，两向闭合判据一字未改。
- `W-5`（承接 GOAL-117 的 `W-13`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-6`（承接 GOAL-117 的 `W-10`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-7`（承接 GOAL-117 的 `W-11`）取证件把 judge 拒绝读成 0 分。
- `W-8`（**本轮实测**）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期**零消费**（`round_loop.py:4-7` 自陈）⇒ 任何声称「协议已有迭代上限」的
  文档都是错的。本轮不改它（L2 用相级 `max_iterations`），但**不得**把它算作已有预算。
- `W-9`（**本轮实测**）`RoundLoop` 在产品组合根**零接线**（只有测试构造），
  且 `validate_loops` 要求覆盖全部相 ⇒ 它既没被用过，也无法与 L2 嵌套。
- `W-10`（**本轮实测**）`GOAL-20261125-117` 停在阻塞态且 `latest_recheck` 是
  `RECHECK-20261126-117-cycle1-blocked.md`（不通过）⇒ 无收口进展记录行，
  其 `verify_goal117_closeout.py` 也不含 `progress-records-this-goal` 断言。
  本轮不补造那一行（会需要一条不存在的通过复检），在下一轮 charter 里点名。
- `W-11`（**本轮实测**）逆向包的「路径存在性」只能在解压包在场的机器上核对
  （包在 gitignored 的 `scratch/`）；`tests/tooling/test_goal118_loop_landscape_sources.py`
  在 CI 里只核对「文档引用的路径 ⊆ 结构证据文件」。本轮本地已实测 16/16 存在，
  但该面**没有** CI 判据自动覆盖。

- `W-12`（**本轮实测**）`on_result.when` 的闭集里，`audit_incomplete` 与
  `review_unavailable` 已在 schema / Domain / 分类器里，但**没有生产者**给它们盖章
  （审计只按制品存在性判过；评审面板没有「设施不可用」这条既有事实）。
  本轮只接线 `gate_rejected`；另两值在执行面接通前永不命中。

- 2026-11-30（cycle 6）：EC-05 PASS（真跑）。前向 attempt 12：`retmax=20`、
  `report` 首判负（引用闭合，未引 `[13..19]`）⇒ `gate_rejected` 回边 ⇒ 第二版双闭合 ⇒
  `SUCCEEDED`；反向：草稿修订去掉 `on_result` ⇒ 首判负即终态 `FAILED`（无审计）。
  真跑抓到并修复三处**产品缺陷**：① 重入复用已终态 task id（引擎拒租约）→ 新 task id/
  幂等键；② 多版同名制品无谱系（报告判「无法裁决」）→ `supersedes` 链 + 取尖端；
  ③ 装配产物同源换 digest 登记冲突 → 版本化 Source/Evidence/Claim。另两处结构性适配：
  首跑上下文仍 12 条、**重入后缀**扩到全部检索条目（判词点名的条目首跑看不到）；
  上游免费模型集合变更（`beam-free` 区域 403 / `longcat-2.5-free` 弃用）经用户 2026-11-29
  拍板改落到 `hungerg-free` / `iceman-contributor-free`。

- 2026-11-30（cycle 7）：EC-07 PASS（同源读数）。15 次（3 方向 × 5、独立 SQLite、`retmax=20`、
  分母固定 15）⇒ **4/15 = 0.266667**。失败形态如实分类（按 `failure_events` 逐字）：
  `report` 10 次 = 8 次引用闭合（`reference [...] is never cited in the body`）+ 1 次引用
  不相关（`shares no content word with the manuscript body`）+ 1 次重问耗尽；`manuscript`
  1 次重问耗尽（缺 `manuscript_narrative`）；`state` 统计 4 SUCCEEDED / 11 FAILED。
  **不预设提升**：该读数与 GOAL-117 `rerun2`（`retmax=3` 的 14/15）不是同一配置，
  不得并列比较。
- `W-13`（**本轮实测**）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义：
  `_run_group_task` 在 `step.rejected` 时先停组，早于组末 `panel_rejection` —— 若某协议在
  评审相声明 `on_result`，第一位判负者会先触发回边、第二位评审者不执行。本轮协议未这样
  声明（`report` 才声明），但执行面没有守卫阻止这种组合。
- `W-14`（**本轮实测**）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描后按
  `run:<id>` 过滤；单 run 库/本机读数足够，规模化（大库）未优化。
- `W-15`（**本轮实测**）免费集合是**易变面**：2026-11-29 `longcat-2.5-free` 弃用（410）、
  `beam-free` 本区域 403 ⇒ 用户拍板把层级重映射到 `hungerg-free` / `iceman-contributor-free`；
  **2026-11-30 复测** `beam-free` 带 `x-opencode-session` 返回 200 且 `tool_calls` 正常
  （403 不复现）⇒ 零价四模型当前都可用。为恢复「创新点作者独立于写作组与两位评审」这条
  **未放宽**的不变量，最终层级 = 写作组 `hy4` / 评审 A `beam` / 评审 B `hungerg` /
  创新点评审 `beam`（与 A 同目标，既有放宽）/ 创新点作者 `iceman`（PRD §5.1 的非 ZDR 事实）。
  EC-07 的 15 次读数**运行时的**层级是「评审 A=hungerg、评审 B=iceman」（见 evidence 的
  `role_bindings_at_run_time`），读数之后评审 B 改为 beam ⇒ **读数必须连同 tier 读**，
  且该换模发生在读数之后、不改读数本身。`hungerg-free` 仍是「限时免费」。
- `W-16`（**本轮实测**）L2 重入的**断点**未覆盖：重入任务在进程内以新 id/幂等键生成，
  run 重建路径按 fresh specs 解析（旧键）⇒ 若在重入执行中进程崩溃，续跑无法接回重入后缀
  （durable 只有旧任务）。本轮真跑未命中该形态。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做（本轮明确不做）。
- `U-2` L2 的「改动质量」不判：`iteration_audit` 只判改动可复核。
- `U-3` 竞品对照只到机制层，不含实现细节与性能对比。

### 声称边界

- `R-1` **不宣称「更聪明」**：只给同源读数（分母固定 15）。
- `R-2` **不宣称评审质量提升**：`NOT_JUDGED` 五项逐字不动。
- `R-3` **不宣称项目安全**（`R-M1` 未收口）。
- `R-4` 逆向包内容为第三方材料的**结构归纳**，不代表其真实实现或文档承诺。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `37be1a63` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 建档提交：GOAL + 子 PLAN + `NESTED_LOOPS.md` + `docs/INDEX.md`（触 `docs/` ⇒ 非 record-only，必须进台账） |
| `2dd22c4f` | —（record-only：只改 `.cursor/`，不欠台账） | — | WP-A 逆向包结构证据 |
| `76d0dd61` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | WP-I 对照文档 + EC-08 判据 + `docs/INDEX.md` |
| `ce76416f` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | WP-B 编译期回边（Domain + schema + loader + 编译器 + 起跑链） |
| `04aa2277` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | WP-C + WP-D 回边执行 / `iteration_audit` / `iteration` 事件与读面 |
| `246f372a` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | WP-E 三层预算同账读面（DTO + 读面 + OpenAPI/types/e2e） |
| `763ef2e8` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | WP-F 有界且枚举的 L1 重问（Domain + schema + loader + session_run + 出厂声明） |
| `dd4dbb1a` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | WP-G 判词进重入提示词 |
| `d6247f3d` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 免费模型层级适配（用户拍板） |
| `1a24e477` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 重入新任务身份 + 制品谱系 |
| `8f826f58` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 装配产物版本化登记 |
| `8dd1d3ca` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 检索上下文条数上限（首跑修复的第一版） |
| `af7ce9df` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 重入窗口加宽（默认 12 不变） |
| `71262799` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 整个重入后缀加宽（revision 同源） |
| `51a43be0` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 判据函数规模门修复 |
| `6c65a966` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 设计文档：证据窗口与制品谱系 |
| `ab3aa6aa` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | EC-04 读面如实性：成功 run 不报 budget_exhausted |
| `7e24cb33` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 免费层级如实性 + 创新点作者独立性修复（配置 + 三份跨轮资产） |
| `83cdd706` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 收口验证器/断言集注册 + 跨轮资产随模块拆分 |
| `e63a9a1a` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 设计文档状态改为已实现 |
| `c970332b` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | L2 聚合改为各相求和（独立审计 A-2 的真缺陷） |
| `fb576c1f` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 迭代快照的 §10 边界 + 合约注释计数修正 |
| `ad29ecbc` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 验证器清单随注册后仍在 450 行规模门内（topic 形状修整，零断言变化） |
| `55918e36` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | `PhaseStep` 显式再导出 + 评审层级最终落定（A=beam / B=hungerg） |
| `223ad87f` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | web e2e 夹具的 loop_budget 行换行（prettier，零语义变化） |
| `b4e21066` | [46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)（covered_by: `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb`） | **八 job 全 `success`** | 再导出 import 的 ruff 顺序（纯 lint） |

**2026-11-30 取证（GOAL-119 EC-01）**：批 tip `0616bf4cf4f73bbd73872e90c2cfb6b8a1aa86cb` 的
[M0 46321249135](https://github.com/Eswink/research-system-new/actions/runs/46321249135)
`status=completed` / `conclusion=success`（八 job 逐项 success：
`console-frontend`、`collector-quality`、`container-quality`、`eval-gate`、
`observability-overhead-{ubuntu,windows}-latest`、`quality-{ubuntu,windows}-latest`）与
[Push 46321248188](https://github.com/Eswink/research-system-new/actions/runs/46321248188)
`conclusion=success`。上表 26 个提交**全部**是该 tip 的祖先，且 GitHub 上没有任何按提交
单独触发的 run ⇒ 整批只在那一次推送里出去过，按「同一批 push 的 tip 读数」覆盖整批。
`2dd22c4f` 是 record-only（只改 `.cursor/`），不欠 run ⇒ 结论保持 `—`。

