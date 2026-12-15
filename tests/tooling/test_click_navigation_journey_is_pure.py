"""GOAL-20261215-126 EC-08：点击可达旅程的**结构面**（不 goto、八域齐、testid 同源）。

e2e 本身只能在浏览器里跑（Playwright）。本判据把它的**来源**变成机械事实：

1. 旅程里**没有** `page.goto`（入口那一次只在 beforeEach/首行之前；被测路由不得直达）；
2. 八个域**全部**在册，且每个都用 `nav-domain-<id>` 点击；
3. 导航 testid 由 `navigation/registry.ts` 的 helper 声明（Sidebar 不自己拼字符串）；
4. 页面身份 testid 是**页面专属**的（8 个值互不相同）。
"""

from __future__ import annotations

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SPEC = _ROOT / "apps/web/tests/e2e/click-navigation.spec.ts"
_REGISTRY = _ROOT / "apps/web/src/navigation/registry.ts"
_SIDEBAR = _ROOT / "apps/web/src/layout/Sidebar.tsx"

_DOMAINS = ("plan", "portfolio", "run", "library", "evidence", "insights", "ops", "govern")


def _journey_body(text: str) -> str:
    start = text.index('test("从入口点击侧栏到达八域主页面"')
    code = "\n".join(line.split("//", 1)[0] for line in text[start:].splitlines())
    return code


def test_the_journey_only_enters_at_the_console_root() -> None:
    body = _journey_body(_SPEC.read_text(encoding="utf-8"))
    assert body.count("page.goto") == 1, body
    assert 'page.goto("/")' in body, "唯一允许的直达是入口 `/`（不是任何被测路由）"
    assert "#/" not in body.split('page.goto("/")', 1)[1].split(";", 1)[0], body


def test_all_eight_domains_are_navigated_by_click_and_have_page_identity() -> None:
    text = _SPEC.read_text(encoding="utf-8")
    for domain in _DOMAINS:
        assert f'["{domain}",' in text, domain
    identities = re.findall(r'\["[a-z]+", "([a-z-]+-page|run-panel|inspection-panel)",', text)
    assert len(identities) == 8, identities
    assert len(set(identities)) == 8, identities


def test_navigation_testids_are_declared_in_the_registry() -> None:
    registry = _REGISTRY.read_text(encoding="utf-8")
    assert "export function navDomainTestId(" in registry
    assert "export function navPageTestId(" in registry
    sidebar = _SIDEBAR.read_text(encoding="utf-8")
    assert "navDomainTestId(id)" in sidebar
    assert "navPageTestId(domain.id, page)" in sidebar
    assert "nav-domain-${id}" not in sidebar, "Sidebar 不得自己拼导航 testid"
