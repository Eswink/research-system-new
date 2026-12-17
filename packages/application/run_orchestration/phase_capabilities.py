"""运行链能力步：phase 声明的 run-chain 能力**由运行链执行**（GOAL-011 EC-01）。

为什么是运行链、不是"模型自己调工具"：会话里 `provider id → SDK 工具` 的映射在生产
装配里是空操作（缺映射时会话创建**点名失败**，`test_unmapped_tool_set_is_named_not_silently_dropped`
固定该行为）。把证据押在"模型恰好调用了工具"上既概率化、又会红在装配缺失；运行链执行
是**确定性**的——能力声明在协议里，每次 run 都真的执行。

四段全部**复用既有件**，不新造第二套：

1. **解析**：`SessionSpecContext.run_chain_tool_ids`（协议 phase 的
   `capability_execution: run_chain`，见 `CapabilityExecution`）给出本 phase 由运行链
   执行的 provider id；本模块只跑其中**装配方声明过**的 `RunChainCall`。
2. **策略**：`execute_tool_call`（执行期**唯一**策略裁决点）——本模块不自行裁决，
   只经 `ScopedPolicy` 把「capability → scope」这张既有映射补进请求。
3. **执行**：`require_frozen_tool_set`（ADR-0004 冻结集）后交给 provider。
4. **证据**：`register_tool_evidence`（工具证据的**唯一**准入入口）→ SourceRecord +
   Evidence。**只登记不挂 relation 的读不到**（`GET /runs/{id}/evidence` 走 claim
   relations 投影）：调用方把返回的 evidence 并入会话结果的 claim（`register_and_gate`）。

三条**如实边界**（本模块不声称已解决）：

- 证据的准入要求**内容寻址的内容在场**（`register_tool_evidence` 会重算 digest）。
  工具结果只有超过 provider 的 spill 阈值才落 ArtifactStore ⇒ 装配方必须让运行链
  provider **总是 spill**（`NcbiEutilsProvider(spill_threshold_bytes=1)`），否则本步
  fail closed 而不是伪造 digest。
- 检索到的内容**不进模型上下文**（会话工具面在生产装配里仍是惰性的）⇒ 交付物与检索
  结果之间只有 claim relation 这一条 grounded 关系，没有"模型读到了文献"这层主张。
- 跨相输入（GOAL-089 EC-01）：上游产物既进证据链（GOAL-081），也按产物名进参数材料。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from packages.application.ports.artifact_store import ArtifactStore
from packages.application.ports.errors import (
    InvalidInputError,
    PermanentPortError,
    TransientPortError,
)
from packages.application.ports.evidence_ledger import EvidenceLedger
from packages.application.ports.policy_evaluator import PolicyEvaluator
from packages.application.ports.telemetry_sink import TelemetrySink
from packages.application.ports.tool_provider import ToolProvider
from packages.application.run_orchestration.phase_call_arguments import (
    apply_retmax,
    lookup_path,
    retmax_for_phase,
)
from packages.application.run_orchestration.phase_call_execution import (
    ARGS_ARTIFACT_PREFIX as ARGS_ARTIFACT_PREFIX,
)
from packages.application.run_orchestration.phase_call_execution import (
    ScopedPolicy as ScopedPolicy,
)
from packages.application.run_orchestration.phase_call_execution import (
    _StepInputs as _StepInputs,
)
from packages.application.run_orchestration.phase_call_execution import execute_one
from packages.application.run_orchestration.phase_capability_triggers import (
    memory_step_gate,
    planned_in_this_phase,
    round_skip_reason,
    should_skip,
    should_skip_round,
    skip_reason,
)
from packages.application.run_orchestration.phase_input_material import (
    CrossPhaseMaterial,
    input_material,
    resolve_cross_phase_material,
)
from packages.application.run_orchestration.retrieval_circuit import RetrievalCircuitState
from packages.domain.evidence import Evidence
from packages.domain.tasks import ResearchTask
from packages.domain.tools import ToolProviderSpec

if TYPE_CHECKING:  # 只为类型：避免与 task_executor 形成导入环
    from packages.application.run_orchestration.task_executor import SessionSpecContext


def _lookup(material: Mapping[str, object], path: str) -> object:
    """点分路径取值（复用 `phase_call_arguments.lookup_path`，同源唯一取法）。"""
    return lookup_path(material, path)


@dataclass(frozen=True, slots=True)
class RunChainCall:
    """运行链要执行的一次工具调用（**装配方**声明；应用层不内置任何厂商工具知识）。

    参数来源四类，全部**声明式**、缺一即 fail closed（不猜、不编造）：

    - `arguments_from_input`：声明输入制品 JSON 里的字段（点分路径，如 `retrieval.query`）；
    - `fixed_arguments`：协议/操作者决定的量（如 `retmax`）——只放量，不放内容；
    - `ids_from_previous`：**上一步结果**里的 id 列表字段（如 `ids`；支持点分路径，
      如 `structured.ids` —— MCP provider 的溢出内容是一层信封，机器可读的一半在
      `structured` 下，链式传参因此需要路径而不仅是顶层键）→ 本步的 `ids`
      （检索→读取的真实链条：读取的是**检索结果里真实出现的**标识）；
    - `run_id_argument`：本步要不要拿到**本次 run 的标识**（GOAL-030）。canonical 读面的
      若干工具以 `run_id` 为查询键，而 run id **只在执行期存在**（`ResearchTask.run_id`）
      —— 协议/装配方无从写死。此字段不是「值」而是「**取值的来源**」：置真 ⇒ 运行时注入
      `task.run_id.value`（参数名 `run_id`）。缺省 `False` ⇒ 不注入，行为**逐字节不变**。
    - `requires_previous_ids`：本步是否**要求**上一步真的给出 id 列表
      （GOAL-20261006-031 EC-03 的**声明式触发面**）。

      语义（两种情况**都点名**，没有第三种走向）：
      * `True`（缺省）：上一步没给 id 列表 ⇒ **失败**并点名（既有行为，逐字节不变）；
      * `False`：上一步没给 id 列表 ⇒ 本步**跳过**（不执行工具），跳过**带理由**回传
        （`CapabilityStepOutcome.skipped`），由调用方登记 —— 这是「派生链的第二轮
        按第一轮结果决定跑不跑」的声明式形态：**判断依据是声明字段的在场性**，
        不是应用层硬编码「如果就」。

      为什么不在编译期：触发条件读的是**上一步的结果**（执行期才知道）。本字段与
      `ids_from_previous` 同层 —— 都是「取值的来源/条件」。缺省 `True` ⇒ 行为逐字节不变。
    - `phase_id`：本调用属于**哪个 phase**（GOAL-20261006-031 EC-03）。
      既有过滤只按 **provider**（`call.provider_id in spec.run_chain_tool_ids`）——一次 run
      的多个 phase 若声明**同一个 provider 的不同调用**，两个 phase 都会执行**全部**调用：
      第一轮 phase 因此会去跑第二轮的调用（实测：跳过臂的判定会落在错误的 phase 上，
      且「第二轮没跑」这件事无法从任务归属上判）。本字段把过滤细化到 **phase 级**：
      非空 ⇒ 只在本 phase 执行；缺省 `None` ⇒ 沿用 provider 级过滤（既有行为逐字节不变）。
    - `artifact_from_previous`：本步读**哪一个制品**由**上一步的读面结果**决定
      （GOAL-20261006-031 EC-03 的**派生**面）：值是制品 id 的**声明后缀**
      （如 `discovery_report`，合约声明的产出名）；运行时从上一步结果的 `evidence[]`
      里按 `source_ref` 后缀选中**恰好一条**（零条 / 多条 ⇒ 点名失败），把该
      `source_ref` 作为本步的 `artifact_id` 参数。

      为什么是「后缀选择」：制品 id 含**执行期才生成**的 task id（装配方写不死），而
      「产出名」是**声明事实**。与 `ids_from_previous` 同层 —— 都是「取值的来源」。
      缺省 `None` ⇒ 不注入（既有行为逐字节不变）。
    """

    provider_id: str
    tool_id: str
    capability: str
    arguments_from_input: tuple[str, ...] = ()
    fixed_arguments: Mapping[str, object] = field(default_factory=dict)
    ids_from_previous: str | None = None
    run_id_argument: bool = False
    requires_previous_ids: bool = True
    phase_id: str | None = None
    artifact_from_previous: str | None = None
    #: **读上一轮（而非本次链内上一步）的产出**（GOAL-20261008-034 EC-01）。
    #:
    #: 为什么需要：`artifact_from_previous` 的后缀判据要求"恰好一条" —— 两轮时成立；
    #: **三轮起**同一后缀会匹配到**多份**（前几轮的产出都还在证据投影里）⇒ fail closed。
    #: 本字段把选择收窄到**上一轮**：运行时用上一轮的**任务 id**（执行期才知道 ——
    #: 与 `run_id_argument` 同层：声明的是"取值的来源"而不是值）挑出那一份。
    #: 缺省 `False` ⇒ 走既有后缀判据（单轮 / 两轮语义**逐字节不变**）。
    artifact_from_previous_round: bool = False
    #: **记忆时效门**（GOAL-20261009-042 EC-03）：按**上一步读面给的 `disposition`** 决定要不要
    #: 执行（细节见 `memory_step_gate`）；判定输入执行期才知道，同 `requires_previous_ids` 层。
    #: 缺省 `False` ⇒ 既有行为**逐字节不变**。
    memory_validity_gate: bool = False
    #: **检索降级**（GOAL-20261215-127 EC-05）：主源瞬时失败时的备用 provider 顺序。
    #: 缺省 `()` ⇒ 不降级（主源失败直接抛，行为**逐字节不变**）；非空 ⇒ 仅对
    #: `TransientPortError`（含超时）按声明顺序尝试，成功即落 `RETRIEVAL_FALLBACK` 标注；
    #: 全部失败 ⇒ 点名 `RETRIEVAL_UNAVAILABLE`。
    failover_provider_ids: tuple[str, ...] = ()
    #: **从上一轮结果的 ids 派生本步参数**（GOAL-20261215-127 EC-05 的链式一跳）：
    #: 非空 ⇒ 运行时把上一轮检索 outcome 的 `ids`（`RoundLoop` 的 `ids_path` 读出）
    #: 作为本步 `ids` 参数（`requires_previous_ids` 语义照旧：空则按声明跳过/失败）。
    #: 缺省 `None` ⇒ 不注入（既有行为**逐字节不变**）。
    ids_from_previous_round: str | None = None
    #: **检索熔断阈值**（GOAL-20261217-128 EC-06）：连续瞬时失败达 N 次后，该 provider 在
    #: **本 run 内**进 `OPEN`：后续调用零请求、直接跳过并记 `RETRIEVAL_OPEN_CIRCUIT` 标注。
    #: 缺省 `None` ⇒ 不启用熔断（行为**逐字节不变**）；成功一次即重置。
    circuit_failure_threshold: int | None = None


@dataclass(frozen=True, slots=True)
class CapabilityDeps:
    """运行链能力步的装配面（组合根/装配方注入；**缺省 None ⇒ 本步不启用**）。"""

    calls: tuple[RunChainCall, ...]
    providers: Mapping[str, ToolProvider]
    provider_specs: Mapping[str, ToolProviderSpec]
    policy: PolicyEvaluator
    artifacts: ArtifactStore
    ledger: EvidenceLedger
    actor: str = "system:run-chain"
    telemetry: TelemetrySink | None = None
    workflow: Any | None = None  #: GOAL-089 EC-01：解析跨相输入的身份面（None ⇒ 不变）
    #: GOAL-103 EC-05：项目级 `retmax`（None ⇒ 逐字回到 `deps.calls`）。
    #: 施加点 = `phase_call_arguments.apply_retmax`（进程级取值会串项目）。
    retmax: int | None = None
    #: GOAL-20261217-128 EC-06：每 run 每 provider 的检索熔断状态容器（按 `(run_id, provider_id)`
    #: 分键 ⇒ 一个容器被多次 run 复用也互不影响）。只在调用声明了 `circuit_failure_threshold`
    #: 时才会被写入/读取。
    retrieval_circuit: "RetrievalCircuitState" = field(default_factory=RetrievalCircuitState)


@dataclass(frozen=True, slots=True)
class CapabilityStepOutcome:
    """一次能力步的结果：证据（挂到 claim 用）/ 失败消息 / **声明式跳过**。

    `skipped`（GOAL-20261006-031 EC-03）：某一步的 `requires_previous_ids=False` 且上一步
    没给 id 列表时**带理由跳过**（不执行工具、不产出证据）。它是**可观测事实**而不是
    静默降级：理由逐字说明「哪条工具因上一步的哪个字段而没跑」，由调用方登记。
    缺省 `None` ⇒ 没有任何跳过（既有行为逐字节不变）。
    """

    evidences: tuple[Evidence, ...] = ()
    failure_message: str | None = None
    system_failure: bool = True
    skipped: tuple[str, ...] = ()
    # GOAL-20261008-034 EC-01：各步**返回内容**（`_payload` 的解析结果，按声明顺序）。
    # 多轮循环的停止判据读它（"本轮结论"的可观察事实）；缺省空 = 既有行为逐字节不变。
    outputs: tuple[Mapping[str, object], ...] = ()
    # GOAL-20261009-042 EC-03：**记忆时效门的标注**（待复核则带标注；与 `skipped`
    annotations: tuple[str, ...] = ()


def execute_run_chain_capabilities(
    deps: CapabilityDeps | None,
    task: ResearchTask,
    spec: SessionSpecContext,
) -> CapabilityStepOutcome:
    """执行本 phase 声明为 run-chain 的调用（按声明顺序，逐步把前一步结果带入下一步）。

    没有装配（`deps is None`）或无 run-chain 声明 ⇒ 什么都不做（既有语义逐字节不变）。
    失败**如实上报**（`failure_message` 交给 `failure_step`：容忍策略与失败分类都在那一个
    分叉点上）。**本轮声明优先**（GOAL-034 EC-01）：`spec.round_calls` 非空时替代装配面那
    一批 ⇒ 每轮可用不同声明（其余判定逐字不变）。**`retmax` 五级取值**（GOAL-105 EC-03）：
    显式参数 > 协议相级 > 项目声明（仅当已声明） > `RESEARCHOS_RETMAX` > 默认，见
    `phase_call_arguments.retmax_for_phase`。
    """
    if deps is None:
        return CapabilityStepOutcome()
    declared = spec.round_calls or deps.calls
    declared = apply_retmax(declared, retmax_for_phase(spec, deps))
    planned = tuple(call for call in declared if _planned_in_this_phase(call, spec))
    if not planned:
        return CapabilityStepOutcome()
    try:
        return _run_planned_calls(deps, task, spec, planned)
    except (InvalidInputError, PermanentPortError, TransientPortError) as error:
        return CapabilityStepOutcome(
            failure_message=f"run-chain capability step failed: {error}",
            system_failure=isinstance(error, TransientPortError),
        )


def _run_planned_calls(
    deps: CapabilityDeps,
    task: ResearchTask,
    spec: SessionSpecContext,
    planned: tuple[RunChainCall, ...],
) -> CapabilityStepOutcome:
    """逐步执行（前一步结果带入下一步）；跳过 / 标注**都带理由**记下，不静默。"""
    evidences: list[Evidence] = []
    skipped: list[str] = []
    annotations: list[str] = []
    outputs: list[Mapping[str, object]] = []
    previous: Mapping[str, object] | None = None
    cross_phase = resolve_cross_phase_material(
        deps.workflow, deps.artifacts, task, spec.cross_phase_inputs
    )
    material = input_material(deps, spec, cross_phase=cross_phase)
    for call in planned:
        if should_skip_round(call, spec.previous_round_ids):
            skipped.append(round_skip_reason(call))
            continue
        if _should_skip(call, previous):
            skipped.append(skip_reason(call))
            continue
        gate = memory_step_gate(call, previous)
        if gate.skip:
            skipped.extend(gate.notes)
            continue
        annotations.extend(gate.notes)
        previous, evidence, failover_notes = execute_one(
            deps,
            task,
            spec,
            call,
            _StepInputs(
                material=material,
                previous=previous,
                run_id=task.run_id.value,
                previous_round_task_prefixes=spec.previous_round_task_prefixes,
                previous_round_ids=spec.previous_round_ids,
            ),
        )
        annotations.extend(failover_notes)
        evidences.append(evidence)
        outputs.append(previous)
    return CapabilityStepOutcome(
        evidences=tuple(evidences),
        skipped=tuple(skipped),
        outputs=tuple(outputs),
        annotations=tuple(annotations),
    )


def _planned_in_this_phase(call: RunChainCall, spec: SessionSpecContext) -> bool:
    """本 phase 是否该执行这条调用（判定见 `phase_capability_triggers`）。"""
    return planned_in_this_phase(call, spec)


def _should_skip(call: RunChainCall, previous: Mapping[str, object] | None) -> bool:
    """声明式触发判定（见 `phase_capability_triggers.should_skip`）。"""
    return should_skip(call, previous, lookup=_lookup)


__all__ = [
    "ARGS_ARTIFACT_PREFIX",
    "CapabilityDeps",
    "CapabilityStepOutcome",
    "CrossPhaseMaterial",
    "RunChainCall",
    "ScopedPolicy",
    "execute_run_chain_capabilities",
]
