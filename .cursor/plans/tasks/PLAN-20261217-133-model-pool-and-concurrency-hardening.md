---
id: PLAN-20261217-133
slug: model-pool-and-concurrency-hardening
title: GOAL-128 子计划 —— 零价集合刷新、Command Code 本地代理、成本路径修实、门锁、多级回退、检索熔断、异步并行
status: DONE
created_at: 2026-12-17
updated_at: 2026-12-17
parent_goal: GOAL-20261217-128
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261217-128-model-pool-and-concurrency-hardening.md
memory_entries:
  - .cursor/memory/entries/MEM-20261217-248-gate-lock-needs-atomic-publish.md
---

# PLAN-20261217-133

## 背景与靶子

序 96。用户 2026-12-17 要求进入下一步计划；拍板：W-10 全做（零价集合实查刷新 + Command Code
本地代理 endpoint，凭据只进 `.env`，五个 `:free` 模型闭集，不绑 agent/profile）、W-2 一并修、
W-4 仓库内门锁、W-1 检索熔断 + W-3 异步队列并行消费两项都做。

**建档实测（file:line，HEAD `fc9f805c`）**

| 事实 | 落点 |
| --- | --- |
| 夹具 37 条、`read_at` 2026-12-14；零价集合写死四元；退役表三元 | `tests/fixtures/free_models_catalog.json`、`tests/loaders/test_free_model_only_policy.py:60-63,71-83,121-132` |
| `allow_models` 与零价 ∪ 授权集合逐字相等 | `examples/config/llm_endpoints.yaml:38-44`、`test_free_model_only_policy.py:258-263` |
| Command Code 全树零命中；`.env`（gitignored）已有 `COMMANDCODE_API_KEY` 键 | `.cursor/plans/goals/GOAL-20261215-127-research-code-orchestration-leap.md:357` |
| 默认 `EndpointUrlPolicy` 拒 localhost；端点 schema 允许 `OPENAI_COMPATIBLE` / `ANTHROPIC` | `packages/application/model_relay/endpoint_policy.py:24-31,83-111`、`schemas/llm-endpoint.schema.json:23-28`、`services/api/settings.py:161` |
| 判据断言所有端点 `base_url` 必须在 opencode 域；`extra_headers` 不得带凭据 | `tests/loaders/test_free_model_only_policy.py:230-236,248-252` |
| GOAL-127 live 成本读数落 `unpriced_v1`；根因 = API 夹具写死 `unpriced_table()` | `.cursor/plans/goals/evidence/GOAL-20261215-127-live-readings.json:5-51`、`tests/api/run_fixtures.py:302,318-319` |
| 产品两组合根经 `_load_pricing()` 载入 `tier-20261201-v1` | `services/api/assembly.py:39-57`、`services/api/composition.py:256,434`、`services/api/pg_composition.py:263,308` |
| `test_operations_api.py:125` 依赖夹具 unpriced | `tests/api/test_operations_api.py:125` |
| 无跨进程锁；`.cursor/runtime` 已 gitignored（`*`） | `tools/run_m0_with_witness.py:207`、`tools/run_record_witness.py:283-289`、`.cursor/runtime/.gitignore` |
| 回退只选一个候选调一次 | `adapters/openhands/llm_fallback.py:100-138`、`services/api/runtime_fallback.py:23-67` |
| 检索 failover 已落地，无每 run 熔断 | `packages/application/run_orchestration/phase_capabilities.py:157-159,264-277`、`services/api/retrieval_wiring.py:111-216` |
| 队列每轮只认领一条并同步派发 | `services/api/run_queue.py:108-130`、`services/api/scheduler.py:30-120` |

## 交付面（checkbox）

- [x] EC-01 零价集合实查刷新 + 退役点名
- [x] EC-02 Command Code 本地代理 endpoint + 五模型闭集 + 端点判据改签
- [x] EC-03 成本读面 `unpriced_v1` 根因修实
- [x] EC-04 多窗口工作树门锁
- [x] EC-05 LLM 多级回退链
- [x] EC-06 检索熔断状态
- [x] EC-07 异步队列并行消费
- [x] EC-08 收口证据与残余

## 实施清单

### WP-A 零价集合实查刷新（EC-01）

1. 跑 `tools/refresh_free_model_catalog.py` 实查 `GET https://opencode.ai/inference/go/v1/models`，
   重写 `tests/fixtures/free_models_catalog.json`（`read_at` 更新）。
2. 若 `muse-ember-1.1-free` 下架 ⇒ 在 `tests/loaders/test_free_model_only_policy.py` 的退役表
   逐个点名并从零价集合/allow_models 移除；把零价集合的硬编码期望值改为实查集合。
3. `examples/config/llm_endpoints.yaml` `allow_models` 同轮对齐；`AUTHORIZED_PAID_MODELS` 不动。
4. 反证：`--check` 非零 / 下架名留在集合或 allow_models。

### WP-B Command Code 本地代理 endpoint（EC-02）

1. 只读探测 `http://127.0.0.1:3425` 的 OpenAI 兼容面路径（如 `/v1`），确定 `base_url`
   与协议（必要时另加同 base 的 `ANTHROPIC` 端点）。
2. `examples/config/llm_endpoints.yaml` 新增 `commandcode`：`protocol: OPENAI_COMPATIBLE`，
   `credential_ref: COMMANDCODE_API_KEY`，`enabled: true`；不写值。
3. `examples/config/models.yaml` 新增恰好五个模型定义，`model_name` 逐字：
   - `commandcode-plan/recursive/flint-v1.1:free`
   - `commandcode-plan/reflection/beam-contributor:free`
   - `commandcode-plan/stealth/glyph-cluster:free`
   - `commandcode-plan/stealth/crux-alpha:free`
   - `commandcode-plan/subquadratic/subq-savant-1.4:free`
   不绑任何 agent / model_profile / fallback 候选。
4. 判据：`commandcode` 下 model_name ⊆ 五元闭集且以 `:free` 结尾；`extra_headers` 不含凭据；
   `test_free_model_only_policy.py:230-236` 改签为「opencode 端点必须在 opencode 域 +
   `commandcode` 必须是 loopback 声明」并写理由；默认 `EndpointUrlPolicy` 仍拒 localhost
   断言；`test_contract_loaders.py` 等加载测试全绿。
5. 反证：闭集外模型 / 非 `:free` / 非 loopback base_url / extra_headers 凭据 / 默认放行
   localhost / 凭据值出现在跟踪文件 ⇒ 红。

### WP-C 成本读面修实（EC-03）

1. `tests/api/run_fixtures.py:302` 改真实加载 `examples/config/pricing.yaml`（复用
   `load_pricing_table` / `_load_pricing()`）；`deps.pricing` 与编排依赖同源。
2. `tests/api/test_operations_api.py` 的 unpriced 用例改为显式注入 `unpriced_table()`。
3. 新增 live 读数：`assemble()` 起 `console_demo_research_v1.yaml` run，断言
   `GET /runs/{id}/cost` 的 `pricing_version == tier-20261201-v1`、`pricing_frozen=true`、
   `pricing_degraded_reason=None`、model 维度 `ESTIMATED` 非 `MONETARY_UNAVAILABLE`。
4. 反证：夹具改回 unpriced ⇒ 红；未定价仍 `MONETARY_UNAVAILABLE`。

### WP-D 多窗口工作树门锁（EC-04）

1. 新增 `tools/gate_lock.py`：跨进程文件锁（锁文件落 `.cursor/runtime/`，已 gitignored），
   内容含 pid + 获取时间；`acquire(name)` 成功返回持有对象 / 失败抛点名异常（持有者 pid 与
   时间）；陈旧锁（pid 不活或超时）自动接管并点名；`release` 幂等。
2. 两见证入口（`run_m0_with_witness.py` / `run_record_witness.py`，非 `--verify-only` /
   `--skip-run`）入口处取锁（写清 `m0`/`record` 共享 `gate` 锁）；第二窗口启动 ⇒ 退出非 0
   并点名持有者；`finally` 释放。
3. 四臂测试：抢锁一赢家 / 死 pid 交接 / 正常释放 / `--verify-only` 不取锁。

### WP-E LLM 多级回退链（EC-05）

1. `DeclaredFallbackStrategy.try_fallback` 按声明候选顺序逐个尝试（每个候选至多一次），
   首个成功即返回；每个候选一条 `FallbackAuditRecord`；全败点名主模型 + 每候选失败摘要；
   `allow_session_switch` 恒 `False`。
2. 反证：首败次成 / 两败无第三请求 / 顺序反转随声明 / `session_switched=True` 抛错 / 无候选点名。

### WP-F 检索熔断（EC-06）

1. 复用 `packages/domain/circuit_breaker.py`，每 run 每 provider 熔断：连续失败达阈值进
   `OPEN`，后续零请求并记 `RETRIEVAL_OPEN_CIRCUIT` 标注；成功重置；状态进 `annotations`。
2. 反证：阈值后 mock 计数 0 且点名 `OPEN_CIRCUIT`；阈值前行为不变；重置臂。

### WP-G 异步队列并行消费（EC-07）

1. `RunQueueDispatcher` 支持 `workers`（缺省 ≥2，写清默认）多线程并发认领/派发 READY；
   `claim_ready_run()` 原子性不变；两 READY 行可由不同线程同时推进到终态；READY 取消仍生效；
   单线程旧语义不变。
2. 反证：两行两线程 run_id 不同 / 同一行两认领一赢家 / 取消不被派发。

### WP-H 收口证据与残余（EC-08）

1. 证据 JSON 落 `evidence/GOAL-20261217-128-live-readings.json`（零价 `--check`、端点探测、
   成本、门锁、回退、熔断、并行队列）。
2. MAINLINE 阶梯 / 进展 / 收口按既有规矩补；残余 `W-1…` 连续。
3. `tools/verify_goal128_closeout.py` + `tools/goal128_closeout_assertions.py` 登记
   `_VERIFIERS` 与 `IN_SCOPE`。

### WP-I 收口资产登记与全量门

登记验证器、跑全量 m0 + 记录见证、两树复检、批次推送与回填。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/loaders tests/architecture/python tests/tooling -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向
uv run --frozen --no-sync python -B -m pytest tests/api tests/application -q <相关选择>

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal128_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal128_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 三国只读探查（成本路径 / 目录与 W-10 / 残余盘点） | 已定界 |
| EV-01 | EC-01 | run | `tools/refresh_free_model_catalog.py --check --read-at 2026-12-17` | PASS（字节一致；零价集合 3 元；`muse-ember-1.1-free` 退役点名） |
| EV-02 | EC-02 | test | commandcode 闭集 / 端点域 / 凭据面判据 | PASS（五模型闭集 + loopback + 默认拒 localhost；探测 200 / 82 条） |
| EV-03 | EC-03 | live | `assemble()` run 的 `GET /runs/{id}/cost` | PASS（`tier-20261201-v1` / frozen / model 维度 `ESTIMATED`；unpriced 仍 `MONETARY_UNAVAILABLE`） |
| EV-04 | EC-04 | test | 门锁四臂 | PASS（`test_gate_lock.py` 9 passed） |
| EV-05 | EC-05 | test | 多级回退链反证四臂 | PASS（回退单测 + e2e + 同源 AST 判据全绿） |
| EV-06 | EC-06 | test | 熔断零请求 / 重置 | PASS（`test_retrieval_circuit.py` 6 passed） |
| EV-07 | EC-07 | test | 并行认领 / 不双跑 / 取消 | PASS（`test_async_run_queue_parallel_workers.py` 6 passed；两套件 18 passed） |
| EV-08 | EC-08 | test | 读数 JSON + 验证器 | PASS（七组读数全绿；`verify_goal128` 0 FAIL；两树 sha256 相同） |

## 验收条件

- 八条 EC 全 PASS（每条有反证臂）；
- 凭据只进 `.env`；`AUTHORIZED_PAID_MODELS` 不动；默认 `EndpointUrlPolicy` 仍拒 localhost；
- 不新增域实体 / migration / ResourceType / 预算端口；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-17：建档。单轮 8 EC；四项拍板（W-10 全做 / W-2 一并修 / W-4 仓库内门锁 /
  W-1 熔断 + W-3 并行都做）。
- 2026-12-17：**收口**。八 EC 全 PASS；`RECHECK-20261217-128` = `PASS_WITH_WARNINGS`；
  证据 JSON 七组读数全绿；`verify_goal128` 0 FAIL；两树 `sha256` 相同。

## 影响报告

- **Domain/API/schema**：无新增域实体与 migration；端点/模型目录新增 `commandcode` 端点与五个
  模型定义（配置面）。
- **安全/凭据**：`COMMANDCODE_API_KEY` 值只进 gitignored `.env`；端点凭据只走 `credential_ref`；
  默认拒 localhost 不变；commandcode 只允许五个 `:free` 模型且不绑 agent/profile/fallback。
- **兼容性/迁移**：`test_free_model_only_policy.py` 端点域判据改签（新增断言，写理由）；
  API 夹具价表改为真实加载，unpriced 用例显式注入。
- **上游版本影响**：无新依赖。
- **如实登记**：不做全量打包验证；代理可达性由本机环境决定；W-5…W-8 继续留残余。
