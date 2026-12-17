---
id: GOAL-20261217-129
slug: loop-bounds-and-capability-leap
title: 回路界收紧与能力跃迁 —— W-5/W-6 结清、检索驱动下一轮、实验修复回路、执行面扩容、Command Code 接入
status: ACHIEVED
created_at: 2026-12-17
updated_at: 2026-12-18
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261217-129-loop-bounds-and-capability-leap.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 97（GOAL 号 129）。用户 2026-12-17 要求：先结清 W-5/W-6，然后让科研 Agent 更好，
    随后休息、把开发交给 Agent；拍板两项：① W-5 用「收紧公式 + 加实验修复回边」；
    ② 「更好」四项全选：检索→下一轮问题、实验修复回路、执行面扩容、接入 Command Code 模型。
    沿用全权限预授权；本地优先 · 批次推送：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序：先翻终态 + 复检定稿，再批次 push。
  prior_goal: GOAL-20261217-128
  design_doc: docs/architecture/NESTED_LOOPS.md
objective: >-
  结清 W-5（最坏相数无余量）与 W-6（按相工具面兼容登记），并让 Agent 更强：检索结果驱动
  下一轮问题、实验修复回路覆盖旗舰、执行面扩容、Command Code 模型接入回退池。
exit_criteria:
  - id: EC-01
    criterion: >-
      **W-5：最坏相数改用 goto 感知上界 + 精确 DP 交叉验证**。今天
      `worst_case_phases = 基线相数 × (1 + Σ max_iterations)`
      （`packages/application/protocol_compile/back_edges.py:114-129`）：旗舰 12 相、
      `review→plan k=1`（`direction_to_manuscript_v1.yaml:195-198`）、
      `report→manuscript k=3`（`:416-419`）⇒ 12 × 5 = 60，距
      `MAX_PROTOCOL_PHASES = 64`（`packages/domain/protocols.py:113`）只剩 4，而任何新回边
      （哪怕 k=1）都会加 12 ⇒ **新回边不可编译**（`tests/contracts/test_direction_to_manuscript_protocol.py:140`
      断言 60）。要求：① 公式改为
      `worst_case_phases = 基线 + Σ_e k_e × suffix_len(goto_e)`（suffix = goto 及其下游相数），
      旗舰 = 12 + 1×9 + 3×6 = **39**；② 同轮实现一个按 `(相下标, 各回边剩余额度)` 记忆化的
      **精确 DP** 作为交叉验证（两者必须相等；DP 的递推与终止性写进 docstring）；
      ③ 「每相重入次数按 entries 计、每个重入事件至多重跑一次后缀」的论证写进 docstring；
      ④ 同步旧的乘积公式注释：`back_edges.py:8`、`tests/contracts/test_protocol_back_edges.py:5`、
      `docs/architecture/NESTED_LOOPS.md:116`。
    verify: >-
      反证：构造「旧乘积公式拒绝、新界接受」的协议 ⇒ 必须编译通过；构造 DP 超 64 的协议 ⇒
      必须 `BACK_EDGE_PHASE_CEILING` 点名；单回边时新旧公式逐字相同（既有 6 / 64 边界用例
      `test_protocol_back_edges.py:89,98,131-135` 不动）；DP 与闭式在全部出厂协议上相等。
    status: PASS
  - id: EC-02
    criterion: >-
      **W-6：按相工具面的兼容登记机械化**。GOAL-127 EC-01 把会话工具面从「整份协议并集 −
      本相 run-chain」收紧为「本相自己声明的能力所属 provider − 本相 run-chain」，相应判据
      已改，理由写在三处测试 docstring（`tests/architecture/python/test_session_tool_bindings_exposure.py:14-17`、
      `test_goal126_flagship_session_tool_face.py:6-11`、
      `tests/application/preflight/test_preflight_session_tool_bindings.py:196-197`），但**没有
      机械登记**，也没有跨全部出厂协议的兼容性判据（W-6 原话：须逐条登记被改判据的理由）。
      要求：新增 `tests/architecture/python/test_per_phase_face_compatibility.py`：
      ① 遍历全部出厂协议，编译后对每个**会话相**断言
      `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定 provider 集`；
      ② 携带 `CHANGED_CRITERIA` 登记表（每条 = 判据文件 + 理由锚点 + 对应测试名），逐条断言
      文件存在、理由非空、测试名可在该文件找到；
      ③ 反证臂：注入一个「会话相声明了能力却未绑定」的合成协议 ⇒ 判红并点名相与 provider。
    verify: >-
      反证：删掉登记表一条 ⇒ 红；把某条理由改成空串 ⇒ 红；合成不兼容协议 ⇒ 红且点名；
      现有三处 docstring 理由必须作为登记来源逐条可对读。
    status: PASS
  - id: EC-03
    criterion: >-
      **检索→下一轮问题（阶梯「检索」下一级）**：旗舰 `question` 相无 inputs；跨 run 材料
      今天只能经读取器进提示词（先例：`prior_knowledge` 的 `with_prior_knowledge`
      `packages/application/run_orchestration/prior_knowledge.py:140-154`、`review_outcome`、
      `prior_conclusion_reader`）。要求：① 新增 `prior_retrieval` 读取器：在同一 program 的
      **下一轮** `question` 相，经 `RunStore.for_program` 读**上一轮**检索报告，给出**有界摘录**
      （条数与字符上限、截断标注、空集合带点名理由），注入会话提示词的一个新槽位；
      ② `research_question_proposal` 合约 purpose 增加「若给了上一轮检索材料，至少引用其中
      一条标识符」；
      ③ 两向按压判据：改上一轮检索制品 ⇒ 下一轮提示词变化；摘掉读取器 ⇒ 槽位缺席并点名
      （不是静默空）。
    verify: >-
      反证：他 program 的检索材料读不到（run 作用域）；无上一轮 ⇒ 空集合带理由而非报错；
      有材料但模型零引用 ⇒ 验收判负（若合约判据落地）或读数点名；截断可见。
    status: PASS
  - id: EC-04
    criterion: >-
      **实验修复回路（旗舰 shipped + authored 同路）**：`experiment_failed` 只在声明了实验
      合约时有生产者（`packages/application/run_orchestration/phase_failures.py:129`），
      且 `classify_rejection` 只在 `EXECUTION_FAILURE` 时映射
      （`back_edges_runtime.py:123-137`）；旗舰 `experiment` 相**无 `on_result`** ⇒ shipped
      脚本失败直接终态，计划没有改一版的机会（W-24 的承接）。要求：① 旗舰 `experiment` 相
      声明 `on_result: experiment_failed → plan, max_iterations: 1`（EC-01 新界下 48）；
      ② 确认 shipped 脚本执行失败（非零退出 / 超时 / 缺 `experiment_result.json`）确实产出
      `EXECUTION_FAILURE` 并命中 `experiment_failed`，判词带退出码与脱敏 stderr 尾；
      ③ 计划重入后必须换一版（`iteration_audit` 的 `script_change.changed == true` 或 plan
      digest 改变）。
    verify: >-
      反证：去掉 `on_result` ⇒ 首失败即终态；第二次失败超 k ⇒ 终态；`metrics` 校验失败仍走
      `gate_rejected` 而非 `experiment_failed`；重入后 plan digest 未变 ⇒ 判据红。
    status: PASS
  - id: EC-05
    criterion: >-
      **执行面扩容**：`RunQueueDispatcher._execute_pass`（`services/api/run_queue.py:108-130`）
      在 worker 线程里**同步**派发整条 run（`workers` 只决定并发数，线程被整条 run 占住；
      队列无深度读数、无排队期控制）。要求：① 认领仍在守护线程（原子 `claim_ready_run`），
      执行提交到**有界执行池**（`execution_slots` 可配，缺省 ≥ 2），派发线程不再被整条 run
      占住；② 排队期（已认领未开始）的 run 支持 `POST /pause` / `cancel` 生效：启动前重读
      canonical 状态，非 `READY`/`RUNNING` 则放弃启动并按事实落库；③ 读面暴露队列深度与在跑数。
    verify: >-
      反证：两条 READY 同时进入执行且 run_id 不同；同一条不双跑；认领后取消 ⇒ 不启动；
      `execution_slots=1` 逐字回到旧语义；读面数字与在跑线程数一致。
    status: PASS
  - id: EC-06
    criterion: >-
      **接入 Command Code 模型（fallback 池，不做主目标）**：五个 `:free` 模型已在目录
      （`examples/config/models.yaml:176-208`）、`commandcode` 端点已在，但**没有 profile /
      agent 引用它们**。要求：① `examples/config/model_profiles.yaml` 新增
      `commandcode_free`：primary `commandcode-plan/stealth/crux-alpha:free`，fallback 依次
      `commandcode-plan/recursive/flint-v1.1:free`、`commandcode-plan/reflection/beam-contributor:free`、
      `commandcode-plan/stealth/glyph-cluster:free`、`commandcode-plan/subquadratic/subq-savant-1.4:free`；
      ② 接到**非评审**的轻量 profile `research_fast.fallback`（追加，主目标不动）；
      ③ 理由写进配置注释：本地代理的工具调用 / 结构化输出未实测 ⇒ 只做回退、不承担研究
      关键角色；评审 profile 一律不引用（保持独立性）。
    verify: >-
      反证：该 profile 的目标出现了五个之外的模型 ⇒ 红；任何 `review_panel_role: REVIEWER`
      的角色链含 commandcode ⇒ 红；`AUTHORIZED_PAID_MODELS` 被改 ⇒ 红；代理可达时 smoke
      读数，不可达时点名 skip（不伪装通过）。
    status: PASS
  - id: EC-07
    criterion: >-
      **收口证据与残余**：证据 JSON 落 `evidence/GOAL-20261217-129-live-readings.json`
      （W-5 新旧界与 DP 相等、旗舰新界 48、W-6 兼容遍历、检索→下一轮两向按压、实验修复
      回边真跑、执行池读数、commandcode fallback 判据 + smoke）；MAINLINE 阶梯「检索 /
      实验 / 复检 / 迭代」按既有规矩收本 GOAL；残余 `W-1…` 连续（GOAL 内本地编号）；
      收口验证器 `tools/verify_goal129_closeout.py` + `tools/goal129_closeout_assertions.py`
      登记 `_VERIFIERS` 与 `IN_SCOPE`。
    verify: >-
      反证：读数缺项 / 阶梯未收本 GOAL ⇒ 收口验证器或阶梯判据红；残余断号 ⇒ 判据红；
      验证器自身断言集按 `tests/tooling/test_closeout_verifiers_run_their_own_assertions.py`
      可执行且本树零判负。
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
    - 把 commandcode 模型接进任何评审 profile（保持评审独立性）
    - 把默认 EndpointUrlPolicy 改成放行 localhost
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 把未做实跑取证的写成已完成；伪造或夸大验证证据
escalation_triggers:
  - goto 感知上界的证明需要改运行期 entries 语义
  - 执行池与既有 claim/CAS 语义冲突
  - 检索→下一轮需要新增域实体或迁移
  - commandcode 模型要进研究关键角色（本地代理能力未实测）
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261217-134-loop-bounds-and-capability-leap.md
memory_entries: []
---

# GOAL-20261217-129 — 回路界收紧与能力跃迁

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-128 把模型池、成本路径与并发加固收口；本轮先结清它留下的
W-5 / W-6 两条结构性残余，再把 Agent 的科研、修复、执行与模型池各抬一档。

**建档依据（2026-12-17 实测，HEAD `461b5671`）**

### W-5：最坏相数没有余量

| 事实 | 落点 |
| --- | --- |
| 旗舰 12 相，回边 `review→plan k=1`、`report→manuscript k=3` | `examples/protocols/direction_to_manuscript_v1.yaml:195-198,416-419` |
| 现公式 `基线 × (1 + Σ k)` ⇒ 12 × 5 = 60；上限 64 | `packages/application/protocol_compile/back_edges.py:114-129`、`packages/domain/protocols.py:113` |
| 任何新回边（哪怕 k=1）加 12 ⇒ 72 > 64 ⇒ 不可编译 | 同上 |
| 旧乘积公式仍写在三处注释 / 文档 | `back_edges.py:8`、`tests/contracts/test_protocol_back_edges.py:5`、`docs/architecture/NESTED_LOOPS.md:116` |

**新界**：每条回边重入至多重跑 `goto` 之后的后缀 ⇒
`12 + 1×9（plan 起）+ 3×6（manuscript 起）= 39`；EC-04 再加 `experiment_failed→plan k=1`
⇒ **48**。

### W-6：按相工具面的兼容登记

| 事实 | 落点 |
| --- | --- |
| 按相收紧后三条判据被改，理由已在 docstring | `test_session_tool_bindings_exposure.py:14-17`、`test_goal126_flagship_session_tool_face.py:6-11`、`test_preflight_session_tool_bindings.py:196-197` |
| 没有跨全部出厂协议的兼容遍历，也没有机械登记表 | W-6 原话（GOAL-20261217-128 残余） |

### 能力跃迁四面

| 面 | 事实 | 落点 |
| --- | --- | --- |
| 检索→下一轮 | `question` 相无 inputs；跨 run 只经读取器（先例 `prior_knowledge`） | `prior_knowledge.py:140-154`、`MAINLINE.md:39` |
| 实验修复回路 | 旗舰 `experiment` 相无 `on_result`；`experiment_failed` 仅在有实验合约时生产 | `phase_failures.py:129`、`back_edges_runtime.py:123-137` |
| 执行面扩容 | 认领后在 worker 线程同步跑完整条 run | `services/api/run_queue.py:108-130` |
| Command Code | 五个 `:free` 模型在目录但零 profile / agent 引用 | `examples/config/models.yaml:176-208` |

**如实登记（不得读成已完成）**：

- **凭据只进 gitignored `.env`**：`COMMANDCODE_API_KEY` 的值不写进任何树内文件；证据只写
  「键已在 `.env`，未回显」。
- **Command Code 只进回退池**：本地代理的工具调用 / 结构化输出未实测，不承担研究关键角色；
  评审 profile 一律不引用。
- **执行面扩容止于控制面执行池**：不做远程 / HPC 执行面。
- **不放松策略约束**：`AUTHORIZED_PAID_MODELS` 不动；`AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；
  默认 `EndpointUrlPolicy` 仍拒 localhost。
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
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal129` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：七条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 改 `MAX_PROTOCOL_PHASES` 上限来「解决」W-5 | 那是放松验证器；本轮改的是上界公式与证明 |
| 3 | 把 Command Code 模型当主目标或接进评审 profile | 本地代理能力未实测；评审独立性 |
| 4 | 改 `AUTHORIZED_PAID_MODELS` / `AUTHORED_ALLOWED_BY_DEFAULT` | 安全姿态变更，需用户单独拍板 |
| 5 | 新增域实体 / migration / `ResourceType` / 预算端口 | 用户长期约束 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `f04a711e` | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」（批次 tip `e32cf9b2`） | — | EC-01…07 全 PENDING | cycle 1 = WP-A 最坏相数上界（EC-01） |
| 1 | WP-A（EC-01） | `95a3669f` | contracts 723 passed；旗舰闭式 48 / 精确 DP 32；ruff/format/mypy 绿 | 见「CI 台账」（批次 tip `e32cf9b2`） | 后缀取执行序（运行期真实重跑面）；DP 与闭式在多回边协议上不相等 ⇒ 登记 `W-15` | EC-01 完成（一处如实偏差） | EC-02 |
| 2 | WP-B（EC-02） | `86c73df3` | 新判据 4 passed | 见「CI 台账」（批次 tip `e32cf9b2`） | 「面 ⊆ 显式绑定」在历史协议上不成立 ⇒ 取本相 provider 集并登记 `W-16` | EC-02 完成 | EC-03 |
| 3 | WP-C（EC-03） | `cf2d27fe`、`bfc7176b` | prior_retrieval 7 passed；提示词唯一性 23 passed | 见「CI 台账」（批次 tip `e32cf9b2`） | 接缝收进 `executor_wiring`（组合根规模门）；渲染器拆到 `prior_retrieval_prompt.py` | EC-03 完成 | EC-04 |
| 4 | WP-D（EC-04） | `fccb0c79` | back-edge/audit 67 passed | 见「CI 台账」（批次 tip `e32cf9b2`） | 旗舰实验回边使新界 39→48 | EC-04 完成 | EC-05 |
| 5 | WP-E（EC-05） | `701791c3` | run-queue 23 passed | 见「CI 台账」（批次 tip `e32cf9b2`） | 执行池 + 排队期重读 + 读面 `/run-queue` | EC-05 完成 | EC-06 |
| 6 | WP-F（EC-06） | `0b7989cb`、`12fbbdd4` | loaders 24 passed；代理 smoke 真跑 1 passed | 见「CI 台账」（批次 tip `e32cf9b2`） | 工具角色用 `research_fast_tools`（`validate_bundle` 要求全链满足硬能力） | EC-06 完成 | EC-07 |
| 7 | WP-G/H（EC-07） | `63b8bebf`、`9726f051`、`ac208708`、收口批次（见「CI 台账」） | `verify_goal129`、两树、两枚见证（见 RECHECK） | 见「CI 台账」（批次 tip `e32cf9b2`） | 旧断言集随新语义更新（三条） | 七 EC 全 PASS；残余 `W-1…W-16` | 收口 |

## 状态历史

- 2026-12-18：批次推送 `e32cf9b2`（与远端的两个 README 提交普通 merge，不改写历史）：M0 50154812425 八 job 全 success、Push 50154818204 3/3。**如实登记**：远端那两个 README 提交（Eswlnk，2026-12-17）不点名任何 GOAL ⇒ 本地提交链判据在合并后判红（CI 浅克隆下该判据 skip）；按 `fix_policy` 不得自行往 `_UNTAGGED_EXEMPT` 加条目，**豁免与否需用户拍板**。
- 2026-12-18：七条 EC 落地；收口复检 PASS_WITH_WARNINGS（`W-15` 闭式上界与精确 DP 差额、`W-16` 绑定口径）。
- 2026-12-17：建档（序 97）。用户要求先结清 W-5/W-6，再让 Agent 更好；拍板：
  W-5 = 收紧公式 + 加实验修复回边；四项能力（检索→下一轮、实验修复、执行面扩容、
  Command Code 接入）全做。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

（本轮按 `W-1…` 本地编号；括号里的「原编号」是承接上一轮的编号，便于对读旧记录。）

- `W-1`（原编号 GOAL-128 的 `W-1`）检索腿依赖外部网络；每 run 熔断已落地，不保证外部源可用。
- `W-2`（原编号 GOAL-128 的 `W-2`）成本金额量化到分；极小 run 至少记 1 分。
- `W-3`（原编号 GOAL-128 的 `W-3`，**本轮 EC-05**）执行池只扩容控制面并发：`POST /runs` 的
  同步路径仍保留，远程 / 多进程执行面不在射程。
- `W-4`（原编号 GOAL-128 的 `W-4`）门锁覆盖两见证入口；其他工具/脚本的并发互斥仍靠纪律。
- `W-5`（原编号 GOAL-128 的 `W-5`，**本轮 EC-01**）最坏相数是**上界**而非精确运行期计数：
  闭式按「每个重入事件完整重跑一次后缀」计，运行期在判负相截断当遍 ⇒ 精确 DP 更小
  （旗舰闭式 48 / 精确 32）。**需拍板**是否改以精确 DP 作为封顶值。
- `W-6`（原编号 GOAL-128 的 `W-6`，**本轮 EC-02**）「会话面 ⊆ 显式绑定表」在出厂历史协议上
  不成立（demo / probe 类协议的会话相依赖 provider id 本身即工具名）；本轮兼容判据取
  「会话面 ⊆ 本相 provider 集」，另立「绑定不得越面」的反证。若要逐条绑定，须先补那些协议。
- `W-7`（原编号 GOAL-128 的 `W-7`）`data_artifact` 只接本 run 已落库制品；跨 run / 外部
  数据源不在射程。
- `W-8`（原编号 GOAL-128 的 `W-8`）在途容器打断是协作式探针（轮询周期内生效）。
- `W-9`（原编号 GOAL-128 的 `W-9`）LLM 回退按声明候选逐个一次；会话中途不切模型。
- `W-10`（原编号 GOAL-128 的 `W-10`，**本轮 EC-06**）Command Code 本地代理的可达性 / 稳定性
  由本机环境决定：本轮端口可达、smoke 真跑通过，但不保证他机可用；模型能力仍未实测
  ⇒ 只进回退池。
- `W-11`（原编号 GOAL-128 的 `W-11`）本地代理是 localhost：默认 `EndpointUrlPolicy` 仍拒
  localhost，运行期需显式开关。
- `W-12`（**本轮建档实测**，**本轮 EC-05**）排队期控制只保证「启动前重读 canonical」：
  认领与真正开始之间的极短窗口仍可能已启动（它不是分布式锁）。
- `W-13`（**本轮建档实测**，**本轮 EC-06**）Command Code 五个模型只声明 CHAT；
  工具调用 / 结构化输出未实测，因此不作主目标。
- `W-14`（**本轮建档实测**，**本轮 EC-03**）`prior_retrieval` 只在同一 program 内、
  且只读上一轮检索报告；跨 program / 更早轮次不在射程。
- `W-15`（**本轮实测**）GOAL 原文要求「闭式与精确 DP 相等」，实测不成立
  （旗舰闭式 48 / 精确 32）；闭式保留为封顶值（可证上界），精确读数进判据与证据。
- `W-16`（**本轮实测**）按相工具面兼容判据的「绑定」口径见 `W-6`：取 provider 集，
  不取显式绑定表。

### 未覆盖范围

- `U-1` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-2` 不做远程 / HPC 执行面。
- `U-3` 不做 GPU worker 的镜像构建配方。
- `U-4` 不做成本告警 / 预算硬停的读面告警通道。
- `U-5` 不做提示词的内容级去重。
- `U-6` 不把 Command Code 模型接进评审 profile 或主目标。

### 声称边界

- `R-1` 不宣称最坏相数上界是精确运行期计数：它是可证明的上界；精确 DP 给出的更小读数
  与差额逐条登记（`W-15`），不宣称两者相等。
- `R-2` 不宣称 Command Code 模型在任意机器可用：只保证回退池声明与判据成立。
- `R-3` 不宣称执行面扩容覆盖远程 worker：只覆盖控制面执行池。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

批次读数（2026-12-18 推送，tip `e32cf9b2`）：M0 [50154812425](https://github.com/Eswink/research-system-new/actions/runs/50154812425) = **八 job 全 success**（`run_attempt=1`）；Push [50154818204](https://github.com/Eswink/research-system-new/actions/runs/50154818204) = **3/3 success**。

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `f04a711e` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | GOAL-129 建档 + 子 PLAN + MAINLINE 序 97 |
| `95a3669f` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-01 goto 感知上界 + 精确 DP |
| `86c73df3` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-02 按相工具面兼容登记 |
| `cf2d27fe` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-03 上一轮检索进下一轮立题 |
| `fccb0c79` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-04 旗舰实验修复回边 |
| `701791c3` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-05 执行池与队列读面 |
| `0b7989cb` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-06 Command Code 回退池 |
| `63b8bebf` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | 旧断言集维护（goal121 / goal128） |
| `bfc7176b` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | 组合根接缝与提示词模块拆分 |
| `12fbbdd4` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | 路由白名单与计数同步 |
| `9726f051` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | EC-07 收口验证器与断言集、接缝收尾 |
| `ac208708` | 50154812425（covered_by: `e32cf9b2`） | 八 job 全 success | 收口轮记录面判据对齐（路由 / 接缝 / 阶梯 / 规模） |
