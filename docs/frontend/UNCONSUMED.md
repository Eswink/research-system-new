# 未消费的后端路由登记表

（**如实登记**那些后端有、前端没有消费者的路由。目的不是消灭这份表，而是让「暂不暴露」
成为一个**可审计的决定**，而不是一个没人查的空白。）

**判据**（`apps/web/tests/unit/backend-route-coverage.test.ts` +
`unconsumed-registry.test.ts`）：

1. `docs/api/openapi.m13.json` 里的每条路由**要么**在前端有请求形状同形的消费者，
   **要么**在本表里有一行；
2. 本表每行的**理由必须非空且非占位符**（`-` / `TODO` / `TBD` / `待补` 都算空）；
3. 本表每行的路径必须**真的**存在于 OpenAPI（写错路径 = 这条登记保护不到任何东西）；
4. 同一条路由不得登记两次。

**白名单不是刷覆盖率数字的工具**。往这里加一行之前，先确认它真的不该有 UI：
能接线的就接线（那是本文件存在的意义的反面）。本轮已经把 7 条接上了消费者，
剩下的每一条都写在下面并给出理由。

**第二轮（GOAL-20261214-125 EC-02）：白名单从 5 条收缩到 2 条。**

上一版这里的 5 条里有 **3 条其实已经有 client 方法**（`libraryClient.detail()`、
`memoryClient.validity()`、`runClient.retryTask()`）—— 它们缺的不是「没有能力」，
而是**没有调用点**：界面上点不到。按「能接线的就接线」的规则，这 3 条本轮接进了页面
（库页的「详情/归档」、记忆页的「按此时点判定」、运行页的「重试此任务」），
因此不再登记在这里。

同时 `apps/web/tests/unit/route-consumers.test.ts` 把这条纪律做成了机械判据：
**白名单里出现一条已经有调用点的路由 ⇒ 红**（拿白名单刷覆盖率），
且白名单必须恰好只剩下面 2 条 —— 加了新行就会红，逼着写下理由并更新判据。

## 登记表

| 方法 | 路径 | 理由 |
| --- | --- | --- |
| GET | /health | 进程存活探针（`{"status": "ok"}`），供部署/编排系统与 CI 健康检查使用；控制台没有消费它的场景 —— 界面上的「系统可用性」读的是 `GET /llm-endpoints/{id}/health`（端点级，已接线），不是进程级探针。给它加 UI 等于把运维探针做成用户按钮。 |
| POST | /memory/{memory_id}/conflicts/{other_id}/resolve | **证据矛盾的人工裁决面**（GOAL-20261111-110 EC-02）：缺省返回 `REQUIRE_HUMAN` 判词、**不落账**；只有显式声明策略或带 `resolved_by` 时才写。控制台**故意不接**——「谁来裁决这条矛盾」是治理动作（当前没有审批工作流、也没有多主体身份），把按钮做进记忆页等于给「自动消解」开一个可点入口。GOAL 的 `U-2` 已登记：接前端时要与审批面一起设计。 |
| GET | /run-queue | **运维读面**（GOAL-20261217-129 EC-05）：异步 run 队列的深度、在跑数与执行槽位。它是守护线程/自动化与运维的读数（与 `/health` 同类），控制台当前没有消费场景；给它加 UI 等于把后台队列的内部状态做成用户按钮。 |
| GET | /runs/{run_id}/hypotheses | **假设集读面**（GOAL-20261220-131 EC-03）：`HypothesisStore.for_run` 的只读投影（候选 / 排序 / 理由 / 证据链接；无 store 503 点名）。控制台当前没有消费场景——选择门与候选展示属于后续 UI 设计（与审批面一起做）；给它加 UI 等于把模型写的候选正文做成可点选择面，需要先与审批工作流一起设计。 |

## 已经接上消费者的（本轮的处置，留档）

这 7 条此前零消费者，**本轮接了线**，因此**不在**上表里：

| 路由 | 接法 |
| --- | --- |
| `GET /runs/{id}/reviews` | `inspectionClient.reviews()` + `ReviewPanelSection`（RunPanel）：逐条判词原文 + `reviewed_by` / `reviewer_model` / `reviewed_at`。**前端不做聚合** —— `aggregate_panel` 是领域逻辑。 |
| `PUT /projects/{id}/direction` | `projectsClient.setDirection()` + `ProjectDirectionEditor`（ProjectsPage 每行）：空输入 = 清除（发 `null`）。 |
| `POST` / `GET` `/projects/{id}/programs`、`GET /programs/{id}`、`POST /programs/{id}/advance` | 新 `programsClient.ts` + `ProgramsSection`（ProjectsPage）：列表 + 「推进一轮」按钮，按钮显示服务端返回的决定本身。**只做最小读面**，完整程序页不在本轮。 |

另有 3 条此前**只加了 client 方法但 UI 不消费**（等于「加了个方法然后不在任何地方调它」）。
**GOAL-20261214-125 EC-02 已把它们接进了页面**，因此它们退出了白名单：

| 方法 | 路径 | 接法（本轮） |
| --- | --- | --- |
| GET | /library/{resource_id} | `libraryClient.detail()` → `LibraryDetailDrawer`（库页每行「详情」）：抽屉给列表为省宽度截断/未展示的 `created_at` / `updated_at` / 完整 `content_ref`。 |
| GET | /projects/{project_id}/memory/validity | `memoryClient.validity(at)` → `MemoryValidityPanel`（记忆页）：用户填**显式时点**，逐条显示服务端判定（不在前端补挂钟）。 |
| POST | /tasks/{task_id}/retry | `runClient.retryTask()` → `TaskRetryControl`（运行页任务卡）：只在 `FAILED` / `CANCELLED` 出现，两段式确认，服务端 detail 原样呈现。 |

同一轮还接上了另外 8 条同样只有 client 方法的路由（此前既没接线、也没登记 ——
第一层判据只判字面量，所以没被发现）：

| 方法 | 路径 | 接法（本轮） |
| --- | --- | --- |
| POST | /agents/{agent_id}/clone | `AgentRowActions`（团队页每张 Agent 卡「克隆」）。 |
| DELETE | /agents/{agent_id} | 同上「删除」（两段式确认；契约基线项由服务端 404 拒绝，原样显示）。 |
| POST | /roles/custom | `CustomContractForm`（团队页 Role 面板）：提交整份契约文档 JSON。 |
| POST | /team-templates/custom | `CustomContractForm`（团队页 TeamTemplate 面板）。 |
| DELETE | /protocol-drafts/{draft_id} | `DraftDeleteButton`（协议编辑器草稿库每行）。 |
| PATCH | /tool-provider-registrations/{provider_id} | `RegistrationPinUpdate`（集成页注册表每行「改 pin」，只动 `pinned_revision`）。 |
| GET | /workspace-snapshots | `SnapshotCapabilityCard`（运行工作区快照面板）：存储是否配置 / 保留份数 / 单文件上限。 |

