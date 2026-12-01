---
id: GOAL-20261130-119
slug: loop-reading-integrity
title: 回路的读数可信 —— 台账不许假绿、判词可解析可复算、重试预算的效应量
status: ACHIEVED
created_at: 2026-11-30
updated_at: 2026-11-30
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261130-119-loop-reading-integrity.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 87（GOAL 号 119）。用户 2026-11-30 拍板：
    ① **A/B 用 15+15 全新跑**（两臂都用当前模型层，分母固定 15）；
    ② GOAL-118 的两个未推提交（`58531c9e`、`ee3e9cf4`）**与修复批一起推**（只推 main、一次批次）；
    ③ `hungerg-free` **已经允许**（`examples/config/llm_endpoints.yaml:39`、`models.yaml:73/107`、
    `agents.yaml:54`）⇒ 本轮**不改配置**，只把运行时 tier 冻结进两臂证据并修一条过期的 live 常量；
    ④ goal 提示词 **≤4000 字符**（已验：ZCode 的 goal objective 契约上限 = 4000 个 Unicode
    code point，`Array.from(e).length <= 4e3`，`zcode.cjs:129`；中文按 1 计数）。
    ⑤ **2026-12-01 追加拍板（臂 A 之后、臂 B 之前实测）**：上游下线 `hy4-flash-free` 与
    `hungerg-free`（均 410 `ModelDeprecated`）⇒ 严格零价集合只剩 `beam-free` /
    `iceman-contributor-free`，四个独立角色排不满。用户**解禁**
    `deepseek-v4.1-flash` 与 `muse-spark-1.3-contributor`（两者计价），接受
    **两臂全部重跑**；旧臂 A 的 `7/15` 只作「已退役 tier」的部分读数，**不得**与新 tier
    并列。零价纪律的判据同步为「零价集合 ∪ 这**两个**显式授权」。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
  prior_goal: GOAL-20261129-118
  design_doc: docs/architecture/NESTED_LOOPS.md
objective: >-
  让 GOAL-118 的回路「读数可信」：台账不许在零绿行时说全绿；每条判负判词都能解析到记录、
  并能由落盘制品重算；参考表与提示词编号同源（这才是 4/15 的真因）；然后才用 15+15 的
  同源 A/B 测出 `max_iterations` 2 vs 3 的效应量。
exit_criteria:
  - id: EC-01
    criterion: >-
      **台账不许假绿**：`charter_parse.CiSummary.verdict` 在 `green == 0` 时**不得**返回「全绿」；
      新增 `unrecorded`：run 列含 `actions/runs/<id>` 而结论为空/`—` ⇒ 点名。
      GOAL-118 的 26 行**先取证**（GitHub REST API 或用户提供）再补结论；取不到证据就写
      「未取证」并**保持非全绿**。
    verify: >-
      `tests/tooling/test_next_round_charter.py` 三条：全 `—` ⇒ 不是全绿；GOAL-091 的
      5 success + 1 无 run ⇒ 仍是全绿（既有测试不许破）；链接 + 空结论 ⇒ `unrecorded` 点名。
      反证：撤销 `green == 0` 分支 ⇒ 恰红。
    status: PASS
  - id: EC-02
    criterion: >-
      **`verdict_id` 可解析**：每个 `iteration_audit.verdict_id` 都能在 canonical 解析到记录 ——
      或写一条 `phase_rejection` 记录，或把它定义成可解析的既有 id（失败事件 / 任务）。
      **只断言字段在场不算过**。
    verify: >-
      新增判据在真 run 库上解析**全部** audit 的 `verdict_id`（零悬空）；
      反证：删掉记录 ⇒ 红；把断言改回「token 在场」⇒ 视为未过。
    status: PASS
  - id: EC-03
    criterion: >-
      **编号同源**：给模型的 numbered set == reference table 的 entries（同一份
      `references.numbered_records` 输入）。当前表取自**全部** tool evidence（约 19 条）、
      提示词只渲染 `RetrievalContextView` 的 12 条 ⇒ 首跑必然「13..19 未引」。
      修成同一份，并在迭代日志写明**动了哪一侧**（加宽提示词 / 收窄表）。
    verify: >-
      `test_numbering_matches_the_table.py`：两集合逐字相等；一次真 run 的首跑不再因
      13..19 未引而拒（若仍拒，逐字记录原因）。反证：让表多一条 ⇒ 红。
    status: PASS
  - id: EC-04
    criterion: >-
      **判词归因 + 可复算**：revision 的拒绝必须点名「修订稿」，不再报
      `narrative ... is unusable`；`iteration_audit` 指明被拒文档（`manuscript` / `revision`）。
      一次真 run 的拒绝判词能由落盘制品重算：孤儿编号集合逐字相等。
    verify: >-
      `test_revision_rejection_is_named.py` + 一次真 run 的重算取证；
      反证：改落盘手稿 ⇒ 判词跟着变；文案仍是 `narrative` ⇒ 红。
    status: PASS
  - id: EC-05
    criterion: >-
      **采集器 + 读面**：`write_iteration_audit` 经 ledger 注册（不只是 `store.put`/`mark`），
      读面按证据投影看得见；`iteration_audit_ids` 非空；采集脚本从 `scratch/` 移入 `tools/`
      并登记 `IN_SCOPE`；`failure_category` 至少认出 `VALIDATION_FAILURE`。
    verify: >-
      fixture 与一次真 run 上 `iteration_audit_ids` 非空、`failure_category` 不是
      `UNKNOWN`（对该失败签名）；反证：删审计 ⇒ 空且红；只 `store.put` ⇒ 读面红。
    status: PASS
  - id: EC-06
    criterion: >-
      **A/B 15+15**：`max_iterations` 2 vs 3，各 15 次；**同代码、同 tier、同 15 题、
      `retmax=20`、分母固定 15**；两臂证据各一份 JSON。**不预设提升**。
    verify: >-
      两份 `evidence/GOAL-20261130-119-ab-iter{2,3}.json`：`runs` 长度 15、分母 15、
      `declared_order` 与 `model_tier` 逐字相同（唯一差异是 `max_iterations`）；
      反证：换题 / 改分母 / 跨 tier ⇒ 红。
    status: PASS
  - id: EC-07
    criterion: >-
      **模型层**：`hungerg-free` 保持允许（**不改配置**）；两臂 tier 冻结进证据；
      修 `tests/e2e/test_two_models_judge_the_same_artifact_live.py:63` 的过期目标常量
      （现写 `{hungerg, iceman}`，目录已是 `{beam, hungerg}`）；免费集合与
      作者/评审独立性判据仍绿。
    verify: >-
      `tests/loaders/test_free_model_only_policy.py` +
      `tests/contracts/test_direction_to_report_v2_independence.py` 全绿；
      live 常量与目录解析一致（或改为从目录解析）。
    status: PASS
  - id: EC-08
    criterion: >-
      **记录修复**：GOAL-118 的 `W-4` 改为「部分缓解（首跑仍 12 条，EC-03 修）」；
      两条 cycle 日志移出残余节；台账结论列补；charter 读 GOAL-118 不再「全绿」。
    verify: >-
      `charter_parse.ci_summary(GOAL-118).verdict != 全绿` 且 `green > 0`（或明确写「未取证」）；
      GOAL-118 残余节只含 `W-NN`；`W-NN` 连续。
    status: PASS
  - id: EC-09
    criterion: >-
      **收口**：记录定稿 → 全量 m0 + witness → **一次**批次 push（**含** `58531c9e`、
      `ee3e9cf4` 与修复批）→ 该批 tip 的 CI 八 job 至终态、台账**结论 + run id** 都在 →
      两树 `sha256` 相同 → `verify_goal119_closeout.py` 0 FAIL。
    verify: >-
      `PASS: profile=m0; 23 deterministic checks`；台账每行有 `actions/runs/<id>` 与结论；
      两树判词同 sha256；验证器 0 FAIL。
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
    - 未独立取证就把台账结论写成 success
    - 跨 tier 比较两臂；换题 / 改分母 / 换协议
    - 为让首跑通过而放宽两向闭合判据
    - 把 EC-03 实现成「两边都取并集」却仍不一致
    - 改 `REVIEW_SCORE >= 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项
    - 新增域实体 / migration / `ResourceType` 成员 / 预算端口
    - 把 `AUTHORED_ALLOWED_BY_DEFAULT` 打开
escalation_triggers:
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
  - EC-03 的修法会改变出厂协议的语义（而不只是编号集）
  - 两臂无法在同一 tier 上跑完（免费模型下线且无等价替代）
child_plans:
  - .cursor/plans/tasks/PLAN-20261130-124-loop-reading-integrity.md
memory_entries:
  - MEM-20261201-246
---

# GOAL-20261130-119 — 回路的读数可信

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。设计背景见 `docs/architecture/NESTED_LOOPS.md`
（§12 是本轮新增的「判词与编号的同源边界」）。

**建档依据（全部为 2026-11-30 实测，不是推断）**

| 现象 | 根因（file:line） |
| --- | --- |
| 下一轮 charter 会把 GOAL-118 的 CI 读成「全绿」，而 26 行台账**零个 success** | `tools/charter_parse.py:84-90`：`verdict` 在 `green == 0` 时仍返回「全绿」；`—` 落进 `no_run`，不参与结论 |
| `iteration_audit.verdict_id` 在 run 库里**零命中** | `packages/application/run_orchestration/back_edges_runtime.py:133` 只拼字符串，**没有写者**；测试与收口验证器都只断言 token 在场 |
| 首跑必然「13..19 未引」 | `manuscript_facts.py:47-50` 的参考表取**全部** tool evidence；`retrieval_context.py:48` 的提示词默认只渲染 **12** 条。两处都调 `numbered_records`，输入集不同 |
| 判词说「narrative 不可用」，实际被拒的是**修订稿** | `revision_assembly.py:275-276` 校验 `author_responses.revised_manuscript`；`report_task.py:182-191` 的文案写成 `narrative ... is unusable`。run-05 实测：narrative 引全 19，修订稿漏 `[2,13,19]`，判词正是 `[2,13,19]` |
| 15 次里 4 次成功**全部**先经历 `report: [1,2]` | 首跑被上述编号不一致判负 ⇒ 回边掩盖了它，不是补了推理能力。`4/15` 不能当「回边的效应量」 |

**如实登记（不得读成已完成）**：

- **本轮不改回边机制**：只修「读数」与「同源」。回路本身已在 GOAL-118 落地。
- **A/B 的结论可能为「两臂无差别」**：若 EC-03 让首跑多数通过，2 vs 3 的差异会变小 —— 那是读数。
- **`hungerg-free` 已在允许集**：本轮不新增模型；只冻结 tier 并修一条过期常量。
- **台账结论必须先取证**：不许为了让 charter 变绿而回填 success。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界**：只改 `.cursor/` 的 record-only 提交不进台账义务；
记账提交主题**不带** `goal119`。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门（触及时加快照门）；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次；推送只在 GOAL 收口时做**一次**，
台账必须**结论 + run id** 都在。

## 单 cycle SOP

① derive：从剩余 EC + 上一轮「剩余差距」圈定最小可独立验收主题 → 写子 PLAN →
② 执行（每 WP 独立 commit，**只加显式路径**）→ ③ **本地验证（cycle 门，分钟级）**：
定向套件 + `ruff check` / `ruff format --check` / `mypy` + 规模门（50 行/450 行）
+ 触及时的快照门 → ④ 本地 commit（**不 push**）→
⑤ 本地收口：回写 EC 状态 / 迭代日志 / `child_plans` / `latest_recheck` / 状态历史 →
⑥ 未达终态则回到 ①（cycle+1）；**GOAL 收口时**才做**一次**批次：
记录定稿 → 全量 m0 + witness → `git pull --ff-only` → `git push origin main`
（只推 main）→ 轮询该批 tip 的 run 至终态 → **回填 run id 与结论** →
⑦ CI 纠错：修复落本地 commit，与后续提交合成**同一批次**再推。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑 `tools/run_m0_with_witness.py`
→ 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；**不改产品迁就判据** |
| (ii) 环境资源型（超时 / flake / RSS 阈值） | `rerun-failed-jobs`；**绝不动阈值** |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal119` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：九条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + 两树 `sha256` 相同 +
  **收口批次 push 的 tip run 八 job 至终态且台账有结论与 run id** + 本文件收口。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 改回边机制本身（层数 / goto 闭集） | GOAL-118 已收口；语义变更需新 ADR |
| 2 | 引入树搜索 / 多分支 | 需新状态与新预算模型 |
| 3 | 用 A/B 结果反推「提高阈值」 | 只取读数，不改判据 |
| 4 | 换掉四个零价模型中的任何一个 | 用户硬约束；tier 变更需拍板 |
| 5 | 把 revision 的校验并入 manuscript 的结构门 | 会改变「装不起来」与「写得不对」的分类 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `32f91d77` | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…09 全 PENDING | cycle 1 = WP-A 台账诚实性（EC-01） |
| 1 | PLAN-20261130-124（WP-A） | `4b51fa3d`（判据 + 用例）、`fd248a46`（record-only：GOAL-118 台账取证补结论） | `pytest tests/tooling/test_next_round_charter.py -q` ⇒ **23 passed**；两条按压各恰 1 红（删 `green == 0` 分支 ⇒ 全 `—` 用例红；删 `unrecorded` 守卫 ⇒ 有链接无结论用例红），复原后 `sha256` 相同；`ruff check` / `ruff format --check` / `mypy` 三文件全绿；`tests/tooling/test_tooling_scripts_meet_product_gates.py` ⇒ 8 passed（`charter_parse.py` 293 行 / `next_round_charter.py` 331 行 / 用例文件 444 行，均在 450 内） | —（未推送；批次收口统一推送） | — | **EC-01 PASS**；EC-02…09 仍 PENDING。取证读数：`46321249135`（M0 八 job）与 `46321248188`（Push）均 success，`head_sha=0616bf4c`；26 个台账提交全为该 tip 祖先、无按提交的独立 run ⇒ GOAL-118 读作**真全绿**（green=25 / no_run=1 / unrecorded=0）。**记录偏离**：EC-08 的 `verdict != 全绿` 子句与上述证据互斥，用户 2026-11-30 拍板按「如实全绿 + 记录偏离」收口 ⇒ 收口验证器改断言「凡带 `actions/runs` 链接的行不得留 `—`」，不伪造非绿 | cycle 2 = EC-02 `verdict_id` 可解析（WP-B） |
| 2 | PLAN-20261130-124（WP-B） | `f466a134` | `pytest tests/application/run_orchestration/test_verdict_id_resolves.py tests/application/run_orchestration/test_back_edge_execution.py -q` ⇒ **11 passed**；按压（删 `write_phase_rejection` 调用）恰 3 红、复原后 `sha256` 相同；`tests/application/run_orchestration` ⇒ 447 passed；ruff / format / mypy 绿 | —（未推送；批次收口统一推送） | — | **EC-02 机制成立**（每个 audit 的 `verdict_id` 在同一 store 解析到 `phase_rejection` 记录）；真 run 库的**零悬空**取证随诊断 run / EC-06（采集器逐 run 落 `dangling_verdict_ids`） | cycle 3 = EC-03 编号同源（WP-C） |
| 3 | PLAN-20261130-124（WP-C） | `1a64e7ca` | `pytest tests/application/deliverable/test_numbering_matches_the_table.py tests/application/test_retrieval_context_widening.py tests/application/test_citation_numbers_reach_the_prompt.py -q` ⇒ 13 passed；按压（首跑窗口退回 12）恰 2 红；`tests/application` ⇒ 1881 passed；ruff / format / mypy 绿 | —（未推送；批次收口统一推送） | — | **EC-03 机制成立**：动的是**提示词侧**（首跑与重入同窗口 `WIDE_RETRIEVAL_ITEMS`；表侧与 `numbered_records` 一字未改）；19 条夹具上提示词映射 == 表映射；12 条窗口的差集恰是 13…19。真 run 首跑取证随诊断 run | cycle 4 = EC-04 判词归因（WP-D） |
| 4 | PLAN-20261130-124（WP-D） | `8e184a3d` | `pytest tests/application/deliverable/test_revision_rejection_is_named.py tests/application/test_revision_closure.py tests/application/run_orchestration/test_back_edge_execution.py tests/application/run_orchestration/test_verdict_id_resolves.py -q` ⇒ 24 passed；按压（删 `RevisionError` 包装）恰 1 红；`tests/application tests/api` ⇒ 2666 passed / 5 skipped；ruff / format / mypy 绿 | —（未推送；批次收口统一推送） | — | **EC-04 机制成立**：修订稿被拒 ⇒ 判词点名 `revised manuscript`（无 `narrative`）、`document="revision"` 进 `iteration_audit`；孤儿编号由落盘 `author_responses` + 参考表重算且逐字相等。真 run 重算取证随诊断 run | cycle 5 = EC-05 采集器/读面 + EC-07 模型层 |
| 5 | PLAN-20261130-124（WP-E、WP-G、WP-H） | `f52ea7db`、`dff12073`、`34cf8562`（record-only：GOAL-118 记录修复） | `pytest tests/api/test_iteration_audit_is_readable.py tests/application/run_orchestration/test_back_edge_execution.py -q` ⇒ 14 passed；按压（删 ledger 登记）恰 2 红；`tests/application tests/api` ⇒ 2669 passed / 5 skipped；`tests/loaders/test_free_model_only_policy.py tests/contracts/test_direction_to_report_v2_independence.py` ⇒ 56 passed / 1 skipped；`tests/tooling/test_tooling_scripts_meet_product_gates.py` ⇒ 8 passed（新脚本 444 行 ≤450、函数 ≤50）；ruff / format / mypy 绿 | —（未推送；批次收口统一推送） | — | **EC-05 机制成立**（审计经 ledger 登记 ⇒ 读面可见；脚本已移入 `tools/goal119_completion_ab.py` 并登记 `IN_SCOPE`；`failure_category` 先认 `VALIDATION_FAILURE` 签名）；**EC-07 除「两臂 tier 冻结进证据」外完成**；**EC-08 PASS**（W-4 部分缓解、两条 cycle 日志移出残余节；台账结论按用户拍板记为真全绿）。真 run 取证随诊断 run | cycle 6 = 诊断 live run（EC-02/03/04/05 真 run 取证）→ EC-06 两臂 15+15 |
| 6 | PLAN-20261130-124（tier 处置 + 诊断） | `6ffb9a3a`、`7d469c72`、`869c0990`（record-only） | `pytest tests/loaders tests/contracts/test_direction_to_report_v2_independence.py tests/contracts/test_direction_to_report_v2_novelty.py tests/tooling/test_closeout_verifiers_run_their_own_assertions.py tests/tooling/test_tooling_scripts_meet_product_gates.py` ⇒ 64 passed / 1 skipped；`tests/application tests/api tests/contracts tests/loaders tests/domain tests/adapters tests/tooling tests/architecture` ⇒ 6886 passed / 82 skipped；新 tier 诊断 run `9265e88b…` 十二相 SUCCEEDED（2 条审计零悬空，muse 作创新点作者正常） | —（未推送；批次收口统一推送） | — | **tier 失效已处置**：上游下线 `hy4-flash-free` / `hungerg-free`（410）；用户拍板解禁 `deepseek-v4.1-flash` / `muse-spark-1.3-contributor`；判据改「零价 ∪ 两个显式授权」；旧臂 A 作废（`W-17`） | cycle 7 = 两臂 15+15 重跑 |
| 7 | PLAN-20261130-124（A/B + EC-04 重算） | 采集器 `f52ea7db`；证据 `GOAL-20261130-119-ab-iter{2,3}.json` | 两臂同 HEAD `869c0990`、同 tier、同 `declared_order`、`retmax=20`：**臂 A 7/15 = 0.466667**、**臂 B 14/15 = 0.933333**；26 条审计零悬空；EC-04 重算：新 tier 1 次引用类拒绝 `[18]` == 重算 `[18]`（retired tier 9 次归档） | —（未推送；批次收口统一推送） | — | **EC-06 PASS**（读数 +7 次，n=15/臂，不宣称稳定率）；两臂各有 1 次 `POST /runs` 422（`W-18`）；新 tier 拒绝签名以数字禁例 / 评审点 `-` / 重问耗尽为主（`W-19`） | cycle 8 = 收口 |
| 8 | PLAN-20261130-124（收口） | `d818a7c4`（验证器 + 两处注册）、`5e61861b`（注释压回 100 列）；record-only 记录提交见「CI 台账」 | 本地验证：`pytest` 记录面判据 + **全量 m0 + witness**（23/23）+ `verify_goal119_closeout.py` ⇒ 0 FAIL；两树判词 sha256 相同（本地） | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`）：M0 **八 job success** + Push/CodeQL 三 job success | — | **EC-09** 的本地面全绿；只差批次 push 的 CI 八 job 终态与台账回填 | 无（GOAL 收口） |

## 状态历史

- 2026-11-30：建档（序 87）。四项拍板写进 `authorization.ref`；三处实测缺陷（台账假绿 /
  `verdict_id` 悬空 / 编号不同源 + 判词错位）写进「建档依据」。
- 2026-11-30（cycle 1）：**EC-01 PASS**。`CiSummary.unrecorded`（有 `actions/runs` 链接而
  结论为空）与 `no_run`（无链接：record-only / 未推送）分开；`green == 0` 不再返回「全绿」；
  `green > 0` 也不掩盖未记录行。GOAL-118 的 25 个带链接行按批 tip `0616bf4c` 的
  `46321249135`（八 job success）补 `success`，`2dd22c4f` 保持 `—`；读数 green=25 / no_run=1。
- 2026-11-30（cycle 2–5）：**EC-02/03/04/05 的机制与判据落地**（真 run 取证待诊断 run）；
  **EC-07 除两臂 tier 证据外完成**；**EC-08 PASS**。动法：EC-03 **动提示词侧**（首跑与重入
  同窗口；表侧一字未改）；EC-02 选「写一条 `phase_rejection` 记录」而不是改 verdict_id 语义；
  EC-04 用错误类上的 `document` 属性贯通到审计（不改 domain 实体）。
- 2026-12-01（cycle 6–7）：**tier 失效处置 + 两臂重跑**。臂 A 之后上游下线
  `hy4-flash-free` / `hungerg-free`（410）；用户拍板解禁 `deepseek-v4.1-flash` 与
  `muse-spark-1.3-contributor`（判据改为「零价 ∪ 两个显式授权」，其它收费名仍红）。
  新 tier 诊断 run 十二相 SUCCEEDED；两臂同 HEAD `869c0990` 重跑：**7/15 vs 14/15**
  （`max_iterations` 2 vs 3；n=15/臂，不宣称稳定率）。26 条审计零悬空。

- 2026-12-01（收口）：**ACHIEVED**。全量 m0 + witness：`PASS: profile=m0; 23 deterministic
  checks`（tree changed: False）；一次批次 push `0616bf4c..8b749e7e`（含 `58531c9e`、
  `ee3e9cf4` 与全部修复批）；该批 tip 的 CI `46569285819` **八 job 全 success**
  （Push/CodeQL `46569283227` 三 job success）；`verify_goal119_closeout.py` 0 FAIL；
  两树复检在收口提交上复跑（判词见收口报告）。**


## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-118 的 `W-2`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-118 的 `W-3`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-118 的 `W-5`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-118 的 `W-6`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-118 的 `W-7`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-118 的 `W-8`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期**零消费**；不得把它算作已有预算。
- `W-7`（承接 GOAL-118 的 `W-9`）`RoundLoop` 在产品组合根**零接线**，且要求覆盖全部相 ⇒
  既没被用过，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-118 的 `W-10`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行；本轮不补造那一行。
- `W-9`（承接 GOAL-118 的 `W-11`）逆向包的「路径存在性」只能在解压包在场的机器上核对；
  CI 只核对「文档引用 ⊆ 结构证据」。
- `W-10`（承接 GOAL-118 的 `W-12`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-118 的 `W-13`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义：
  第一位判负者会先触发回边、第二位评审者不执行。
- `W-12`（承接 GOAL-118 的 `W-14`）`iteration_audit` 的改动快照按 `store.list_refs()`
  全表扫描后按 `run:<id>` 过滤；大库未优化。
- `W-13`（承接 GOAL-118 的 `W-15`）免费集合是**易变面**：`hungerg-free` 是限时免费；
  tier 一变，两臂必须重跑。本轮把 tier 冻结进证据，但不保证它下轮仍在。
- `W-14`（承接 GOAL-118 的 `W-16`）L2 重入的**断点**未覆盖：重入任务以新 id/幂等键生成，
  进程崩溃后无法接回重入后缀。
- `W-15`（**本轮实测**）`failed_phase` 的分类会把「重入后缀里的 manuscript 任务失败」
  记成 `report`（GOAL-118 的 run-11 实测：失败正文点名 manuscript，`failed_phase=report`）。
  本轮不修这条采集口径之外的归类；它影响失败直方图的可读性。
- `W-16`（**本轮实测**）EC-08 的 `verdict != 全绿` 子句与 EC-01 的取证互斥：GOAL-118 的
  25 个带 `actions/runs` 链接的行都能由批 tip `0616bf4c` 的 run `46321249135`（八 job
  success）取证 ⇒ 如实补完就是**真全绿**。用户 2026-11-30 拍板「如实全绿 + 记录偏离」；
  收口验证器据此断言「带链接的行不得留 `—`」，不把一行确定事实写成未识别。
- `W-17`（**本轮实测**）**上游零价集合是易变面**：2026-12-01 臂 A 之后，
  `hy4-flash-free` 与 `hungerg-free` 同时被下线（410 `ModelDeprecated`；`step-5` 也不在
  目录里）。严格零价只剩 `beam-free` / `iceman-contributor-free` ⇒ 四个独立角色排不满。
  用户当日拍板**解禁** `deepseek-v4.1-flash`（0.15/0.6）与
  `muse-spark-1.3-contributor`（0.1/0.2）并接受**两臂全部重跑**。判据改为「零价集合 ∪
  这两个显式授权」（其它收费名仍红）；臂 A 的 `7/15` 只作已退役 tier 的部分读数。

- `W-18`（**本轮实测**）A/B 采集器不落 `POST /runs` 的失败正文：两臂各有 1 次创建期
  422（臂 A run 4、臂 B run 6），行里只有 `http_status=422`、`state=None`，原因不可读。
  下一轮把响应体写进 `create_error`；它们按「未到达报告」计入分母。
- `W-19`（**本轮实测**）新 tier 的 `report` 拒绝主签名不是引用孤儿：3 次「正文含数字」
  （`section ... contains the numeral`）、2 次重问耗尽、1 次「review point P1 carries no
  comparable content word ('-')」（评审决定的 `weakest_link` 为 `-` ⇒ 改稿的引用检查
  不可比）。引用孤儿类只出现 1 次（臂 B `69a98154`，已重算）。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做（GOAL-118 明确不做，本轮不变）。
- `U-2` L2 的「改动质量」不判：`iteration_audit` 只判改动可复核。
- `U-3` 竞品对照只到机制层，不含实现细节与性能对比。
- `U-4` 本轮不验证「修完编号同源后 RCB 分数是否上升」：那要另一轮的外部基准读数。

### 声称边界

- `R-1` **不宣称「更聪明」**：只给同源 A/B 读数（分母固定 15）。
- `R-2` **不宣称评审质量提升**：`NOT_JUDGED` 五项逐字不动。
- `R-3` **不宣称项目安全**（`R-M1` 未收口）。
- `R-4` **不宣称 A/B 一定显示差异**：两臂无差别也是合法读数。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。结论列**不得**留空 ——
空结论会被 `charter_parse` 读成「无 run」，零绿行会被读成「全绿」。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| （建档提交 `32f91d77`） | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | GOAL-119 建档 + 子 PLAN + `NESTED_LOOPS.md` §12 + MAINLINE 序 87 |
| `4b51fa3d` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | EC-01 判据：`CiSummary.unrecorded` + 零绿行不返回全绿 + 两条新用例与按压 |
| `f466a134` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | EC-02：判负记录写到 `verdict_id` 键下 + 三条可解析用例与按压 |
| `1a64e7ca` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | EC-03：提示词侧加宽到与参考表同窗口 + 编号映射用例与反证 |
| `8e184a3d` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | EC-04：`document` 归因链 + 修订稿判词 + 重算用例 |
| `dff12073` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | 采集器：`dirty_files` 只数已跟踪改动 |
| `f52ea7db` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | EC-05/EC-07：审计经 ledger 登记 + A/B 采集器进 `tools/` + live 常量 |
| `6ffb9a3a` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | tier 重映射：配置 / 判据 / 离线夹具 / live 常量（用户 2026-12-01 解禁） |
| `7d469c72` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | 规模门拆分：`report_failure.py` + 审计 claim 登记拆分 |
| `d818a7c4` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | EC-09：收口验证器 + 断言集 + `IN_SCOPE` / `_VERIFIERS` 注册 |
| `5e61861b` | [46569285819](https://github.com/Eswink/research-system-new/actions/runs/46569285819)（covered_by: `8b749e7eefb594b84dea83add71e4ce8588b636e`） | **八 job 全 `success`** | 产品 lint：`IN_SCOPE` 注释压回 100 列 |
