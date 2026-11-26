---
id: MEM-20261126-245
title: "确定性相的产物要能被 run 读面看到，必须挂 claim（只登记 evidence 不够）"
status: ACTIVE
created_at: 2026-11-26
updated_at: 2026-11-26
scope: repository
confidence: 0.95
review_after: 2027-05-26
source_plans:
  - .cursor/plans/tasks/PLAN-20261126-121-audit-phase-and-reproducibility-audit.md
source_rechecks:
  - .cursor/plans/rechecks/RECHECK-20261126-121-audit-phase-and-reproducibility-audit.md
supersedes: []
tags: [artifacts, read-face, deterministic-phase, audit, goal117]
---
# 确定性相的产物要能被 run 读面看到，必须挂 claim

## 做了什么

新增的 `audit` 相（GOAL-117 EC-03）按事实写了 `{run_id}:reproducibility_audit` 并登记了
Evidence，run 也 `SUCCEEDED`，但 `GET /runs/{id}/artifacts` **看不到它**。补上 claim +
relation（与报告同一手法）之后读面才看得到；同时把 `task:{task_id}` 放进 `source_refs`
作为第二条路（生产组合根有 projection 时成立）。

## 为什么这样做

`services/api/routers/artifacts.py::_run_artifact_ids` 的收集面是「证据经 claim relations
可达」∪「`task:` 引用或 task 前缀」。只 `register_evidence` 而不 `attach_relation` 的制品
在第一条上不可达；run 级 id（`{run_id}:…`）在第二条上也不匹配 task 前缀。
「制品在 canonical」与「制品能被读面取回」是两件事 —— 这一轮的 EC 判据要求的正是后者。

## 怎么做与复现

1. 确定性相写制品后，`ledger.register_claim(Claim(statement=..., evidence_relations=[...]))`
   并对每条证据 `attach_relation(...)`（与 `report_task._register_report_claim` 同一形态）；
2. 同时在 `source_refs` 里带 `task:{task_id}`（生产组合根有 projection 时的第二条路）；
3. 复现：`pytest tests/e2e/test_the_audit_phase_runs_on_the_product_path.py -q` —— 摘掉
   claim 那一步，`test_the_audit_artifact_comes_out_of_the_product_entry` 立刻红。

## 适用边界

判据侧的装配常常没有 `projection` ⇒ 只靠 `task:` 引用会在 e2e 里假绿/假红；claim 那条路
与装配无关，是可靠的那一条。

## 来源

`RECHECK-20261126-121`（PLAN-20261126-121，GOAL-20261125-117 EC-03）；
实测库 `data/goal117-audit/run-01.db`（run `30af4419…`）。

