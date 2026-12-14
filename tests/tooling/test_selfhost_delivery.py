"""GOAL-20261214-125 EC-04a/04b/05 的结构判据：自托管交付面。

**它补的是哪一格**：这两处阻断（api 无出网、workspace 不可写）此前**没有任何判据**——
验证栈刻意 internal-only，而「自托管」当时并不存在。本文件守三组结构事实：

1. **出网是专用的一条腿**（EC-04a）：`api` 挂 `research_egress`（masquerade **开**），
   其余服务不挂；`api` 不发布端口；验证栈的默认安全声明**未被修改**。
2. **workspace 是可写的卷**（EC-04b）：`api` 把 `research_os_workspaces` 挂到
   `RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT` 的值上，且该变量是代码真正读的那个名字
   （从 `services/api/workspace_wiring.py` 的常量读出来对拍，不写死第二份）。
3. **安装器与模板**（EC-05）：脚本幂等（存在则不覆盖）、必填键齐全（含此前漏掉的
   控制面 token）、模板不含真值。

行为面（容器内 HTTPS 通 / 写面成功 / 重启持久 / 令牌 401→201）由 `scratch/` 的实跑
证据承担；本文件只判「这些行为所依赖的结构不会悄悄消失」。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

import yaml

ROOT = Path(__file__).resolve().parents[2]
SELFHOST = ROOT / "infra" / "compose" / "selfhost.yaml"
VALIDATION = ROOT / "infra" / "compose" / "research-validation.yaml"
INSTALL = ROOT / "infra" / "selfhost" / "install.sh"
ENV_TEMPLATE = ROOT / ".env.selfhost.example"
WORKSPACE_WIRING = ROOT / "services" / "api" / "workspace_wiring.py"
README = ROOT / "README.md"

#: 只有这一个服务需要出网（模型请求）。worker 与 console 走内网。
EGRESS_SERVICES = {"api"}
#: 只发布端口的服务（全部 loopback）。
PUBLISHERS = {"host-proxy"}


def _yaml(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load(path.read_text(encoding="utf-8")))


def _selfhost() -> dict[str, Any]:
    return _yaml(SELFHOST)


def _networks(service: dict[str, Any]) -> set[str]:
    raw = service.get("networks", [])
    assert isinstance(raw, list)
    return {str(item) for item in raw}


def test_the_selfhost_compose_and_installer_exist() -> None:
    missing = [
        path.relative_to(ROOT).as_posix()
        for path in (SELFHOST, INSTALL, ENV_TEMPLATE, WORKSPACE_WIRING)
        if not path.is_file()
    ]
    assert missing == []


def test_egress_is_a_dedicated_network_for_the_api_only() -> None:
    compose = _selfhost()
    networks = compose["networks"]
    egress = networks["research_egress"]
    assert egress["driver"] == "bridge"
    assert egress["driver_opts"]["com.docker.network.bridge.enable_ip_masquerade"] == "true"

    attached = {
        name
        for name, service in compose["services"].items()
        if "research_egress" in _networks(service)
    }
    assert attached == EGRESS_SERVICES, attached
    # api 同时保留内网腿（postgres / otel / console 都在内网）。
    assert "research_internal" in _networks(compose["services"]["api"])


def test_the_validation_stack_security_defaults_are_untouched() -> None:
    """EC-04a 的明文约束：新建网络，**不改**验证栈的 internal-only + 关 masquerade。"""
    validation = _yaml(VALIDATION)
    assert validation["networks"]["research_internal"]["internal"] is True
    edge = validation["networks"]["research_edge"]["driver_opts"]
    assert edge["com.docker.network.bridge.enable_ip_masquerade"] == "false"
    # 验证栈里的 api 仍然只挂内网（它不该被本轮改动影响）。
    assert _networks(validation["services"]["api"]) == {"research_internal"}


def test_api_publishes_no_port_and_only_the_proxy_binds_loopback() -> None:
    compose = _selfhost()
    services = compose["services"]
    publishers = {name for name, service in services.items() if "ports" in service}
    assert publishers == PUBLISHERS, publishers
    for published in services["host-proxy"]["ports"]:
        assert str(published).startswith("127.0.0.1:"), published


def test_workspace_volume_is_mounted_at_the_variable_the_code_reads() -> None:
    compose = _selfhost()
    api = compose["services"]["api"]
    environment = api["environment"]
    root = environment["RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT"]
    assert isinstance(root, str) and root.startswith("/")

    mounts = [str(item) for item in api["volumes"]]
    assert f"research_os_workspaces:{root}" in mounts, mounts
    assert "research_os_workspaces" in compose["volumes"]

    # 变量名逐个对拍：代码读的常量必须就是 compose 里写的那个名字。
    source = WORKSPACE_WIRING.read_text(encoding="utf-8")
    declared = re.search(r'WORKSPACE_ROOT_ENV = "([A-Z_]+)"', source)
    assert declared is not None, "workspace_wiring 没有声明根变量"
    assert declared.group(1) == "RESEARCHOS_WORKSPACE_SNAPSHOT_ROOT"


def test_workspace_root_has_exactly_one_source_of_truth() -> None:
    """会话根与快照根必须是**同一个**变量：赋给 allocator 的根不能是另一条常量。"""
    source = WORKSPACE_WIRING.read_text(encoding="utf-8")
    assert "root = session_workspace_root(settings)" in source
    assert "SessionWorkspaceAllocator(backend, root=root)" in source
    # 反证：旧的「两处各写一份常量」形态必须已经不在了。
    assert "SessionWorkspaceAllocator(backend, root=SESSION_WORKSPACE_ROOT)" not in source


def test_installer_is_idempotent_by_structure() -> None:
    """幂等不是形容词：脚本里必须有「已存在 ⇒ 不覆盖」的分支，且写文件是原子替换。"""
    source = INSTALL.read_text(encoding="utf-8")
    assert "existing ${ENV_FILE} kept as-is" in source
    assert 'chmod 600 "${ENV_FILE}"' in source
    assert 'mv "${ENV_FILE}.new" "${ENV_FILE}"' in source
    # 必填键（含此前 `.env.example` 漏掉的控制面 token）。
    for key in (
        "RESEARCHOS_CONTROL_PLANE_TOKEN",
        "LLM_MAIN_KEY",
        "RESEARCHOS_POSTGRES_PASSWORD",
        "WORKER_ENROLLMENT_SECRET",
    ):
        assert key in source, key
    # dry-run 必须在写文件之前退出（否则「预演」会留下半成品）。
    dry_run_exit = source.index('if [ "${DRY_RUN}" -eq 1 ]; then')
    write_step = source.index('say "== writing ${ENV_FILE} =="')
    assert dry_run_exit < write_step


def test_installer_fails_loudly_and_reuses_its_own_ports() -> None:
    """三条实测缺陷的机械形态（都是「看起来成功」的假绿）：

    ① `up` 失败必须非零退出（早先退出 0 并照样打印 `Research OS is up`）；
    ② 端口检查读**配置值**而不是硬编码缺省（PG 配成 25432 时不该去查 15432）；
    ③ 幂等重跑时本栈自己占着的端口不算冲突（早先第二次运行必然 exit 1）。
    """
    source = INSTALL.read_text(encoding="utf-8")
    assert 'if ! docker compose --project-directory . --env-file "${ENV_FILE}"' in source
    assert "exit 1" in source  # fail() 的形态
    assert "configured_port" in source and "PORT_KEYS" in source
    assert "stack_port_is_ours" in source
    # 反证：把「本栈占用」当成冲突的分支不该再单独存在。
    assert 'if [ "${ours}" -eq 1 ]; then' in source


def test_env_template_carries_no_real_value() -> None:
    for line in ENV_TEMPLATE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, _, value = stripped.partition("=")
        assert key.isupper() or "_" in key, stripped
        # 模板里只允许空值或显式占位；不许出现看起来像凭据的长串。
        assert value in {"", "local", "8000", "5173", "15432", "4318", "false"}, (key, value)


def test_readme_documents_the_install_flow_and_the_boundaries() -> None:
    text = README.read_text(encoding="utf-8")
    for required in (
        "infra/selfhost/install.sh",
        "RESEARCHOS_CONTROL_PLANE_TOKEN",
        "LLM_MAIN_KEY",
        "127.0.0.1",
        "docker inspect",
        "AGPL",
        "docker.sock",
    ):
        assert required in text, required
