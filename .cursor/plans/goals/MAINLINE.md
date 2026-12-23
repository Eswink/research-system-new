# MAINLINE — 真实科研能力主线（战役宪章）

> **本文件只持有「程序与顺序」，不持有「状态」。**
> 状态的唯一权威是各 GOAL 的 frontmatter（`status` / `exit_criteria`）；
> 本文件**不得**镜像、复述或缓存任何 GOAL 的状态。
> 冲突时以 `.cursor/plans/goals/README.md` 与各 GOAL frontmatter 为准。
> 判据：`tests/tooling/test_mainline_program_is_intact.py`。
>
> **归档惯例（活跃面防漂移；每轮触发时执行一次检查）**：
> `进展记录` / `修订记录` 只保留**最近 3 条**，更早的移入 `archive/` 下的区间归档文件
> （文件名 `MAINLINE-<起>-through-<止>.md`）。搬运必须**原样**（唯一允许的改动是相对链接
> 基准修正：`../rechecks/` → `../../rechecks/`）；**不得**顺手删、**不得**两处并存。
> 判据：`tests/tooling/test_mainline_archive_is_continuous.py`（不漏 / 不重 / 归档可解析）。
> 归档文件**只追加**：新归档写成**新文件**，不改旧归档。

## 总目标

让系统能独立完成**一次多轮、可中断可恢复、产出可复核的研究**——
把「科研子迭代」从一次性演示推进为**可持续能力**。

任一 GOAL 必须至少推进下面三条轴中的一条，否则**不进程序表**：

| 轴 | 定义 | 反面（不算推进） |
| --- | --- | --- |
| **连续性** | 研究可中断、可恢复、可交接：中断后能接回，恢复不重复已发生的副作用，交接不丢上下文 | 只加了入口而没有可恢复的实跑 |
| **深度** | 研究能多轮推进且有停止规则：轮数由结论驱动，跳过必须可观测 | 固定轮数的流水线加长 |
| **质量** | 产出的可判定性：结论有来源支持 / 实验可复现 / 覆盖充分，且与评审联动 | 只加计数或阈值 |

**广度**（能力承接面扩容）**不是一条轴**：它只在研究循环**真正用到**时补，不做数量目标。

## 科研能力阶梯

（**闭集**：域集合由 `tests/tooling/test_mainline_research_ladder_advances.py` 钉住 —— 增删域要同轮改判据并给理由。每行的 `依据 GOAL` 必须是**已收口**的 GOAL；`下一级是什么` 为空 ⇒ 该域已到头。）

**本表是本战役唯一的「离真实科研还有多远」读数**，与程序表并列：程序表说**做了什么**，本表说**走到了哪**。程序表的 `能力域` 列是这两张表的**挂钩**（`—` = 非科研：API 卫生类）。

| 域 | 当前级 | 依据 GOAL | 下一级是什么 |
| --- | --- | --- | --- |
| 检索 | **检索词由系统自己提出的问题决定**（此前由操作者预填的简报决定）：项目**方向**进 canonical（`ProjectDefinition.direction`，可选字段、两端点读写、三处读面同步）→ 立题格据方向写出 `research_question` → 检索格的运行链把 `research_question.query` 作为检索词**逐字**发出（跨相材料进参数材料，`arguments_from_input` 点分路径）；**双向判据**：改上游产出 ⇒ 检索词随之改变、摘掉上游 ⇒ **编译期**点名失败（`CROSS_PHASE_INPUT_INVALID`）；**真实 run** 上模型自提问题并驱动真检索（3 条真实 PMID）。此前三级（上下文生产者 / 进提示词 / 上游产物作声明输入）逐条保留 **→ 可降级 + 多跳一跳**（GOAL-20261215-127 EC-05）：主源瞬时失败按声明顺序回退第二源并落 `RETRIEVAL_FALLBACK`（证据指向实际使用的源）；两源都不可用 ⇒ 点名`RETRIEVAL_UNAVAILABLE`（不是无消息超时）；上一轮结果 ids 可派生下一跳参数。 **→ 每 run 每 provider 检索熔断**（GOAL-20261217-128 EC-06）：连续失败达阈值后该 provider 在本次 run 内进 `OPEN`、后续调用零请求并记 `RETRIEVAL_OPEN_CIRCUIT`（有 failover 时同记 `FALLBACK`），成功一次即重置；状态进 `annotations` 可读。 **→ 上一轮检索材料进下一轮立题**（GOAL-20261217-129 EC-03）：`prior_retrieval` 读取器经 `RunStore.for_program` 取同一 program 上一轮的 `retrieval_report`，有界摘录进立题会话提示词的新段；立题合约要求至少引用其中一条标识符；两向按压（改上游 ⇒ 变、摘掉 ⇒ 点名缺席）与 run 作用域各有判据。|GOAL-20261004-029、GOAL-20261001-027、GOAL-20261014-077、GOAL-20261014-078、GOAL-20261016-081、GOAL-20261019-089、GOAL-20261215-127、GOAL-20261217-128、GOAL-20261217-129、GOAL-20261218-130、GOAL-20261220-131、GOAL-20261222-132 | **跨 program / 更早轮次的检索材料**（`prior_rounds` 作用域已收，同一 program 内全部更早轮次）；**「模型真的引用」的验收强制已落地（GOAL-20261222-132 EC-04）**：`RETRIEVED_IDENTIFIER_CITED` 附加判据（`retrieval_report_from_the_run_chain` 的 `cited_ids` 非空且命中本 run 真实检索标识；`research_report_plan` 正文含真实标识）；**下一级：跨 program 检索材料**（需 program 外读面授权） |
| 证据 | **内容级冲突检测成立**（写入时）+ **存量跨记录可聚合**：记忆提交门链的 `contradiction` 阶段除引用完整性之外，还能判**说法真的相反**（三种可机械判形态：否定极性 / 数值方向（带单位）/ 反义谓词）——**确定性纯函数**（零出网零模型零时钟，源码级钉住）；未声明但相反 ⇒ **判拒并点名对方 id 与形态**；三条边界（同 scope / 不重复判已声明 / `active=False` 不参与）；**真实语料零误报**（同义 / 无关 / 真实语料 / 射程边界四组逐条列期望）。既有的「真证据链 + 时效/冲突/消解/取代/作者五维可判定」保持不变 **→ 覆盖门的「来源性质」不再可被跨相边间接满足**：`EVIDENCE_COVERAGE` 新增**第三个正交维度** `minimum_tool_evidences` —— 只数**带 `tool_refs`** 的证据（进厂检索格已声明并升版 1.1.0）。它补的是：跨相输入的 `trust_label` 由**产出方**的声明推出（`producer_trust_label` 不问本次是否真的执行过调用）⇒ 一个只为把 provider 排除出会话工具面而声明 `run_chain` 的会话格会被算成 `RETRIEVED`，性质维可被**与被测能力无关的边**单独满足。工具维问的是**调用事实**：两向按压（合约摘维 / 计数恒零）各判红并逐字节复原；**未声明 ⇒ 判词逐字不变**（有专门判据钉住）。 | GOAL-20261008-035、GOAL-20261012-062、GOAL-20261018-083、GOAL-20261020-090、GOAL-20261023-095、GOAL-20261111-110 | **处置闭环成立（策略闭集 + 可判依据）**：`memory/arbitration.py` 的三值闭集`NEWER_WINS` / `SOURCE_TRUST_WINS` / `REQUIRE_HUMAN` 给出**可判依据**（时间戳 / `TrustLabel` 读序 / 显式拒绝），**缺省即 `REQUIRE_HUMAN`**（自动化只能显式声明，§9 同姿态）；路由 `POST /memory/{id}/conflicts/{other_id}/resolve` 把「谁、依据什么消解」变成可调用的入口（幂等键 + 重复消解点名拒绝）。**判的是「消解有依据且可复核」，不是「矛盾已自动消解」** — GOAL-20261111-110 |
| 计划 | **计划由检索产出派生**：`experiment` 格的设计来源可声明（`design_source="plan"`⇒ 臂与参数从**本 run 的计划产物内容**读出；确定性 / run 作用域 / fail-closed / 白名单逐键过）；**立题本身站在检索上**（`plan` 的覆盖性质维由上游检索相的产物满足，且模型**引用**了那些标识）；**已按 k=3 两臂实测四列**（GOAL-20261117-114：六次真实 run 全部 `SUCCEEDED`、六次的可比键**逐字相同**；`design_block` 1.0/1.0（无位移）、`arm_count` 2.0/2.3333（位移 −0.3333）、`parameter_count` 6.0/7.0（位移 −1.0）、`citation_count` 1.0/0.0（位移 +1.0）—— **描述性读数，n=3，不判采纳**） | GOAL-20261008-037、GOAL-20261012-060、GOAL-20261014-077、GOAL-20261015-080、GOAL-20261016-081、GOAL-20261111-109、GOAL-20261117-114、GOAL-20261220-131 | **配对消融下，X 的存在使输出读数分布发生位移**（k≥3；判「分布位移」，**不判**「模型采纳了 X」——GOAL-20261111-109 交付机制：`comparison_digest` / `AblationPair` / `output_readings` / `tools/ablation_report.py` 的 `MIN_CORPUS=3` 拒绝门；检索 / 复检 / 迭代三格的机制同构但**一格的证据不足以推广**，逐字未动） |
| 实验 | **参数由计划声明 + 多臂/对照**：实验脚本从**声明白名单**取值（未声明零回归、非法值点名）；一次 run 的**声明臂各跑一次**（臂 id 独立派生）；臂间**同名列求差**（缺指标 / 布尔逐条点名不折算）；**新站真实 run** 上两臂各落库、同指标 **7990.0 vs 178.5** **→ 脚本执行权威闭集**（GOAL-20261107-107）：`SHIPPED`（白名单 + digest pin）/ `AUTHORED`（模型产出）两面；**出厂默认仍走白名单三条**（`AUTHORED` 关闭）。同轮先修「`sandbox_required` / `path_prefix` / `max_seconds` 声明了但零处执行」这条既有缺陷 —— 约束在实验执行边界真的生效 **→ 实验接真数据 + 计划写脚本 + 多臂读面**（GOAL-20261215-127 EC-06/07）：`experiment_design.data_artifact` 按 digest 校验后写进沙箱 `/workspace/data/` 并设`EXPERIMENT_PARAM_DATA_PATH`（脚本有数据读数据、无数据回落既有确定性数据）；旗舰`experiment` 相接受计划撰写的脚本（双门照旧，`AUTHORED_ALLOWED_BY_DEFAULT` 仍 False）；多臂结果聚合进 run 读面。 **→ 实验失败自动回计划改一版**（GOAL-20261217-129 EC-04）：旗舰 `experiment` 相声明 `experiment_failed → plan`（k=1，新界 48）；执行失败归 `EXECUTION_FAILURE` 且判词带退出码与脱敏 stderr 尾；重入必须换一版（脚本或计划内容）有两臂判据。| GOAL-20261005-030、GOAL-20261015-079、GOAL-20261018-088、GOAL-20261026-097、GOAL-20261027-098 **→ 沙箱实验在十一相链里真跑**（GOAL-20261104-106）：`experiment` 相在**真实中转站**的十一相 run 里跑完（设计方案来自**本 run 的计划产物**，`design_source="plan"`），指标经手稿汇编器写进 `manuscript.md` 的图表数据表 —— 「实验不过是个能跑的函数」与「实验的读出真的进了交付物」由此分开。**这仍是「计划派生的参数」这一格**，不是「模型写脚本」。、GOAL-20261107-107、GOAL-20261111-112、GOAL-20261201-120、GOAL-20261201-121、GOAL-20261202-122、GOAL-20261215-127、GOAL-20261217-129、GOAL-20261218-130、GOAL-20261220-131 | **→ 参数由计划声明 + 三条约束在全部执行面生效**（GOAL-20261111-112）：`sandbox_required` / `path_prefix` / `max_seconds` 的判定收进**唯一一张表**（`experiments/constraint_table.py`），**实验执行边界 / 工具面 / preflight 三面同判**——此前工具面丢掉约束、preflight 只复述键名（`W-4`）。`requires_workspace_lease` 是出厂策略里早已声明的一条，本轮**只过形状**、不假装执行。`script_source` 闭集 `shipped` / `authored` 已可声明，`authored` 需**具名安全 profile**；**`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`**（只交付可启用的网，**不**宣称生成级已启用） — GOAL-20261111-112 |
| 复检 | **可判定的评审 → 评审者与生产者的底层模型不同（含 fallback 交集）** **→ 判词可归因到模型 + 多评审聚合成 advisory** **→ 两个模型在同一产物上真的判出不同结论**：评审 phase 真能判负；`check_heterogeneity` 按**解析后的执行目标** `(endpoint, model_name)`（含**每个** fallback）判，出厂目录里评审者落在 `glm-5.3` / `kimi-k2.6`；落库判词带 `reviewer_model` ⇒ 可归因；多票确定性聚合成 advisory（平票 ⇒ `None`、无身份者点名不进票、单评审不聚合），独立性按目标互异判；**advisory 不夺真相权**；**评审者自己写下的判词真的进判定面**（`REVIEW_SCORE` 认交付物**信封** —— 真实会话的正文在 `content` 里，只按顶层路径取值会让两个模型无论判什么都只得到一个「不知道」）；**被评对象真的进评审者的提示词**（第四段，并列 / 有界 / 截断可见 / 同源，只挂 `REVIEWER`）；**真跑**：`dual_model_review_v1` 上 `main/glm-5.3` 判负(0.45)、`main/kimi-k2.6` 判过(0.82)，`dissent` 非空、`independent is true` **→ 判词驱动下一轮**：上一轮落库的评审结论成为**下一轮会话**的第五个提示词槽位（`PRIOR REVIEW`）——面板建议性结论 + **逐条分歧**（每位未采纳者的 verdict / 执行目标 / 它自己写的正文）经 `RunStore.for_program` + `ReviewFindingStore.for_run` 读出，有界摘录、只读 canonical 零出网；**三态各自点名**（没有前序 / 有前序但读不到可归因判词 / 本 run 行未落库）；分歧**优先于多数票**（平票 ⇒ `advisory` 为 `None` 而每票都在）；**真跑**：真程序两轮，第二轮经产品闭包读到的前序**恰是第一轮** **→ 改稿闭环（artifact 父指针）**：`Artifact.supersedes` 让「同一篇论文的下一版」在结构上存在—— 应答会话回复携带第二块 `revised_manuscript`（与 `author_responses` 并列、各自围栏块），报告相装成 `manuscript_v2.md`（supersedes → v1，父指针经域层链校验：目标缺席 / 跨 run / 成环各自点名；改稿正文与 v1 同一条硬规则链，数字禁令与引用闭合不降门槛）；每条 `action_taken` 必须引用 `manuscript_v2.md` 且引用的名字必须在本 run 制品名集合里（编造引用 / 空谈不引用各点名）——「作者按编辑要求改了稿」由此成为**可判的结构事实**，不再只是应答信里的一句话 **→ 相级进度可见**（GOAL-20261101-103）：`phase.started` / `phase.completed` 两个 Domain Event 让「走到第几相」成为**一等事实**（此前只能从 `task.created` 序列推断，而产品读面与前端都只说 RUNNING）；`RunDetailDto.phases` 从 run **自己冻结的**协议正文反推相结构（四态闭集：未开始 / 进行中 / 已完成 / 失败）；**失败/停车/重排不发 completed** ⇒ 「相结束了」与「相成功了」结构性可分；前端十一相进度条按状态着色、点击展开本相制品 **→ 设计门禁四组合 + 十一相进基线**（GOAL-20261103-104）：`design-fidelity` 从单一 `dark/normal/zh` 扩到**四组合对角取样**（双主题 × 双密度 × 中英文，每轴各出现两次）；`run-timeline-phases` 让**填充态**进结构签名基线（11 个 `phase-node`，此前**零命中**）；**元素级**像素判据钉在 `phase-track` 上（`maxDiffPixels: 0` + `scale: css`）—— 整页截图把进度条录在**折叠线以下**，实测只改 `.succeeded` 边框色时结构签名与整页像素**都仍绿**（0.36% < 2%），元素级判据**判红**（563 px）⇒ 「像素门禁真在看」与「outline 判据不靠颜色」由同一条反证同时成立；两平台各 144 张基线 **→ 换站 + 四个免费模型真分工 + 静默停住四处收口**（GOAL-20261111-108）：控制面切到局域网免费站（23 模型 / 5 个 `x0.00` / 4 个支持 `tool_calls`，逐个实测）；写作组 `hy4free` / 评审 A `hy4-preview-f` / 评审 B `hy4flash-exp4` / 创新点作者 `hy3` ⇒ 写作组与评审组**交集为空**（独立性真成立）；装配面补上异常边界、`review_outcome` 的 resume 阻塞收口、五份会话合约声明瞬时重试。**注意：四个免费模型数学上不够三位评审全独立 ⇒ 用户拍板放宽「创新点评审与评审 A 互异」，保住了「创新点作者独立」；共用的目标由判据逐字可枚举**；**换站后真实读数首次取证（GOAL-20261119-115 建档，描述性）**：`dual_model_review_v1` 的 **24 次 run 全 FAILED、零 SUCCEEDED**，但**全部来自 2026-10-20 17:02–17:49 的单一 47 分钟窗口**，且**换站后一次都没重跑**（`hy4flash-exp4` 在全部 run 库出现 0 次）⇒ 该协议在**当前装配下从未被真实执行过**。24 次失败分四类：16 次 `REVIEW_SCORE … GTE 0.8`（评审收到**空产物**打 0.0，根因是已渲染 `str` 被二次渲染 ⇒ `UNDER REVIEW` 段静默丢弃，`retrieval_prompt.py:142-155` 已修但**从未在真实路径复验**）、7 次 `'MessageEvent' object has no attribute 'content'`（author 崩溃）、4 次 `retry budget exhausted`（`max_attempts: 1` + 空 `retryable_categories`）、5 次空 `outbox_events`（manifest 拒冻**不落事件** ⇒ 读面表现为"秒失败无原因"）。**「零成功」有一半是设计**：`panel_rejection()` 对任何「非通过」票即判失败，离线 e2e 断言 `FAILED` 才算绿。**n=1 个时间窗口，不判稳定率**。**换站后的真实读数（GOAL-20261119-115，2026-11-19）**：三次真实双评审 —— k1 `FAILED`（2/2 判负）· k2 `FAILED`（2/2 判负）· **k3 `SUCCEEDED`**（2/2 通过）；三次均 `voters=2`、`independent=True`、判词带 `reviewer_model` 可归因，耗时 120s / 107s / 88s。**如实登记两点**：① 该协议在**当前装配下已产出过 `SUCCEEDED`**，此前「零成功」的陈述只对旧装配成立；② 三次的同一合约组内两位评审**判词一致**（`dissent` 均为空）⇒ 在免费模型集上**未观测到分歧**。n=3 只证机制可用，不判稳定率与分歧率。 **→ 评审可判负并回边改稿**（GOAL-20261215-127 EC-02）：面板组末判负走`rejection_for` 命中 `review_rejected` 回边（先评完再判、判词逐字进重入提示词）；`audit_incomplete` / `review_unavailable` 有真生产者；旗舰 `review` 声明`on_result(review_rejected → plan, max_iterations 1)`；写/执行工具按相面扩到旗舰`plan` / `manuscript` / `submission`。 **→ 按相工具面兼容登记机械化**（GOAL-20261217-129 EC-02）：跨全部出厂协议断言会话面 ⊆ 本相 provider 集，三条被改判据逐条登记（文件 + 理由锚点 + 测试名），合成不兼容协议判红。| GOAL-20261004-029、GOAL-20261001-028、GOAL-20261018-084、GOAL-20261018-085、GOAL-20261018-086、GOAL-20261018-087、GOAL-20261020-091、GOAL-20261022-093、GOAL-20261027-098、GOAL-20261031-102、GOAL-20261101-103、GOAL-20261103-104、GOAL-20261103-105 **→ 真实手稿上的两个读数可读**（GOAL-20261104-106）：GOAL-105 交付的两件机制此前只在**mock 手稿**上取过证 —— 本轮在**真实模型写的手稿**上取证：① `manuscript.md` 脚注的三个引用读数**可解析**且与「从正文重算」的结果**逐项相等**（同一份字节、同一个函数，不是抄来的数字）；② `response_letter.md` 的每条 `**Action taken.**` 与**它自己那条**评审点（`### P<n>` 段的 `> …` 引用行）有实词重叠。**判的仍是「不是无关」**，不是「解决了那个问题」。、GOAL-20261111-108、GOAL-20261119-115、GOAL-20261215-127、GOAL-20261217-129、GOAL-20261218-130、GOAL-20261220-131 | **→ 评审者与作者分开**：`novelty` 相的作者角色从 `novelty_reviewer` 拆成新增的 `novelty_author`（agent `novelty_writer` / `deepseek-v4-pro-0813`）⇒ 角色 id、agent id、`(endpoint, model_name)` 三者都不同；判据**跨 28 份出厂协议**遍历「评审者不得评自己写的产物」（此前缺陷与 v2 无关，换协议同样能写出该形状）。**这属独立性，不是「评审者是否真的判得对」**。 **→ 改稿与评审点有可判连接**（GOAL-20261103-105）：每条 `action_taken` 必须与它回应的那条 `ReviewPoint.text` 共享至少一个实词（点表与提示词**同一个派生函数**）；**point 无实词 ⇒ 点名不可比较**（空真不算通过）。**判的是「不是无关」，不是「解决了那个问题」** **判词改写了下一轮的计划/立题**（现判到「上一轮的判词在下一轮的会话里可见、可归因、分歧不丢」；「模型据此**真的**改了立题或计划」仍无判据 —— 与 GOAL-082 EC-04 的未决取舍同源：模型对内容采纳不可判，子串判据会假绿） |
| 报告 | **人类可读研究报告经产品路径产出**：`report: {}` 声明 ⇒ 编排派发**报告汇编器**（不建会话）⇒ 读本 run 的持久事实（来源 / 指标 / 判词）⇒ `{run_id}:research_report.md` 落 canonical（四节 + 每数字逐字可溯源 + 内容寻址 + 内联 `text/markdown`）；两反证（摘检索 ⇒ 立题判拒；摘汇编器 ⇒ report 格点名拒绝）。**→ 叙述由模型撰写、数字仍在事实表**：报告切成**两块互不越界的面** —— 第 1…4 节由**模型**写（`NARRATIVE_KEYS` 四键），第 5 节**事实表**由**汇编器**写（每行带 `evidence_id` / `experiment_run_id` / 读面名来源列，值逐字来自 `ReportInputs`）；**模型写了任何 Unicode 十进制数位 ⇒ 点名拒绝**（`NarrativeError` 点名键与字符，**不静默抽掉** —— 静默改写会让「这段是谁说的」不可判）；模型任务书**只给类别计数与指标名**（标识符与数值都不发 ⇒ 它无从复述）；**谁写的可读**：接叙述者 ⇒ `Artifact.created_by = model:<endpoint>/<returned>` + 元数据 `narrative` 块（作者 / 返回名 / 叙述 `sha256`），未接 ⇒ **逐字节**回到既有确定性汇编（`created_by` 仍是 `system:report-assembler`，元数据键集不变）；反证：撤掉数字禁令 ⇒ 3 条判据判红。**→ 报告站在本 run 自己的问题之上**：六相链（question → retrieval → plan → experiment → review → report）在**一次 run** 内走完，报告第 1 节**逐字引用本 run 自己提出的问题**（读取面 `report_question.py` 只读 canonical / 零出网 / fail-closed；信封与直形态都认；无该制品 ⇒ 点名缺席不编造）；**谁写的**仍可读（`created_by` 与元数据 `narrative` 块）；**数字在哪**仍是第 5 节事实表逐行带来源列。 **→ 手稿层（IMRaD + 真参考文献）**：八相协议 `direction_to_manuscript_v1.yaml` 的 `manuscript` 相（**会话相** —— 合约不声明 `report:`，否则编译期会拒它的跨相 `inputs`）让模型写 Abstract + 六个 IMRaD 节（引用标记除外**不得出现任何数字**，写了点名拒绝）；汇编器在 report 相把正文 + **图表数据表**（每行带来源列，数字只在这里）+ **References**（Vancouver：作者/题名/刊名/年份/doi/PMID 逐字取自落盘的 tool-result 字节，**两种作者形态都认**，缺失点名不填占位符）装成 `manuscript.md`；`[n]` 与 References **双向闭合**（越界引用 / 从不被引用的条目各点名）；从**产品入口**产出（`TestClient(create_app(deps))`），关掉装配开关 ⇒ 报告**同一 run 字面逐字节**不变。 **→ 投稿决策 + 逐条应答（可判的流程面）**：八相 → **十相** —— 新增 `editorial` 相（`scientific_editor` 首次被协议激活）产出**四值闭集**的编辑决定（`accept` / `minor_revision` / `major_revision` / `reject`，越界值点名拒绝；非 `accept` 而 `required_changes` 为空 ⇒ 点名判红；与验收门 验收门那两个判词 **刻意分开**、取值不重叠），与 `revision` 相（作者**逐条**回应评审点：`P1…Pn` + 三档严重性 → `AuthorResponse` → `response_letter.md`，漏答 / 编造编号 / 重复应答三条各点名）。**引用编号随行给到模型**：提示词检索段每行以 `[n]` 开头，编号与 References **同源**（同一个 `numbered_records`）；不可引用的记录标 `[not citable]` 不占号。**手稿层 ≠ 报告层**：报告是四节中文的**确定性汇编**（`created_by=system:report-assembler`），手稿是「模型正文 + 汇编器数字/参考文献」的混合面（`created_by=model_assisted:<agent>`）。 **→ 叙述质量弱口径成立（引用不是无关、节非空洞）**：`deliverable/manuscript_quality.py` 三条确定性判据（引用—主张**相关**、摘要与结论不逐字重复、节词数 ≥ 8）挂**装配面** `assemble_manuscript`（走产品路径的手稿必经）；射程**明文自带** —— `NOT_JUDGED` 逐条声明「引用是否**支持**那句话、论证是否成立、方法学是否合适、引用是否充分、文风」**都不判**；判据 `tests/application/test_manuscript_quality.py`（21 条，含两条真文件按压：摘掉装配调用 ⇒ 1 红、把引用判据改恒真 ⇒ 3 红，均 `sha256` 逐字节复原）。**这是弱口径，不是强口径**。 **→ 引用充分性有结构读数**（GOAL-20261103-105）：`deliverable/citation_sufficiency.py` 三个确定性纯读数（每句引用数 / 每条被引条目被引次数 / 单支撑节），**阈值全部留 `None`**（仓内零真实语料 ⇒ 取值是编造），读数写进 `manuscript.md` 的脚注；**充分性仍未判** —— `NOT_JUDGED` 第 4 项逐字保留 **→ 投稿包五件制品 + 期刊闭集**：`submission` 会话相（十一相）产出信正文与结构化冲突声明，报告相装配 `cover_letter.md`（信正文逐字引用）/ `author_contributions.md`（CRediT 27 角色闭集映射，列出的术语 ⊆ 本 run 分派）/ `conflicts_of_interest.md`（`has_conflict` 布尔字段 + 陈述，判据按字段读）/ `data_availability.md`（digest 与本 run 制品对齐、读面字节可重算）/ `supplementary.md`（实验与工具结果索引）；期刊选择闭集 `examples/config/journals.yaml`（声明面：无影响因子无排名，判据钉住）+ `editorial_decision` 的 `target_journal` / `selection_rationale` 两字段（同进同出、越闭集/空依据各点名、与合约 purpose 镜像判漂移）. **→ 引用充分性有跨 run 分布读数**（GOAL-20261107-107）：`citation_distribution.py` 三个确定性纯函数（`collect_readings` / `summarize` / `calibration_gate`）把「有语料就能标定」做成一条命令；三个阈值**仍保持 `None`**（n=1 < 3）。 **→ 外部评审面板可判且可归因**（GOAL-20261107-107）：`manuscript_panel.py` 把 §7 判定「只能人评」的第 1/2/3 项交给独立模型，判词落 `ReviewFinding` 且 `reviewer_model` 可归因；**advisory，不产生 `Decision`**；`NOT_JUDGED` 五项逐字不动 | GOAL-20261008-035、GOAL-20261014-077、GOAL-20261022-094、GOAL-20261024-096、GOAL-20261028-099、GOAL-20261029-100、GOAL-20261030-101、GOAL-20261031-102、GOAL-20261103-105 **→ 十一相链在真实模型与真实中转站下成立**（GOAL-20261104-106）：八相 → 十一相的整条链（question → retrieval → novelty → plan → experiment → review → manuscript → editorial → revision → submission → report）此前**真实 run 合计 0 次** —— 它只被 mock 中转站 e2e 验证过（那条判据自己的 docstring 就写着「真实模型条件下由后续 live 判据承担」），而「产品入口跑通全链」那条 live 判据跑的是 `direction_to_report_v2`（七相）、**不是**十一相。本轮补上那条缺的判据（产品组合根 `assemble()`、**一律不补缝**、读数先写盘再断言）并把链**真的跑完一次**：十一件产物全部落 canonical、从读面取回字节、十一相各相 `SUCCEEDED` 且各自带着自己的产物。、GOAL-20261107-107、GOAL-20261111-111、GOAL-20261125-117、GOAL-20261120-116、GOAL-20261222-132 | **叙述质量与事实一致性可判** **→ 面板判词本身可被反驳**（GOAL-20261111-111）：`REFUTED` 的 `rationale` 必须**落在正文的字节上**（`S<n>` 在句数范围内 / 引用真实子串），指不到就**降级** `AMBIGUOUS` 并点名缺什么（`panel_grounding.py`；两种「不成立」——空 rationale 与指不到——点名分开）。**射程仍不充分**：核验通过只说明「某个模型认为 X 句有问题，且那句话确实在正文里」，**不是**「论证成立」；`NOT_JUDGED` 五项与判定表**一字未动**、阈值仍全 `None` — 旧 bar 的「这段写得好不好 / 与事实是否一致仍无判据」**继续成立** **→ 引用闭合已按「只列被引用条目」落地**（GOAL-20261222-132 EC-01）：`## References` 只渲染正文实际引用条目并**保留原编号**，未引用记录写入手稿脚注 uncited reading（不再判负），越界与 `< 1`（含 `[0]`）仍点名拒绝；手稿质量失败归 `VALIDATION_FAILURE` + `document` 归因；`weakest_link` 占位词不再生成评审点；arXiv 标识/作者/年份/期刊元数据进参考文献 |
| 迭代 | **推进不再需要人工触发**：`ScheduleJob` 新增 `program_advance`（受控词表 + 内置定义 + `JOB_PURPOSE`），周期作业调用**与 `POST /programs/{id}/advance` 同一条装配链**（同一个 `advance_program` 调用点与同一组 resolver，不建第二套）⇒ 第 N 轮终态后**无需人工**进入第 N+1 轮；声明了闸门则停在闸门且理由可读（三种既有闸门语义一字未动）；无 program store ⇒ `executor_attached=False`（不假装有执行体）。此前一级（前序知识经有界摘录回立题会话、与读面逐条逐字可核对）逐条保留 **→ 战役级迭代：下一轮的问题由上一轮的报告读出来**（不再靠人记）：`tools/next_round_charter.py` （+ `tools/charter_parse.py`）是**确定性读取器**（零出网 / 零模型 / 零时钟），输入是**已收口** GOAL + 其 RECHECK + 宪章，产出下一个 GOAL 的 charter 骨架——残余 `W-NN` **逐条原文**、阶梯里收录本 GOAL 的域的「下一级」、CI 台账的逐行机械读数；**六类不合格输入**（未终态 / 缺复检 / 复检不属本 GOAL / 复检不通过 / 阶梯未收录 / `W` 编号断号）逐条 `REFUSED` + `exit 2` + **不写盘**，判断面（objective / EC）显式留空。序 60 用它的产出**真的**写了一轮，并把它读出的七条残余 **7/7** 逐条处置（`W-6` / `W-7` 有实际动作）。**产品内那一面仍未动** **→ 记忆的最后一米**（GOAL-20261114-113）：真实 run 的产出**真的写进 PROJECT 档**——组合根把 `MemoryGateDeps` 接进运行链（此前缺四行装配 ⇒ 200 个 run 库 `m12_memory` 全 0），写入由**合约声明**授权（`memory_export`，缺省 `None` ⇒ 不晋升；`gate.py` 的 curator 门逐字未动——声明是授权来源不是绕过）；**同一项目下一轮**经 `prior_knowledge` 读到刚落库的记忆（渲染行逐字带 `memory_id` 与来源）。判的是「写 + 读都在产品路径上」，**不判**「模型因此改变了立题」（那仍是 GOAL-082 EC-04 的未决取舍）： **→ 一次 run 内的相级回边（L2）**（GOAL-20261129-118）：协议相可声明 `on_result`（闭集 `when` = `gate_rejected` / `audit_incomplete` / `review_unavailable`，相级 `max_iterations >= 1`）；**编译期**算 `worst_case_phases = baseline × Π(1+max_iterations)` 并拒绝五类结构（未知目标 / 非上游 / 缺或非正 `max_iterations` / 最坏相数超 64 / 与装配面 `RoundLoop` 同 run）⇒ 回边**有界**是结构事实；**执行面**判负相回跳上游相，重入后缀用**新任务身份**（新 id + `@{N}` 幂等键），判词**逐字**进重入提示词（有界 8000 字符），并落 `iteration_audit`（判词 + 两版制品差异 + 依据 + 前版快照，判「改动可复核」）；**读面**：`phase.started/completed` 带 `iteration`，`RunDetailDto.loop_budget` 把 L1/L2/L3 的 limit/consumed/source/stop_reason **聚合成一本账**（零新 `ResourceType`、零端口变更、零计数器类）。**真实读数**：`direction_to_manuscript_v1` 在 `retmax=20` 上 `report` 首判负（`reference [13..19] is never cited`）⇒ 回边 ⇒ 第二版双闭合 ⇒ `SUCCEEDED`（审计 `gate_rejected` + 逐字判词）；反向去掉 `on_result` ⇒ 首判负即 `FAILED`（无审计）。同源 15 次（分母固定 15）**4/15 = 0.266667**；失败 11 次 = `report` 10（8 引用闭合 + 1 引用不相关 + 1 重问耗尽）+ `manuscript` 1（重问耗尽）；**不预设提升**（与 GOAL-117 `retmax=3` 的 14/15 不是同一配置）。判的是「拿判词改一次再评」这一可判事实，**不判**改动质量、不宣称更聪明： **→ 读数可信**（GOAL-20261130-119）：台账零绿行不再「全绿」；`verdict_id` 可解析到 `phase_rejection` 记录；提示词与参考表同窗口（首跑见全部 19 条）；改稿判词点名 `revised manuscript` 且引用孤儿可由落盘制品重算；`max_iterations` 2 vs 3 同 tier 15+15 = **7/15 vs 14/15**（n=15/臂，不宣称稳定率） **→ 停条件与回环运行期生效 + 异步入口**（GOAL-20261215-127 EC-03/04/09/10/11）：`StopConditions` 在重入前被消费（`max_iterations` 耗尽 / 预算触顶 ⇒ 点名拒重入）；配置面声明的 `RoundLoop` 进两组合根（`run.completed.rounds` 可读）；`POST /projects/{id}/runs` 支持 `async: true`（READY 立即返回、守护线程原子认领、可取消、不双跑）；暂停 / 取消在一个轮询周期内打断在途 `code.execute` 容器并撤销租约；主目标瞬时失败按声明候选回退一次且审计可读（会话中途不切模型）。 **→ 并发加固与多级回退**（GOAL-20261217-128 EC-04/05/07）：两见证入口取跨进程门锁（第二窗口点名拒绝、陈旧锁接管）；LLM 回退按声明候选顺序逐个尝试一次、每候选一条审计、全败点名（会话中途不切模型）；异步队列 `RunQueueDispatcher(workers>=2)` 并行认领/派发（认领原子性不变、READY 可取消、`workers=1` 旧语义不变）。 **→ 回路界收紧与执行池**（GOAL-20261217-129 EC-01/EC-05）：最坏相数改为 goto 感知上界（旗舰 48）并加精确 DP 交叉读数（上界 48 / 精确 32，差额登记）；异步队列认领与执行解耦（有界执行池、排队期重读 canonical、`GET /run-queue` 读面）。|GOAL-20261008-034、GOAL-20261008-040、GOAL-20261018-082、GOAL-20261019-089、GOAL-20261021-092、GOAL-20261114-113、GOAL-20261129-118 GOAL-20261130-119、GOAL-20261202-123（记账自指的两处根因：sha 自指 → 两段式与禁 amend 写进散文 + 收口顺序前移；见证覆盖整个 `.cursor/` → 两层见证，记录面另立见证）、GOAL-20261214-124（孤儿见证标记：只判文件在场 ⇒ 7 条判据永久跳过；改按 pid 存活 + 陈旧点名；两枚见证重封到覆盖当前树；零价集合按实查刷新）、GOAL-20261214-125（前端调用点与页面身份两层判据 + 自托管交付与出网/workspace 两处阻断）、GOAL-20261215-126（旗舰写/执行会话面、成本与警告、digest 边缘、暂停真跑、重入断点、出网白名单、点击导航与自托管收尾）、GOAL-20261215-127、GOAL-20261217-128、GOAL-20261217-129、GOAL-20261218-130、GOAL-20261220-131 | **迭代改变下一轮问题**（**战役级**已成立：每轮的 charter 由上一轮的残余 + 阶梯的下一级**读**出来，且读取器带九条拒绝臂与逐字节确定性；**产品内**仍无判据：「模型据上一轮结论提出**新问题**」被 GOAL-082 EC-04 的未决取舍卡住 —— 模型只做不可判的内容采纳，改判会假绿） |

**如实登记：序 35…44 这十个 GOAL 的能力域列全为 `—`（非科研）** —— 它们是「查询参数纪律」
（未知 / 未声明 / 写面 / 重复 / 空值 / 长度界）这条弧，属 **API 卫生**，与科研能力**无直接关系**。
这段漂移是本表存在的理由：程序表一直在前进，阶梯**十轮没动**。

**祖父条款**：为守「状态不落宪章」，已有行的 `依据 GOAL` 可以**不**回填（它们收口时本表还不存在）；
但**新收口的 GOAL 必须**被某个域收录（判据强制）。故：序 35…43 不回填，序 44 起按新规则记账。

## 程序表

（只保留当前有效的行。被替换的行原样移入下方「修订记录」，**不删除**。）

| 序 | GOAL id | 轴 | 一句话目标 | 依赖 | 能力域 |
| --- | --- | --- | --- | --- | --- |
| 1 | GOAL-20261008-033 | 连续性 | 死信恢复的产品入口 + 与 run 续跑的自动协同 + 续跑覆盖矩阵机械化 | 无 | 迭代 |
| 2 | GOAL-20261008-034 | 深度 | 多轮研究循环（至少三轮）+ 声明的收敛与停止判据 | 序 1 | 迭代 |
| 3 | GOAL-20261008-035 | 质量 | 研究质量三类可判定（来源支持 / 可复现 / 覆盖充分）与评审联动 | 序 2 | 复检 |
| 4 | GOAL-20261008-036 | 广度 | 按研究循环实际需要逐条扩容承接面 | 序 2、3 | 复检 |
| 40 | GOAL-20261013-072 | 质量 | **未声明查询参数的路由也不再静默吞掉查询参数**：序 37/38做了「已声明」读面（签名导出 + 9→10 条）、序 39 做了写面 —— 而**实测**：全仓 **58 条 GET****未声明**任何查询参数，其中收到查询串时**照样 200**（`/projects?definitely_unknown=1` ⇒ 200；`/health?zz=1` ⇒ 200）⇒ 调用方**以为设了筛选**而拿到全量。本轮把这三族**最后一面**接通：「未声明参数」的读面收到查询参数 ⇒ **422 + 逐个点名**（且明写「该路由不接受任何查询参数」），**缺省形态逐字不变**；`None`（非读面）与空集（读面但无参数）的**语义区分**正是现守卫已有的缝 | 序 39（已收口） | — |
| 41 | GOAL-20261013-073 | 质量 | **写面路由也不再静默吞掉查询参数**：序 40 接通了「未声明**读面**」，并把「**非读面**（POST/PUT/PATCH/DELETE）的查询参数检查」明确登记为**另一族** ——而**实测**：写面带查询参数**照样成功**（`POST /projects?definitely_unknown=1` ⇒ **201**、`PATCH /projects/{id}?zz=1` ⇒ **200**）⇒ 调用方**以为带了控制参数**。本轮把这一族接通：**非读面**路由收到查询参数 ⇒ **422 + 逐个点名 + 明写该路由不接受查询参数**，**缺省形态逐字不变**（不带查询串的写请求一字不动）；「静默吞掉」族就此**五面全收口** | 序 40（已收口） | — |
| 42 | GOAL-20261013-074 | 质量 | **标量声明的查询参数重复出现也不再被静默折叠**：序 37/40/41把「未知/未声明查询参数」三面接通，而**实测**：**同名参数重复出现**时框架**静默取末值**（`?limit=1&limit=2` ⇒ **200**、`?endpoint_id=a&endpoint_id=b` ⇒ **200**，无任何披露）——调用方**以为两个值都生效**。**射程必须按声明类型分**（**实测**：`/evaluations/trend` 的 `expected_digests` 声明为 `list[str]`、web 客户端**合法地**重复发它 ⇒ 判据只覆盖**标量声明**的参数）；标量重复 ⇒ **422 + 点名该参数**（并明写「该参数只接受一个值」），**单值形态逐字不变** | 序 41（已收口） | — |
| 43 | GOAL-20261014-075 | 质量 | **声明参数的「空值」形态不再被静默当成筛选值**：序 37/40/41/42把「未知 / 未声明 / 写面 / 重复」四面接通，而**实测**：**已声明参数给空值**时各路由**不一致** ——`?scope=` / `?proposed_by=`（记忆读面）⇒ **200 且筛成 0 条**（调用方以为「没有匹配」），`?state=`（实验计划）⇒ 200，而 `?at=`（validity）⇒ 422（Invalid Timestamp）、`?kind=`（library）⇒ 422⇒ 同一形态**一半静默一半报错**。本轮统一为**422 + 点名该参数 + 明写「不接受空值」**，**缺省（不传）形态逐字不变** | 序 42（已收口） | — |
| 44 | GOAL-20261014-076 | 质量 | **已声明查询参数的「无长度界」不再静默接受超长值**：序 37/40/41/42/43把「未知 / 未声明 / 写面 / 重复 / 空值」五面接通，而**实测**：**已声明**的 **str 型**查询参数**10 / 16 条没有长度界**（`?endpoint_id=<5000 字符>` ⇒ **200**、`?state=<5000 字符>` ⇒ 200），而**有界**的 2 条（`date_from` / `date_to`，`max_length=10`）与**写面**（`name` 201 字符 ⇒ 422）都拒 —— 同一形态**读面不设界、写面设界**。本轮给那 10 条补**显式长度界**（**在路由签名里声明** ⇒ 框架校验面自动生效，与 `date_from` 同形），**缺省与合法值逐字不变** | 序 43（已收口） | —（暂停） |
| 45 | GOAL-20261014-077 | 质量 | **端到端研究 + 人类可读研究报告**：把「一次完整研究」跑出来并**留下可读的报告**——问题由**检索产出派生**、真检索取真标识、真容器实验出真指标、评审真判负、report phase **汇编**出 `research_report.md`（四节 + 每数字可溯源）；这正是阶梯「报告域 L0 → L1」与「检索域：活检索结果进上下文」的第一步 | 序 44（**暂停**） | 报告 |
| 46 | GOAL-20261014-078 | 深度+质量 | **活检索的结果进模型上下文**（阶梯「检索」域的`下一级是什么`）：该槽位 `ContextSnapshot`（`selected_refs` / `retrieval_digest`）在域层已声明，而**建档实测**：全仓**零构造点**（`rg "ContextSnapshot("` 只命中定义处与 Port 注解）、`context_snapshot=` 在 `packages/`·`services/` **零命中** ⇒ 会话上下文里**没有任何检索内容**，模型看不见上游取回的文献（GOAL-077 只把它做进了**报告**） | 序 45（已收口） | 检索 |
| 47 | GOAL-20261015-079 | 深度+质量 | **实验由计划派生 + 多臂/对照**（阶梯「实验」域的`下一级是什么`）：**建档实测** —— 实验脚本参数是**模块常量**（`SEED` / `N_ITEMS` / `N_DUPLICATE_PAIRS`）、`ExperimentPlan` **无参数位**、域层对 `arm` / `control_group` **零命中**（臂概念不存在）；而**缝已在**（`ExperimentExecutionRequest.environment` 真的进容器且已记 digest，今天只塞了 run id）⇒ 缺的是「参数由声明给出」+「多个臂」这两件可判定的事 | 序 46（已收口） | 实验 |
| 48 | GOAL-20261015-080 | 深度+质量 | **实验设计由计划派生**（阶梯「计划」域与「实验」域的**同一个下一格**：两行逐字都指向「设计由计划/立题派生」）：**建档实测** —— `experiment` phase **没有 `inputs:` 声明**（计划产物从未被声明为实验的输入）、全仓 `research_plan` 在 `packages/`·`services/` **零命中**（产品代码里没有消费者）、臂与参数由**装配常量**给出（live 就是 `_LIVE_ARMS` ⇒ 设计是测试作者写的）、`ExperimentPlan` 字段读出**仍无参数位**；而**缝已全在**（`phase.inputs` → `declared_input_artifacts` → 结果注册面 + GOAL-079 的参数白名单/臂面）⇒ 缺的只是「设计从计划产物的**内容**里读出来」这件可判定的事 | 序 47（已收口） | 计划 |
| 52 | GOAL-20261018-084 | 质量 | **评审独立于生产者**（阶梯「复检」域的 `下一级`）：判定面按**解析后的执行目标** `(endpoint, model_name)`（含 profile 的每一个 fallback）比较，而不是按 model id；解析失败逐条点名；出厂目录里评审者绑 `glm-5.3` / `kimi-k2.6`、生产者绑 `deepseek-v4-flash-vision` ⇒ 不相交；把评审者指回生产者的模型 ⇒ 判红并点名相交目标 | 序 51（已收口） | 复检 |
| 53 | GOAL-20261018-085 | 质量 | **评审判词点名它的模型，且多评审真的聚合成一条建议性结论**（阶梯「复检」域的 `下一级`：「评审真的用不同模型判出负」）：**建档实测** —— `evidence.ReviewFinding` **没有** `model_identity`（SQLite 表 `review_findings` 亦无该列），`reviewed_by` 逐字是 `gate:<agent id>`（agent 名 ≠ 模型）；`run_panel` / `LlmReviewer` / `ReviewAssignment` 在产品代码**零构造点** ⇒ 多评审互不相干；而 `eval_result.ReviewerFinding` 早有 `model_identity`（另一条链）⇒ 同一概念一有一无。本轮让判词**可归因到解析后的 `(endpoint, model_name)`**、多票**确定性聚合**（平票/全失败分开点名、advisory 不夺真相权）、**独立性可判**（与 `check_heterogeneity` 同源） | 序 52（已收口） | 复检 |
| 54 | GOAL-20261018-086 | 质量 | **同一批评审者真的判同一件东西**（阶梯「复检」域的 `下一级` 「评审真的用不同模型判出负」的**前提**）：评审小组按**被评对象**（phase × 合约）聚合，而不是按 `task_id` —— 运行链给同一 phase 的**每个**评审 agent 各生成一个任务，而判词 id 又是 `finding:{task_id}:gate` ⇒ 按 task 分组时每个任务至多一条判词，多评审阶段的小组**永远不存在**（实测 `count: 2, panels: 0`）；`phase_id` 落库且射程（`PHASE` / `TASK`）在读面上明写 | 序 53（已收口） | 复检 |
| 55 | GOAL-20261018-087 | 质量 | **一个评审者判负不取消同批评审**（阶梯「复检」域 `下一级` 的**第二个前提**）：`_run_group_task` 见到失败即返回 ⇒ 第一位判负的评审者把 run 打死、第二位连跑都不跑（实测 `state: FAILED, records: 1, panels: []`）。本轮新增**并列**声明键 `review_panel: COMPLETE_THEN_JUDGE` ⇒ 先让同批全体评完并落库、组末再判负（**终态仍是 `FAILED`**，只改时机与可见性）；未声明 ⇒ 逐字回到 fail-fast。连带修掉 `dissent` 在**平票时为空**的盲区（分歧最大的时刻读不到分歧） | 序 54（已收口） | 复检 |
| 56 | GOAL-20261018-088 | 质量 | **实验设计由系统真的取回了什么派生**（阶梯「实验」域 的 `下一级`）：`design_source` 原只有 `plan` 一个取值（计划是**模型正文** ⇒ 「由检索派生」实为「由计划作者派生」）。本轮新增**第二个来源** `retrieval` —— 臂与参数从本 run 的 `TrustLabel.RETRIEVED` 证据（与覆盖门同一判据）里读出；**性质不可伪造**（非 `RETRIEVED` 同内容不算）、**run 作用域**、**来源唯一**（与显式 `arms` 互斥）、读不到/多份/越界**逐条点名** | 序 55（已收口） | 实验 |
| 57 | GOAL-20261019-089 | 深度+质量 | **方向驱动问题、问题驱动检索、检索结果驱动下一轮**（北极星三断点）：① **方向没有载体** —— `ProjectDefinition` 只有 `id` / `name` / `status`；② **选题不由系统产生** —— 检索词来自操作者预填的 `real-research-brief-v1.json` 的 `retrieval.query`，而执行期 run-chain 只读**本地**声明输入（`_input_material` 不扫跨相输入）⇒ 上游 phase 的产出**根本不进**参数材料；③ **迭代不自动** —— `ScheduleJob` 词表五项里没有 program 推进作业，`advance_program` 只由 `POST /programs/{id}/advance` 手动调用。本轮让方向进 canonical（新可选字段 + 两端点 + 三处同步）、让上游会话产出成为下游 run-chain 的 query 来源（改产出 ⇒ 换检索词；摘上游 ⇒ 编译期点名）、让推进由周期作业**自动**调用（与手动端点同一条链），并在新中转站 + 真实 runtime 上真跑一次。 | 序 56（已收口） | 检索 |
| 58 | GOAL-20261020-090 | 质量 | **覆盖门的性质维可被一条与被测能力无关的跨相边喂饱**（GOAL-089 `W-6` 实测）：`producer_trust_label` 只看「产出方声明了 `run_chain` + 能力面落在带 `network_domains` 的 provider 上」，**不问产出方本次是否真的执行过任何调用** ⇒ 一个只为把 provider 排除出**会话工具面**而声明 `run_chain` 的会话格（其产出是**模型写的字**）被推成 `RETRIEVED`，于是下游检索格的 `minimum_retrieved_sources` 可被**单独满足**、检索一次都没发生也能过门。本轮给 `EVIDENCE_COVERAGE` 加**第三个正交维度** `minimum_tool_evidences`（只数**带 `tool_refs`** 的证据 ⇒ 问的是**调用事实**，不能被声明事实间接满足），出厂检索格声明它并升版 `1.1.0`。**同源的第二件**：GOAL-089 收口为「m0 证据与它覆盖的树可脱节」多跑了三次全量 m0（约 48 分钟）⇒ 顺序纪律此前**只靠人记住**；本轮 `tools/run_m0_with_witness.py` 把「门跑的是哪棵树」写成**树内见证**（HEAD + 受判面脏文件 + 各自 `sha256`），判据重算当前树指纹比对 ⇒ 三态语义（没跑过 / 指纹不等 / 覆盖成立）**分得开**。两处同源：都是「把声明事实当成调用事实」。**残余如实登记**：A 方案（改 `TrustLabel`）未做，需用户拍板 —— 本轮的工具维只挡住声明了它的合约，**不是**通用修复 | 序 57 | 证据 |
| 59 | GOAL-20261020-091 | 质量 | **两个不同的评审模型对同一产物各判一次，判出不同 verdict 且可归因**（阶梯「复检」域的 `下一级`）：**建档实测** —— ① 真实会话交付物是**信封**（正文在 `content` 里），而 `declared_review_score` 从**顶层**按点分路径取值 ⇒ 信封形态下恒 `None` ⇒ 恒 `review score unknown` ⇒ **两个模型无论判什么都只得到一个「不知道」**；② 上游产物只以证据身份落库、不进评审者的提示词 ⇒ 两位评的**不是同一件东西**；③ 多评审聚合面（可归因 / 同 phase 成组 / 一位判负不取消同批）已就位但**零真分歧**。本轮补 ①② 两处结构缝隙 + 新协议 `dual_model_review_v1` + 成对判据（不同目标 / 构造分歧 `dissent` 非空 / 同模型判红 / 单评审不聚合）+ 一次真跑；同判则如实登记同质化 | 序 55（已收口） | 复检 |
| 60 | GOAL-20261021-092 | 深度+质量 | **把「上一轮输出 → 下一轮 charter」从人工变成机器**（阶梯「迭代」域的**战役级**那一面）：**建档实测** —— ① `evidence/` 下**没有任何**「下一轮输入」类制品，衔接靠驱动方读 GOAL 报告后手写提示词，漏一条残余**无任何东西会发现**（判据只覆盖「记录写了什么」，不覆盖「下一轮读到了什么」）；② `W-NN` 编号只是**弱约定**（GOAL-090 只用 `W-6` 一条、GOAL-091 用 `W-1…W-7`）⇒「删了一条」与「本来就少」不可区分；③ 阶梯的「下一级」**没有消费者**（判据只判它自洽）。本轮交付**确定性读取器**（零出网 / 零模型 / 零时钟）：已收口 GOAL + 其 RECHECK + 宪章 → 下一个 GOAL 的 charter 骨架（残余逐条原文 / 收录本 GOAL 的域的「下一级」/ CI 台账读数），**六类不合格输入点名拒绝且不写盘**（未终态 / 缺复检 / 复检不属本 GOAL / 复检不通过 / 阶梯未收录 / 编号断号），判断面显式留空；五条提示词判据各带反证臂（删一条少一条 / 改正文跟着变 / 非终态点名拒绝 / 缺复检点名失败 / 同输入逐字节相同）。**再用它的产出真的写一轮**：上一轮七条残余 **7/7** 逐条处置（`W-6` 先 add 再跑门、`W-7` 新脚本同轮登记 —— 两条都有实际动作） | 序 59（已收口） | 迭代 |
| 51 | GOAL-20261018-083 | 质量 | **记忆的内容级冲突检测**（阶梯「证据」域的 `下一级`：「现只校验声明的完整性，声明本身写的是对是错无人判」）：**建档实测** —— `detect_content_conflict` / `conflicts_with` / `content_conflict` 三词**全仓零命中**；读面的 `CONFLICTED` 处置**只来自声明**（`contradictions` 列表，由提案方写），门链的 `contradiction` 阶段只查**引用完整性**（被引 id 存在 + 不得自指）⇒ 两条记忆**说法真的相反**时，若没人声明，读面报 `USE`（照用） | 序 50（已收口） | 证据 |
| 50 | GOAL-20261018-082 | 深度+质量 | **前序知识改变下一轮立题**（阶梯「检索」/「计划」/「迭代」**三域的共同下一格**）：**建档实测** —— ① `examples/protocols/*.yaml` **23 份** + `examples/contracts/task_contracts.yaml` 里 `required_capabilities` 出现 `memory.read` 的 **0 份**（能力已放行、有实现、有测试，但**没有协议消费它**）；② 记忆写入缺省 `MemoryTier.RUN`（`memory_promotion`）⇒ 运行链写入的记忆**下一轮读不到**；③ 提示词装配面（`session_resolution` / `session_carry` / `retrieval_context`）对 `memory` 的提及为 **0 / 0 / 1（仅类型）** ⇒ 即便在库也没有消费者；④ `cross_run_knowledge_v1` 自陈「本协议**不**声称读到的结论改变了后续 run 的科学结论」⇒ 已判到的是「读到了」，**不是**「立题因它而不同」 | 序 49（已收口） | 迭代 |
| 49 | GOAL-20261016-081 | 深度+质量 | **检索内容进提示词**（阶梯「检索」/「计划」/「实验」**三域的共同下一格**）：**建档实测** —— ① 真实 run 上模型**自陈**没收到检索记录（「I have no source list, abstracts, or retrieved records in my context … doing so would require inventing a citation, which I won't do」）；② 会话的**唯一**出站消息是 `send_message(contract.purpose)`（`session_builder.py:83`）；③ `context_snapshot` **在** spec 上且被带进 fork，但**没有渲染进提示词的消费者** ⇒ 缺口是「上下文有没有进模型的眼睛」 | 序 48（已收口） | 检索 |
| 5 | GOAL-20261008-037 | 深度+质量 | 研究程序级编排：多轮 run 的**结论驱动**推进 + **跨 run 知识累积**（承接面仅为此扩容） | 序 1…4 | 计划 |
| 6 | GOAL-20261008-038 | 质量 | 跨轮消费**成为可判定**：交付物声明它消费了什么 + 编排层求值（`CUSTOM_EVALUATOR` 从「恒判负」到真求值） | 序 5 | 复检 |
| 7 | GOAL-20261008-039 | 质量 | 记忆的**适用范围与时效成为可判定**：`scope` 落库 + 声明式有效期 + 到期/待复核是**可观测事实**（`review_after` / `expires_at` 从「恒为 None」到真参与判定） | 序 5、6 | 证据 |
| 8 | GOAL-20261008-040 | 深度 | 程序推进的**停止理由可区分**：失败轮 / 无结论轮 / 结论判停**不混用同一种类**（「没有结论」不得被读成「结论说停」），且失败轮可按声明重试 | 序 5、7 | 迭代 |
| 9 | GOAL-20261009-041 | 连续性 | 重试的**有界性成为可判定事实**：「已认领但未落库」的崩溃窗口在**失败重试**面上必须去重，否则声明的 `max_attempts_per_index` **不成立** | 序 8 | 迭代 |
| 10 | GOAL-20261009-042 | 质量 | 记忆的**被消费**成为可判定：本轮让时效**可读**（序 7），但**没有任何读路径消费它** —— `memory.read` 能力未声明、研究循环（运行链）零引用、`validity_at` 只到 REST 读面 ⇒ 到期/待复核**不改变任何后续行为** | 序 7、9 | 证据 |
| 11 | GOAL-20261010-043 | 质量 | 收口复检资产**自身**可信：三处验证器**声明自己的断言集却加载 037 的那份**⇒ 自有断言**从未运行**（实测：goal040 的 73 条判词里自有断言名 **0** 命中）；且 GOAL-040 的断言集**今天直接崩溃**（`ValueError: substring not found` —— 它按文本匹配一个已被 GOAL-041 正当改签名的调用）⇒ 复检资产必须**可执行、可自证、不随被引代码演进静默失效** | 序 10 | 复检 |
| 12 | GOAL-20261010-044 | 连续性 | **程序推进的「等人」可区分**：run 面已有「等审批」/「暂停」两个非终态，而**程序面**把「这一轮还在跑」与「这一轮停在人工闸门等人拍板」**读成同一个 `WAIT`** （实测：`_evaluate` 只按 `is_terminal` 分派，理由串 `state=<s>`）⇒ 恢复路径无法分辨「等机器」与「等人」 | 序 8、11 | 迭代 |
| 13 | GOAL-20261010-045 | 质量 | **记忆的「冲突」与「生效起点」成为可判定**：`MemoryRecord` 上两个字段**没有任何写者** —— 实测 (a) `MemoryWriteProposal` **无** `contradictions` / `valid_from` 字段（提案无法声明）；(b) SQLite `commit` 从提案构记录时**只带 `supersedes`**，`contradictions` 被**静默丢弃**；(c) PG `commit` 把 `contradictions` **硬编码成 `[]`** （源码注释自陈 `empty at commit`）⇒ 冲突永远读不出来、生效起点永远是 NULL | 序 10、12 | 证据 |
| 14 | GOAL-20261010-046 | 连续性 | **程序级人工闸门可声明**：程序**只能认得**别人留下的等待（序 12），**自己无法声明**「到第 N 轮停下等人」—— 实测 (a) 程序域实体 `ResearchProgram` **无**任何闸门声明位（只有 `max_runs` / `continue_rule` / `max_attempts_per_index`）；(b) 程序面三文件（`program.py` / `program_runner.py` / `program_waiting.py`）对 `human_gate` **零命中**；(c) 而 **phase/run 面已有完整实现可复用**（`human_gates.pending_human_gates` = 声明的 `HUMAN_GATE` phase **减**已裁决审批；`phase_pause.pause_for_human_gate` 注册审批 + 发事件 + 落 `WAITING_FOR_APPROVAL`）⇒ 缺的只是**程序面的声明与推进语义** | 序 12 | 计划 |
| 15 | GOAL-20261010-047 | 连续性 | **声明的程序级人工闸门能被人接回**：序 14 让程序**可声明**「到第 N 轮停下等人」，但**实测**那条闸门只**停得住**、**接不回** —— ① 程序面三文件对 `register(` **零命中**（判定面只调 `list_for_run`，**只读**）；② 全仓产品码里唯一注册审批的地方是 **phase 面**的 `phase_pause.pause_for_human_gate`（`phase_runner` 在**phase 边界**调它，`risk="HUMAN_GATE"`）；③ `POST /approvals/{id}/decide` 要求 **run 处于 `WAITING_FOR_APPROVAL`**，而程序推进只在**决策里**点名该状态、**没有**改任何 run 状态 ⇒ **实跑取证**：声明 `human_gate_at_index=1` 的程序在第 1 轮跑完后推进落 `WAIT_FOR_APPROVAL`，而 `GET /runs/{id}/approvals` 返回 **`[]`**、`GET /approvals` 返回 **0** 条⇒ **产品面上没有任何东西能满足这条闸门**，程序**永远停在那一轮**（实测 `run_count` 恒 1）| 序 14 | 计划 |
| 16 | GOAL-20261010-048 | 深度 | **程序级人工闸门可以是条件式的**：序 14 加了声明位、序 15 让它接得回，但那条声明**只有一个维度**（`human_gate_at_index` 的类型是 `int` 或 `None` = **一个固定序号**，实测字段类型逐字如此）—— 既不能在**多个轮次**各设一个闸门，也不能声明「**当落库事实长成 X** 时停下等人」。可复用的缝已在：`round_loop.py` 的 `stop_when`（循环级的**声明式判据**，含未知值点名）与程序结论面的 `continue_rule.verdict_in`（按判词取值分派）⇒ 缺的是**程序面的条件声明**与它在推进里的求值 | 序 14、15 | 计划 |
| 17 | GOAL-20261010-049 | 深度 | **记忆的「适用范围」成为可选择的**：`MemoryRecord.scope` 早已声明（缺省 `project`）且**读面逐条披露**，但**查询面只认 `tier`** —— 实测 `MemoryStore.query` 的签名只有 `tier` 一个维度（缺省为不筛），传 `scope=` 会得到 `TypeError: unexpected keyword argument`；全仓三个 `query(` 调用点（HTTP 读面 ×2 与 `adapters/canonical/memory_read.py`）**都只传 tier 或不传** ⇒ 调用方**看得见**一条记忆属于哪个范围，却**无法按范围选**；而 `memory.read` 的载荷已把 `scope` 逐条列出 ⇒ 缺的是**选择面**（「只给我这个项目的知识」）| 序 10、13 | 证据 |
| 18 | GOAL-20261010-050 | 质量 | **被取代的记忆不再是「照用」**：`supersedes` 早已声明且**有写者**（`lifecycle.supersede_memory` 会 `deactivate` 旧记录）+ gate 有引用完整性校验，但**读面从不披露该链接**，且 `disposition_of` **只看时效、不看 `active`** —— **实跑取证**：一条被取代（`active=False`）的记忆经 `memory_read` 出来仍是 **`disposition=USE`**（理由「未声明时效或未到 ⇒ 照用」），而研究循环的**时效门**正是**按 `disposition` 分派**（`SKIP`/`ANNOTATE`/`USE` 三态）⇒ 被取代的知识**照样进下一步**，读者也无法回答「这条被谁取代 / 它取代了谁」（前后向链接都不在载荷里）| 序 10、13、17 | 证据 |
| 19 | GOAL-20261011-051 | 质量 | **有冲突的记忆不再是「照用」**：`contradictions` **可声明**（域上两个字段 + 非空字符串校验）、**可落库**（三适配器 + 列已在表上）、**读面逐条披露**（序 13），但**「有冲突时怎么办」从未做** —— **实跑取证**：一条声明了冲突的记录与一条干净记录经 `memory_read` 出来**处置完全相同**（都是 `disposition="USE"`），冲突只出现在 `reason` 的**后缀**里；而消费端 `_split_by_disposition` **只按 `disposition` 分派** ⇒ 有冲突的记录**不落任何一组**、被当成「照用」放行，计数摘要里也**没有**「有冲突」这一格| 序 13、18 | 证据 |
| 20 | GOAL-20261011-052 | 质量 | **两个读面不再各说各话**：序 10/17/18/19 连续四轮把**编排消费面**的读面（`memory.read`）做成了十三键（含 `contradictions` / `superseded_by` / `disposition` / `reason`），而 **HTTP 读面**（`MemoryRecordDto`）**四样一样没有** —— **实测差集**：`contradictions` / `superseded_by` / `disposition` / `reason` **全缺**（HTTP 面只有时效 `validity` 与**正向** `supersedes`）⇒ 同一个可控记忆，**经 HTTP 看**与**经编排看**得到**不同的可判定性**（冲突与五态处置在 HTTP 面**完全不可见**）| 序 10、17、18、19 | 证据 |
| 21 | GOAL-20261011-053 | 质量 | **链式取代的当前版本可判定**：序 18 把 `superseded_by` 做成**直接**反向链接（`superseded_by_index` 的文档逐字写「只报**直接**链接（**不**做传递闭包 —— 那是 `BB-1`，明确不做）」），但 **A ⊂ B ⊂ C 链式取代**时 **实跑取证**：A 的 `superseded_by = ['mem-b']` 而 **B 自己 `active=False`（也已被取代）** ⇒ 读者按链接找到的「替代品」**可能是死的**，载荷里**没有任何字段**能回答「**当前**版本是谁」（要么自己追链、要么被误导）；而两侧的处置相同（都 `SUPERSEDED`）⇒ **缺的是「链的终点」这一条可判定事实** | 序 10、13、18、20 | 证据 |
| 22 | GOAL-20261011-054 | 质量 | **冲突声明与被引 id 一样要过完整性校验**：`supersedes` 的被引 id **会被 gate 校验存在性**（`_contradiction_check`：「supersedes target 'x' does not exist」⇒ 拒绝提交），而 `contradictions` 的被引 id **从不被校验** —— **实跑取证**：① 声明与一条**不存在**的记录冲突 ⇒ **照常落库**、读面照常报 `CONFLICTED`（理由点名那个不存在的 id）；② 声明**与自己**冲突 ⇒ 同样被当成真的分歧；③ 全仓检索：`detect_conflict` / `conflicts_with` / `resolve_conflict` 在 `packages/` / `adapters/` 里**只命中无关子系统**（成本 / 工具面 / team_plan）⇒ 记忆面**没有**检测实现。**后果**：处置面（序 19 做的第五态）会被**悬空或自指**的声明**污染** —— 一条指向不存在记录的「冲突」与被指向真实存在的记录**同处置**，读者无法区分。 | 序 10、13、19 | 证据 |
| 23 | GOAL-20261011-055 | 深度 | **程序级闸门可以**多点**声明**：序 14 立了 `human_gate_at_index`、序 16 立了 `human_gate_on_verdicts`（条件式），但**声明的维度只有这两条** —— **实测**：`human_gate_at_index` 的类型是**可选整数**（**一个固定序号**）（`dataclasses.fields(ResearchProgram)` 逐字读出），`human_gate_on_verdicts` 是**条件式**，且两者**互斥**（同时声明 ⇒ `_validate_gate_declarations` 点名拒绝）⇒ **结构上不可能**声明「第 1 轮与第 3 轮各停一次等人拍板」；`Z-1`（多点闸门）自 GOAL-20261010-048 登记以来**未做**，**深度轴自序 17 起未再推进**。 | 序 14、16 | 计划 |
| 24 | GOAL-20261011-056 | 连续性 | **等待面有始点、可催办（有界）**：序 12/14/15/16/23 把「程序停在**哪**等人拍板」做成了可声明、可裁决、可多点 —— 但**等待本身没有任何时限面**：**实测** (a) 全仓 `gate_timeout`、`gate_deadline`、`nudge`、`escalat`、`awaiting_since`、`wait_since` 在 `packages/`·`adapters/`·`services/` **零命中**；(b) `ApprovalRecord` 的字段**逐个读出**（`id`/`run_id`/`action`/`risk`/`context`/`policy_source`/`requested_event_id`/`status`/`version`）—— **没有任何时间字段** ⇒ **「等了多久」读不出来**，也就**无法可判定地催办或升级**；(c) 等待面的点名句只说「等人拍板」（`等待两因互不混用` 已成立），**不含始点/时长**。⇒ 声明闸门**可以永远挂着**而系统**没有任何可判定的信号**。 | 序 12、14、15、16、23 | 迭代 |
| 25 | GOAL-20261011-057 | 连续性 | **超期信号有出口（可注入的 sink，缺省不送）**：序 24 让等待面**有始点、能判超期**（`gate_nudge_after_seconds`）—— 但那个信号**只能在被拉取时读**：**实测** (a) `NudgeSink`、`notify(`、`dispatch_notification`、`escalate` 在 `packages/`·`adapters/` **零命中**；(b) 序 24 的产物（「等太久了」+「决定权仍在人」）**在树**，但**没有任何出口**；(c) 而**同类缝隙的先例已全在**：`TelemetrySink` / `NullTelemetrySink` （`packages/application/ports/telemetry_sink.py`）+ 组合根注入 ⇒ 缺的是把这条**信号**接上一个**可注入的出口**。**边界**：出口是**进程内的 seam**（与观测面同形），**不**做真实外发（邮件 / webhook / IM 仍**明确不做**）| 序 24、序 3 | 迭代 |
| 26 | GOAL-20261012-058 | 质量 | **被消解的冲突读得出来（声明不再是一扇单向门）**：序 19 让「有冲突」成为**可判定的处置**（第五态 `CONFLICTED`）、序 22 让**声明本身**必须可查（被引 id 存在性 + 不得自指）—— 但**「冲突被解决了」这件事读不出来**：**实测** (a) `resolve_conflict`、`arbitrate`、`prefer_`、`supersede_conflict`、`CONFLICT_RESOLVED` 在 `packages/`·`adapters/` **全零命中**；(b) `update_memory`、`amend_memory`、`edit_memory`、`rewrite` **全零命中** ⇒ **没有**任何「改一条已落库记忆的声明」的路径；(c) 五态枚举逐个读出（`USE` / `ANNOTATE` / `SKIP` / `SUPERSEDED` / `CONFLICTED`）—— **没有**「已消解」态；(d) `lifecycle.py` 的写路径全**三**个（`deactivate_memory` / `delete_memory` / `supersede_memory`）**都不处理「冲突」这一维**。**后果**：一经声明，那条记录**永远** `CONFLICTED`（读面永远标注、消费端永远 `ANNOTATE`）—— 人若人工判定「A 对、B 错」，系统里**没有任何地方**能记下来。**边界**：本轮只做**「消解的记录」**（谁在何时消解了哪一对 + 读面披露），**不**做自动消解（谁对谁错的判定仍由**人**给） | 序 13、19、22 | 证据 |
| 27 | GOAL-20261012-059 | 连续性 | **等待面的时限链在产品面上可达**：序 24 让等待面**有始点、能判超期**（`gate_nudge_after_seconds`）、序 25 让那条信号**有可注入的出口** —— 但**实跑取证**整条链是**三层断的**：① 声明面（`ProgramCreateDto` / `ProgramDetailDto`）**没有**该键 ⇒ 界**声明不出来**；② 两库 round-trip **静默丢弃**（实测：进程内声明 `60` ⇒ 落库读回 `None`）⇒ 界**存不下来**；③ `services/` 对 `nudges=` / `NudgeSink` **零命中** ⇒ 出口**从不被注入** ⇒ 「等待面有始点、可催办」在产品面上**不可达**（只在进程内测试里成立） | 序 24、25 | 迭代 |
| 28 | GOAL-20261012-060 | 深度 | **闸门声明的混合式**：序 14（单序号）/ 16（条件式）/ 23（多点）三条声明**互斥**（`_validate_gate_exclusivity` 实测点名拒绝）⇒ 「第 1、3 轮停，**且**判词为 X 时也停」**结构上做不到**；`Z-1` 的混合式形态自 `GOAL-20261010-048` 登记以来**未做** | 序 23 | 计划 |
| 29 | GOAL-20261012-061 | 质量 | **冲突的时效性成为可判定**：`contradictions` 可声明、可落库、可处置（五态）、可消解（序 19/22/26），但**一条很久以前声明的冲突是否仍算数**毫无面 —— **实测** `conflict_valid` / `contradiction_valid` / `conflict_review` **零命中**，`ConflictResolution` 只有（对端 / 消解者 / 时点）⇒ 冲突**一经声明永久算数**，与记忆自身的复核/过期机制（序 7 起的 `review_after` / `expires_at`）**不对称** | 序 26 | 证据 |
| 30 | GOAL-20261012-062 | 质量 | **冲突声明不再是一扇单向门（反向链接）**：`contradictions` 是**单方向**的声明 —— A 声明与 B 冲突 ⇒ **B 那侧读不出来**；**实跑取证**：B 的 `contradictions` 是 `[]`、**没有**任何反向键，且 B 的 `disposition` 是 **`USE`（照用）** ⇒ **一条被别人声明冲突的记忆照样进下一步**；而**同类先例已全在**（序 18 的 `superseded_by_index` 就是同一个问题的**反向链接**解法，逐条可读）⇒ 缺的是冲突面的**反向索引与分派** | 序 26、29 | 证据 |
| 31 | GOAL-20261012-063 | 质量 | **消解记载也不该是一扇单向门（对端可读）**：序 30 让**冲突声明**的反向可读（`conflicted_by`），但**消解记载**仍是**单向**的 —— **实跑取证**：A 声明与 B 冲突、人把这一对**消解**掉（A 侧记了 `resolved_by` / `resolved_at`）⇒ **A 读 `USE`**，而 **B 仍读 `CONFLICTED`**（`conflicted_by=['m-a']` 未被消解记载抵消）⇒ **同一条已消解的分歧，两端的处置不一致**；**零命中复核**：`resolved_by_index` / `reverse_resolution` / `resolved_pairs` 三个产品根**全零**；**先例已全在**（序 30 的 `conflicted_by_index` 就是同一手法的第三个实例） | 序 26、30 | 证据 |
| 32 | GOAL-20261012-064 | 质量 | **引用被删的记录不再是静默的**：写面**校验**被引 id 的存在性（序 22：`supersedes` / `contradictions` 引未知 id ⇒ 拒提交），但**删除之后没人再查** —— **实跑取证**：A 声明 `contradictions=['m-b']` 与 `supersedes=['m-b']`，随后 **m-b 被删** ⇒ 读面**照旧披露那两个 id**、**没有任何悬空标记**，`terminal` 甚至报 **`CURRENT`**（「这条就是当前版本」）；**零命中复核**：`dangling_reference` / `missing_reference` / `referenced_but_missing` 三个产品根**全零**；**先例已全在**（序 21 的 `OUT_OF_VIEW` 就是「看不见 ≠ 不存在」的同一纪律） | 序 21、22 | 证据 |
| 33 | GOAL-20261012-065 | 质量 | **谁提议的这条记忆读得出来**：`proposed_by` 在**提案**上有（序 13 起），但**提交后丢弃** —— **实测（字段逐个读出）**：`MemoryWriteProposal` 有 `proposed_by`，而 `MemoryRecord` **根本没有该字段**（`dataclasses.fields` 两次读出对比）⇒ 「这条记忆是谁提的」在 canonical **无从可查**；**实跑**：经产品路径提交带 `proposed_by` 的提案 ⇒ 落库记录**没有作者面**，读面也**读不出来**（编排面与 HTTP 面都无该键）；**零命中复核**：`proposed_by` 在**读面 / 域记录**上零命中（只在**写面**与两个内部调用点）| 序 13、22 | 证据 |
| 34 | GOAL-20261013-066 | 质量 | **记忆的作者可筛选**：序 33 让**提议者**读得出（`proposed_by` 落 canonical + 两读面披露），但**选不着** —— **实测**：`inspect.signature(MemoryStore.query)` 的形参**只有** `tier` / `scope` 两个维度（`proposed_by` **不在**），传 `proposed_by=` ⇒ **`TypeError: unexpected keyword argument`**；**实跑**：两条不同作者的记忆经产品路径提交 ⇒ 读面**逐条报得出作者**（`[('m-1','agent:x'), ('m-2','agent:y')]`），却**无法只取其中一位作者的**（与序 17 的 `scope` **同一缺口形态**：看得见、选不着）；**先例已全在**（序 17 的 `scope` 第三维 + 序 29 的时效门都是「读得出 → 选得着」的同族推进）| 序 17、33 | 证据 |
| 35 | GOAL-20261013-067 | 质量 | **HTTP 读面的作者筛选不再被静默忽略**：序 34 让**查询面**有了第三维（`MemoryStore.query(proposed_by=...)`）并在**编排消费面**接通，但 **HTTP 读面仍只认 `scope`** —— **实跑取证**：`GET /projects/{id}/memory?proposed_by=agent:x` ⇒ **200 且返回全量两条**（`['m-x','m-y']`）、载荷键仍只有 `['records','scope_note']` ⇒ **参数被静默忽略**（既不筛、也不报错、也不披露），而对照 `?scope=project` **会筛并披露 `filtered_out`** ⇒ 同一个读面上**两个查询参数的待遇不对称**，调用方**以为筛过了**（承「点名失败而非静默降级」）| 序 17、34 | — |
| 36 | GOAL-20261013-068 | 质量 | **未知查询参数不再被静默吞掉（记忆读面）**：序 35 让**已被吞掉的那个**参数接通了，但**未知**参数仍被静默忽略 —— **实跑取证**：`GET /projects/{id}/memory?definitely_not_a_param=1` ⇒ **200 且键仍只有 `['records','scope_note']`**（既不当错、也不披露、也不点名）⇒ 调用方**以为筛过了**、拿到的是全量；而对照：**已知**参数（`?scope=` / `?proposed_by=`）会筛并**披露**其键 ⇒ 同一读面**已知与未知的待遇不对称**。**零命中复核**：`unknown_param` / `unexpected_query` / `strict_query` 在 `services/api/` **全零命中**；**先例已全在**（同一读面的两个已知参数各自的披露形态）| 序 17、34、35 | — |
| 37 | GOAL-20261013-069 | 质量 | **未知查询参数的纪律扩到「已声明查询参数」的全体路由**：序 36 只在**记忆读面**接通（射程 = 那两个 GET，**有意**不扩散），而 **实测**：全仓 **9 条 GET 已经声明了查询参数**（**两个独立面**交叉核对：router 对象的 `dependant.query_params` 与 `docs/api/openapi.m13.json` 的 `parameters[in=query]`；建档时的 AST 初算 **17** 把**路径参数**与 `response` 注入**误收**了 ⇒ 已按实测更正）（从**签名可导出**），其中 `GET /notifications?limt=5`（`limit` 打错）与 `GET /projects/{id}/cost-forecast?horizon_day=7`（`horizon_days` 打错）**都返回 200 并静默吞掉** ⇒ 调用方**以为设了参数**而实际用默认值（与序 36 同形的「静默降级」）。**射程可导出**：`inspect` / AST 从**路由签名**取「已知参数」，无需手写清单 ⇒ 扩到**那 9 条**是**机械**动作；**先例已全在**（序 36 的守卫 + 已知集形态）| 序 36 | — |
| 38 | GOAL-20261013-070 | 质量 | **消费查询参数却不声明的路由**：序 37 让**已声明**参数的路由有了纪律（已知集从签名导出），而**实测**：`GET /runs/{run_id}/events` **从原始 `request.query_params` 读** `cursor` / `poll`（`?poll=0` 关轮询、`?cursor=` 续传），但**签名里一个都没声明** ⇒ ① OpenAPI 里这两个参数**不可见**（读面契约不完整）；② 序 37 的守卫按签名跳过它 ⇒ 打错名字**静默吞掉**（**实测**：`?po11=0` 与 `?nonsense=1` 都 200 —— 且前者**静默保持轮询**，与调用方意图相反）。本轮把这两个参数**声明出来**（读面契约补全 + 守卫自动接管），已知/缺省形态逐字不变 | 序 37（已收口） | — |
| 39 | GOAL-20261013-071 | 质量 | **写面请求体里打错的字段名不再被静默吞掉**：序 37/38 把「未知查询参数」的纪律做成了两条读面事实（签名导出 + 全员覆盖），而**实测**：**写面**（POST/PUT 的 JSON 体）打错字段名**照样 200**（`{"protocol_path": ..., "trace_di": "typo"}` ⇒ 200，typo 字段**无声丢弃**）—— 调用方**以为设了那个字段**。本轮给**已声明的写面 DTO**声明「未知字段 ⇒ 422 点名」（pydantic `extra="forbid"` + 错误正文点名**该字段**），**已知/缺省形态逐字不变**；对既有调用方（web/tests）先做**全量盘点**再落地 | 序 38（已收口） | — |
| 61 | GOAL-20261022-093 | 质量 | **评审的判词驱动下一轮修订**（阶梯「复检」域的 `下一级` 逐字：「把分歧变成下一轮的修订指令」）—— 现判到的是「两位判出不同结论且分歧可读」，而**建档实测**：判词**出不了本 run**。① `dissent` / `advisory` 在产品三根（`packages/`·`services/`·`adapters/`）里**除聚合器自身与读面自身零消费者**；② `revision_directive` / `review_directive` / `directive_from_review` / `prior_panel` / `remediation` 五词在产品三根**全零命中**；③ 四个提示词槽位（`direction` / `prior_knowledge` / `retrieval` / `review_material`）**没有一个**携带判词 ⇒ 「上一轮判成什么」在**下一轮的会话里根本不可见**，修订无从谈起。本轮新增**第五个并列槽位** `review_outcome`：从前序 run 的落库判词（**同一程序内序号最大者**）读出**面板结论 + 逐条分歧**，有界摘录进下一轮会话提示词；三条边界逐条可判（**只读 canonical 零出网** / **只认可归因的判词** / **缺席点名而非留空壳**）；反证臂两向（有分歧 ⇒ 段在场且逐字含双方 verdict；无前序 ⇒ **逐字**回到既有提示词）。另：本轮同时是**读取器自举**的物证 —— 序 61 的 charter 由 `tools/next_round_charter.py` 从 GOAL-092 的残余**读出**（不是手抄） | 序 60（已收口） | 复检 |
| 62 | GOAL-20261022-094 | 质量 | **台账纪律不再靠继承 + 报告由模型撰写**（两件）：① **元缺陷**（实测）：`_log_verdicts` 只在 `tools/goal092_closeout_assertions.py`，`rg _log_verdicts tools/goal093*` **零命中** ⇒ 判据只保护它自己那个 GOAL；后果是 GOAL-093 台账 **4 行** vs 实际 **7 个提交**、三个提交两张表都不进，而它的收口验证器仍报 **68 条判词全过 / 0 条不过**。提成**跨 GOAL 的 tooling 判据**（遍历树里所有终态 GOAL + 祖父条款 `_CUTOFF_SEQ = 61`；**只认 `commits` 列**；空台账 / 无提交行 / 无数据行 / 缺小节分别点名）⇒ 新增 GOAL **自动**受判，69 个验证器一个不改；同轮把三个提交如数补进台账与 cycle 行（**7 行 = 7 个提交**，**判据未因它而改**）。② **报告域 L1 → L2**（阶梯「报告」行的 `下一级` 逐字）：报告此前是**确定性汇编**（`created_by="system:report-assembler"`，docstring 自陈不调模型）⇒ 叙述（第 1…4 节）改由**模型**写、数字（第 5 节事实表）仍由**汇编器**写，两面互不越界（模型写任何 Unicode 十进制数位 ⇒ **点名拒绝**，不静默抽掉）；事实表逐行带来源列、值逐字来自持久事实；**谁写的**可读（`created_by = model:<endpoint>/<returned>` + 元数据 `narrative` 块）；未接叙述者 ⇒ **逐字节**回到既有汇编（零回归）。 | 序 61（已收口） | 报告 |
| 63 | GOAL-20261023-095 | 质量 | **台账判据补上反方向 + 证据域的存量矛盾可聚合**（两件）：① **元缺陷**（实测）：既有判据只判 `台账 ⊆ 迭代日志`，`提交链 → 台账` **零判据** —— GOAL-094 的链 **10** 个提交、台账 **6** 行，`e8a1500c` / `ca4565d7` / `2c913d1f` / `f8c61422` 四个只改记录的提交不在表里，而收口验证器仍 **78 条判词全过 / 0 条不过**。新增反方向判据（`tests/tooling/goal_commit_chain.py` + `test_goal_commit_chain_reaches_the_ledger.py`），与正向判据**共用同一受判面**（`_CUTOFF_SEQ` / `_scope_reason`，不另造一套）；**归因只认主题行**（实测：`--grep` 搜整条消息会把 `068e16c4` 算进 GOAL-093 的链）；**编号 ≠ 序**（`GOAL-…-093` 的序是 61、主题写 `goal093`；按序取链捞到另一条 GOAL 的 8 个提交）；**HEAD 是唯一结构例外**（提交哈希写不进自身内容 ⇒ 链收敛而非开环）。两向按压各判红/绿并按 raw `sha256` 逐字节复原；同轮把四个提交如数补进台账（**10 行 = 10 个提交**，判据未改）。② **证据域**：`conflict_sweep.py` 把「写入时判新提案 vs 现行记录」扩到**存量**跨记录聚合（确定性纯函数 / 三条边界与门链同源 / 读面**显式请求**才附 `conflicts` 键 ⇒ 缺省载荷逐字不变），**实测成本曲线**（n=800 ⇒ 20.78s，翻倍约 4 倍）⇒ 不摊进每次读。| 序 62（已收口） | 证据 |
| 64 | GOAL-20261024-096 | 深度+质量 | **一次 run 走完六相科研链 + 报告第 1 节来自本 run 自己的问题**（两件）：① **断链**（实测）：23 份协议里**没有任何一份**同时含 `question` 与 `experiment` 相 —— `direction_to_question_v1` 止于 `retrieval_report`，`research_report_chain_v1` 从手写 `input-brief` 起步 ⇒ **没有一次 run 走过完整链**。新建 `direction_to_report_v1.yaml`（六相：question → retrieval → plan → experiment → review → report），三条边全走**既有**机制（跨相输入 / 装配面 `design_source="plan"` / canonical 读面）；C-1 逐条守住（`experiment`/`report` 两相**不声明**跨相 inputs —— 它们的执行体不消费声明输入）；两份既有协议**一字未改**（各自判据仍绿）。两向判据：改问题产出 ⇒ provider 收到的 query 变；改检索产出 ⇒ plan 的提示词材料变；摘 `question` ⇒ **编译期** `CROSS_PHASE_INPUT_INVALID`。② **报告目标节恒空**（实测 `report_facts` 把 `objective=None` 写死）⇒ 新增读取面 `report_question.py`（新模块：`report_task.py` 433/450、`report_facts.py` 260 贴线）从本 run 的 `research_question` 制品读出正文填 `objective`（只读 canonical / 零出网 / fail-closed；两种形态都认）；渲染器两处口径同步改成「本 run 自提」（旧文案会说假话）。③ **收口资产补登记**：`tools/verify_goal{076,090,095}_closeout.py` **从未存在**而分类判据两头都不报 ⇒ 新建 096 验证器 + 断言集 + 新增**跨 GOAL** tooling 判据（受判面内每个终态 GOAL 必须有验证器且被分类；空真守卫）。| 序 63（已收口） | 报告 |
| 65 | GOAL-20261026-097 | 深度+质量 | **产品入口真能跑完整链 + 创新点有两面**（两件）：① **可达性**（实测）：`OrchestrationDependencies` 的 `experiment_task` / `report_task` / `capabilities` 三道缝**只有测试在接**（`rg "experiment_task" / "report_task" / "run_chain" services/api/composition.py` 零命中）⇒ 从产品入口起的 run 走到实验/报告相就**点名拒绝**，`run_chain` 相则走**空步**（没有证据、没有失败、会话照常继续）。新建 `executor_wiring.py` / `experiment_factories.py` / `retrieval_wiring.py` 把三道缝接进**两个**组合根；`docker.from_env()` 的构造期连接改**惰性**（首次派发才连）⇒ 装配期零 Docker 连接（正反两向判据：注入「构造即抛」工厂 ⇒ `assemble()` 仍成功、首次派发才抛）。② **声明被静默忽略**（实测）：`ExperimentExecutionSpec.script/image` 的 docstring 写「给了就必须照用」，而 `_request_builder` 只读 `command` —— `rg` 搜 `declaration.script` 与 `declaration.image` 在 `services/` 与 `packages/` **零命中**，`m12_experiment_execution` pin 的脚本+镜像**从未生效**。改为**声明优先、装配面兜底**（两字段各自独立；按压：改契约路径 ⇒ 断言随之变）。③ **创新点结构性缺席**（实测 `rg -i "novelty" packages/ services/ adapters/` 零条；`novelty_reviewer` 是死配置：无 `review_panel_role`、无 agent 绑定、无协议点名）⇒ 新建七相 `direction_to_report_v2.yaml`（`novelty` 插在 `retrieval` 与 `plan` 之间）+ `novelty_claim_proposal` 合约 + 读取面 `novelty_claim.py`（只读 canonical / 零出网 / fail-closed：`nearest_prior` 必须命中**本 run 检索证据里真实出现的标识**）+ 门接线；评审面三处同轮改（`review_panel_role: REVIEWER`、agent `novelty_a` 绑**第三个**底层模型 `minimax-m3`、进 `standard` 模板并被协议点名）。| 序 64（已收口） | 实验 |
| 66 | GOAL-20261027-098 | 深度+质量 | **拆开创新点的作者与评审者 + 实验脚本由计划选择**（两件）：① **自评**（实测）：`direction_to_report_v2.yaml` 的 `novelty` 相与 `review` 相**都**点名 `novelty_reviewer`，而解析面（`resolution.py` / `assignments.py` / `selection.py`）只按 `agent.role` 取候选、**不看 phase** ⇒ 两相必然选到**同一个 agent 实例**（`novelty_a` / `minimax-m3`）⇒ `review` 相的第二个判词是「评审自己刚写的声明」，而复述是**结构必然**、不构成独立认可。新增专用作者角色 `novelty_author` + agent `novelty_writer`（第四个底层模型 `deepseek-v4-pro-0813`）⇒ 角色 id / agent id / `(endpoint, model_name)` 三者都不同；判据**跨协议**遍历出厂 28 份协议判「评审者不得评自己写的产物」+ 真文件按压。② **选择级派生**：实验脚本此前是装配常量（`DEFAULT_EXPERIMENT_SCRIPT`），`design_source="plan"` 只派生臂与参数 ⇒ 换方向换多少次跑的都是同一个脚本。本轮走 **(b) 白名单选择**：`experiment_design.script` 从**出厂闭集**里点名一个脚本，越界/绝对路径/`..`/非字符串一律**点名拒绝**；契约 pin > 计划选择 > 装配兜底三档；反证：删掉选择调用 ⇒ 行为判据真的判红（子进程按压、逐字节复原）。**(a)「模型为新问题写脚本」登记为下一轮待拍板**（模型产出的 Python 进容器属安全面变更）。③ 顺带补齐：`verify_goal{076,090,095}` 三个**从未存在**的验证器 + 断言集；归档 `progress-075` 补宪章链接；10 条 4 格历史修订行**逐条登记**为不可修复（不编造列边界）。 | 序 65（已收口） | 实验 |
| 67 | GOAL-20261028-099 | 深度+质量 | **产出投稿形状的手稿**（三件）：① **报告不是手稿**（实测）：`research_report.py:26-31` 的四节是中文（问题与动机 / 检索与证据 / 实验与指标 / 评审与结论）、确定性汇编，来源渲染成Python 的 `dict` 字面量（`f"- {dict(item)}"`），`manuscript` / `introduction` /`methods` / `discussion` / `conclusion` 作章节在产品三根**零命中**。新建八相协议 `direction_to_manuscript_v1.yaml`（v2 七相 + `manuscript`，**不改 v2**）+ 合约 `research_manuscript`（**不声明** `report:` —— 否则编译期 `CROSS_PHASE_INPUT_INVALID` 会拒绝它的跨相 `inputs`）⇒ 手稿相是**会话相**（模型写 Abstract + 六个 IMRaD 节的正文），汇编器在 report 相把正文 + 图表数据表 + References 装成 `manuscript.md`。② **真参考文献**（实测）：元数据**早已取到却从未被用**（Europe PMC 解析 `journal/year/authorString`、NCBI 解析 `journal/year/authors`，整份 tool-result JSON 已落盘，而应用层 `.get("journal")` 等零命中）⇒ 新建 `deliverable/references.py` 渲染 Vancouver （作者 / 题名 / 刊名 / 年份 / doi / PMID 逐字取自落盘字节），**两种作者形态都认**（实测真实字节里 6 条列表 / 4 条整串），缺失**点名**不填占位符。③ **数字可核**：正文任何 Unicode 十进制数位（引用标记除外）⇒ 点名拒绝（不静默抽掉）；数字只在汇编器写的数据表与 References 年份里；`[n]` 与 References **双向闭合**（越界 / 孤儿各点名）。EC-04：从**产品入口**（`TestClient(create_app(deps))`）产出`manuscript.md`，关掉装配开关 ⇒ 报告**同一 run 字面逐字节**不变。| 序 66 | 报告 |
| 68 | GOAL-20261029-100 | 深度+质量 | **把「手稿」做成「能投出去的稿」，并把引用标记钉死**（四处结构缺口，各有反证）：① **引用编号没进提示词**（实测）：`retrieval_prompt.render_retrieval_prompt` 逐条渲染裸标识 `- {identifier}: {shown}`，而编号规则只存在于汇编器一侧（`ReferenceTable.markdown()` 的 `enumerate`）⇒ 模型必须自己数「这是第几条」，数错了**没有判据会红**。修法：把编号规则提成**一个**函数 `references.numbered_records`（去重后首次出现顺序），汇编器与渲染器**都调它**；不可引用的 `ids[]` 记录标 `[not citable]` **不占编号**（占号会让其后整体错位）。② **投稿决策面不存在**：`scientific_editor` 角色在 `roles.yaml` 里却**从未被任何协议激活**（`rg -l scientific_editor examples/protocols/` 零命中），决定词表只有验收门的 验收门那两个判词。修法：`EditorialDecision` 四值进域 + `editorial` 相 + 第五个不同底层模型（`qwen3.8-27b`，实查可用），与验收门**刻意分开**。③ **返修闭环在结构上不存在**：`rebuttal` 零命中、`ReviewFinding.findings` 是扁平判据渲染串、审稿人的 `weakest_link` 从未被解析成记录。修法：`ReviewPoint`（`P1…Pn` + 三档严重性）→ `AuthorResponse` → `response_letter.md`；点表由**已落库制品**派生 ⇒ **无表 / 无列 / 无迁移**。④ **`retmax` 硬编码 3** ⇒ References 恒 3 条上下。修法：具名默认 + `RESEARCHOS_RETMAX` + 显式参数，**默认逐字段不变**、非法值点名拒绝。| 序 67 | 报告 |
| 69 | GOAL-20261030-101 | 质量 | **给「写得对不对」装上判据，并按住记录面的结构腐化**（三件，各有反证）：① **叙述质量无判据**（实测，连续四轮登记：096 `U-1` → 097 `U-2` → 099 `W-5` → 100 `U-2`）：`validate_manuscript` 只判四件**结构事实**（八键齐备 / 正文无数字 / 引用不越界 / 无孤儿引用），**没有一条**判「写得对不对」。新增 `deliverable/manuscript_quality.py` 三条**确定性纯函数**（零出网零模型零时钟）：引用—主张**相关**（`Results` 有引用，且每条被引条目的 `title` 与正文共享至少一个实词 —— **只说「不是无关」，不说「支持」**）／`abstract` 与 `conclusion` 的归一化句子集合不重合／每节词数 ≥ **8**（阈值**实测而来**：三套夹具八节实测下界 9 词）；挂**装配面**（`assemble_manuscript`）而**不**塞进结构入口 —— 第一版塞进去让「编号越界」这类结构用例因为夹具正文短而红（实测 **5 处**连带红）。② **负判扫描有盲区**（实测）：`test_closeout_verifiers_run_their_own_assertions.py` 只跑**断言集模块**，而 `progress-records-this-goal` / `progress-row-names-the-recheck` 住在`verify_goal0NN_closeout.py` **主文件**里 ⇒ **14 个验证器各 2 条假负 = 28 条**，全部「绿在扫描面外」（进展行早已按归档惯例移进 `archive/`，断言却只读活跃面）。修法：读取面提为共享 helper `tools/charter_progress.py`（活跃面**或**归档；按**行的形状**认 —— 实测 082…087 四份归档没有小节标题）+ 17 个验证器改走 `TOOLBOX.progress_rows` + 主文件侧面的负判扫描（先修后扩，否则扩面即全红）。③ **charter 读取器连续三轮同一拒绝码**（实测）：`charter_parse._W_ITEM` 只认加粗形态，而本仓 **87/109** 条残余不加粗 ⇒ 098/099/100 三轮各自登记 `REFUSED RESIDUAL_EMPTY`；两种形态都认。余量项：`tools/check_ledger_run_attribution.py`（run 归属校验，**出网面** ⇒ 默认门不跑 + 静态判据钉住）对 10 个终态 GOAL 的在线读数发现 **6 条真实台账缺陷**（091 三行 / 099 三行 `<HEAD>` 占位符），**只登记不改历史**。| 序 68 | 报告 |
| 70 | GOAL-20261031-102 | 深度+质量 | **改稿闭环（同一篇论文的下一版在结构上存在）+ 投稿包五件制品 + 期刊闭集**（三件，各有反证）：① **Artifact 无父指针**（实测：`packages/domain/artifacts.py` 全文件 grep = 0 命中）⇒ `supersedes` 可选字段（缺省 `None` 零回归、digest 不变、链校验点名缺席/跨 run/成环）+ SQLite `SCHEMA_SQL` 列 + Postgres `030` 追加迁移，两侧判据钉往返；② **应答信没有证据力**（实测：`action_taken` 是自报字符串）⇒ 应答会话回复携带第二块 `revised_manuscript`，报告相装成 `manuscript_v2.md`（supersedes → v1、改稿正文不降硬规则门槛），每条 `action_taken` 必须引用 `manuscript_v2.md` 且引用的名字必须在本 run 制品名集合里（编造/空谈各点名）；③ **投稿包五件制品零命中**（实测：八个词在产品三根 0 命中）⇒ `submission` 会话相（十一相，申报过的扩展）+ 报告相装配 `cover_letter.md` / `author_contributions.md`（CRediT 27 角色闭集映射，与本 run 分派对齐）/ `conflicts_of_interest.md`（结构化布尔字段）/ `data_availability.md`（digest 与本 run 制品对齐、读面字节可重算）/ `supplementary.md`；期刊选择闭集（`journals.yaml` 声明面，无评分字段）+ 两字段 + 三判据 | 序 69 | 复检 |
| 71 | GOAL-20261101-103 | 质量 | **相级进度成为一等事实 + 三面读得到**（五件）：① **相级进度在任何读面都不存在**（实测：`rg "phase\.started" --include=*.py .` ⇒ **0 命中**；`EventType` 39 个成员里没有相级）⇒ 一次 run 停在第 9 相时事件链推得出、产品读面与 UI 都只能说「RUNNING」。新建 `phase.started` / `phase.completed` 两个 Domain Event（**失败/停车/重排不发 completed** —— 否则「相结束了」与「相成功了」不可分）+ `RunDetailDto.phases`（相结构取自 run **自己冻结的**协议正文，四态闭集）；② **两个域层早有的字段没有读面**（`Artifact.supersedes` / `ReviewFinding.reviewer_model`）⇒ 改稿链在 API 上退化成两个互不相干的制品、判词归因拿不到；③ **手稿链在 UI 上是裸 id**（`rg` 搜 `manuscript` / `editorial_decision` / `response_letter` 于 `apps/web/src/` ⇒ 0 命中）⇒ 十一相进度条 + 19 类制品标签闭集 + 手稿 Markdown 视图；④ **`retmax` 只到进程级 env** ⇒ 进 `ProjectSettings` 并四级回落（显式 > 项目 > env > 默认 3，**不声明时调用表逐字段不变**）；⑤ **负判扫描漏整整一代**（`LEGACY_INLINE` 的 026/028/029 从不在任何判据射程内）⇒ 纳入并附反证臂（19 条判词首次可见）；叙述质量强口径**逐项论证**（`MANUSCRIPT_QUALITY.md` §7：三项只能人评 / 两项可机械判但未实现） | 序 70（已收口） | 复检 |
| 72 | GOAL-20261103-104 | — | **把「覆盖」从名义变成可证伪**（三件，各有反证）：① **三条悬空的样式引用全部静默失效**（实测）：`PhaseProgress.tsx:102,106` 引 `styles.muted`，而 `LivePage.module.css` **没有** `.muted` ⇒ 两处渲染成 `className={undefined}`；`CommandCenterPage` / `ConsoleLoading` 用 `var(--bg)`（`tokens.css` 里叫 `--bg-app`）；`LivePage` 用 `var(--text-dim)`（最接近 `--fg-faint`）。**三处都不会让任何门变红**：CSS-module 的 TS 类型是 `{ readonly [key: string]: string }` ⇒ 任何键都过 typecheck、任何 `var(--x)` 都过构建。修法：局部 `.muted` + 两处 token 改名 + 新判据 `css-token-references.test.ts`（token 面 / 类名面 / 反证臂）；② **设计门禁只跑一种组合、且十一相在折叠线以下**（实测）：文件头 docstring 声称「双主题×双密度×中英文」而实现只跑 `dark/normal/zh`；`design-outlines.json` 里 `phase-node` **零命中**（两条时间线基线都只渲染空态）。补路由之后**仍然不够**：1280×720 视口里进度条在折叠线以下 ⇒ **实测反证**把 `.succeeded` 边框从 `--success` 改 `--danger`，结构签名与整页像素**都仍绿**（0.36% < 2%）。修法：四组合对角取样 + `run-timeline-phases` 填充态入基线（11 个 `phase-node`）+ **元素级**像素判据（`maxDiffPixels: 0` + `scale: css`），同一反证下元素级判据**判红**（563 px）；两平台各 144 张基线；③ **10 条后端路由零前端消费者**（实测 132 条里 10 条）：其中 7 条接线（评审判词 / 研究方向 / 研究程序四条 / 库单件 / 记忆时效 / 任务重试），3 条**只加 client 并如实登记**（登记 ≠ 消费）；新判据 `backend-route-coverage.test.ts` + `unconsumed-registry.test.ts`（理由非空 / 路径存在 / 不重复）。**只产 win32 基线与用白名单刷数字**均列为本轮禁止项 | 序 71（已收口） | 复检 |
| 73 | GOAL-20261103-105 | 质量 | **引用充分性有结构读数 + `retmax` 缺省抹平修复 + 判词驱动改稿**（三件）：① **§7 第 4 项从「论证过但未实现」落成读数**（不拍阈值）：新建 `deliverable/citation_sufficiency.py`，三个确定性纯读数 —— 每句引用数（复用 `manuscript_quality._SENTENCE_SPLIT`）/ 每条被引条目被引几次（复用同一份 `[n]` 语法，不写第三份正则）/ **单支撑节**（该节唯一引用编号在该节只出现一次且全稿只被引一次）；`enforce=False` 缺省只返回读数，三阈值 `MIN_MARKS_PER_SENTENCE` / `MIN_CITATIONS_PER_REFERENCE` / `MIN_SUPPORT_PER_SECTION` **全部 `None`**（仓内零真实语料：`manuscript*.md` 0 命中、`data/e2e.db` 的 `artifacts` 0 行、最大夹具 209 词 ⇒ 任何阈值都是编造），`uncalibrated_thresholds()` 点名「填了值却没有标定来源」；读数写进 `manuscript.md` 的脚注（判据断言脚注数字与函数返回值**逐项相等**）；**`NOT_JUDGED` 五项逐字不动**（第 4 项仍留在里面 —— 有读数 ≠ 判了充分）。② **`retmax` 的「未声明」成为一等事实**（本轮唯一的既有缺陷）：实测 `RESEARCHOS_RETMAX=9` 构造期 `[9]`、运行期 `[3]`；`retrieval_calls(7)` 构造期 `[7]`、运行期 `[3]` —— 根因是 `ProjectSettings.retmax` 缺省 `3`（不是 `None`），施加点把**字段缺省值当成一次声明**。修法：字段与 `_retmax_of` 的缺省都改成 `None`（不改施加点 —— 那不是「再叠一层覆盖」），并把 `retmax` 升到**协议相级**（`ProtocolPhase.run_chain_arguments` + `CompiledPhase` + schema `$defs.phase` 可选属性 + `SessionSpecContext` 搬运），优先级 **显式 > 协议相级 > 项目（仅当已声明） > env > 默认 3**；判据读**出站请求的 `pageSize`**（不是函数签名）。③ **判词与改稿之间有可判连接**：`validate_action_references` 增 `points` 参数（点表由 `review_points_of_run` 派生，与提示词**同一个函数**），每条 `action_taken` 必须与它回应的 `ReviewPoint.text` 共享至少一个实词（复用 `content_words`）；**point 无实词 ⇒ 点名不可比较**（空真不算通过）。措辞纪律写进 docstring：判的是「**不是无关**」，**不是**「解决了那个问题」 | 序 72（已收口） | 报告+复检 |
| 74 | GOAL-20261104-106 | 深度+质量 | **十一相手稿链首次真实成立**：`direction_to_manuscript_v1.yaml`（question → retrieval → novelty → plan → experiment → review → manuscript → editorial → revision → submission → report）在**真实模型 + 真实中转站**下跑到一次 `SUCCEEDED`，十一件产物全部落 canonical 且从读面取回字节（此前真实 run **合计 0 次**：只有 mock 中转站 e2e，而「产品入口跑通全链」那条 live 判据跑的是 `direction_to_report_v2` 七相）。四件：① **live 判据**（产品组合根 `assemble()`、**一律不补缝**、读数先写盘再断言，失败路径也落盘）；② **真跑**（修掉所有阻塞，每个失败形态归类落盘：真缺陷 / 环境 / 配额 / 中转站瞬时 —— 不许用「重跑就绿」掩盖）；③ **GOAL-105 两件机制在真实手稿上取证**（脚注三读数可解析且与正文重算逐项相等；每条 `action_taken` 与**它自己那条**评审点实词重叠）；④ **失败形态台账** + 收口验证器（断言**真实 run 的读数文件在树**，不是散文说跑过）。不改相集 / 不减产物 / 不放宽判据。 | 序 73（已收口） | 报告 |
| 75 | GOAL-20261107-107 | 深度+质量 | **四靶并行**：① 前端补全（改稿 v1/v2 并排 diff + 程序页建程序/决定时间线/`cited_facts` 展开；后端早已就绪，零迁移零模型调用）；② 引用充分性**分布读数**（`citation_distribution.py` 三个确定性纯函数 + 标定门；三个阈值**仍保持 `None`**——n=1 < 3）；③ **外部评审面板**（§7 判定「只能人评」的第 1/2/3 项交给独立模型，判词落 `ReviewFinding` 且 `reviewer_model` 可归因；advisory，不产生 `Decision`；`NOT_JUDGED` 五项逐字不动）；④ **脚本执行权威**（先修「`sandbox_required`/`path_prefix`/`max_seconds` 声明了但零处执行」这条既有缺陷，再建 `SHIPPED`/`AUTHORED` 闭集；`AUTHORED` 出厂默认**关闭**） | 序 74（已收口） | 报告 |
| 76 | GOAL-20261111-108 | 连续性 | **换接入商 + 可靠性 + 单模型与多模型两条腿**：接入 `http://192.168.101.9:8798/v1`，四个 `x0.00` 免费模型分工（`hy4free` 写作/执行、`hy4-preview-f` 评审 A、`hy4flash-exp4` 评审 B、`hy3` 备用）⇒ `(endpoint, model_name)` 三组互不相同、评审独立性**真成立**；`request_timeout_seconds` 120→300（实测长请求 99.8/76.1/78.4s、一条 120.1s 超时 ⇒ 阈值卡在悬崖边）；四处**静默停住**可达路径收口（`phase_runner` 的五个 spec helper 无异常保护、`with_review_outcome` 在 resume 上必抛、合约 `max_attempts: 1` 让瞬时失败变终态、live harness 写死 `allow_localhost_endpoints=False`）；真跑一次十一相链。 | 序 75（已收口） | 复检 |
| 77 | GOAL-20261111-109 | 深度+质量 | **配对消融让「内容采纳」成为可判形态（试点计划域 k=3）**：新建 `comparison_digest.py`（剔除 `run_id`/`frozen_at` 的 run 级可比键）+ `ablation.py`（只差一个 slot 的两臂）+ `output_readings.py`（计划正文的可数读数）+ `tools/ablation_report.py`（k×2 读数表 + `MIN_CORPUS=3` 拒绝门）。阶梯「计划」行的 `下一级` 改判为「**X 的存在使输出读数分布发生位移**」——判分布位移，**不判「模型采纳了 X」**；其余三格 `下一级` 逐字不动。 | 序 76 | 计划 |
| 78 | GOAL-20261111-110 | 质量 | **证据矛盾的处置闭环**：检测与记账早已齐备（`content_conflict.py` 写入时 + `conflict_sweep.py` 存量 + 五态处置 + `ConflictResolution` + PG migration 023），缺的是「谁、依据什么消解」。新增 `arbitration.py` 三值闭集（`NEWER_WINS`/`SOURCE_TRUST_WINS`/`REQUIRE_HUMAN`，**默认 `REQUIRE_HUMAN`**）+ `POST /memory/{id}/conflicts/{other}/resolve` 路由。 | 序 76 | 证据 |
| 79 | GOAL-20261111-111 | 质量 | **面板判词从「某个模型认为」升级为「可核验的结构断言」**：`REFUTED` 的 rationale 必须指向**正文里真实存在的句子**（`S<n>` 或可被子串核验的原文片段）⇒ 判词本身可反驳。`NOT_JUDGED` 五项逐字不动、面板仍 advisory、**不宣称「叙述质量已判」**。 | 序 78 | 报告 |
| 80 | GOAL-20261111-112 | 深度 | **实验从「选择级」到「生成级」的启用面**：把 `W-4` 推完（`sandbox_required`/`path_prefix`/`max_seconds` 在 `tool_plane/resolver.py` 与 `preflight/policy_check.py` 也生效）+ `script_source: "authored"` 声明 + 具名安全 profile。**`AUTHORED` 出厂仍关闭**（`AUTHORED_ALLOWED_BY_DEFAULT = False` 逐字不动）。 | 序 79 | 实验 |
| 81 | GOAL-20261114-113 | 深度 | **记忆的最后一米**：机制完备但从未接线（组合根缺四行装配 ⇒ 200 个 run 库 `m12_memory` 全 0）。本轮接通写面 + 合约声明式导出（缺省不晋升、`gate.py` 一行不改、confidence 用 `Decimal` 绕开 canonical 的 float 禁令）+ condenser 护栏与只读测量（view events / prompt tokens）。 | 序 80 | 迭代 |
| 82 | GOAL-20261117-114 | 深度 | **配对消融从「机制」变成「读数」**：GOAL-109 的配对键在真实 run 上**永不相等**（例外表带冻结墙钟 `accepted_at`）⇒ 修成窄归一化 + 冻结快照携带可比键 + 补「读数→观测」采集器 + 单相消融台协议 + **k=3 两臂六次真实 run**（六次可比键逐字相同；四列中三列位移） | 序 77、81 | 计划 |
| 83 | GOAL-20261119-115 | 深度 | **复检在真实路径上第一次产出可归因读数**：建档实测 `dual_model_review_v1` 24 次全 FAILED **但全部来自 2026-10-20 单一 47 分钟窗口且换站后未重跑**；四类失败里**一半不是判负**（16 次评审收到**空产物**打 0.0 / 7 次 `MessageEvent` 崩溃 / 4 次重试耗尽 / 5 次拒冻不落事件）；「零成功」有一半是**设计**（任何「非通过」票即令 run 判失败，离线 e2e 断言它失败才算绿）。本轮：换站到 opencode `/inference/go`（只用四个零价模型）+ 四类缺陷各一条判据 + **三次真实双评审读数**（判读数不判终态）+ **advisory 并存读面**（硬门一行不改）+ 上游失败可重试性 + PRD 差距分析落树 | 序 82 | 复检 |
| 84 | GOAL-20261120-116 | 质量 | **第一次外部读数**：本仓此前**从未有过任何外部评测**（所有读数都是自评）。行业已有公开基准 **ResearchClawBench**（InternScience / MIT / 40 任务 × 10 学科）：agent 从**原始数据**产出 `report/report.md`，多模态 LLM 按 rubric 打分，**>50 = 达到已发表论文水平**、公开榜首 **34.89**。而本仓实验相是**三个白名单脚本**（`AUTHORED_ALLOWED_BY_DEFAULT = False`）、沙盒镜像就是 `python:3.12-slim`（无 numpy/pandas/scipy/matplotlib/h5py）、容器 `network none` ⇒ **不放开几乎必然零分**。本轮三阶：PRD 合并为单一权威（含防漂移判据）+ 基准适配器与**零基线读数** + AUTHORED profile 放行与科学栈镜像 + 扩到 3 任务 / ≥2 学科 | 序 83 | 复检 |
| 85 | GOAL-20261125-117 | 深度 | **全栈追赶**：建档依据 `docs/research/market-landscape-2026-11-21.md`（23 个系统）——本仓输在「生成」、赢在「验证」；画像 27 角色 / 11 agent / 29 协议 / 34 合约，能力 47 / 22 / 14，旗舰十一相只激活 8/27 角色，历史产出率 4/36，RCB 0 分且未产出，公开仓无 LICENSE。本轮按用户拍的 **A 全栈**编排：完成率基线（3 方向 × 5 次 = 15）→ 完成率 ≥70% → `reproducibility_auditor` 进旗舰链（审计员接线）→ 分析能力（科学栈镜像 + AUTHORED profile）→ RCB 非零 + 3 任务扩量 → AGPL-3.0 + 仓库描述 → 文献默认 3→20 + 全文开关 → `HypothesisSet`（含 migration）→ 收口 | 序 84 | 复检 |
| 86 | GOAL-20261129-118 | 深度 | **嵌套回路**：L3（program 推进）与 L1（任务重试）都在，缺中间那一层 —— 一个 run 内的「评估 → 改 → 再评」。实测：多轮唯一原语 `RoundLoop` 是**前向重复**（`converged_no_new_ids`、覆盖全部相、不可嵌套、产品零接线），`StopConditions.max_iterations` 编译后零消费，重问上限恰为一次。本轮：协议相 `on_result` 回边（五类编译期拒绝 + `worst_case_phases`）→ `iteration_audit`（判词逐字 + 改动清单）→ `phase.*` 带 `iteration` → 三层预算**同一本账**（零新 `ResourceType`）→ `W-12` 引用闭合走回边走通（`retmax=20`）→ `W-9` 重问枚举全部违约 → 同源 15 次读数 → 竞品回路对照 | 序 85 | 迭代 |
| 87 | GOAL-20261130-119 | 质量 | **回路的读数可信**：GOAL-118 的回路能跑，但读数不可复核 —— ① 26 行台账结论列全 `—`（`green=0`）而 `charter_parse` 仍读成「全绿」；② `iteration_audit.verdict_id` 拼成 `<run>:phase_rejection:…` 但**零记录**；③ 参考表取自**全部** tool evidence（19 条）而提示词只渲染 **12** 条 ⇒ 首跑必然「13..19 未引」，4 次成功**全部** `report:[1,2]` ⇒ 回边在**掩盖**编号不同源；④ 修订稿被拒却记成 `narrative unusable`。本轮先修同源（台账 / 判词 id / 编号 / 归因），再用 **15+15** 同 tier A/B 测 `max_iterations` 2 vs 3；`hungerg-free` 已允许、**不改配置** | 序 86 | 迭代 |
| 88 | GOAL-20261201-120 | 深度 | **活实验**：读数可信之后，墙是**能力** —— 会话工具面只读（`session_tool_support.py:43-74`），写/执行只有声明（`tool_providers.yaml:8-15` + `policy.yaml:85-91` 已放行带约束）；workspace 端口**没有写操作**、会话**从未持有租约**、容器固定 `/bin/sh -c`、一个 provider 只能绑一个工具名；实验只能从 4 个白名单**选**脚本；价目表存在但**空**；采集器只在结尾写盘；收口顺序仍写反（远端 119 仍停在未终态）。本轮：写/执行工具面（argv、沙箱、约束执行）→ authored 实验（计划块 `script_text` + `code_digest`）→ 能力-实现 fail-closed → 成本可读 → digest 别名 → 采集器断点 → 先终态再 push；`max_iterations` 默认 2→3（A/B 7/15→14/15） | 序 87 | 实验 |
| 89 | GOAL-20261201-121 | 质量 | **活实验的读数与迭代**：GOAL-120 只做了**存在性取证**（两次真跑），读面缺两格、失败脚本没有第二次机会 —— `tool-output:`/`tool-result:` 只带 `task:<id>` 来源而列表只认 evidence/task（`artifacts.py:75-88`）；实验 DTO 无 `code_digest`（`dto/experiments.py:15-24`）；实验失败是 `EXECUTION_FAILURE`（`experiment_task.py:155`）而回边闭集只接 `VALIDATION_FAILURE`（`protocols.py:196-205`）⇒ 模型看不到 stderr。本轮：`run:<id>` 来源 + 列表认它 → `code_digest` 进读面 → `experiment_failed` 触发 + 有界 stderr 判词 + `max_iterations=2` 的 plan 重入 → `iteration_audit` 覆盖 experiment 相 → **k=15（5×3）两列读数**（首跑 12/15 / 修复后 14/15）+ 失败分类 + 成本 | 序 88 | 实验 |
| 90 | GOAL-20261202-122 | 质量 | **提示词不重复、计划缺块可修**：GOAL-121 收口把两条只有真跑才暴露的缺陷登记为「本轮不修」—— ① **F-5**：`session_prompts.direction_prompt` 返回**已带标题**的段（`:57-61` → `render_direction_prompt`），`compose_prompt` 又用 `prompt_with_direction`（`retrieval_prompt.py:379`）渲染一次 ⇒ 标题与正文各两次；同文件另五段都走 `_section_of`（`:146-159`）认已渲染 `str`，只方向段没走，既有判据只判 presence/顺序不判次数；② **`W-33`**：计划缺 `experiment_design` 抛 `ExperimentDesignUnreadableError`（`design_from_plan.py:45-46` ⇒ 422）发生在**建 run 时** ⇒ run 不存在、回边救不了，占 k=15 的 1/15。本轮：方向段走 `_section_of` + `compose_prompt` 出口六标题唯一性守卫（参数化反证）→ 缺块改成 **plan 相验收判负**（可走回边，边界只留结构性拒绝）→ 退出码 0 也进判词 + `script_change` 改走 `supersedes` 链 → **k=15 三列**（首跑 / 修复后 / `design_block_repaired`） | 序 89 | 实验 |
| 91 | GOAL-20261202-123 | 质量 | **记账不再自指**：用户报「一直反复的提交代码」。两处**独立**成因（file:line 实测）：① **sha 自指** —— 判据其实**已允许**两段式（`goal_commit_chain.py:145-165` 豁免 HEAD、`:126-142` 按内容豁免 record-only；台账→日志是单向 `test_goal_ledger_covers_every_commit.py:174-190`），但**散文**没写「回填提交不列自己」（`README.md:117,194,167-174`）⇒ 执行者为让内容里的 sha 等于承载它的提交而反复 `amend`；② **见证覆盖整个 `.cursor/`** —— `run_m0_with_witness.py:53-79` 只排除见证自身两个路径，实测受判面 10,762 个文件（`.cursor/plans/**` 2,412 个）⇒ 收口时「翻终态 + 复检定稿」排在封存之后 ⇒ 必然再跑一次 16–20 分钟全量 m0。**另实测确认无 hook 在提交**（`.git/hooks/` 只有 sample；`snapshot_commit.py` 自陈不提交；`shell_guard.py` 反而禁 `git add -A`）。本轮：两段式与禁 amend 写进散文（含收口顺序前移）→ 死 sha 判据（HEAD 祖先 + 有界豁免）→ **两层见证**（m0 收窄到产品面 + 新增记录见证，射程须含「按行为覆盖记录面」的那些门） | 序 90 | 迭代 |
| 92 | GOAL-20261214-124 | 质量 | **真收口**：GOAL-123 的实现是真的（六个提交、复检通过、验证器 59/0），但**账是假的** —— m0 见证 `green False`、停在 `5bc52b24`（非 tip）、`tree_changed True`；记录见证 `pytest-tests-tooling exit 1`；**8 个提交未推**（origin 停在 `74d424e1`）。**根因是一条链**：`M0-WITNESS.in-progress` 里 `pid 51148` 早已不在（2026-12-02 23:23），而两处判据只判**文件在不在**（`test_m0_witness_matches_the_tree.py:42-50`、`test_record_witness_matches_the_tree.py:43,86`）⇒ **7 条判据 skip** ⇒ m0 从未重封 ⇒ `goal119` 旧断言读到 `green False` ⇒ 记录见证连坐。**另抓到假修法**：`test_free_model_only_policy.py:208` 让用户跑 `tools/refresh_free_model_catalog.py`，该文件不存在。本轮：孤儿标记加 pid 存活 + 陈旧判定（两处共用）→ 两枚见证都重跑到绿且覆盖当前树 → 补记 5 个未记账提交（不新增豁免、两段式、一次 push、回填 run id）→ 复验后端五条 → **实查刷新零价集合**（含 `muse-ember-1.1-free` / `subq-savant-1.4-free`，下架的逐个点名）→ 写刷新工具修假修法 | 序 91 | 迭代 |
| 93 | GOAL-20261214-125 | 质量 | **前端调用点覆盖 + 自托管交付（含两处阻断修复）**：用户要「后端所有功能前端均有展示 + 整包交付 + 安装引导」。**建档实测推翻两处初稿**：① 应用镜像**已存在**（`Dockerfile.python` / `.console` / `.postgres`），不需新建；② tag 级判据**近乎空转**（25 个 tag 里只有 `health`/`tasks` 会失败，两者都在白名单）。**真缺口**：现有门只判 `src/api/*.ts` 里有**同形字面量**，**连方法是否被调用都不判**（三个死方法照样过）⇒ 升级为**调用点判据**；白名单 5 条里 **3 条已有 client 方法**（缺的是调用点）⇒ 诚实化到 2 条；**6 个 tag 组**的 e2e 只断言通用 `console-main` ⇒ 每组补页面专属 testid。**两处阻断（用户点名必修）**：① `api` 只挂 `internal: true` 且 `research_edge` 关 masquerade、`loopback_proxy` 不支持 CONNECT ⇒ **到中转站必失败** ⇒ 自托管新建专用 egress 网络（不改验证栈）；② control 与 artifacts 有卷但 **workspace 没有卷**，缺省落只读根 ⇒ 写工具必拒 ⇒ 加卷并让 `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT` 与代码读的变量逐字对齐。另补根 compose + `install.sh`（依赖检查 + `.env.selfhost` 含遗漏的控制面 token + 幂等）+ README 安装节与安全边界。**不做**：全量打包验证（用户排除）、新建镜像、点击可达 e2e | 序 92 | 实验 |
| 94 | GOAL-20261215-126 | 质量 | **自迭代回路稳态、五条复核闭环与出网白名单**：用户点名五条问题逐条复核（file:line 实测）：① 写/执行工具绑定已有（`session_tool_support.py:80,82`）但两个旗舰协议一条都没声明（只有 `review` 相有 4 个读工具的面）；② 自有价表已生效但 `GET /runs/{id}/cost` 只有 `experiment` 维度、total `MONETARY_UNAVAILABLE`，且 `build_llm` 不传 rates ⇒ SDK telemetry 的 litellm 警告仍在；③ digest 别名已修，只剩截断摘要落回旧错误；④ pause/resume 代码已修但从未真命中暂停态；⑤ authored 只在专用协议可用，旗舰 `experiment_execution` 的 `experiment: {}` 能在无每 run acceptance 下跑 authored 设计块（`authorize_authored` 恒传 `authored_allowed=True`）。另接残余：重入断点（重入后缀 `@iteration` 键 + 内存 `BackEdgeState` ⇒ crash 恢复丢后缀）、`failed_phase` 归属、进程内出网白名单、点击可达 e2e、`.env.example` DSN + `install.ps1`、GOAL-099 三行占位符 + 见证 `started_at`。单轮合并 10 EC。**不做**：全量打包验证、StopConditions 零消费 / on_result.when 无生产者 / 面板交互 | 序 93 | 迭代 |
| 95 | GOAL-20261215-127 | 质量 | **科研 / 代码 / 编排能力大改**：在序 94 稳态之上抬一档。建档实测（file:line）：① 会话工具面 = 整份协议并集 − 本相 run-chain 排除（`session_tool_face.py:46-54`），写/执行只在旗舰 `review` 相可见 ⇒ 按相收紧 + 写/执行扩到 `plan`/`manuscript`/`submission`；② `classify_rejection` 认 `audit_incomplete`/`review_unavailable` 却全仓无生产者，`COMPLETE_THEN_JUDGE` 组末判负直接 fail 不进 L2 ⇒ 加 `review_rejected` 闭集 + 面板回边 + 真生产者；③ `StopConditions` 编译后零消费（W-6）、`RoundLoop` 产品零接线（W-7）⇒ 运行期消费 + 组合根注入；④ 只造 `europe_pmc`、无 fallback（W-46）、`plan_fallback` 死缝（W-1）⇒ failover + 降级点名 + LLM 回退；⑤ 实验脚本自备固定 seed 数据、`experiment_design` 无 data 键（W-4）⇒ `data_artifact` 真数据面 + 旗舰 authored + 多臂；⑥ 只有整文件 `workspace_write`、`code_execute` 不传 `cancelled` ⇒ 补读/追加/摘要入上下文 + 在途容器打断与租约撤销；⑦ `POST /runs` 同步在线程池（W-48）⇒ `async: true` 走 `READY` 队列 + 守护线程认领。单轮 12 EC。**不做**：全量打包验证、W-5 / W-13 / W-28 / W-39 | 序 94 | 迭代 |
| 96 | GOAL-20261217-128 | 质量 | **模型池刷新、Command Code 本地代理与并发加固**：① 零价集合实查刷新（`tools/refresh_free_model_catalog.py` 实查 `GET /models`；若 `muse-ember-1.1-free` 下架逐一点名退役；`allow_models` 与判据硬编码集合对齐；`AUTHORIZED_PAID_MODELS` 不动）；② 新增 `commandcode` endpoint 指向本地代理 `http://127.0.0.1:3425`（不连官方），`credential_ref: COMMANDCODE_API_KEY`（值只进 gitignored `.env`、不回显），模型闭集恰五个 `:free`（`commandcode-plan/recursive/flint-v1.1:free` 等），不绑 agent/profile/fallback；端点域判据改签写理由、默认拒 localhost 仍成立；③ 成本 `unpriced_v1` 根因 = API 夹具 `make_run_ready_deps` 写死 `unpriced_table()`（产品两组合根本来就有 `tier-20261201-v1`）⇒ 夹具改真实加载 + unpriced 用例显式注入 + live 断言 `tier-20261201-v1` 与 model 维度 `ESTIMATED`；④ `tools/gate_lock.py` 跨进程文件锁（`.cursor/runtime` 已 gitignored），两见证入口非只读路径取锁、第二窗口点名拒绝、陈旧锁接管；⑤ LLM 多级回退：按声明顺序逐候选各试一次、每候选一条 `FallbackAuditRecord`、全败点名、`session_switched` 仍 False；⑥ 检索熔断：复用 `packages/domain/circuit_breaker.py`，每 run 每 provider 失败达阈值进 `OPEN`、后续零请求记 `RETRIEVAL_OPEN_CIRCUIT`、成功重置；⑦ 异步队列 `RunQueueDispatcher` 支持 `workers>=2` 并行认领派发（原子性不变、不双跑、READY 可取消）；⑧ 证据 JSON + 验证器 `verify_goal128`。单轮 8 EC。**不做**：全量打包验证、Command Code 绑 agent、改 `AUTHORIZED_PAID_MODELS`、默认放行 localhost | 序 95 | 迭代 |
| 97 | GOAL-20261217-129 | 质量 | **回路界收紧与能力跃迁**：① W-5 最坏相数从 `基线 × (1 + Σk)` 改为 goto 感知上界 `基线 + Σ k×suffix(goto)`（旗舰 60→39），并用记忆化精确 DP 交叉验证；同步三处旧乘积公式注释与边界判据；② W-6 按相工具面兼容登记机械化：跨全部出厂协议断言会话面 ⊆ 绑定，`CHANGED_CRITERIA` 登记表逐条可验证，合成不兼容协议判红；③ 检索→下一轮问题：新增 `prior_retrieval` 读取器，同一 program 下一轮 `question` 相拿到上一轮检索报告有界摘录并进提示词，合约要求引用至少一条，两向按压；④ 实验修复回路：旗舰 `experiment` 相 `on_result(experiment_failed→plan, k=1)`（新界 48），shipped 执行失败归 `EXECUTION_FAILURE` 且判词带退出码与脱敏 stderr，重入后必须换一版；⑤ 执行面扩容：`RunQueueDispatcher` 认领与执行解耦，有界执行池（`execution_slots` 可配），排队期 pause/cancel 生效，读面给队列深度与在跑数；⑥ Command Code 接入：新增 `commandcode_free` profile（primary `crux-alpha`，fallback 其余四个）并接到非评审的 `research_fast.fallback`，评审 profile 不引用；⑦ 证据 JSON + 验证器 `verify_goal129`。单轮 7 EC。**不做**：全量打包验证、远程执行面、Command Code 接评审或主目标、改 `AUTHORIZED_PAID_MODELS`、默认放行 localhost | 序 96 | 迭代 |
| 98 | GOAL-20261218-130 | 质量 | **见证如实与 Agent 再跃迁**：先修 GOAL-129 收口时留下的红见证（`RECORD-WITNESS.json` `green: false`、`pytest-tests-tooling` exit 1；两条 README-only 远端提交 `79c0ae32` / `26129fec` 不在 `_UNTAGGED_EXEMPT`；末条 record-only 提交还手改了见证指纹与 head），再让科研系统更强：① 按既有先例一次性登记两条 README 提交、重跑记录见证拿真绿、加防手改判据；② 见证绿成为收口硬门（`standard_verdicts` 新增 `record-witness-is-green` / `m0-witness-is-green` 判词 + 判据钉住）；③ W-15 封顶值改用精确记忆化 DP（旗舰 32，闭式上界降为旁证读数）；④ 验收强制引用上一轮检索（`PRIOR_RETRIEVAL_CITED`：有 `prior_retrieval` 条目时 `research_question` 必须含至少一条标识符，无上一轮不适用带理由）；⑤ 判词改写下一轮立题（`PRIOR_REVIEW_ADDRESSED`：有可归因上一轮判词时必须引用一条锚点）；⑥ Command Code 五个 `:free` 模型只读 probe 工具调用 / 结构化输出，按实测补能力声明并经判定才进工具类 profile 候选（评审 profile 不引用）；⑦ 跨 run `data_artifact`（同 program 上一轮 run 制品 + digest 校验 + 跨 program 点名拒）；⑧ 证据 JSON + 验证器 `verify_goal130`。单轮 8 EC。**不做**：全量打包验证、重写已推远端历史、Command Code 接评审或主目标、改 `AUTHORIZED_PAID_MODELS`、默认放行 localhost | 序 97 | 迭代 |
| 99 | GOAL-20261220-131 | 质量 | **残余清零与用户旅程闭环**：先结清上轮四条残余（Command Code probe 重跑升格、W-14 更早轮次口径扩大、W-1/W-3/W-9/W-11 承接），再补齐用户旅程：① 多候选 idea 选择门（`hypothesis_ideation_v1` 落库 `HypothesisSet`、`GET /runs/{id}/hypotheses` 读面、审批可指定 `selected_id`、选中进深度分析相）；② 环境自检（只读探测宿主内存 / 磁盘 / CPU / GPU 显存 / 外网与镜像可达性 → `environment_probe` 制品 + 提示词槽位；外网不可达按声明镜像回退）；③ 协议级目标循环（`METRIC_TARGET_MET` 验收判据 + `BackEdgeWhen` 加 `target_not_met` + 生产者 + 有界 `max_iterations` + 重入换一版）；④ 程序级 goal target（`ResearchProgram` 可选指标 / 阈值 / 最大轮数，`advance_program` 判达标停 / 未达标续 / 超轮数 guardrail 点名）；⑤ 用户自定义 skill（`SkillSpec.instruction` + 用户目录扫描 + 提示词 SKILL 段，只声明能力不授权）；⑥ 学术源（arXiv + OpenAlex/Crossref provider + failover）；⑦ allowlist 网页搜索 / 抓取 + `figure.png` 插图管线 + 可选 `.tex` 导出；⑧ 收口证据 + 验证器 `verify_goal131`。单轮 10 EC。**不做**：全量打包验证、远程 / HPC 执行面、Command Code 接评审或主目标、改 `AUTHORIZED_PAID_MODELS`、放开 `network.public` deny、默认放行 localhost、新增域实体 / migration | 序 98 | 迭代 |
| 100 | GOAL-20261222-132 | 质量 | **引用闭环与实跑读数**：把引用双闭合的硬门改为「只列正文实际引用的文献并保留原编号、未引用记录记为 uncited 读数」（W-12，不再判负、越界与 `[0]` 仍拒）；引用质量失败归 `VALIDATION_FAILURE` 并带 `document` 归因；`weakest_link` 占位词过滤；W-14 在编排层强制 `retrieval_report` 与 `research_plan` 引用本 run 真实检索标识；arXiv 标识与元数据进参考文献；旗舰链 `direction_to_manuscript_v1` 单次真实 live run 并归档读数。**不做**：全量打包验证、k=15 / RCB 重跑、引用语义判据、远程执行面 | 序 99 | 检索 |

## 战役预算

- `max_goals`: 100
- `replan_every_goals`: 3

## 战役级核算（2026-10-22，序 61 触顶后扩表）

**触顶事实**：程序表 `max_goals` 原为 **60**，序号 **1…60 已全部登记**（序 60 是最后一行）。
按宪章「触顶即做战役级核算」规则，扩表前逐域实测是否仍有可验收缺口。

**扩表前预算读数**：`max_goals` 60、已用 **60** ⇒ **60/60 触顶**。
**扩表后预算读数**：`max_goals` 70、已用 **61**（本轮新增序 61）⇒ **70/61**。

### 逐域实测（七个域的 `下一级` 原文与可推进性）

`下一级` 列**逐字**取自本文件「科研能力阶梯」表（用 `tools/next_round_charter.py`
的解析原语 `charter_parse.ladder_matches` 读出，不是手抄）。

| 域 | `下一级` 原文（逐字） | 实测读数 | 可推进性 |
| --- | --- | --- | --- |
| **检索** | 检索改变下一轮问题（现检索词由**本轮**提出的问题决定；「检索结果驱动**下一轮**问什么」仍无判据） **→ 可降级 + 多跳一跳**（GOAL-20261215-127 EC-05）：主源瞬时失败按声明顺序回退第二源并落 `RETRIEVAL_FALLBACK`（证据指向实际使用的源）；两源都不可用 ⇒ 点名`RETRIEVAL_UNAVAILABLE`（不是无消息超时）；上一轮结果 ids 可派生下一跳参数。| 检索词由本轮问题驱动已判到（GOAL-089 真实 run）；**驱动下一轮**无判据、GOAL-20261215-127| **被同一未决取舍卡住**（见下） |
| **计划** | 计划改变下一轮问题（现计划**因检索而不同**已被判到；「计划产出驱动下一轮立题」仍无判据） | 计划因检索而不同已判到（GOAL-080/081）；**驱动下一轮**无判据 | **同一未决取舍** |
| **迭代** | 迭代改变下一轮问题（**战役级**已成立：每轮的 charter 由上一轮的残余 + 阶梯的下一级读出来，且读取器带九条拒绝臂与逐字节确定性；**产品内**仍无判据：「模型据上一轮结论提出新问题」被 GOAL-082 EC-04 的未决取舍卡住 —— 模型只做不可判的内容采纳，改判会假绿） **→ 停条件与回环运行期生效 + 异步入口**（GOAL-20261215-127 EC-03/04/09/10/11）：`StopConditions` 在重入前被消费（`max_iterations` 耗尽 / 预算触顶 ⇒ 点名拒重入）；配置面声明的 `RoundLoop` 进两组合根（`run.completed.rounds` 可读）；`POST /projects/{id}/runs` 支持 `async: true`（READY 立即返回、守护线程原子认领、可取消、不双跑）；暂停 / 取消在一个轮询周期内打断在途 `code.execute` 容器并撤销租约；主目标瞬时失败按声明候选回退一次且审计可读（会话中途不切模型）。| 战役级**本轮已自举成立**（见下）；产品内那一面同被卡住、GOAL-20261215-127| **战役级已闭合；产品内同一未决取舍** |
| **证据** | 跨记录的语义矛盾聚合（现只在**写入时**判「新提案 vs 现行记录」；「整个记忆库是否自相矛盾」仍无判据 —— 需全库扫描，属迁移面） | `detect_content_conflict` 只在写入时判；全库扫描零实现 | **有缺口，但属迁移面**（改 Canonical State 读面成本，需单独评估） |
| **复检** | 评审的判词驱动下一轮修订（现判到「两位判出不同结论且分歧可读」；「把分歧变成下一轮的修订指令」仍无判据 —— 需要把 advisory 接回立题/计划的输入面，属跨 run 机制） **→ 评审可判负并回边改稿**（GOAL-20261215-127 EC-02）：面板组末判负走`rejection_for` 命中 `review_rejected` 回边（先评完再判、判词逐字进重入提示词）；`audit_incomplete` / `review_unavailable` 有真生产者；旗舰 `review` 声明`on_result(review_rejected → plan, max_iterations 1)`；写/执行工具按相面扩到旗舰`plan` / `manuscript` / `submission`。| **实测（本轮）**：`dissent` / `advisory` 在 `packages/`·`services/`·`adapters/` 里除 `evaluation/panel_verdict.py` 自身与读面 `adapters/canonical/review_read.py` **零消费者**；`revision_directive` / `review_directive` / `directive_from_review` / `prior_panel` / `remediation` 五个词在产品三根 **全零命中**；四个提示词槽位（`direction` / `prior_knowledge` / `retrieval` / `review_material`）**没有一个**携带判词（`rg verdict` 在四个渲染器上零命中）、GOAL-20261215-127| **有缺口，且现在可推进**：判词已可归因、可聚合、分歧可读（GOAL-084…087/091），缺的只是「把它带进下一轮」这一个跨 run 通道 |
| **实验** | 实验设计本身由检索派生（参数与臂可由**计划内容**派生且已被真跑消费，也可由**本 run 的系统取得证据**派生且性质不可伪造；「真实 provider 的返回里带设计块」仍属 live 观察） **→ 实验接真数据 + 计划写脚本 + 多臂读面**（GOAL-20261215-127 EC-06/07）：`experiment_design.data_artifact` 按 digest 校验后写进沙箱 `/workspace/data/` 并设`EXPERIMENT_PARAM_DATA_PATH`（脚本有数据读数据、无数据回落既有确定性数据）；旗舰`experiment` 相接受计划撰写的脚本（双门照旧，`AUTHORED_ALLOWED_BY_DEFAULT` 仍 False）；多臂结果聚合进 run 读面。| 两个来源（`plan` / `retrieval`）**都已落地并被真跑消费**（GOAL-079/080/088）、GOAL-20261215-127| **已到头**（余项是 live 观察，不是结构缺口） |
| **报告** | 报告由模型撰写（现为确定性汇编；叙述质量无人判） | 汇编器确定性（`created_by="system:report-assembler"`）；叙述质量无判据 | **有缺口，可推进**（需新判据面，且要人判叙述质量 —— 射程大） |

### 为什么不是收兵（本轮扩表的**专属**理由）

用户指令给出的判据是：`tools/next_round_charter.py` 上一轮**刚落地**，而它自己的
`W-2` 明写「编号连续性是本轮新加的纪律，不是既有事实 ⇒ 读取器只适用于按新纪律写的
GOAL」。上一轮（GOAL-092）**就是按新纪律写的第一份**，但这件事**只有事后声称、没有
事前取证**：读取器从未在「被它自己生成过骨架的真实序列」上自举过 —— 若它在 GOAL-092
上拒绝或漏读，整条「战役级迭代」的闭环就只在合成树上成立。

**本轮实测读数（扩表前就跑了，不是事后补的）**：

```
$ uv run --frozen --no-sync python -B tools/next_round_charter.py \
    --root . --goal .cursor/plans/goals/GOAL-20261021-092-...md \
    --next-goal-id GOAL-20261022-093 --out <in-tree>
wrote .../GOAL-20261022-093-next-round-charter.md (sha256:419d9542…)
```

⇒ **自举成立**：`exit 0`、残余 **5 条（`W-1`…`W-5`，编号连续）**、阶梯命中「迭代」行、
CI 台账读到 17 行（8 success / 7 无 run / 2 判红）。这是「迭代」域**战役级**那一面
第一次在**真实序列**（读取器产出 → 真的写成下一份 GOAL）里闭合，而不是只在合成树上。

### 深度轴三行（检索 / 计划 / 迭代产品内）的阻塞判定（不变）

三行**同指一件事**（「改变**下一轮**问什么」），被同一个未决设计取舍卡住：GOAL-082 的
EC-04 已实测 —— 产品侧无缺口，模型侧**只做不可判的内容采纳**（三次 run 的
`duplicate_pairs` = 30 / 30 / 10），改判「内容采纳」会**假绿**。解除条件（DOI 式稳定短
标识 / 结构化「引用了哪条记忆」字段）都是**产品结构改动**，须用户拍板。
⇒ **在拍板前为这三行立项只会产出一轮走不通的 GOAL**（与上一轮核算同一判断，读数未变）。

### 结论与处置

- **扩表 `max_goals` 60 → 70**（一次 +10）。理由：**「迭代」域的战役级那一面尚未在真实序列
  自举**（见上，一条可由读数判定的闭合条件），而**「复检」域的 `下一级` 现在可推进**
  （实测：判词已可归因 / 可聚合 / 分歧可读，但四个提示词槽位没有一个携带它 ⇒ 跨 run
  通道本身不存在）。两项都是**本轮实测缺口**，且**序 61 已在新增之列**。
- **深度轴三行仍不登记**（不是漏）：被同一未决取舍卡住，理由是上一条。
- **证据域仍不登记**：全库扫描改变读面成本与 Canonical State 查询面，需单独评估。
- **实验域本轮改判为「已到头」**（此前列为候选 ③）：两个 `design_source` 都已落地并被
  真跑消费（GOAL-080 / 088），剩下的只是 live 观察 —— 它不再是一个**可验收的结构缺口**。
- **下一轮候选（按可推进性排序）**：① **复检 / 判词驱动下一轮修订**（前提全部就位，
  本轮立项）；② **报告 / 报告由模型撰写**（需新判据面 + 人判叙述质量，射程大）；
  ③ **证据 / 跨记录语义矛盾聚合**（迁移面，需单独评估读面成本）；
  ④ 检索 / 计划 / 迭代产品内那一面 —— 须先拍板。

## 战役级核算（2026-10-18，序 55 触顶）

**触顶事实**：程序表 `max_goals` 为 **55**，序号 **1…55 已全部登记** ⇒ 按宪章「触顶即做
战役级核算」规则，逐轴实测是否仍有可验收缺口。

**库存读数**：`.cursor/plans/goals/GOAL-*.md` 共 **89** 个，其中已收口 **88**、阻塞 **0**、
暂停 **1**（状态权威在各 GOAL frontmatter）。

### 逐域实测（七域 `下一级` 的现状）

| 域 | 下一级（逐字） | 实测读数 | 可推进性 |
| --- | --- | --- | --- |
| **检索** | 检索改变下一轮问题 **→ 可降级 + 多跳一跳**（GOAL-20261215-127 EC-05）：主源瞬时失败按声明顺序回退第二源并落 `RETRIEVAL_FALLBACK`（证据指向实际使用的源）；两源都不可用 ⇒ 点名`RETRIEVAL_UNAVAILABLE`（不是无消息超时）；上一轮结果 ids 可派生下一跳参数。| 检索内容已进提示词并经**真实 run** 证明模型引用全部检索标识；驱动**本轮**立题已被判到、GOAL-20261215-127| **被同一个阻塞点卡住**（见下） |
| **计划** | 计划改变下一轮问题 | 同上：计划因检索而不同已判到；**驱动下一轮**无判据 | **同一阻塞点** |
| **迭代** | 迭代改变下一轮问题 **→ 停条件与回环运行期生效 + 异步入口**（GOAL-20261215-127 EC-03/04/09/10/11）：`StopConditions` 在重入前被消费（`max_iterations` 耗尽 / 预算触顶 ⇒ 点名拒重入）；配置面声明的 `RoundLoop` 进两组合根（`run.completed.rounds` 可读）；`POST /projects/{id}/runs` 支持 `async: true`（READY 立即返回、守护线程原子认领、可取消、不双跑）；暂停 / 取消在一个轮询周期内打断在途 `code.execute` 容器并撤销租约；主目标瞬时失败按声明候选回退一次且审计可读（会话中途不切模型）。| 前序知识已送达立题会话、与读面逐字可核对；真实 run 上模型不引用 `memory_id`、GOAL-20261215-127| **同一阻塞点**（已实测：子串判据会假绿） |
| **证据** | 跨记录的语义矛盾聚合 | `detect_content_conflict` 只在**写入时**判「新提案 vs 现行记录」；全库扫描**零命中** | **有缺口，但属迁移面**（全库扫描 + 批量复核，改变 Canonical State 的读面成本） |
| **复检** | 评审真的用不同模型判出负 **→ 评审可判负并回边改稿**（GOAL-20261215-127 EC-02）：面板组末判负走`rejection_for` 命中 `review_rejected` 回边（先评完再判、判词逐字进重入提示词）；`audit_incomplete` / `review_unavailable` 有真生产者；旗舰 `review` 声明`on_result(review_rejected → plan, max_iterations 1)`；写/执行工具按相面扩到旗舰`plan` / `manuscript` / `submission`。| 已判到：配置不相交 / 判词可归因 / 同 phase 聚成一个小组 / 一位判负不取消同批且分歧逐票可读、GOAL-20261215-127| **有缺口，且现在可推进**：不再有结构阻塞（GOAL-086/087 已补掉两个前提） |
| **实验** | 实验设计本身由检索派生 **→ 实验接真数据 + 计划写脚本 + 多臂读面**（GOAL-20261215-127 EC-06/07）：`experiment_design.data_artifact` 按 digest 校验后写进沙箱 `/workspace/data/` 并设`EXPERIMENT_PARAM_DATA_PATH`（脚本有数据读数据、无数据回落既有确定性数据）；旗舰`experiment` 相接受计划撰写的脚本（双门照旧，`AUTHORED_ALLOWED_BY_DEFAULT` 仍 False）；多臂结果聚合进 run 读面。| `design_source` 只认 `"plan"`（其余取值**点名拒绝**）；检索证据的 run 作用域读取器**已存在**（`retrieval_context._retrieved_evidence`）、GOAL-20261215-127| **有缺口，且可推进**（同一形态的增量，不动既有判据） |
| **报告** | 报告由模型撰写 | 汇编器是**确定性**的（`created_by="system:report-assembler"`）；叙述质量**无人判** | **有缺口，可推进**：需要一个新的判据面（「报告段落由模型产出且带归因」），不与既有四节判据冲突 |

### 深度轴三行（检索 / 计划 / 迭代）的**阻塞判定**（不变）

它们**同指一件事**（「改变**下一轮**问什么」），而被同一个未决设计取舍卡住：
GOAL-082 的 EC-04 已实测 —— 产品侧无缺口，模型侧**只做不可判的内容采纳**，
而改判「内容采纳」会**假绿**（三次 run 的 `duplicate_pairs` = 30 / 30 / 10，且该词本就在
实验参数白名单里）。⇒ 解除条件是给记忆一个 DOI 式稳定短标识，或引入结构化的
「引用了哪条记忆」字段（均为产品结构改动）。**在拍板前为它立项只会产出一轮走不通的 GOAL。**

### 结论与处置

- **扩表 `max_goals` 55 → 60**（一次 +5）。理由：**质量轴三处缺口都可推进**，其中
  **复检域**是最小、最独立的一条（GOAL-086/087 已把它的两个结构前提补掉，剩下的只是
  判据面）。**不计为「为凑数扩表」**：缺口有本轮**实测读数**（见上表逐行），
  且**序 56 已在新增之列**。
- **深度轴三行不登记**（不是漏）：被未决设计取舍卡住，理由同上。
- **证据域暂不登记**：全库扫描改变读面成本与 Canonical State 的查询面，需单独评估
  （下一轮若扩表优先考虑它）。
- **下一轮候选（按可推进性排序）**：① **复检 / 两个模型真的判出不同判词**（前提已具备）；
  ② **实验 / 设计由检索派生**（读器已在）；③ **报告 / 报告由模型撰写**（需新判据面）。

## 战役级核算（2026-10-18，序 50 触顶）

**触顶事实**（核算当时）：程序表 `max_goals` 为 **50**，序号 **1…50 已全部登记**（`程序表` 50 行，seq 1–50）。
按宪章「触顶即做战役级核算」规则，逐轴实测是否仍有可验收缺口。

**库存读数（实测）**：`.cursor/plans/goals/GOAL-*.md` 共 **82** 个，
其中已收口 78 个、阻塞 3 个、暂停 1 个（**状态权威在各 GOAL frontmatter**，此处只报数量）。

### 逐轴实测

| 轴 | 阶梯里的 `下一级` 现状 | 结论 |
| --- | --- | --- |
| **连续性** | 全部七域的 `下一级` 都与「中断/恢复/交接」**无关**；连续性域的既有成果（死信恢复、续跑协同、覆盖矩阵）无未达成的下一级 | **无可验收缺口** ⇒ 不登记 |
| **深度** | **检索 / 计划 / 迭代** 三行的 `下一级` **同指一件事**：「改变**下一轮**问题」。已判到的是「本轮的立题因检索而不同」与「前序知识**送达**立题会话并被判可核对」；**没有**判据证明它驱动下一轮**问什么** | **有缺口**，但**被同一阻塞点卡住**（见下） |
| **质量** | **证据** =「内容级冲突检测」（现只校验声明完整性）；**复检** =「评审独立于生产者」（现共用同一模型画像）；**报告** =「报告由模型撰写」（现为确定性汇编，`created_by="system:report-assembler"`）；**实验** =「设计直接读检索结果」（现由计划内容派生） | **四处缺口都在**，各自「下一级」明确未达成 |

### 深度轴那处缺口的**阻塞判定**（不扩表的理由）

深度轴的下一级（检索/计划/迭代三行同指）**不是缺工作量，而是缺一个未决的设计取舍**：
GOAL-082 的 EC-04 已实测证明——

- **产品侧已无缺口**：提示词两段在场（302 + 595 字符）、与读面逐字对得上、空库按压成立；
- **模型侧**：`deepseek-v4-flash-vision` 在同一提示词里有两段来源材料时，只按「本次检索」
  那一段的标识写正文，对「前序知识」只做**不可判的内容采纳**；
- **判据侧**：改判「内容采纳」会**假绿**（三次 run 的 `duplicate_pairs` = **30 / 30 / 10**，
  且该词本就在实验参数白名单里 ⇒ 子串判据无法区分「采纳」与「自然用词」）。

⇒ 深度轴的推进**需要先拍板**：给记忆一个 DOI 式稳定短标识，或引入结构化的「引用了哪条记忆」
字段（两者都是**产品结构改动**，会改协议 / 读面契约）。**在拍板之前扩表只会产出一轮
「注定走不通」的 GOAL** —— 那不是「更近科研」，是凑数。

### 结论与处置

- **扩表 `max_goals` 50 → 55**（一次 +5）。理由：质量轴**四处缺口都在且互不阻塞**，
  其中**证据域的内容级冲突检测**是最小、最独立的一条（纯判断逻辑，不动协议与读面契约）。
  **不计为「为凑数扩表」**：缺口有本轮**实测读数**（`detect_content_conflict` /
  `conflicts_with` / `content_conflict` 三词全仓零命中；读面 `CONFLICTED` 只来自声明），
  且**序 51 已在新增之列**。
- **深度轴那处不登记**（不是漏）：它被一个**未决的设计取舍**卡住 —— 解除条件是给记忆一个
  DOI 式稳定短标识，或引入结构化的「引用了哪条记忆」字段（均属产品结构改动）。
  在拍板前为它立项只会产出一轮注定走不通的 GOAL。
- **下一轮候选（其余，按可推进性排序）**：
  1. **质量 / 复检域：评审独立于生产者**（声明面改动 + preflight 判据）；
  2. **质量 / 报告域：报告由模型撰写**（替换确定性汇编，射程大）；
  3. **质量 / 实验域：设计直接读检索结果**（与深度轴同源，部分依赖上面的拍板）。

> **预算核算（2026-10-14，新增序 45 时**触顶**）**：`max_goals` 原为 **45**，序号 **1…45 已全部登记**⇒ 按宪章「触顶即做战役级核算」规则，**逐轴实测**是否仍有可验收缺口：**报告轴** —— 全仓**无**人类可读研究报告的生成路径（会话交付物经 `redact_text` 后**截断 500 字符**，`deliverable.json` 是结构化 JSON；唯一的 markdown 写入者是沙箱实验脚本写进容器的中间产物）⇒ **有可验收缺口**。**⇒ `max_goals` 45 → 50（一次 +5）**。**不计为「为凑数扩表」**：缺口有本轮**实测读数**（见阶梯表「报告」行），且序 45 **已在新增之列**。
- `replan_every_goals`: 3

> **预算核算（2026-10-11，新增序 25 时**触顶**）**：`max_goals` 原为 **25**，序号 **1…25 已全部登记**（序 25 是最后一行）⇒ 按宪章「触顶即做战役级核算」规则，**逐轴实测**是否仍有可验收缺口：

> **质量轴** —— ① `W-2` 的**内容级**冲突检测：`detect_content_conflict` 与 记忆面上的 `conflicts_with` **均零命中** ⇒ 「两条记忆的说法矛盾」仍**不可判定**（序 22 只做了**声明面完整性**，声明是**人写的**）；② `CC-1` 冲突消解：`resolve_conflict` **零命中**；③ `BB-3`（链式取代的更深形态）仍登记未做。**⇒ 有可验收缺口**。

> **深度轴** —— ④ `Z-1` 的**混合式**：三条闸门声明（单点 / 条件式 / 多点）**互斥**（实测 `mutually exclusive` 在树）⇒ 「第 1、3 轮停，**且**判词为 X 时也停」**结构上做不到**。**⇒ 有可验收缺口**。

> **连续性轴** —— ⑤ `Z-3` 的**出口侧**：序 24 让等待面能判超期，但 `NudgeSink` / `notify(` / `dispatch_notification` / `escalate` **全零命中** ⇒ 信号**只能在被拉取时读**、**没有任何出口**；而同类 seam 的**先例已全在**（`TelemetrySink` + 组合根注入）。**⇒ 有可验收缺口（本轮触发内已把它登记为序 25）**。

> **三轴各有实测缺口** ⇒ 依规则 `max_goals` **25 → 30**（一次 +5）。**不计为「为凑数扩表」**：五项差距都有本轮**实测读数**（见上，逐条带命令）；且**序 25 已在新增之列**（不是先扩表再想题）。


> 更早的预算核算块已移入 [MAINLINE-2026-10-12-through-26.md](archive/MAINLINE-2026-10-12-through-26.md)（原文搬运）。

## 进展记录

（**只追加**。每个 GOAL 收口时追加一行；`RECHECK` 列必须是指向 `../rechecks/` 下真实文件的相对链接。）

| 日期 | GOAL | 一句话结论 | 能力域 | RECHECK |
| --- | --- | --- | --- | --- |
| 2026-12-23 | GOAL-20261222-132 | **引用闭环与实跑读数**：W-12 改为只列正文实际引用的文献并保留原编号、未引用记录记为 uncited 读数（不再判负；越界与 `[0]` 仍拒）；`ManuscriptQualityError` 归 `VALIDATION_FAILURE` 并带 `document` 归因（改稿为 `revision`）；`remarks_of` 过滤 `weakest_link` 占位闭集；W-14 在编排层强制 `retrieval_report` 与 `research_plan` 引用本 run 真实检索标识（`RETRIEVED_IDENTIFIER_CITED`，无证据不适用带理由）；arXiv 标识与元数据进参考文献；旗舰链 `direction_to_manuscript_v1` 单次真实 live run `bd005465-61cd-413e-9de7-f41542a69fac` `SUCCEEDED`（12 相全绿、手稿 20 引用闭合、无 uncited 行，归档 `evidence/GOAL-20261222-132-live-run/`）。 | 检索 / 报告 | [RECHECK-20261222-132](../rechecks/RECHECK-20261222-132-citation-closure-and-live-readout.md) |
| 2026-12-22 | GOAL-20261220-131 | **残余清零与用户旅程闭环**：Command Code probe 重跑可达（4/5 模型工具调用+结构化输出实测通过并升格，评审 profile 零引用）；W-14 更早轮次口径扩大（同 program 全部更早轮次可见）；多候选 idea 选择门（`HypothesisSet` 落库 + `GET /runs/{id}/hypotheses` + 审批指定 `selected_candidate` + 未知 422 / 无 store 503 + `deep_analysis` 相）；环境自检（真实宿主读数 → `environment_probe` 制品 + 提示词槽位 + 镜像回退三态）；协议级目标循环（`METRIC_TARGET_MET` + `target_not_met` 回边 + 有界 + 重入换一版）；程序级 goal target（`ResearchProgram.goal_target` 与 `STOP_RULE` 三态）；用户自定义 skill（`SkillSpec.instruction` + 用户目录扫描 + SKILL 提示词段，只声明能力不授权）；学术源 arXiv + OpenAlex（运行链专用 `session_exposed:false` + failover `(ncbi_eutils, arxiv)`）；allowlist 网页搜索/抓取（`web.search`/`web.fetch` + 越界重定向拒绝 + 有界截断，`network.public` 仍 deny）+ 插图管线（`figure.png` → canonical `figure` 制品 + 手稿 Figures 段，无图逐字不变）+ 可选 `.tex` 导出（ctex/xelatex，无 TeX 只产源码点名依赖不产假 PDF）。 | 检索 / 计划 / 实验 / 复检 / 迭代 | [RECHECK-20261220-131](../rechecks/RECHECK-20261220-131-residuals-and-user-journey.md) |
| 2026-12-18 | GOAL-20261217-129 | **回路界收紧与能力跃迁**：W-5 最坏相数改 goto 感知上界（旗舰 60 → 48，另登记精确 DP 32 的上界差额）；W-6 按相工具面兼容遍历 + 三条被改判据机械登记；上一轮检索报告经 `prior_retrieval` 进下一轮立题提示词（合约要求引用标识符、两向按压、run 作用域）；旗舰实验失败回计划改一版（判词带退出码与脱敏 stderr，重入换一版两臂）；异步队列认领与执行解耦（有界执行池、排队期重读 canonical、`GET /run-queue` 读面）；Command Code 五模型进非评审回退池（评审链排除、授权集合不动、代理 smoke 真跑通过）。 | 检索 / 实验 / 复检 / 迭代 | [RECHECK-20261217-129](../rechecks/RECHECK-20261217-129-loop-bounds-and-capability-leap.md) |

> 序 82、81 的进展记录已移入 [MAINLINE-2026-11-30-progress-113-114.md](archive/MAINLINE-2026-11-30-progress-113-114.md)（原文搬运，仅链接基准修正）。
> 序 86、85 的进展记录已移入 [MAINLINE-2026-12-01-progress-116-115.md](archive/MAINLINE-2026-12-01-progress-116-115.md)（原文搬运，仅链接基准修正）。
> 序 80 的进展记录已移入 [MAINLINE-2026-11-25-progress-112-only.md](archive/MAINLINE-2026-11-25-progress-112-only.md)（原文搬运，仅链接基准修正）。
> 序 79 的进展记录已移入 [MAINLINE-2026-11-18-progress-111-only.md](archive/MAINLINE-2026-11-18-progress-111-only.md)（原文搬运，仅链接基准修正）。
> 序 78 的进展记录已移入 [MAINLINE-2026-11-15-progress-110-only.md](archive/MAINLINE-2026-11-15-progress-110-only.md)（原文搬运，仅链接基准修正）。
> 序 73…76 的进展记录已移入 [MAINLINE-2026-11-13-progress-105-107-108-109.md](archive/MAINLINE-2026-11-13-progress-105-107-108-109.md)（原文搬运，仅链接基准修正）。
> 序 74 的进展记录已移入 [MAINLINE-2026-11-11-progress-106-only.md](archive/MAINLINE-2026-11-11-progress-106-only.md)（原文搬运，仅链接基准修正）。
> 序 72 的进展记录已移入 [MAINLINE-2026-11-07-progress-104-only.md](archive/MAINLINE-2026-11-07-progress-104-only.md)（原文搬运，仅链接基准修正）。
> 序 71 的进展记录已移入 [MAINLINE-2026-11-04-progress-103-only.md](archive/MAINLINE-2026-11-04-progress-103-only.md)（原文搬运，仅链接基准修正）。
> 序 67 的进展记录已移入 [MAINLINE-2026-10-28-progress-099-only.md](archive/MAINLINE-2026-10-28-progress-099-only.md)（原文搬运，仅链接基准修正）。

> 序 66 的进展记录已移入 [MAINLINE-2026-10-27-progress-098-only.md](archive/MAINLINE-2026-10-27-progress-098-only.md)（原文搬运，仅链接基准修正）。

> 序 65 的进展记录已移入 [MAINLINE-2026-10-26-progress-097-only.md](archive/MAINLINE-2026-10-26-progress-097-only.md)（原文搬运，仅链接基准修正）。

> 序 64 的进展记录已移入 [MAINLINE-2026-10-25-progress-096-only.md](archive/MAINLINE-2026-10-25-progress-096-only.md)（原文搬运，仅链接基准修正）。

> 序 63 的进展记录已移入 [MAINLINE-2026-10-23-progress-095-only.md](archive/MAINLINE-2026-10-23-progress-095-only.md)（原文搬运，仅链接基准修正）。

> 序 62 的进展记录已移入 [MAINLINE-2026-10-22-progress-094-only.md](archive/MAINLINE-2026-10-22-progress-094-only.md)（原文搬运，仅链接基准修正）。

> 序 61 的进展记录已移入 [MAINLINE-2026-10-22-progress-093-only.md](archive/MAINLINE-2026-10-22-progress-093-only.md)（原文搬运，仅链接基准修正）。

> 序 55 的进展记录已移入 [MAINLINE-2026-10-22-progress-091-only.md](archive/MAINLINE-2026-10-22-progress-091-only.md)（原文搬运，仅链接基准修正）。

> 序 58 的进展记录已移入 [MAINLINE-2026-10-21-progress-090-only.md](archive/MAINLINE-2026-10-21-progress-090-only.md)（原文搬运，仅链接基准修正）。

> 序 57 的进展记录已移入 [MAINLINE-2026-10-19-progress-089-only.md](archive/MAINLINE-2026-10-19-progress-089-only.md)（原文搬运，仅链接基准修正）。

> 序 48 的进展记录已移入 [MAINLINE-2026-10-18-progress-088-only.md](archive/MAINLINE-2026-10-18-progress-088-only.md)（原文搬运，仅链接基准修正）。

> 序 45 的进展记录已移入 [MAINLINE-2026-10-16-progress-077-only.md](archive/MAINLINE-2026-10-16-progress-077-only.md)（原文搬运，仅链接基准修正）。

> 序 40 的进展记录已移入 [MAINLINE-2026-10-14-progress-072-only.md](archive/MAINLINE-2026-10-14-progress-072-only.md)（原文搬运，仅链接基准修正）。

> 序 39 的进展记录已移入 [MAINLINE-2026-10-13-progress-071-only.md](archive/MAINLINE-2026-10-13-progress-071-only.md)（原文搬运，仅链接基准修正）。

> 序 38 的进展记录已移入 [MAINLINE-2026-10-13-progress-070-only.md](archive/MAINLINE-2026-10-13-progress-070-only.md)（原文搬运，仅链接基准修正）。

> 序 37 的进展记录已移入 [MAINLINE-2026-10-13-progress-069-only.md](archive/MAINLINE-2026-10-13-progress-069-only.md)（原文搬运，仅链接基准修正）。

> 序 36 的进展记录已移入 [MAINLINE-2026-10-13-progress-068-only.md](archive/MAINLINE-2026-10-13-progress-068-only.md)（原文搬运，仅链接基准修正）。

> 序 35 的进展记录已移入 [MAINLINE-2026-10-13-progress-067-only.md](archive/MAINLINE-2026-10-13-progress-067-only.md)（原文搬运，仅链接基准修正）。

> 更早的 23 条进展记录已移入 [MAINLINE-2026-10-12-through-26.md](archive/MAINLINE-2026-10-12-through-26.md)（原文搬运，仅链接基准修正）。
>
> 序 41 的进展记录已移入 [MAINLINE-2026-10-14-progress-073-and-revisions-42-only.md](archive/MAINLINE-2026-10-14-progress-073-and-revisions-42-only.md)（原文搬运，仅链接基准修正）。
> 序 24 的进展记录已移入 [MAINLINE-2026-10-12-24-through-29.md](archive/MAINLINE-2026-10-12-24-through-29.md)（原文搬运，仅链接基准修正）。> 序 42 的进展记录已移入 [MAINLINE-2026-10-13-progress-074-only.md](archive/MAINLINE-2026-10-13-progress-074-only.md)（原文搬运，仅链接基准修正）。

> 序 49…46 的进展记录已移入 [MAINLINE-2026-10-14-progress-078-only.md](archive/MAINLINE-2026-10-14-progress-078-only.md)（原文搬运，仅链接基准修正）。

> GOAL-20261018-082…085 的进展记录已移入 [MAINLINE-2026-10-18-progress-082-through-085.md](archive/MAINLINE-2026-10-18-progress-082-through-085.md)（原文搬运，仅链接基准修正）。

> GOAL-20261018-086 / 087 的进展记录已移入 [MAINLINE-2026-10-18-progress-086-through-087.md](archive/MAINLINE-2026-10-18-progress-086-through-087.md)（原文搬运，仅链接基准修正）。

> 序 60 的进展记录已移入 [MAINLINE-2026-10-21-progress-092-only.md](archive/MAINLINE-2026-10-21-progress-092-only.md)（原文搬运，仅链接基准修正）。

> 序 43 的进展记录已移入 [MAINLINE-2026-10-15-progress-075-only.md](archive/MAINLINE-2026-10-15-progress-075-only.md)（原文搬运，仅链接基准修正；**GOAL-20261027-098 EC-04 补链** —— 该文件此前完全没有宪章链接 ⇒ 它不参与「不漏 / 不重」判据，因为 `_archive_paths` 只取 `](archive/...)` 形态的指针）。

> **历史归档里的 10 条 4 格修订行**（表头 5 格）已**逐条登记**，处置 = **保留 4 格、不补**：那些行把「替换为」与「理由」写进同一格，且其中 5 份文件自声明不再改动 ⇒ 补第 5 格必须自定断句 = 往历史记录里编造列边界。登记表见 [SHORT-REVISION-ROWS.md](archive/SHORT-REVISION-ROWS.md)（双向判据：`tests/tooling/test_short_archive_revision_rows_are_registered.py`）。

> 序 118…128 的进展记录已移入 [MAINLINE-2026-12-23-progress-118-through-128.md](archive/MAINLINE-2026-12-23-progress-118-through-128.md)（原文搬运，仅链接基准修正）。
> 序 83…99 的修订条目已移入 [MAINLINE-2026-12-23-revisions-83-through-99.md](archive/MAINLINE-2026-12-23-revisions-83-through-99.md)（原文搬运，未改一字）。

## 修订记录

（**只追加**。程序表被替换或删除的行原样移入此节并保留原文；本节的链接**不得**造成断链。）

| 日期 | 序 | 被替换的行（原文） | 替换为 | 理由 |
| --- | --- | --- | --- | --- |
| 2026-12-23 | 100（收口） | （无替换：序 1…99 原文**全部保留**） | （无替换） | 序 100 = `GOAL-20261222-132`（**收口轮**，八条 EC 全落地）：W-12 只列被引用文献并保留原编号 + uncited 读数；`[0]` 与越界仍拒；引用质量失败归 `VALIDATION_FAILURE` + `document` 归因；`weakest_link` 占位过滤；W-14 `RETRIEVED_IDENTIFIER_CITED` 验收强制；arXiv 元数据进参考文献；旗舰链单次真实 live run `SUCCEEDED` 并归档；验证器/断言集在树；阶梯「检索」「报告」两域收录并改写下一级；残余 `W-1…W-6` 连续。 |
| 2026-12-23 | 100（新增） | （无替换：序 1…99 原文**全部保留**） | （无替换） | 序 100 = `GOAL-20261222-132`（**建档轮**，子 PLAN 已派生）：引用闭环与实跑读数。**建档实测**：① `validate_manuscript` 对「列了未引」的孤儿条目仍抛 `ManuscriptError`（`manuscript.py:169-174`），`render_references` 渲染全表；② `ManuscriptQualityError` 落 `EXECUTION_FAILURE` 且无 `document`（`report_task.py:187-206`）、`_assemble_v2` 只捕获 `ManuscriptError`；③ `[0]` 未被结构校验捕获；④ `remarks_of` 把 `weakest_link: "-"` 也做成不可比较评审点；⑤ `retrieval_report_from_the_run_chain` / `research_report_plan` 验收只有产物存在与覆盖，W-14 未强制；⑥ `reference_table` 标识只认 `pmid`/`doi`，`_authors` 无字符串 `authors`，无 `published`/`journal_ref` fallback；⑦ 旗舰链真实 live 证据停在 2026-12-02。单轮 8 EC；两项拍板（W-12 只列被引用文献并保留原编号 / 端到端 = 旗舰链单次 live run）。**不做**：全量打包验证、k=15 / RCB 重跑、引用语义判据、远程执行面、改默认策略。 |
| 2026-12-22 | 99（收口） | （无替换：序 1…98 原文**全部保留**） | （无替换） | 序 99 = `GOAL-20261220-131`（**收口轮**，十条 EC 全落地）：残余四项结清（Command Code probe 重跑升格、W-14 更早轮次口径扩大、W-1/W-3/W-9/W-11 承接）+ 用户旅程闭环（多候选 idea 选择门、环境自检与镜像回退、协议级与程序级 goal 有界循环、用户自定义 skill、arXiv/OpenAlex 学术源、allowlist 网页搜索/抓取、插图管线与可选 .tex 导出）；证据 JSON 十组读数，`verify_goal131` + 断言集在树；阶梯五域收录本 GOAL 并写入五域「下一级」；残余 W-1…W-22 连续。 |

> 序 82 的修订条目已移入 [MAINLINE-2026-11-25-revisions-82-only.md](archive/MAINLINE-2026-11-25-revisions-82-only.md)（原文搬运，未改一字）。

> 序 81 的修订条目已移入 [MAINLINE-2026-11-20-revisions-81-only.md](archive/MAINLINE-2026-11-20-revisions-81-only.md)（原文搬运，未改一字）。

> 序 80 的修订条目已移入 [MAINLINE-2026-11-19-revisions-80-only.md](archive/MAINLINE-2026-11-19-revisions-80-only.md)（原文搬运，未改一字）。

> 序 79 的修订条目已移入 [MAINLINE-2026-11-18-revisions-79-only.md](archive/MAINLINE-2026-11-18-revisions-79-only.md)（原文搬运，未改一字）。
> 序 78 的修订条目已移入 [MAINLINE-2026-11-15-revisions-78-only.md](archive/MAINLINE-2026-11-15-revisions-78-only.md)（原文搬运，未改一字）。
> 序 73 / 75 / 76 / 77 的修订条目已移入 [MAINLINE-2026-11-13-revisions-73-75-76-77.md](archive/MAINLINE-2026-11-13-revisions-73-75-76-77.md)（原文搬运，未改一字）。
> 序 74 的修订条目已移入 [MAINLINE-2026-11-11-revisions-74-only.md](archive/MAINLINE-2026-11-11-revisions-74-only.md)（原文搬运，未改一字）。
> 序 72 的修订条目已移入 [MAINLINE-2026-11-07-revisions-72-only.md](archive/MAINLINE-2026-11-07-revisions-72-only.md)（原文搬运，未改一字）。
> 序 71 的修订条目已移入 [MAINLINE-2026-11-04-revisions-71-only.md](archive/MAINLINE-2026-11-04-revisions-71-only.md)（原文搬运，未改一字）。
> 序 70 的修订条目已移入 [MAINLINE-2026-11-01-revisions-70-only.md](archive/MAINLINE-2026-11-01-revisions-70-only.md)（原文搬运，未改一字）。

> 序 70 的进展记录已移入 [MAINLINE-2026-11-01-progress-102-only.md](archive/MAINLINE-2026-11-01-progress-102-only.md)（原文搬运，仅链接基准修正）。

> 序 69 的修订条目已移入 [MAINLINE-2026-10-30-revisions-69-only.md](archive/MAINLINE-2026-10-30-revisions-69-only.md)（原文搬运，未改一字）。

> 序 69 的进展记录已移入 [MAINLINE-2026-10-30-progress-101-only.md](archive/MAINLINE-2026-10-30-progress-101-only.md)（原文搬运，仅链接基准修正）。

> 序 68 的修订条目已移入 [MAINLINE-2026-10-29-revisions-68-only.md](archive/MAINLINE-2026-10-29-revisions-68-only.md)（原文搬运，未改一字）。

> 序 68 的进展记录已移入 [MAINLINE-2026-10-29-progress-100-only.md](archive/MAINLINE-2026-10-29-progress-100-only.md)（原文搬运，仅链接基准修正）。

> 序 67 的修订条目已移入 [MAINLINE-2026-10-28-revisions-67-only.md](archive/MAINLINE-2026-10-28-revisions-67-only.md)（原文搬运，未改一字）。

> 序 66 的修订条目已移入 [MAINLINE-2026-10-27-revisions-66-only.md](archive/MAINLINE-2026-10-27-revisions-66-only.md)（原文搬运，未改一字）。
> 序 64 的修订条目已移入 [MAINLINE-2026-10-25-revisions-64-only.md](archive/MAINLINE-2026-10-25-revisions-64-only.md)（原文搬运，未改一字）。


> 序 63 的修订条目已移入 [MAINLINE-2026-10-23-revisions-63-only.md](archive/MAINLINE-2026-10-23-revisions-63-only.md)（原文搬运，未改一字）。

> 序 65 的修订条目已移入 [MAINLINE-2026-10-26-revisions-65-only.md](archive/MAINLINE-2026-10-26-revisions-65-only.md)（原文搬运；原文只有三格，搬入时按表头补足「被替换的行 / 替换为 / 理由」三列）。

> 序 62 的修订条目已移入 [MAINLINE-2026-10-22-revisions-62-only.md](archive/MAINLINE-2026-10-22-revisions-62-only.md)（原文搬运，未改一字）。

> 序 61 的修订条目已移入 [MAINLINE-2026-10-22-revisions-61-only.md](archive/MAINLINE-2026-10-22-revisions-61-only.md)（原文搬运，未改一字）。

> 序 59 的修订条目已移入 [MAINLINE-2026-10-22-revisions-59-only.md](archive/MAINLINE-2026-10-22-revisions-59-only.md)（原文搬运，未改一字）。

> 序 57 的修订条目已移入 [MAINLINE-2026-10-19-revisions-57-only.md](archive/MAINLINE-2026-10-19-revisions-57-only.md)（原文搬运，未改一字）。

> 序 54 / 55 的修订条目已移入 [MAINLINE-2026-10-18-revisions-54-through-55.md](archive/MAINLINE-2026-10-18-revisions-54-through-55.md)（原文搬运，未改一字）。


> 更早的修订条目已移入 [MAINLINE-2026-10-12-through-26.md](archive/MAINLINE-2026-10-12-through-26.md)（原文搬运，仅链接基准修正）。
>
> 序 25…34 的修订条目已移入 [MAINLINE-2026-10-13-revisions-25-through-34.md](archive/MAINLINE-2026-10-13-revisions-25-through-34.md)（原文搬运，仅链接基准修正）。
> 序 36 的一条修订条目已移入 [MAINLINE-2026-10-13-revisions-36-only.md](archive/MAINLINE-2026-10-13-revisions-36-only.md)（原文搬运）。
> 序 35 的一条修订条目已移入 [MAINLINE-2026-10-13-revisions-35-only.md](archive/MAINLINE-2026-10-13-revisions-35-only.md)（原文搬运）。
> 序 41 的一条修订条目已移入 [MAINLINE-2026-10-14-revisions-41-only.md](archive/MAINLINE-2026-10-14-revisions-41-only.md)（原文搬运）。
> 序 40 的一条修订条目已移入 [MAINLINE-2026-10-14-revisions-40-only.md](archive/MAINLINE-2026-10-14-revisions-40-only.md)（原文搬运）。
> 序 39 的一条修订条目已移入 [MAINLINE-2026-10-13-revisions-39-only.md](archive/MAINLINE-2026-10-13-revisions-39-only.md)（原文搬运）。
> 序 38 的一条修订条目已移入 [MAINLINE-2026-10-13-revisions-38-only.md](archive/MAINLINE-2026-10-13-revisions-38-only.md)（原文搬运）。
> 序 37 的一条修订条目已移入 [MAINLINE-2026-10-13-revisions-37-only.md](archive/MAINLINE-2026-10-13-revisions-37-only.md)（原文搬运）。


> 序 42 的修订条目已移入 [MAINLINE-2026-10-14-progress-073-and-revisions-42-only.md](archive/MAINLINE-2026-10-14-progress-073-and-revisions-42-only.md)（原文搬运，仅链接基准修正）。

> 序 52 的修订条目已移入 [MAINLINE-2026-10-18-revisions-52-only.md](archive/MAINLINE-2026-10-18-revisions-52-only.md)（原文搬运，仅链接基准修正）。

> 序 43 / 44（两条）/ 48 的修订条目已移入 [MAINLINE-2026-10-18-revisions-43-through-48.md](archive/MAINLINE-2026-10-18-revisions-43-through-48.md)（原文搬运，仅链接基准修正）。

> 序 49 / 52 / 54-55 的修订条目已移入 [MAINLINE-2026-10-16-revisions-49-through-55.md](archive/MAINLINE-2026-10-16-revisions-49-through-55.md)（原文搬运，仅链接基准修正）。

> 序 60 的修订条目已移入 [MAINLINE-2026-10-21-revisions-60-only.md](archive/MAINLINE-2026-10-21-revisions-60-only.md)（原文搬运，仅链接基准修正）。
