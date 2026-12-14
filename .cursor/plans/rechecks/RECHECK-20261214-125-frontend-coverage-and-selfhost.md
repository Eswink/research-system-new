---
id: RECHECK-20261214-125
slug: frontend-coverage-and-selfhost
title: GOAL-20261214-125 收口复检 —— 前端调用点覆盖 + 自托管交付（含出网与 workspace 两处阻断）
plan_id: PLAN-20261214-130
parent_goal: GOAL-20261214-125
result: PASS_WITH_WARNINGS
status: COMPLETED
created_at: 2026-12-15
updated_at: 2026-12-15
verifier: tools/verify_goal125_closeout.py
assertions: tools/goal125_closeout_assertions.py
verify_paths:
  - tools/verify_goal125_closeout.py
  - tools/goal125_closeout_assertions.py
---

# RECHECK-20261214-125

## 结论

七条 EC 全部按**机械判据 + 实跑取真**两条腿取证：

- 前端两条（EC-01/02 调用点、EC-03 页面身份）由离线结构判据钉住，反证臂实测变红；
- 自托管三条（EC-04a 出网、EC-04b workspace、EC-05 安装器）在**真容器**里取真，
  四条负向臂分别给出「DNS 失败 / EROFS / 变量名写错被忽略 / 端口占用 exit 1」；
- 文档一条（EC-06）由 README 的六项边界与变量名对拍钉住。

**PASS_WITH_WARNINGS 的理由在 W-38…W-40**：出网的进程内白名单仍缺（部署面承诺）、
`click-through` 导航 e2e 仍缺、自托管只用本机 Docker 验证过（不做干净机器全量验证）。

## 检查结果

七条 EC 全 PASS（明细见「逐条证据」表）；残余 `W-38…W-40` 是 `PASS_WITH_WARNINGS` 的理由。

| EC | 结论 |
| --- | --- |
| EC-01 调用点判据 | PASS |
| EC-02 白名单诚实化 | PASS |
| EC-03 页面身份断言 | PASS |
| EC-04a 出网修复 | PASS |
| EC-04b workspace 修复 | PASS |
| EC-05 安装脚本与环境模板 | PASS |
| EC-06 README 安装节与安全边界 | PASS |

## 逐条证据

| EC | 判据 | 取真命令 / 文件 | 读数 |
| --- | --- | --- | --- |
| EC-01 | `route-consumers.test.ts` 第二层 | `pnpm exec tsx --test tests/unit/route-consumers.test.ts` | 4/4 pass；反证：注释掉 `api.updateLibrary(...)` ⇒ FAIL（点名 `PATCH /library/{p}`） |
| EC-02 | 同一文件 + 文档收缩 | `docs/frontend/UNCONSUMED.md` 登记表 | 只剩 `GET /health`、`POST /memory/{p}/conflicts/{p}/resolve`；把 `library/{id}` 写回 ⇒ 两条判据同时红 |
| EC-03 | `page-identity.test.ts` | `pnpm exec playwright test design-fidelity.spec.ts --grep 结构签名` | 3/3 pass；10 条 → 页面专属 testid；改回 `console-main` ⇒ 红；换成本条签名里没有的 id ⇒ 红 |
| EC-04a | `test_selfhost_delivery.py` + 容器内取真 | `docker compose run --rm --entrypoint python api -B -c "urlopen('https://opencode.ai/…')"` | `HTTPError 403`（网络通、无凭据）；`--network …_research_internal` 下 `URLError name resolution` |
| EC-04b | 同上 + 写面取真 | 容器内 `session_workspace_root(None)` + `mkdir`/`write_text` | `RESOLVED_ROOT /var/lib/research-os/workspaces`、`WROTE ok`；`down`+`up` 后文件仍在；只读根 ⇒ `EROFS`；拼错变量 ⇒ 忽略并落回 `data/session-workspaces` |
| EC-05 | 结构判据 + 四次实跑 | `LLM_MAIN_KEY=… bash scripts/install.sh` | 七服务 healthy、exit 0；重跑 `.env.selfhost` 逐字节不变；端口被占 ⇒ exit 1 并点名键 |
| EC-06 | `test_selfhost_delivery.py::test_readme_…` | `README.md` 安装节 | 前置 / 三步 / 必填表 / 常见故障 / 六项安全边界齐全；变量名与 `workspace_wiring.py` 的常量对拍 |

## 判据自身的缺陷（本轮抓到并修）

这三条值得单独记，因为它们都是**判据说绿而事实为假**：

1. **`readWhitelist()` 读全文**：文档里「已接线留档」「本轮接法」两张同形表格被当成豁免条目
   （实测 10 条假命中）⇒ 「白名单里出现已接线路由」判据方向恰好反了。改为只读 `## 登记表`
   区段。
2. **调用点扫描不剥注释**：反证臂「注释掉调用点」**仍然绿**。改为先剥字符串再剥注释；
   方法体的路径提取也改成只剥注释（否则注释里的路径会被当消费者）。
3. **安装器的四种「看起来成功」**：`tr | head` 在 `pipefail` 下 SIGPIPE 静默退出（写文件前）、
   端口检查读死默认值（配了 25432 仍查 15432）、`docker compose up` 失败不处理
   （打印 “Research OS is up” 且 exit 0）、重跑被自己占的端口拦住（与幂等矛盾）。

## 产品侧同时修掉的三处真实阻断

- **镜像起不来**：`openhands-sdk==1.42.0` 只在 `[dependency-groups].dev`，而镜像用
  `uv sync --no-dev`，`adapters/openhands` 是产品包 ⇒ `ModuleNotFoundError: openhands`。
  移到 `[project].dependencies`（pin 不变，`uv.lock` 只动分组归属）。
- **命名卷属主**：`research_os_workspaces` 首次挂载以 root:root 覆盖镜像目录，而进程是
  uid 10001 ⇒ `EACCES`。`Dockerfile.python` 预建该目录再 `chown`。
- **布局门**：根目录不许放 compose（既有卫生门）⇒ 栈移到 `infra/compose/selfhost.yaml`，
  并把 `REPOSITORY_HYGIENE.md` 的「四个栈」更新为五个（这是正当登记，不是放松判据）。

## 残余与未覆盖（不冒充完成）

见 GOAL 的「残余」`W-1…W-40` 与「未覆盖」`U-1…U-13`；本轮新增 `W-35`（进程内出网白名单）、
`W-36`（点击可达 e2e）、`W-37`（`.env.example` 的 DSN 与容器不同名）、`W-38`（自托管只用
本机验证）、`W-39`（调用点只判 `src/features` 与 `LiveConsole`，不判路由可达）、
`W-40`（`install.sh` 没有 PowerShell 版）。

## 声称边界

`R-1` 不宣称「后端每条路由都有 UI」——只给调用点与页面身份两层的读数与白名单；
`R-2` 不宣称「自托管在任何机器上都跑得起来」——不做全量打包验证；
`R-3` 不宣称「出网安全」——只保证只绑 loopback + 文档写清出网目标；
`R-4` 不宣称项目安全（`R-M1` 仍未收口）。
