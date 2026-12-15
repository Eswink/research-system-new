/**
 * GOAL-20261215-126 EC-08：**从入口点击侧栏**到达 8 个域的主页面（旅程不得 `page.goto`）。
 *
 * 旧 e2e 全部 `page.goto("/#/…")` ⇒ 只证明「直达可达」，不证明「导航点得到」。
 * 本旅程只允许在**入口**（`/`）goto 一次；之后每一步都点侧栏的稳定 testid
 * （`navDomainTestId` / `navPageTestId`，声明在 `navigation/registry.ts`）。
 */

import { expect, test } from "@playwright/test";

import { assertNoUnmatched, stubApi } from "./stub-api";

/** 8 域 → 侧栏首个子页的**页面专属** testid（页面自己声明的身份）。 */
const DOMAIN_LANDING: readonly (readonly [string, string, string])[] = [
  ["plan", "overview-page", "#/plan/overview"],
  ["portfolio", "projects-page", "#/portfolio/projects"],
  ["run", "run-panel", "#/run/timeline"],
  ["library", "library-prompt-page", "#/library/prompts"],
  ["evidence", "inspection-panel", "#/evidence/claims"],
  ["insights", "reports-page", "#/insights/reports"],
  ["ops", "alerts-page", "#/ops/alerts"],
  ["govern", "budget-page", "#/govern/budget"],
];

test.beforeEach(async ({ page }) => {
  await stubApi(page);
});

test.afterEach(() => {
  assertNoUnmatched();
});

test("从入口点击侧栏到达八域主页面", async ({ page }) => {
  // 入口（不是任何被测路由）：此后不再 page.goto。
  await page.goto("/");
  await expect(page.getByTestId("console-main")).toBeVisible();

  for (const [domain, pageTestId, hash] of DOMAIN_LANDING) {
    await test.step(`click ${domain}`, async () => {
      const domainButton = page.getByTestId(`nav-domain-${domain}`);
      await expect(
        domainButton,
        `navigation entry for domain ${domain} must exist`,
      ).toBeVisible();
      await domainButton.click();
      await expect(page, `clicking ${domain} must land on ${hash}`).toHaveURL(
        new RegExp(`${hash}$`),
      );
      await expect(
        page.getByTestId(pageTestId),
        `domain ${domain} must render its page identity ${pageTestId}`,
      ).toBeVisible();
    });
  }
});
