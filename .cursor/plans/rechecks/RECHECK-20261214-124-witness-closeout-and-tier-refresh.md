---
id: RECHECK-20261214-124
slug: witness-closeout-and-tier-refresh
title: GOAL-20261214-124 收口复检 —— 孤儿见证标记、两枚见证、账目收实、零价集合刷新
status: COMPLETED
created_at: 2026-12-14
updated_at: 2026-12-14
completed_at: 2026-12-14
plan_id: PLAN-20261214-129
parent_goal: GOAL-20261214-124
result: PASS
owners:
  - root-agent
verify_paths:
  - tools/witness_marker.py
  - tools/run_m0_with_witness.py
  - tools/run_record_witness.py
  - tools/refresh_free_model_catalog.py
  - tools/goal124_backend_recheck.py
  - tools/goal124_closeout_assertions.py
  - tools/verify_goal124_closeout.py
  - tests/tooling/test_witness_marker_is_stale.py
  - tests/loaders/test_free_model_only_policy.py
  - .cursor/plans/goals/evidence/GOAL-20261214-124-backend-recheck.json
---

# RECHECK-20261214-124

## 结论

GOAL-20261214-124 的六条 EC 全部落地并通过独立复检：**PASS**。

收口验证器 `tools/verify_goal124_closeout.py` **0 FAIL**（50 条判据）；两枚见证都绿且
都覆盖当前树；`git rev-list --count origin/main..HEAD` 归零（批次推送后）。

## 检查结果

| EC | 结论 | 证据 |
| --- | --- | --- |
| EC-01 孤儿标记 | **PASS** | `tools/witness_marker.py`（`absent` / `stale` / `live`）+ 两处判据共用；`tests/tooling/test_witness_marker_is_stale.py` 13 passed（活 / 死 / 缺席 / 缺字段四臂 + AST 守卫）。实跑真实孤儿标记（`pid 51148`）时两处判据都打印「忽略陈旧…」并走正常覆盖判据，不再永久 skip。 |
| EC-02 两枚见证 | **PASS** | `run_m0_with_witness.py` ⇒ `PASS: profile=m0; 23 deterministic checks` + 见证覆盖当前树；`run_record_witness.py` ⇒ `PASS: record-witness; 5 checks` + 覆盖当前树。两枚互不顶替（`test_record_witness_matches_the_tree.py` 的分区判据绿）。 |
| EC-03 账目收实 | **PASS** | GOAL-123 台账补记 `e8f62d41`（含理由）；`_UNTAGGED_EXEMPT` 仍是 6 条（未新增）；`test_goal_commit_chain_reaches_the_ledger.py` 9 passed；批次 push 后回填 run id。 |
| EC-04 后端复验 | **PASS** | `evidence/GOAL-20261214-124-backend-recheck.json` 五条全 `ok=true`；读数陈旧与能力回归分开写（成本一行两读：机制生效 / 总额显式不可计量）。 |
| EC-05 零价集合刷新 | **PASS** | live `GET /models` 37 条 ⇒ 零价 `{beam-contributor, iceman-contributor-free, muse-ember-1.1-free, subq-savant-1.4-free}`；夹具按实查重写（字节幂等）；`allow_models` 含新集合；三个下架 free 逐个点名且不在零价集合；live 开关下 `test_the_live_catalog_still_agrees` 绿。 |
| EC-06 修假修法 | **PASS** | `tools/refresh_free_model_catalog.py` 在树（复用 `zero_price_models` 口径、走端点策略、`--check` 只比较）；判据新增「判词点名的每个 `tools/*.py` 必须存在」与「刷新工具渲染幂等」两条。 |

## 复检命令（可重跑）

```bash
uv run --frozen --no-sync python -B -m pytest \
  tests/tooling/test_witness_marker_is_stale.py \
  tests/tooling/test_m0_witness_matches_the_tree.py \
  tests/tooling/test_record_witness_matches_the_tree.py \
  tests/tooling/test_goal_commit_chain_reaches_the_ledger.py -q
uv run --frozen --no-sync python -B -m pytest tests/loaders -q
RESEARCHOS_LIVE_E2E=1 uv run --frozen --no-sync python -B -m pytest \
  tests/loaders/test_free_model_only_policy.py -q
uv run --frozen --no-sync python -B tools/refresh_free_model_catalog.py --check
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py --verify-only
uv run --frozen --no-sync python -B tools/run_record_witness.py --verify-only
uv run --frozen --no-sync python -B tools/verify_goal124_closeout.py --root . --verdict-only
```

## 如实登记

- **零价集合是易变面**：本次实查的四个 free 与 2026-12-01 的无关；下次上游一变，读数必须重跑
  （`W-13` 仍是长期残余）。
- **成本总额不可计量不是零价**：`pricing_version`/`digest` 已冻结生效（`pricing_frozen=true`），
  但 `requests` / `turns` 两维在 `pricing.yaml` 里没有条目，短 run 的 token 花费又取整为 0
  ⇒ 总额按既有语义落 `MONETARY_UNAVAILABLE`。这是**价目维度缺口**，不是伪装的 `$0.00`。
- **`beam-free` 下架后评审 A 改落 `beam-contributor`**：`tests/e2e` 的执行目标常量已同步；
  没有新增审批面或域实体。
- **`PAUSED` 恢复路径**：本 run 未经历 `PAUSED`（终态直达），只证「终态可达 + 恢复入口在」；
  未按压重排到期路径。

## 状态历史

- 2026-12-14：复检完成，六条 EC 全 PASS。
