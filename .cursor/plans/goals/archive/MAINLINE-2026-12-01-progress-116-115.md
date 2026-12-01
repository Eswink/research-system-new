# MAINLINE 进展记录归档（GOAL-116、GOAL-115）

> 从 `MAINLINE.md` 的「进展记录」原样移出（仅链接基准由 `../rechecks/` 修正为 `../../rechecks/`）。

| 日期 | GOAL | 一句话结论 | 能力域 | RECHECK |
| --- | --- | --- | --- | --- |
| 2026-11-28 | GOAL-20261120-116 | **第一次外部读数 + PRD 单一权威**：PRD 合并为单一权威（防漂移判据）+ RCB 适配器接入 ResearchClawBench + 基线读数（0 分，未产出）→ 117 接手后**三任务三学科**（judge `gemini-4-argon` 视觉）：Math_003 **0.0**（两个 judge 一致，报告不回答任务书事实）、Chemistry_000 **6.75**、Life_000 **6.5** —— **外部基准首次给出非零分**；EC-05 的字面门槛点名 Math_003 ⇒ 本 GOAL 按其自身条款停在阻塞态（`W-10`–`W-13` 留给下一轮）。 | 质量 | [RECHECK-20261128-116](../../rechecks/RECHECK-20261128-116-closeout.md) |
| 2026-11-20 | GOAL-20261119-115 | **复检在真实路径上第一次产出可归因读数**。换站到 opencode `/inference/go`（四个零价模型，实测全部支持标准 `tool_calls`）+ **三次真实双评审读数**（`main/beam-free` 与 `main/longcat-2.5-free` 各判一次，两次判负 / 一次判过 ⇒ 既有 `FAILED` 也有 `SUCCEEDED`）+ advisory 并存只读读面（硬门 `REVIEW_SCORE >= 0.8` 与 `panel_rejection()` 一行未改）+ 四类失败模式各一条判据（顺带修掉「repr 当正文」与「拒冻重复发事件」两个真实缺陷）+ PRD 差距分析落树。**如实登记**：两次 REJECT 的判词都在，`dissent` 为空只因两位评审同向 —— 三次同向是读数不是稳定性（`U-1`）。 | 复检 | [RECHECK-20261119-115](../../rechecks/RECHECK-20261119-115-goal-closeout.md) |
