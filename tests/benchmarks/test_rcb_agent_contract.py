"""GOAL-20261120-116 EC-02 判据：RCB 适配器的**交付契约**（离线、不触网、不跑模型）。

**它补哪一格**：`tools/rcb_agent.py` 是外部基准与本产品的接缝。没有判据时，把报告
写到别的路径、失败时写一个空报告冒充成功、或干脆把 judge 凭据读进来，全仓不会有
任何东西变红 —— 而这三件事都会让 RCB 的读数**不可比**。

**判什么**（每条都注入 `produce=`，真实路径不执行）：

1. 产出成功 ⇒ 退出 0，且报告落在 `<workspace>/report/report.md`（RCB 的交付物契约），
   指令**逐字**传给产品（不改写、不摘要）；
2. 没产出 ⇒ 退出 **2**，且**不写** `report.md`（空报告会让 harness 记成「交了但 0 分」，
   与「本仓没产出」是两件事）；
3. 空白报告同 2；
4. 缺文件 / 空指令 ⇒ 退出 **3**（不拿空方向去烧一次贵 run）；
5. 制品名与产品常量**同源**（`research_report.md`），协议文件在树里；
6. 真实路径**必经产品组合根** `assemble(ApiSettings(...))`（AST 判，不靠散文）；
7. **不读 judge 凭据**：`os.environ.get("JUDGE…")` / `os.getenv` / `os.environ["JUDGE…"]`
   在适配器里零命中，且声明的三个名字与 EC 的清单逐字一致。
"""

from __future__ import annotations

import ast
import importlib.util
import io
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "rcb_agent.py"
REPORT_RELATIVE = Path("report") / "report.md"
JUDGE_NAMES = ("JUDGE_API_KEY", "JUDGE_API_BASE", "JUDGE_MODEL_NAME")


def load_tool() -> ModuleType:
    """按**路径**加载（`tools/` 没有 `__init__.py`）：先写 `sys.modules` 再 exec。"""
    name = "tools_rcb_agent_contract"
    module = sys.modules.get(name)
    if module is not None:
        return module
    spec = importlib.util.spec_from_file_location(name, TOOL)
    assert spec is not None and spec.loader is not None, f"无法加载 {TOOL}"
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture(scope="module")
def tool() -> ModuleType:
    return load_tool()


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


def write_prompt(tmp_path: Path, text: str = "Analyse the spectra and write the report.") -> Path:
    path = tmp_path / "prompt.md"
    path.write_text(text, encoding="utf-8")
    return path


def call(tool: ModuleType, workspace: Path, prompt: Path, report: str | None) -> tuple[int, str]:
    stderr = io.StringIO()
    seen: list[str] = []

    def produce(text: str, db_path: str) -> str | None:
        seen.append(text)
        assert db_path.endswith(".db")
        return report

    code = tool.run_cli(
        ["--workspace", str(workspace), "--prompt-file", str(prompt)],
        produce=produce,
        stderr=stderr,
    )
    assert seen, "produce 没有被调用（输入阶段就退出了？）"
    assert seen[0] == prompt.read_text(encoding="utf-8").strip()
    return code, stderr.getvalue()


def test_the_report_lands_on_the_contract_path(
    tool: ModuleType, tmp_path: Path, workspace: Path
) -> None:
    code, _ = call(tool, workspace, write_prompt(tmp_path), "# Report\n\nbody text")
    assert code == tool.EXIT_OK
    written = workspace / REPORT_RELATIVE
    assert written.is_file()
    assert "body text" in written.read_text(encoding="utf-8")


def test_no_report_exits_two_and_writes_nothing(
    tool: ModuleType, tmp_path: Path, workspace: Path
) -> None:
    code, stderr = call(tool, workspace, write_prompt(tmp_path), None)
    assert code == tool.EXIT_NO_REPORT
    assert not (workspace / REPORT_RELATIVE).exists(), "没产出时写文件 = 把缺席伪装成提交"
    assert tool.REPORT_ARTIFACT_NAME in stderr


def test_a_blank_report_counts_as_no_report(
    tool: ModuleType, tmp_path: Path, workspace: Path
) -> None:
    code, _ = call(tool, workspace, write_prompt(tmp_path), "  \n\t ")
    assert code == tool.EXIT_NO_REPORT
    assert not (workspace / REPORT_RELATIVE).exists()


def test_a_missing_prompt_is_bad_input(tool: ModuleType, workspace: Path, tmp_path: Path) -> None:
    stderr = io.StringIO()
    code = tool.run_cli(
        ["--workspace", str(workspace), "--prompt-file", str(tmp_path / "absent.md")],
        produce=lambda text, db: "never",
        stderr=stderr,
    )
    assert code == tool.EXIT_BAD_INPUT
    assert "does not exist" in stderr.getvalue()


def test_an_empty_prompt_is_bad_input(tool: ModuleType, tmp_path: Path, workspace: Path) -> None:
    prompt = write_prompt(tmp_path, "   \n\n")
    code = tool.run_cli(
        ["--workspace", str(workspace), "--prompt-file", str(prompt)],
        produce=lambda text, db: "never",
        stderr=io.StringIO(),
    )
    assert code == tool.EXIT_BAD_INPUT


def test_the_names_come_from_the_product(tool: ModuleType) -> None:
    from packages.application.deliverable.research_report import REPORT_ARTIFACT_NAME

    assert tool.REPORT_ARTIFACT_NAME == REPORT_ARTIFACT_NAME
    assert (ROOT / tool.PROTOCOL_PATH).is_file(), f"协议不在树：{tool.PROTOCOL_PATH}"


def _function_source(name: str) -> str:
    source = TOOL.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            assert node.end_lineno is not None
            return "\n".join(source.splitlines()[node.lineno - 1 : node.end_lineno])
    raise AssertionError(f"{name} 不在 {TOOL.name}")


def test_the_real_path_goes_through_the_product_root() -> None:
    body = _function_source("produce_with_product_root")
    assert "assemble(" in body and "ApiSettings(" in body, "真实路径必须走产品组合根"
    assert "create_app(" in body, "组合根之后必须用产品自己的应用面驱动一次 run"


def test_judge_credentials_are_never_read(tool: ModuleType) -> None:
    assert tuple(tool.JUDGE_ENV_NAMES) == JUDGE_NAMES
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = ast.unparse(node.func)
        if name not in {"os.environ.get", "os.getenv"} or not node.args:
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and str(first.value).startswith("JUDGE"):
            offenders.append(f"{name}({first.value!r})")
    assert not offenders, f"适配器读取了评分侧凭据：{offenders}"
