---
id: PLAN-20261222-137
slug: citation-closure-and-live-readout
title: GOAL-132 子计划 —— 引用闭环与实跑读数（W-12 只列被引用文献、W-14 真实检索引用验收、引用缺陷清理、旗舰链 live run）
status: DONE
created_at: 2026-12-23
updated_at: 2026-12-23
parent_goal: GOAL-20261222-132
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261222-132-citation-closure-and-live-readout.md
memory_entries: []
---

# PLAN-20261222-137

## 背景与靶子

序 100。用户 2026-12-22 要求：开始计划解决相关引用问题（W-12 检索深度与两向闭合张力、
W-14 真实检索引用验收），修复完成后在旗舰链上端到端跑一次并归档相关文件，最后给出
≤4000 字符的 goal 提示词；计划窗口不做开发。用户拍板：W-12 = References 只列正文实际
引用的条目并保留原编号，未引用记录如实记为 uncited 读数、不再判负，越界引用仍拒；
端到端 = 旗舰链 `direction_to_manuscript_v1` 单次真实 live run。

**建档实测（file:line，HEAD `ca5e31e4`）**

| 事实 | 落点 |
| --- | --- |
| 孤儿条目（列了未引）仍抛 `ManuscriptError`；`[0]` 未被结构校验捕获 | `packages/application/deliverable/manuscript.py:160-174` |
| `render_references` 渲染全表、不接收被引集合 | `packages/application/deliverable/references.py:130-160,249-261` |
| `ManuscriptQualityError` 落 `EXECUTION_FAILURE` 且无 `document`；`_assemble_v2` 只捕获 `ManuscriptError` | `packages/application/run_orchestration/report_task.py:187-206`、`revision_assembly.py:280-286` |
| `remarks_of` 把任意非空 `weakest_link`（含 `-` 占位）变成评审点 | `packages/application/deliverable/author_response.py:104-110` |
| `retrieval_report_from_the_run_chain` / `research_report_plan` 只有产物存在/覆盖验收 | `examples/contracts/task_contracts.yaml:1290-1307,697-746` |
| `reference_table` 标识只认 `pmid`/`doi`；`_authors` 无字符串 `authors` 分支；`year`/`journal` 无 `published`/`journal_ref` fallback | `packages/application/deliverable/references.py:183-246`、`adapters/research_tools/arxiv_parsing.py:75-83` |
| 旗舰链最近真实 live 证据停在 2026-12-02（authored k=15） | `.cursor/plans/goals/evidence/` |

## 交付面（checkbox）

- [x] EC-01 W-12 只列被引用文献（保留原编号 + uncited 读数 + 越界/<1 仍拒）
- [x] EC-02 引用质量失败归因（VALIDATION_FAILURE + document manuscript/revision）
- [x] EC-03 `[0]` 引用与 weakest_link 占位过滤
- [x] EC-04 W-14 真实检索引用验收步与接线
- [x] EC-05 arXiv 标识与元数据进参考文献
- [x] EC-06 文档与阶梯同步
- [x] EC-07 旗舰链单次真实 live run 与归档
- [x] EC-08 收口（验证器/断言集/RECHECK/两证/两树/push/CI 台账）

## 实施清单

### WP-A W-12 只列被引用文献（EC-01）

- `packages/application/deliverable/manuscript.py`：
  - `validate_manuscript` 删除孤儿条目拒绝（保留八键、数字禁令与越界拒绝）；
    越界判定改为 `index < 1 or index > total`（把 `[0]` 并入 dangling reference），
    判词仍点名编号与参考表条数；新增 `uncited_reference_indices(sections, table)` 返回
    `sorted(set(range(1, total+1)) - cited)`。
  - `build_manuscript` 用正文全部键计算 `cited`，调 `render_references(table, cited=cited)`；
    脚注新增 uncited reading 行（仅当 uncited 非空时写出，含编号清单与「未进 References」
    说明），空时手稿输出与旧版逐字节相同（除 `## References` 过滤语义）。
  - 更新模块 docstring：结构事实从「双向闭合」改为「引用不越界 + References 只列被引用
    条目并保留原编号 + uncited 读数」；引用—主张相关（`manuscript_quality`）仍以完整
    `ReferenceTable` 编号映射判。
- `packages/application/deliverable/references.py`：
  - `ReferenceTable.markdown(cited: Sequence[int] | None = None)` 与 `render_references(table, cited=None)`：
    `cited is None` ⇒ 保留旧行为（全表）；否则只渲 `enumerate(entries,1)` 中编号在 `cited`
    的条目，且**保留原编号**（`f"{index}. {vancouver()}"`），不被引条目整行省略；
    空过滤结果仍写 `## References` 与既有空表说明。
  - 现有 `marks()` 不变（全表编号集合）。
- 判据更新（贴近旧语义的用例按用户新口径改写并记录）：
  - `tests/application/test_manuscript_assembler.py`：`test_an_orphan_reference_is_refused_by_name`
    改为「未引条目不进 References 且保留原编号 + 脚注 uncited reading」；新增 `[0]` 被拒用例；
  - `tests/application/test_manuscript_assembly.py`：孤儿不再 `FAILED`，改为成功且 References
    只含被引条目；保留越界/数字/缺键失败面；
  - `tests/application/test_manuscript_reference_order.py` / `tests/application/test_manuscript_quality.py`
    按需要核对正反证臂（quality 仍用完整表映射）。
  - 新增 `test_build_manuscript_refuses_a_zero_citation` 与「未引条目部分引用编号保留」夹具。

### WP-B 引用质量失败归因（EC-02）

- `packages/application/run_orchestration/report_task.py`：`execute_report_task` 的异常处理
  新增 `ManuscriptQualityError` 分支（或将该类捕获后 `_failed(..., FailureCategory.VALIDATION_FAILURE, document="manuscript")`）；
  保持 `NarrativeError` 分支及 `ManuscriptError` 分类不变。
- `packages/application/run_orchestration/revision_assembly.py`：`_assemble_v2` 捕获
  `ManuscriptQualityError`（导入 `validate_manuscript_quality` 同处已局部导入该类）并包成
  `RevisionError(str(error))`；`RevisionError` 已是 `ManuscriptError(document="revision")`。
- `packages/application/run_orchestration/report_failure.py`：`document_label` 覆盖 `manuscript` /
  `revision` 既有值（确认无新字符串需求）。
- 新判据：`tests/application/test_manuscript_assembly.py`（或 test_deliverable_reask 邻近文件）
  代理 `validate_manuscript_quality` / 构造 `shares no content word` 失败，断言报告任务
  `VALIDATION_FAILURE` + `document == "manuscript"`；改稿路径断言 `document == "revision"`。

### WP-C `[0]` 引用与占位评审点（EC-03）

- `packages/application/deliverable/author_response.py`：新增闭集 `PLACEHOLDER_WEAKEST_LINKS`
  （`-`、`—`、`n/a`、`none`、`null`、`tbd`，大小写/空白归一）与 `_is_placeholder`；
  `remarks_of` 读取 `weakest_link`：strip 后为空或占位 ⇒ 不产生 remark；真实文本照旧；
  `findings[]` 不变。
- 文档注释写明占位过滤的边界（只过滤闭集占位，不猜语义）。
- 判据：`tests/application/test_author_response.py` 新增占位负例（`-`、`n/a` 等不产生点）、
  真实短句仍产生点、`findings[]` 仍收录；`tests/application/test_manuscript_assembler.py`
  新增 `[0]` 结构化拒绝用例（与 EC-01 共用，避免重复计数）。

### WP-D W-14 真实检索引用验收（EC-04）

- 新增 `packages/application/run_orchestration/citation_requirement_step.py`（守 ≤450 行）：
  - 合约 id 分派：`retrieval_report_from_the_run_chain`（读 `retrieval_report` 块 `cited_ids`）
    与 `research_report_plan`（读 `research_plan` 正文）；
  - 本 run 真实标识集合来自 `evidence_of_run(ledger, run_id)` + `sources_of(artifacts, evidence)`
    （与 `novelty_claim.py` 同一来源口径），或用 `tool_evidence` + artifact bytes；
  - `retrieval_report`：`declared_object(payload, key="retrieval_report")` 取 `retrieval_report`
    对象（信封/直形态都认），`cited_ids` 必须非空 list 且至少一条（去前缀/大小写不敏感）命中
    真实标识；解析失败/空/不匹配 ⇒ 判词 `RETRIEVED_IDENTIFIER_CITED rejected: ...`；
  - `research_plan`：从 `structured_output`/制品取正文（复用 `declared_object` / envelope
    content 解析；取不到 fail-closed），正文至少出现一条真实标识（逐字大小写不敏感）；
  - 无真实检索标识 ⇒ 不适用并点名 reason（不空真判负）；
  - 未声明合约 id ⇒ 返回 `None`（既有行为逐字不变）。
  - 形状仿 `novelty_claim_step.py`：`citation_verdict(deps, tctx)` + `with_citation_requirement(deps, tctx, gate)`，
    判负时追加 `CriterionEvaluation(CUSTOM_EVALUATOR, passed=False, reason=...)` 用
    `evaluation_gate._gate_outcome` 重建（归因原样搬运）。
- 接线：`task_phase_helpers.evaluate_gate` 在 `with_novelty(...)` 之后调 `with_citation_requirement(...)`；
  若 `task_phase_helpers.py` 超行数门，按既有拆分手法调整或把包装放新模块，函数 ≤50 行。
- 判据（新增 `tests/application/run_orchestration/test_citation_requirement.py`）：
  - 正例：`cited_ids` 含真实标识 ⇒ 通过；计划正文含标识 ⇒ 通过；
  - 负例：空 `cited_ids` / 全部不匹配 / 规划正文零标识 ⇒ 判负并点名；无检索证据 ⇒ 不适用带理由；
  - 零回归：其它合约（如 `research_question_proposal`）不被触发且判词逐字不变；
  - 按压：删掉 `with_citation_requirement` 调用 ⇒ 对应负例不判负（证明接线真在）。

### WP-E arXiv 标识与元数据进参考文献（EC-05）

- `packages/application/deliverable/references.py`：
  - 新增 `identifier_of(article: Mapping) -> str`（`pmid` → `doi` → `arxiv_id`），
    `_identifier_of` 委托它；`retrieval_context._identifier_of` 与 `report_facts._identifier_of`
    复用该函数（或至少加 `arxiv_id` 分支并保持既有两级顺序不变）；
  - `_authors`：若 `article["authors"]` 是 str 且非空按逗号切（arXiv 形态），list 形态照旧，
    `author_string` 兜底；
  - `_entry_of`：`year` 缺时取 `published[:4]`；`journal` 缺时取 `journal_ref`（缺失仍进 problems 点名）。
- 判据：`tests/application/test_manuscript_references.py` 新增 arXiv 形态夹具（无 pmid/doi，
  有 arxiv_id/authors 字符串/published/journal_ref），断言表有标识与元数据、缺 journal_ref
  时 problems 点名；既有两形态夹具断言不变。

### WP-F 文档与阶梯同步（EC-06）

- `MAINLINE.md`：阶梯「检索」/「报告」当前级收录本轮；「下一级」按交付后真实剩余差距改写
  （检索去掉「模型真的引用验收强制」的旧措辞或注明已由 GOAL-132 强制，报告行改写去重）；
  程序表加序 100 行（轴=质量，能力域=检索，依赖=序 99）；进展记录与修订记录追加（只追加，
  不改旧行；若需归档按既有归档惯例与文件）。
- `docs/product/PRD.md`：§5.1 D-3 记述 W-12 处置；§7.1/§7.2 若引用旧读数按事实同步（不编造）。
- `docs/architecture/MANUSCRIPT_QUALITY.md`、`NESTED_LOOPS.md`、`TASK_HANDOFF.md`：同步新口径
  （只列被引条目 + 保留编号 + uncited 读数；质量失败分类）。
- 不改历史 GOAL 文件、不改 `NOT_JUDGED` 五项与三个阈值常量。

### WP-G 旗舰链单次真实 live run 与归档（EC-07）

- 新增 `tools/goal132_live_run.py`（+ 必要支持件）：
  - 产品组合根 `assemble(ApiSettings(db_path=<全新数据路径>, agent_runtime=OPENHANDS_RUNTIME,
    allow_localhost_endpoints=<按环境开关>, workspace_allow_host_shell=True,
    experiment_design_source="plan", authored_safety_profile=..., workflow_lease_ttl_seconds=3600))`，
    用 `preflight_override` + `register_credential`（凭据只从 `.env`/环境读，不打印、不落盘）；
  - `os.environ.setdefault("RESEARCHOS_RETMAX", "20")`；方向、协议 `direction_to_manuscript_v1.yaml`；
  - 起本地服务器（复用 `goal126_live_support` 形态）或 TestClient；POST run；等终态；
  - 读面取证：`GET /runs/{id}`（状态/相）、`/runs/{id}/events`、`/runs/{id}/artifacts`，
    取 `manuscript.md` / `research_report.md` 字节；计算引用读数（正文引用编号集合、
    References 编号集合、References 条数、uncited reading 行）并落
    `.cursor/plans/goals/evidence/GOAL-20261222-132-live-run/readings.json` + `manuscript.md` +
    `research_report.md`；**先写盘再校验/汇报**；失败也写 `readings.json`（含 `reached_report=false`
    与 failure events）。
  - 命令行开关：`--out-dir`、`--direction`、`--timeout-seconds`；不硬编码凭据。
- 实际执行：先检查环境（`RESEARCHOS_AGENT_RUNTIME=openhands`、`RESEARCHOS_LIVE_E2E=1`、
  `.env` 有 `LLM_MAIN_KEY`、Docker 可用、中转站可达）；跑一次；归档；把结果摘要写入 GOAL
  迭代日志与 live-readings JSON。若不可达/失败：如实归档失败读数并登记原因，不伪造 PASS，
  按 GOAL `escalation_triggers`/终止规则处理（必要时 BLOCKED 或下一轮环境修复）。

### WP-H 收口（EC-08）

- 新增 `tools/verify_goal132_closeout.py` + `tools/goal132_closeout_assertions.py`（EC_COUNT=8、
  PROGRAM_SEQ=100、LADDER_GOAL=GOAL-20261222-132；公共面调 `standard_verdicts`；自身断言集
  覆盖八 EC 与证据文件；函数 ≤50 行/文件 ≤450 行）；
- 注册：`tests/tooling/test_closeout_verifiers_run_their_own_assertions.py` 的 `_VERIFIERS`
  追加 `tools/verify_goal132_closeout.py`（该文件 450 行，需同轮压一行注释腾位，不删断言）；
  `tests/tooling/test_tooling_scripts_meet_product_gates.py` 的 `IN_SCOPE` 追加
  `tools/goal132_closeout_assertions.py`、`tools/verify_goal132_closeout.py`、
  `tools/goal132_live_run.py`（及任何新 tools 文件）；
- 写 `RECHECK-20261222-132-citation-closure-and-live-readout.md`（PASS/PASS_WITH_WARNINGS）；
  `evidence/GOAL-20261222-132-live-readings.json`（八组读数 + summary）；两树判词归档；
- GOAL 翻 ACHIEVED、EC 全 PASS、残余连续、迭代日志/CI 台账补全；PLAN DONE（无未勾选项/占位，
  写「无可复用事实」）；ALL_PLAN 投影；MAINLINE 进展/修订行；
- 收口批次：全量 m0 + `run_m0_with_witness.py` → `run_record_witness.py` → `git pull --ff-only`
  → `git push origin main` → 轮询该批 tip 八 job/Push 三 job → record-only 回填台账（不列自己）
  → 仅重跑 record witness → 尾提交推送与终态确认。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/application tests/contracts tests/architecture/python tests/tooling -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向（EC-01…EC-05）
uv run --frozen --no-sync python -B -m pytest \
  tests/application/test_manuscript_assembler.py \
  tests/application/test_manuscript_assembly.py \
  tests/application/test_manuscript_reference_order.py \
  tests/application/test_manuscript_quality.py \
  tests/application/test_manuscript_references.py \
  tests/application/test_author_response.py \
  tests/application/run_orchestration/test_deliverable_reask.py \
  tests/application/run_orchestration/test_prior_retrieval.py \
  tests/contracts/test_arxiv_and_openalex_providers.py -q
uv run --frozen --no-sync python -B -m pytest \
  tests/architecture/python tests/tooling -q

# 记录面
uv run --frozen --no-sync python -B .cursor/skills/system-spec-check/scripts/validate_bundle.py
uv run --frozen --no-sync python -B .cursor/skills/governance-check/scripts/validate.py
uv run --frozen --no-sync python -B tools/docs_consistency_check.py

# live run（凭据只由操作者注入；先查门）
set -a; . ./.env; set +a
RESEARCHOS_AGENT_RUNTIME=openhands RESEARCHOS_LIVE_E2E=1 \
  uv run --frozen --no-sync python -B tools/goal132_live_run.py --out-dir .cursor/plans/goals/evidence/GOAL-20261222-132-live-run

# 收口
uv run --frozen --no-sync python -B tools/verify_goal132_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal132_closeout.py --root . --base-ref HEAD \
  --verdict-current .cursor/plans/goals/evidence/GOAL-20261222-132-verdict-current.txt \
  --verdict-clean .cursor/plans/goals/evidence/GOAL-20261222-132-verdict-clean.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 只读复核（file:line 见上表） | 已定界 |
| EV-01 | EC-01 | test | 手稿 References 过滤/编号保留/uncited 读数/越界与 `[0]` 拒绝 | 已做：`test_manuscript_assembler.py` / `test_manuscript_assembly.py` 三向用例通过 |
| EV-02 | EC-02 | test | 质量失败分类与 document 归因（manuscript/revision） | 已做：`test_revision_rejection_is_named.py` + 报告任务路径 |
| EV-03 | EC-03 | test | `[0]` 拒绝 + weakest_link 占位过滤 | 已做：`test_a_zero_citation_is_refused_by_name` / `test_placeholder_weakest_links_add_nothing` |
| EV-04 | EC-04 | test | 检索报告/计划真实检索标识验收（正反证/不适用/零回归） | 已做：`test_citation_requirement.py` 10 passed |
| EV-05 | EC-05 | test | arXiv 标识/作者/年份/期刊进参考文献 | 已做：`test_manuscript_arxiv_references.py` 2 passed |
| EV-06 | EC-06 | check | 阶梯/PRD/架构文档同步 + 记录面门 | 已做：文档在树；记录面判据绿 |
| EV-07 | EC-07 | live | 旗舰链单次 live run 证据目录（readings + manuscript + report） | 已做：`GOAL-20261222-132-live-run/`（run `bd005465-61cd-413e-9de7-f41542a69fac` SUCCEEDED，手稿 20 引用闭合） |
| EV-08 | EC-08 | check | 收口验证器 + RECHECK + 两证 + 两树 + CI 台账 | 已做：`verify_goal132_closeout.py` 0 FAIL；RECHECK 定稿；两树判词 sha256 相同；两证覆盖当前树；CI 台账回填 |

## 验收条件

- [x] AC-01 EC-01 语义落地：只列被引条目、保留原编号、uncited 读数、越界/`[0]` 拒绝
- [x] AC-02 EC-02/03 归因与占位修复有正反证
- [x] AC-03 EC-04 W-14 验收步接线且零回归
- [x] AC-04 EC-05 arXiv 元数据进表
- [x] AC-05 EC-06 文档/阶梯同步且治理与记录面门绿
- [x] AC-06 EC-07 旗舰链 live run 归档（如实成功或如实失败）
- [x] AC-07 EC-08 收口验证器 0 FAIL、两证覆盖、两树一致、CI 终态回填

## 状态历史

- 2026-12-23：建档。单轮 8 EC；用户拍板 W-12 口径与旗舰链单次 live run；本窗口只读计划。
- 2026-12-23：收口 DONE。八条 EC 全落地并由 RECHECK-20261222-132 复检；无可复用事实（实现与判定事实均在 RECHECK 与 GOAL 残余中）。

## 影响报告

- Domain/API/schema：不改 Domain 枚举/实体、不改 OpenAPI 结构；仅应用层手稿/参考文献/
  评审点解析与编排层验收步。
- 安全/凭据：无新增网络/能力面；live 仅用既有凭据环境变量，不回显不落盘。
- 兼容性/迁移：不改数据库 schema；手稿 `## References` 对「部分引用」场景由拒绝变为
  只列被引条目，属用户拍板的行为变更；无被引留白时旧产出不变（除脚注新行仅在有留白时）。
- 上游版本：无依赖升级。
- 下一项任务：待 EC 全 PASS 后按 AGENTS.md §14 报告。
