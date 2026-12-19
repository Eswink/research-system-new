---
id: GOAL-20261218-130
slug: witness-truth-and-agent-leap
title: 见证如实与 Agent 再跃迁 —— 修红见证与 W-15、验收强制引用上一轮检索、判词改写下一轮、Command Code 实测升格、跨 run data_artifact
status: ACHIEVED
created_at: 2026-12-18
updated_at: 2026-12-19
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261218-130-witness-truth-and-agent-leap.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 98（GOAL 号 130）。用户 2026-12-18/19 要求：先修复上轮发现的问题，然后让科研系统更好；
    拍板：① W-15 改用精确 DP 作为封顶值；② 「更好」四项全做：验收强制引用上一轮检索、
    判词改写下一轮计划/立题、Command Code 能力实测升格、跨 run data_artifact。
    沿用全权限预授权；本地优先 · 批次推送：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261217-129
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  先修上轮发现的红见证与 W-15，再让科研系统更强：验收强制引用上一轮检索、判词改写下一轮
  立题、Command Code 能力实测升格、跨 run data_artifact。
exit_criteria:
  - id: EC-01
    criterion: >-
      **修红见证（真绿，不手改）**：今天 `.cursor/plans/goals/evidence/RECORD-WITNESS.json`
      是 `green: false`、`terminal_line: FAILED: record-witness; failed checks: pytest-tests-tooling`、
      `ran_at_head: e32cf9b2`；而最后一条 record-only 提交 `99f7eb73` **手改了见证里的指纹与
      head** 让 `--verify-only` 报覆盖成立；`f7b763a7` 封见证时就已是红的。红的根因是
      `tests/tooling/test_goal_commit_chain_reaches_the_ledger.py` 的两个用例点名两条
      README-only 远端提交 `79c0ae32`、`26129fec`（2026-12-17 由另一身份推上 `origin/main`，
      主题无 GOAL 编号，不在 `_UNTAGGED_EXEMPT`；CI 浅克隆 skip 该判据 ⇒ CI 绿本地红）。
      要求：① 在 `test_goal_commit_chain_reaches_the_ledger.py` 的 `_UNTAGGED_EXEMPT` 按既有
      先例（`1cfb74aa` 等）登记 `79c0ae32`、`26129fec` 两条，理由写明（已推远端、不能重写
      历史、README-only、不属任何 GOAL）；② **重跑** `tools/run_record_witness.py` 拿到真
      `green: true`、`PASS: record-witness; 5 checks`；③ 加判据禁止手改见证：`RECORD-WITNESS.json`
      的 `terminal_line` 为 PASS 时 `green` 必为 true，且 `fingerprint_after.head` 与该见证覆盖
      时的 HEAD 自洽（手改后重算必然对不上）。
    verify: >-
      反证：把豁免行删掉 ⇒ 两用例红；手改 `green` 而 `terminal_line`/指纹不变 ⇒ 判据红；
      `run_record_witness.py --verify-only` 报覆盖成立且见证 `green=true`。
    status: PASS
  - id: EC-02
    criterion: >-
      **见证绿成为收口硬门**：今天 `test_record_witness_matches_the_tree.py` 对 `green:false`
      只「照实报告」，收口验证器与 `tools/closeout_recheck_assertions.py` 的
      `standard_verdicts`（`:344-361`）都不查 `green` ⇒ 「红见证 + 手改指纹」仍可被收口判成
      达成。要求：`standard_verdicts` 新增两条判词 `record-witness-is-green`
      （`RECORD-WITNESS.json` 的 `green is True` 且 `terminal_line` 为 PASS）与
      `m0-witness-is-green`（`M0-WITNESS.json` 的 `green is True`）；并加一条判据断言这两个
      判词在 `standard_verdicts` 里（防被悄悄删）；既有各 GOAL 的收口验证器在新判词下重跑
      必须仍全过（若有旧见证红，按事实修绿或如实登记）。
    verify: >-
      反证：合成 `green:false` 的见证 ⇒ 判词 FAIL；删判词 ⇒ 判据红；现有
      `verify_goal120…129_closeout.py` 重跑不因新判词出现 FAIL。
    status: PASS
  - id: EC-03
    criterion: >-
      **W-15 改用精确 DP 作封顶**：`packages/application/protocol_compile/back_edges.py`
      的 `worst_case_phases` 今天取 goto 感知闭式上界（旗舰 48），而按 `(相下标, 各回边
      剩余额度)` 记忆化 DP 的精确值是 32；GOAL-129 EC-01 原文要求两者相等但未成立。
      要求：① 封顶值（超 `MAX_PROTOCOL_PHASES=64` 判 `BACK_EDGE_PHASE_CEILING` 的那个数）
      改为精确记忆化 DP（旗舰 **32**）；② 闭式上界降为旁证读数（仍可查 `upper_bound`）；
      ③ 递推与终止性写进 docstring（每次重入消耗一份额度 ⇒ 状态有限）；④ 同步既有断言
      （旗舰 60→48→32）、`tests/contracts/test_protocol_back_edges.py` 的 6/64 边界、
      `docs/architecture/NESTED_LOOPS.md`、旧乘积公式注释。
    verify: >-
      反证：构造 DP 超 64 的协议 ⇒ 点名 `BACK_EDGE_PHASE_CEILING`；构造「闭式 ≤64 但 DP >64」
      的协议 ⇒ 仍须拒（证明封顶取 DP 更紧）；单回边时 DP 与旧式逐字相同（6 / 64 两臂不动）。
    status: PASS
  - id: EC-04
    criterion: >-
      **验收强制引用上一轮检索**：`research_question_proposal` 的 purpose 已要求「若给
      PRIOR RETRIEVAL 至少引用一条」（`examples/contracts/task_contracts.yaml:1098-1101`），
      但 `acceptance_criteria` 只有 `ARTIFACT_EXISTS: research_question`（`:1123-1125`）⇒
      零引用不会判负。要求：新增验收判据 `PRIOR_RETRIEVAL_CITED`（新 `AcceptanceCriterionType`
      + schema + 求值器，或等效的可判结构；选型写理由）：当本 run 的 `prior_retrieval` 有
      条目时，`research_question` 交付物正文必须至少包含其中一条标识符（逐字、大小写不敏感），
      否则判负并点名缺哪一条；无上一轮 / 空集合 ⇒ **不适用**通过并记理由（不空真、不误杀）；
      `research_question_proposal` 合约声明它。
    verify: >-
      反证：有材料但零引用 ⇒ 判负；无上一轮 ⇒ 不适用带理由；改上一轮制品标识符 ⇒ 判负随之
      变化；未声明该判据的合约行为逐字不变。
    status: PASS
  - id: EC-05
    criterion: >-
      **判词改写下一轮计划/立题（阶梯「复检」下一级）**：`review_outcome` 已把上一轮判词 /
      分歧装进下一轮会话提示词（`packages/application/run_orchestration/review_outcome.py:304-317`），
      但「模型据此真的改了立题或计划」无判据。要求：新增验收判据 `PRIOR_REVIEW_ADDRESSED`：
      下一轮（同一 program）的 `question` 相，若上一轮有可归因判词（`review_outcome` 有条目），
      立题交付物必须至少引用其中一条可归因锚点（评审点编号 `P<n>` / `verdict_id` / 判词正文
      实词重叠 —— 取一的可判口径写进 docstring）；无上一轮判词 ⇒ 不适用通过并记理由。
    verify: >-
      反证：有判词但零回应 ⇒ 判负；摘掉 `review_outcome` 读取器 ⇒ 不适用带理由（不是静默）；
      改上一轮判词 ⇒ 判据输入随之变化；未声明该判据的合约行为逐字不变。
    status: PASS
  - id: EC-06
    criterion: >-
      **Command Code 能力实测升格**：五个 `:free` 模型只声明 `CHAT`
      （`examples/config/models.yaml:176-208`，W-13），`commandcode_free` 只进
      `research_fast.fallback`。要求：对五个 `:free` 模型做只读 probe（`GET /v1/models` 确认
      在列 + 一次最小 chat completion 看 `tool_calls` 与 `response_format: json_schema` 是否
      被支持，结果落证据 JSON，**不打印凭据**）；按实测把通过的模型在 `models.yaml` 补齐
      对应能力声明（`TOOL_CALLING_NATIVE` / `STRUCTURED_OUTPUT_NATIVE`），未通过的保持只声明
      `CHAT` 并登记原因；只有通过工具调用的模型才允许进入 `research_fast_tools` 类 profile
      候选（仍须：评审 profile 不引用、`AUTHORIZED_PAID_MODELS` 不动）。
    verify: >-
      反证：代理不可达 ⇒ 点名 skip（不假装通过）；能力声明与实测不符 ⇒ 判据红；评审 profile
      引用 commandcode ⇒ 判据红。
    status: PASS
  - id: EC-07
    criterion: >-
      **跨 run `data_artifact`**：`experiment_design.data_artifact` 今天只接本 run 已落库制品
      （W-7）。要求：允许引用同一 program 上一轮 run 的已落库制品（`prior_run_id:artifact_id`
      形态或经与 `prior_retrieval` 同类读取器解析），执行前按 digest 校验 + 跨 run 归属点名
      （非同一 program ⇒ 拒）；结果进 `ExperimentRunSpec.input_digest`。
    verify: >-
      反证：他 program 的制品 ⇒ 点名拒；未知 / 坏 digest ⇒ 点名拒；无声明 ⇒ 零回归（既有
      本 run 路径逐字不变）。
    status: PASS
  - id: EC-08
    criterion: >-
      **收口证据与残余**：证据 JSON 落 `evidence/GOAL-20261218-130-live-readings.json`（红见证
      修复前后读数、见证绿门判词、DP 32 读数、两项新验收判据的两向按压、Command Code probe
      结果、跨 run data 读数）；MAINLINE 阶梯「检索 / 实验 / 复检 / 迭代」按既有规矩收本 GOAL；
      残余 `W-1…` 连续（GOAL 内本地编号）；收口验证器 `tools/verify_goal130_closeout.py` +
      `tools/goal130_closeout_assertions.py` 登记 `_VERIFIERS` 与 `IN_SCOPE`。
    verify: >-
      反证：读数缺项 / 阶梯未收本 GOAL ⇒ 收口验证器或阶梯判据红；残余断号 ⇒ 判据红；验证器
      自身断言集按 `tests/tooling/test_closeout_verifiers_run_their_own_assertions.py` 可执行
      且本树零判负。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git commit --amend / git rebase / git push --force
    - 把 sha 写进承载它的那次提交；回填提交不列自己
    - 用 _UNTAGGED_EXEMPT 加新条目（两条 README 提交的登记是一次性的、写明理由）
    - 手改背书见证 JSON（见证只由 run_m0_with_witness / run_record_witness 重跑写出）
    - 放松策略约束（workspace.write.code 租约 + /code；code.execute 沙箱；AUTHORIZED_PAID_MODELS 不动；AUTHORED_ALLOWED_BY_DEFAULT 仍 False）
    - 把 COMMANDCODE_API_KEY 的值或任何凭据写进 examples/、tests/、docs/、提交或证据文件
    - 把 commandcode 模型接进评审 profile 或主目标（能力未实测前）
    - 把默认 EndpointUrlPolicy 改成放行 localhost
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - 见证绿的修复需要重写已推远端历史
  - 新增验收判据需要新增域实体或 migration
  - 见证绿门判词导致既有已收口 GOAL 的验证器大面积 FAIL 且无法按事实修绿
  - Command Code 能力实测显示不支持工具调用且需要改主目标选型
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261218-135-witness-truth-and-agent-leap.md
memory_entries: []
---

# GOAL-20261218-130 — 见证如实与 Agent 再跃迁

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-129 把回路界收紧并做了四项能力跃迁，但其收口时记录见证是红的
（且见证指纹被手改让 `--verify-only` 报覆盖成立）；本轮先修这件事，再让科研系统更强。

**建档依据（2026-12-18 实测，HEAD `99f7eb73`）**

### 红见证与 W-15

| 事实 | 落点 |
| --- | --- |
| `RECORD-WITNESS.json` `green: false`、`pytest-tests-tooling` exit 1、`ran_at_head e32cf9b2` | `.cursor/plans/goals/evidence/RECORD-WITNESS.json` |
| 最后一条 record-only 提交 `99f7eb73` 手改了见证里的指纹与 head；`f7b763a7` 封见证时已是红的 | `git show 99f7eb73`、`f7b763a7` |
| 红的原因：`79c0ae32`、`26129fec` 两条 README-only 远端提交（2026-12-17 由 Eswlnk 推上 origin/main、无 GOAL 编号）不在 `_UNTAGGED_EXEMPT`，被 `test_goal_commit_chain_reaches_the_ledger.py` 两用例点名；CI 浅克隆 skip | `tests/tooling/test_goal_commit_chain_reaches_the_ledger.py:121-166,179,208`、`tests/tooling/goal_commit_chain.py:185-215` |
| 无门要求见证绿：对 `green:false` 只照实报告；`standard_verdicts` 不查 `green` | `tests/tooling/test_record_witness_matches_the_tree.py:12,244-253`、`tools/closeout_recheck_assertions.py:344-361` |
| W-15：旗舰闭式 48 / 精确 DP 32 不相等 | `packages/application/protocol_compile/back_edges.py`、GOAL-129 残余 `W-15` |

### 能力跃迁四面

| 面 | 事实 | 落点 |
| --- | --- | --- |
| 验收强制引用 | `research_question_proposal` 只有 `ARTIFACT_EXISTS`；purpose 已写引用要求 | `examples/contracts/task_contracts.yaml:1098-1125` |
| 判词改写下一轮 | `review_outcome` 进下一轮提示词；「真的改了」无判据 | `packages/application/run_orchestration/review_outcome.py:304-317`、`MAINLINE.md:43` |
| Command Code 能力 | 五个模型只声明 `CHAT`；`commandcode_free` 只进 `research_fast.fallback` | `examples/config/models.yaml:176-208`、GOAL-129 `W-13` |
| 跨 run data | `experiment_design.data_artifact` 只接本 run 已落库制品（W-7） | GOAL-129 残余 `W-7` |

**如实登记（不得读成已完成）**：

- **凭据只进 gitignored `.env`**：`COMMANDCODE_API_KEY` 的值不写进任何树内文件；证据只写
  「键已在 `.env`，未回显」。
- **不手改见证 JSON**：见证只能由两个 witness 入口重跑写出。
- **不新增域实体 / migration / `ResourceType` / 预算端口**。
- **不放松策略约束**：`AUTHORIZED_PAID_MODELS` 不动；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；
  默认 `EndpointUrlPolicy` 仍拒 localhost。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。

**记账的自我指涉边界**：内容提交不写自己的 sha；回填提交是 record-only、不列自己；
**禁止 `amend`**；只追加提交。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次 + 记录见证。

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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal130` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：八条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 重写已推远端历史来清掉两条 README 提交 | fix_policy 禁止；只能按先例登记豁免 |
| 3 | 把 Command Code 模型当主目标或接进评审 profile | 本地代理能力未实测；评审独立性 |
| 4 | 改 `AUTHORIZED_PAID_MODELS` / `AUTHORED_ALLOWED_BY_DEFAULT` | 安全姿态变更，需用户单独拍板 |
| 5 | 新增域实体 / migration / `ResourceType` / 预算端口 | 用户长期约束 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | 见「CI 台账」 | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…08 全 PENDING | cycle 1 = WP-A 修红见证（EC-01） |
| 1 | PLAN-20261218-135（WP-A…I 全部落地） | `1a5ce8c1`（建档）；`8c05036d`（EC-01 豁免 + 防手改判据）；`ac7dc7d4`（goal124 基准 6→8）；`f73b9683`（反证臂指向差异提交）；`42d3e4b6`（EC-02 见证绿硬门）；`97c09fc0`（EC-03 精确 DP 封顶）；`e454ed6b`（EC-04/EC-05 两项验收判据）；`53794f18`（EC-06 能力 probe）；`f309cb26`（EC-07 跨 run data_artifact）；`3501c783`（EC-08 收口资产）；`c6f24888`（规模门修复）；`4eb85b7f`（自指修复）；`7689ed2e`（CI 浅克隆 skip 修复） | 定向套件 + 静态三门 + verify_goal130（见 RECHECK） | M0 `50521663401` 八 job 全 success（tip `560c563f`）；首次 `50514882894` 两 job 红（浅克隆 `not a tree object`，已修） | 红见证、W-15、四项能力全落地 | EC-01…08 全 PASS | 收口 |

## 状态历史

- 2026-12-18：建档（序 98）。用户要求先修复上轮发现的问题，再让科研系统更好；拍板：
  W-15 改用精确 DP 封顶；四项能力全做（验收强制引用上一轮检索、判词改写下一轮、Command Code
  能力实测升格、跨 run data_artifact）。
- 2026-12-19：收口 **ACHIEVED**。EC-01…08 全 PASS；记录见证重跑真绿（`PASS: record-witness; 5 checks`）；`verify_goal130` + 断言集在树；RECHECK-20261218-130 定稿；待批次 push 与回填。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

（本轮按 `W-1…` 本地编号；括号里的「原编号」是承接上一轮的编号，便于对读旧记录。）

- `W-1`（原编号 GOAL-129 的 `W-1`）检索腿依赖外部网络；每 run 熔断已落地，不保证外部源可用。
- `W-2`（原编号 GOAL-129 的 `W-2`）成本金额量化到分；极小 run 至少记 1 分。
- `W-3`（原编号 GOAL-129 的 `W-3`）执行池只扩容控制面并发：`POST /runs` 的同步路径仍保留。
- `W-4`（原编号 GOAL-129 的 `W-4`）门锁覆盖两见证入口；其他工具/脚本的并发互斥仍靠纪律。
- `W-5`（原编号 GOAL-129 的 `W-5`，**本轮 EC-03**）精确 DP 作封顶后，闭式上界仅作旁证读数。
- `W-6`（原编号 GOAL-129 的 `W-6`）「会话面 ⊆ 显式绑定表」在出厂历史协议上不成立；兼容判据取
  「会话面 ⊆ 本相 provider 集」。
- `W-7`（原编号 GOAL-129 的 `W-7`，**本轮 EC-07**）`data_artifact` 只接本 run 与同 program
  上一轮 run 制品；更早轮次 / 他 program / 外部数据源不在射程。
- `W-8`（原编号 GOAL-129 的 `W-8`）在途容器打断是协作式探针。
- `W-9`（原编号 GOAL-129 的 `W-9`）LLM 回退按声明候选逐个一次；会话中途不切模型。
- `W-10`（原编号 GOAL-129 的 `W-10`，**本轮 EC-06**）Command Code 本地代理的可达性 / 稳定性
  由本机环境决定；能力实测只覆盖 probe 所见。
- `W-11`（原编号 GOAL-129 的 `W-11`）本地代理是 localhost：默认 `EndpointUrlPolicy` 仍拒
  localhost，运行期需显式开关。
- `W-12`（原编号 GOAL-129 的 `W-12`）排队期控制只保证「启动前重读 canonical」：极短窗口仍
  可能已启动（不是分布式锁）。
- `W-13`（原编号 GOAL-129 的 `W-13`，**本轮 EC-06**）Command Code 能力实测结果只代表 `probe`
  时点；未通过的模型保持只声明 `CHAT`。
- `W-14`（原编号 GOAL-129 的 `W-14`，**本轮 EC-04/EC-05**）两项新验收判据只在同一 program 内
  的上一轮材料上生效；跨 program / 更早轮次不在射程。
- `W-15`（**本轮建档实测**，**本轮 EC-01/EC-02**）见证绿门是新判词；既有历史 GOAL 的见证若
  曾经红过，按事实修绿或如实登记，不改历史结论。
- `W-16`（**本轮建档实测**，**本轮 EC-01**）`_UNTAGGED_EXEMPT` 一次登记两条远端 README 提交；
  后续无归属远端提交仍须按同先例逐条登记。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不做远程 / HPC 执行面。
- `U-3` 不做 GPU worker 的镜像构建配方。
- `U-4` 不做成本告警 / 预算硬停的读面告警通道。
- `U-5` 不做提示词的内容级去重。
- `U-6` 不把 Command Code 模型接进评审 profile 或主目标（除非 EC-06 实测通过工具调用后升格）。

### 声称边界

- `R-1` 不宣称见证红是代码缺陷：它是两条无归属远端 README 提交，修复只能登记豁免并重跑。
- `R-2` 不宣称 Command Code 模型在任意机器可用：只保证能力声明与 probe 读数一致。
- `R-3` 不宣称新验收判据是强语义质量判据：它们是「有引用 / 有回应」的可判结构事实。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `1a5ce8c1` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | 建档：GOAL-130 + 子 PLAN + MAINLINE 序 98 |
| `8c05036d` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-01 两条 README 提交豁免登记 + 防手改判据 |
| `ac7dc7d4` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | goal124 豁免基准 6→8（EC-01 伴随） |
| `f73b9683` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | 防手改反证臂指向差异提交 |
| `42d3e4b6` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-02 见证绿成为收口硬门 |
| `97c09fc0` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-03 W-15 精确 DP 封顶 |
| `e454ed6b` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-04/EC-05 两项验收判据 |
| `53794f18` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-06 Command Code 只读能力 probe |
| `f309cb26` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-07 跨 run data_artifact |
| `3501c783` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-08 收口资产 + RECHECK + 记录回写 |
| `c6f24888` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | 规模门修复（函数 50 行 / 文件 450 行） |
| `4eb85b7f` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | 自指修复（见证绿门在运行中放行并点名） |
| `7689ed2e` | 50521663401（covered_by: `560c563f`） | **success**（八 job 全 success，`run_attempt=1`） | 浅克隆 skip 修复（见证指纹判据） |

批次读数（2026-12-19 首次推送，tip `9257412a`）：M0 [50514882894](https://github.com/Eswink/research-system-new/actions/runs/50514882894) = **6/8 job success，`quality-windows-latest` / `quality-ubuntu-latest` failure**（各自只红 2 条：`test_witness_fingerprints_match_their_head_tree.py` 两用例在 CI 浅克隆里 `git ls-tree <witness head>` 报 `not a tree object`；已按浅克隆先例改为点名 skip，本地非浅克隆 3 passed）；Push [50514881339](https://github.com/Eswink/research-system-new/actions/runs/50514881339) = success。
批次读数（2026-12-19 修复后重推，tip `560c563f`）：M0 [50521663401](https://github.com/Eswink/research-system-new/actions/runs/50521663401) = **八 job 全 success**（`run_attempt=1`）；Push [50521663318](https://github.com/Eswink/research-system-new/actions/runs/50521663318) = **3/3 success**。