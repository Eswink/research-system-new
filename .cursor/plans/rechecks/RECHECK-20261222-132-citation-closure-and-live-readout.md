---
id: RECHECK-20261222-132
slug: citation-closure-and-live-readout
title: GOAL-20261222-132 收口复检 —— 引用闭环与实跑读数
plan_id: PLAN-20261222-137
parent_goal: GOAL-20261222-132
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-23
updated_at: 2026-12-23
verifier: tools/verify_goal132_closeout.py
assertions: tools/goal132_closeout_assertions.py
verify_paths:
  - tools/verify_goal132_closeout.py
  - tools/goal132_closeout_assertions.py
---

# RECHECK-20261222-132

## 结论

八条 EC 均以**机械判据 + 反证臂**取证（判据文件在树、逐条可跑）。本轮在诚实的当前树上
执行定向套件、静态三门、规模门与收口验证器，结论为 `PASS_WITH_WARNINGS`。警告项不是未完成
的 EC，而是**如实登记的边界**：

- EC-07 的 live run 依赖运行机网络、中转站与 Docker；本次归档只记录这一次真实观测读数
  （`SUCCEEDED`），不宣称任意机器可达（`W-1`）。
- 引用语义充分性仍属 `NOT_JUDGED`：uncited reading 只记编号清单，不判断未引用条目是否相关
  （`W-2`）；W-14 只强制引用本 run 真实检索标识，不判引用是否正确或相关（`W-3`）。
- arXiv 元数据依赖 provider 返回字段；缺字段按既有 `problems` 点名，不补造（`W-4`）。
- 跨 program 检索材料与 `retmax` / 引用充分性阈值不在本轮射程（`W-5`）；`[0]` 与占位评审点
  修复只覆盖结构化校验与 `remarks_of`，不改变评审模型职责与 `REVIEW_SCORE` 门槛（`W-6`）。
- live run 共经历 4 次失败尝试（预检会话工具覆盖不同源、同任务检索上下文为空、废弃模型
  410、评审合约 purpose 误读），每条均有对应修复提交并记在 `GOAL-20261222-132-live-readings.json`
  的 `ec07_live_run_archive.earlier_attempts`；第 5 次执行成功并归档。

## 检查结果

| EC | 结论 | 判据（树内） |
| --- | --- | --- |
| EC-01 W-12 只列被引用文献 | PASS | `packages/application/deliverable/manuscript.py`（`uncited_reference_indices`；`validate_manuscript` 删除孤儿拒绝、保留 `index < 1 or index > total`；脚注 `Uncited retrieved records (reading, not a judgement)`）；`references.py`（`render_references(table, cited=...)` 保留原编号只列被引条目）；`tests/application/test_manuscript_assembler.py`（`test_partial_citations_keep_original_reference_numbers` / `test_an_uncited_reference_is_listed_only_as_a_footnote_reading` / `test_a_zero_citation_is_refused_by_name`）；`test_manuscript_assembly.py` 同语义用例 |
| EC-02 引用质量失败归因 | PASS | `packages/application/run_orchestration/report_failure.py`（`manuscript_failure` → `FailureCategory.VALIDATION_FAILURE`、`document="manuscript"`）；`report_task.py` 捕获 `ManuscriptQualityError`；`revision_assembly.py` 包成 `RevisionError`（`document="revision"`）；`tests/application/deliverable/test_revision_rejection_is_named.py::test_a_revision_rejection_names_the_revised_manuscript` |
| EC-03 `[0]` 引用与占位评审点 | PASS | 结构化校验 `index < 1 or index > total`（`[0]` 与越界同判 dangling）；`packages/application/deliverable/author_response.py`（`PLACEHOLDER_WEAKEST_LINKS` 闭集 `-`/`—`/`n/a`/`none`/`null`/`tbd`、`_is_placeholder`、`remarks_of` 跳过占位）；`tests/application/test_author_response.py`（`test_placeholder_weakest_links_add_nothing`、`test_the_weakest_link_becomes_a_point`） |
| EC-04 W-14 真实检索引用验收 | PASS | `packages/application/run_orchestration/citation_requirement_step.py`（`RETRIEVAL_CONTRACT_ID` / `PLAN_CONTRACT_ID` / `CITATION_CRITERION = "RETRIEVED_IDENTIFIER_CITED"`、`citation_verdict`、`with_citation_requirement`）；`task_phase_helpers.py` 接入 `evaluate_gate`；`tests/application/run_orchestration/test_citation_requirement.py` 10 passed（正例、空 `cited_ids`、无匹配标识、计划无标识、无检索证据不适用、其它合约 gate 对象逐字不变、门判红附加一条 criteria、大小写/前缀匹配） |
| EC-05 arXiv 标识与元数据进参考文献 | PASS | `packages/application/deliverable/references.py`（`identifier_of` 支持 `arxiv_id`；字符串 `authors`；`published[:4]` 年份、`journal_ref` 期刊 fallback）；`retrieval_context.py` / `report_facts.py` 委托 `identifier_of`；`tests/application/test_manuscript_arxiv_references.py`（`test_an_arxiv_record_carries_identifier_and_metadata`、`test_an_arxiv_record_without_journal_ref_names_the_journal`） |
| EC-06 文档与阶梯同步 | PASS | `docs/product/PRD.md` D-3（只列被引用条目 / GOAL-20261222-132）；`docs/architecture/MANUSCRIPT_QUALITY.md`（uncited reading）、`NESTED_LOOPS.md`、`TASK_HANDOFF.md`（`RETRIEVED_IDENTIFIER_CITED`）；`MAINLINE.md` 阶梯「检索」「报告」两行收录本 GOAL 并改写下一级；`NOT_JUDGED` 五项与三个 `: int | None = None` 阈值常量原样 |
| EC-07 旗舰链单次真实 live run 与归档 | PASS | `tools/goal132_live_run.py`（产品组合根 `assemble()`；`RESEARCHOS_RETMAX=20`；真实中转站 + OpenHands runtime；全新 SQLite 库）；归档 `.cursor/plans/goals/evidence/GOAL-20261222-132-live-run/`（`readings.json`、`manuscript.md`、`research_report.md`）；run `bd005465-61cd-413e-9de7-f41542a69fac` `SUCCEEDED`、12 相全 `SUCCEEDED`、`reached_report: true`、65 制品、耗时 454.0s、失败事件空；引用读数 `body_marks` 与 `reference_numbers` 均为 1…20、无 uncited 行；`manuscript_sha256 = a5b41dfcd2cbac20285f4aa3d21c7647c3081d2afac34d220672eb8be929842e`、`report_sha256 = 21610e42decf97afebd77e8112d3c5f6ebf4b2591ef7795bdc0e3ecf1207c6e9`；凭据零回显 |
| EC-08 收口 | PASS | `tools/verify_goal132_closeout.py` + `tools/goal132_closeout_assertions.py` 落树并登记 `_VERIFIERS` / `IN_SCOPE`；`GOAL-20261222-132-live-readings.json` 八组读数 summary 全真；RECHECK 定稿；GOAL/PLAN/ALL_PLAN/MAINLINE 终态与投影一致；两枚见证覆盖当前树且两树判词 sha256 相同（见「两树复检」）；批次 push 后 CI 终态与台账回填 |

## 逐条证据

| EC | 取真读数 | 反证臂 |
| --- | --- | --- |
| EC-01 | 只引 `[2]` 时 `## References` 只列 `2.`（不重排）；未引条目写入手稿脚注 uncited reading；全引用时 References 与旧行为一致 | 越界引用与 `[0]` 点名 `ManuscriptError`；未引不再判负；定向 166 passed |
| EC-02 | 质量失败（如 `shares no content word`）在报告任务归 `VALIDATION_FAILURE` + `document="manuscript"`；改稿路径归 `RevisionError` + `document="revision"` | 正常手稿/改稿不被误判；判词点名被拒条号/节名 |
| EC-03 | `[0]` 被结构化校验拒绝；`weakest_link: "-"` 不产生 `P*` 评审点；真实短句仍产生点 | `findings[]` 照常收录；无实词正文仍点名不可比较 |
| EC-04 | `cited_ids` 含真实检索标识（大小写/前缀不敏感）⇒ 通过；计划正文含标识 ⇒ 通过；无检索证据 ⇒ 不适用带理由 | 空 `cited_ids` / 全不匹配 / 计划零标识 ⇒ 门判红并点名；其它合约返回同一 gate 对象 |
| EC-05 | arXiv 记录（无 pmid/doi、有 `arxiv_id`/字符串 `authors`/`published`/`journal_ref`）得到非空标识与元数据 | 缺 `journal_ref` ⇒ `problems` 点名；既有两类夹具结果不变 |
| EC-06 | 文档与阶梯两域收录本 GOAL；`NOT_JUDGED` 五项与阈值常量逐字原样 | 阶梯判据、记录面判据、治理 `validate.py` 与 `validate_bundle.py` 全绿 |
| EC-07 | 旗舰链真实 run SUCCEEDED，手稿 20 引用闭合（`body_marks == reference_numbers`）；两份归档文件 sha256 与 `readings.json` 逐字节一致 | 失败时须如实 `truthful_failure: true`；本轮 4 次失败尝试均带原因与修复提交 |
| EC-08 | 收口验证器 `--verdict-only` 0 FAIL；两树判词 sha256 相同；两枚见证绿且覆盖当前树；残余 `W-1…W-6` 连续 | 缺 RECHECK / 进展行 / latest_recheck / 断言集判负均会判红（记录定稿前实测 5 条 FAIL） |

## 两树复检

`tools/two_tree_recheck.py --script tools/verify_goal132_closeout.py --root . --base-ref HEAD`
产出两路判词，分别归档为 `.cursor/plans/goals/evidence/GOAL-20261222-132-verdict-current.txt`
与 `.cursor/plans/goals/evidence/GOAL-20261222-132-verdict-clean.txt`；两文件 sha256 相同，
与 `GOAL-20261222-132-live-readings.json` 的 `ec08_closeout.two_tree_verdict_sha256` 一致。

## 判据/产品侧抓到并修的缺陷（本轮）

- **预检会话工具覆盖与运行期不同源**：`check_session_tool_coverage` 的已实现会话工具集
  没看到编排组合根实际注册的 provider 实例 ⇒ 旗舰链预检 `TOOL_UNAVAILABLE`
  （`europe_pmc→literature.read` / `ncbi_eutils→literature.search`）。修法：新增
  `session_tool_extra_providers(deps)` 合并 `deps.tool_providers` 与
  `deps.runs._deps.capabilities.providers`，预检与运行期同源（`15cc0623`）。
- **同任务检索上下文在会话开始前为空**：`retrieval` 相的检索由运行链在 spec 装配之后执行，
  工具证据的 claim relation 要到会话结果注册才挂；`build_retrieval_context` 只经 claim
  relation 读证据 ⇒ 会话收到空上下文 ⇒ W-14 判 `cited_ids is empty`。修法：`extra_evidence`
  只接纳同 run / `tool-result:` / `RETRIEVED` 的额外证据，新增 `in_task_retrieval.py`
    在 `execute_run_chain_capabilities` 后刷新同任务上下文；`test_in_task_retrieval.py` 7 passed（`15cc0623`）。
- **模型下架**：`muse-spark-1.3-contributor` 返回 410 ModelDeprecated（上游指定替代
  `muse-ember-1.1`，0.07/0.35 USD per 1M tokens）；换 `novelty_author_model`、价目、
  `allow_models` 与四个 loader 测试；实测 `tool_calls` 3/3 后声明 `TOOL_CALLING_NATIVE`（`08540b97`）。
- **评审合约 purpose 被模型误读为仓库任务**：`multi_role_review` 的 purpose 是内部中文元描述，
  模型据以 grep 容器直至 lease 过期。改写为真正的评审任务（要求判词、证据/新颖性/设计充分性、
  `review_decision` JSON 块），并同步离线中转夹具指纹（`156c34af`）。
- **历史断言集事实漂移**：`goal099` 孤儿判词、`goal108`/`goal115`/`goal119`/`goal128` 的
  paid set 字面按新事实更新（未删断言、强度不变），随收口资产同批落树（`4934f3a8`）。

## 残余与边界

本 GOAL 内的残余按 `W-1…W-6` 本地编号（逐条原文见 GOAL 的「残余与未覆盖范围」节）：

- `W-1`：live run 可达性由运行机网络、中转站与 Docker 决定；只保证本次归档如实记录观测读数。
- `W-2`：uncited reading 只记编号清单，不判断未引用条目是否相关（引用语义充分性仍属 `NOT_JUDGED`）。
- `W-3`：W-14 只强制 `retrieval_report` 与 `research_plan` 引用本 run 真实检索标识；不判引用是否正确/相关。
- `W-4`：arXiv 元数据依赖 provider 返回的 `article` 字段；缺失字段按既有 `problems` 点名，不补造。
- `W-5`：跨 program 检索材料、`retmax` 与引用充分性阈值不在本轮射程。
- `W-6`：`[0]`/占位评审点修复只覆盖结构化校验与 `remarks_of`；不改变评审模型职责与 `REVIEW_SCORE` 门槛。

## 无可复用事实

本轮未新增需要跨轮沉淀的工程记忆；实现与判定事实均收在 RECHECK 与 GOAL 残余中。
