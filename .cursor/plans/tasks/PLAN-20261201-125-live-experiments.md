---
id: PLAN-20261201-125
slug: live-experiments
title: GOAL-120 子计划 —— 写/执行工具面、authored 实验、成本可读、收口顺序
status: DONE
created_at: 2026-12-01
updated_at: 2026-12-01
parent_goal: GOAL-20261201-120
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261201-120-live-experiments.md
memory_entries: []
---

# PLAN-20261201-125

## 背景与靶子

序 88。设计背景 `docs/architecture/TOOL_RUNTIME.md` 与 `docs/architecture/SANDBOXED_AUTHORING.md`；
GOAL 见 `../goals/GOAL-20261201-120-live-experiments.md`。

**建档实测（file:line，全部来自代码追踪）**

| 事实 | 落点 |
| --- | --- |
| 会话绑定只读 | `services/api/session_tool_support.py:43-74` |
| 写/执行只有声明 | `examples/config/tool_providers.yaml:8-15`；`policy.yaml:85-91` 已放行（带约束） |
| workspace 端口无写 | `packages/application/ports/workspace_backend.py:22-62`；`file_backend.py:107-229` |
| 会话无租约 | `session_run.py:47-76`；`session_resolution.py:146-179` |
| 容器固定 `/bin/sh -c` | `domain/workspace.py:68-84`；`docker_backend.py:394` |
| 一个 provider 一个工具名 | `session_resolution.py:97-104`；`tool_mapping.py:60-92` |
| 会话约束被丢弃 | `tool_plane/execution.py:98-120` |
| lease 约束只过形状 | `constraint_table.py:60-62` |
| 实验沙箱独立 workspace | `experiment_support.py:61-63`、`:313-338` |
| 脚本正文可走计划块 | `design_from_plan.py:108-133`；`result_handler.py:80-101,259-276` |
| `code_digest` 从不设置 | `experiments/types.py:37`；`experiment_support.py:343-392` |
| 价目空表 | `examples/config/pricing.yaml:14-18`；`application/cost/pricing.py:31-50` |
| tokens 已有记录面 | `session_builder.py:205-222` → `usage_mapping.py:107-125` |
| 采集器只结尾写 | `tools/goal119_completion_ab.py:410` |

## 交付面（checkbox）

- [x] EC-01 `workspace.write.code`（端口写 + 租约 + 前缀 + 上限）
- [x] EC-02 `code.execute`（argv、无 shell、沙箱、上限、artifact_refs）
- [x] EC-03 能力-实现 fail-closed（preflight；工具面约束随 EC-02 收口）
- [x] EC-04 authored 实验（计划块 `script_text` + `code_digest`）
- [x] EC-05 成本可读（`PricingTable` + `unit_scale` + 拆 token）
- [x] EC-06 `artifact_read` 认 digest（1:N fail-closed）
- [x] EC-07 采集器断点 + `create_error`
- [x] EC-08 收口顺序（先终态再 push）
- [x] EC-09 `max_iterations` 2 → 3（最坏 48）

## 实施清单

### WP-A 能力-实现 fail-closed（EC-03，先做）

1. `packages/application/preflight/checks.py` 新增 `check_session_tool_coverage(plan, context)`，
   在 `_resource_checks`（`preflight.py:73-86`）里与 `check_tools` 并列调用。
2. `PreflightContext`（`ports/resource_catalog.py:119-144`）加可选「已实现的会话工具名集合」；
   两个生产构造点填：`services/api/run_execution.py:157`、`services/api/team_support.py:41`
   （application 不能 import services）。
3. 判定：对每个 SESSION 相（`session_resolution.py:61-113`）的 `ToolRequirement`，要求
   该能力的绑定（`SessionToolBinding.tool_name`）在已实现集合里；否则
   `PreflightFindingCode.TOOL_UNAVAILABLE`，subject `phase:<id>`。
4. 实现新工具后，把 `tests/architecture/python/test_capability_coverage_is_implemented.py:136-157`
   的「由 adapter 承担」条目删掉对应项（`workspace.write.code` / `code.execute`），
   并让 `_read_provider_tools`（`:184-196`）认识新的 provider surface。
5. 测试：删绑定 ⇒ 红且点名；只声明不实现 ⇒ 红；齐全 ⇒ 绿。

### WP-B 写入工具面（EC-01）

1. **端口先有写**：`packages/application/ports/workspace_backend.py` 加
   `write_file(lease_id, relative_path, content: bytes) -> str`（返回 digest）；
   `adapters/workspace/file_backend.py` 与 `adapters/fakes/workspace_backend.py` 各实现。
2. **租约事实先接通**：`AgentSessionSpec.workspace_lease` 在
   `session_run.py:47-76` / `session_resolution.py:146-179` 里按 run 的工作区填充；
   没有租约 ⇒ 会话装配即点名拒（而不是等工具调用）。
3. **约束**：`constraint_table.py` 加 `lease_violations(lease, path, size, max_bytes)`；
   `ENFORCED_KEYS` 保持不动（实验边界仍没有租约事实），由写工具自己调。
   路径：`path_prefix`、`..`、绝对路径、符号链接（复用 `file_backend.py:279-288` 的拒绝）、
   `write_scopes` 成员、大小上限（默认 256 KiB，可由 policy 收紧）。
4. **provider**：新 `adapters/canonical/authoring_write_provider.py`（保持 `read_provider.py`
   在 450 行内），工具 id `workspace_write`，能力名 `workspace.write.code`；
   `services/api/session_tool_support.py` 的 `DEFAULT_SESSION_TOOL_BINDINGS` 加
   `("workspace.write.code", "<新 provider id>", "workspace_write")`；
   `_provider_instances` 映射（`:237-241`）接新实例；`tool_providers.yaml` 加 provider 块
   （capabilities 精确到 `workspace.write.code`，`effect_class: EXECUTE`）。
5. **绑定是 1:1**：写与执行必须是两个 provider id（`session_resolution.py:97-104`）。
6. 测试：`test_session_write_tool.py`（正向 + `../` / 绝对 / 符号链接 / 无租约 / 超上限）；
   扩展 `test_session_tool_face_is_usable.py` 让模型看得见 `path` / `content`。

### WP-C 执行工具面（EC-02）

1. `packages/domain/workspace.py` 的 `ExecutionSpec` 加 `argv: tuple[str, ...] | None = None`
   （缺省 `None` ⇒ 逐字保留 `command` 语义）；`adapters/execution/docker_backend.py:394`
   分支：`argv` 非空 ⇒ `container.exec_run(argv, ...)`（不经 shell），否则走既有
   `["/bin/sh","-c",command]`。
2. 新 provider（与写不同 id），工具 id `code_execute`，能力名 `code.execute`；
   参数 `{argv: list[str], cwd?: str, timeout_seconds?: int}`；字符串命令点名拒。
3. 沙箱参数：`network none`、`CapDrop ALL`、`no-new-privileges`、readonly rootfs、tmpfs、
   CPU/memory/pids caps（复用 `docker_backend.py:369-379`）；`timeout = min(requested, 1800)`；
   `resource_profile="small"`（`profiles.py:76-80`）。
4. 结果：stdout/stderr 落 `artifact_refs`（每段 256 KiB 上限，超出截断并标注），
   上下文只回 summary（`TOOL_RUNTIME.md` §7）。
5. 测试：`test_session_exec_tool.py`（argv 生效、字符串拒、网络失败、宿主路径不可见、
   超时、大输出 spill）；AST 判据 `test_tool_plane_boundary.py` 加「无 `shell=True`」。

### WP-D authored 实验（EC-04）

1. `packages/application/experiments/design_script.py` 加 `SCRIPT_TEXT_KEY = "script_text"`
   与 `declared_authored_script(design, *, where)`：返回 `(text, sha256)`；空 / 超界 / 非字符串
   点名拒；`script_source: authored` 时必须给 `script_text`，给 `script` 路径则点名拒
   （两个通道不混）。
2. `services/api/experiment_support.py`：
   - `SandboxExperimentAssembly` 加 `authored_text` / `authored_digest` / `authored_profile`；
   - `_governed_executor`（`:313-338`）：authored ⇒ 把 bytes 写到 `root/experiment.py`
     （替换 `copyfile`），并先调 `script_authority.check_constraints`（`sandboxed=True`、
     `write_path`、`requested_seconds`）；
   - `_request_builder`（`:343-392`）：设 `code_digest = sha256(text)`；
   - 只在 authored 分支传 `authored_allowed=True`；profile 从
     `services/api/settings.py:74-89,159` 读 `authored_safety_profile` 并透传。
3. `packages/application/experiments/governed.py:121-166` 的
   `_enforce_constraints`：`sandbox_required: true` 时**必须**传 `sandboxed=True`（不是
   「显式为 False 才判」）；`path_prefix` 在 authored 面用 `experiment.py` 的固定名判定。
4. 计划块：`examples/contracts/task_contracts.yaml:571-619` 文档化
   `script_source: "authored"` + 有界 `script_text`；实际读取走
   `design_from_plan.py:108-133` 的既有路径。
5. 测试：扩展 `test_authored_profile.py`（文本/digest/边界）、
   `test_experiment_script_comes_from_the_plan.py`（authored 块 → 字节 → 一次执行 → metrics）；
   `requires_docker` e2e（`code_digest == sha256(text)`）；反证：无 profile / 无 acceptance ⇒ 拒。

### WP-E 成本可读（EC-05）

1. `packages/application/cost/pricing.py:31-46` 的 `PriceEntry` 加 `unit_scale: int = 1`
   （整数 minor-per-token 表示不了 0.15 USD/M）；同步 `schemas/pricing-table.schema.json`
   与 `adapters/contracts/pricing_loaders.py:21-30`。
2. `examples/config/pricing.yaml` 从 `unpriced_v1` 空表改成带四行（只列**当前 tier** 的四个
   `model_name`，退役的两个不填）：`beam-free` 0、`iceman-contributor-free` 0、
   `deepseek-v4.1-flash` 0.15/0.6、`muse-spark-1.3-contributor` 0.1/0.2；
   以 `ModelDefinition.id` 为键（`projection.py:47-56`）。
3. `adapters/openhands/usage_mapping.py:107-125`：把聚合 token 拆成 `input-tokens` /
   `output-tokens` 两项（`pricing.py:94-109` 按 unit 精确匹配）。
4. **不双计**：既有 `accumulated_cost → MODEL_COST`（`:87-96`）与 token 计价二选一
   （有价目 ⇒ 记 token；无价目 ⇒ 记 `MODEL_COST` 或 `UNKNOWN`，不得同时求和）。
5. 读面：一次真实 run 的 tokens / cost 可从既有 cost 读面取回；价目快照按 run 冻结
   （`preflight.py:49-53,232-243`）。
6. 测试：`test_pricing_snapshot_freeze.py`、`test_cost_projection.py` 扩展未定价 ⇒ UNKNOWN；
   反证：未定价记 0 / 双计 ⇒ 红。

### WP-F artifact_read digest（EC-06）

1. `adapters/canonical/read_provider.py:154-181`：`sha256:` 前缀 ⇒ 用
   `list_refs()`（`:408-416` 已有同形扫描）按 digest 匹配。
2. **1:N fail-closed**：0 个 ⇒ 「digest 不在 canonical store」；>1 个 ⇒ 点名全部 id，
   让调用方用 id 重试；不得挑第一个。
3. 未知 digest 的另一半：若值像 digest（`sha256:` / 64 hex）但查不到，错误里点名
   「这是内容摘要，不是 artifact id」。
4. 测试：唯一 / 重复 / 未知三态；反证：重复时返回第一个 ⇒ 红。

### WP-G 采集器（EC-07）

1. `tools/goal119_completion_ab.py` → `tools/goal120_live_experiments.py`：
   `--resume`（读已有 JSON，跳过完成行）、每 run 完成即原子追加（tmp+rename）、
   `create_error` 落响应体（截断 2000 字符）。
2. 登记 `IN_SCOPE`（`tests/tooling/test_tooling_scripts_meet_product_gates.py`）。
3. 测试：`test_collector_resumes.py`（fixture 上从 index 3 继续、不重跑 1..2；422 有正文）。

### WP-H 收口顺序 + 重试默认（EC-08 / EC-09）

1. `.cursor/plans/goals/README.md` 与 `docs/architecture/LOCAL_GATE_PROTOCOL.md`：
   收口顺序改为「先终态 + 复检定稿 → 再 push」；push 后只允许 record-only 追加 run id。
2. `examples/protocols/direction_to_manuscript_v1.yaml:348-351`：`max_iterations: 3`。
3. `tests/contracts/test_direction_to_manuscript_protocol.py:137-138`：36 → 48。
4. 判据：`worst_case_phases == 48 ≤ 64`；反证：改默认无 A/B 证据 ⇒ 红。

### WP-I 收口（EC-09 的收口部分）

1. `tools/verify_goal120_closeout.py` + `tools/goal120_closeout_assertions.py`；
   主文件含 `progress-records-this-goal` 与 `progress-row-names-the-recheck`。
2. 登记 `_VERIFIERS`（`tests/tooling/test_closeout_verifiers_run_their_own_assertions.py`）
   与 `IN_SCOPE`。
3. 记录定稿 → 全量 m0 + witness → **翻终态** → 一次批次 push（含 119 的 3 个未推与
   本轮修复批）→ 轮询 tip 八 job → 回填结论 + run id → 两树 `sha256`。

## 验证

```bash
# 每个 cycle（本地，分钟级）
uv run --frozen --no-sync python -B -m pytest \
  tests/adapters/openhands tests/application/preflight \
  tests/application/experiments tests/contracts -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 按压（逐条复原）
# EC-01：../ / 绝对路径 / 符号链接 / 无租约 / 超上限 ⇒ 各自点名拒
# EC-02：字符串命令拒；容器内网络失败；宿主路径不可见；超时被杀
# EC-03：删绑定 ⇒ 预检红并点名
# EC-04：无 profile / 无 acceptance ⇒ 拒；`code_digest` 等于正文摘要
# EC-05：未定价 ⇒ UNKNOWN；tokens/cost 不双计
# EC-06：重复 digest ⇒ 点名多个 id
# EC-07：--resume 从 index 3 继续，不重跑 1..2

# 一次真实 run（EC-04/EC-05）
# plan 块产脚本 → 沙箱执行 → metrics + tokens/cost 可读

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/verify_goal120_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal120_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 三条代码追踪（工具面 / authored / 价目） | 实现通道已修正 |
| EV-01 | EC-01 | test | `test_session_write_tool.py` + `test_file_backend.py::TestWriteFile` + `test_authoring_write_is_wired_in_the_product_roots.py` | 8 passed；写面接线与拒绝面全绿 |
| EV-02 | EC-02 | test+live | `test_session_exec_tool.py` + AST 门 + `GOAL-20261201-120-code-exec-live.json` | 10 条 + 4 条真容器；真 run stdout 制品命中 `CODE-EXEC-OK` |
| EV-03 | EC-03 | test | `test_preflight_session_tool_bindings.py` | 8 passed；真协议正向 + 删绑定反向 |
| EV-04 | EC-04 | live | `GOAL-20261201-120-authored-live.json` | `SUCCEEDED`；8,480 字节脚本；18 metrics；`code_digest == sha256(正文)` |
| EV-05 | EC-05 | test/live | `test_pricing_snapshot_freeze.py` + 真 run 读数 | 快照往返保 `unit_scale`；真 run `PARTIALLY_METERED` / 1 minor |
| EV-06 | EC-06 | test | 唯一 / 重复 / 未知 digest 三态 | 5 条全绿 |
| EV-07 | EC-07 | test | `test_collector_resumes.py` | 3 条全绿（1..2 不重调、422 有正文） |
| EV-08 | EC-08 | doc+ledger | README + LOCAL_GATE_PROTOCOL + 远端 tip 终态 | 文档判据绿；远端 tip 由批次推送后台账回填 |
| EV-09 | EC-09 | test | 协议判据 48；真 run 迭代上界 3 | 协议判据绿；A/B 证据在 `GOAL-20261130-119-ab-iter{2,3}.json` |
| EV-10 | 收口 | verifier | `tools/verify_goal120_closeout.py` | 0 FAIL（两树复检 `failed=0`） |

## 验收条件

- 九条 EC 全 PASS；
- 写/执行工具的能力名、policy 约束、沙箱参数三面逐字一致；
- `AUTHORED_ALLOWED_BY_DEFAULT=False`、`AUTHORED_SAFETY_PROFILE`、`shipped` 缺省逐字不变；
- 价目只计一次（tokens 或 `MODEL_COST` 二选一），未定价 ⇒ `UNKNOWN`；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态且台账有结论与 run id。

## 工程记忆

- 无可复用事实：本计划的运行事实全部记录于 `RECHECK-20261201-120` 与 GOAL-120 的
  断言集/证据文件；写/执行工具面的结构事实已由代码 + 回归判据承载，不再单独写
  `.cursor/memory/`（不创建伪记忆）。

## 状态历史

- 2026-12-01：CI 收口：批次 1（tip `d60b5b80`）7/8，`collector-quality` 因 Docker 以 root 建 `data/` 而红（三个 `tests/postgres` 用例）；`ed714a2a` 在 compose 前预建 `data/otel` 与 `data/session-workspaces` 后，批次 2 **八 job 全 `success`**。台账已逐提交回填 run id 与结论。
- 2026-12-01：收口前门禁修复（cycle 10，`2db8c298`、`2b3f7865`）：首次全量 m0 的 5 项红（lint / format / mypy / m2 审计 / 隐私出口普查分类）逐条修掉；格式化后的 tooling 射程清单压回 450 行；定向 106 + 1551 passed、三门全绿；随后重跑全量 m0 + witness 复封。
- 2026-12-01：建档。按用户五项拍板 + 三条代码追踪修正实现通道（authored 走计划块；
  写工具需先补端口与租约；`argv` 需进 `ExecutionSpec`；价目复用既有 `PricingTable`）。

## 影响报告

- **Domain/API/schema**：`ExecutionSpec.argv`（域值对象新可选字段，缺省不改既有语义）；
  `PriceEntry.unit_scale`（成本 schema 扩展）；`PreflightContext` 新可选项。
  **无 migration、无新域实体**。
- **安全/凭据**：新增两个 EXECUTE 工具面；沙箱参数沿用既有 `network none` / `CapDrop ALL` /
  `no-new-privileges` / readonly rootfs；策略仍是 `default_effect: DENY` + 具名约束。
- **兼容性/迁移**：旧协议不声明写/执行 ⇒ 会话面逐字不变；旧实验请求无 `script_text` ⇒
  走 `shipped`；旧价目空表 ⇒ `UNKNOWN`（不是 0）。
- **上游版本影响**：无新依赖；价目随上游漂（`W-18`）。
- **如实登记**：authored 实验可能失败；沙箱约束是限制不是安全证明；`git.diff` 不放开。
