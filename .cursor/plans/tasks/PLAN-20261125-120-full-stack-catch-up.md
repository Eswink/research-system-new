---
id: PLAN-20261125-120
slug: full-stack-catch-up
title: GOAL-117 子计划 —— 全栈追赶（完成率 → 分析 → 文献 → 假设 → 信誉面）
status: IN_PROGRESS
created_at: 2026-11-25
updated_at: 2026-11-26
parent_goal: GOAL-20261125-117
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: null
memory_entries: []
---

# PLAN-20261125-120

## 背景与靶子

序 85。建档依据是 `docs/research/market-landscape-2026-11-21.md`（23 个系统）。

三条最关键的判断：

1. **声明面 >> 激活面**：27 角色旗舰只用 8；47 能力协议只点名 14；
   「构思 / 实验」组声明 8 / 有 provider 2 / 协议点名 0。
2. **最强的差异面没进旗舰链**：`reproducibility_auditor` 一次没被点名，
   而「双模型评审 + manifest + 证据链 + 编辑仪式」是 23 个系统里没有对手同时做到的。
3. **0 分不是能力读数**：RCB 的 0 是未产出报告（`harness_refused`），
   但 4/36 的历史产出率也不能被后来的几次成功抹平。

用户的六项拍板见 GOAL frontmatter `authorization.ref`。

## 交付面（checkbox）

- [x] EC-01 完成率基线：3 方向 × 5 次 = 15 次旗舰 run，逐相失败分类，`arrival_rate` 现算（读数 **0/15**）
- [ ] EC-02 完成率 ≥ 70%：top-N 失败类逐类修复 + 同一 15 次重跑（A/B/C 三类已修；重跑 **10/15 = 0.6667 < 0.70 ⇒ BLOCKED**）
- [ ] EC-03 审计员接线：`reproducibility_auditor` 进旗舰协议，产出 `reproducibility_audit`
- [ ] EC-04 分析能力：`research-os-analysis` 镜像 + `authored-experiments-v1` + `analysis_to_report_v1`
- [ ] EC-05 外部读数：`Math_003` 非零 + 3 任务 / ≥2 学科
- [x] EC-06 信誉面：AGPL-3.0 + README「定位/许可/边界」+ 仓库描述
- [ ] EC-07 文献深度：`DEFAULT_RETMAX` 3→20 + PMC OA 全文开关 + References ≥ 10
- [ ] EC-08 假设发散：`HypothesisSet` + migration + `ideate/score/select`
- [ ] EC-09 收口：GOAL-116 承接登记 + 批次 push + m0 + witness + 两树 + 验证器

## 实施清单

### WP-A 完成率基线（EC-01）

0. **先入档立项依据**：`docs/research/market-landscape-2026-11-21.md` 与 `.html`
   目前是**未跟踪文件**（只在工作树），`docs/INDEX.md` 已登记 —— 在建档批次里把这两份
   显式路径一并提交，否则本 GOAL 的「建档依据」在 git 里不存在。
1. 预先声明 3 个研究方向与 5 次顺序（写进证据 JSON 的 `declared_order`）。
2. 用同一协议 `direction_to_manuscript_v1`、同一模型档（当前四个零价模型）跑 15 次；
   每次一个独立 SQLite 库（照 `tests/e2e/manuscript_chain_live_support.py` 的形态）。
3. 逐次记录 `reached_phase` / `failed_phase` / `failure_category`；`failure_category`
   取域枚举（`packages/domain/enums.py` 的 `FailureCategory`），取不到就记 `UNKNOWN`。
4. `arrival_rate = sum(reached_report) / 15`，由脚本从 JSON 现算并写回。
5. **本步不修任何东西**——先取一份诚实的读数。

### WP-B 完成率工程（EC-02）

1. 从 WP-A 的 `failure_category` 直方图取 top-N（建议 3 类）。
2. 每类：根因 → 最小修复 → 一条判据 + 一条反证臂（逐字节复原）。
3. 同一 3 方向 × 5 次、同一顺序重跑，`arrival_rate ≥ 0.70`。
4. **禁止**：换更简单方向、改 `reached_report` 口径、把未产出记成产出。

### WP-C 审计员接线（EC-03）

1. `reproducibility_auditor` 进 `direction_to_manuscript_v1`：新增 `audit` 相
   （放在 `report` 之后或 `review` 之后，取决于依赖；相 id 与出厂面命名一致）。
2. 产出 `reproducibility_audit` 制品：`manifest_digest` / 证据 id 集 /
   可执行复检命令（模板化，带 `--run-id` 占位）/ `runtime_fingerprint.status`。
3. 判据：真实旗舰 run 后该制品在 canonical 且可从读面取回；复检命令可执行。
4. **边界**：`NOT_VERIFIED` 必须如实写；判的是「审计被激活」，不是「复现成功」。

### WP-D 分析能力（EC-04，承接 116）

1. `adapters/execution/sandbox/Dockerfile.analysis`：基于已 pin 的 `python:3.12-slim`，
   烘入 numpy / pandas / scipy / matplotlib / h5py（版本 pin 进 `UPSTREAM_COMPONENTS.yaml`）。
2. `services/api/executor_wiring.py` 增 `ANALYSIS_IMAGE` 常量，**不动**
   `DEFAULT_EXPERIMENT_IMAGE`。
3. `AUTHORED` 只经 `AUTHORED_SAFETY_PROFILE = "authored-experiments-v1"` 放行；
   `AUTHORED_ALLOWED_BY_DEFAULT` 逐字不动。
4. 新协议 `examples/protocols/analysis_to_report_v1.yaml` + 对应合约。

### WP-E 外部读数（EC-05，承接 116）

1. 先修 `W-4`（评审相三个工具面缺陷）：参数 schema 对真实模型可见 /
   `workspace.read` 不要求模型未知的 `run_id` / stuck 守卫失败消息非空。
2. `Math_003` 重跑：`score > 0` 或 `figures ≥ 1`。
3. 扩到 3 任务 / ≥2 学科；每任务记 judge 模型名与失败分类。
4. 仍为 0 ⇒ 点名结构性阻塞并 **BLOCKED**。

### WP-F 信誉面（EC-06）

1. 根目录 `LICENSE` = AGPL-3.0 全文。
2. `README.md` 顶部加「定位 / 许可 / 边界」：AGPL 的网络服务化后果、
   与 `docs/product/PRD.md` §8 一致的声称边界。
3. 仓库 description 文本落进 README，并注明需在 GitHub 设置（本仓不自作远端修改）。

### WP-G 文献深度（EC-07）

1. `services/api/retrieval_wiring.py`：`DEFAULT_RETMAX` 3 → 20（四级回落与上限 100 不动）。
2. PMC OA 全文抓取**开关**（缺省关）；开了才抓，且走既有出站策略。
3. 读数：同一问题默认检索 ≥ 20；References ≥ 10；给一次真实 run 的耗时/调用数。

### WP-H 假设发散（EC-08）

1. 域实体 `HypothesisSet` + `Hypothesis`（N ≥ 8、每候选 ≥1 证据链接、rank/votes）。
2. SQLite `SCHEMA_SQL` + PG migration；两库往返判据。
3. 协议相 `ideate → score → select`；落选候选保留。
4. 判据只判结构；**不判好坏**。

### WP-I 收口（EC-09）

1. GOAL-116 **承接登记**：保持其 ACTIVE，只追加一行承接理由；并为它建立
   `tools/verify_goal116_closeout.py`（终态 GOAL 必须有收口验证器），随本批一起收口。
2. `tools/verify_goal117_closeout.py` + `tools/goal117_closeout_assertions.py`；
   登记 `_VERIFIERS` 与 `IN_SCOPE`。
3. 记录定稿 → 全量 m0 + witness → 一次批次 push → 回填台账 → 两树复检。

## 验证

```bash
# 每个 cycle（分钟级）
uv run --frozen --no-sync python -B -m pytest <受影响套件> -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 里程碑 / 批次推送前
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py

# 收口
uv run --frozen --no-sync python -B tools/verify_goal117_closeout.py
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | survey | `docs/research/market-landscape-2026-11-21.md` | 23 系统；三项关键判断 |
| EV-01 | EC-01 | live | `.cursor/plans/goals/evidence/GOAL-20261125-117-completion-baseline.json` | **0/15**（11 TOOL_TIMEOUT + 3 TOOL_UNAVAILABLE @retrieval，1 UNKNOWN @review） |
| EV-02 | EC-02 | live | `.cursor/plans/goals/evidence/GOAL-20261125-117-completion-rerun.json` | **10/15 = 0.6667**（3 VALIDATION_FAILURE@report + 1 TOOL_TIMEOUT@retrieval + 1 UNKNOWN@review） |
| EV-03 | EC-03 | test | 旗舰 run + `reproducibility_audit` 制品 | 待填 |
| EV-04 | EC-04 | image | `adapters/execution/sandbox/Dockerfile.analysis` | 待填 |
| EV-05 | EC-05 | live | `.cursor/plans/goals/evidence/GOAL-20261125-117-rcb-scale.json` | 待填 |
| EV-06 | EC-06 | doc | `LICENSE` + `README.md` + `tests/architecture/test_license_is_agpl.py` | 5 passed；三条按压各恰好红 |
| EV-07 | EC-07 | live | 默认检索读数 | 待填 |
| EV-08 | EC-08 | test | `HypothesisSet` 结构判据 | 待填 |
| EV-09 | EC-09 | verifier | `tools/verify_goal117_closeout.py` | 待填 |

## 验收条件

- 九条 EC 全 PASS（EC-01 的零/低完成率是**合法读数**）；
- 完成率分子分母都写进证据，且分母固定为 15；
- `AUTHORED_ALLOWED_BY_DEFAULT` 仍为 `False`；`REVIEW_SCORE` / `panel_rejection` / `NOT_JUDGED` 逐字不动；
- AGPL-3.0 为唯一许可；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 收口批次 CI 八 job 终态。

## 状态历史

- 2026-11-25：建档（按用户六项拍板）。

## 影响报告

- **Domain/API/schema**：新增 `HypothesisSet` / `Hypothesis` 域实体与两库 migration；
  新增旗舰相 `audit` 与协议 `analysis_to_report_v1`。
- **安全/凭据**：judge 仍只评分、只在本机环境变量；`AUTHORED` 只经具名 profile。
- **兼容性/迁移**：migration 必须两库可往返；旧库不可读 ⇒ BLOCKED。
- **上游版本影响**：`research-os-analysis` 的依赖集合需登记；`retmax` 默认值变更影响
  成本与延迟，需给出实测读数。

## 阻塞记录（2026-11-26，已由用户解除）

EC-02 未达 0.70（10/15 = 0.6667）。按 GOAL 硬约束 2 与「终止与收口」条款停在此处：

- **不改分母**（仍是 15）、**不换任务/方向**、**不改 `reached_report` 口径**；
- 残余五条失败分三类，逐条写在 GOAL「残余」的 `W-5`/`W-6`/`W-7`；
- EC-03…EC-09 **未开始**；下一轮可直接从 `W-6`（交付物结构违约的有界重问）与
  `W-5`（制品发现）继续 —— 这两条是最可能把读数推过 0.70 的候选。
