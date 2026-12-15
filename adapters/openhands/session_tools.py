"""会话工具的 SDK 实现：把声明的工具名桥接到 ToolProvider Port（GOAL-028 EC-01）。

**它解决什么**：会话工具名会被 OpenHands SDK 的 registry 按名解析（`resolve_tool`），
而 registry 里的名字来自**工具实现自己**（`ToolDefinition.name` 由类名派生）。provider id
（`m12_artifact`）与 SDK 工具名（`artifact.read`）因此是**两个名字空间**——把前者直接
当后者用，只会得到 `KeyError: ToolDefinition '<id>' is not registered`（生产装配的实测
缺口）。本模块提供「工具名 → 实现」的**真实**实现：每个名字对应一个真去执行 provider
的 SDK 工具，而不是让会话起得来的空壳。

**边界（AGENTS.md §5）**：SDK 类型只在本包内可见；SDK 工具名与 provider id 的对应由
**协议声明**（`session_tool_bindings`）给出，本模块只负责把名字变成可解析的实现。
工具名的命名空间是**能力名**（如 `artifact.read`）——这也是策略求值看到的那个名字
（`PolicyEnforcingAgent._evaluate(action_event.tool_name)`）。

**失败形态（点名，不静默）**：调用桥抛错时，SDK 工具返回带错误文本的 observation
（`is_error=True`），错误消息由桥侧走既有 redaction 口径。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, ClassVar

from openhands.sdk.tool.registry import register_tool
from openhands.sdk.tool.schema import Action, Observation
from openhands.sdk.tool.tool import ToolDefinition, ToolExecutor
from pydantic import ConfigDict, Field

from adapters.openhands.tool_names import model_tool_name

#: 调用桥：`(工具参数, 会话上下文) → 结果文本`。抛错即视为工具失败（observation 带
#: `is_error`）。`conversation` 由 SDK 在执行点传入（可能是 None），桥用它取
#: **会话级**标识——同一会话内的两次调用因此共享同一命名空间，不同会话互不串台。
SessionToolInvoker = Callable[[dict[str, object], Any], str]


class SessionToolAction(Action):
    """会话工具的调用参数：**自由形状、平铺在顶层**（各 provider 的参数字段不同）。

    为什么是 `extra="allow"` 而**不是**一个 `arguments: dict` 包装字段（GOAL-029 EC-01 实测）：
    SDK 把 action 的字段**渲染成模型看到的参数 schema**（`model_json_schema()` 的
    `properties`）。带一个 `arguments` 字段时，模型看到的是「一个叫 arguments 的对象」⇒
    它必须把真实参数嵌进那一层；而任何按常理构造的工具调用（`artifact_id=...` 平铺）
    都会撞 `extra="forbid"` 得到
    `Error validating tool '...': Extra inputs are not permitted` ——
    **工具调用到达了桥，却在校验处被拒**（实测：错误 observation 逐字如此）。
    SDK 自己的内建工具也一律平铺（`ThinkAction.thought` / `FinishAction.message` /
    `InvokeSkillAction.name`），`additionalProperties: true` 才是这类「参数由 provider 契约
    决定」的工具的正确形状。

    参数经 `model_extra` 读回（`extra="allow"` 把非声明字段收在那里），桥侧仍是
    `dict[str, object]`，与既有 `SessionToolInvoker` 契约逐字一致。

    **声明出来的可选字段（GOAL-20261125-117 EC-02 实测的缺陷）**：此前这个 action **一个
    字段都没有** ⇒ 模型看到的参数 schema 是空的 ⇒ 它只能**不带任何参数**去调
    （重跑日志逐字：`Arguments:` 之后只有 `kind: "SessionToolAction"`），于是
    `workspace_read` / `literature_search` / `artifact_read` 连续返回 `requires a non-empty …`
    ⇒ 触发 SDK 的 stuck 检测 ⇒ 会话终态 FAILED ⇒ 整条链失败。
    这里把**各 provider 真正认识的参数名**声明成可选字段（描述即契约），模型因此看得见
    `query` / `ids` / `artifact_id` 这些名字；`extra="allow"` 保留 —— provider 的新参数
    仍可平铺传入，不因本表缺席而拒收。
    """

    model_config = ConfigDict(extra="allow", frozen=True)

    query: str | None = Field(
        default=None, description="literature search terms (Europe PMC literature.search)."
    )
    retmax: int | None = Field(
        default=None, description="how many search hits to return (literature.search)."
    )
    ids: list[str] | None = Field(
        default=None, description="record identifiers to fetch (literature.read)."
    )
    artifact_id: str | None = Field(
        default=None, description="artifact id to read (artifact.read)."
    )
    run_id: str | None = Field(
        default=None, description="run id whose workspace facts to read (workspace.read)."
    )
    path: str | None = Field(default=None, description="workspace-relative path.")
    content: str | None = Field(default=None, description="text to write into the workspace.")
    mode: str | None = Field(
        default=None, description="workspace.write.code write mode: 'overwrite' or 'append'."
    )
    # GOAL-120 EC-02：沙箱执行的**参数数组**（字符串命令一律拒；没有 shell）。
    argv: list[str] | None = Field(
        default=None,
        description=(
            "argv array for code.execute (list of strings, no shell). "
            "Example: ['python', '/workspace/code/probe.py']."
        ),
    )
    cwd: str | None = Field(
        default=None, description="absolute container working directory (code.execute)."
    )
    timeout_seconds: int | None = Field(
        default=None, description="execution timeout in seconds (code.execute)."
    )

    #: 声明字段的固定顺序（`arguments()` 只回传**非 None** 的那些）。
    _DECLARED: ClassVar[tuple[str, ...]] = (
        "query",
        "retmax",
        "ids",
        "artifact_id",
        "run_id",
        "path",
        "content",
        "mode",
        "argv",
        "cwd",
        "timeout_seconds",
    )

    def arguments(self) -> dict[str, Any]:
        """本次调用的真实参数（声明字段里非 None 的那些 + 平铺的额外字段）。"""
        declared = {
            name: value
            for name in self._DECLARED
            if (value := getattr(self, name, None)) is not None
        }
        return {**declared, **dict(self.model_extra or {})}


#: 每个会话工具的**模型可见说明**（按**能力名**索引）：它做什么，以及**什么时候不该调它**。
#:
#: 实测缺口（GOAL-20261125-117 EC-02 / `W-5`）：此前说明是一句通用话
#: （`"Research OS session tool X (bridged to its provider)."`）⇒ 模型不知道每个工具要什么
#: 参数、也不知道哪些材料已经在提示词里，只能在会话里逐个试：一次 run 62 次工具调用里
#: 57 次无效（`workspace_read` 28 次、`artifact_read` 19 次），单次 run 因此 10–20 分钟。
#: 说明写在这里而不是 provider 侧：模型看到的是**会话工具**，而「这一轮该不该用它」是
#: 会话面的知识（provider 只知道自己的参数）。
_TOOL_DESCRIPTIONS: dict[str, str] = {
    "artifact.read": (
        "Read one canonical artifact by id. Call it only when the task text names an artifact "
        "id; if no id is named, the material you need is already in this prompt and calling "
        "this only burns a turn."
    ),
    "workspace.read": (
        "Return run-level workspace facts for one run id. The run id has to come from the task "
        "text; without it this returns nothing useful."
    ),
    "literature.search": (
        "Search the literature index. Requires `query` (free text) and accepts an optional "
        "`retmax`. Use it only when the task asks you to find or widen literature."
    ),
    "literature.read": (
        "Fetch records by identifier. Requires `ids` (a list of identifiers such as the ones a "
        "previous literature.search returned)."
    ),
    "evidence.read": (
        "Read the evidence items this run already registered. Call it only when the task text "
        "refers to them by id."
    ),
    "workspace.read.code": (
        "Read one text file from this session's workspace (workspace-relative `path` under "
        "/code). Needs a live workspace lease; symlinks and oversized files are refused."
    ),
    "workspace.write.code": (
        "Write or append one text file into this session's workspace. Requires `path` under "
        "/code and `content`; optional `mode` is 'overwrite' (default) or 'append'."
    ),
    "code.execute": (
        "Run a sandboxed command. Requires `argv` (a list of strings, no shell); optional "
        "`cwd` and `timeout_seconds`. A bounded output preview is returned with the artifact."
    ),
}


class SessionToolObservation(Observation):
    """会话工具的结果（`content` 是 SDK 既有的内容列表，经 `from_text` 构造）。"""


class _BridgeExecutor(ToolExecutor[SessionToolAction, SessionToolObservation]):
    """把一次工具调用转给调用桥；异常收敛成**带文本的**错误 observation。"""

    def __init__(self, invoker: SessionToolInvoker) -> None:
        self._invoker = invoker

    def __call__(
        self, action: SessionToolAction, conversation: Any = None
    ) -> SessionToolObservation:
        try:
            return SessionToolObservation.from_text(self._invoker(action.arguments(), conversation))
        except Exception as exc:  # noqa: BLE001 - 失败必须变成可读 observation，不炸会话
            return SessionToolObservation.from_text(f"{type(exc).__name__}: {exc}", is_error=True)


class BoundSessionTool(ToolDefinition[SessionToolAction, SessionToolObservation]):
    """按名绑定调用桥的会话工具基类。

    子类经 `bound_tool_class()` 由 `type()` 动态构造，并锚定两件事：`name`（**声明**的
    工具名，显式给出——它含点号，不由类名反推）与 `invoker`（该类对应的调用桥）。
    `invoker` 是**类属性**而不是模块级字典：类与桥的对应关系因此不可被别的装配改写。
    """

    #: 本类对应的调用桥（由 `bound_tool_class()` 注入；缺省 None ⇒ 点名拒绝）。
    #: 必须是 `ClassVar`：本类是 pydantic 模型，非 `ClassVar` 的类属性会被当作**字段**
    #: （读它时 pydantic 的 `__getattr__` 抛 `AttributeError`）。
    invoker: ClassVar[Any] = None

    #: 本类承载的**能力名**（`bound_tool_class()` 注入）：模型可见说明按它索引。
    capability: ClassVar[str] = ""

    @classmethod
    def create(cls, conv_state: Any = None, **params: Any) -> Sequence[Any]:
        if params:
            raise ValueError(f"session tool {cls.name!r} does not accept parameters")
        invoker = cls.invoker
        if invoker is None:
            # 点名拒绝：名字在 registry 里但没有调用桥 ⇒ 装配不完整（不静默空转）。
            raise ValueError(f"session tool {cls.name!r} has no invoker wired in this assembly")
        return [
            cls(
                description=_TOOL_DESCRIPTIONS.get(
                    cls.capability,
                    f"Research OS session tool {cls.name} (bridged to its provider).",
                ),
                action_type=SessionToolAction,
                observation_type=SessionToolObservation,
                executor=_BridgeExecutor(invoker),
            )
        ]


def bound_tool_class(tool_name: str, invoker: SessionToolInvoker) -> type[BoundSessionTool]:
    """为**一个**工具名造一个独有类（类名派生自工具名，`name` 显式锚定）。

    为什么要按名分：SDK 的 `ToolDefinition.name` 缺省由**类名**派生 —— 一个进程里若有
    两次装配各用一个工具名，共用同一个类会让两次会话看到同一个名字（`Duplicate tool
    names found` / 名字串台）。类名只用于**诊断可读性**，语义名始终是显式锚定的 `name`。

    类名与 `__qualname__` 都显式给（SDK 会枚举 `Action` 的具体子类构建判别联合，
    `<locals>` 限定名会毒化同进程后续事件 round-trip —— 见 `tests/e2e/live_run_support.py`
    记录的同族教训）。

    **模型可见名 = `model_tool_name(能力名)`**（GOAL-116 EC-03 实测）：推理面要求函数名
    匹配 `^[a-zA-Z0-9_-]+$`，带点号的能力名在**会话第一次模型调用**就被 400 拒。
    registry 名必须与模型看到的名字**同一个**（SDK 按名解析），所以这里与注册处同源。
    """
    class_name = "Bound" + "".join(part.title() for part in tool_name.replace(".", "_").split("_"))
    return type(
        class_name,
        (BoundSessionTool,),
        {
            "name": model_tool_name(tool_name),
            "invoker": invoker,
            "capability": tool_name,
            "__module__": __name__,
            "__qualname__": class_name,
        },
    )


def build_session_tools(
    invokers: Mapping[str, SessionToolInvoker],
) -> Callable[[Sequence[str]], None]:
    """按「工具名 → 调用桥」构造实现表，并返回可注入的**注册函数**。

    返回的注册函数接 `AdapterDependencies.register_tools`：会话装配时按当次真正用到的
    名字把对应实现注册进进程级 registry（**幂等**——同名重复注册只是覆盖同一解析器）。

    **只注册表里的名字**：表外的名字不在这里处理，交给 SDK 按既有语义点名
    「未注册」——那正是「声明了绑定但装配方没有实现」的失败形态，与
    「provider id 未绑定」共用同一条可观测路径（都点名字，不静默丢工具）。
    """
    impls = {
        tool_name: bound_tool_class(tool_name, invoker) for tool_name, invoker in invokers.items()
    }

    def _register(tool_ids: Sequence[str]) -> None:
        for tool_id in tool_ids:
            factory = impls.get(tool_id)
            if factory is None:
                continue
            # registry 名与 `Tool(name=…)`/模型看到的名字同源（见 `bound_tool_class`）。
            register_tool(model_tool_name(tool_id), factory)

    return _register


__all__ = [
    "BoundSessionTool",
    "SessionToolAction",
    "SessionToolObservation",
    "SessionToolInvoker",
    "bound_tool_class",
    "build_session_tools",
]
