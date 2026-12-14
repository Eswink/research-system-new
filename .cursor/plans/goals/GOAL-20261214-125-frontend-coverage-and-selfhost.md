---
id: GOAL-20261214-125
slug: frontend-coverage-and-selfhost
title: 前端调用点覆盖 + 自托管交付（含出网与 workspace 两处阻断修复）
status: ACHIEVED
created_at: 2026-12-14
updated_at: 2026-12-15
owners:
  - root-agent
latest_recheck: .cursor/plans/rechecks/RECHECK-20261214-125-frontend-coverage-and-selfhost.md
budget:
  max_cycles: 30
  per_cycle_minutes: 180
  no_progress_stop_cycles: 2
authorization:
  source: user-request
  ref: >-
    序 93（GOAL 号 125）。用户 2026-12-14 拍板：
    ① 前端要保证「后端所有功能前端均有展示」，且要能整包交付 harness runtime、引导用户安装依赖；
    ② **全量打包验证不做**（干净机器从零跑通排除在外），其余全部要做；
    ③ 用户明确点出两条必须修：**api 无出网**（连不上中转站）与 **workspace 不可写**。
    沿用全权限预授权；**本地优先 · 批次推送**：每 cycle 只跑本地门，push 与 CI 只在收口时一次。
    收口顺序：**先翻终态 + 复检定稿 → 再批次 push**。
  prior_goal: GOAL-20261214-124
  design_doc: docs/architecture/DEPLOYMENT_PROFILES.md
objective: >-
  把前端覆盖从「client 里有同形字面量」升级到「组件真的调用、页面真的断言」；
  并交付一套自托管 compose + 安装脚本 + 环境模板 + README 安装节，
  修掉两处真实阻断：api 无出网、workspace 不可写。
exit_criteria:
  - id: EC-01
    criterion: >-
      **调用点判据**：今天 `apps/web/tests/unit/backend-route-coverage.test.ts` 只判
      「`src/api/*.ts` 里有形状相同的**字面量**」（`shape()` + `scanLiterals` +
      `clientShapes`，`:66-77,113-124,153-166`），**连方法是否被调用都不判** ——
      死方法（如 `libraryClient.detail()`、`memoryClient.validity()`、
      `runClient.retryTask()`）照样通过。升级为：每条**非白名单**路由的 client 方法
      必须有**调用点**落在 `src/features/**` 或 `LiveConsole`。
    verify: >-
      反证两臂：① 把某个调用点注释掉 ⇒ 判据红并点名该路由；② 只保留 client 方法、
      删掉调用点 ⇒ 红。空真守卫：断言受判路由数 > 100（沿用既有 `:170` 的守卫形态），
      且「找到的调用点数」非零。
    status: PASS
  - id: EC-02
    criterion: >-
      **白名单诚实化**：`docs/frontend/UNCONSUMED.md` 的 5 条里 **3 条其实已有 client
      方法**（`GET /library/{resource_id}` → `libraryClient.detail()`、
      `GET /projects/{id}/memory/validity` → `memoryClient.validity()`、
      `POST /tasks/{id}/retry` → `runClient.retryTask()`）⇒ 它们缺的是**调用点**，
      不是「没有消费者」。按 EC-01 重判后，白名单只保留**真不做**的两条：
      `GET /health`（进程探针）与 `POST /memory/{id}/conflicts/{other}/resolve`
      （治理动作，需与审批面一起设计）。
    verify: >-
      反证：白名单里出现一条**已有调用点**的路由 ⇒ 红（那是「用白名单刷覆盖率」）；
      反证：白名单只剩 2 条后，判据仍绿（说明另 3 条真的接上了调用点）。
    status: PASS
  - id: EC-03
    criterion: >-
      **页面断言下限**：`apps/web/tests/e2e/design-outlines.json` 的 35 个键里有
      **10 个只断言通用 `console-main`**（`design-fidelity.spec.ts:25,33,35,57,66,71,78,80,81,82`）。
      按 tag 组核对后，**6 个 tag 组的 e2e 只断言通用 `console-main`**：
      `team-protocol`（15 条路由）、`inspection`（13）、`approvals`（6）、
      `operations`（6）、`library`（4）、`notifications`（2）。每组补一条**页面专属
      testid 断言**。
    verify: >-
      反证：把某组的新断言改回 `console-main` ⇒ 红；
      空真守卫：六个组每个都必须能找到一条「非 `console-main` 的 testid 断言」。
    status: PASS
  - id: EC-04a
    criterion: >-
      **出网修复（阻断一）**：今天 `api` 只挂 `research_internal`（`internal: true`
      ⇒ 无外部路由），`research_edge` 又设 `enable_ip_masquerade: "false"`
      （⇒ 不做 NAT），而 `loopback_proxy.py` 是**固定目标的入站转发**、不收凭据、
      不支持 `CONNECT` ⇒ **api 到 LLM 中转站的 HTTPS 必然失败**。
      修法：自托管 compose 给 `api` 一条**受控出网**路径 —— 新建**专用 egress 网络**
      （`enable_ip_masquerade: true`）并让 `api` 加入；或起一个支持 `CONNECT` 的正向代理
      让 `api` 走 `HTTPS_PROXY`。**不改验证栈**（它的 `internal: true` + 关 masquerade
      是刻意的默认安全声明）。`api` **不发布任何端口**。
    verify: >-
      容器内取真：`docker compose run --rm api python -c "urlopen('https://opencode.ai/…')"`
      ⇒ 成功；反证：不挂 egress 网络 ⇒ 失败（DNS/路由）；反证：`api` 端口绑到 `0.0.0.0`
      ⇒ 红；反证：`--network none` 下仍「通」⇒ 判据本身有问题（须复核）。
    status: PASS
  - id: EC-04b
    criterion: >-
      **workspace 修复（阻断二）**：三处写面里 control 与 artifacts **有卷**
      （`research_os_control_data` → `/var/lib/research-os/control`、
      `research_os_artifacts` → `/var/lib/research-os/artifacts`），但 **workspace 没有卷**：
      `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT` 缺省落在 `data/session-workspaces`
      （`services/api/workspace_wiring.py:21`），而根文件系统是 `read_only: true`
      ⇒ 会话工作区创建失败 ⇒ GOAL-120 的 `workspace.write.code` 在容器里必拒。
      修法：自托管 compose 加 `research_os_workspaces` 卷，挂到 workspace 根，
      并把 `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT` 指到卷内路径（**必须与代码读的那个变量同形**）。
    verify: >-
      容器内取真：mkdir + write_text 成功；反证：不挂卷 ⇒ `EROFS` / `EACCES`；
      反证：`docker compose down && up` 后文件仍在（卷持久）；
      反证：卷挂载点与 `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT` 不一致 ⇒ 红。
    status: PASS
  - id: EC-05
    criterion: >-
      **安装脚本与环境模板**：新增 `scripts/install.sh`（+ `.ps1` 视平台）：
      ① 依赖检查 —— `docker --version` / `docker info` / `docker compose version >= 2.20`
      / `docker buildx version` / 端口 8000·5173·15432·4318 在 `127.0.0.1` 可用
      / 约 10 GB 磁盘；② 生成 `.env.selfhost` —— **必须含 `RESEARCHOS_CONTROL_PLANE_TOKEN`**
      （今天的 `.env.example` 漏了它）、`LLM_MAIN_KEY`、PG 密码（URL-safe）、
      两个宿主端口变量；③ 调 `docker compose up -d --wait`；**幂等**（重跑不破坏已有 .env）。
    verify: >-
      反证：缺 token 也能启动 ⇒ 红；反证：重跑两次 ⇒ 第二次不覆盖已有 .env 且退出 0；
      反证：凭据出现在镜像层或 `docker compose config` 的明文 ✓ ⇒ 红（凭据只在 .env）。
    status: PASS
  - id: EC-06
    criterion: >-
      **文档**：README 今天 207 行、**无安装节**。新增安装节：前置（Docker + Compose v2）/
      三步启动 / 必填配置表（`RESEARCHOS_CONTROL_PLANE_TOKEN`、`LLM_MAIN_KEY`、
      `RESEARCHOS_POSTGRES_PASSWORD`、端口变量）/ 常见故障
      （端口占用、workspace 不可写、出网不通）/ **安全边界**：默认只绑 loopback、
      **出网只到中转站域名**、控制面 token 在 `docker inspect` 可见（轮换建议）、
      judge 凭据不进镜像、Docker socket **不**挂进 compose（worker 走宿主）、
      AGPL-3.0 §13 的网络服务义务。
    verify: >-
      反证：文档里的每条命令逐个可执行（`--dry-run` 或 `config -q`）；
      反证：文档提到的环境变量名与 `services/api/settings.py` 读的**逐个同名**
      （写错名 = 假文档）。
    status: PASS
fix_policy:
  same_signature_retries: 3
  cycle_fix_retries: 10
  forbidden:
    - 修改 validator/门禁/快照/测试断言使其通过
    - skip/删除测试或降低断言强度
    - 禁止 git commit --amend / git rebase / git push --force
    - 把 sha 写进承载它的那次提交
    - 不做干净机器全量验证以外的省略（用户只排除那一项）
    - 不新建应用镜像（Dockerfile.python / .console / .postgres 已存在）
    - 不把凭据打进镜像；不自托管默认暴露公网
    - 不改验证栈的默认安全声明（internal-only + 关 masquerade）——新建网络，不改它
    - 前端只补调用点与页面断言，不改后端契约；不删既有判据
    - 不用白名单刷覆盖率（白名单里不得出现已有调用点的路由）
    - 改 REVIEW_SCORE / panel_rejection / NOT_JUDGED
    - 新增域实体 / migration / ResourceType 成员 / 预算端口
escalation_triggers:
  - 出网修复需要放宽验证栈的默认安全声明（必须新建网络而不是改它）
  - workspace 卷路径与代码读的变量不一致且无法同时满足
  - 前端新页面会撞设计基线且单路由重录器无法覆盖
  - 需要修改 Accepted ADR / 核心安全策略 / Canonical State 边界
  - 同一失败签名超过 fix_policy 上限
child_plans:
  - .cursor/plans/tasks/PLAN-20261214-130-frontend-coverage-and-selfhost.md
memory_entries: []
---

# GOAL-20261214-125 — 前端调用点覆盖 + 自托管交付

## 目标与退出标准

EC 表见 frontmatter。前情：GOAL-124 把账收实；本轮把「前端真的能点到」与
「自托管真的装得起来」做成结构事实，并修你点名的两处阻断。

**建档依据（2026-12-14 实测，file:line）**

### 前端覆盖：门只判字面量，不判调用

| 事实 | 落点 |
| --- | --- |
| 消费者的定义 = `src/api/*.ts` 里**含 `/` 的字面量**，折叠后交叉组合 | `backend-route-coverage.test.ts:66-77,113-124,153-166` |
| 不判方法被调用、不判模块被组件导入、不判页面存在 | 同上（`missing` 只比 `shapes.has(...)`，`:174-182`） |
| 死方法照样通过：`libraryClient.detail()` / `memoryClient.validity()` / `runClient.retryTask()` | `libraryClient.ts:45-47`、`memoryClient.ts:22-29`、`runClient.ts:96-101` |
| 白名单 5 条，其中 3 条**已有 client 方法** | `docs/frontend/UNCONSUMED.md:23,24,41,42,43` |
| 后端 134 个 operation / 109 条 path | `docs/api/openapi.m13.json` |
| tag 分布：team-protocol 15、inspection 13、protocol-drafts 10、llm-endpoints 8、models 7、ops-control 7、tool-providers 7、approvals 6、operations 6、runs 6、experiments 5、memory 5、projects 5、artifacts 4、library 4、ops-schedules 4、programs 4、workspace 4、tool-packs 4、ops-view 3、notifications 2、budget 2、health 1、policy 1、tasks 1 | 同上 |
| 路由登记：8 域 33 路由；`REAL_PAGES` 映射到组件，缺省 `GapPage` | `apps/web/src/navigation/registry.ts:62-103`、`PageRenderer.tsx:52-106,117-119` |
| 设计基线 35 键，其中 **10 个只断言通用 `console-main`** | `apps/web/tests/e2e/design-outlines.json`、`design-fidelity.spec.ts:25,33,35,57,66,71,78,80,81,82` |
| 无任何测试**点击**导航；全部 `page.goto("/#/…")` | `console-shell.spec.ts:19-27`、`a11y-viewport.spec.ts:25` |
| stub 有路由但没页面的，今天**能过** | `stub-routes-integration.ts:169-209`、`stub-api.ts:72-81,102-107` |

### 自托管：两处阻断 + 六处缺口

| # | 事实 | 落点 |
| --- | --- | --- |
| **阻断一** | `api` 只挂 `research_internal`（`internal: true`）；`research_edge` 设 `enable_ip_masquerade: "false"` ⇒ **无 NAT**；`loopback_proxy.py` 是固定目标入站转发、不收凭据、不支持 `CONNECT` ⇒ **api 到中转站必失败** | `research-validation.yaml:210-217`、`:59-100`、`loopback_proxy.py:1-30` |
| **阻断二** | control 与 artifacts 有卷，**workspace 没有卷**；缺省 `data/session-workspaces` 落在只读根上 ⇒ 会话工作区创建失败 ⇒ 写工具必拒 | `:59-100`、`:218-221`、`workspace_wiring.py:21` |
| 缺口 1 | 无根 compose 入口（现有文件要 `-f infra/compose/...`） | `README.md:25-33` |
| 缺口 2 | `api` 缺 `RESEARCHOS_CONTROL_PLANE_TOKEN` / `LLM_MAIN_KEY` 透传 | `middleware.py:127-128`、`llm_endpoints.yaml:14` |
| 缺口 3 | `.env.example` 68 行，**无**控制面 token，DSN 写死宿主 `127.0.0.1:15432` | `.env.example` |
| 缺口 4 | 无安装脚本（`Makefile:17-20 bootstrap` 只面向开发、不用 docker、不生成 .env） | `Makefile` |
| 缺口 5 | README 无安装节；无 `RESEARCHOS_*` 汇总表 | `README.md`（207 行） |
| 缺口 6 | **应用镜像已存在**（不需要新建） | `infra/docker/research/Dockerfile.python:3-38`、`Dockerfile.console:3-20`、`Dockerfile.postgres:2` |
| 缺口 7 | compose 里 api 与 console **都有 `build:`**；共 **7 个服务**（非 11） | `research-validation.yaml:59,148` |

**如实登记（不得读成已完成）**：

- **本轮不新建镜像**：三个应用 Dockerfile 都在，直接引用。
- **出网是安全面变更**：api 能出网就能外发证据/凭据 ⇒ 本轮只做「只出到中转站域名」的
  文档 + 一条出口普查；进程内 `network_domains` 白名单登记为后续项。
- **不改验证栈**：它的 `internal: true` + 关 masquerade 是刻意的默认安全声明；
  自托管是**新建网络**，不是改它。
- **交付声称收窄**为「装得起来 + 文档可信」，**不含**干净机器全量验证（用户已排除）。
- **tag 级判据近乎空转**：25 个 tag 里只有 `health` / `tasks` 会失败，而两者都在白名单
  ⇒ 真正的网是 EC-01 的**调用点**判据与 EC-03 的**页面断言**。

## 循环入口协议

按 `.cursor/plans/goals/README.md` 的幂等恢复六条，以「迭代日志最后一行 +
工作树实况」判定续点；**远端只在批次推送时看**。

**记账的自我指涉边界**：内容提交不写自己的 sha；回填提交是 record-only、不列自己；
**禁止 `amend`**；只追加提交。

**本地优先 · 批次推送**：每 cycle 只跑定向套件 + 静态三门 + 规模门；
全量 m0 按里程碑跑、并在**批次推送前**必跑一次 + 记录见证。

**收口顺序**：① 记录定稿（含翻终态 + 复检定稿）→ ② 全量 m0 + witness →
③ 记录见证 → ④ `git pull --ff-only` → ⑤ `git push origin main` →
⑥ 轮询该批 tip 的八 job → ⑦ **回填 run id**（record-only，不列自己）。

## 单 cycle SOP

① derive → ② 执行（每 WP 独立 commit，只加显式路径）→ ③ 定向门 →
④ 本地 commit（不 push）→ ⑤ 回写 EC/日志/残余（`W-NN` 连续）→ ⑥ 循环或收口。

**记录顺序纪律**：写记录 → 记录面判据 → **最后**跑见证 → 之后不改树。

## CI 失败分类与纠错

| 分类 | 处置 |
| --- | --- |
| (i) 判据实现缺陷 | 改判据并在迭代日志点名；不改产品迁就判据 |
| (ii) 环境资源型 | `rerun-failed-jobs`；绝不动阈值 |
| (iii) 产品真缺陷 | 修复 + 反向按压；新 commit 点名 `goal125` |
| (iv) 基础设施 | 等窗口重跑 1 次；仍败 ⇒ BLOCKED |
| (v) 治理/安全门禁 | 按处置文档修或登记误报；不得绕过 |

## 终止与收口

- **ACHIEVED**：七条 EC 全 PASS + 独立 RECHECK `PASS`/`PASS_WITH_WARNINGS` +
  **两枚见证都绿且都覆盖当前树** + 两树 `sha256` 相同 +
  **先翻终态再批次 push**，该批 tip 的八 job 至终态且台账有结论与 run id。
- **BLOCKED**：连续 2 轮零 EC 推进；或命中 `escalation_triggers`。
- **ABORTED**：用户叫停。

## 不进入循环 / 需人工拍板

| # | 事项 | 为什么不能自动做 |
| --- | --- | --- |
| 1 | 全量打包验证（干净机器从零跑通） | 用户明确排除 |
| 2 | 改验证栈的 `internal: true` / `enable_ip_masquerade: "false"` | 那是刻意的默认安全声明 |
| 3 | 把 Docker socket 挂进 compose | 等价 root；worker 必须走宿主 |
| 4 | 进程内 `network_domains` 白名单 | 策略面变更；本轮只在文档写清 |
| 5 | 新建应用镜像 | 三个 Dockerfile 已存在，重复造会与 pin 漂移 |

## 迭代日志

| # | 子 PLAN | commits | 本地验证 | CI run/结论 | 修复 | 剩余差距 | 下一轮输入 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | （建档，无子 PLAN） | `e6e0b383` | 治理 `validate_bundle.py` 绿；记录面判据绿 | 见「CI 台账」 | — | EC-01…06 全 PENDING | cycle 1 = WP-A 调用点判据（EC-01） |
| 1 | PLAN-20261214-130 | `70e0f5d2`、`01c8f4e4` | `pnpm test` 110 pass；eslint 0 error；tsc 0；`route-consumers.test.ts` 4/4；`page-identity.test.ts` 3/3；两条反证臂红；设计基线单路由重录 4 键 | 见「CI 台账」 | `readWhitelist()` 读全文（10 假命中）；调用点扫描不剥注释（反证臂假绿） | EC-04a/04b/05/06 PENDING | cycle 2 = 自托管 compose（egress + workspace） |
| 2 | PLAN-20261214-130 | `81f0002f`、`a41bac52`、`21a77287` | 容器内 HTTPS 403（通）、internal-only DNS 失败；写面 `WROTE ok`、`down`+`up` 持久；只读根 EROFS；拼错变量被忽略；安装器实跑七服务 healthy、重跑 env 逐字节不变、端口占用 exit 1 | 见「CI 台账」 | 镜像缺 `openhands-sdk`（根因：只在 dev 组）；命名卷 root:root ⇒ EACCES；根 `scripts/` 被禁；安装器四处假绿（SIGPIPE/端口默认值/`up` 失败仍 0/重跑被自己端口拦） | 全量 m0 收口 | cycle 3 = 收口 |
| 3 | PLAN-20261214-130 | `0ee9c1cb`、`74b175cf`、`5472de9b`、`e6ee1d6f`、`a40bf162` | verify_goal125 66/0；两树复检 TWO-TREE PASS；m0 首跑 12 failed 全记录/治理类 → 逐个修（_VERIFIERS、RECHECK 格式、阶梯收录、台账、进展表格、根 scripts 禁令、openhands_sdk 判据、TeamPage 行数） | 见「CI 台账」 | 见左栏 | 无（待重跑 m0） | 收口 |

## 状态历史

- 2026-12-14：建档（序 93）。用户要求「后端所有功能前端均有展示 + 整包交付 + 安装引导」，
  并点名必修两处：api 无出网、workspace 不可写；全量打包验证排除。
  建档期实测推翻两处初稿：应用镜像已存在（不需新建）、tag 级判据近乎空转（真缺口是调用点）。

## 残余与未覆盖范围

（每轮收口时追加。`tools/next_round_charter.py` 从这里读出下一轮 charter。）

### 残余

- `W-1`（承接 GOAL-124 的 `W-1`）`plan_fallback` 是死缝：有实现、被 preflight 读、运行期从不切。
- `W-2`（承接 GOAL-124 的 `W-2`）外部基准只取 3 个任务：40 个里只跑 3 个 ⇒ 不代表全榜。
- `W-3`（承接 GOAL-124 的 `W-3`）`HypothesisSet` 没有自动落库执行体（结构成立、未接线）。
- `W-4`（承接 GOAL-124 的 `W-4`）分析链的数据面未接通（容器内按固定 seed 生成数据）。
- `W-5`（承接 GOAL-124 的 `W-5`）取证件把 judge 拒绝读成 0 分。
- `W-6`（承接 GOAL-124 的 `W-6`）`ProtocolStopCondition.max_iterations` / `budget_exhausted`
  编译后运行期零消费；不得把它算作已有预算。
- `W-7`（承接 GOAL-124 的 `W-7`）`RoundLoop` 在产品组合根零接线，也无法与 L2 嵌套。
- `W-8`（承接 GOAL-124 的 `W-8`）`GOAL-20261125-117` 停在阻塞态、`latest_recheck` 不通过 ⇒
  无收口进展记录行。
- `W-9`（承接 GOAL-124 的 `W-9`）逆向包的「路径存在性」只能在解压包在场的机器上核对。
- `W-10`（承接 GOAL-124 的 `W-10`）`on_result.when` 的 `audit_incomplete` /
  `review_unavailable` 只有声明面，没有生产者。
- `W-11`（承接 GOAL-124 的 `W-11`）L2 回边与 `COMPLETE_THEN_JUDGE` 面板的交互未定义。
- `W-12`（承接 GOAL-124 的 `W-12`）`iteration_audit` 的改动快照按 `store.list_refs()` 全表扫描。
- `W-13`（承接 GOAL-124 的 `W-13`）免费集合是易变面；tier 一变，读数必须重跑。
- `W-14`（承接 GOAL-124 的 `W-14`）L2 重入的断点未覆盖（进程崩溃接不回重入后缀）。
- `W-15`（承接 GOAL-124 的 `W-15`）`failed_phase` 会把重入后缀里的 manuscript 任务失败
  记成 `report`；影响失败直方图的可读性。
- `W-16`（承接 GOAL-124 的 `W-16`）tier 里有两个计价模型是用户显式授权的例外。
- `W-17`（承接 GOAL-124 的 `W-17`）`report` 拒绝主签名包含「review point P1 carries no
  comparable content word ('-')」：改稿引用检查不可比。
- `W-18`（承接 GOAL-124 的 `W-18`）价目会随上游漂；未定价或过期时只保证 `UNKNOWN`。
- `W-19`（承接 GOAL-124 的 `W-19`）`run:` 面只对 `tool-output` / `tool-result` 开。
- `W-20`（承接 GOAL-124 的 `W-20`）会话 → run 归属是进程内注册表（按 `conversation.id`）。
- `W-21`（承接 GOAL-124 的 `W-21`）臂的实验 id 仍由 `run_id + 臂名` 派生。
- `W-22`（承接 GOAL-124 的 `W-22`）实验日志的 `run:` 来源走 `ExperimentExecutionRequest`。
- `W-23`（承接 GOAL-124 的 `W-23`）工具输出是原始字节（256 KiB 截断），内容级脱敏未做。
- `W-24`（承接 GOAL-124 的 `W-24`）修复回路只覆盖 authored 实验。
- `W-25`（承接 GOAL-124 的 `W-25`）提示词守卫只能抓「同一标题出现两次」。
- `W-26`（承接 GOAL-124 的 `W-26`）缺块从 422 改成 plan 判负之后，API 的失败面变了。
- `W-27`（承接 GOAL-124 的 `W-27`）两枚见证各自只证明一半，必须写进三层表。
- `W-28`（承接 GOAL-124 的 `W-28`）并发写者：多窗口共用同一工作树，无互斥。
- `W-29`（承接 GOAL-124 的 `W-29`）死 sha 判据的散文射程缺口（只在结构提交位受判）。
- `W-30`（承接 GOAL-124 的 `W-30`）记录见证必须 deselect 一条产品面判据。
- `W-31`（承接 GOAL-124 的 `W-31`）`run_record_witness.py` 的 `CHECKS` 是硬编码清单。
- `W-32`（承接 GOAL-124 的 `W-32`）见证链已定界（孤儿标记 → skip → 未重封 → 旧断言红）。
- `W-33`（承接 GOAL-124 的 `W-33`）判词给出不可执行的修法（已由 GOAL-124 EC-06 修）。
- `W-34`（承接 GOAL-124 的 `W-34`）标记 schema 无时间戳；陈旧判定只能靠 pid。
- `W-35`（**本轮实测**）出网是**进程级**能力，而本仓的 `network_domains` 白名单是
  **provider 级声明**：api 一旦能出网，出网目标不受进程内策略约束 ⇒ 需要单独一轮做
  「出网白名单在执行期生效」；本轮只在文档写清「只出到中转站域名」。
- `W-36`（**本轮实测**）`AGENTS.md` 的调用点判据只到「有调用」，**不到「点击可达」**：
  没有任何 e2e 点击导航（全部 `page.goto`）。本轮补页面断言，但「从入口点进去」
  仍需一轮（需先有稳定的导航 testid 契约）。
- `W-37`（**本轮实测**）`.env.example` 的 DSN 写死宿主 `127.0.0.1:15432`：
  与 compose 内部 `postgres:5432` 不同名 ⇒ 照抄会连不上。EC-05 生成模板时修。
- `W-38`（**本轮实测**）自托管只用**本机** Docker 验证（七服务 healthy + 四条反证）：
  未做干净机器全量验证（用户明确排除），Windows/macOS/Linux 宿主差异（端口、卷属主、
  路径分隔符）未经实测。
- `W-39`（**本轮实测**）调用点判据只要求「`src/features` 或 `LiveConsole` 里有调用」，
  **不判路由可达**：没有任何 e2e 真的点击导航（全部 `page.goto`）。`W-36` 的延续。
- `W-40`（**本轮实测**）`scripts/install.sh` 只有 POSIX bash 版；Windows 原生（非 WSL）
  用户需要 PowerShell 版，本轮未写。

### 未覆盖范围

- `U-1` 树搜索 / 多分支未做。
- `U-2` L2 的「改动质量」不判。
- `U-3` 竞品对照只到机制层。
- `U-4` 不判 authored 实验的科学质量。
- `U-5` 不做远程/HPC 执行面。
- `U-6` `git.diff` 工具面不放开。
- `U-7` 不做成本告警/预算硬停。
- `U-8` 不做提示词的内容级去重。
- `U-9` 不做多窗口工作树互斥。
- `U-10` **不做全量打包验证**（用户 2026-12-14 明确排除）。
- `U-11` 不做「点击可达」的 e2e（`W-36`）。
- `U-12` 不做进程内出网白名单（`W-35`）。
- `U-13` 不做 GPU worker 的镜像构建配方（只有文档）。

### 声称边界

- `R-1` 不宣称「后端每条路由都有 UI」：只给调用点与页面断言两层的读数和白名单。
- `R-2` 不宣称「自托管在任何机器上都跑得起来」：不做全量验证，只保证装得起来 + 文档可信。
- `R-3` 不宣称「出网安全」：只保证只绑 loopback + 文档写清出网目标。
- `R-4` 不宣称项目安全。

## CI 台账

（逐提交逐 job。零 run ≠ cancelled；判红也如实登记。结论列不得留空。）

| 提交 | run | 结论 | 说明 |
| --- | --- | --- | --- |
| `e6e0b383` | https://github.com/Eswink/research-system-new/actions/runs/49292279146（批次 tip `bf1b5a85`；covered_by: bf1b5a85） | **success**（八 job 全 success） | GOAL-125 建档 + 子 PLAN + MAINLINE 序 93（与 GOAL-124 同批推送） |
| `70e0f5d2` | https://github.com/Eswink/research-system-new/actions/runs/49379128360（批次 tip `efca9751`；covered_by: efca9751） | 首轮 M0 判红（7/8 success；`console-frontend` failure） | EC-01/02：调用点第二层判据 + 白名单 5→2 + 11 条死路由接线 |
| `01c8f4e4` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | EC-03：10 条 console-main → 页面专属 testid + 结构判据 + 单路由重录 |
| `81f0002f` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | EC-04a/04b：egress 网络 + workspace 卷/变量同源 + 镜像可启动（openhands-sdk/目录属主） |
| `a41bac52` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | EC-05/06：install.sh 幂等 + 模板 + README 安装节 + 自托管判据 + .gitignore 例外 |
| `21a77287` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | 栈移到 infra/compose/selfhost.yaml + 安装器四处假绿修复 |
| `0ee9c1cb` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | 收口资产（verify_goal125 + 断言集）+ GOAL/MAINLINE 记录 + IN_SCOPE/_VERIFIERS 登记 |
| `74b175cf` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | 清 m0 首跑 5 类失败（TeamPage 行数/根 scripts 禁令/openhands_sdk 锁定/RECHECK 治理形/记录注册） |
| `5472de9b` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | 清最后 6 项（命名门/450 行闸/自托管判据路径/PLAN DONE 无复用事实与 EV 填实） |
| `e6ee1d6f` | 同上（`covered_by: efca9751`） | 同一批 tip 读数：首轮 M0 判红（7/8 success；`console-frontend` failure） | 台账回填 74b175cf/5472de9b（record-only 提交） |
| `a40bf162` | https://github.com/Eswink/research-system-new/actions/runs/49391560713（批次 tip `78e9650f`；covered_by: 78e9650f） | **success**（八 job 全 success） | 修 `console-frontend` 结构签名（footer 抽取把「并预检」写成「和预检」⇒ 重录 plan-team outline）；该批 `console-frontend` 已绿 |

**首轮判红的归因（如实登记，不留白）**：批次 tip `efca9751` 的 M0 Quality Gates
`actions/runs/49379128360` **7/8 success、`console-frontend` failure** —— 结构签名门抓到
`plan-team` 漂移，根因是抽 `TeamWorkflowFooter` 时把「并预检」写成「和预检」。
`a40bf162` 修复（文案还原 + 单路由重录 outline，容器复算 `drift: []`）。

**回填批次（record-only，不列自己）**：后续只改 `.cursor/` 的提交不带 GOAL 编号、
不进链；各批 tip 的 CI 读数 = M0 `actions/runs/49391560713`（`78e9650f`，8/8 success）、
`actions/runs/49397789395`（`5466f6a8`，8/8 success）、`actions/runs/49403633576`
（`bd703929`，8/8 success）、`actions/runs/49409789265`（`b0afb7b4`，8/8 success）；
Push on main 对应 `49391559592` / `49397785426` / `49403632570` / `49409789463` success；
产品面零改动 ⇒ m0 见证仍覆盖同一棵树。

**台账逐行 run id 补齐后的 tip（`87c6290e`，record-only，不列自己）**：M0
`actions/runs/49415418290` 八 job 全 success、Push on main
`actions/runs/49415416112` success。此后不再追加读数。
