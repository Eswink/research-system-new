---
id: GOAL-20261201-120
slug: live-experiments
title: 活实验 —— 受控编写/执行工具面、authored 实验、成本可读
status: ACHIEVED
created_at: 2026-12-01
updated_at: 2026-12-01
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261201-120-live-experiments.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 88（GOAL 号 120）。用户 2026-12-01 拍板：
    ① `code_execute` **只沙箱内 argv**（不接受宿主命令；不加宿主 shell / docker socket / host home）；
    ② 活实验（`script_source: authored`）**具名门控放行**：`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`，
    只在 `RESEARCHOS_AUTHORED_SAFETY_PROFILE=authored-experiments-v1` + 每 run policy acceptance 下放行，
    `shipped` 仍是缺省；
    ③ `max_iterations` 出厂默认 **2 → 3**（依据 GOAL-119 的同源 A/B：7/15 → 14/15）；
    ④ 模型价目放**配置文件**（既有 `examples/config/pricing.yaml`，**不加域字段、不做 migration**）；
    ⑤ GOAL-119 的 3 个未推提交（`bb7742b9`、`7a59e4d5`、`f91e3579`）**随本轮批次推**。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    **收口顺序修正（GOAL-119 的 `W-24`）**：先把本 GOAL 翻成终态 + 复检定稿，**再**批次 push。
  prior_goal: GOAL-20261130-119
  design_doc: docs/architecture/TOOL_RUNTIME.md
objective: >-
  让 run 里的 agent 从「只能读」升级到「能写、能在沙箱里跑」，并让实验由计划产出而不是从
  白名单里选；同时把成本变成可读事实、把 artifact_read 的 digest 与采集器断点修好，
  并把收口顺序翻正（先终态再 push）。
exit_criteria:
  - id: EC-01
    criterion: >-
      **写入工具面**：新增会话工具 `workspace.write.code`（工具名 = 能力名）：租约 +
      `path_prefix` + 大小上限；`requires_workspace_lease` **真正执行**；拒绝 `..`、绝对路径、
      符号链接逃逸。**建档实测的三个前提**：(a) workspace 端口**没有写操作**
      （`ports/workspace_backend.py:22-62` 只有生命周期）；(b) `write_scopes` 被复制到租约但
      **从不执行**（`file_backend.py:122`）；(c) `AgentSessionSpec.workspace_lease`
      **从未被填充**（`session_run.py:47-76`）⇒ 租约事实必须先接通。
    verify: >-
      会话面出现该工具且参数 schema 有 `path` / `content`；写 `/code/...` 成功；
      反证：写 `../x`、`/etc/x`、指向工作区外的符号链接、超大小上限、**无租约** ⇒ 各点名拒。
    status: PASS
  - id: EC-02
    criterion: >-
      **执行工具面**：新增会话工具 `code.execute`：只接受 `argv: list[str]`（字符串命令一律拒）；
      跑在 run 的沙箱镜像里，`network none`、无宿主挂载、时间/内存上限；stdout/stderr 落
      `artifact_refs`，上下文只回 summary。**建档实测**：`ExecutionSpec.command` 是字符串，
      容器固定走 `["/bin/sh","-c",command]`（`docker_backend.py:394`）⇒ 必须新增 `argv` 字段
      并在 `_create_container` 分支；**一个 provider 不能绑两个工具名**
      （`session_resolution.py:97-104`）⇒ 写与执行需要**不同 provider id**。
    verify: >-
      真实 run 里跑通一段脚本并回传结果；反证：AST 判据证明无 `shell=True`；容器内网络调用失败；
      宿主路径不可见；超时被杀；把整段 stdout 塞回上下文 ⇒ 红。
    status: PASS
  - id: EC-03
    criterion: >-
      **能力-实现 fail-closed**：会话相声明的每个能力必须有**绑定且实现**，否则 preflight
      点名 FAIL。今天 `check_tools` 只查 provider 存在/信任/健康（`preflight/checks.py:167-201`），
      `execute_tool_call` 对 `ALLOW_WITH_CONSTRAINTS` **丢弃约束**（`tool_plane/execution.py:98-120`），
      覆盖率判据的「由 adapter 承担」表（`test_capability_coverage_is_implemented.py:136-157`）
      对会话面是过宽的豁免。
    verify: >-
      删掉一条绑定 ⇒ preflight 红并点名该能力；新增一条只声明不实现的能力 ⇒ 红；
      反证：全绑定齐全 ⇒ 绿；约束不满足（前缀/沙箱/秒数）⇒ 由工具面点名拒，不是静默放行。
    status: PASS
  - id: EC-04
    criterion: >-
      **活实验（authored，计划产脚本）**：`experiment_design` 支持
      `script_source: authored` + 有界 `script_text`；**正文走计划制品块**
      （实验沙箱是独立 workspace，会话工作区文件到不了它 —— `experiment_support.py:61-63`），
      应用层把正文写成沙箱里的 `experiment.py`；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`，
      两道门（显式 allow + 具名 profile）逐一保持，另加每 run acceptance；
      digest = `sha256(script_text)` 进 `ExperimentRunSpec.code_digest`（今天该字段从未被设置）。
    verify: >-
      一次真实 run：计划块产出的脚本在沙箱执行、metrics 回流、`code_digest` 等于正文摘要；
      反证：无 profile ⇒ 按名拒；无 acceptance ⇒ 拒冻；不带 `authored` ⇒ 行为逐字不变；
      正文超界 / 空 ⇒ 点名拒；`constraint_table.violations` 用真实 `sandboxed=True` 判定。
    status: PASS
  - id: EC-05
    criterion: >-
      **成本可读**：**既有 `PricingTable` 基础设施**（`application/cost/pricing.py:31-50`、
      `examples/config/pricing.yaml` 目前是 `unpriced_v1` 空表、`PricingSnapshotStore` 已按
      version+digest 冻结）—— 本轮只做三件：① 给 `PriceEntry` 加 `unit_scale`（整数
      minor-per-token 无法表示 0.15 USD/M，会取整成 0）；② 按 `ModelDefinition.id` 填四行
      （free 两行 0；`deepseek-v4.1-flash` 0.15/0.6；`muse-spark-1.3-contributor` 0.1/0.2，
      金额与日期逐字登记）；③ 把 `usage_mapping` 的聚合 token 拆成 prompt/completion 两项。
      **不得**同时给 `LLM` 传自定义单价又保留中转站回报的 `accumulated_cost`（会双计）。
      未定价模型 ⇒ `UNKNOWN`，**不得**报 0。
    verify: >-
      一次真实 run 的 tokens 与 cost 可从读面取回且只计一次；未定价模型记 `UNKNOWN`；
      反证：未定价仍报 0 ⇒ 红；tokens 与 cost 双计 ⇒ 红；价目快照未冻结 ⇒ 红。
    status: PASS
  - id: EC-06
    criterion: >-
      **`artifact_read` 认 digest**：接受 `sha256:<hex>` 作为别名（按 digest 反查 artifact id），
      保留按 id 读取的既有路径；**digest → id 是 1:N**（同内容可重复注册：
      `sqlite/artifact_store.py:161-166`）⇒ 零个或多个匹配必须**点名拒绝**，不得猜。
      未知 digest 的错误必须点名「这是内容摘要，不是 artifact id」。
    verify: >-
      唯一 digest 读取成功；重复 digest ⇒ 点名多个 id；未知 digest ⇒ 报错含「摘要 / digest」
      与「id」；反证：仍只报 `not in the canonical store` ⇒ 红。
    status: PASS
  - id: EC-07
    criterion: >-
      **采集器可断点续跑**：每 run 完成即追加落盘；`--resume` 从下一个未完成 index 继续；
      `POST /runs` 失败把响应体写进 `create_error`（GOAL-119 的 `W-18`：两臂各 1 次 422
      原因不可读）。
    verify: >-
      中断后 `--resume` 从 index 3 开始且不重跑 1..2；422 行的 `create_error` 非空；
      反证：重复执行已完成 index ⇒ 红。
    status: PASS
  - id: EC-08
    criterion: >-
      **收口顺序**：读写纪律改成「先翻终态 + 复检定稿 → 再批次 push」；push 之后只允许
      record-only 追加 run id。GOAL-118/119 连续两轮把顺序写反，远端停在 ACTIVE。
    verify: >-
      本轮批次 tip 在远端解析出的 GOAL 状态 = 终态；台账有 run id 与结论；
      反证：远端 tip 仍是 ACTIVE ⇒ 红（本轮建档时 `origin/main` 正是这种形态）。
    status: PASS
  - id: EC-09
    criterion: >-
      **重试默认 2 → 3**：`examples/protocols/direction_to_manuscript_v1.yaml` 的
      `report.on_result.max_iterations` 改为 3；最坏相数 12 × (1+3) = **48 ≤ 64**；
      协议判据从 36 改 48。依据是 GOAL-119 的同源 A/B（7/15 → 14/15），**不是**拍脑袋。
    verify: >-
      `worst_case_phases == 48`；`tests/contracts/test_direction_to_manuscript_protocol.py`
      断言同步；真实 run 的 `report` 迭代上界为 3；反证：改默认但无 A/B 证据 ⇒ 红。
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
    - 加宿主 bash / 宿主 shell / docker socket / host home / privileged
    - 让 `code_execute` 接受字符串命令或经过 shell
    - 打开 `AUTHORED_ALLOWED_BY_DEFAULT` 或去掉具名 profile 门
    - 为让 authored 通过而放宽 `sandbox_required` / `path_prefix` / `max_seconds`
    - 把未定价模型记成 0 cost；或让 tokens 与 `accumulated_cost` 双计
    - 先 push 再翻终态（GOAL-118/119 的复发形态）
    - 改 `REVIEW_SCORE >= 0.8` / `panel_rejection()` / `NOT_JUDGED` 五项
    - 新增域实体 / migration / `ResourceType` 成员 / 预算端口
escalation_triggers:
  - 需要放宽 policy（`default_effect: DENY` / `sandbox_required` / `path_prefix`）才能让工具可用
  - 沙箱逃逸、宿主访问、网络出站任一被证明可达
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 破坏性数据迁移或不可逆动作
  - 新依赖/上游版本 pin 变更
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261201-125-live-experiments.md
memory_entries: []
---

# GOAL-20261201-120 — 活实验

## 目标与退出标准

EC 表见 frontmatter `exit_criteria`。设计背景见 `docs/architecture/TOOL_RUNTIME.md`
与 `docs/architecture/SANDBOXED_AUTHORING.md`（本轮新增）。

**建档依据（2026-12-01 实测，file:line；全部来自代码追踪，不是推断）**

| 事实 | 落点 |
| --- | --- |
| 会话工具面是**只读**的 | `services/api/session_tool_support.py:43-74`：`DEFAULT_SESSION_TOOL_BINDINGS` 只有 read + `citation.validate` |
| provider **声明**了写/执行 | `examples/config/tool_providers.yaml:8-15`（`workspace.write.notes` / `workspace.write.code` / `code.execute` / `git.diff`，`effect_class: EXECUTE`） |
| 策略**已经放行**（带约束） | `examples/config/policy.yaml:85-91`：`workspace.write.code` 要 lease + `/code`；`code.execute` 要 sandbox + 1800s；`git.diff` 无规则 ⇒ DENY |
| **workspace 端口没有写操作** | `packages/application/ports/workspace_backend.py:22-62` 只有生命周期；`file_backend.py:107-229` 无 write；`write_scopes` 只被复制（`:122`）从不执行 |
| **会话从未持有租约** | `AgentSessionSpec.workspace_lease` 从未被填充（`session_run.py:47-76`；`session_resolution.py:146-179`） |
| **容器固定走 `/bin/sh -c`** | `ExecutionSpec.command` 是字符串（`domain/workspace.py:68-84`）；`docker_backend.py:394` 固定 `["/bin/sh","-c",command]` |
| 一个 provider **不能绑两个工具名** | `session_resolution.py:97-104`；`tool_mapping.py:60-92` 1:1 ⇒ 写与执行需不同 provider id |
| 会话调用的约束被**丢弃** | `tool_plane/execution.py:98-120`：`ALLOW_WITH_CONSTRAINTS` 只分支 DENY / REQUIRE_APPROVAL |
| `requires_workspace_lease` **零执行语义** | `constraint_table.py:60-62`：`ENFORCED_KEYS` 明确排除它 |
| 实验只能**选**脚本 | `design_script.py:47-62`：闭集 `shipped` / `authored` + 4 个白名单 |
| 实验沙箱是**独立 workspace**，脚本正文走计划制品块 | `experiment_support.py:61-63`（独立 workspace）、`design_from_plan.py:108-133`（读计划 `content`）、`_governed_executor` 把脚本写到 `root/experiment.py`（`experiment_support.py:313-338`） |
| 脚本字节**不被 pin** | `ExperimentRunSpec.code_digest` 存在（`experiments/types.py:37`）但构造从不设置（`experiment_support.py:343-392`） |
| 价目**基础设施已存在但为空表** | `application/cost/pricing.py:31-50`；`examples/config/pricing.yaml:14-18` 是 `unpriced_v1` / `prices: []`；快照按 version+digest 冻结 |
| tokens/成本**已有记录面**，但价目缺失 | `session_builder.py:205-222` → `usage_mapping.py:107-125`（tokens 被求和、中转站 `accumulated_cost` 变 `MODEL_COST`） |
| 采集器只在结尾写文件 | `tools/goal119_completion_ab.py:410` |
| 收口顺序仍写反 | `origin/main = 8b749e7e`，本地 HEAD 领先 3 个提交，远端 GOAL-119 仍 `ACTIVE` |
| 出厂 `max_iterations` 仍是 2 | `direction_to_manuscript_v1.yaml:348-351` |

**如实登记（不得读成已完成）**：

- **`workspace.write.code` 不是实验脚本的运输通道**：实验沙箱是独立 workspace，
  会话工作区文件到不了它。EC-04 走**计划制品块**（`script_text`）；写工具是独立能力。
- **authored 是安全姿态变更**：两道门 + 每 run acceptance 一个都不去；`shipped` 仍缺省。
- **`code_execute` 只接受 argv**：不做 shell 解析；且需要给 `ExecutionSpec` 新增字段
  —— 这是域层形状变更，不是配置项。
- **成本不改域模型**：复用既有 `PricingTable`；`unit_scale` 是它自己的 schema 扩展。
- **价格会漂**：0.15/0.6 与 0.1/0.2 是 2026-12-01 的事实，登记为残余。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。任何一步完成**立即**回写本文件。

**记账的自我指涉边界**：只改 `.cursor/` 的 record-only 提交不进台账义务；
记账提交主题**不带** `goal120`。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门（触及时加快照门）；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次；推送只在 GOAL 收口时做**一次**，
台账必须**结论 + run id** 都在。

**收口顺序（本轮修正）**：① 记录定稿 → ② 全量 m0 + witness → ③ **翻终态 + 复检定稿**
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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal120` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过；不得宣称安全 |

## 终止与收口

- **ACHIEVED**：九条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **本地全量 m0 witness 覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id + 本文件收口。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 宿主 shell / docker socket / host home / privileged | AGENTS.md §9 默认 deny；本 GOAL 明确不加 |
| 2 | `package.install` / `external.publish` / `workspace.delete` | 仍是 `require_approval`，不在射程 |
| 3 | 出网（`network.public` / `network.academic`） | 沙箱 `network none`；要出网是新安全面 |
| 4 | 打开 `AUTHORED_ALLOWED_BY_DEFAULT` | 用户已拍「具名门控」，不做出厂默认 |
| 5 | 把 `retmax` 或评分阈值当调参旋钮 | 读数归读数，判据归判据 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `36ed6e44` | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…09 全 PENDING | cycle 1 = WP-A 能力-实现 fail-closed（EC-03） |
| 1 | PLAN-20261201-125 / WP-A | `62a81c96` | 定向：`tests/application/preflight`、`tests/architecture/python`、`tests/contracts`、`tests/loaders`、`tests/adapters`、`tests/api` 全绿；ruff/format/mypy/规模门绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-03 预检面 PASS（工具面约束随 EC-01/02） | cycle 2 = WP-B 写入工具面 |
| 2 | PLAN-20261201-125 / WP-B | `93058582` | 定向：`tests/application`、`tests/adapters`、`tests/architecture/python`、`tests/contracts`、`tests/loaders`、`tests/api`、`tests/tooling`、`tests/e2e` 全绿（e2e 411 passed / 25 skipped）；ruff/format/mypy/规模门绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-01 PASS；EC-03 工具面约束已对写面生效 | cycle 3 = WP-C 执行工具面（EC-02） |
| 3 | PLAN-20261201-125 / WP-C | `0d896fba` | 定向：执行工具 10 条 + 真实容器 4 条（`requires_docker`：网络 blocked / 宿主不可见 / 超时 / 脚本真跑）+ 覆盖率与边界 AST；ruff/format/mypy/规模门绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-02 落地；现场发现 `SessionToolAction` 缺 `argv` 字段（模型看不到参数）⇒ 已在 EC-04 轮同修 | cycle 4 = 小项（EC-06 digest / EC-09 默认值） |
| 4 | PLAN-20261201-125 / WP-F+WP-H | `3a0d24fc` | 定向：`tests/adapters/canonical` 72 条、`tests/contracts`（含协议 48 相）全绿；静态门绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-06、EC-09 PASS | cycle 5 = EC-05 成本可读 |
| 5 | PLAN-20261201-125 / WP-E | `17ba49b3` | 定向：`test_cost_projection` 16 条、`test_pricing_loaders`、`test_llm_relay`、api 成本/巡检面全绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-05 代码面落地；真实 run 待取证 | cycle 6 = EC-07 采集器断点 |
| 6 | PLAN-20261201-125 / WP-G | `ea978575` | 定向：`test_collector_resumes` 3 条、tooling 四道门（含 IN_SCOPE/规模）全绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-07 PASS（断点与 create_error） | cycle 7 = EC-08 收口顺序文档 |
| 7 | PLAN-20261201-125 / WP-H | `22ea72a9` | 记录面判据（文本级）绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | EC-08 文档面落地；远端终态待批次 | cycle 8 = EC-04 authored 实验 + live 取证 |
| 8 | PLAN-20261201-125 / WP-D | `4ec23c16`、`cd0f77bc` | authored/冻结/契约/协议/API 定向全绿；**真实 run**：authored 实验 SUCCEEDED（code_digest == 正文 sha256、18 metrics、cost 1 minor）；code.execute 真 run stdout 制品命中 marker | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | `cd0f77bc`（快照丢 `unit_scale`，真 run 抓到并修） | EC-02/04/05 真 run 取证完成 | cycle 9 = 收口（验证器 + 复检 + 全量 m0） |
| 9 | PLAN-20261201-125 / WP-I | `b90750dd` | `verify_goal120` 0 FAIL；两树复检两路 `failed=0`；首次全量 m0 **5 项红**（见 cycle 10） | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | — | 九 EC 全 PASS；残余 `W-19`…`W-21` | cycle 10 = 修 5 项门红后复封 |
| 10 | PLAN-20261201-125 / WP-I（收口门修复） | `2db8c298`、`2b3f7865` | 定向：preflight 绑定 / m2 审计 / 隐私普查 / 采集器 / tooling 门 ⇒ **106 passed**；`ruff check`（产品五根）、`ruff format --check`、`mypy`（1532 源文件）全绿 | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）**八 job 全 `success`** | 5 项红逐条修（见提交正文；无判据放宽） | 全量 m0 的 5 项红清零；收口复封待跑 | 全量 m0 + witness → 批次 push |
| 11 | PLAN-20261201-125 / WP-I（CI 修复 + 回填） | `ed714a2a` | `.github` 变更不在 m0 见证受判面（`--verify-only` 仍「覆盖成立」）；定向无（门未变） | 批次 1 `d60b5b80` = [46629376582](https://github.com/Eswink/research-system-new/actions/runs/46629376582)：**7/8 success**（`collector-quality` 红）→ 修复后批次 2 `ed714a2a` = [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)：**八 job 全 `success`**（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`）；Push [46633594512](https://github.com/Eswink/research-system-new/actions/runs/46633594512) 3/3 | 修 CI 环境（compose 前预建 `data/otel` 与 `data/session-workspaces`） | CI 面收敛；台账回填后复审 | 无（GOAL 收口） |

## 状态历史

- 2026-12-01：**CI 收口（批次 1 红 → 修复 → 批次 2 全绿）**。批次 1（tip `d60b5b80`）八 job 中 7 绿，`collector-quality` 红：Docker 以 root 建 `data/` ⇒ 三个 `tests/postgres` 用例建 `data/session-workspaces` 得 `PermissionError`。修法 `ed714a2a`（compose 前由 runner 预建 `data/otel` 与 `data/session-workspaces`，与本仓既有 OTel 注释同源）；批次 2 八 job 全 `success`。台账已逐提交回填 run id 与结论（红行保留）。
- 2026-12-01：**收口前门禁修复（cycle 10，`2db8c298`、`2b3f7865`）**。首次全量 m0 判红 5 项（product-lint / format-check / typecheck / `test_m2_audit` / 隐私出口普查分类）；逐条修掉且**无判据放宽**，定向 106 passed + 三门全绿；下一步重跑全量 m0 + witness 复封（读数以 `evidence/M0-WITNESS.json` 为准）。
- 2026-12-01：**cycle 1–9 完成，GOAL 收口为 ACHIEVED**。九条 EC 全 PASS：本地定向套件与
  静态三门全绿；两次真实 run 取证（authored 实验 `SUCCEEDED` 且 `code_digest == sha256(正文)`；
  `code.execute` 真 run 的 stdout 制品命中 `CODE-EXEC-OK` 且上下文只有摘要）；成本读面
  `PARTIALLY_METERED` / `1 minor`（tier 价目，不再 $0.00）。**真 run 抓到并修复两个实现缺陷**：
  定价快照 `_encode` 丢 `unit_scale`（$0.01 曾报成 $12,194.10，`cd0f77bc`）、
  `SessionToolAction` 未声明 `argv`（模型第一次调用被拒）。收口顺序按 `EC-08` 执行：
  记录定稿 → 全量 m0 + witness → 翻终态 → 一次批次 push。
- 2026-12-01：**cycle 1–2 完成（WP-A EC-03 的预检面 / WP-B EC-01）**。WP-A：新增
  `check_session_tool_coverage`（会话面的绑定 + 实现集合，只对真的建会话的相判；两条生产
  preflight 路径注入同一来源的集合，仅 openhands 基质启用）；`session_tool_face` 三个纯函数
  下移到 application 顶层以免 preflight → run_orchestration 的导入环。WP-B：workspace 端口
  得到 `write_file`（活动租约 + 相对路径 + 无符号链接组件）；`AgentSessionSpec.workspace_lease`
  首次被填充（`SessionWorkspaceAllocator` 按 `run:phase:agent` 分配，缺租约且策略要求 ⇒
  装配即拒）；`ToolExecutionContext` 把 `ALLOW_WITH_CONSTRAINTS` 的约束交给 provider；
  新 provider `authoring_write`（workspace_write）承接 `workspace.write.code`，两个组合根都
  接线并把「已实现会话工具」集合喂给预检。**一处结构性顺带修正**：`tool_requirements` 不再为
  「不建会话的相」派生契约能力 —— 否则新写面 provider 会漏进所有 run-chain 相的工具面
  （实测 `research_report_chain_v1` 的 `plan` 相面变成 `('authoring_write',)`）；相级声明仍派生。
- 2026-12-01：建档（序 88）。五项拍板写进 `authorization.ref`；建档期三条代码追踪
  改写了实现通道：① 实验沙箱是独立 workspace ⇒ authored 正文走**计划制品块**；
  ② workspace 端口无写操作且会话无租约 ⇒ 写工具需先补端口与租约事实；
  ③ 容器固定 `/bin/sh -c` ⇒ `argv` 需进 `ExecutionSpec`。价目复用既有 `PricingTable`，
  不新建配置文件。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-119 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-119 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-119 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-119 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-119 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-119 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期**零消费**；不得把它算作已有预算。
- `W-7`（承接 GOAL-119 的 `W-7`）`RoundLoop` 在产品组合根**零接线**，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-119 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-119 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-119 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-119 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-119 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-119 的 `W-13`）免费集合是**易变面**；tier 一变，两臂必须重跑。
- `W-14`（承接 GOAL-119 的 `W-14`）L2 重入的**断点**未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-119 的 `W-15`）`failed_phase` 会把重入后缀里的 manuscript 任务失败
  记成 `report`；影响失败直方图的可读性。
- `W-16`（承接 GOAL-119 的 `W-17`）tier 里有两个**计价**模型是用户显式授权的例外；
  「只用 free」的原约束不再是默认事实，成本必须可读（EC-05）。
- `W-17`（承接 GOAL-119 的 `W-19`）新 tier 的 `report` 拒绝主签名包含
  「review point P1 carries no comparable content word ('-')」：评审决定的 `weakest_link`
  为 `-` ⇒ 改稿的引用检查不可比。本轮不修。
- `W-18`（**本轮实测**）价目会随上游漂：0.15/0.6 与 0.1/0.2 是 2026-12-01 的事实；
  未定价或过期时只保证 `UNKNOWN`，不保证金额准确。
- `W-19`（**本轮实测**）工具输出制品（`tool-output:` / `tool-result:`）**不进**
  `/runs/{id}/artifacts` 读面 ⇒ stdout/stderr 只能从 canonical store 取证；读面少一格。
- `W-20`（**本轮实测**）authored 实验的 `code_digest` 只进 `ExperimentRunSpec` / 审计，
  **不在实验读面**（`GET /runs/{id}/experiments` 无该字段）。
- `W-21`（**本轮实测**）EC-02/EC-04 的 live 取证依赖真实模型遵守提示词；没有「模型必须
  调用某工具」的自动化判据，重复取证需再消耗一次真实调用。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做（GOAL-118 明确不做）。
- `U-2` L2 的「改动质量」不判：`iteration_audit` 只判改动可复核。
- `U-3` 竞品对照只到机制层，不含实现细节与性能对比。
- `U-4` 本轮不验证 authored 实验的科学质量：只验证「计划产脚本 → 沙箱执行 → metrics 回流」。
- `U-5` 不做远程/HPC 执行面：只在本机 Docker 沙箱。
- `U-6` 不做 `git.diff` 工具面：它在 policy 里无规则（DENY），本轮不放开。

### 声称边界

- `R-1` **不宣称「更聪明」**：只给结构事实与同源读数。
- `R-2` **不宣称评审质量提升**：`NOT_JUDGED` 五项逐字不动。
- `R-3` **不宣称项目安全**（`R-M1` 未收口）；沙箱约束是**限制**，不是安全证明。
- `R-4` **不宣称 authored 实验会成功**：失败率如实记。

## CI 台账

（逐提交逐 job。**零 run ≠ cancelled**；判红也如实登记。结论列**不得**留空 ——
空结论会被 `charter_parse` 读成「无 run」，零绿行会被读成「全绿」。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| （建档提交 `36ed6e44`） | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | GOAL-120 建档 + 子 PLAN + MAINLINE 序 88 |
| `62a81c96` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-03：会话面能力-实现 fail-closed |
| `93058582` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-01：workspace 端口写 + 会话租约 + authoring_write |
| `0d896fba` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-02：argv 执行面 + 沙箱 + 输出落 artifact |
| `3a0d24fc` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-06 digest 别名 + EC-09 max_iterations 3 |
| `17ba49b3` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-05：unit_scale + tier 价目 + 拆 token + 不双计 |
| `ea978575` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-07：采集器断点 + create_error |
| `22ea72a9` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-08：收口顺序文档 |
| `cd0f77bc` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | 修：定价快照保 `unit_scale`（真 run 抓到） |
| `4ec23c16` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | EC-04：authored 实验 + 两道门 + 每 run acceptance + live 取证 |
| `b90750dd` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | 收口验证器 + 九 EC 断言集 + 历史断言集跟随（测试面） |
| `2db8c298` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | 收口门修复：lint / format / mypy / m2 审计 / 隐私普查分类（无判据放宽） |
| `2b3f7865` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | 规模门：tooling 射程清单格式化后压回 450 行（未删任何条目） |
| `2b3f7865` | [46629376582](https://github.com/Eswink/research-system-new/actions/runs/46629376582) | **7/8 success；`collector-quality` `failure`** | 批次 1（tip `d60b5b80`）真红：三个 `tests/postgres` 用例建 `data/session-workspaces` 得 `PermissionError` —— Docker 以 root 建 `data/`，runner 用户不可写；修法 `ed714a2a`（compose 前预建两个 data 根） |
| `ed714a2a` | [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)（covered_by: `ed714a2ad0fd53850aace6045fd772d3608bee42`） | **八 job 全 `success`** | CI 环境修复：compose 前预建 `data/otel` 与 `data/session-workspaces`（批次 2 tip） |
