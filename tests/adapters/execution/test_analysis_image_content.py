"""GOAL-20261125-117 EC-04：**分析沙盒镜像**的内容判据（真 docker、离线、零模型）。

**它补哪一格**：旗舰实验相此前的镜像就是 `python:3.12-slim`——没有 numpy / pandas /
scipy / matplotlib / h5py ⇒「从数据做一次真实分析」在结构上不可能。本判据钉住三件事，
**每一条都只有真的把容器跑起来才能证明**：

1. **科学栈在场**：五个包可导入且版本**等于 pin**（`UPSTREAM_COMPONENTS.yaml` 里那五个
   精确版本）——版本漂移会让「同一脚本同一读数」失效，所以它必须被断言而不是被相信；
2. **运行期无安装途径**：`python -m pip` **不可用**（装完即卸载包管理器）。容器即便被误配
   成有网络，也没有包管理器可用来装东西；
3. **非 root**：容器里 `id -u` 是 `1000`。

**分析能力真的可用**（同一条判据的第二半）：把出厂分析脚本拷进容器、以 `--network none`
跑一次，断言它产出四个制品（`metrics.json` / `analysis_result.json` / `figure.png` /
`analysis_result.h5`），且 `metrics.json` 的 `n_samples` 与固定 seed 下的样本量一致
（缺失值 1 条被丢掉 ⇒ 191）。**确定性**是镜像与脚本共同的承诺：同一镜像 ⇒ 同一读数。

**边界**：本判据不判「分析结论对不对」（那是统计问题，不是镜像问题），也不碰网络——
`docker run --network none` 是它唯一的执行面。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.requires_docker

ROOT = Path(__file__).resolve().parents[3]  # tests/adapters/execution/ → 仓根
IMAGE = "research-os-analysis:analysis-v1"
SCRIPT = "examples/experiments/analysis_group_comparison.py"


def _pins() -> dict[str, str]:
    """`UPSTREAM_COMPONENTS.yaml` 里登记的五份精确版本（判据不自己写死版本）。"""
    document = yaml.safe_load((ROOT / "UPSTREAM_COMPONENTS.yaml").read_text(encoding="utf-8"))
    for component in document.get("components", []):
        if component.get("id") != "research_os_analysis_image":
            continue
        source = component.get("source") or {}
        return {
            str(key): str(value) for key, value in (source.get("dependency_pins") or {}).items()
        }
    raise AssertionError("UPSTREAM_COMPONENTS.yaml 缺少 research_os_analysis_image 登记")


def _run(command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "run", "--rm", "--network", "none", IMAGE, "sh", "-c", command],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def _image_present() -> bool:
    probe = subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True, text=True, check=False
    )
    return probe.returncode == 0


def test_the_scientific_stack_is_installed_at_the_pinned_versions() -> None:
    """正向：五个包可导入，版本**逐字等于** pin。"""
    if not _image_present():
        pytest.skip(
            f"{IMAGE} 未构建（`docker build -f adapters/execution/sandbox/Dockerfile.analysis`）"
        )
    code = (
        "import json, numpy, pandas, scipy, matplotlib, h5py;"
        "print(json.dumps({'numpy': numpy.__version__, 'pandas': pandas.__version__, "
        "'scipy': scipy.__version__, 'matplotlib': matplotlib.__version__, "
        "'h5py': h5py.__version__}))"
    )
    result = _run(f"python -c {code!r}")
    assert result.returncode == 0, result.stderr
    actual = json.loads(result.stdout.strip().splitlines()[-1])
    assert actual == _pins(), {"actual": actual, "pins": _pins()}


def test_there_is_no_runtime_install_path() -> None:
    """反证：镜像里**没有**包管理器（`pip` 不可用）——有网络也装不了东西。"""
    if not _image_present():
        pytest.skip(f"{IMAGE} 未构建")
    result = _run("python -m pip --version")
    assert result.returncode != 0, result.stdout
    assert "No module named pip" in (result.stderr + result.stdout), result.stderr


def test_the_container_runs_as_a_non_root_user() -> None:
    """边界：容器里 `id -u` 是 1000（非 root 基线）。"""
    if not _image_present():
        pytest.skip(f"{IMAGE} 未构建")
    result = _run("id -u")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "1000", result.stdout


def test_the_analysis_script_produces_its_four_artifacts() -> None:
    """正向（能力面）：分析脚本在镜像里跑通，四个产物齐全、结构读数与 seed 一致。

    **判的是「分析真的发生了」**：样本量 191（3 × 64 − 1 条缺失）与缺失 1 条是**结构性**
    读数，与 seed 一起确定；`p_value` 只断言落在 `[0, 1]`（统计量的取值是可变的，判它的
    具体数值会把「换一次 scipy 小版本」变成假红）。
    """
    if not _image_present():
        pytest.skip(f"{IMAGE} 未构建")
    script = (ROOT / SCRIPT).read_text(encoding="utf-8")
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "-i",
            IMAGE,
            "sh",
            "-c",
            "mkdir -p /workspace && cat > /workspace/analysis.py && cd /workspace && "
            "python analysis.py && ls -1 /workspace && echo '---METRICS---' && "
            "cat /workspace/metrics.json",
        ],
        input=script,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    listing, _, metrics = result.stdout.partition("---METRICS---")
    for name in ("metrics.json", "analysis_result.json", "figure.png", "analysis_result.h5"):
        assert name in listing, (name, listing)
    payload = json.loads(metrics)
    assert payload["n_samples"] == 191, payload  # 3 × 64 − 1 缺失
    assert payload["n_missing"] == 1, payload
    assert 0.0 <= payload["p_value"] <= 1.0, payload
    assert 0.0 <= payload["effect_size"] <= 1.0, payload


_DATA_CSV = chr(10).join([
    "group,value",
    "control,1.0",
    "control,1.2",
    "treatment,5.0",
    "treatment,5.4",
    "placebo,3.0",
    "placebo,3.3",
]) + chr(10)


def _write_data_case(tmp_path: Path) -> None:
    """写入 tiny CSV 与分析脚本（容器只读挂载 `/run-input`）。"""
    (tmp_path / "data.csv").write_text(_DATA_CSV, encoding="utf-8")
    (tmp_path / "analysis.py").write_text(
        (ROOT / SCRIPT).read_text(encoding="utf-8"), encoding="utf-8"
    )


def _run_data_case(tmp_path: Path) -> subprocess.CompletedProcess[str]:
    """在分析镜像里跑一次声明数据路径的脚本（离线、`--network none`）。"""
    host_dir = str(tmp_path).replace(chr(92), "/")
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "-v",
            f"{host_dir}:/run-input:ro",
            "-e",
            "EXPERIMENT_PARAM_DATA_PATH=/workspace/data/data.csv",
            IMAGE,
            "sh",
            "-c",
            "mkdir -p /workspace/data && cp /run-input/data.csv /workspace/data/data.csv && "
            "cp /run-input/analysis.py /workspace/analysis.py && cd /workspace && "
            "python analysis.py && echo '---RESULT---' && cat analysis_result.json",
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def test_the_analysis_script_reads_the_declared_data_artifact(tmp_path: Path) -> None:
    """GOAL-20261215-127 EC-06：声明了 `EXPERIMENT_PARAM_DATA_PATH` ⇒ 读它（指标来自真数据）。

    对照臂（无数据）由上面的 `test_the_analysis_script_produces_its_four_artifacts` 守着：
    `n_samples == 191`。本臂换一份 tiny CSV ⇒ 指标变（样本量 6、均值是 CSV 的值）且
    `analysis_result.json` 的 `data_path` 回声声明的路径。
    """
    if not _image_present():
        pytest.skip(f"{IMAGE} 未构建")
    _write_data_case(tmp_path)
    result = _run_data_case(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "---RESULT---" in result.stdout, result.stdout
    payload = json.loads(result.stdout.split("---RESULT---", 1)[1].strip())
    assert payload["data_path"] == "/workspace/data/data.csv", payload
    assert payload["metrics"]["n_samples"] == 6, payload["metrics"]
    assert payload["metrics"]["mean_treatment"] == 5.2, payload["metrics"]
