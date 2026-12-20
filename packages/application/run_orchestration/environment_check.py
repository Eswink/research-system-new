"""环境自检（GOAL-20261220-131 EC-04）：宿主 / GPU / 网络读数 → 冻结事实与提示词槽位。

**它补哪一格**：此前只有 worker 侧 GPU probe 与模型端点连通探测；无宿主内存 / 磁盘 /
CPU / GPU 显存 / 外网可达性探测，也无镜像源回退。

**形态（应用层纯函数 + adapter 读口）**：

- 纯函数 `build_environment_snapshot(reader, hosts)`：把读口（`read_environment`）的
  读数投影成稳定 JSON 载荷（含 `captured_at` 与 `source`）；读口缺失或字段缺失 ⇒
  **点名理由**，不写死、不编造（`gpu.status=NOT_APPLICABLE` 带理由）；
- 确定性：内存 / 磁盘 / CPU / GPU 值来自 reader（adapter 真实读数），不在应用层写常量；
- 提示词槽位：`environment_prompt(view)` 渲染「HOST ENVIRONMENT」段（缺省 `None` ⇒
  提示词逐字节不变）；
- 镜像回退：`mirror_decision(snapshot, mirrors)` —— 外网不可达且声明了镜像源 ⇒ 返回
  镜像基址（`status="mirror"`，标注所用源）；无外网无镜像 ⇒ `status="unreachable"` 点名。
  它不新增白名单外访问：镜像基址只能在声明的 `mirror_hosts` 内（`EndpointUrlPolicy` /
  `network_domains` 同源校验由调用方做）。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

#: 提示词槽位标题（**逐字**；判据按它定位）。
ENVIRONMENT_SECTION_TITLE = "HOST ENVIRONMENT (fresh self-check snapshot for this run)"

#: 默认探测主机集合（声明主机；与 EC-04 措辞同源）。
DEFAULT_PROBE_HOSTS: tuple[str, ...] = (
    "arxiv.org",
    "export.arxiv.org",
    "www.ebi.ac.uk",
    "eutils.ncbi.nlm.nih.gov",
)


@dataclass(frozen=True, slots=True)
class EnvironmentView:
    """一次环境自检的稳定视图（进提示词 / 读面）。"""

    host: dict[str, Any] = field(default_factory=dict)
    gpu: dict[str, Any] = field(default_factory=dict)
    network: tuple[dict[str, Any], ...] = ()
    captured_at: str | None = None
    reason: str | None = None

    @property
    def online(self) -> bool | None:
        """任一探测主机可达 ⇒ `True`；全部不可达 ⇒ `False`；未探测 ⇒ `None`。"""
        if not self.network:
            return None
        return any(bool(item.get("reachable")) for item in self.network)

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": "environment-probe-v1",
            "host": dict(self.host),
            "gpu": dict(self.gpu),
            "network": [dict(item) for item in self.network],
            "online": self.online,
            "captured_at": self.captured_at,
            "reason": self.reason,
        }


def build_environment_snapshot(
    reader: Callable[..., Mapping[str, Any]] | None,
    *,
    hosts: Iterable[str] = DEFAULT_PROBE_HOSTS,
    captured_at: str | None = None,
    disk_path: str | None = None,
) -> EnvironmentView:
    """读口（adapter `read_environment`）→ `EnvironmentView`（缺项点名，不编造）。"""
    if reader is None:
        return EnvironmentView(
            host={},
            gpu={"status": "UNKNOWN", "reason": "no environment reader wired"},
            network=(),
            captured_at=captured_at,
            reason="no environment reader wired",
        )
    try:
        raw = reader(hosts=tuple(hosts), disk_path=disk_path)
    except Exception as error:  # noqa: BLE001 - 探测失败 ⇒ 点名，不伪造读数
        return EnvironmentView(
            host={},
            gpu={"status": "UNKNOWN", "reason": f"probe failed: {type(error).__name__}"},
            network=(),
            captured_at=captured_at,
            reason=f"environment probe failed: {type(error).__name__}",
        )
    host = dict(raw.get("host") or {}) if isinstance(raw, Mapping) else {}
    gpu = dict(raw.get("gpu") or {}) if isinstance(raw, Mapping) else {}
    network = (
        tuple(dict(item) for item in (raw.get("network") or []) if isinstance(item, Mapping))
        if isinstance(raw, Mapping)
        else ()
    )
    if not gpu:
        gpu = {"status": "NOT_APPLICABLE", "reason": "no GPU section reported"}
    if "status" not in gpu:
        gpu["status"] = "PRESENT" if gpu.get("model") else "NOT_APPLICABLE"
    return EnvironmentView(
        host=host,
        gpu=gpu,
        network=network,
        captured_at=captured_at,
        reason=None if host else "host section is empty",
    )


def environment_prompt(view: EnvironmentView | None) -> str:
    """`EnvironmentView` → **HOST ENVIRONMENT** 提示词段（缺省 / 空视图 ⇒ 空串）。"""
    if view is None:
        return ""
    if not view.host and not view.gpu and not view.network:
        return ""
    lines = [ENVIRONMENT_SECTION_TITLE, ""]
    host = view.host
    if host:
        lines.append(
            f"- host: platform={host.get('platform')} cpu_count={host.get('cpu_count')} "
            f"memory_total={host.get('memory_total_bytes')} "
            f"memory_available={host.get('memory_available_bytes')} "
            f"disk_total={host.get('disk_total_bytes')} "
            f"disk_available={host.get('disk_available_bytes')}"
        )
    gpu = view.gpu
    if gpu:
        status = gpu.get("status")
        if status == "PRESENT":
            lines.append(
                f"- gpu: model={gpu.get('model')} memory_total={gpu.get('memory_total_bytes')}"
            )
        else:
            lines.append(f"- gpu: {status} ({gpu.get('reason')})")
    for item in view.network:
        reachable = "reachable" if item.get("reachable") else "unreachable"
        suffix = f" ({item.get('reason')})" if item.get("reason") else ""
        lines.append(f"- network {item.get('host')}: {reachable}{suffix}")
    if view.reason:
        lines.append(f"- note: {view.reason}")
    lines.append("")
    return "\n".join(lines)


def mirror_decision(
    view: EnvironmentView,
    mirrors: Mapping[str, str],
) -> dict[str, Any]:
    """外网可达性 → 镜像回退决策（不新增白名单外访问）。

    - `view.online is True` ⇒ `status="online"`（不需要镜像）；
    - `view.online is not True` 且声明了镜像 ⇒ `status="mirror"`，`base_url = mirrors[...]`
      （取声明顺序第一项），并**标注所用源**；
    - 无外网且无镜像 ⇒ `status="unreachable"`，点名理由（不伪装成功）。
    """
    if view.online is True:
        return {"status": "online", "base_url": None, "mirror_source": None}
    if mirrors:
        source, base_url = next(iter(mirrors.items()))
        return {
            "status": "mirror",
            "base_url": str(base_url),
            "mirror_source": str(source),
            "note": (
                f"public egress unreachable; using declared mirror source {source!r} ({base_url})"
            ),
        }
    return {
        "status": "unreachable",
        "base_url": None,
        "mirror_source": None,
        "note": "public egress unreachable and no mirror source is declared (named, not faked)",
    }


#: 已写 `environment_probe` 的 run（进程内一次性；同 run 重入不重复覆盖）。
_ENVIRONMENT_PROBE_WRITTEN: set[str] = set()


def record_environment_probe(deps: Any, context: Any) -> None:
    """把本次环境自检作为制品冻结进 canonical（只写一次；缺省 `None` ⇒ 不写）。

    读数来自 `context.environment`；缺省 `None` ⇒ 既有行为逐字节不变。制品 id
    `{run_id}:environment_probe`，写失败不阻断既有链（读面缺项可点名）。
    """
    view = getattr(context, "environment", None)
    artifacts = getattr(deps, "artifacts", None)
    run_id = context.run.id.value
    if view is None or artifacts is None or run_id in _ENVIRONMENT_PROBE_WRITTEN:
        return
    import json as _json

    from packages.domain.artifacts import Artifact
    from packages.domain.core import Digest, Timestamp
    from packages.domain.enums import ArtifactState

    payload = view.payload()
    payload["run_id"] = run_id
    payload["captured_at"] = payload.get("captured_at") or Timestamp.now().value.isoformat()
    content = _json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    artifact = Artifact(
        id=f"{run_id}:environment_probe",
        digest=Digest.of_bytes(content),
        size_bytes=len(content),
        media_type="application/json",
        storage_uri=None,
        created_by="system:environment-probe",
        source_refs=[f"run:{run_id}"],
        classification="environment_probe",
    )
    try:
        artifacts.put(artifact, content)
        artifacts.mark(artifact.id, ArtifactState.VERIFIED)
    except Exception:  # noqa: BLE001 - 写失败不阻断既有链（读面缺项可点名）
        return
    _ENVIRONMENT_PROBE_WRITTEN.add(run_id)


__all__ = [
    "_ENVIRONMENT_PROBE_WRITTEN",
    "DEFAULT_PROBE_HOSTS",
    "ENVIRONMENT_SECTION_TITLE",
    "EnvironmentView",
    "build_environment_snapshot",
    "environment_prompt",
    "mirror_decision",
    "record_environment_probe",
]
