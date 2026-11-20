#!/usr/bin/env python3
"""ResearchClawBench（RCB）适配器：让产品跑一次，把报告导出到 RCB 的交付物路径。

**契约**（GOAL-20261120-116 EC-02；接入说明见 `docs/benchmarks/RESEARCHCLAWBENCH.md`）：

```text
python -m tools.rcb_agent --workspace <WORKSPACE> --prompt-file <PROMPT>
```

- `--prompt-file`：RCB 给的任务指令；整段作为本 run 的**研究方向**（不改写、不摘要、
  不补思维链提示）。
- `--workspace`：RCB 的工作区；报告写到 `<workspace>/report/report.md`。
- **走产品组合根** `assemble(ApiSettings(...))`：绕过它直接调模型就不是在评测本系统
  （那是评测某个模型），这条是「可审计」定位与外部基准的接缝。
- **退出码**：`0` = 产出成功；`2` = 没有报告（**绝不写空报告**冒充成功，stderr 点名
  缺什么）；`3` = 输入不合法（缺文件 / 空指令）。
- **不读 judge 凭据**：`JUDGE_API_KEY` / `JUDGE_API_BASE` / `JUDGE_MODEL_NAME` 只归
  评分侧（harness）。评分不是本适配器的事，读它们既无用途也不合规。

**离线可测**：导出路径与两个退出码由 `tests/benchmarks/test_rcb_agent_contract.py`
注入 `produce=` 断言（不触网、不跑模型）；真实路径 `produce_with_product_root` 只在
真实跑（EC-03 起）时执行。
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

#: RCB 交付物路径（相对 `<workspace>`）。
REPORT_RELATIVE_PATH = Path("report") / "report.md"
#: 产品里的报告制品名（与 `packages.application.deliverable.research_report` 同一个名字；
#: 由判据对拍，避免两处各写一份）。
REPORT_ARTIFACT_NAME = "research_report.md"
#: 缺省协议：方向 → 报告（报告相是**确定性汇编**，不额外烧模型）。
PROTOCOL_PATH = "examples/protocols/direction_to_report_v1.yaml"
#: 默认项目（出厂 fixture 项目；真实方向由 `PUT /projects/{id}/direction` 写入）。
PROJECT_ID = "example-project"
EXIT_OK = 0
EXIT_NO_REPORT = 2
EXIT_BAD_INPUT = 3
#: 只用于**断言不读**：适配器不消费评分侧凭据。
JUDGE_ENV_NAMES: tuple[str, ...] = ("JUDGE_API_KEY", "JUDGE_API_BASE", "JUDGE_MODEL_NAME")


class PromptError(ValueError):
    """输入不合法（缺文件 / 空指令）—— 由 `main` 转成退出码 3。"""


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Research OS once for a ResearchClawBench task."
    )
    parser.add_argument("--workspace", required=True, help="RCB workspace directory")
    parser.add_argument("--prompt-file", required=True, help="RCB task prompt file")
    return parser.parse_args(list(argv))


def read_prompt(path: Path) -> str:
    """读 RCB 指令；空文件或缺失都点名拒绝（不拿空方向去跑一次贵 run）。"""
    if not path.is_file():
        raise PromptError(f"prompt file does not exist: {path}")
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise PromptError(f"prompt file is empty: {path}")
    return text


def export_report(workspace: Path, report: str | None) -> Path | None:
    """把报告写到 RCB 的交付物路径；`None`/空白 ⇒ **不写文件**、返回 `None`。

    为什么空白也算「没产出」：写一个 0 字节的 `report.md` 会让 harness 记成
    「交了但得 0 分」，与「本仓这次没产出」是两件事，评测读数必须分得开。
    """
    text = (report or "").strip()
    if not text:
        return None
    target = workspace / REPORT_RELATIVE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text + "\n", encoding="utf-8")
    return target


def _artifact_ids(client: Any, run_id: str) -> list[str]:
    payload = client.get(f"/runs/{run_id}/artifacts").json()
    rows = payload.get("items") if isinstance(payload, dict) else payload
    return [str(row.get("id")) for row in rows or [] if isinstance(row, dict)]


def _report_text(client: Any, run_id: str) -> str | None:
    """按产物名后缀取**内容字节**（产品读面不在场 ⇒ `None`，不猜）。"""
    for artifact_id in _artifact_ids(client, run_id):
        if not artifact_id.endswith(f":{REPORT_ARTIFACT_NAME}"):
            continue
        response = client.get(f"/artifacts/{artifact_id}/content")
        if response.status_code == 200:
            return str(response.content.decode("utf-8", errors="replace"))
    return None


def _register_credential(deps: Any) -> None:
    """把部署凭据注册进产品根**自己那个**解析器（值只从环境来，不读、不回显、不落盘）。"""
    value = os.environ.get("LLM_MAIN_KEY")
    if not value:
        return
    register = getattr(deps.credentials, "register", None)
    if callable(register):
        register("LLM_MAIN_KEY", value)


def produce_with_product_root(prompt: str, db_path: str) -> str | None:
    """真实路径：产品组合根 → 一次 run → 读 `research_report.md` 的字节。

    装配形态照抄 `tests/e2e/manuscript_chain_live_support.py`（**不补缝**）：显式 runtime、
    工作区允许建目录、实验设计取自本 run 的计划产物、租约 TTL 覆盖长会话。
    """

    from fastapi.testclient import TestClient

    from services.api.app import create_app
    from services.api.composition import assemble
    from services.api.runtime_support import OPENHANDS_RUNTIME
    from services.api.settings import ApiSettings

    deps = assemble(
        ApiSettings(
            db_path=db_path,
            agent_runtime=OPENHANDS_RUNTIME,
            workspace_allow_host_shell=True,
            experiment_design_source="plan",
            workflow_lease_ttl_seconds=3600,
        )
    )
    _register_credential(deps)
    # `TestClient` 在**本脚本**里只是「同步驱动 ASGI 应用」的入口（不是判据）：
    # 需要 contextvar 保真的判据不得用它，但本适配器读的是 HTTP 面读数，上下文由产品
    # 自己的会话/工作流线程持有。
    client = TestClient(create_app(deps), base_url="http://rcb-agent")
    with client:
        declared = client.put(
            f"/projects/{PROJECT_ID}/direction",
            json={"direction": prompt},
            headers={"Idempotency-Key": f"rcb-direction-{uuid.uuid4().hex}"},
        )
        if declared.status_code != 200:
            print(
                f"direction rejected: {declared.status_code} {declared.text[:400]}", file=sys.stderr
            )
            return None
        started = client.post(
            f"/projects/{PROJECT_ID}/runs",
            json={"protocol_path": PROTOCOL_PATH},
            headers={"Idempotency-Key": f"rcb-run-{uuid.uuid4().hex}"},
        )
        payload = started.json() if started.status_code == 200 else {}
        run_id = str(payload.get("id") or "") if isinstance(payload, dict) else ""
        if not run_id:
            print(f"run not started: {started.status_code} {started.text[:400]}", file=sys.stderr)
            return None
        return _report_text(client, run_id)


def run_cli(
    argv: Sequence[str],
    *,
    produce: Callable[[str, str], str | None] = produce_with_product_root,
    stderr: Any = sys.stderr,
) -> int:
    args = parse_args(argv)
    try:
        prompt = read_prompt(Path(args.prompt_file))
    except PromptError as error:
        print(f"bad input: {error}", file=stderr)
        return EXIT_BAD_INPUT
    workspace = Path(args.workspace)
    db_path = str(Path(tempfile.gettempdir()) / f"rcb-{uuid.uuid4().hex}.db")
    report = produce(prompt, db_path)
    target = export_report(workspace, report)
    if target is None:
        print(
            f"no {REPORT_ARTIFACT_NAME} produced; nothing written to "
            f"{workspace / REPORT_RELATIVE_PATH}",
            file=stderr,
        )
        return EXIT_NO_REPORT
    print(str(target))
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    return run_cli(sys.argv[1:] if argv is None else argv)


if __name__ == "__main__":  # pragma: no cover - 进程入口
    raise SystemExit(main())
