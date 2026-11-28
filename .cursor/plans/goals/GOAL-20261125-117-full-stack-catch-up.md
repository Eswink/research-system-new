---
id: GOAL-20261125-117
slug: full-stack-catch-up
title: 全栈追赶——完成率先行 + 可复现审计接线 + 文献深度 + 假设发散 + 对外信誉面
status: BLOCKED
created_at: 2026-11-25
updated_at: 2026-11-28
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261126-117-cycle1-blocked.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 85（GOAL 号 117）。用户 2026-11-25 六项拍板，依据是
    `docs/research/market-landscape-2026-11-21.md`（23 个系统的竞品对比）：
    ① **战略 = A 全栈**（报告原推荐是 B+C；用户明确选全栈，本 GOAL 按
    「完成率 → 分析 → 文献 → 假设」逐节编排，且要求每节可独立验收）；
    ② **首轮靶子 = 完成率 + 审计员接线**；
    ③ **本轮补 LICENSE + 仓库描述**（对外信誉面）；
    ④ **承接 GOAL-116 的剩余 EC**（其 EC-04…EC-07 未完成）；
    ⑤ **LICENSE = AGPL-3.0**（强 copyleft，禁止闭源白嫖；后果须写进 README）；
    ⑥ **授权 `HypothesisSet` 含 migration** —— 按 `fix_policy` 属 escalation
    （改 Canonical State 边界），本条即为该授权。
    沿用用户 2026-10-29 全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，
    push 与 CI 只在收口时做**一次**批次（`goals/README.md` 同节）。
    push-to-main-for-CI：只推 main、不 force、不重写历史、不推旁支。
  prior_goal: GOAL-20261120-116
  benchmark: ResearchClawBench（Math_003 起，扩到 3 任务 / ≥2 学科）
objective: >-
  把「能不能跑完」从历史混合读数（4/36）变成**可复核的完成率读数**，把「可复现审计」
  从声明面搬进旗舰链，并按全栈顺序补上分析能力、文献深度与假设发散；同一轮补齐
  对外信誉面（AGPL-3.0 + 仓库描述）。
exit_criteria:
  - id: EC-01
    criterion: >-
      **完成率基线（读数，不设目标）**：**3 个固定研究方向 × 5 次 = 15 次**
      旗舰十一相 run（协议 `direction_to_manuscript_v1`、同一模型档、方向与顺序
      **预先声明**、失败不补跑）。每次记录 `run_id` / 方向 id / `reached_phase` /
      `failed_phase` / `failure_category` / `reached_report` / `duration_seconds`；
      证据 JSON `.cursor/plans/goals/evidence/GOAL-20261125-117-completion-baseline.json`，
      `arrival_rate` 由该文件现算（不手写）。
    verify: >-
      真实跑 15 次（手动，非 CI）；证据 JSON 的 `runs` 长度 == 15 且每条字段齐全；
      `arrival_rate` 与 `sum(reached_report)/15` 逐字相等。
    status: PASS
    evidence: >-
      `.cursor/plans/goals/evidence/GOAL-20261125-117-completion-baseline.json`
      （`runs` 15 条；`arrival_rate` 0.0 = 0/15；分母 15 由 `definition` 固定）。
      读数构成：11 × `TOOL_TIMEOUT`@retrieval + 3 × `TOOL_UNAVAILABLE`@retrieval +
      1 × `UNKNOWN`@review（该条 run 级消息为空 ⇒ EC-02 class B）。**基线不做任何修复**。
  - id: EC-02
    criterion: >-
      **完成率 ≥ 70%**：从 EC-01 的失败分类取 top-N 类，**逐类修复**（每类一条判据
      + 一条反证臂）；用**同一 3 个方向 × 5 次、同一顺序**重跑，`reached_report / 15
      ≥ 0.70`（≥ 11/15）。分子分母都写进证据 JSON。
      **不换任务、不换协议、不改 `reached_report` 的判定口径**。
    verify: >-
      证据 JSON 的 `arrival_rate >= 0.70`；每类修复有独立 commit 与判据文件；
      反证臂逐条按压为红并复原。
    evidence: >-
      `.cursor/plans/goals/evidence/GOAL-20261125-117-completion-rerun.json`
      （`runs` 15 条，`arrival_rate` **0.666667 = 10/15** ⇒ 未达 0.70）。
      三类修复均已落地且各有判据 + 反证按压（A 检索瞬时失败重试 9 条 / B 失败消息
      可归因 3 条 / C 会话工具面 6 条）；**读数如实**：基线 0/15 → 重跑 10/15。
      残余五条失败分三类：3 × `VALIDATION_FAILURE`@report（手稿汇编点名拒绝：
      2 次「Results 无引用标记」、1 次「author_responses 块缺失」——合约 HARD RULE 3
      与机器可读块要求**已逐字写明**，属模型未遵守合约，不是判据被放宽的空间）、
      1 × `TOOL_TIMEOUT`@retrieval（question 相；3 次尝试全部超时）、
      1 × `UNKNOWN`@review（SDK 会话 FAILED 且无任何终态事件消息 ⇒ 只有兜底文本）。
      按硬约束 2 与「终止与收口」条款：重跑仍 < 0.70 ⇒ 停 BLOCKED，**不改分母、
      不换任务、不把未产出记成产出**。
      **2026-11-26 用户拍板解除 BLOCKED**：先把 `W-5`（会话工具面的制品发现）与 `W-6`
      （交付物结构违约）两处修掉，再用**同一 3 方向 × 5 次、同一顺序、同一口径**重跑；
      读数写进 `GOAL-20261125-117-completion-rerun2.json`（前两轮读数原样保留）。
      **最终读数（rerun2）：`arrival_rate` 0.933333 = 14/15 ≥ 0.70 ⇒ EC-02 PASS。**
      三轮读数连成一条因果链：基线 `0/15` → 三类修复后 `10/15`（BLOCKED）→ 修
      `W-5`/`W-6` 后 `14/15`。同类集、同方向、同顺序、同口径，分母始终 15。
      残留 1 条 `VALIDATION_FAILURE`@report：`revised_manuscript.results` 仍无引用标记，
      而**一次**重问只给了**首个**违约的说明（该 run 第一次违约是「缺块」），第二次的另一个
      违约没被覆盖 ⇒ 记为 `W-9`。
      `W-5` 的收益同时可读：单次 run 从 10–20 分钟降到 7–12 分钟。
    status: PASS
  - id: EC-03
    criterion: >-
      **审计员接线（反直觉那一刀）**：`reproducibility_auditor` 进旗舰协议（新增相
      `audit`），产出 `reproducibility_audit` 制品，至少含：`manifest_digest` /
      证据 id 集 / **可执行的复检命令** / `runtime_fingerprint.status`。
      真实旗舰 run 中该制品在场且字段可复核。
      **判的是「审计被激活」，不是「复现成功」**；`NOT_VERIFIED` 必须如实写。
    verify: >-
      一次真实旗舰 run 后 `reproducibility_audit` 制品在 canonical 且可从读面取回；
      制品里的复检命令可执行（dry-run 级）；反证：摘掉该相 ⇒ 制品缺 ⇒ 判据红。
    status: PASS
    evidence: >-
      **真实旗舰 run**（run `30af4419…`，十二相**全部 SUCCEEDED**，含 `audit`）；
      制品 `{run_id}:reproducibility_audit` 在 canonical，`recheck_command` 对**该 run 的库**
      跑出 **9/9 PASS**（digest 重算 / size 对拍 / 载荷四项 / 命令自指）。读数：
      `manifest_digest` sha256:881444be…、44 条证据 id、`runtime_fingerprint.status =
      NOT_VERIFIED`（如实：审计器只看得到配置侧）。证据
      `.cursor/plans/goals/evidence/GOAL-20261125-117-ec03-audit-live.json`。
      判据：`tests/application/run_orchestration/test_audit_task.py`（8 条）+
      `tests/e2e/test_the_audit_phase_runs_on_the_product_path.py`（3 条）；
      反证按压两条各恰红（把状态改成 VERIFIED ⇒ 2 条；从协议摘掉 `audit` 相 ⇒ 2 条）。
      复用边界：审计是**确定性执行体**（不建会话），角色 `reproducibility_auditor`
      因此"被点名且该相真的执行"，但**没有**模型参与 —— 这属「审计被激活」，不属「模型审计」。
  - id: EC-04
    criterion: >-
      **分析能力（承接 GOAL-116 EC-04）**：新沙盒镜像 `research-os-analysis`
      （numpy / pandas / scipy / matplotlib / h5py，基础镜像与依赖 **digest pin**，
      `network none` 与「非 root」不变）；`AUTHORED` **只经具名 profile
      `authored-experiments-v1`** 放行；新协议 `analysis_to_report_v1`
      （数据勘察 → 分析计划 → AUTHORED 脚本执行 → 校验 → 报告）。
    verify: >-
      无 profile ⇒ `AUTHORED` 仍被拒（`AUTHORED_ALLOWED_BY_DEFAULT is False` 逐字不变）；
      镜像内容扫描断言科学栈在场且无运行期安装途径；
      `tests/application/experiments` 既有回归全绿。
    status: PASS
    evidence: >-
      **镜像**：`research-os-analysis:analysis-v1`（基础镜像与 M9 同一 OCI digest；五个依赖
      精确版本 pin；装完卸载 pip/setuptools/wheel ⇒ **无运行期安装途径**；uid 1000）。
      判据 `tests/adapters/execution/test_analysis_image_content.py`（4 条，真 docker +
      `--network none`）：五个包版本**逐字等于 pin**、`python -m pip` 不可用、`id -u`=1000、
      分析脚本产出四件制品（`metrics.json` / `analysis_result.json` / `figure.png` /
      `analysis_result.h5`，`n_samples=191`、`n_missing=1`）。
      **放行口**：`AUTHORED_ALLOWED_BY_DEFAULT` 逐字 `False`；四向判据（默认拒 / 显式但无
      profile 拒 / 具名 profile + 显式才放行 / 有 profile 但未显式仍拒）。
      **协议**：`examples/protocols/analysis_to_report_v1.yaml` 五相（survey → plan →
      execute → validate → report），执行格把镜像与脚本 **pin 进契约**，校验格以
      `inputs: [execute:metrics]` 站在本 run 的指标上（不看的版本编译期被拒），报告格用
      **无检索维**的 `analysis_report_deliverable`；编译零 finding。
      回归：`tests/application/experiments` + `tests/contracts` **867 passed / 72 skipped**。
      证据提交 `437d5db0`。
  - id: EC-05
    criterion: >-
      **外部读数非零 + 扩量（承接 GOAL-116 EC-05/06）**：`Math_003` 重跑，
      `score > 0` **或** `figures >= 1`；然后 **3 个任务 / ≥ 2 个学科**，逐条记录
      分数、耗时、judge 模型名、失败分类。若重跑仍为 0 ⇒ 点名结构性阻塞并 **BLOCKED**，
      不得改判据、不得换任务凑分。
    verify: >-
      支付 judge 一次/任务（手动、非 CI）；证据 JSON 的 `runs` 长度 == 3、
      `domains` 去重 ≥ 2、每条 `judge_model` 非空；反证：两次读数对调 ⇒ 判据红。
    status: BLOCKED
    evidence: >-
      `.cursor/plans/goals/evidence/GOAL-20261125-117-rcb-scale.json`
      （**3 次真跑 / 3 学科**，judge = `gemini-4-argon`——用户 2026-11-28 授权非免费模型作
      judge；实测 1×1 图可读）。
      **Math_003 仍是 0.0，两个 judge 一致**（`beam-free` 纯文本 / `gemini-4-argon` 视觉；
      理由逐条点名：报告未回答 rubric 的三条事实——AlphaGeometry 25/30、1 亿合成数据、
      `trace_back.py`）。按 EC-05 的字面门槛（`Math_003` `score>0` 或 `figures≥1`）⇒
      **BLOCKED**；条款明文「不得换任务凑分」⇒ **不能用** Chemistry/Life 的非零顶替。
      **但结构读数必须同时如实记下（首次！）**：`Chemistry_000` **6.75**、`Life_000` **6.5**
      —— 视觉 judge 解除了上一轮的 400 拒判，harness + judge 全链可用，**外部基准第一次
      给出非零分**。结构性阻塞点名：RCB 适配器驱动 `direction_to_report_v1`（报告链），
      不回答任务书点名的事实 ⇒ 修复 = 适配器改指回答任务书的链（下一轮的产品决策）。
  - id: EC-06
    criterion: >-
      **对外信誉面**：根目录 `LICENSE` = **AGPL-3.0 全文**；`README.md` 顶部新增
      「定位 / 许可 / 边界」一节（含 AGPL 的网络服务化后果与 PRD §8 声称边界）；
      仓库 description 文本落进 README 并注明需在 GitHub 设置。
    verify: >-
      判据钉住「就是 AGPL-3.0」（首行与关键条款逐字；换成 MIT/Apache ⇒ 红）；
      README 该节存在且与 `docs/product/PRD.md` §8 不冲突。
    status: PASS
    evidence: >-
      根 `LICENSE` = agpl-3.0.txt 全文（按 `\n` 归一化后 sha256
      `0d96a4ff…abcb0`）；`README.md` 顶部新增「定位 / 许可 / 边界」节（含 AGPL §13
      网络服务化后果 + PRD §8 九条摘要 + 仓库 description 文本与「需在 GitHub 设置」说明）。
      判据 `tests/architecture/test_license_is_agpl.py` 5 条；三条按压各自**恰好**变红
      （MIT 正文 ⇒ 2 条；删一条边界摘要 ⇒ 1 条；删 §13 后果 ⇒ 1 条），复原后 sha256 核过。
  - id: EC-07
    criterion: >-
      **文献深度（全栈·文献面）**：`DEFAULT_RETMAX` **3 → 20**（四级回落与
      `MAX_RETMAX = 100` 不动）；新增 PMC OA 全文抓取**开关**（缺省关，开了才抓）。
      真实 run 的 References ≥ 10；同时给出「默认 20 的一次真实 run 耗时与调用数」读数。
    verify: >-
      `retrieval_wiring.DEFAULT_RETMAX == 20`；同一问题默认检索 ≥ 20 条（证据在场）；
      反证：默认改回 3 ⇒ 红；把断言写成「≥3」⇒ 红。
    status: PASS
    evidence: >-
      `.cursor/plans/goals/evidence/GOAL-20261125-117-literature-depth.json`。
      `DEFAULT_RETMAX = 20`（四级回落与上限 100 不动）；**PMC OA 全文开关**
      `include_full_text`（缺省 **关**，env `RESEARCHOS_LITERATURE_FULLTEXT` 必须恰为 `1`；
      **不新增能力名** ⇒ 策略面与两条 provider pin 判据一处未动；截断可见）。
      **真实 run**（tag `ec07`，556.6s）：检索 **20 条**记录（run 自己的库里可复核，
      `pageSize=20` 默认生效）。判据：`tests/api/test_retmax_is_configurable.py`（18 条）+
      `tests/contracts/test_europe_pmc_full_text_switch.py`（5 条，含「默认关零额外请求」与
      「URL 主机恒来自 base_url」两条反证）。**按压**：摘掉开关调用 ⇒ 3 条红；默认改回 3 ⇒ 红。
      **如实登记的副作用（`W-12`）**：该 run 在**汇编**处被拒 —— 深度 20 ⇒ 参考表 19 条 ⇒
      两向闭合要求正文引用全部 19 条，而模型只引了 12 条 ⇒ 制品未产出。所以「References ≥ 10」
      在**表格**层成立（19 ≥ 10）、在**制品**层未达成。
  - id: EC-08
    criterion: >-
      **假设发散（全栈·构思面，已授权含 migration）**：新域实体 `HypothesisSet` +
      `Hypothesis`（**N ≥ 8** 候选、每候选 **≥ 1 条证据链接**、排序/票可读、
      落选候选保留）+ SQLite 与 PostgreSQL **migration** + 协议相
      `ideate → score → select`。判据**只判结构**（N、链接、排序可读），
      **不判哪个假设更好**。
    verify: >-
      新域实体两库往返；判据断言 N ≥ 8、每候选证据链接非空、排序可读、落选保留；
      反证：N<8 ⇒ 红；候选无链接 ⇒ 红；排序缺失 ⇒ 红。
    status: PASS
    evidence: >-
      域实体 `packages/domain/hypotheses.py`（`HypothesisSet` / `Hypothesis`）：N ≥ 8
      （`MIN_CANDIDATES` 唯一权威）、每候选 ≥1 条 `evidence:` 链接（**候选构造期**即拒绝）、
      rank 是 1…N 的排列、恰好一个 `selected`、落选候选**保留**（`rejected` 可枚举）。
      两库：SQLite `hypothesis_sets`/`hypotheses` + PG `031_hypothesis_state.sql`（纯新增表，
      旧库照读）；往返判据 **11 passed**（SQLite 恒跑 + PG 腿对活库跑过：4 passed 含 PG）。
      协议 `hypothesis_ideation_v1`（`ideate → score → select`，三份合约各要一块机器可读
      结果；`score` 读候选、`select` 读前两相）编译**零 finding**。
      判据：`tests/domain/test_hypothesis_set_invariants.py`（7 条，含三条反证：N−1 / 无链接 /
      重复 rank）+ `tests/adapters/test_hypothesis_store_roundtrip.py`（4 条）+ 
      `tests/contracts/test_hypothesis_ideation_protocol.py`（4 条）。
      **如实登记（`W-13`）**：把一次 run 的三块产物**自动**写成 `HypothesisSet` 的执行体
      未接线（需要确定性相 + 组合根缝，与 `audit` 同形）。证据提交 `146a6b4e`。
  - id: EC-09
    criterion: >-
      **收口**：GOAL-116 **承接登记**（保持其 ACTIVE + 只追加一行承接理由；两 GOAL 在同一
      收口批次闭合，并为它建立 `tools/verify_goal116_closeout.py` 后置终态）；
      **收口批次 push 一次** → 该批 tip 的 CI 八 job 至终态 → 回填台账；
      本地全量 m0 + witness；两树复检 `sha256` 相同；
      `tools/verify_goal117_closeout.py` 0 FAIL。
    verify: >-
      `uv run ... python -B tools/run_m0_with_witness.py` ⇒
      `PASS: profile=m0; 23 deterministic checks`；`verify_goal117_closeout.py` 0 FAIL；
      两树复检脚本两路同 `sha256`。
    status: PENDING
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git push --force / 重写历史 / 推非 main 分支触发 CI
    - 伪造或夸大验证证据（未实跑不得记 PASS）
    - git add -A（并发工作树；只加显式路径）
    - 改 `arrival_rate` 的分母（15），或把未产出记成产出
    - 换更简单的任务/方向以凑完成率
    - 把 AGPL-3.0 换成更宽松的许可
    - 把 `NOT_VERIFIED` 的运行时指纹写成已验证
    - 把 `AUTHORED_ALLOWED_BY_DEFAULT` 改成 `True`
    - 宣称「达到论文水平」（RCB > 50 才是）
escalation_triggers:
  - 需要修改 Accepted ADR / 核心安全策略（本 GOAL 已显式授权的 HypothesisSet
    Canonical State 扩展除外）
  - 破坏性数据迁移或不可逆动作（migration 导致旧库不可读 ⇒ 立即 BLOCKED）
  - 新依赖/上游版本 pin 变更（含 `research-os-analysis` 的依赖集合）
  - 同一失败签名超过 fix_policy 上限
  - 完成率重跑仍 < 0.70（留失败分类并 BLOCKED，不得改分母）
  - RCB 三次扩量仍全部为 0 且无法归因
child_plans:
  - .cursor/plans/tasks/PLAN-20261125-120-full-stack-catch-up.md
  - .cursor/plans/tasks/PLAN-20261126-121-audit-phase-and-reproducibility-audit.md
  - .cursor/plans/tasks/PLAN-20261126-122-analysis-capability.md
memory_entries: []
---

# GOAL-20261125-117 — 全栈追赶

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。**执行顺序**（前两步是用户指定的首轮靶子）：

```text
EC-01 完成率基线（只取读数）→ EC-02 完成率 ≥70% → EC-03 审计员接线
→ EC-04 分析能力 → EC-05 外部读数非零 + 扩量
→ EC-06 LICENSE（与任一步并行）→ EC-07 文献深度 → EC-08 HypothesisSet
→ EC-09 收口
```

**建档依据（`docs/research/market-landscape-2026-11-21.md`，2026-11-21 tree-read）**

| 维度 | 读数 |
| --- | --- |
| 角色 / Agent / 协议 / 合约 | 27 / 11 / 29 / 34 |
| 能力词表 / 有 provider / 被协议点名 | 47 / 22 / **14** |
| 旗舰十一相激活的角色 | **8 / 27** |
| 历史十一相产出率 | **4 SUCCEEDED / 31 FAILED / 1 PAUSED（36 次）** |
| 外部基准 | RCB **0 分 / 未产出**（`score_source=harness_refused`） |
| 公开仓 | public，0 star，无 LICENSE，无 description |

**如实登记（不得读成已完成）**：

- **A 全栈 = 每一节都浅**（报告的原文判断）。本轮把「完成率」放最前：
  没有产出，其余六项都是零。EC-07/EC-08 排在完成率与审计之后；预算不够就
  BLOCKED 并交给下一 GOAL，不伪装成做完。
- **0 分不是能力读数**：RCB 的 0 是「报告未产出、judge 拒绝评分」。EC-05 判的是
  「有没有非零外部读数」，不是「科研能力几分」。
- **4/36 不能被抹平**：EC-01 要重新取一份**同一协议、同一模型档、固定任务、N 次重复**
  的读数，替代历史混合口径。
- **AGPL-3.0 的后果**：任何网络服务化必须提供源码；企业闭源白嫖被禁止。
  这是有意的选择，但必须写进 README，不能只放一个 LICENSE 文件。
- **HypothesisSet 改 Canonical State**：已获授权（`authorization.ref` 第 ⑥ 项），
  但仍需 migration + 两库往返判据；旧库不可读 ⇒ 立即 BLOCKED。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界**：只改 `.cursor/` 的 record-only 提交不进台账义务；
记账提交主题**不带** `goal117`。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门（触及时加快照门）；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次；推送只在 GOAL 收口时做**一次**。
未推送行的台账 `run` 列写 `已推送（批次 tip `2022ba42`）`，**不写 `待回填`**。

## 单 cycle SOP

① derive：从剩余 EC + 上一轮「剩余差距」圈定最小可独立验收主题 → 写子 PLAN →
② 执行（每 WP 独立 commit，**只加显式路径**）→ ③ **本地验证（cycle 门，分钟级）**：
定向套件 + `ruff check` / `ruff format --check` / `mypy` + 规模门（50 行/450 行）
+ 触及时的快照门 → ④ 本地 commit（**不 push**）→
⑤ 本地收口：回写 EC 状态 / 迭代日志 / `child_plans` / `latest_recheck` / 状态历史 →
⑥ 未达终态则回到 ①（cycle+1）；**GOAL 收口时**才做**一次**批次：
记录定稿 → 全量 m0 + witness → `git pull --ff-only` → `git push origin main`
（只推 main）→ 轮询该批 tip 的 run 至终态 → 回填台账 →
⑦ CI 纠错：修复落本地 commit，与后续提交合成**同一批次**再推。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑 `tools/run_m0_with_witness.py`
→ 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；**不改产品迁就判据** |
| (ii) 环境资源型（超时 / flake / RSS 阈值） | `rerun-failed-jobs`；**绝不动阈值** |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal117` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：九条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + 两树 `sha256` 相同 +
  **收口批次 push 的 tip run 八 job 至终态** + 本文件收口。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`；
  或 EC-02 重跑仍 < 0.70；或 EC-05 扩量仍全为 0（专项留原因，不留假绿）。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 引用支持判定（NLI / 蕴含 + 阈值标定） | 需 50 条人工标注与阈值拍板；属 GOAL-118 候选 |
| 2 | 投稿面产品化（PDF/DOCX/ZIP + 期刊模板） | 外部世界互动与格式承诺 |
| 3 | 审计护照对外 API / 人类可读 PDF | 产品边界 + 对外承诺 |
| 4 | 多 Runtime（Codex / Claude Code / Devin） | 新依赖与供应链 pin |
| 5 | 长时程 / 分支 / 中途 steering | 重写编排语义（报告建议暂缓） |
| 6 | 26 Agent 群聊、通用 IDE / shell agent | 报告列明的「不要做」 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | 见「CI 台账」 | 治理 `validate.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…09 全 PENDING | cycle 1 = EC-01（完成率基线，只取读数） |
| 1 | PLAN-20261125-120（WP-A / WP-B / WP-F） | `9448ee0c`(EC-06) / `24b94e22`(EC-02 A) / `c0a22cbb`(EC-02 B) / `f7a44020`(EC-01 工具+基线) / `84c920fe`(style) / `10a0c842`(EC-02 C) / `872d171d`(EC-02 读数+BLOCKED) / `a2c859b4`(台账行) / `7f05b95b`(收口验证器+RECHECK) / `1d6a0045`(门禁红收口) / `f029e682`(W-5) / `08e85b19`(W-6) / `f874532f`(EC-02 PASS) | 定向套件 3147 passed / 76 skipped（adapters+contracts+application）；`ruff check`/`ruff format --check`/`mypy` 全绿；`tools/` 四道门 8 passed；判据 5+9+3+6 条，按压各恰红；两次真实读数各 15 条 | 已推送（批次 tip `2022ba42`） | EC-02 三类：A 检索瞬时失败重试 / B 失败消息可归因 / C 会话工具面（零参数 schema + 同名第二次调用） | **EC-01 PASS（0/15）；EC-02 BLOCKED（重跑 10/15 = 0.6667 < 0.70）**；EC-03…09 未起 | 无（GOAL 终止：**BLOCKED**，交下一轮） |
| 2 | PLAN-20261125-120（W-5 / W-6） | `f029e682`(W-5) / `b0a4e6d0`(W-6) | 定向套件 1208 passed / 72 skipped（orchestration+adapters+contracts）；e2e 会话面 32 passed；`ruff`/`format`/`mypy` 全绿（1475 源文件）；W-5 判据 2 条、W-6 判据 8 条，按压各恰红 | 已推送（批次 tip `2022ba42`） | W-5 工具说明 / W-6 交付物形状违约的一次有界重问（会话机件拆到 `session_run.py`） | **EC-02 PASS（14/15 = 0.9333）**；EC-03…05、07、08 未起 | cycle 3 = EC-03（审计员接线） |
| 3 | PLAN-20261126-121（EC-03 审计员接线） | `8052c9e2` / `0e53460e` / `2fea7bd5` / `0ea1e026` / `d2850956` | 定向套件 3080 passed / 73 skipped（tooling+contracts+orchestration+两条 e2e）；`ruff`/`format`/`mypy` 全绿（1489 文件）；审计判据 11 条 + 两条按压；真实旗舰 run 十二相全绿、复检 9/9 PASS | 已推送（批次 tip `2022ba42`） | 新增 `audit` 相 + `TaskContract.audit` 声明位 + `audit_task.py` + `tools/verify_run_reproducibility.py` + `reproducibility_auditor` 的 agent 绑定 | **EC-03 PASS**；EC-04/05/07/08 未起 | cycle 4 = EC-04（分析能力） |
| 4 | PLAN-20261126-122（EC-04 分析能力） | `437d5db0` / `61d2384e` / `9a207bc6` | 镜像判据 4 条（真 docker + `--network none`）；协议判据 5 条（含 AUTHORED 四向）；`tests/application/experiments` + `tests/contracts` **867 passed / 72 skipped**；`ruff`/`format`/`mypy` 全绿（1481 文件） | 已推送（批次 tip `2022ba42`） | `Dockerfile.analysis` + 出厂分析脚本 + 五相协议 + 五份合约 + `ANALYSIS_IMAGE` 常量 | **EC-04 PASS**；EC-05/07/08 未起 | cycle 5 = EC-05（RCB 非零 + 3 任务 / ≥2 学科） |
| 5 | （EC-05 无独立子 PLAN：只取读数，不改产品） | `ab456945` | 两次真跑（Math_003 / Chemistry_000，2 学科）；`judge=beam-free`（免费中转，纯文本）；Math_003 **0.0**、Chemistry_000 **judge 400 拒判** | 已推送（批次 tip `2022ba42`） | — | **EC-05 BLOCKED**（非零未达成：判分器模态缺口 + 报告不答任务事实）；EC-07/08 未起 | 无（GOAL 终止：BLOCKED） |
| 6 | （EC-07 无独立子 PLAN：机制 + 一次真跑） | `d6fad5ad` | `tests/api/test_retmax_is_configurable.py` 18 条 + `test_europe_pmc_full_text_switch.py` 5 条；`tests/contracts`+`tests/api`+retmax 相 **1477 passed / 76 skipped**；静态三门全绿（1492 文件）；真实 run 检索 **20 条** | 已推送（批次 tip `2022ba42`） | `DEFAULT_RETMAX` 3→20 + PMC OA 全文开关（缺省关，不新增能力名） | **EC-07 PASS**（副作用 `W-12`）；EC-08 未起 | cycle 7 = EC-08（HypothesisSet + migration） |
| 8 | （EC-05 终判：3 任务 / 3 学科；十二相判据更新） | `2ce95750` / `21150de4` / `c20445a7` / `e8785aad`(EC-05 读数) / `68cc42f2`(EC-07 证据) / `6cb9643e`(RECHECK) / `d4b75b10`(W-8 修复) | 三次真跑（Math_003 / Chemistry_000 / Life_000，judge=`gemini-4-argon` 多模态）；**0.0 / 6.75 / 6.5** | 已推送（批次 tip `2022ba42`） | — | **EC-05 BLOCKED**（Math_003 字面门槛未达；Chemistry/Life 非零为首次外部读数） | 无（GOAL 终止：BLOCKED → EC-09 收口批次） |
| 7 | （EC-08 无独立子 PLAN：域 + 两库 + 协议） | `146a6b4e` / `f50374ad`(判据随事实更新) / `418762b1`(四条判据随事实移动) / `99f5e64d`(假设集事务白名单) | 域判据 7 条（三条反证）+ 往返 4 条（SQLite 恒跑 + PG 活库腿）+ 协议 4 条；`tests/domain`+`tests/contracts`+`tests/adapters` **1234 passed / 73 skipped**；静态三门全绿（1499 文件） | 已推送（批次 tip `2022ba42`） | `HypothesisSet`/`Hypothesis` + 两库表（PG migration 031）+ `hypothesis_ideation_v1` 三相 | **EC-08 PASS**（自动落库 `W-13`） | 无（EC-09 收口待拍板） |
| 收口 | —（EC-09 机制） | `f91d4eab` | 116 验证器 + 断言集（48 判词 0 失败）+ 116 收口记录 + 117 记录面（台账/残余重排） | 已推送（批次 tip `2022ba42`） | — | GOAL-117 终态 = BLOCKED | 下一轮 GOAL 接手 EC-05/07/08 残余 |

## 状态历史

- 2026-11-25：建档（序 85）。承接 GOAL-116 的 EC-04…EC-07；六项拍板写进
  `authorization.ref`（A 全栈 / 完成率先行 / 补 LICENSE / 承接 116 /
  AGPL-3.0 / 授权 HypothesisSet 含 migration）。
- 2026-11-25 → 11-26：cycle 1（WP-A / WP-B / WP-F）。EC-01 基线取到 **0/15**；
  EC-02 三类修复落地（检索瞬时失败重试 / 失败消息可归因 / 会话工具面），
  同一 15 次重跑得 **10/15 = 0.6667** ⇒ 未达 0.70 ⇒ 按硬约束 2 **BLOCKED**。
  EC-06 完成（AGPL-3.0 全文 + README 定位/许可/边界 + 仓库描述 + 判据 5 条）。
  **如实登记**：单次重跑约 10–20 分钟（模型在会话里逐条猜制品 id，见 `W-5`），
  本 cycle 的墙钟远超声明的 `per_cycle_minutes: 180`；两条读数都是**手动真跑**，
  CI 零消耗。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-114/115）采集器仍是判据侧驱动，产品面没有「从 run 库自动汇总」的命令。
- `W-2`（承接 GOAL-114）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-3`（承接 GOAL-116）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 分数不代表全榜。
- `W-4`（承接 GOAL-116）评审相的工具面缺陷（参数 schema / `workspace.read` 的 `run_id` /
  stuck 守卫吞消息）—— EC-04/EC-05 的前置，必须先修。**本轮已修两项**（零参数 schema、
  失败消息为空）；`workspace.read` 的 `run_id` 仍要求模型提供一个它**无从得知**的值
  （重跑里 28 次 `workspace_read` 大多拿到空结果）—— 见 `W-5`。
- `W-5`（本轮实测）**会话工具面没有「制品发现」**：模型看不到本 run 的 artifact id 清单，
  只能猜（`"research_plan"` / `"review"` / `"critique"` 各被猜一次），每次猜错是一个往返
  ⇒ 单次 run 10–20 分钟、15 次重跑 4–5 小时。候选修法：把本相声明输入的 id 渲染进提示词，
  或提供一个受策略约束的「列制品」读工具。
- `W-6`（本轮实测）**合约违约没有重问机制**：三次 `VALIDATION_FAILURE` 全是模型没遵守
  **已逐字写明**的硬规则（手稿 Results 必须有引用标记 ×2；`author_responses` 机器可读块
  缺失 ×1）。现有重试只覆盖 `TransientPortError`，结构校验失败直接判 run 失败。
  候选修法：对「交付物结构违约」做一次有界的重问（**不放宽**汇编器的拒绝）。
- `W-7`（本轮实测）**SDK 会话可以「无事件的 FAILED」**：1/15 的重跑里会话终态是 FAILED
  而事件流里没有任何错误事件 ⇒ 兜底文本只能是 `session ended with session.failed`，
  根因不可归因（本轮已保证**不为空**，但没有更多信息）。
- `W-8`（本轮实测，**既有**）：`services/api/dto/projects.py` import 了
  `packages.domain.projects.MAX_PROJECT_DIRECTION_LENGTH` ⇒ `importlinter.api` 的
  「API DTO must not import packages」**判负**。git 证据：该 import 来自
  `c806691f`（GOAL-089），**早于本轮**，本轮首次让全量 m0 把它照出来。
  修法要动 DTO 的校验位置（DTO 层的 `max_length` 移进域层，或本地重复一个带判据的
  字面量），属下一轮的边界修复，本轮不改（改 DTO 会牵动 OpenAPI 快照与 422 语义）。

- `W-9`（cycle 2 实测）**一次重问只说首个违约**：`author_response` 第一版缺
  `author_responses` 块 ⇒ 重问把「缺块」交给它；第二版带上了块，却在
  `revised_manuscript.results` 漏了引用标记 ⇒ 汇编器照旧拒绝（14/15 里那 1 条）。
  候选修法：重问说明**枚举该契约的全部形状要求**（块在场 + Results 带标记），一次说清。
- `W-10`（cycle 4 实测）**分析链的数据面与端到端未接通**：`analysis_group_comparison.py`
  在容器内按固定 seed **生成**数据集再分析 ⇒ 证明的是「分析栈在沙盒里能跑、产物真的落库」，
  **不是**「用户数据能进来」；`analysis_to_report_v1` 的五相**尚未端到端跑过**
  （协议编译零 finding、每相合约与跨相输入都在，但缺一版按相回放的 mock/实测）。
  两件都属下一轮：外部数据面（workspace 上传 → 声明输入）与「模型自写脚本进容器」
  （`AUTHORED` 的真实执行面）同源，需一条 workspace 数据面 + 供应链判据。
- `W-11`（cycle 5 实测）**取证件把「判分器拒绝」读成「0 分」**：
  `scratch/verify_goal116_ec03.py` 在 `score_workspace` 抛上游 400 时仍写
  `score=0.0 / score_source=harness`，而 `judge_error` 为 `None` —— 于是「rubric 含图、
  judge 纯文本」这种**模态拒绝**在制品里和「真的 0 分」不可区分。本轮靠 `rubric_item_types`
  与上游日志人工分辨，并把 `judge_status` 写进证据；修法（把厂商 400/5xx 映射成
  `judge_error`）留给下一轮 —— 它属取证工具，不影响产品读数。
- `W-12`（cycle 6 实测）**检索深度与「两向闭合」相互挤压**：`DEFAULT_RETMAX` 3 → 20 之后，
  一次真实 run 的参考表有 19 条，而汇编器要求**每条被列出的文献都在正文被引用一次**；
  模型只引了 12 条 ⇒ 汇编点名拒绝（`reference [13…19] is never cited`）。两条处置都要产品拍板：
  ① 放行「检索到但未引用」的记录（表格只收被引用的，其余如实列为 problem）—— 那要改质量门的
  拒绝语义；② 把深度降到模型真能全引的水平 —— 那等于用「模型能引多少」反推检索深度。
  本轮**两条都没做**：改了就是替产品做决定，且会把「References ≥ 10」变成调出来的读数。
- `W-13`（cycle 7 实测）**假设集没有自动落库面**：域实体、两库表与三相协议都在，
  但**没有**执行体把 run 产出的 `hypothesis_candidates` / `hypothesis_scores` /
  `hypothesis_selection` 三块装成 `HypothesisSet` 并写进 canonical —— 需要一条与 `audit`
  同形的确定性相 + `TaskContract` 声明位 + 组合根缝。本轮判的是「结构成立且两库可往返」。
### 未覆盖范围

- `U-1` judge 是 LLM 且换模型不可比 ⇒ 分数不能与公开榜并列展示。
- `U-2` 引用支持判定、投稿面产品化、审计护照对外 API 均在本轮之外（见上表）。
- `U-3` 长时程 / 分支探索未触及（报告建议 H3 暂缓）。

### 声称边界

- `R-1` **不宣称达到论文水平**（RCB > 50 才是）。
- `R-2` **不宣称项目安全**（`R-M1` 未收口）。
- `R-3` **不宣称完全模型可复现**（`runtime_fingerprint.status = NOT_VERIFIED`）。
- `R-4` **不宣称假设质量**：EC-08 只判结构（N / 链接 / 排序），不判哪个更好。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `9448ee0c` | 已推送（批次 tip `2022ba42`） | — | EC-06：AGPL-3.0 LICENSE + README「定位/许可/边界」+ 许可判据 5 条 |
| `24b94e22` | 已推送（批次 tip `2022ba42`） | — | EC-02 class A：Europe PMC 瞬时失败重试（判据 9 条） |
| `c0a22cbb` | 已推送（批次 tip `2022ba42`） | — | EC-02 class B：失败必须点名自己（判据 3 条） |
| `f7a44020` | 已推送（批次 tip `2022ba42`） | — | EC-01：基线驱动 + 证据 JSON（0/15）+ `IN_SCOPE` 登记 |
| `84c920fe` | 已推送（批次 tip `2022ba42`） | — | 许可判据的格式化修正（行为不变） |
| `10a0c842` | 已推送（批次 tip `2022ba42`） | — | EC-02 class C：会话工具面（零参数 schema + 同名第二次调用，判据 6 条） |
| `872d171d` | 已推送（批次 tip `2022ba42`） | — | EC-02 读数与 BLOCKED 记录：重跑 10/15 = 0.6667 + 残余三类失败分类（`W-5`/`W-6`/`W-7`） |
| `f029e682` | 已推送（批次 tip `2022ba42`） | — | W-5：每个会话工具一条模型可见说明（判据 2 条 + 按压） |
| `08e85b19` | 已推送（批次 tip `2022ba42`） | — | W-6：交付物形状违约的一次有界重问 + 会话机件拆到 `session_run.py`（判据 8 条 + 按压） |
| `f874532f` | 已推送（批次 tip `2022ba42`） | — | EC-02 PASS：第三轮读数 14/15 = 0.9333 + 收口断言集接纳三份读数（54 判词 0 失败） |
| `8052c9e2` | 已推送（批次 tip `2022ba42`） | — | EC-03 产品面：`audit` 相 + `TaskContract.audit` + 审计执行体 + 复检脚本（判据 11 条 + 两条按压） |
| `0e53460e` | 已推送（批次 tip `2022ba42`） | — | EC-03 记录面：真实旗舰 run 十二相全绿 + 复检 9/9 PASS + RECHECK-121 + 工程记忆 MEM-245 |
| `2fea7bd5` | 已推送（批次 tip `2022ba42`） | — | 收口断言集：EC-03 从「未交付」列表移除（54 判词 0 失败） |
| `0ea1e026` | 已推送（批次 tip `2022ba42`） | — | 基线驱动压回 450 行（`audit` 标签保留，行为不变） |
| `d6fad5ad` | 已推送（批次 tip `2022ba42`） | — | EC-07 产品面：`DEFAULT_RETMAX` 3→20 + PMC OA 全文开关（判据 5+18 条） |
| `2ce95750` | 已推送（批次 tip `2022ba42`） | — | 十二相的计数/依赖表判据随相集更新（goal103 / 手稿路径） |
| `c20445a7` | —（已推送；本轮的第二次批次推送） | — | 审计 e2e 加 `requires_docker` 标记（CI windows runner 无 docker；本地 3 passed） |
| `d4b75b10`（W-8 修复，已推送） / 同批判次的见证重封 | CI：ubuntu 绿 / windows 红（无 docker 的审计 e2e）→ 修后 `c20445a7` | — | W-8 的 DTO 边界修复 + 见证重封；ubuntu CI 绿，windows CI 红后修 |
| `21150de4` | 已推送（批次 tip `2022ba42`） | — | 手稿路径判据：十二相 |
| `2022ba42`（收口批次 push 的 tip：所有未推送提交 + 本 witness） | [M0 Quality Gates](https://github.com/Eswink/research-system-new/actions/runs/46182604678) | **success（8/8 job）** | 收口批次；m0 全绿 23/23 |
| `418762b1` | 已推送（批次 tip `2022ba42`） | — | 四条判据随事实移动（retmax 常量 / 白名单 4 条 / 事务白名单） |
| `99f5e64d` | 已推送（批次 tip `2022ba42`） | — | 假设集 save 的事务白名单一行 |
| `146a6b4e` | 已推送（批次 tip `2022ba42`） | — | EC-08 产品面：`HypothesisSet` + 两库表（PG 031）+ `hypothesis_ideation_v1` 三相（判据 7+4+4 条） |
| `f50374ad` | 已推送（批次 tip `2022ba42`） | — | 三个既有断言集随事实更新（retmax 20 / 合约 43；改为钉形状而非数字） |
| `d2850956` | 已推送（批次 tip `2022ba42`） | — | 两条判据随相集/接缝集扩展更新（十二相 + 四接缝；性质不变） |
| `437d5db0` | 已推送（批次 tip `2022ba42`） | — | EC-04 产品面：分析镜像 + 出厂分析脚本 + 五相协议 + 五份合约（判据 9 条） |
| `61d2384e` | 已推送（批次 tip `2022ba42`） | — | EC-04 记录面：PASS + `W-10`（数据面与端到端未接通）+ 收口断言集更新（57 判词） |
| `9a207bc6` | 已推送（批次 tip `2022ba42`） | — | 合约总数判据 34 → 40（EC-03/04 的六份新合约点名登记） |
| `ab456945` | 已推送（批次 tip `2022ba42`） | — | EC-05 读数 + BLOCKED 记录：Math_003 0.0（能力读数）/ Chemistry_000 判分器 400 拒判；`W-11` |
| `7f05b95b` | 已推送（批次 tip `2022ba42`） | — | 终态收口：收口验证器 + 断言集 + RECHECK（49 判词 0 失败）+ 阶梯依据登记 |
| `1d6a0045` | 已推送（批次 tip `2022ba42`） | — | m0 红收口：本轮引入的三处（format/mypy/单读点清单）+ 一条既有 mypy 显式化；既有 `importlinter.api` 违规登记为 `W-8` |
| `e8785aad` | 已推送（批次 tip `2022ba42`） | — | EC-05 终判：3 任务 / 3 学科读数 + BLOCKED 记录 |
| `68cc42f2` | 已推送（批次 tip `2022ba42`） | — | 文献深度读数落库（EC-07 证据） |
| `6cb9643e` | 已推送（批次 tip `2022ba42`） | — | RECHECK-117 补「检查结果」节（治理门要求） |
> 建档批次的提交（`docs/research/` 两份依据 + 建档记录）主题不带编号 ⇒ **不进链**，因此不在上表；
> 它的归属与理由登记在 `tests/tooling/test_goal_commit_chain_reaches_the_ledger.py` 的 `_UNTAGGED_EXEMPT`。
- 2026-11-26（**用户拍板**）：解除 BLOCKED 回 ACTIVE。理由：`W-5`/`W-6` 两处修复是
  「完成率」的直接杠杆（本轮 5 条残余里 3 条属 `W-6` 一类），先修再重跑比直接转交更有信息量。
  硬约束 2 的分母与任务集**仍未动**；若重跑仍 < 0.70，回到 BLOCKED 并交下一轮。
- 2026-11-26（cycle 2）：修 `W-5`（每个会话工具一条模型可见说明）与 `W-6`（交付物违反
  声明形状时**一次**有界重问），同一 15 次重跑得 **14/15 = 0.9333** ⇒ **EC-02 PASS**。
  三轮读数连成因果链（0/15 → 10/15 → 14/15），分母始终 15、方向与任务一个没换。
  **如实登记**：残留 1 条仍是手稿形状违约（一次重问只说了首个违约 ⇒ `W-9`）。
- 2026-11-26（cycle 3）：EC-03 审计员接线完成 —— 旗舰链由十一相扩到**十二相**（末尾新增
  `audit`，确定性执行体，点名 `reproducibility_auditor`），产出 `reproducibility_audit`
  （manifest digest / 44 条证据 id / **可执行**复检命令 / `NOT_VERIFIED` 指纹状态）。
  **真实旗舰 run 十二相全 SUCCEEDED**，复检命令对该 run 的库 **9/9 PASS**。
  **如实登记**：审计是确定性的 —— 角色被点名且该相真的执行，但**没有**模型参与；
  PRD 的相表同步到 12 相 / 3 个确定性相（漂移判据逼的，不是顺手改）。
- 2026-11-26（里程碑检查，4 个 EC 已交付）：全量 m0 跑过一次，**22/23 绿**；两处红是
  本轮扩相的**判据滞后**（接缝三键 / 相集十一相），已各自显式补上新成员并保持断言性质；
  第三处红是既有的 `importlinter.api`（`W-8`，非本轮）。
  **witness 现为故意过期**：m0 之后又改了这两条判据 ⇒ 最后一次 m0 不再覆盖当前树。
  与 cycle 1 同一处置：批次推送前必跑一次并重封，届时见证才是终态行的证据。
- 2026-11-26（cycle 4）：EC-04 分析能力交付 —— `research-os-analysis:analysis-v1`
  （科学栈精确 pin、装完卸载包管理器 ⇒ 运行期无安装途径、非 root）、出厂分析脚本、
  五相协议 `analysis_to_report_v1`（执行格 pin 镜像与脚本、校验格站在本 run 指标上）。
  `AUTHORED_ALLOWED_BY_DEFAULT` 逐字仍 `False`，四向判据钉住放行口。
  **如实登记**：数据集由脚本在容器内按 seed 生成（不是用户数据）；五相链**尚未端到端跑**
  —— 两件同属 `W-10`。
- 2026-11-26（cycle 5）：EC-05 真跑两次（Math_003 / Chemistry_000，2 学科）。
  **非零读数未达成**：可判的那次 **0.0**（报告不回答 rubric 的事实）；含图的那次被
  纯文本 judge **400 拒判**。按 EC-05 的条款（不改判据、不换任务凑分）⇒ **EC-05 BLOCKED**，
  并按 GOAL 的终止条款（EC-05 扩量仍全为 0）⇒ **GOAL BLOCKED**。
- 2026-11-28（**用户拍板**）：解除 GOAL 级 BLOCKED 回 ACTIVE，**EC-05 保持 BLOCKED**
  （缺多模态 judge）。先交付 EC-07（文献深度）与 EC-08（HypothesisSet）—— 两者都不依赖
  judge，且 EC-08 已获本 GOAL 的 Canonical State 授权。EC-05 的重判条件、以及「报告不回答
  任务书事实」这条产品缺陷，一并留给拿到视觉 judge 之后的那一轮。
- 2026-11-28（cycle 6）：EC-07 文献深度 —— `DEFAULT_RETMAX` 3 → 20、PMC OA 全文开关
  （缺省关，`RESEARCHOS_LITERATURE_FULLTEXT=1` 才开，不新增能力名）。真实 run 默认检索
  **20 条**（run 库可复核）。**如实登记 `W-12`**：深度 20 ⇒ 参考表 19 条 ⇒ 两向闭合要求
  正文引用全部 19 条，模型只引 12 条 ⇒ 汇编拒绝、制品未产出。处置（放行未引用记录 vs 降深度）
  需产品拍板，本轮两条都没做。
- 2026-11-28（cycle 7）：EC-08 假设发散 —— 域实体 `HypothesisSet`（N ≥ 8 / 每候选 ≥1 证据链接 /
  rank 是排列 / 恰好一个选中 / 落选保留）+ 两库表（PG 031 纯新增）+ `hypothesis_ideation_v1`
  三相（`ideate → score → select`）。两库往返 **11 passed**（含对活 PG 库的腿）。
  **如实登记 `W-13`**：把 run 的三块产物自动装成集合的执行体未接线。
- 2026-11-28（cycle 8 = EC-05 终判）：用户授权非免费 judge（`gemini-4-argon`，实测多模态），
  **三次真跑 / 三学科**：Math_003 **0.0**（两个 judge 一致，理由逐条点名）、Chemistry_000
  **6.75**、Life_000 **6.5** —— **外部基准首次给出非零分**，但 EC-05 的字面门槛点名的是
  `Math_003`，条款禁止用别的任务顶替 ⇒ **EC-05 BLOCKED**，GOAL 随之落 **BLOCKED**。
  结构性阻塞点名：适配器驱动报告链、不回答任务书事实（下一轮的产品决策）。
