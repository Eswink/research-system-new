---
id: RECHECK-20261202-121
slug: authored-readings
title: GOAL-121 收口复检 —— 工具输出与 code_digest 进读面、authored k=15 两列、失败脚本改一版
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-12-02
updated_at: 2026-12-02
plan_id: PLAN-20261201-126
parent_goal: GOAL-20261201-121
owners:
  - root-agent
verify_paths:
  - tools/verify_goal121_closeout.py
  - tools/goal121_closeout_assertions.py
  - tools/goal121_authored_readings.py
  - tools/goal121_readings_support.py
  - services/api/routers/artifacts.py
  - packages/application/run_orchestration/back_edges_runtime.py
  - packages/application/run_orchestration/phase_failures.py
  - packages/application/run_orchestration/experiment_task.py
  - packages/application/experiments/arms.py
  - packages/application/experiments/design_from_plan.py
  - .cursor/plans/goals/evidence/GOAL-20261201-121-authored-k15.json
---

# RECHECK-20261202-121

## 结论

**PASS_WITH_WARNINGS**。

七条 EC 的验收面全部落地，且**两列读数与两条读面来自同一批真实 run**
（`authored_experiment_v1`，5 方向 × 3 次，独立库，逐 run 原子落盘）：

- **EC-01 工具输出读面**：`ToolCallRecord.run_id` + 制品来源 `run:<id>`（会话桥经
  `ToolExecutionContext` 带下来）+ 列表认 `run:<id>` 与 `tool-output:` 的**第二段**。
  真 run 取证（`code_exec_probe_v1`）：`tool-output:…:stdout` 在
  `GET /runs/{id}/artifacts` 里（13 字节），`GET /artifacts/{id}/content` 取回同字节、
  digest 相符，列表载荷**不含正文**（`list_carries_content=false`）。
- **EC-02 `code_digest` 读面**：主读面 `ExperimentRunDto` 与项目行
  `ExperimentRunRowDto` 都有；`_apply_code_digest` 独立于 `_apply_audit`（缺审计不遮蔽）。
  真 run 的 `code_digest`（`sha256:c89a50a3…`）与审计 `script_change.digest_after`
  逐字相等 —— 「写进计划的脚本」与「真跑的代码」对上。
- **EC-03 k=15 两列**：首跑成功 **12/15 = 0.800000**、修复后成功 **14/15 ≈ 0.933333**；
  失败分类只从事实推导：`create_refused` 1、其余 14 成功、`unknown` 0。分类在 live
  上只出现 `create_refused`（模型写的计划缺 `experiment_design` 块 ⇒ `POST /runs` 422），
  其余七类由纯函数判据钉住（不猜）。
- **EC-04 代码迭代回路**：`BackEdgeWhen.EXPERIMENT_FAILED` 只在「声明了沙箱实验 且
  `EXECUTION_FAILURE`」时成立；判词 = 退出码 + **有界脱敏 stderr 尾**。live 上出现
  **两次真修复**（第 6 行 205→215 行、第 8 行 209→146 行）：第一版 `exit code 1` +
  逐行 traceback 回到 plan，改后成功；两次的 experiment 相都进入 **2** 次，首跑列假、
  修复后列真。重跑身份由 `task_experiment_id(task, attempt)` 派生（不再由 run 派生），
  plan 查找偏好「本次任务 / `supersedes` 尖端」。
- **EC-05 迭代可观测**：两次审计都在 store 与读面取回，`trigger=experiment_failed`、
  `document=experiment`、`script_change.changed=true` 且前后 digest/行数不同；
  读面 `GET /runs/{id}/experiments` 同时给出 `code_digest`（主读面）。
- **EC-06 记录与收口**：`W-19` / `W-20` 关闭（编号按 EC-06 口径，原占位的两项重编为
  `W-31` / `W-32` 并写明）；本复检定稿 → 全量 m0 + witness（`M0-WITNESS.json`）→
  翻终态 → 一次批次 push → 台账回填 run id 与结论。
- **EC-07 成本**：14 行有成本、同一个 `(pricing_version, pricing_digest)`
  （`tier-20261201-v1` / `ff319f25…`）；单次 1–2 minor，**已计量小计 16 minor**；
  每行 `PARTIALLY_METERED` ⇒ 总额**不给**（`total_minor=null`，`worst_status` 点名原因）；
  tokens 合计 359,201（缺行为 `null`，不补 0）。

**如实登记的边界**（不影响 PASS 判定，但必须可读）：

- 修复只覆盖 **authored**（shipped 无正文可改，`W-32`）；计划缺设计块在 API 边界 422、
  没有回边可用（`W-33`）。
- k=15 是**单 tier、单批次**读数；tier 一变两列不可直接比（`W-22`）。
- 修复探针的三个候选方向都**首跑成功**（模型按「只有标准库」的提示写了保守脚本）⇒
  `repair_probe.triggered=null` 如实保留；EC-04 的 live 取证由**批次里的两行真修复**承担。
- 第一批 15 行因 `--resume` 重摇了「被拒行」而**整批作废**（`W-34`，已修并重跑）。

## 检查结果

| 面 | 命令 | 读数 |
| --- | --- | --- |
| 收口验证器（当前树） | `uv run … tools/verify_goal121_closeout.py --root . --verdict-only` | 全部 PASS（`failed=0`） |
| 两树复检 | `uv run … tools/two_tree_recheck.py --script tools/verify_goal121_closeout.py --root . --base-ref HEAD …` | 两树判词 `sha256` 相同（`identical=True`），见 `evidence/GOAL-20261202-121-verdict-*.txt` |
| 定向套件 | `pytest tests/application tests/adapters tests/contracts tests/api tests/tooling` | 见下方「本地门读数」 |
| 静态三门 + 规模门 | `ruff check` / `ruff format --check` / `mypy` / `test_python_source_limits.py` | 全绿；新增/改动模块均在 450 行与 50 行门内 |
| k=15 真读数 | `tools/goal121_authored_readings.py --out …-k15.json --repair-probe` | `columns = {first: 12/15, after: 14/15}`；`histogram = {create_refused: 1}`；14 行同定价表 |
| EC-01 真 run | 同一次采集器（`probes[0]`） | 2 件 `tool-output:`（stdout 13 B / stderr 0 B）；`digest_matches=true`；`list_carries_content=false` |
| EC-04/EC-05 真 run | 批次第 6、8 行 | 两次 `experiment_failed → plan`；审计 `document=experiment`；脚本 205→215 / 209→146 行 |
| 全量 m0 + witness | `uv run … tools/run_m0_with_witness.py` | 见 `evidence/M0-WITNESS.json`（本轮收口的权威证书） |
| CI（批次 1） | `git push origin main` 后逐 run 轮询 | M0 [46737246185](https://github.com/Eswink/research-system-new/actions/runs/46737246185)：**6 success + 2 failure**，唯一红 = `test_m0_witness_matches_the_tree`（本轮尚未重封）；Push [46737242080](https://github.com/Eswink/research-system-new/actions/runs/46737242080) 3/3 success ⇒ 回填台账后重封并复跑。**重封批次（`covered_by: 108ac650`）**：Push [46749298832](https://github.com/Eswink/research-system-new/actions/runs/46749298832) **success（3/3）**、M0 [46749300881](https://github.com/Eswink/research-system-new/actions/runs/46749300881) **八 job 全 success** |

### 本地门读数

- 定向套件（本轮最终树）：`tests/application tests/adapters tests/contracts tests/api
  tests/tooling` —— 全绿（`tests/tooling` 2068 passed，含新增
  `tests/tooling/test_authored_readings_resume.py` 19 条、
  `tests/api/test_artifacts_api.py` 的 `run:` 面三条、`tests/api/test_experiments_api.py`
  的 digest 两条、`test_back_edge_execution.py` 的 experiment 触发与审计四条）。
- 交集风险最高的两处已单独复跑三次（`test_back_edge_execution.py`：12 passed ×3），
  排除「脚本前后配对按 artifact id 排序」的不稳定性（首次实现曾因此在合跑时红）。
- 规模门：本轮新增把五个文件推过 450 行、三个函数推过 50 行 ⇒ 拆到既有归属
  （`script_readings` / `experiment_request_support` / `phase_call_arguments` / 测试夹具
  模块），行为不变；GOAL-079/088 的两条历史结构断言改为扫描两个 support 模块
  （**字面量要求不变**，只是路径随搬迁扩大）。

## EC 逐条

| EC | 判据 | 读数 |
| --- | --- | --- |
| EC-01 | 列表含 `tool-output:`、content 可取、digest 相符、列表不含正文；删 `run:` ⇒ 缺；非工具制品带 `run:` 仍需登记 | 探针 2/2 满足；三条反证臂在 `test_artifacts_api.py` |
| EC-02 | 两处 DTO 有字段且缺省 `None`；投影独立于审计；OpenAPI/types 同步 | `test_read_face_field_completeness.py` 四条 + 真 run digest |
| EC-03 | 15 行、分母 15、两列现算、分类闭集且不猜 | `columns` 与 `row-level` 复算一致；`unknown=0` |
| EC-04 | 只在「声明实验 + `EXECUTION_FAILURE`」触发；判词带退出码与 stderr 尾；`CONFIGURATION`/`WORKSPACE_FAILURE`/GPU 不触发；`metrics` 失败仍 `gate_rejected`；重跑不撞身份 | `test_back_edge_execution.py` + `test_experiment_task.py` + 真 run 两行 |
| EC-05 | 审计可 store/读面取回；`document=experiment`；`changes` 非空且脚本前后 digest 与落盘一致 | 审计 `script_change` 与 `code_digest` 相等 |
| EC-06 | `W-19`/`W-20` 关闭；验证器 0 FAIL；先终态再 push | 见「结论」与 CI 台账 |
| EC-07 | 15 次单次/总成本可读；`PARTIALLY_METERED` 如实；不双计 | 单次 1–2 minor、已计量小计 16、总额 `null`；tokens 359,201 |

## 发现（按严重度）

- **F-1（已修，读数面）** `run:` 面最初对**所有**制品生效，静默放宽了 GOAL-119 EC-05
  「审计制品经登记才可见」的契约 ⇒ 收窄到 `tool-output` / `tool-result` 两个分类，并加
  反证臂（`2ec74e68`）。
- **F-2（已修，迭代回路）** 重入写的是**新**计划制品（新 task id）⇒ 脚本的「前/后」拆在
  两条 `changes` 里；审计增 `script_change` 把两版脚本配成一对（`317487aa`）。
- **F-3（已修，采集器）** `--resume` 把「被拒行」（无终态）当未完成重跑 ⇒ 固定分母被重摇；
  `row_is_done` 把任何已记录的 `create_status` 与 `PAUSED` 算已有读数（`02d5ff62`），
  第一批 15 行据此**整批作废**并重跑。
- **F-4（未修，登记 `W-33`；2026-12-02 由 GOAL-122 关闭）** 计划没写 `experiment_design` 时
  `POST /runs` 直接 422：
  run 不存在 ⇒ 新回边救不了这一类；它占 k=15 的 1/15。
  关闭依据：缺块变成 plan 相的形状事实 + 派发面的任务级 `VALIDATION_FAILURE`（run 存在）。
- **F-5（观察，不判；2026-12-02 由 GOAL-122 关闭）** 计划提示词里 `PROJECT DIRECTION` 段
  出现**两次**（真实会话日志可见）；
  本轮不动提示词拼装，只记录。
  关闭依据：方向段走判别式（已渲染的段原样用）+ `compose_prompt` 出口的六标题唯一性守卫；
  真实形态下每个段标题恰好一次，回退修复则守卫点名拒绝。

## 硬约束核对

- 未加宿主 bash / shell / docker socket；脚本只在沙箱跑（`network none`，argv-only）。
- `AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`；两道门 + 每 run acceptance 逐字未动。
- 未新增域实体 / migration / `ResourceType`；工具输出列表只回元数据。
- 两向闭合 / `REVIEW_SCORE` / `panel_rejection` / `NOT_JUDGED` 未动。

## 残余

承接 GOAL 的连续编号：`W-1`…`W-18`（`W-6`/`W-7` 等原样）、**`W-19`/`W-20` 已关闭**、
`W-21`…`W-34`。逐条原文见 GOAL 的「残余」节；本轮新增/变更是：

- `W-19` / `W-20`：**关闭**（读面两格）。
- `W-31` / `W-32`：建档时占用 W-19/W-20 的两条原内容，收口按 EC-06 编号口径**重编**。
- `W-33`：计划缺设计块 ⇒ API 422（无 run、无回边）。
- `W-34`：resume 重摇被拒行（已修，见 F-3）。

## 未覆盖范围

`U-1`…`U-7` 原样承接（树搜索、L2 改动质量、竞品实现、authored 科学质量、远程/HPC、
`git.diff`、成本告警）。

## 声称边界

- `R-1` 不宣称「更聪明」；`R-2` 不宣称评审质量提升；`R-3` 不宣称项目安全。
- `R-4` 不宣称 authored 会成功：12/15 与 14/15 是**单批次读数**，不是保证。
- `R-5` 不宣称修复回路能救回大多数失败：两次修复是**上界内**的观察。

## 复检路径

1. 读 `tools/goal121_closeout_assertions.py`：证据 15 行/分母/两列复算、探针读面、
   修复审计、成本合并、协议声明与 `W-19`/`W-20` 关闭。
2. 读证据 JSON：`columns` / `failure_histogram` / `probes[0].tool_outputs` /
   第 6、8 行的 `iteration_audits` 与 `script_changes`。
3. 跑 `tools/verify_goal121_closeout.py --root . --verdict-only` 与两树入口，
   再对照 `evidence/M0-WITNESS.json` 的终态行。
