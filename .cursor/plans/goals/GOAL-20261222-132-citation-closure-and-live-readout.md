---
id: GOAL-20261222-132
slug: citation-closure-and-live-readout
title: 引用闭环与实跑读数 —— W-12 只列被引用文献、W-14 真实检索引用验收、相关引用缺陷清理、旗舰链单次真实 live run
status: ACHIEVED
created_at: 2026-12-23
updated_at: 2026-12-23
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261222-132-citation-closure-and-live-readout.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 100（GOAL 号 132）。用户 2026-12-22 指定：开始计划解决相关引用问题（W-12 检索深度与
    两向闭合张力、W-14 真实检索引用验收），修复完成后在旗舰链上端到端跑一次并归档相关文件，
    最后给出 ≤4000 字符的 goal 提示词；本窗口不进行开发操作（计划窗口）。用户拍板：
    ① W-12 = References 只列正文实际引用的条目并保留原编号；未引用记录如实记为 uncited
    读数，不再判负；越界引用仍拒；② 端到端 = 旗舰链 direction_to_manuscript_v1 单次真实
    live run（真实中转站 + OpenHands runtime，retmax=20，全新 SQLite 库）；③ 修复面含
    W-14 验收强制、引用质量失败归因、[0] 引用与 weakest_link 占位、arXiv 元数据进参考文献。
    沿用全权限预授权；本地优先 · 批次推送：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261220-131
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  解决引用闭环的残余缺陷：W-12 改为只列被引用文献并如实记录未引用读数、W-14 对检索报告与
  计划强制引用本 run 真实检索标识、修正引用质量失败归因与 [0]/占位评审点、让 arXiv 元数据进
  参考文献；修复后在旗舰链上跑一次真实 live run 并归档读数。
exit_criteria:
  - id: EC-01
    criterion: >-
      **W-12 只列被引用文献**：`validate_manuscript` 不再因「参考表列出但正文未引用」判负；
      `build_manuscript` 只把正文实际引用的条目渲染进 `## References`，且**保留原编号**
      （例如只引 `[1]`/`[3]` 时 References 显示 `1.` 与 `3.`，不重排、不复用被删编号）；
      未被引用的检索记录如实写入手稿脚注的 uncited reading（编号清单；空时不出该行，既有
      输出逐字节不变）；越界引用（`> total`）与 `< 1`（含 `[0]`）仍点名拒绝。判据：
      `tests/application/test_manuscript_assembler.py` / `test_manuscript_assembly.py` /
      `test_manuscript_reference_order.py` / `tests/application/test_manuscript_quality.py`
      中相关用例按新语义更新并新增编号保留、uncited 读数、越界、`[0]` 正反证臂。
    verify: >-
      反证：正文只引部分条目 ⇒ References 只含被引条目且编号与正文一致；未引条目列在脚注
      uncited reading；越界引用或 `[0]` ⇒ 点名 `ManuscriptError`；全部引用且无留白 ⇒ 手稿
      与旧行为逐字节相同（除新读数行外）。
    status: PASS
  - id: EC-02
    criterion: >-
      **引用质量失败归因**：`ManuscriptQualityError` 在报告任务中归为 `VALIDATION_FAILURE`
      并带 `document="manuscript"`（不再落成无归属 `EXECUTION_FAILURE`）；改稿链路
      `_assemble_v2` 捕获质量错误并包成 `RevisionError`（`document="revision"`）；
      `report_failure.document_label` 对应；失败消息逐字带被拒条号/节名。
    verify: >-
      反证：构造 `shares no content word` 的质量失败 ⇒ 报告任务结果 `failure_category ==
      VALIDATION_FAILURE` 且 `document == "manuscript"`；改稿质量失败 ⇒ `document ==
      "revision"`；正常手稿/改稿不被误判。
    status: PASS
  - id: EC-03
    criterion: >-
      **`[0]` 引用与占位评审点**：结构化校验把 `index < 1` 与 `index > total` 一并判为
      dangling reference（`[0]` 不再漏过）；`author_response.remarks_of` 跳过 `weakest_link`
      的占位值（`-` / `—` / `n/a` / `none` / `null` / `tbd`，闭集登记），不把占位值做成
      不可比较的 `P*` 评审点；真实无实词正文仍按既有「点名不可比较」拒绝；`findings[]`
      行为不变。
    verify: >-
      反证：正文写 `[0]` ⇒ 点名拒绝；`weakest_link: "-"` ⇒ 不产生评审点；
      `weakest_link: "no baseline"` 仍产生点；`findings[]` 照常收录；无实词正文仍要点名。
    status: PASS
  - id: EC-04
    criterion: >-
      **W-14 真实检索引用验收**：新增编排层验收步（复用 `novelty_claim_step` 先例，不改
      `AcceptanceCriterionType` 词表）：`retrieval_report_from_the_run_chain` 解析本 run 的
      `retrieval_report` 块，要求 `cited_ids` 非空且至少一条命中本 run canonical tool
      evidence 的真实检索标识；`research_report_plan` 要求 `research_plan` 正文至少出现一条
      本 run 真实检索标识；本 run 无检索标识时不适用并点名理由；未声明该合约的其它任务
      逐字节不变；缺失依赖 fail-closed 点名。
    verify: >-
      反证：有真实标识但 `cited_ids` 空 / 全不匹配 ⇒ 门判负并点名；计划正文零标识 ⇒ 判负；
      命中一条 ⇒ 通过；无检索标识 ⇒ 不适用带理由；其它合约（如立题）不触发、既有判词逐字不变。
    status: PASS
  - id: EC-05
    criterion: >-
      **arXiv 标识与元数据进参考文献**：`references` 的标识提取支持 `arxiv_id`（并统一
      `retrieval_context` / `report_facts` 的标识提取），`_authors` 支持 arXiv 的字符串
      `authors`，`year` 从 `published` 前四位取、`journal` 从 `journal_ref` 取（缺失如实点名，
      不填占位符）；既有 Europe PMC / NCBI 两形态逐字不变。
    verify: >-
      反证：arXiv 记录走 `reference_table` 得到非空标识与元数据；缺 `journal_ref` ⇒
      `problems` 点名；删除 `arxiv_id` 分支 ⇒ 判据红；既有两类夹具结果不变。
    status: PASS
  - id: EC-06
    criterion: >-
      **文档与阶梯同步**：更新 `MAINLINE.md` 阶梯（收录 GOAL-20261222-132、改写检索/报告
      的「下一级」并按需增设「检索」依据）、`docs/product/PRD.md` D-3（W-12 已按「只列被引用
      条目」解决并写明读数）、`docs/architecture/MANUSCRIPT_QUALITY.md` /
      `NESTED_LOOPS.md` / `TASK_HANDOFF.md` 对应口径；不改 `NOT_JUDGED` 五项与引用充分性
      阈值 `None`，不改历史 GOAL 文件。
    verify: >-
      反证：阶梯判据、记录面判据、`validate_bundle.py` 与治理 `validate.py` 全绿；
      `NOT_JUDGED` 五项与三个阈值常量仍原样。
    status: PASS
  - id: EC-07
    criterion: >-
      **旗舰链单次真实 live run 与归档**：实现 `tools/goal132_live_run.py`（产品组合根
      `assemble()` 不补缝；`RESEARCHOS_RETMAX=20`；真实中转站 + OpenHands runtime；全新
      SQLite 库）；跑一次 `direction_to_manuscript_v1` 并归档到
      `.cursor/plans/goals/evidence/GOAL-20261222-132-live-run/`：`readings.json`（run_id、
      终态、各相状态、失败事件、引用读数：被引条目数/未引条目数/References 编号/uncited
      读数）、`manuscript.md`、`research_report.md` 与 run 详情；凭据只读 gitignored
      `.env`，不回显。若环境不可达或 run 失败：如实归档失败读数与原因并点名，不伪造 PASS。
    verify: >-
      反证：证据目录在场且 `readings.json` 的 run_id 与手稿字节可复核；`manuscript.md` 的
      References 编号与正文引用集合一致、uncited 读数在场；失败时证据如实写失败原因且
      `reached_report=false`。
    status: PASS
  - id: EC-08
    criterion: >-
      **收口**：`tools/verify_goal132_closeout.py` + `tools/goal132_closeout_assertions.py`
      落树并登记 `_VERIFIERS` / `IN_SCOPE`；`RECHECK-20261222-132-citation-closure-and-live-readout.md`
      定稿；GOAL/PLAN/ALL_PLAN/MAINLINE 终态与进度行投影一致；live-readings JSON 与两树判词
      归档；两枚见证真绿且覆盖当前树；先翻终态再批次 push，CI 八 job + Push 三 job 至终态并
      回填台账（record-only 不列自己）。
    verify: >-
      反证：收口验证器 `--verdict-only` 0 FAIL 且两树判词 sha256 相同；两枚见证
      `--verify-only` 覆盖成立；残余 `W-1…` 连续；台账无未回填行。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git commit --amend / git rebase / git push --force
    - 把 sha 写进承载它的那次提交；回填提交不列自己
    - 用 _UNTAGGED_EXEMPT 加新条目
    - 手改背书见证 JSON（见证只由 run_m0_with_witness / run_record_witness 重跑写出）
    - 放松策略约束（AUTHORIZED_PAID_MODELS 不动；AUTHORED_ALLOWED_BY_DEFAULT 仍 False；network.public 仍 deny；默认 EndpointUrlPolicy 仍拒 localhost）
    - 把 COMMANDCODE_API_KEY 或任何凭据值写进 examples/、tests/、docs/、提交或证据文件
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 NOT_JUDGED 五项或引用充分性阈值；重置 citation thresholds 为具体数值
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - 新增验收判据需要新增域实体或 migration
  - 修复 W-14 需要放开默认策略约束或新增外部网络许可
  - 见证绿门判词导致既有已收口 GOAL 的验证器大面积 FAIL 且无法按事实修绿
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261222-137-citation-closure-and-live-readout.md
memory_entries: []
---

# GOAL-20261222-132 — 引用闭环与实跑读数

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-20261130-119 已把提示词与参考表编号同源（首跑与重入
同一宽窗口），但当前仍有三类引用缺口：`validate_manuscript` 对「列了未引」的孤儿条目
仍硬拒（W-12 的原始张力还在，retmax=20 时主要靠 `max_iterations=3` 回边兜底）；W-14
只做了读取器与 purpose 文案，未对 `retrieval_report` / `research_plan` 做验收强制；以及
`[0]` 漏检、`ManuscriptQualityError` 归 `EXECUTION_FAILURE`、`weakest_link` 占位值造成
不可比较评审点、arXiv 记录不进 `ReferenceTable`。用户拍板 W-12 采用「只列被引用条目并
保留原编号、未引用记为 uncited 读数」，端到端采用旗舰链单次真实 live run。

**建档依据（2026-12-23 实测，HEAD `ca5e31e4`）**

| 事实 | 落点 |
| --- | --- |
| 孤儿条目（列了未引）仍抛 `ManuscriptError`；`[0]` 未被结构性校验捕获（`0 > total` 为假且不在 `range(1,total+1)`） | `packages/application/deliverable/manuscript.py:160-174` |
| `render_references` 渲染全表、不接收被引集合 | `packages/application/deliverable/references.py:130-160,249-261` |
| `ManuscriptQualityError` 被报告任务落入 `(ReportBuildError, ValueError, KeyError)` ⇒ `EXECUTION_FAILURE` 且无 `document`；`_assemble_v2` 只捕获 `ManuscriptError` | `packages/application/run_orchestration/report_task.py:187-206`、`revision_assembly.py:280-286` |
| `remarks_of` 把任意非空 `weakest_link` 变成评审点（含 `-` 占位） | `packages/application/deliverable/author_response.py:104-110` |
| `retrieval_report_from_the_run_chain` / `research_report_plan` 的 purpose 要求引用检索标识，但验收只有产物存在/覆盖 | `examples/contracts/task_contracts.yaml:1290-1307,697-746` |
| `reference_table._identifier_of` 只认 `pmid` / `doi`；`_authors` 只认 list / `author_string`；`year`/`journal` 无 `published`/`journal_ref` fallback | `packages/application/deliverable/references.py:183-246`、`adapters/research_tools/arxiv_parsing.py:75-83` |
| 旗舰链 true live run 证据停在 2026-12-02（k=15 authored），当前默认配置下没有旗舰链真实 run 归档 | `.cursor/plans/goals/evidence/` |

**如实登记**：

- **凭据只进 gitignored `.env`**：任何凭据值不写进树内文件；live 证据只写「键存在 / 未回显」。
- **不手改见证 JSON**：只能由 `run_m0_with_witness.py` / `run_record_witness.py` 重跑写出。
- **不新增域实体 / migration / `ResourceType` / 预算端口**：W-14 验收步复用编排层判据形态，
  不扩 `AcceptanceCriterionType`。
- **不放松策略约束**：`AUTHORIZED_PAID_MODELS` 不动；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；
  `network.public` 仍 deny；默认 `EndpointUrlPolicy` 仍拒 localhost。
- **不改 `NOT_JUDGED` 五项与引用充分性阈值 `None`**；不宣称引用语义充分。
- **live run 不可达/失败看起来如实登记**，不伪造成功读数。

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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal132` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：八条 EC 全 PASS + 独立 RECHECK `PASS` / `PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 放开 `network.public` deny 或默认放行 localhost | 安全姿态变更，需用户单独拍板 |
| 3 | 改 `AUTHORIZED_PAID_MODELS` / `AUTHORED_ALLOWED_BY_DEFAULT` | 安全姿态变更，需用户单独拍板 |
| 4 | 新增域实体 / migration / `ResourceType` / 预算端口 | 用户长期约束 |
| 5 | Command Code 进评审 profile 或主目标 | 评审独立性与主目标稳定性 |
| 6 | 引用语义是否支持主张 / 充分性阈值 | 需真实语料标定与产品拍板，不在本轮 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | 见「CI 台账」 | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…EC-08 全 PENDING | cycle 1 = WP-A W-12 只列被引用文献（EC-01） |
| 1 | WP-A…WP-G（EC-01…EC-05、EC-07 工具） | `0052f483`（只列被引条目 + W-14 验收步 + 引用质量归因 + arXiv 元数据 + live 工具） | 定向 166 passed（manuscript/assembly/reference_order/quality/references/arxiv/author_response/citation_requirement/in_task_retrieval/deliverable_reask/prior_retrieval/e2e 支持件）；`[0]` 与越界仍拒；uncited 读数在场；W-14 正反证/不适用/零回归；arXiv 两臂；ruff/format/mypy/规模门绿 | 见「CI 台账」 | — | EC-06…EC-08 待办 | cycle 2 = EC-06 文档同步 + EC-07 旗舰链 live run |
| 2 | WP-F（EC-06）+ EC-07 live run | `15cc0623`（预检会话工具同源 + 同任务检索上下文刷新）；`08540b97`（废弃模型换 muse-ember + 文档/阶梯同步）；`156c34af`（评审合约 purpose 改真评审任务） | live 前 4 次失败尝试各有归因与修复（`TOOL_UNAVAILABLE` / `cited_ids` 空 / 410 ModelDeprecated / reviewer 死循环）；第 5 次旗舰链 `direction_to_manuscript_v1` 真实 live run `bd005465-61cd-413e-9de7-f41542a69fac` `SUCCEEDED`：12 相全绿、65 制品、454.0s、手稿 20 引用闭合（body 1…20 == References 1…20、无 uncited 行）；证据归档 `GOAL-20261222-132-live-run/` | 见「CI 台账」 | 预检工具覆盖 / 同任务检索上下文 / 模型下架 / 评审 purpose 四缺陷 | EC-08 收口 | cycle 3 = EC-08 收口资产与记录 |
| 3 | WP-H（EC-08 收口资产） | `4934f3a8`（验证器 + 断言集 + 注册 + 历史断言集事实同步） | `test_closeout_verifiers_run_their_own_assertions.py` / `test_tooling_scripts_meet_product_gates.py` / 规模门通过；验证器 0 FAIL（记录定稿后） | 见「CI 台账」 | — | 收口记录（RECHECK / GOAL 翻终态 / PLAN / ALL_PLAN / MAINLINE） | 收口批次 |
| 4 | 收口记录 + m0 修复 | `5565a994`（收口记录）；`f4ef4aae`（m0 五红修复） | RECHECK 定稿；`verify_goal132_closeout.py --verdict-only` 0 FAIL；两树判词 `751f0ae5…` 相同；全量 m0 首次 5 红已修（`goal119` 断言集 454→450 行 + format；109/110/111 检索阶梯锚点按 GOAL-132 EC-04 推进更新）；重跑 m0 23/23 后封证 | 见「CI 台账」 | goal119 断言集规模/格式（454 行），ladder 旧锚点 tests | 批次推送与 CI 回填 | 收口完成 |

## 状态历史

- 2026-12-23：建档（序 100）。用户 2026-12-22 指定：解决相关引用问题 W-12/W-14，修复后
  旗舰链单次真实 live run 并归档，给出 ≤4000 字符 goal 提示词；两项拍板：W-12 只列被引用
  文献并保留原编号 / 端到端 = 旗舰链单次 live run。
- 2026-12-23：收口 **ACHIEVED**。EC-01…EC-08 全 PASS；验证器 `tools/verify_goal132_closeout.py` +
  断言集在树；RECHECK-20261222-132 定稿（`PASS_WITH_WARNINGS`）；批次推送与 CI 台账回填。

## 残余与未覆盖范围

### 残余

- `W-1`（**本轮建档实测**，**本轮 EC-07**）旗舰链 live run 的可达性由运行机网络、中转站
  与 Docker 决定；不可达或失败如实归档原因，不伪装成功。
- `W-2`（**本轮建档实测**，**本轮 EC-01**）uncited reading 只记编号清单，不判断"未被引
  条目是否相关"——引用语义充分性仍属 `NOT_JUDGED`。
- `W-3`（**本轮建档实测**，**本轮 EC-04**）W-14 只强制 `retrieval_report` 与
  `research_plan` 引用本 run 真实检索标识；「引用是否正确/相关」不判。
- `W-4`（**本轮建档实测**，**本轮 EC-05**）arXiv 元数据依赖 provider 返回的 `article`
  字段；缺失字段按既有 problems 点名，不补造。
- `W-5`（承接 GOAL-20261220-131 的管道口径）跨 program 检索材料、`retmax` 与引用充分性
  阈值仍不在本轮射程。
- `W-6`（承接 GOAL-20261220-131 的管道口径）`[0]`/占位评审点修复只覆盖结构化校验与
  `remarks_of`；不改变评审模型职责与 `REVIEW_SCORE` 门槛。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不做 k=15 / ResearchClawBench 重跑（用户已选定旗舰链单次 live run 为端到端口径）。
- `U-3` 不做引用语义（是否支持主张）判定与引用充分性阈值标定。
- `U-4` 不做远程 / HPC 执行面与多租户。
- `U-5` 不改 `NOT_JUDGED` 五项、不改 `AUTHORIZED_PAID_MODELS`、不放宽默认拒绝策略。

### 声称边界

- `R-1` 不宣称 `NOT_JUDGED` 五项中的任何一项变为已判。
- `R-2` 不宣称 live run 在任意机器上都可达；只保证本次归档如实记录观测读数。
- `R-3` 不宣称 W-14 引用验收等价于引用相关性或论文质量。
- `R-4` 不宣称项目安全；保持既有安全姿态。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。
未推送时写 `—（未推送；批次收口统一推送）`。）

**本批次的真实读数**：批次 tip `6d99bd4f` 的 M0 [51304148833](https://github.com/Eswink/research-system-new/actions/runs/51304148833)
= **八 job 全 success（`run_attempt=1`）**；Push [51304148545](https://github.com/Eswink/research-system-new/actions/runs/51304148545)
= **3/3 success**（本地 m0 23/23、记录见证 5/5、两树判词 sha256 `751f0ae5…` 相同）。

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `0052f483` | 51304148833（covered_by: `6d99bd4f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-01…EC-05 语义与验收 + live 工具 |
| `15cc0623` | 51304148833（covered_by: `6d99bd4f`） | **success**（八 job 全 success，`run_attempt=1`） | 预检会话工具同源 + 同任务检索上下文刷新 |
| `08540b97` | 51304148833（covered_by: `6d99bd4f`） | **success**（八 job 全 success，`run_attempt=1`） | 废弃模型替换 + EC-06 文档/阶梯同步 |
| `4934f3a8` | 51304148833（covered_by: `6d99bd4f`） | **success**（八 job 全 success，`run_attempt=1`） | EC-08 收口验证器 + 断言集 + 注册 |
| `156c34af` | 51304148833（covered_by: `6d99bd4f`） | **success**（八 job 全 success，`run_attempt=1`） | 评审合约 purpose 改写为真评审任务 |
| `f4ef4aae` | 51304148833（covered_by: `6d99bd4f`） | **success**（八 job 全 success，`run_attempt=1`） | m0 五红修复（goal119 断言集 454→450 + format；检索阶梯锚点更新） |

**自我指涉边界的显式封闭**：本台账停在批次 tip `6d99bd4f`；此后只追加 record-only 的记录回填与见证重封
（主题不带 `goal132`，按 `tests/tooling/goal_commit_chain.py` 的 `is_record_only` 不进台账义务），
不再为「登记台账自己的行」追加内容提交。
