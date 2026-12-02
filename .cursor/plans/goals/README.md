# Goal Records — 自迭代目标循环（GOAL-*）

本目录存放 **GOAL 记录**：位于 `PLAN-*` 之上的一层编排文件。一个 GOAL 承载一个
用户批准的终极目标，以「cycle」为单位反复迭代：每个 cycle 派生一个标准子
PLAN → 执行 → **本地验证** → commit → 回写 GOAL → 决定下一 cycle 或终止。
**推送与 CI 是收口动作，不是 cycle 动作**（见「本地优先 · 批次推送」一节）。
GOAL 只做编排与记账；工程事实、验收与复检仍由
PLAN/RECHECK/MEM 体系承载（单一流程权威，见 `.cursor/rules/20-plan-memory-recheck.mdc`）。

- 命名：`GOAL-YYYYMMDD-NNN-<kebab-topic>.md`（NNN 为 GOAL 独立计数序列，从 001 起）。
- 生命周期：`DRAFT → ACTIVE →（循环）→ ACHIEVED | BLOCKED | ABORTED`；`PAUSED`
  为人工挂起。状态变化只追加，不静默改写。
- 结构合规由 `governance-check` 的 `check_goals()` 强制（必含章节见下）。

## Frontmatter 契约

```yaml
---
id: GOAL-YYYYMMDD-NNN
slug: <kebab-topic>
title: <一句话目标标题>
status: ACTIVE
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
owners: [root-agent]
authorization:
  source: user-request
  ref: "<用户批准目标与循环授权的原文要点；push-to-main 授权必须在此显式记录>"
objective: <终极验收目标（一句话）>
exit_criteria:            # 每条必须机器可检：命令 + 期望值
  - id: EC-01
    criterion: <可判定标准>
    verify: <命令或可核查证据>
    status: PENDING        # PENDING | PASS | BLOCKED
budget:
  max_cycles: <int>              # 硬上限，触顶即 BLOCKED
  per_cycle_minutes: <int>       # 单 cycle 本地工作量上限（软约束）
  no_progress_stop_cycles: <int> # 连续 N 个 cycle 未推进任何 EC → 停止
fix_policy:
  same_signature_retries: <int>  # 同一失败签名自动修复上限
  cycle_fix_retries: <int>       # 单 cycle CI 修复总上限
  forbidden:                     # 永不允许（触犯即 BLOCKED）
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git push --force / 重写历史 / 推非 main 分支触发 CI
    - 伪造或夸大验证证据（未实跑不得记 PASS）
    - git add -A（并发工作树；只加显式路径）
escalation_triggers:             # 任一命中 → status=BLOCKED，留人工决策
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
child_plans: []                  # 本 GOAL 派生的 PLAN-* 路径（全局 NNN 续号）
latest_recheck: null             # ACHIEVED 时必须指向 PASS/PASS_WITH_WARNINGS 的 RECHECK
memory_entries: []               # 收口时沉淀的工程记忆
---
```

## 必含章节（check_goals 强制）

1. `## 目标与退出标准` — EC 表：编号 / 标准 / 验证命令 / 证据来源 / 状态。
2. `## 循环入口协议` — 幂等恢复规则（见下）。
3. `## 单 cycle SOP` — ①~⑦ 步骤（见下）。
4. `## CI 失败分类与纠错` — 失败分类 → 处置映射表。
5. `## 终止与收口` — ACHIEVED/BLOCKED/ABORTED 的判定与动作。
6. `## 迭代日志` — 每 cycle 一行（见格式）。
7. `## 状态历史`。

## 循环入口协议（幂等重入）

驱动方（会话或定时自动化）进入时，按迭代日志最后一行 + 工作树实况判定续点。
**远端只在批次推送时看**（未推送的堆积不阻断任何本地 cycle）：

1. 最后一 cycle 无记录 → 开 cycle 1：执行 ①。
2. 有子 PLAN 但仍在 IN_PROGRESS → 继续该 PLAN 的执行（②）。
3. 本地验证已过、有未提交改动 → 执行 ④（本地 commit）；**不 push**。
4. 有未推送 commit → **不阻断**：继续 ①（下一个 cycle）。推送留给收口批次。
5. EC 已全满足但尚未批次推送 → 执行收口批次（本地全量门 + witness → 一次 push → 一次 CI 读数）。
6. 最后一 cycle 的本地门全绿且 EC 未满足 → 执行 ①（生成下一子 PLAN）。
7. 判定条件按「终止与收口」：ACHIEVED / BLOCKED / 超预算。

任何一步完成后立即回写本文件（状态历史/迭代日志），保证任意时刻崩溃后重入可续。

## 驱动适配（会话 / cron / 客户端 goal 模式）

GOAL 的契约是**文件驱动、驱动无关**：驱动只决定"谁把循环推进一轮"，本文件决定
"做什么、是否完成、何时停"。三类驱动按同一入口协议接入：

- **会话驱动（默认）**：用户指令（如「执行 GOAL-… 下一 cycle」）进入；同一会话内
  可在授权与预算允许时连续跑多个 cycle；上下文截断/会话终止不影响可恢复性（一切
  状态在文件与工作树）。
- **定时自动化驱动**：用客户端的周期任务（cron automation）按间隔触发，任务指令
  固定为「读 `goals/<GOAL-file>`，按循环入口协议推进一个 cycle；GOAL 非 ACTIVE
  即直接结束」。无人值守跨会话由此实现；频率、启停归用户，循环语义仍归本文件。
- **客户端 goal/auto 模式（若存在）**：其"目标持续推进"语义与 objective/
  exit_criteria 一一对应——每轮触发等于进入一次入口协议；其自动继续的停止条件
  以本文件为准：`status != ACTIVE`、EC 全 PASS、`budget.max_cycles` 触顶或
  `no_progress_stop_cycles` 命中即视为目标结束/阻塞。**客户端模式自带的
  迭代/重试上限一律让位于 frontmatter 的 budget/fix_policy**（文件为权威，
  防止双层限额互相掩盖）。

驱动不适配任何东西：换驱动不换契约；同时只允许一个驱动持有 ACTIVE GOAL 的推进权
（进入 cycle 时在迭代日志声明 owner 行，第二驱动见 ACTIVE-cycle 未收口即等待，
不并发双写）。

## 单 cycle SOP

- **① derive**：从剩余 EC + 上一轮「剩余差距」圈定一个可独立验收的最小主题；
  用 Plan Mode 流程写子 PLAN（`.cursor/plans/tasks/PLAN-…`，frontmatter 增加
  `parent_goal: GOAL-…` 并投影 ALL_PLAN）。GOAL 迭代日志登记子 PLAN 路径。
- **② 执行**：子 PLAN 按自身 WP 提交纪律推进（每 WP 独立 commit，显式路径）。
- **③ 本地验证（cycle 门，分钟级）**：受影响定向套件 + 静态三门
  （`ruff check` / `ruff format --check` / `mypy`）+ 规模门（50 行函数 / 450 行文件）
  + **触及时**的快照门（OpenAPI / 设计基线 / web 门）。
  全量 m0 **不要求每 cycle 跑**：按里程碑跑（建议每 3–4 个 EC 一次），
  并在**批次推送前**必跑一次 + 封 witness。
- **④ commit**：子 PLAN 收口（RECHECK 完成后 DONE），GOAL 记录 commit 列表。
  **只 commit，不 push。** 内容提交**不写自己的 sha**（写了也只能靠 `amend`，那正是
  要消灭的环）；`commits` 列只列**本 cycle 已落地的提交**，回填提交不列自己。
- **⑤ 本地收口**：更新 EC 状态 / 迭代日志 / child_plans / 状态历史；
  未达终态 → 回到 ①（cycle+1）；触顶预算 → BLOCKED。
- **⑥ 批次推送（只在 GOAL 收口时做一次）**：记录定稿（含 **EC 状态与收口 RECHECK**）
  → **翻 GOAL 终态并复检定稿** → 全量 m0 + witness → 记录见证 → `git pull --ff-only origin main` →
  `git push origin main`（仅 main；授权见 frontmatter）→ 轮询该批 tip 的 run 至终态 →
  record-only 回填台账（**不列自己**）。**顺序不得颠倒**：先 push 再翻状态会让远端 tip
  停在 `ACTIVE`（GOAL-118/119 连续两轮复发；`EC-08` 的 verify 就是「远端 tip 解析出的
  GOAL 状态 = 终态」）。**翻终态必须在见证之前**：见证绑定的是内容指纹，翻状态改内容
  ⇒ 先封见证再翻状态会让那枚见证立刻失效，只能重跑全量 m0（本轮要消灭的第二个环）。
- **⑦ CI 纠错**：按「CI 失败分类与纠错」处置；修复以独立 commit 落本地，
  与后续提交合成**同一批次**再推。超过 fix_policy 上限或命中 escalation_triggers
  → status=BLOCKED。

## 记账的自我指涉边界（必须明写并封闭）

台账每补一行都会产生一个新提交、从而产生一次新的 CI。若要求「台账最后一行的 CI 也
登记」，则永远有下一行 —— 这是一个**无界循环**，不是勤勉。

**封闭规则（判据强制）**：

1. **受判面是代码面与收口面**，不是簿记面。只改 `.cursor/` 之下的**record-only 提交**
   不进台账义务 —— 依据是**内容**（`git show --name-only` 全部落在 `.cursor/`），
   不是主题措辞。判据：`tests/tooling/goal_commit_chain.py` 的 `is_record_only`。
2. **一个批次一条读数**：同一批 push 的多个提交共用该批 tip 的 run，逐行写
   「同上（同一批 push 的 tip 读数为准）」，不为每个提交单独触发 CI。
3. **记账提交不带 GOAL 编号**：`chore(ledger:)` / `chore(witness:)` 这类主题不写
   `goalNNN` —— 提交链判据按主题归因，带编号就是把「记账」变成「新债」。
   （这是**充分**手法；第 1 条是**必要**兜底，两者都要。）
4. **边界在「收口时的 tip 那一行」闭合**：最后那条不带编号的记账提交不需要自己的行。
5. **两段式提交（默认写法）**：**内容提交不写自己的 sha**；**回填提交不列自己**。
   需要把某个提交的 sha 写进记录时，先落下内容提交，再用一条 record-only 的回填提交
   把 sha 补进去；回填提交自己的 sha 永远不写进它自己携带的内容。
   **`commits` 列只列本 cycle 已落地的提交，不含回填提交。**
   判据：`tests/tooling/test_two_phase_commit_policy_is_written.py`；
   `tests/tooling/test_record_shas_are_ancestors.py`（记录里的 sha 必须是 HEAD 祖先）。
6. **禁止 `amend`**：不要用 `git commit --amend`（也不要用 `rebase` / `push --force`）
   把 sha 塞进承载它的提交。那正是「写完记录就要再提交、提交又要改记录里的 sha」这个
   **环**的引擎：改内容就改 sha，于是永远差一次 amend。补记一律**追加**提交。

**实测代价（GOAL-20261119-115）**：不认识这条边界时，一轮里 5 个 `chore(witness)` +
台账提交互相触发，多跑约 8 次全量 m0（每次约 20 分钟）。31 个链提交里 11 个是
record-only —— 它们本不该产生任何台账义务。

**实测代价（GOAL-20261202-123）**：第 5、6 条缺位时，执行者为让记录里的 sha 等于
承载它的提交而反复 amend；同时 m0 见证覆盖整个 `.cursor/` ⇒ 每次补记都让见证失效，
又得再跑一遍 16–20 分钟的全量门。两处根因见 `GOAL-20261202-123` 的建档表。

## 本地优先 · 批次推送（默认工作形态）

**没有任何机器门要求推送。** 实测：全仓读 `origin` / `ahead/behind` / `git fetch` /
`ls-remote` 的判据**零个**；读 GitHub CI run id 的判据**全部不在 m0**；台账判据只认
哈希、只读本地 git；两树复检用 `git worktree add --detach HEAD`；m0 见证是内容指纹、
**不比 HEAD、不比 push 状态**。所以「每轮 push + 轮询」是流程选择，不是技术必需。

**分层（照此执行）**：

| 时点 | 必跑 | 性质 |
| --- | --- | --- |
| 每个 cycle | 定向套件 + 静态三门 + 规模门（+ 触及时的快照门） | 分钟级；本地绿即收口 |
| 里程碑（建议每 3–4 个 EC） | 全量 m0 | 抓「定向绿、全量红」那类判据自身缺陷 |
| **批次推送前（一次）** | 产品面全量 m0 + witness（**不含 `.cursor/`**）**且** 记录见证（受判面 = `.cursor/`） | **未推送树的权威证书**（两枚，互不顶替） |
| **批次推送后（一次）** | 该批 tip 的 CI 八 job 至终态 | **批次证书**；三种证书不得互相顶替 |

**两层见证（GOAL-123）**：

| 见证 | 入口 | 受判面 | 覆盖什么 |
| --- | --- | --- | --- |
| 产品面 | `tools/run_m0_with_witness.py` | apps / services / packages / adapters / tests / tools / examples / schemas / docs / 构建清单 | 全量 m0 23 项 |
| 记录面 | `tools/run_record_witness.py` | `.cursor/` | `tests/tooling` + `tests/architecture/python` + `validate_bundle.py` + `governance-check/validate.py` + `docs_consistency_check.py` |

两枚**互不顶替**：只改产品面 ⇒ 记录见证仍绿；只改记录 ⇒ 产品面见证仍绿；两边都改 ⇒
两枚都要重跑。这正是「回填 run id 之后只重跑记录层」的技术依据。

**收口顺序（GOAL-120 EC-08 修正；GOAL-123 前移翻状态）**：记录定稿（**含**翻 GOAL 终态
+ 复检定稿）→ 全量 m0 + witness → 记录见证 → `git pull --ff-only` → `git push origin main`
→ record-only 回填 run id（**不列自己**）。push 之后只允许 record-only 追加 run id / 结论
（第 1 条边界照旧）；**远端 tip 上的 GOAL `status` 必须是终态**，否则收口不算完成。
**翻终态必须在两枚见证之前**：见证绑定内容指纹，先封见证再改状态会让它立刻失效 ——
那正是「每轮多跑一次 16–20 分钟全量门」的第二个成因。

**台账写法**：未推送时 `run` 列写 **`—（未推送；批次收口统一推送）`**。
**不要写 `待回填`** —— `tools/charter_parse.py` 把 `待回填` 归为 `unknown`
（判词「未能判定」），而 `—` 归为 `no_run`（合法）。批次 push 后**一次性回填**：
每行写该批 tip 的 run + `covered_by: <tip>`（同一 run 覆盖整批）。

**如实登记的代价**：CI 会抓到本地抓不到的缺陷（跨平台 CRLF、Windows-only 假绿、
`collector-quality`、`requires_docker`、浅克隆下的 `fetch-depth` 类判据）⇒
**批次推送后预留一轮修复**是政策的一部分，不是意外。一次大批次红了难二分，
按 job 分类定位，必要时 `rerun-failed-jobs`，**绝不动阈值**。

## CI 失败分类与纠错

| 类别 | 识别 | 处置 |
| --- | --- | --- |
| lint/format/typecheck | job 报 ruff/eslint/tsc/mypy | 直接修复 → fix commit（**并入下一批次**，不单独重推） |
| 产品测试失败 | pytest/playwright 断言 | 读失败输出定位缺陷（产品或测试各半）；修产品优先，禁改断言迁就 |
| flake/env | 已知签名（observability OTLP 端口、teardown race、DSN 注入、compose 环境） | 按 `docs`/记忆中的既有配方重跑；配方不覆盖 → 归类下一行 |
| 基础设施 | runner 挂/网络/依赖源不可达 | 等窗口重跑 1 次；仍败 → BLOCKED（infra 非代码缺陷） |
| 治理/安全门禁 | Mimosa/validator 命中新增项 | 按各处置文档修或登记误报；不得绕过；不得宣称安全 |

## 迭代日志格式

```
| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
```

`CI run/结论` 三态：

- **未推送** ⇒ 写 `—（未推送；批次收口统一推送）`，**不停止推进**（本地门已是 cycle 的证据）；
- **已推送** ⇒ 必须含 run 链接与真实终态（不伪造绿）；
- **推送后仍无法判定** ⇒ 记 `PENDING` 并停止推进（这一条不变）。

`ACHIEVED` 前置：所有 EC=PASS 且有证据 + 独立 RECHECK PASS/PASS_WITH_WARNINGS
+ **本地产品面全量 m0 witness 覆盖当前树** + **记录见证覆盖当前树** + 本文件收口。
批次 push 的 CI 读数在收口之后的记账提交里回填；若该记账提交留在本地，由下一轮 prep
登记（GOAL-115 先例）。回填之后**只**重跑记录见证（产品面见证不含 `.cursor/`）。
