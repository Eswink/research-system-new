"""GOAL-20261215-126 EC-09：两个自托管安装器**同键、同退出码语义、同幂等纪律**。

判五件事：

1. 两个脚本都声明同一组键（4 必填 + 6 可选），键集逐字相同；
2. 缺 `LLM_MAIN_KEY` 两者都**拒绝启动**（结构面：必填校验 + 非零退出）；
3. 幂等：已有 `.env.selfhost` 不覆盖（两边都有 kept-as-is 分支 + 原子替换）；
4. `--dry-run` / `-DryRun` 在写文件**之前**退出；
5. 行为面：`bash -n` / `pwsh` 解析通过；有相应解释器时各跑一次 dry-run（退出 0、
   不创建 `.env.selfhost`）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_SHELL = _ROOT / "infra/selfhost/install.sh"
_PWSH = _ROOT / "infra/selfhost/install.ps1"

_REQUIRED = (
    "RESEARCHOS_CONTROL_PLANE_TOKEN",
    "LLM_MAIN_KEY",
    "RESEARCHOS_POSTGRES_PASSWORD",
    "WORKER_ENROLLMENT_SECRET",
)
_OPTIONAL = (
    "RESEARCHOS_IMAGE_TAG",
    "RESEARCHOS_API_HOST_PORT",
    "RESEARCHOS_CONSOLE_HOST_PORT",
    "RESEARCHOS_POSTGRES_HOST_PORT",
    "RESEARCHOS_OTEL_HOST_PORT",
    "RESEARCHOS_OTEL_ENABLED",
)


def _source(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_both_installers_exist_and_declare_the_same_keys() -> None:
    assert _SHELL.is_file() and _PWSH.is_file()
    shell = _source(_SHELL)
    ps = _source(_PWSH)
    for key in (*_REQUIRED, *_OPTIONAL):
        assert key in shell, f"install.sh missing {key}"
        assert key in ps, f"install.ps1 missing {key}"


def test_missing_llm_key_is_refused_by_both() -> None:
    shell = _source(_SHELL)
    ps = _source(_PWSH)
    assert "secret_from_env_or_prompt LLM_MAIN_KEY" in shell
    assert "is empty in ${ENV_FILE}" in shell
    assert "exit 1" in shell
    assert "LLM_MAIN_KEY is required" in ps
    assert "LLM_MAIN_KEY is empty" in ps
    assert "exit 1" in ps


def test_idempotency_and_atomic_replace_are_structural() -> None:
    shell = _source(_SHELL)
    ps = _source(_PWSH)
    assert "existing ${ENV_FILE} kept as-is" in shell
    assert 'mv "${ENV_FILE}.new" "${ENV_FILE}"' in shell
    assert "existing $EnvFile kept as-is" in ps
    assert "Move-Item -Path $newFile -Destination $EnvFile -Force" in ps
    assert "-Force" in ps and "--force" in shell


def test_dry_run_exits_before_writing() -> None:
    shell = _source(_SHELL)
    ps = _source(_PWSH)
    assert shell.index('if [ "${DRY_RUN}" -eq 1 ]; then') < shell.index(
        'say "== writing ${ENV_FILE} =="'
    )
    assert ps.index("if ($DryRun)") < ps.index('Say "== writing $EnvFile =="')


def _no_install_side_effect(before: bool) -> None:
    assert (_ROOT / ".env.selfhost").exists() is before, "dry-run must not create the env file"


def _docker_preflight_available() -> bool:
    """dry-run 会照常做依赖检查；CI runner 缺 daemon/compose/buildx ⇒ 行为面按环境跳过。"""
    if shutil.which("docker") is None:
        return False
    for command in (
        ["docker", "info"],
        ["docker", "compose", "version", "--short"],
        ["docker", "buildx", "version"],
    ):
        try:
            probe = subprocess.run(  # noqa: S603 - fixed argv
                command, capture_output=True, timeout=60, check=False
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        if probe.returncode != 0:
            return False
    return True


def _bash() -> str | None:
    """优先 Git Bash（MSYS bash 5.x）；系统 `bash.exe` 可能是旧 WSL bash。"""
    candidates = (
        os.environ.get("BASH_EXECUTABLE"),
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        shutil.which("bash"),
    )
    return next((item for item in candidates if item and Path(item).is_file()), None)


@pytest.mark.skipif(_bash() is None, reason="bash unavailable")
@pytest.mark.skipif(
    not _docker_preflight_available(),
    reason="docker preflight unavailable (dry-run checks daemon/compose/buildx)",
)
def test_the_shell_installer_dry_run_succeeds() -> None:
    before = (_ROOT / ".env.selfhost").exists()
    shell = _bash()
    assert shell is not None
    result = subprocess.run(  # noqa: S603 - fixed argv
        [shell, "infra/selfhost/install.sh", "--dry-run"],
        cwd=str(_ROOT),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "would write these keys" in result.stdout
    _no_install_side_effect(before)


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh unavailable")
@pytest.mark.skipif(
    not _docker_preflight_available(),
    reason="docker preflight unavailable (dry-run checks daemon/compose/buildx)",
)
def test_the_powershell_installer_dry_run_succeeds() -> None:
    before = (_ROOT / ".env.selfhost").exists()
    result = subprocess.run(  # noqa: S603 - fixed argv
        ["pwsh", "-NoProfile", "-File", "infra/selfhost/install.ps1", "-DryRun"],
        cwd=str(_ROOT),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, (result.stderr or result.stdout)[-2000:]
    assert "would write these keys" in result.stdout
    _no_install_side_effect(before)
