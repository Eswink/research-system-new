---
id: RECHECK-20261217-128
slug: model-pool-and-concurrency-hardening
title: GOAL-20261217-128 收口复检 —— 模型池刷新、Command Code 本地代理与并发加固
plan_id: PLAN-20261217-133
parent_goal: GOAL-20261217-128
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-17
updated_at: 2026-12-17
verifier: tools/verify_goal128_closeout.py
assertions: tools/goal128_closeout_assertions.py
verify_paths:
  - tools/verify_goal128_closeout.py
  - tools/goal128_closeout_assertions.py
---

# RECHECK-20261217-128

## 结论

八条 EC 均以**机械判据 + 反证臂**取证（判据文件在树、逐条可跑），本轮在本树上重新执行
定向套件、静态三门与收口验证器，结论为 `PASS_WITH_WARNINGS`。警告项不是未完成的 EC，
而是**如实登记的边界**：本地代理可达性由本机环境决定、成本金额量化到分、门锁只覆盖两
见证入口、回退与熔断的射程边界、以及异步队列仍不做远程执行面扩容（见「残余与边界」）。

## 检查结果

两树复检：`uv run --frozen --no-sync python -B tools/two_tree_recheck.py --script
tools/verify_goal128_closeout.py --root . --base-ref HEAD --verdict-current
.cursor/plans/goals/evidence/GOAL-20261217-128-verdict-current.txt --verdict-clean
.cursor/plans/goals/evidence/GOAL-20261217-128-verdict-clean.txt` ⇒ 两树 80 判词逐行相同、
`sha256` 同为 `272166d4ee4a307bb217039611d746f01ffb8f1b5913afd0f2ed1cd700fb72b8`
（`TWO-TREE PASS`）。

| EC | 结论 | 判据（树内） |
| --- | --- | --- |
| EC-01 零价集合实查刷新 + 退役点名 | PASS | `tests/loaders/test_free_model_only_policy.py`（19 passed，1 skipped）、`tests/fixtures/free_models_catalog.json`（`read_at: 2026-12-17`） |
| EC-02 Command Code 本地代理 endpoint + 五模型闭集 | PASS | `tests/loaders/test_free_model_only_policy.py::TestTheCommandCodeLocalProxyEndpoint`、`tests/loaders/test_pricing_loaders.py` |
| EC-03 成本读面 `unpriced_v1` 根因修实 | PASS | `tests/api/test_operations_api.py`（新增 `test_cost_endpoint_uses_the_shipped_tier_pricing`；unpriced 用例显式注入）、证据 JSON `cost` 读数 |
| EC-04 多窗口工作树门锁 | PASS | `tests/tooling/test_gate_lock.py`（9 passed） |
| EC-05 LLM 多级回退链 | PASS | `tests/adapters/openhands/test_llm_fallback.py`、`tests/e2e/test_declared_fallback_on_the_run_path.py`、`tests/architecture/python/test_live_failure_paths_same_source.py` |
| EC-06 检索熔断状态 | PASS | `tests/application/run_orchestration/test_retrieval_circuit.py`（6 passed） |
| EC-07 异步队列并行消费 | PASS | `tests/api/test_async_run_queue_parallel_workers.py`（6 passed）、`tests/api/test_async_run_queue_api.py` |
| EC-08 收口证据与残余 | PASS | `.cursor/plans/goals/evidence/GOAL-20261217-128-live-readings.json`、`tools/verify_goal128_closeout.py`、`tools/goal128_closeout_assertions.py`、MAINLINE 阶梯与进展行 |

## 逐条证据

| EC | 取真读数 | 反证臂 |
| --- | --- | --- |
| EC-01 | `tools/refresh_free_model_catalog.py --check --read-at 2026-12-17` 与夹具字节一致；零价集合 3 元 `{beam-contributor, iceman-contributor-free, subq-savant-1.4-free}`；`muse-ember-1.1-free` 在退役表逐个点名且不在 `allow_models`；`AUTHORIZED_PAID_MODELS` 仍是两个授权模型 | 夹具与 live 不一致 ⇒ `--check` 非零；下架名留在零价集合或 `allow_models` ⇒ 判据红；`AUTHORIZED_PAID_MODELS` 被改 ⇒ 判据红；空真守卫（夹具条数 > 0、零价集合非空） |
| EC-02 | 只读探测 `GET http://127.0.0.1:3425/v1/models` 返回 200、82 条，五个 `:free` 模型全部在列；`commandcode` 端点 `OPENAI_COMPATIBLE`、`credential_ref: COMMANDCODE_API_KEY`、`base_url` 为 loopback；`models.yaml` 恰五个绑定且不绑任何 agent / model_profile / fallback；凭据值只在 gitignored `.env`（未回显、未进任何跟踪文件） | 闭集外 / 非 `:free` 模型 ⇒ 判据红；非 loopback `base_url` ⇒ 端点判据红；`extra_headers` 写凭据 ⇒ 判据红；默认 `EndpointUrlPolicy` 放行 localhost ⇒ 判据红；凭据值出现在跟踪文件 ⇒ 凭据审计红 |
| EC-03 | `assemble()` 起的 run `SUCCEEDED`；`GET /runs/{id}/cost` 读数为 `pricing_version: tier-20261201-v1`、`pricing_frozen: true`、`pricing_degraded_reason: null`、model 维度 `ESTIMATED`（3 minor units）；未定价表仍 `MONETARY_UNAVAILABLE` | 把夹具改回 `unpriced_table()` ⇒ 红；未定价模型仍 `MONETARY_UNAVAILABLE`（不报 0）；unpriced 用例显式注入保留语义 |
| EC-04 | `tools/gate_lock.py` 跨进程文件锁（`.cursor/runtime/gate.lock`，含 pid + 获取时间 + token）；两见证入口非只读路径取共享 `gate` 锁、`finally` 释放；第二窗口启动退出 3 并点名持有者 pid；死 pid / 超时陈旧锁自动接管并点名；`--verify-only` 不取锁 | 两进程同时抢锁只有一个赢家；死 pid 陈旧锁可接管；正常结束可再取；持有期间第二窗口被点名拒绝；`--verify-only` 不阻塞 |
| EC-05 | `DeclaredFallbackStrategy.try_fallback` 按声明顺序遍历 `self._candidates`，每候选至多一次，首个成功即返回；每次尝试产出一条 `FallbackAuditRecord`（`session_switched=False`）；全败点名主模型与全部候选失败摘要；无候选点名不含候选 | 首败次成 ⇒ 成功且审计两条；两候选全败 ⇒ 点名两个且无第三请求；顺序反转 ⇒ 尝试顺序随声明；`session_switched=True` ⇒ 判据抛错；源码 AST 判据：`call_fn(` 恰一次、单 for 循环、无 while / break |
| EC-06 | `RetrievalCircuitState` 按 `(run_id, provider_id)` 分键并复用 `packages/domain/circuit_breaker.py` 的 `apply_failure` / `apply_success`；连续失败达阈值（出厂 `RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD = 2`）进 `OPEN`，后续调用零请求并记 `RETRIEVAL_OPEN_CIRCUIT`（有 failover 时同记 `FALLBACK`）；成功一次重置；状态可读（`state_for` / `snapshot`） | 阈值失败后下一次调用 provider mock 计数为 0 且点名 `RETRIEVAL_OPEN_CIRCUIT`；阈值前仍按既有 failover 逻辑；成功一次后恢复调用；不声明阈值 ⇒ 行为逐字不变；每 run 隔离（`{"europe_pmc": "OPEN", "ncbi_eutils": "CLOSED"}`） |
| EC-07 | `RunQueueDispatcher(workers>=2)`（缺省 `DEFAULT_RUN_QUEUE_WORKERS = 2`）每轮用 `ThreadPoolExecutor(max_workers=self._workers)` 并发认领/派发；认领原子性由 store 的条件更新 / `FOR UPDATE SKIP LOCKED` 保证；两 READY 行由两个工作线程推进到终态；READY 取消不被派发；`workers=1` 旧语义逐字不变；`workers < 1` 构造期点名拒 | 两 READY 行两线程 run_id 不同；同一行两次认领只有一个赢家；取消的 READY 保持 CANCELLED 且不派发；`workers=1` 一轮最多认领一条 |
| EC-08 | 证据 JSON 七组读数与 summary 全 true；MAINLINE 阶梯「检索」「迭代」两行 `依据 GOAL` 收录本 GOAL，进展行指向本复检；残余 `W-1…W-11` 连续；`verify_goal128` 在 `_VERIFIERS`、`goal128_closeout_assertions.py` 与验证器在 `IN_SCOPE` | 读数缺项 / 阶梯未收本 GOAL ⇒ 收口验证器或阶梯判据红；残余断号 ⇒ 宪章读取器/判据红；验证器自身断言集按 `test_closeout_verifiers_run_their_own_assertions.py` 可执行且本树零判负 |

## 判据/产品侧抓到并修的缺陷（本轮）

- 门锁的原子发布：第一版用 `os.open(O_CREAT|O_EXCL)` 建锁文件后再写内容，输家在写内容前的
  空文件窗口里把不可解析内容当作陈旧锁并接管 ⇒ 抢锁测试偶发两个赢家。改为临时文件写完后
  `os.link` 原子发布（`FileExistsError` / `PermissionError` 都按已占用处理）。
- `RunQueueDispatcher` 的并行认领不另加锁：认领原子性已在 store 的 `claim_ready_run()` 里，
  在 dispatcher 再加一把锁反而会把并行退化成串行。
- `tests/api/run_fixtures.py` 的 `unpriced_table()` 是测试夹具在撒谎：产品两组合根一直经
  `_load_pricing()` 载入 `tier-20261201-v1`，夹具却写死未定价表，令 live 成本读数落
  `unpriced_v1`。夹具改为真实加载，unpriced 用例显式注入。

## 残余与边界

本 GOAL 内的残余按 `W-1…W-11` 本地编号（逐条原文见 GOAL 的「残余与未覆盖范围」节）：

`W-1` 检索腿依赖外部网络（本轮补每 run 熔断，不保证外部源可用）、`W-2` 成本金额量化到分、
`W-3` 异步入口并行消费但不做多 worker 分发 / 远程执行面扩容、`W-4` 门锁只覆盖两见证入口、
`W-5` 评审回边使 `worst_case_phases` 随 `max_iterations` 增长（旗舰 60 / 64）、
`W-6` 按相工具面与既有协议多相声明的兼容须逐条登记、`W-7` `data_artifact` 只接本 run 制品、
`W-8` 在途打断是协作式探针、`W-9` LLM 回退按声明候选逐个一次但会话中途不切模型、
`W-10` 零价集合刷新与 Command Code 本地代理端点的可达性 / 稳定性由本机环境决定、
`W-11` 本地代理是 localhost 地址，默认 `EndpointUrlPolicy` 仍拒 localhost（运维开关）。

声称边界 `R-1…R-4` 原样保留：不宣称 Command Code 本地代理在任意机器可用、不宣称成本金额与
上游逐分一致、不宣称多窗口互斥覆盖所有工具、不宣称项目安全。
