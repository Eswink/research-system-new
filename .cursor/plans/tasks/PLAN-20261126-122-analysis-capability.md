---
id: PLAN-20261126-122
slug: analysis-capability
title: GOAL-117 cycle 4 子计划 —— 分析能力（分析镜像 + 出厂分析脚本 + 五相协议）
status: IN_PROGRESS
created_at: 2026-11-26
updated_at: 2026-11-26
parent_goal: GOAL-20261125-117
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: null
memory_entries:
  - MEM-20261126-245
---

# PLAN-20261126-122

## 背景与靶子

EC-04。外部基准要求 agent **从原始数据**产出结论，而本仓的实验沙盒镜像就是
`python:3.12-slim` —— 没有 numpy / pandas / scipy / matplotlib / h5py ⇒「做一次真实
分析」在结构上不可能。本 cycle 把那三件补齐：**镜像**、**出厂分析脚本**、**五相协议**。

**两条不动的东西**：`AUTHORED_ALLOWED_BY_DEFAULT` 逐字仍 `False`（放行口只有具名 profile
`authored-experiments-v1`）；`REVIEW_SCORE ≥ 0.8` / `panel_rejection()` / `NOT_JUDGED`
五项一行未碰。

## 交付面（checkbox）

- [x] `adapters/execution/sandbox/Dockerfile.analysis` → `research-os-analysis:analysis-v1`
      （基础镜像与 M9 同一 OCI digest；五个依赖精确版本；装完卸载 pip/setuptools/wheel；
      非 root uid 1000）
- [x] `UPSTREAM_COMPONENTS.yaml` + `docs/references/LICENSE_MATRIX.md` 登记（ADOPTED）
- [x] `services/api/executor_wiring.py` 的 `ANALYSIS_IMAGE`（与 `DEFAULT_EXPERIMENT_IMAGE` 分开）
- [x] `examples/experiments/analysis_group_comparison.py`（出厂脚本，进白名单闭集）
- [x] `examples/protocols/analysis_to_report_v1.yaml`（survey → plan → execute → validate → report）
- [x] 五份合约（`analysis_survey` / `analysis_plan` / `analysis_execution` /
      `analysis_validation` / `analysis_report_deliverable`）
- [x] 判据：镜像内容 4 条（真 docker）+ 协议面 5 条（含 AUTHORED 四向）

## 实施清单

### WP-A 镜像与供应链

1. Dockerfile.analysis：pin 基座 + 精确版本依赖 + 冒烟导入 + 卸载包管理器。
2. 登记 upstream pin（含 `dependency_pins`）与许可证矩阵行。
3. 判据：`tests/adapters/execution/test_analysis_image_content.py`（版本逐字等于 pin /
   `python -m pip` 不可用 / uid 1000 / 脚本四件制品）。

### WP-B 协议与合约

1. 五相协议，执行格 pin 镜像与脚本；校验格 `inputs: [execute:metrics]`；报告格用
   **无检索维**的 `analysis_report_deliverable`。
2. 判据：`tests/contracts/test_analysis_to_report_protocol.py`（相序 / pin / 镜像分离 /
   编译零 finding / AUTHORED 四向）。

## 验证

```bash
uv run --frozen --no-sync python -B -m pytest tests/adapters/execution/test_analysis_image_content.py \
  tests/contracts/test_analysis_to_report_protocol.py tests/application/experiments tests/contracts -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-13 | EC-04 | docker | `research-os-analysis:analysis-v1` + 4 条镜像判据 | 4 passed（版本=pin / 无 pip / uid 1000 / 四件制品 n=191） |
| EV-14 | EC-04 | test | `tests/contracts/test_analysis_to_report_protocol.py` | 5 passed（含 AUTHORED 四向） |
| EV-15 | EC-04 | test | `pytest tests/application/experiments tests/contracts` | 867 passed / 72 skipped |

## 验收条件

- 五个依赖版本**逐字等于** `UPSTREAM_COMPONENTS.yaml` 的 pin；
- 镜像里**无**运行期安装途径（`python -m pip` 不可用）；
- `AUTHORED_ALLOWED_BY_DEFAULT is False` 且四向判据全绿；
- 协议编译零 finding，执行格 pin 镜像与脚本。

## 不可复用事实说明

本轮的工程事实已单独记进 `MEM-20261126-245`（确定性相制品要挂 claim）；镜像与协议面
没有超出该条与 GOAL 记录的普适结论。

## 影响报告

- **Domain/API/schema**：无域变更；新增两份出厂协议/合约文档与一个镜像常量。
- **安全/凭据**：镜像**移除包管理器**（运行期无安装途径）；`AUTHORED` 姿态逐字未动。
- **兼容性/迁移**：新增协议与合约，既有协议逐字节不变；无 migration。
- **上游版本影响**：新增 ADOPTED 组件 `research_os_analysis_image`（五个精确依赖），
  升级门禁 `image_rebuild / analysis_stack_smoke / no_runtime_install_path`。

## 状态历史

- 2026-11-26：建档并交付（cycle 4）。如实登记：数据集由脚本在容器内按 seed 生成
  （不是用户数据），五相链尚未端到端跑（`W-10`）。
