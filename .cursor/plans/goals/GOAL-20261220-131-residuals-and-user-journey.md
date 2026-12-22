---
id: GOAL-20261220-131
slug: residuals-and-user-journey
title: 残余清零与用户旅程闭环 —— 残余四项结清、多候选 idea 选择、环境自检、goal 有界循环、用户 skill、学术源与网页搜索、插图与导出
status: ACHIEVED
created_at: 2026-12-20
updated_at: 2026-12-22
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261220-131-residuals-and-user-journey.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 99（GOAL 号 131）。用户 2026-12-19/20 要求：先完成上轮引用的残余（W-10/W-13 Command Code probe
    升格、W-14 口径扩大、W-1/W-3/W-9/W-11），再让科研系统更好：补齐「方向→文献/全网→多候选 idea 供
    人选择→深度分析→环境自检（内存/磁盘/GPU 显存/网络，不通自动用镜像）→自动进入 goal/plan 有界
    循环（不达标设目标与最大次数重试）→达标后论文撰写→评审打分（允许用户自定义 skill 帮助产出论文、
    图片）→补齐 research tools」。拍板：① 单轮全做；② 自定义 skill = skills.yaml 加指令文本 + 用户
    目录扫描；③ 工具 = 学术源（arXiv + OpenAlex/Crossref）+ allowlist 网页搜索/抓取；④ goal 模式 =
    协议级有界目标回边 + 程序级 goal target 都做。沿用全权限预授权；本地优先 · 批次推送：每 cycle 只跑
    本地门，push 与 CI 只在收口时一次。收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261218-130
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  结清上轮四条残余，并建成用户旅程闭环：多候选 idea 供人选择、环境自检与镜像回退、协议级与程序级
  goal 有界循环、用户自定义 skill 注入提示词、学术源与 allowlist 网页搜索、插图与论文导出管线。
exit_criteria:
  - id: EC-01
    criterion: >-
      **残余 · Command Code probe 重跑升格（W-10/W-13）**：上轮 probe 证据
      （`.cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json`）`reachable: false`
      （当时本地代理不可达），五个 `:free` 模型只声明 `CHAT`。用户已重启本地代理，2026-12-20 实测
      `GET http://127.0.0.1:3425/v1/models` 200 且命令码免费模型在列 4 个（`crux-alpha`、`flint-v1.1`、
      `beam-contributor`、`glyph-cluster`；`subq-savant-1.4` 不在本次列表）。要求：① 确认代理可达后
      重跑 `tools/probe_commandcode_capabilities.py`（带既有显式开关 `--allow-localhost` /
      `RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS=1`，**不打印凭据**）写出新证据
      `.cursor/plans/goals/evidence/GOAL-20261220-131-commandcode-probe.json`；② 按实测把**通过**的
      模型在 `examples/config/models.yaml` 补 `TOOL_CALLING_NATIVE` / `STRUCTURED_OUTPUT_NATIVE`
      （`tool_calls.supported` ⇔ `TOOL_CALLING_NATIVE`；`json_schema.supported` ⇔
      `STRUCTURED_OUTPUT_NATIVE`），未通过保持 `CHAT` 并登记原因；③ 只有通过工具调用实测的模型才
      允许进 `research_fast_tools` 类（工具角色）候选；评审 profile 零引用；`AUTHORIZED_PAID_MODELS`
      不动。若代理仍不可达 ⇒ 证据照记 `reachable: false`、保持 `CHAT` 并把此 EC 标为**未通过待环境**；
      不得伪绿。同步判据：`tests/loaders/test_commandcode_capability_probe.py` 与
      `tests/loaders/test_commandcode_fallback_pool.py` 指向新证据/新闭环；旧证据保留为历史。
    verify: >-
      反证：声称能力与 probe 证据不符 ⇒ 判据红；不可达却声明工具能力 ⇒ 红；评审链含 commandcode ⇒ 红；
      代理不可达时证据 `reachable:false` 且各模型 `status=skipped`（不伪装通过）。
    status: PASS
  - id: EC-02
    criterion: >-
      **残余 · W-14 口径扩大**：`prior_retrieval.py`（`:137-149`）、`review_outcome.py`
      （`:202-222`）与两项验收判据（`PRIOR_RETRIEVAL_CITED` / `PRIOR_REVIEW_ADDRESSED`）今天只看
      同一 program 的上一轮 `prior[-1]`；更早轮次读不到。要求：① 读取器改为按 `program_index < current`
      取**同 program 全部更早轮次**（`RunStore.for_program` 过滤、`program_index` 升序聚合、去重、
      同有界上限、确定性）；② 无更早轮次 ⇒ 不适用并带理由（不空真）；③ 更早（非最近）轮次的材料 /
      判词现在可见，改更早制品或判词 ⇒ 判据判定变化；④ 跨 program 仍读不到（显式臂）；⑤ 两项判据的
      docstring 与合约声明同步（口径从「上一轮」改为「更早轮次」）。
    verify: >-
      反证：更早轮次（非上一轮）的材料 / 判词现在可见；改更早制品 / 判词 ⇒ 判据判定变化；跨 program
      仍读不到；无更早轮次不适用且理由非空；未声明判据的合约逐字不变。
    status: PASS
  - id: EC-03
    criterion: >-
      **用户旅程 · 多候选 idea 选择门（人选题）**：`hypothesis_ideation_v1`（ideate→score→select）与
      `HypothesisSet`（N≥8、恰一 selected、每候选有 `evidence:` 链接）已在
      `packages/domain/hypotheses.py` / `HypothesisStore` 端口 + SQLite 适配器，但执行体未接线（无 run
      自动落库、无 HTTP 读面、`select` 由模型选而非用户选）。要求：① 把核要假说三簇（候选 / 评分 /
      选择）接进一次真跑，确定性执行体按既有 `HypothesisStore` 端口**落库 `HypothesisSet`**（不新增域
      实体；复用既有候选模型契约）；② 新增 `GET /runs/{id}/hypotheses` 只读面（`HypothesisStore.for_run`
      + 候选 / 排序 / 理由 / 证据链接）；③ 选择门：候选列表附在审批 `context` 声明事实里，用户裁决可
      指定 `selected_id`（扩展审批决策 DTO：`decision=approve` + 可选 `selected_candidate`；缺省不指定时
      既有二值 approve/deny 语义逐字不变）；④ 选中候选进入**深度分析相**（既有 `plan` 相或新增
      `deep_analysis` 相读取选中候选做深化）；⑤ 未知 candidate id ⇒ 422 点名；无 hypothesis store ⇒
      503 点名（不伪装）。
    verify: >-
      反证：未落库 / 未选 ⇒ 门不过；未知 candidate id ⇒ 422 点名；不指定 `selected` 时既有 approve /
      deny 语义逐字不变；无 `HypothesisStore` ⇒ 503 点名；真跑产出 `HypothesisSet` 且读面可读。
    status: PASS
  - id: EC-04
    criterion: >-
      **用户旅程 · 环境自检（宿主 / GPU / 网络 + 镜像回退）**：今天只有 worker 侧 GPU probe
      （`adapters/execution/gpu_probe.py`）与模型端点连通探测（`preflight_support.py:35-44,86-99`）；
      无宿主内存 / 磁盘 / CPU / GPU 显存探测、无外网可达性探测、无镜像源回退。要求：① 新增确定性
      环境探测（应用层纯函数 + adapter 读口；用已有 `os` / `shutil` / `sys`，不增依赖；GPU 复用
      `gpu_probe.py` / `nvidia-smi`，可得才报、不可得报 `NOT_APPLICABLE` / `UNKNOWN` 带理由，不编造）：
      内存总量 / 可用、磁盘总量 / 可用、CPU 核数、GPU 型号 / 显存、外网与镜像可达性（到声明主机集合，
      如 `arxiv.org` / `export.arxiv.org` / 镜像主机）；② 一次性产出一个 `environment_probe` 制品
      （JSON，读数为真实读数不写死）；③ 探测结果作为 run 的冻结事实 / 提示词的新槽位（缺省零回归）；
      ④ 镜像回退：外网不可达而声明了镜像源时，检索 provider 基址按声明回退（复用 `EndpointUrlPolicy`
      / `network_domains` 与 failover 链，不新增白名单外访问）。
    verify: >-
      反证：无外网 + 有镜像 ⇒ 走镜像且证据标注所用源；无外网且无镜像 ⇒ 点名不可达、不伪装成功；无 GPU
      机器 ⇒ GPU 字段 `NOT_APPLICABLE` 带理由；探测值不得写死（从真实读数算）；探测值与真实读数不一致
      ⇒ 判据红。
    status: PASS
  - id: EC-05
    criterion: >-
      **用户旅程 · 协议级目标循环（goal 模式）**：协议级 L2 回边今天只有失败类 `when`
      （`gate_rejected` / `experiment_failed` / `review_rejected` / `audit_incomplete` /
      `review_unavailable`），没有「目标指标达标与否」类分支。要求：① 新增验收判据 `METRIC_TARGET_MET`
      （目标相声明目标指标 + 阈值结构化字段：`metric` / `operator` / `threshold`；不复用
      `REVIEW_SCORE`）并在 `AcceptanceCriterionType` + schema + 求值器落地；② `BackEdgeWhen` 增加
      `target_not_met` 闭集成员（schema + loader + `classify_rejection` 生产者）；③ 实验 / 分析相结果
      不达标 ⇒ 命中 `target_not_met` 回边回到上游 `plan` / `experiment`，**有界** `max_iterations`
      （用既有 DP 上界，旗舰仍 ≤64）；每次重入必须换一版（`iteration_audit` 的
      `script_change.changed` 或 plan digest 变化）；达标 ⇒ 继续下游；超 `max_iterations` ⇒ 终态可读。
    verify: >-
      反证：不达标但不回边 ⇒ 红；达标却回边 ⇒ 红；超上界仍重入 ⇒ 红；未声明目标判据的协议逐字不变；
      旗舰最坏相数仍 ≤64。
    status: PASS
  - id: EC-06
    criterion: >-
      **用户旅程 · 程序级 goal target**：`ResearchProgram` 已有 `max_runs` /
      `max_attempts_per_index` / `continue_rule`（`packages/domain/program.py:123-171`），无 goal
      target 声明。要求：① `ResearchProgram` 增可选 goal target（指标名 + 阈值 + 最大轮数结构化，
      缺省 `None` ⇒ 逐字不变；优先复用 program 行的 JSON inline 字段，不新增域实体）；②
      `POST /projects/{id}/programs` 接受它；③ `advance_program` 在每轮终态后用该轮落库读数判「达标 ⇒
      正常停 / STOP_RULE」「未达标且未超最大轮数 ⇒ CONTINUE」「超最大轮数 ⇒ STOP_GUARDRAIL 并点名」；
      ④ 决策 `cited_facts` 带逐字读数与阈值；⑤ 读面 `ProgramDetailDto` 暴露 goal target 与达标状态。
    verify: >-
      反证：不达标 2 轮 ⇒ 第 3 轮起（若 `max_runs=3` 则停 guardrail 带理由）；达标即停；未声明目标 ⇒
      行为逐字不变；不新增域实体 / migration。
    status: PASS
  - id: EC-07
    criterion: >-
      **用户旅程 · 用户自定义 skill（skills.yaml 指令 + 用户目录）**：`SkillSpec` 今天只有
      id / version / capabilities / description / status / digest（`packages/domain/tools.py:52-58`、
      `schemas/skill.schema.json`），skill 只过 preflight 存在性 / digest / 能力并集，**不进会话提示词**。
      要求：① `SkillSpec` 增可选 `instruction`（有界文本，缺省 `None` ⇒ 现状零回归），
      `schemas/skill.schema.json`、`roles_loaders`、`examples/config/skills.yaml` 同步；② **用户目录**：
      新增声明目录（如 `data/user-skills/` 或 `RESEARCHOS_USER_SKILLS_DIR`，gitignored；白名单后缀
      `*.md` / `*.yaml`，含 frontmatter id / version / description / capabilities / instruction）扫描
      并入 skill 目录（幂等、带 digest、与内置 skill 冲突点名、缺失 / 格式错点名）；③ **提示词注入**：
      会话提示词新增「SKILL」段，按本任务 role / agent 引用的 skill 注入各自 `instruction` 的有界渲染
      （上限 + 截断标注；缺省 `None` ⇒ 提示词逐字节不变）；④ skill 仍只声明能力不授权（越权仍被
      preflight / policy 拒）。
    verify: >-
      反证：自定义 skill 文件在场 ⇒ 提示词出现且截断可见；删文件 ⇒ 不出现并点名；越权能力仍被
      preflight / policy 拒；不放宽任何策略；未声明 `instruction` ⇒ 提示词逐字节不变。
    status: PASS
  - id: EC-08
    criterion: >-
      **工具补齐 · 学术源（arXiv + OpenAlex/Crossref）**：今天学术源只有 NCBI eutils 与 Europe PMC
      （`examples/config/tool_providers.yaml:89-151`），无 arXiv、无 OpenAlex / Crossref。要求：① 新增
      arXiv REST provider（`literature.search` / `literature.read`，`network_domains:
      [export.arxiv.org, arxiv.org]`，复用 Europe PMC / NCBI 的解析 / 重试 / 熔断 / egress 模式，
      `spill_threshold_bytes=1`）；② 新增 OpenAlex **或** Crossref 之一做元数据 / 引用图
      （`citation.inspect` 或 `literature.search` / `literature.read`；域名声明）；③ `tool_providers.yaml`
      声明、`retrieval_wiring` 纳入 failover 链（arXiv 作为可用后备源）、`policy.yaml` 允许相应能力
      （`literature.*` 已在既有域下，按现有 scope 规则核对）；④ 离线 mock + 可达 smoke（不可达点名 skip）。
    verify: >-
      反证：provider 声明 ↔ 实现判据绿；新域名不在白名单 ⇒ 零请求；离线 mock 下 failover 顺序可判；
      不可达 ⇒ 点名 skip 不伪装。
    status: PASS
  - id: EC-09
    criterion: >-
      **工具补齐 · allowlist 网页搜索 / 抓取 + 插图与论文管线**：① 新增 `web.search` / `web.fetch`
      能力与一个 allowlist 域内的 web 搜索 / 抓取 provider（`network.public` 保持 deny；只走
      `network.academic` + 声明域名的 `network_domains` 白名单，域名集合声明且可判；`web.fetch`
      有界返回 + 截断标注 + 仅 http(s) + 拒绝重定向到白名单外；搜索源不可达 ⇒ 降级点名）；② **插图
      管线**：实验 / 分析相可产 `figure.png`（matplotlib 已在 analysis 镜像）→ 手稿汇编器把手稿中
      的图引用替换 / 嵌入为可读制品（`manuscript.md` 带图链接 + 新 `figure` 制品进 canonical），
      有确定性判据；③ **论文导出**：`manuscript.md` + 图的可选 `.tex` / PDF 转换（若环境无 TeX，则
      产 `.tex` 源码 + 点名依赖，不伪装 PDF）。
    verify: >-
      反证：白名单外域名 ⇒ 拒；重定向越界 ⇒ 拒；无图 ⇒ 手稿逐字不变；无 TeX ⇒ 点名不产假 PDF；
      `network.public` 仍 deny。
    status: PASS
  - id: EC-10
    criterion: >-
      **收口证据与残余**：证据 JSON 落 `evidence/GOAL-20261220-131-live-readings.json`（W-10/W-13
      probe 新读数、W-14 两向按压、idea 选择门实跑、环境探测（GPU / 磁盘 / 网络 / 镜像）读数、协议级
      与程序级目标循环读数、用户 skill 注入读数、arXiv / Crossref / web provider 离线 + 可达读数、插图 /
      导出读数）；MAINLINE 阶梯「检索 / 计划 / 实验 / 复检 / 迭代」按既有规矩收本 GOAL 并写入四域
      「下一级」；残余 `W-1…` 连续（GOAL 内本地编号）；收口验证器 `tools/verify_goal131_closeout.py`
      + `tools/goal131_closeout_assertions.py` 登记 `_VERIFIERS` 与 `IN_SCOPE`。
    verify: >-
      反证：读数缺项 / 阶梯未收本 GOAL ⇒ 收口验证器或阶梯判据红；残余断号 ⇒ 判据红；验证器自身断言集
      按 `tests/tooling/test_closeout_verifiers_run_their_own_assertions.py` 可执行且本树零判负。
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
    - 放松策略约束（workspace.write.code 租约 + /code；code.execute 沙箱；AUTHORIZED_PAID_MODELS 不动；AUTHORED_ALLOWED_BY_DEFAULT 仍 False；network.public 仍 deny；默认 EndpointUrlPolicy 仍拒 localhost）
    - 把 COMMANDCODE_API_KEY 的值或任何凭据写进 examples/、tests/、docs/、提交或证据文件
    - 把 commandcode 模型接进评审 profile 或主目标
    - 把默认 EndpointUrlPolicy 改成放行 localhost
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - 新增验收判据或 goal target 需要新增域实体或 migration
  - 用户自定义 skill 或环境探测需要放开默认策略约束
  - 见证绿门判词导致既有已收口 GOAL 的验证器大面积 FAIL 且无法按事实修绿
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261220-136-residuals-and-user-journey.md
memory_entries: []
---

# GOAL-20261220-131 — 残余清零与用户旅程闭环

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-130 收口时八条 EC 全 PASS、两枚见证真绿、CI 八 job
全成功；但留下四条残余（W-10/W-13 Command Code probe 升格、W-14 更早轮次 / 跨 program、
W-1/W-3/W-9/W-11 等承接口径），且用户旅程（多候选 idea 选择、环境自检、goal 有界循环、
用户 skill、学术源与网页搜索、插图与导出）尚未闭环。本轮单轮 10 EC 全部落地。

**建档依据（2026-12-20 实测，HEAD `7ff942e1`）**

### 残余四项

| 事实 | 落点 |
| --- | --- |
| probe 证据 `reachable:false`；代理现已重启可达（`GET /v1/models` 200，4 个 commandcode `:free` 在列；`subq-savant-1.4` 不在） | `.cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json`、`tools/probe_commandcode_capabilities.py:44-50` |
| 五项只声明 `CHAT`；`commandcode_free` 在 `research_fast.fallback`；`research_fast_tools` 不含 commandcode；评审链零引用 | `examples/config/models.yaml:173-211`、`examples/config/model_profiles.yaml` |
| 能力声明 == 实测判据；评审链不引用判据；`_UNTAGGED_EXEMPT` 等历史断言 | `tests/loaders/test_commandcode_capability_probe.py`、`tests/loaders/test_commandcode_fallback_pool.py:87-116`、`tests/loaders/test_free_model_only_policy.py:376-396` |
| W-14：`prior_retrieval` / `review_outcome` 只看同 program 上一轮 `prior[-1]` | `packages/application/run_orchestration/prior_retrieval.py:137-149`、`review_outcome.py:202-222` |
| W-1 / W-3 / W-9 / W-11：检索腿依赖外网、执行池只扩容控制面、LLM 回退按声明候选逐个一次、本地代理是 localhost 默认拒 | GOAL-130 残余 `W-1`、`W-3`、`W-9`、`W-11` |

### 用户旅程七面

| 面 | 事实 | 落点 |
| --- | --- | --- |
| 多候选 idea 选择 | `hypothesis_ideation_v1` 三相 + `HypothesisSet`（N≥8、恰一 selected、每候选有 `evidence:` 链接）+ `HypothesisStore` 端口与 SQLite 适配器均在，但执行体未接线；无 HTTP 读面；选择门只有二值 approve/deny | `examples/protocols/hypothesis_ideation_v1.yaml`、`packages/domain/hypotheses.py:81-118`、`packages/application/ports/hypothesis_store.py:24-26`、`adapters/sqlite/hypothesis_store.py`、`services/api/dto/approvals.py:21-22`、`services/api/routers/approvals.py:106-151` |
| 环境自检 | 只有 worker 侧 GPU probe（需 GPU sandbox 镜像）+ 模型端点连通探测；无宿主内存 / 磁盘 / CPU / GPU 显存 / 外网可达性探测；无镜像源回退；无 `psutil` / `shutil.disk_usage` 命中 | `adapters/execution/gpu_probe.py:138-160`、`services/api/preflight_support.py:35-44,86-99` |
| 协议级 goal 循环 | L2 回边 `when` 只有失败类；`METRIC_THRESHOLD` 只在任务验收门里；无 `target_not_met` 分支；旗舰 `worst_case_phases` 32、上限 64 | `packages/domain/protocols.py` `BackEdgeWhen`、`packages/domain/acceptance.py:121-135`、`packages/application/protocol_compile/back_edges.py` |
| 程序级 goal target | `ResearchProgram` 有 `max_runs` / `max_attempts_per_index` / `continue_rule`，无 goal target 声明；`advance_program` 已存在 | `packages/domain/program.py:123-171`、`services/api/routers/programs.py:104-140` |
| 用户自定义 skill | `SkillSpec` 无 `instruction`；skill 只过 preflight 存在性 / digest / 能力并集，不进会话提示词；`.agents/skills` / `.cursor/skills` 是开发侧资产 | `packages/domain/tools.py:52-58`、`schemas/skill.schema.json`、`examples/config/skills.yaml`、`packages/application/preflight/role_checks.py:127-159` |
| 学术源与网页搜索 | 只有 NCBI + Europe PMC；无 arXiv、无 OpenAlex / Crossref、无 web 搜索 / 抓取；`network.public` deny | `examples/config/tool_providers.yaml:89-151`、`examples/config/policy.yaml:71-72,104-105`、`examples/config/capabilities.yaml` |
| 插图与导出 | 手稿 `manuscript.md` 只有数据表无插图；无 LaTeX / PDF 导出；matplotlib 已在 analysis 镜像 | `packages/application/run_orchestration/manuscript_assembler.py`（或同名汇编器）、`adapters/execution/executor_wiring.py:35-38` |

**如实登记（不得读成已完成）**：

- **凭据只进 gitignored `.env`**：`COMMANDCODE_API_KEY` 的值不写进任何树内文件；证据只写
  「键已在 `.env`，未回显」。probe 不打印凭据。
- **不手改见证 JSON**：两枚见证只能由 `run_m0_with_witness.py` / `run_record_witness.py` 重跑写出。
- **不新增域实体 / migration / `ResourceType` / 预算端口**：EC-05 / EC-06 / EC-07 优先走结构化
  声明字段与既有端口；若必须新增域实体或 migration ⇒ 停下走 escalation。
- **不放松策略约束**：`AUTHORIZED_PAID_MODELS` 不动；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；
  `network.public` 仍 deny；默认 `EndpointUrlPolicy` 仍拒 localhost。
- **skill 只声明能力不授权**：用户 skill 目录只扫白名单路径与后缀。
- **Command Code 只按实测补能力声明并只进工具类候选**：不得进评审 profile 或主目标。
- **无 GPU / 无 TeX / 代理不可达都点名如实登记**，不编造、不伪绿。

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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal131` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：十条 EC 全 PASS + 独立 RECHECK `PASS` / `PASS_WITH_WARNINGS` +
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

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | 见「CI 台账」 | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…10 全 PENDING | cycle 1 = WP-A Command Code probe 重跑升格（EC-01） |
| 1 | WP-A（EC-01） | `3877bca8`（probe 重跑与升格） | probe 可达（`reachable:true`）：crux/flint/beam/glyph 实测通过 `tool_calls` + `json_schema`（`subq-savant-1.4` 不在 `/models` ⇒ skipped）；`models.yaml` 四项补 `TOOL_CALLING_NATIVE`/`STRUCTURED_OUTPUT_NATIVE`；`research_fast_tools` 追加四个通过模型；`test_commandcode_capability_probe.py` / `test_commandcode_fallback_pool.py` / `test_free_model_only_policy.py` 三向反证臂；loaders 69 passed / 2 skipped | 见「CI 台账」 | — | EC-02…10 PENDING | cycle 2 = WP-B W-14 更早轮次口径扩大（EC-02） |
| 2 | WP-B（EC-02） | `8e6b25b9`（更早轮次口径） | `prior_rounds.resolve_earlier_runs` 取同 program `program_index < current` 全部更早 run（升序/去重）；`prior_retrieval` 跨轮聚合去重有界（`prior_run_ids`）；`review_outcome` 跨轮判词聚合；跨 program 仍读不到；无更早带理由；新判据 `test_prior_rounds_scope.py` 8 passed；run_orchestration 605 passed；goal093 断言集回归绿 | 见「CI 台账」 | — | EC-03…10 PENDING | cycle 3 = WP-C 多候选 idea 选择门（EC-03） |
| 3 | WP-C（EC-03） | `710f0550`（选择门 + deep_analysis） | 确定装配 `assemble_hypothesis_set`（三簇制品 → `HypothesisSet`：N≥8、排序排列、恰一 selected、`evidence:` 链接）；`HypothesisStore` 落库；选择门审批 `hypothesis-select:`（context=候选 JSON）；`approval` decide 加 `selected_candidate`（未知 id 422，缺省二值语义不变）；`GET /runs/{id}/hypotheses` 读面（无 store 503 点名）；`deep_analysis` 相（选中候选段）；`loaders` / `run_orchestration` 614 passed；`domain/adapters` 1188 passed；OpenAPI 快照重生成 | 见「CI 台账」 | — | EC-04…10 PENDING | cycle 4 = WP-D 环境自检 + 镜像回退（EC-04） |
| 4 | WP-D（EC-04） | `84b6870a`（环境自检 + 镜像回退） | adapter 读口 `read_environment`（真实内存/磁盘/CPU/GPU/主机）；`EnvironmentView` 快照 + `environment_prompt` 槽位（缺省零回归）；`_record_environment_probe` 一次性写 `{run_id}:environment_probe` 制品；镜像回退 `mirror_decision` 三态 + `mirror_base_url_for`（声明镜像按可达性回退，白名单仍约束）；两组合根注入 `environment_reader`；`test_environment_probe.py` 10 passed；run_orchestration+architecture+contracts 1627 passed / 72 skipped | 见「CI 台账」 | — | EC-05…10 PENDING | cycle 5 = WP-E 协议级目标循环（EC-05） |
| 5 | WP-E（EC-05） | `7387e333`（METRIC_TARGET_MET + target_not_met） | `METRIC_TARGET_MET` 枚举+schema+求值器（metric/operator/threshold，fail-closed）；`BackEdgeWhen.TARGET_NOT_MET` 枚举+schema+`classify_rejection`/`rejection_for` 生产者；`metric_target_not_met(gate)` 生产标记并接到 agent/experiment/report 三门；`test_metric_target_loop.py` 11 passed；contracts+architecture+domain 1497 passed / 72 skipped | 见「CI 台账」 | — | EC-06…10 PENDING | cycle 6 = WP-F 程序级 goal target（EC-06） |
| 6 | WP-F（EC-06） | `95646bc0`（program goal target） | `ResearchGoalTarget`（metric/operator/threshold/max_rounds，Decimal）+ `goal_target_met`；`ResearchProgram.goal_target` 缺省 None 零回归；内联 `continue_rule_json` 键（SQLite + PG 同口径，零 migration）；`goal_target_decision`（达标 STOP_RULE / 未达标 CONTINUE / 超 max_rounds STOP_GUARDRAIL；缺读数 `metric <name>=missing` 点名不伪装）；`goal_reading_for(deps)` 从 `experiment_result.json` metrics 读；`POST /projects/{id}/programs` 接受 `goal_target` + 读面回显；`test_program_goal_target.py` 10 + e2e `test_program_goal_target_on_the_run_path.py` 4 passed；规模门 19 处违规清零（拆 `extra_prompt_sections` / `selection_gate_decision` / `record_environment_probe`，1632 passed）；regression 719 passed / 7 skipped；OpenAPI 重生成 | 见「CI 台账」 | — | EC-07…10 PENDING | cycle 7 = WP-G 用户自定义 skill（EC-07） |
| 7 | WP-G（EC-07） | `3be2eca5`（skill 指令 + 用户目录 + SKILL 段） | `SkillSpec.instruction`（`MAX_SKILL_INSTRUCTION_CHARS=2000`，digest 随 instruction 变、缺省 None 旧口径逐字不变）；`schemas/skill.schema.json` + loader + `examples/config/skills.yaml` 六条内置指令；用户目录 `adapters/contracts/user_skills.py`（白名单 `*.md` frontmatter / `*.yaml`、带 digest、冲突/格式错/重复点名、缺目录空）；`skill_prompt` 渲染（`MAX_SKILL_PROMPT_CHARS=4000` 截断标注 `[truncated]`、缺 instruction 空串）→ `compose_prompt(skill=...)` SKILL 段 + 唯一标题守卫；`session_prompts.skill_prompt` → `run_session` → `AgentSessionSpec.skill_prompt` → `session_builder`；`_spec_context` 按 role/agent 引用 skill 装配；catalog/merge 合并用户目录；`test_user_skill_prompt.py` 18 passed；越权 capability 仍 `AGENT_PERMISSION_DENIED`；规模门 1635 passed；contracts+architecture+preflight+orchestration 1768 passed / 72 skipped | 见「CI 台账」 | — | EC-08…10 PENDING | cycle 8 = WP-H 学术源 arXiv + OpenAlex/Crossref（EC-08） |
| 8 | WP-H（EC-08） | `c9458732`（arXiv + OpenAlex） | `adapters/research_tools/arxiv.py` + `arxiv_parsing.py`（Atom search/read；digest 防篡改；触网前共享 egress 白名单；429/5xx transient、超时 PortTimeout、畸形 XML permanent）；`openalex.py` + `openalex_parsing.py`（`citation.inspect` 元数据+引用图计数、`literature.search`）；`ToolProviderSpec.session_exposed`（缺省 true；运行链专用源 false——会话相 compile 过滤、run-chain 相保留）；`tool_providers.yaml` 两条目 + `toolpack_arxiv/openalex.yaml` pin；`retrieval_wiring` 扩到 4 减值、failover `(ncbi_eutils, arxiv)`；pin 源/精确集合判据同轮扩表（写理由）；`test_arxiv_and_openalex_providers.py` 26 passed + `academic_providers_support.py`；contracts+architecture 1002 passed / 72 skipped；api 836 passed；loaders/preflight/coverage 158 passed | 见「CI 台账」 | — | EC-09…10 PENDING | cycle 9 = WP-I allowlist 网页搜索/抓取 + 插图与导出（EC-09） |
| 9 | WP-I（EC-09） | `7f193feb`（web allowlist）；`94725015`（插图 + .tex 导出）；`6244230f`（ctex 渲染修复） | `web.search`/`web.fetch` 能力 + allowlist provider（声明域白名单、http(s) 限定、越界重定向拒绝、有界截断、不可达点名；`network.public` 仍 deny）；`web_allowlist_parsing.py`；toolpack pin；`test_web_allowlist_provider.py` 17 passed；插图管线 `figure_pipeline.py`（`figure.png` → canonical `{run_id}:figure_1` image/png classification figure，ledger SourceRecord/Evidence/Claim，手稿 Results 后 Figures 段；无图 `figures=()` 手稿逐字不变）；`.tex` 导出 `manuscript_export.py`（确定性 ctex 渲染、`includegraphics` 嵌图、无 TeX 只产 `.tex` + 点名依赖不产假 PDF、注入编译器成功才存 `manuscript.pdf`；`adapters/export/tex_toolchain.py` 检测/argv-only 编译免安装开关；`report_extras` 接导出）；`test_figure_pipeline.py` 3 + `test_manuscript_export.py` 7 passed；contracts+architecture+preflight+orchestration 3485 passed / 72 skipped；规模门 0 违规（`report_task`/`manuscript_assembly` 守 450）；`adapters.export` 登记 `.importlinter.otel` | 见「CI 台账」 | — | EC-10 PENDING | cycle 10 = WP-J 收口证据与验证器（EC-10） |
| 10 | WP-J（EC-10） | `2a76e746`（收口验证器 + 断言集）；`951e51df`（收口记录 + 断言集修正）；`de5c772c`（m0 门禁修复）；`f325b370`（size 门修复）；`61dc8100`（Linux mypy 守卫） | 定向门 + 记录面门 + 全量 m0 + 两树复检（见 RECHECK） | 见「CI 台账」 | — | 无 | 收口完成 |

## 状态历史

- 2026-12-20：建档（序 99）。用户要求先完成上轮引用残余，再让科研系统更好；四项拍板：单轮全做 /
  用户 skill 加指令文本 + 用户目录 / 学术源 + allowlist 网页搜索 / 协议级 + 程序级 goal 模式都做。
- 2026-12-22：收口 **ACHIEVED**。EC-01…EC-10 全 PASS；验证器 `tools/verify_goal131_closeout.py` + 断言集在树；RECHECK-20261220-131 定稿（`PASS_WITH_WARNINGS`）；待批次 push 与 CI 回填。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

（本轮按 `W-1…` 本地编号；括号里的「原编号」是承接上一轮的编号，便于对读旧记录。）

- `W-1`（原编号 GOAL-130 的 `W-1`）检索腿依赖外部网络；每 run 熔断已落地，不保证外部源可用。
- `W-2`（原编号 GOAL-130 的 `W-2`）成本金额量化到分；极小 run 至少记 1 分。
- `W-3`（原编号 GOAL-130 的 `W-3`）执行池只扩容控制面并发：`POST /runs` 的同步路径仍保留。
- `W-4`（原编号 GOAL-130 的 `W-4`）门锁覆盖两见证入口；其他工具/脚本的并发互斥仍靠纪律。
- `W-5`（原编号 GOAL-130 的 `W-5`）精确 DP 作封顶后，闭式上界仅作旁证读数。
- `W-6`（原编号 GOAL-130 的 `W-6`）「会话面 ⊆ 显式绑定表」在出厂历史协议上不成立；兼容判据取
  「会话面 ⊆ 本相 provider 集」。
- `W-7`（原编号 GOAL-130 的 `W-7`）`data_artifact` 只接本 run 与同 program 上一轮 run 制品；
  更早轮次 / 他 program / 外部数据源不在射程。
- `W-8`（原编号 GOAL-130 的 `W-8`）在途容器打断是协作式探针。
- `W-9`（原编号 GOAL-130 的 `W-9`）LLM 回退按声明候选逐个一次；会话中途不切模型。
- `W-10`（原编号 GOAL-130 的 `W-10`，**本轮 EC-01**）Command Code 本地代理的可达性 / 稳定性由
  本机环境决定；能力实测只覆盖 probe 所见。
- `W-11`（原编号 GOAL-130 的 `W-11`）本地代理是 localhost：默认 `EndpointUrlPolicy` 仍拒
  localhost，运行期需显式开关。
- `W-12`（原编号 GOAL-130 的 `W-12`）排队期控制只保证「启动前重读 canonical」：极短窗口仍可能
  已启动（不是分布式锁）。
- `W-13`（原编号 GOAL-130 的 `W-13`，**本轮 EC-01**）Command Code 能力实测结果只代表 `probe` 时点；
  未通过的模型保持只声明 `CHAT`。
- `W-14`（原编号 GOAL-130 的 `W-14`，**本轮 EC-02**）两项验收判据此前只在同一 program 上一轮材料上
  生效；本轮扩到同 program 全部更早轮次，跨 program 仍不在射程。
- `W-15`（原编号 GOAL-130 的 `W-15`）见证绿门是新判词；既有历史 GOAL 的见证若曾红过，按事实修绿或
  如实登记，不改历史结论。
- `W-16`（原编号 GOAL-130 的 `W-16`）`_UNTAGGED_EXEMPT` 一次登记两条远端 README 提交；后续无归属
  远端提交仍须按同先例逐条登记。
- `W-17`（**本轮建档实测**，**本轮 EC-04**）宿主环境探测是只读快照；镜像回退只对声明了镜像源的
  provider 生效，未声明的仍点名不可达。
- `W-18`（**本轮建档实测**，**本轮 EC-05/EC-06**）协议级 `target_not_met` 与程序级 goal target
  都只用落库读数判定；模型自报的「达标」不单独作数。
- `W-19`（**本轮建档实测**，**本轮 EC-07**）用户 skill 目录只扫白名单后缀与 frontmatter；用户指令文本
  有界截断，不保证完整语义。
- `W-20`（**本轮建档实测**，**本轮 EC-08/EC-09**）arXiv / OpenAlex（或 Crossref）与 web 搜索 / 抓取
  的外部可达性由运行机器网络决定；不可达时点名 skip，不伪装成功。
- `W-21`（**本轮建档实测**，**本轮 EC-09**）`.tex` 导出依赖环境有 TeX 工具链；无 TeX 时只产源码并
  点名，不产假 PDF。
- `W-22`（**本轮建档实测**，**本轮 EC-03**）idea 选择门只支持单选（一枚 `selected_id`）；多选 / 排序
  提交不在射程。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不做远程 / HPC 执行面。
- `U-3` 不做 GPU worker 的镜像构建配方。
- `U-4` 不做成本告警 / 预算硬停的读面告警通道。
- `U-5` 不做提示词的内容级去重。
- `U-6` 不把 Command Code 模型接进评审 profile 或主目标。
- `U-7` 不做多用户并发选择 / 实时协作编辑 idea 候选。

### 声称边界

- `R-1` 不宣称宿主环境探测值在所有机器都相同：只保证从真实读数算出、缺失时点名不编造。
- `R-2` Command Code 能力只保证与 probe 时点读数一致；代理不可达则如实 skip。
- `R-3` 新验收判据与 goal target 是结构判据（有读数、有阈值、有界），不是强语义质量判据。
- `R-4` 用户自定义 skill 只注入提示词文本，不授予新能力。
- `R-5` 网页搜索 / 抓取只走声明白名单域名，不宣称全网覆盖。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。

**本批次的真实读数**：首次推送（tip `4e9c57b6`）的 M0 [51049157745](https://github.com/Eswink/research-system-new/actions/runs/51049157745)
= **7/8 job success，`quality-ubuntu-latest` failure**（只红 2 条：`python/typecheck` 的
`adapters/execution/environment_probe.py:59: Module has no attribute "windll"` 在 Linux 上判负，
连带 `test_tooling_scripts_meet_product_gates.py::test_in_scope_scripts_pass_mypy` 红；Windows 8/8 绿、
本地 m0 23/23 绿）。修复：`61dc8100`（`getattr(ctypes, "windll", None)` 守卫）→ 批次重推（tip `a71bb2cb`），
M0 [51061165795](https://github.com/Eswink/research-system-new/actions/runs/51061165795) = **八 job 全 success**；
Push [51061165800](https://github.com/Eswink/research-system-new/actions/runs/51061165800) = **3/3 success**。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `3877bca8` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-01 probe 重跑与能力升格 |
| `8e6b25b9` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-02 W-14 更早轮次口径 |
| `710f0550` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-03 多候选 idea 选择门 |
| `84b6870a` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-04 环境自检 + 镜像回退 |
| `7387e333` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-05 协议级目标循环 |
| `95646bc0` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-06 程序级 goal target |
| `3be2eca5` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-07 用户自定义 skill |
| `c9458732` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-08 arXiv + OpenAlex 学术源 |
| `7f193feb` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-09 allowlist 网页搜索/抓取 |
| `94725015` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-09 插图管线 + .tex 导出 |
| `6244230f` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-09 ctex/xelatex 渲染修复 |
| `2a76e746` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | EC-10 收口验证器 + 断言集 |
| `951e51df` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | 收口记录 + 断言集修正（含 tools 改动 ⇒ 非 record-only） |
| `de5c772c` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | m0 门禁修复（lint/mypy/隐私分类/路由白名单/env probe 开关） |
| `f325b370` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | ApiSettings.__init__ 50 行门修复 |
| `61dc8100` | 51061165795（covered_by: `a71bb2cb`） | **success**（八 job 全 success，`run_attempt=1`） | CI Linux mypy：ctypes.windll 用 getattr 守卫 |

批次读数（2026-12-22 首次推送，tip `4e9c57b6`）：M0 [51049157745](https://github.com/Eswink/research-system-new/actions/runs/51049157745)
= **7/8 job success，`quality-ubuntu-latest` failure**（`adapters/execution/environment_probe.py:59: Module has no
attribute "windll"`；Windows 8/8 绿、本地 m0 23/23 绿）；Push [51049153562](https://github.com/Eswink/research-system-new/actions/runs/51049153562)
= 3/3 success。
批次读数（2026-12-22 Linux mypy 修复后重推，tip `a71bb2cb`）：M0 [51061165795](https://github.com/Eswink/research-system-new/actions/runs/51061165795)
= **八 job 全 success**（`run_attempt=1`）；Push [51061165800](https://github.com/Eswink/research-system-new/actions/runs/51061165800)
= **3/3 success**。

**自我指涉边界的显式封闭**：本台账停在 tip `a71bb2cb`；此后只追加 record-only 的记录回填与见证重封
（主题不带 `goal131`，按 `tools/goal_commit_chain.py` 的 `is_record_only` 不进台账义务），
不再为「登记台账自己的行」追加内容提交。
