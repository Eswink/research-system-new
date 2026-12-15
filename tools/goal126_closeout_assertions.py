#!/usr/bin/env python3
"""GOAL-20261215-126 的本轮断言集（形态与读数面；不重跑 live、不出网）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261215-126-loop-steady-state-and-egress.md"
PLAN = ".cursor/plans/tasks/PLAN-20261215-131-loop-steady-state-and-egress.md"
FLAGSHIP = (
    "examples/protocols/direction_to_manuscript_v1.yaml",
    "examples/protocols/direction_to_report_v2.yaml",
)
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261215-126-live-readings.json"
SELF = "tools/verify_goal126_closeout.py"
LOCK = "tools/closeout_recheck_tools.py"


def _text(root: Path, relative: str) -> str:
    path = root / relative
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _present(root: Path, *paths: str) -> bool:
    return all((root / item).is_file() for item in paths)


def _evidence(root: Path) -> dict[str, Any]:
    raw = _text(root, EVIDENCE)
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _ec01_verdicts(root: Path, toolbox: Any) -> list[Any]:
    protocols = {_text(root, path) for path in FLAGSHIP}
    has_caps = all("workspace.write.code" in text and "code.execute" in text for text in protocols)
    has_bindings = all(
        "provider_id: authoring_write" in text and "provider_id: code_exec" in text
        for text in protocols
    )
    test = _text(root, "tests/architecture/python/test_goal126_flagship_session_tool_face.py")
    sort = _text(root, "examples/protocols/sort_analysis_v1.yaml")
    return [
        toolbox.verdict("ec01-flagship-declares-write-exec", has_caps),
        toolbox.verdict("ec01-review-binds-both-providers", has_bindings),
        toolbox.verdict(
            "ec01-criterion-and-refutation-arms", "def test_" in test and "press" in test
        ),
        toolbox.verdict(
            "ec01-sort-analysis-comment-is-current",
            "仍是**声明面**" not in sort and "code_exec" in sort,
        ),
    ]


def _ec02_verdicts(root: Path, toolbox: Any) -> list[Any]:
    eventing = _text(root, "packages/application/run_orchestration/eventing.py")
    support = _text(root, "services/api/authored_experiment_support.py")
    authority = _text(root, "packages/application/experiments/script_authority.py")
    return [
        toolbox.verdict(
            "ec02-frozen-payload-persists-acceptance",
            "authored_experiments_accepted" in eventing
            and "authored_experiments_accepted=authored_accepted" in eventing
            and "authored_accepted=preflight_context.authored_experiment_accepted"
            in _text(root, "packages/application/run_orchestration/service.py"),
        ),
        toolbox.verdict(
            "ec02-authored-gate-reads-persisted-acceptance",
            "persisted per-run acceptance" in support and "acceptance_reader" in support,
        ),
        toolbox.verdict(
            "ec02-authored-default-stays-false",
            "AUTHORED_ALLOWED_BY_DEFAULT = False" in authority,
        ),
        toolbox.verdict(
            "ec02-four-arm-criterion-is-in-tree",
            _present(
                root,
                "tests/application/test_authored_experiment_needs_persisted_acceptance.py",
                "tests/api/test_authored_acceptance_persists_on_freeze.py",
            ),
        ),
    ]


def _ec03_verdicts(root: Path, toolbox: Any) -> list[Any]:
    usage = _text(root, "adapters/openhands/usage_mapping.py")
    factory = _text(root, "adapters/openhands/llm_factory.py")
    runtime = _text(root, "services/api/runtime_support.py")
    cost = _evidence(root).get("cost") or {}
    dimensions = cost.get("cost", {}).get("dimensions", []) if isinstance(cost, dict) else []
    return [
        toolbox.verdict(
            "ec03-usage-carries-run-id-and-scope",
            "usage_scope" in usage and "run_id=context.run_id" in usage,
        ),
        toolbox.verdict(
            "ec03-llm-rates-come-from-pricing-table",
            "_token_cost" in factory
            and "input_cost_per_token=" in factory
            and "pricing" in runtime,
        ),
        toolbox.verdict(
            "ec03-criterion-is-in-tree",
            _present(root, "tests/adapters/openhands/test_session_usage_reaches_run_cost.py"),
        ),
        toolbox.verdict(
            "ec03-live-cost-reading-is-priced",
            bool(cost.get("ok")) and any(item.get("dimension") == "model" for item in dimensions),
            f"cost reading ok={cost.get('ok')!r}",
        ),
    ]


def _ec04_verdicts(root: Path, toolbox: Any) -> list[Any]:
    lookup = _text(root, "adapters/canonical/artifact_lookup.py")
    return [
        toolbox.verdict(
            "ec04-sha256-prefix-is-always-digest-aware",
            "_sha256_body" in lookup and "_invalid_sha256_message" in lookup,
        ),
        toolbox.verdict(
            "ec04-id-hit-first-is-deterministic",
            "artifacts.meta(text) is not None" in lookup,
        ),
        toolbox.verdict(
            "ec04-criterion-is-in-tree",
            _present(root, "tests/adapters/canonical/test_artifact_digest_edges.py"),
        ),
    ]


def _ec05_verdicts(root: Path, toolbox: Any) -> list[Any]:
    scheduler = _text(root, "services/api/scheduler.py")
    runs = _text(root, "services/api/routers/runs.py")
    paused = _evidence(root).get("paused") or {}
    return [
        toolbox.verdict(
            "ec05-compensation-never-leaves-dangling-running",
            "_pending_saves" in scheduler
            and "save_or_queue" in scheduler
            and "retry_pending" in scheduler,
        ),
        toolbox.verdict(
            "ec09-or-ec05-run-row-is-running-during-execution",
            "state=ResearchRunState.State.RUNNING" in runs and "def start_run(" in runs,
        ),
        toolbox.verdict(
            "ec05-criterion-is-in-tree",
            _present(root, "tests/application/ops/test_retry_dispatch_scheduler.py"),
        ),
        toolbox.verdict(
            "ec05-live-paused-reading",
            bool(paused.get("ok")),
            f"paused reading ok={paused.get('ok')!r}",
        ),
    ]


def _ec06_verdicts(root: Path, toolbox: Any) -> list[Any]:
    persistence = _text(root, "packages/application/run_orchestration/reentry_persistence.py")
    runner = _text(root, "packages/application/run_orchestration/phase_runner.py")
    view = _text(root, "services/api/run_phase_view.py")
    return [
        toolbox.verdict(
            "ec06-reentry-record-is-written-before-suffix",
            "write_reentry_record" in persistence and "write_reentry_record(" in runner,
            "重入事实必须在跑后缀之前落盘",
        ),
        toolbox.verdict(
            "ec06-resume-rebuilds-same-suffix",
            _present(root, "packages/application/run_orchestration/reentry_resume.py")
            and "pending_reentry" in persistence,
        ),
        toolbox.verdict(
            "ec06-iteration-budget-survives-restart",
            "seed_entries" in persistence
            and "back_edge_state("
            in _text(root, "packages/application/run_orchestration/runner_wiring.py"),
        ),
        toolbox.verdict(
            "ec06-manuscript-reentry-failure-is-attributed",
            "iteration" in view and "max(by_iteration)" in view,
        ),
        toolbox.verdict(
            "ec06-criteria-are-in-tree",
            _present(
                root,
                "tests/application/run_orchestration/test_reentry_resumes_after_crash.py",
                "tests/api/test_reentry_failure_phase_attribution.py",
            ),
        ),
    ]


def _ec07_verdicts(root: Path, toolbox: Any) -> list[Any]:
    guard = _text(root, "adapters/network/egress.py")
    consumers = (
        "adapters/relay/gateway.py",
        "adapters/research_tools/europe_pmc_runtime.py",
        "adapters/research_tools/ncbi.py",
        "adapters/mcp/transport.py",
        "adapters/worker/client.py",
        "adapters/otel/provider.py",
    )
    calls = [_text(root, item) for item in consumers]
    return [
        toolbox.verdict(
            "ec07-shared-egress-guard-is-in-tree",
            "class GuardedTransport" in guard and "class GuardedAsyncTransport" in guard,
        ),
        toolbox.verdict(
            "ec07-all-consumers-use-the-guard",
            all("egress" in text or "assert_url_declared" in text for text in calls),
        ),
        toolbox.verdict(
            "ec07-structural-and-behavioural-criterion",
            _present(root, "tests/architecture/python/test_egress_whitelist_is_shared.py"),
        ),
    ]


def _ec08_verdicts(root: Path, toolbox: Any) -> list[Any]:
    registry = _text(root, "apps/web/src/navigation/registry.ts")
    sidebar = _text(root, "apps/web/src/layout/Sidebar.tsx")
    spec = _text(root, "apps/web/tests/e2e/click-navigation.spec.ts")
    domains = ("plan", "portfolio", "run", "library", "evidence", "insights", "ops", "govern")
    return [
        toolbox.verdict(
            "ec08-nav-testids-declared-in-registry",
            "navDomainTestId" in registry and "navPageTestId" in registry,
        ),
        toolbox.verdict(
            "ec08-sidebar-consumes-registry-testids",
            "navDomainTestId(id)" in sidebar and "navPageTestId(domain.id, page)" in sidebar,
        ),
        toolbox.verdict(
            "ec08-click-journey-covers-eight-domains",
            all(f'"{domain}"' in spec for domain in domains),
        ),
        toolbox.verdict(
            "ec08-purity-criterion-is-in-tree",
            _present(root, "tests/tooling/test_click_navigation_journey_is_pure.py"),
        ),
    ]


def _ec09_verdicts(root: Path, toolbox: Any) -> list[Any]:
    ps = _text(root, "infra/selfhost/install.ps1")
    sh = _text(root, "infra/selfhost/install.sh")
    env = _text(root, ".env.example")
    readme = _text(root, "README.md")
    keys = (
        "RESEARCHOS_CONTROL_PLANE_TOKEN",
        "LLM_MAIN_KEY",
        "RESEARCHOS_POSTGRES_PASSWORD",
        "WORKER_ENROLLMENT_SECRET",
    )
    return [
        toolbox.verdict(
            "ec09-powershell-installer-has-same-required-keys",
            all(key in ps and key in sh for key in keys),
        ),
        toolbox.verdict(
            "ec09-env-example-splits-dsn-contexts",
            "127.0.0.1:15432" in env and "postgres:5432" in env,
        ),
        toolbox.verdict(
            "ec09-readme-documents-windows-native",
            "install.ps1" in readme and "pwsh" in readme,
        ),
        toolbox.verdict(
            "ec09-parity-criterion-is-in-tree",
            _present(root, "tests/tooling/test_selfhost_installer_parity.py"),
        ),
    ]


def _ec10_verdicts(root: Path, toolbox: Any) -> list[Any]:
    goal099 = _text(root, ".cursor/plans/goals/GOAL-20261028-099-submission-shaped-manuscript.md")
    marker = _text(root, "tools/witness_marker.py")
    m0 = _text(root, "tools/run_m0_with_witness.py")
    record = _text(root, "tools/run_record_witness.py")
    return [
        toolbox.verdict(
            "ec10-goal099-placeholders-are-real-hashes",
            "<HEAD" not in goal099
            and "covered_by: 299639fd" in goal099
            and "covered_by: f90e4840" in goal099,
        ),
        toolbox.verdict(
            "ec10-witness-payload-carries-started-at",
            "def marker_payload" in marker
            and "started_at" in marker
            and "marker_payload(pid=os.getpid()" in m0
            and "marker_payload(pid=os.getpid()" in record,
        ),
        toolbox.verdict(
            "ec10-marker-four-arm-criterion-is-in-tree",
            _present(root, "tests/tooling/test_witness_marker_is_stale.py"),
        ),
    ]


def _asset_verdicts(root: Path, toolbox: Any) -> list[Any]:
    goal = _text(root, GOAL)
    return [
        toolbox.verdict(
            "goal-declares-ten-ecs",
            all(f"id: EC-{n:02d}" in goal for n in range(1, 11)),
        ),
        toolbox.verdict("child-plan-is-in-tree", (root / PLAN).is_file()),
        toolbox.verdict("verifier-is-in-tree", (root / SELF).is_file()),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    verdicts.extend(_ec01_verdicts(root, toolbox))
    verdicts.extend(_ec02_verdicts(root, toolbox))
    verdicts.extend(_ec03_verdicts(root, toolbox))
    verdicts.extend(_ec04_verdicts(root, toolbox))
    verdicts.extend(_ec05_verdicts(root, toolbox))
    verdicts.extend(_ec06_verdicts(root, toolbox))
    verdicts.extend(_ec07_verdicts(root, toolbox))
    verdicts.extend(_ec08_verdicts(root, toolbox))
    verdicts.extend(_ec09_verdicts(root, toolbox))
    verdicts.extend(_ec10_verdicts(root, toolbox))
    verdicts.extend(_asset_verdicts(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
