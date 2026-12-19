---
id: RECHECK-20261218-130
slug: witness-truth-and-agent-leap
title: GOAL-20261218-130 收口复检 —— 见证如实与 Agent 再跃迁
plan_id: PLAN-20261218-135
parent_goal: GOAL-20261218-130
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-19
updated_at: 2026-12-19
verifier: tools/verify_goal130_closeout.py
assertions: tools/goal130_closeout_assertions.py
verify_paths:
  - tools/verify_goal130_closeout.py
  - tools/goal130_closeout_assertions.py
---

# RECHECK-20261218-130

## 结论

八条 EC 均以**机械判据 + 反证臂**取证（判据文件在树、逐条可跑）。本轮在诚实的当前树上
执行定向套件、静态三门与收口验证器，结论为 `PASS_WITH_WARNINGS`。警告项不是未完成的 EC，
而是**如实登记的边界**：

- Command Code 本地代理在本机**不可达**（端口 3425 连接被拒），五个 `:free` 模型的只读 probe
  **点名 skip**、证据照记 `reachable:false`；能力声明据此保持只声明 `CHAT`，不凭声称升格；
- 既有 `goal124` 的 `untagged-exempt-stays-bounded` 基准随 `_UNTAGGED_EXEMPT` 一次性新增两条
  从 6 调整为 8（口径仍是「恰好等于基准」，有界不变）；
- `GOAL-129` 遗留的 `W-15` 在本轮以精确忆化 DP 作封顶值闭合（旗舰 32，闭式 48 降为旁证）。

## 检查结果

| EC | 结论 | 判据（树内） |
| --- | --- | --- |
| EC-01 修红见证 | PASS | `tests/tooling/test_goal_commit_chain_reaches_the_ledger.py`（两条 README 提交按先例登记，9 passed）、`tests/tooling/test_witness_fingerprints_match_their_head_tree.py`（防手改判据 + 反证臂）、`tools/run_record_witness.py` 重跑真绿 `PASS: record-witness; 5 checks` |
| EC-02 见证绿硬门 | PASS | `tools/closeout_recheck_assertions.py` 的 `standard_verdicts` 新增 `record-witness-is-green` / `m0-witness-is-green`；`tests/tooling/test_closeout_assertions_are_in_tree.py` 钉住两条判词 + `green:false` 反证；既有 `verify_goal120…129` 重跑 0 FAIL |
| EC-03 W-15 精确 DP 封顶 | PASS | `packages/application/protocol_compile/back_edges.py`（`worst_case_phases` 取精确记忆化 DP 32，`upper_bound` 48 为旁证）、`tests/contracts/test_protocol_back_edges.py`（65 passed：单回边 6/64 不变、闭式>64 而 DP≤64 仍接受、DP 超 64 点名） |
| EC-04 PRIOR_RETRIEVAL_CITED | PASS | `packages/domain/acceptance.py` 新判据求值器、`packages/domain/enums.py`、`schemas/task-contract.schema.json`、`examples/contracts/task_contracts.yaml`（`research_question_proposal` 声明）、`tests/application/run_orchestration/test_prior_round_criteria.py`（两向按压 + 不适用带理由） |
| EC-05 PRIOR_REVIEW_ADDRESSED | PASS | 同上；`packages/application/run_orchestration/prior_round_anchors.py`（锚点取一：verdict/speaker 实词、advisory、targets、prior_run_id）、两向按压在树 |
| EC-06 Command Code 能力实测 | PASS | `tools/probe_commandcode_capabilities.py`（只读 probe，不回显凭据）、`.cursor/plans/goals/evidence/GOAL-20261218-130-commandcode-probe.json`（`reachable:false`，五模型 `skipped`）、`tests/loaders/test_commandcode_capability_probe.py`（声明 == 实测；不可达只声明 CHAT；评审不引用；`AUTHORIZED_PAID_MODELS` 不动） |
| EC-07 跨 run data_artifact | PASS | `packages/application/experiments/design_data.py`（`prior_run_id:artifact_id` 跨 run 解析 + digest 校验 + program 归属）、`tests/application/test_experiment_data_artifact_cross_run.py`（同 program 解析 / 他 program 点名拒 / 坏 digest 点名拒 / 无声明零回归） |
| EC-08 收口证据与残余 | PASS | `.cursor/plans/goals/evidence/GOAL-20261218-130-live-readings.json`（八组读数）、`tools/verify_goal130_closeout.py`、`tools/goal130_closeout_assertions.py`、MAINLINE 阶梯四域收录本 GOAL、残余 `W-1…W-16` 连续 |

## 逐条证据

| EC | 取真读数 | 反证臂 |
| --- | --- | --- |
| EC-01 | 红见证修复前后：`green:false` / `FAILED ... pytest-tests-tooling` → 重跑 `green:true` / `PASS: record-witness; 5 checks`（`ran_at_head ac7dc7d4`）。 | 删豁免 ⇒ 链判据两用例红；手改 `green` 而 `terminal_line`/指纹不变 ⇒ 判据红；改 digest / head 指向他提交 ⇒ 判据红。 |
| EC-02 | `standard_verdicts` 20 条判词含两条见证绿，本树全 PASS。 | 合成 `green:false` 见证 ⇒ 判词 FAIL；删判词 ⇒ 钉住判据红。 |
| EC-03 | 旗舰 12 相四条回边：精确 DP `32`，闭式 `48`，上限 64；单回边 6 / 64 逐字不变。 | 10 相五回边（闭式 96 > 64、DP 41 ≤ 64）⇒ 接受（封顶取 DP 更紧）；12 相链回相 0 k=5（DP 72）⇒ 点名 `BACK_EDGE_PHASE_CEILING`；`closed ≤ 64 但 DP > 64` 结构上不存在（精确 DP 恒 ≤ 闭式，随机枚举 0 违例），已如实登记。 |
| EC-04 | 有 `prior_retrieval` 标识符而正文零引用 ⇒ 判负并点名；引用一条 ⇒ 通过；大小写不敏感命中；无上一轮 ⇒ 不适用带理由。 | 改上游标识符 ⇒ 判负随之变化；未声明的合约行为逐字不变；`research_question_proposal` 声明在树。 |
| EC-05 | 有可归因判词锚点而正文零回应 ⇒ 判负并点名；引用一条（如 `P1`）⇒ 通过；无判词 ⇒ 不适用带理由。 | 改判词锚点 ⇒ 判负随之变化；摘掉视图 ⇒ 不适用带理由（非静默）；未声明的合约行为逐字不变。 |
| EC-06 | 代理不可达：probe 证据 `reachable:false`，五模型 `skipped`，能力声明保持只 `CHAT`；评审 profile 零引用；`AUTHORIZED_PAID_MODELS` 逐字不动。 | 证据未支持却声明 `TOOL_CALLING_NATIVE` ⇒ 判据红；评审 profile 引用 commandcode ⇒ 红。 |
| EC-07 | `prior_run_id:artifact` 在同 program 上一轮 run 视角内解析、重算 digest 与声明比对；经既有 `data_digest` 通路进 `ExperimentRunSpec.input_digest`。 | 他 program 制品 ⇒ 点名拒；未知 / 坏 digest ⇒ 点名拒；无声明 ⇒ `None` 零回归；无 run 读面 ⇒ 按本 run 口径点名 unknown（不静默）。 |
| EC-08 | 证据 JSON 八组读数；阶梯四域（检索 / 实验 / 复检 / 迭代）收录 `GOAL-20261218-130`；残余 `W-1…W-16` 连续；验证器与断言集登记 `_VERIFIERS` / `IN_SCOPE`。 | 读数缺项 / 阶梯未收 ⇒ 验证器断言红；残余断号 ⇒ 红；验证器自身断言集按 `test_closeout_verifiers_run_their_own_assertions.py` 可执行且本树零判负。 |

## 判据/产品侧抓到并修的缺陷（本轮）

- **见证被手改也能骗过 `--verify-only`**：`99f7eb73` 把 `RECORD-WITNESS.json` 的指纹和 head
  改到新提交上，`--verify-only` 在当时的树上能报覆盖成立，直到树再变才露出。修法：新增
  `test_witness_fingerprints_match_their_head_tree.py`，要求 `fingerprint_after` 等于其
  `head` 提交的受判树（历史合法见证 diff=0，手改那一枚 diff=1）。
- **旧断言集随基准变化失配**：`goal124` 的 `untagged-exempt-stays-bounded` 钉死豁免表 6 条，
  EC-01 一次性登记两条 README 提交后变 8 条 ⇒ 基准随新事实更新（仍「恰好等于基准」）。
- **`closed ≤ 64 但 DP > 64` 反证臂不可构造**：精确 DP 恒 ≤ 闭式（随机枚举 0 违例）；等效反证
  臂改为「闭式 > 64、DP ≤ 64 ⇒ 仍接受」（10 相五回边 96 vs 41），按事实登记而非伪造。
- **EC-02 的 `m0-witness-is-green` 依赖全量 m0 重跑**：本轮产品面改动使其见证在收口前过期，
  收口顺序按「记录定稿 → 翻终态 → 全量 m0 + witness → 记录见证 → push」执行。

## 残余与边界

本 GOAL 内的残余按 `W-1…W-16` 本地编号（逐条原文见 GOAL 的「残余与未覆盖范围」节）。需要拍板/知情的：

- `W-10` / `W-13`：Command Code 本地代理本机不可达，能力实测只覆盖 probe 所见；五个模型保持
  只声明 `CHAT`，尚未进任何工具类 profile 候选（未通过工具调用实测前不升格）。
- `W-14`：两项新验收判据只在同一 program 内的上一轮材料上生效；跨 program / 更早轮次不在射程。
- `W-15` / `W-16`：见证绿门是新判词（既有历史 GOAL 的见证曾红过，按事实修绿或登记）；
  `_UNTAGGED_EXEMPT` 一次性登记两条远端 README 提交，后续无归属远端提交仍须逐条登记。
