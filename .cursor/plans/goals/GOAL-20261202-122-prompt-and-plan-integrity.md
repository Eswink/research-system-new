---
id: GOAL-20261202-122
slug: prompt-and-plan-integrity
title: 提示词不重复、计划缺块可修、判词读数确定
status: ACHIEVED
created_at: 2026-12-02
updated_at: 2026-12-02
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261202-122-prompt-and-plan-integrity.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 90（GOAL 号 122）。用户 2026-12-02 指定：继续计划，聚焦 GOAL-121 收口实测留下的
    结构缺陷 —— **F-5**（提示词 `PROJECT DIRECTION` 段出现两次）、
    **`W-33`**（计划缺 `experiment_design` 块时 `POST /runs` 直接 422、回边救不了）、
    **`W-28`**（退出码只在非零时写入判词）、**`W-29`**（`script_change` 用启发式配对）。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序沿用 GOAL-120/121：**先翻终态 + 复检定稿 → 再批次 push**。
    约束：不加新工具面、不打开 `AUTHORED` 默认、不放宽任何验收门；
    goal 提示词 ≤4000 字符（ZCode 契约：4000 code point）。
  prior_goal: GOAL-20261201-121
  design_doc: docs/architecture/NESTED_LOOPS.md
objective: >-
  修掉两类只有真跑才会暴露的结构缺陷：同一段提示词被渲染两次（既浪费 token，又让模型
  把同一件事读两遍）；以及「计划没写出实验设计块」在 API 边界就 422、让修复回路完全失效。
  顺带把两处启发式读数（退出码、脚本前后配对）改成确定性事实。
exit_criteria:
  - id: EC-01
    criterion: >-
      **提示词不重复（F-5）**：`session_prompts.direction_prompt`（`session_prompts.py:57-61`）
      返回的是**已经带标题**的段（`render_direction_prompt` 的产物），而
      `compose_prompt` 又用 `prompt_with_direction`（`retrieval_prompt.py:198-203`）
      调 `render_direction_prompt` 再渲染一次 ⇒ 标题与正文各出现两次。
      同一文件的另外五段都走 `_section_of`（`retrieval_prompt.py:146-159`，已渲染的 `str`
      原样用），只有方向这一段没走。修法：让方向段走同一条纪律，
      **不改段顺序、不改段正文、不放宽任何门**。
    verify: >-
      真实形态（`direction` 非空 + 其余段在场）的提示词里，每个段标题**恰好出现一次**；
      反证：把 `_section_of` 的 `str` 分支去掉 ⇒ 该段消失（既有缺陷形态）⇒ 红；
      把修复回退 ⇒ 标题出现两次 ⇒ 红。
    status: PASS
  - id: EC-02
    criterion: >-
      **段标题唯一性的通用守卫**：`compose_prompt` 的出口校验六个段标题
      （`PROMPT_SECTION_TITLE` / `PRIOR_SECTION_TITLE` / `DIRECTION_SECTION_TITLE` /
      `REVIEW_MATERIAL_SECTION_TITLE` / `REVIEW_OUTCOME_SECTION_TITLE` / 评审点表标题）
      各自至多出现一次；重复 ⇒ **点名拒绝**（fail-closed），消息点名是哪个标题、几次。
      守卫覆盖**全部**标题，不是只钉 `PROJECT DIRECTION`。
    verify: >-
      `tests/application/run_orchestration/test_prompt_sections_are_unique.py`：
      六段全在场 ⇒ 各一次；人为重复任一段 ⇒ 点名拒；**反证臂参数化覆盖每个标题**；
      空真守卫：六个标题常量非空且互不相同。
    status: PASS
  - id: EC-03
    criterion: >-
      **计划缺块可修（`W-33`）**：今天「计划制品没有 `experiment_design` 块」抛
      `ExperimentDesignUnreadableError`（`design_from_plan.py:45-46` 是
      `InvalidInputError` 子类 ⇒ HTTP 422，`services/api/errors.py:81`）；实测该 422
      发生在**建 run 时**（`create_status=422`、`state=null`）⇒ run 从未存在，回边无从触发。
      修法：把「计划必须带设计块」变成 **plan 相的一条验收事实**（缺块 ⇒ plan 判负
      ⇒ 走既有回边 / 有界重问）；API 边界只保留**结构性**拒绝（非法 JSON、制品不存在）。
      **不得**放宽拒绝语义，也不把缺块改成静默回落到装配面脚本。
    verify: >-
      真 run：计划故意不带设计块 ⇒ 该 run **存在**且 `plan` 判负、点名缺块；
      带设计块 ⇒ 一次通过；反证：把验收改成恒真 ⇒ 红；恢复建 run 时的 422 ⇒ 红
      （run 不存在）。单元：缺块与非法 JSON 两类被判成**不同**的失败形态。
    status: PASS
  - id: EC-04
    criterion: >-
      **判词读数确定**：① `W-28` —— 退出码为 `0` 时判词也要写出来
      （`classification.py:38` 现在 `0` 落回 `"execution failed"`），让「判词可由落盘事实
      重算」对成功退出也成立；② `W-29` —— `script_change` 的前后配对改用
      **`Artifact.supersedes` 链**（`domain/artifacts.py` 的字段、`artifact_lineage.py`
      的尖端读取），而不是 `script_readings._plan_script` 的「后缀 + 一侧独有」启发式
      （`script_readings.py:74-89`）。
    verify: >-
      退出码 0 的判词含 `exit code 0`；反证：删该分支 ⇒ 红。
      配对：两版计划制品由 `supersedes` 相连 ⇒ 取到正确的 before/after；
      反证：造两份同后缀但**无链**的计划制品 ⇒ **点名拒绝**（不取排序末项）。
    status: PASS
  - id: EC-05
    criterion: >-
      **读数**：同配置重跑 authored **k=15**（5 方向 × 3、`declared_order` 写死、
      分母固定 15、独立库、`--resume`），记录三列：`first_shot_success`、
      `after_repair_success`、**`design_block_repaired`**（计划缺块被修复的次数）。
      GOAL-121 的 `12/15` 与 `14/15` 只作对照，**不并列、不改分母**；tier 与协议
      逐字同 GOAL-121（`tier-20261201-v1`）。
    verify: >-
      证据 JSON `.cursor/plans/goals/evidence/GOAL-20261202-122-authored-k15.json`：
      `runs` 长度 15、三列由文件现算、失败分类不猜；反证：换题 / 改分母 / 跨 tier ⇒ 红。
    status: PASS
  - id: EC-06
    criterion: >-
      **记录与收口**：GOAL-121 的 `F-5` / `W-33` / `W-28` / `W-29` 标关闭（原文保留）；
      **先翻终态 + 复检定稿 → 再批次 push**；`verify_goal122_closeout.py` 0 FAIL；
      两树 `sha256` 相同；台账有结论与 `actions/runs/<id>`。
    verify: >-
      验证器 0 FAIL；远端 tip 解析为终态；反证：远端 tip 非终态 / 台账缺一项 ⇒ 红。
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
    - 加宿主 bash / shell / docker socket / host home
    - 打开 `AUTHORED_ALLOWED_BY_DEFAULT` 或去掉具名 profile / 每 run acceptance
    - 为让提示词「看起来对」而删段、改段顺序或改段正文
    - 把计划缺块改成静默回落到装配面脚本
    - 放宽 `ExperimentDesignUnreadableError` 的拒绝语义
    - 改 `REVIEW_SCORE >= 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项
    - 新增域实体 / migration / `ResourceType` 成员 / 预算端口
escalation_triggers:
  - 需要放宽 policy（`default_effect: DENY` / `sandbox_required` / `path_prefix`）
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
  - 去掉重复段会让既有提示词判据或 live 合约语义发生非预期变化
child_plans:
  - .cursor/plans/tasks/PLAN-20261202-127-prompt-and-plan-integrity.md
memory_entries: []
---

# GOAL-20261202-122 — 提示词不重复、计划缺块可修

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。前情：GOAL-121 收口复检把 **F-5**（提示词段重复）
与 **`W-33`**（缺块 422）明确登记为「本轮不修」，本轮就是这两条。

**建档依据（2026-12-02 实测，file:line）**

| 事实 | 落点 |
| --- | --- |
| 方向段返回的是**已渲染**的段（带标题） | `session_prompts.py:57-61` → `retrieval_prompt.render_direction_prompt`（`:185-195` 拼 `DIRECTION_SECTION_TITLE`） |
| `compose_prompt` 又渲染一次 | `retrieval_prompt.py:379` 调 `prompt_with_direction`（`:198-203`）→ 再调 `render_direction_prompt` |
| 另外五段都认「已渲染的 str」 | `retrieval_prompt.py:146-159` 的 `_section_of`（anti-double-render 纪律，注释记着同一类历史缺陷） |
| 段标题常量共六个 | `retrieval_prompt.py:41-60`（检索 / 前序 / 方向 / 被评对象 / 上一轮评审 / 评审点表） |
| 缺块抛 `InvalidInputError` 子类 ⇒ 422 | `design_from_plan.py:45-46`、`:93-101`；`services/api/errors.py:81` |
| 读设计在实验派发里 | `experiment_support.py:155`（`_arms_for`）← `:146`（`resolved_assembly`） |
| 缺块 vs 其他失败要分开 | `tests/application/test_experiment_design_reader.py:175,225,231` |
| 退出码为 0 时落回旧文案 | `classification.py:38` |
| 脚本前后配对是启发式 | `script_readings.py:52-89` |
| supersedes 链已有读取 | `domain/artifacts.py`（字段）、`artifact_lineage.py`（尖端）、`manuscript_assembly.py` 的 `chain_tip` 用法 |
| 既有判据只钉方向段在场 | `tests/api/test_project_direction.py:211,240`（`in prompt` / `index`，**不判次数**） |

**如实登记（不得读成已完成）**：

- **本轮不加新能力**：只修提示词的重复、把一处 422 前移成可修复的判负、把两处读数做实。
- **EC-03 是行为变更**：缺块的 run 从「建不出来」变成「建出来然后 plan 判负」。这会
  改变 API 的失败面（422 → run + FAILED），必须在记录里写清，且不能顺手放宽其他拒绝。
- **k=15 是单 tier 单批次**；tier 一变三列都不可直接比。
- **F-5 可能不止一处**：本轮先修方向段 + 加通用守卫；其他段若也有二次渲染由守卫抓出来。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界**：只改 `.cursor/` 的 record-only 提交不进台账义务；
记账提交主题**不带** `goal122`。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门（触及时加快照门）；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次；推送只在 GOAL 收口时做**一次**。

**收口顺序**：① 记录定稿 → ② 全量 m0 + witness → ③ **翻终态 + 复检定稿**
→ ④ `git pull --ff-only` → ⑤ `git push origin main` → ⑥ 轮询该批 tip 的八 job →
⑦ **回填 run id**（record-only）。**不得**先 push 再翻状态。

## 单 cycle SOP

① derive：从剩余 EC + 上一轮「剩余差距」圈定最小可独立验收主题 → 写子 PLAN →
② 执行（每 WP 独立 commit，**只加显式路径**）→ ③ **本地验证（cycle 门，分钟级）**：
定向套件 + `ruff check` / `ruff format --check` / `mypy` + 规模门（50 行/450 行）
+ 触及时的快照门 → ④ 本地 commit（**不 push**）→
⑤ 本地收口：回写 EC 状态 / 迭代日志 / `child_plans` / `latest_recheck` / 状态历史 →
⑥ 未达终态则回到 ①（cycle+1）。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑 `tools/run_m0_with_witness.py`
→ 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；**不改产品迁就判据** |
| (ii) 环境资源型（超时 / flake / RSS 阈值） | `rerun-failed-jobs`；**绝不动阈值** |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal122` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：六条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 把缺块改成「静默回落到装配面脚本」 | 会把「模型没按要求写」伪装成「写了」 |
| 2 | 放宽 `ExperimentDesignUnreadableError` 的其他分支 | 缺席 / 畸形 / 越白名单是三类不同的错 |
| 3 | 重排或改写提示词各段正文 | 段顺序是契约（`compose_prompt` 的 docstring 逐条写了理由） |
| 4 | 宿主 shell / `git.diff` 工具面 / 出网 | AGENTS.md §9 默认 deny；不在射程 |
| 5 | 把 `W-25`/`W-26`/`W-27`/`W-30` 一并做 | 它们是设计权衡（进程内注册表、臂派生 id），需要单独拍板 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `92ca681e` | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…06 全 PENDING | cycle 1 = WP-A 方向段去重（EC-01） |
| 1 | PLAN-20261202-127 WP-A | `d14bd122` | prompt 套件 107 passed；规模门 1549 passed；六个历史收口验证器 0 FAIL | —（未推送） | 规模门：`retrieval_prompt` 到 499 行 ⇒ 评审结论渲染器拆到 `review_outcome_prompt.py`（标题常量与公开名留在原处） | EC-01/EC-02 完成 | cycle 2 = WP-B 缺块可修（EC-03） |
| 2 | PLAN-20261202-127 WP-B | `d8e1d6f6` | 定向 557 passed（含 13 条新判据） | —（未推送） | **收窄两轮**：先兜全部 `InvalidInputError` ⇒ 既有「两条来源并存必须抛」判据红；再兜 `ExperimentDesignUnreadableError` ⇒ authored 畸形六条判据红；最终只兜新子类 `MissingExperimentDesignError` | EC-03 完成 | cycle 3 = WP-C 判词与配对（EC-04） |
| 3 | PLAN-20261202-127 WP-C | `38b92fb5` | 定向 48 passed；依赖边界 2 passed | —（未推送） | 规模门：`back_edges_runtime` 到 483 行 ⇒ `basis` 一句拆到 `audit_basis.py`（初始尝试把整个载荷拆走，撞 GOAL-118 的按文件锚点判据 ⇒ 撤回，只拆一句） | EC-04 完成 | cycle 4 = WP-D k=15 三列（EC-05） |
| 4 | PLAN-20261202-127 WP-D | `691cd196` | 新判据 15 passed；`tools/` 分类与验证器分区判据绿 | —（未推送） | `tools/` 新脚本未分类 ⇒ 两条分区判据红（按纪律显式登记四个新文件）；新验证器未登记 ⇒ 同类红，一并登记 | EC-05 判据完成；真 k=15 **15/15 · 15/15 · 0** | cycle 5 = WP-E 记录与收口（EC-06） |
| 5 | PLAN-20261202-127 WP-E | `40e283a4`、`54a25fb8`、`f2bd6345`、`5ddc0bed`、`e492b432`、`812f7b67`、`d8cc2f66` | `verify_goal122 --verdict-only` **77 PASS / 0 FAIL**；全量 m0 第一次红（两份判据文件超 450 行 + 四个提交未点名 goal122）⇒ 修后复跑见「CI 台账」 | 见「CI 台账」 | 规模门：登记四个新脚本撞 450 行 ⇒ 压缩登记行（共享清单抽取被五次历史判据按文件名读表挡回，已撤回）；提交主题未点名 goal122 ⇒ 重放五个提交补标签 | 六条 EC 全 PASS | 下一轮由 `next_round_charter.py` 从残余读出 |

## 状态历史

- 2026-12-02：建档（序 90）。四条实测依据（F-5 的二次渲染路径、缺块的 422 落点、
  退出码 0 的回退、配对启发式）逐条带 file:line；用户指定沿用「先终态再 push」。
- 2026-12-02：**ACHIEVED**。六条 EC 全 PASS。两处「改宽了」被既有判据当场挡回
  （EC-03 的异常边界收窄两轮、审计载荷拆分的撤回），都记在迭代日志的「修复」列 ——
  这是本轮**同一类**教训：收窄比补齐更容易被既有判据抓到，因为它改变别人的语义。
  真读数：k=15 首跑 15/15、修复后 15/15、`design_block_repaired=0`（缺块本轮未发生，
  如实记，不当作「修好了所以没发生」）。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-121 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-121 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-121 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-121 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-121 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-121 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期**零消费**；不得把它算作已有预算。
- `W-7`（承接 GOAL-121 的 `W-7`）`RoundLoop` 在产品组合根**零接线**，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-121 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-121 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-121 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-121 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-121 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-121 的 `W-13`）免费集合是**易变面**；tier 一变，读数必须重跑。
- `W-14`（承接 GOAL-121 的 `W-14`）L2 重入的**断点**未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-121 的 `W-15`）`failed_phase` 会把重入后缀里的 manuscript 任务失败
  记成 `report`；影响失败直方图的可读性。
- `W-16`（承接 GOAL-121 的 `W-16`）tier 里有两个**计价**模型是用户显式授权的例外。
- `W-17`（承接 GOAL-121 的 `W-17`）`report` 拒绝主签名包含「review point P1 carries no
  comparable content word ('-')」：改稿引用检查不可比。
- `W-18`（承接 GOAL-121 的 `W-18`）价目会随上游漂；未定价或过期时只保证 `UNKNOWN`。
- `W-19`（承接 GOAL-121 的 `W-25`）`run:` 面只对 `tool-output` / `tool-result` 开；
  其他制品仍要经 evidence 登记才可见（刻意收窄，保 GOAL-119 的契约）。
- `W-20`（承接 GOAL-121 的 `W-26`）会话 → run 归属是**进程内注册表**（按 `conversation.id`）；
  跨进程/重启不可见。
- `W-21`（承接 GOAL-121 的 `W-27`）臂的实验 id 仍由 `run_id + 臂名` 派生。
- `W-22`（承接 GOAL-121 的 `W-30`）实验日志的 `run:` 来源走 `ExperimentExecutionRequest`。
- `W-23`（承接 GOAL-121 的 `W-31`）工具输出是**原始字节**（256 KiB 截断），
  隐私金丝雀仍标 `tool_output`「不注入」；内容级脱敏未做。
- `W-24`（承接 GOAL-121 的 `W-32`）修复回路只覆盖 **authored** 实验。
- `W-25`（**本轮实测**）提示词段重复是**一类**缺陷而不是一处：六段各自都可能被
  「渲染一次再抱一次」。EC-02 的守卫只能抓「同一标题出现两次」，抓不到「同一内容换了
  标题」；后者需要内容级去重，本轮不做。
- `W-26`（**本轮实测**）EC-03 把缺块从 422 改成 plan 判负之后，**API 的失败面变了**：
  调用方不再从 `POST /runs` 拿到 422，而是拿到一个会失败的 run。依赖 422 的调用方
  （脚本、运维习惯）需要知道这一点；判据只钉「run 存在且 plan 判负」。
- `W-27`（**本轮实测**）`design_block_repaired` 在真 k=15 里是 **0**：15 次没有一行因缺块
  判负 ⇒ EC-03 修的路径**本轮没被真实触发**。它的证据全在判据面（13 条），不在 live 读数。
  下一轮若想观察到它，需要一次**故意**让计划不写设计块的取证 run（成本 ~2 分钟）。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做（GOAL-118 明确不做）。
- `U-2` L2 的「改动质量」不判：`iteration_audit` 只判改动可复核。
- `U-3` 竞品对照只到机制层，不含实现细节与性能对比。
- `U-4` 本轮不判 authored 实验的科学质量。
- `U-5` 不做远程/HPC 执行面。
- `U-6` `git.diff` 工具面不放开（policy 无规则 ⇒ DENY）。
- `U-7` 不做成本告警/预算硬停。
- `U-8` 不做提示词的内容级去重（只做标题唯一性）。

### 声称边界

- `R-1` **不宣称「更聪明」**：只修结构性缺陷与读数。
- `R-2` **不宣称评审质量提升**：`NOT_JUDGED` 五项逐字不动。
- `R-3` **不宣称项目安全**；沙箱约束是**限制**，不是安全证明。
- `R-4` **不宣称 k=15 会上升**：缺块那一格从「建不出来」变成「判负可修」，读数如实记。
- `R-5` **不宣称提示词变短就是变好**：只是不再重复同一段。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。结论列**不得**留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `92ca681e` | —（未推送；批次收口统一推送） | —（未推送） | 建档：GOAL-122 + 子 PLAN + MAINLINE 序 90 |
| `d14bd122` | —（未推送） | —（未推送） | EC-01/EC-02：方向段去重 + 六标题出口守卫 |
| `d8e1d6f6` | —（未推送） | —（未推送） | EC-03：缺块 → plan 相判负 + 派发面收窄 |
| `38b92fb5` | —（未推送） | —（未推送） | EC-04：退出码 0 进判词 + supersedes 配对 |
| `691cd196` | —（未推送） | —（未推送） | EC-05/EC-06：k=15 三列采集器 + 收口验证器 |
| `40e283a4` | —（未推送） | —（未推送） | 记录定稿 + 两份判据文件守 450 行 + 提交标签补齐 |
| `54a25fb8` | —（未推送） | —（未推送） | 三处判据与本轮行为变更对齐（缺块形态 / 词表禁令 / 登记行与 format 的双门） |
| `f2bd6345` | —（未推送） | —（未推送） | 记录面同步：ALL_PLAN 投影 / 工程记忆节 / 复检结果节 |
| `5ddc0bed` | —（批次 tip 见末行） | —（同上） | GOAL-119 见证判据补「进行中」第三态 + 守 450 行门（amend 并入） |
| `e492b432` | [46865578203](https://github.com/Eswink/research-system-new/actions/runs/46865578203) | **success**（八 job 全 success） | 批次 tip 前的最后一次 m0 全绿（`PASS: profile=m0; 23 deterministic checks`） |
| `812f7b67` | [46865578203](https://github.com/Eswink/research-system-new/actions/runs/46865578203) | **success**（同批） | 见证封印提交（record-only）；批次 tip，两 tree sha256 相同 |
| `d8cc2f66` | [46870322864](https://github.com/Eswink/research-system-new/actions/runs/46870322864) | **failure**（`test_m0_witness_matches_the_tree`：回填改了受判文件而见证未重跑，**判据正确**） | 台账回填；红点由 witness 与内容不一致引起，非产品缺陷 |
