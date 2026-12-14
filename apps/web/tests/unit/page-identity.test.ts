/**
 * 页面身份判据：每条设计基线路由都必须断言**页面专属** testid（GOAL-20261214-125 EC-03）。
 *
 * **补的是哪一格**：`design-fidelity.spec.ts` 的 35 条路由里有 10 条把通用 `console-main`
 * 当页面身份（`plan-overview` / `portfolio-experiments` / `portfolio-compare` /
 * `run-workspace` / `library-lineage` / `insights-cost-analytics` / `ops-compute` /
 * `govern-budget` / `govern-audit` / `settings`）。`console-main` 是**外壳**的容器：
 * 换错页面、错到 GapPage、或整页白屏只留外壳，这 10 条**照样绿** ——
 * 它们断言的是「应用挂载了」，不是「这一页渲染了」。
 *
 * 判据读两处**结构事实**，不跑像素（像素门与本判据互不顶替）：
 * ① `design-fidelity.spec.ts` 的 `ALL_ROUTES` 里每条路由的 `testid` 必须**不是** `console-main`；
 * ② 该 testid 必须真的出现在**这条路由自己的**结构签名（`design-outlines.json`）里 ——
 *    否则「换了个名字」也可能换到一个别的页面才有的 id。
 *
 * 反证：把任一条改回 `console-main` ⇒ ① 红；把 testid 换成本条路由签名里没有的 id ⇒ ② 红。
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

import { loadOutlines } from "../e2e/design-outline";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const E2E = path.join(HERE, "../e2e");
const SPEC = path.join(E2E, "design-fidelity.spec.ts");

/** 外壳/通用身份：不能当页面身份（它们在任何页面都在）。 */
const SHELL_TESTIDS = new Set(["console-main"]);

interface RouteIdentity {
  name: string;
  testid: string;
}

/** 签名里有没有这个 testid 标记（每行一个节点；空签名 = 没有）。 */
function hasTestid(outline: string | undefined, marker: string): boolean {
  return (outline ?? "").split("\n").some((node) => node.includes(marker));
}

/** 解析 `ALL_ROUTES`（只认三字段都在同一对象字面量里的行）。 */
export function routeIdentities(): RouteIdentity[] {
  const source = readFileSync(SPEC, "utf8");
  return [...source.matchAll(/\{\s*name: "([^"]+)",\s*hash: "#\/[^"]+",\s*testid: "([^"]+)"/g)].map(
    (match) => ({ name: match[1] ?? "", testid: match[2] ?? "" }),
  );
}

test("every design-baseline route asserts a page-specific testid", () => {
  const identities = routeIdentities();
  assert.ok(identities.length >= 35, `只解析出 ${String(identities.length)} 条路由`);
  const shellOnly = identities
    .filter((identity) => SHELL_TESTIDS.has(identity.testid))
    .map((identity) => `${identity.name} -> ${identity.testid}`);
  assert.deepEqual(shellOnly, [], "这些路由把外壳容器当页面身份：换错页面也绿");
});

test("each asserted testid is present in that route's own outline", () => {
  const identities = routeIdentities();
  const outlines = loadOutlines();
  const missing: string[] = [];
  for (const identity of identities) {
    const outline = outlines[identity.name];
    assert.ok(outline !== undefined, `结构签名缺路由 ${identity.name}`);
    if (!hasTestid(outline, `testid=${identity.testid}`)) {
      missing.push(`${identity.name} -> ${identity.testid}`);
    }
  }
  assert.deepEqual(missing, [], "断言的 testid 不在这条路由自己的结构签名里");
});

test("the two arms above are not vacuous", () => {
  const identities = routeIdentities();
  // 正例臂：至少 30 条路由的 testid 在签名里真的找得到（上面第二条判据不是空跑）。
  const outlines = loadOutlines();
  const found = identities.filter((identity) =>
    hasTestid(outlines[identity.name], `testid=${identity.testid}`),
  );
  assert.ok(found.length >= 30, `只在 ${String(found.length)} 条路由上找到了断言的 testid`);
  // 反例臂：`console-main` 确实在**绝大多数**签名里（所以它是外壳，不是页面身份）。
  // `command-center` 例外：它整页渲染在 `command-center` 身份之下，没有外壳容器。
  const shellOnly = identities.filter((identity) => SHELL_TESTIDS.has(identity.testid));
  assert.deepEqual(shellOnly, [], "SHELL_TESTIDS 口径把真页面身份也当成了外壳");
  const hasShell = identities.filter((identity) =>
    hasTestid(outlines[identity.name], "testid=console-main"),
  );
  assert.ok(
    hasShell.length >= identities.length - 1,
    `console-main 只在 ${String(hasShell.length)}/${String(identities.length)} 条签名里：外壳前提变了`,
  );
});
