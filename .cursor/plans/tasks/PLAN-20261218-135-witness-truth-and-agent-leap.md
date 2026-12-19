---
id: PLAN-20261218-135
slug: witness-truth-and-agent-leap
title: GOAL-130 子计划 —— 修红见证与 W-15、验收强制引用上一轮检索、判词改写下一轮、Command Code 实测升格、跨 run data_artifact
status: IN_PROGRESS
created_at: 2026-12-18
updated_at: 2026-12-18
parent_goal: GOAL-20261218-130
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: null
memory_entries: []
---

# PLAN-20261218-135

## 背景与靶子

序 98。用户要求：先修复上轮发现的问题，再让科研系统更好；拍板：W-15 改用精确 DP 封顶；
四项能力全做：验收强制引用上一轮检索、判词改写下一轮计划/立题、Command Code 能力实测升格、
跨 run data_artifact。

**建档实测（file:line，HEAD `99f7eb73`）**

| 事实 | 落点 |
| --- | --- |
| `RECORD-WITNESS.json` `green:false`、`pytest-tests-tooling` exit 1、`ran_at_head e32cf9b2` | `.cursor/plans/goals/evidence/RECORD-WITNESS.json` |
| 最后一条 record-only 提交 `99f7eb73` 手改见证指纹与 head；`f7b763a7` 封见证时已红 | `git show 99f7eb73`、`f7b763a7` |
| 红因：README-only 远端提交 `79c0ae32`、`26129fec` 不在 `_UNTAGGED_EXEMPT` | `tests/tooling/test_goal_commit_chain_reaches_the_ledger.py:121-166,179,208`、`goal_commit_chain.py:185-215` |
| 无门要求见证绿；`standard_verdicts` 不查 `green` | `tests/tooling/test_record_witness_matches_the_tree.py:12,244-253`、`tools/closeout_recheck_assertions.py:344-361` |
| W-15：旗舰闭式 48 / 精确 DP 32 | `packages/application/protocol_compile/back_edges.py` |
| `research_question_proposal` 只有 `ARTIFACT_EXISTS` | `examples/contracts/task_contracts.yaml:1098-1125` |
| `review_outcome` 进提示词，「真的改了」无判据 | `packages/application/run_orchestration/review_outcome.py:304-317` |
| 五个 Command Code 模型只声明 `CHAT` | `examples/config/models.yaml:176-208` |
| 跨 run `data_artifact` 不在射程（W-7） | GOAL-129 残余 `W-7` |

## 交付面（checkbox）

- [ ] EC-01 修红见证（真绿，不手改）
- [ ] EC-02 见证绿成为收口硬门
- [ ] EC-03 W-15 精确 DP 作封顶
- [ ] EC-04 验收强制引用上一轮检索（`PRIOR_RETRIEVAL_CITED`）
- [ ] EC-05 判词改写下一轮（`PRIOR_REVIEW_ADDRESSED`）
- [ ] EC-06 Command Code 能力实测升格
- [ ] EC-07 跨 run `data_artifact`
- [ ] EC-08 收口证据与残余

## 实施清单

### WP-A 修红见证（EC-01）

1. `tests/tooling/test_goal_commit_chain_reaches_the_ledger.py` 的 `_UNTAGGED_EXEMPT` 登记
   `79c0ae32`、`26129fec` 两条（按 `1cfb74aa` 先例，理由写明：已推远端 / 不可重写 / README-only /
   不属任何 GOAL）。
2. 重跑 `tools/run_record_witness.py` 得到真 `green: true`、`PASS: record-witness; 5 checks`；
   **不手改** `RECORD-WITNESS.json`。
3. 防手改判据：见证 `terminal_line` 为 PASS 时 `green` 必为 true，且 `fingerprint_after.head`
   与该见证覆盖时的 HEAD 自洽。
4. 反证：删豁免 ⇒ 两用例红；手改 `green` ⇒ 判据红。

### WP-B 见证绿硬门（EC-02）

1. `tools/closeout_recheck_assertions.py` 的 `standard_verdicts` 增 `record-witness-is-green` 与
   `m0-witness-is-green` 两条判词。
2. 加判据断言两判词在 `standard_verdicts` 里（防被删）。
3. 重跑既有各 GOAL 验证器，确保新判词出现后仍全过（旧见证红者按事实修绿或登记）。

### WP-C 精确 DP 封顶（EC-03）

1. `back_edges.py`：封顶值改为按 `(相下标, 各回边剩余额度)` 记忆化 DP；闭式上界降为旁证读数。
2. docstring 写递推与终止性。同步旗舰断言、`test_protocol_back_edges.py` 6/64 边界、
   `NESTED_LOOPS.md`、旧乘积公式注释。
3. 反证：DP 超 64 被点名；闭式 ≤64 但 DP >64 仍拒；单回边新旧相同。

### WP-D 验收强制引用上一轮检索（EC-04）

1. 新验收判据 `PRIOR_RETRIEVAL_CITED`（新 `AcceptanceCriterionType` + schema + 求值器，或等效
   可判结构；选型写理由）。
2. 有 `prior_retrieval` 条目时 `research_question` 正文必须含至少一条标识符；无上一轮 ⇒ 不适用
   带理由。
3. `research_question_proposal` 合约声明它。
4. 反证：有材料零引用判负；无上一轮通过带理由；改上游标识符判负变化。

### WP-E 判词改写下一轮（EC-05）

1. 新验收判据 `PRIOR_REVIEW_ADDRESSED`（锚点取一：评审点编号 / `verdict_id` / 判词正文实词，
   docstring 写明口径）。
2. 有可归因上一轮判词时立题必须引用至少一条锚点；无判词 ⇒ 不适用带理由。
3. 反证：有判词零回应判负；摘 `review_outcome` ⇒ 不适用带理由；改判词输入变化。

### WP-F Command Code 能力实测（EC-06）

1. 只读 probe 五个 `:free` 模型（`GET /v1/models` 在列 + 最小 chat completion 看 `tool_calls`
   与 `response_format: json_schema`），结果落 JSON，不打印凭据。
2. 按实测补 `models.yaml` 能力声明；未通过保持 `CHAT` 并登记。
3. 只有通过工具调用的模型才允许进 `research_fast_tools` 类候选；评审 profile 不引用；
   `AUTHORIZED_PAID_MODELS` 不动。
4. 反证：代理不可达点名 skip；声明与实测不符判据红；评审引用判据红。

### WP-G 跨 run data_artifact（EC-07）

1. `data_artifact` 允许引用同 program 上一轮 run 已落库制品（`prior_run_id:artifact_id` 或同类
   读取器解析）。
2. 执行前 digest 校验 + 跨 run 归属点名；进 `ExperimentRunSpec.input_digest`。
3. 反证：他 program / 未知 / 坏 digest 点名拒；无声明零回归。

### WP-H 收口证据与残余（EC-08）

1. `evidence/GOAL-20261218-130-live-readings.json` 六组读数。
2. MAINLINE 阶梯收本 GOAL；残余 `W-1…` 连续。
3. `tools/verify_goal130_closeout.py` + `tools/goal130_closeout_assertions.py` 登记
   `_VERIFIERS` 与 `IN_SCOPE`。

### WP-I 登记与全量门

`_VERIFIERS` / `IN_SCOPE` 登记、全量 m0 + 记录见证（真绿）、两树复检、批次推送与回填。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/contracts tests/architecture/python tests/tooling -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 定向
uv run --frozen --no-sync python -B -m pytest tests/application tests/api tests/loaders -q <相关选择>

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal130_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal130_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 只读复核（红见证 / W-15 / 四项能力面） | 已定界 |
| EV-01 | EC-01 | test | 豁免登记 + 重跑见证真绿 + 防手改判据 | PENDING |
| EV-02 | EC-02 | test | 两条见证绿判词 + 判据 + 既有 GOAL 重跑 | PENDING |
| EV-03 | EC-03 | test | DP 32 + 两臂反证 + 断言/文档同步 | PENDING |
| EV-04 | EC-04 | test | `PRIOR_RETRIEVAL_CITED` 两向按压 | PENDING |
| EV-05 | EC-05 | test | `PRIOR_REVIEW_ADDRESSED` 两向按压 | PENDING |
| EV-06 | EC-06 | probe | 五模型 probe 结果 + 能力声明与判据 | PENDING |
| EV-07 | EC-07 | test | 跨 run data 拒他 program / 坏 digest | PENDING |
| EV-08 | EC-08 | test | 读数 JSON + 验证器 | PENDING |

## 验收条件

- 八条 EC 全 PASS（每条有反证臂）；
- 两枚见证真绿且覆盖当前树（不手改）；新判词在 `standard_verdicts` 里；
- 凭据只进 `.env`；评审 profile 不引用 commandcode；`AUTHORIZED_PAID_MODELS` 不动；
- 不新增域实体 / migration / ResourceType / 预算端口；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-18：建档。单轮 8 EC；两项拍板（W-15 精确 DP 封顶；四项能力全做）。

## 影响报告

- **Domain/API/schema**：`AcceptanceCriterionType` 可能新增两项（`PRIOR_RETRIEVAL_CITED` /
  `PRIOR_REVIEW_ADDRESSED`，配套 schema）；`worst_case_phases` 值 48→32 会改 `CompiledRunPlan`
  digest（新 run 的冻结语义）。
- **安全/凭据**：commandcode 能力实测只读 probe；凭据值只在 gitignored `.env`；默认拒 localhost 不变。
- **兼容性/迁移**：见证绿门新增两条判词，既有 GOAL 验证器重跑须全过；旗舰 `worst_case_phases` 断言
  60→48→32；新验收判据对未声明的合约零影响。
- **上游版本影响**：无新依赖。
- **如实登记**：不做全量打包验证；`_UNTAGGED_EXEMPT` 仅一次性登记两条 README 提交；跨 run data
  只到同 program 上一轮。
