"""运行链**检索**能力的产品装配（GOAL-20261026-097 EC-02 的前置：让检索真的发生）。

**它补哪一格**（本轮建档实测）：`capability_execution: run_chain` 的相由
`execute_run_chain_capabilities(deps.capabilities, …)` 执行，而两个产品组合根都**没有**
传 `capabilities=`（`rg "run_chain" services/` 零命中）⇒ 该步收到 `None` ⇒ 返回空
`CapabilityStepOutcome`：**没有证据、没有失败、会话照常继续**。后果是 `retrieval_report`
的覆盖三维（含 `minimum_tool_evidences: 1`）必然判拒，而**判词落在下游的验收门上**，
不是落在「检索没接」这个真实原因上。

**为什么是这两个 provider**：`europe_pmc` / `ncbi_eutils` 是**产品上真的能打的** REST
实现（`adapters/research_tools/`），两者都在 `tool_providers.yaml` 里声明了
`network_domains`（出口白名单的权威声明），且 `literature.search` / `literature.read`
在 `policy.yaml` 里已有 `approved_tool_providers` 放行。本模块**不新增** provider、
**不新增**依赖、**不新增**放行规则。

**三条纪律**：

1. **零出网**：构造 provider 不发请求（`httpx.Client` 只在 `execute` 时用）；
   `health_check` 才会触网，而那是预检的既有行为（`probe_provider_spec`）。
2. **`spill_threshold_bytes=1`**：运行链证据要求**内容在场**（准入会重算 digest），
   默认 32KiB 阈值会让小响应不落盘 ⇒ 证据准入 fail closed。
3. **`None` 不是错误**：目录里没有这两个 provider 的声明 / 没有任何调用声明 ⇒ 返回
   `None`（该能力步不启用，与既有缺省逐字相同）。失败留给合约的覆盖判据判。
"""

from __future__ import annotations

import os
from typing import Any

#: 出厂检索 provider 的 id（与 `examples/config/tool_providers.yaml` 逐字一致）。
EUROPE_PMC_ID = "europe_pmc"
NCBI_ID = "ncbi_eutils"
#: GOAL-20261220-131 EC-08：arXiv 学术源（运行链专用 failover 后备源）。
ARXIV_ID = "arxiv"
#: GOAL-20261220-131 EC-08：OpenAlex 元数据 / 引用图源（运行链专用）。
OPENALEX_ID = "openalex"
#: GOAL-20261220-131 EC-09：allowlist 网页搜索 / 抓取（运行链专用）。
WEB_ALLOWLIST_ID = "web_allowlist"

#: provider 侧的 tool id（**不是**能力名：能力名 `literature.search` 是策略名空间）。
EUROPE_PMC_SEARCH_TOOL = "literature_search"
EUROPE_PMC_READ_TOOL = "literature_read"
NCBI_SEARCH_TOOL = "literature_search"
NCBI_READ_TOOL = "literature_read"

#: 出厂检索的运行链归属于**哪一个相**（出厂协议里跑检索的那一相都叫这个名字：
#: `direction_to_question_v1` / `direction_to_report_v1` / `direction_to_report_v2` /
#: `research_report_chain_v1` 的检索格都是 `retrieval`）。**如实边界**：一个把检索格
#: 取名成别的 id 的协议，本出厂面**不会**在它那里执行检索（`planned_in_this_phase`
#: 按 phase 归属过滤）—— 那条路属「按协议解析调用归属」，本轮不做。
RETRIEVAL_PHASE = "retrieval"

#: 检索词的点分路径：上游 `research_question` 产物的 `query` 字段
#: （`input_material` 把跨相产物的内层对象挂在**产物名**下）。
QUERY_PATH = ("research_question.query",)

#: **出厂检索命中的默认条数**（GOAL-20261029-100 EC-04：由硬编码改成具名默认）。
#:
#: 此前它写死在 `retrieval_calls()` 的 `fixed_arguments` 里（`{"retmax": 3}`）—— 没有
#: 配置面，于是 References 恒为 3 条上下、「Related Work」没有实质内容可写。现在它是本
#: 模块的公开常量，`retrieval_calls(retmax=...)` 与 `RESEARCHOS_RETMAX` 都能改它；
#: **默认值 3 逐字节不变**（不传参数、不设环境变量时生成的调用表与改动前逐字段相同）。
#: GOAL-20261125-117 EC-07：**3 → 20**。四条回落与上限（100）不动；改的只是最底那级
#: 默认值。依据是 EC-07 的读数目标（References ≥ 10）与前几轮的真实检索深度（3 条）。
DEFAULT_RETMAX = 20

#: 配置面：环境变量名（产品组合根经 `retrieval_calls()` 读它）。
RETMAX_ENV = "RESEARCHOS_RETMAX"

#: 合法上界（`retmax` 是「一次取几条」，不是「翻多少页」：过大的值会拖垮一次 run）。
MAX_RETMAX = 100


def configured_retmax(environ: Any | None = None, *, project_retmax: int | None = None) -> int:
    """四级回落 → `retmax`：**显式参数 > 项目声明 > 环境变量 > `DEFAULT_RETMAX`**。

    GOAL-20261101-103 EC-05 把「项目声明」插在环境变量**之前**：在此之前 `retmax` 只到
    进程级 env ⇒ 同一控制面上的两个项目无法有不同的检索深度。插入这一级的硬约束是
    **不声明项目设置时逐字段不变**：`project_retmax is None` ⇒ 代码路径与改动前完全一致
    （下一行就是 `environ` 分支），所以既有装配方、既有判据、既有真跑读数全部不动。

    为什么非法值要抛而不是回落默认：静默回落会让「把条数调成 50」与「拼错了变量名」在
    读数上不可区分 —— 那正是本仓反复修掉的那类含混。**项目声明也走同一条范围判定**
    （`1…MAX_RETMAX`）：一个规则、一个错误消息来源，不给项目面开后门。
    """
    if project_retmax is not None:
        if not 1 <= project_retmax <= MAX_RETMAX:
            raise ValueError(
                f"project retmax must be between 1 and {MAX_RETMAX}, got {project_retmax}"
            )
        return project_retmax
    raw = (environ if environ is not None else os.environ).get(RETMAX_ENV)
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_RETMAX
    try:
        value = int(text)
    except ValueError as error:
        raise ValueError(f"{RETMAX_ENV} must be an integer, got {text!r}") from error
    if not 1 <= value <= MAX_RETMAX:
        raise ValueError(f"{RETMAX_ENV} must be between 1 and {MAX_RETMAX}, got {value}")
    return value


#: GOAL-20261125-117 EC-07：**PMC OA 全文开关**的环境变量名。值必须恰为 `"1"` 才算开
#: （与既有开关同一纪律：值必须恰为 "1"，不做真值解析。）
FULLTEXT_ENV = "RESEARCHOS_LITERATURE_FULLTEXT"


def full_text_enabled(environ: Any | None = None) -> bool:
    """开关是否打开（**唯一读取点**在 `services/api`，与 `configured_retmax` 同一位置）。"""
    source = environ if environ is not None else os.environ
    return str(source.get(FULLTEXT_ENV, "")).strip() == "1"


#: **镜像源声明**（GOAL-20261220-131 EC-04）：环境变量只提供**声明**（基址）。
#: 只有环境自检视图表明外网不可达（`online is not True`）且声明了镜像时，检索 provider
#: 基址才按声明回退（`mirror_decision`）；缺省无声明 / 外网可达 ⇒ 基址逐字等于旧值
#: （零回归）。镜像 host 必须落在 provider 的 `network_domains` 白名单内，否则
#: `assert_url_allowed` 在触网前点名拒绝。
MIRROR_ENV = "RESEARCHOS_EUROPE_PMC_MIRROR_BASE_URL"


def mirror_base_url(environ: dict[str, str] | None = None) -> str | None:
    """读取镜像基址声明（环境变量，缺省空 ⇒ None）。"""
    source = environ if environ is not None else os.environ
    value = str(source.get(MIRROR_ENV, "")).strip()
    return value or None


def mirror_base_url_for(
    environment: Any, *, environ: dict[str, str] | None = None
) -> dict[str, Any]:
    """按环境自检视图 + 声明的镜像源决定检索基址（无外网 + 有镜像 ⇒ 走镜像并标注来源）。"""
    from packages.application.run_orchestration.environment_check import mirror_decision

    declared = mirror_base_url(environ)
    mirrors: dict[str, str] = {"europe_pmc_mirror": declared} if declared else {}
    decision: dict[str, Any] = mirror_decision(environment, mirrors)
    return decision


def _epmc_config(environment: Any) -> Any:
    """Europe PMC 配置：全文开关 + 镜像回退（GOAL-20261220-131 EC-04）。

    外网不可达 + 声明镜像 ⇒ 基址按声明回退（并标注来源）；可达 / 未声明 ⇒ 沿用默认基址
    （零回归）。`environment=None`（读口未接线）⇒ 用声明镜像直接回退（声明本身即
    「不可达时使用」的运维承诺；可达性仍由调用方给视图）。
    """
    from dataclasses import replace

    from adapters.research_tools.europe_pmc import EuropePmcConfig

    config = EuropePmcConfig(
        min_request_interval_seconds=0.0,
        # GOAL-20261125-117 EC-07：**PMC OA 全文开关**（缺省关；开了才多取一次）。
        include_full_text=full_text_enabled(),
    )
    if environment is None:
        declared = mirror_base_url()
        return replace(config, base_url=declared) if declared else config
    decision = mirror_base_url_for(environment)
    if decision.get("status") == "mirror" and decision.get("base_url"):
        return replace(config, base_url=str(decision["base_url"]))
    return config


def retrieval_providers(
    *,
    artifacts: Any,
    credentials: Any,
    environment: Any = None,
) -> dict[str, Any]:
    """出厂检索 provider 实例（**构造期零出网**；健康探测才触网；failover 链见 `retrieval_calls`）。"""
    from adapters.research_tools.arxiv import ArxivConfig, ArxivProvider
    from adapters.research_tools.europe_pmc import EuropePmcProvider
    from adapters.research_tools.ncbi import NcbiEutilsProvider
    from adapters.research_tools.openalex import OpenAlexConfig, OpenAlexProvider
    from adapters.research_tools.web_allowlist import WebAllowlistConfig, WebAllowlistProvider

    return {
        EUROPE_PMC_ID: EuropePmcProvider(
            artifacts,
            config=_epmc_config(environment),
            # 运行链证据的准入会重算 digest ⇒ 任何大小的结果都必须落盘。
            spill_threshold_bytes=1,
        ),
        NCBI_ID: NcbiEutilsProvider(
            artifacts,
            credentials=credentials,
            spill_threshold_bytes=1,
        ),
        # GOAL-20261220-131 EC-08: arXiv backup academic source (run-chain only).
        ARXIV_ID: ArxivProvider(
            artifacts,
            config=ArxivConfig(min_request_interval_seconds=0.0),
            spill_threshold_bytes=1,
        ),
        # GOAL-20261220-131 EC-08：OpenAlex 元数据 / 引用图（运行链专用）。
        OPENALEX_ID: OpenAlexProvider(
            artifacts,
            config=OpenAlexConfig(min_request_interval_seconds=0.0),
            spill_threshold_bytes=1,
        ),
        # GOAL-20261220-131 EC-09：allowlist 网页搜索 / 抓取（运行链专用）。
        WEB_ALLOWLIST_ID: WebAllowlistProvider(
            artifacts,
            config=WebAllowlistConfig(min_request_interval_seconds=0.0),
            spill_threshold_bytes=1,
        ),
    }


#: 检索熔断阈值（GOAL-20261217-128 EC-06）：同一 run 内同一 provider 连续瞬时失败达
#: 这个数 ⇒ 该 provider 进 OPEN，本 run 内后续调用零请求跳过并记 `RETRIEVAL_OPEN_CIRCUIT`。
RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD = 2


def retrieval_calls(
    retmax: int | None = None,
    *,
    project_retmax: int | None = None,
    environment: Any = None,
) -> tuple[Any, ...]:
    """出厂检索的两步链：检索（query 来自上游问题）→ 读取（ids 来自上一步结果）。

    与 `tests/e2e/literature_chain_support.europepmc_calls()` **同形**（产品声明与判据声明
    各由自己的判据钉住，不许一边改了另一边静默跟随）。

    `retmax`（`GOAL-20261029-100` EC-04）：缺省 `None` ⇒ 读配置面；显式传值优先。
    `project_retmax`（`GOAL-20261101-103` EC-05）：项目级声明；四级回落见 `configured_retmax`。
    """
    from packages.application.run_orchestration.phase_capabilities import RunChainCall

    hits = configured_retmax(project_retmax=project_retmax) if retmax is None else retmax
    if not 1 <= hits <= MAX_RETMAX:
        raise ValueError(f"retmax must be between 1 and {MAX_RETMAX}, got {hits}")

    return (
        RunChainCall(
            provider_id=EUROPE_PMC_ID,
            tool_id=EUROPE_PMC_SEARCH_TOOL,
            capability="literature.search",
            arguments_from_input=QUERY_PATH,
            fixed_arguments={"retmax": hits},
            # **必须**标 phase：不标 ⇒ 每条调用在该 run 的**每一个** run_chain 相都会执行
            # （`planned_in_this_phase` 对 `phase_id is None` 一律返回 True）⇒ 问题相在
            # 上游产物还不存在时就去取 `research_question.query`，run 在检索前就失败。
            phase_id=RETRIEVAL_PHASE,
            # GOAL-20261215-127 EC-05：主源超时 / 不可用 ⇒ 回退第二检索源（按 provider 顺序）。
            # GOAL-20261220-131 EC-08：arXiv 作为第三后备源（failover 链末端）。
            failover_provider_ids=(NCBI_ID, ARXIV_ID),
            # GOAL-20261217-128 EC-06：同一 run 内连续失败达阈值 ⇒ 主源熔断（零请求跳过）。
            circuit_failure_threshold=RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD,
        ),
        RunChainCall(
            provider_id=EUROPE_PMC_ID,
            tool_id=EUROPE_PMC_READ_TOOL,
            capability="literature.read",
            ids_from_previous="ids",
            phase_id=RETRIEVAL_PHASE,
            failover_provider_ids=(NCBI_ID, ARXIV_ID),
            circuit_failure_threshold=RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD,
        ),
    )


def round_loop_calls(
    retmax: int | None = None, *, project_retmax: int | None = None
) -> tuple[Any, ...]:
    """两轮研究循环协议（`two_round_research_loop_v1`）的运行链调用表；按 `phase_id` 过滤。"""
    from packages.application.run_orchestration.phase_capabilities import RunChainCall

    hits = configured_retmax(project_retmax=project_retmax) if retmax is None else retmax
    if not 1 <= hits <= MAX_RETMAX:
        raise ValueError(f"retmax must be between 1 and {MAX_RETMAX}, got {hits}")

    def call(phase: str, provider: str, tool: str, **extra: Any) -> Any:
        return RunChainCall(provider_id=provider, tool_id=tool, phase_id=phase, **extra)

    ev = {"capability": "evidence.read", "run_id_argument": True}
    search = {
        "capability": "literature.search",
        "arguments_from_input": ("retrieval.query",),
        "fixed_arguments": {"retmax": hits},
        "failover_provider_ids": (NCBI_ID, ARXIV_ID),
        "circuit_failure_threshold": RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD,
    }
    artifact = {"capability": "artifact.read", "artifact_from_previous": "literature_search"}
    read = {
        "capability": "literature.read",
        "ids_from_previous": "content.ids",
        "requires_previous_ids": False,
        "failover_provider_ids": (NCBI_ID, ARXIV_ID),
        "circuit_failure_threshold": RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD,
    }
    return (
        call("round1", "m12_artifact", "evidence_read", **ev),
        call("round1", EUROPE_PMC_ID, EUROPE_PMC_SEARCH_TOOL, **search),
        call("round2", "m12_artifact", "evidence_read", **ev),
        call("round2", "m12_artifact", "artifact_read", **artifact),
        call("round2", EUROPE_PMC_ID, EUROPE_PMC_READ_TOOL, **read),
    )


__all__ = [
    "ARXIV_ID",
    "DEFAULT_RETMAX",
    "EUROPE_PMC_ID",
    "OPENALEX_ID",
    "WEB_ALLOWLIST_ID",
    "MAX_RETMAX",
    "NCBI_ID",
    "QUERY_PATH",
    "RETMAX_ENV",
    "FULLTEXT_ENV",
    "MIRROR_ENV",
    "RETRIEVAL_CIRCUIT_FAILURE_THRESHOLD",
    "configured_retmax",
    "full_text_enabled",
    "mirror_base_url",
    "mirror_base_url_for",
    "retrieval_calls",
    "retrieval_providers",
    "round_loop_calls",
]
