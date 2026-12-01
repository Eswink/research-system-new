---
id: RECHECK-20261201-120
slug: live-experiments
title: GOAL-120 收口复检 —— 活实验工具面、authored 实验、成本可读
status: COMPLETED
result: PASS_WITH_WARNINGS
created_at: 2026-12-01
updated_at: 2026-12-01
plan_id: PLAN-20261201-125
parent_goal: GOAL-20261201-120
owners:
  - root-agent
verify_paths:
  - tools/verify_goal120_closeout.py
  - tools/goal120_closeout_assertions.py
  - tools/goal120_live_config.py
  - tools/goal120_run_support.py
  - packages/application/experiments/design_script.py
  - services/api/authored_experiment_support.py
  - services/api/experiment_script_resolution.py
  - adapters/canonical/authoring_write_provider.py
  - adapters/execution/code_exec_provider.py
  - examples/config/pricing.yaml
  - .cursor/plans/goals/evidence/GOAL-20261201-120-authored-live.json
  - .cursor/plans/goals/evidence/GOAL-20261201-120-code-exec-live.json
---

# RECHECK-20261201-120

## 结论

**PASS_WITH_WARNINGS**。

九条 EC 的验收面全部落地，且三条关键读数来自**真实 run**（不是夹具推断）：

- **EC-01 写入工具面**：workspace 端口得到 `write_file`（活动租约 + 相对路径 + 无符号链接
  组件）；会话首次真正持有租约（`AgentSessionSpec.workspace_lease` 被填充，缺租约且策略要求
  ⇒ 装配即拒）；`workspace.write.code` 由独立 `authoring_write` provider 承接并进两个组合根。
  反证：`../x`、`/etc/x`、符号链接、超 256 KiB、无租约各点名拒（定向判据 8 条绿）。
- **EC-02 执行工具面**：`ExecutionSpec.argv` 进域层，docker 后端对 argv **直接以参数数组
  启动**（不经 shell）；`code_exec` provider 只接受 argv，stdout/stderr 各 256 KiB 落 artifact。
  **真实 run**（`code_exec_probe_v1`，对话 id `8ebe462c…`）：模型调用 `code_execute`
  `["python","-c","print('CODE-EXEC-OK')"]`，`state=SUCCEEDED`，`exit_code=0`，
  `tool-output:…:stdout` 内容逐字 `CODE-EXEC-OK`，返回上下文里只有摘要
  （`tool-result:` 里无该串）。容器面另有四条 `requires_docker` 取证：网络 blocked、
  宿主文件不可见、超时被杀、脚本真跑。
- **EC-03 能力-实现 fail-closed**：`check_session_tool_coverage` 对**真的会建会话**的相
  检查会话面每个 provider 是否解析到已实现名；两条生产 preflight 路径注入同一来源的
  集合（仅 `openhands` 基质启用）。真协议正向 + 删一条绑定反向 + 未绑定反向各有判据。
- **EC-04 authored 实验**：计划块 `script_source: authored` + `script_text`（64 KiB 有界、
  不截断、两通道不混）；应用把**同一份字节**写进沙箱，`code_digest = sha256(text)`。
  两道门（显式 allow + 具名 profile）与每 run `accept_authored_experiments` 逐条保留，
  `AUTHORED_ALLOWED_BY_DEFAULT` 仍 `False`。**真实 run**（`authored_experiment_v1`）：
  plan 与 experiment 两相均 `SUCCEEDED`；模型写的 **8,480 字节**排序算法对比脚本在沙箱里
  执行，18 项指标回流，`ExperimentRunSpec.code_digest` = `sha256:fa7a569d…` **等于**正文
  摘要；`metrics` 制品在位。无 acceptance ⇒ 拒冻（定向判据）。
- **EC-05 成本可读**：`PriceEntry.unit_scale` + 出厂 tier 价目（deepseek 0.15/0.6、
  muse 0.1/0.2、free 两族 0，日期 2026-12-01 逐字登记）+ usage 拆 input/output + 同 model
  的 token 估值与中转站货币事实**只计一次**。真实 run 的成本读面：
  `pricing_version=tier-20261201-v1`、`status=PARTIALLY_METERED`、`minor_units=1`（$0.01），
  **不再是 $0.00**。真 run 同时抓到并修掉两个实现缺陷：快照编码丢 `unit_scale`
  （$0.01 曾报成 $12,194.10）与 `SessionToolAction` 未声明 `argv`（模型第一次调用被拒）。
- **EC-06 digest 别名**：`artifact_read` 认 `sha256:<hex>` / 裸 64 hex；1:N 点名全部 id、
  零命中说明「这是摘要不是 id」；按 id 读取的路径未变（三态判据）。
- **EC-07 采集器断点**：每 run 原子落盘 + `--resume` 跳过已完成行（判据：行 1..2 不重调、
  调用恰为 3..15）+ `POST /runs` 非 200 落响应体到 `create_error`。
- **EC-08 收口顺序**：README 与 LOCAL_GATE_PROTOCOL 都写明「记录定稿 → 全量 m0 + witness
  → 翻终态 → 一次批次 push」；`verify_goal120` 的 `ec08-*` 判据钉住这两处文本与台账无
  未回填占位标记。远端 tip 的终态由批次推送后的台账回填与人工核对取证。
- **EC-09 重试默认**：`direction_to_manuscript_v1` 的 `max_iterations` 2→3，最坏相数
  **48 ≤ 64**；协议判据从 36 改 48。依据是 GOAL-119 的同源 A/B（7/15 → 14/15），
  不是拍脑袋。

## 检查结果（命令与读数）

| 面 | 命令 | 读数 |
| --- | --- | --- |
| 收口验证器（当前树） | `uv run … tools/verify_goal120_closeout.py --root . --verdict-only` | 全部 PASS（`SUMMARY failed=0`，见两树证据文件） |
| 两树复检 | `uv run … tools/two_tree_recheck.py --script tools/verify_goal120_closeout.py --root . --base-ref HEAD --verdict-current … --verdict-clean …` | **TWO-TREE PASS**：两树各 `verdicts=95`、`sha256=1f6f6add…` 相同（`identical=True`），见 `evidence/GOAL-20261201-120-two-tree-*.txt` |
| 定向套件 | `pytest tests/application tests/adapters tests/architecture/python tests/contracts tests/loaders tests/api tests/tooling tests/e2e` | 范围内全绿（e2e 411 passed / 25 skipped 的一次全量；后续增量按面复跑） |
| 静态三门 + 规模门 | `ruff check` / `ruff format --check` / `mypy` / `test_python_source_limits.py` | 全绿；新增/搬家模块均在 450 行与 50 行门内 |
| 真实 authored run | `scratch/goal120_authored_live.py --protocol authored_experiment_v1.yaml` | `SUCCEEDED`；两相 SUCCEEDED；code_digest == 正文 sha256；18 metrics；cost 1 minor |
| 真实 code.execute run | `scratch/goal120_authored_live.py --protocol code_exec_probe_v1.yaml --marker CODE-EXEC-OK` | `SUCCEEDED`；`tool-output:…:stdout = CODE-EXEC-OK`；上下文只有摘要 |
| 全量 m0 + witness | `uv run … tools/run_m0_with_witness.py` | 见 `evidence/M0-WITNESS.json`（本轮收口的权威证书） |
| CI（批次 1 → 批次 2） | `git push origin main` 后逐 run 轮询（`scratch/poll_ci_all.sh`，未入库） | 批次 1 tip `d60b5b80` = [46629376582](https://github.com/Eswink/research-system-new/actions/runs/46629376582)：**7/8 success**，`collector-quality` 红（三个 `tests/postgres` 用例建 `data/session-workspaces` 得 `PermissionError` —— Docker 以 root 建 `data/`）→ 修 `ed714a2a`（compose 前预建两个 data 根）→ 批次 2 tip `ed714a2a` = [46633595209](https://github.com/Eswink/research-system-new/actions/runs/46633595209)：**八 job 全 `success`**；Push [46633594512](https://github.com/Eswink/research-system-new/actions/runs/46633594512) 3/3 |

## 残余（承接 GOAL 的连续编号）

- `W-19` 工具输出（`tool-output:` / `tool-result:`）**不进** `/runs/{id}/artifacts` 读面：
  现场只能从 canonical store 取证；读面看不到 stdout/stderr 制品（设计是「只回摘要」，
  但可复检面因此少一格）。
- `W-20` authored 实验的 `code_digest` 不在实验读面（只进 `ExperimentRunSpec` 与审计）；
  现场由 store 读取取证，读面（`GET /runs/{id}/experiments`）没有该字段。
- `W-21` EC-02/EC-04 的 live 取证依赖真实模型遵守提示词（本次两次都遵守）；没有自动化
  的「模型必须调用某工具」判据，重复取证需要再消耗一次真实调用。
- 其余 `W-1`…`W-18` 原样承接（见 GOAL 的「残余」节）。

## 未覆盖范围

`U-1`…`U-6` 原样承接：树搜索/多分支、L2 改动质量、竞品实现细节、authored 实验的科学
质量、远程/HPC 执行面、`git.diff` 工具面均不在本轮射程。

## 声称边界

- `R-1` 不宣称「更聪明」；只给结构事实与同源读数。
- `R-2` 不宣称评审质量提升；`NOT_JUDGED` 五项逐字未动。
- `R-3` 不宣称项目安全：沙箱约束是**限制**，不是安全证明。
- `R-4` 不宣称 authored 实验会成功：本轮的两次 run 是**存在性**取证，不是成功率。

## 复检路径

1. 读 `tools/goal120_closeout_assertions.py` 的九组判据，逐条对照 `verify_goal120` 的 PASS 行。
2. 读两份 live 证据 JSON：`authored-live` 的 `experiment_code_digest_matches_script` 与
   `code-exec-live` 的 `tool_output_marker_hits` / `tool_outputs`。
3. 读 `evidence/M0-WITNESS.json` 的终态行与 `green`，再对照
   `test_m0_witness_matches_the_tree.py` 的覆盖关系。
