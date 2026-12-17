---
id: GOAL-20261217-128
slug: model-pool-and-concurrency-hardening
title: 模型池刷新与 Command Code 本地代理、成本路径修实、多窗口门锁、多级回退、检索熔断、异步并行
status: ACHIEVED
created_at: 2026-12-17
updated_at: 2026-12-17
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261217-128-model-pool-and-concurrency-hardening.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 96（GOAL 号 128）。用户 2026-12-17 要求：进入下一步计划（序 96）；拍板四项：
    ① W-10 全做（零价集合实查刷新 + 接 Command Code 本地代理：开一个 commandcode endpoint，
       base_url 用本地代理 http://127.0.0.1:3425（不连官方），凭据只进 gitignored .env 的
       COMMANDCODE_API_KEY，模型闭集恰为五个 :free 模型，不绑 agent/profile/fallback）；
    ② W-2 一并修（GOAL-127 live 读数的 unpriced_v1 根因在 API 夹具写死 unpriced_table()）；
    ③ W-4 做仓库内门锁（多窗口共用工作树时门/见证入口互斥）；④ W-1 检索熔断 + W-3 异步队列
       并行消费两项都做。沿用全权限预授权；本地优先 · 批次推送：每 cycle 只跑本地门，
    push 与 CI 只在收口时一次。收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261215-127
  design_doc: docs/architecture/LOCAL_GATE_PROTOCOL.md
objective: >-
  把序 95 遗留的模型池与成本路径修实（零价集合实查刷新 + Command Code 本地代理端点 +
  成本读面不再落 unpriced_v1），并补上多窗口并发互斥、多级 LLM 回退、检索熔断与异步队列
  并行消费。
exit_criteria:
  - id: EC-01
    criterion: >-
      **零价集合实查刷新（W-10 上半）**：真实 `GET https://opencode.ai/inference/go/v1/models`
      重写 `tests/fixtures/free_models_catalog.json`（走既有 `tools/refresh_free_model_catalog.py`）；
      今天夹具 37 条、`read_at` 2026-12-14，零价集合 =
      `{beam-contributor, iceman-contributor-free, muse-ember-1.1-free, subq-savant-1.4-free}`
      （`tests/loaders/test_free_model_only_policy.py:121-132` 写死四元、退役表
      `{hy4-flash-free, hungerg-free, beam-free}`；`examples/config/llm_endpoints.yaml:38-44`
      `allow_models` 同集）。要求：若 `muse-ember-1.1-free` 已下架 ⇒ 在判据退役表**逐个点名**并
      从零价集合/`allow_models` 移除；零价集合按实查更新（写入判据的硬编码期望值同轮对齐）；
      `--check` 与夹具字节一致；`AUTHORIZED_PAID_MODELS` 不动。
    verify: >-
      反证：夹具与 live 不一致（`--check` 非零）⇒ 红；下架名留在零价集合或 `allow_models` ⇒
      红；`AUTHORIZED_PAID_MODELS` 被改 ⇒ 红；空真守卫：夹具条数 > 0、零价集合非空。
    status: PASS
  - id: EC-02
    criterion: >-
      **Command Code 本地代理 endpoint（W-10 下半）**：新增 endpoint `commandcode`（
      `protocol: OPENAI_COMPATIBLE`，`base_url` 指向本地代理 `http://127.0.0.1:3425` 的
      OpenAI 兼容面——执行时用只读探测确认是 `http://127.0.0.1:3425/v1` 还是别的路径；若该代理
      按你的说明同时支持 anthropic 协议，可另加同 base 的 `commandcode-anthropic`
      `ANTHROPIC` 端点，均同约束），`credential_ref: COMMANDCODE_API_KEY`（值只存 gitignored
      `.env`，**不回显、不进任何树内文件**）；`examples/config/models.yaml` 新增**恰好五个**
      模型定义，`model_name` 逐字为：
      `commandcode-plan/recursive/flint-v1.1:free`、`commandcode-plan/reflection/beam-contributor:free`、
      `commandcode-plan/stealth/glyph-cluster:free`、`commandcode-plan/stealth/crux-alpha:free`、
      `commandcode-plan/subquadratic/subq-savant-1.4:free`。**不绑任何 agent / profile / fallback
      候选**。判据：① `commandcode` 端点下每个 `model_name` 必须在五元闭集内且以 `:free` 结尾，
      闭集外 / 非 `:free` ⇒ 红；② 端点凭据只能走 `credential_ref`（`extra_headers` 不含凭据）；
      ③ `test_free_model_only_policy.py:230-236` 的「所有端点 `base_url` 必须在 opencode 域」
      改签为「opencode 端点必须在 opencode 域 + `commandcode` 必须是 loopback 声明
      （`http://127.0.0.1:3425`）」并写理由（新增断言，不降强度）；④ 默认 `EndpointUrlPolicy`
      仍拒 localhost（本地跑代理用显式 `RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS=1` / `allowed_hosts`，
      判据钉住默认仍拒）；⑤ 目录/契约加载测试全绿。
    verify: >-
      反证：给 commandcode 加一个闭集外或非 `:free` 模型 ⇒ 模型判据红；把端点 base_url 改成非
      loopback ⇒ 端点判据红；在 `extra_headers` 写凭据 ⇒ 契约/判据红；默认策略放行 localhost
      ⇒ 判据红；凭据值出现在任何跟踪文件 ⇒ 凭据审计红。
    status: PASS
  - id: EC-03
    criterion: >-
      **成本读面 `unpriced_v1` 根因修实（W-2）**：GOAL-127 live 读数的成本腿
      （`evidence/GOAL-20261215-127-live-readings.json:5-51`，`pricing_version: unpriced_v1`、
      `pricing_frozen: true`、四维全 `MONETARY_UNAVAILABLE`）来自 API 测试夹具
      `tests/api/run_fixtures.py:302`（`make_run_ready_deps` 写死 `unpriced_table()`），不是产品
      组合根（`services/api/composition.py:256,434` 经 `_load_pricing()` 载入 `tier-20261201-v1`）。
      要求：① 夹具的 `pricing` 改为真实加载 `examples/config/pricing.yaml`（复用
      `adapters.contracts.pricing_loaders.load_pricing_table` / `services.api.assembly._load_pricing()`），
      且 `deps.pricing` 与编排依赖同源；② `tests/api/test_operations_api.py:125` 依赖夹具
      `unpriced_v1` 的 unpriced 用例改为**显式注入** `unpriced_table()` 保留其语义；③ 新增 live
      读数：经产品组合根 `assemble()` 起 run（`console_demo_research_v1.yaml`）断言
      `GET /runs/{id}/cost` 的 `pricing_version == tier-20261201-v1`、`pricing_frozen=true`、
      `pricing_degraded_reason=None`、model 维度 `ESTIMATED` 非 `MONETARY_UNAVAILABLE`。
    verify: >-
      反证：把夹具改回 `unpriced_table()` ⇒ 红；未定价模型仍 `MONETARY_UNAVAILABLE`（不报 0）；
      夹具改真实价表后既有 API 测试全绿（改签的用例逐条写理由）。
    status: PASS
  - id: EC-04
    criterion: >-
      **多窗口工作树门锁（W-4）**：新增 `tools/gate_lock.py`：跨进程文件锁（锁文件落
      `.cursor/runtime/`——已被 `.cursor/runtime/.gitignore` 的 `*` 忽略；内容含 pid + 获取时间），
      `acquire(name)` 成功返回持有对象 / 失败抛点名异常（带持有者 pid 与获取时间）；
      陈旧锁（pid 不活或超时）自动接管并点名；`release` 幂等。
      `tools/run_m0_with_witness.py` 与 `tools/run_record_witness.py`（非 `--verify-only` /
      `--skip-run` 的入口）获取锁（共享 `gate` 锁，二选一在 PLAN 写明）；持有期间第二窗口启动
      ⇒ 明确拒绝（退出非 0、点名持有者），不静默并发；锁在 `finally` 释放。
    verify: >-
      反证四臂：两进程同时抢锁只有一个赢家且输家点名持有者 pid；死 pid 陈旧锁可接管且点名；
      正常结束锁文件清理/可再取；`--verify-only` 不取锁（只读不阻塞）。
    status: PASS
  - id: EC-05
    criterion: >-
      **LLM 多级回退链（W-9）**：今天 `DeclaredFallbackStrategy.try_fallback`
      （`adapters/openhands/llm_fallback.py:100-138`）只 `plan_fallback` 选**一个**候选调**一次**；
      候选失败即 `LLMServiceUnavailableError`，不链式再试。要求：按声明候选**顺序**逐个尝试
      （每个候选至多一次），首个成功即返回；每个候选尝试产出一条 `FallbackAuditRecord`
      （from/to、失败原因、`session_switched=False`）；全部失败 ⇒ `LLMServiceUnavailableError`
      点名主模型 + 每个候选的失败摘要；`allow_session_switch` 仍恒 `False`。
    verify: >-
      反证：第一候选失败第二候选成功 ⇒ 成功且审计含两条；两候选都失败 ⇒ 点名两个候选且无第三
      请求；顺序反转 ⇒ 尝试顺序随声明；`session_switched=True` 判据仍抛错；无候选 ⇒ 点名不含候选。
    status: PASS
  - id: EC-06
    criterion: >-
      **检索熔断状态（W-1）**：`failover_provider_ids` 已落地（`RETRIEVAL_FALLBACK` /
      `RETRIEVAL_UNAVAILABLE`，`packages/application/run_orchestration/phase_capabilities.py:157-159,264-277`），
      但同一 run 内每次仍重试超时源、无熔断状态。要求：复用既有 `packages/domain/circuit_breaker.py`
      状态机，加**每 run 每 provider** 的熔断：连续失败达阈值（如 2）后该 provider 在本次 run 内
      进 `OPEN`，后续调用**零请求**直接跳过并记 `RETRIEVAL_OPEN_CIRCUIT` 标注（与
      `RETRIEVAL_FALLBACK` / `RETRIEVAL_UNAVAILABLE` 同层）；成功一次即重置；状态进
      `annotations` 可读。
    verify: >-
      反证：阈值失败后下一次调用 provider 的 mock 计数为 0 且点名 `RETRIEVAL_OPEN_CIRCUIT`；
      阈值前仍按既有 failover 逻辑；重置臂（成功一次后恢复调用）；不声明熔断 ⇒ 行为逐字不变。
    status: PASS
  - id: EC-07
    criterion: >-
      **异步队列并行消费（W-3）**：今天 `RunQueueDispatcher._execute_pass`
      （`services/api/run_queue.py:108-130`）每轮只 `claim_ready_run()` **一条**并同步派发
      （单守护线程串行）。要求：`RunQueueDispatcher` 支持 `workers`（缺省 ≥ 2，写清默认值）
      多线程并发认领/派发 READY run；`claim_ready_run()` 原子性不变（SQLite 条件更新 /
      Postgres `FOR UPDATE SKIP LOCKED` 保住不双跑）；两 READY 行能同时被两条不同线程推进到
      终态；`POST /runs/{id}/cancel` 对 READY 仍生效；单线程旧测试语义不变。
    verify: >-
      反证：两 READY 行同批被不同线程认领且 run_id 不同；同一行两次认领仍只一个赢家；
      取消的 READY 不被派发；`workers=1` 的旧语义逐字不变。
    status: PASS
  - id: EC-08
    criterion: >-
      **收口证据与残余（记录面）**：证据 JSON 落 `evidence/GOAL-20261217-128-live-readings.json`
      （零价刷新 `--check` 读数、Command Code 端点探测读数（模型列表 / 协议 / 不打印密钥）、
      成本 `tier-20261201-v1` 读数、门锁双臂、回退链、熔断、并行队列读数）；MAINLINE 阶梯 /
      进展 / 收口按既有规矩补；残余 `W-1…` 连续（在 GOAL 内本地编号）；收口验证器
      `tools/verify_goal128_closeout.py` + `tools/goal128_closeout_assertions.py` 登记
      `_VERIFIERS` 与 `IN_SCOPE`。
    verify: >-
      反证：读数缺项 / 阶梯未收本 GOAL ⇒ 收口验证器或阶梯判据红；残余断号 ⇒ 判据红；验证器
      自身断言集按 `test_closeout_verifiers_run_their_own_assertions.py` 可执行。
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
    - 放松策略约束（workspace.write.code 租约 + /code；code.execute 沙箱；AUTHORIZED_PAID_MODELS 不动；AUTHORED_ALLOWED_BY_DEFAULT 仍 False）
    - 把 COMMANDCODE_API_KEY 的值或任何凭据写进 examples/、tests/、docs/、提交或证据文件
    - 把 commandcode 端点绑定到任何 agent / model_profile / fallback 候选
    - 把默认 EndpointUrlPolicy 改成放行 localhost
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - commandcode 本地代理的实际路径/协议与假设不符且无法只读探测确认
  - 零价集合刷新后 allow_models 与判据的对齐需要改动 AUTHORIZED_PAID_MODELS
  - 成本夹具改真实价表导致既有 API 测试大面积改签
  - 门锁与其他工具的既有锁语义冲突
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261217-133-model-pool-and-concurrency-hardening.md
memory_entries:
  - .cursor/memory/entries/MEM-20261217-248-gate-lock-needs-atomic-publish.md
---

# GOAL-20261217-128 — 模型池刷新与 Command Code 本地代理、成本路径修实、多窗口门锁、多级回退、检索熔断、异步并行

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-127 把科研 / 代码 / 编排能力抬了一档并收口；本轮把序 95 遗留的
模型池与成本路径修实，并补四项并发/韧性硬化。

**建档依据（2026-12-17 实测，HEAD `fc9f805c`）**

### 模型池与 Command Code

| 事实 | 落点 |
| --- | --- |
| 夹具 37 条、`read_at` 2026-12-14；零价集合写死四元；退役表 `{hy4-flash-free, hungerg-free, beam-free}` | `tests/fixtures/free_models_catalog.json`、`tests/loaders/test_free_model_only_policy.py:60-63,71-83,121-132` |
| `allow_models` 与零价 ∪ 授权集合逐字相等 | `examples/config/llm_endpoints.yaml:38-44`、`test_free_model_only_policy.py:258-263` |
| Command Code 全树零命中（仅 GOAL-127 残余与 RECHECK 两行）；`.env`（gitignored）已有 `COMMANDCODE_API_KEY` 键 | `.cursor/plans/goals/GOAL-20261215-127-research-code-orchestration-leap.md:357` |
| 默认 `EndpointUrlPolicy` 拒 localhost（显式开关 `RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS=1`）；端点 schema 允许任意 `OPENAI_COMPATIBLE` / `ANTHROPIC` | `packages/application/model_relay/endpoint_policy.py:24-31,83-111`、`schemas/llm-endpoint.schema.json:23-28`、`services/api/settings.py:161` |
| 判据断言**所有**端点 `base_url` 必须在 opencode 域；`extra_headers` 不得带凭据 | `tests/loaders/test_free_model_only_policy.py:230-236,248-252` |

### 成本路径

| 事实 | 落点 |
| --- | --- |
| GOAL-127 live 成本读数落 `unpriced_v1`（`pricing_frozen: true`、四维 `MONETARY_UNAVAILABLE`） | `.cursor/plans/goals/evidence/GOAL-20261215-127-live-readings.json:5-51` |
| 根因：API 测试夹具 `make_run_ready_deps` 写死 `unpriced_table()`，不是产品组合根 | `tests/api/run_fixtures.py:302,318-319` |
| 产品两组合根经 `_load_pricing()` 载入 `examples/config/pricing.yaml`（`tier-20261201-v1`） | `services/api/assembly.py:39-57`、`services/api/composition.py:256,265-266,434`、`services/api/pg_composition.py:132,263,308-309` |
| `test_operations_api.py` 的 unpriced 用例依赖夹具 | `tests/api/test_operations_api.py:125` |

### 并发 / 回退 / 熔断 / 队列

| 事实 | 落点 |
| --- | --- |
| 无跨进程锁；两见证入口各写 `.in-progress` 与见证；`.cursor/runtime` 已 gitignored（`*`） | `tools/run_m0_with_witness.py:207`、`tools/run_record_witness.py:283-289`、`.cursor/runtime/.gitignore` |
| 回退只选一个候选调一次；候选失败即抛，不链式 | `adapters/openhands/llm_fallback.py:100-138`、`services/api/runtime_fallback.py:23-67` |
| 检索 failover 已落地（`RETRIEVAL_FALLBACK` / `RETRIEVAL_UNAVAILABLE`），同一 run 内仍每次重试超时源、无熔断 | `packages/application/run_orchestration/phase_capabilities.py:157-159,264-277`、`services/api/retrieval_wiring.py:111-216` |
| 队列每轮只认领一条并同步派发（单守护线程串行） | `services/api/run_queue.py:108-130`、`services/api/scheduler.py:30-120` |

**如实登记（不得读成已完成）**：

- **凭据只进 gitignored `.env`**：`COMMANDCODE_API_KEY` 的值不写进 `examples/`、
  `tests/`、`docs/`、任何提交或证据文件；证据里只写「键已在 `.env`，未回显」。
- **Command Code 本地代理只做目录面**：`commandcode` 端点与五个 `:free` 模型不绑任何
  agent / model_profile / fallback 候选。
- **默认 `EndpointUrlPolicy` 仍拒 localhost**：本地跑代理需显式开关，不改默认。
- **不放松策略约束**：`AUTHORIZED_PAID_MODELS` 不动；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`。
- **不新增域实体 / migration / `ResourceType` / 预算端口**。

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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal128` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：八条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 改验证栈的 `internal: true` / `enable_ip_masquerade: "false"` | 那是刻意的默认安全声明 |
| 3 | 改 `AUTHORIZED_PAID_MODELS` / `AUTHORED_ALLOWED_BY_DEFAULT` 或放松策略约束 | 安全姿态变更，需用户单独拍板 |
| 4 | 把默认 `EndpointUrlPolicy` 改成放行 localhost | 默认拒是刻意的安全姿态 |
| 5 | 把 commandcode 端点绑定到 agent / profile / fallback | 用户只要求目录面 |
| 6 | 新增域实体 / migration / `ResourceType` / 预算端口 | 用户长期约束 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `2d43d3f3`（建档；CI 台账同记） | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」（批次推送） | — | EC-01…08 全 PENDING | cycle 1 = WP-A 零价集合实查刷新（EC-01） |
| 1 | WP-A（EC-01） | `444d60fb` | `tools/refresh_free_model_catalog.py --check --read-at 2026-12-17` 字节一致；零价集合 3 元；`test_free_model_only_policy.py` 19 passed / 1 skipped；历史断言集三处按实查对齐 | 见「CI 台账」（批次推送） | `muse-ember-1.1-free` 下架逐一点名退役；`allow_models` 与判据硬编码集合同轮对齐；`AUTHORIZED_PAID_MODELS` 不动 | EC-02…08 PENDING | cycle 2 = WP-B Command Code 本地代理 endpoint |
| 2 | WP-B（EC-02） | `59817da6` | 只读探测 `GET /v1/models` 返回 200 / 82 条、五模型全在列；`TestTheCommandCodeLocalProxyEndpoint` 与端点域改签判据绿；`test_pricing_loaders.py` 全绿 | 见「CI 台账」（批次推送） | 端点域判据改签为「opencode 端点必须在 opencode 域 + `commandcode` 必须 loopback」并写理由（新增断言，不降强度）；凭据只走 `credential_ref`，值只在 gitignored `.env` | EC-03…08 PENDING | cycle 3 = WP-C 成本读面修实 |
| 3 | WP-C（EC-03） | `a1f04ee8` | `test_operations_api.py` 全绿（新增 `test_cost_endpoint_uses_the_shipped_tier_pricing`；unpriced 用例显式注入 `unpriced_table()`）；`assemble()` 读数 `tier-20261201-v1` + model 维度 `ESTIMATED` | 见「CI 台账」（批次推送） | 夹具改真实加载 `examples/config/pricing.yaml`（与产品两组合根同源）；未定价仍 `MONETARY_UNAVAILABLE` | EC-04…08 PENDING | cycle 4 = WP-D 多窗口门锁 |
| 4 | WP-D（EC-04） | `49cb84a0` | `tests/tooling/test_gate_lock.py` **9 passed**（一赢家 / 死 pid 接管 / 幂等释放 / 持有者点名 / 两入口共享锁目录 / `--verify-only` 不取锁 / 两入口被占 exit 3）；`test_tooling_scripts_meet_product_gates.py` 四门全绿 | 见「CI 台账」（批次推送） | 锁发布改临时文件 + `os.link` 原子发布（修掉 `O_CREAT` + `O_EXCL` 空文件窗口被读成陈旧锁的偶发双赢家）；两入口共享 `gate` 锁、`finally` 释放 | EC-05…08 PENDING | cycle 5 = WP-E LLM 多级回退链 |
| 5 | WP-E（EC-05） | `ca61c5cf` | `tests/adapters/openhands/test_llm_fallback.py` + `tests/e2e/test_declared_fallback_on_the_run_path.py` 全绿；同源 AST 判据：`call_fn(` 恰一次、单 for、无 while / break | 见「CI 台账」（批次推送） | 按声明候选顺序逐个尝试（每候选至多一次），每候选一条 `FallbackAuditRecord`，全败点名主模型与全部候选；`allow_session_switch` 仍恒 False | EC-06…08 PENDING | cycle 6 = WP-F 检索熔断 |
| 6 | WP-F（EC-06） | `c60d8e59` | `tests/application/run_orchestration/test_retrieval_circuit.py` **6 passed**（阈值后零请求 + `RETRIEVAL_OPEN_CIRCUIT` / 阈值前不变 / 成功重置 / 未声明不变 / 每 run 隔离 / 无 failover 点名） | 见「CI 台账」（批次推送） | 复用 `packages/domain/circuit_breaker.py`，按 `(run_id, provider_id)` 分键；出厂阈值 `RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD = 2` | EC-07…08 PENDING | cycle 7 = WP-G 异步队列并行消费 |
| 7 | WP-G（EC-07） | `8a5c7f46` | `tests/api/test_async_run_queue_parallel_workers.py` **6 passed** + `tests/api/test_async_run_queue_api.py` 全绿（两套件 18 passed，五次重复） | 见「CI 台账」（批次推送） | `RunQueueDispatcher(workers>=2)`（缺省 2）并发认领派发；认领原子性仍在 store；`workers=1` 旧语义逐字不变；`workers<1` 构造期点名拒 | EC-08 收口 | cycle 8 = WP-H 收口证据与残余 |
| 8 | WP-H / WP-I（EC-08） | `57e4f894`（收口记录与复检资产）、`f1d773ec`（收口后 lint/format 修复）、`89e02c9d`（台账补记，record-only）、`4592ad48`（收口后见证入口 sys.path 修复） | 证据 JSON 七组读数全绿；`verify_goal128_closeout.py` 判词见收口；两树 `sha256` 相同 | 见「CI 台账」（批次推送） | 残余 `W-1…W-11` 连续；MAINLINE 阶梯「检索」「迭代」两行收录本 GOAL + 进展行指向本复检；验证器与断言集登记 `_VERIFIERS` / `IN_SCOPE` | 无（八 EC 全 PASS） | 收口 |
| 9 | 后续维护（GOAL-129 收口） | `63b8bebf` | GOAL-129 的断言集注册判据 9 passed | 见「CI 台账」（随 GOAL-129 批次） | 本 GOAL 的旧断言集按后续语义更新（不回改本 GOAL 的任何判据结论） | 无 | 无 |

## 状态历史

- 2026-12-17：建档（序 96）。用户要求进入下一步计划；拍板：W-10 全做（零价刷新 + Command Code
  本地代理 endpoint，凭据只进 .env，五个 `:free` 模型闭集）、W-2 一并修、W-4 仓库内门锁、
  W-1 检索熔断 + W-3 异步队列并行消费两项都做。
- 2026-12-17：**收口（cycle 8）**。八条 EC 全 PASS；独立复检 `RECHECK-20261217-128` =
  `PASS_WITH_WARNINGS`（八 EC 逐条取证，`W-1…W-11` 为边界）。证据读数落
  `evidence/GOAL-20261217-128-live-readings.json`（零价实查 / 代理探测 / 成本 / 门锁 /
  回退 / 熔断 / 并行队列七组读数）。收口顺序按 README：记录定稿（含翻终态与复检）→
  全量 m0 + 见证 → 记录见证 → 批次 push → 轮询八 job → 台账回填。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-127 的 `W-1`，**本轮 EC-06**）检索腿依赖外部网络；本轮补每 run 熔断，
  不保证外部源可用。
- `W-2`（承接 GOAL-127 的 `W-2`，**本轮 EC-03**）成本金额量化到分；极小 run 至少记 1 分；
  不宣称与上游逐分一致。
- `W-3`（承接 GOAL-127 的 `W-3`，**本轮 EC-07**）异步入口并行消费提升吞吐，但仍不做多
  worker 分发 / 远程执行面扩容。
- `W-4`（承接 GOAL-127 的 `W-4`，**本轮 EC-04**）门锁覆盖两见证入口；其他工具/脚本的并发
  互斥仍靠纪律。
- `W-5`（承接 GOAL-127 的 `W-5`）评审回边把 review 判负接进 L2 后，`worst_case_phases`
  随 `max_iterations` 增长；当前旗舰 `worst_case_phases == 60`，距 `MAX_PROTOCOL_PHASES=64`
  只剩 4。
- `W-6`（承接 GOAL-127 的 `W-6`）按相工具面收紧若与既有出厂协议的多相声明不兼容，须逐条
  登记被改判据的理由。
- `W-7`（承接 GOAL-127 的 `W-7`）`data_artifact` 只接本 run 已落库制品；跨 run / 外部数据源
  不在射程。
- `W-8`（承接 GOAL-127 的 `W-8`）在途容器打断是协作式探针（轮询周期内生效）；宿主 GPU /
  远程 worker 执行面不在射程。
- `W-9`（承接 GOAL-127 的 `W-9`，**本轮 EC-05**）LLM 回退按声明候选顺序逐个尝试一次；
  会话中途不切模型（`allow_session_switch` 恒 False），切换仍须 Fork / New Session。
- `W-10`（承接 GOAL-127 的 `W-10`，**本轮 EC-01/EC-02**）零价集合刷新与 Command Code 本地
  代理端点落地；代理的可达性 / 稳定性由本机环境决定，不在仓库控制内。
- `W-11`（**本轮建档实测**，**本轮 EC-02**）本地代理是 localhost 地址：默认 `EndpointUrlPolicy`
  仍拒 localhost，运行期要显式开 `RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS=1`；这属于运维开关。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不把 Command Code 绑定到 agent / profile / fallback；不做代理的高可用 / 重试策略。
- `U-3` 不做远程 / HPC 执行面。
- `U-4` 不做 GPU worker 的镜像构建配方。
- `U-5` 不做成本告警 / 预算硬停的读面告警通道。
- `U-6` 不做提示词的内容级去重。

### 声称边界

- `R-1` 不宣称 Command Code 本地代理在任意机器可用：只保证目录/端点配置与判据成立。
- `R-2` 不宣称成本金额与上游逐分一致：只宣称读面不再落 `unpriced_v1`、未定价仍 `MONETARY_UNAVAILABLE`。
- `R-3` 不宣称多窗口互斥覆盖所有工具：只覆盖两见证入口。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `2d43d3f3` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | GOAL-128 建档 + 子 PLAN + MAINLINE 序 96 |
| `444d60fb` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-01：零价集合实查刷新（`muse-ember-1.1-free` 退役点名 + `allow_models` 对齐 + 历史断言集三处按实查对齐） |
| `59817da6` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-02：`commandcode` 本地代理端点 + 五个 `:free` 模型闭集 + 端点域判据改签 |
| `a1f04ee8` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-03：API 夹具改真实加载 `pricing.yaml` + unpriced 用例显式注入 + live 读数 |
| `49cb84a0` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-04：`tools/gate_lock.py` 跨进程门锁 + 两见证入口取锁 + 四臂判据 |
| `ca61c5cf` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-05：LLM 多级回退链（按声明顺序逐候选一次 + 每候选一条审计 + 全败点名） |
| `c60d8e59` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-06：每 run 每 provider 检索熔断（复用 domain 状态机 + `RETRIEVAL_OPEN_CIRCUIT`） |
| `8a5c7f46` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-07：异步队列 `RunQueueDispatcher(workers>=2)` 并行认领派发 |
| `57e4f894` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | EC-08：收口记录与复检资产（RECHECK / 阶梯 / 读数 / 验证器 / 断言集 / 工程记忆） |
| `f1d773ec` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | 收口后修复：API 夹具与成本用例过产品 lint/format 门（`_build_orchestration` 五参 + 导入序） |
| `4592ad48` | 见 CI 台账（批次 tip `e898c948`） | —（未推送） | 收口后修复：两见证入口在 `gate_lock` 导入前把 `tools/` 放进 `sys.path`（单文件 pytest 不再 `ModuleNotFoundError`） |
| `63b8bebf` | 见 CI 台账（随 GOAL-129 批次） | —（未推送） | 维护本 GOAL 的旧断言集以匹配后续语义（无产品改动） |

**批次推送与 CI 读数（如实登记）**：
- 收口批次 tip `e898c948`（`2d43d3f3`…`e898c948` 共 17 个提交，含收口记录 `57e4f894`、
  收口后修复 `f1d773ec` / `4592ad48`、两树判词归档 `8070cf3c` 与两枚见证重封）：
  M0 Quality Gates [https://github.com/Eswink/research-system-new/actions/runs/50041377508](https://github.com/Eswink/research-system-new/actions/runs/50041377508) **success**（八 job 全 success：
  `collector-quality` / `console-frontend` / `container-quality` / `eval-gate` /
  `observability-overhead-ubuntu-latest` / `observability-overhead-windows-latest` /
  `quality-ubuntu-latest` / `quality-windows-latest`）；
  Push on main [50041374769](https://github.com/Eswink/research-system-new/actions/runs/50041374769) **success**
  （`Analyze (actions)` / `Analyze (javascript-typescript)` / `Analyze (python)` 3/3 success）。
  两 run 的 `head_sha` = `e898c948bc883988b6c21adea6585a1c4cff67e3`、`run_attempt=1`、`status=completed`。
- `89e02c9d`（台账补记）/ `431e013b`（M0 见证）/ `9daf1b4e`（记录见证）/ `8070cf3c`（两树判词归档）/
  `e898c948`（记录见证重封，批次 tip）是 record-only，按 README 的自我指涉边界不单列台账行；
  `e898c948` 作为批次 tip 覆盖整批推送。回填本台账的后续 record-only 提交不列自己、不产生新内容面。
- 逐 job 由 GitHub REST `/actions/runs/<id>/jobs` 实查；判红/取消登记口径与 README 一致。
