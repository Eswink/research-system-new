"""Control Plane API settings。"""

from __future__ import annotations

import os
from dataclasses import dataclass

_DEFAULT_DB_PATH = "data/research-os-control.db"
_DEFAULT_OTEL_ENDPOINT = "http://localhost:4318"


@dataclass(frozen=True, slots=True)
class OtelSettings:
    """M15 观测配置面;enabled 默认 off(telemetry fail-open,ADR-0026)。"""

    enabled: bool = False
    endpoint: str = _DEFAULT_OTEL_ENDPOINT
    timeout_seconds: float = 5.0
    sample_ratio: float = 1.0
    header_credential_ref: str | None = None

    @classmethod
    def from_env(cls) -> OtelSettings:
        enabled = os.environ.get("RESEARCHOS_OTEL_ENABLED", "0").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        ref = os.environ.get("RESEARCHOS_OTEL_HEADER_CREDENTIAL_REF", "").strip()
        return cls(
            enabled=enabled,
            endpoint=os.environ.get("RESEARCHOS_OTEL_ENDPOINT", _DEFAULT_OTEL_ENDPOINT),
            timeout_seconds=float(os.environ.get("RESEARCHOS_OTEL_TIMEOUT", "5")),
            sample_ratio=float(os.environ.get("RESEARCHOS_OTEL_SAMPLE_RATIO", "1")),
            header_credential_ref=ref or None,
        )


def _lease_ttl(value: int) -> int:
    """租约 TTL 的取值校验（单列守 `ApiSettings.__init__` 的 50 行门）。"""
    if value < 1:
        raise ValueError("workflow_lease_ttl_seconds must be >= 1")
    return value


class ApiSettings:
    """控制面配置；来自显式构造或环境变量。

    allow_localhost_endpoints：显式开发开关（RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS=1
    放行 localhost/private/link-local 端点探测）；默认关闭保持 fail-closed
    （endpoint_policy.py 默认拒绝，生产不暴露 loopback SSRF 面）。

    agent_runtime：Agent runtime 选择（PLAN-20260919-107 / EC-01）。默认空串 =
    未配置 ⇒ 选择面回落 `fake`（受控 demo 执行体；CI 与离线开发不依赖网络）。
    真实 runtime 必须**显式配置**（`RESEARCHOS_AGENT_RUNTIME`）；非法取值在装配期
    fail-closed（`runtime_support.resolve_runtime_selection`），不静默回退。

    workspace_allow_host_shell：workspace 的 host shell 开关（PLAN-20260919-109 /
    EC-03）。`adapters/openhands/workspace_adapter.build_local_workspace` 在
    `allow_host_shell=False` 时**直接拒绝构造**——这是 AGENTS.md §9 的默认 deny，
    不是可选项。真实 runtime 要创建会话就必须**显式**打开它，因此这里默认
    `False`（deny 姿态不变），只有 `RESEARCHOS_WORKSPACE_ALLOW_HOST_SHELL=1`
    才放行；语义与 `allow_localhost_endpoints` 同口径（显式开发开关）。
    """

    def __init__(  # noqa: PLR0913 - settings surface (explicit env/ctor config)
        self,
        *,
        db_path: str = _DEFAULT_DB_PATH,
        endpoint_timeout_seconds: float = 120.0,
        allow_localhost_endpoints: bool = False,
        #: GOAL-112 EC-04：`authored` 实验的具名安全 profile（应用层不读环境，只收这里传的值）。
        authored_safety_profile: str | None = None,
        database_url: str | None = None,
        artifact_blob_dir: str | None = None,
        workspace_snapshot_root: str | None = None,
        agent_runtime: str = "",
        workspace_allow_host_shell: bool = False,
        experiment_design_source: str | None = None,
        workflow_lease_ttl_seconds: int = 300,
        otel: OtelSettings | None = None,
        environment_probe_network: bool = False,
    ) -> None:
        if not db_path:
            raise ValueError("db_path must not be empty")
        self.db_path = db_path
        self.endpoint_timeout_seconds = endpoint_timeout_seconds
        self.allow_localhost_endpoints = allow_localhost_endpoints
        self.authored_safety_profile = authored_safety_profile
        # PLAN-20260919-107：取值校验归选择面（此处不做静默归一，避免
        # 「配错了但看起来正常」）。
        self.agent_runtime = agent_runtime
        # EC-03：workspace host shell 的显式开发开关（默认 deny 不变）。
        self.workspace_allow_host_shell = workspace_allow_host_shell
        # GOAL-20261026-097 EC-01：沙箱实验的**设计来源**（`None` ⇒ 臂来自装配面，
        # 逐字沿用既有语义；`"plan"` ⇒ 臂从本 run 的计划产物读，机制见
        # `design_from_plan`）。取值校验归 `experiment_support._arms_for`（那里是
        # 唯一解释点，此处不复制一份判定）。
        self.experiment_design_source = experiment_design_source
        # GOAL-097 EC-02：任务租约 TTL（秒；缺省 300 与既有装配逐字一致）。同步路径在会话前
        # 只心跳一次 ⇒ 真实会话常超 300 秒而租约过期（组合根可按会话预算调大）。
        self.workflow_lease_ttl_seconds = _lease_ttl(workflow_lease_ttl_seconds)
        # GOAL-20261220-131 EC-04：环境自检的网络可达性探测**显式开关**（默认关）：
        # 探测会向声明主机发起 TCP 连接，属出网行为 ⇒ 缺省保持默认 deny 姿态；runtime
        # 组合根（from_env）默认打开以便自动自检，测试/离线装配用显式构造得到关闭态。
        self.environment_probe_network = environment_probe_network
        # M14: PostgreSQL DSN (optional) — explicit construct or env
        self.database_url = database_url
        if self.database_url is not None and not self.database_url.strip():
            raise ValueError("database_url must not be empty string")
        # PA-1: ArtifactStore blob root (None → adapter default cwd/.artifacts)
        self.artifact_blob_dir = artifact_blob_dir
        if artifact_blob_dir is not None and not artifact_blob_dir.strip():
            raise ValueError("artifact_blob_dir must not be empty string")
        # PLAN-058: workspace 快照根（None → 控制面不提供快照枚举面：诚实 503，不猜默认路径）。
        self.workspace_snapshot_root = workspace_snapshot_root
        if workspace_snapshot_root is not None and not workspace_snapshot_root.strip():
            raise ValueError("workspace_snapshot_root must not be empty string")
        # M15: telemetry（默认 off；配置错误在装配时回退 Null，不阻断启动）
        self.otel = otel if otel is not None else OtelSettings()

    @property
    def is_postgres(self) -> bool:
        """Whether this settings points at PostgreSQL (vs SQLite file)."""
        effective = self.effective_database_url()
        return effective is not None and effective.startswith("postgresql")

    def effective_database_url(self) -> str | None:
        """Resolved DSN: the explicit `database_url` only.

        PA-1 F6a: the former env fallback (DATABASE_URL/RESEARCHOS_DATABASE_URL/
        POSTGRES_DSN) made explicitly-constructed SQLite settings silently
        switch to the PostgreSQL composition whenever the ambient shell had a
        DSN — non-hermetic tests and surprising behavior. `from_env()` already
        resolves those keys into `database_url`, so the live path is unchanged;
        explicit construction is now explicit config.
        """
        return self.database_url

    @classmethod
    def from_env(cls) -> ApiSettings:
        database_url: str | None = None
        # Same key order as adapters.postgres.db.dsn_from_env (PA-1 intent: the
        # gateway/workflow key leads the canonical chain everywhere, so the
        # control plane can never resolve a different database than the
        # worker/adapters when both keys are present).
        for key in (
            "RESEARCHOS_POSTGRES_DSN",
            "RESEARCHOS_DATABASE_URL",
            "DATABASE_URL",
            "POSTGRES_DSN",
        ):
            val = os.environ.get(key)
            if val and val.strip():
                database_url = val.strip()
                break
        return cls(
            db_path=os.environ.get("RESEARCHOS_DB_PATH", _DEFAULT_DB_PATH),
            endpoint_timeout_seconds=float(os.environ.get("RESEARCHOS_ENDPOINT_TIMEOUT", "120")),
            # GOAL-20261111-112 EC-04：**环境读取在运维边界**（本文件），应用层只收值。
            # 值不在此做真值解析：`authored-experiments-v1` 必须**逐字**相等才放行，
            # 判断本身由 `experiments.script_authority.profile_is_declared` 做（纯谓词）。
            authored_safety_profile=os.environ.get("RESEARCHOS_AUTHORED_SAFETY_PROFILE") or None,
            allow_localhost_endpoints=(
                os.environ.get("RESEARCHOS_ALLOW_LOCALHOST_ENDPOINTS", "0").strip().lower()
                in ("1", "true", "yes", "on")
            ),
            database_url=database_url,
            artifact_blob_dir=os.environ.get("RESEARCHOS_ARTIFACT_BLOB_DIR") or None,
            workspace_snapshot_root=os.environ.get("RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT") or None,
            agent_runtime=os.environ.get("RESEARCHOS_AGENT_RUNTIME", ""),
            workspace_allow_host_shell=(
                os.environ.get("RESEARCHOS_WORKSPACE_ALLOW_HOST_SHELL", "0").strip().lower()
                in ("1", "true", "yes", "on")
            ),
            experiment_design_source=(
                os.environ.get("RESEARCHOS_EXPERIMENT_DESIGN_SOURCE") or None
            ),
            workflow_lease_ttl_seconds=int(
                os.environ.get("RESEARCHOS_WORKFLOW_LEASE_TTL_SECONDS", "300")
            ),
            otel=OtelSettings.from_env(),
            environment_probe_network=(
                os.environ.get("RESEARCHOS_ENVIRONMENT_PROBE_NETWORK", "1").strip().lower()
                in ("1", "true", "yes", "on")
            ),
        )
