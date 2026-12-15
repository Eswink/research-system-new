"""GOAL-20261215-127 EC-04：`RoundLoop` 的**产品组合根接线**（W-7）。

**它补哪一格**：`OrchestrationDependencies.round_loops` 缺省 `()`，两个组合根（SQLite /
PG）都不注入 ⇒ 多轮循环只在测试里存在（`W-7`）。本文件钉五件事：

1. **配置面声明**：`examples/config/round_loops.yaml` 被加载成 `RoundLoop`（带 `protocol_id`）；
2. **按协议过滤**：`loops_for_protocol` 只挑出本协议的循环（别的协议 ⇒ 空元组）；
3. **两组合根同链**：SQLite 组合根（`assemble()`）真的把配置声明注入
   `OrchestrationDependencies.round_loops`；PG 组合根源码同链调用
   `configured_round_loops()`；
4. **注入后跑 2 轮 + 停止可区分**：`runner_wiring._loops_for` 把本协议的循环交到
   `round_loop_fields`；`round_loop_fields` 产出 `round_driver`（`execute_rounds` 驱动
   既有单遍执行，`run.completed` 带 `rounds` 键，既有 e2e `test_multi_round_research_loop`
   覆盖了 `stopped_by` 两臂）；
5. **反证**：不注入 ⇒ 空元组、`round_loop_fields` 返回空 dict（单遍逐字不变）；与
   `on_result` 同相冲突仍在编译期被拒（`BACK_EDGE_ROUND_LOOP_CONFLICT`）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from adapters.contracts.protocol_loaders import load_protocol
from packages.application.protocol_compile import compile_protocol
from packages.application.run_orchestration.round_loop import RoundLoop
from packages.application.run_orchestration.round_loop_runner import (
    round_loop_fields,
    validate_loops,
)
from packages.application.run_orchestration.runner_wiring import _loops_for
from packages.domain.core import Version
from packages.domain.protocols import (
    BackEdgeWhen,
    CompileFindingCode,
    FindingSeverity,
    PhaseBackEdge,
    PhaseStrategy,
    ProtocolDefinition,
    ProtocolPhase,
)
from services.api.catalog import load_catalog_snapshot, load_project_settings
from services.api.composition import assemble
from services.api.round_loop_wiring import (
    ROUND_LOOPS_PATH,
    configured_round_loops,
    loops_for_protocol,
)
from services.api.settings import ApiSettings

_ROOT = Path(__file__).resolve().parents[3]


class TestTheConfigDeclaration:
    def test_the_config_file_declares_a_round_loop_with_protocol_id(self) -> None:
        assert (_ROOT / ROUND_LOOPS_PATH).is_file()
        loops = configured_round_loops()
        assert len(loops) == 1, loops
        loop = loops[0]
        assert isinstance(loop, RoundLoop)
        assert loop.protocol_id == "two_round_research_loop_v1_0_0"
        assert loop.phases == ("round1", "round2")
        assert loop.max_rounds == 2
        assert loop.ids_path == "content.ids"

    def test_a_missing_config_file_yields_no_loops(self, tmp_path: Path) -> None:
        assert configured_round_loops(str(tmp_path / "missing.yaml")) == ()

    def test_only_the_matching_protocol_gets_the_loop(self) -> None:
        loops = configured_round_loops()
        assert loops_for_protocol(loops, "two_round_research_loop_v1_0_0") == loops
        assert loops_for_protocol(loops, "direction_to_manuscript_v1_0_0") == ()
        generic = RoundLoop(phases=("a",), max_rounds=2)
        assert loops_for_protocol((generic,), "anything") == (generic,)

    def test_the_configured_loop_covers_the_target_protocol_phases(self) -> None:
        """`validate_loops` 要求覆盖协议的每一项相（配置声明本身要过这一关）。"""
        protocol = load_protocol("examples/protocols/two_round_research_loop_v1.yaml")
        phase_ids = [phase.id for phase in protocol.phases]
        loops = loops_for_protocol(configured_round_loops(), protocol.id)
        validate_loops(loops, phase_ids)  # 不抛即可（覆盖全部相）


class TestTheProductRootsInjectTheLoop:
    def test_the_sqlite_root_injects_the_configured_round_loops(self, tmp_path: Path) -> None:
        deps = assemble(ApiSettings(db_path=str(tmp_path / "control.db")))
        try:
            runs = deps.runs
            assert runs is not None
            assert runs._deps.round_loops == configured_round_loops()
            assert runs._deps.round_loops, "SQLite 组合根必须注入配置面声明的循环（W-7）"
        finally:
            deps.close()

    def test_the_pg_root_uses_the_same_configured_loop_chain(self) -> None:
        """PG 组合根与 SQLite 根同链（源码声明同一份配置读取，不是各写一份）。"""
        source = (_ROOT / "services" / "api" / "pg_composition.py").read_text(encoding="utf-8")
        assert "from services.api.round_loop_wiring import configured_round_loops" in source
        assert "round_loops=configured_round_loops()" in source

    def test_runner_wiring_filters_by_the_runs_protocol_id(self, tmp_path: Path) -> None:
        """同一份注入表里，只有本 run 协议的循环会被交给 `round_loop_fields`。"""
        deps = assemble(ApiSettings(db_path=str(tmp_path / "control.db")))
        try:
            runs = deps.runs
            assert runs is not None
            inner = runs._deps
            from packages.application.run_orchestration.dependencies import (
                OrchestrationDependencies,
            )

            assert isinstance(inner, OrchestrationDependencies)
            for target, expected in (
                ("two_round_research_loop_v1_0_0", configured_round_loops()),
                ("direction_to_manuscript_v1_0_0", ()),
            ):
                context = _context(target)
                assert _loops_for(inner, context) == expected, target
        finally:
            deps.close()


def _context(protocol_id: str) -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(plan=SimpleNamespace(protocol_id=protocol_id))


class TestTheNegativeArmAndTheCompileGuard:
    def test_no_injection_means_round_loop_fields_is_empty(self) -> None:
        """反证：不注入 ⇒ `round_loop_fields` 返回空 dict ⇒ 单遍语义逐字不变。"""
        assert round_loop_fields((), ()) == {}

    def test_injection_produces_a_round_driver_for_the_run(self) -> None:
        """注入后给本 run 一个 `round_driver`（execute_rounds 的驱动面）。"""
        loops = configured_round_loops()
        fields = round_loop_fields(loops, ())
        assert set(fields) == {"round_driver", "resolve_round"}
        assert fields["round_driver"].loop is loops[0]

    def test_the_compile_guard_still_refuses_loop_and_back_edge_overlap(self) -> None:
        """与 `on_result` 同相冲突仍在编译期被拒。"""
        protocol = ProtocolDefinition(
            id="round_loop_conflict_test",
            version=Version("0.1.0"),
            phases=[
                ProtocolPhase(id="round1", strategy=PhaseStrategy.SINGLE_AGENT, required_roles=[]),
                ProtocolPhase(
                    id="round2",
                    strategy=PhaseStrategy.SINGLE_AGENT,
                    depends_on=["round1"],
                    on_result=[PhaseBackEdge(BackEdgeWhen.GATE_REJECTED, "round1", 1)],
                ),
            ],
        )
        loop = RoundLoop(phases=("round1", "round2"), max_rounds=2)
        result = compile_protocol(
            protocol,
            load_catalog_snapshot(),
            load_project_settings(),
            round_loops=(loop,),
        )
        errors = [
            item
            for item in result.findings
            if item.severity is FindingSeverity.ERROR
            and item.code == CompileFindingCode.BACK_EDGE_ROUND_LOOP_CONFLICT.value
        ]
        assert errors, [f.code for f in result.findings]
        assert "round1" in errors[0].message or "round2" in errors[0].message
