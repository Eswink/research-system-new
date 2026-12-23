# 嵌套回路（Nested Research Loops）

> **状态**：**已实现**（GOAL-20261129-118；实现落在 EC-01…EC-06，真跑取证在 EC-05/EC-07，
> 收口读数见 `.cursor/plans/rechecks/RECHECK-20261129-118-nested-loops.md`）。
> **2026-11-30（GOAL-119 建档）**：新增 §12「判词与编号的同源边界」—— 那一节的约束
> **尚未实现**，是本轮的靶子；§1…§11 的「已实现」**不含**它。
> 本文定义结构与判据；与代码冲突时以代码为准，并在同一轮修正本文。
> **实现边界**（不得读成更大）：L2 只做「拿判词改一次再评」，不是开放式反思；
> `audit_incomplete` / `review_unavailable` 两个 `when` 值只有声明面、暂无生产者；
> 重入过程的崩溃续跑未覆盖。

## 1. 为什么需要第三层

本仓已有两层回路：

| 层 | 载体 | 边界 |
| --- | --- | --- |
| **L3 外循环** | `ResearchProgram` + program advance（`services/api/program_advance.py`） | 跨 run 推进；`max_runs` / `continue_rule` / human gate |
| **L1 内循环** | 任务级 retry（`TaskContract.retry_policy.max_attempts`）+ 有界重问 | 单任务；瞬时失败与交付物形状违约 |

缺失的是中间那一层：**一个 run 内部的「评估 → 改 → 再评」**。

**既有 `RoundLoop` 不是这一层**（建档实测，`packages/application/run_orchestration/round_loop.py`）：

| 维度 | 既有 `RoundLoop` | 本轮的 L2 回边 |
| --- | --- | --- |
| 声明位置 | **装配面**（`OrchestrationDependencies.round_loops`），协议 YAML 里没有 | **协议相**（`on_result`） |
| 形态 | **前向重复**：第 2 轮起把同一组相再跑一遍 | **回边**：从判负的相跳回上游相 |
| 停止依据 | 闭集只有 `converged_no_new_ids`（`new_ids` 为空即停） | 相验收门判负 / 审计缺项 / 评审设施不可用 |
| 上限 | `max_rounds >= 2` | `max_iterations >= 1`（相级） |
| 失败轮 | **不重试**：非 `SUCCEEDED` 立即返回 | 由回边决定是否回退（有界） |
| 承载力 | `validate_loops` 要求**覆盖全部相**且不得有两份循环 ⇒ **结构上无法嵌套**；`round_loop_fields` 只取 `declared[0]` | 每条回边独立、可多条 |
| 产品接线 | **零**（只有测试构造） | 本轮接线 |

另有两条装饰性声明必须点明：`ProtocolStopCondition.max_iterations` / `budget_exhausted` 编译后**运行期零消费**（`round_loop.py:4-7` 自陈），L2 不使用它们 —— L2 的上限只来自相级 `on_result.max_iterations`，不得让读者误以为旧的 `StopConditions` 已经生效。

GOAL-20261125-117 的三条实测就是这条缝的证据：

- `W-12`：`retmax=20` 后参考表 19 条、正文只引 12 条 ⇒ 汇编器的两向闭合拒绝 ⇒ run `FAILED`。
  **2026-12-23（GOAL-20261222-132）已按「只列被引用条目」解决**：References 只渲染正文
  实际引用条目并保留原编号，未引用记录写入手稿脚注的 uncited reading（不再判负）；
  越界引用与 `[0]` 仍点名拒绝。
- `W-9`：重问只说**首个**违约 ⇒ 第二次违约又被拒。
- 完成率 `14/15` 是 `retmax=3` 时的读数；改一个默认值就退回 FAILED ⇒ 缺自修正层。

**结论**：L1 的重试粒度太细（一个任务），L3 的重跑粒度太粗（一整次 run）。中间缺一层。

## 2. 三层定义

```text
L3 外循环  program advance
   max_runs / continue_rule / human_gate
     └─ L2 中循环  ONE RUN 内：gate 判负 → 回边到上游相 → 再跑
            max_iterations（声明式）
              └─ L1 内循环  任务级 max_attempts + 有界重问
```

| 层 | 触发 | 回边目标 | 预算字段 | 终止后去向 |
| --- | --- | --- | --- | --- |
| L1 | 瞬时失败 / 交付物形状违约 | 同一任务重跑 | `max_attempts`（既有） | 任务失败 → 所在相失败 |
| **L2** | **相验收判负 / 审计不达标** | **上游相（默认 `plan` 或 `manuscript`）** | **`max_iterations`（新）** | 相失败 → run 失败 |
| L3 | 一轮 run 终态 | 下一次 run（新 run） | `max_runs`（既有） | program 停止 |

**层间关系是「内层耗尽才冒泡到外层」**，不是并行：L2 用尽迭代仍判负 ⇒ 该相失败 ⇒ run 失败 ⇒ 才轮到 L3 决定要不要再来一轮。

## 3. 回边必须声明

协议 YAML 里以 `on_result` 表达，**不允许代码里的隐式循环**：

```yaml
- id: manuscript
  # …（既有字段）
  on_result:
    - when: gate_rejected          # 闭集条件，见 §4
      goto: manuscript             # 必须是本相的上游相（含自身重跑）
      max_iterations: 2            # 唯一的上限来源（不再另写 budget 字段）
```

**上限只有一个来源**：`max_iterations`。模板里不重复声明 `budget.iterations`
——两个字段写同一个数就是两处真相，迟早不一致；预检与执行都读这一个值。

**为什么必须声明而不是隐含**：编译期要能算出**最坏相数**，否则预检无法判断这次 run 的预算够不够，
也无法证明「这个协议不会挂死」。这与本仓既有纪律一致：跳过必须可观测，循环也必须可观测。

## 4. 触发条件闭集

`when` 只接受闭集里的取值，**不接受自由表达式**：

| 取值 | 含义 |
| --- | --- |
| `gate_rejected` | 该相以 `VALIDATION_FAILURE` / `REJECTED` 终态结束，且**失败正文非空**（`verdict_text` 逐字取该正文；空正文 ⇒ 不触发，点名记 `no_verdict_text`） |
| `audit_incomplete` | `reproducibility_audit` 缺项或自检未通过（与 `gate_rejected` 分开：审计缺项不等于内容判负） |
| `review_unavailable` | 该相依赖的评审面板设施不可用（**不**等于判负；判负走 `gate_rejected`） |

不在闭集里 ⇒ 编译期拒绝。**不允许** `when: always`（那就是无限循环）。
三态互斥：一次失败**只**命中一条 `when`，命中两条 ⇒ 编译期拒绝（避免同一失败被回退两次）。

**判词怎么回到模型手里**：重入时，`goto` 相的会话提示词多出一段
「THE ACCEPTANCE GATE REJECTED THE PREVIOUS PASS OF THIS PHASE: <逐字判词>」——
判词逐字、有界（8000 字符，截断处显式标注）；全文在该次重入的 `iteration_audit` 里。
下游相**不**重复挂同一段（只有 goto 相需要知道上一版为什么被拒）。

**证据窗口**：首跑仍按 §10 的条数上限（12 条）给上下文；**重入的整个后缀**改用加宽窗口
（`WIDE_RETRIEVAL_ITEMS`，覆盖全部检索条目）。理由：判词可能点名「模型首跑窗口里根本
看不到的未引条目」，下游 `revision` 也要写一份引用同样完整的改稿；不扩窗口，回边在
结构上无法补齐闭合。窗口只影响「给多少条」，引用闭合判据一字未改。

**制品谱系**：重入产生**新任务身份**（新 task id / 幂等键 `@{iteration}`），会话制品的
`supersedes` 指向上一版的同名制品；报告相取正文时沿链取尖端（同一条链 ⇒ 最新版，
无链/成环/分叉 ⇒ 仍判「无法裁决」）。装配产物的 SourceRecord / Evidence / Claim 带
内容版本标签登记 —— 同一制品换内容不会撞「同源不同 digest」的登记冲突。

## 5. 编译期检查（五类拒绝）

1. **未知目标**：`goto` 指向不存在的相。
2. **非上游目标**：`goto` 指向下游相或无关相（会造成非法的时间旅行）。
3. **缺 `max_iterations`**：没有上限的回边一律拒绝；`max_iterations < 1` 同样拒绝。
4. **最坏相数不可算或超限**：`worst_case_phases` = **精确记忆化 DP**（按运行期语义：判负相直接重入，当遍后缀被截断；GOAL-130 EC-03 / W-15）必须可算且 ≤ `MAX_PHASES`（`packages/application/protocol_authoring/service.py:39` = 64）；历史闭式 `基线相数 + Σ k × 后缀(goto)`（GOAL-129 EC-01）降为旁证读数 `upper_bound`（旗舰闭式 48 / 精确 DP 32）。
5. **与装配面 `RoundLoop` 共存**：同一协议既声明 `on_result`、又被装配成覆盖这些相的 `RoundLoop` ⇒ 拒绝（两套回路不得同时驱动一次 run；`RoundLoop` 已要求覆盖全部相）。

编译产物要带 `worst_case_phases` 字段，供预检与预算求值；它也必须进 `CompiledRunPlan` 的语义摘要 —— 改上限 ⇒ 摘要变。

## 6. 预算：三层同一本账，零新计数器

| 层 | 字段 | 记在哪 |
| --- | --- | --- |
| L1 | `max_attempts` | 既有 `TaskContract.retry_policy` |
| L2 | `max_iterations` | 相声明（新） |
| L3 | `max_runs` | `ResearchProgram`（既有） |

**硬约束**：三层的消耗都进同一个 `BudgetLedger`，**不得新开第二套计数器**。

**落地口径（零 migration）**：**不新增 `ResourceType` 成员**（那是动域模型）。三层的消耗从**既有事实**聚合：

| 层 | 上限来自 | 消耗从哪读 |
| --- | --- | --- |
| L1 | 冻结 manifest 里的 `TaskContract.retry_policy.max_attempts` | 既有 usage 条目的 `attempt` 字段 |
| L2 | 编译产物的相级 `max_iterations` | 事件面 `phase.started` 的 `iteration`（EC-03） |
| L3 | `ResearchProgram.max_runs` | 程序记录里的 run 序号（`last_index`） |

读面只做**聚合**，不写新账。判据必须能证明「没有第二套计数器」：`BudgetLedger` 的端口签名与 `ResourceType` 成员集合**逐字不变**。

**证据快照的边界**：`iteration_audit` 的 payload 只记摘要（判词 / 改动清单 / digest）；
它另存一份**改动前**制品（单件上限 262144 字节）作为 `iteration_audit_snapshot`，用途是
**从 canonical 制品独立重算 `changes`**，不是 tracing/metrics 导出，也不进 OTel 信号。
该快照与其它 canonical 制品同寿命、可删除、可重建索引。

**落地口径（GOAL-118 EC-04 实测）**：`RunDetailDto.loop_budget`（仅详情路径）给三层各一行
`{layer, limit, consumed, source, stop_reason}`；`None` = 该项读不到（未声明 / 无既有事实），
与 0 严格区分。跨契约的 L1 取各合约 `max_attempts` 的最大值，消耗取本 run usage 条目的最大
`attempt`；L2 上限取各相 `on_result.max_iterations` 之和，消耗取 `max(iteration) − 1`；
L3 读 `program_id` 对应的 `max_runs` 与 run 的 `program_index`。`stop_reason` 只由
算术事实产生 `budget_exhausted`；`no_progress` / `human_gate` / `gate_rejected` 是另外三条
**不同**的停止理由，由各自的面对外声明（本面不混用）。

## 7. 可观测：区分「第 n 次」与「第 n 个相」

现有 `phase.started` / `phase.completed` 以 `phase_id` 为键。回边会让同一 `phase_id` 出现多次。

**要求**：事件载荷增加迭代序号（`iteration`，从 1 开始），**不新造事件名**。
读面必须能把「3 次循环」与「3 个不同相」区分开；否则「循环了」与「跑了」不可区分。

## 8. `iteration_audit` 制品

每次 L2 迭代产出 `iteration_audit`（JSON，落 canonical）：

```json
{
  "run_id": "…",
  "phase_id": "report",
  "iteration": 2,
  "trigger": "gate_rejected",
  "verdict_id": "…",              // 上一轮判负的确定性 id
  "verdict_text": "…",            // 逐字引用，不摘要
  "changes": [                    // 由两版 run 制品的**内容差异**生成（不是模型自报）
    {
      "artifact_id": "…:research_report",
      "digest_before": "sha256:…",
      "digest_after": "sha256:…",
      "added_citations": [13, 14],
      "removed_citations": [],
      "added_sections": ["## Bibliography"],
      "removed_sections": []
    }
  ],
  "basis": "gate_rejected at iteration 1 (…); re-entered manuscript",
  "before_snapshot_id": "…:iteration_audit:report:2:before",  // 改动前文本（可独立重算）
  "after_digests": {"…:research_report": "sha256:…"}
}
```

**判的是「改动可复核」，不是「改对了」**：`changes` 必须与两次制品的内容差异对得上，
但「改得对不对」仍由下一轮验收门判。这是本仓一贯的必要不充分口径。
`before_snapshot_id` 只装真正变过的制品的改动前文本（二进制/超限不参与），
使判据能脱离执行现场重算同一份差异。

**触发条件的生产者（如实登记）**：本轮只有 `gate_rejected` 有生产者（验收门拒收 /
`VALIDATION_FAILURE` 正文非空）；`audit_incomplete` 与 `review_unavailable` 已在闭集
与分类器里，但还没有既有事实会给它们盖章 —— 登记为 GOAL-118 的 `W-12`，不假装已接通。

## 9. 与市面形态的对照（机制层，不抄实现）

| 对象 | 回路形态 | 回边依据 | 预算 | 与本仓的差异 |
| --- | --- | --- | --- | --- |
| **本仓（设计）** | 三层固定：program → run 内评改 → 任务重试 | 验收门判负 / 审计缺项（闭集） | 三层同账 | 判据、证据、审计都是一等公民 |
| **ApevonScience（逆向包结构）** | 技能库（`skills/` + `skills-core/`）+ 方法文档（`references/00-incremental-execution` … `06-quality-gate`）+ 取证脚本（`integrity-auditor/forensics_tools/`） | 由技能内的质量门与 references 规定 | 未见显式按层预算 | 它是**方法库**：靠文档约束 agent；本仓是**控制面**：靠协议与判据约束 |
| **Sakana AI Scientist v2** | progressive agentic tree-search，由 dedicated experiment manager agent 管理；另有 VLM 修图回路 | 实验管理器按节点表现剪枝 | 未见逐层上限公开 | 它做**广度探索**；本仓选择**固定三层**（不引入树） |
| **Anthropic 模式语汇** | orchestrator-workers + evaluator-optimizer | 评估者给出可执行反馈 | 建议设最大迭代数 | 同一族思路；本仓把「评估」做成可归因判词而非一次 LLM 调用 |

**共性**：三层回路的核心都不是「多跑几次」，而是**「每一次为什么再跑」必须可读**。
本仓的差异点在于把这个理由做成结构事实（判词 id + 逐字原文 + 改动清单），而不是留在上下文里。

## 10. 射程边界（明确不做）

- **不做树搜索 / 多分支**：需要新状态（分支表）与新预算模型；本轮只做固定三层。
- **不放松任何验收门**：回边只改变「再试一次」的路径，不改变判据阈值。
- **不做无限反思**：每个回边必须有 `max_iterations`，且最坏相数要在 `MAX_PHASES` 内。
- **不宣称「更聪明」**：判的是结构成立 + 同源真实读数（`arrival_rate` 分母固定 15）。
- **不宣称评审质量提升**：`NOT_JUDGED` 五项逐字不动。

## 11. 判据落点

| 约束 | 判据 |
| --- | --- |
| 四类非法回边被拒 + 最坏相数可算 | `tests/contracts/` 下新增编译期判据（EC-01） |
| 迭代序号可观测 | `tests/application/run_orchestration/`（EC-03） |
| 三层预算同账 | `BudgetLedger` 读面判据（EC-04） |
| `iteration_audit` 与制品差异对得上 | 制品级判据（EC-02） |
| `W-12` 走回边而不放宽闭合 | 真实 run + 反证（EC-05）；出厂实例 =
  `direction_to_manuscript_v1.yaml` 的 `report.on_result → manuscript`（`max_iterations: 3`；
  最坏相数按精确 DP 封顶读，见 §5；闭式上界 48 为旁证） |
| 同源完成率 | `evidence/GOAL-20261129-118-completion.json`（EC-07） |

## 12. 判词与编号的同源边界

> **状态**：**尚未实现**（GOAL-20261130-119 的 EC-02 / EC-03 / EC-04）。
> 本节只补「读数可信」的三条边界，**不改**回边机制、层数或 `goto` 闭集。

GOAL-118 的回路能跑，但它的读数有三处不可复核 —— 三处都是**同源**问题：
判词说的对象、判词指向的记录、判词用的编号，必须和真正被裁判的那一件是同一份。

### 12.1 `verdict_id` 必须可解析

`iteration_audit.verdict_id` 的契约是「上一轮判负的确定性 id」，读它的人应当能回去查到
那条判负事实。GOAL-118 的实现只把它拼成 `<run>:phase_rejection:<phase>:<n>`，**没有任何
记录写在这个键下** ⇒ 值在场、指向为空。**2026-11-30（GOAL-119 EC-02）已实现**：审计落盘
时在同一 store 写下该键的 `phase_rejection` 记录（相 / 被判负的迭代序号 / 逐字判词 /
失败任务 id / 触发值）⇒ 引用可解析。

**约束**：每个 `verdict_id` 必须能解析到一条 canonical 记录（判负制品，或真实的失败
事件/任务 id）。判据从「字段在场」升级为「可解析」；删掉记录必须判红。

### 12.2 被拒文档必须点名

`revision` 相校验的是 `author_responses` 里的 `revised_manuscript`（渲染成
`manuscript_v2.md`），而 `report` 的失败文案把它写成 `narrative ... is unusable`。
同一次判负里，「判的是谁」和「说的是谁」不是同一件东西。**2026-11-30（GOAL-119 EC-04）
已实现**：`ManuscriptError.document = "manuscript"`、`RevisionError.document = "revision"`；
报告任务按 `document` 写判词（`manuscript` / `revised manuscript` / 无归属才是
`narrative`），并把同一个值带进 `iteration_audit.document`（`null` = 无文档归属）。

**约束**：拒绝判词必须点名被拒文档（`manuscript` / `revision`），`iteration_audit`
也要带同一个 `document` 字段。**判据**：一次真 run 的拒绝判词必须能由落盘制品重算，
孤儿编号集合与 `verdict_text` 逐字相等；改落盘手稿 ⇒ 判词跟着变。

### 12.3 参考表与提示词编号必须同源

参考表取自 run 的**全部** tool evidence；提示词只渲染 `RetrievalContextView` 的前 N 条
（默认 12）。两处都调 `numbered_records`，但**输入集不同** ⇒ 表里有 19 条、模型只看得到
12 条，首跑必然出现「13..19 未引」。**2026-11-30（GOAL-119 EC-03）动了提示词侧**：产品
路径的首跑与重入取**同一窗口**（`WIDE_RETRIEVAL_ITEMS`），参考表不设 12 条上限；表侧
一字未改。

**约束**：给模型的 numbered set 必须等于参考表的 entries（同一份 `numbered_records`
输入）。修法可以动任一侧（加宽提示词 / 收窄表），但必须在记录里写明动了哪一侧，
并给出「首跑不再出现表里有、提示词里没有的编号」的读数。

### 12.4 与回边的关系（不得读反）

这三条**不是**「回边不够多」的补丁。若 12.3 不修，回边的实际作用是**掩盖**提示词与参考表
的不一致：每个 run 先被误判负一次，再靠重入看到全量而通过。那种情况下
`arrival_rate` 测的是掩盖效率，不是回边的推理收益。**先同源，再 A/B。**
