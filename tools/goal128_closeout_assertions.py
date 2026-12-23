#!/usr/bin/env python3
"""GOAL-20261217-128 的本轮断言集（形态与读数面；不重跑 live、不出网）。

与 GOAL-023…127 的断言集同形：公共面由 `tools/closeout_recheck_assertions.py` 的
`standard_verdicts` 承担；本文件**只写本 GOAL 特有的断言**（八条 EC 各一组）。

**判据纪律**：一律判**关系**（源码里的真实调用 / 声明 / 结构），不判文笔；判词名不含
绝对路径；不读两树写出的判词做一致性断言（输入即输出）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

GOAL = ".cursor/plans/goals/GOAL-20261217-128-model-pool-and-concurrency-hardening.md"
PLAN = ".cursor/plans/tasks/PLAN-20261217-133-model-pool-and-concurrency-hardening.md"
RECHECK = ".cursor/plans/rechecks/RECHECK-20261217-128-model-pool-and-concurrency-hardening.md"
EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261217-128-live-readings.json"
SELF = "tools/verify_goal128_closeout.py"
ASSERTIONS = "tools/goal128_closeout_assertions.py"

_COMMANDCODE_FIVE = frozenset({
    "commandcode-plan/recursive/flint-v1.1:free",
    "commandcode-plan/reflection/beam-contributor:free",
    "commandcode-plan/stealth/glyph-cluster:free",
    "commandcode-plan/stealth/crux-alpha:free",
    "commandcode-plan/subquadratic/subq-savant-1.4:free",
})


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


def _points(root: Path, toolbox: Any, group: str, points: tuple[tuple[str, str], ...]) -> list[Any]:
    """`(文件, 必须出现的锚点)` 逐条判——锚点是关系，不是文案。"""
    return [
        toolbox.verdict(
            f"{group}-{index:02d}",
            needle in _text(root, relative),
            f"{relative} 缺 {needle!r}",
        )
        for index, (relative, needle) in enumerate(points, start=1)
    ]


def _ec01_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-01：零价集合实查刷新 + 退役点名 + allow_models 对齐 + AUTHORIZED_PAID_MODELS 不动。"""
    judge = _text(root, "tests/loaders/test_free_model_only_policy.py")
    endpoints = _text(root, "examples/config/llm_endpoints.yaml")
    catalog = _text(root, "tests/fixtures/free_models_catalog.json")
    return [
        toolbox.verdict(
            "ec01-refresh-tool-in-tree",
            (root / "tools" / "refresh_free_model_catalog.py").is_file(),
            "tools/refresh_free_model_catalog.py 不在树",
        ),
        toolbox.verdict(
            "ec01-fixture-refreshed-to-read-at-2026-12-17",
            '"read_at": "2026-12-17"' in catalog,
            "夹具未按 2026-12-17 实查重写",
        ),
        toolbox.verdict(
            "ec01-muse-ember-retired-and-absent-from-allow-models",
            "muse-ember-1.1-free" in judge
            and "muse-ember-1.1-free"
            not in endpoints.split("allow_models:", 1)[-1].split("circuit_breaker:", 1)[0],
            "muse-ember-1.1-free 必须在判据退役表点名且不在 allow_models",
        ),
        toolbox.verdict(
            "ec01-authorized-paid-models-unchanged",
            '"deepseek-v4.1-flash",' in judge and '"muse-ember-1.1",' in judge,
            "AUTHORIZED_PAID_MODELS 仍是两个授权计价模型（2026-12-23 替代下架的 muse-spark）",
        ),
        toolbox.verdict(
            "ec01-criterion-is-in-tree",
            _present(root, "tests/loaders/test_free_model_only_policy.py"),
        ),
    ]


def _dict(value: object) -> dict[str, Any]:
    """把证据里的子对象收成 dict（非 dict ⇒ 空字典；避免 mypy union-attr）。"""
    return value if isinstance(value, dict) else {}


def _commandcode_profiles_are_the_fallback_pool_only(root: Path) -> bool:
    """`commandcode` 只出现在非评审回退池（GOAL-129 EC-06；GOAL-131 EC-01 加工具类池）。

    GOAL-131 EC-01（2026-12-20 probe 实测通过工具调用）把通过实测的 commandcode 模型
    加入工具类 profile `research_fast_tools`；断言强度不变：其余任何 profile（尤其评审）
    引用 commandcode 仍不通过。
    """
    raw = _text(root, "examples/config/model_profiles.yaml")
    try:
        profiles = yaml.safe_load(raw) or {} if raw else {}
    except yaml.YAMLError:
        return False
    block = profiles.get("model_profiles") or {}
    if "commandcode_free" not in block:
        return False
    return all(
        "commandcode" not in json.dumps(profile, ensure_ascii=False)
        for profile_id, profile in block.items()
        if profile_id not in ("commandcode_free", "research_fast", "research_fast_tools")
    )


def _ec02_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-02：commandcode 端点 + 五元 :free 闭集 + 凭据只走 credential_ref + 默认拒 localhost。"""
    models = _text(root, "examples/config/models.yaml")
    return [
        *_points(
            root,
            toolbox,
            "ec02",
            (
                ("examples/config/llm_endpoints.yaml", "  commandcode:"),
                ("examples/config/llm_endpoints.yaml", "credential_ref: COMMANDCODE_API_KEY"),
                ("examples/config/llm_endpoints.yaml", "base_url: http://127.0.0.1:3425/v1"),
                ("tests/loaders/test_free_model_only_policy.py", "COMMANDCODE_MODELS"),
                (
                    "tests/loaders/test_free_model_only_policy.py",
                    "test_the_default_url_policy_still_denies_localhost",
                ),
            ),
        ),
        toolbox.verdict(
            "ec02-five-free-models-declared-verbatim",
            all(name in models for name in _COMMANDCODE_FIVE)
            and models.count("endpoint: commandcode") == 5,
            "models.yaml 必须恰有五个绑定 commandcode 的 :free 模型定义",
        ),
        toolbox.verdict(
            "ec02-no-agent-binds-commandcode",
            # GOAL-20261217-129 EC-06：commandcode 只允许进**非评审回退池**
            # （`model_profiles.yaml` 的 `commandcode_free` 与 `research_fast.fallback`）；
            # agents.yaml 仍不得引用，其余 profile 也不得引用（评审 profile 尤其）。
            "commandcode" not in _text(root, "examples/config/agents.yaml")
            and _commandcode_profiles_are_the_fallback_pool_only(root),
            "commandcode 不得绑 agent / 评审 model_profile",
        ),
        toolbox.verdict(
            "ec02-criterion-is-in-tree",
            _present(root, "tests/loaders/test_free_model_only_policy.py"),
        ),
    ]


def _ec03_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-03：成本夹具真实加载 pricing.yaml + live assemble() 读数 tier-20261201-v1 + ESTIMATED。"""
    fixtures = _text(root, "tests/api/run_fixtures.py")
    operations = _text(root, "tests/api/test_operations_api.py")
    cost = _dict(_evidence(root).get("cost"))
    return [
        toolbox.verdict(
            "ec03-fixture-loads-real-pricing",
            'load_pricing_table("examples/config/pricing.yaml")' in fixtures
            and "pricing = unpriced_table()" not in fixtures,
            "tests/api/run_fixtures.py 必须真实加载 pricing.yaml（不写死 unpriced_table）",
        ),
        toolbox.verdict(
            "ec03-unpriced-case-injects-explicitly",
            "unpriced_table()" in operations
            and "deps.runs._deps, pricing=unpriced_table()" in operations,
            "unpriced 用例必须显式注入 unpriced_table()",
        ),
        toolbox.verdict(
            "ec03-live-assemble-cost-reading",
            cost.get("pricing_version") == "tier-20261201-v1"
            and cost.get("pricing_frozen") is True
            and cost.get("pricing_degraded_reason") is None
            and cost.get("model_dimension_status") == "ESTIMATED",
            f"证据里的 assemble() 成本读数不符：{cost.get('pricing_version')!r}/"
            f"{cost.get('model_dimension_status')!r}",
        ),
        toolbox.verdict(
            "ec03-criterion-is-in-tree",
            _present(root, "tests/api/test_operations_api.py"),
        ),
    ]


def _ec04_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-04：gate_lock.py 跨进程文件锁 + 两见证入口取锁 + 四臂判据。"""
    m0 = _text(root, "tools/run_m0_with_witness.py")
    record = _text(root, "tools/run_record_witness.py")
    gate = _text(root, "tools/gate_lock.py")
    return [
        toolbox.verdict(
            "ec04-gate-lock-in-tree",
            "def acquire(" in gate and "class GateLockBusy" in gate,
            "tools/gate_lock.py 必须定义 acquire 与 GateLockBusy",
        ),
        toolbox.verdict(
            "ec04-m0-entry-takes-lock",
            'acquire_gate_lock("gate")' in m0 and "GateLockBusy" in m0,
            "run_m0_with_witness.py 必须在非只读入口取 gate 锁",
        ),
        toolbox.verdict(
            "ec04-record-entry-takes-lock",
            'acquire_gate_lock("gate")' in record and "GateLockBusy" in record,
            "run_record_witness.py 必须在非只读入口取 gate 锁",
        ),
        toolbox.verdict(
            "ec04-four-arm-criterion-in-tree",
            _present(root, "tests/tooling/test_gate_lock.py"),
        ),
    ]


def _ec05_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-05：DeclaredFallbackStrategy 按声明顺序逐候选尝试 + 每候选一条审计 + 全败点名。

    `session_switched` 仍 False 的判据由 `goal127` 的 `ec11-no-mid-session-switch`
    与 `tests/adapters/openhands/test_llm_fallback.py` 承担（未改）。
    """
    fallback = _text(root, "adapters/openhands/llm_fallback.py")
    return [
        toolbox.verdict(
            "ec05-candidate-loop-in-declared-order",
            "for endpoint, target in self._candidates:" in fallback,
            "try_fallback 必须按声明顺序遍历候选",
        ),
        toolbox.verdict(
            "ec05-each-attempt-audits",
            "def _record_failure(" in fallback and "self._audits.append(" in fallback,
            "每个被尝试的候选必须留一条 FallbackAuditRecord",
        ),
        toolbox.verdict(
            "ec05-all-failed-names-every-candidate",
            "def _all_failed(" in fallback
            and "all declared fallback candidates failed" in fallback,
            "全部失败必须点名每一个候选的失败摘要",
        ),
        toolbox.verdict(
            "ec05-session-switch-stays-false",
            "strategy._allow_session_switch = False" in fallback,
            "allow_session_switch 仍恒 False",
        ),
        toolbox.verdict(
            "ec05-criterion-is-in-tree",
            _present(root, "tests/adapters/openhands/test_llm_fallback.py"),
        ),
    ]


def _ec06_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-06：复用 domain/circuit_breaker.py，每 run 每 provider 熔断 + 零请求 + 成功重置。"""
    circuit = _text(root, "packages/application/run_orchestration/retrieval_circuit.py")
    execution = _text(root, "packages/application/run_orchestration/phase_call_execution.py")
    wiring = _text(root, "services/api/retrieval_wiring.py")
    return [
        toolbox.verdict(
            "ec06-reuses-domain-circuit-breaker",
            "from packages.domain.circuit_breaker import" in circuit
            and "apply_failure(" in circuit
            and "apply_success(" in circuit,
            "retrieval_circuit 必须复用 domain 熔断状态机",
        ),
        toolbox.verdict(
            "ec06-per-run-per-provider-key",
            "_states: dict[tuple[str, str], CircuitBreakerState]" in circuit,
            "熔断状态必须按 (run_id, provider_id) 分键",
        ),
        toolbox.verdict(
            "ec06-open-circuit-zero-requests-annotation",
            "RETRIEVAL_OPEN_CIRCUIT" in execution and "def _open_circuit_skip(" in execution,
            "OPEN 必须零请求跳过并记 RETRIEVAL_OPEN_CIRCUIT",
        ),
        toolbox.verdict(
            "ec06-threshold-declared-on-product-calls",
            "RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD = 2" in wiring
            and "circuit_failure_threshold=RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD" in wiring,
            "出厂检索调用必须声明熔断阈值",
        ),
        toolbox.verdict(
            "ec06-criterion-is-in-tree",
            _present(root, "tests/application/run_orchestration/test_retrieval_circuit.py"),
        ),
    ]


def _ec07_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-07：RunQueueDispatcher 支持 workers>=2 并行认领/派发 + 原子性不变 + 旧语义不变。"""
    queue = _text(root, "services/api/run_queue.py")
    return [
        toolbox.verdict(
            "ec07-workers-knob-with-default-at-least-two",
            "DEFAULT_RUN_QUEUE_WORKERS = 2" in queue
            and "workers: int = DEFAULT_RUN_QUEUE_WORKERS" in queue,
            "RunQueueDispatcher 必须支持 workers（缺省 2）",
        ),
        toolbox.verdict(
            # GOAL-20261217-129 EC-05：认领仍在守护线程，执行改到**有界执行池**；
            # 「并行」不再是临时线程池跑认领，而是执行池槽位（缺省 >= 2、可配）。
            "ec07-parallel-claims-via-thread-pool",
            "DEFAULT_EXECUTION_SLOTS = 2" in queue
            and "ThreadPoolExecutor(" in queue
            and "execution_slots: int = DEFAULT_EXECUTION_SLOTS" in queue,
            "执行并发必须有界且可配（执行池）",
        ),
        toolbox.verdict(
            # GOAL-129 EC-05：workers=1 的旧语义由「一轮至多认领一条」保证：
            # 认领上限是 min(workers, 空闲槽位)，不再有同步单线程分支。
            "ec07-workers-one-keeps-single-claim-path",
            "range(min(self._workers, free))" in queue,
            "workers=1 必须仍是一轮至多认领一条",
        ),
        toolbox.verdict(
            "ec07-criterion-is-in-tree",
            _present(root, "tests/api/test_async_run_queue_parallel_workers.py"),
        ),
    ]


def _ladder_rows(root: Path) -> dict[str, str]:
    """宪章「科研能力阶梯」表里四域的 `依据 GOAL` 格（**只取该小节**，别处的同名表不算）。"""
    charter = _text(root, ".cursor/plans/goals/MAINLINE.md")
    start = charter.find("## 科研能力阶梯")
    if start == -1:
        return {}
    end = charter.find("\n## ", start + 1)
    section = charter[start:] if end == -1 else charter[start:end]
    rows: dict[str, str] = {}
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [
            cell.replace("**", "").replace("`", "").strip() for cell in line.strip("|").split("|")
        ]
        if len(cells) >= 4 and cells[0] in {"检索", "实验", "复检", "迭代"}:
            rows[cells[0]] = cells[2]
    return rows


def _residual_numbers(goal: str) -> list[int]:
    start = goal.find("### 残余")
    end = goal.find("### 未覆盖范围")
    if start == -1 or end == -1:
        return []
    return [int(match) for match in __import__("re").findall(r"(?m)^- `W-(\d+)`", goal[start:end])]


def _ec08_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """EC-08：证据 JSON 齐全 + MAINLINE 阶梯/进展 + 残余连续 + 收口资产在位。"""
    summary = _dict(_evidence(root).get("summary"))
    readings_ok = bool(summary) and all(
        value is True for key, value in summary.items() if key != "schema"
    )
    ladder = _ladder_rows(root)
    goal = _text(root, GOAL)
    residuals = _residual_numbers(goal)
    return [
        toolbox.verdict(
            "ec08-evidence-readings-are-complete",
            readings_ok,
            f"证据 JSON 的读数必须齐全：{summary}",
        ),
        toolbox.verdict(
            "ec08-ladder-records-this-goal",
            "GOAL-20261217-128" in ladder.get("检索", "")
            or "GOAL-20261217-128" in ladder.get("迭代", ""),
            "阶梯至少一个域的依据格必须引用本 GOAL",
        ),
        toolbox.verdict(
            "ec08-residual-numbers-are-continuous",
            len(residuals) >= 11 and residuals == list(range(1, len(residuals) + 1)),
            f"残余必须从 W-1 起连续（读到 {residuals}）",
        ),
        toolbox.verdict(
            "ec08-closeout-assets-in-tree",
            _present(
                root,
                EVIDENCE,
                SELF,
                ASSERTIONS,
                "tests/tooling/test_gate_lock.py",
                "tests/application/run_orchestration/test_retrieval_circuit.py",
                "tests/api/test_async_run_queue_parallel_workers.py",
            ),
        ),
    ]


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """本轮全部特有断言（八条 EC 逐组）。"""
    verdicts: list[Any] = []
    for group in (
        _ec01_verdicts,
        _ec02_verdicts,
        _ec03_verdicts,
        _ec04_verdicts,
        _ec05_verdicts,
        _ec06_verdicts,
        _ec07_verdicts,
        _ec08_verdicts,
    ):
        verdicts.extend(group(root, toolbox))
    return verdicts


__all__ = ["assertion_verdicts"]
