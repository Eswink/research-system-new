---
id: PLAN-20261214-129
slug: witness-closeout-and-tier-refresh
title: GOAL-124 子计划 —— 孤儿标记、两枚见证、账目收实、零价集合刷新
status: DONE
created_at: 2026-12-14
updated_at: 2026-12-14
parent_goal: GOAL-20261214-124
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261214-124-witness-closeout-and-tier-refresh.md
memory_entries: []
---

# PLAN-20261214-129

## 背景与靶子

序 92。GOAL-123 的实现是真的（六个提交、复检 PASS、验证器 59/0），但收口没做完：
两枚见证都红、8 个提交未推、CI 零取证。

**根因是一条链**：`M0-WITNESS.in-progress` 里的 `pid 51148` 早已不在（2026-12-02 23:23），
但两处判据只判文件在不在 ⇒ 7 条判据 skip ⇒ m0 见证从未在当前树上重封 ⇒
`goal119` 的旧断言读到 `green: False` ⇒ 记录见证连坐。

**建档实测（file:line）**

| 事实 | 落点 |
| --- | --- |
| 标记里只有 `pid` 与 `head`，无时间戳 | `M0-WITNESS.in-progress` |
| m0 判据只判存在 | `tests/tooling/test_m0_witness_matches_the_tree.py:42-50` |
| 记录判据同样只判存在 | `tests/tooling/test_record_witness_matches_the_tree.py:43,86` |
| 7 条被 skip | `pytest -rs`：`SKIPPED [4]` + `SKIPPED [3]` |
| m0 见证红、非 tip、树变过 | `M0-WITNESS.json` |
| 记录见证红 | `RECORD-WITNESS.json` |
| 台账只到 `130830f7` | GOAL-123 `## CI 台账` |
| 判据点名不存在的刷新工具 | `test_free_model_only_policy.py:208` |
| 夹具 33 条 | `tests/fixtures/free_models_catalog.json` |
| 零价集合当前只有两个 | `zero_price_models()` 断言 `{beam-free, iceman-contributor-free}` |

## 交付面（checkbox）

- [x] EC-01 孤儿标记：pid 存活 + 陈旧判定（两处共用）
- [x] EC-02 两枚见证都绿且都覆盖当前树
- [x] EC-03 账目收实（补 5 提交、不新增豁免、两段式、一次 push、回填 run id）
- [x] EC-04 后端五条复验读数
- [x] EC-05 零价集合实查刷新（含两个新 free、下架逐个点名）
- [x] EC-06 修假修法（写刷新工具或改消息）

## 实施清单

### WP-A 孤儿标记（EC-01，先做）

1. 新增 `tools/witness_marker.py`：
   - `read_marker(path) -> dict | None`（JSON 不可解析 ⇒ `None`）；
   - `pid_alive(pid) -> bool`：Windows 用 `tasklist /FI "PID eq <pid>"`，
     POSIX 用 `os.kill(pid, 0)`（`ProcessLookupError` ⇒ False，`PermissionError` ⇒ True）；
   - `is_stale(path) -> tuple[bool, str]`：返回（是否陈旧, 点名理由）。
     陈旧条件：文件不存在 / JSON 不可解析 / 缺 `pid` / pid 非正整数 / pid 不活。
   - **平台差异必须两平台都跑通**（CI Linux、本地 Windows）。
2. 两处判据改调它：
   - `test_m0_witness_matches_the_tree.py` 的 `_in_progress()`；
   - `test_record_witness_matches_the_tree.py` 的 M0 标记判定。
   陈旧 ⇒ **不 skip**，打印 `忽略陈旧见证标记（pid 已不在）` 并走正常判据路径。
3. 测试（`tests/tooling/test_witness_marker_is_stale.py`）：四臂参数化
   （活 pid / 死 pid / 缺字段 / 不可解析）+ 空真守卫（`witness_marker` 模块必须被两处判据真实 import，
   用 AST 判据，不靠文本包含）。

### WP-B 两枚见证（EC-02）

1. 确认孤儿标记被 WP-A 正确识别为陈旧后，跑 `run_m0_with_witness.py`（16–20 分钟）。
2. 跑 `run_record_witness.py`（2–3 分钟）。
3. 两枚都 `--verify-only` 覆盖成立。
4. **顺序纪律**：记录定稿后再封；封后不再改树（除 record-only 回填）。

### WP-C 账目收实（EC-03）

1. 读 GOAL-123 的台账与 5 个未记账提交，逐条分类 record-only / 非 record-only。
2. 非 record-only 的补进台账（**两段式**：内容提交不写自己的 sha；回填不列自己）。
3. **不得**新增 `_UNTAGGED_EXEMPT`（`5b0cc488`、`e8f62d41` 已一次性登记）。
4. 一次批次 push（只 main）→ 轮询该批 tip 的八 job → 回填 run id 与结论。
5. 验证：`git rev-list --count origin/main..HEAD` 归零；链判据与台账判据同时绿。

### WP-D 后端复验（EC-04）

五条各一条可执行命令 + 读数，落
`.cursor/plans/goals/evidence/GOAL-20261214-124-backend-recheck.json`：

| # | 能力 | 命令形态 |
| --- | --- | --- |
| 1 | 写/执行绑定在会话面且真跑 | 会话绑定表断言 + 一次真实 run（`code_exec_probe_v1`） |
| 2 | 成本读数 | 该 run 的 `GET /runs/{id}/cost`（期望非 `$0.00`） |
| 3 | `artifact_read` 认 digest | 按 `sha256:` 读取一次 |
| 4 | `PAUSED` 恢复 | 采集器 `_settle` 路径或定向判据 |
| 5 | authored 实验 | `authored_experiment_v1` 一次真 run（或既有证据 JSON 复读 + 判据） |

**只复验不重实现**；任一条读不到 ⇒ 点名失败，不写「应该没问题」。
**读数陈旧 vs 能力回归必须分开写**。

### WP-E 零价集合 + 修假修法（EC-05 / EC-06）

1. 新增 `tools/refresh_free_model_catalog.py`：
   - `GET https://opencode.ai/inference/go/v1/models`（走既有 endpoint 策略，不绕）；
   - 复用判据里的 `zero_price_models()` 口径筛零价；
   - 产出与现有夹具**同构**的 JSON（幂等：同输入两次字节相同）；
   - **不写死 live 结果**：把「本次实查到的零价集合」与「夹具」并列打印，便于人工核对。
2. 跑一次刷新 → 核对 diff → 更新 `tests/fixtures/free_models_catalog.json`。
3. 更新 `examples/config/llm_endpoints.yaml` 的 `allow_models`：
   **零价集合 ∪ `AUTHORIZED_PAID_MODELS`**（后者不动）。
4. 更新 `test_free_model_only_policy.py` 的零价集合断言：从「恰为两个」改成「恰为夹具推出的集合」，
   并把**下架的 free** 逐个在注释里点名（`hy4-flash-free` / `hungerg-free` 的 410 先例）。
5. 消息里的假路径：若采用「写工具」方案，原本点名的路径就成立（不再改消息）；
   但仍加一条判据：**判词里提到的 `tools/*.py` 必须存在**。

### WP-F 收口资产（EC-06 的记录面）

`tools/verify_goal124_closeout.py` + `tools/goal124_closeout_assertions.py`；
登记 `_VERIFIERS` 与 `IN_SCOPE`；主文件含 `progress-records-this-goal` 与
`progress-row-names-the-recheck`。

## 验证

```bash
# 每个 cycle
uv run --frozen --no-sync python -B -m pytest tests/tooling tests/loaders -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m ruff format --check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 按压（逐条复原）
# EC-01：活 pid ⇒ 仍 skip；死 pid ⇒ 不 skip 且点名；缺字段 ⇒ 按陈旧
# EC-02：只重封一枚 ⇒ 另一枚覆盖判据红
# EC-05：夹具与 live 不一致 ⇒ 红；加进 allow 不进零价 ⇒ 红
# EC-06：消息里的 tools/*.py 有一个不存在 ⇒ 红

# 见证与收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py --verify-only
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/refresh_free_model_catalog.py
uv run --frozen --no-sync python -B tools/verify_goal124_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal124_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 孤儿标记 + 7 条 skip 的现场 | 链已定界 |
| EV-01 | EC-01 | test | `test_witness_marker_is_stale.py` 四臂 + AST 守卫 | **13 passed**；真实孤儿标记 `pid 51148` 被点名 |
| EV-02 | EC-02 | witness | 两枚见证 `--verify-only` 覆盖成立 | m0 `PASS: profile=m0; 23 deterministic checks`；记录见证 `PASS: record-witness; 5 checks` |
| EV-03 | EC-03 | ledger | `test_goal_commit_chain_reaches_the_ledger.py` | **9 passed**；GOAL-123 台账补记 `e8f62d41`；豁免表仍 6 条；批次推送后回填 run id |
| EV-04 | EC-04 | live | `evidence/GOAL-20261214-124-backend-recheck.json` | 五条全 `ok=true`（成本分「机制生效 / 总额显式不可计量」两读） |
| EV-05 | EC-05 | live | 刷新后的夹具 + live 对拍 | live 37 条 ⇒ 零价 4 个；`RESEARCHOS_LIVE_E2E=1` 下 17 passed；`--check` 字节一致 |
| EV-06 | EC-06 | test | 消息里 `tools/*.py` 全存在 + 刷新工具幂等 | 两条判据绿；夹具重渲染字节相同 |

## 验收条件

- 六条 EC 全 PASS；
- 两枚见证都绿且都覆盖当前树；`git rev-list --count origin/main..HEAD` 归零；
- 零价集合由**实查**推出，下架项逐个点名；`AUTHORIZED_PAID_MODELS` 未动；
- 不新增 `_UNTAGGED_EXEMPT`；不改任何验收门；
- 全量 m0 witness 绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-14：建档。按用户「收口 + 复验 + 模型层」范围；全量打包验证排除。
- 2026-12-14：**DONE**。六条 EC 全 PASS；复检 `RECHECK-20261214-124` = PASS。

## 影响报告

- **Domain/API/schema**：无。只改判据、见证工具、夹具与配置。
- **安全/凭据**：刷新工具读 `GET /models`（出网，走既有端点策略）；不引入新凭据。
- **兼容性/迁移**：零价集合变化会影响允许模型；`AUTHORIZED_PAID_MODELS` 不动。
- **上游版本影响**：无新依赖。
- **如实登记**：零价集合可能变小；后端复验可能是读数陈旧而非能力回归。
- **工程记忆**：无可复用事实——本计划是收口与读数刷新（判据、见证工具、夹具与配置），
  工程事实已由 `RECHECK-20261214-124` 与 GOAL-124 的残余/证据承载，没有新增到需要
  单独入账的跨会话教训（不创建伪记忆）。
