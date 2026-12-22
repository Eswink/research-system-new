---
id: PLAN-20261220-136
slug: residuals-and-user-journey
title: GOAL-131 子计划 —— 残余四项结清、多候选 idea 选择、环境自检、协议级与程序级 goal 循环、用户 skill、学术源与网页搜索、插图与导出
status: DONE
created_at: 2026-12-20
updated_at: 2026-12-22
parent_goal: GOAL-20261220-131
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261220-131-residuals-and-user-journey.md
memory_entries: []
---

# PLAN-20261220-136

## 背景与靶子

序 99。用户 2026-12-19/20 要求：先完成上轮引用残余（W-10/W-13 Command Code probe 升格、
W-14 口径扩大、W-1/W-3/W-9/W-11），再补齐科研系统用户旅程：方向→文献/全网→多候选 idea 供
人选择→深度分析→环境自检（内存/磁盘/GPU 显存/网络，不通自动用镜像）→自动 goal/plan 有界
循环（不达标设目标与最大次数重试）→达标后论文撰写→评审打分（允许用户自定义 skill 帮产出
论文、图片）→补齐 research tools。四项拍板：单轮全做；用户 skill = skills.yaml 指令文本 +
用户目录扫描；工具 = 学术源（arXiv + OpenAlex/Crossref）+ allowlist 网页搜索/抓取；goal 模式 =
协议级有界目标回边 + 程序级 goal target 都做。

**建档实测（file:line，HEAD `7ff942e1`）**

| 事实 | 落点 |
| --- | --- |
| 本地代理已重启可达（`GET /v1/models` 200，4 个 commandcode `:free` 在列；`subq-savant-1.4` 不在）；上轮 probe 证据 `reachable:false` | `tools/probe_commandcode_capabilities.py:44-50`、`.cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json` |
| 五个 commandcode 模型只声明 `CHAT`；`commandcode_free` 只进 `research_fast.fallback`；`research_fast_tools` 不含 commandcode | `examples/config/models.yaml:173-211`、`examples/config/model_profiles.yaml` |
| 能力声明 == 实测判据；评审链零引用判据；`AUTHORIZED_PAID_MODELS` 闭集 | `tests/loaders/test_commandcode_capability_probe.py`、`tests/loaders/test_commandcode_fallback_pool.py:87-116`、`tests/loaders/test_free_model_only_policy.py:376-396` |
| W-14：`prior_retrieval` / `review_outcome` 只看同 program 上一轮 `prior[-1]` | `packages/application/run_orchestration/prior_retrieval.py:137-149`、`review_outcome.py:202-222` |
| `hypothesis_ideation_v1` 三相 + `HypothesisSet` + `HypothesisStore` 端口与 SQLite 适配器在，但执行体未接线；无 HTTP 读面；审批只有二值 approve/deny | `examples/protocols/hypothesis_ideation_v1.yaml`、`packages/domain/hypotheses.py:81-118`、`packages/application/ports/hypothesis_store.py:24-26`、`adapters/sqlite/hypothesis_store.py`、`services/api/dto/approvals.py:21-22`、`services/api/routers/approvals.py:106-151` |
| 只有 worker 侧 GPU probe + 端点连通探测；无宿主内存/磁盘/CPU/GPU 显存/外网可达性探测；无镜像回退 | `adapters/execution/gpu_probe.py:138-160`、`services/api/preflight_support.py:35-44,86-99` |
| 协议级 L2 回边 `when` 只有失败类，无 `target_not_met`；`METRIC_THRESHOLD` 只在任务验收门 | `packages/domain/protocols.py`、`packages/domain/acceptance.py:121-135`、`packages/application/protocol_compile/back_edges.py` |
| `ResearchProgram` 有 `max_runs`/`max_attempts_per_index`/`continue_rule`，无 goal target 声明 | `packages/domain/program.py:123-171`、`services/api/routers/programs.py:104-140` |
| `SkillSpec` 无 `instruction`；skill 只过 preflight，不进会话提示词 | `packages/domain/tools.py:52-58`、`schemas/skill.schema.json`、`examples/config/skills.yaml`、`packages/application/preflight/role_checks.py:127-159` |
| 学术源只有 NCBI + Europe PMC；无 arXiv/OpenAlex/Crossref；无 web 搜索/抓取；`network.public` deny | `examples/config/tool_providers.yaml:89-151`、`examples/config/policy.yaml:71-72,104-105` |
| 手稿 `manuscript.md` 只有数据表无插图；无 LaTeX/PDF 导出；matplotlib 已在 analysis 镜像 | 手稿汇编器、`adapters/execution/executor_wiring.py:35-38` |

## 交付面（checkbox）

- [x] EC-01 残余 · Command Code probe 重跑升格（W-10/W-13）
- [x] EC-02 残余 · W-14 更早轮次口径扩大
- [x] EC-03 用户旅程 · 多候选 idea 选择门（人选题）
- [x] EC-04 用户旅程 · 环境自检（宿主/GPU/网络 + 镜像回退）
- [x] EC-05 用户旅程 · 协议级目标循环（`target_not_met` 回边 + `METRIC_TARGET_MET`）
- [x] EC-06 用户旅程 · 程序级 goal target
- [x] EC-07 用户旅程 · 用户自定义 skill（instruction + 用户目录 + 提示词段）
- [x] EC-08 工具补齐 · 学术源（arXiv + OpenAlex/Crossref）
- [x] EC-09 工具补齐 · allowlist 网页搜索/抓取 + 插图与论文导出管线
- [x] EC-10 收口证据与残余

## 实施清单

### WP-A Command Code probe 重跑升格（EC-01）

1. 确认代理可达（`GET http://127.0.0.1:3425/v1/models` 200）；运行
   `uv run --frozen --no-sync python -B tools/probe_commandcode_capabilities.py --allow-localhost
   --out .cursor/plans/goals/evidence/GOAL-20261220-131-commandcode-probe.json`（不打印凭据）。
2. 按实测在 `examples/config/models.yaml` 为通过模型补 `TOOL_CALLING_NATIVE` /
   `STRUCTURED_OUTPUT_NATIVE`；未通过保持 `CHAT` 并登记原因（含不在本次 `/models` 列表的
   `subq-savant-1.4`）。
3. 只有通过工具调用实测的模型才允许进 `research_fast_tools` 类候选（加一个工具角色 profile
   或按既有结构）；评审 profile 零引用；`AUTHORIZED_PAID_MODELS` 不动。
4. 判据同步：`tests/loaders/test_commandcode_capability_probe.py` 指向新证据（旧证据保留为
   历史）；`tests/loaders/test_commandcode_fallback_pool.py` 补「工具类候选 ⊆ 通过模型」臂。
5. 反证：声明与实测不符 ⇒ 红；不可达却声明 ⇒ 红；评审链含 commandcode ⇒ 红。

### WP-B W-14 更早轮次口径扩大（EC-02）

1. `prior_retrieval.py` 与 `review_outcome.py`：按 `program_index < current` 取同 program
   全部更早轮次，`program_index` 升序聚合、去重、同有界上限；无更早轮次 ⇒ 不适用带理由。
2. 两项验收判据（`PRIOR_RETRIEVAL_CITED` / `PRIOR_REVIEW_ADDRESSED`）的 docstring 与合约声明
   同步口径。
3. 反证：更早轮次（非最近）可见；改更早制品/判词 ⇒ 判定变化；跨 program 仍读不到；无更早
   轮次理由非空。

### WP-C 多候选 idea 选择门（EC-03）

1. 把 `hypothesis_ideation_v1` 的三簇接进一次真跑，确定性执行体按既有 `HypothesisStore` 端口
   落库 `HypothesisSet`（不新增域实体）；组合根接线（SQLite/PG 适配器已有）。
2. 新增 `GET /runs/{id}/hypotheses` 只读面（`HypothesisStore.for_run` + 候选/排序/理由/证据
   链接）；无 store ⇒ 503 点名。
3. 选择门：候选列表附在审批 `context`；`ApprovalDecisionDto` 扩可选 `selected_candidate`
   （`decision=approve` 时可选指定；缺省二值语义逐字不变；`deny` 仍失败）；未知 id ⇒ 422 点名。
4. 选中候选进入深度分析相（既有 `plan` 相或新增 `deep_analysis` 相读取选中候选）。
5. 反证：未落库/未选 ⇒ 门不过；未知 id ⇒ 422；缺省零回归；无 store ⇒ 503。

### WP-D 环境自检与镜像回退（EC-04）

1. 新增确定性环境探测（应用层纯函数 + adapter 读口；`os`/`shutil`/`sys`，GPU 复用
   `gpu_probe.py`/`nvidia-smi`，不可得 `NOT_APPLICABLE`/`UNKNOWN` 带理由）：内存/磁盘/CPU/
   GPU 显存/外网与镜像可达性（声明主机集合）。
2. 产出 `environment_probe` JSON 制品；作为 run 冻结事实进提示词新槽位（缺省零回归）。
3. 镜像回退：外网不可达 + 声明镜像 ⇒ 检索 provider 基址按声明回退（复用 `EndpointUrlPolicy`/
   `network_domains` 与 failover 链）；无外网无镜像 ⇒ 点名不可达。
4. 反证：走镜像证据；无 GPU `NOT_APPLICABLE`；探测值不写死；值不符 ⇒ 红。

### WP-E 协议级目标循环（EC-05）

1. 新增 `AcceptanceCriterionType.METRIC_TARGET_MET` + schema + 求值器（`metric`/`operator`/
   `threshold` 结构化）。
2. `BackEdgeWhen` 加 `target_not_met`（schema + loader + `classify_rejection` 生产者）。
3. 实验/分析不达标 ⇒ `target_not_met` 回边回上游 `plan`/`experiment`，有界 `max_iterations`
   （DP 上界，旗舰 ≤64），重入必须换一版；达标继续；超上界终态可读。
4. 反证：不达标不回边/达标却回边/超上界仍重入/未声明目标协议不变。

### WP-F 程序级 goal target（EC-06）

1. `ResearchProgram` 增可选 goal target（指标名 + 阈值 + 最大轮数，缺省 `None` 逐字不变；
   JSON inline，不新增域实体）。
2. `POST /projects/{id}/programs` 接受；`advance_program` 按轮终态落库读数判达标停/未达标续/
   超轮数 `STOP_GUARDRAIL` 点名；`cited_facts` 带逐字读数与阈值；`ProgramDetailDto` 暴露目标
   与达标状态。
3. 反证：未达标续/达标停/未声明零回归/不新增域实体。

### WP-G 用户自定义 skill（EC-07）

1. `SkillSpec` 加可选 `instruction`（有界）；`schemas/skill.schema.json`、`roles_loaders`、
   `examples/config/skills.yaml` 同步。
2. 用户目录扫描（`data/user-skills/` 或 `RESEARCHOS_USER_SKILLS_DIR`，白名单后缀、frontmatter、
   digest、冲突/格式错点名）。
3. 会话提示词新增「SKILL」段按引用注入 `instruction` 有界渲染（截断标注；缺省逐字节不变）。
4. 反证：文件在场出现且截断可见；删文件点名；越权仍拒；不放宽策略。

### WP-H 学术源（EC-08）

1. arXiv REST provider（`literature.search`/`literature.read`，`export.arxiv.org`/`arxiv.org`）。
2. OpenAlex 或 Crossref 元数据/引用 provider（`citation.inspect` 或 `literature.*`）。
3. `tool_providers.yaml` 声明、`retrieval_wiring` failover 链接入、`policy.yaml` 核对；离线
   mock + 可达 smoke（不可达点名 skip）。
4. 反证：声明↔实现；白名单外零请求；离线 failover 顺序可判。

### WP-I 网页搜索/抓取 + 插图与导出（EC-09）

1. `web.search`/`web.fetch` 能力 + allowlist 域内 provider（`network.public` 仍 deny；仅
   http(s)；拒绝白名单外重定向；有界+截断；不可达降级点名）。
2. 插图：实验/分析相产 `figure.png`（matplotlib）→ 手稿汇编器处理图引用，canonical 落
   `figure` 制品；确定性判据。
3. 导出：可选 `.tex`（环境有 TeX 时可转 PDF；无 TeX 产 `.tex` 源码 + 点名依赖）。
4. 反证：白名单外/重定向越界拒；无图手稿逐字不变；无 TeX 点名不产假 PDF。

### WP-J 收口证据与验证器（EC-10）

1. 证据 JSON `evidence/GOAL-20261220-131-live-readings.json`（W-10/W-13 probe、W-14 两向按压、
   idea 选择门、环境探测、协议级/程序级目标循环、用户 skill 注入、arXiv/Crossref/web provider、
   插图/导出）。
2. MAINLINE 阶梯「检索 / 计划 / 实验 / 复检 / 迭代」收本 GOAL 并写入四域下一级；残余 `W-1…`
   连续。
3. `tools/verify_goal131_closeout.py` + `tools/goal131_closeout_assertions.py` 登记 `_VERIFIERS`
   与 `IN_SCOPE`。

### WP-K 登记与全量门

`_VERIFIERS` / `IN_SCOPE` 登记、全量 m0 + 记录见证（真绿、不手改）、两树复检、批次 push 与
回填 run id（record-only、不列自己）。

### WP-L 残余与下一轮候选登记

按实测补记本轮新出现的残余（`W-17…` 及后续连续编号），下一轮候选写进残余节。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/contracts tests/architecture/python tests/tooling -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向
uv run --frozen --no-sync python -B -m pytest tests/application tests/api tests/loaders -q <相关选择>
uv run --frozen --no-sync python -B tools/probe_commandcode_capabilities.py --allow-localhost --out <json>

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal131_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal131_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 只读复核（残余四项 + 用户旅程七面 + 工具缺口） | 已定界 |
| EV-01 | EC-01 | probe | 代理可达性确认 + probe 新证据 + 能力声明/候选判据 | 4/5 模型通过，subq 未在列表 |
| EV-02 | EC-02 | test | 更早轮次聚合 + 两向按压 + 跨 program 拒 | 8 passed；跨 program 不可读 |
| EV-03 | EC-03 | test | HypothesisSet 落库 + 读面 + 选择门 + 深度分析相 | 14 passed（gate 9 + api 5） |
| EV-04 | EC-04 | test | 环境探测制品 + 提示词槽位 + 镜像回退 | 10 passed；真实宿主读数 |
| EV-05 | EC-05 | test | METRIC_TARGET_MET + target_not_met 回边 + 上界 | 11 passed；DP 32 ≤ 64 |
| EV-06 | EC-06 | test | program goal target 声明 + advance 判定 + 读面 | 10 + 4 passed；零 migration |
| EV-07 | EC-07 | test | instruction 字段 + 用户目录扫描 + SKILL 提示词段 | 18 passed；缺省逐字节不变 |
| EV-08 | EC-08 | test | arXiv + OpenAlex/Crossref provider + failover | 26 passed；运行链专用 |
| EV-09 | EC-09 | test | web.search/web.fetch allowlist + 插图/导出 | 17 + 3 + 7 passed |
| EV-10 | EC-10 | test | 读数 JSON + 验证器 + 阶梯收口 | 十组读数；verify_goal131 已入树 |

## 验收条件

- 十条 EC 全 PASS（每条有反证臂）；
- 两枚见证真绿且覆盖当前树（不手改）；新判词在 `standard_verdicts` 里；
- 凭据只进 `.env`；评审 profile 不引用 commandcode；`AUTHORIZED_PAID_MODELS` 不动；
- 不新增域实体 / migration / ResourceType / 预算端口；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-22：收口 DONE。十条 EC 全落地并由 RECHECK-20261220-131 复检；无可复用事实（本轮未新增需要跨轮沉淀的工程记忆；实现/判定事实均在 RECHECK 与 GOAL 残余中）。

- 2026-12-20：建档。单轮 10 EC；四项拍板（单轮全做；用户 skill = 指令文本 + 用户目录；学术源 +
  allowlist 网页搜索；协议级 + 程序级 goal 模式都做）。

## 影响报告

- **Domain/API/schema**：`AcceptanceCriterionType` 新增 `METRIC_TARGET_MET`、`BackEdgeWhen` 新增
  `target_not_met`、`SkillSpec` 新增可选 `instruction`、`ResearchProgram` 新增可选 goal target、
  `ApprovalDecisionDto` 新增可选 `selected_candidate`、新增 `GET /runs/{id}/hypotheses` 读面；
  配套 schema 与前端类型同步。
- **安全/凭据**：Command Code probe 只读；凭据值只在 gitignored `.env`；`network.public` 仍 deny；
  默认拒 localhost 不变；用户 skill 只注入文本不授权；网页抓取只走 allowlist 域名。
- **兼容性/迁移**：缺省 `None` 字段对既有行为零回归；新增 provider 不改既有 NCBI/Europe PMC；
  插图/导出对无图/无 TeX 环境点名不伪装；`subq-savant-1.4` 不在本次 `/models` 列表按事实登记。
- **上游版本影响**：无新依赖（环境探测用已有标准库，GPU 复用既有 probe，插图复用已烘 matplotlib）。
- **如实登记**：不做全量打包验证；外部学术源 / 网页源可达性由运行机器网络决定；无 TeX 不产假 PDF；
  宿主环境探测是只读快照。
