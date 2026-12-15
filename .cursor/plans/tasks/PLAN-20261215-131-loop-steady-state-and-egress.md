---
id: PLAN-20261215-131
slug: loop-steady-state-and-egress
title: GOAL-126 子计划 —— 五条复核闭环、重入断点、出网白名单、点击可达与自托管收尾
status: DONE
created_at: 2026-12-15
updated_at: 2026-12-15
parent_goal: GOAL-20261215-126
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261215-126-loop-steady-state-and-egress.md
memory_entries: []
---

# PLAN-20261215-131

## 背景与靶子

序 94。用户要求逐条复核五条问题（未解的就修），继续优化科研 Agent 自迭代系统，
并提高稳定性、可靠性、可用性；拍板：单轮合并、写/执行工具进旗舰会话面、
旗舰链接上 authored 活实验。

**建档实测（file:line）**

| 事实 | 落点 |
| --- | --- |
| 会话工具面 = 整份协议并集 − 本相 run-chain 排除 | `packages/application/session_tool_face.py:46-54` |
| 两个旗舰协议只有 `review` 相有非空工具面（4 读工具 + finish/think） | `direction_to_manuscript_v1.yaml:143-151`、`direction_to_report_v2.yaml:189-199` |
| 写 / 执行绑定已在、策略已放行带约束 | `services/api/session_tool_support.py:80,82`、`examples/config/policy.yaml:88-91` |
| `sort_analysis_v1.yaml:27` 注释过期（`code.execute` 已绑于 `:32`） | `examples/protocols/sort_analysis_v1.yaml:27,32` |
| `experiment_execution` 合约 `experiment: {}`；`authored_experiment_execution` 才 `authored: true` | `examples/contracts/task_contracts.yaml:134,141-162` |
| 冻结期 acceptance 只按 `contract.experiment.authored` 判 | `packages/application/preflight/preflight.py:191-217` |
| `authorize_authored` 恒传 `authored_allowed=True`、只判 profile；acceptance 不落 run | `services/api/authored_experiment_support.py:32-64`、`services/api/run_execution.py:216-217` |
| 真实 run 的成本视图只有 `experiment` 维度、total `MONETARY_UNAVAILABLE` | `evidence/GOAL-20261214-124-backend-recheck.json:196-224` |
| 模型 usage 条目生成面；cost view 过滤面 | `adapters/openhands/usage_mapping.py:113-127`、`services/api/mappers/operations.py:136-146` |
| `build_llm` 不传 rates；SDK telemetry 抛 warning | `adapters/openhands/llm_factory.py:63-73`、`openhands/sdk/llm/utils/telemetry.py:290-291` |
| digest 别名正则只认恰 64 hex；截断落回旧错误 | `adapters/canonical/artifact_lookup.py:24-52`、`adapters/canonical/read_provider.py:166` |
| pause / resume 端点；scheduler 补偿失败路径 | `services/api/routers/approvals.py:202-228,296-320`、`services/api/scheduler.py:338-402,414-416` |
| 重入后缀新 task id + `@iteration` 幂等键；`BackEdgeState` 只在内存 | `packages/application/run_orchestration/phase_runner.py:188-222,236-250`、`back_edges_runtime.py:68-111` |
| `_remaining_specs` 按初始幂等键对齐 | `packages/application/run_orchestration/service.py:232-258` |
| `failed_phase` 读数面 | `tools/goal117_baseline_support.py:182-204` |
| 出网点：relay / Europe PMC / NCBI / MCP / worker / OTel | `adapters/relay/gateway.py:81`、`adapters/research_tools/europe_pmc_runtime.py:73-94`、`adapters/research_tools/ncbi.py:89`、`adapters/mcp/transport.py:113`、`adapters/worker/client.py:130`、`adapters/otel/provider.py:80,100` |
| 可复用主机分类器 | `packages/application/model_relay/endpoint_policy.py:83-111` |
| 全部 e2e 都 `page.goto` | `apps/web/tests/e2e/console-shell.spec.ts:19-27`、`a11y-viewport.spec.ts:25` |
| `.env.example` DSN 写死宿主；只有 POSIX 安装器 | `.env.example:16-17`、`infra/selfhost/install.sh` |
| GOAL-099 三行占位符；见证标记无时间戳 | `GOAL-20261028-099-submission-shaped-manuscript.md:251-256`、`tools/witness_marker.py:39-49` |

## 交付面（checkbox）

- [x] EC-01 旗舰写 / 执行会话面（两旗舰协议 + `sort_analysis_v1` 注释）
- [x] EC-02 旗舰活实验 authored 双门（acceptance 持久化 + 执行期判门）
- [x] EC-03 成本可计量（model 维度 / total 有数）+ litellm 警告消除 + 不双计
- [x] EC-04 `artifact_read` digest 边缘（截断 / 非法长度 / 64-hex 冲突）
- [x] EC-05 `PAUSED` 真跑 + scheduler 补偿失败不留悬空 RUNNING
- [x] EC-06 重入断点可续（W-14）+ 失败归属（W-15）
- [x] EC-07 进程内出网白名单（W-35）
- [x] EC-08 点击可达 e2e（W-36 / W-39）
- [x] EC-09 自托管收尾（W-37 / W-40：`.env.example` DSN + `install.ps1`）
- [x] EC-10 记录 / 见证卫生（GOAL-099 三行 + `started_at`）

## 实施清单

### WP-A 旗舰写 / 执行会话面（EC-01）

1. `examples/protocols/direction_to_manuscript_v1.yaml` 与
   `examples/protocols/direction_to_report_v2.yaml`：
   - **每个相**的 `required_capabilities` 补 `workspace.write.code` 与 `code.execute`
     （run-chain 相接同样声明 ⇒ 这两个 provider 也在该相 `tool_requirements` 里 ⇒ 被本相
     run-chain 排除 ⇒ 会话工具面保持空面）；
   - `review` 相的 `session_tool_bindings` 补
     `{provider_id: authoring_write, tool_name: workspace.write.code}` 与
     `{provider_id: code_exec, tool_name: code.execute}`。
2. 修 `examples/protocols/sort_analysis_v1.yaml:27` 的过期注释。
3. 判据：对两个协议编译后的 plan，逐相断言
   `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定的 provider 集`；`review` 相的面含
   `authoring_write` + `code_exec`；反证臂：撤一条绑定 / 漏一处补声明 / 声明了不绑定。
4. 既有契约 / 冻结工具集断言若变，逐条写理由（冻结集确实多了两个 provider）。

### WP-B 旗舰活实验 authored 双门（EC-02）

1. 冻结时把 per-run `accept_authored_experiments` 事实持久化（随 run 的冻结记录可读，
   例如 manifest freeze 记录/preflight 记录；不新增域实体与 migration）。
2. 实验派发时（`services/api/experiment_script_resolution.py:33-35` →
   `services/api/authored_experiment_support.py:32-64`）：设计块声明 `script_source: authored`
   ⇒ 同时要求具名 profile `authored-experiments-v1` 与「该 run 的持久化 acceptance」；
   缺一点名拒（不回落 shipped）。
3. 保持 `AUTHORED_ALLOWED_BY_DEFAULT = False`、`authored_experiment_v1` 冻结期门不变。
4. 反证四臂：只 profile / 只 acceptance / 都有 / shipped 无 acceptance。

### WP-C 成本可计量 + 警告消除（EC-03）

1. 诊断：真实 run 的 usage ledger 里 MODEL_TOKENS / MODEL_REQUESTS 条目是否存在、
   `run_id` / `task_id` 是否落在 `cost_view_dto` 的 scoped 过滤里；把结论写迭代日志。
2. 修：让真实 run 的成本视图出现 `model` 维度并按 `tier-20261201-v1` 计价；
   `total` 非 `MONETARY_UNAVAILABLE`（已计量时 `minor_units` 非空）；
   未定价模型仍 `UNKNOWN`（不报 0）。
3. `adapters/openhands/llm_factory.py:63-73`：从配置价表喂 OpenHands LLM 的
   `input_cost_per_token` / `output_cost_per_token` / model_info（不硬编码）；
   确保总价**单一来源**（不得同时把 SDK `accumulated_cost` 作为第二条 MODEL_COST
   与表算 token 相加）；反证：双计 ⇒ 红；警告仍出 ⇒ 红。
4. 一次真实 run 的 `GET /runs/{id}/cost` 读数落证据 JSON。

### WP-D `artifact_read` digest 边缘（EC-04）

1. `adapters/canonical/artifact_lookup.py` / `read_provider.py`：
   任何以 `sha256:` 开头但长度/hex 不合法的输入也走 digest-aware 点名错误（截断需点名
   「需要完整 64 hex 或 artifact id」）；完整未知摘要保持既有 digest-aware 错误；
   1:N 点名；64-hex 与 artifact id 冲突确定性处理（不猜）。
2. 判据四类输入（完整未知 / 截断 / 非 hex / 1:N）+ 既有按 id 路径不变。

### WP-E `PAUSED` 真跑 + 补偿（EC-05）

1. 真跑：`POST /runs/{id}/pause` ⇒ `PAUSED` / `dispatch=HELD` / 无新任务派发；
   `POST /runs/{id}/resume` ⇒ `continuation` ∈ {`RESUMED`, `REBUILT`} ⇒ 到终态 `SUCCEEDED`；
   读数落证据 JSON。
2. 修 `services/api/scheduler.py:414-416`：补偿落盘失败不得留「RUNNING 且无人续跑」的悬空态。
3. 反证：未 pause 时 resume ⇒ 409；pause 后仍派发 ⇒ 红；注入写盘异常 ⇒ 不在悬空态。

### WP-F 重入断点可续 + 失败归属（EC-06）

1. 在跑重入后缀**之前**落持久事实（被拒相 / 迭代号 / verdict_id / goto），
   重启后可重建 `BackEdgeState` 的计数与重入意图。
2. `resume_rebuilt`（`service.py:232-258`）能续回同一 `@iteration` 后缀：已完成不重跑、
   未完成重跑一次；`max_iterations` 不被重启绕过；`iteration_audit` 恰一份。
3. W-15：`failed_phase` 对重入后缀里的 manuscript 失败记 `manuscript`。
4. 反证：不落持久事实 ⇒ 现状复现「resume 丢后缀」判红；重启再给一轮 ⇒ 红。

### WP-G 进程内出网白名单（EC-07）

1. 共享 egress guard：httpx transport 包装 + OTel endpoint 校验；复用
   `EndpointUrlPolicy`；白名单来自既有声明（LLM `base_url` 主机、`network_domains`、
   worker / MCP 配置 URL 主机、OTel endpoint）。
2. 接入：`adapters/relay/gateway.py`、`adapters/research_tools/europe_pmc.py`、
   `adapters/research_tools/ncbi.py`、`adapters/mcp/transport.py`、
   `adapters/worker/client.py`、`adapters/otel/config.py`（或 exporter 构造处）。
3. Europe PMC 的 `assert_url_allowed` 抽成共享助手。
4. 结构判据：树里所有 `httpx.Client` / OTLP exporter 构造都走 guard；未声明域名 ⇒
   点名拒且零 socket；正控制声明主机可通；空白名单全拒。

### WP-H 点击可达 e2e（EC-08）

1. 导航条目补稳定 testid。
2. 新 e2e：从 console 入口点击侧栏导航到 8 域主页面并断言页面专属 testid（该旅程不得
   `page.goto`）。
3. 设计基线若变，用单路由重录器逐条更新（不整组重录）；页面身份判据仍绿。
4. 反证：撤 / 改一条导航 ⇒ 红；旅程里出现 `page.goto` ⇒ 红。

### WP-I 自托管收尾（EC-09）

1. `.env.example`：分清宿主直跑 `127.0.0.1:15432` 与 compose 内 `postgres:5432`。
2. 新增 `infra/selfhost/install.ps1`：与 `install.sh` 同键、同退出码语义、幂等、
   `-Force` / `-DryRun`；凭据只进 `.env.selfhost`、不打印值。
3. README 补 Windows 原生路径。
4. 判据：两脚本键集一致；缺 `LLM_MAIN_KEY` 拒；有 `pwsh` 时 `-DryRun` 实跑。

### WP-J 记录 / 见证卫生（EC-10）

1. GOAL-099 三行（`548790b5` / `b0eb3ff2` / `29ed0d5f`）的 `covered_by` 占位符改点名真实
   覆盖提交哈希（git 验后代关系）；`tools/check_ledger_run_attribution.py --root .` 0 problem；
   不改判据、不加豁免；提交主题**不要**点名 `goal099`（避免进受判链）。
2. 两枚见证入口写标记补 `started_at`（UTC ISO）；`tools/witness_marker.py` 向后兼容缺时间戳
   旧标记；四臂判据仍绿。

### WP-K 收口资产

`tools/verify_goal126_closeout.py` + `tools/goal126_closeout_assertions.py`；
登记 `_VERIFIERS` 与 `IN_SCOPE`；含 `progress-records-this-goal` 与
`progress-row-names-the-recheck`。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/tooling tests/architecture/python tests/contracts -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向
uv run --frozen --no-sync python -B -m pytest tests/api tests/application -q <相关选择>
uv run --frozen --no-sync python -B tools/check_ledger_run_attribution.py --root .
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run && pnpm exec playwright test

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal126_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal126_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 五条复核 + 残余 + 出网设计空间三条只读探查 | 已定界 |
| EV-01 | EC-01 | test | 旗舰协议逐相工具面判据 + 三条反证臂 | PASS |
| EV-02 | EC-02 | test | 四臂（只 profile / 只 acceptance / 都有 / shipped） | PASS |
| EV-03 | EC-03 | live | 真 run 的 GET /runs/{id}/cost + 警告缺席断言 | PASS |
| EV-04 | EC-04 | test | digest 四类输入 + 按 id 路径不变 | PASS |
| EV-05 | EC-05 | live | 真 run pause→resume→SUCCEEDED 读数 JSON | PASS |
| EV-06 | EC-06 | test | 重入后缀 crash/resume 定向测试 + failed_phase | PASS |
| EV-07 | EC-07 | test | 未声明主机零 socket + 正控制 + 结构判据 | PASS |
| EV-08 | EC-08 | e2e | 点击导航 8 域旅程 + 反证臂 + 单路由重录 | PASS |
| EV-09 | EC-09 | test/run | 两脚本键集对拍 + `-DryRun` + DSN 文档 | PASS |
| EV-10 | EC-10 | test | `check_ledger_run_attribution` 0 problem + 四臂 | PASS |

## 验收条件

- 十条 EC 全 PASS（每条有反证臂）；
- 五条问题逐条有「已修 + 判据」或「如实登记仍未修」的结论；
- 策略约束不放松；不新增域实体 / migration / ResourceType / 预算端口；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-15：建档。单轮合并 10 EC；三项拍板（单轮 / 写执行进旗舰会话面 / 旗舰接 authored）。

## 无可复用事实

本轮的机制性事实与 live 读数已写进 GOAL 残余、RECHECK-20261215-126 与树内判据；无独立可复用工程记忆新增。

## 影响报告

- **Domain/API/schema**：无新增域实体与 migration；cost 视图与 pause/resume 读面只修实现。
- **安全/凭据**：出网白名单是新的进程内安全面（默认拒绝未声明域名）；flagship 会话面
  新增写 / 执行能力（策略约束与租约照旧）；authored acceptance 持久化但不放宽两道门。
- **兼容性/迁移**：旗舰协议冻结工具集变大（新 run 的 manifest 变化；旧 run 的冻结正文
  仍按旧 plan 恢复）；`.env.example` 注释改清；两安装器键集一致。
- **上游版本影响**：无新依赖；OpenHands LLM 传 rates 走既有字段。
- **如实登记**：不做全量打包验证；W-6 / W-10 / W-11 留下一轮；出网白名单只覆盖进程内
  客户端，容器层仍靠 compose 网络。
