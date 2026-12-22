/**
 * 第二层判据：**每条非白名单路由的 client 方法必须有调用点**（GOAL-20261214-125 EC-01）。
 *
 * 第一层（`backend-route-coverage.test.ts`）只问「`src/api/*.ts` 里有没有同形字面量」。
 * 它问的是「**写过请求**」，不是「**界面上点得到**」—— 实测三处死方法（`libraryClient.detail()`、
 * `memoryClient.validity()`、`runClient.retryTask()`）在第一层下照样绿。
 *
 * 第二层要求完整三段（解析原语在 `route-consumers.ts`）：
 * 路由 → client 方法（同形字面量）→ 导出面（barrel 键或直接 import）→ **产品代码里的调用点**。
 *
 * **白名单同时被两向判**：登记了却**已经**有调用点的路由 ⇒ 红（那是拿白名单刷覆盖率）；
 * 有调用点但**没**登记、也没有消费者的 ⇒ 红（第一层的职责，这里不重复）。
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { openapiRoutes, readWhitelist } from "./unconsumed-registry";
import {
  barrelExports,
  clientMethods,
  isCalled,
  methodsForRoute,
  productCallSites,
  shape,
} from "./route-consumers";

/** 受判路由数下限（沿用第一层 `:170` 的空真守卫形态）。 */
const MIN_ROUTES = 100;

const methods = clientMethods();
const barrel = barrelExports();
const sites = productCallSites();
const listed = new Set(readWhitelist().map((entry) => `${entry.method} ${shape(entry.path)}`));

/** 一条路由的候选 client 方法与它们各自的调用状态。 */
function status(route: { method: string; path: string }): {
  key: string;
  candidates: string[];
  called: string[];
} {
  const candidates = methodsForRoute(route.method, route.path, methods);
  return {
    key: `${route.method} ${route.path}`,
    candidates: candidates.map((method) => `${method.object}.${method.name}`),
    called: candidates
      .filter((method) => isCalled(method, sites, barrel))
      .map((method) => `${method.object}.${method.name}`),
  };
}

test("every non-whitelisted route has a client method with a call site", () => {
  const routes = openapiRoutes();
  assert.ok(routes.length > MIN_ROUTES, `only ${String(routes.length)} routes parsed`);
  const missing = routes
    .filter((route) => !listed.has(`${route.method} ${shape(route.path)}`))
    .map(status)
    .filter((entry) => entry.called.length === 0);
  assert.deepEqual(
    missing.map((entry) => {
      const candidates = entry.candidates.join(", ") || "none";
      return `${entry.key} (client methods: ${candidates}; none has a call site)`;
    }),
    [],
    "这些路由的 client 方法存在但没有调用点（死方法），或压根没有 client 方法",
  );
});

test("the call-site scan is not vacuous (positive and negative arms)", () => {
  const routes = openapiRoutes();
  assert.ok(routes.length > MIN_ROUTES, "空真守卫：受判路由数不足");
  const withSites = routes
    .filter((route) => !listed.has(`${route.method} ${shape(route.path)}`))
    .map(status)
    .filter((entry) => entry.called.length > 0);
  assert.ok(withSites.length > MIN_ROUTES, `找到调用点的路由只有 ${String(withSites.length)}`);
  // 反证臂：本判据读的是**真的调用点**，不是「方法存在」。一个不存在的 client 方法当然没有调用点。
  assert.equal(
    sites.direct.has("libraryClient.noSuchMethod"),
    false,
    "反证臂失效：调用点集合里出现了不存在的成员",
  );
  assert.ok(
    sites.direct.size > 0 && sites.barrel.size > 0,
    "两条腿（直接调用 / barrel 调用）都必须非空",
  );
});

test("whitelisted routes carry no call site (else the whitelist is laundering coverage)", () => {
  const routes = openapiRoutes();
  const byKey = new Map(routes.map((route) => [`${route.method} ${shape(route.path)}`, route]));
  const laundered: string[] = [];
  for (const key of listed) {
    const route = byKey.get(key);
    if (route === undefined) continue; // 路径写错由 `unconsumed-registry.test.ts` 判
    const entry = status(route);
    if (entry.called.length > 0) laundered.push(`${entry.key} -> ${entry.called.join(", ")}`);
  }
  assert.deepEqual(laundered, [], "白名单里有已经有调用点的路由：能接线的就接线");
});

test("the whitelist is down to the four routes that are deliberately not wired", () => {
  const keys = [...listed].sort();
  assert.deepEqual(keys, [
    "GET /health",
    "GET /run-queue",
    "GET /runs/{p}/hypotheses",
    "POST /memory/{p}/conflicts/{p}/resolve",
  ]);
});
