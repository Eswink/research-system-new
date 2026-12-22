---
id: RECHECK-20261220-131
slug: residuals-and-user-journey
title: GOAL-20261220-131 收口复检 —— 残余清零与用户旅程闭环
plan_id: PLAN-20261220-136
parent_goal: GOAL-20261220-131
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-22
updated_at: 2026-12-22
verifier: tools/verify_goal131_closeout.py
assertions: tools/goal131_closeout_assertions.py
verify_paths:
  - tools/verify_goal131_closeout.py
  - tools/goal131_closeout_assertions.py
---

# RECHECK-20261220-131

## 结论

十条 EC 均以**机械判据 + 反证臂**取证（判据文件在树、逐条可跑）。本轮在诚实的当前树上
执行定向套件、静态三门与收口验证器，结论为 `PASS_WITH_WARNINGS`。警告项不是未完成的 EC，
而是**如实登记的边界**：

- EC-01：本地 Command Code 代理在 2026-12-20 可达（`reachable: true`），4/5 模型实测通过
  `tool_calls` + `json_schema`；`commandcode-plan/subquadratic/subq-savant-1.4:free` 不在
  `GET /models` 列表，probe `skipped`，能力保持只声明 `CHAT`。`live-readings.json` 草稿曾把
  `skipped` 路径写成 `stealth`，已在收口提交中改为 `subquadratic`（证据 JSON 与 probe 逐字一致）。
- EC-08 / EC-09：arXiv / OpenAlex / web 源的可达性由运行机器网络决定，离线 mock + 离线
  反证臂为权威读数；外部可达性不写成固定事实。
- EC-09：`.tex` 导出依赖本机 TeX 引擎（本机 xelatex 可产 PDF；无引擎时只产 `.tex` 并点名
  依赖，不产假 PDF）；插图与导出的字节输出为确定性读数。
- EC-10：`live-readings.json` 的 `ec10` 组草稿曾声称验证器/断言集在树，当时两文件尚未落地；
  本轮已落盘 `tools/verify_goal131_closeout.py` + `tools/goal131_closeout_assertions.py`，
  `self_assertions_run_by_verifier` 现为真。

## 检查结果

| EC | 结论 | 判据（树内） |
| --- | --- | --- |
| EC-01 Command Code probe 升格 | PASS | `tools/probe_commandcode_capabilities.py`（只读，不回显凭据）；证据 `GOAL-20261220-131-commandcode-probe.json`（`reachable: true`，4 模型 `probed`，subq `skipped`）；`examples/config/models.yaml` 四项补 `TOOL_CALLING_NATIVE`/`STRUCTURED_OUTPUT_NATIVE`；`research_fast_tools` 追加四个通过模型；`tests/loaders/test_commandcode_capability_probe.py` / `test_commandcode_fallback_pool.py` / `test_free_model_only_policy.py`（14 passed / 1 skipped） |
| EC-02 W-14 更早轮次 | PASS | `packages/application/run_orchestration/prior_rounds.py`（`resolve_earlier_runs`：同 program `program_index < current`，升序/去重）；`prior_retrieval.py` / `review_outcome.py` 跨轮聚合（`prior_run_ids`）；`tests/application/run_orchestration/test_prior_rounds_scope.py` 8 passed（跨 program 不可读、无更早带理由） |
| EC-03 idea 选择门 | PASS | `hypothesis_gate.py` / `hypothesis_selection.py`（`assemble_hypothesis_set` + `register_and_gate_hypothesis` 落库 `HypothesisSet`）；`GET /runs/{id}/hypotheses`（无 store 503）；`ApprovalDecisionDto.selected_candidate`（未知 422、缺省二值语义不变）；`deep_analysis` 相 + `hypothesis_deep_analysis` 合约；`test_hypothesis_selection_gate.py` 9 + `test_hypothesis_selection_api.py` 5 passed |
| EC-04 环境自检 + 镜像回退 | PASS | `adapters/execution/environment_probe.py`（真实内存/磁盘/CPU/GPU/主机可达）；`environment_check.py`（`record_environment_probe` 一次性制品 + `HOST ENVIRONMENT` 提示词槽位 + `mirror_decision` 三态）；两组合根注入；`test_environment_probe.py` 10 passed（不写死、无 GPU 带理由、`network.public` 仍 deny） |
| EC-05 协议级目标循环 | PASS | `METRIC_TARGET_MET` 枚举 + 求值器（fail-closed）；`BackEdgeWhen.TARGET_NOT_MET` + `metric_target_not_met` 生产者；`test_metric_target_loop.py` 11 passed（不达标回边/达标继续/有界/未声明协议不变）；旗舰精确 DP 32 ≤ 64 |
| EC-06 程序级 goal target | PASS | `ResearchProgram.goal_target`（缺省 None 零回归）；`goal_target_decision`（达标 STOP_RULE / 未达标 CONTINUE / 超 max_rounds STOP_GUARDRAIL，缺读数点名）；`POST /projects/{id}/programs` 接受并回显；`test_program_goal_target.py` 10 + e2e 4 passed；零新增域实体/migration |
| EC-07 用户自定义 skill | PASS | `SkillSpec.instruction`（上限 2000）；`adapters/contracts/user_skills.py::scan_user_skills`（白名单后缀、冲突/格式错点名）；`skill_prompt.py` + `extra_prompt_sections.py`（SKILL 段、截断标注 `[truncated]`、缺省逐字节不变）；`test_user_skill_prompt.py` 18 passed；越权仍 `AGENT_PERMISSION_DENIED` |
| EC-08 学术源 | PASS | `adapters/research_tools/arxiv.py`（Atom search/read）+ `openalex.py`（`citation.inspect` / `literature.search`）；`session_exposed: false`（运行链专用）；`retrieval_wiring` 扩到 4 源 + failover `(ncbi_eutils, arxiv)`；`test_arxiv_and_openalex_providers.py` 26 passed |
| EC-09 网页搜索/抓取 + 插图/导出 | PASS | `web.search` / `web.fetch` 能力 + allowlist provider（白名单域、http(s)、越界重定向拒、有界截断，`network.public` 仍 deny；17 passed）；`figure_pipeline.py`（canonical `{run_id}:figure_1`，无图逐字不变；3 passed）；`manuscript_export.py` + `tex_toolchain.py`（无 TeX 只产来源并点名依赖，不产假 PDF；7 passed） |
| EC-10 收口证据与残余 | PASS | `GOAL-20261220-131-live-readings.json`（10 组读数）；`tools/verify_goal131_closeout.py` + `tools/goal131_closeout_assertions.py` 在 `_VERIFIERS` / `IN_SCOPE` 登记；MAINLINE 阶梯五域收录本 GOAL 并更新「下一级」；残余 `W-1…W-22` 连续 |

## 逐条证据

| EC | 取真读数 | 反证臂 |
| --- | --- | --- |
| EC-01 | probe 新证据 `reachable: true`，4 模型 `tool_calls.supported` + `json_schema.supported` 全真；subq `skipped`；`AUTHORIZED_PAID_MODELS` 原集合按位未动 | 声明与实测不符 ⇒ 判据红；不可达却声明工具能力 ⇒ 红；评审链含 commandcode ⇒ 红 |
| EC-02 | 同 program 全部更早轮次按 `program_index` 升序聚合、去重、有界 | 更早轮次可见；改更早制品/判词 ⇒ 判定变化；跨 program 仍读不到；无更早不适用带理由 |
| EC-03 | 三簇制品 → `HypothesisSet`（N≥8、排序排列、恰一 selected、`evidence:` 链接）；用户裁决可指定 `selected_candidate` | 未落库/未选 ⇒ 门不过；未知 id 422；缺默认语义不变；无 store 503 点名 |
| EC-04 | 宿主读数来自真实接口，GPU 无则 `NOT_APPLICABLE` 带理由；探测值随机器变化（非硬编码） | 无外网 + 声明镜像 ⇒ 走镜像并标注；无外网无镜像 ⇒ 点名不可达；无 GPU 不编造；值不符 ⇒ 红 |
| EC-05 | 目标判据 fail-closed；未声明目标的协议字节不变；`max_iterations` 上界为精确 DP 32 ≤ 64 | 不达标却不回边/达标却回边/超上界仍重入 ⇒ 红 |
| EC-06 | `goal_target_decision` 三态决定 + `cited_facts` 逐字读数；缺读数 `metric <name>=missing` 点名 | 未达标续/达标停/未声明零回归/不新增域实体 |
| EC-07 | 自定义 skill 文件在场 ⇒ 提示词含 SKILL 段且截断可见；无 instruction ⇒ 提示词逐字节不变 | 删文件点名缺席；越权能力 preflight 仍拒；不放宽策略 |
| EC-08 | 离线 mock 下 failover 顺序可判；域名白名单外零请求；运行链专用（不入会话相） | 声明↔实现不符 ⇒ 红；超时/瞬时/永久分类各有断言 |
| EC-09 | 白名单外域名 / 越界重定向在发请求前被拒；无图手稿逐字节不变；无引擎只写 `.tex` 并点名依赖 | 越界拒；无图零回归；无 TeX 不产假 PDF；`network.public` 仍 deny |
| EC-10 | 证据 JSON 十组读数；残余计数 22；验证器自加载断言集在树；MAINLINE 阶梯五域收录本 GOAL | 读数缺项 / 阶梯未收 ⇒ 验证器红；残余断号 ⇒ 红；断言集按 `test_closeout_verifiers_run_their_own_assertions.py` 零判负 |

## 判据/产品侧抓到并修的缺陷（本轮）

- **合约总数钉住值随新合约变动**：GOAL-131 EC-03 新增 `hypothesis_deep_analysis` 合约（46→47），
  历史 `goal113` 断言 `contracts-load-forty-six` 因 `len(contracts)==46` 判负（拖红
  `test_closeout_verifiers_run_their_own_assertions.py`）。按既定先例（34→43→46）把常数改为 47
  并沿用同一 verdict 名，断言强度不变（仍是精确常数）。
- **`live-readings.json` 草稿与事实不符**：`skipped` 模型路径写成 `stealth`（证据为
  `subquadratic`），且 `ec10_closeout` 指向尚不在树的验证器并声称 `self_assertions_run_by_verifier: true`；
  收口提交把两处改为实测事实。
- **`test_closeout_verifiers_run_their_own_assertions.py` 贴 450 行上限**：新增 `_VERIFIERS` 条目
  需压缩同文件的一处注释（未删任何断言）以保住规模门。

## 残余与边界

本 GOAL 内的残余按 `W-1…W-22` 本地编号（逐条原文见 GOAL 的「残余与未覆盖范围」节）。需要拍板/知情的：

- `W-17`：宿主环境探测是只读快照；镜像回退只对声明了镜像源的 provider 生效。
- `W-18`：协议级 `target_not_met` 与程序级 goal target 只认落库读数，模型自报不作数。
- `W-19` / `W-20` / `W-21`：用户 skill 有界截断、学术源可达性依赖网络、`.tex` 依赖 TeX 工具链。
- `W-22`：idea 选择门只支持单选（一枚 `selected_id`）。
