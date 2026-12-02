---
id: GOAL-20261202-123
slug: two-phase-commit-and-two-layer-witness
title: 记账不再自指 —— 两段式提交、禁 amend、两层见证
status: ACTIVE
created_at: 2026-12-02
updated_at: 2026-12-02
owners:
  - root-agent
latest_recheck: null
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 91（GOAL 号 123）。用户 2026-12-02 报告：「他会造成一直反复的提交代码，导致大量的时间
    被浪费在了这里」，并要求修复工程规则约束与 hooks。用户两项拍板：
    ① **两层见证** —— m0 见证收窄到产品面，记录面另立轻见证；
    ② **散文 + 判据** —— SOP 明写两段式与禁 amend，并加「记录里的 sha 必须是 HEAD 祖先」判据。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序：**先翻终态 + 复检定稿 → 再批次 push**。
    约束：**不 amend、不 rebase、不 force**；不删任何既有判据、不降低断言强度。
  prior_goal: GOAL-20261202-122
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  切断「写完记录就要再提交、提交又要改记录里的 sha」这个自指环。两处根因：内容提交被要求
  写入自己的 sha（只能靠 amend）；m0 见证把整个 `.cursor/` 纳入受判面（回填 run id 就让
  见证失效，每次多跑 16–20 分钟）。本轮只修机制与散文，不加新产品能力。
exit_criteria:
  - id: EC-01
    criterion: >-
      **两段式写进散文**：`.cursor/plans/goals/README.md` 与
      `docs/architecture/LOCAL_GATE_PROTOCOL.md` 明写五件事：
      ① 内容提交**不写自己的 sha**（写了也只能靠 amend，那正是环）；
      ② 回填提交是 record-only、**不列自己**；
      ③ **禁止**用 `amend` 把 sha 塞进自己的内容；
      ④ `commits` 列只列「本 cycle 已落地的提交」，不含回填提交；
      ⑤ 收口顺序改为「记录定稿（**含**翻终态 + 复检定稿）→ 全量 m0 + witness →
      一次批次 push → record-only 回填 run id」—— 翻终态挪到校验**之前**。
    verify: >-
      文本判据：两文件都含「不写自己的 sha」「不列自己」「禁止 amend」三条的机器可读形态；
      反证：把任一条删掉 ⇒ 判据红；收口顺序里若「翻终态」出现在「m0 + witness」之后 ⇒ 红。
    status: PENDING
  - id: EC-02
    criterion: >-
      **死 sha 判据**：记录面（`.cursor/plans/**`）里出现的每个 7–40 位十六进制 sha，
      必须是 `HEAD` 的祖先（`git merge-base --is-ancestor <sha> HEAD`）。
      **不是祖先**（= 被 amend 掉的、或凭空的）⇒ 点名判红，附**有界豁免表**
      `(sha 前缀, 理由)`；理由非空是硬约束（空理由 ⇒ `ValueError`，与
      `goal_commit_chain.untagged_code_commits_exempt` 同形）。
      浅克隆 ⇒ **点名 skip**（与既有链判据同口径，不静默通过）。
    verify: >-
      `tests/tooling/test_record_shas_are_ancestors.py`：真树零 dead sha；
      反证：往临时记录文件里塞一个不存在的 sha ⇒ 红；豁免表条目无理由 ⇒ 红；
      反证：把一个真祖先 sha 塞进去 ⇒ 仍绿（不误伤）。
    status: PENDING
  - id: EC-03
    criterion: >-
      **两层见证**：① `tools/run_m0_with_witness.py` 的 `WATCHED_PREFIXES` 去掉 `.cursor/`
      （产品面：apps / services / packages / adapters / tests / tools / examples / schemas /
      docs / 构建清单）；② 新增 `tools/run_record_witness.py`：受判面 = `.cursor/`，
      跑**记录面真正被覆盖的那些门** —— `tests/tooling` + `tests/architecture/python`
      的记录面判据 + `validate_bundle.py` + `governance-check/validate.py` +
      `docs_consistency_check.py`（**这五项是建档实测的**：framework 八项里只有前两项
      直接读 `.cursor/plans`，而 `test_record_face_is_covered_by_the_gate.py` 要求
      覆盖**按行为**取证且这些判据**在门里**）；写 `RECORD-WITNESS.json`，
      自身与 `M0-WITNESS.*` 同在排除集。③ 两枚见证**互不顶替**。
    verify: >-
      `tests/tooling/test_record_witness_matches_the_tree.py` 三态（没跑过 / 指纹不等 /
      覆盖成立）+ 两条交叉反证：只改产品面 ⇒ 记录见证**仍绿**；只改记录 ⇒ m0 见证**仍绿**；
      两边都改 ⇒ 两边都红。**且** `test_record_face_is_covered_by_the_gate.py` 仍绿
      （记录面覆盖没有因为收窄而失效）。
    status: PENDING
  - id: EC-04
    criterion: >-
      **收窄不降低覆盖面**：m0 见证不再覆盖 `.cursor/` 之后，记录面必须由记录见证
      **按行为**覆盖 —— 判据是「记录见证实际跑了哪些 check」可读，且其中包含
      `test_record_face_is_covered_by_the_gate.py` 点名的那些覆盖者
      （`test_reproducibility_wording.py` 的 `_scan_files`、治理的
      `iter_cursor_text_files`）。**不得**靠删判据或放宽断言来达成。
    verify: >-
      记录见证的 `checks` 字段逐条列出实际运行的 check；反证：从记录见证里删掉
      `governance-check` ⇒ `test_record_face_is_covered_by_the_gate.py` 红。
    status: PENDING
  - id: EC-05
    criterion: >-
      **一次性清账**：本轮之前因 amend 产生的 dead sha 逐条登记进豁免表（有则登记并写明
      原因），**不批量改写历史记录**。若无 dead sha，豁免表为空且判据显式断言「空表」。
    verify: >-
      豁免表每条都有非空理由；反证：删理由 ⇒ 红；反证：豁免表条目指向一个**真祖先**
      ⇒ 红（豁免只用于真 dead 的）。
    status: PENDING
  - id: EC-06
    criterion: >-
      **收口**：先翻终态 + 复检定稿 → 全量 m0 + witness + **record witness** →
      一次批次 push → record-only 回填 run id；`verify_goal123_closeout.py` 0 FAIL；
      两树 `sha256` 相同；台账有结论与 `actions/runs/<id>`。
    verify: >-
      验证器 0 FAIL；远端 tip 解析为终态；反证：远端 tip 非终态 / 台账缺一项 ⇒ 红。
    status: PENDING
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - 禁止 git commit --amend / git rebase / git push --force（改写已落地提交）
    - 把 sha 写进承载它的那次提交（那正是本轮要消灭的环）
    - 靠删判据或放宽断言来让见证收窄「看起来没降覆盖面」
    - git add -A（并发工作树；只加显式路径）
    - 伪造或夸大验证证据（未实跑不得记 PASS）
    - 加宿主 bash / shell / docker socket / host home
    - 改 `REVIEW_SCORE >= 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项
    - 新增域实体 / migration / `ResourceType` 成员 / 预算端口
escalation_triggers:
  - 收窄 m0 见证会让某条既有判据失去受判对象（覆盖面下降）且无法用记录见证补回
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
  - 另一个窗口正在提交且工作树冲突（本轮的实测形态）
child_plans:
  - .cursor/plans/tasks/PLAN-20261202-128-two-phase-commit-and-two-layer-witness.md
memory_entries: []
---

# GOAL-20261202-123 — 记账不再自指

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。用户报告的现象是「一直反复的提交代码」，本轮把它的
**两个独立成因**都定位到具体代码行，并只修机制与散文。

**建档依据（2026-12-02 实测，file:line）**

### 环一：sha 写进自己的内容 ⇒ 只能 amend

| 事实 | 落点 |
| --- | --- |
| 判据**已经**豁免 HEAD（结构必然：提交的哈希写不进它自己携带的内容） | `tests/tooling/goal_commit_chain.py:145-165`（`:164` 的 `sha != head`） |
| 判据**已经**豁免 record-only（按**内容**判，不是主题措辞） | `goal_commit_chain.py:126-142`（`_RECORD_PREFIX = ".cursor/"`，`:44`） |
| 台账 → 日志是**单向**（`ledger ⊆ log`） | `tests/tooling/test_goal_ledger_covers_every_commit.py:174-190` |
| 只认反引号里的 `[0-9a-f]{7,40}`，且只认 `commits` 列 | 同上 `:61-62`、`:152-155`、`:165` |
| **散文没写「回填提交不列自己」** | `.cursor/plans/goals/README.md:117`（「GOAL 记录 commit 列表」）、`:194`（列契约）、`:167-174`（回填规则） |
| `covered_by == 本行提交` 已被明确禁止 | `tools/check_ledger_run_attribution.py:190-193`（「一个提交装不下自己的哈希」） |

⇒ **机制上两段式已经合法**（GOAL-099 就是那个形态：`GOAL-20261028-099:252` 记着「补一行
就多出一个非 HEAD 提交」）。缺的是散文没把这个形态**写成默认**，于是执行者为让内容里的
sha 等于承载它的提交，反复 amend。

### 环二：见证覆盖整个 `.cursor/` ⇒ 任何记录写入都让它失效

| 事实 | 落点 |
| --- | --- |
| 受判面含 `.cursor/` | `tools/run_m0_with_witness.py:53-69` |
| 只排除见证文件自身两个路径 | `:76-79`（`SELF_REFERENTIAL`） |
| 实测受判面 **10,762** 个文件：`goals/**` 888、`rechecks/**` 772、`tasks/**` 752 | 现场统计 |
| 判据比**内容**、HEAD 不参与 | `tests/tooling/test_m0_witness_matches_the_tree.py:91-136` |
| 收口顺序要求「翻终态 + 复检定稿」在 m0 **之后** | `README.md:122-127`、`LOCAL_GATE_PROTOCOL.md:112-115` |

⇒ **提交不失效，写记录才失效**；而收口顺序把两次记录写入排在封存之后 ⇒ 必然再跑一次
全量 m0（16–20 分钟）。

### 没有 hook 在提交（这条要写进记录，避免下次再去找）

| 事实 | 落点 |
| --- | --- |
| `.git/hooks/` 只有 `*.sample` | 现场列目录 |
| `snapshot_commit.py` 自陈「never stages, commits, pushes」 | `.cursor/hooks/snapshot_commit.py:4` |
| `shell_guard.py` **禁止** `git add -A` | `.cursor/hooks/shell_guard.py:44-45` |
| 治理**禁止** stop hook 里出现 `git commit|push` | `.cursor/skills/governance-check/scripts/validate.py:281-283` |
| `tools/` / `.github/` / `Makefile` 零 `git commit` / `--amend` | 全仓 grep |

⇒ 循环是**散文驱动**的，不是工具驱动的。修的地方是散文 + 一条新判据。

### 收窄见证的**硬约束**（建档实测，改变了实现细节）

| 事实 | 落点 |
| --- | --- |
| 记录面覆盖必须**按行为**取证，且判据**在门里** | `tests/architecture/python/test_record_face_is_covered_by_the_gate.py:1-30`、`:95-135` |
| framework 八项里**只有两项**直接读 `.cursor/plans` | `.cursor/skills/cursor-framework-check/scripts/run_all_checks.py:22-31` 的 `validate_bundle.py` 与 `governance-check/validate.py` |
| 记录面判据还散在 `tests/architecture/python` | `test_reproducibility_wording.py`、`test_record_face_is_covered_by_the_gate.py` 等 |

⇒ 记录见证**不是**「tests/tooling + 两个脚本」，必须把上面那些覆盖者一起跑；
否则收窄就成了**降覆盖面**。

**如实登记（不得读成已完成）**：

- **本轮不加产品能力**：只改散文、加一条判据、拆见证。
- **收窄 m0 见证是射程变更**：m0 不再证明「记录面在封存时也是绿的」；这一格由记录见证
  承担，两者**不得互相顶替**（写进三层表）。
- **记录见证跑得比 m0 快但覆盖窄**：它只跑记录面相关的 check，不跑产品测试。
- **并发风险（本轮实测）**：另一个窗口正在提交，且它刚跑完一次全量 m0 并更新了见证。
  本 GOAL 的建档写入会**让那枚见证失效** —— 这正是 EC-03 要消灭的现象。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界（本轮加强）**：

- 只改 `.cursor/` 的 record-only 提交不进台账义务；
- 记账提交主题**不带** `goal123`；
- **内容提交不写自己的 sha**；回填提交**不列自己**；
- **禁止 `amend`**（用追加提交代替）。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次 + **记录见证**。

**收口顺序**：① 记录定稿（**含**翻终态 + 复检定稿）→ ② 全量 m0 + witness →
③ 记录见证 → ④ `git pull --ff-only` → ⑤ `git push origin main` →
⑥ 轮询该批 tip 的八 job → ⑦ **回填 run id**（record-only，不列自己）。

## 单 cycle SOP

① derive：从剩余 EC 圈定最小可独立验收主题 → 写子 PLAN →
② 执行（每 WP 独立 commit，**只加显式路径**）→ ③ **本地验证（cycle 门，分钟级）**：
定向套件 + `ruff check` / `ruff format --check` / `mypy` + 规模门 → ④ 本地 commit（**不 push**）→
⑤ 本地收口：回写 EC 状态 / 迭代日志 / `child_plans` / `latest_recheck` / 状态历史 →
⑥ 未达终态则回到 ①（cycle+1）。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑见证 → 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；**不改产品迁就判据** |
| (ii) 环境资源型（超时 / flake / RSS 阈值） | `rerun-failed-jobs`；**绝不动阈值** |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal123` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：六条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + **记录见证覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 把记录面整块从所有门里移除 | 会降低覆盖面（`test_record_face_is_covered_by_the_gate.py` 会红） |
| 2 | 允许 `amend` 但加 hook 拦截 | 用户已选「散文 + 判据」；hook 可被 `--no-verify` 绕过 |
| 3 | 批量改写历史记录里的 dead sha | 改写历史记录；只登记不改写 |
| 4 | 把 `commits` 列改成自由文本 | 会让两向判据失去受判对象 |
| 5 | 产品代码 / 验收门 / 安全策略变更 | 不在射程 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | 见「CI 台账」 | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…06 全 PENDING | cycle 1 = WP-A 散文两段式（EC-01） |

## 状态历史

- 2026-12-02：建档（序 91）。用户报「反复提交」；两处根因逐条定位到 file:line
  （sha 自指 + 见证覆盖整个 `.cursor/`）；并实测确认**没有 hook 在提交**。
  建档期另抓到一条会改变实现细节的硬约束：记录面覆盖必须**按行为**取证且判据在门里
  （`test_record_face_is_covered_by_the_gate.py`），所以记录见证的射程不能只取
  `tests/tooling`。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-122 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-122 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-122 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-122 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-122 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-122 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期**零消费**；不得把它算作已有预算。
- `W-7`（承接 GOAL-122 的 `W-7`）`RoundLoop` 在产品组合根**零接线**，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-122 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-122 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-122 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-122 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-122 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-122 的 `W-13`）免费集合是**易变面**；tier 一变，读数必须重跑。
- `W-14`（承接 GOAL-122 的 `W-14`）L2 重入的**断点**未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-122 的 `W-15`）`failed_phase` 会把重入后缀里的 manuscript 任务失败
  记成 `report`；影响失败直方图的可读性。
- `W-16`（承接 GOAL-122 的 `W-16`）tier 里有两个**计价**模型是用户显式授权的例外。
- `W-17`（承接 GOAL-122 的 `W-17`）`report` 拒绝主签名包含「review point P1 carries no
  comparable content word ('-')」：改稿引用检查不可比。
- `W-18`（承接 GOAL-122 的 `W-18`）价目会随上游漂；未定价或过期时只保证 `UNKNOWN`。
- `W-19`（承接 GOAL-122 的 `W-19`）`run:` 面只对 `tool-output` / `tool-result` 开。
- `W-20`（承接 GOAL-122 的 `W-20`）会话 → run 归属是**进程内注册表**（按 `conversation.id`）。
- `W-21`（承接 GOAL-122 的 `W-21`）臂的实验 id 仍由 `run_id + 臂名` 派生。
- `W-22`（承接 GOAL-122 的 `W-22`）实验日志的 `run:` 来源走 `ExperimentExecutionRequest`。
- `W-23`（承接 GOAL-122 的 `W-23`）工具输出是**原始字节**（256 KiB 截断），内容级脱敏未做。
- `W-24`（承接 GOAL-122 的 `W-24`）修复回路只覆盖 **authored** 实验。
- `W-25`（承接 GOAL-122 的 `W-25`）提示词守卫只能抓「同一标题出现两次」，抓不到
  「同一内容换了标题」。
- `W-26`（承接 GOAL-122 的 `W-26`）EC-03 把缺块从 422 改成 plan 判负之后，API 的失败面变了。
- `W-27`（**本轮实测**）两枚见证**各自只证明一半**：m0 证产品面、记录见证证记录面；
  一个「产品 + 记录都改了」的提交需要两枚都新。这不是缺陷，但**必须写进三层表**，
  否则会被读成「跑了一枚就够了」。
- `W-28`（**本轮实测**）并发写者：另一个窗口在同一工作树上提交并跑 m0。
  本轮的建档写入会让它刚封的见证失效 —— 这是 EC-03 要消灭的现象，但也说明
  「多窗口共用一个工作树」本身没有互斥。是否要加工作树租约，需单独拍板。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做。
- `U-2` L2 的「改动质量」不判。
- `U-3` 竞品对照只到机制层。
- `U-4` 不判 authored 实验的科学质量。
- `U-5` 不做远程/HPC 执行面。
- `U-6` `git.diff` 工具面不放开。
- `U-7` 不做成本告警/预算硬停。
- `U-8` 不做提示词的内容级去重。
- `U-9` 不做多窗口工作树互斥（`W-28`）。

### 声称边界

- `R-1` **不宣称「提交次数降到零」**：两段式仍是两次提交（内容 + 回填）。
- `R-2` **不宣称覆盖面不变**：m0 见证的覆盖面**确实变小了**，由记录见证补；
  两者合起来覆盖，但任何单一枚都不再覆盖全部。
- `R-3` **不宣称项目安全**。
- `R-4` **不宣称死 sha 判据能抓所有 amend**：它抓的是「记录里出现了历史中不存在的 sha」；
  若 amend 后没改内容里的 sha，它抓不到（那也不会造成循环）。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。结论列**不得**留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| （建档提交） | —（未推送；批次收口统一推送） | —（未推送） | GOAL-123 建档 + 子 PLAN + MAINLINE 序 91 |
