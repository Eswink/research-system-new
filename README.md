# Research OS Cursor Engineering Framework v0.4.0

本仓库是 Research OS 的 **system specification + Cursor project engineering framework**。

当前仓库统一版本：`0.4.0`，唯一来源为根 `VERSION`。

## 定位 / 许可 / 边界

**定位**：Research OS 是一个**科研 Agent 的控制面**——把「方向 → 问题 → 检索 → 创新点 →
立题 → 实验 → 评审 → 手稿 → 编辑 → 改稿 → 投稿包 → 报告」做成**可冻结、可复检、可审计**
的协议链，而不是一次性的聊天产物。它不追求生成更像论文的文本；它把「谁产出了什么、
依据是什么、能不能复检」变成结构事实。

**许可：AGPL-3.0**（全文见根 [LICENSE](LICENSE)）。这是**有意的强 copyleft 选择**，不是
默认值：

- **网络服务化后果**（AGPL §13）：任何把本仓库（或其修改版）作为**网络服务**提供给他人
  的人，**必须**向该服务的用户提供**对应源码**。把本仓做成 SaaS 而不开源是被许可禁止的。
- 企业**闭源分发 / 内部白嫖**同样被禁止；要绕开只有一条路——不使用本软件。
- 本仓**不会**把许可换成更宽松的条款（MIT / Apache-2.0 之类）；这属于对外承诺，不是
  可按需调整的配置。

**边界**（权威文本是 `docs/product/PRD.md` §8，这里是同一份声称边界的摘要）：

1. `NOT_JUDGED` 五项**全部未判**：引用是否支持该句、论证是否成立、方法学是否合适、引用
   是否充分、文风 / 可读性 / 语法。
2. 引用**充分性阈值**全为 `None`：有读数 ≠ 判了「充分」。
3. **无全文**：检索只有元数据与摘要，References 不是文献综述。
4. **无视觉**：模型不能读自己产出的图。
5. **单用户**：无租户隔离、无 RBAC、无 BOLA/BFLA；**读面永不认证**。
6. **不宣称项目安全**（`R-M1` 未收口）。
7. **不宣称 exactly-once**：任务分发是 at-least-once + 幂等 + 去重。
8. **模型可重复配置 ≠ 完全可复现**：中转站可能在同一个 Model ID 后替换真实模型，运行时
   指纹因此可能只是 `NOT_VERIFIED`。
9. **外部对照未经实测**：对手能力来自其公开页面，局限是它们自己承认的。

另外两条本仓一贯的口径：**不宣称达到论文水平**（外部基准 `> 50` 才算，本仓读数见
`docs/benchmarks/RESEARCHCLAWBENCH.md`）；**不宣称假设质量**（假设发散只判结构：
候选数、证据链接、排序）。

**仓库 description（GitHub 设置项，本仓不自作远端修改）**：

> Research OS — a verifiable research-agent control plane: frozen protocols, evidence chain,
> dual-model review, and a reproducibility audit for every run. AGPL-3.0.

这段文本需要**手动**填进 GitHub 仓库设置页的 Description 字段；本仓的 CI 不读写远端仓库
元数据，因此它在这里只是一份可复制的声明，不是自动生效的配置。

## 产品边界

Research OS 保持：

```text
User LLM Relay = Base URL + API Key + Model ID
```

并保持：

- 每个 Agent 独立配置模型；
- Role 与 Agent 分离；
- OpenHands Native 作为 MVP 通用 Agent Runtime；
- Tool / Skill / Capability 独立；
- MCP / REST Research Tools 独立于 LLM Relay；
- Workspace / Sandbox / Evidence / Evaluation / RunManifest 由 Research OS 控制。

## Cursor 工程层

```text
AGENTS.md             跨工具工程契约
.cursor/rules/        稳定、作用域化约束
.cursor/skills/       可重复工程流程
.cursor/agents/       独立上下文的专业子代理
.cursor/hooks.json    机器观测与防护
.cursor/knowledge/    Cursor 官方规范、caveat 与工程证据
.cursor/learning/     受控经验提案与回放
.cursor/plans/        项目计划与证据
.cursor/memory/       已验证仓库工程经验
```

## Subagent 原则

Subagent **不是每个任务必需**。只有并行调查、独立验证或明显可分离工作流有收益时才委派。

一次并行委派波次中：

```text
child subagents < 4
```

即最多 3 个并行子代理。

这不是“整个用户任务累计只能创建 3 个”。前一波完成并被根代理整合后，如果仍有新的独立必要工作，可以启动下一波。

子代理禁止继续创建子代理，避免调用树失控。

## Cursor 工程规范

- Project Rules 使用 `.cursor/rules/*.mdc`。
- Skills 使用 `<skill>/SKILL.md`，只在相关时加载。
- Custom Subagents 放在 workspace root 的 `.cursor/agents/*.md`。
- Hooks 用于机器级观测/阻断，但不是 OS Sandbox。
- MCP 是外部工具/数据连接边界，不替代产品 Capability/Policy。

## Cursor Runtime

完整治理 profile 以 IDE/local 为主验证目标。Cloud Agent 的 Hook 支持面不同；敏感 MCP/credential 工作流必须使用等价 Cloud/Enterprise 或 Research OS 产品安全控制。

## 当前工程状态

```text
Foundation / Executable Research Kernel（M0-M7 含 M5R）= completed
MVP 能力平面（M8-M11）= completed（2026-08-15）
Post-M7 产品能力（M12-M17）= completed（M17 真实单卡 GPU 全链 VERIFIED，2026-09-02）
SI-1 Personal Scale Integration Review = PASS（2026-09-02）
PA-1 Personal Production Acceptance = PASS（2026-09-03）
PA-1R Independent Personal Production Re-audit = PASS（2026-09-06）
Personal Production Baseline = COMPLETE；固定 Milestone 主线暂停
M18/M19 = DEFERRED；HPC Track 未激活，当前无真实 multi-GPU/multi-node/Slurm/HPC 环境
```

M0-M11（含 M5R）全部完成，真实完成顺序为
`M0 → M1 → M3 → M2 → M4 → M5 → M5R → M6 → M7 → M8 → M9 → M10 → M11`
（M3 先于 M2：M2 Preflight 消费 M3 Model Relay 产物；M8-M11 为 M7 后
并行组 1）。完整完成矩阵见
[docs/roadmap/COMPLETION_MATRIX_M0_M11.md](docs/roadmap/COMPLETION_MATRIX_M0_M11.md)
（唯一权威），集成里程碑记录见
[docs/roadmap/M7_COMPLETION_RECORD.md](docs/roadmap/M7_COMPLETION_RECORD.md)、
[M8_COMPLETION_RECORD.md](docs/roadmap/M8_COMPLETION_RECORD.md)、
[M9_COMPLETION_RECORD.md](docs/roadmap/M9_COMPLETION_RECORD.md)、
[M10_COMPLETION_RECORD.md](docs/roadmap/M10_COMPLETION_RECORD.md)、
[M11_COMPLETION_RECORD.md](docs/roadmap/M11_COMPLETION_RECORD.md)、
[M12_R1_COMPLETION_RECORD.md](docs/roadmap/M12_R1_COMPLETION_RECORD.md)、
[M13_R1_COMPLETION_RECORD.md](docs/roadmap/M13_R1_COMPLETION_RECORD.md)。

当前已落地：

- `packages/domain/`（37 模块）Domain Kernel：实体/值对象/枚举/状态机/
  RunManifest+digest/UsageLedger/experiments/reproducibility/eval 契约；
- `packages/application/`（protocol_compile / preflight / model_relay /
  policy / ports / run_orchestration / tool_plane / skill_registry /
  experiments / evidence / memory / evaluation）use cases +
  17 inward-owned Ports；
- `adapters/`（contracts loaders / fakes / relay / openhands / sqlite /
  mcp / execution / workspace / index / cli）——OpenHandsRuntimeAdapter
  （openhands-sdk v1.42.0，pin 于 `UPSTREAM_COMPONENTS.yaml` 与 revision
  lock）、SQLite 持久化、MCP ToolProvider（mcp 1.29.0）、容器实验执行
  （docker-py 7.2.0）、EvidenceLedger/RetrievalIndex Fake+InMemory、
  Eval Gate CLI；
- `tests/`（domain / application / adapters / contracts / e2e /
  evals / architecture）——E2E 垂直切片含故障注入矩阵 F-01..F-12，
  M11 Evaluation Plane deterministic gates（CI eval-gate job，离线无
  LLM）。

M8-M17、SI-1、PA-1 与 PA-1R 已完成；PA-1R 的既有独立复审于
2026-09-06 判定 PASS。Research OS 现进入
[Usage-driven Development](docs/roadmap/USAGE_DRIVEN_IMPROVEMENT_TEMPLATE.md)：
等待真实使用问题或机会，先进入 Plan Mode，再执行一次最小范围改进。固定
Milestone 主线保持暂停；M18/M19 与 HPC Track 仅在
[权威路线](docs/roadmap/MILESTONES.md)定义的正式条件满足后发起重新立项评估，
不会自动开工。当前单卡 GPU 证据不得外推为 physically-remote、multi-GPU、
multi-node、Slurm 或 HPC 支持。已完成事项、Remaining Technical Debt 与候选能力
映射见 `BACKLOG.md`。

## 自托管安装

`infra/compose/selfhost.yaml` + `infra/selfhost/install.sh` 是本仓的**自托管交付面**（与
`infra/compose/research-validation.yaml` 的验证栈分开：验证栈刻意 internal-only，本栈额外
提供出网腿与可写工作区）。它**不**新建应用镜像——复用既有的
`infra/docker/research/Dockerfile.python` / `Dockerfile.console` / `Dockerfile.postgres`。

**声称收窄（如实登记）**：本栈保证「装得起来 + 文档可信」，**不含**干净机器从零跑通的
全量打包验证；也不保证任何项目安全（见上文边界）。

### 前置

- Docker Engine 23+ 或 Docker Desktop（含 `docker buildx`）；
- Docker Compose **v2.20+**（`docker compose version`；v1 的 `docker-compose` 不支持 `--wait`）；
- 约 **10 GB** 空闲磁盘（镜像 + 卷）；
- 宿主 `127.0.0.1` 上 `8000` / `5173` / `15432` / `4318` 空闲（可用
  `RESEARCHOS_*_HOST_PORT` 改）；
- 一个 LLM 中转站的 API key（`OPENAI_COMPATIBLE`，填进 `LLM_MAIN_KEY`）。

### 三步启动

```bash
# ① 环境文件：可读模板；也可以直接跑 ②，脚本会差量生成
cp .env.selfhost.example .env.selfhost

# ② 装：依赖检查 → 差量写 .env.selfhost（mode 600）→ docker compose up -d --wait
LLM_MAIN_KEY=sk-... bash infra/selfhost/install.sh
#    只预演不落地：bash infra/selfhost/install.sh --dry-run
#    重跑安全：已存在的 .env.selfhost 值不会被覆盖（--force 才重写）

# ③ 打开
open http://127.0.0.1:5173          # macOS；Linux 用 xdg-open
```

**Windows 原生（PowerShell，不是 WSL）**：同一份键集、同退出码语义（0 成功 / 1 失败 /
2 未知参数）、同幂等纪律。需要 PowerShell 7（`pwsh`）：

```powershell
# 只预演（不写文件、不启动）
pwsh infra/selfhost/install.ps1 -DryRun
# 安装（LLM key 走环境变量；凭据只进 .env.selfhost，不打印值）
$env:LLM_MAIN_KEY = "sk-..."
pwsh infra/selfhost/install.ps1
# 重写已有文件（会换掉 token 与 LLM key）：pwsh infra/selfhost/install.ps1 -Force
```

两个脚本的键集由 `tests/tooling/test_selfhost_installer_parity.py` 逐键对拍；缺
`LLM_MAIN_KEY` 时两者都**拒绝启动**（不伪造 key）。

脚本**幂等**：第二次运行不会覆盖已有的 `RESEARCHOS_CONTROL_PLANE_TOKEN` / `LLM_MAIN_KEY` /
PG 密码，也不会重建卷。停止与其它命令（**必须带同一个 `-f`**）：

```bash
docker compose --env-file .env.selfhost -f infra/compose/selfhost.yaml down    # 加速 -v 会删数据卷
docker compose --env-file .env.selfhost -f infra/compose/selfhost.yaml ps
```

自托管栈放在 `infra/compose/` 而不是仓库根：`tests/tooling/test_repository_root_layout.py`
是既有卫生门（根目录只留白名单 YAML、不许 `docker-compose*.yml`），本栈遵守它。

### 必填配置

| 键 | 作用 | 备注 |
| --- | --- | --- |
| `RESEARCHOS_CONTROL_PLANE_TOKEN` | **写面**认证（`POST`/`PATCH`/`PUT`/`DELETE` 要 `Authorization: Bearer`） | 读面不认证（既有设计）；脚本随机生成 |
| `LLM_MAIN_KEY` | 中转站凭据（`llm_endpoints.yaml` 的 `credential_ref`） | 空值脚本**拒绝启动**，不伪造 |
| `RESEARCHOS_POSTGRES_PASSWORD` | PostgreSQL 密码 | 脚本生成 URL-safe 随机串（含 `@`/`:`/`/` 会破坏 DSN） |
| `WORKER_ENROLLMENT_SECRET` | worker ↔ gateway 注册密钥 | worker 进程**不**拿 PG / LLM 凭据 |

可选：`RESEARCHOS_IMAGE_TAG`、`RESEARCHOS_API_HOST_PORT`（默认 8000）、
`RESEARCHOS_CONSOLE_HOST_PORT`（5173）、`RESEARCHOS_POSTGRES_HOST_PORT`（15432）、
`RESEARCHOS_OTEL_HOST_PORT`（4318）、`RESEARCHOS_OTEL_ENABLED`。

**与 `.env.example` 的区别**（两个文件不能互相替代）：`.env.example` 是开发者的操作清单，
它的 DSN 写死宿主 `127.0.0.1:15432`，照抄进容器会连不上 `postgres:5432`；本栈的 app 服务
用 container 网络里的 DSN，宿主端口只给 `127.0.0.1` 上的外部工具用。

### 常见故障

| 现象 | 原因与处置 |
| --- | --- |
| `ports already in use` | 宿主端口被占；`ss -ltnp` 找出进程，或设 `RESEARCHOS_*_HOST_PORT` |
| `password authentication failed for user "research_os"` | `research_os_postgres` 卷是用**旧的**密码初始化的；`docker compose down -v` 重来（会删数据），或把卷里的密码改回 `.env.selfhost` 的值 |
| `Permission denied: /var/lib/research-os/workspaces` | 卷被别的进程以 root 初始化过；`docker compose down -v` 让镜像层里的属主生效（`Dockerfile.python` 预建该目录） |
| 模型请求超时 / DNS 失败 | `api` 必须挂 `research_egress`；`docker network inspect research-os-selfhost_research_egress` 确认，且中转站域名可解析 |
| 写接口 401 | 缺 `Authorization: Bearer $RESEARCHOS_CONTROL_PLANE_TOKEN`（读接口不需要） |

### 安全边界（必读）

- **默认只绑 loopback**：所有发布端口都是 `127.0.0.1:`。改成 `0.0.0.0` 等于把控制面与
  凭据暴露到网络——那不是受支持的配置。
- **出网只到中转站域名**：`api` 是唯一挂 `research_egress` 的服务，它因此可以到配置的
  `base_url`。**注意**：进程内还没有按 `network_domains` 的出口白名单（后续项），
  所以「只出到中转站」目前是部署面 + 文档承诺，不是内核强制。
- **控制面 token 在 `docker inspect` 可见**：它经环境变量进容器。轮换 = 改
  `.env.selfhost` 里那一行并 `docker compose up -d`。
- **凭据不进镜像**：`LLM_MAIN_KEY` / PG 密码 / token 只在 `.env.selfhost`（gitignored，
  mode 600）；`.dockerignore` 排除 `.env*`。构建时不要用 `--build-arg` 传凭据。
- **Docker socket 不挂进 compose**（`docker.sock` 零命中）：挂 socket ≈ 容器内 root。
  真实 worker 走宿主 Docker，compose 里的 `worker` 用确定性验证后端。
- **AGPL-3.0 §13 义务**：把本仓作为网络服务提供给别人，**必须**向该服务的用户提供对应源码
  （见上文「定位 / 许可 / 边界」）。
- 判据：`tests/tooling/test_selfhost_delivery.py` 钉住上述结构（egress 只挂 `api`、
  端口只绑 loopback、workspace 卷与变量同名、安装脚本幂等）。

## 开发入口

1. `AGENTS.md`
2. `.cursor/README.md`
3. `docs/INDEX.md`
4. `docs/PRODUCT.md`
5. `docs/roadmap/COMPLETION_MATRIX_M0_M11.md`
6. `docs/roadmap/MILESTONES.md`（Post-M7 Roadmap）
7. `docs/architecture/SYSTEM_ARCHITECTURE.md`
8. `docs/architecture/DOMAIN_MODEL.md`
9. `.cursor/knowledge/INDEX.md`
10. `BACKLOG.md`

## 校验

首次准备或锁文件变更后，先同步冻结环境：

### POSIX shell

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
uv lock --check
uv sync --frozen --dev
pnpm install --frozen-lockfile
uv run --frozen --no-sync python -B .cursor/skills/cursor-framework-check/scripts/run_all_checks.py --profile m0 --keep-going
# 可选 GNU Make convenience：make bootstrap && make validate-all
```

### PowerShell

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
uv lock --check
uv sync --frozen --dev
pnpm install --frozen-lockfile
uv run --frozen --no-sync python -B .cursor/skills/cursor-framework-check/scripts/run_all_checks.py --profile m0 --keep-going
```

可用 `--profile framework`、`--profile python` 或 `--profile typescript` 单独定位失败。聚合入口只执行确定性校验与 eval，不安装依赖，也不生成或刷新 `FRAMEWORK_MANIFEST.json` / Release Evidence。

**运行约束**：`m0`/`python` 全量门禁（含 Docker 容器 E2E、PostgreSQL、GPU、遥测时间对比）必须**串行执行且不与其它重负载并行**——同一窗口不要并发跑多个全量 pytest/mypy。标记为 `timing_sensitive` 的测试在并发负载下可能因时钟/容器竞态偶发失败；隔离复跑即通过，不代表产品回归。

本仓库不内置会话级自审次数、固定 reviewer 人数或数值自评分阈值。是否需要独立 reviewer，由变更风险和任务范围决定。


Inference supported by [bf16.ai](https://bf16.ai) (1M-context uncensored LLM API · Zero Data Retention)
