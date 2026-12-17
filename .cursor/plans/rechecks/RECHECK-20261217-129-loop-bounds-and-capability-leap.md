---
id: RECHECK-20261217-129
slug: loop-bounds-and-capability-leap
title: GOAL-20261217-129 收口复检 —— 回路界收紧、检索驱动下一轮、实验修复回路、执行池与 Command Code 回退池
plan_id: PLAN-20261217-134
parent_goal: GOAL-20261217-129
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-18
updated_at: 2026-12-18
verifier: tools/verify_goal129_closeout.py
assertions: tools/goal129_closeout_assertions.py
verify_paths:
  - tools/verify_goal129_closeout.py
  - tools/goal129_closeout_assertions.py
---

# RECHECK-20261217-129

## 结论

七条 EC 均以**机械判据 + 反证臂**取证（判据文件在树、逐条可跑）。本轮在本树上重新执行
定向套件、静态三门与收口验证器，结论为 `PASS_WITH_WARNINGS`。警告项不是未完成的 EC，
而是**如实登记的边界**：两条口径偏差（`W-15` 闭式上界与精确 DP 不相等、`W-16` 兼容判据
的「绑定」取 provider 集）以及既有的射程边界（本地代理可达性、执行池只覆盖控制面、
跨 program 检索材料不读）。

## 检查结果

两树复检：`uv run --frozen --no-sync python -B tools/two_tree_recheck.py --script
tools/verify_goal129_closeout.py --root . --base-ref HEAD --verdict-current
.cursor/plans/goals/evidence/GOAL-20261217-129-verdict-current.txt --verdict-clean
.cursor/plans/goals/evidence/GOAL-20261217-129-verdict-clean.txt` ⇒ 两树 70 判词逐行相同、
`sha256` 同为 `a56077e395c52e9346b681af00463ad5f07a851f2abbacab151eb746f5023538`
（`TWO-TREE PASS`）。

| EC | 结论 | 判据（树内） |
| --- | --- | --- |
| EC-01 W-5 goto 感知上界 + 精确 DP | PASS | `tests/contracts/test_protocol_back_edges.py`（闭式 48 / 精确 32 并列登记）、`tests/contracts/test_direction_to_manuscript_protocol.py`（`worst_case_phases == 48`） |
| EC-02 W-6 按相工具面兼容登记 | PASS | `tests/architecture/python/test_per_phase_face_compatibility.py`（4 passed） |
| EC-03 检索→下一轮问题 | PASS | `tests/application/run_orchestration/test_prior_retrieval.py`（7 passed）、`examples/contracts/task_contracts.yaml`（立题合约引用要求） |
| EC-04 实验修复回路 | PASS | `examples/protocols/direction_to_manuscript_v1.yaml`（`experiment_failed → plan`）、`tests/application/run_orchestration/test_experiment_reentry_audit.py`（换一版两臂）、`tests/application/run_orchestration/test_experiment_task.py`（退出码 + 脱敏 stderr） |
| EC-05 执行面扩容 | PASS | `tests/api/test_async_run_queue_execution_pool.py`、`tests/api/test_async_run_queue_api.py`、`tests/api/test_async_run_queue_parallel_workers.py`（三类共 23 passed）、`GET /run-queue` |
| EC-06 Command Code 回退池 | PASS | `tests/loaders/test_commandcode_fallback_pool.py`（含代理 smoke 真跑 1 passed） |
| EC-07 收口证据与残余 | PASS | `.cursor/plans/goals/evidence/GOAL-20261217-129-live-readings.json`、`tools/verify_goal129_closeout.py`、`tools/goal129_closeout_assertions.py`、MAINLINE 阶梯与进展行 |

## 逐条证据

| EC | 取真读数 | 反证臂 |
| --- | --- | --- |
| EC-01 | 旗舰 12 相、四条回边：闭式 `12 + 1×9 + 3×6 + 1×9 = 48`；精确 DP `32`；上限 64。旧的乘积式 `192`、上一版和式 `72` 都会被拒。 | 旧式拒绝而新界接受的协议可编译（57 ≤ 64）；DP 超 64 的协议被判 `BACK_EDGE_PHASE_CEILING`；单回边时旧乘积式与新界逐字相同（6 / 64 两个边界）。 |
| EC-02 | 33 份出厂协议逐个编译：会话面 ⊆ 本相 provider 集（0 越界）、绑定 ⊆ 面（0 越界）；`CHANGED_CRITERIA` 三条登记逐条可对读。 | 合成「会话相绑定幽灵 provider」协议 ⇒ 判红并点名 `(analysis, ghost_provider)`；登记表条目缺失 / 理由为空 / 测试名找不到 ⇒ 红。 |
| EC-03 | 同一 program 上一轮 `retrieval_report` → 有界摘录（标识符在前、逐条截断标注）；只挂立题相（`research_question_proposal`）。 | 改上一轮制品 ⇒ 下一轮提示词变；摘掉制品 ⇒ 空集合带理由；删内容 ⇒ 理由说「读不到」而非「没有」；别的 program 读不到；无上一轮不报错。 |
| EC-04 | 旗舰 `experiment` 相 `on_result(experiment_failed → plan, k=1)`；shipped 失败判词带退出码与脱敏 stderr 尾；`metrics` 校验失败仍映射 `gate_rejected`。 | 重入写入同版脚本 ⇒ `_reentry_wrote_a_new_plan` 为 False（换一版为正控制）；无声明 ⇒ 不重入；超 k ⇒ 走既有失败路径。 |
| EC-05 | `RunQueueDispatcher` 认领在守护线程、执行在有界池（缺省 2 槽，`RESEARCHOS_RUN_QUEUE_EXECUTION_SLOTS` 可配）；启动前重读 canonical；`GET /run-queue` 给深度 / 在跑数 / 槽位。 | 两条 READY 同轮执行且 run_id 不同、不双跑；认领后取消 ⇒ 不启动；`execution_slots=1` ⇒ 串行（峰值并发 1）。 |
| EC-06 | `commandcode_free` 恰五个 `:free` 模型（primary crux-alpha）；`research_fast` 主目标仍是 `coding_beta` 并追加五候选；评审角色链逐条展开零命中；`AUTHORIZED_PAID_MODELS` 逐字不动；本地代理端口可达，crux-alpha smoke 真跑通过。 | 目标出现第六个模型 ⇒ 红；评审 profile 指向 commandcode ⇒ 红（合成目录臂）；授权集合被改 ⇒ 红；代理不可达 / 无凭据 ⇒ 点名 skip 而不是假装通过。 |
| EC-07 | 证据 JSON 七组读数；阶梯四域（检索 / 实验 / 复检 / 迭代）收录本 GOAL；残余 `W-1…W-16` 连续；验证器与断言集登记 `_VERIFIERS` / `IN_SCOPE`。 | 读数缺项 / 阶梯未收录 ⇒ 验证器断言红；残余断号 ⇒ 验证器红；验证器自身断言集按 `test_closeout_verifiers_run_their_own_assertions.py` 可执行且本树零判负。 |

## 判据/产品侧抓到并修的缺陷（本轮）

- **W-5 的「相等」要求不成立**：按 PLAN 给的递推实现的精确 DP 在旗舰上是 32，而闭式是 48。
  原因是运行期在判负相 `return _reenter(...)`，当遍剩余相被截断；闭式按「每个事件完整
  重跑后缀」计数，只是上界。**闭式保留为封顶值**，精确读数与差额登记 `W-15`，没有伪造相等。
- **后缀口径**：PLAN 写「按 DAG 传递闭包」，但运行期 `reentry_suffix` 重跑的是执行序后缀
  （链式协议上两者相差整条链）。判据取执行序后缀，理由写进 `back_edges.py` 的 docstring。
- **Command Code 不能进 `research_fast` 的默认链给工具角色用**：`validate_bundle` 要求角色
  默认 profile 的**每个** fallback 都满足硬能力，而 Command Code 只声明 `CHAT`。处置：两个
  要求 `TOOL_CALLING_NATIVE` 的角色改用逐字等价的 `research_fast_tools`（同 primary、同既有
  fallback），`research_fast` 才追加 Command Code 池。
- **旧断言集随语义演进**：`goal120/121/125/128` 的断言集里被本轮语义取代的条目按新事实更新
  （逐条留注释），不改任何 GOAL 的判据结论。

## 残余与边界

本 GOAL 内的残余按 `W-1…W-16` 本地编号（逐条原文见 GOAL 的「残余与未覆盖范围」节）。
需要拍板的两条：

- `W-15` 闭式上界（48）与精确 DP（32）不相等：是否改以精确 DP 作为封顶值？
- `W-16` 兼容判据的「绑定」口径：本轮取「面 ⊆ 本相 provider 集」；若要「面 ⊆ 显式绑定表」，
  须先给多份历史协议补绑定声明。

其余边界：检索腿依赖外部网络、成本量化到分、执行池只覆盖控制面、Localhost 代理需显式开关、
Command Code 能力未实测（只进回退池）、`prior_retrieval` 只在同一 program 内读上一轮。
