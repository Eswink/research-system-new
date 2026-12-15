"""GOAL-120 EC-02 的真实沙箱取证：`code.execute` 在容器里跑脚本、且边界成立（requires_docker）。

**受判面是产品链**：`CodeExecProvider` → `DockerExecutionBackend` → 真实容器。
四项取证（对应 EC 的 verify）：

1. 脚本在沙箱镜像里真的跑起来，stdout 落 artifact（内容可读、退出码 0）；
2. `network none`：容器内的外网连接失败（脚本自己捕获并印出结论）；
3. 宿主路径不可见：工作区外的宿主文件在容器里不存在；
4. 超时被杀：超时请求返回 `TIMED_OUT`（不是挂死）。

Docker 不可用 / 镜像缺失时按既有 `requires_docker` 约定跳过（离线 CI 由
`tests/application/test_session_exec_tool.py` 的替身后端覆盖同语义）。
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import docker
import pytest
from docker.errors import ImageNotFound

from adapters.execution.code_exec_provider import CodeExecProvider
from adapters.execution.docker_backend import DockerExecutionBackend
from adapters.fakes.artifact_store import FakeArtifactStore
from adapters.openhands.session_tool_invocation import SessionToolSpec, make_tool_invoker
from adapters.workspace.file_backend import FileWorkspaceBackend
from packages.application.ports.policy_evaluator import PolicyEvaluation, PolicyRequest
from packages.application.workspace.session_workspaces import SessionWorkspaceAllocator
from packages.domain.enums import EffectClass, PolicyDecision, ProviderType, TrustLevel
from packages.domain.tools import ToolProviderSpec

pytestmark = pytest.mark.requires_docker

IMAGE_TAG = "research-os-sandbox:m9-test"
_SANDBOX_DIR = Path(__file__).resolve().parents[2] / "adapters" / "execution" / "sandbox"
_SPEC = ToolProviderSpec(
    id="code_exec",
    kind=ProviderType.NATIVE,
    trust_level=TrustLevel.BUILT_IN,
    capabilities=["code.execute"],
    effect_class=EffectClass.EXECUTE,
)


class _Policy:
    def evaluate(self, request: PolicyRequest) -> PolicyEvaluation:
        return PolicyEvaluation(
            decision=PolicyDecision.ALLOW_WITH_CONSTRAINTS,
            constraints={"sandbox_required": True, "max_seconds": 1800},
        )


class _SharedBackend:
    """模块级后端不许被单个 provider 关闭（close 是 no-op 代理）。"""

    def __init__(self, backend: DockerExecutionBackend) -> None:
        self._backend = backend

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        return self._backend.execute(*args, **kwargs)

    def close(self) -> None:
        return None


@pytest.fixture(scope="module")
def backend() -> _SharedBackend:
    client = docker.from_env()
    try:
        client.ping()
    except Exception:
        pytest.skip("docker daemon unavailable")
    try:
        client.images.get(IMAGE_TAG)
    except ImageNotFound:
        client.images.build(path=str(_SANDBOX_DIR), tag=IMAGE_TAG)
    return _SharedBackend(DockerExecutionBackend(image=IMAGE_TAG))


def _harness(tmp_path: Path, backend: _SharedBackend) -> tuple[Any, Any, Any]:
    store = FakeArtifactStore()
    root = tmp_path / "ws"
    allocator = SessionWorkspaceAllocator(FileWorkspaceBackend(root), root=root)
    entry = allocator.acquire("agent-exec")
    allocator.bind_runtime_session(session_id="sess-docker", lease=entry.lease, root=entry.root)
    provider = CodeExecProvider(allocator, store, backend_factory=lambda: backend)
    invoker = make_tool_invoker(
        SessionToolSpec(provider_id="code_exec", tool_id="code_execute", capability="code.execute"),
        providers={"code_exec": provider},
        provider_specs={"code_exec": _SPEC},
        artifacts=store,
        policy=_Policy(),
        actor="agent:executor",
    )
    conversation = SimpleNamespace(
        id="sess-docker", workspace=SimpleNamespace(working_dir=entry.root)
    )
    return invoker, store, (allocator, entry, conversation)


def _summary(text: str) -> dict[str, Any]:
    from typing import cast

    return cast("dict[str, Any]", json.loads(text))


def _stdout(store: Any, payload: dict[str, Any]) -> bytes:
    from typing import cast

    return cast("bytes", store.get(payload["stdout"]["artifact_id"]))


def test_a_script_runs_in_the_sandbox_and_stdout_is_an_artifact(
    tmp_path: Path, backend: Any
) -> None:
    invoker, store, (allocator, entry, conversation) = _harness(tmp_path, backend)
    allocator.backend.write_file(entry.lease, "code/probe.py", b"print('SANDBOX-OK')\n")
    payload = _summary(invoker({"argv": ["python", "/workspace/code/probe.py"]}, conversation))
    assert payload["status"] == "SUCCEEDED", payload
    assert payload["exit_code"] == 0
    assert b"SANDBOX-OK" in _stdout(store, payload)


def test_the_container_has_no_network(tmp_path: Path, backend: Any) -> None:
    script = (
        "import socket\n"
        "try:\n"
        "    socket.create_connection(('1.1.1.1', 80), timeout=2)\n"
        "    print('NETWORK-REACHABLE')\n"
        "except OSError:\n"
        "    print('NETWORK-BLOCKED')\n"
    )
    invoker, store, (allocator, entry, conversation) = _harness(tmp_path, backend)
    allocator.backend.write_file(entry.lease, "code/net.py", script.encode())
    payload = _summary(invoker({"argv": ["python", "/workspace/code/net.py"]}, conversation))
    assert payload["status"] == "SUCCEEDED", payload
    assert b"NETWORK-BLOCKED" in _stdout(store, payload)


def test_a_host_path_is_not_visible_inside_the_container(tmp_path: Path, backend: Any) -> None:
    secret = tmp_path / "host_secret.txt"
    secret.write_text("host-only", encoding="utf-8")
    host_path = str(secret).replace("\\", "/")
    script = (
        "try:\n"
        f"    open({host_path!r}).read()\n"
        "    print('HOST-VISIBLE')\n"
        "except OSError:\n"
        "    print('HOST-INVISIBLE')\n"
    )
    invoker, store, (allocator, entry, conversation) = _harness(tmp_path, backend)
    allocator.backend.write_file(entry.lease, "code/host.py", script.encode())
    payload = _summary(invoker({"argv": ["python", "/workspace/code/host.py"]}, conversation))
    assert payload["status"] == "SUCCEEDED", payload
    assert b"HOST-INVISIBLE" in _stdout(store, payload)


def test_an_overrunning_command_is_killed(tmp_path: Path, backend: Any) -> None:
    invoker, _store, (_allocator, _entry, conversation) = _harness(tmp_path, backend)
    payload = _summary(
        invoker(
            {"argv": ["python", "-c", "import time; time.sleep(30)"], "timeout_seconds": 2},
            conversation,
        )
    )
    assert payload["status"] == "TIMED_OUT", payload


def _interrupt_harness(tmp_path: Path, backend: Any, state: dict[str, str]) -> Any:
    """带 run state reader 的会话工具夹具（pause 探针读 `state["v"]`）。"""
    from adapters.openhands.session_tool_invocation import (
        make_tool_invoker,
        register_conversation_run,
    )

    store = FakeArtifactStore()
    root = tmp_path / "ws"
    allocator = SessionWorkspaceAllocator(FileWorkspaceBackend(root), root=root)
    entry = allocator.acquire("agent-exec")
    allocator.bind_runtime_session(session_id="sess-docker", lease=entry.lease, root=entry.root)
    provider = CodeExecProvider(
        allocator,
        store,
        backend_factory=lambda: backend,
        run_state_reader=lambda run_id: state["v"],
    )
    invoker = make_tool_invoker(
        SessionToolSpec(provider_id="code_exec", tool_id="code_execute", capability="code.execute"),
        providers={"code_exec": provider},
        provider_specs={"code_exec": _SPEC},
        artifacts=store,
        policy=_Policy(),
        actor="agent:executor",
    )
    conversation = SimpleNamespace(
        id="sess-docker", workspace=SimpleNamespace(working_dir=entry.root)
    )
    register_conversation_run(str(conversation.id), "run-interrupt-e2e")
    return invoker, conversation, allocator


def test_a_paused_run_kills_the_inflight_container_within_a_poll_period(
    tmp_path: Path, backend: Any
) -> None:
    """GOAL-20261215-127 EC-10：pause 打断 60s 容器在一个轮询周期内结束且无孤儿容器。"""
    import threading
    import time

    from packages.domain.run_state import ResearchRunState

    state = {"v": ResearchRunState.State.RUNNING}
    invoker, conversation, allocator = _interrupt_harness(tmp_path, backend, state)

    def pause() -> None:
        time.sleep(1.0)
        state["v"] = ResearchRunState.State.PAUSED

    thread = threading.Thread(target=pause)
    thread.start()
    started = time.monotonic()
    try:
        payload = _summary(
            invoker(
                {"argv": ["python", "-c", "import time; time.sleep(60)"], "timeout_seconds": 600},
                conversation,
            )
        )
    finally:
        thread.join()
    elapsed = time.monotonic() - started
    assert payload["status"] == "CANCELLED", payload
    assert payload["interrupted"] is True
    assert payload["interrupt_reason"] == ResearchRunState.State.PAUSED
    assert elapsed < 10.0, f"暂停必须一个轮询周期内结束，实测 {elapsed:.1f}s"
    assert allocator.for_session("sess-docker") is None, "打断 ⇒ 租约撤销"
    remaining = docker.from_env().containers.list(filters={"name": "research-os-exec"})
    assert remaining == [], f"residual containers: {[item.name for item in remaining]}"
