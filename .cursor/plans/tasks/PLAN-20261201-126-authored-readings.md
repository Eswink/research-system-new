---
id: PLAN-20261201-126
slug: authored-readings
title: GOAL-121 子计划 —— 读面补全、k=15 成功率、失败脚本可改一版
status: DONE
created_at: 2026-12-01
updated_at: 2026-12-02
parent_goal: GOAL-20261201-121
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261202-121-authored-readings.md
memory_entries: []
---

# PLAN-20261201-126

## 背景与靶子

序 89。GOAL-120 交付了写/执行工具面与 authored 实验，但只做了存在性取证（两次真跑）。
本轮把「已有能力」变成可读、可修，**不加新能力面**。

**建档实测（file:line）**

| 事实 | 落点 |
| --- | --- |
| `tool-result` **没有 `source_refs`** | `packages/application/tool_plane/results.py:29-30,60-67`；`domain/artifacts.py:92` |
| 会话 `task_id` 是 `session-<conversation>` | `adapters/openhands/session_tool_invocation.py:130-135,168-177` |
| `ToolCallRecord` **无 run 归属** | `domain/tools.py:328-336`；`ports/tool_provider.py:30-49` |
| 列表只认 evidence + 投影 task 引用 | `services/api/routers/artifacts.py:75-88,110-118` |
| audit 的 `run:<id>` 约定 | `packages/application/run_orchestration/back_edges_runtime.py:226` |
| `code_digest` 缺在**主读面** | `services/api/dto/inspection.py:244-262`；行镜像 `dto/experiments.py:15-24`，字段在 `routers/experiments.py:203-205` 被丢 |
| 实验失败 = `EXECUTION_FAILURE`；docker 异常另计 | `experiment_task.py:150-169`；`docker_backend.py:102-109,134-135,203-226` |
| 失败在 gate 之前短路 | `phase_runner.py:430-433`；`phase_failures.py:106-122` |
| 判词只有 "execution failed"，退出码被丢 | `classification.py:24-29`；`experiments.py:79-106` |
| 回边闭集三值、只接 `VALIDATION_FAILURE` | `protocols.py:196-205`；`back_edges_runtime.py:113-127` |
| 判词进提示词是通用的、有界 8000 | `phase_rejection_prompt.py:17,22-37` |
| `rejection_for` 带 `document` | `back_edges_runtime.py:130-152` |
| `changes` 只 diff `run:` 来源 | `back_edges_runtime.py:194-206` |
| 重跑身份：实验 id 由 run 派生、plan 查找要求唯一 | `experiment_support.py:342-347`；`design_from_plan.py:163-190` |
| 旗舰协议最坏相数已 48 | `direction_to_manuscript_v1.yaml:344-353` |
| 既有采集器可复用 | `goal120_run_support.py:46-59,174-224`；`goal120_live_config.py:193-228` |

## 交付面（checkbox）

- [x] EC-01 工具输出读面（`run:<id>` 来源 + 列表认它 + 隐私分类）
- [x] EC-02 `code_digest` 读面（DTO + OpenAPI + types + e2e）
- [x] EC-03 k=15 两列读数
- [x] EC-04 代码迭代回路（`experiment_failed` + stderr 判词 + max_iterations=2）
- [x] EC-05 迭代可观测（`document=experiment` + 脚本 digest）
- [x] EC-06 记录与收口
- [x] EC-07 成本读数

## 实施清单

### WP-A 工具输出读面（EC-01）

1. **先补 run 事实**：`ToolCallRecord`（`packages/domain/tools.py:328-336`）加可选
   `run_id`；执行处（`phase_capabilities.py:400-409`）填；会话调用桥把它带下去
   （`ToolExecutionContext`，`ports/tool_provider.py:30-49`；
   `session_tool_invocation.py:60-68`）。
2. **制品来源**：`adapters/execution/code_exec_provider.py:225-236` 的 `source_refs`
   加 `run:<run_id>`（保留 `task:`）；`packages/application/tool_plane/results.py:60-70`
   的 `spill_large_result` 补 `source_refs=[task:..., run:...]`（今天**完全没有**）。
3. **列表选择面**：`services/api/routers/artifacts.py:75-88` 增 `run:<run_id>` 分支；
   `_task_prefixed`（`:110-118`）改为识别 `tool-output:<task_id>:…` 的**第二段**；
   仍只回 `_artifact_dto` 元数据。
4. **隐私**：`tests/observability/test_privacy_exit_census.py` 为这条读面显式分类；
   `test_privacy_read_face_canary.py:72-76` 对 `tool_output` 的「不注入」分类要保留
   （本轮只做可见性，不做内容脱敏，登记 `W-24`）。
5. **测试**：`tests/api/test_artifacts_api.py:111-131` 增「列表含 tool-output / 不含全文」；
   e2e 的制品条数 pin（`test_ec03_experiment_evidence_chain.py:151-161`、
   `test_goal103_phase_events_product_path.py:96-98,208-236`、
   `test_vertical_slice_happy_path.py:125-138`）按包含关系复核，不改断言强度。

### WP-B `code_digest` 读面（EC-02）

1. **主读面**：`services/api/dto/inspection.py:244-262` 的 `ExperimentRunDto` 加
   `code_digest: str | None = None`；项目行 `dto/experiments.py:15-24` 同步。
2. **行构造**：`services/api/routers/experiments.py` 加 `_apply_code_digest(deps, experiment)`，
   读 `deps.experiment_store.get_run(experiment.experiment_run_id).spec.code_digest`
   （`adapters/sqlite/experiment_store.py:192-193`），在**两个循环**都调用
   （`:114-120,203-205`）；**不要**只挂在 `_apply_audit` 上。
3. **同步**：`tools/gen_openapi.py` 重生成 `docs/api/openapi.m13.json`；
   `apps/web/src/api/types.ts:1286-1301`（行在 `:1389`）与
   `apps/web/tests/e2e/apiFixtures.ts:201-217`；`tests/contracts/test_openapi_snapshot.py`
   与 `tests/api/test_read_face_field_completeness.py`（三面钉）要跟着更新。
4. **测试**：`tests/api/test_experiments_api.py:54-73` 断言真 run 的 digest == 正文 sha256；
   旧行 `None`；反证：只改行 DTO ⇒ 红。

### WP-C 代码迭代回路（EC-04）

1. **触发事实**：`phase_failures.failure_or_deferred:106-122` 增加
   `experiment_failed=contract.experiment is not None` 并传给 `rejection_for`；
   失败在 gate 之前短路（`phase_runner.py:430-433`），只改分类器不会生效。
2. **闭集**：`BackEdgeWhen` 加 `EXPERIMENT_FAILED`；`schemas/protocol.schema.json` 同步；
   `classify_rejection` 只在 `failure_category == EXECUTION_FAILURE` 且**传入的是实验相**时
   返回它；`VALIDATION_FAILURE` 仍 `GATE_REJECTED`；docker 的
   `CONFIGURATION` / `WORKSPACE_FAILURE` / `GPU_UNAVAILABLE` **不**触发。
3. **判词**：`classification.execution_failure_reason:24-29` 增加退出码；
   `experiment_task._non_scientific_result:150-169` 从
   `ExperimentExecutionOutcome.stderr_artifact_id`（`types.py:47`）读 stderr，
   经 `redaction.redact_text` 后取**有界尾**（8000 字符）拼进 message。
4. **身份**：`experiment_support._request_builder:342-347` 的 experiment id 改为由
   task id / key 派生（不再只由 run id）；`design_from_plan` 的 plan 查找
   （`:163-190`）偏好 `{task.id}:research_plan` 或跟随 `supersedes` 尖端。
5. **协议**：`authored_experiment_v1.yaml` 的 `experiment` 加
   `on_result: {when: experiment_failed, goto: plan, max_iterations: 2}`；
   **旗舰协议不加**（12×4=48，再加 1 会是 96 > 64）。
6. **提示词**：`phase_rejection_prompt` 前导句按 trigger 区分（gate vs experiment），
   「逐字 / 有界 / 不二次渲染」不变。
7. **测试**：`test_back_edge_execution.py` 增 experiment 触发与三类不触发；
   `test_authored_experiment_protocol.py` 断言 worst_case=6；重跑不撞多 plan / 同 id 制品。

### WP-D 迭代可观测（EC-05）

1. **先补 `run:` 来源**：plan 制品（`result_handler.py:97`）与实验日志
   （`artifact_ingest.py:91-99`）都加 `run:<run_id>`；否则 `changes` 恒空
   （`back_edges_runtime.py:194-206`）。
2. `rejection_for(...)` 传 `document="experiment"`；`iteration_audit.changes` 对
   `research_plan` 做前后 digest + 行数（复用 `before_snapshot_id` 的 snapshot）。
3. **测试**：真 run 的 audit 在 store + 读面；反证：删 audit / digest 不变却声称改动 /
   `document` 缺失 / `run:` 来源缺失导致 `changes` 空 ⇒ 各红。

### WP-E k=15 读数（EC-03 / EC-07）

1. **复用既有骨架**：`tools/goal120_run_support.py` 已有一 run 一库、`_settle`（`:46-59`）、
   `_blank_row`（`:174-198`）、`_drive`（`:144-171`）；新增 `one_authored_run` 与
   `_authored_observations`（照 `scratch/goal120_authored_live.py:66-109` 的协议入口），
   **不改** `one_run`。
2. 新增 `tools/goal121_authored_readings.py`，复用
   `tools/goal120_live_config.py` 的 `load_rows` / `is_completed` / `atomic_write`
   （`:193-228`）与 `tools/goal120_live_experiments.py:36-70` 的串行 + `--resume`。
3. 5 方向 × 3 次、`declared_order` 写死、独立库、每 run 原子落盘；
   每 run 记 `first_shot_success` / `after_repair_success` / `experiment_iterations` /
   `failure_class` / `code_digest` / `tokens` / `cost_minor`。
4. **分类只从事实推导**：run/phase 状态、`ExperimentRun.result.failure_reason`、
   stderr 制品；`_category`（`goal120_run_support.py:62-77`）只作提示，
   取不到 ⇒ `unknown`。语法错误只能从 stderr 文本区分，否则记 `experiment_exit`。
5. **成本**：`GET /runs/{id}/cost` + `GET /runs/{id}/usage`；一个 run 一个库 ⇒ 逐 run 求和；
   只对同一 `(pricing_version, pricing_digest)` 求和，传播最差状态。
6. **时长**：单 run ≈ 124 s（plan 122.9 s + experiment 1.06 s）⇒ k=15 ≈ 31 分钟串行。
7. 证据：`.cursor/plans/goals/evidence/GOAL-20261201-121-authored-k15.json`；
   测试：`tests/tooling/test_authored_readings_resume.py`（两列计算、resume、分类不猜）。

### WP-F 记录（EC-06）

1. GOAL-120 的 `W-19` / `W-20` 在收口时标关闭（原文保留，加「2026-12-02 关闭」）。
2. MAINLINE 序 88 行补「两次存在性取证；读数在 121」。
3. 收口顺序按 GOAL 的「收口顺序」执行。

### WP-G 收口（EC-06）

1. `tools/verify_goal121_closeout.py` + `tools/goal121_closeout_assertions.py`；
   主文件含 `progress-records-this-goal` 与 `progress-row-names-the-recheck`。
2. 登记 `_VERIFIERS` 与 `IN_SCOPE`。
3. 记录定稿 → 全量 m0 + witness → **翻终态** → 一次批次 push → 轮询八 job →
   回填结论 + run id → 两树 `sha256`。

## 验证

```bash
# 每个 cycle（本地，分钟级）
uv run --frozen --no-sync python -B -m pytest \
  tests/api/test_artifacts_api.py tests/api/test_experiments_api.py \
  tests/application/run_orchestration tests/contracts tests/adapters/execution -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 按压（逐条复原）
# EC-01：列表缺 tool-output ⇒ 红；全文进列表 ⇒ 红
# EC-02：旧行猜 digest ⇒ 红
# EC-04：去掉 on_result ⇒ 失败即终态；空 stderr ⇒ 不触发；max_iterations 缺失 ⇒ 编译期拒
# EC-05：document != experiment ⇒ 红；digest 不变却声称改动 ⇒ 红

# k=15 真跑（约 40 分钟）
uv run --frozen --no-sync python -B tools/goal121_authored_readings.py \
  --out .cursor/plans/goals/evidence/GOAL-20261201-121-authored-k15.json

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/verify_goal121_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal121_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 读面 / 回边 / 采集器三条追踪 | 落点已固定 |
| EV-01 | EC-01 | test | `test_artifacts_api` 列表含 tool-output | `tests/api/test_artifacts_api.py`（run: 面三条）+ 探针真 run |
| EV-02 | EC-02 | test | DTO + 真 run digest | DTO/OpenAPI/types 四条 + 真 run `code_digest` |
| EV-03 | EC-03 | live | `evidence/GOAL-20261201-121-authored-k15.json` | `evidence/GOAL-20261201-121-authored-k15.json`（12/15、14/15） |
| EV-04 | EC-04 | test/live | 先失败→plan 收判词→改后成功 | 批次第 6、8 行的两次真修复（205→215、209→146 行） |
| EV-05 | EC-05 | test | audit `document=experiment` + 脚本 digest | 两次审计 `document=experiment` + `script_change` 前后 digest |
| EV-06 | EC-06 | verifier | `verify_goal121` 0 FAIL + 两树 | `verify_goal121` 0 FAIL + 两树判词相同 + witness |
| EV-07 | EC-07 | live | 15 次成本汇总 | 14 行同定价表；小计 16；`PARTIALLY_METERED` 如实；tokens 359,201 |

## 验收条件

- 七条 EC 全 PASS；
- k=15 两列由文件现算，分母固定 15，分类不猜；
- 回边闭集新增值只误触发面为零（未声明该 `when` 的相不触发）；
- 工具输出只在列表露元数据；全文仍走 content 路由；
- `AUTHORED_ALLOWED_BY_DEFAULT=False`、两道门、每 run acceptance 逐字不变；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态且台账有结论与 run id。

## 工程记忆

- 无可复用事实：本计划的运行事实全部记录于 `RECHECK-20261202-121` 与
  `evidence/GOAL-20261201-121-authored-k15.json`；读面 / 回边 / 采集器的结构事实
  已由代码与回归判据承载，不再单独写 `.cursor/memory/`（不创建伪记忆）。

## 状态历史

- 2026-12-02：DONE。七条 EC 全 PASS；两列读数 12/15 与 14/15；残余 W-1…W-34。

- 2026-12-01：建档。按用户四项拍板（k=15 / max_iterations=2 / 一批两列 / 提示词 ≤4000）
  + GOAL-120 的两条残余（`W-19`/`W-20`）与「失败脚本无第二次机会」。

## 影响报告

- **Domain/API/schema**：`BackEdgeWhen` 加一值（域枚举）；`ToolCallRecord` 加可选
  `run_id`（域值对象）；`ExperimentRunDto` + `ExperimentRunRowDto` 加 `code_digest`
  （读面）；`source_refs` 加 `run:<id>`（制品来源）；`ExecutionSpec` 不动。
  **无 migration、无新域实体**。
- **安全/凭据**：无新工具、无新出网面；工具输出只列元数据；全文仍走既有 content 路由。
- **兼容性/迁移**：旧协议不声明 `experiment_failed` ⇒ 行为不变；旧实验行 `code_digest=None`；
  旧工具输出无 `run:` 来源 ⇒ 只影响列表可见性（不回填历史）。
- **上游版本影响**：无新依赖；tier/价目漂移会使 k=15 读数失效（`W-22`）。
- **如实登记**：修复只覆盖 authored；k=15 是单 tier 单批次；迭代可能不改善。
