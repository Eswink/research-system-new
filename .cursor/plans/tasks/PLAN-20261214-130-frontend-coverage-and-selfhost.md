---
id: PLAN-20261214-130
slug: frontend-coverage-and-selfhost
title: GOAL-125 子计划 —— 调用点判据、六组页面断言、出网与 workspace 修复、自托管交付
status: DONE
created_at: 2026-12-14
updated_at: 2026-12-14
parent_goal: GOAL-20261214-125
owners:
  - root-agent
subagent_parallel_limit: 3
latest_recheck: .cursor/plans/rechecks/RECHECK-20261214-125-frontend-coverage-and-selfhost.md
memory_entries: []
---

# PLAN-20261214-130

## 背景与靶子

序 93。用户要求「后端所有功能前端均有展示 + 整包交付 + 安装引导」，并点名必修两处阻断。

**建档实测（file:line）**

| 事实 | 落点 |
| --- | --- |
| 消费者 = `src/api/*.ts` 里含 `/` 的字面量（不判被调用） | `backend-route-coverage.test.ts:66-77,113-124,153-166,174-182` |
| 三个死方法照样通过 | `libraryClient.ts:45-47`、`memoryClient.ts:22-29`、`runClient.ts:96-101` |
| 白名单 5 条，3 条已有 client 方法 | `docs/frontend/UNCONSUMED.md:23,24,41,42,43` |
| 8 域 33 路由；缺省 `GapPage` | `navigation/registry.ts:62-103`、`PageRenderer.tsx:52-106,117-119` |
| 设计基线 35 键，10 个只断言 `console-main` | `design-fidelity.spec.ts:25,33,35,57,66,71,78,80,81,82` |
| 无点击导航的 e2e | `console-shell.spec.ts:19-27`、`a11y-viewport.spec.ts:25` |
| stub 有路由没页面能过 | `stub-routes-integration.ts:169-209`、`stub-api.ts:72-81,102-107` |
| api 只挂 internal、edge 关 masquerade、proxy 不支持 CONNECT | `research-validation.yaml:210-217,59-100`、`loopback_proxy.py:1-30` |
| workspace 无卷、缺省落只读根 | `research-validation.yaml:218-221`、`workspace_wiring.py:21` |
| 应用镜像已在 | `Dockerfile.python:3-38`、`Dockerfile.console:3-20`、`Dockerfile.postgres:2` |
| `.env.example` 无控制面 token、DSN 写死宿主 | `.env.example` |
| middleware 读 `RESEARCHOS_CONTROL_PLANE_TOKEN` | `middleware.py:127-128` |

## 交付面（checkbox）

- [x] EC-01 调用点判据（client 方法必须有调用点）
- [x] EC-02 白名单诚实化（3 条移出，只留 2 条）
- [x] EC-03 六个 tag 组补页面专属断言
- [x] EC-04a 出网修复（专用 egress 网络或 CONNECT 代理）
- [x] EC-04b workspace 修复（卷 + 变量对齐）
- [x] EC-05 安装脚本与环境模板（含控制面 token）
- [x] EC-06 README 安装节 + 安全边界

## 实施清单

### WP-A 调用点判据（EC-01 / EC-02）

1. 扩 `apps/web/tests/unit/backend-route-coverage.test.ts`：
   - 现有「字面量」判定保留（它是第一层）；
   - 新增第二层：把每条路由映射到 `src/api/*.ts` 里的 **client 方法名**
     （从 `clientShapes` 的出处反查方法名），再在 `src/features/**` 与
     `LiveConsole.tsx` 里找 `api.<method>(` / `<client>.<method>(` 形态的**调用点**；
   - 找不到调用点且不在白名单 ⇒ 判红并点名「route + method + 期望的 client 方法名」。
   - 空真守卫：受判路由数 > 100（沿用 `:170` 的守卫形态）+ 调用点计数非零。
2. `docs/frontend/UNCONSUMED.md`：删掉 3 条已有 client 方法的（`library/{id}`、
   `memory/validity`、`tasks/retry`），只留 `health` 与 memory conflict resolve；
   补一段说明「白名单只剩真不做的，缺调用点的必须接线」。
3. 反证：注释掉一个调用点 ⇒ 红；把某条已接线路由写回白名单 ⇒ 红。

### WP-B 页面断言下限（EC-03）

1. 六个 tag 组各补一条 e2e 断言（页面专属 testid，非 `console-main`）：
   - `team-protocol` → `plan/team`：断言团队表/角色行 testid；
   - `inspection` → `evidence/claims`：断言判词/证据行 testid；
   - `approvals` → `run/approvals`：断言审批行 testid；
   - `operations` → `ops/observability` 或 `command-center`：断言指标卡 testid；
   - `library` → `library/prompts|datasets|notebooks`：断言库列表 testid；
   - `notifications` → `notifications`：断言通知项 testid。
2. 若某页当前没有稳定 testid，**先补 testid**（不靠文本匹配）。
3. 设计基线：新增 testid 会改结构签名 ⇒ 用**单路由重录器**更新对应键，
   **绝不**整组重录（会把反证臂的注入形状写进基线）。
4. 反证：把某组新断言改回 `console-main` ⇒ 红。

### WP-C 出网修复（EC-04a）

1. 新建自托管 compose（见 WP-E）时，为 `api` 增加一个**专用 egress 网络**：
   ```yaml
   networks:
     research_egress:
       driver: bridge
       driver_opts:
         com.docker.network.bridge.enable_ip_masquerade: "true"
   ```
   `api` 的 `networks` 变成 `[research_internal, research_egress]`。
   **不改** `research-validation.yaml`（它的 `internal: true` + `false` masquerade 是刻意默认）。
2. `api` **不发布任何端口**（只有 `host-proxy` 发布，且只绑 `127.0.0.1`）。
3. 取真：
   `docker compose run --rm api python -c "import urllib.request as u; u.urlopen('https://opencode.ai/inference/go/v1/models', timeout=20)"`。
4. 反证：不挂 egress ⇒ 失败；端口绑 `0.0.0.0` ⇒ 红；`--network none` 下仍「通」⇒ 判据有问题。
5. 若 egress 网络在某些环境下不可用，退到**方案 B**（支持 `CONNECT` 的正向代理 + `HTTPS_PROXY`），
   并在记录里写明选了哪个、为什么。

### WP-D workspace 修复（EC-04b）

1. 自托管 compose 加卷：
   ```yaml
   volumes:
     research_os_workspaces:
   ```
   `api` 挂 `research_os_workspaces:/var/lib/research-os/workspaces`，
   并设 `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT: /var/lib/research-os/workspaces`
   （**必须与 `workspace_wiring.py:21` 读的变量逐字同名**）。
2. 取真：容器内 `mkdir` + `write_text` 成功；`down && up` 后文件仍在。
3. 反证：不挂卷 ⇒ `EROFS`/`EACCES`；变量名写错（如 `..._WORKSPACE_ROOT`）⇒ 红。

### WP-E 安装脚本与环境模板（EC-05）

1. 新增根 `docker-compose.yml`：从 `research-validation.yaml` 的 7 服务与
   `x-python-service` 锚点提炼（`postgres` / `otel-collector` / `api` / `worker-gateway` /
   `worker` / `console` / `host-proxy`），加 WP-C 的 egress 网络与 WP-D 的 workspace 卷；
   引既有 `infra/docker/research/Dockerfile.*`，**不新建镜像**。
2. 新增 `scripts/install.sh`：
   - 依赖检查：`docker --version` / `docker info` / `docker compose version >= 2.20` /
     `docker buildx version` / 端口 8000·5173·15432·4318 在 `127.0.0.1` 可用 / 约 10 GB 磁盘；
   - 生成 `.env.selfhost`：`RESEARCHOS_CONTROL_PLANE_TOKEN`（随机）、`LLM_MAIN_KEY`（必填，空则拒）、
     `RESEARCHOS_POSTGRES_PASSWORD`（URL-safe 随机）、两个宿主端口变量；
   - 调 `docker compose up -d --wait`；
   - **幂等**：`.env.selfhost` 已存在则不覆盖（除非 `--force`）。
3. 新增 `.env.selfhost.example`（**不含真凭据**），并在 `README` 指向它。
4. 反证：缺 `LLM_MAIN_KEY` ⇒ 拒启动；重跑两次 ⇒ 不覆盖且退出 0；
   凭据不出现在镜像层、也不出现在 `docker compose config` 的明文（只在 `.env.selfhost`）。

### WP-F 文档（EC-06）

1. `README.md` 新增「自托管安装」节：前置 / 三步启动（`cp .env.example` → `install.sh` →
   `docker compose up`）/ 必填配置表 / 常见故障（端口占用、workspace 不可写、出网不通）/
   **安全边界**：默认只绑 loopback、**出网只到中转站域名**、控制面 token 在
   `docker inspect` 可见（轮换建议）、judge 凭据不进镜像、Docker socket **不**挂进 compose、
   AGPL-3.0 §13 网络服务义务。
2. 修正 `.env.example` 的 DSN 注释（宿主 vs compose 内部两个值不同名，`W-37`）。
3. 反证：文档命令逐个可执行；文档提到的环境变量名与 `settings.py` **逐个同名**。

### WP-G 收口资产

`tools/verify_goal125_closeout.py` + `tools/goal125_closeout_assertions.py`；
登记 `_VERIFIERS` 与 `IN_SCOPE`。

## 验证

```bash
# 每个 cycle（前端）
cd apps/web && pnpm exec tsc --noEmit && pnpm test --run
cd apps/web && pnpm exec prettier --check src tests
# 每个 cycle（后端/记录面）
uv run --frozen --no-sync python -B -m pytest tests/tooling tests/architecture/python -q
uv run --frozen --no-sync python -B -m ruff check <改动文件>
uv run --frozen --no-sync python -B -m mypy <改动文件>

# 按压
# EC-01：注释调用点 ⇒ 红；白名单写回已接线路由 ⇒ 红
# EC-03：断言改回 console-main ⇒ 红
# EC-04a：不挂 egress ⇒ 失败；端口绑 0.0.0.0 ⇒ 红
# EC-04b：不挂卷 ⇒ EROFS；变量名写错 ⇒ 红
# EC-05：缺 LLM_MAIN_KEY ⇒ 拒；重跑不覆盖

# 交付取真
docker compose -f docker-compose.yml config -q
bash scripts/install.sh --dry-run
docker compose run --rm api python -c "import urllib.request as u; u.urlopen('https://opencode.ai/inference/go/v1/models', timeout=20)"
docker compose run --rm api python -c "from pathlib import Path; p=Path('/var/lib/research-os/workspaces/probe'); p.mkdir(parents=True, exist_ok=True); (p/'x').write_text('ok'); print('ok')"

# 收口
uv run --frozen --no-sync python -B tools/run_m0_with_witness.py
uv run --frozen --no-sync python -B tools/run_record_witness.py
uv run --frozen --no-sync python -B tools/verify_goal125_closeout.py --root . --verdict-only
uv run --frozen --no-sync python -B tools/two_tree_recheck.py \
  --script tools/verify_goal125_closeout.py --root . --base-ref HEAD \
  --verdict-current OUT-a.txt --verdict-clean OUT-b.txt
```

## 证据

| ID | 对应项 | 类型 | 引用或命令 | 结果 |
| --- | --- | --- | --- | --- |
| EV-00 | 建档 | trace | 前端门 / compose / 镜像三条追踪 | 两处初稿已更正 |
| EV-01 | EC-01/02 | test | `apps/web/tests/unit/route-consumers.test.ts` | 4/4 pass；反证臂红；白名单 5→2 |
| EV-02 | EC-03 | e2e | `apps/web/tests/unit/page-identity.test.ts` + 单路由重录 | 3/3 pass；10 条换页面专属；反证臂红 |
| EV-03 | EC-04a | run | 容器内 HTTPS 到中转站 | 403（网络通、无凭据）；internal-only DNS 失败 |
| EV-04 | EC-04b | run | 容器内写 + 重启持久 | `WROTE ok`；`down`+`up` 后仍在；只读根 EROFS |
| EV-05 | EC-05 | script | `infra/selfhost/install.sh` | 七服务 healthy；重跑 env 不变；端口占用 exit 1 |
| EV-06 | EC-06 | doc | README 安装节 + 变量名对拍 | `test_selfhost_delivery.py` 10 passed |

## 验收条件

- 七条 EC 全 PASS；
- 调用点判据第二层绿，白名单只剩 2 条；
- 六个 tag 组各有页面专属断言，且结构签名按单路由更新；
- 容器内 HTTPS 通、workspace 可写且重启持久；`api` 不发布端口、只绑 loopback；
- 不改验证栈的默认安全声明；不新建镜像；凭据不进镜像；
- 全量 m0 witness 绿 + 记录见证绿 + 两树 `sha256` 相同 + 批次 tip 在远端是终态。

## 状态历史

- 2026-12-14：建档。范围含用户点名的两处阻断（出网 / workspace）；
  全量打包验证排除；应用镜像不新建（已存在）。

## 影响报告

## 无可复用事实

本轮的判据形态（调用点第二层 / 页面身份结构判据）与自托管实测读数已写进 RECHECK 与 GOAL 残余；无独立可复用工程记忆新增（G1 决策记录在 GOAL 正文）。

- **Domain/API/schema**：无。前端只加 testid 与断言，后端契约不动。
- **安全/凭据**：**出网是新安全面**（`W-35`）；凭据只进 `.env.selfhost`，不进镜像；
  默认只绑 loopback；Docker socket 不挂进 compose。
- **兼容性/迁移**：新增根 compose 不改验证栈；`install.sh` 幂等。
- **上游版本影响**：无新依赖（node/pnpm/uv 版本由既有 Dockerfile pin）。
- **如实登记**：不做全量打包验证；不做点击可达（`W-36`）；不做进程内出网白名单（`W-35`）。
