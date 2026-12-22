#!/usr/bin/env python3
"""GOAL-20261214-125 的本轮断言集（**形态与读数面**；不重跑容器、不出网）。

七条 EC 都已有各自的机械判据在树，本文件只把「这些判据所依赖的结构还在」串起来，
外加两处本轮特有的**读数面**：

1. **EC-01/02 调用点判据在位**（`tests/unit/route-consumers.ts` + `.test.ts`），且
   白名单只剩两条（从文档的「登记表」区段读，不读留档表）。
2. **EC-03 页面身份判据在位**（`tests/unit/page-identity.test.ts`）+ 基线里零
   `console-main` 身份（从 spec 原文数）。
3. **EC-04a/04b compose 形态**（egress 只挂 api、workspace 卷同名、只绑 loopback），
   以及代码里的根变量常量。
4. **EC-05/06 安装器与文档**（幂等分支、必填键、README 六条边界）。
5. **收口资产自洽**（本文件 / 验证器 / 子 PLAN / RECHECK 都在树）。

**为什么不在验证器里重跑 docker/pytest**：验证器要能在任意树（两树复检的干净
worktree）上跑且判词行纯净；重跑会把第二个门拉进来。真行为证据在
`scratch/goal125/`（出网 403 / 写入 ok / 重启持久 / 令牌 401→201 / 端口拒绝 exit 1）。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261214-125-frontend-coverage-and-selfhost.md"
PLAN = ".cursor/plans/tasks/PLAN-20261214-130-frontend-coverage-and-selfhost.md"
COMPOSE = "infra/compose/selfhost.yaml"
INSTALL = "infra/selfhost/install.sh"
ENV_TEMPLATE = ".env.selfhost.example"
README = "README.md"
UNCONSUMED = "docs/frontend/UNCONSUMED.md"
ROUTE_CRITERION = "apps/web/tests/unit/route-consumers.test.ts"
ROUTE_SUPPORT = "apps/web/tests/unit/route-consumers.ts"
PAGE_CRITERION = "apps/web/tests/unit/page-identity.test.ts"
DELIVERY_CRITERION = "tests/tooling/test_selfhost_delivery.py"
DESIGN_SPEC = "apps/web/tests/e2e/design-fidelity.spec.ts"
WORKSPACE_WIRING = "services/api/workspace_wiring.py"
PY_DOCKERFILE = "infra/docker/research/Dockerfile.python"
SELF = "tools/verify_goal125_closeout.py"

#: EC-02 收敛后的白名单（只有真不做的几条）。
#: GOAL-20261217-129 EC-05：新增运维读面 `GET /run-queue`（与 `/health` 同类，控制台不消费）。
WHITELIST = (
    "GET /health",
    "POST /memory/{memory_id}/conflicts/{other_id}/resolve",
    "GET /run-queue",
    "GET /runs/{run_id}/hypotheses",
)
#: EC-03：设计基线里不得再有以通用容器当页面身份的路由。
SHELL_TESTID = 'testid: "console-main"'
#: README 安全边界必须逐个点名的六项。
BOUNDARIES = ("127.0.0.1", "docker inspect", "research_egress", "AGPL", "docker.sock", "loopback")


def _text(root: Path, relative: str) -> str:
    path = root / relative
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _whitelist_rows(root: Path) -> list[str]:
    """只读 `## 登记表` 区段（与 unconsumed-registry.ts 同口径）。"""
    text = _text(root, UNCONSUMED)
    heading = re.search(r"^##\s*登记表\s*$", text, re.MULTILINE)
    if heading is None:
        return []
    tail = text[heading.end() :]
    nxt = re.search(r"^##\s", tail, re.MULTILINE)
    scoped = tail if nxt is None else tail[: nxt.start()]
    keys: list[str] = []
    for line in scoped.splitlines():
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.fullmatch(r"[A-Z]+", cells[0]):
            continue
        if not cells[1].startswith("/"):
            continue
        keys.append(f"{cells[0]} {cells[1]}")
    return keys


def _frontmatter(goal: str, key: str) -> str:
    if not goal.startswith("---"):
        return ""
    parts = goal.split("---", 2)
    if len(parts) < 3:
        return ""
    for line in parts[1].splitlines():
        if line.startswith(f"{key}:"):
            return line.split(":", 1)[1].strip()
    return ""


def _criterion_names(relative: str, root: Path) -> set[str]:
    """一个**TypeScript** 判据文件里 `test("…")` 的名字集合。

    不能走 `ast.parse`（那是 Python 语法，TS 文件里第一个中文注释就炸）：这里用行首
    定位 `test(` / `it(`，只取紧随其后的字符串字面量。注释里的「假 test」不会命中，
    因为只认行首（缩进）之后紧跟 `test(` 的形态。
    """
    text = _text(root, relative)
    names: set[str] = set()
    for match in re.finditer(r'^\s*(?:test|it)\(\s*"([^"]+)"', text, re.MULTILINE):
        names.add(match.group(1))
    return names


def _runtime_dependency_has(root: Path, spec: str) -> bool:
    """`[project].dependencies` 里有没有这条 pin（**只读这一段**，不看 dev 组）。"""
    text = _text(root, "pyproject.toml")
    section = re.search(r"^\[project\]\s*$", text, re.MULTILINE)
    if section is None:
        return False
    tail = text[section.end() :]
    stop = re.search(r"^\[", tail, re.MULTILINE)
    project = tail if stop is None else tail[: stop.start()]
    deps = re.search(r"^dependencies\s*=\s*\[(.*?)\]", project, re.MULTILINE | re.DOTALL)
    return deps is not None and spec in deps.group(1)


def _ec01_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-01/EC-02：第二层判据在位，且白名单只剩真不做的两条。"""
    support = _text(root, ROUTE_SUPPORT)
    names = _criterion_names(ROUTE_CRITERION, root)
    rows = _whitelist_rows(root)
    return [
        toolbox.verdict(
            "call-site-criterion-is-in-tree",
            (root / ROUTE_CRITERION).is_file()
            and "every non-whitelisted route has a client method with a call site" in names,
            "EC-01 的第二层判据必须在树且带那条 test",
        ),
        toolbox.verdict(
            "call-site-scan-strips-comments",
            "stripComments" in support and "codeOnly" in support,
            "注释掉的调用点不能算调用（第一版实测假绿）",
        ),
        toolbox.verdict(
            "barrel-leg-is-modelled",
            "barrelExports" in support and "productCallSites" in support,
            "api.<key> 转发必须算调用点（否则 100+ 条已接线路由被判死）",
        ),
        toolbox.verdict(
            "whitelist-is-down-to-four",
            rows == list(WHITELIST),
            f"白名单实际 {rows}（应为 {list(WHITELIST)}）",
        ),
        toolbox.verdict(
            "laundering-criterion-is-in-tree",
            any("laundering coverage" in name for name in names),
            "白名单里出现已接线路由必须判红",
        ),
    ]


def _ec03_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-03：页面身份判据在位，基线里零通用身份。"""
    names = _criterion_names(PAGE_CRITERION, root)
    spec = _text(root, DESIGN_SPEC)
    identities = len(re.findall(r'\{\s*name: "[^"]+",\s*hash: "#/', spec))
    return [
        toolbox.verdict(
            "page-identity-criterion-is-in-tree",
            (root / PAGE_CRITERION).is_file()
            and "every design-baseline route asserts a page-specific testid" in names,
            "EC-03 的页面身份判据必须在树",
        ),
        toolbox.verdict(
            "design-spec-has-no-shell-identity",
            SHELL_TESTID not in spec,
            "10 条基线路由此前用 console-main 当页面身份（换错页也绿）",
        ),
        toolbox.verdict(
            "design-spec-keeps-all-routes",
            identities >= 35,
            f"主截图仍覆盖至少 35 条路由（实际 {identities}）",
        ),
    ]


def _ec04_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-04a/04b：compose 形态与代码里的根变量常量。"""
    compose = _text(root, COMPOSE)
    wiring = _text(root, WORKSPACE_WIRING)
    dockerfile = _text(root, PY_DOCKERFILE)
    return [
        toolbox.verdict("selfhost-compose-is-in-tree", (root / COMPOSE).is_file()),
        toolbox.verdict(
            "egress-network-enables-masquerade",
            "research_egress" in compose
            and 'com.docker.network.bridge.enable_ip_masquerade: "true"' in compose,
            "EC-04a：专用 egress 网络必须开 masquerade",
        ),
        toolbox.verdict(
            "validation-stack-defaults-untouched",
            "internal: true" in _text(root, "infra/compose/research-validation.yaml")
            and 'enable_ip_masquerade: "false"'
            in _text(root, "infra/compose/research-validation.yaml"),
            "EC-04a：验证栈的默认安全声明不得被改",
        ),
        toolbox.verdict(
            "workspace-root-variable-is-code-named",
            'WORKSPACE_ROOT_ENV = "RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT"' in wiring
            and "root = session_workspace_root(settings)" in wiring,
            "EC-04b：会话根与快照根必须是同一个变量",
        ),
        toolbox.verdict(
            "image-precreates-the-workspace-dir",
            "/var/lib/research-os/workspaces" in dockerfile,
            "命名卷沿用镜像层属主：目录必须在镜像里先建（否则 EACCES）",
        ),
        toolbox.verdict(
            "runtime-deps-carry-openhands-sdk",
            _runtime_dependency_has(root, "openhands-sdk==1.42.0"),
            "镜像用 --no-dev：产品 import 的 SDK 不能只在 dev 组",
        ),
    ]


def _ec0506_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-05/EC-06：安装器幂等、模板无真值、README 边界齐全。"""
    install = _text(root, INSTALL)
    template = _text(root, ENV_TEMPLATE)
    readme = _text(root, README)
    return [
        toolbox.verdict(
            "installer-keeps-existing-values",
            "existing ${ENV_FILE} kept as-is" in install,
            "EC-05：重跑不得覆盖已有值",
        ),
        toolbox.verdict(
            "installer-reuses-its-own-ports",
            "stack_port_is_ours" in install,
            "EC-05：本栈自己占着的端口不算冲突（否则第二次运行必失败）",
        ),
        toolbox.verdict(
            "installer-fails-on-up-error",
            "docker compose up failed" in install,
            "EC-05：up 失败必须非零退出（否则会打印 is up 而退出 0）",
        ),
        toolbox.verdict(
            "template-has-no-real-value",
            "LLM_MAIN_KEY=\n" in template
            or template.rstrip().endswith("LLM_MAIN_KEY=")
            or re.search(r"^LLM_MAIN_KEY=\s*$", template, re.MULTILINE) is not None,
            "EC-05：模板里不得有真凭据",
        ),
        toolbox.verdict(
            "readme-names-every-boundary",
            all(item in readme for item in BOUNDARIES),
            "EC-06：README 必须逐条点名安全边界",
        ),
        toolbox.verdict(
            "readme-documents-the-installer",
            "infra/selfhost/install.sh" in readme and "docker inspect" in readme,
            "EC-06：README 必须有安装节并说清 token 可见性",
        ),
    ]


def _asset_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """收口资产自洽：GOAL 七条 EC、子 PLAN、复检、交付判据都在树。"""
    goal = _text(root, GOAL)
    return [
        toolbox.verdict(
            "goal-declares-seven-ecs",
            all(f"id: EC-0{n}" in goal for n in range(1, 7)),
            "GOAL 必须声明 EC-01…EC-06（含 EC-04a/04b 两段）",
        ),
        toolbox.verdict(
            "goal-ec04-is-split",
            "EC-04a" in goal and "EC-04b" in goal,
            "EC-04 必须分成出网（a）与 workspace（b）两段",
        ),
        toolbox.verdict("child-plan-is-in-tree", (root / PLAN).is_file()),
        toolbox.verdict("delivery-criterion-is-in-tree", (root / DELIVERY_CRITERION).is_file()),
        toolbox.verdict(
            "goal-latest-recheck-resolves",
            (root / _frontmatter(goal, "latest_recheck")).is_file()
            if _frontmatter(goal, "latest_recheck") not in ("", "null")
            else False,
            "GOAL 的 latest_recheck 必须指向树内的复检文件",
        ),
        toolbox.verdict("verifier-is-in-tree", (root / SELF).is_file()),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """六组断言拼起来（每组单列 ⇒ 函数门与可读性两边都成立）。"""
    verdicts: list[Any] = []
    verdicts.extend(_ec01_verdicts(root, toolbox))
    verdicts.extend(_ec03_verdicts(root, toolbox))
    verdicts.extend(_ec04_verdicts(root, toolbox))
    verdicts.extend(_ec0506_verdicts(root, toolbox))
    verdicts.extend(_asset_verdicts(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
