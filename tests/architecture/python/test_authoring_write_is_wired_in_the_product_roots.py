"""GOAL-120 EC-01：写面在**产品组合根**里真的接上了（机制成立 ≠ 出厂即可跑）。

**它补哪一格**：`AuthoringWriteProvider` 与租约分配面各自有判据，但「组合根有没有把它们
接起来」此前只有单测证据 —— 而 GOAL-029 的教训正是「机制成立、生产路径没接线」。
本判据用**产品入口** `assemble()` 取证：

1. `ApiDeps.session_workspaces` 非空，且与编排依赖是**同一实例**（租约由装配面登记、
   工具按同一张登记面反查）；
2. 该装配的「已实现会话工具」集合包含 `workspace.write.code`（与预检的 fail-closed
   输入同源）；
3. 目录里 `authoring_write` 的声明存在且只承载 `workspace.write.code`。

它是**装配事实**判据（不起容器、不跑模型）；工具行为由
`tests/application/test_session_write_tool.py` 逐条判。
"""

from __future__ import annotations

from pathlib import Path

from services.api.catalog import load_catalog_snapshot


def test_the_sqlite_root_wires_the_lease_surface_and_the_write_tool(tmp_path: Path) -> None:
    from services.api.composition import assemble
    from services.api.session_tool_support import production_implemented_session_tools
    from services.api.settings import ApiSettings

    deps = assemble(ApiSettings(db_path=str(tmp_path / "control.db")))
    try:
        assert deps.session_workspaces is not None, "产品根没有会话租约分配面"
        assert deps.runs is not None
        assert deps.runs._deps.session_workspaces is deps.session_workspaces, (  # noqa: SLF001
            "runtime/编排/工具必须共用同一个分配面（否则工具查不到自己的租约）"
        )
        catalog = load_catalog_snapshot()
        declared = catalog.tool_providers["authoring_write"]
        assert declared.capabilities == ["workspace.write.code"], declared.capabilities
        implemented = production_implemented_session_tools(
            provider_specs=catalog.tool_providers,
            extra_providers=deps.tool_providers,
            session_workspaces=deps.session_workspaces,
        )
        assert "workspace.write.code" in implemented, sorted(implemented)
        assert "code.execute" in implemented, sorted(implemented)
        assert catalog.tool_providers["code_exec"].capabilities == ["code.execute"]
    finally:
        deps.close()


def test_the_pg_root_takes_the_same_lease_surface() -> None:
    """PG 根与 SQLite 根同一份装配决策（两处都传给 runtime / 编排 / 会话工具）。"""
    from pathlib import Path as _Path

    source = _Path("services/api/pg_composition.py").read_text(encoding="utf-8")
    assert "session_workspace_allocator" in source
    assert "session_workspaces=allocator" in source
    assert "_pg_runtime(c, config, inputs, allocator)" in source
    assert "session_workspaces=allocator" in source
