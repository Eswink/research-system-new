---
id: MEM-20261201-246
title: "tier 会中途失效：读数必须绑 tier，判词重算要按 supersedes 链选版本"
status: ACTIVE
created_at: 2026-12-01
updated_at: 2026-12-01
scope: repository
confidence: 0.9
review_after: 2027-06-01
source_plans:
  - .cursor/plans/tasks/PLAN-20261130-124-loop-reading-integrity.md
source_rechecks:
  - .cursor/plans/rechecks/RECHECK-20261130-119-loop-reading-integrity.md
supersedes: []
tags: [model-tier, ab-reading, iteration-audit, recompute, goal119]
---
# tier 会中途失效：读数必须绑 tier，判词重算要按 supersedes 链选版本

## 做了什么

GOAL-119 的 `max_iterations` A/B 在臂 A（15 次）跑完、臂 B 尚未开始时，上游同时下线了
两个零价模型（`hy4-flash-free` / `hungerg-free`，均 410 `ModelDeprecated`），严格零价只剩
两个 ⇒ 四个独立角色排不满。用户拍板解禁两个计价模型并**两臂全部重跑**；旧臂 A 的读数
只作「已退役 tier 的部分读数」。同轮还发现：重入拒绝的判词要按 `supersedes` 链选**被拒
那一版**才能重算（直接读链尖端会得到另一版）。

## 为什么这样做

- **tier 是易变面**：零价集合由上游随时收窄，A/B 的「同 tier」不能只写在记录里，必须把
  `model_tier`（配置 digest + allow_models + agent bindings）冻结进两臂证据，并在 tier 变化
  时作废旧臂、两臂重跑 —— 跨 tier 的差值不是 `max_iterations` 的效应量。
- **判词重算的版本选择**：L2 重入每跑一次 `revision` / `manuscript` 相就多一版应答/正文，
  各版经 `Artifact.supersedes` 连成链；第 k 次重入判负时被拒的是**链上第 k 版**
  （0-based `audit.iteration - 2`）。读链尖端会把「后来那一版」的孤儿集合当成被拒版本的。

## 怎么做与复现

1. 证据里冻结 tier：`_tier()` 记录四份配置的 sha256、`allow_models`、agent→binding；两臂
   逐字比对（`tools/goal119_completion_ab.py`）。
2. 重算：对 `iteration_audit` 的 `document` 取对应制品链（`:author_responses` /
   `:manuscript_narrative`），用 `supersedes` 还原老→新顺序，取索引 `iteration - 2` 的版本，
   再与判词里的孤儿编号逐字比对（`scratch/goal119_ec04_recompute.py`）。
3. 复现：`uv run --frozen --no-sync python -B scratch/goal119_ec04_recompute.py`；把版本索引
   改成链尖端，两处引用类拒绝会得到不同的孤儿集合（`[14]` vs `[4]`）。

## 适用边界

- 链不唯一 / 越界时**不猜**：该审计标 `applicable=false`，不计入 `all_equal`。
- 「一相一次重入」是当前协议的结构；多分支重入需要新的版本选择规则（未实现）。
- 本记忆不声称跨 tier 可比：tier 变了就必须重跑两臂。

## 来源

- `RECHECK-20261130-119-loop-reading-integrity.md`（tier 失效与两臂重跑、重算证据）
- `GOAL-20261130-119` 的 `W-17` / `W-19`
- `.cursor/plans/goals/evidence/GOAL-20261130-119-ec04-recompute.json`
