"""分析脚本（**出厂白名单**）：在一份确定性数据集上做一次真实统计分析并出一张图。

**它补哪一格**（GOAL-20261125-117 EC-04）：`research-os-analysis` 镜像把 numpy / pandas /
scipy / matplotlib / h5py 烘进去了，而「有没有真的用上」需要一个**在容器里跑得通**的脚本
来证明。本脚本就是那一个：随机生成一份带组的观测（固定 seed ⇒ 同一镜像同一输出），
做描述统计、组间检验（scipy）、线性拟合（numpy），并用 matplotlib 落一张图。

**产物**（写到 `/workspace`，由执行后端收集）：

- `metrics.json`：脚本契约要求的指标（`effect_size` / `p_value` / `r_squared` / 三组均值）；
- `analysis_result.json`：完整读数（含样本量、缺失值、每个组统计量、依赖版本）；
- `figure.png`：matplotlib 产出的图（`Agg` 后端，无显示依赖）；
- `analysis_result.h5`：同一份读数的 h5 版本（证明 h5py 可用）。

**确定性**：`numpy.random.default_rng(20261125)` ⇒ 同一镜像、同一版本、同一输出。
依赖版本写进 `analysis_result.json` —— 换镜像时读数会变，那是**可见**的，不是静默漂移。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

SEED = 20261125
GROUPS = ("control", "treatment", "placebo")
SAMPLES_PER_GROUP = 64
OUT = Path("/workspace") if Path("/workspace").is_dir() else Path(".")


def _observations() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    frames = []
    for index, name in enumerate(GROUPS):
        # 三组均值不同（treatment 最高）⇒ 组间检验应当显著；方差相同。
        values = rng.normal(loc=10.0 + index, scale=1.5, size=SAMPLES_PER_GROUP)
        frames.append(pd.DataFrame({"group": name, "value": values}))
    frame = pd.concat(frames, ignore_index=True)
    # 一行缺失值：让「缺失处理」成为一个可读的读数而不是假设。
    frame.loc[3, "value"] = np.nan
    return frame


def _fit(frame: pd.DataFrame) -> tuple[float, float, float]:
    clean = frame.dropna()
    groups = [clean.loc[clean["group"] == name, "value"].to_numpy() for name in GROUPS]
    f_stat, p_value = stats.f_oneway(*groups)
    means = np.array([float(item.mean()) for item in groups])
    grand = float(clean["value"].mean())
    between = float(sum(len(item) * (item.mean() - grand) ** 2 for item in groups))
    within = float(sum(((item - item.mean()) ** 2).sum() for item in groups))
    effect = between / (between + within) if between + within else 0.0
    x = np.arange(len(groups), dtype=float)
    slope, intercept = np.polyfit(x, means, 1) if len(groups) > 1 else (0.0, grand)
    predicted = slope * x + intercept
    ss_res = float(((means - predicted) ** 2).sum())
    ss_tot = float(((means - means.mean()) ** 2).sum())
    r_squared = 1.0 - ss_res / ss_tot if ss_tot else 0.0
    del f_stat  # 统计量本身不是合约声明的指标；p 值与效应量才是
    return float(p_value), float(effect), float(r_squared)


def _figure(frame: pd.DataFrame) -> None:
    clean = frame.dropna()
    figure, axes = plt.subplots(figsize=(6, 4), dpi=120)
    axes.boxplot(
        [clean.loc[clean["group"] == name, "value"] for name in GROUPS], tick_labels=GROUPS
    )
    axes.set_ylabel("observed value")
    axes.set_title("Analysis sandbox: group distributions")
    figure.tight_layout()
    figure.savefig(OUT / "figure.png")
    plt.close(figure)


def main(argv: list[str] | None = None) -> int:
    del argv
    frame = _observations()
    p_value, effect, r_squared = _fit(frame)
    clean = frame.dropna()
    metrics = {
        "p_value": round(p_value, 6),
        "effect_size": round(effect, 6),
        "r_squared": round(r_squared, 6),
        "n_samples": int(len(clean)),
        "n_missing": int(frame["value"].isna().sum()),
        "mean_control": round(float(clean.loc[clean["group"] == "control", "value"].mean()), 6),
        "mean_treatment": round(float(clean.loc[clean["group"] == "treatment", "value"].mean()), 6),
        "mean_placebo": round(float(clean.loc[clean["group"] == "placebo", "value"].mean()), 6),
    }
    _figure(frame)
    result = {
        "seed": SEED,
        "groups": list(GROUPS),
        "samples_per_group": SAMPLES_PER_GROUP,
        "metrics": metrics,
        "stack": {
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": __import__("scipy").__version__,
            "matplotlib": matplotlib.__version__,
            "h5py": h5py.__version__,
        },
    }
    (OUT / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True), encoding="utf-8"
    )
    (OUT / "analysis_result.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
    )
    with h5py.File(OUT / "analysis_result.h5", "w") as handle:
        handle.create_dataset("seed", data=SEED)
        for key, value in metrics.items():
            handle.create_dataset(f"metrics/{key}", data=float(value))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
