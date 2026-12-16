---
id: RECHECK-20261216-127
slug: research-code-orchestration-leap
title: GOAL-20261215-127 收口复检 —— 科研 / 代码 / 编排能力大改
plan_id: PLAN-20261215-132
parent_goal: GOAL-20261215-127
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-16
updated_at: 2026-12-16
verifier: tools/verify_goal127_closeout.py
assertions: tools/goal127_closeout_assertions.py
verify_paths:
  - tools/verify_goal127_closeout.py
  - tools/goal127_closeout_assertions.py
---

# RECHECK-20261216-127

## 结论

十二条 EC 均以**机械判据 + 反证臂**取证（判据文件在树、逐条可跑），本轮在本树上重新执行
定向套件与规模门，结论为 `PASS_WITH_WARNINGS`。警告项不是未完成的 EC，而是**如实登记的边界**：
外部检索可达性、成本金额口径、同步 run 入口、多窗口互斥、在途打断的协作式粒度、
以及回退只在 per-call 语义内生效（会话中途不切模型）等（见「残余与边界」）。

## 检查结果

| EC | 结论 | 判据（树内） |
| --- | --- | --- |
| EC-01 按相会话工具面 + 旗舰写/执行 | PASS | `tests/architecture/python/test_goal126_flagship_session_tool_face.py`、`test_session_tool_bindings_exposure.py`、`tests/application/preflight/test_preflight_session_tool_bindings.py` |
| EC-02 评审回边 + 闭集生产者 | PASS | `tests/application/run_orchestration/test_review_rejected_and_producers.py`（14 passed） |
| EC-03 StopConditions 运行期消费 + 预算硬停 | PASS | `tests/application/run_orchestration/test_stop_conditions_runtime.py` |
| EC-04 RoundLoop 产品接线 | PASS | `tests/application/run_orchestration/test_round_loop_product_wiring.py` |
| EC-05 检索降级 + 第二源 + 多跳 | PASS | `tests/application/run_orchestration/test_retrieval_failover_and_hop.py`（7 passed） |
| EC-06 实验真数据面 | PASS | `tests/application/test_experiment_data_artifact.py`（15 passed） |
| EC-07 旗舰 authored + 多臂 | PASS | `tests/api/test_arm_read_face_and_authored_plan_option.py` |
| EC-08 代码工具面补齐 | PASS | `tests/application/test_session_read_code_and_append.py`、`tests/application/test_session_exec_tool.py` |
| EC-09 异步 run 队列入口 | PASS | `tests/api/test_async_run_queue_api.py` |
| EC-10 暂停/取消打断在途容器 + 租约撤销 | PASS | `tests/application/test_session_exec_interrupt.py`、`tests/e2e/test_session_exec_tool_docker.py`（5 passed，含真容器暂停打断） |
| EC-11 LLM 主目标失败回退 | PASS | `tests/adapters/openhands/test_llm_fallback.py`、`tests/e2e/test_declared_fallback_on_the_run_path.py`（2 passed：有候选审计可读 / 无候选点名） |
| EC-12 阶梯前进 + 证据 + 残余 | PASS | `tests/tooling/test_mainline_research_ladder_advances.py` + 本收口验证器 |

## 逐条证据

| EC | 取真读数 | 反证臂 |
| --- | --- | --- |
| EC-01 | 两个旗舰协议的 `plan` / `manuscript` / `submission` 相声明并逐相绑定写/执行；`review` 保持；`editorial` / `revision` 不暴露；run-chain 相面为空 | 撤一条绑定 / 漏一相能力 ⇒ 判据点名相与 provider；给 `editorial` 加写能力 ⇒ 面泄漏红 |
| EC-02 | 两位评审都跑完才判负；组末判负命中 `review_rejected` 并回边到 `plan`（判词逐字进重入提示词）；`audit_incomplete` 由审计缺事实产生、`review_unavailable` 由模型不可用类别产生 | 摘掉生产者字段 ⇒ 分类为 None；未知 `when` ⇒ loader/schema 拒；无面板声明 ⇒ fail-fast |
| EC-03 | `max_iterations: 1` 的第二次重入被拒并点名 `stop_conditions max_iterations exhausted`；预算触顶拒重入并点名键；未声明停条件的协议逐字不变 | 超限仍重入 / 预算触顶仍重入 ⇒ 红；成功 run 不用满不报 `budget_exhausted` |
| EC-04 | `examples/config/round_loops.yaml` 经 `configured_round_loops()` 注入两组合根；`run.completed.rounds` 可读且 `stopped_by` 两臂可区分 | 不注入 ⇒ `round_loop_fields` 空、单遍；同相同时声明 `on_result` ⇒ 编译期拒 |
| EC-05 | 主源超时 + 第二源成功 ⇒ `RETRIEVAL_FALLBACK` 进 `annotations` 且证据指向实际使用的源；双失败 ⇒ 点名 `RETRIEVAL_UNAVAILABLE`；第二轮参数带第一轮 ids | 无 failover 声明 ⇒ 主源失败直接抛、备用零调用；永久失败不降级 |
| EC-06 | `data_artifact` 按 digest 校验后写 `/workspace/data/` 并设 `EXPERIMENT_PARAM_DATA_PATH`；换数据 ⇒ 指标变化；无数据 ⇒ 回落既有确定性数据 | 缺制品 / 坏 digest / 他 run 制品 ⇒ 点名拒；无声明 ⇒ 零回归 |
| EC-07 | `research_report_plan` 可声明 `script_source: authored`（双门照旧）；旗舰 `experiment` 接受 authored 设计块；两臂各一行且差异可见 | 无 acceptance ⇒ 拒冻 / 点名拒；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 False |
| EC-08 | `workspace.read.code` 在工具/策略/协议三面；`mode=append` 有界；`code.execute` 摘要带前 N 行与截断标注；参数 schema 非空 | 越界 / symlink / 无租约 / append 超限 ⇒ 点名拒；schema 为空 ⇒ 判据红 |
| EC-09 | `async: true` ⇒ READY 立即返回；守护线程原子认领（两线程只一个赢家）；READY 可取消且不被启动；同步路径逐字不变 | 两次认领同一条 ⇒ 只执行一次；取消后 ⇒ 不启动 |
| EC-10 | `cancelled` 探针读 canonical PAUSED/CANCELLED；真容器在暂停时一个轮询周期内被 kill 且无孤儿；租约撤销；摘要标注 `interrupted` / `interrupt_reason` | 不传探针 ⇒ 后端收到 `None`、旧行为逐字不变 |
| EC-11 | 主目标 5xx ⇒ 按 profile 声明候选回退一次，`model.resolved` 事件带 `FallbackAuditRecord`（`session_switched=False`），候选端点恰一次；无候选 ⇒ 失败正文点名主模型与 `no eligible fallback candidate` | 两候选时第二个零请求；配置/鉴权异常 `should_fallback` 为假；`session_switched=True` ⇒ 判据抛错；策略 AST 无 `switch_llm` |
| EC-12 | `evidence/GOAL-20261215-127-live-readings.json`：成本读面一次真 run（SUCCEEDED，四个维度，金额 `MONETARY_UNAVAILABLE` 不编造）+ 五组定向套件实跑汇总全绿；MAINLINE 四域引用本 GOAL；残余 `W-49…W-58` 连续 | 阶梯未收本 GOAL ⇒ `test_mainline_research_ladder_advances.py` 红；读数缺失 ⇒ 收口验证器红；残余断号 ⇒ 宪章读取器/判据红 |

## 判据/产品侧抓到并修的缺陷（本轮）

- `_arm_text` 在旗舰协议新增评审回边后假设「`max_iterations:` 唯一」 ⇒ 定位到错误的那一处；
  改为按 `goto: manuscript` 上下文定位 L2 回边，并保留「找不到就退回唯一一处」的断言。
- EC-11 首次实现让「无候选」的拒绝文本在重试预算耗尽时被历史的 `retry budget exhausted`
  覆盖 ⇒ 执行层保留带标记的可归因原文（普通瞬时失败的消息逐字不变）。
- 平台 8 类：`FallbackStrategy` 只在 `LLM` 实例上生效、包装与 `model_copy` 共享实例、
  回退 Metrics 必须手动并进主 Metrics（已沉淀 `MEM-20261216-247`）。

## 残余与边界

本 GOAL 内的残余按 `W-1…W-10` 本地编号（原编号在括号里，便于对读旧记录）：

`W-1`（原 W-49）外部检索可达性、`W-2`（原 W-50）成本金额量化到分、`W-3`（原 W-51）同步
run 入口保留、`W-4`（原 W-52）多窗口并发写者无互斥、`W-5`（原 W-53）回边使最坏相数增长、
`W-6`（原 W-54）按相工具面与既有协议多相声明的兼容逐条登记、`W-7`（原 W-55）
`data_artifact` 只接本 run 制品、`W-8`（原 W-56）在途打断是协作式探针、`W-9`（原 W-57）
LLM 回退只在 per-call 语义内（会话中途不切模型，切模型仍须 Fork/New Session）、`W-10`
（原 W-58）新提供商 Command Code 的目录集成与 `muse-ember-1.1-free` 下架后的零价集合刷新
留待下一轮。

声称边界 `R-1…R-4` 原样保留：不宣称旗舰链全绿、不宣称检索在任意网络下可用、
不宣称出网安全由进程内白名单单独保证、不宣称项目安全。
