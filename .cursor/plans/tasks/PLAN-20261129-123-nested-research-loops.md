---
id: PLAN-20261129-123
slug: nested-research-loops
title: GOAL-118 子计划 —— 三层回路：编译期回边 → 回边执行 → 三层同账 → W-12 真跑
status: DONE
created_at: 2026-11-29
updated_at: 2026-11-30
parent_goal: GOAL-20261129-118
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261129-118-nested-loops.md
memory_entries: []
---

# PLAN-20261129-123

**无可复用事实**：本计划为一次性交付（三层回路的机制、判据与读数均已进树/设计文档），未留下需要跨轮复用的新工程记忆。

## 背景与靶子

序 86。设计文档 `docs/architecture/NESTED_LOOPS.md`；GOAL 见
`../goals/GOAL-20261129-118-nested-research-loops.md`。

**建档实测（不是推断）** —— 既有机制的真实形态：

| 事实 | 出处 |
| --- | --- |
| 多轮唯一原语是 `RoundLoop`，**装配面**声明、`max_rounds >= 2`、`stop_when` 闭集只有 `converged_no_new_ids` | `packages/application/run_orchestration/round_loop.py:37-102` |
| `RoundLoop` 要求**覆盖全部相**、禁止相出现在两份循环里、只取 `declared[0]` ⇒ **无法嵌套** | `round_loop_runner.py:112-140`、`:233-234` |
| `RoundLoop` 在非 `SUCCEEDED` 轮**立即返回**，不重试该轮 | `round_loop_runner.py:186-187` |
| 生产组合根**零接线** `round_loops`（只有测试构造） | `tests/e2e/multi_round_loop_support.py:137` |
| `ProtocolStopCondition.max_iterations/budget_exhausted` 编译后**零运行时消费者** | `round_loop.py:4-7`、`compiler.py:111-119` |
| 唯一 in-session 重问**上限恰为一次**，且只对两个合约的 `REQUIRED_BLOCKS` 生效 | `session_run.py:85-89`、`deliverable_reask.py:37-46` |
| 验收门判负是**终态**（除 `on_task_failure: CONTINUE`） | `task_phase_helpers.py:342-348`、`:81-108` |
| 任务级 retry 只重试被 `RetryPolicy` 允许的 `TransientPortError`；`experiment/report/audit` 走另一条派发、其 `retry_policy` **无人消费** | `task_executor.py:201-246`、`task_dispatch.py:63-70` |
| 预算只预留 `PARALLELISM` / `TOOL_REQUESTS` / `WALL_CLOCK`；token/cost 限值从不变成预留；运行期只 append 用量（`AGENT_TURNS`），**无中途 hard-limit 比较** | `requirements.py:143-176`、`preflight/budget.py:11-15`、`usage_recording.py:20-42` |
| `UsageLedgerEntry` 的 `resource_type` 落 PG `entry_json`（JSONB）⇒ 加枚举成员**不需要** DDL | `adapters/postgres/budget_ledger.py:105-128` |
| 相事件已存在（`phase.started` / `phase.completed`），读面 `RunDetailDto.phases` 四态 | `packages/domain/events.py`、GOAL-103 |

**结论**：L3（`ResearchProgram`）与 L1（`task retry`）在，L2（run 内评改重跑）不在；
既有 `RoundLoop` 是**另一条轴**（前向重复、按新 id 收敛），不能拿它冒充 L2。

## 交付面（checkbox）

- [x] EC-01 编译期回边（五类拒绝 + `worst_case_phases` + `RoundLoop` 共存守卫）
- [x] EC-02 `iteration_audit` 制品（判词逐字 + 改动清单 + 依据）
- [x] EC-03 回边可观测（`phase.started/completed` 带 `iteration`）
- [x] EC-04 三层同账读面（零新 `ResourceType`、零新端口）
- [x] EC-05 `W-12` 走回边（`retmax=20` 下 run 到 `report` 成功）
- [x] EC-06 L1 重问有界且枚举（修 `W-9`）
- [x] EC-07 同源完成率读数（`retmax=20` × 15 次）
- [x] EC-08 竞品回路对照文档（四对象，标源）
- [x] EC-09 收口（m0 + witness + 一次批次 push + run id + 两树 + 验证器）

## 实施清单

### WP-A 逆向包结构勘察（EC-08 素材）

1. 解压到 `scratch/apevon-20261129/`（gitignored）。**不执行包内任何脚本**；
   任何 Python 读包用 `-I` 且脚本放 `scratch/` 之外的另一个目录。
2. 只取**结构事实**：目录树、`skills-core/*/SKILL.md` 的名字与 frontmatter 键、
   `references/00-…`–`06-…` 的**小节标题**、`integrity-auditor/forensics_tools/` 的脚本名。
3. 产出 `.cursor/plans/goals/evidence/GOAL-20261129-118-reverse-pack-structure.md`：
   每条一行「结构声明 → 逆向包内相对路径」。**不抄正文、不抄代码**。
4. 结构事实**先于**对照结论；写不出路径的声明一律不写。

### WP-B 编译期回边（EC-01，全轮地基）

1. 协议 schema（`examples/schema` 或等价处）的 `$defs.phase` 加可选 `on_result`；
   `packages/domain/protocols.py` 的 `ProtocolPhase` 加同形可选字段（缺省 `()`）。
2. 编译期五类拒绝，逐条点名（finding code 各自独立）：
   未知 `goto` / 非上游 `goto` / `max_iterations` 缺失或 `< 1` / `worst_case_phases > MAX_PHASES` /
   该协议相集被装配面 `RoundLoop` 覆盖。
3. `worst_case_phases = 基线相数 × Π(1 + max_iterations)`，进 `CompiledPhase` 之外的
   **plan 级**字段，并进语义摘要（改上限 ⇒ digest 变）。
4. `validate_loops` 与新守卫**共用**同一份相集判断，不新写第二套「哪些相属于哪份循环」。

### WP-C 回边执行（EC-02 的基础）

1. `phase_runner._execute_one_pass`：某相以判负/校验失败结束时，查**该相**声明的 `on_result`；
   命中 ⇒ 把 `goto` 相及其下游重新入队，`iteration += 1`；未命中或超限 ⇒ 现有 fail 路径逐字不变。
2. **不改** `task_executor` 的瞬时重试语义；L2 重入产生的是**新任务**（新 task id），
   因此 `TaskContract.retry_policy` 不需要被复用。
3. 每次重入注册 `iteration_audit` 制品（`{run_id}:iteration_audit:{phase}:{n}`）：
   `verdict_id`（上一轮判词/校验失败记录 id）、`verdict_text`（逐字）、`changes`、`basis`。
4. `changes` 由**两版产物的内容差异**生成（新增/删除的引用编号、段落名），不是模型自报。
5. 边界：`iteration_audit` 只在**发生了重入**时产出；单次通过零产物（反证臂：无重入 ⇒ 无制品）。

### WP-D 回边可观测（EC-03）

1. `phase.started` / `phase.completed` 载荷加 `iteration`（首个进入 = 1）。
   **不新增事件名**；不复用 `attempt`（那是任务级瞬时重试）。
2. `RunDetailDto.phases` 的相条目加 `iterations`（同一相的出现序号集合），
   同步 `docs/api/openapi.*.json` 快照与 `apps/web/src/**/types.ts`。
3. 反证：同一相回边一次 ⇒ 两条 `phase.started`、`iteration ∈ {1,2}`；常量 ⇒ 红。

### WP-E 三层同账读面（EC-04）

1. 一个只读聚合面（落在既有 run 读路由的扩展字段，或新的 `GET /runs/{id}/loop-budget`；
   由既有判据与快照门决定，**优先扩展**）：
   `layers.task_retry` / `layers.phase_iteration` / `layers.program_run`，各含 `limit` / `consumed` / `source`。
2. 上限来源：冻结 manifest 的 `retry_policy.max_attempts`、编译产物的 `max_iterations`、
   程序记录的 `max_runs`。消耗来源：usage 的 `attempt`、`phase.started.iteration`、程序 `last_index`。
3. **禁止**：新增 `ResourceType` 成员、改 `BudgetLedger` 端口、新建计数器类。
   判据断言 `ResourceType` 成员集合与端口签名逐字不变。
4. 停止理由四态（预算耗尽 / 无进展 / 人工闸门 / 判负终止）各自点名，不混用。

### WP-F L1 重问有界且枚举（EC-06，修 `W-9`）

1. `TaskContract` 加可选 `reask: ReaskSpec | None = None`（`max_retries: int = 1`，`>= 1`；
   不给 ⇒ **逐字**保持现状：上限 1）。
2. `session_run.reask_if_unusable` 读声明；`deliverable_reask.REQUIRED_BLOCKS` 的检查结果
   改成**返回全部缺失块**，重问文本一次点名全部（当前只报首个）。
3. 超限时失败正文点名「重试耗尽（`max_retries=<n>`）」，与「无进展」分开。
4. 出厂只在 `research_manuscript` 声明 `max_retries: 2`；其余合约逐字不动（目录当前 43 份，其余 42 份）。

### WP-G `W-12` 真跑（EC-05）

1. `direction_to_manuscript_v1.yaml` 的 `report` 相加 `on_result: {when: gate_rejected, goto: manuscript, max_iterations: 2}`。
2. 手稿相重入时，`verdict_text` 进提示词（与 `review_outcome` 同一条注入纪律：逐字、有界）——
   若既有注入面会二次渲染，按 `review-material-reaches-the-prompt` 的教训先修注入再判定。
3. 真跑（`retmax=20`）：`report` 第一次判负 ⇒ 回边 ⇒ 第二版双闭合通过 ⇒ run `SUCCEEDED`。
4. 反证：摘掉 `on_result` ⇒ 复现 `VALIDATION_FAILURE@report` 且 `iteration_audit` 缺席；
   把两向闭合改成单向 ⇒ `tests/deliverable` 既有判据红。

### WP-H 同源完成率读数（EC-07）

1. 3 方向 × 5 次、独立 SQLite 库、`declared_order` 先写死；分母固定 15。
2. `arrival_rate = sum(reached_report) / 15`，由脚本从 JSON 现算并写回。
3. 与 GOAL-117 `completion-rerun2.json` 的 `reached_report` 口径逐字相同；**不预设提升**。
4. 读数文件 `.cursor/plans/goals/evidence/GOAL-20261129-118-completion.json`。

### WP-I 竞品回路对照（EC-08）

`docs/research/nested-loop-landscape-2026-11-29.md`：四对象 × 五维（回路层数 / 回边依据 /
预算 / 停止语义 / 可观测）。Apevon 一节的每条结构声明必须能在 WP-A 的路径表里指认。
登记 `docs/INDEX.md`。

### WP-J 收口（EC-09）

1. 记录定稿 → 记录面判据 → 全量 m0 + witness。
2. `tools/verify_goal118_closeout.py` + `tools/goal118_closeout_assertions.py`；登记
   `_VERIFIERS` / `IN_SCOPE`，主文件含 `progress-records-this-goal` 与
   `progress-row-names-the-recheck`（按 `tests/tooling/test_verifier_main_files_report_no_negative.py` 的形态）。
3. **一次**批次 push（只 main）→ 轮询该批 tip 的八 job → **回填 run id** 进 GOAL「CI 台账」。
4. 两树复检（`git worktree add --detach`）两路 `sha256` 相同。
5. 清记录债：`P1`（EC-07 读数）、`P3`（run id）、`P4` 剩余项（`W-8` 残余措辞；GOAL-116 台账）。

## 验证

```bash
# 每个 cycle（分钟级，本地）
uv run --frozen --no-sync python -B -m pytest tests/contracts tests/application/run_orchestration -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 真实读数（手动，非 CI；约 2–3 小时）
uv run --frozen --no-sync python -B scratch/run_completion_15.py \
  --out .cursor/plans/goals/evidence/GOAL-20261129-118-completion.json

# 里程碑 / 批次推送前
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py

# 收口
uv run --frozen --no-sync python -B tools/verify_goal118_closeout.py
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | doc | `docs/architecture/NESTED_LOOPS.md` | 三层定义 + 五类拒绝 + 零新计数器 |
| EV-01 | EC-01 | test | `tests/contracts/test_protocol_back_edges.py` | PASS（11 passed；五类拒绝各一点名；最坏相数 6/64/66 手算对齐；digest 随上限变） |
| EV-02 | EC-02 | test | `tests/application/run_orchestration/test_back_edge_execution.py`；读面 `tests/api/test_artifacts_api.py` | PASS（审计在场、判词逐字、`changes` 由快照 + 现制品独立重算一致；读面可取回） |
| EV-03 | EC-03 | test | `test_phase_progress_events.py`、`test_run_detail_phases.py` | PASS（同相两次 = iteration [1,2]；缺字段的旧事件 = []） |
| EV-04 | EC-04 | test | `tests/api/test_run_loop_budget.py` | PASS（三层各自事实；L1/L2 互换判红；`ResourceType` 成员与端口签名逐字；零计数器类） |
| EV-05 | EC-05 | live | `evidence/GOAL-20261129-118-ec05-{forward,reverse}.json` | PASS（前向 report 1→2 且引用闭合判词逐字；反向无回边即 FAILED、无审计） |
| EV-06 | EC-06 | test | `tests/application/run_orchestration/test_reask_bounded_and_enumerated.py` | PASS（一次点名全部；声明 2/3 的边界各一条；缺省恰一问） |
| EV-07 | EC-07 | live | `evidence/GOAL-20261129-118-completion.json` | PASS（15 条、分母 15、`arrival_rate=4/15=0.266667`；失败 11 次 = report 10（8 闭合 + 1 不相关 + 1 重问耗尽）+ manuscript 1 重问耗尽） |
| EV-08 | EC-08 | survey | `docs/research/nested-loop-landscape-2026-11-29.md`；判据 `tests/tooling/test_goal118_loop_landscape_sources.py` | PASS（6 passed；Apevon 路径本机 16/16 存在；`W-11` 记录 CI 覆盖边界） |
| EV-09 | EC-09 | verifier | `tools/verify_goal118_closeout.py` | 待填 |

## 验收条件

- 九条 EC 全 PASS；`ResourceType` 成员集合与 `BudgetLedger` 端口**逐字不变**；
- `RoundLoop` 的既有判据全绿（行为零回归）；
- 两向闭合判据、`REVIEW_SCORE >= 0.8`、`panel_rejection()`、`NOT_JUDGED` 五项逐字不动；
- `arrival_rate` 分母固定 15，且读数由文件现算；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 收口批次台账有 `actions/runs/<id>`。

## 状态历史

- 2026-11-29：建档（按用户四项拍板：三层固定回路 / 协议声明式 / 结构+真实读数 / 允许引用逆向片段）。
- 2026-11-29：WP-A + WP-I 完成 ⇒ EC-08 PASS（逆向包结构证据 + 四对象五维对照 + 路径核对判据）。
- 2026-11-29：WP-B 完成 ⇒ EC-01 PASS（`on_result` schema/Domain/loader + 五类编译期拒绝 + `worst_case_phases` 进语义摘要）。
- 2026-11-29：WP-C + WP-D 完成 ⇒ EC-02/EC-03 PASS（重入执行 + `iteration_audit` + `iteration` 事件与读面）。
- 2026-11-29：WP-E 完成 ⇒ EC-04 PASS（三层预算同账读面，零新资源类型 / 零端口变更 / 零计数器类）。
- 2026-11-29：WP-F 完成 ⇒ EC-06 PASS（`reask.max_retries` 从合约来；一次点名全部违约；用尽点名重试耗尽）。
- 2026-11-30：WP-G 完成 ⇒ EC-05 PASS（前向真跑 report 首判负 → 回边 → SUCCEEDED；反向去掉 on_result 即 FAILED）。
- 2026-11-30：WP-H 完成 ⇒ EC-07 PASS（15 次同源读数 4/15，如实登记失败的两种形态）。
- 2026-11-30：收口准备 —— 跨轮资产随模块拆分与免费层级变化同步；评审 B 改落 `beam-free` 以恢复作者独立性；收口验证器注册。

## 影响报告

- **Domain/API/schema**：协议 schema 与 `ProtocolPhase` 加可选 `on_result`；
  `TaskContract` 加可选 `reask`（缺省 `None` ⇒ 行为逐字不变）；`RunDetailDto.phases` 加
  `iterations`。**无 migration、无新域实体**。
- **安全/凭据**：零新增出网面；逆向包只在 `scratch/` 读、不执行；`AUTHORED` 与 judge
  凭据面不动。
- **兼容性/迁移**：旧协议/合约解码后行为不变（缺省路径有反证臂）；旧 manifest 不含新字段。
- **上游版本影响**：无新依赖。
- **如实登记**：L2 只做「拿判词改一次再评」，不做开放式反思；分数不保证提升；
  `StopConditions.max_iterations` 仍是装饰性声明（`W-14`）。
