---
id: RECHECK-20261215-126
slug: loop-steady-state-and-egress
title: GOAL-20261215-126 收口复检 —— 自迭代回路稳态、五条复核闭环与出网白名单
plan_id: PLAN-20261215-131
parent_goal: GOAL-20261215-126
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-15
updated_at: 2026-12-15
verifier: tools/verify_goal126_closeout.py
assertions: tools/goal126_closeout_assertions.py
verify_paths:
  - tools/verify_goal126_closeout.py
  - tools/goal126_closeout_assertions.py
---

# RECHECK-20261215-126

## 结论

十条 EC 全部按**机械判据 + 反证/定向套件**取证；跨轮的两项 live 读数（成本与暂停）
落 `evidence/GOAL-20261215-126-live-readings.json` 与 `evidence/GOAL-20261215-126-pause.json`。
`PASS_WITH_WARNINGS` 的理由是 `W-46…W-48`：检索腿依赖外部网络、成本金额量化到分、
`POST /runs` 仍同步阻塞（暂停需并发请求）。

## 检查结果

| EC | 结论 |
| --- | --- |
| EC-01 旗舰写/执行会话面 | PASS |
| EC-02 旗舰活实验 acceptance 双门 | PASS |
| EC-03 成本可计量 + 警告消除 | PASS |
| EC-04 `artifact_read` digest 边缘 | PASS |
| EC-05 `PAUSED` 真跑 + 调度补偿 | PASS |
| EC-06 重入断点可续 + 失败归属 | PASS |
| EC-07 进程内出网白名单 | PASS |
| EC-08 点击可达 e2e | PASS |
| EC-09 自托管收尾（`.env` DSN + `install.ps1`） | PASS |
| EC-10 记录/见证卫生 | PASS |

## 逐条证据

| EC | 判据（树内） | 取真读数 | 反证臂 |
| --- | --- | --- | --- |
| EC-01 | `tests/architecture/python/test_goal126_flagship_session_tool_face.py` | 两个旗舰协议逐相声明两条能力、`review` 相绑定两个新 provider；其余会话相面仍空 | 撤 `review` 绑定 / 漏补一相能力 ⇒ 红并点名 |
| EC-02 | `tests/application/test_authored_experiment_needs_persisted_acceptance.py`、`tests/api/test_authored_acceptance_persists_on_freeze.py` | 四臂：只 profile / 只 acceptance / 都有 / shipped 无 acceptance | 缺一 ⇒ 点名拒；冻结事件带 `authored_experiments_accepted: true` |
| EC-03 | `tests/adapters/openhands/test_session_usage_reaches_run_cost.py` + live `GET /runs/{id}/cost` | 真实 run：`model` 维度 `ESTIMATED`、total `PARTIALLY_METERED` 有 `minor_units`、`Cost calculation failed` 零出现 | 未定价仍 `MONETARY_UNAVAILABLE`；同时存在 `MODEL_COST` 时不双计 |
| EC-04 | `tests/adapters/canonical/test_artifact_digest_edges.py` | 完整未知 / 截断 / 非 hex / 1:N 四类消息各不相同；64-hex id 命中优先 | 按压删 `sha256:` 点名分支 ⇒ 截断用例红（`press_run`） |
| EC-05 | `tests/application/ops/test_retry_dispatch_scheduler.py` + live `pause → resume` | 真实 run：`POST /pause` ⇒ `PAUSED`/`HELD`、无新任务；`POST /resume` ⇒ `continuation=RESUMED` ⇒ `SUCCEEDED` | 单次写失败同轮落停车态；持续失败进重试队列并由事件点名；未 pause 时 resume 409 |
| EC-06 | `tests/application/run_orchestration/test_reentry_resumes_after_crash.py`、`tests/api/test_reentry_failure_phase_attribution.py` | 先写重入事实 → crash → `resume_specs` 续回同一 `@iteration` 后缀；审计恰一份；终态失败时 `failed_phase=manuscript` | 不落事实 ⇒ 后缀丢失；不重建计数 ⇒ `max_iterations` 被绕过 |
| EC-07 | `tests/architecture/python/test_egress_whitelist_is_shared.py` | 全产品根无裸 `httpx.Client`；OTLP 构造前端点过 guard；未声明主机零 socket、空白名单全拒 | 删某 client 的 guard / 声明外主机 ⇒ 红 |
| EC-08 | `apps/web/tests/e2e/click-navigation.spec.ts` + `tests/tooling/test_click_navigation_journey_is_pure.py` | 从入口只点击侧栏到达 8 域并断言页面专属 testid（Playwright 1 passed） | 旅程含 `page.goto` 到被测路由 ⇒ 纯度判据红；撤导航 testid ⇒ e2e 点名域名 |
| EC-09 | `tests/tooling/test_selfhost_installer_parity.py` | 两脚本同键同退出码语义；`pwsh -DryRun` 实跑 exit 0 且不写文件；`.env.example` 分宿主/compose 两 DSN | 缺 `LLM_MAIN_KEY` 两者都拒绝；重跑不覆盖 |
| EC-10 | `tests/tooling/test_witness_marker_is_stale.py`、`tools/check_ledger_run_attribution.py --root .` | 台账 `problems=0`；标记带 `started_at`；旧标记按 pid 向后兼容 | 占位符写回 ⇒ 点名；死 pid + 时间戳仍 stale |

## 判据/产品侧抓到并修的缺陷

- 成本视图缺 `model` 维度的根因是 `usage_id="default"` 让 `entry_id` 成全局常量，同库第二次会话起整批记账撞 duplicate 并被 fail-open 吞掉；同时 `run_id` 从不写进会话用量。
- 旗舰链 authored 设计可绕过每 run acceptance：`accept_authored_experiments` 只在冻结上下文；改为随 `MANIFEST_FROZEN` payload 持久化，执行期双门判定。
- 同步 `POST /runs` 只在执行返回后落行 ⇒ 并发 `/pause` 永远看不到 RUNNING；执行前先落 RUNNING 行并把路由放进线程池。
- 重入后缀的 `@iteration` 键与 `BackEdgeState` 只在内存；先写重入记录 + 从 `phase.started` 事件恢复计数 + `resume_specs` 对齐同键后缀。
- `phase_verdict` 把重入失败的 `manuscript` 记成 `report`：读面按 `iteration` 取最新一次进入、终态失败时已开始未完成读为 FAILED。

## 残余与边界

`W-46` 外部检索可达性、`W-47` 成本分量化、`W-48` 同步 run 执行入口；`R-1…R-4` 声称边界
原样保留（不宣称旗舰链全绿、不宣称金额与上游逐分一致、容器网络仍是部署面边界、不宣称项目安全）。
