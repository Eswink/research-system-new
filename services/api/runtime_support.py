"""Agent runtime 选择面（组合层；GOAL-20260919-007 / EC-01 / PLAN-20260919-107）。

背景：两个组合根（`services/api/composition.py` 与 `services/api/pg_composition.py`）
此前各自硬编码 `FakeAgentRuntime(structured_output=demo_session_output())`，而
`packages/domain/manifest.py` 的 docstring 却声称「runtime 装配由 OpenHandsRuntimeAdapter
决定」——声明与事实不符。本模块把这条落差收敛成**一个选择点**：两个组合根都经
`build_agent_runtime()` 取 runtime。

边界（写死，勿漂移）：

- **默认 runtime 保持 Fake**（CI 与离线开发不依赖网络）；选择真实 runtime 必须
  **显式配置**，未知取值 **fail-closed 报错**、不静默回退（静默回退会让「我配了真实
  runtime」与「我跑的是 demo」不可区分，正是 AGENTS.md §4 要消灭的漂移）。
- **取值词表归组合层**：`packages/application/ports/*.py` 有字符串门禁
  （`test_provider_types_do_not_leak_from_ports` 禁止 `openhands` / `openai` 等 token），
  因此词表**不得**放进 ports 或 domain；Domain 只存中性标识字符串。
- **本模块的构造是纯装配**：`OpenHandsRuntimeAdapter.__init__` 只存依赖，不发任何
  出站调用（出网门链与放行语义属 EC-02；离线全链属 EC-03）。
- **EC-03（PLAN-20260919-109）补上 session 期的执行目标与受门工厂**：真实 adapter 的
  `build_llm` 不再是 3 参工厂（那会让 `create_session` 一调用就 `TypeError`），而是
  `session_llm_factory(...)` 返回的 **spec 驱动**工厂——目标由上层解析后随 spec 传入，
  工厂按与 EC-02 同一条链（URL 策略 → 凭据存在性）裁决后才装配 LLM。
- **默认 deny 不放松**：workspace 构造器保持 `build_local_workspace` 的
  `allow_host_shell=False` 默认（AGENTS.md §9），即真实 runtime 可被装配、
  但会话创建仍受 host shell deny 约束；URL 策略未显式配置时同样按默认 deny。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from adapters.fakes.agent_runtime import FakeAgentRuntime
from packages.application.model_relay.endpoint_policy import EndpointUrlPolicy
from packages.application.ports.agent_runtime import AgentRuntime, AgentSessionSpec
from packages.application.ports.credential_resolver import CredentialResolver
from packages.application.ports.errors import InvalidInputError
from packages.application.ports.policy_evaluator import PolicyEvaluator
from packages.domain.models import LLMEndpoint, ModelDefinition
from services.api.demo import demo_session_output
from services.api.settings import ApiSettings

#: 受控 demo 执行体（默认）。
FAKE_RUNTIME = "fake"
#: 真实 Agent runtime（OpenHands SDK adapter）。
OPENHANDS_RUNTIME = "openhands"
#: 合法取值（顺序即错误信息里的枚举顺序）。
RUNTIME_KINDS = (FAKE_RUNTIME, OPENHANDS_RUNTIME)


class RuntimeConfigurationError(ValueError):
    """runtime 配置非法；装配期 fail-closed，不回退默认值。"""


@dataclass(frozen=True, slots=True)
class RuntimeSelection:
    """选择结果（可判事实；进 manifest `execution_backend` 与读面）。"""

    kind: str
    #: True = 操作者显式配置了取值；False = 用了默认 Fake。
    #: 读面用它区分「默认」与「显式选了 Fake」——两者都是 Fake，但披露口径不同。
    configured: bool

    @property
    def substrate(self) -> str:
        """写进 `RunManifest.execution_backend` 的中性标识（opaque string）。"""
        return self.kind

    def fingerprint_record(self) -> dict[str, object]:
        """AGENTS.md §4 运行时指纹槽位的**诚实状态记录**。

        §4 要的七件事实（ModelDefinition / endpoint 配置摘要 / 返回的 model 名 /
        系统指纹 / 白名单响应头 / probe 套件版本 / 兼容性结论）来自一次真实探测。
        默认的受控 demo 执行体**不发起任何模型调用**，因此这七件事实一件也不存在
        ——诚实做法是**显式标注未验证**，不是留空冒充已验证（留空会让读面分不清
        「没探」与「探了但没问题」）。

        选择真实 runtime 时这里同样先记 `NOT_VERIFIED`：真实事实由出网门链与
        离线全链（EC-02 / EC-03）在拿到 probe 结果后替换，替换前不得宣称已验证。
        """
        return {
            "substrate": self.kind,
            "status": "NOT_VERIFIED",
            "reason": (
                "no model probe was run for this run: the controlled demo runtime makes no "
                "model call, so none of the AGENTS.md section 4 facts exist"
                if self.kind == FAKE_RUNTIME
                else "runtime selected but no model probe fact was collected for this run"
            ),
        }


def resolve_runtime_selection(settings: ApiSettings) -> RuntimeSelection:
    """从配置解析选择结果；未知取值 fail-closed。"""
    raw = settings.agent_runtime
    kind = (raw or "").strip().lower()
    if not kind:
        return RuntimeSelection(kind=FAKE_RUNTIME, configured=False)
    if kind not in RUNTIME_KINDS:
        raise RuntimeConfigurationError(
            f"unknown agent runtime {raw!r}: expected one of {', '.join(RUNTIME_KINDS)}"
        )
    return RuntimeSelection(kind=kind, configured=True)


def _fake_runtime() -> AgentRuntime:
    """受控 demo 执行体（与接线前逐字节一致：同一 `demo_session_output()`）。"""
    return FakeAgentRuntime(structured_output=demo_session_output())


def _gated_session_target(
    spec: AgentSessionSpec,
    credentials: CredentialResolver,
    policy: EndpointUrlPolicy,
) -> tuple[LLMEndpoint, ModelDefinition, Any]:
    """spec 的执行目标 → `(endpoint, model, credential)`，任一步缺失**点名拒绝**。

    裁决顺序与 EC-02 同一条链，且**在构造 LLM 之前**：缺目标 → URL 策略 →
    凭据存在性。绝不用空目标或另一个 model 顶上——静默替换会让「跑的是 A」与
    「配的是 B」不可区分（AGENTS.md §4）。
    """
    from packages.application.model_relay.endpoint_policy import endpoint_url_refusal

    if spec.endpoint is None or spec.model is None:
        missing = " and ".join(
            name
            for name, present in (
                ("endpoint", spec.endpoint is not None),
                ("model", spec.model is not None),
            )
            if not present
        )
        raise RuntimeConfigurationError(
            f"session for task {spec.task_id.value} carries no execution target: {missing}"
        )
    refusal = endpoint_url_refusal(spec.endpoint.base_url, policy)
    if refusal is not None:
        raise RuntimeConfigurationError(
            f"endpoint {spec.endpoint.id} base_url is refused by the endpoint URL policy: "
            f"{refusal} (RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS=1 allows it)"
        )
    try:
        credential = credentials.resolve(spec.endpoint.credential_ref)
    except InvalidInputError as exc:
        raise RuntimeConfigurationError(
            f"credential {spec.endpoint.credential_ref} for endpoint "
            f"{spec.endpoint.id} cannot be resolved"
        ) from exc
    return spec.endpoint, spec.model, credential


def session_llm_factory(
    credentials: CredentialResolver,
    policy: EndpointUrlPolicy,
    pricing: Any | None = None,
) -> Any:
    """spec → OpenHands LLM 的**受门**工厂（EC-03 / PLAN-20260919-109）。

    `SessionBuilder.build_session` 按 `(spec)` 调用它（`adapters/openhands/session_builder.py`），
    而 LLM 的三要素（endpoint / model / credential）此前没有任何来源——生产把 3 参
    `build_llm` 直接塞进去，选真实 runtime 时 `create_session` 必然 `TypeError`。
    本工厂把执行目标从 spec 取出，经 `_gated_session_target`（URL 策略 → 凭据存在性）
    裁决后才装配；拒绝发生在构造之前，因此**不产生出站调用**。
    """

    def build(spec: AgentSessionSpec) -> Any:
        from adapters.openhands.llm_factory import build_llm
        from services.api.runtime_fallback import attach_session_fallback

        endpoint, model, credential = _gated_session_target(spec, credentials, policy)
        # GOAL-20261215-126 EC-03：价表随工厂进来 ⇒ SDK telemetry 用配置价目算成本
        # （`Cost calculation failed` 警告消失）；缺表 ⇒ 不喂 rates（未定价不报 0）。
        llm = build_llm(endpoint, model, credential, pricing=pricing)
        # GOAL-20261215-127 EC-11：声明候选回退（无候选也挂 ⇒ 瞬时失败点名）。
        return attach_session_fallback(llm, spec, credentials, policy, pricing)

    return build


def _openhands_runtime(  # noqa: PLR0913 - composition root 装配参数
    settings: ApiSettings,
    *,
    credentials: CredentialResolver | None,
    policy_evaluator: PolicyEvaluator | None,
    budget_ledger: Any | None,
    register_session_tools: Any | None = None,
    telemetry: Any | None = None,
    session_workspaces: Any | None = None,
    pricing: Any | None = None,
) -> AgentRuntime:
    """真实 adapter 装配（只构造，不出网）。

    缺凭据解析面或缺 policy 求值面时**点名拒绝**——真实 runtime 需要这两件事实才能
    受策略门禁约束（AGENTS.md §5：不得绕过 Policy Wrapper），缺一不可。

    URL 策略由**同一个 settings** 经 `assembly._endpoint_url_policy` 派生——与
    `ApiDeps.endpoint_url_policy`（两组合根都从各自的 `effective` 派生，而 PG 的
    `assembly.effective is config.effective`）同源同值。不额外传参是为了让「策略从哪来」
    只有一条路径（多一个入口就多一次漂移机会）。
    """
    from adapters.openhands.runtime_adapter import OpenHandsRuntimeAdapter
    from adapters.openhands.session_types import AdapterDependencies
    from services.api.assembly import _endpoint_url_policy

    credentials, policy_evaluator = _required_policy_faces(credentials, policy_evaluator)
    deps = AdapterDependencies(
        credential_resolver=credentials,
        policy_evaluator=policy_evaluator,
        build_llm=session_llm_factory(credentials, _endpoint_url_policy(settings), pricing=pricing),
        # host shell **仍然默认 deny**（AGENTS.md §9）：`build_local_workspace` 在
        # allow_host_shell=False 时直接拒绝构造，所以这里必须显式传值——默认
        # `settings.workspace_allow_host_shell is False` 即保持拒绝，只有操作者显式
        # 打开（`RESEARCHOS_WORKSPACE_ALLOW_HOST_SHELL=1`）才会得到 workspace。
        # 「可装配」与「可运行」因此仍然分开：装配不因缺开关而失败，创建会话才会。
        build_workspace=_workspace_builder(settings, session_workspaces),
        budget_ledger=budget_ledger,
        # GOAL-028 EC-01：装配方提供的**会话工具注册面**（工具名 → SDK 工具实现）。
        # 缺省 None ⇒ 会话装配回落到空操作：未声明绑定的协议逐字保持既有语义
        # （provider id 直接交给 SDK ⇒ 未注册即点名失败）。
        register_tools=register_session_tools,
        # GOAL-20261114-113 EC-07：会话终态只读读数落槽（None ⇒ 不采样）。
        telemetry=telemetry,
    )
    return OpenHandsRuntimeAdapter(deps)


def _required_policy_faces(
    credentials: CredentialResolver | None, policy_evaluator: PolicyEvaluator | None
) -> tuple[CredentialResolver, PolicyEvaluator]:
    """真实 runtime 的两件必需事实；缺一即**点名**拒绝（见 `_openhands_runtime` 的 docstring）。

    返回收窄后的二元组：类型收窄因此留在**这一处**，调用点不必重复断言。
    """
    missing = [
        name
        for name, present in (
            ("credential_resolver", credentials is not None),
            ("policy_evaluator", policy_evaluator is not None),
        )
        if not present
    ]
    if missing or credentials is None or policy_evaluator is None:
        raise RuntimeConfigurationError(
            "agent runtime 'openhands' requires " + " and ".join(missing)
        )
    return credentials, policy_evaluator


def _workspace_builder(settings: ApiSettings, session_workspaces: Any | None = None) -> Any:
    """workspace 构造闭包（单列以守住函数长度门；语义见 `_openhands_runtime` 的注释）。

    GOAL-120 EC-01：装配了租约分配面时，会话工作区建在**租约的工作区根**上，并把
    `(session_id, lease, root)` 登记进分配面 —— 写/执行工具按会话 id 或工作区根反查
    自己的租约。未装配时逐字保持既有行为（`data/session-workspaces/<session_id>`）。
    """
    from adapters.openhands.workspace_adapter import build_local_workspace

    def _build(lease: Any, session_id: str) -> Any:
        root = session_workspaces.root_for(lease) if (session_workspaces and lease) else None
        workspace = build_local_workspace(
            lease, session_id, allow_host_shell=settings.workspace_allow_host_shell, base_dir=root
        )
        if session_workspaces is not None:
            session_workspaces.bind_runtime_session(
                session_id=session_id,
                lease=lease,
                root=root or getattr(workspace, "working_dir", None),
            )
        return workspace

    return _build


def build_agent_runtime(  # noqa: PLR0913 - keyword-only composition inputs（既有五参 + 注册面）
    settings: ApiSettings,
    *,
    selection: RuntimeSelection | None = None,
    credentials: CredentialResolver | None = None,
    policy_evaluator: PolicyEvaluator | None = None,
    budget_ledger: Any | None = None,
    register_session_tools: Any | None = None,
    telemetry: Any | None = None,
    session_workspaces: Any | None = None,
    pricing: Any | None = None,
) -> AgentRuntime:
    """按选择结果装配 AgentRuntime（两个组合根的唯一装配入口）。

    `selection` 允许调用方传入已经解析过的结果——组合根解析一次、装配与披露共用
    同一个对象（避免"装配用的是 A、读面写的是 B"这类不可见的漂移）。

    `register_session_tools`（GOAL-028 EC-01）：装配方提供的会话工具注册面
    （`(工具名序列) -> None`），供 phase 的 `session_tool_bindings` 落位。
    **缺省 None ⇒ 生产行为逐字不变**。

    `session_workspaces`（GOAL-120 EC-01）：会话工作区租约分配面。装配后会话工作区
    建在租约的根上并登记 `(session_id, lease, root)`；缺省 None ⇒ 逐字保持既有行为。
    """
    resolved = selection if selection is not None else resolve_runtime_selection(settings)
    if resolved.kind == FAKE_RUNTIME:
        return _fake_runtime()
    return _openhands_runtime(
        settings,
        credentials=credentials,
        policy_evaluator=policy_evaluator,
        budget_ledger=budget_ledger,
        register_session_tools=register_session_tools,
        telemetry=telemetry,
        session_workspaces=session_workspaces,
        pricing=pricing,
    )


__all__ = [
    "FAKE_RUNTIME",
    "OPENHANDS_RUNTIME",
    "RUNTIME_KINDS",
    "RuntimeConfigurationError",
    "RuntimeSelection",
    "build_agent_runtime",
    "resolve_runtime_selection",
    "session_llm_factory",
]
