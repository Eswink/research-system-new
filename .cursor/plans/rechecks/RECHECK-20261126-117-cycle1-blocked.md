---
id: RECHECK-20261126-117
slug: cycle1-blocked
title: GOAL-117 cycle 1 复检 —— 完成率 0/15 → 10/15，未达 0.70，停在 BLOCKED
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-11-26
updated_at: 2026-11-26
plan_id: PLAN-20261125-120
parent_goal: GOAL-20261125-117
owners:
  - root-agent
verify_paths:
  - .cursor/plans/goals/evidence/GOAL-20261125-117-completion-baseline.json
  - .cursor/plans/goals/evidence/GOAL-20261125-117-completion-rerun.json
  - tools/goal117_baseline_support.py
  - tools/goal117_completion_baseline.py
  - adapters/research_tools/europe_pmc.py
  - adapters/openhands/session_tools.py
  - adapters/openhands/session_tool_invocation.py
  - packages/application/run_orchestration/task_phase_helpers.py
  - LICENSE
  - README.md
  - tools/verify_goal117_closeout.py
---

# RECHECK-20261126-117

## 检查结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 收口验证器 | `tools/verify_goal117_closeout.py --root .` | 49 判词 **0 失败** |
| EC-01 读数 | 证据 JSON 现算 | `runs=15` / `arrival_rate=0.0` / `numerator=0` |
| EC-02 读数 | 证据 JSON 现算 | `runs=15` / `arrival_rate=0.666667` / `numerator=10` |
| 三类修复判据 | 见下「复检路径」 | 9 + 3 + 6 条全绿；三条按压各**恰好**变红并复原 |
| 许可判据 | `tests/architecture/test_license_is_agpl.py` | 5 条全绿；三条按压各**恰好**变红并复原 |
| 定向套件 | `tests/adapters` + `tests/contracts` + `tests/application` | 3147 passed / 76 skipped |
| 静态门 | `ruff check` / `ruff format --check` / `mypy` | 全绿（1472 源文件） |
| 全量 m0 + witness | `tools/run_m0_with_witness.py` | **红 1 条**：`python/tests` 的 `importlinter.api`（既有 `W-8`，非本轮引入）；其余 check 绿 |

## 结论

**PASS_WITH_WARNINGS**（对「本 cycle 的取证与记录是否如实」而言；**GOAL 本身是 BLOCKED**，
不是 ACHIEVED）。

本 cycle 交付了三件事，并且都留下了可复算的证据：

1. **EC-01 完成率基线** = **0/15**。同一协议（`direction_to_manuscript_v1`，十一相）、
   同一模型档、三个预先声明的方向 × 5 次、轮转顺序；失败分类 11 × `TOOL_TIMEOUT`@retrieval
   + 3 × `TOOL_UNAVAILABLE`@retrieval + 1 × `UNKNOWN`@review（该条 run 级消息为空）。
2. **EC-02 三类修复**（各一条独立提交 + 一个判据文件 + 各自按压过的反证臂）：
   A 检索瞬时失败重试（`tests/contracts/test_europe_pmc_retry.py`，9 条）；
   B 失败必须点名自己（`tests/application/run_orchestration/test_failure_message_is_attributable.py`，3 条）；
   C 会话工具面（`tests/adapters/openhands/test_session_tool_face_is_usable.py`，6 条）。
3. **EC-06 对外信誉面**：根 `LICENSE` = AGPL-3.0 全文（归一化 sha256 `0d96a4ff…`）、
   README 顶部「定位 / 许可 / 边界」节含 AGPL §13 网络服务化后果、仓库 description 文本，
   判据 `tests/architecture/test_license_is_agpl.py` 5 条 + 三条按压各恰好变红。

**EC-02 未达标**：同一 15 次重跑得 **10/15 = 0.666667 < 0.70**。按 GOAL 硬约束 2 与
「终止与收口」条款停在 **BLOCKED** —— 分母仍是 15、方向与任务一个没换、没有把未产出记成
产出（`reached_report` 的定义在开跑前写死，两次读数逐字相同，由收口验证器的
`reading-definition-is-stable` 钉住）。

## 残余五条失败的分类（读数，不是推测）

| 类别 | 数量 | 证据形态 | 判定 |
| --- | --- | --- | --- |
| `VALIDATION_FAILURE` @ report | 3 | 手稿汇编点名拒绝：2 次「Results 无引用标记」、1 次「`author_responses` 块缺失」 | 合约 **HARD RULE 3** 与机器可读块要求**已逐字写明** ⇒ 模型未遵守合约，**不是**判据可放宽的空间（`W-6`） |
| `TOOL_TIMEOUT` @ retrieval | 1 | `europe pmc request timed out`；3 次尝试全部耗尽 | 上游窗口比重试预算更差（`W-5` 的时长背景） |
| `UNKNOWN` @ review | 1 | `session ended with session.failed` | SDK 会话 FAILED 且**没有任何终态事件** ⇒ 只能兜底点名状态（`W-7`） |

## 警告

- `W-1`：单次重跑 10–20 分钟（模型在会话里逐条猜制品 id ⇒ 每次猜错一个往返），
  15 次重跑墙钟 4–5 小时，**远超** `per_cycle_minutes: 180`。如实登记，不抹平。
- `W-2`：`EC-03…EC-05、EC-07、EC-08` **未开始**；本 GOAL 的 A 全栈只完成了第一节
  （完成率）与信誉面。
- `W-4`：本轮首次跑全量 m0 时照出一条**既有**边界违规 —— `services/api/dto/projects.py`
  import 了 `packages.domain.projects.MAX_PROJECT_DIRECTION_LENGTH`（`importlinter.api`
  判负）。来源 `c806691f`（GOAL-089），早于本轮；本轮**没有**改它（改 DTO 的校验位置会
  牵动 OpenAPI 快照与 422 语义），已登记为 GOAL 残余 `W-8`。本轮另外修掉一条**既有**
  mypy 红（`tests/e2e/live_run_support.py` 的隐式 re-export），那是零语义的显式化。
- `W-3`：`EC-02` 的读数虽未达标，但三条修复都是**机制性**的（重试分类 / 失败可归因 /
  工具面可用），它们的价值不依赖本读数是否过线。

## 复检路径

```bash
uv run --frozen --no-sync python -B tools/verify_goal117_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B -m pytest tests/contracts/test_europe_pmc_retry.py \
  tests/application/run_orchestration/test_failure_message_is_attributable.py \
  tests/adapters/openhands/test_session_tool_face_is_usable.py \
  tests/architecture/test_license_is_agpl.py -q
```

两条读数各自的 `arrival_rate`、分子、分母都在证据 JSON 里，可由 `runs[]` 现算复核。
