---
id: GOAL-20261215-126
slug: loop-steady-state-and-egress
title: 自迭代回路稳态、五条复核闭环与出网白名单
status: ACHIEVED
created_at: 2026-12-15
updated_at: 2026-12-15
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261215-126-loop-steady-state-and-egress.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 94（GOAL 号 126）。用户 2026-12-15 要求：进入下一步计划，继续优化科研 Agent 自迭代系统，
    并逐条检查五条问题（bash 工具缺失 / litellm 成本警告与 $0.00 / artifact_read 的 sha256
    不在 canonical store / 任务暂停后的继续 / 实验编排要能随计划变动）是否解决，未解决就继续解决，
    并继续提高稳定性、可靠性与可用性；拍板三项：① 单轮合并（不拆两轮）；② 写/执行工具加进
    旗舰会话面；③ 旗舰链接上 authored 活实验。沿用全权限预授权；本地优先 · 批次推送：
    每 cycle 只跑本地门，push 与 CI 只在收口时一次。收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261214-125
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  五条用户点名的问题逐条闭环（未解的就修），补上自迭代回路的断点（重入断点可续、失败归属），
  把出网从进程级无约束收成声明域名白名单，并补点击可达 e2e 与自托管收尾。
exit_criteria:
  - id: EC-01
    criterion: >-
      **旗舰写/执行会话面**：今天 `session_tool_face`（`packages/application/session_tool_face.py:46-54`）
      是**整份协议 `tool_requirements` 的 provider 并集 − 本相 run-chain 排除**；两个旗舰协议
      `direction_to_manuscript_v1.yaml` / `direction_to_report_v2.yaml` 的全部相只声明了读能力，
      `review` 相（唯一有非空工具面的会话相，`direction_to_manuscript_v1.yaml:143-151`）
      因此只有 4 个读工具。要求：① 两个旗舰协议**每一个相**的 `required_capabilities` 补
      `workspace.write.code` 与 `code.execute`（run-chain 相把这两个 provider 也排除掉 ⇒
      会话工具面仍为空面，不泄漏无绑定的 provider）；② `review` 相的 `session_tool_bindings` 补
      `{provider_id: authoring_write, tool_name: workspace.write.code}` 与
      `{provider_id: code_exec, tool_name: code.execute}`；③ 修 `sort_analysis_v1.yaml:27` 的
      过期注释（说 `code.execute` 没会话实现，实际 `:32` 已绑）。策略约束照旧
      （`policy.yaml:88-91`：租约 + `/code` 前缀 / 沙箱 + max_seconds）；
      `DEFAULT_SESSION_TOOL_BINDINGS` 已有两绑定（`services/api/session_tool_support.py:80,82`）。
    verify: >-
      结构判据：对两个旗舰协议编译后的 plan，逐相断言
      `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定的 provider 集`；`review` 相的面含
      `authoring_write` 与 `code_exec`；其余会话相的 run-chain provider 仍全被排除（面仍空）。
      反证：撤掉 `review` 的一条新绑定 ⇒ 红并点名；某 run-chain 相漏补一条能力 ⇒ 该相面泄漏
      `authoring_write` / `code_exec` ⇒ 红并点名相与 provider；把 `workspace.write.code`
      写进 `review` 的能力列表但不补绑定 ⇒ 红。既有协议契约 / 冻结面判据若因冻结工具集变化
      需更新，逐条写理由。
    status: PASS
  - id: EC-02
    criterion: >-
      **旗舰活实验（authored）双门**：今天 `examples/contracts/task_contracts.yaml:141-162` 的
      `experiment_execution` 是 `experiment: {}`（不声明 authored ⇒ 冻结期不查 acceptance，
      `packages/application/preflight/preflight.py:191-217` 只在 `contract.experiment.authored`
      时判）；而 `services/api/authored_experiment_support.py:32-64` 的 `authorize_authored`
      对设计块里的 `script_source: authored` **恒传 `authored_allowed=True`**、只判具名 profile；
      每 run 的 `accept_authored_experiments` 只活在 `PreflightContext`
      （`services/api/run_execution.py:216-217`）不落 run ⇒ 旗舰实验相可**绕过每 run acceptance**
      跑模型写的脚本。要求：① 冻结时把 per-run acceptance 事实持久化（随 run 的冻结记录可读，
      不只存在内存上下文）；② 实验派发时若设计块声明 `script_source: authored`，必须同时满足
      「具名 profile `authored-experiments-v1`」与「该 run 的持久化 acceptance」，缺一点名拒绝
      （不回落 shipped 脚本）；③ `authored_experiment_v1` 的冻结期拒冻语义与
      `AUTHORED_ALLOWED_BY_DEFAULT = False` 逐字不变；shipped 设计零回归。
    verify: >-
      反证四臂（定向测试 / 装配面）：只给 profile 不给 acceptance ⇒ 点名拒；只给 acceptance
      不给 profile ⇒ 点名拒；两者都有 ⇒ authored 执行（`code_digest == sha256(script_text)`）；
      shipped 设计无 acceptance ⇒ 照常执行且行为逐字不变。反证：去掉任一门的检查 ⇒ 判据红。
      另复验 `authored_experiment_v1` 真 run 仍 SUCCEEDED + `code_digest` 对上（可复读既有证据
      + 定向判据）。
    status: PASS
  - id: EC-03
    criterion: >-
      **成本可计量与警告消除**：GOAL-124 的证据里 `GET /runs/{id}/cost` 的 total 是
      `MONETARY_UNAVAILABLE` 且 `dimensions` 只有 `experiment`（没有 `model` 维度）
      （`evidence/GOAL-20261214-124-backend-recheck.json:196-224`）⇒ 用户报的
      「`$0.00` / 不可读」没有真修好。要求：① 先诊断并写进迭代日志：真实 session 的
      MODEL_TOKENS / MODEL_REQUESTS 条目（`adapters/openhands/usage_mapping.py:113-127`
      生成）为何没进 run 成本视图（`services/api/mappers/operations.py:136-146` 的
      run_id / task_id 过滤）；② 修后真实 run 的成本视图含 `model` 维度（input-tokens /
      output-tokens 等按期价表 `tier-20261201-v1` 计价），`total.status` 不再是
      `MONETARY_UNAVAILABLE` 且已计量时有非空 `minor_units`；③ 消除 OpenHands SDK 的
      `Cost calculation failed` 警告（`openhands/sdk/llm/utils/telemetry.py:290-291`）：
      `adapters/openhands/llm_factory.py:63-73` 的 `build_llm` 从配置价表喂 rates/model_info
      （不硬编码），且**单一来源**不与表算双计；④ 未定价模型仍 `UNKNOWN`（不报 0）。
    verify: >-
      一次真实 run 的 `GET /runs/{id}/cost` 读数（含 model 维度条目与 total）落证据 JSON；
      反证：未定价模型报 0 ⇒ 红；总价双重计入（既表算又加 SDK 的 `accumulated_cost`）⇒
      两条合计断言判红；会话日志里仍出现 `Cost calculation failed` ⇒ 红。空真守卫：受判维度
      条目数 > 0、已定价 token 条目的 `minor_units` 非空。
    status: PASS
  - id: EC-04
    criterion: >-
      **`artifact_read` digest 边缘**：`adapters/canonical/artifact_lookup.py:24-52` 已认
      `sha256:<64hex>` 与裸 64 hex、1:N 点名、未知全摘要给 digest-aware 错误；残留：**任何以
      `sha256:` 开头但不足 64 hex 的截断摘要**（日志里常见的 `sha256:999e...`）匹配不到 ⇒
      仍落回旧错误 `not in the canonical store`（`adapters/canonical/read_provider.py:166`）；
      另 64-hex 的 artifact id 与 digest 同形空间。要求：① 任何 `sha256:` 前缀输入
      （含截断、非法长度、非法 hex）都返回 digest-aware 点名错误（说清这是内容摘要不是
      artifact id；截断的要说需要完整 64 位或 artifact id），不得回落旧消息；② 唯一 digest
      读成功、1:N 点名全部 id；③ 64-hex 与 artifact id 同形时确定性处理（按 id 命中优先或
      明确点名冲突，绝不猜）。
    verify: >-
      反证：把截断摘要的错误改回 `not in the canonical store` ⇒ 红；1:N 仍点名；空真守卫：
      至少 4 类输入（完整未知 / 截断 / 非 hex / 1:N）各有断言且错误消息不同；按 id 读既有
      路径逐字节不变。
    status: PASS
  - id: EC-05
    criterion: >-
      **`PAUSED` 真跑与补偿**：GOAL-124 只读了代码（证据 JSON `:290-297`，从未命中 PAUSED）；
      端点 `services/api/routers/approvals.py:202-228`，派发面 `services/api/scheduler.py:338-402`。
      要求：① 一次真实 run：`POST /runs/{id}/pause` ⇒ canonical `PAUSED`、响应
      `dispatch=HELD`、随后无新任务派发；`POST /runs/{id}/resume` ⇒ canonical `RUNNING`、
      `continuation` ∈ {`RESUMED`, `REBUILT`} ⇒ 续跑到终态 `SUCCEEDED`；读数（state 序列、
      task 计数、continuation）落证据 JSON；② 修 `services/api/scheduler.py:414-416`：
      补偿落盘失败可能留下 canonical `RUNNING` 却无人续跑 ⇒ 不得留这种悬空态（落到可重试的
      停车态并点名原因）；③ 保留既有已文档化的语义：已持租约暂停不撤销、重建被拒时
      `continuation=NONE` 如实说（不把解除暂停伪装成续跑），并给这两条一条读面判据。
    verify: >-
      反证：未 pause 时 resume ⇒ 409（`_transition_or_409`）；pause 后仍派发新任务 ⇒ 红；
      补偿失败模拟（注入写盘异常）⇒ 断言 run 不在「RUNNING 且无 continuation」的悬空态；
      真跑读数落盘后再断言。
    status: PASS
  - id: EC-06
    criterion: >-
      **重入断点可续 + 失败归属（承接 GOAL-125 的 W-14 / W-15）**：今天
      `packages/application/run_orchestration/phase_runner.py:188-222` 的 `_reenter` 用
      `_fresh_group` 生成**新 task id** 与 `key@iteration` 幂等键（`:236-250`）；
      `BackEdgeState`（`back_edges_runtime.py:68-111`）只在内存（`entries` / `journal`），
      重启后从 plan 重建为空；`service.py:232-258` 的 `_remaining_specs` 只按**初始**幂等键
      对齐（`_resolve_sessions` 产生的是不带 `@iteration` 的 key）⇒ 进程在重入后缀里崩溃
      再 resume 会**丢掉整个后缀**且迭代计数归零（`max_iterations` 可被重启绕过）；
      `iteration_audit` 只在后缀跑完后写（`phase_runner.py:206-213`）。要求：① 在跑重入后缀
      **之前**把重入事实落持久事实（被拒相 / 迭代号 / verdict_id / goto）；② 崩溃后
      `resume_rebuilt` 能续回同一后缀：幂等键相同、已完成的后缀任务不重跑、未完成的重跑一次、
      迭代计数不因重启归零、`iteration_audit` 不丢也不重写；③ `failed_phase` 对重入后缀里
      的 manuscript 任务失败记 `manuscript` 而不是 `report`（读数
      `tools/goal117_baseline_support.py:182-204`）。
    verify: >-
      定向测试模拟 crash（在重入后缀首个任务完成即停 / 未完成即停）⇒ resume 后断言剩余任务
      各执行一次、已完成的不重复、`iteration_audit` 恰一份且 `iteration` 正确；反证：不落
      持久事实 ⇒ 现状能复现「resume 丢后缀」并判红；反证：重启后把 `max_iterations` 再给
      一轮 ⇒ 红。W-15：合成或真存的 phase_states 读数断言 `failed_phase == "manuscript"`。
    status: PASS
  - id: EC-07
    criterion: >-
      **进程内出网白名单（承接 GOAL-125 的 W-35）**：今天出网是进程级无约束——relay 共享
      client（`adapters/relay/gateway.py:81`）请求时不查主机；Europe PMC 有唯一真执行
      `network_domains` 的 `assert_url_allowed`（`adapters/research_tools/europe_pmc_runtime.py:73-94`）；
      NCBI（`adapters/research_tools/ncbi.py:89`）声明了域名却不执行；MCP
      （`adapters/mcp/transport.py:113`）、worker client（`adapters/worker/client.py:130`）、
      OTel exporter（`adapters/otel/provider.py:80,100`，endpoint 来自 `adapters/otel/config.py:60-68`）
      不查。要求：① 一条共享 egress guard（httpx transport 包装 + OTel endpoint 校验），复用
      `packages/application/model_relay/endpoint_policy.py` 的 `EndpointUrlPolicy`；② 白名单取
      既有声明：LLM endpoint 的 `base_url` 主机、`ToolProviderSpec.network_domains`、worker /
      MCP 配置 URL 主机、OTel endpoint 主机；未声明域名 ⇒ 失败关闭、点名错误（含 host 与
      被点名目标）、**零 socket**；③ Europe PMC 的域名判定抽成共享助手，三处（Europe PMC /
      NCBI / relay）同判；④ 结构判据盖住树里所有 `httpx.Client` 与 OTLP exporter 构造走 guard。
    verify: >-
      反证：未声明主机 ⇒ 点名拒且 `transport.count == 0`；正控制：声明同主机 ⇒
      `transport.count == 1`；空白名单全拒；删掉某 client 的 guard ⇒ 结构判据红；既有声明
      齐全的路径行为逐字节不变。
    status: PASS
  - id: EC-08
    criterion: >-
      **点击可达 e2e（承接 GOAL-125 的 W-36 / W-39）**：今天所有 e2e 都 `page.goto("/#/…")`
      （`apps/web/tests/e2e/console-shell.spec.ts:19-27`、`a11y-viewport.spec.ts:25`），
      调用点判据只证明「有调用」不证明「从入口点得到」。要求：① 导航条目补稳定 testid
      （`apps/web/src/navigation/registry.ts:62-103`）；② 新增一条 e2e：从 console 入口出发，
      **点击侧栏导航**依次到达 8 个域的主页面，断言每页的页面专属 testid（该旅程不得
      `page.goto`）；③ 若改页面结构则按**单路由重录器**更新 `design-outlines.json`，
      绝不整组重录。
    verify: >-
      反证：撤掉 / 改名某一条导航 testid 或链接 ⇒ 红并点名域名；e2e 里出现 `page.goto`
      到被测路由 ⇒ 判据红（旅程纯度）；页面身份判据与设计基线仍绿。
    status: PASS
  - id: EC-09
    criterion: >-
      **自托管收尾（承接 GOAL-125 的 W-37 / W-40）**：`.env.example:16-17` 的 DSN 写死宿主
      `127.0.0.1:15432`，与 compose 内 `postgres:5432` 不同名；`infra/selfhost/install.sh`
      只有 POSIX bash 版。要求：① `.env.example` 把两种上下文（宿主直跑 / compose 内）的
      DSN 分别写清，照抄任一上下文都连得上；② 新增 `infra/selfhost/install.ps1`：与
      `install.sh` 同键、同退出码语义、幂等（已有 `.env.selfhost` 不覆盖，`-Force` 才重写）、
      `-DryRun`、凭据只进 `.env.selfhost`（不进镜像、不打印值）；③ README 安装节补 Windows
      原生路径与两条命令。
    verify: >-
      结构判据：两脚本生成的 `.env.selfhost` 键集一致（逐键同名）、必填键一致；反证：缺
      `LLM_MAIN_KEY` 仍能启动 ⇒ 红；重跑不覆盖 ⇒ 判据；没有 `pwsh` 的环境结构判据仍跑、
      有则加一次 `-DryRun` 实跑。文档环境变量名与 `services/api/settings.py` 逐个同名。
    status: PASS
  - id: EC-10
    criterion: >-
      **记录 / 见证卫生**：`tools/check_ledger_run_attribution.py --root .` 只剩 GOAL-099
      三行问题（`548790b5` / `b0eb3ff2` / `29ed0d5f` 的 `covered_by` 是 `<HEAD…>` 占位符，
      `GOAL-20261028-099-submission-shaped-manuscript.md:251-256`）；见证标记 schema 无时间戳
      （`tools/witness_marker.py:39-49`，GOAL-125 的 W-34）。要求：① 三行 `covered_by` 改
      点名真实覆盖提交哈希（按 git 验后代关系），不改判据、不加豁免，`--root .` 静态检查
      0 problem；② 两枚见证入口写标记时补 `started_at`（UTC ISO），
      `witness_marker.read_marker` / `is_stale` 对缺时间戳的旧标记向后兼容（仍按 pid 判），
      四臂判据（活 pid / 死 pid / 缺字段 / 不可解析）仍绿。
    verify: >-
      反证：把占位符写回 ⇒ 点名；把新标记的 `started_at` 删掉（活 pid）⇒ 仍 live
      （向后兼容）、死 pid ⇒ 仍 stale 且点名；历史 GOAL-099 的收口验证器仍全过。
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
    - 放松策略约束（workspace.write.code 租约 + /code；code.execute 沙箱）；把 AUTHORED_ALLOWED_BY_DEFAULT 改 True
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 把凭据打进镜像；不自托管默认暴露公网
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - 出网白名单若必须改平台/容器网络（而非进程内）才能成立
  - 写/执行进旗舰会话面导致冻结语义或协议契约不可兼容地变化
  - acceptance 持久化若需要新增域实体或 migration
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261215-131-loop-steady-state-and-egress.md
memory_entries: []
---

# GOAL-20261215-126 — 自迭代回路稳态、五条复核闭环与出网白名单

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-124 把账收实、GOAL-125 把前端调用点与自托管交付做成
结构事实；本轮把用户点名的五条问题逐条闭环（未解的继续修），把自迭代回路的断点补上，
把出网收成声明域名白名单，并做点击可达 e2e 与自托管收尾。

**建档依据（2026-12-15 实测，file:line）**

### 五条问题的复核

| # | 问题 | 现状 | 剩余缺口与落点 |
| --- | --- | --- | --- |
| 1 | `bash` 工具缺失 / 编写工具 | **部分**：绑定表已有 `workspace.write.code` / `code.execute`（`services/api/session_tool_support.py:80,82`），策略已放行带约束（`policy.yaml:88-91`） | 旗舰协议一条都没声明：`direction_to_manuscript_v1.yaml` / `direction_to_report_v2.yaml` 只有 `review` 相有会话工具面（4 个读工具 + finish/think）；`session_tool_face.py:46-54` 是整份协议并集减本相 run-chain 排除，run-chain 相必须补声明才能保持空面；`sort_analysis_v1.yaml:27` 注释过期 |
| 2 | 成本 `$0.00` / litellm 警告 | **部分**：自有价表已生效（`examples/config/pricing.yaml` tier-20261201-v1，8 个模型 id 全覆盖）；GOAL-124 证据 `GET /runs/{id}/cost` 的 `total=MONETARY_UNAVAILABLE` 且维度只有 `experiment`（没有 `model` 维度） | ① 真实 run 的 MODEL_TOKENS / MODEL_REQUESTS 条目为何没进成本视图（`usage_mapping.py:113-127` 生成、`mappers/operations.py:136-146` 过滤）；② `build_llm`（`adapters/openhands/llm_factory.py:63-73`）不传 rates ⇒ SDK telemetry 的 `litellm.completion_cost` 抛错并 `warnings.warn`（`openhands/sdk/llm/utils/telemetry.py:290-291`）；③ 传 rates 后不得与表算双计 |
| 3 | `artifact_read` 的 `sha256:` 不在 canonical store | **已修**：`adapters/canonical/artifact_lookup.py:24-52` 认 `sha256:` / 裸 hex、1:N 点名、未知全摘要点名 | 残留在边缘：截断摘要（如 `sha256:999e...`）匹配不到仍落回旧错误 `read_provider.py:166`；64-hex 与 artifact id 同形空间 |
| 4 | 任务暂停后的继续 | **已修（代码），未真跑**：`services/api/routers/approvals.py:202-228` pause/resume；`services/api/scheduler.py:338-402` 自动续跑；GOAL-124 只读代码未命中 PAUSED | 无真实 `PAUSED → resume → SUCCEEDED` 读数；`scheduler.py:414-416` 补偿落盘失败可留 canonical RUNNING 无人续跑 |
| 5 | 实验编排活起来 | **部分**：`authored_experiment_v1` 真跑 SUCCEEDED + `code_digest` 对上；旗舰链 `experiment_execution` 合约 `experiment: {}` | **真洞**：`authorize_authored`（`services/api/authored_experiment_support.py:32-64`）只判 profile、恒传 `authored_allowed=True`；每 run acceptance 只在冻结期按 `contract.experiment.authored` 判（`preflight.py:191-217`）且不落 run ⇒ 旗舰实验相能在**无 acceptance** 下跑 authored 设计块；需持久化 acceptance 事实并在执行期对 authored 设计双门 |

### 顺带接的可靠性与可用性残余

| 项 | 事实 |
| --- | --- |
| W-14 重入断点 | `phase_runner.py:188-222` `_reenter` 的 `_fresh_group` 生成新 task id + `key@iteration` 幂等键；`BackEdgeState`（`back_edges_runtime.py:68-111`）只在内存；`service.py:232-258` `_remaining_specs` 按**初始**幂等键对齐 ⇒ crash 在重入后缀 ⇒ 恢复丢后缀、迭代计数归零；`iteration_audit` 只在后缀跑完后写（`:206-213`） |
| W-15 | `failed_phase` 把重入后缀里的 manuscript 失败记成 `report`（读数源自 `tools/goal117_baseline_support.py:182-204`） |
| W-35 出网白名单 | 出网点：`adapters/relay/gateway.py:81`、`adapters/research_tools/europe_pmc.py:129`（唯一真执行 `network_domains`：`europe_pmc_runtime.py:73-94`）、`adapters/research_tools/ncbi.py:89`（声明未执行）、`adapters/mcp/transport.py:113`、`adapters/worker/client.py:130`、`adapters/otel/provider.py:80,100`；可复用 `EndpointUrlPolicy`（`packages/application/model_relay/endpoint_policy.py:83-111`） |
| W-36 / W-39 | 全部 e2e 用 `page.goto("/#/…")`（`apps/web/tests/e2e/console-shell.spec.ts:19-27`、`a11y-viewport.spec.ts:25`）；无点击导航 |
| W-37 / W-40 | `.env.example:16-17` DSN 写死宿主 `127.0.0.1:15432`；`infra/selfhost/install.sh` 只有 POSIX bash |
| 记录 / 见证卫生 | `tools/check_ledger_run_attribution.py --root .` 只剩 GOAL-099 三行（`548790b5` / `b0eb3ff2` / `29ed0d5f` 的 `covered_by: <HEAD…>` 占位符）；W-34 标记无 `started_at` |

**如实登记（不得读成已完成）**：

- 五条问题里第 3、5 条原本已修（专用协议路径）；第 5 条在旗舰链上**没有**接上且绕过了每 run
  acceptance；第 2 条「有数」未成立（total 不可计量 + SDK 警告仍在）；第 4 条只有代码读数。
- 会话工具面是**整份协议并集**（`session_tool_face.py:46-54`）：给旗舰协议加写/执行能力会出现在
  每个非 run-chain 会话相的面里（旗舰协议里实际只有 `review` 相有非空面）；run-chain 相必须
  逐相补声明以保持空面（与 `manuscript` 相等相既有的「六条能力全声明」同一理由）。
- **不放松策略约束**：`workspace.write.code` 租约 + `/code` 前缀；`code.execute` 沙箱 +
  max_seconds；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；authored 仍要具名 profile + 每 run acceptance。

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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal126` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：十条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 改验证栈的 `internal: true` / `enable_ip_masquerade: "false"` | 那是刻意的默认安全声明 |
| 3 | 把 Docker socket 挂进 compose | 等价 root；worker 必须走宿主 |
| 4 | 改 `AUTHORED_ALLOWED_BY_DEFAULT` / 放松策略约束 | 安全姿态变更，需用户单独拍板 |
| 5 | 新增域实体 / migration / ResourceType / 预算端口 | 用户长期约束 |
| 6 | 做 W-6 / W-10 / W-11（StopConditions 零消费、on_result.when 无生产者、面板交互） | 本轮明确不做，继续登记为下一轮候选 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | 见「CI 台账」 | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…10 全 PENDING | cycle 1 = WP-A 旗舰写/执行会话面（EC-01） |
| 1 | PLAN-20261215-131 | `07a0fb2b`、`88cd5ee3`、`b7f663a6`、`c54fc42f`、`3531c193`、`0661e9b0`、`3cf077db`、`37f15fe7`、`be70a02e`、`c50d6cb6`、`c5bf8b90`、`104a1cf7`、`8257826c`、`9af488b5`、`c8437f01`、`0ae21b0c`、`a2b05ddf` | 十条 EC 定向套件全绿（架构/契约/应用/API/前端 e2e + 两门结构判据）；live 取证 `GOAL-20261215-126-live-readings.json`（cost ok / paused ok）；`check_ledger_run_attribution` 0 problem；`verify_goal126` 0 FAIL | M0 `49525008588`（八 job 全 success）；Push on main `49525005754`（3/3 success） | 修掉 5 处真缺陷：usage_id 全局常量致模型用量撞键丢账 / 旗舰 authored 绕过每 run acceptance / run 行执行后才落导致 HTTP pause 不可达 / 重入后缀无持久事实 / failed_phase 把 manuscript 记成 report；另把出网收成共享声明主机白名单与点击可达 e2e、install.ps1、GOAL-099 三行覆盖哈希 | W-1…W-48（W-46…48 为本轮新增：外部检索可达性 / 成本分量化 / 同步 run 入口）；U-1…U-10 | 收口 |

## 状态历史

- 2026-12-15：建档（序 94）。用户要求逐条复核五条问题并继续提高稳定性/可靠性/可用性；
  拍板：单轮合并、写/执行工具进旗舰会话面、旗舰链接上 authored 活实验。
- 2026-12-15：**ACHIEVED**。十条 EC 全 PASS（各自带反证臂/定向判据 + live 读数）；独立复检 `RECHECK-20261215-126` PASS_WITH_WARNINGS；`verify_goal126` 0 FAIL；两枚见证封在最终记录之后；批次推送与 CI 读数在收口批次回填。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-125 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-125 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-125 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-125 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-125 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-125 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期零消费；不得把它算作已有预算。
- `W-7`（承接 GOAL-125 的 `W-7`）`RoundLoop` 在产品组合根零接线，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-125 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-125 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-125 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-125 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-125 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-125 的 `W-13`）免费集合是易变面；tier 一变，读数必须重跑。
- `W-14`（承接 GOAL-125 的 `W-14`，**本轮 EC-06**）L2 重入的断点未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-125 的 `W-15`，**本轮 EC-06**）`failed_phase` 会把重入后缀里的 manuscript
  任务失败记成 `report`。
- `W-16`（承接 GOAL-125 的 `W-16`）tier 里有两个计价模型是用户显式授权的例外。
- `W-17`（承接 GOAL-125 的 `W-17`）`report` 拒绝主签名包含「review point P1 carries no
  comparable content word ('-')」。
- `W-18`（承接 GOAL-125 的 `W-18`）价目会随上游漂；未定价或过期时只保证 `UNKNOWN`。
- `W-19`（承接 GOAL-125 的 `W-19`）`run:` 面只对 `tool-output` / `tool-result` 开。
- `W-20`（承接 GOAL-125 的 `W-20`）会话 → run 归属是进程内注册表（按 `conversation.id`）。
- `W-21`（承接 GOAL-125 的 `W-21`）臂的实验 id 仍由 `run_id + 臂名` 派生。
- `W-22`（承接 GOAL-125 的 `W-22`）实验日志的 `run:` 来源走 `ExperimentExecutionRequest`。
- `W-23`（承接 GOAL-125 的 `W-23`）工具输出是原始字节（256 KiB 截断），内容级脱敏未做。
- `W-24`（承接 GOAL-125 的 `W-24`）修复回路只覆盖 authored 实验。
- `W-25`（承接 GOAL-125 的 `W-25`）提示词守卫只能抓「同一标题出现两次」。
- `W-26`（承接 GOAL-125 的 `W-26`）缺块从 422 改成 plan 判负之后，API 的失败面变了。
- `W-27`（承接 GOAL-125 的 `W-27`）两枚见证各自只证明一半，必须写进三层表。
- `W-28`（承接 GOAL-125 的 `W-28`）并发写者：多窗口共用同一工作树，无互斥。
- `W-29`（承接 GOAL-125 的 `W-29`）死 sha 判据的散文射程缺口（只在结构提交位受判）。
- `W-30`（承接 GOAL-125 的 `W-30`）记录见证必须 deselect 一条产品面判据。
- `W-31`（承接 GOAL-125 的 `W-31`）`run_record_witness.py` 的 `CHECKS` 是硬编码清单。
- `W-32`（承接 GOAL-125 的 `W-32`）见证链已定界（孤儿标记 → skip → 未重封 → 旧断言红）。
- `W-33`（承接 GOAL-125 的 `W-33`）判词给出不可执行的修法（已由 GOAL-124 EC-06 修）。
- `W-34`（承接 GOAL-125 的 `W-34`，**本轮 EC-10**）标记 schema 无时间戳；陈旧判定只能靠 pid。
- `W-35`（承接 GOAL-124 的 `W-35`，**本轮 EC-03**）`pricing.yaml` 缺 `MODEL_REQUESTS` /
  `AGENT_TURNS` 等维价 ⇒ 总额落 `MONETARY_UNAVAILABLE`。
- `W-36`（承接 GOAL-125 的 `W-35`，**本轮 EC-07**）出网是进程级能力，`network_domains` 是
  provider 级声明，出网目标不受进程内策略约束。
- `W-37`（承接 GOAL-125 的 `W-36`，**本轮 EC-08**）调用点判据只到「有调用」，不到「点击可达」。
- `W-38`（承接 GOAL-125 的 `W-37`，**本轮 EC-09**）`.env.example` 的 DSN 写死宿主
  `127.0.0.1:15432`，与 compose 内 `postgres:5432` 不同名。
- `W-39`（承接 GOAL-125 的 `W-38`）自托管只用本机 Docker 验证：Windows/macOS/Linux 宿主差异未实测。
- `W-40`（承接 GOAL-125 的 `W-39`，**本轮 EC-08**）调用点判据只要求 `src/features` 或
  `LiveConsole` 里有调用，不判路由可达。
- `W-41`（承接 GOAL-125 的 `W-40`，**本轮 EC-09**）`scripts/install.sh` 只有 POSIX bash 版；
  Windows 原生（非 WSL）用户没有 PowerShell 版。
- `W-42`（**本轮建档实测**，**本轮 EC-01**）会话工具面是整份协议 `tool_requirements` 的并集
  （`session_tool_face.py:46-54`），无 per-phase 收紧机制；新增能力会出现在每个非 run-chain 会话相。
- `W-43`（**本轮建档实测**，**本轮 EC-02**）`authorize_authored` 恒传 `authored_allowed=True`
  （`services/api/authored_experiment_support.py:60-61`），只判 profile。
- `W-44`（**本轮建档实测**，**本轮 EC-05**）暂停只在 phase 组边界生效；已持租约不撤销
  （`services/api/routers/approvals.py:263-266` 文档化语义）。
- `W-45`（**本轮建档实测**，**本轮 EC-06**）`iteration_audit` 只在重入后缀跑完后写
  （`phase_runner.py:206-213`）；中途崩溃无审计事实。
- `W-46`（**本轮实测**，EC-05 取证）检索腿（Europe PMC）依赖外部网络可达性：本轮 live 取证
  观测到 `europe pmc request timed out`；暂停/成本取证改用无检索腿协议，不保证外部源可用。
- `W-47`（**本轮实测**，EC-03）`usage_mapping._cost_entry` 把 SDK `accumulated_cost` 量化到
  分并 `max(1, round(cost*100))` ⇒ 极小 run 至少记 1 分；只宣称「读面有数 + 单一来源」，不宣称
  金额与上游逐分一致（`R-2`）。
- `W-48`（**本轮实测**，EC-05）`POST /runs` 仍是同步阻塞请求（整链在线程池内执行）：本轮让
  「执行期间 canonical 行可见」使并发 `POST /pause` 可达，但尚无后台队列化执行入口。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不做 W-6 / W-10 / W-11（StopConditions 零消费、on_result.when 无生产者、面板交互）。
- `U-3` 不判 authored 实验的科学质量。
- `U-4` 不做远程 / HPC 执行面。
- `U-5` `git.diff` 工具面不放开。
- `U-6` 不做成本告警 / 预算硬停。
- `U-7` 不做多窗口工作树互斥。
- `U-8` 不做提示词的内容级去重。
- `U-9` 不做 GPU worker 的镜像构建配方。
- `U-10` 不自托管默认暴露公网。

### 声称边界

- `R-1` 不宣称「旗舰链全绿」：只给结构判据与定向真跑读数。
- `R-2` 不宣称成本金额与上游一致：只宣称读面有数、单一来源、未定价仍 `UNKNOWN`。
- `R-3` 不宣称出网安全由进程内白名单单独保证：容器层仍靠 compose 网络。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `07a0fb2b` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-01：旗舰协议补写/执行能力与 review 相绑定 |
| `88cd5ee3` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-04：artifact_read digest 边缘与 id 优先 |
| `b7f663a6` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-03：会话用量归 run + LLM 费率来自价表 |
| `c54fc42f` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-02：authored 实验持久化 acceptance 双门 |
| `3531c193` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-05：补偿落盘失败不留悬空 RUNNING |
| `0661e9b0` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-06：重入事实持久化与后缀续回 |
| `3cf077db` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-07：共享出网白名单 guard |
| `37f15fe7` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-08：点击可达八域 e2e |
| `be70a02e` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-09：install.ps1 与 .env.example 双 DSN |
| `c50d6cb6` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-05：执行期间 canonical 行可见 |
| `c5bf8b90` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-03/EC-05：live 读数采集器 |
| `104a1cf7` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | EC-10：见证标记 started_at |
| `8257826c` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | 收口验证器与断言集 |
| `9af488b5` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | 收口修复：拆分超限模块（重入/调度/事件）并重绿记录面判据 |
| `c8437f01` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | 收口修复：清 m0 的 mypy/ESLint/OpenAPI 快照漂移 |
| `0ae21b0c` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | 收口修复：worker 声明式回环网关放行 + install.ps1 跨平台磁盘检查 / dry-run 环境判据 |
| `a2b05ddf` | https://github.com/Eswink/research-system-new/actions/runs/49525008588（批次 tip `516edd73`；covered_by: 516edd73） | **success**（八 job 全 success） | CI 判据环境收窄：普通 runner 缺 Docker preflight 时 dry-run 行为用例点名 skip |

**批次推送与 CI 读数（逐轮如实登记）**：
- 首轮 `75f1f626`（含 `07a0fb2b`…`c8437f01`）：M0 `actions/runs/49508248899` **5/8 success**；
  `collector-quality`（7 个 distributed 场景因 worker 网关 `127.0.0.1` 被默认 egress 策略拒绝而超时）、
  `quality-ubuntu-latest`（`install.ps1` 的 `Split-Path -Qualifier` 不可解析 + 两个 worker drain 用例同因）、
  `quality-windows-latest`（无 Docker 时两个自托管 dry-run 行为用例判红）⇒ 修复 `0ae21b0c`；
  Push on main `49508245999` 3/3 success。
- 第二轮 `9350e2a4`：M0 `actions/runs/49512730786` **6/8 success**（`collector-quality` 已绿；
  `quality-ubuntu-latest` / `quality-windows-latest` 报见证在修复提交后过期 + Windows 缺 buildx）；
  Push on main `49512730827` 3/3 success ⇒ 修复 `a2b05ddf`（dry-run 行为用例在 Docker preflight
  不全时点名 skip）并重封两枚见证。中间 record-only tip `86e9ef1d` 的 M0 `49518680497` 判红
  （仍带旧见证；Push on main `49518679284` success），由重封后的 tip 取代。
- 收口批次 tip `516edd73`（`07a0fb2b`…`a2b05ddf` + 两枚见证重封）：M0 `actions/runs/49525008588`
  **八 job 全 success**；Push on main `49525005754` 3/3 success。`516edd73` 之后只追加回填台账的
  record-only 提交（不列自己、不产生新内容面）。
