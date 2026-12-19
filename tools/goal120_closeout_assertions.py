"""GOAL-20261201-120 收口断言集：九条 EC 的**机械核对**（不重跑 live、不出网、不起容器）。

判据只读**树内事实**：源码符号、目录声明、协议/契约文本、测试文件里的反证标记、以及
`.cursor/plans/goals/evidence/` 下的 live 取证 JSON（它们由真实 run 产出，本轮只读）。
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

GOAL = ".cursor/plans/goals/GOAL-20261201-120-live-experiments.md"

EC01_TESTS = "tests/application/test_session_write_tool.py"
EC02_TESTS = "tests/application/test_session_exec_tool.py"
EC03_TESTS = "tests/application/preflight/test_preflight_session_tool_bindings.py"
EC04_TESTS = "tests/application/test_experiment_script_is_authored_by_the_plan.py"
EC04_FREEZE = "tests/application/preflight/test_authored_experiment_acceptance.py"
EC06_TESTS = "tests/adapters/canonical/test_artifact_read_accepts_a_digest.py"
EC07_TESTS = "tests/tooling/test_collector_resumes.py"
EC02_EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261201-120-code-exec-live.json"
EC04_EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261201-120-authored-live.json"


def _has(text: str, *needles: str) -> bool:
    return all(needle in text for needle in needles)


def _json(toolbox: Any, root: Path, relative: str) -> dict[str, Any]:
    path = toolbox.tree(root, relative)
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _function_names(text: str) -> set[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _ec01(toolbox: Any, root: Path) -> list[Any]:
    port = toolbox.text(root, "packages/application/ports/workspace_backend.py")
    file_backend = toolbox.text(root, "adapters/workspace/file_backend.py")
    fake = toolbox.text(root, "adapters/fakes/workspace_backend.py")
    bindings = toolbox.text(root, "services/api/session_tool_support.py")
    table = toolbox.text(root, "packages/application/experiments/constraint_table.py")
    session_ctx = toolbox.text(root, "packages/application/run_orchestration/task_executor.py")
    tests = toolbox.text(root, EC01_TESTS)
    return [
        toolbox.verdict("ec01-port-has-write", "def write_file" in port),
        toolbox.verdict("ec01-file-backend-has-write", "def write_file" in file_backend),
        toolbox.verdict("ec01-fake-backend-has-write", "def write_file" in fake),
        toolbox.verdict(
            "ec01-symlink-component-refused",
            "symlink component" in file_backend or "symlink component" in fake,
        ),
        toolbox.verdict("ec01-lease-constraints", "def lease_violations" in table),
        toolbox.verdict("ec01-spec-carries-lease", "workspace_lease" in session_ctx),
        toolbox.verdict(
            "ec01-write-tool-is-bound",
            '"workspace.write.code"' in bindings and '"authoring_write"' in bindings,
        ),
        toolbox.verdict(
            "ec01-refusal-arms-present",
            _has(tests, "../", "/etc", "symlink", "write limit", "lease"),
        ),
    ]


def _ec02(toolbox: Any, root: Path) -> list[Any]:
    domain = toolbox.text(root, "packages/domain/workspace.py")
    docker = toolbox.text(root, "adapters/execution/docker_backend.py")
    provider = toolbox.text(root, "adapters/execution/code_exec_provider.py")
    bindings = toolbox.text(root, "services/api/session_tool_support.py")
    evidence = _json(toolbox, root, EC02_EVIDENCE)
    outputs = evidence.get("tool_outputs") or {}
    stdout_text = "".join(
        str(value) for key, value in outputs.items() if str(key).endswith(":stdout")
    )
    return [
        toolbox.verdict(
            "ec02-spec-carries-argv", "argv" in domain and "command and argv" in domain
        ),
        toolbox.verdict(
            "ec02-docker-starts-argv-without-shell",
            _has(docker, "spec.argv", '"/bin/sh"'),
        ),
        toolbox.verdict(
            "ec02-provider-refuses-string-entries",
            _has(provider, "only accepts an argv array", "shell"),
        ),
        toolbox.verdict(
            "ec02-exec-tool-is-bound",
            '"code.execute"' in bindings and '"code_exec"' in bindings,
        ),
        toolbox.verdict(
            "ec02-live-run-called-the-tool",
            evidence.get("state") == "SUCCEEDED" and bool(evidence.get("tool_output_marker_hits")),
        ),
        toolbox.verdict("ec02-live-stdout-is-an-artifact", "CODE-EXEC-OK" in stdout_text),
        toolbox.verdict(
            "ec02-live-summary-hides-payload",
            "CODE-EXEC-OK"
            not in "".join(
                str(value) for key, value in outputs.items() if str(key).startswith("tool-result:")
            ),
        ),
    ]


def _ec03(toolbox: Any, root: Path) -> list[Any]:
    checks = toolbox.text(root, "packages/application/preflight/checks.py")
    preflight = toolbox.text(root, "packages/application/preflight/preflight.py")
    ports = toolbox.text(root, "packages/application/ports/resource_catalog.py")
    run_exec = toolbox.text(root, "services/api/run_execution.py")
    team = toolbox.text(root, "services/api/team_support.py")
    tests = toolbox.text(root, EC03_TESTS)
    return [
        toolbox.verdict("ec03-check-defined", "def check_session_tool_coverage" in checks),
        toolbox.verdict(
            "ec03-check-called", "check_session_tool_coverage(plan, context)" in preflight
        ),
        toolbox.verdict("ec03-context-carries-the-face", "implemented_session_tools" in ports),
        toolbox.verdict(
            "ec03-both-production-paths-fill-it",
            "implemented_session_tools_for_runtime" in run_exec
            and "implemented_session_tools_for_runtime" in team,
        ),
        toolbox.verdict(
            "ec03-reverse-arms-present",
            _has(
                tests,
                "test_a_missing_binding_is_named_by_capability",
                "test_a_binding_to_an_unimplemented_name_is_named",
                "test_a_fully_bound_session_face_passes",
            ),
        ),
    ]


def _ec04(toolbox: Any, root: Path) -> list[Any]:
    design = toolbox.text(root, "packages/application/experiments/design_script.py")
    domain = toolbox.text(root, "packages/domain/tasks.py")
    contracts = toolbox.text(root, "examples/contracts/task_contracts.yaml")
    preflight = toolbox.text(root, "packages/application/preflight/preflight.py")
    dto = toolbox.text(root, "services/api/dto/runs.py")
    runner = toolbox.text(root, "services/api/run_execution.py")
    evidence = _json(toolbox, root, EC04_EVIDENCE)
    experiments = (evidence.get("experiments") or {}).get("experiments") or []
    metrics = (experiments[0].get("metrics") if experiments else None) or {}
    artifact_ids = (experiments[0].get("artifact_ids") if experiments else None) or []
    return [
        toolbox.verdict(
            "ec04-authored-parser-bounded",
            _has(design, "declared_authored_script", "MAX_AUTHORED_SCRIPT_BYTES"),
        ),
        toolbox.verdict("ec04-domain-flag", "authored: bool = False" in domain),
        toolbox.verdict(
            "ec04-contract-declares-authored",
            _has(contracts, "authored_experiment_execution", "authored: true"),
        ),
        toolbox.verdict("ec04-freeze-gate", "_require_authored_acceptance" in preflight),
        toolbox.verdict(
            "ec04-run-acceptance-field",
            "accept_authored_experiments" in dto and "accept_authored_experiments" in runner,
        ),
        toolbox.verdict("ec04-live-run-succeeded", evidence.get("state") == "SUCCEEDED"),
        toolbox.verdict(
            "ec04-live-code-digest-matches-the-script",
            evidence.get("experiment_code_digest_matches_script") is True
            and int(evidence.get("authored_script_bytes") or 0) > 0,
        ),
        toolbox.verdict("ec04-live-metrics-returned", bool(metrics)),
        toolbox.verdict(
            "ec04-live-metrics-artifact-exists",
            any(str(item).endswith(":metrics") for item in artifact_ids),
        ),
    ]


def _ec05(toolbox: Any, root: Path) -> list[Any]:
    pricing = toolbox.text(root, "packages/application/cost/pricing.py")
    projection = toolbox.text(root, "packages/application/cost/projection.py")
    usage = toolbox.text(root, "adapters/openhands/usage_mapping.py")
    snapshot = toolbox.text(root, "adapters/sqlite/pricing_snapshot_store.py")
    schema = toolbox.text(root, "schemas/pricing-table.schema.json")
    yaml = toolbox.text(root, "examples/config/pricing.yaml")
    evidence = _json(toolbox, root, EC04_EVIDENCE)
    cost = evidence.get("cost") or {}
    total = cost.get("total") or {}
    return [
        toolbox.verdict("ec05-price-entry-scales", "unit_scale" in pricing),
        toolbox.verdict("ec05-schema-accepts-scale", "unit_scale" in schema),
        toolbox.verdict("ec05-projection-scales", "_scaled_minor" in projection),
        toolbox.verdict("ec05-no-double-count", "_without_double_counted_money" in projection),
        toolbox.verdict(
            "ec05-usage-splits-input-output",
            _has(usage, "input-tokens", "output-tokens"),
        ),
        toolbox.verdict("ec05-snapshot-keeps-scale", '"unit_scale"' in snapshot),
        toolbox.verdict(
            "ec05-shipped-table-is-priced",
            _has(yaml, "tier-20261201-v1", "unit_price_minor: 15", "unit_price_minor: 60"),
        ),
        toolbox.verdict(
            "ec05-unpriced-stays-unavailable",
            "MONETARY_UNAVAILABLE" in toolbox.text(root, "packages/application/cost/projection.py"),
        ),
        toolbox.verdict(
            "ec05-live-cost-is-readable",
            cost.get("pricing_version") == "tier-20261201-v1"
            and total.get("minor_units") is not None
            and str(total.get("status")) != "USAGE_UNKNOWN",
        ),
    ]


def _ec06(toolbox: Any, root: Path) -> list[Any]:
    lookup = toolbox.text(root, "adapters/canonical/artifact_lookup.py")
    provider = toolbox.text(root, "adapters/canonical/read_provider.py")
    tests = toolbox.text(root, EC06_TESTS)
    return [
        toolbox.verdict(
            "ec06-digest-alias-resolver",
            _has(lookup, "def resolve_artifact_reference", "matches"),
        ),
        toolbox.verdict("ec06-read-uses-it", "resolve_artifact_reference" in provider),
        toolbox.verdict(
            "ec06-three-states",
            _has(tests, "sha256", "matches 2", "artifact id"),
        ),
    ]


def _ec07(toolbox: Any, root: Path) -> list[Any]:
    main_tool = toolbox.text(root, "tools/goal120_live_experiments.py")
    config = toolbox.text(root, "tools/goal120_live_config.py")
    support = toolbox.text(root, "tools/goal120_run_support.py")
    gates = toolbox.text(root, "tests/tooling/test_tooling_scripts_meet_product_gates.py")
    return [
        toolbox.verdict("ec07-resume-flag", '"--resume"' in main_tool),
        toolbox.verdict(
            "ec07-atomic-write", "def atomic_write" in config and ".replace(" in config
        ),
        toolbox.verdict("ec07-completed-rows", "def is_completed" in config),
        toolbox.verdict("ec07-create-error", "create_error" in support),
        toolbox.verdict(
            "ec07-resume-pressed",
            _has(toolbox.text(root, EC07_TESTS), "range(3, 16)", "create_error"),
        ),
        toolbox.verdict(
            "ec07-tools-registered",
            _has(
                gates,
                "tools/goal120_live_experiments.py",
                "tools/goal120_live_config.py",
                "tools/goal120_run_support.py",
            ),
        ),
    ]


def _ec08(toolbox: Any, root: Path) -> list[Any]:
    readme = toolbox.text(root, ".cursor/plans/goals/README.md")
    protocol = toolbox.text(root, "docs/architecture/LOCAL_GATE_PROTOCOL.md")
    goal = toolbox.text(root, GOAL)
    ledger_rows = [
        line
        for line in goal.splitlines()
        if line.startswith("| ") and ("未推送" in line or "http" in line or "同上" in line)
    ]
    return [
        toolbox.verdict(
            "ec08-readme-order",
            _has(readme, "翻 GOAL 终态", "远端 tip"),
        ),
        toolbox.verdict(
            "ec08-protocol-order",
            _has(protocol, "收口顺序", "远端 tip"),
        ),
        toolbox.verdict(
            "ec08-ledger-not-pending",
            bool(ledger_rows)
            and "待回填" not in goal
            and "PENDING" not in goal.split("## CI 台账")[-1],
        ),
    ]


def _ec09(toolbox: Any, root: Path) -> list[Any]:
    protocol = toolbox.text(root, "examples/protocols/direction_to_manuscript_v1.yaml")
    tests = toolbox.text(root, "tests/contracts/test_direction_to_manuscript_protocol.py")
    ab_files = sorted(
        path.name
        for path in toolbox.tree(root, ".cursor/plans/goals/evidence").glob(
            "GOAL-20261130-119-ab-iter*.json"
        )
    )
    return [
        toolbox.verdict("ec09-default-is-three", "max_iterations: 3" in protocol),
        # GOAL-20261215-127 EC-02：旗舰 `review` 新增 `review_rejected → plan` 回边且
        # `worst_case_phases` 公式改为按相求和（`len(phases) * (1 + Σmax_iterations)`）
        # ⇒ 最坏相数 48 → 60。断言的是「测试声明了与当前协议一致的最坏相数」。
        # GOAL-20261217-129 EC-01/EC-04：公式再收紧为 goto 感知上界、旗舰加实验修复
        # 回边 ⇒ 39 → 48。
        # GOAL-20261218-130 EC-03（W-15）：封顶值改为精确记忆化 DP ⇒ 32（闭式 48 旁证）。
        toolbox.verdict("ec09-worst-case-matches", "worst_case_phases == 32" in tests),
        toolbox.verdict("ec09-ab-evidence-present", len(ab_files) >= 2, ",".join(ab_files)),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    verdicts: list[Any] = []
    for builder in (_ec01, _ec02, _ec03, _ec04, _ec05, _ec06, _ec07, _ec08, _ec09):
        verdicts.extend(builder(toolbox, root))
    return verdicts


__all__ = ["assertion_verdicts"]
