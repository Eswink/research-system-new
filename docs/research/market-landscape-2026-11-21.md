# 科研 Agent 市场全景与本仓定位（2026-11-21）

> **口径（先读这一段）**
>
> - **本仓事实**：全部来自当前工作树（`tree-read`）或仓内已封存的证据 JSON；可复核。
> - **外部事实**：全部来自公开页面、仓库或论文，**未经本仓实测**；每条标出来源与
>   「证据等级」。对手的局限优先采用**它们自己承认的**说法。
> - **不宣称**：本文不宣称任何外部系统的真实能力，也不宣称本仓已达到论文水平。
> - 关联权威：产品需求面仍以 [`docs/product/PRD.md`](../product/PRD.md) 为准；
>   本文是**市场分析**，不替换 PRD，也不改产品边界。
>
> 建档：2026-11-21。外部页面访问日期：2026-11-21。

---

## 0. 一页结论

| 问题 | 回答 |
| --- | --- |
| 本仓是什么 | **可审计的科研执行环境**：编译协议 → 预检 → 冻结 manifest → 分派角色/任务 → 调工具/跑实验 → 独立评审 → 交付物 → 可复现审计。不是聊天机器人，也不是论文文本生成器。 |
| 最强的一处 | **把「一次科研 run」变成可复核的结构事实**：manifest digest、内容寻址制品、canonical 状态、双模型评审可归因、编辑决定四值闭集、逐条应答 `P1…Pn`、投稿包五件。公开资料里 22 个对手**没有一个**同时做到这些。 |
| 最弱的一处 | **端到端产出率**：历史普查 36 次十一相 run 只有 4 次 `SUCCEEDED`（11.1%，2026-11-18）；外部基准第一次读数是 **0 分/未产出报告**（`score_source=harness_refused`）。这不是「科研能力 0 分」，是**报告相之前先断链**。 |
| 市场处在哪 | **公开可见读数低于「论文水平」**：RCB 公开可见读数 34.89（InnoClaw 2.0，#2；榜首数字本次未取证，官网同时显示 `No scored runs yet`；50 = 与论文相当）；PaperBench 最强 agent 21.0%；MLE-bench 16.9% 铜牌；CORE-Bench 最难档 21%；ScienceAgentBench 32.4%（42.2% 含专家知识）。这是一个**早期市场**，不是成熟红海；但不能把「可见读数」外推成「全员」。 |
| 我们的真实位置 | **生成层落后，验证层领先**。生成（文献深度、假设发散、任意分析代码）被免费模型与白名单沙盒压住；验证（manifest、证据链、评审归因、编辑仪式）是结构优势。 |
| 最该做的事 | **把「完成率」当第一产品指标**，同时把「可审计」从内部机制变成可交付物（审计护照 / 对外 API）。不要在文献深度上跟 Elicit/Undermind 拼数量，也不要在长时程上跟 Kosmos 拼算力。 |
| 最大的战略风险 | 免费模型上限 + 零外部采用信号（公开仓 0 star、无 LICENSE、无 description）。即使架构正确，也可能因为**不可见**而没有市场。 |
| 最大的战略机会 | 当所有人的「AI 科学家」都不可复核时，**「这次 run 到底做了什么、凭什么可信」**会成为刚需。本仓已经把这套东西做出来了，只差把它产品化。 |

---

## 1. 本仓当前系统：可核查的画像

### 1.1 三层架构（Domain → Application → Adapters）

```text
packages/domain/        业务真相：实体 / 值对象 / 状态机 / RunManifest+digest
packages/application/   use cases + inward-owned Ports（协议编译、预检、编排、评审、交付）
adapters/               契约加载 / Fake / relay / OpenHands / SQLite / Postgres / MCP /
                        执行沙盒 / workspace / index / CLI
services/               api（控制面）+ worker（分布式执行）
apps/web                Research Console（React）
```

关键约束（`AGENTS.md`）：

- **Canonical State 是 PostgreSQL Domain Entity**，不是 OpenHands conversation、runtime
  checkpoint、Temporal history、日志、向量索引或 UI 状态（§6）。
- **先 Compile / Preflight，再运行**；Preflight 未通过不得进入 `RUNNING`（§3）。
- **Role / Agent / Task 分离**；AgentSpec 可独立绑定模型（§2）。
- **默认 deny**；host shell、Docker socket、privileged container、unrestricted network、
  secret enumeration、unpinned plugin 等默认关闭（§9）。

### 1.2 角色 / Agent / 任务：声明面很大，实际激活面很小

| 项 | 读数（2026-11-21，tree-read） | 证据 |
| --- | --- | --- |
| 角色定义 `RoleDefinition` | **27** | `examples/config/roles.yaml` |
| Agent 实例 `AgentSpec` | **11** | `examples/config/agents.yaml` |
| 协议 `ProtocolDefinition` | **29** | `examples/protocols/*.yaml` |
| 任务合约 `TaskContract` | **34** | `examples/contracts/task_contracts.yaml` |
| 能力词表 `Capability` | **47** | `examples/config/capabilities.yaml` |
| Tool Provider | **5** | `examples/config/tool_providers.yaml` |

**关键读数**：旗舰十一相链只激活 **8 / 27** 个角色
（`research_director`、`domain_researcher`、`novelty_author`、`experiment_engineer`、
`scientific_reviewer`、`novelty_reviewer`、`research_writer`、`scientific_editor`）。
其余 19 个角色（`literature_scout`、`evidence_curator`、`idea_generator`、`skeptic`、
`methodologist`、`statistician`、`reproducibility_auditor`、`citation_auditor` 等）
**有声明、有角色与能力面（其中多数没有绑定 Agent 实例），但旗舰链不点名**。这不是缺陷清单，而是
「平台面 > 产品面」的直接读数：**声明的能力远多于被真实工作流消费的能力**。

按类别：

| 类别 | 数量 | 角色 |
| --- | --- | --- |
| management | 3 | `research_director` · `research_planner` · `supervisor` |
| discovery | 4 | `domain_researcher` · `literature_scout` · `evidence_curator` · `citation_graph_researcher` |
| exploration | 5 | `opportunity_explorer` · `idea_generator` · `novelty_author` · `novelty_reviewer` · `skeptic` |
| experiment | 5 | `methodologist` · `experiment_designer` · `experiment_engineer` · `result_analyst` · `statistician` |
| evaluation | 7 | `reproducibility_auditor` · `scientific_reviewer` · `methodology_reviewer` · `statistical_reviewer` · `evidence_reviewer` · `target_fit_reviewer` · `meta_reviewer` |
| deliverable | 3 | `research_writer` · `scientific_editor` · `citation_auditor` |

### 1.3 能力面：47 条声明，22 条有 provider，14 条被协议点名

| 指标 | 读数 | 读法 |
| --- | --- | --- |
| 声明能力 | **47** | `capabilities.yaml` 的完整词表 |
| 有 provider 承接 | **22 / 47** | 声明 ≠ 实现；有 provider 才可能执行 |
| 被协议 `required_capabilities` 点名 | **14 / 47** | 这是**下限**：确定性相与隐式路径不在此列 |
| `policy.yaml` 默认效果 | **`DENY`** | 未显式 allow 的能力一律拒绝 |

**被协议点名的 14 条**（按字典序）：
`artifact.read` · `artifact.write` · `budget.read` · `claim.read` · `code.execute` ·
`deliverable.read` · `evidence.read` · `literature.read` · `literature.search` ·
`research_state.read` · `review.read` · `run.read` · `workspace.read` ·
`workspace.write.code`。

**有 provider 但协议未点名的 8 条**：
`citation.inspect` · `citation.validate` · `evidence.write` · `experiment.read` ·
`experiment_plan.read` · `git.diff` · `memory.read` · `workspace.write.notes`。

**既无 provider 又未被协议点名的 25 条**（节选）：`idea.write` · `idea.review` ·
`experiment.execute` · `statistics.execute` · `provenance.read` · `audit.write` ·
`deliverable.write` · `external.publish` · `network.academic` · `gpu.use` 等。
它们构成「未来能力面」，但**不是当前产品**。

按七组归类（本文的分类，不是仓内枚举）：

| 组 | 数量 | 能力 |
| --- | --- | --- |
| 状态 / 决策 | 6 | `research_state.read` · `protocol.propose` · `budget.read` · `run.read` · `agent_run.read` · `decision.propose` |
| 文献 / 引用 | 4 | `literature.search` · `literature.read` · `citation.inspect` · `citation.validate` |
| 证据 / 记忆 | 6 | `evidence.read` · `evidence.write` · `evidence.propose` · `research_map.read` · `memory.read` · `memory.write` |
| 构思 / 实验 | 8 | `idea.write` · `idea.review` · `experiment_plan.read` · `experiment_plan.write` · `dataset.read` · `experiment.read` · `experiment.execute` · `statistics.execute` |
| 评审 / 审计 | 6 | `provenance.read` · `audit.write` · `review.read` · `review.write` · `claim.read` · `target.read` |
| 工作区 / 代码 / 算力 | 13 | `workspace.read` · `workspace.write.notes` · `workspace.write.code` · `workspace.delete` · `artifact.read` · `artifact.write` · `code.execute` · `package.install` · `network.academic` · `network.public` · `git.diff` · `git.commit` · `gpu.use` |
| 交付 / 发布 | 4 | `deliverable.read` · `deliverable.write` · `deliverable.edit` · `external.publish` |

**按组的承接/使用读数**（声明 / 有 provider / 协议点名）：

| 能力组 | 声明 | provider | 协议点名 | 市场对标 | 判断 |
| --- | --- | --- | --- | --- | --- |
| 状态 / 决策 | 6 | 3 | 3 | Kosmos/co-scientist 有 planner/supervisor | 基本承接，缺 `decision.propose` |
| 文献 / 引用 | 4 | 4 | 2 | Elicit 1000 篇、PaperQA2 全文 | **承接最好的一组，但深度最浅** |
| 证据 / 记忆 | 6 | 3 | 1 | PaperQA2/Elicit 的句级证据 | 只有 `evidence.read` 进旗舰链 |
| 构思 / 实验 | 8 | 2 | **0** | co-scientist/Kosmos/Robin 的核心 | **声明最多、激活最少**；无 `HypothesisSet` |
| 评审 / 审计 | 6 | 2 | 2 | 无对手有完整审计 | 双评审进了；`reproducibility_auditor` 没进 |
| 工作区 / 代码 / 算力 | 13 | 7 | 5 | Sakana/Agent Lab/Biomni 可写代码 | 白名单脚本；`AUTHORED` 默认关 |
| 交付 / 发布 | 4 | 1 | 1 | 无对手有投稿仪式 | 只有 `deliverable.read` 进链；无 HTTP 端点 |

> **一处必须说清的例外**：`experiment.execute` / `experiment_plan.read` 不在 provider
> 表里、协议也不点名，但**实验并非不跑**——确定性实验相走
> `script_authority.py` 的白名单脚本（出厂三条），不经过 capability provider。
> 所以这张表读的是「能力名词典的承接面」，不是「系统有没有实验」。

> **读法**：协议点名数是**下限**，确定性相与隐式路径不计入；但它足以说明
> 「构思 / 实验」这一组**声明 8 条、协议 0 条**——这不是实现问题，是产品问题。

### 1.4 旗舰工作流：十一相主链

`examples/protocols/direction_to_manuscript_v1.yaml`：

| # | 相 | 类型 | 角色 | 产出 |
| --- | --- | --- | --- | --- |
| 1 | `question` | 会话 | `research_director` | `research_question` |
| 2 | `retrieval` | 会话 + 运行链 | `domain_researcher` | `retrieval_report` |
| 3 | `novelty` | 会话 | `novelty_author` | `novelty_claim` |
| 4 | `plan` | 会话 | `research_director` | `research_plan` |
| 5 | `experiment` | **确定性** | `experiment_engineer`（声明） | `experiment_runs` |
| 6 | `review` | 会话 × 2 | `scientific_reviewer` + `novelty_reviewer` | `review_decision`（质量门） |
| 7 | `manuscript` | 会话 | `research_writer` | `manuscript_narrative` |
| 8 | `editorial` | 会话 | `scientific_editor` | `editorial_decision`（四值闭集） |
| 9 | `revision` | 会话 | `research_writer` | `author_responses` |
| 10 | `submission` | 会话 | `research_writer` | `submission_package` |
| 11 | `report` | **确定性汇编** | — | 7 件 `.md`（+ 改稿时 2 件） |

交付物：

```text
research_report.md · manuscript.md · cover_letter.md · author_contributions.md
conflicts_of_interest.md · data_availability.md · supplementary.md
（有改稿材料时：manuscript_v2.md + response_letter.md）
```

**写法归属可读**：模型写正文（Abstract + 六个 IMRaD 节），汇编器写数字与 References；
`Artifact.created_by` + 元数据 `narrative` 块说明「谁写的」。数字只允许出现在
汇编器写的数据表与 References 年份中；正文里的 Unicode 数字（`[n]` 除外）会在
汇编期被**点名拒绝**，不静默抽掉。

### 1.5 治理与审计：这是本仓真正的差异面

| 机制 | 落点 | 对外可复核的形态 |
| --- | --- | --- |
| 协议编译 | `packages/application/protocol_compile/` | `CompiledRunPlan` |
| 预检 | `packages/application/preflight/` | `PreflightReport`（DAG / 角色 / 模型 / 端点 / 工具 / 凭据 / 预算 / 策略 / 输入 / 版本） |
| Manifest 冻结 | `packages/domain/manifest.py` | `manifest_digest` + `manifest_semantic_digest` |
| Canonical State | PostgreSQL 域实体 | 业务真相不在 conversation / checkpoint / 日志 / 向量索引 |
| 证据账本 | `packages/domain/evidence.py`、`adapters/canonical/` | 证据关系、覆盖率、provenance |
| 内容寻址 | Artifact store | 制品 id + digest；`data_availability.md` 逐条列 digest |
| 独立评审 | 双模型 panel | `reviewer_model` 可归因；`panel_verdict.independent` |
| 策略 | `examples/config/policy.yaml` | `default_effect: DENY`；未 allow 即拒 |
| 工具供应链 | `UPSTREAM_COMPONENTS.yaml` | OpenHands SDK 1.42.0、mcp 1.29.0、docker-py 7.2.0 等 pin |
| 工作流可靠性 | `docs/architecture/WORKFLOW_RELIABILITY.md` | at-least-once + 幂等 + 去重；dead-letter / manual requeue |
| 观测隐私 | `docs/architecture/OBSERVABILITY.md` | 默认不记录完整 prompt/模型输入输出；只记录 digest/size/type/latency/usage |
| 两树复检 | `docs/architecture/RECHECK_SCRIPT_CONVENTIONS.md` | 同一判词在两棵树上 `sha256` 相同 |

**真实 run 的 manifest 读数**（`GOAL-20261111-108-live-run3-SUCCEEDED.json`）：

```text
state: SUCCEEDED
manifest_digest:          sha256:82e5a4df7c5f...
manifest_semantic_digest: sha256:27fbc9ae7a45...
protocol_body_digest:     sha256:8029a00d39ce...
runtime_fingerprint.status: NOT_VERIFIED
  reason: missing fingerprint fields: returned_model_identifier
```

最后一行很重要：**我们连自己的 runtime fingerprint 都如实标成 `NOT_VERIFIED`**，
而不是假装「模型可完全复现」。这是本仓的诚实边界，也是对手普遍不给的读数。

### 1.6 读数（2026-11-21 实查）

| 项 | 读数 | 来源 |
| --- | --- | --- |
| Git 提交 | **1,768** | `git log --oneline \| wc -l` |
| 跟踪文件 | **5,268** | `git ls-files \| wc -l` |
| Python LOC | **≈ 96,877** | `wc -l`（非 ASCII 路径未计入，实际略高） |
| TypeScript/TSX LOC | **26,136** | `apps/web` |
| 测试函数 | **3,441 / 554 文件** | `rg -c "^def test_" tests` |
| 收集到的测试 | **7,675** | `pytest --collect-only -q`（2026-11-21） |
| m0 确定性门 | **23** | `.cursor/skills/cursor-framework-check/scripts/run_all_checks.py` |
| CI job 定义 / 实例 | **6 / 8** | `.github/workflows/m0-quality.yml`（quality ×2 + observability ×2 + 4 单例） |
| 后端 API | **109 paths / 134 operations** | `docs/api/openapi.m13.json` |
| Console 路由 | **33 = 14 full / 18 partial / 1 gap** | `docs/product/PRD.md` §7.1 |
| 能力承接 | **47 声明 / 22 provider / 14 协议点名** | 本次 tree-read，与 PRD §7.1 一致 |
| 公开仓 | **public，0 star，0 fork，无 LICENSE，无 description** | GitHub API `Eswink/research-system-new`，2026-11-21 |
| 历史十一相产出率 | **4 SUCCEEDED / 31 FAILED / 1 PAUSED（36 次）** | PRD §7.1，2026-11-18 普查 |
| 双评审真实 run | **3 次：2 FAILED（2/2 判负）+ 1 SUCCEEDED（2/2 通过）** | PRD §7.1，2026-11-19 |
| RCB 一阶基线 | **0 分 / 未产出报告**（`score_source=harness_refused`） | `GOAL-20261120-116-rcb-baseline.json` |
| 十一相真实单 run 耗时 | **≈ 29 分钟** | PRD §7.2 / `RESEARCHCLAWBENCH.md` |

**读法**：`4/36` 是**特定历史窗口的普查**，不是受控成功率；它不能与「当前链路
跑不通」画等号（GOAL-106/108 已有 `SUCCEEDED` 的真 run）。但它也不能被后来的
几次成功抹平——**缺的是一组固定任务、固定模型、N 次重复的产出率读数**。
本文把它当 P0 指标，而不是当已解决的历史问题。

### 1.7 诚实的短板（按对科研有效性的影响排序）

| # | 短板 | 证据 | 性质 |
| --- | --- | --- | --- |
| S-1 | **端到端完成率低** | 4/36（历史普查）；RCB 9 次尝试未产出报告，8 条根因是产品缺陷 | 产品成熟度，不是科学能力 |
| S-2 | **文献深度浅** | `DEFAULT_RETMAX = 3`、`MAX_RETMAX = 100`；仅元数据与摘要 | 默认值 + 工具面 |
| S-3 | **假设发散为零** | 无 `HypothesisSet` 域概念；`novelty` 只是「对检索结果宣称新颖性」 | 结构缺失 |
| S-4 | **任意分析代码默认关闭** | `AUTHORED_ALLOWED_BY_DEFAULT = False`；沙盒 `python:3.12-slim` 无 numpy/pandas/scipy/matplotlib/h5py | 安全取舍 + 镜像 |
| S-5 | **无长时程 / 中途 steering** | `POST /runs/{id}/interventions` 对语义变更返回 501；`phase.strategy` 只被编译器消费 | 编排语义 |
| S-6 | **内容级判定空白** | `manuscript_quality.py:54` 的 `NOT_JUDGED` 五项；引用充分性阈值全 `None` | 全行业共同短板，但我们把它写成了常量 |
| S-7 | **无外部可比读数** | RCB 0/未产出；judge 模型 `gpt-6-luna` 与论文不同 ⇒ 分数不可与公开榜并列 | 评测面 |
| S-8 | **投稿面零 HTTP 端点** | `openapi.m13.json` 无 `submission`；期刊是占位符（假 ISSN） | 声明 vs 暴露断裂 |
| S-9 | **身份 / 多租户缺失** | 单 token；读面永不认证；`access_control.yaml` 零 Python 消费者 | M18 DEFERRED |
| S-10 | **分发 / 采用信号为零** | 公开仓 0 star、无 LICENSE、无 description；PRD 称「开源系统」但严格说是 source-available | 可见性与法律形态 |

---

## 2. 市场地图（2026-11）

### 2.1 六个类别

| 类别 | 它卖什么 | 代表 |
| --- | --- | --- |
| **A. 端到端自主科研** | 从方向/数据到论文或报告，尽量无人干预 | Sakana AI Scientist v1/v2、Agent Laboratory、Denario、Edison Kosmos、Apevon、InnoClaw、jiutian-DeepInsight、**本仓** |
| **B. 假设 / 发现引擎** | 生成、排序、进化候选假设或候选分子/靶点 | Google AI co-scientist、FutureHouse Robin |
| **C. 文献 / 证据引擎** | 检索、筛查、抽取、带引用问答/综述 | PaperQA2、Elicit、Consensus、Undermind |
| **D. 报告 / 深度研究** | 多步浏览 + 引用报告；通用或学术 | OpenAI Deep Research、Gemini Deep Research、STORM、GPT-Researcher、Tongyi DeepResearch |
| **E. 领域 agent / 平台** | 绑定领域数据、工具与工作流 | Biomni（生物医学）、Ai2 Asta（学术） |
| **F. Runtime / 基础设施** | 提供 agent 执行、沙盒、工具接入 | OpenHands（本仓 MVP runtime） |

### 2.2 完整对比表（23 个系统）

> **证据等级**：A = 独立基准/可复核读数；B = 同行评审论文或公开技术报告；
> C = 公开仓库/演示/自报；D = 营销页/第三方转述。外部一列全部**未经本仓实测**。

| 系统 | 类别 | 开放性 | 价格（公开） | 自主度 | 产出 | 编辑仪式 | 审计/可复现 | 长时程 | 外部读数 | 证据 | 一句话限制 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Research OS（本仓）** | A | 公开仓，**无 LICENSE** | 自托管 + 4 个零价模型 | 全链 11 相（完成率待测） | 手稿 + 投稿包 7+2 件 | **✅ 四值 + P1…Pn + 五件** | **✅ manifest/digest/证据链/两树** | ❌ | RCB 0/未产出 | A（仓内） | 报告相前断链；免费模型上限 |
| Sakana AI Scientist v1 | A | 自定义 RAIL 派生（非 OSI） | ≈ $15/篇 | 全自动 | LaTeX 论文 | ❌ | ⚠️ 存执行文件 | ❌ | 无独立基准 | B/C | 无视觉；会误实现；单模型自评 |
| Sakana AI Scientist v2 | A | 同上 | ≈ $15–20/run | 全自动 + 树搜索 | LaTeX 论文 | ❌ | ⚠️ | ❌ | 1 篇 workshop 接收 | B | 成功率低于 v1；需 GPU |
| Agent Laboratory | A | MIT | 比前法低 84% | 人在环 | 代码 + 报告 | ❌ | ❌ | ❌ | 用户研究 | B | 阶段反馈；模型支持窄 |
| Denario | A | GPL-3.0 | API 成本 | 模块化多 agent | LaTeX 论文 | ❌ | ❌ | ❌ | PRX Intelligence / 会议接收 | B | 无量化基准；需 API |
| Edison Kosmos | A | 闭源商业 | 企业报价 | 长时程自主 | 分析 / 报告 | ❌ | ⚠️ SOC2/on-prem（非研究 manifest） | **✅ 24h / 292 轨迹** | 无公开基准 | C/D | 页面**无局限性说明** |
| Apevon Science | A | 闭源商业 | 未知 | 宣称全链 | 宣称到论文 | ❌ | 宣称可追溯（未实测） | 宣称 | 无 | D | 站点 JS 空壳；仅第三方转述 |
| InnoClaw 2.0 | A | 闭源/未公开 | 未知 | 全自动 | RCB 报告 | ❌ | ? | ? | **RCB 34.89（#2）** | A- | 代码 404；分数不可复核 |
| jiutian-DeepInsight | A | 闭源 | 未知 | 全自动 | RCB 报告 | ❌ | ? | ? | **RCB 28.38（33 任务）** | A- | 分数不可复核 |
| Google AI co-scientist | B | 闭源，Trusted Tester | 受限 | 专家在环 | 假设 / 方案 | ❌ | ❌ | ❌ | Elo 15 goals + 3 实验室验证 | B/C | 不写论文；不独立验证 |
| FutureHouse Robin | B | Apache-2.0 | 开源 + Edison credits | 多 agent | assay / 候选 | ❌ | ❌ | ❌ | arXiv 2505.13400 demo | B | 不做湿实验；数据分析需 Edison |
| Biomni | E | Apache-2.0 | 开源 + API | 代码执行 | 生物医学分析 | ❌ | ❌ | ❌ | Biomni-Eval1 433 实例 | B | 全系统权限执行代码；数据许可 |
| Ai2 Asta | E | Preview；AstaBrief 开放权重 | 预览 | 辅助 | 报告 / 发现 | ❌ | ⚠️ AstaBench | ❌ | AstaBench | C | 预览；未给量化结果 |
| PaperQA2 | C | Apache-2.0 | 开源 + API | 问答 | 带引用答案 | ❌ | ❌ | ❌ | LitQA2 / ContrACrow 宣称 | B | 不写论文/不跑实验；需自备 PDF |
| Elicit | C | 闭源 SaaS | 免费；Pro $49/月；Scale $229/月 | 工作流 | 综述 / 抽取 | ❌ | ❌ | ❌ | 内部案例 | D | 不跑实验/不写全文；1000 篇 |
| Consensus | C | 闭源 SaaS | 免费 + 付费 | 搜索 | 综述答案 | ❌ | ❌ | ❌ | 无 | D | 400M 论文；深度有限 |
| Undermind | C | 闭源 SaaS | 免费；Pro $16/月 | 深度检索 | 报告 | ❌ | ❌ | ❌ | 自建基准 73%/60% | D | 供应商自评；非同行评审 |
| STORM | D | MIT | 开源 + API | 提纲→写作 | Wikipedia 式文章 | ❌ | ❌ | ❌ | EMNLP/NAACL | B | 非出版级；不跑实验 |
| GPT-Researcher | D | Apache-2.0 | 开源 + API；≈$0.40/run | 规划→爬取→报告 | 引用报告 | ❌ | ❌ | ❌ | 内部 Jev 基准 | C | 实验性；不跑实验 |
| OpenAI Deep Research | D | 闭源 | Plus/Pro；25/250 次/月；免费 5 次 | 多步浏览 | 引用报告 | ❌ | ❌ | ❌ | HLE 26.6% / GAIA 67.36 | B/C | 会幻觉；不做实验 |
| Gemini Deep Research | D | 闭源 | Google AI Pro/Ultra | 计划-批准-浏览 | 引用报告 | ❌ | ❌ | ❌ | 无公开数字 | D | 需订阅；报告非论文 |
| Tongyi DeepResearch | D | Apache-2.0 | 开源自托管 | 长时程检索 | 引用报告 | ❌ | ❌ | ❌ | SOTA 宣称（图为证） | B | 无数字表；需外部 key |
| OpenHands | F | MIT | 开源自托管 | 通用编码 agent | 代码 / 任务 | ❌ | ⚠️ session logs | ❌ | 页面未列 | C | 通用软件 agent，非科研 |

### 2.3 能力矩阵（15 个代表系统）

> 读法：✅ = 有明确结构/公开说法；⚠️ = 部分/受限/仅宣称；❌ = 明确没有或未提供；
> `?` = 未公开。**外部系统的 ✅ 全部是公开说法，不是本仓实测。**

| 能力 | 本仓 | Sakana v2 | Agent Lab | Denario | Kosmos | co-scientist | Robin | Biomni | PaperQA2 | Elicit | Undermind | OpenAI DR | STORM | Tongyi | OpenHands |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 文献深度 ≥ 100 篇 | ❌（默认 3） | ⚠️ | ⚠️ | ⚠️ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 1000 | ✅ | ✅ | ✅ | ✅ | ❌ |
| 全文阅读 | ❌ | ⚠️ | ⚠️ | ⚠️ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| 假设发散 / 候选集 | ❌ | ✅ | ❌ | ⚠️ | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| 实验执行 | ⚠️ 白名单 | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ | ❌ | ⚠️ Python | ❌ | ❌ | ⚠️ |
| 任意分析代码 | ❌ 默认关 | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ | ❌ | ⚠️ | ❌ | ❌ | ✅ |
| 手稿 / LaTeX | ✅ IMRaD | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| 编辑决定 + 逐条应答 + 投稿包 | **✅ 唯一** | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| 独立多模型评审可归因 | ✅ 双模型 | ⚠️ 单模型自评 | ❌ | ❌ | ? | ⚠️ Elo 自评 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| 审计 / 可复现 manifest | **✅** | ⚠️ | ❌ | ❌ | ⚠️ SOC2 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ⚠️ |
| 长时程 / steering | ❌ | ❌ | ⚠️ 人反馈 | ❌ | **✅ 24h** | ⚠️ | ❌ | ❌ | ❌ | ❌ | ❌ | ⚠️ | ❌ | ❌ | ⚠️ |

### 2.4 Agent 原型映射：市场在做什么，我们的 27 个角色覆盖到哪

| 原型 | 市场代表 | 本仓角色 | 旗舰链是否激活 | 现状判断 |
| --- | --- | --- | --- | --- |
| 研究主管 / 规划 | co-scientist Supervisor、Kosmos planner | `research_director` · `research_planner` · `supervisor` | `research_director` ✅；另两个 ❌ | 规划面存在，但只有 director 在用 |
| 文献侦察 | Elicit、PaperQA2、Undermind | `domain_researcher` · `literature_scout` · `citation_graph_researcher` | `domain_researcher` ✅；另两个 ❌ | 检索链真实执行 esearch+efetch；深度浅 |
| 证据管理 | PaperQA2、Elicit | `evidence_curator` · `citation_auditor` | ❌ | 角色在，旗舰链不点名；引用审计未成环 |
| 假设生成 | co-scientist、Kosmos、Robin | `opportunity_explorer` · `idea_generator` | ❌ | **结构缺失**：无 `HypothesisSet`，角色无对象可操作 |
| 创新点作者 / 评审 | （少见拆分） | `novelty_author` · `novelty_reviewer` | ✅ 两者都激活 | 作者与评审已拆开；但仍是单条主张 |
| 实验设计 / 执行 | Sakana、Agent Lab、Biomni | `methodologist` · `experiment_designer` · `experiment_engineer` | 只有 `experiment_engineer`（声明） | 白名单三条脚本；设计面未激活 |
| 统计 / 结果分析 | 通用 | `result_analyst` · `statistician` | ❌ | 角色在，旗舰链不点名 |
| 独立评审 | Sakana 自评审；本仓双评审 | `scientific_reviewer` + 5 个专项 reviewer | 只有 `scientific_reviewer` + `novelty_reviewer` | 双模型 panel 已真实跑通；专项评审未编排 |
| 可复现审计 | 无对手 | `reproducibility_auditor` | ❌ | **最讽刺的一处**：我们最强的差异面，旗舰链不激活它 |
| 写作 | Sakana、Denario | `research_writer` | ✅ | IMRaD + Vancouver + `[n]` 双向闭合 |
| 编辑 | 无对手 | `scientific_editor` | ✅ | 四值闭集；与评审者不同模型 |
| 投稿 | 无对手 | `research_writer` + `submission_assembly` | ✅（制品） | 五件制品；**零 HTTP 端点** |

**结论**：旗舰链只激活 8/27 角色；市场最热的「假设生成」我们没有域对象；
我们最独特的「可复现审计」反而没进旗舰链。这三条是同一件事：
**角色/能力目录是平台，旗舰链是产品；两者之间的缺口就是下一轮的产品工作。**

### 2.5 基准版图：公开可见读数都还没到「论文水平」

| 基准 | 测什么 | 规模 | 公开读数（本次取证） | 参照线 | 对本仓的含义 |
| --- | --- | --- | --- | --- | --- |
| **ResearchClawBench** | 从原始数据到 `report/report.md` | 40 任务 / 10 学科 | **34.89**（InnoClaw 2.0，#2）；28.38（jiutian） | 50 = 与论文相当 | 本仓一阶 0/未产出；先修报告相 |
| **PaperBench** | 复现 ICML 2024 论文 | 20 篇 / 8,316 子任务 | **21.0%**（Claude 3.5 Sonnet + scaffold） | 博士基线更高 | 复现能力普遍低；不是我们的主战场 |
| **MLE-bench** | 75 个 Kaggle 竞赛 | 75 | **16.9%** 达铜牌（o1-preview + AIDE） | Kaggle 奖牌 | ML 工程能力；与本仓弱相关 |
| **ScienceAgentBench** | 数据驱动科学发现的单步任务 | 102 任务 / 4 学科 | **32.4%**（42.2% 含专家知识） | 未报 | 单步代码生成；比端到端容易 |
| **CORE-Bench** | 计算复现已发表结果 | 270 任务 / 90 论文 | **21%**（最难档） | 未报 | 复现 ≠ 新发现 |
| **LAB-Bench** | 生物学科研任务 MCQ | 2,400+ 题 | 未取到数字 | 专家人类 | 领域知识面；与本仓工具面弱相关 |
| **AstaBench** | Ai2 的 agent 评测环境 | 未取到规模 | 未取到数字 | — | 学术 agent 的另一个标尺 |

**两条判断**：

1. **50 分不是「及格线」，是「与已发表论文相当」**。RCB 公开可见读数 34.89（#2）< 50，
   PaperBench 21%，MLE-bench 16.9%，CORE-Bench 21%——**公开可见的读数**都在
   「不及论文」区间；榜首数字未取证，不能外推为全行业。
   这意味着：**在本次取证范围内，没有公开读数足以支持「AI 已经能独立做科研」**；也意味着
   **本仓的 0 分不是耻辱，而是这个早期市场的正常起点**（前提是如实归因）。
2. **基准本身还不稳定**：RCB 的 README 说「50 = 与论文相当，70+ = 超越」，
   官网首页说「50 = 与论文相当，100 = 超越」，而官网同时显示
   `No scored runs yet`；README 的新闻又列出 34.89 / 28.38。**同一基准的三个权威面
   互相漂移**。任何引用都必须带「来源 + 时点 + judge 模型」，否则不可比。

### 2.6 证据等级与源漂移（必须与上表一起读）

| 漂移 | 事实 | 处理 |
| --- | --- | --- |
| RCB 分数语义 | README：50 相当 / 70+ 超越；官网：50 相当 / 100 超越；PRD：>50 论文 / >70 超越 | 本文用**保守读法**：50 = 相当；不宣称「论文水平」直到 >50 且 judge 固定 |
| RCB 榜单状态 | 官网 `No scored runs yet`；README 新闻列 34.89 / 28.38 | 引用时同时给两个来源，不把「榜单」当稳定事实 |
| RCB judge | 本仓基线 `gpt-6-luna`；RCB 示例 `gpt-5.1`；不同 judge 分数不可比 | 本仓分数**不得**与公开榜并列展示 |
| 本仓「开源」 | PRD §1.3 称「开源系统」；GitHub API `license=None`、仓内无 LICENSE | 严格说是 **source-available**；对外材料要么补 LICENSE，要么改措辞 |
| 模型注释 | `agents.yaml` 编辑注释仍写 `qwen3.8-27b`；`models.yaml` 当前是 `hy4-flash-free` | 文档漂移，不是运行缺陷；引用以 `models.yaml` 为准 |
| OpenHands 上游 | 本仓 pin `openhands-sdk==1.42.0`；上游仓库已转向 Agent Canvas / Agent Server 叙事 | 升级前按 AGENTS §12 做 adapter 兼容评估，不追新 |
| Elicit 规模 | 页面同时出现「7 million researchers」与「over 5 million researchers」 | 不引用具体用户数，只引用功能与价格 |
| Kosmos 局限 | 官网**没有**局限性说明 | 「未公开」≠「没有」；按未知处理 |

---

## 3. 定位：我们赢在哪、输在哪

### 3.1 2×2：生成质量 × 可验证性

```text
                     可验证性高
                          ▲
                          │
         PaperQA2 ●       │        ● Research OS（本仓）
         Asta     ●       │        ● Kosmos（SOC2/on-prem，非 manifest）
                          │
   ───────────────────────┼──────────────────────────▶ 生成质量 / 自主度
                          │
   Consensus ●  STORM ●   │   ● Sakana v2
   Elicit ●     GPT-R ●   │   ● Agent Lab
   OpenAI DR ●  Gemini ●  │   ● Denario
                          │   ● Apevon / InnoClaw（宣称）
                          ▼
                     可验证性低
```

- **横轴**：从「文献/问答」到「端到端自主科研」。
- **纵轴**：从「聊天输出/引用」到「冻结 manifest + 内容寻址 + 策略门 + 评审归因」。
- 本仓在**右上偏上**：自主度不是最高（完成率待测、无长时程），但可验证性显著高于
  所有对手。Kosmos 在右上但审计是 SOC2/on-prem，**不是研究级 manifest**。
- **战略含义**：不要在横轴上跟 Kosmos/Apevon 拼「更自主」；在纵轴上把
  「可验证」做成产品，才是我们的地形优势。

### 3.2 领先的五处（结构事实，不是营销）

| # | 领先点 | 为什么对手做不到/没做 | 证据 |
| --- | --- | --- | --- |
| L-1 | **Compile → Preflight → Freeze → Execute** | 对手是「prompt → agent loop」；没有编译产物与冻结 manifest | `packages/application/protocol_compile/`、`packages/domain/manifest.py` |
| L-2 | **Canonical State + 内容寻址 + 证据账本** | 对手的真相在 conversation/日志/文件系统；无法跨 run 审计 | `packages/domain/evidence.py`、`adapters/canonical/` |
| L-3 | **双模型独立评审可归因** | Sakana 是单模型自评；co-scientist 是 Elo 自评；Kosmos 未公开 | `agents.yaml` 的 reviewer_a/b；`GET /runs/{id}/panel-advice` |
| L-4 | **编辑仪式：四值闭集 + P1…Pn + 投稿包五件** | 所有对手都在「写完论文」停 | `author_response.py`、`submission_assembly.py`、`direction_to_manuscript_v1.yaml` |
| L-5 | **默认 deny + 工具供应链 pin + 无内容观测** | 对手普遍给 shell/网络/包安装；供应链不 pin | `policy.yaml`、`UPSTREAM_COMPONENTS.yaml`、`OBSERVABILITY.md` |

### 3.3 落后的七处（可量化）

| # | 落后点 | 对手读数 | 本仓读数 | 差距性质 |
| --- | --- | --- | --- | --- |
| G-1 | 完成率 | Kosmos 宣称 24h/292 轨迹；Sakana 每篇出 PDF | 4/36 历史；RCB 0/未产出 | **P0 产品成熟度** |
| G-2 | 文献深度 | Elicit 1000 篇；Undermind 数千篇；PaperQA2 全库 | 默认 3、上限 100；仅摘要 | 默认值 + 工具面 |
| G-3 | 假设发散 | co-scientist 多假设 + Elo；Kosmos 分支假设；Robin 候选排序 | 单条 novelty 主张 | **新域概念** |
| G-4 | 任意分析代码 | Sakana/Agent Lab/Denario/Biomni/Kosmos 都能写代码跑 | `AUTHORED` 默认关；沙盒无科学栈 | 安全取舍 + 镜像 |
| G-5 | 长时程 / steering | Kosmos 24h + 中途调整 | 无；语义变更 501 | 编排重写，暂不追 |
| G-6 | 内容级判定 | 全行业都弱；但对手不把它写成常量 | `NOT_JUDGED` 五项；阈值全 `None` | 共同短板；我们的诚实是优势 |
| G-7 | 外部读数 / 分发 | 对手有论文、榜单、客户 | RCB 0；公开仓 0 star；无 LICENSE | 可信度 + 可见性 |

### 3.4 战略不对称：生成在商品化，验证没有

- **生成层**：OpenAI/Gemini Deep Research 免费或低价、Elicit/Consensus/Undermind
  按订阅卖、Sakana/Agent Lab/Denario 开源。**生成能力的价格正在趋零**，
  且被前沿模型厂商直接吸收。
- **验证层**：谁来判断「这篇 AI 论文/报告是否真的做了它声称的事」？
  目前只有两类答案：人工评审（慢、贵、不可扩展）与 LLM judge（不可归因、可被
  同一模型自评污染）。**没有一家提供「冻结 manifest + 证据链 + 独立评审归因 +
  可复现重放」的完整包**。
- 本仓的 11 相链是**验证层的参考负载**：它证明这套控制面能跑完一次真实科研流程。
  但产品不必从「我们自己写论文」开始——它可以先服务**别的 agent**：
  Claude Code / Codex / Devin / OpenHands 跑科研任务，本仓负责编译、冻结、取证、评审、
  复现。这与用户的 Devin Max 申请方向一致：**Devin 作为第三个 Runtime，
  而不是竞争对手**。

### 3.5 三条路线与建议

| 路线 | 做什么 | 需要什么 | 市场 | 风险 | 建议 |
| --- | --- | --- | --- | --- | --- |
| **A. 全栈 AI 科学家** | 直接对标 Kosmos/Apevon/Sakana：端到端出论文 | 前沿付费模型、长时程编排、领域工具、湿实验/企业合作 | 大 | 资本密集；免费模型上限；完成率低 | **不作为近期主路线**；保留为参考实现 |
| **B. 可审计科研控制面** | 把 manifest/证据/评审/复现做成产品；接入其他 runtime | 稳定完成率、对外 API/MCP、审计报告导出、BYOK/ZDR | 中 | 需要证明「审计」有人买单 | **推荐主路线** |
| **C. 评测基础设施** | 做 RCB/PaperBench 的可复现 runner + 审计分数 | 基准适配、judge 治理、公开报告 | 小 | 市场窄；依赖基准生态 | **作为可信度楔子**，与 B 并行 |

**推荐组合**：**B 为主，C 为 credibility wedge，A 为 reference workload**。
一句话：**把「我们能跑完一次可审计的科研 run」变成「任何 agent 的科研 run 都可以被审计」。**

---

## 4. 头脑风暴：12 个赌注

> 排序原则：先修**完成率**（没有产出，其他都是零），再修**能力深度**（文献/假设/代码），
> 最后做**产品化与分发**。Impact / Effort 为 1–10 的工程判断，不是研究结论。

| ID | 赌注 | 为什么 | 第一个可验证动作 | Impact | Effort | Horizon |
| --- | --- | --- | --- | --- | --- | --- |
| **B-1** | **完成率工程**：失败分类 + 断点续跑 + 相级 checkpoint + 预检 dry-run | 4/36 与 RCB 0 都指向同一件事：run 在产出前断链 | 固定 3 个任务 × 5 次，记录每相失败分类与恢复率；目标 ≥ 70% 到 `report` | 10 | 6 | H1 |
| **B-2** | **分析能力包**：`research-os-analysis` 镜像 + `authored-experiments-v1` + `analysis_to_report_v1` | RCB 的结构冲突：无科学栈、AUTHORED 关、network none | 镜像内跑通 numpy/pandas/scipy/matplotlib/h5py + 一个 `.h5` 任务；`report.md` 含 ≥1 图 | 10 | 7 | H1 |
| **B-3** | **RCB 非零读数**：修 W-5 后重跑 `Math_003`，再扩 3 任务/2 学科 | 没有外部读数，所有「我们很强」都是自评 | `score > 0` 或 `figures ≥ 1`；judge 模型写进证据 | 9 | 5 | H1 |
| **B-4** | **文献深度默认值**：`retmax` 默认 3 → 20/30；加 PMC 全文 + OpenAlex/arXiv | 机制已在（四级回落，上限 100），缺的是默认值与全文 | 同一问题默认检索 ≥ 20 条；References ≥ 10 条；全文 span 可引用 | 8 | 4 | H1 |
| **B-5** | **`HypothesisSet` 域概念**：N=8 候选 + 证据链接 + 锦标赛/排序 + 独立评审 | 市场最热的缺口；且天然适配我们的 canonical + panel | 新实体 + 迁移 + 一个生成/排序/淘汰的协议相；判据只判结构（N、链接、票） | 9 | 7 | H2 |
| **B-6** | **引用支持判定**：句级 span 检索 + NLI/蕴含检查 + 阈值标定 | `NOT_JUDGED` 第一项；对手也不做，做了就是差异 | 在 50 条人工标注上测 precision/recall；先报读数再谈阈值 | 8 | 8 | H2 |
| **B-7** | **BYOK / ZDR 模型档**：免费默认 + 付费前沿可选；每次 run 记录模型档 | 免费模型是质量天花板；对手用前沿模型，比较被混淆 | 新增 `model_tier` 字段 + 一个付费端点 profile；默认不变，判据保持绿 | 7 | 3 | H1/H2 |
| **B-8** | **投稿面产品化**：PDF/DOCX/ZIP 导出 + 期刊模板 + 真实元数据 | 编辑仪式是唯一差异，但现在是 run 内 markdown | `GET /runs/{id}/submission` 返回五件 + `response_letter`；一个期刊模板 | 6 | 4 | H2 |
| **B-9** | **UI 暴露旗舰链**：协议模板加十一相 + 运行/相/评审/交付物视图 | 旗舰链不可从 UI 到达（PRD D-7） | 新建 run 页面可选 `direction_to_manuscript_v1`；相进度可见 | 5 | 3 | H1 |
| **B-10** | **审计护照 / 对外 API**：一次 run 的 manifest + 证据 + 评审 + 复现命令，导出为可验证包 | 把内部机制变成可卖的东西；对手没有 | `GET /runs/{id}/audit-passport`（JSON + 人类可读 PDF）；两树复检可重放 | 7 | 6 | H2/H3 |
| **B-11** | **AgentRuntime 多后端**：OpenHands 之外接 Codex/Claude Code/Devin | Port 已预留；Devin Max 申请的现实契合点 | 第二个 runtime adapter 跑同一协议；manifest 不变 | 7 | 6 | H3 |
| **B-12** | **长时程 / 分支**：24h 预算 + 中途 steering + fork run | Kosmos 的强项；但需要编排重写 | 先做 `POST /runs/{id}/fork` + 只读 steering；不碰语义变更 | 6 | 9 | H3（暂缓） |

### 4.1 三条「不要做」

1. **不要做 26 Agent 群聊**：角色数量不是能力；27 个角色里旗舰链只激活 8 个，
   再加角色只会扩大未消费面。
2. **不要做通用 IDE / shell agent**：OpenHands/Claude Code/Codex 已经赢了；
   我们的价值在它们外面的控制面。
3. **不要在没有完成率的情况下宣称「自主科研」**：4/36 与 RCB 0 会让任何
   「自主」叙事在第一次真实评测中破产。

### 4.2 一个反直觉的建议

**先把 `reproducibility_auditor` 接进旗舰链**，而不是先做 `HypothesisSet`。
理由：假设发散是「更强」，可复现审计是「更可信」；在公开可见读数低于论文水平的市场里，
可信比更强更容易被验证、也更容易被付费。假设发散可以随后做，但审计护照是
我们能立刻拿出的、对手没有的东西。

---

## 5. 90 天路线图（可验收）

| 阶段 | 目标 | 退出判据（机器可读） |
| --- | --- | --- |
| **H1（0–6 周）** | 产出率 + 分析能力 + RCB 非零 | 固定 3 任务 × 5 次，`report` 到达率 ≥ 70%；`research-os-analysis` 镜像含 5 个科学栈且 `network none`；RCB 至少 1 个任务 `score > 0` 或 `figures ≥ 1` |
| **H2（6–12 周）** | 深度 + 假设 + 引用 | 默认 `retmax ≥ 20`，References ≥ 10；`HypothesisSet` 结构判据（N≥8、每候选≥1 证据链接、排序可读）；引用支持在 50 条标注上给出 precision/recall |
| **H3（12–24 周）** | 产品化 + 分发 | `audit-passport` 端点 + 人类可读 PDF；第二个 AgentRuntime 跑同一协议；公开 RCB 3 任务报告（含 judge 模型与失败分类） |

---

## 6. 声称边界

1. 本文的外部对照全部来自**公开页面/论文/仓库**，**未经本仓实测**；对手的局限
   优先采用它们自己承认的说法。
2. 本文**不宣称**本仓已达到论文水平；RCB 50 才是「与论文相当」。
3. 本文**不宣称**本仓的 0 分是「科研能力 0 分」；它是**未产出报告**，
   `score_source=harness_refused`，judge 一次没调。
4. 本文**不宣称**本仓项目安全；`R-M1` 未收口。
5. 本文**不宣称**完全模型可复现；`runtime_fingerprint.status = NOT_VERIFIED`。
6. 本文**不宣称** exactly-once；工作流语义是 at-least-once + 幂等 + 去重。
7. 本文**不宣称**对手的未公开能力不存在；`?` 表示未公开，不表示没有。
8. 本文的 Impact/Effort 与路线图是**工程判断**，不是研究结论，也不构成产品承诺。
9. 本文**不改** PRD、不改产品边界、不改任何门禁；PRD 仍是产品需求面的单一权威。
10. 本文写作时（2026-11-21）的外部事实会过期；引用前回查来源与日期。

---

## 7. 来源

### 7.1 本仓（tree-read / 封存证据）

- `AGENTS.md`（产品边界、Compile/Preflight、Canonical State、安全默认 deny）
- `docs/product/PRD.md` v1.0（能力矩阵、差距、读数、声称边界）
- `docs/benchmarks/RESEARCHCLAWBENCH.md`（RCB 接入、三阶目标、结构冲突）
- `examples/config/{roles,agents,capabilities,models,tool_providers,policy}.yaml`
- `examples/protocols/direction_to_manuscript_v1.yaml`
- `examples/contracts/task_contracts.yaml`
- `packages/application/experiments/script_authority.py:49`
- `packages/application/deliverable/manuscript_quality.py:54`
- `services/api/retrieval_wiring.py:58,64`
- `docs/api/openapi.m13.json`（109 paths / 134 operations）
- `.cursor/plans/goals/evidence/GOAL-20261104-106-manuscript-chain-SUCCEEDED.json`
- `.cursor/plans/goals/evidence/GOAL-20261111-108-live-run3-SUCCEEDED.json`
- `.cursor/plans/goals/evidence/GOAL-20261120-116-rcb-baseline.json`
- GitHub API `Eswink/research-system-new`（public / 0 star / 0 fork / license=None）

### 7.2 外部（公开页面，访问日期 2026-11-21）

| 系统 | 来源 |
| --- | --- |
| ResearchClawBench | `github.com/InternScience/ResearchClawBench`；`internscience.github.io/ResearchClawBench-Home/`；arXiv 2606.07591 |
| Sakana AI Scientist v1 | `github.com/SakanaAI/AI-Scientist` |
| Sakana AI Scientist v2 | `github.com/SakanaAI/AI-Scientist-v2` |
| Agent Laboratory | `github.com/SamuelSchmidgall/AgentLaboratory`；arXiv 2501.04227 |
| Denario | `github.com/AstroPilot-AI/Denario` |
| Edison Kosmos | `edisonscientific.com` |
| Apevon Science | `apevon.ai`（站点为 JS 空壳；第三方转述） |
| Google AI co-scientist | `research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/` |
| FutureHouse Robin | `github.com/Future-House/robin`；arXiv 2505.13400 |
| Biomni | `github.com/snap-stanford/Biomni` |
| Ai2 Asta | `allenai.org/asta` |
| PaperQA2 | `github.com/Future-House/paper-qa` |
| Elicit | `elicit.com`、`elicit.com/pricing` |
| Consensus | `consensus.app` |
| Undermind | `undermind.ai` |
| STORM | `github.com/stanford-oval/storm` |
| GPT-Researcher | `github.com/assafelovic/gpt-researcher` |
| OpenAI Deep Research | `openai.com/index/introducing-deep-research/` |
| Gemini Deep Research | `blog.google/products/gemini/google-gemini-deep-research/` |
| Tongyi DeepResearch | `github.com/Alibaba-NLP/DeepResearch` |
| OpenHands | `github.com/All-Hands-AI/OpenHands`（本仓 pin：`openhands-sdk==1.42.0`） |
| PaperBench | `openai.com/index/paperbench/` |
| MLE-bench | `openai.com/index/mle-bench/` |
| ScienceAgentBench | arXiv 2410.05080 |
| CORE-Bench | arXiv 2409.11363 |
| LAB-Bench | arXiv 2407.10362 |
