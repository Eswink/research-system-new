"""GOAL-20261120-116 的产品面断言集（收口验证器的另一半）。

**本轮交付的是「外部读数」**：PRD 单一权威 + RCB 适配器 + 两次读数。三件事实各自可复核：

1. **PRD 是单一权威**：`docs/product/PRD.md` 在树、被 `docs/INDEX.md` 登记、
   `docs/PRODUCT.md` 顶部有指针（旧文档未被删）；
2. **RCB 适配器在树且判据在**：`tools/rcb_agent.py` +
   `tests/benchmarks/test_rcb_agent_contract.py`；
3. **两次读数的证据 JSON 在**（基线 0 分 / 117 的三次读数）。

**不判什么**：不判分数高低（judge 是 LLM，换模型不可比）；不判「达到论文水平」
（公开榜 > 50 才是，本 GOAL 从未宣称）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

PRD = "docs/product/PRD.md"
INDEX = "docs/INDEX.md"
LEGACY = "docs/PRODUCT.md"
ADAPTER = "tools/rcb_agent.py"
ADAPTER_CONTRACT = "tests/benchmarks/test_rcb_agent_contract.py"
BASELINE_EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261120-116-rcb-baseline.json"
SCALE_EVIDENCE = ".cursor/plans/goals/evidence/GOAL-20261125-117-rcb-scale.json"
BENCH_DOC = "docs/benchmarks/RESEARCHCLAWBENCH.md"


def _read(root: Path, relative: str) -> str:
    return (root / relative).read_text(encoding="utf-8")


def _exists_verdicts(toolbox: Any, root: Path) -> list[Any]:
    verdicts: list[Any] = []
    for relative in (
        PRD,
        INDEX,
        LEGACY,
        ADAPTER,
        ADAPTER_CONTRACT,
        BASELINE_EVIDENCE,
        SCALE_EVIDENCE,
        BENCH_DOC,
    ):
        verdicts.append(
            toolbox.verdict(
                f"present-{Path(relative).stem}",
                (root / relative).is_file(),
                relative,
            )
        )
    return verdicts


def assertion_verdicts(root: Path, toolbox: Any) -> list[Any]:
    """本 GOAL 的产品面断言集（收口验证器按路径加载本函数）。"""
    verdicts: list[Any] = []
    verdicts.extend(_exists_verdicts(toolbox, root))

    prd = _read(root, PRD)
    verdicts.append(
        toolbox.verdict(
            "prd-is-the-single-authority",
            "Product Requirements Document v1.0" in prd and "单一权威" in prd,
            "PRD 必须声明自己是产品需求面的单一权威（EC-01）",
        )
    )
    verdicts.append(
        toolbox.verdict(
            "index-registers-the-prd",
            "product/PRD.md" in _read(root, INDEX),
            "docs/INDEX.md 必须登记 PRD",
        )
    )
    verdicts.append(
        toolbox.verdict(
            "legacy-has-a-pointer",
            "product/PRD.md" in _read(root, LEGACY),
            "docs/PRODUCT.md 顶部必须有指针（历史档案保留且未被删）",
        )
    )
    adapter = _read(root, ADAPTER)
    verdicts.append(
        toolbox.verdict(
            "adapter-does-not-read-judge-credentials",
            # 名单常量在（它声明"凭据归判分器"），但**读环境**的调用不在
            # （`os.environ.get("JUDGE_…")` / `environ["JUDGE_…"]` 一处都不能有）。
            'os.environ.get("JUDGE_' not in adapter and 'environ["JUDGE_' not in adapter,
            "适配器**不读 judge 凭据**（`JUDGE_*` 只归判分器；名单常量在、读环境的调用不在）",
        )
    )
    bench = _read(root, BENCH_DOC)
    verdicts.append(
        toolbox.verdict(
            "benchmark-doc-names-the-50-line",
            "50" in bench and "未产出" in bench,
            "基准文档必须写明「>50 = 论文水平」与「零分是合法读数」（不得夸大）",
        )
    )
    return verdicts


__all__ = ["assertion_verdicts"]
