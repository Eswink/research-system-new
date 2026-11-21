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
from typing import Any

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


class _FakeRunClient:
    """只实现适配器会调的那两个读面；状态按队列推进（RUNNING → … → 终止态）。"""

    def __init__(self, states: list[str]) -> None:
        self.states = states
        self.reads: list[str] = []
        self.state_calls = 0

    def get(self, path: str) -> "_FakeResponse":
        self.reads.append(path)
        if path.startswith("/runs/") and path.count("/") == 2:
            state = self.states[min(self.state_calls, len(self.states) - 1)]
            self.state_calls += 1
            return _FakeResponse(200, {"id": "r-1", "state": state})
        if path.endswith("/artifacts"):
            return _FakeResponse(200, {"items": [{"id": "r-1:research_report.md"}]})
        return _FakeResponse(200, b"# Report\n\nfrom a terminal run")


class _FakeResponse:
    def __init__(self, status_code: int, body: Any) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> Any:
        return self._body

    @property
    def content(self) -> bytes:
        return self._body if isinstance(self._body, bytes) else b""


def test_the_adapter_waits_for_a_terminal_state_before_reading_artifacts(
    tool: ModuleType,
) -> None:
    """**EC-03 实测缺陷**：`POST /runs` 之后立刻读制品 ⇒ 真实（异步、以分钟计）run
    每次都被读成「没产出」。本判据钉住顺序：**先等终止态，再读制品**。

    反证臂：把 `wait_for_terminal` 去掉（或改成只读一次状态）⇒ `states_read` 停在
    `RUNNING`、制品读发生在非终止态 ⇒ 下面两条断言至少一条判红。
    """
    client = _FakeRunClient(["RUNNING", "RUNNING", "SUCCEEDED"])
    state = tool.wait_for_terminal(client, "r-1", poll_seconds=0, sleep=lambda _s: None)
    assert state == "SUCCEEDED", "必须等到终止态（RUNNING 不是终止态）"
    assert client.state_calls == 3, "读到 RUNNING 就返回 = 没有等"
    report = tool._report_text(client, "r-1")
    assert "from a terminal run" in report


def _function(tool_tree: ast.AST, name: str) -> ast.FunctionDef:
    for node in ast.walk(tool_tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"函数不在适配器里：{name}")


def test_the_deployment_context_is_declared_before_the_run_starts() -> None:
    """**EC-03 实测缺陷**：`TOOL_HEALTH_UNPROVEN` 无接受通道 ⇒ 冻结拒 ⇒ run 立刻 FAILED。

    处置是走产品的**既有**显式运维路径（`deps.preflight_override`），所以判据要钉两件事：
    ① 该路径真的被用到（赋值 `preflight_override`，不是只 import）；
    ② 它发生在 `POST …/runs` **之前**（冻结在启动请求内发生，晚了等于没做）。
    """
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    install = _function(tree, "install_deployment_preflight")
    assigned = {
        node.targets[0].attr
        for node in ast.walk(install)
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Attribute)
        and isinstance(node.targets[0].value, ast.Name)
        and node.targets[0].value.id == "deps"
    }
    assert "preflight_override" in assigned, f"没有声明运维上下文：{assigned}"

    produce = _function(tree, "produce_with_product_root")
    produce_calls = [
        (node.func.id, node.lineno)
        for node in ast.walk(produce)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    ]
    names = [name for name, _ in produce_calls]
    assert "install_deployment_preflight" in names and "drive_one_run" in names, names
    install_lines = [line for name, line in produce_calls if name == "install_deployment_preflight"]
    drive_lines = [line for name, line in produce_calls if name == "drive_one_run"]
    assert min(install_lines) < min(drive_lines), "运维上下文晚于建 run ⇒ 冻结仍走原缺口"

    drive = _function(tree, "drive_one_run")
    starts = [
        node.lineno
        for node in ast.walk(drive)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "post"
    ]
    assert starts, "建 run 的 POST 必须在被调度的执行体里"


def test_the_names_come_from_the_product(tool: ModuleType) -> None:
    from packages.application.deliverable.research_report import REPORT_ARTIFACT_NAME

    assert tool.REPORT_ARTIFACT_NAME == REPORT_ARTIFACT_NAME
    #: EC-03 实测：`protocol_path` 只收**受控目录内的文件名**（API 自己拼目录），
    #: 所以判据要拼回受控目录来找文件 —— 常量本身保持裸名，才与运行路径一致。
    protocol_file = ROOT / tool.PROTOCOLS_DIR / tool.PROTOCOL_PATH
    assert protocol_file.is_file(), f"协议不在树：{protocol_file}"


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
