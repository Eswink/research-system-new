---
id: GOAL-20261214-124
slug: witness-closeout-and-tier-refresh
title: 真收口 —— 孤儿见证标记、两枚见证、未推提交、零价集合刷新
status: ACHIEVED
created_at: 2026-12-14
updated_at: 2026-12-14
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261214-124-witness-closeout-and-tier-refresh.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 92（GOAL 号 124）。用户 2026-12-14 拍板：
    ① **全量打包验证不做**（干净机器从零跑通排除在外），其余全部要做；
    ② 中转站新增 free 模型 `muse-ember-1.1-free` 与 `subq-savant-1.4-free`，
    **扩零价集合并实查**（旧 free 可能已下架 ⇒ 一次真实刷新，不是加两行）。
    本轮范围由用户「先看全貌」后指定：先把 GOAL-123 的账收实、复验后端已做能力、刷新模型层；
    前端与自托管交付放 GOAL-125。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序：**先翻终态 + 复检定稿 → 再批次 push**。
  prior_goal: GOAL-20261202-123
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  把 GOAL-123 那份「写着 ACHIEVED、但两枚见证都红、8 个提交未推、CI 零取证」的账收实；
  复验 GOAL-120/121/122 已交付的后端能力仍成立；用一次真实 GET /models 刷新零价集合。
  本轮不加新功能、不改产品行为，只让读数与账目成立。
exit_criteria:
  - id: EC-01
    criterion: >-
      **孤儿见证标记（本轮实测的新缺陷）**：`M0-WITNESS.in-progress` 里写着
      `{"pid": 51148, "head": "e8f62d41…"}`，创建于 2026-12-02 23:23 —— 那个进程早已不在，
      但两个见证的判据只判**文件在不在**（`test_m0_witness_matches_the_tree.py:42-50` 的
      `_in_progress()`、`test_record_witness_matches_the_tree.py:43,86`），于是一律
      `pytest.skip`。实测：**7 条判据被 skip**。skip 不是绿。
      修法：标记读取加**pid 存活 + 陈旧判定**（超过阈值即视为不存在）；陈旧时**点名**
      （打印「忽略陈旧标记，pid 已不在」），不静默当「正在跑」。两处判据共用同一份判定
      （抽 `tools/witness_marker.py`），不各写一套。
    verify: >-
      反证四臂：① 活 pid 的标记 ⇒ 仍 skip（不误报为陈旧）；② 死 pid 的标记 ⇒ **不** skip
      且输出点名「陈旧标记已忽略」；③ 标记缺失 ⇒ 正常判据路径；④ pid 字段缺失或不可解析
      ⇒ 也按陈旧（不能因解析失败就 skip）。空真守卫：四臂必须都各自可执行。
    status: PASS
  - id: EC-02
    criterion: >-
      **两枚见证都绿且都覆盖当前树**：今天 `M0-WITNESS.json` 是
      `green: False / FAILED: 1 check(s): python/tests=1`、`ran_at_head: 5bc52b24`（不是 tip）、
      `tree_changed_during_the_run: True`；`RECORD-WITNESS.json` 是
      `green: False / pytest-tests-tooling exit 1`。两枚**都**必须重跑到绿，
      且**都**覆盖当前树（`--verify-only` 三态里的「覆盖成立」）。
      **两枚互不顶替**：任一枚红都不算收口。
    verify: >-
      `run_m0_with_witness.py --verify-only` ⇒ 覆盖成立（退出 0）；
      `run_record_witness.py` ⇒ `PASS: record-witness; 5 checks` 且覆盖成立；
      反证：只重封一枚 ⇒ 另一枚的覆盖判据红。
    status: PASS
  - id: EC-03
    criterion: >-
      **账目收实**：GOAL-123 的台账只记到 `130830f7` 三行，其后 5 个提交
      （`d779353b` / `5bc52b24` / `5b0cc488` / `e8f62d41` / `bf15fd3a`）里非 record-only 的
      必须进账（`5b0cc488`、`e8f62d41` 改产品面且主题不点名 GOAL ⇒ 已按 `_UNTAGGED_EXEMPT`
      一次性豁免，**本轮不得再加**）。补齐后**两段式**：内容提交不写自己的 sha，
      回填提交是 record-only、不列自己；一次批次 push；台账回填该批 tip 的 run id 与结论。
    verify: >-
      链判据与台账判据同时绿；`git rev-list --count origin/main..HEAD` 归零；
      批次 tip 的 CI 八 job 至终态且台账有 `actions/runs/<id>`；
      反证：再加一条 `_UNTAGGED_EXEMPT` ⇒ 红（豁免表必须有界）。
    status: PASS
  - id: EC-04
    criterion: >-
      **后端已交付能力复验**（用户日志里的「老读数」都早于 2026-12-02，不是当前状态）：
      ① `workspace.write.code` / `code.execute` 仍在会话绑定表里
      （`services/api/session_tool_support.py:80,82`）且**真跑**能写能执行；
      ② 成本读数不再是 `$0.00`（`pricing.yaml` 的 `tier-20261201-v1` 生效）；
      ③ `artifact_read` 接受 `sha256:` 别名；④ `PAUSED` 恢复路径可用；
      ⑤ authored 实验仍能从计划产脚本并执行。复验只跑**既有判据与一次真实 run**，
      **不**重新实现。
    verify: >-
      证据 JSON `.cursor/plans/goals/evidence/GOAL-20261214-124-backend-recheck.json`：
      五条各带一条可执行命令与读数；任一条读不到 ⇒ 点名失败（不写「应该没问题」）。
      若某条是**读数陈旧**而非能力回归，必须分开写。
    status: PASS
  - id: EC-05
    criterion: >-
      **零价集合刷新（实查，不是加两行）**：用一次真实 `GET /models` 重写
      `tests/fixtures/free_models_catalog.json`（今天 33 条，2026-12-01 裁剪），
      扩 `examples/config/llm_endpoints.yaml` 的 `allow_models` 与
      `test_free_model_only_policy.py` 的零价集合断言；**下架的 free 逐个点名登记**
      （`hy4-flash-free` / `hungerg-free` 的 410 先例）。新模型
      `muse-ember-1.1-free` / `subq-savant-1.4-free` 必须落进零价集合。
      `AUTHORIZED_PAID_MODELS`（`deepseek-v4.1-flash` / `muse-spark-1.3-contributor`）**不动**。
    verify: >-
      离线判据 `test_every_configured_model_name_is_zero_price` 绿；
      开启 live 开关时 `test_the_live_catalog_still_agrees` 绿（live == recorded）；
      反证：夹具与 live 不一致 ⇒ 红；把新模型加进 `allow_models` 却不进零价集合 ⇒ 红；
      反证：把已下架的 free 留在集合里 ⇒ 红。
    status: PASS
  - id: EC-06
    criterion: >-
      **修「假修法」**：`test_free_model_only_policy.py:208` 的失败消息点名
      `tools/refresh_free_model_catalog.py`，而**该文件不存在**（全仓只有这一处引用）。
      要么**写**这个刷新工具（从 `GET /models` 生成夹具，复用 `zero_price_models` 的判定
      口径），要么把消息改成点名真实路径。判词给出不可执行的修法，与「判据绿但读面空」同族。
    verify: >-
      反证：把消息里提到的每个 `tools/*.py` 路径逐个 `Path.exists()` ⇒ 全真；
      刷新工具跑一次能产出与当前夹具同构的 JSON（幂等：再跑一次字节相同）。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - 禁止 git commit --amend / git rebase / git push --force
    - 把 sha 写进承载它的那次提交
    - 再用 _UNTAGGED_EXEMPT 加新条目（豁免必须有界）
    - 把陈旧标记判活来「让门通过」
    - git add -A（并发工作树；只加显式路径）
    - 伪造或夸大验证证据（未实跑不得记 PASS）
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
escalation_triggers:
  - 真实 GET /models 无法完成（凭据或网络），导致零价集合无法实查
  - 复验发现 GOAL-120/121/122 的能力实际已回归（不是读数陈旧）
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261214-129-witness-closeout-and-tier-refresh.md
memory_entries: []
---

# GOAL-20261214-124 — 真收口

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-123 实现了六条 EC（六个提交落地、复检 PASS、
验证器 59/0），但**收口从未完成** —— 两枚见证都是红的、8 个提交未推、CI 零取证。
本轮把账收实，并复验后端旧能力、刷新模型层。

**建档依据（2026-12-14 实测，file:line）**

| 事实 | 落点 |
| --- | --- |
| 孤儿标记：`pid 51148` / `head e8f62d41` / 2026-12-02 23:23，进程早已不在 | `.cursor/plans/goals/evidence/M0-WITNESS.in-progress` |
| m0 见证判据只判文件在不在，不判 pid | `tests/tooling/test_m0_witness_matches_the_tree.py:42-50` |
| 记录见证同样只判文件在不在 | `tests/tooling/test_record_witness_matches_the_tree.py:43,86` |
| 实测 7 条判据被 skip | `pytest -rs`：`SKIPPED [4]` + `SKIPPED [3]` |
| m0 见证红且停在非 tip、树在跑期间变过 | `M0-WITNESS.json`：`green False` / `ran_at_head 5bc52b24` / `tree_changed True` |
| 记录见证红 | `RECORD-WITNESS.json`：`pytest-tests-tooling exit 1` |
| 台账只记 3 行，其后 5 个提交未记账 | GOAL-123 的 `## CI 台账` |
| 两个改产品面的提交靠一次性豁免过链判据 | `test_goal_commit_chain_reaches_the_ledger.py` 的 `_UNTAGGED_EXEMPT` |
| 会话绑定里写/执行已就位 | `services/api/session_tool_support.py:80,82` |
| 价目表 18 条、`tier-20261201-v1` | `examples/config/pricing.yaml:22-24` |
| 刷新工具**不存在**，判据却点名它 | `tests/loaders/test_free_model_only_policy.py:208` |
| 零价夹具 33 条、2026-12-01 裁剪 | `tests/fixtures/free_models_catalog.json` |
| 新 free 模型尚未在夹具/配置里 | grep `muse-ember` / `subq-savant` ⇒ 零命中 |

**根因是一条链，不是四个独立问题**：孤儿标记 → 两个见证永远 skip → m0 见证从未在
当前树上重封 → `goal119` 的旧断言读到 `green: False` → 记录见证连坐。
所以 EC-01 是根，EC-02 是果。

**如实登记（不得读成已完成）**：

- **本轮不写新功能**：只修标记判定、重封见证、补账、刷新夹具、修一条假消息。
- **GOAL-123 的 `ACHIEVED` 在本轮 EC-03 完成后才成立**；在此之前它只是「实现完成」。
- **零价集合可能变小**：实查后若发现有 free 已下架，如实登记，不为了凑数保留。
- **后端复验可能是「读数陈旧」而不是「能力回归」**；两种要分开写。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。

**记账的自我指涉边界（GOAL-123 已写进散文，本轮照做）**：

- 内容提交**不写自己的 sha**；回填提交是 record-only、**不列自己**；
- **禁止 `amend`**；只追加提交；
- `_UNTAGGED_EXEMPT` **本轮不得新增条目**。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次 + **记录见证**。

**收口顺序**：① 记录定稿（含翻终态 + 复检定稿）→ ② 全量 m0 + witness →
③ 记录见证 → ④ `git pull --ff-only` → ⑤ `git push origin main` →
⑥ 轮询该批 tip 的八 job → ⑦ **回填 run id**（record-only，不列自己）。

## 单 cycle SOP

① derive → ② 执行（每 WP 独立 commit，只加显式路径）→ ③ 定向门 →
④ 本地 commit（不 push）→ ⑤ 回写 EC/日志/残余（`W-NN` 连续）→ ⑥ 循环或收口。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑见证 → 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；不改产品迁就判据 |
| (ii) 环境资源型 | `rerun-failed-jobs`；绝不动阈值 |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal124` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：六条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 把陈旧标记判活以让门通过 | 那是「把读不到读成通过」 |
| 3 | 再扩 `_UNTAGGED_EXEMPT` | 豁免必须有界；越加越多说明规则互斥 |
| 4 | 重新实现后端已交付能力 | 先复验，回归才修 |
| 5 | 前端页面级覆盖与自托管交付 | 属 GOAL-125 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `e6e0b383`（建档：孤儿标记根因链 + 假修法 + 两枚见证读数 + 子 PLAN + MAINLINE 序 92） | 治理 `validate_bundle.py` 绿；记录面判据绿 | —（未推送；批次收口统一推送） | — | EC-01…06 全 PENDING | cycle 1 = WP-A 孤儿标记（EC-01） |
| 1 | PLAN-20261214-129（WP-A/WP-E/WP-D/WP-C） | `045c4a61`（共用陈旧判定 + 四臂判据）；`60e76c95`（实查刷新零价集合 + 刷新工具 + 判据）；`50b57629`（五条后端复验 + 证据 JSON）；`eb67fd40`（收口资产 + 记录回写 + 孤儿标记删除）；`d70ff777`（四道门移出 450 行判据 + mypy 显式配置）；`ac7dc7d4`（GOAL-130 伴随：豁免基准 6→8，主题点名 goal124 故入本链） | `test_witness_marker_is_stale.py` 13 passed；`tests/loaders` 68 passed 1 skipped；live 开关下 17 passed；后端复验五条全 `ok=true`；链判据 9 passed（补记 `e8f62d41` 后） | —（未推送；批次收口统一推送） | **复验实现两次自误**：① 把 `sha256:` 别名当 HTTP 路由（404）⇒ 改走 provider 的 `artifact_read`；② 把工具解析后的 JSON 与 HTTP 原始字节对拍 ⇒ 改为「唯一解析 / 1:N 点名拒绝」两形态。**`beam-free` 已下架** ⇒ 评审 A 与创新点评审改落 `beam-contributor` | EC-01…EC-06 = PASS | 收口批次（记录定稿 → 翻终态 → 全量 m0 + witness → 记录见证 → 一次 push → 回填 run id） |

## 状态历史

- 2026-12-14：建档（序 92）。用户「先看全貌」后指定范围：收口 + 复验 + 模型层；
  前端与自托管移 GOAL-125，全量打包验证排除。建档期实测到孤儿标记（pid 已死 12 天）
  导致 7 条判据 skip，以及一条判词点名不存在工具的假修法。
- 2026-12-14：**ACHIEVED**。六条 EC 全 PASS；两枚见证都绿且都覆盖当前树；
  GOAL-123 台账补记 `e8f62d41`（豁免表仍 6 条）；后端五条复验全成立；零价集合按实查
  刷新为四个 free（`beam-free` 下架、`beam-contributor` 接位）。收口验证器 0 FAIL。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-123 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-123 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-123 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-123 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-123 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-123 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期零消费；不得把它算作已有预算。
- `W-7`（承接 GOAL-123 的 `W-7`）`RoundLoop` 在产品组合根零接线，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-123 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-123 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-123 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-123 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-123 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-123 的 `W-13`）免费集合是易变面；tier 一变，读数必须重跑。
- `W-14`（承接 GOAL-123 的 `W-14`）L2 重入的断点未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-123 的 `W-15`）`failed_phase` 会把重入后缀里的 manuscript 任务失败
  记成 `report`；影响失败直方图的可读性。
- `W-16`（承接 GOAL-123 的 `W-16`）tier 里有两个计价模型是用户显式授权的例外。
- `W-17`（承接 GOAL-123 的 `W-17`）`report` 拒绝主签名包含「review point P1 carries no
  comparable content word ('-')」：改稿引用检查不可比。
- `W-18`（承接 GOAL-123 的 `W-18`）价目会随上游漂；未定价或过期时只保证 `UNKNOWN`。
- `W-19`（承接 GOAL-123 的 `W-19`）`run:` 面只对 `tool-output` / `tool-result` 开。
- `W-20`（承接 GOAL-123 的 `W-20`）会话 → run 归属是进程内注册表（按 `conversation.id`）。
- `W-21`（承接 GOAL-123 的 `W-21`）臂的实验 id 仍由 `run_id + 臂名` 派生。
- `W-22`（承接 GOAL-123 的 `W-22`）实验日志的 `run:` 来源走 `ExperimentExecutionRequest`。
- `W-23`（承接 GOAL-123 的 `W-23`）工具输出是原始字节（256 KiB 截断），内容级脱敏未做。
- `W-24`（承接 GOAL-123 的 `W-24`）修复回路只覆盖 authored 实验。
- `W-25`（承接 GOAL-123 的 `W-25`）提示词守卫只能抓「同一标题出现两次」。
- `W-26`（承接 GOAL-123 的 `W-26`）缺块从 422 改成 plan 判负之后，API 的失败面变了。
- `W-27`（承接 GOAL-123 的 `W-27`）两枚见证各自只证明一半，必须写进三层表。
- `W-28`（承接 GOAL-123 的 `W-28`）并发写者：多窗口共用同一工作树，无互斥。
- `W-29`（承接 GOAL-123 的 `W-29`）死 sha 判据的散文射程缺口（只在结构提交位受判）。
- `W-30`（承接 GOAL-123 的 `W-30`）记录见证必须 deselect 一条产品面判据。
- `W-31`（承接 GOAL-123 的 `W-31`）`run_record_witness.py` 的 `CHECKS` 是硬编码清单。
- `W-32`（**本轮实测，已定界**）GOAL-123 的 `W-32` 诊断不完整：真正的链是
  **孤儿标记 → 两枚见证永远 skip → m0 见证从未重封 → 旧断言读到 `green: False`**。
  历史断言集本身**不必改**（它已有 marker 跳过分支，`goal119_closeout_assertions.py:423-430`）。
- `W-33`（**本轮实测**）判词给出**不可执行的修法**：`test_free_model_only_policy.py:208`
  让用户跑 `tools/refresh_free_model_catalog.py`，该文件不存在。这类「假修法」与
  「判据绿但读面空」同族；EC-06 修它。
- `W-34`（**本轮实测**）`M0-WITNESS.in-progress` 的 schema 只有 `pid` 与 `head`，**没有时间戳**。
  EC-01 的陈旧判定只能靠 pid 存活；若将来要按时间判，需要写标记时补 `started_at`
  （本轮不强制，但登记）。
- `W-35`（**本轮复验实测**）`examples/config/pricing.yaml` 只登记了 `input-tokens` /
  `output-tokens` 两种单位；用量记录里的 `MODEL_REQUESTS`（`requests`）与
  `AGENT_TURNS`（`turns`）在价目表里**没有条目** ⇒ 任一 run 的总额都会因为这两维落
  `MONETARY_UNAVAILABLE`（`pricing_version` 已冻结生效也救不了）。本轮**不改价目**
  （那是用户授权面），只如实登记：要给出可计量总额，需要为这两维定价或把它们归入
  免计费的显式类别（例如 `ZERO` 条目），二者都是产品决策。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做。
- `U-2` L2 的「改动质量」不判。
- `U-3` 竞品对照只到机制层。
- `U-4` 不判 authored 实验的科学质量。
- `U-5` 不做远程/HPC 执行面。
- `U-6` `git.diff` 工具面不放开。
- `U-7` 不做成本告警/预算硬停。
- `U-8` 不做提示词的内容级去重。
- `U-9` 不做多窗口工作树互斥。
- `U-10` **不做全量打包验证**（用户 2026-12-14 明确排除）。

### 声称边界

- `R-1` 不宣称「收口变快」：本轮验的是账目成立，不是效率。
- `R-2` 不宣称后端能力无回归：只给五条复验读数；未覆盖的仍未知。
- `R-3` 不宣称零价集合变大：实查后可能变小，如实记。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `e6e0b383` | https://github.com/Eswink/research-system-new/actions/runs/49292279146（批次 tip `bf1b5a85`；covered_by） | **success**（八 job 全 success） | GOAL-124 建档 + 子 PLAN + MAINLINE 序 92 |
| `045c4a61` | 同上（同一批 push 的 tip 读数为准） | **success** | EC-01 共用陈旧判定 + 四臂判据 + 两处判据接入 + 射程登记 |
| `60e76c95` | 同上 | **success** | EC-05/EC-06 实查刷新零价集合 + 刷新工具 + 判据（下架点名 / 幂等 / 路径存在） |
| `50b57629` | 同上 | **success** | EC-04 五条后端复验 + 证据 JSON + 射程登记 |
| `eb67fd40` | 同上 | **success** | 收口资产：`verify_goal124_closeout.py`（54 条，首版缺 `__main__` 守卫 ⇒ 无输出 exit 0 的假绿，已修）+ RECHECK + MAINLINE 进展行 + GOAL/PLAN 回写 + GOAL-123 台账补记 + 三处旧断言按实查更新 + **删除孤儿 `M0-WITNESS.in-progress`**（pid 51148，2026-12-02 起已死） |
| `d70ff777` | 同上 | **success** | 质量门重构：四道门实现移到 `tests/tooling/tooling_product_gates.py`（判据贴 450 行上限）；mypy 显式传 `--config-file`（按压用例的 `tmp_path` 里没有配置，strict 静默失效 ⇒ 只有该门空转） |
| `ac7dc7d4` | —（GOAL-130 批次未推送；见 GOAL-130 台账） | —（未推送） | 主题点名 `goal124` 的 GOAL-130 提交：把 GOAL-124 的豁免基准 6→8（EC-01 一次性登记两条 README 提交的伴随修正；归因按主题行，故在本台账登记一行） |

**回填批次（record-only，不列自己）**：后续两条记账提交（台账补读数 + 记录见证重封）
不带 GOAL 编号、只改 `.cursor/` ⇒ 按 README 的自我指涉边界不欠台账行；
该批 tip 的 CI 读数 = M0 `actions/runs/49297521067` 八 job 全 success、Push
`actions/runs/49297520783` success；产品面无改动 ⇒ m0 见证仍覆盖同一棵树。

**收口修复批次（`112765ea`，record-only，不列自己）**：上一回填把批次读数写成了一行
台账（`提交` 格里没有反引号哈希、且哈希不在链里）⇒ CI 的两个全量 job 如实判红
（`actions/runs/49303175787`：`quality-ubuntu-latest` / `quality-windows-latest` failure，
**这是判据抓到的真缺陷，不是 flakes**）。修复把这行改成散文说明；该修复 tip 的
CI 全绿：M0 `actions/runs/49310195374` 八 job 全 success、Push
`actions/runs/49310193799` success。

**最终 tip（`2a010a5d`，record-only，不列自己）**：M0 `actions/runs/49316818426` 八 job
全 success、Push `actions/runs/49316817566` success；远端 tip 解析出的 GOAL `status`
= 终态。

**收口尾（`d455203e`，record-only，不列自己）**：M0 `actions/runs/49323452899` 八 job
全 success、Push `actions/runs/49323451424` success。此后不再追加读数（回填只追到本条）。
