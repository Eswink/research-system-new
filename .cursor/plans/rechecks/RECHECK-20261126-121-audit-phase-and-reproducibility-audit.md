---
id: RECHECK-20261126-121
slug: audit-phase-and-reproducibility-audit
title: PLAN-121 复检 —— 旗舰链第十二相（复现性审计）接线
status: COMPLETED
result: PASS
created_at: 2026-11-26
updated_at: 2026-11-26
plan_id: PLAN-20261126-121
parent_goal: GOAL-20261125-117
owners:
  - root-agent
verify_paths:
  - packages/application/run_orchestration/audit_task.py
  - packages/application/run_orchestration/session_run.py
  - packages/application/run_orchestration/task_dispatch.py
  - packages/domain/tasks.py
  - examples/protocols/direction_to_manuscript_v1.yaml
  - examples/contracts/task_contracts.yaml
  - tools/verify_run_reproducibility.py
  - .cursor/plans/goals/evidence/GOAL-20261125-117-ec03-audit-live.json
---

# RECHECK-20261126-121

## 检查结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 审计判据（单元） | `pytest tests/application/run_orchestration/test_audit_task.py` | **8 passed** |
| 审计判据（产品路径） | `pytest tests/e2e/test_the_audit_phase_runs_on_the_product_path.py` | **3 passed** |
| 反证臂 ① | 指纹状态改成 `VERIFIED` | 恰好 2 条红，复原后 8 passed |
| 反证臂 ② | 从协议摘掉 `audit` 相 | 恰好 2 条红，复原后 3 passed |
| 受扰套件 | `pytest tests/tooling tests/contracts tests/e2e/test_direction_to_manuscript_product_path.py tests/application/run_orchestration` | **3080 passed / 73 skipped** |
| 静态门 | `ruff check` / `ruff format --check` / `mypy` | 全绿（1489 文件） |
| 真实旗舰 run | `tools/goal117_completion_baseline.py --tag audit --single 1` | 十二相**全 SUCCEEDED** |
| 复检命令 | `tools/verify_run_reproducibility.py --run-id 30af4419…` | **9/9 PASS** |

## 结论

**PASS**。EC-03 的三件事都成立：角色 `reproducibility_auditor` 被旗舰协议**点名**、
`audit` 相在**真实 run** 里执行并产出 `reproducibility_audit`、制品里的复检命令对
**那次 run 自己的库**跑出 9/9 PASS（含 digest 重算与 size 对拍）。

**如实登记的边界**：

- 审计是**确定性执行体**（不建会话）：判的是「审计被激活」，不是「模型审计」；
- `runtime_fingerprint.status` 恒为 `NOT_VERIFIED`（审计器只看得到配置侧）；
- 相集由十一扩到十二 ⇒ PRD 的相表与机理数（12 相 / 3 个确定性相）同步更新，漂移判据据此变绿；
- `version` 沿用 0.1.0（与 099/100/102 三次加相同一口径，`id` 编码 v1 语义）；
- **EC-01/EC-02 的两次完成率读数取自加本相之前的树**（十一相版），本复检不改写它们。
