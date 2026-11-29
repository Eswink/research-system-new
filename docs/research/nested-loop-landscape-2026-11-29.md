# 嵌套研究回路：四对象机制对照（2026-11-29）

- **性质**：GOAL-20261129-118 EC-08 的交付物。只做**机制层**对照，不含实现细节与性能对比。
- **口径**：四个对象（ApevonScience 逆向包 / Sakana AI Scientist v2 / Anthropic 模式语汇 / 本仓）
  × 五个维度（回路层数 / 回边依据 / 预算 / 停止语义 / 可观测）。
- **证据等级**：
  - Apevon：**逆向包结构事实**（每条可在包内相对路径上指认；结构表见
    `.cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md`）。
    包只解到 gitignored 的 `scratch/apevon-20261129/`，**未执行任何包内脚本**，未复制正文或代码。
  - Sakana / Anthropic：公开页面，2026-11-29 读取（URL 见各节与 §6）。
  - 本仓：树内路径。
- **不宣称**：不比较优劣、不宣称「更聪明」、不宣称评审质量提升。

## 1. ApevonScience（逆向包结构）

**对象形态**：技能库 + 方法文档 + 取证脚本；回路由**技能工作流**承载，不是控制面。

| 维度 | 结构事实 | 来源路径（包内相对） |
| --- | --- | --- |
| 回路层数 | 单层技能库：`skills/` 7 个技能、`skills-core/` 13 个目录、`skills-office/` 4 个技能、`skills-agent-browser/` 1 个技能；没有 run 级控制面文件（扫描面见证据文件 §6） | `skills/experiment-suite/SKILL.md`、`skills-core/domain-check/SKILL.md`、`skills-office/docx/SKILL.md`、`skills-agent-browser/open-science-browser/SKILL.md` |
| 回边依据 | 技能内**质量门自检**（hard gates 必须通过）+ 证据分级；没有声明式的 `goto`/回边字段 | `skills/experiment-suite/references/06-quality-gate.md`、`skills/integrity-auditor/references/05-quality-gate.md`、`skills/integrity-auditor/references/04-evidence-grading.md` |
| 预算 | 无逐层预算字段：19 份 `SKILL.md` 的 frontmatter 键只有 `name`/`description`（office 4 份多一个 `license`，浏览器技能多一个 `allowed-tools`） | `skills-core/domain-check/SKILL.md`、`skills/paper-writer/SKILL.md`、`skills-office/docx/SKILL.md` |
| 停止语义 | 以「增量批 + 盘上检查点 + 质量门 must pass」为停止语义；没有 `max_iterations` 类声明 | `skills/experiment-suite/references/00-incremental-execution.md`、`skills/paper-writer/references/00-incremental-execution.md` |
| 可观测 | 进度落在文件系统（不变式含 `Progress is observable on disk`；`Checkpoint files` 与 `Recovery` 小节）；审计侧有 7 个取证脚本 | `skills/experiment-suite/references/00-incremental-execution.md`、`skills/integrity-auditor/forensics_tools/`、`skills/integrity-auditor/forensics_tools/decimal_match.py` |

**与 L2 的差异**：Apevon 的「再评」由技能文档约束 agent 自行执行，
判据留在上下文与方法文档里；本仓要求判词 id + 逐字原文 + 改动清单成为**结构事实**。

## 2. Sakana AI Scientist v2

**对象形态**：端到端 agentic 系统；实验阶段由实验管理器 agent 引导**渐进式树搜索**。

| 维度 | 机制事实 | 来源 |
| --- | --- | --- |
| 回路层数 | 实验阶段（best-first 树搜索，多棵独立树）+ 写作阶段；搜索由 experiment manager agent 引导 | `https://github.com/SakanaAI/AI-Scientist-v2` |
| 回边依据 | 树节点表现（best-first 扩展/剪枝）与调试重试（`max_debug_depth` / `debug_prob`）；不是「验收判词驱动」 | 同上（`bfts_config.yaml` 相关参数说明） |
| 预算 | 节点与并行度上限：`steps`（最多探索节点数）、`num_workers`（并行路径）、`max_debug_depth`、`num_drafts`（独立树数）；另给出运行成本估计（实验流水线约 $15–20，写作约 $5） | 同上 |
| 停止语义 | 节点预算耗尽即停；未见按层（run/task）分别声明的上限 | 同上 |
| 可观测 | `experiments/` 下带时间戳的日志目录；`logs/0-run/` 下有树可视化文件 | 同上 |

**与 L2 的差异**：它做**广度探索**（树），本仓本轮明确**不做树搜索**，只做固定三层；
它的回边是节点级选择/调试，本仓的回边由**相验收判负的闭集条件**触发。

## 3. Anthropic 模式语汇

**对象形态**：模式目录（workflow patterns），不是具体系统。

| 维度 | 机制事实 | 来源 |
| --- | --- | --- |
| 回路层数 | 两种组合模式：orchestrator-workers（中心 LLM 动态分解任务）与 evaluator-optimizer（一方产出、一方评审） | `https://www.anthropic.com/research/building-effective-agents` |
| 回边依据 | evaluator-optimizer 的评审反馈；适用前提是「存在清晰的评估标准」 | 同上 |
| 预算 | 页面未给出数值上限；只建议用「停止条件（例如最大迭代数）」保持控制 | 同上 |
| 停止语义 | 迭代到「refinement 不再有用」为止；由调用方设停止条件 | 同上 |
| 可观测 | 页面未描述可观测面（模式层文档） | 同上 |

**与 L2 的差异**：同一族思路；本仓把「评估」做成**可归因判词**（id + 逐字原文）
与**改动清单**，而不是一次 LLM 调用返回的文本。

## 4. 本仓（GOAL-20261129-118 设计）

**对象形态**：控制面 + 判据/证据/审计一等公民。

| 维度 | 结构事实 | 来源路径 |
| --- | --- | --- |
| 回路层数 | 三层固定：L3 program 推进 / L2 run 内「评估 → 改 → 再评」/ L1 任务重试；内层耗尽才冒泡到外层 | `docs/architecture/NESTED_LOOPS.md`（§2） |
| 回边依据 | 协议相级 `on_result`，`when` 闭集 `gate_rejected` / `audit_incomplete` / `review_unavailable`；一次失败只命中一条 | `docs/architecture/NESTED_LOOPS.md`（§3、§4） |
| 预算 | 三层同一本账：`max_attempts`（L1）/ 相级 `max_iterations`（L2）/ `max_runs`（L3）；**零新 `ResourceType`**、零新计数器 | `docs/architecture/NESTED_LOOPS.md`（§6） |
| 停止语义 | 每条回边必须有 `max_iterations >= 1`；最坏相数 `worst_case_phases` 超 `MAX_PHASES` 即编译期拒绝；既有 `RoundLoop` 是前向重复、不得与 `on_result` 同时驱动一次 run | `docs/architecture/NESTED_LOOPS.md`（§5）、`packages/application/run_orchestration/round_loop.py` |
| 可观测 | `phase.started` / `phase.completed` 载荷带 `iteration`；每次 L2 迭代产 `iteration_audit`（`verdict_id` / 逐字 `verdict_text` / 由制品差异生成的 `changes` / `basis`） | `docs/architecture/NESTED_LOOPS.md`（§7、§8） |

**与三者的差异**：本仓的回路不追求「多跑几次」，而要求**「每一次为什么再跑」可读**
——判词 id、逐字原文与改动清单都是结构事实，不只是上下文里的文本。

## 5. 横向汇总

| 维度 | ApevonScience（结构） | Sakana AI Scientist v2 | Anthropic 模式语汇 | 本仓（设计） |
| --- | --- | --- | --- | --- |
| 回路层数 | 单层技能工作流 | 树搜索 + 写作阶段 | 两种组合模式 | 固定三层 L1/L2/L3 |
| 回边依据 | 质量门自检 | 节点表现 / 调试重试 | evaluator 反馈 | 相验收判负闭集（`on_result`） |
| 预算 | 无逐层预算字段 | 节点数 / 并行度 / 调试深度 | 无数值上限，建议停止条件 | 三层同账（零新 `ResourceType`） |
| 停止语义 | 检查点 + must-pass 门 | 节点预算耗尽 | refinement 不再有用 | `max_iterations` + `worst_case_phases` 上限 |
| 可观测 | 盘上检查点 + 取证脚本 | 日志目录 + 树可视化 | 未描述 | `iteration` 事件字段 + `iteration_audit` 制品 |

## 6. 来源清单

- ApevonScience 逆向包：`ApevonScience逆向分析包.zip`（用户提供；解压于 gitignored 的
  `scratch/apevon-20261129/`）。结构声明逐条对应
  `.cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md` 中的「声明 → 路径」行。
- Sakana AI Scientist v2（2026-11-29 读取）：
  > "employs a progressive agentic tree search, guided by an experiment manager agent"
  > — `https://github.com/SakanaAI/AI-Scientist-v2`
- Anthropic（2026-11-29 读取）：
  > "stopping conditions (such as a maximum number of iterations) to maintain control"
  > — `https://www.anthropic.com/research/building-effective-agents`
- 本仓：`docs/architecture/NESTED_LOOPS.md`、`packages/application/run_orchestration/round_loop.py`。

## 7. 边界

- 本文不评价各对象的质量或适用性，只登记机制差异。
- Apevon 一节只写**结构事实**（目录、文件、标题、frontmatter 键），不写其实现推断；
  「未见于结构」类陈述限定了扫描面（见结构证据文件 §6）。
- 外部页面可能更新；本文的读数只对 2026-11-29 的页面内容负责。
