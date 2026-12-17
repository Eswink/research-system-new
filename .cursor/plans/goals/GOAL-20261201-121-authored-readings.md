---
id: GOAL-20261201-121
slug: authored-readings
title: 活实验的读数与迭代 —— 读面补全、k=15 成功率、失败脚本可改一版
status: ACHIEVED
created_at: 2026-12-01
updated_at: 2026-12-02
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261202-121-authored-readings.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 89（GOAL 号 121）。用户 2026-12-01 拍板：
    ① authored 实验的成功率读数用 **k=15**（5 方向 × 3 次，分母固定 15）；
    ② 代码迭代回路的修复预算 **max_iterations=2**（最坏相数 2×(1+2)=6 ≤ 64）；
    ③ **一批两列**：同一次 15 次里同时记录「首跑成功」与「修复后成功」，不跑第二臂；
    ④ goal 提示词 **≤4000 字符**（已验：ZCode 的 goal objective 契约上限 = 4000 code point）。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序沿用 GOAL-120：**先翻终态 + 复检定稿 → 再批次 push**。
  prior_goal: GOAL-20261201-120
  design_doc: docs/architecture/TOOL_RUNTIME.md
objective: >-
  不加新的能力面，先把已有能力变成可读、可修：工具输出与 code_digest 进 run 读面；
  authored 实验跑 15 次得到「首跑成功 / 修复后成功」两列与失败分类；
  并让失败的脚本能把 stderr 判词带回 plan 相改一版再跑（有界）。
exit_criteria:
  - id: EC-01
    criterion: >-
      **工具输出读面（`W-19`）**：`GET /runs/{id}/artifacts` 列出该 run 的
      `tool-output:` / `tool-result:` 制品**元数据**；全文仍走既有
      `GET /artifacts/{id}/content`。**建档实测的三个断点**：
      (a) `tool-result` 制品**没有 `source_refs`**（`tool_plane/results.py:29-30,60-67`）；
      (b) 会话工具调用的 `call.task_id` 是 `session-<conversation>`，不是投影 task
      （`session_tool_invocation.py:130-135`），且 id 前缀是 `tool-output` ⇒
      `_task_prefixed` 也不命中（`routers/artifacts.py:110-118`）；
      (c) `ToolCallRecord` **没有 run 归属**（`domain/tools.py:328-336`）。
      修法：`ToolCallRecord` 加可选 `run_id` 并在执行处填充；会话调用桥把它传下去；
      `code_exec_provider._output` 与 `spill_large_result` 都写 `run:<run_id>`（并保留
      `task:`）；列表选择面认 `run:<id>`，并识别 `tool-output:<task_id>:…` 的第二段。
      列表只回元数据，**不得**把全文塞进列表；分页不在本轮（`W-21`）。
    verify: >-
      一次真 run 的 `tool-output:…:stdout` 可从列表取回 id、再从 content 路由取全文；
      反证：列表缺该 id ⇒ 红；全文进列表 ⇒ 红；把 `run:` 来源删掉 ⇒ 红；
      隐私普查/金丝雀对 `tool-output` 的「不注入」分类若被打破 ⇒ 红。
    status: PASS
  - id: EC-02
    criterion: >-
      **`code_digest` 读面（`W-20`）**：**主读面**是 `ExperimentRunDto`
      （`dto/inspection.py:244-262`），项目行 `ExperimentRunRowDto`（`dto/experiments.py:15-24`）
      是镜像且字段在 `routers/experiments.py:203-205` 被静默丢弃 ⇒ 两处都加
      `code_digest: str | None = None`；行构造从
      `deps.experiment_store.get_run(...).spec.code_digest` 读（`_apply_code_digest`，
      两个循环都调），旧行 / 非 authored ⇒ `None`（不猜）；**不能只挂在 `_apply_audit` 上**
      （缺审计不得遮蔽 digest）。OpenAPI 用 `tools/gen_openapi.py` 重生成，
      `types.ts` 与 `apiFixtures` 同步，`test_read_face_field_completeness` 三面钉住。
    verify: >-
      真 run 的 `code_digest` 等于脚本正文的 `sha256`；旧行返回 `None`；
      反证：旧行猜一个值 ⇒ 红；digest 与正文不符 ⇒ 红；只改行 DTO 不改主 DTO ⇒ 红。
    status: PASS
  - id: EC-03
    criterion: >-
      **authored k=15 读数**：`authored_experiment_v1` 同配置 **5 方向 × 3 次**、
      `declared_order` 写死、独立库、分母固定 15。每 run 记两列：
      `first_shot_success`（experiment 第 1 次进入即成功）与 `after_repair_success`
      （≤2 次修复后成功）；失败按 canonical 事实分类（`create_refused` / `plan_failed` /
      `experiment_exit` / `experiment_timeout` / `experiment_missing_result` /
      `metrics_invalid` / `no_tool_call` / `unknown`），并记 tokens / cost。
      **建档实测**：`run.failed` 只带 message、终态 task 事件**不带** category
      （`run_terminals.py:43`、`sqlite/completion.py:53-64`）⇒ 分类只能从
      run/phase 状态、`ExperimentRun.result.failure_reason` 与 stderr 制品推导；
      `_category` 只作提示，不猜。**不预设提升**。
    verify: >-
      证据 JSON `.cursor/plans/goals/evidence/GOAL-20261201-121-authored-k15.json`：
      `runs` 长度 15、两列由文件现算、分类不猜；反证：换题 / 改分母 / 跨 tier ⇒ 红；
      把 `unknown` 硬塞进某个命名类 ⇒ 红。
    status: PASS
  - id: EC-04
    criterion: >-
      **代码迭代回路**：`authored_experiment_v1.yaml` 的 `experiment` 相声明
      `on_result: {when: experiment_failed, goto: plan, max_iterations: 2}`；
      `BackEdgeWhen` 增加 `experiment_failed`。**建档实测的四个前提**：
      (a) 实验失败在 gate 之前短路（`phase_runner.py:430-433`）⇒ 事实必须在
      `phase_failures.failure_or_deferred:106-122` 显式传入，不能只改分类器；
      (b) 触发面 = `failure_category == EXECUTION_FAILURE`（非零退出 / 超时 /
      缺 `experiment_result.json`），**不含** docker 的 CONFIGURATION / WORKSPACE_FAILURE /
      GPU 异常，也不含 `metrics` 校验失败（后者是 `VALIDATION_FAILURE`，走 `gate_rejected`）；
      (c) 判词目前只有 "execution failed"（`classification.py:24-29`），退出码被丢弃、
      stderr 不在 message 里 ⇒ 判词 = 退出码 + **有界脱敏 stderr 尾**
      （`stderr_artifact_id` + `redact_text`，8000 字符上限）；
      (d) 重跑身份：实验 id 不能继续由 run id 派生（`experiment_support.py:342-347`），
      plan 查找要偏好 `{task.id}:research_plan` 或 `supersedes` 尖端
      （`design_from_plan.py:163-190`），否则重跑撞「more than one plan artifact」。
      回边只声明在 `authored_experiment_v1`；旗舰协议的 experiment 相**不**加
      （12×4=48，再加 1 会变 96 > 64）。
    verify: >-
      一次真 run：脚本先失败 → plan 收到含退出码与 stderr 尾的判词 → 改后成功；
      反证：去掉 `on_result` ⇒ 失败即终态；空判词 ⇒ 不触发；`CONFIGURATION` /
      `WORKSPACE_FAILURE` ⇒ 不触发；未声明该 `when` 的相 ⇒ 不误触发；
      `metrics` 校验失败仍走 `gate_rejected`；重跑不撞多 plan 制品、不撞同 id 制品。
    status: PASS
  - id: EC-05
    criterion: >-
      **迭代可观测**：`iteration_audit` 覆盖 `experiment` 相（`document=experiment`）；
      `changes` 带**脚本前后 digest 与行数**。**建档实测**：`changes` 只 diff
      `source_refs` 含 `run:<id>` 的制品（`back_edges_runtime.py:194-206`），而 plan 制品
      只有 `task:`（`result_handler.py:97`）、实验日志没有来源（`artifact_ingest.py:91-99`）
      ⇒ 必须先给这两类补 `run:<run_id>`，否则 audit 的 `changes` 恒空。
    verify: >-
      真 run 的 audit 在 canonical store 与读面都能取回，`changes` 非空且前后 digest 与
      落盘脚本一致；反证：删 audit ⇒ 红；digest 未变却声称改动 ⇒ 红；`document` 缺失 ⇒ 红；
      补 `run:` 来源前 `changes` 为空这件事必须被判据抓住。
    status: PASS
  - id: EC-06
    criterion: >-
      **记录与收口**：`W-19` / `W-20` 关闭；读数证据 JSON；**先翻终态 + 复检定稿 →
      再批次 push**；`verify_goal121_closeout.py` 0 FAIL；两树 `sha256` 相同。
    verify: >-
      验证器 0 FAIL；批次 tip 在远端解析为终态；台账有结论与 `actions/runs/<id>`；
      反证：远端 tip 非终态 / 台账缺一项 ⇒ 红。
    status: PASS
  - id: EC-07
    criterion: >-
      **成本**：15 次的单次成本与总成本可读；`PARTIALLY_METERED` 如实标；
      未定价模型 ⇒ `UNKNOWN`；tokens 与中转站成本**不双计**。读面复用既有
      `GET /runs/{id}/cost`（`routers/operations.py:61-65`）与 `GET /runs/{id}/usage`
      （`routers/inspection.py:237-290`）；一个 run 一个库 ⇒ 逐 run 求和不会跨 run 双计；
      只对同一 `(pricing_version, pricing_digest)` 求和，并传播最差状态。
    verify: >-
      成本由证据文件现算；反证：记 0 / 双计 / 未定价记成 0 / 把部分和标成完整 ⇒ 红。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - git push --force / 重写历史 / 推非 main 分支触发 CI
    - 伪造或夸大验证证据（未实跑不得记 PASS）
    - git add -A（并发工作树；只加显式路径）
    - 加宿主 bash / shell / docker socket / host home；执行只进沙箱、network none
    - 打开 `AUTHORED_ALLOWED_BY_DEFAULT` 或去掉具名 profile / 每 run acceptance
    - 把工具输出全文塞进 `/runs/{id}/artifacts` 列表
    - 为让读数好看而改分母 / 换题 / 换协议
    - 把 `EXECUTION_FAILURE` 一律映射成回边（未声明该 `when` 的相不得误触发）
    - 改 `REVIEW_SCORE >= 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项
    - 新增域实体 / migration / `ResourceType` 成员 / 预算端口
escalation_triggers:
  - 需要放宽 policy（`default_effect: DENY` / `sandbox_required` / `path_prefix`）
  - 沙箱逃逸、宿主访问、网络出站任一被证明可达
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
  - 迭代回路把一次失败变成多次真实付费调用且无法归因
child_plans:
  - .cursor/plans/tasks/PLAN-20261201-126-authored-readings.md
memory_entries: []
---

# GOAL-20261201-121 — 活实验的读数与迭代

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。前情：GOAL-120 交付了写/执行工具面与 authored 实验，
但只做了**存在性取证**（两次真跑），读面缺两格，失败脚本没有第二次机会。

**建档依据（2026-12-01 实测，file:line）**

| 事实 | 落点 |
| --- | --- |
| `tool-result` 制品**没有 `source_refs`** | `packages/application/tool_plane/results.py:29-30,60-67`（`Artifact.source_refs` 缺省空，`domain/artifacts.py:92`） |
| 会话工具调用的 `task_id` 是 `session-<conversation>` | `adapters/openhands/session_tool_invocation.py:130-135,168-177`；`code_exec_provider.py:231` 用它做来源 |
| 列表选择面只认 evidence 与**投影 task** 引用 | `services/api/routers/artifacts.py:75-88,110-118`（无 `run:` 分支；`tool-output` 前缀也不会命中 `_task_prefixed`） |
| 工具调用记录**没有 run 归属** | `domain/tools.py:328-336`（`ToolCallRecord` 无 `run_id`）；`ports/tool_provider.py:30-49` 只有 session/workspace |
| audit 的 `run:<id>` 约定 | `packages/application/run_orchestration/back_edges_runtime.py:226` |
| `code_digest` 缺在两个 DTO | `services/api/dto/inspection.py:244-262`（**主读面** `ExperimentRunDto`）；`dto/experiments.py:15-24`（项目行镜像，字段在 `routers/experiments.py:203-205` 被静默丢弃） |
| 实验失败 = `EXECUTION_FAILURE`；doker 异常另计 | `packages/application/run_orchestration/experiment_task.py:150-169`；`adapters/execution/docker_backend.py:102-109,134-135,203-226` |
| **缺失 `metrics` 是验收门拒绝，不是实验类别** | `domain/acceptance.py:100-119`；`task_phase_helpers.py:186-191,280-291`（`failure_category=None`） |
| 回边闭集只有三值、只接 `VALIDATION_FAILURE` | `packages/domain/protocols.py:196-205`；`back_edges_runtime.py:113-127` |
| 判词进提示词是**通用**的、有界 8000 字符 | `packages/application/run_orchestration/phase_rejection_prompt.py:17,22-37` |
| `rejection_for` 已带 `document` | `back_edges_runtime.py:130-152` |
| authored 协议只有 plan + experiment 两相 | `examples/protocols/authored_experiment_v1.yaml:25-47` |
| 既有采集器可复用（`--resume` / `_settle` / 原子写） | `tools/goal120_live_experiments.py:36-70`；`tools/goal120_run_support.py:46-59,174-224`；`tools/goal120_live_config.py:193-228` |
| 成本与用量读面已存在 | `GET /runs/{id}/cost`（`routers/operations.py:61-65`）；`GET /runs/{id}/usage`（`routers/inspection.py:237-290`） |

**如实登记（不得读成已完成）**：

- **本轮不加新能力**：只补读面、加一个回边触发、读一次成功率。
- **修复只覆盖 authored**：shipped 脚本失败仍然终止（没有可改的正文）。
- **k=15 是单 tier 的单次读数**：不宣称稳定率；tier 一变就不成立。
- **工具输出进列表只回元数据**：全文仍走既有 content 路由（隐私面不扩张）。
- **迭代可能不改善**：`max_iterations=2` 是上界，不是保证。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界**：只改 `.cursor/` 的 record-only 提交不进台账义务；
记账提交主题**不带** `goal121`。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门（触及时加快照门）；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次；推送只在 GOAL 收口时做**一次**，
台账必须**结论 + run id** 都在。

**收口顺序**：① 记录定稿 → ② 全量 m0 + witness → ③ **翻终态 + 复检定稿**
→ ④ `git pull --ff-only` → ⑤ `git push origin main` → ⑥ 轮询该批 tip 的八 job →
⑦ **回填 run id**（record-only，可以是尾部提交）。**不得**先 push 再翻状态。

## 单 cycle SOP

① derive：从剩余 EC + 上一轮「剩余差距」圈定最小可独立验收主题 → 写子 PLAN →
② 执行（每 WP 独立 commit，**只加显式路径**）→ ③ **本地验证（cycle 门，分钟级）**：
定向套件 + `ruff check` / `ruff format --check` / `mypy` + 规模门（50 行/450 行）
+ 触及时的快照门 → ④ 本地 commit（**不 push**）→
⑤ 本地收口：回写 EC 状态 / 迭代日志 / `child_plans` / `latest_recheck` / 状态历史 →
⑥ 未达终态则回到 ①（cycle+1）；**GOAL 收口时**才做一次批次（见上「收口顺序」）。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑 `tools/run_m0_with_witness.py`
→ 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；**不改产品迁就判据** |
| (ii) 环境资源型（超时 / flake / RSS 阈值） | `rerun-failed-jobs`；**绝不动阈值** |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal121` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：七条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id + 本文件收口。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 宿主 shell / docker socket / host home / privileged | AGENTS.md §9 默认 deny；本 GOAL 不加 |
| 2 | 打开 `AUTHORED_ALLOWED_BY_DEFAULT` | 用户已拍「具名门控」，不做出厂默认 |
| 3 | 让 shipped 脚本也走修复回路 | 没有可改的正文；要的是「计划产脚本」那条路 |
| 4 | 把 k=15 的成功率当稳定率 | 单 tier、单批次；不是统计结论 |
| 5 | 出网 / 包安装 / `git.diff` 工具面 | 新安全面，不在射程 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `ae1a4fd7` | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…07 全 PENDING | cycle 1 = WP-A 工具输出读面（EC-01） |
| 1 | WP-A（EC-01） | `f64fe2bd`、`2ec74e68` | artifacts/tool-plane 38 passed；调用面 681 passed；ruff/format/mypy 绿 | —（未推送） | 列表 `run:` 面收窄到工具产物（保住 GOAL-119 的「登记才可见」契约） | EC-01 代码+判据完成；**真 run 取证待 k=15 批次** | EC-02 |
| 2 | WP-B（EC-02） | `360f72df` | experiments/read-face 27 passed | —（未推送） | `_apply_code_digest` 独立于 `_apply_audit`（缺审计不遮蔽 digest） | EC-02 同上 | EC-04 |
| 3 | WP-C（EC-04） | `a45412f5` | 1329 passed / 72 skipped（experiments+orchestration+contracts+e2e） | —（未推送） | 单臂实验 id 改由 task+attempt 派生；plan 查找加「本次任务优先 / supersedes 尖端」 | EC-04 代码+判据完成；**两版脚本真跑待 k=15 批次** | EC-05 |
| 4 | WP-D（EC-05） | `317487aa` | back-edge/audit 34 passed（重复三次稳定） | —（未推送） | 重入写**新**计划制品 ⇒ 脚本「前/后」拆在不同条目 ⇒ 增 `script_change` 配对读数 | EC-05 同上 | EC-03/EC-07（k=15 采集器） |
| 5 | WP-E（EC-03/EC-07） | `b7eec64f`、`02d5ff62`、`56767806` | 定向套件全绿（含 readings 19 条）；真 k=15 跑完 | —（批次待推） | 三个实现/方法缺陷：F-1 读面收窄、F-3 resume 重摇被拒行、F-4 计划缺设计块 422（未修） | 读数：首跑 12/15、修复后 14/15（两次真修复）；成本 14 行、小计 16、`PARTIALLY_METERED` 如实 | EC-06 记录与收口 |
| 6 | WP-F/G（EC-06） | `cbc866e2`、`d17a2d63`、`91ac4333` + 收口批次 | `verify_goal121` 71 PASS / 0 FAIL + 两树判词 `e0feb391…` 相同 + 全量 m0 `23/23` | 重封批次 M0 `46749300881` **八 job 全 success**（Push `46749298832` 3/3） | — | 七条 EC 全 PASS；残余 W-1…W-34（W-19/W-20 关闭） | —（收口） |
| 7 | 后续维护（GOAL-129 收口） | `63b8bebf` | GOAL-129 的断言集注册判据 9 passed | —（未单独推送；随 GOAL-129 批次） | 本 GOAL 的旧断言集按后续语义更新（不回改本 GOAL 的任何判据结论） | 无 | 无 |

## 状态历史

- 2026-12-01：建档（序 89）。四项拍板写进 `authorization.ref`（k=15 / max_iterations=2 /
  一批两列 / 提示词 ≤4000）。建档期三条代码追踪改写了实现面：
  ① 工具输出缺读面不是因为「没登记」，而是 `tool-result` 无 `source_refs`、会话
  `task_id` 是 `session-<conversation>`、`ToolCallRecord` 无 run 归属 ⇒ 先补 run 事实；
  ② `code_digest` 缺在**主读面** `ExperimentRunDto`（`inspection.py`），项目行只是镜像；
  ③ 实验失败在 gate 之前短路、判词里没有退出码/stderr、`changes` 会因缺 `run:` 来源为空、
  重跑还会撞「多个 plan 制品」⇒ 四个前提写进 EC-04/05。
- 2026-12-02：cycle 1–4 完成（`f64fe2bd`/`2ec74e68` 读面两条、`360f72df` digest 读面、
  `a45412f5` 迭代回路、`317487aa` 审计读数）。四处**实现期才暴露**的修正已写进日志：
  `run:` 面收窄（保 GOAL-119 契约）、digest 独立于审计、实验 id 改 task 派生、
  脚本前后配对读数（`script_change`）。判据侧改动一处并如实登记：
  `tests/application/experiments/test_execute.py` 的失败原因断言从 `execution failed`
  改为 `execution failed (exit code 3)`（**逐字相等**不变，是产品文本按 EC-04 变更）。
- 2026-12-02（收口）：七条 EC 全 PASS。最终读数：authored k=15 **首跑 12/15**、
  **修复后 14/15**，1 次 `create_refused`（计划缺 `experiment_design` ⇒ 422）；两次真修复
  （205→215 行、209→146 行）；EC-01 探针的 `tool-output:…:stdout` 进列表且 content 可取。
  收口顺序：记录定稿 → 全量 m0 + witness → 翻终态 → 一次批次 push → 回填 run id。
- 2026-12-02（末次回填）：重封批次 tip（record-only）的 Push `46749298832` 与 M0 `46749300881`
  写进「CI 台账」与复检；八 job 全 success。台账各产品行的结论 `covered_by` 该 tip。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-120 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-120 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-120 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-120 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-120 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-120 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期**零消费**；不得把它算作已有预算。
- `W-7`（承接 GOAL-120 的 `W-7`）`RoundLoop` 在产品组合根**零接线**，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-120 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-120 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-120 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-120 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-120 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-120 的 `W-13`）免费集合是**易变面**；tier 一变，读数必须重跑。
- `W-14`（承接 GOAL-120 的 `W-14`）L2 重入的**断点**未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-120 的 `W-15`）`failed_phase` 会把重入后缀里的 manuscript 任务失败
  记成 `report`；影响失败直方图的可读性。
- `W-16`（承接 GOAL-120 的 `W-16`）tier 里有两个**计价**模型是用户显式授权的例外；
  「只用 free」的原约束不再是默认事实。
- `W-17`（承接 GOAL-120 的 `W-17`）新 tier 的 `report` 拒绝主签名包含
  「review point P1 carries no comparable content word ('-')」：改稿引用检查不可比。
- `W-18`（承接 GOAL-120 的 `W-18`）价目会随上游漂；未定价或过期时只保证 `UNKNOWN`。
- `W-19`（承接 GOAL-120 的 `W-19`，**2026-12-02 关闭**）工具输出（`tool-output:` /
  `tool-result:`）不进 `GET /runs/{id}/artifacts` —— EC-01 修法：`ToolCallRecord.run_id`
  + 制品来源 `run:<id>` + 列表认它；真 run 取证见
  `evidence/GOAL-20261201-121-authored-k15.json` 的 `probes[0].tool_outputs`。
- `W-20`（承接 GOAL-120 的 `W-20`，**2026-12-02 关闭**）`code_digest` 不在实验读面 ——
  EC-02 修法：主读面 `ExperimentRunDto` + 项目行 `ExperimentRunRowDto`；真 run 的值与
  脚本正文 sha256 相等（证据 JSON 的 `code_digests` 与审计 `script_change` 对账）。
- `W-21`（**本轮实测**）`/runs/{id}/artifacts` 列表没有分页：本轮只做「可见」，
  大 run 的列表容量与分页留给后续（每次 `code_execute` 产 3 件制品，列表是无界
  `store.list_refs()` 扫描）。
- `W-22`（**本轮实测**）k=15 是**单 tier、单批次**读数；tier 或价格一变，两列都不可直接比。
- `W-23`（**本轮实测**）失败类别在 canonical 事件面**不可读**：`run.failed` 只带 message、
  终态 `task.completed` 不带 `failure_category`（只有 retry 事件带）⇒ 本轮只能用
  run/phase 状态 + `failure_reason` + stderr 推导分类；若以后要把分类做成读面字段，
  要先补事件面。
- `W-24`（**本轮实测**）工具输出是**原始字节**（只截断 256 KiB），且隐私金丝雀当前把
  `tool_output` 标成「不注入」；本轮只让它在列表可见，**不**新增脱敏。若它可能包含
  prompt/模型正文，需要单独一轮做内容级脱敏与金丝雀。
- `W-25`（**cycle 1 实测**）`/runs/{id}/artifacts` 的 `run:` 面**只对工具产物**开
  （`tool-output` / `tool-result`）：审计 / 报告 / 实验日志仍只经证据登记可见。
  若将来要让「凡带 `run:` 引用即可见」，要先处理 GOAL-119 EC-05 的反证契约。
- `W-26`（**cycle 1 实测**）会话 → run 归属是**进程内注册表**（按 `conversation.id`），
  只随 adapter `close()` 清空；长驻进程里被遗忘的会话会留下一条小记录（不泄漏内容）。
- `W-27`（**cycle 3 实测**）臂的实验 id 仍由 `run_id + 臂名` 派生
  （`arm_experiment_id`）：L2 重入若声明了臂，同一 run 的两轮仍会撞同 id。
  本轮 authored 协议不声明臂，故未改；改法与单臂同形（换 task 身份）。
- `W-28`（**cycle 3 实测**；**2026-12-02 由 GOAL-122 关闭**）判词里的退出码只在**非零**
  时写入（0 或缺省 ⇒ 逐字回到既有
  文本）；`execution timed out` 不带退出码（被杀进程的码不是脚本读数）。若将来要
  「超时也带码」，先确认 docker 的 137 在失败分类上不引起歧义。
  → **关闭依据**：`0` 现在也写进判词（只有 `exit_code is None` 落回旧文案）；
  `tests/application/run_orchestration/test_readings_are_deterministic.py` 钉住 0/非零/缺省三态。
- `W-29`（**cycle 4 实测**；**2026-12-02 由 GOAL-122 关闭**）`script_change` 按
  「计划制品后缀 + 一侧独有」配对：
  若重入把计划写成**同 id 新内容**（今天不会：新任务 = 新 id），退回「最后一份」，
  多份计划同 id 改写的情形没有独立判据。
  → **关闭依据**：配对改走 `Artifact.supersedes` 链；无链时**点名拒绝**
  （`ScriptPairingError`），不再取排序末项；旧启发式已不在树（判据钉住）。
- `W-30`（**cycle 4 实测**）实验日志的 `run:` 来源走 `ExperimentExecutionRequest`
  这只新字段；其余参考制品（`artifact_refs`）仍无 `run:` 来源 —— 它们不进审计快照。
- `W-31`（**承接**：建档时曾编为 `W-19` 的原内容，收口按 EC-06 的编号口径**重编**）
  live 取证依赖真实模型遵守提示词；本轮用 k=15 换成读数，但仍没有「模型必须调用某
  工具」的自动化判据。
- `W-32`（**承接**：建档时曾编为 `W-20` 的原内容，同上重编）修复回路只覆盖 **authored**
  实验：shipped 脚本没有正文可改，失败仍然终止。若未来要让 shipped 也「可修」，
  需要另一个人工批准的脚本来源。
- `W-33`（**收口实测**；**2026-12-02 由 GOAL-122 关闭**）计划没写出 `experiment_design` 块时，
  `POST /runs` 直接返回
  **422**（实验相的读取器抛 `InvalidInputError` 冒到 API 边界）⇒ run 根本没有创建，
  也就**没有**回边可用（k=15 里出现过一次）。要让这一类也「可修」，需要先把它变成
  相级失败而不是请求级拒绝；本轮只如实记读数（`create_refused`）。
  → **关闭依据**：缺块现在是 plan 相的形状事实（走既有有界重问）+ 派发面的任务级
  `VALIDATION_FAILURE`（run 存在、可回边）；只有缺块这一子类被收敛，畸形/配置错照旧穿透。
  `tests/application/run_orchestration/test_missing_design_block_is_repairable.py` 钉住。
- `W-34`（**收口实测，已修**）采集器的 `--resume` 曾把「被拒行」（无终态）当成未完成
  重跑 —— 那等于重摇一次骰子、改写固定分母的读数。`row_is_done` 把任何已记录的
  `create_status` 与 `PAUSED` 都算已有读数，并有判据钉住；第一批因此**整批重跑**
  （第一次 15 行读数作废，不进证据）。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做（GOAL-118 明确不做）。
- `U-2` L2 的「改动质量」不判：`iteration_audit` 只判改动可复核。
- `U-3` 竞品对照只到机制层，不含实现细节与性能对比。
- `U-4` 本轮不判 authored 实验的**科学质量**：只判「脚本能跑、指标回流、失败可修」。
- `U-5` 不做远程/HPC 执行面：只在本机 Docker 沙箱。
- `U-6` `git.diff` 工具面不放开（policy 无规则 ⇒ DENY）。
- `U-7` 不做成本告警/预算硬停：只做可读。

### 声称边界

- `R-1` **不宣称「更聪明」**：只给结构事实与同源读数。
- `R-2` **不宣称评审质量提升**：`NOT_JUDGED` 五项逐字不动。
- `R-3` **不宣称项目安全**；沙箱约束是**限制**，不是安全证明。
- `R-4` **不宣称 authored 实验会成功**：k=15 是读数，不是保证；失败率如实记。
- `R-5` **不宣称修复回路能救回大多数失败**：`max_iterations=2` 是上界。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。结论列**不得**留空 ——
空结论会被 `charter_parse` 读成「无 run」，零绿行会被读成「全绿」。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `f64fe2bd` | 46737246185 | 6 success + 2 failure | EC-01 工具输出的 run 归属与列表读面（红 = 见证尚未重封） |
| `360f72df` | 同上 | 同上 | EC-02 `code_digest` 进两处实验读面 |
| `2ec74e68` | 同上 | 同上 | EC-01 收窄：`run:` 面只对工具产物开 |
| `a45412f5` | 同上 | 同上 | EC-04 `experiment_failed` 回边 + 退出码/stderr 判词 + task 派生身份 |
| `317487aa` | 同上 | 同上 | EC-05 审计的脚本前后读数（`script_change`） |
| `b7eec64f` | 同上 | 同上 | EC-03/EC-07 采集器（两列 / 分类 / 成本合并） |
| `56767806` | 同上 | 同上 | 修复探针多候选方向 |
| `02d5ff62` | 同上 | 同上 | 采集器：被拒行不重跑（`row_is_done`） |
| `cbc866e2` | 同上 | 同上 | 收口：W-19/W-20 关闭 + `W-33`/`W-34` |
| `d17a2d63` | 同上 | 同上 | 规模门：五个文件/三个函数拆到既有归属（行为不变） |
| `91ac4333` | 同上 | 同上 | 首封三项红：词面/重导出/工程记忆声明；批次末个产品提交 |
| `63b8bebf` | —（随 GOAL-129 批次） | 未单独运行 | 维护本 GOAL 的旧断言集以匹配后续语义（无产品改动） |

批次 1（覆盖上面全部产品提交）：M0 [46737246185](https://github.com/Eswink/research-system-new/actions/runs/46737246185) = **6 success + 2 failure**；Push [46737242080](https://github.com/Eswink/research-system-new/actions/runs/46737242080) 3/3 success。唯一的两个红是 `quality-ubuntu-latest` / `quality-windows-latest` 的 `test_m0_witness_matches_the_tree`（见证覆盖的是 GOAL-120 的树，本轮尚未重封）⇒ 收口重封批次复跑；重封批次的 tip 是 record-only 提交（不进链，故不单列哈希行）。

**重封批次（最终）**：上表每一行的 CI 结论 `covered_by: 108ac650`（该 tip 是 record-only
提交，不进链，故不上表）。Push [46749298832](https://github.com/Eswink/research-system-new/actions/runs/46749298832)
= **success（3/3）**；M0 [46749300881](https://github.com/Eswink/research-system-new/actions/runs/46749300881)
= **八 job 全 success**（`eval-gate` / `container-quality` / `quality-windows-latest` /
`observability-overhead-ubuntu-latest` / `collector-quality` / `observability-overhead-windows-latest` /
`quality-ubuntu-latest` / `console-frontend`）。批次 1 的两个红只来自陈旧的 witness；重封后复跑全绿。