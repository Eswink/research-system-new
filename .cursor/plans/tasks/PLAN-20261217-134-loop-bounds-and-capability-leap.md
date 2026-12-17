---
id: PLAN-20261217-134
slug: loop-bounds-and-capability-leap
title: GOAL-129 子计划 —— 最坏相数上界、按相工具面兼容登记、检索驱动下一轮、实验修复回路、执行面扩容、Command Code 接入
status: IN_PROGRESS
created_at: 2026-12-17
updated_at: 2026-12-17
parent_goal: GOAL-20261217-129
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: null
memory_entries: []
---

# PLAN-20261217-134

## 背景与靶子

序 97。用户 2026-12-17 要求：先结清 W-5/W-6，然后让科研 Agent 更好，随后休息、把开发交给
Agent；拍板：W-5 = 收紧公式 + 加实验修复回边；四项能力（检索→下一轮、实验修复、执行面扩容、
Command Code 接入）全做。

**建档实测（file:line，HEAD `461b5671`）**

| 事实 | 落点 |
| --- | --- |
| 旗舰 12 相；回边 `review→plan k=1`、`report→manuscript k=3`；现界 60 / 64 | `examples/protocols/direction_to_manuscript_v1.yaml:195-198,416-419`、`back_edges.py:114-129`、`packages/domain/protocols.py:113` |
| 旧乘积公式仍写在注释 / 测试 / 文档 | `back_edges.py:8`、`tests/contracts/test_protocol_back_edges.py:5`、`docs/architecture/NESTED_LOOPS.md:116` |
| 按相收紧的理由已在三处 docstring，无机械登记 | `test_session_tool_bindings_exposure.py:14-17`、`test_goal126_flagship_session_tool_face.py:6-11`、`test_preflight_session_tool_bindings.py:196-197` |
| 跨 run 材料只经读取器（先例） | `prior_knowledge.py:140-154`、`review_outcome.py`、`prior_conclusion` |
| `experiment_failed` 仅在有实验合约时生产；旗舰 experiment 无 `on_result` | `phase_failures.py:129`、`back_edges_runtime.py:123-137` |
| 认领后在 worker 线程同步跑完整条 run | `services/api/run_queue.py:108-130` |
| 五个 `:free` 模型在目录但零 profile / agent 引用 | `examples/config/models.yaml:176-208`、`examples/config/model_profiles.yaml` |

## 交付面（checkbox）

- [ ] EC-01 W-5 最坏相数 goto 感知上界 + DP 交叉验证
- [ ] EC-02 W-6 按相工具面兼容登记机械化
- [ ] EC-03 检索→下一轮问题（prior_retrieval 读取器 + 合约 + 两向按压）
- [ ] EC-04 实验修复回路（旗舰 experiment 回边 + shipped 失败归因 + 换一版判据）
- [ ] EC-05 执行面扩容（有界执行池 + 排队期控制 + 读面）
- [ ] EC-06 接入 Command Code 模型（fallback 池 + 判据 + smoke）
- [ ] EC-07 收口证据与残余

## 实施清单

### WP-A 最坏相数上界（EC-01）

1. `packages/application/protocol_compile/back_edges.py`：
   `worst_case_phases = 基线 + Σ_e k_e × suffix_len(goto_e)`（suffix = goto 及其下游相数，按 DAG 传递闭包算）。
2. 同文件加 `exact_worst_case_phases`：按 `(相下标, 各回边剩余额度)` 记忆化 DP：
   `F(i, b) = 1 + max(F(i+1, b), max_e F(goto_e, b - e))`，`F(n, b) = 0`；终止性由「每次重入消耗一份额度」保证。
3. 判据断言闭式 == DP（全部出厂协议 + 边界合成协议）。
4. 同步 `back_edges.py:8` 注释、`tests/contracts/test_protocol_back_edges.py:5`、`docs/architecture/NESTED_LOOPS.md:116`；
   旗舰期望 `tests/contracts/test_direction_to_manuscript_protocol.py:140` 60 → 39（EC-04 加回边后 → 48）。
5. 反证：旧乘积公式拒绝、新界接受的协议可编译；DP 超 64 被 `BACK_EDGE_PHASE_CEILING` 点名；单回边新旧相同。

### WP-B 按相工具面兼容登记（EC-02）

1. 新增 `tests/architecture/python/test_per_phase_face_compatibility.py`：
   - 遍历全部出厂协议：每个会话相 `set(session_tool_face(plan, phase.id)) ⊆ 该相绑定 provider 集`；
   - `CHANGED_CRITERIA` 登记表：每条 `(判据文件, 理由锚点, 测试名)`，逐条断言文件存在、理由非空、测试名可在文件里找到；
   - 反证臂：合成「会话相声明能力但未绑定」的协议 ⇒ 红并点名。
2. 三处既有 docstring 理由保留，作为登记来源。

### WP-C 检索→下一轮问题（EC-03）

1. 新增 `packages/application/run_orchestration/prior_retrieval.py`（仿 `prior_knowledge`）：
   - 输入：`RunStore.for_program`、`ArtifactStore`、`EvidenceLedger`、当前 run id；
   - 找上一轮 run 的 `retrieval_report` 制品，给有界摘录（条数 / 字符上限、截断标注）；
   - 空集合带点名理由（无上一轮 / 上一轮无检索 / 读不到）。
2. `SessionSpecContext` 与 `_SPEC_HELPERS` 接一个新槽位；`session_prompts` / `retrieval_prompt` 渲染新段（只挂 `question` 相或按声明）。
3. `research_question_proposal` 合约 purpose 增加「若给了上一轮检索材料，至少引用其中一条标识符」。
4. 两向按压：改上一轮检索制品 ⇒ 下一轮提示词变化；摘掉读取器 ⇒ 槽位缺席并点名。
5. 反证：他 program 的检索材料读不到；无上一轮 ⇒ 理由非空。

### WP-D 实验修复回路（EC-04）

1. 旗舰 `experiment` 相声明 `on_result: [{when: experiment_failed, goto: plan, max_iterations: 1}]`。
2. 确认 shipped 执行失败归 `EXECUTION_FAILURE` 且判词带退出码 + 脱敏 stderr 尾（既有 `experiment_task` 路径）；若类别不对，修分类而不改回边闭集。
3. 判据：去掉 `on_result` ⇒ 首失败终态；metrics 校验失败走 `gate_rejected`；重入后 plan digest / `script_change.changed` 必须变化。
4. 反证臂与真跑读数落证据。

### WP-E 执行面扩容（EC-05）

1. `RunQueueDispatcher`：认领仍在守护线程；派发提交到有界 `ThreadPoolExecutor(execution_slots)`（缺省 ≥2），派发线程不阻塞。
2. 启动前重读 canonical：已取消 / 已暂停 ⇒ 不启动，按事实落库（不覆盖别人的状态）。
3. 读面：队列深度（READY 行数）与在跑数。
4. 反证：两条 READY 同时执行且 run_id 不同；不双跑；认领后取消 ⇒ 不启动；`execution_slots=1` 旧语义。

### WP-F Command Code 接入（EC-06）

1. `examples/config/model_profiles.yaml` 新增 `commandcode_free`：primary
   `commandcode-plan/stealth/crux-alpha:free`，fallback 四个（flint、beam、glyph、subq）。
2. `research_fast.fallback` 追加 `commandcode_free` 的目标（主目标不动）。
3. 注释写理由：本地代理能力未实测 ⇒ 只回退；评审 profile 不引用。
4. 判据：profile 目标 ⊆ 五个 `:free`；REVIEWER 链不含 commandcode；`AUTHORIZED_PAID_MODELS` 不动；
   代理可达时 smoke 读数，不可达点名 skip。

### WP-G 收口证据与残余（EC-07）

1. `evidence/GOAL-20261217-129-live-readings.json` 七组读数。
2. MAINLINE 阶梯「检索 / 实验 / 复检 / 迭代」收本 GOAL。
3. `tools/verify_goal129_closeout.py` + `tools/goal129_closeout_assertions.py`；登记 `_VERIFIERS` 与 `IN_SCOPE`。

### WP-H 登记与全量门

`_VERIFIERS` / `IN_SCOPE` 登记、全量 m0 + 记录见证、两树复检、批次推送与回填。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/contracts tests/architecture/python tests/tooling -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向
uv run --frozen --no-sync python -B -m pytest tests/application tests/api -q <相关选择>

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal129_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal129_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 只读探查（W-5 上界 / W-6 兼容 / 能力面） | 已定界 |
| EV-01 | EC-01 | test | 闭式 == DP；旗舰 39（加回边 48） | PENDING |
| EV-02 | EC-02 | test | 兼容遍历 + 登记表 + 合成反证 | PENDING |
| EV-03 | EC-03 | test | 两向按压 + run 作用域 | PENDING |
| EV-04 | EC-04 | run | 实验失败回边 + 换一版 | PENDING |
| EV-05 | EC-05 | test | 执行池 / 不双跑 / 取消 / slots=1 | PENDING |
| EV-06 | EC-06 | test | profile 闭集 / 评审链不含 / smoke | PENDING |
| EV-07 | EC-07 | test | 读数 JSON + 验证器 | PENDING |

## 验收条件

- 七条 EC 全 PASS（每条有反证臂）；
- 凭据只进 `.env`；评审 profile 不引用 commandcode；`AUTHORIZED_PAID_MODELS` 不动；
- 不新增域实体 / migration / ResourceType / 预算端口；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-17：建档。单轮 7 EC；两项拍板（W-5 收紧公式 + 实验回边；四项能力全做）。

## 影响报告

- **Domain/API/schema**：无新增域实体与 migration；`worst_case_phases` 值变化会改 `CompiledRunPlan` digest（新 run 的冻结语义），旧 run 的冻结正文仍按旧值恢复。
- **安全/凭据**：commandcode 只进非评审回退池；凭据值只在 gitignored `.env`；默认拒 localhost 不变。
- **兼容性/迁移**：`worst_case_phases` 期望值（旗舰 60→39/48）与三处旧公式注释同步；既有协议兼容遍历。
- **上游版本影响**：无新依赖。
- **如实登记**：不做全量打包验证；执行面扩容不覆盖远程 worker；Command Code 能力未实测。
