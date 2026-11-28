---
id: RECHECK-20261128-116
slug: closeout
title: GOAL-116 收口复检 —— EC-04/06/07 由 117 交付、EC-05 阻塞于任务书事实
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-11-28
updated_at: 2026-11-28
plan_id: PLAN-20261125-120
parent_goal: GOAL-20261120-116
owners:
  - root-agent
verify_paths:
  - docs/product/PRD.md
  - docs/INDEX.md
  - docs/PRODUCT.md
  - tools/rcb_agent.py
  - tests/benchmarks/test_rcb_agent_contract.py
  - .cursor/plans/goals/evidence/GOAL-20261120-116-rcb-baseline.json
  - .cursor/plans/goals/evidence/GOAL-20261125-117-rcb-scale.json
  - docs/benchmarks/RESEARCHCLAWBENCH.md
  - tools/verify_goal116_closeout.py
---

# RECHECK-20261128-116

## 检查结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 收口验证器 | `tools/verify_goal116_closeout.py --root .` | 7 EC 终态 + 产品面 9 条 + 记录面全绿 |
| 适配器契约 | `pytest tests/benchmarks/test_rcb_agent_contract.py` | 8 passed（适配器**不读 judge 凭据**） |
| 外部读数 | 两次读数的证据 JSON | 基线（116）= 0 分未产出；117 三次 = **0.0 / 6.75 / 6.5** |

## 结论

**PASS_WITH_WARNINGS**。EC-04/06/07 由 `GOAL-20261125-117` 交付（分析镜像、全文开关、
`retmax=20`、假设集），本 GOAL 的对应 EC 就此收口；**EC-05 BLOCKED** —— 外部基准
`Math_003` 在两个 judge（`beam-free` 纯文本 / `gemini-4-argon` 视觉）下均为 **0.0**，
理由逐条点名：报告未回答任务书点名的三条事实。

**警告（如实登记）**：

- 外部基准**首次给出非零分**（`Chemistry_000` 6.75 / `Life_000` 6.5，judge 为视觉模型），
  但 judge 模型与公开榜所用不同 ⇒ 分数**不可**与公开榜并列（`U-1`）；
- 结构性阻塞点名：RCB 适配器驱动 `direction_to_report_v1`（围绕方向写报告），不回答
  任务书点名的事实 ⇒ 修复 = 适配器改指回答任务书的链（下一轮的产品决策）；
- 本 GOAL 随 117 落 **BLOCKED**（EC-05 的字面门槛点名 `Math_003`，条款禁止换任务凑分）。
