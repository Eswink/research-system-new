---
id: PLAN-20261126-121
slug: audit-phase-and-reproducibility-audit
title: GOAL-117 cycle 3 子计划 —— 审计员接线（`audit` 相 + `reproducibility_audit` 制品）
status: DONE
created_at: 2026-11-26
updated_at: 2026-11-26
parent_goal: GOAL-20261125-117
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261126-121-audit-phase-and-reproducibility-audit.md
memory_entries:
  - MEM-20261126-245
---

# PLAN-20261126-121

## 背景与靶子

EC-03 是 GOAL 里那个**反直觉的刀口**：本仓最强的差异面（manifest 冻结 + 证据链 +
双模型评审 + 编辑仪式）恰恰是 23 个系统里没有对手同时做到的，而
`reproducibility_auditor` 在旗舰十一相链里**一次都没被点名**（建档读数：27 个角色只用
8 个）。本 cycle 把那把刀接到链上。

**判的是「审计被激活」，不是「复现成功」**：审计制品必须是**事实**（digest / 证据 id /
可执行复检命令 / 指纹状态），不是一个模型写的结论。`NOT_VERIFIED` 如实写。

## 设计取舍（先定，再写）

- **确定性执行体**，与会话同层（照 `report: {}` 的先例）：审计的内容全部来自本 run 已落库
  的事实；让模型来"写"审计会引入不可核的散文，与「可复检」相悖。
- **新声明位 `audit: {}`**（`TaskContract.audit`）：与 `report` / `experiment` 同形且互斥
  —— 派发依据是**契约事实**，不是合约 id 字面量。
- **相位置**：`audit` 放在 `report` **之后**（它要审的是整条 run 的终态事实，包括报告本身
  的 digest）；`depends_on: [report]`。
- **角色**：`reproducibility_auditor`（`roles.yaml` 已存在，`credit_roles.py` 已映射到
  CRediT `Validation`）——本 cycle 让它在旗舰协议里**真的被点名**。

## 交付面（checkbox）

- [x] `TaskContract.audit`（`AuditSpec`，与 `report` / `experiment` 互斥，缺省 `None`）
- [x] `audit` 相进 `direction_to_manuscript_v1.yaml`（`strategy: deterministic`，角色
      `reproducibility_auditor`，合约 `reproducibility_audit`，`outputs: [reproducibility_audit]`）
- [x] `audit_task.py`：从 canonical 读面取事实并写 `{run_id}:reproducibility_audit`
      （JSON），至少含 `manifest_digest` / `evidence_ids` / `recheck_command` /
      `runtime_fingerprint`（含 `status`）
- [x] 复检命令**可执行**（dry-run 级）：`research-os` 自己的收口入口 + `--run-id` 占位
- [x] 判据：正向（制品在场、四个字段齐全、命令可解析/可执行）+ 反证（摘掉该相 ⇒ 制品缺）

## 实施清单

### WP-A 契约声明位

1. `packages/domain/tasks.py`：`AuditSpec`（空哨兵 + 可选 timeout），`TaskContract.audit`
   字段；`__post_init__` 里与 `report` / `experiment` 三向互斥（点名拒绝）。
2. `adapters/contracts/models_loaders.py`（或契约加载处）：解析 `audit:` 键。
3. `packages/application/run_orchestration/task_dispatch.py`：新增分支。
4. `packages/application/protocol_compile/cross_phase_inputs.py`：确定性相不消费声明输入，
   与 `report` / `experiment` 同一条豁免。

### WP-B 审计执行体

1. `packages/application/run_orchestration/audit_task.py`：读
   `report_facts.evidence_of_run` / run 存储 / 制品；写 JSON 制品。
2. 复检命令模板：`uv run --frozen --no-sync python -B tools/verify_run_reproducibility.py --run-id <id>`
   —— 本 cycle 同时提供该脚本（只读、零出网），让命令**真的**可执行。
3. `runtime_fingerprint.status` 取自既有的 `model.probed` 事件（`NOT_VERIFIED` 如实写）。

### WP-C 协议与合约

1. `examples/protocols/direction_to_manuscript_v1.yaml`：新增 `audit` 相（`depends_on: [report]`）。
2. `examples/contracts/task_contracts.yaml`：`reproducibility_audit` 合约（`audit: {}`，
   `acceptance_criteria: ARTIFACT_EXISTS reproducibility_audit`）。

### WP-D 判据

1. 单元：`tests/application/run_orchestration/test_audit_task.py`（字段齐全、digest 可重算、
   命令模板可解析、指纹缺项 ⇒ `NOT_VERIFIED`）。
2. 端到端（离线）：`tests/e2e/` 里加一条——跑产品组合根的完整链（mock 中转站）⇒
   `reproducibility_audit` 在场且字段可读；**反证臂**：从协议里摘掉 `audit` 相 ⇒ 制品缺。
3. 真实旗舰 run 取证（EC-03 的 verify）：一次 `direction_to_manuscript_v1` 真跑，
   制品从读面取回。

## 验证

```bash
uv run --frozen --no-sync python -B -m pytest tests/application/run_orchestration tests/contracts tests/e2e -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-10 | EC-03 | test | `tests/application/run_orchestration/test_audit_task.py` | 8 passed；两条按压各恰红 |
| EV-11 | EC-03 | test | `tests/e2e/test_the_audit_phase_runs_on_the_product_path.py` | 3 passed；摘掉 `audit` 相 ⇒ 2 条红 |
| EV-12 | EC-03 | live | `.cursor/plans/goals/evidence/GOAL-20261125-117-ec03-audit-live.json` | run `30af4419…` 十二相全绿；复检 9/9 PASS |

## 验收条件

- 制品四个字段齐全且 `manifest_digest` 与本 run 的冻结 manifest 逐字相等；
- `recheck_command` 指向的脚本**在树里且不触网**（dry-run 可执行）；
- `runtime_fingerprint.status` 如实（缺观测 ⇒ `NOT_VERIFIED`，不写成已验证）；
- 摘掉 `audit` 相 ⇒ 判据红（反证臂）。

## 影响报告

- **Domain/API/schema**：`TaskContract.audit`（新声明位，与 `report` / `experiment` 互斥）；
  新产物名 `reproducibility_audit`（run 级 JSON 制品）。无 migration。
- **安全/凭据**：复检命令只读、零出网、零模型；不读任何凭据值。
- **兼容性/迁移**：未声明 `audit:` 的合约逐字节不变（缺省 `None`）。
- **上游版本影响**：无新依赖。

## 状态历史

- 2026-11-26：建档（GOAL-117 cycle 3）。设计取舍：确定性执行体 + 新声明位 + 相放在
  `report` 之后；判「审计被激活」，不判「复现成功」。

## 可复用事实

- **新增执行体声明位的完整配方**（本次落地）：`TaskContract.<x>: Spec | None` + loader
  分支 + `task_dispatch` 分支 + `PhaseRunnerDeps.<x>_task` 缝 + 组合根 factory +
  `TaskExecutionResult.<x>_outcome` + `register_and_gate_<x>`；每一步都要在
  「缺省 None ⇒ 逐字节不变」的前提下写，否则既有协议会一起变。
- **确定性相的产物要能被 `/runs/{id}/artifacts` 看到**：那个端点按「证据经 claim 可达 ∪
  `task:` 引用/前缀」收集。只登记 Evidence 不挂 Claim 的制品**读面看不见**（实测）。
- **`phase_runner.py` 贴 450 行上限时**：把判定分支合并成一个入口（按 outcome 分派），
  比给每个执行体各加一条分支更省行，且不牺牲可读性。

