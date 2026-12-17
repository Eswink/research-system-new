"""生产装配的**会话工具注册面**（GOAL-029 EC-01(b)：收 GOAL-028 `W-1` 的装配面缺口）。

**它解决什么**：GOAL-028 建成了「provider id → SDK 工具名」的声明式映射与
`build_session_tools` 的实现注册面，但**两个组合根本体都没接线**
（`services/api/composition.py::_sqlite_orchestration` /
`services/api/pg_composition.py::_build_pg_orchestration` 调
`build_agent_runtime(...)` 时都不传 `register_session_tools`）⇒ 生产路径上注册面是
`None`，回落空操作；只有**判据侧**会接。本模块把这条缝补成**出厂形态**：
装配方按「工具名 → 调用桥」造出注册函数，交给 `build_agent_runtime`。

**它与 `adapters/openhands/session_tools.py` 的分工**：那个模块提供**机制**
（`BoundSessionTool` / `build_session_tools`，SDK 类型都在 adapter 内）；
本模块是**装配决策**——「出厂时哪些工具名有实现、它们各自桥到哪个 provider 的哪个
tool_id」这件事必须在组合层说清楚（照 `runtime_support.build_agent_runtime` 的先例，
取值词表与装配决策都归组合层，不进 ports / domain）。

**默认行为逐字不变**：`session_tool_invokers()` 只对**显式登记的绑定**造桥；
没有登记的装配（含默认的 Fake runtime 路径、以及所有未声明绑定的协议）拿到的还是
今天的空操作注册面 —— 未注册的名字照旧由 SDK **点名**
（`ToolDefinition '<名>' is not registered`），不静默丢工具。

**边界**：
- 参数经 `tool-args` 制品传递、策略与执行走**同一个** `execute_tool_call`
  （桥内已保证；见 `session_tool_invocation` 的 docstring）——本模块不另开执行路径。
- 不判定能力是否被允许（那是 `policy.yaml` 与求值器的事）；本模块只说「这个名字有实现」。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from adapters.openhands.session_tool_invocation import SessionToolSpec, make_tool_invoker
from adapters.openhands.session_tools import SessionToolInvoker, build_session_tools

#: 出厂读面实例在 `_provider_instances` 里的两个别名（同一实例，两套声明）。
_CANONICAL_INSTANCE_ALIASES: tuple[str, ...] = ("m12_artifact", "openhands_workspace")

#: 出厂绑定：SDK 工具名（= **能力名**，与 `policy.yaml` 同源）→ (provider id, provider 侧 tool id)。
#:
#: 为什么键是能力名而不是 provider id：会话工具名会被 `PolicyEnforcingAgent` 当作
#: **capability** 求值（`_evaluate(action_event.tool_name)`），而 registry 里的名字来自
#: 工具实现自己 —— 两者必须是**同一个**名字空间，否则「放行的是一个名字、执行的是另一个」。
#: 因此工具名照 `session_tool_bindings` 的 `tool_name` 取（能力名），provider 侧 tool id
#: 另列（它属于 provider 的接口契约，例：`m12_artifact` 的 `artifact_read`）。
DEFAULT_SESSION_TOOL_BINDINGS: tuple[tuple[str, str, str], ...] = (
    # (工具名 / 能力名, provider_id, provider 侧 tool_id)
    ("artifact.read", "m12_artifact", "artifact_read"),
    ("claim.read", "m12_artifact", "claim_read"),
    ("evidence.read", "m12_artifact", "evidence_read"),
    ("budget.read", "m12_artifact", "budget_read"),
    ("experiment.read", "m12_artifact", "experiment_read"),
    ("experiment_plan.read", "m12_artifact", "experiment_plan_read"),
    ("deliverable.read", "m12_artifact", "deliverable_read"),
    # GOAL-20261005-030 EC-02：`run.read` 的承接 —— 读 `RunStore`（既有 Port，两个组合根
    # 都持有实例），与 HTTP 读面 `GET /runs/{id}` 同一个 `get_run`（不新造第二套查询口径）。
    ("run.read", "m12_artifact", "run_read"),
    # GOAL-20261006-031 EC-02：`citation.validate` 的承接 —— provider 侧工具 id 是
    # `citation_validate`（与既有 `citation.inspect` 的 `citation_inspect` **不同名**）。
    ("citation.validate", "ncbi_citation", "citation_validate"),
    ("workspace.read", "openhands_workspace", "workspace_read"),
    # GOAL-20261215-127 EC-08：读代码面的会话实现（实例由租约分配面构造）。
    ("workspace.read.code", "workspace_code_read", "workspace_read_code"),
    # GOAL-20261008-036 EC-02：`review.read` 的承接 —— 读 GOAL-035 EC-01 的 canonical
    # 评审结论记录（`ReviewFindingStore.for_run`，与读面 `GET /runs/{id}/reviews` 同口径）。
    ("review.read", "m12_artifact", "review_read"),
    # GOAL-20261008-037 EC-03：`research_state.read` 的承接 —— 读**程序内前序 run**
    # 的落库结论（`RunStore.for_program` + `ReviewFindingStore.for_run`）。
    ("research_state.read", "m12_artifact", "research_state_read"),
    # GOAL-20261009-042 EC-02：`memory.read` 的承接 —— 读 governed memory（`MemoryStore.query`），
    # 并按**调用方给的时点**给出时效与处置（`SKIP` / `ANNOTATE` / `USE`）。
    ("memory.read", "m12_artifact", "memory_read"),
    # GOAL-20261026-097 EC-02：**检索**两个能力名的会话实现（契约要求「本相没有工具」的那
    # 几个相不走向这里；评审相**有**整个冻结集 ⇒ 它需要这两个名字有实现）。
    # 实测：缺这两条时，六相已跑完、评审相在 agent init 撞
    # `ToolDefinition 'literature.read' is not registered`。
    ("literature.search", "ncbi_eutils", "literature_search"),
    ("literature.read", "europe_pmc", "literature_read"),
    # GOAL-20261201-120 EC-01：**写入**面的会话实现。工具名 = 能力名（策略面同源）；
    # provider id 独立（一个 provider 只能绑一个工具名，见 `session_resolution`）。
    # 实例由组合根经租约分配面构造（`services/api/workspace_wiring.py`）。
    ("workspace.write.code", "authoring_write", "workspace_write"),
    # GOAL-20261201-120 EC-02：**执行**面的会话实现（argv-only；沙箱参数由工具面施加）。
    ("code.execute", "code_exec", "code_execute"),
)


def session_tool_invokers(
    *,
    providers: Mapping[str, Any],
    provider_specs: Mapping[str, Any],
    artifacts: Any,
    policy: Any,
    bindings: Sequence[tuple[str, str, str]] = DEFAULT_SESSION_TOOL_BINDINGS,
) -> dict[str, SessionToolInvoker]:
    """按出厂绑定造「工具名 → 调用桥」表（只有**实例与声明都在场**的条目才进表）。

    **缺一即不进表、不静默顶替**：provider 实例缺失或 provider spec 缺失时，该工具名
    **不**出现在返回的表里 ⇒ 会话装配时它不会被注册 ⇒ SDK 在 agent 初始化时**点名**
    未注册。这与「provider id 未绑定」共用同一条可观测路径（都点名字），
    而不是让一个没有后端的工具名假装可用。
    """
    invokers: dict[str, SessionToolInvoker] = {}
    for tool_name, provider_id, tool_id in bindings:
        provider = providers.get(provider_id)
        provider_spec = provider_specs.get(provider_id)
        if provider is None or provider_spec is None:
            continue
        if tool_name not in provider_spec.capabilities:
            continue
        invokers[tool_name] = make_tool_invoker(
            SessionToolSpec(provider_id=provider_id, tool_id=tool_id, capability=tool_name),
            providers={provider_id: provider},
            provider_specs={provider_id: provider_spec},
            artifacts=artifacts,
            policy=policy,
        )
    return invokers


def implemented_session_tool_names(
    *,
    provider_ids: Iterable[str],
    provider_specs: Mapping[str, Any],
) -> frozenset[str]:
    """本装配**已实现**的会话工具名（GOAL-120 EC-03 的 preflight 输入）。

    与 `session_tool_invokers` **同一判据**（实例与声明都在场），只是不需要 Port 依赖：
    预检只问「这个名字有没有实现」，不问它桥到哪。
    """
    available = set(provider_ids)
    return frozenset(
        tool_name
        for tool_name, provider_id, _tool_id in DEFAULT_SESSION_TOOL_BINDINGS
        if (
            provider_id in available
            and provider_id in provider_specs
            and tool_name in provider_specs[provider_id].capabilities
        )
    )


def production_session_provider_ids(
    extra: Mapping[str, Any] | None, *, session_workspaces: Any | None = None
) -> frozenset[str]:
    """生产装配**拥有实例**的 provider id 集合（canonical 读面别名 + 组合根手里的实例）。

    与 `_provider_instances` 同源：读面的两个别名总是有实例；`extra_providers`
    （组合根手里已有的实例，例：出厂检索面）原样并入；租约分配面在场时，
    `authoring_write`（写面执行体）由它构造 ⇒ 也算有实例。
    """
    ids = set(_CANONICAL_INSTANCE_ALIASES) | set(extra or {})
    if session_workspaces is not None:
        ids.update({"authoring_write", "code_exec", "workspace_code_read"})
    return frozenset(ids)


def production_implemented_session_tools(
    *,
    provider_specs: Mapping[str, Any],
    extra_providers: Mapping[str, Any] | None,
    session_workspaces: Any | None = None,
) -> frozenset[str]:
    """两条生产控制面路径共用的「已实现会话工具名」计算入口。"""
    return implemented_session_tool_names(
        provider_ids=production_session_provider_ids(
            extra_providers, session_workspaces=session_workspaces
        ),
        provider_specs=provider_specs,
    )


def implemented_session_tools_for_runtime(
    *,
    runtime_substrate: str | None,
    provider_specs: Mapping[str, Any],
    extra_providers: Mapping[str, Any] | None,
    session_workspaces: Any | None = None,
) -> frozenset[str] | None:
    """按**执行基质**决定是否声明「已实现会话工具」这一面（GOAL-120 EC-03）。

    只有真的按名解析 SDK 工具的 runtime（`openhands`）才需要这条闭合性：受控 demo
    执行体（`fake`）不建 SDK 会话、不解析任何工具名 ⇒ 对它判「未绑定」是把另一套
    执行体的约束套上去。返 `None` = 未声明该面（preflight 不判），与 `provider_health`
    的「未注入即不判」同口径。
    """
    from services.api.runtime_support import OPENHANDS_RUNTIME

    if runtime_substrate != OPENHANDS_RUNTIME:
        return None
    return production_implemented_session_tools(
        provider_specs=provider_specs,
        extra_providers=extra_providers,
        session_workspaces=session_workspaces,
    )


def session_tool_register(
    *,
    providers: Mapping[str, Any],
    provider_specs: Mapping[str, Any],
    artifacts: Any,
    policy: Any,
    bindings: Sequence[tuple[str, str, str]] = DEFAULT_SESSION_TOOL_BINDINGS,
) -> Any:
    """出厂形态的 `register_session_tools` 回调（`(工具名序列) -> None`）。

    接 `build_agent_runtime(..., register_session_tools=...)`；缺省绑定见
    `DEFAULT_SESSION_TOOL_BINDINGS`。**只注册表里的名字**，表外的名字交给 SDK 按既有语义
    点名拒绝（`build_session_tools` 的固有行为）。
    """
    return build_session_tools(
        session_tool_invokers(
            providers=providers,
            provider_specs=provider_specs,
            artifacts=artifacts,
            policy=policy,
            bindings=bindings,
        )
    )


def session_tool_face(  # noqa: PLR0913 - 装配面：Port 依赖就这么几件（齐了才叫承接）
    artifacts: Any,
    ledger: Any,
    policy: Any,
    budget_ledger: Any = None,
    experiment_store: Any = None,
    run_store: Any = None,
    review_store: Any = None,
    program_store: Any = None,
    memory_store: Any = None,
    extra_providers: Mapping[str, Any] | None = None,
    session_workspaces: Any = None,
    run_state_reader: Any = None,
) -> Any:
    """位置参数形式的出厂注册面（组合根侧读起来最短；语义见 `canonical_read_register`）。"""
    return canonical_read_register(
        artifacts=artifacts,
        ledger=ledger,
        policy=policy,
        budget_ledger=budget_ledger,
        experiment_store=experiment_store,
        run_store=run_store,
        review_store=review_store,
        program_store=program_store,
        memory_store=memory_store,
        extra_providers=extra_providers,
        session_workspaces=session_workspaces,
        run_state_reader=run_state_reader,
    )


def sqlite_session_tools(faces: Any, ports: Any, *, allocator: Any = None) -> Any:
    """SQLite 组合根的位置参数入口（`faces.policy_evaluator` + ports 的 canonical store）。

    单列一个两行包装而不是让组合根写三个关键字：`composition.py` 恰好卡在 450 行硬上限上，
    而 wiring 本身是一行 —— 包装把「读哪三个依赖」的决策留在本模块（装配决策面）。

    GOAL-20261026-097：`ports.tool_providers`（出厂检索实例）一并进表 —— 评审相没有
    run-chain 排除 ⇒ 它的会话工具面是整个冻结集，检索 provider 没有实例就会撞
    `ToolDefinition 'literature.read' is not registered`（真实 run 实测）。

    `allocator`（GOAL-120 EC-01）：会话租约分配面；在场 ⇒ 写面 provider 实例由它构造。
    """
    return canonical_read_register(
        artifacts=ports.artifacts,
        ledger=ports.ledger,
        policy=faces.policy_evaluator,
        budget_ledger=ports.budget,
        experiment_store=ports.experiment_store,
        run_store=ports.runs_store,
        review_store=ports.review_findings,
        program_store=ports.program_store,
        # GOAL-20261009-042 EC-02：`memory.read` 的来源（与 ApiDeps 同一实例）。
        memory_store=ports.memory_store,
        extra_providers=getattr(ports, "tool_providers", None),
        session_workspaces=allocator,
        # GOAL-20261215-127 EC-10：在途 `code.execute` 打断探针读 canonical run 状态。
        run_state_reader=getattr(getattr(ports, "workflow", None), "run_state", None),
    )


def _canonical_reader(  # noqa: PLR0913 - provider 的 Port 依赖就这么几件（齐了才叫承接）
    artifacts: Any,
    ledger: Any,
    *,
    budget_ledger: Any | None = None,
    experiment_store: Any | None = None,
    run_store: Any | None = None,
    review_store: Any | None = None,
    memory_store: Any | None = None,
) -> Any:
    """造读面 provider 实例（把 `CanonicalReadProvider` 的构造收成一次性的小工厂）。

    为什么实例在这儿造而不是在各组合根里各造一份：`m12_artifact` / `openhands_workspace`
    声明的**读**能力此前全仓零实现，本轮的承接面统一用 `CanonicalReadProvider`
    （它读的是 canonical state：ArtifactStore + EvidenceLedger）。两个组合根**只差 Port 实例**
    （SQLite 根与 PG 根各自的 artifacts/ledger），装配决策因此收在这一处 ——
    多一个入口就多一次漂移机会（与 `runtime_support` 收拢 runtime 选择同一个理由）。
    """
    from adapters.canonical import CanonicalReadProvider

    return CanonicalReadProvider(
        artifacts,
        ledger,
        budget_ledger=budget_ledger,
        experiment_store=experiment_store,
        run_store=run_store,
        review_store=review_store,
        memory_store=memory_store,
    )


def _provider_instances(  # noqa: PLR0913 - 与注册面同一组 Port（收成工厂守函数门）
    *,
    artifacts: Any,
    ledger: Any,
    budget_ledger: Any | None,
    experiment_store: Any | None,
    run_store: Any | None,
    review_store: Any | None,
    memory_store: Any | None,
    extra_providers: Mapping[str, Any] | None,
    session_workspaces: Any | None = None,
    run_state_reader: Any = None,
) -> dict[str, Any]:
    """provider 实例表：canonical 读面 + 组合根手里已有的实例 + 写面（同一次构造）。"""
    canonical_reader = _canonical_reader(
        artifacts,
        ledger,
        budget_ledger=budget_ledger,
        experiment_store=experiment_store,
        run_store=run_store,
        review_store=review_store,
        memory_store=memory_store,
    )
    instances: dict[str, Any] = {
        _CANONICAL_INSTANCE_ALIASES[0]: canonical_reader,
        _CANONICAL_INSTANCE_ALIASES[1]: canonical_reader,
        **(dict(extra_providers) if extra_providers else {}),
    }
    if session_workspaces is not None:
        from services.api.workspace_wiring import (
            authoring_write_provider,
            code_exec_provider,
            workspace_code_read_provider,
        )

        instances["authoring_write"] = authoring_write_provider(session_workspaces, artifacts)
        instances["code_exec"] = code_exec_provider(
            session_workspaces, artifacts, run_state_reader=run_state_reader
        )
        instances["workspace_code_read"] = workspace_code_read_provider(
            session_workspaces, artifacts
        )
    return instances


def canonical_read_register(  # noqa: PLR0913 - 装配面：Port 依赖就这么几件（齐了才叫承接）
    *,
    artifacts: Any,
    ledger: Any,
    policy: Any,
    budget_ledger: Any | None = None,
    experiment_store: Any | None = None,
    run_store: Any | None = None,
    review_store: Any | None = None,
    program_store: Any | None = None,
    memory_store: Any | None = None,
    bindings: Sequence[tuple[str, str, str]] = DEFAULT_SESSION_TOOL_BINDINGS,
    extra_providers: Mapping[str, Any] | None = None,
    session_workspaces: Any = None,
    run_state_reader: Any = None,
) -> Any:
    """**出厂形态**的注册回调：用 canonical 读面当 provider 实例（两个组合根共用）。

    `extra_providers`（GOAL-20261026-097）：组合根手里**已经有实例**的 provider（出厂检索
    面 —— `retrieval_wiring.retrieval_providers`）。为什么要这一口：评审相没有 run-chain
    排除 ⇒ 它的**会话工具面 = 整个冻结集**，而检索 provider 之前只有运行链有实例 ⇒
    评审者一旦用到 `literature.read` 就撞 `ToolDefinition 'literature.read' is not
    registered`（真实 run 实测）。传进来的实例与运行链共用**同一批**（同一次构造）。

    `session_workspaces`（GOAL-120 EC-01/02）：租约分配面；在场 ⇒ 写面与执行面
    provider 由它构造并进实例表；`run_state_reader`（GOAL-127 EC-10）传在途打断探针。

    实例在这儿造（而不是各组合根各造一份）的理由见 `_canonical_reader` 的说明；
    provider 的**声明**取自出厂目录（`tool_providers.yaml`）：目录里没有的 id **不进表**
    ⇒ 该名字不会被注册 ⇒ SDK 在 agent init 时点名 `ToolDefinition '<名>' is not registered`。
    """
    instance_for = _provider_instances(
        artifacts=artifacts,
        ledger=ledger,
        budget_ledger=budget_ledger,
        experiment_store=experiment_store,
        run_store=run_store,
        review_store=review_store,
        memory_store=memory_store,
        extra_providers=extra_providers,
        session_workspaces=session_workspaces,
        run_state_reader=run_state_reader,
    )
    return session_tool_register(
        providers=instance_for,
        provider_specs=_declared_specs(instance_for),
        artifacts=artifacts,
        policy=policy,
        bindings=bindings,
    )


def _declared_specs(instance_for: Mapping[str, Any]) -> dict[str, Any]:
    """只保留**目录里真声明了**的 provider（缺声明的实例不静默当实现）。"""
    from services.api.catalog import load_catalog_snapshot

    declared = load_catalog_snapshot().tool_providers
    return {
        provider_id: declared[provider_id]
        for provider_id in instance_for
        if provider_id in declared
    }


__all__ = [
    "DEFAULT_SESSION_TOOL_BINDINGS",
    "canonical_read_register",
    "implemented_session_tool_names",
    "implemented_session_tools_for_runtime",
    "production_implemented_session_tools",
    "production_session_provider_ids",
    "session_tool_face",
    "sqlite_session_tools",
    "session_tool_invokers",
    "session_tool_register",
]
