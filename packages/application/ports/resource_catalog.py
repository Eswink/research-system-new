"""ResourceCatalog Port 与 Preflight 上下文 DTO。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Protocol, runtime_checkable

from packages.application.ports.budget_ledger import BudgetLedger
from packages.application.ports.credential_resolver import CredentialResolver
from packages.application.ports.policy_evaluator import PolicyEvaluator
from packages.domain.budget import BudgetPolicy
from packages.domain.enums import EndpointHealth
from packages.domain.models import LLMEndpoint, ModelDefinition, ModelProfile
from packages.domain.policy import PolicyDefinition
from packages.domain.roles import AgentSpec, RoleDefinition, TeamTemplate
from packages.domain.tasks import TaskContract
from packages.domain.tools import SkillSpec, ToolProviderSpec
from packages.domain.workspace import Workspace


@dataclass(frozen=True, slots=True)
class ProjectSettings:
    project_id: str
    team_template_id: str
    default_model_profile_id: str | None
    budget_policy_id: str
    workspace_backend: str
    compute_profile: str | None = None
    policy_id: str = "project-policy"
    # WP-C（PLAN-040）：项目参考协议（examples/protocols 内文件名的受控模板
    # 引用；Team 页预检用它，不再由前端硬编码 demo 协议）。None = 未配置。
    reference_protocol: str | None = None
    # GOAL-20261101-103 EC-05：**每次检索取几条**的项目级声明。
    # 在此之前它只到进程级环境变量（`RESEARCHOS_RETMAX`，GOAL-100 EC-04 落地），
    # ⇒ 同一控制面上的两个项目无法有不同的检索深度。
    #
    # GOAL-20261103-105 EC-03：缺省是 **`None`（= 未声明）**，不是 `3`。
    # 这是本轮修掉的缺陷：缺省 `3` 让「未声明」与「声明 3」不可区分，而施加点
    # （`runner_wiring._with_project_retmax` ⇒ `CapabilityDeps.retmax` ⇒
    # `phase_call_arguments.apply_retmax`）把**字段的缺省值**当成了一次声明 ⇒
    # 项目未声明时运行期恒被压成 3：`RESEARCHOS_RETMAX=9` 与 `retrieval_calls(7)`
    # 都在构造期成立、运行期被抹平（同一形态）。
    # **「未声明」现在是一等事实**：`None` ⇒ 不施加（`apply_retmax` 原样返回入参），
    # 于是 env / 显式参数各自的臂重新生效。这不是"再叠一层覆盖"：本字段的取值语义
    # 变了，施加点一个字没改。
    # 合法范围与非法值的处置仍由 `retrieval_wiring.configured_retmax` 一处判定
    # （本类只**携带**声明，不重复实现取值规则）。
    retmax: int | None = None

    def __post_init__(self) -> None:
        if not self.project_id:
            raise ValueError("project_id must not be empty")
        if not self.team_template_id:
            raise ValueError("team_template_id must not be empty")
        if not self.budget_policy_id:
            raise ValueError("budget_policy_id must not be empty")
        if not self.workspace_backend:
            raise ValueError("workspace_backend must not be empty")

    @classmethod
    def from_mapping(cls, project_id: str, raw: Mapping[str, object]) -> ProjectSettings:
        return cls(
            project_id=project_id,
            team_template_id=str(raw["team_template"]),
            default_model_profile_id=(
                str(raw["default_model_profile"]) if raw.get("default_model_profile") else None
            ),
            budget_policy_id=str(raw["budget"]),
            workspace_backend=str(raw["workspace_backend"]),
            compute_profile=(str(raw["compute_profile"]) if raw.get("compute_profile") else None),
            policy_id=str(raw.get("policy", "project-policy")),
            reference_protocol=(str(raw["protocol"]) if raw.get("protocol") else None),
            retmax=_retmax_of(project_id, raw.get("retmax")),
        )


def _retmax_of(project_id: str, raw: object) -> int | None:
    """`retmax` 声明的**类型收窄**（未声明 ⇒ `None`；非法 ⇒ 点名拒绝）。

    **`None` 是一个有意义的取值**（GOAL-20261103-105 EC-03）：它表示「本项目的设置里
    没有 `retmax` 这一项」，与「声明了 3」**不是一回事** —— 后者压过环境变量，前者不施加
    任何东西。把两者折成同一个 `3` 正是本轮修掉的缺陷。

    **只做"是不是一个整数声明"这件事**：取值范围（1…`MAX_RETMAX`）的判定留在
    `retrieval_wiring.configured_retmax` —— 一处判好处是不产生两套规则。这里拒绝
    非整数的理由是"它不是这个字段的取值"，与范围无关：`retmax: "three"` 是**拼错**，
    静默当作未声明会让「把条数调成 5」与「写错一个字」在读数上不可区分。
    """
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"project {project_id!r} retmax must be an integer, got {raw!r}")
    return raw


@dataclass(frozen=True, slots=True)
class CatalogSnapshot:
    roles: Mapping[str, RoleDefinition] = field(default_factory=dict)
    agents: Mapping[str, AgentSpec] = field(default_factory=dict)
    team_templates: Mapping[str, TeamTemplate] = field(default_factory=dict)
    models: Mapping[str, ModelDefinition] = field(default_factory=dict)
    model_profiles: Mapping[str, ModelProfile] = field(default_factory=dict)
    task_contracts: Mapping[str, TaskContract] = field(default_factory=dict)
    endpoints: Mapping[str, LLMEndpoint] = field(default_factory=dict)
    tool_providers: Mapping[str, ToolProviderSpec] = field(default_factory=dict)
    workspaces: Mapping[str, Workspace] = field(default_factory=dict)
    tool_pack_digests: Mapping[str, str] = field(default_factory=dict)
    budget_policies: Mapping[str, BudgetPolicy] = field(default_factory=dict)
    skills: Mapping[str, SkillSpec] = field(default_factory=dict)
    policy: PolicyDefinition | None = None


@runtime_checkable
class ResourceCatalog(Protocol):
    def snapshot(self) -> CatalogSnapshot: ...


@dataclass(frozen=True, slots=True)
class PreflightContext:
    catalog: CatalogSnapshot
    project: ProjectSettings
    credentials: CredentialResolver | None = None
    endpoint_health: Mapping[str, EndpointHealth] = field(default_factory=dict)
    # WP-D：provider 健康为三态枚举（HEALTHY/DEGRADED/UNKNOWN/OPEN_CIRCUIT/DISABLED）。
    # 控制面 builder 总是对目录内 provider 注入显式值；未注入 key 视为
    # 注入方（单测/fixture）未声明健康面，按 HEALTHY 处理。
    provider_health: Mapping[str, EndpointHealth] = field(default_factory=dict)
    workspace_available: Mapping[str, bool] = field(default_factory=dict)
    budget_ledger: BudgetLedger | None = None
    policy_evaluator: PolicyEvaluator | None = None
    # 出网 URL 策略裁决（GOAL-007 EC-02）：key = endpoint_id，value = 拒绝理由
    # （由 `endpoint_url_refusal` 给出，即 `validate_endpoint_url` 的原文）。
    # 与 provider_health 同口径：**未注入 key 视为注入方未声明该面**（单测/fixture），
    # 不产生 finding；两条生产控制面路径都注入（`services/api/preflight_support.py`
    # 用真实 `EndpointUrlPolicy` 裁决，未配置时按默认 deny）。
    # 这里放裁决结果而不是策略对象，是因为 `ports` 不能 import `model_relay`
    # （后者反向 import 本包，会落在部分初始化的模块上）。
    endpoint_url_denials: Mapping[str, str] = field(default_factory=dict)
    # 执行基质标识与运行时指纹槽位（PLAN-20260919-107 / EC-01）。由组合根填充，
    # 冻结进 RunManifest 的 `execution_backend` / `model_runtime_fingerprints`；
    # 未填充时保持 None/空 = 冻结方未声明（沿用 M7 的「不伪填充」口径）。
    # 命名保持中性：本包有 provider token 门禁（test_provider_types_do_not_leak_from_ports）。
    execution_substrate: str | None = None
    runtime_fingerprints: Mapping[str, object] = field(default_factory=dict)
    #: 本装配**已实现**的会话工具名集合（GOAL-120 EC-03：能力-实现 fail-closed）。
    #: `None` = 注入方未声明该面（单测/fixture；与 `provider_health` 的「未声明即不判」
    #: 同口径）⇒ 该检查不产生 finding；两条生产控制面路径总是注入（由出厂绑定表与
    #: 组合根手里的 provider 实例算出）。非 None 时：每个**会建会话**的相，其会话工具面
    #: 上的每个 provider 都必须解析到一个在此集合里的名字，否则 preflight 点名 FAIL。
    implemented_session_tools: frozenset[str] | None = None
    #: 本 run 是否**显式接受**「计划撰写的实验脚本」（GOAL-120 EC-04）。缺省 `False` ⇒
    #: 任何声明 `experiment.authored` 的契约都会在冻结时被点名拒绝（fail-closed）。
    authored_experiment_accepted: bool = False
