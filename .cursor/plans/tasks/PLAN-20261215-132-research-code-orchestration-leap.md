---
id: PLAN-20261215-132
slug: research-code-orchestration-leap
title: GOAL-127 子计划 —— 按相工具面、评审回边与生产者、停条件、检索降级、真数据、异步入口
status: DONE
created_at: 2026-12-15
updated_at: 2026-12-16
parent_goal: GOAL-20261215-127
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261216-127-research-code-orchestration-leap.md
memory_entries:
  - .cursor/memory/entries/MEM-20261216-247-sdk-fallback-strategy-wiring-and-metrics-merge.md
---

# PLAN-20261215-132

## 背景与靶子

序 95。用户要求在序 94 稳态之上，让科研 Agent 的科研能力、代码与编排能力有大幅度提升；
拍板：单轮大改、写/执行扩到旗舰会话相、实验接真数据、评审回边 + 审计生产者全部做、
异步 run 队列入口 + 暂停打断在途容器。

**建档实测（file:line，HEAD `f5da6ec1`）**

| 事实 | 落点 |
| --- | --- |
| 会话工具面 = 整份协议并集 − 本相 run-chain 排除（W-42） | `packages/application/session_tool_face.py:46-54` |
| 写/执行只在旗舰 `review` 相可见 | `examples/protocols/direction_to_manuscript_v1.yaml:143-177`、`direction_to_report_v2.yaml:186-227` |
| 绑定表已有 `workspace.write.code` / `code.execute` | `services/api/session_tool_support.py:80,82` |
| `audit_incomplete` / `review_unavailable` 无生产者 | `packages/application/run_orchestration/back_edges_runtime.py:113-137`、`phase_failures.py:94-129` |
| 面板组末判负直接 `deps.fail`，不进 L2 | `packages/application/run_orchestration/review_panel_judging.py:106-121` |
| 旗舰只有 `report.on_result` | `examples/protocols/direction_to_manuscript_v1.yaml:381-384` |
| `StopConditions` 编译后运行期零消费（W-6） | `packages/application/protocol_compile/compiler.py:117-127` |
| `RoundLoop` 产品组合根零接线（W-7） | `packages/application/run_orchestration/dependencies.py:83`、`services/api/composition.py:300`、`services/api/pg_composition.py:285` |
| 只造 `europe_pmc`；无 fallback；`plan_fallback` 死缝（W-46 / W-1） | `services/api/retrieval_wiring.py:111-127`、`services/api/runtime_support.py:152-172` |
| 实验脚本自备固定 seed 数据；设计块无 data 键（W-4） | `examples/experiments/analysis_group_comparison.py:29-43`、`packages/application/experiments/design_from_plan.py:304-330` |
| 只有整文件 `workspace_write`；`code_execute` 不传 `cancelled` | `adapters/canonical/authoring_write_provider.py:53-120`、`adapters/execution/code_exec_provider.py:84-110`、`adapters/execution/docker_backend.py:403-428` |
| `POST /runs` 同步在线程池；`READY` 无队列消费（W-48 / W-44） | `services/api/routers/runs.py:110-145`、`services/api/run_execution.py:238-288`、`packages/domain/run_state.py` |
| 可复用件 | `services/api/experiment_queue.py`、`services/api/scheduler.py:30-120`、`adapters/execution/docker_backend.py:403-428`、`packages/application/run_orchestration/service.py:232-258` |

## 交付面（checkbox）

- [x] EC-01 按相会话工具面 + 写/执行扩到旗舰会话相
- [x] EC-02 评审回边 + 闭集生产者
- [x] EC-03 StopConditions 运行期消费 + 预算硬停
- [x] EC-04 RoundLoop 产品接线
- [x] EC-05 检索降级 + 第二源 + 多跳
- [x] EC-06 实验真数据面
- [x] EC-07 旗舰 authored + 多臂
- [x] EC-08 代码工具面补齐
- [x] EC-09 异步 run 队列入口
- [x] EC-10 暂停 / 取消打断在途容器 + 租约撤销
- [x] EC-11 LLM 主目标失败回退
- [x] EC-12 阶梯前进 + 证据 + 残余

## 实施清单

### WP-A 按相会话工具面 + 旗舰绑定（EC-01）

1. `packages/application/session_tool_face.py`：`session_tool_face` 收紧为「本相自己声明的
   能力所属 provider − 本相 run-chain 排除」，与 adapter 侧 `session_tool_ids` 同步（逐字对齐判据）。
2. 两个旗舰协议：`plan` / `manuscript` / `submission` 相补 `session_tool_bindings`
   （`authoring_write` / `code_exec`）；`editorial` / `revision` 不暴露；run-chain 相仍空。
3. 既有面判据逐条更新并写理由（`test_session_tool_bindings_exposure.py`、
   `test_goal126_flagship_session_tool_face.py`、`test_preflight_session_tool_bindings.py`）。
4. 反证：漏绑 / 撤绑 / `editorial` 有写执行面。

### WP-B 评审回边 + 闭集生产者（EC-02）

1. `BackEdgeWhen` 加 `review_rejected`；`schemas/protocol.schema.json` 同步。
2. `review_panel_judging.panel_rejection` 改用 `rejection_for`（先评完再判负，判词逐字进重入提示词）。
3. 旗舰 `review` 相声明 `on_result: [{when: review_rejected, goto: plan, max_iterations: 1}]`；
   `worst_case_phases` 断言同步（检查是否触及 64 上限）。
4. `audit_incomplete`（审计 payload 缺必需事实）与 `review_unavailable`（评审模型不可用）
   在 `failure_step` 有真生产者。
5. 反证：双评审跑完才回边；缺生产者红；未知 `when` schema 拒。

### WP-C StopConditions 运行期消费 + 预算硬停（EC-03）

1. 回边前读 `CompiledStopCondition`：`max_iterations` 耗尽 ⇒ 拒重入并落点名停止理由。
2. `budget_exhausted: true` 且 `BudgetLedger` 用量触及 `budgets.yaml` hard limit ⇒ 拒重入。
3. 读面（`run_loop_budget`）语义不撒谎。
4. 反证：`max_iterations: 1` 二次重入被拒；超限仍重入红；预算触顶仍重入红。

### WP-D RoundLoop 产品接线（EC-04）

1. 装配面声明 `round_loop` 并注入 `OrchestrationDependencies.round_loops`（两组合根同链）。
2. 2 轮 + 结论停止 / 护栏停止进 `run.completed.rounds`。
3. 反证：不注入单遍；注入后 rounds 出现；与 `on_result` 同相冲突仍编译期拒。

### WP-E 检索降级 + 第二源 + 多跳（EC-05）

1. `retrieval_wiring` 同时造 `europe_pmc` 与 `ncbi_eutils`；主源超时 / 不可用 ⇒ 回退第二源
   并落 `RETRIEVAL_FALLBACK` 事实；双失败 ⇒ 点名 `RETRIEVAL_UNAVAILABLE`。
2. `ids_from_previous` 链式一跳（第二轮检索参数带第一轮 ids）。
3. 反证：主超时 + 备成功；双失败点名；无 fallback 声明行为不变。

### WP-F 实验真数据面（EC-06）

1. `experiment_design` 增可选 `data_artifact`（artifact id 或本 run 制品后缀）。
2. 执行前 digest 校验（未知 / 不匹配 / 非本 run 点名拒）；写 `/workspace/data/`；设
   `EXPERIMENT_PARAM_DATA_PATH`；`ExperimentExecutionRequest` 增 `data_digest` 进
   `ExperimentRunSpec.input_digest`。
3. `analysis_group_comparison.py` 有数据读数据，无数据回落既有确定性数据。
4. 反证：缺 / 坏 digest 点名拒；换数据 ⇒ 指标变化；无 data_artifact 零回归。

### WP-G 旗舰 authored + 多臂（EC-07）

1. `research_report_plan` purpose 增 `script_source: authored` 可选说明（双门照旧）。
2. 旗舰 `experiment` 相 `experiment: {}` 接受 authored 设计块（走既有
   `plan_authored_script` / `authorize_authored`）。
3. 多臂结果聚合进 run 读面（两臂各一行且差异可见）。
4. 反证：无 acceptance 拒；shipped 零回归；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`。

### WP-H 代码工具面补齐（EC-08）

1. 补 `workspace.read.code`（工作区读文件，前缀 + 大小上限，symlink 拒）。
2. `workspace.write.code` 增 `mode=append`（有界）。
3. `code.execute` 输出摘要进上下文（前 N 行 / 截断标注）。
4. 结构判据：参数 schema 非空；约束表覆盖工具面 / 执行面 / preflight 三面。
5. 反证：越界 / symlink / 无租约 / 超上限各点名拒。

### WP-I 异步 run 队列入口（EC-09）

1. `POST /projects/{project_id}/runs` 支持 `async: true` ⇒ run 行置 `READY` 立即返回；
   同步路径逐字不变。
2. 控制面守护线程（仿 `ExperimentQueueDispatcher` + `ScheduleJob` / `PeriodicDaemon`）原子认领
   `READY` 并启动执行。
3. `READY` 可取消；重复认领不双跑。
4. 反证：async 响应 < 1s 且随后终态；取消不被启动；二次认领只执行一次。

### WP-J 暂停 / 取消打断在途容器（EC-10）

1. `CodeExecProvider` 把 `cancelled` 探针（读 canonical run state 的 pause / cancel）传
   `DockerExecutionBackend.execute`。
2. 暂停 / 取消 ⇒ 容器轮询周期内 kill、租约撤销、读面标注。
3. 反证：pause 期间 60s 容器一个轮询周期内结束；不传探针旧行为不变。

### WP-K LLM fallback 接线（EC-11）

1. `plan_fallback` 接进 `session_llm_factory`；主目标瞬时失败按声明候选回退一次并落
   `FallbackAuditRecord`；`allow_session_switch=False` 保持。
2. 反证：无候选点名；有候选审计可见；会话中途切换红。

### WP-L 阶梯 + 证据 + 残余（EC-12）

1. MAINLINE 阶梯「检索 / 实验 / 复检 / 迭代」四域同步前进（引用 GOAL-20261215-127）并保留下一级。
2. 证据 JSON 落 `evidence/GOAL-20261215-127-live-readings.json`。
3. 残余 `W-49…` 连续。

### WP-M 收口资产

`tools/verify_goal127_closeout.py` 与 `tools/goal127_closeout_assertions.py`；
登记 `_VERIFIERS` 与 `IN_SCOPE`（含 `progress-records-this-goal`、`progress-row-names-the-recheck`）。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/contracts tests/architecture/python tests/tooling -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向
uv run --frozen --no-sync python -B -m pytest tests/application tests/api -q <相关选择>

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal127_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal127_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 三国只读探查（科研 / 代码 / 编排） | 已定界 |
| EV-01 | EC-01 | test | 逐相会话工具面判据 + 三条反证臂 | PASS（逐相绑定 + 三反证臂） |
| EV-02 | EC-02 | test | 双评审回边 / 生产者 / schema 拒 | PASS（14 passed） |
| EV-03 | EC-03 | test | max_iterations 1 拒重入 + 预算触顶 | PASS（10 passed） |
| EV-04 | EC-04 | test | 注入前后 rounds 键 | PASS（rounds 键两臂） |
| EV-05 | EC-05 | test | failover / 双失败 / 链式一跳 | PASS（7 passed） |
| EV-06 | EC-06 | test | data_artifact 校验 / 指标变化 | PASS（15 passed） |
| EV-07 | EC-07 | test | accepted / refused / 两臂 | PASS（单臂读面 + authored 双门） |
| EV-08 | EC-08 | test | read.code / append / 摘要 / 反证 | PASS（read.code / append / 摘要 / 反证） |
| EV-09 | EC-09 | test | async 响应 / 取消 / 不双跑 | PASS（9 passed） |
| EV-10 | EC-10 | run | pause 打断 60s 容器 | PASS（5 passed，含真容器暂停打断） |
| EV-11 | EC-11 | test | fallback 审计 / 无候选 | PASS（2 e2e passed + 8 单测） |
| EV-12 | EC-12 | test | 阶梯前进 + 读数 JSON | PASS（阶梯 + 证据 JSON + 收口验证器） |

## 验收条件

- 十二条 EC 全 PASS（每条有反证臂）；
- 不放松策略约束；不新增域实体 / migration / ResourceType / 预算端口；
- 既有协议面 / 会话面判据的改动逐条写理由；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-15：建档。单轮 12 EC；五项拍板（单轮 / 写执行扩旗舰会话相 / 实验接真数据 /
  评审回边+审计生产者 / 异步入口+暂停打断在途容器）。

## 影响报告

- **Domain/API/schema**：`BackEdgeWhen` 闭集加 `review_rejected`（schema 同步）；
  `experiment_design` 加可选 `data_artifact`；run 启动请求加可选 `async`；
  不新增域实体 / migration / `ResourceType` / 预算端口。
- **安全/凭据**：会话工具面扩写 / 执行能力（策略约束与租约照旧）；`workspace.read.code`
  受前缀 / 大小 / symlink 约束；authored 双门不变。
- **兼容性/迁移**：按相会话工具面收紧影响出厂协议声明面（逐条写理由）；ephemeral `READY`
  走既有状态机；无数据 `data_artifact` 零回归。
- **上游版本影响**：无新依赖。
- **如实登记**：不做全量打包验证；W-5 / W-13 / W-28 / W-39 留残余；检索 failover 不保证
  外部源可用。
