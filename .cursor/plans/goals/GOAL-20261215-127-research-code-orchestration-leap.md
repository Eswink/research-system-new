---
id: GOAL-20261215-127
slug: research-code-orchestration-leap
title: 科研 / 代码 / 编排能力大改 —— 评审回边、生产者、停条件、检索降级、真数据、折叠工具面与异步入口
status: ACHIEVED
created_at: 2026-12-15
updated_at: 2026-12-16
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261216-127-research-code-orchestration-leap.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 95（GOAL 号 127）。用户 2026-12-15 要求：在序 94 稳态之上，让科研 Agent 的科研能力、
    代码与编排能力有大幅度提升；拍板五项：① 单轮大改（不拆两轮）；② 写/执行工具扩到旗舰
    会话相（plan / manuscript / submission）；③ 实验接真数据（experiment_design.data_artifact）；
    ④ 评审回边 + audit_incomplete / review_unavailable 生产者全部做；⑤ 异步 run 队列入口 +
    暂停可打断在途容器。沿用全权限预授权；本地优先 · 批次推送：每 cycle 只跑本地门，
    push 与 CI 只在收口时一次。收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261215-126
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  在序 94 稳态之上，把旗舰链的科研能力、代码工具面和编排能力一起抬一档：评审可判负并回边改稿、
  审计与评审不可用有真生产者、停条件与多轮回环运行期生效、检索可降级/多跳、实验接真数据、
  计划可写脚本进旗舰链、会话工具面补齐可读可改、异步 run 入口与暂停打断在途容器、LLM 主目标
  失败可回退。
exit_criteria:
  - id: EC-01
    criterion: >-
      **按相会话工具面 + 写/执行扩到旗舰会话相（W-42）**：今天 `session_tool_face`
      （`packages/application/session_tool_face.py:46-54`）是**整份协议 `tool_requirements`
      provider 并集 − 本相 run-chain 排除**；旗舰协议里写/执行工具只在 `review` 相可见
      （`services/api/session_tool_support.py:80,82` 已绑定两 provider）。要求：① 会话工具面
      收紧为「**本相自己声明的能力**所属 provider − 本相 run-chain 排除」（或等效的按相规则）；
      ② `direction_to_manuscript_v1.yaml` 与 `direction_to_report_v2.yaml` 的 `plan`、
      `manuscript`、`submission` 相拿到 `workspace.write.code` + `code.execute`（逐相
      `session_tool_bindings` 绑定 `authoring_write` / `code_exec`）；`review` 相保持；
      run-chain 相面仍空；`editorial` / `revision` 相不暴露写/执行；③ 既有协议面判据
      （`tests/architecture/python/test_session_tool_bindings_exposure.py`、
      `test_goal126_flagship_session_tool_face.py`、`tests/application/preflight/test_preflight_session_tool_bindings.py`）
      与 preflight 会话面覆盖判据同步更新，逐条写理由。
    verify: >-
      结构判据：逐会话相断言 `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定 provider 集`；
      旗舰 `plan` / `manuscript` / `submission` / `review` 的面含 `authoring_write` 与
      `code_exec`；`editorial` / `revision` 不含；run-chain 相泄漏表为空。反证：某相漏绑 ⇒
      红并点名相与 provider；撤一条绑定 ⇒ 红；把写/执行加进 `editorial` 能力列表 ⇒ 面泄漏红。
    status: PASS
  - id: EC-02
    criterion: >-
      **旗舰评审回边 + 闭集生产者（W-10 / W-11）**：`BackEdgeWhen` 闭集（`packages/domain/protocols.py:197-215`）
      加 `review_rejected`（schema `schemas/protocol.schema.json` 同步）；`COMPLETE_THEN_JUDGE`
      组末聚合判负（`packages/application/run_orchestration/review_panel_judging.py:106-121`）
      不再直接 `deps.fail`，而是走 `rejection_for`（**先评完再判负**，判词逐字进重入提示词）；
      旗舰 `direction_to_manuscript_v1.yaml` 的 `review` 相声明
      `on_result: [{when: review_rejected, goto: plan, max_iterations: 1}]`（`worst_case_phases`
      与既有 `tests/contracts/test_direction_to_manuscript_protocol.py:139` 断言同步，若超上限须
      写理由或改 goto 目标）；`audit_incomplete`（审计 payload 缺必需事实）与
      `review_unavailable`（评审模型不可用）在 `failure_step` 有**真生产者**传入。
    verify: >-
      反证四臂：① 两位评审都跑完（`panels` 计数 = 2）才进入回边；② 评审判负 ⇒ 回边到 plan
      且第二次进入 plan 的提示词含逐字判词；③ 缺 `audit_incomplete` 生产者 ⇒ 判据红；
      ④ 未知 `when` ⇒ schema 拒。既有 `panel_rejection` 的公开语义（失败消息点名全体票型）
      保留或写理由。
    status: PASS
  - id: EC-03
    criterion: >-
      **StopConditions 运行期消费 + 预算硬停（W-6）**：`CompiledStopCondition`
      （`packages/application/protocol_compile/compiler.py:117-127`）今天运行期零消费。要求：
      ① `failure_step` / 回边前读 `CompiledStopCondition`：`max_iterations` 耗尽 ⇒ 拒重入并落
      点名停止理由（进事件 / 读面）；② `budget_exhausted: true` 且 `BudgetLedger` 用量触及
      `examples/config/budgets.yaml` 的 hard limit ⇒ 拒重入并点名；③ 既有 `run_loop_budget`
      读面语义不撒谎（成功 run 不用满不报 `budget_exhausted`）。
    verify: >-
      反证：`max_iterations: 1` 协议第二次重入被拒且理由可读；超限仍重入 ⇒ 红；预算触顶
      仍重入 ⇒ 红；未声明 stop_conditions 的协议行为逐字节不变。
    status: PASS
  - id: EC-04
    criterion: >-
      **RoundLoop 产品组合根接线（W-7）**：今天 `round_loops` 缺省 `()`，两组合根均不注入
      （`packages/application/run_orchestration/dependencies.py:83`、
      `services/api/composition.py:300`、`services/api/pg_composition.py:285`）。要求：装配面经
      项目 / 配置文件声明一条 `round_loop` 并注入 `OrchestrationDependencies.round_loops`
      （两组合根同链）；既有 `execute_rounds`（`round_loop_runner.py`）跑 2 轮 + 结论停止 /
      护栏停止进 `run.completed.rounds` 读面。
    verify: >-
      反证：不注入 ⇒ 现状单遍（`rounds` 键缺席）；注入后 `run.completed.rounds` 出现且
      `stopped_by` 可区分；与 `on_result` 同相冲突仍在编译期被拒。
    status: PASS
  - id: EC-05
    criterion: >-
      **检索降级 + 第二源 + 多跳（W-46）**：今天只造 `europe_pmc` 一个 provider
      （`services/api/retrieval_wiring.py:111-127`），无 fallback / 降级状态；`plan_fallback`
      是死缝。要求：① 主源超时 / 不可用 ⇒ 回退第二检索源（`ncbi_eutils`，`retrieval_wiring`
      同时造两实例，按 provider 顺序 failover）并落 `RETRIEVAL_FALLBACK` 事实（事件 / 证据
      来源可读）；② 两者都不可用 ⇒ 点名 `RETRIEVAL_UNAVAILABLE`（不是无消息超时）；③ 支持从
      上一轮结果 ids 派生下一跳检索参数（`ids_from_previous` 链式一跳）。
    verify: >-
      反证：主源超时 + 备用成功 ⇒ 回退事实可见；双失败 ⇒ 点名；无 fallback 声明 ⇒ 行为逐字
      不变；链式一跳：第二轮检索参数带第一轮 ids。
    status: PASS
  - id: EC-06
    criterion: >-
      **实验真数据面**：今天白名单脚本自备固定 seed 数据（
      `examples/experiments/analysis_group_comparison.py:29-43`），`experiment_design` 只有
      `arms` / `script` / `script_source` / `script_text`（`design_from_plan.py:304-330`、
      `design_script.py:42-66`），`ExperimentExecutionRequest` 无 data 字段，容器只挂
      `workspace:{workdir}`。要求：① `experiment_design` 增可选 `data_artifact`（artifact id
      或本 run 制品后缀）；② 执行前按 digest 校验（未知 / 不匹配 / 非本 run 点名拒），把字节
      写进沙箱工作区 `/workspace/data/` 并设 `EXPERIMENT_PARAM_DATA_PATH`；③
      `ExperimentExecutionRequest` 增 `data_digest` 进 `ExperimentRunSpec.input_digest`；
      ④ `analysis_group_comparison.py` 有数据文件时读它，否则回落既有确定性数据（零回归）。
    verify: >-
      反证：缺数据制品 ⇒ 点名拒；损坏 digest ⇒ 点名拒；换数据字节 ⇒ 指标读数变化（非 seed）；
      无 data_artifact ⇒ 既有行为逐字不变。
    status: PASS
  - id: EC-07
    criterion: >-
      **计划可写脚本接进旗舰链 + 多臂**：`research_report_plan` 合约
      （`examples/contracts/task_contracts.yaml:677-736`）purpose 增 `script_source: authored`
      可选说明（仍受具名 profile + 每 run acceptance 双门）；旗舰 `experiment` 相
      `experiment: {}` 的 `experiment_execution` 合约接受 authored 设计块（走既有
      `plan_authored_script` / `authorize_authored`）；多臂结果聚合进 run 读面
      （`arm_comparison` / 两臂各一行且差异可见）。
    verify: >-
      反证：无 acceptance ⇒ 拒冻 / 点名拒；shipped 设计零回归；两臂结果各一行且差异可见；
      `AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`。
    status: PASS
  - id: EC-08
    criterion: >-
      **代码工具面补齐**：会话工具侧今天只有整文件 `workspace_write`（≤256 KiB，无 read /
      append / edit）与 `code_execute`（argv / timeout / cwd，摘要只回 artifact 引用）。
      要求：① 补 `workspace.read.code`（在工作区读文件，前缀 + 大小上限，symlink 拒）；
      ② `workspace.write.code` 增 `mode=append`（有界）；③ `code.execute` 输出摘要进上下文
      （前 N 行 / 截断标注）；④ 结构判据钉住参数 schema 非空（防空参调用）与约束表覆盖工具面 /
      执行面 / preflight 三面。
    verify: >-
      反证：越界路径 / symlink / 无租约各点名拒；`mode=append` 超上限拒；参数 schema 为空 ⇒
      判据红；无 `workspace.read.code` 绑定 ⇒ preflight 会话面判据红。
    status: PASS
  - id: EC-09
    criterion: >-
      **异步 run 队列入口（W-48）**：`POST /projects/{project_id}/runs`
      （`services/api/routers/runs.py:110-145`）今天同步在线程池内跑完整链。要求：① 支持
      `async: true` ⇒ run 行置 `READY` 立即返回 run_id（同步路径逐字不变）；② 控制面守护线程
      （仿 `ExperimentQueueDispatcher` + `ScheduleJob` / `PeriodicDaemon`，`services/api/scheduler.py:30-120`）
      原子认领 `READY` 并启动执行；③ `READY` 可被取消；④ 重复认领不双跑。
    verify: >-
      反证：async 响应 < 1s 且 run 随后到终态；`READY` 取消 ⇒ `CANCELLED` 不被启动；
      两次认领同一条 ⇒ 只执行一次；同步路径逐字不变。
    status: PASS
  - id: EC-10
    criterion: >-
      **暂停 / 取消打断在途容器 + 租约撤销（W-44）**：`CodeExecProvider`
      （`adapters/execution/code_exec_provider.py:84-110`）调 `backend.execute` 不传
      `cancelled`，而 `DockerExecutionBackend.execute(..., cancelled=)` 与 `_wait` 探针已存在
      （`adapters/execution/docker_backend.py:403-428`）。要求：① `CodeExecProvider` 把
      `cancelled` 探针（读 canonical run state 的 pause / cancel）传 backend；② 暂停 / 取消 ⇒
      在途容器一个轮询周期内被 kill（非等超时）、租约撤销；③ 读面如实标注打断。
    verify: >-
      反证：pause 期间 60s `code.execute` 在一个轮询周期内结束；不传探针 ⇒ 旧行为逐字不变；
      容器被 kill 后无孤儿容器。
    status: PASS
  - id: EC-11
    criterion: >-
      **LLM 主目标失败回退（W-1）**：`plan_fallback`（`packages/application/model_relay/fallback.py`）
      是死缝；`session_llm_factory`（`services/api/runtime_support.py:152-172`）直调 `build_llm`。
      要求：主目标瞬时失败（relay 5xx / timeout）按声明候选回退一次并落 `FallbackAuditRecord`；
      `allow_session_switch=False` 语义保持（会话中途默认不切模型）；无候选 ⇒ 点名。
    verify: >-
      反证：主失败 + 无候选 ⇒ 点名；有候选 ⇒ 回退审计可见且只回退一次；会话中途切换 ⇒ 判据红。
    status: PASS
  - id: EC-12
    criterion: >-
      **阶梯前进 + 证据 + 残余**：MAINLINE 阶梯「检索 / 实验 / 复检 / 迭代」四域的
      「当前级 / 依据 GOAL」同步前进（引用 GOAL-20261215-127）并保留下一级；证据 JSON 落
      `evidence/GOAL-20261215-127-live-readings.json`（成本 / 暂停 / 回边 / 检索降级 / 数据面
      真跑读数）；GOAL 残余按本 GOAL 内编号连续（`W-1…`；承接的旧编号在正文注明）。
    verify: >-
      反证：阶梯未收本 GOAL ⇒ `test_mainline_research_ladder_advances.py` 红；读数缺失 ⇒
      收口验证器红；残余编号断号 ⇒ 判据红。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git commit --amend / git rebase / git push --force
    - 把 sha 写进承载它的那次提交；回填提交不列自己
    - 用 _UNTAGGED_EXEMPT 加新条目
    - 放松策略约束（workspace.write.code 租约 + /code；code.execute 沙箱；AUTHORED_ALLOWED_BY_DEFAULT 仍 False）
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 把凭据打进镜像；不自托管默认暴露公网
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - 评审回边若需改既有面板公开语义（panels 计数 / 失败消息）而不只是接回边
  - 按相工具面收紧若与既有出厂协议的多相声明不兼容
  - 异步入口若需要新增域状态或表结构
  - 实验数据面若需要新增域实体或 migration
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261215-132-research-code-orchestration-leap.md
memory_entries:
  - .cursor/memory/entries/MEM-20261216-247-sdk-fallback-strategy-wiring-and-metrics-merge.md
---

# GOAL-20261215-127 — 科研 / 代码 / 编排能力大改

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-126 把稳态、五条复核闭环与出网白名单收口；本轮在稳态之上，
把旗舰链的科研能力、代码工具面和编排能力一起抬一档。

**建档依据（2026-12-15 实测，HEAD `f5da6ec1`）**

### 旗舰会话工具面

| 事实 | 落点 |
| --- | --- |
| 写/执行只在 `review` 相可见；`session_tool_face` = 整份协议 provider 并集 − 本相 run-chain 排除（W-42） | `examples/protocols/direction_to_manuscript_v1.yaml:143-177`、`direction_to_report_v2.yaml:186-227`、`packages/application/session_tool_face.py:46-54` |
| 绑定表已有 `workspace.write.code` / `code.execute` | `services/api/session_tool_support.py:80,82` |
| 既有面判据：绑定暴露 / preflight 会话面覆盖 | `tests/architecture/python/test_session_tool_bindings_exposure.py`、`test_goal126_flagship_session_tool_face.py`、`tests/application/preflight/test_preflight_session_tool_bindings.py` |

### 失败回边与生产者

| 事实 | 落点 |
| --- | --- |
| `classify_rejection` 认 `audit_incomplete` / `review_unavailable`，全仓无生产者 | `packages/application/run_orchestration/back_edges_runtime.py:113-137`、`phase_failures.py:94-129` |
| `COMPLETE_THEN_JUDGE` 组末判负直接 `deps.fail`，不进 L2 | `packages/application/run_orchestration/review_panel_judging.py:106-121` |
| 旗舰链只有 `report.on_result(gate_rejected → manuscript, max_iterations 3)` | `examples/protocols/direction_to_manuscript_v1.yaml:381-384` |

### 停条件 / 回环 / 检索 / 实验 / 代码 / 编排

| 事实 | 落点 |
| --- | --- |
| `StopConditions` 编译后运行期零消费（W-6） | `packages/application/protocol_compile/compiler.py:117-127`、`services/api/run_loop_budget.py:38-52` |
| `RoundLoop` 产品组合根零接线（W-7） | `packages/application/run_orchestration/dependencies.py:83`、`services/api/composition.py:300`、`services/api/pg_composition.py:285` |
| 只造 `europe_pmc` 一个 provider；无 fallback / 降级；`plan_fallback` 死缝（W-46 / W-1） | `services/api/retrieval_wiring.py:111-127`、`services/api/runtime_support.py:152-172`、`packages/application/model_relay/fallback.py` |
| 实验脚本自备固定 seed 数据；`experiment_design` 无 data 键（W-4） | `examples/experiments/analysis_group_comparison.py:29-43`、`packages/application/experiments/design_from_plan.py:304-330`、`design_script.py:42-66` |
| 只有整文件 `workspace_write`；`code_execute` 不传 `cancelled` | `adapters/canonical/authoring_write_provider.py:53-120`、`adapters/execution/code_exec_provider.py:84-110`、`adapters/execution/docker_backend.py:403-428` |
| `POST /runs` 同步在线程池内跑完整链；`READY` 态存在但无队列消费（W-48 / W-44） | `services/api/routers/runs.py:110-145`、`services/api/run_execution.py:238-288`、`packages/domain/run_state.py` |

**如实登记（不得读成已完成）**：

- 本轮是**能力扩张**而非稳态修复：回边 / 闭集 / 会话工具面 / 停条件都动既有判据，必须逐条写理由
  与反证臂。
- **不放松策略约束**：`workspace.write.code` 租约 + `/code`；`code.execute` 沙箱；
  `AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；authored 仍要具名 profile + 每 run acceptance。
- 不新增域实体 / migration / `ResourceType` / 预算端口；`READY` 是既有状态枚举成员，不新增状态。
- 回边扩展保持闭集语义（未知 `when` 在 schema 拒）。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。

**记账的自我指涉边界**：内容提交不写自己的 sha；回填提交是 record-only、不列自己；
**禁止 `amend`**；只追加提交。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次 + 记录见证。

**收口顺序**：① 记录定稿（含翻终态 + 复检定稿）→ ② 全量 m0 + witness →
③ 记录见证 → ④ `git pull --ff-only` → ⑤ `git push origin main` →
⑥ 轮询该批 tip 的八 job → ⑦ **回填 run id**（record-only，不列自己）。

## 单 cycle SOP

① derive → ② 执行（每 WP 独立 commit，只加显式路径）→ ③ 定向门 →
④ 本地 commit（不 push）→ ⑤ 回写 EC/日志/残余（`W-NN` 连续）→ ⑥ 循环或收口。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑见证 → 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；不改产品迁就判据 |
| (ii) 环境资源型 | `rerun-failed-jobs`；绝不动阈值 |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal127` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：十二条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 改验证栈的 `internal: true` / `enable_ip_masquerade: "false"` | 那是刻意的默认安全声明 |
| 3 | 改 `AUTHORED_ALLOWED_BY_DEFAULT` 或放松策略约束 | 安全姿态变更，需用户单独拍板 |
| 4 | 新增域实体 / migration / `ResourceType` / 预算端口 | 用户长期约束 |
| 5 | 改 `REVIEW_SCORE` / `panel_rejection` / `NOT_JUDGED` 的公开语义 | 判据逐字钉死 |
| 6 | 做 W-5 / W-13 / W-28 / W-39 | 本轮明确不做，继续留残余 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `02bc2291`（建档；CI 台账同记） | 治理 `validate_bundle.py` 绿；记录面判据绿 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | — | EC-01…12 全 PENDING | cycle 1 = WP-A 按相会话工具面（EC-01） |
| 1 | WP-A（EC-01） | `67d49ce6` | 按相会话工具面 + 旗舰逐相绑定：`test_goal126_flagship_session_tool_face` / `test_session_tool_bindings_exposure` / `test_preflight_session_tool_bindings` 全绿 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 既有协议面判据逐条改签（按相收紧，理由写在各判据 docstring）；未放松任何策略约束 | EC-02…12 PENDING | cycle 2 |
| 2 | WP-B（EC-02） | `974aa8bc` | `test_review_rejected_and_producers.py` **14 passed**；协议 schema / 旗舰 `on_result` 同步 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 面板组末判负改走 `rejection_for`；`audit_incomplete` / `review_unavailable` 真生产者 | EC-03…12 PENDING | cycle 3 |
| 3 | WP-C（EC-03） | `f4d8e0da` | `test_stop_conditions_runtime.py` **10 passed**（max_iterations 拒重入 / 预算触顶 / 三反证） | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 预算策略随 runner 注入；未新增 ResourceType 或预算端口 | EC-04…12 PENDING | cycle 4 |
| 4 | WP-D（EC-04） | `6dae56c1` | `test_round_loop_product_wiring.py` 全绿（配置声明 / 两组合根 / 反证） | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 配置面声明循环，不硬编码；同相 `on_result` 冲突仍编译期拒 | EC-05…12 PENDING | cycle 5 |
| 5 | WP-E（EC-05） | `93c9a6e1` | `test_retrieval_failover_and_hop.py` **7 passed**；历史断言集两处按搬移改签 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | `RETRIEVAL_FALLBACK` 标注进 `annotated` 读面；双失败点名；链式一跳 | EC-06…12 PENDING | cycle 6 |
| 6 | WP-F（EC-06） | `e3964a15` | `test_experiment_data_artifact.py` **15 passed** + 镜像内容判据 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | data_artifact 按 digest 校验、写沙箱数据目录、设参数；无声明零回归 | EC-07…12 PENDING | cycle 7 |
| 7 | WP-G（EC-07） | `d3f253b8` | `test_arm_read_face_and_authored_plan_option.py` 全绿；OpenAPI 快照同轮重生成 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 多臂身份进读面；authored 双门照旧 | EC-08…12 PENDING | cycle 8 |
| 8 | WP-H（EC-08） | `83190843` | `test_session_read_code_and_append.py` / `test_session_exec_tool.py` / `test_session_exec_tool_docker.py` 全绿 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | `_arm_text` 随评审回边改定位；工具面三面同步（工具 / 策略 / 协议） | EC-09…12 PENDING | cycle 9 |
| 9 | WP-I（EC-09） | `60aff74f` | `test_async_run_queue_api.py` **9 passed**；架构 + 契约 989 passed / 72 skipped | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 条件 UPDATE 仲裁认领；异步行保留 trace / authored 字段 | EC-10…12 PENDING | cycle 10 |
| 10 | WP-J（EC-10） | `131bcc12` | `test_session_exec_interrupt.py` **8 passed**；Docker e2e 5 passed（暂停打断 60s 容器） | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 探针读 canonical 状态；打断撤销租约并标注读面 | EC-11…12 PENDING | cycle 11 |
| 11 | WP-K（EC-11） | `28791449`（规模修复）、`74d426ee` | 策略单测 8 passed、工厂 14 passed、绑定 8 passed、e2e 2 passed（有成对臂）；规模门 1595 passed | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | `plan_fallback` 在会话 LLM 被消费；无候选拒绝文本不被 `retry budget exhausted` 覆盖；同源判据改签（理由 + 更强反证臂） | EC-12 收口 | cycle 12 |
| 12 | WP-L / WP-M（EC-12） | `8818189d`（收口前规模/凭据修复）、`bc3192be`（收口记录与复检资产）、`18593161`（收口后产品与见证修正） | MAINLINE 阶梯四域 + 进展行判据 14 passed；证据 JSON 六组读数全绿；`verify_goal127` 判词见收口 | M0 [49955779826](https://github.com/Eswink/research-system-new/actions/runs/49955779826)（八 job 全 success）；Push on main [49955776677](https://github.com/Eswink/research-system-new/actions/runs/49955776677)（3/3 success） | 新提供商与 free 模型下架登记为残余；不修改任何既有判据的强度 | 无（十二 EC 全 PASS） | 收口 |

## 状态历史

- 2026-12-16：**收口（cycle 12）**。十二条 EC 全 PASS；独立复检 `RECHECK-20261216-127` = `PASS_WITH_WARNINGS`（十二 EC 逐条取证，W-49…W-58 为边界）。证据读数落 `evidence/GOAL-20261215-127-live-readings.json`（成本读面一次真 run + 五组定向套件）。收口顺序按 README：记录定稿（含翻终态与复检）→ 全量 m0 + 见证 → 记录见证 → 批次 push → 轮询八 job → 台账回填。
- 2026-12-15：建档（序 95）。用户要求科研 / 代码 / 编排能力大改；拍板五项：单轮大改、
  写/执行扩到旗舰会话相、实验接真数据、评审回边 + 审计生产者、异步入口 + 暂停打断在途容器。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

（本 GOAL 内的残余按 `W-1…` 本地编号；括号里的「原编号」是承接上一轮/建档时的编号，便于对读旧记录。宪章读取器要求编号从 0/1 连续，跨轮沿用全局编号会被判 `RESIDUAL_GAP`。）

- `W-1`（原编号 `W-49`，承接 GOAL-126 的 `W-46`，**本轮 EC-05**）检索腿依赖外部网络；本轮只补 failover 与
  降级点名，不保证外部源可用。
- `W-2`（原编号 `W-50`，承接 GOAL-126 的 `W-47`，**本轮 EC-03/EC-07**）成本金额仍量化到分，极小 run 至少
  记 1 分；不宣称与上游逐分一致。
- `W-3`（原编号 `W-51`，承接 GOAL-126 的 `W-48`，**本轮 EC-09**）`POST /runs` 同步路径保留；异步入口只
  提供 READY 队列与守护线程认领，不做执行面扩容 / 多 worker 分发。
- `W-4`（原编号 `W-52`，承接 GOAL-125 的 `W-29` 等）多窗口并发写者无互斥；本轮不做。
- `W-5`（原编号 `W-53`，**本轮建档实测**，**本轮 EC-02**）评审回边把 review 判负接进 L2 后，`worst_case_phases`
  随 `max_iterations` 增长；若旗舰协议触及 `MAX_PROTOCOL_PHASES=64` 需改 goto 或写理由。
- `W-6`（原编号 `W-54`，**本轮建档实测**，**本轮 EC-01**）按相工具面收紧若与既有出厂协议的多相声明不兼容，
  须逐条登记被改判据的理由（不得降断言强度）。
- `W-7`（原编号 `W-55`，**本轮建档实测**，**本轮 EC-06**）`data_artifact` 只接本 run 已落库制品；跨 run /
  外部数据源不在射程。
- `W-8`（原编号 `W-56`，**本轮建档实测**，**本轮 EC-10**）在途容器打断是协作式探针（轮询周期内生效），
  不保证零延迟；宿主 GPU / 远程 worker 执行面不在射程。

- `W-9`（原编号 `W-57`，**本轮 EC-11**）LLM 回退只在 per-call 语义内生效：会话中途不切换绑定的模型，切换仍须 Fork/New Session；多级链式回退不支持。
- `W-10`（原编号 `W-58`，**本轮实测**）新提供商 Command Code 的目录集成（只允许 `:free` 模型）与`muse-ember-1.1-free` 下架后的零价集合刷新留待下一轮；凭据只存 gitignored `.env` 的`COMMANDCODE_API_KEY`。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不做 W-5（judge 拒绝读成 0 分）/ W-13（tier 易变）/ W-28（多窗口互斥）/ W-39（跨 OS 自托管）。
- `U-3` 不判 authored 实验的科学质量。
- `U-4` 不做远程 / HPC 执行面。
- `U-5` `git.diff` 工具面不放开。
- `U-6` 不做成本告警 / 预算硬停的读面告警通道（只做回边拒重入）。
- `U-7` 不做提示词的内容级去重。
- `U-8` 不做 GPU worker 的镜像构建配方。

### 声称边界

- `R-1` 不宣称「旗舰链全绿」：只给结构判据与定向真跑读数。
- `R-2` 不宣称检索在任意网络下可用：只宣称超时 / 不可用有 failover 与点名降级。
- `R-3` 不宣称出网安全由进程内白名单单独保证：容器层仍靠 compose 网络。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `02bc2291` | 无 run（record-only；`covered_by: 9e322946`） | — | GOAL-127 建档 + 子 PLAN + MAINLINE 序 95；record-only，批次 tip 的 run 覆盖整批推送 |
| `67d49ce6` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-01：按相会话工具面收紧 + 旗舰 plan/manuscript/submission 暴露写/执行 |
| `974aa8bc` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-02：评审回边 + 面板组末判负走 rejection_for + 审计/评审失败生产者 |
| `f4d8e0da` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-03：StopConditions 运行期消费（max_iterations / 预算硬停） |
| `6dae56c1` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-04：RoundLoop 配置声明并注入两个产品组合根 |
| `93c9a6e1` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-05：检索 failover、不可用点名与跨轮 ids |
| `e3964a15` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-06：experiment_design.data_artifact 校验并解析进沙箱 |
| `d3f253b8` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-07：多臂身份进读面 + authored 计划选项文档 |
| `83190843` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-08：workspace.read.code、append 模式与有界代码输出预览 |
| `60aff74f` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-09：异步 run 队列入口 + READY 原子认领 |
| `131bcc12` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-10：暂停/取消打断在途 code.execute 容器并撤销租约 |
| `28791449` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | 规模修复：触碰模块守 450 行 / 50 行函数门 |
| `74d426ee` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | EC-11：会话 LLM 消费 plan_fallback，瞬态失败有审计回退 |
| `8818189d` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | 收口前修复：回退失败路径守规模与凭据审计门 |
| `bc3192be` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | 收口记录与复检资产（RECHECK / 阶读 / 读数 / 验收器） |
| `18593161` | https://github.com/Eswink/research-system-new/actions/runs/49955779826（批次 tip `9e322946`；covered_by: 9e322946） | **success**（八 job 全 success） | 收口后修正：冻结后启动持久化与 RoundLoop 接线 |

**批次推送与 CI 读数（如实登记）**：
- 收口批次 tip `9e322946`（`02bc2291`…`18593161` + 两枚记录见证重封 `41410436` / `9e322946`）：
  M0 Quality Gates `actions/runs/49955779826` **success**（八 job 全 success：`collector-quality` /
  `console-frontend` / `container-quality` / `eval-gate` / `observability-overhead-ubuntu-latest` /
  `observability-overhead-windows-latest` / `quality-ubuntu-latest` / `quality-windows-latest`）；
  Push on main `actions/runs/49955776677` **success**（`Analyze (actions)` /
  `Analyze (javascript-typescript)` / `Analyze (python)` 3/3 success）。两 run 的
  `head_sha` = `9e3229468158343572bcbf8c6af6c56dfeba3801`、`run_attempt=1`、`status=completed`。
- `41410436`（记录收口修正 + M0 见证）与 `9e322946`（记录见证重封）是 record-only，按 README
  的自我指涉边界不单列台账行；`9e322946` 作为批次 tip 覆盖整批推送。回填本台账的后续
  record-only 提交不列自己、不产生新内容面。
- 逐 job 由 GitHub REST `/actions/runs/<id>/jobs` 实查；判红/取消登记口径与 README 一致。
