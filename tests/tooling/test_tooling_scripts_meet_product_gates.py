"""GOAL-20260928-023 EC-02 判据：被点名的 `tools/` 脚本也要过产品同款的四道门。
**为什么需要**：`tools/` **不在** `PRODUCT_ROOTS`（`("apps", "services", "packages",
"adapters", "tests")`）⇒ 落在 `tools/` 的脚本**不被** `python/product-lint` /
`format-check` / `typecheck` 与规模门覆盖。
本判据**不改** `PRODUCT_ROOTS` / 任何既有 check / m0 条数，只对**有界射程**跑同样四道：
1. `ruff format --check`；
2. `ruff check`（既有 `pyproject.toml` 已含 `max-complexity = 10` 与 `line-length = 100`）；
3. **规模**：函数 ≤ 50 行（`end_lineno - lineno + 1`）、文件 ≤ 450 行（`splitlines()`）；
4. `mypy`（既有 `strict = true`；**实测可稳定机械执行** ⇒ 无豁免）。
**射程写在判据源码里**（承 MEM-141：只靠文档取射程会被改文案绕过）：必备清单 `IN_SCOPE`
（源码里固化；每加一个脚本都要**显式**加进来，见分区判据）+ 规范页点名的脚本；**不得**是
「扫整个 `tools/`」：既有 lint / format 错 ⇒ 以**清单 + 理由**登记在 `LEGACY_OUT_OF_SCOPE`。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONVENTIONS_DOC = ROOT / "docs" / "architecture" / "RECHECK_SCRIPT_CONVENTIONS.md"
TOOLS_DIR = "tools"

#: 规范页里「点名一个脚本」的合法形态（**通配写法不算点名**）。
_SCRIPT_PATH = re.compile(r"tools/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.py")

#: **必备清单**（源码里固化；射程下界由它给出，不由文档给出）。射程**之外**的历史遗留
#: 单列在 `tests/tooling/tooling_legacy.py`：本文件贴着 450 行硬上限。语义不变。
from tests.tooling.tooling_legacy import LEGACY_OUT_OF_SCOPE  # noqa: E402
from tests.tooling.tooling_product_gates import (  # noqa: E402
    format_problems,
    lint_problems,
    size_problems,
    typecheck_problems,
)

IN_SCOPE: tuple[str, ...] = (
    "tools/run_m0_with_witness.py",
    "tools/two_tree_recheck.py",
    "tools/closeout_recheck_assertions.py",
    "tools/verify_goal023_closeout.py",
    "tools/verify_goal024_closeout.py",
    "tools/verify_goal025_closeout.py",
    "tools/verify_goal026_closeout.py",
    "tools/audit_goal026_ledger.py",
    "tools/research_mcp_server.py",
    "tools/research_mcp_live.py",
    "tools/verify_goal027_closeout.py",
    "tools/audit_goal028_ledger.py",
    "tools/verify_goal028_closeout.py",
    "tools/closeout_recheck_tools.py",
    "tools/verify_goal029_closeout.py",
    "tools/verify_goal030_closeout.py",
    "tools/goal031_closeout_assertions.py",
    "tools/verify_goal031_closeout.py",
    "tools/goal032_closeout_assertions.py",
    "tools/verify_goal032_closeout.py",
    "tools/goal033_closeout_assertions.py",
    "tools/verify_goal033_closeout.py",
    "tools/goal034_closeout_assertions.py",
    "tools/verify_goal034_closeout.py",
    "tools/goal035_closeout_assertions.py",
    "tools/verify_goal035_closeout.py",
    "tools/goal036_closeout_assertions.py",
    "tools/verify_goal036_closeout.py",
    "tools/goal037_closeout_assertions.py",
    "tools/verify_goal037_closeout.py",
    "tools/goal038_closeout_assertions.py",
    "tools/verify_goal038_closeout.py",
    "tools/goal039_closeout_assertions.py",
    "tools/verify_goal039_closeout.py",
    "tools/goal040_closeout_assertions.py",
    "tools/verify_goal040_closeout.py",
    "tools/goal041_closeout_assertions.py",
    "tools/verify_goal041_closeout.py",
    "tools/goal042_closeout_assertions.py",
    "tools/verify_goal042_closeout.py",
    "tools/goal043_closeout_assertions.py",
    "tools/verify_goal043_closeout.py",
    "tools/goal044_closeout_assertions.py",
    "tools/verify_goal044_closeout.py",
    "tools/goal045_closeout_assertions.py",
    "tools/verify_goal045_closeout.py",
    "tools/goal046_closeout_assertions.py",
    "tools/verify_goal046_closeout.py",
    "tools/goal047_closeout_assertions.py",
    "tools/verify_goal047_closeout.py",
    "tools/goal048_closeout_assertions.py",
    "tools/verify_goal048_closeout.py",
    "tools/goal049_closeout_assertions.py",
    "tools/verify_goal049_closeout.py",
    "tools/goal050_closeout_assertions.py",
    "tools/verify_goal050_closeout.py",
    "tools/goal051_closeout_assertions.py",
    "tools/verify_goal051_closeout.py",
    "tools/goal052_closeout_assertions.py",
    "tools/verify_goal052_closeout.py",
    "tools/goal053_closeout_assertions.py",
    "tools/verify_goal053_closeout.py",
    "tools/goal054_closeout_assertions.py",
    "tools/verify_goal054_closeout.py",
    "tools/goal055_closeout_assertions.py",
    "tools/verify_goal055_closeout.py",
    "tools/goal056_closeout_assertions.py",
    "tools/verify_goal056_closeout.py",
    "tools/goal057_closeout_assertions.py",
    "tools/verify_goal057_closeout.py",
    "tools/goal058_closeout_assertions.py",
    "tools/verify_goal058_closeout.py",
    "tools/goal059_closeout_assertions.py",
    "tools/verify_goal059_closeout.py",
    "tools/goal060_closeout_assertions.py",
    "tools/verify_goal060_closeout.py",
    "tools/goal061_closeout_assertions.py",
    "tools/verify_goal061_closeout.py",
    "tools/goal062_closeout_assertions.py",
    "tools/verify_goal062_closeout.py",
    "tools/goal063_closeout_assertions.py",
    "tools/verify_goal063_closeout.py",
    "tools/goal064_closeout_assertions.py",
    "tools/verify_goal064_closeout.py",
    "tools/goal065_closeout_assertions.py",
    "tools/verify_goal065_closeout.py",
    "tools/goal066_closeout_assertions.py",
    "tools/verify_goal066_closeout.py",
    "tools/goal067_closeout_assertions.py",
    "tools/verify_goal067_closeout.py",
    "tools/goal068_closeout_assertions.py",
    "tools/verify_goal068_closeout.py",
    "tools/goal069_closeout_assertions.py",
    "tools/verify_goal069_closeout.py",
    "tools/goal070_closeout_assertions.py",
    "tools/verify_goal070_closeout.py",
    "tools/goal071_closeout_assertions.py",
    "tools/verify_goal071_closeout.py",
    "tools/goal072_closeout_assertions.py",
    "tools/verify_goal072_closeout.py",
    "tools/goal073_closeout_assertions.py",
    "tools/verify_goal073_closeout.py",
    "tools/goal074_closeout_assertions.py",
    "tools/verify_goal074_closeout.py",
    "tools/goal075_closeout_assertions.py",
    "tools/verify_goal075_closeout.py",
    "tools/goal077_closeout_assertions.py",
    "tools/verify_goal077_closeout.py",
    "tools/goal078_closeout_assertions.py",
    "tools/verify_goal078_closeout.py",
    "tools/goal079_closeout_assertions.py",
    "tools/verify_goal079_closeout.py",
    "tools/goal080_closeout_assertions.py",
    "tools/verify_goal080_closeout.py",
    "tools/goal081_closeout_assertions.py",
    "tools/verify_goal081_closeout.py",
    "tools/goal082_closeout_assertions.py",
    "tools/verify_goal082_closeout.py",
    "tools/goal083_closeout_assertions.py",
    "tools/verify_goal083_closeout.py",
    "tools/goal084_closeout_assertions.py",
    "tools/verify_goal084_closeout.py",
    "tools/goal085_closeout_assertions.py",
    "tools/verify_goal085_closeout.py",
    "tools/goal086_closeout_assertions.py",  # GOAL-20261018-086 EC-05：验证器 + 断言集。
    "tools/verify_goal086_closeout.py",
    "tools/goal087_closeout_assertions.py",  # GOAL-20261018-087 EC-05：同上。
    "tools/verify_goal087_closeout.py",
    "tools/goal088_closeout_assertions.py",  # GOAL-20261018-088 EC-05：同上。
    "tools/verify_goal088_closeout.py",
    "tools/goal089_closeout_assertions.py",
    "tools/verify_goal089_closeout.py",
    "tools/goal091_closeout_assertions.py",
    "tools/verify_goal091_closeout.py",
    # GOAL-20261021-092 EC-05：读取器 + 解析原语 + 收口资产（纯收紧）。
    "tools/next_round_charter.py",
    "tools/charter_parse.py",
    "tools/goal092_closeout_assertions.py",
    "tools/verify_goal092_closeout.py",
    # GOAL-20261022-093 EC-05：收口验证器 + 断言集（纯收紧 ⇒ 只增不删）。
    "tools/goal093_closeout_assertions.py",
    "tools/verify_goal093_closeout.py",
    # GOAL-20261022-094 EC-05：收口验证器 + 断言集（纯收紧 ⇒ 只增不删）。
    "tools/goal094_closeout_assertions.py",
    "tools/verify_goal094_closeout.py",
    "tools/goal096_closeout_assertions.py",
    "tools/verify_goal096_closeout.py",  # GOAL-096
    "tools/goal097_closeout_assertions.py",
    "tools/verify_goal097_closeout.py",
    # GOAL-098 靶子 3：回填 076/090/095 三个从未存在的验证器（`_CUTOFF_SEQ = 64` 让它们不判红）。
    "tools/goal076_closeout_assertions.py",
    "tools/verify_goal076_closeout.py",
    "tools/goal090_closeout_assertions.py",
    "tools/verify_goal090_closeout.py",
    "tools/goal095_closeout_assertions.py",
    "tools/verify_goal095_closeout.py",
    "tools/goal098_closeout_assertions.py",
    "tools/goal098_model_independence.py",  # GOAL-098
    # GOAL-20261119-115 EC-08：收口断言集（换站 / 零价 / 四类失败模式 / 三次读数 / advisory）
    "tools/goal115_closeout_assertions.py",
    "tools/verify_goal115_closeout.py",
    "tools/verify_goal098_closeout.py",
    "tools/goal099_closeout_assertions.py",  # GOAL-099 EC-05（纯收紧）
    "tools/verify_goal099_closeout.py",
    "tools/goal100_closeout_assertions.py",
    "tools/verify_goal100_closeout.py",
    "tools/goal101_closeout_assertions.py",  # GOAL-20261030-101 EC-05（同批：verify_goal101）
    "tools/verify_goal101_closeout.py",
    "tools/verify_goal102_closeout.py",
    "tools/goal102_closeout_assertions.py",
    "tools/goal103_closeout_assertions.py",  # GOAL-103
    "tools/verify_goal103_closeout.py",
    "tools/goal104_closeout_assertions.py",
    "tools/goal104_credential_faces.py",
    "tools/verify_goal104_closeout.py",
    "tools/goal105_closeout_assertions.py",
    "tools/verify_goal105_closeout.py",  # GOAL-105
    "tools/goal106_closeout_assertions.py",
    "tools/goal106_record_assertions.py",
    "tools/verify_goal106_closeout.py",  # GOAL-106 EC-06
    "tools/citation_corpus_report.py",  # GOAL-107 EC-05
    "tools/goal107_closeout_assertions.py",
    "tools/verify_goal107_closeout.py",  # GOAL-107 EC-13：语料读数入口
    "tools/goal108_closeout_assertions.py",
    "tools/verify_goal108_closeout.py",  # GOAL-20261111-108 EC-11：换站 + 分工 + 可靠性
    "tools/ablation_report.py",  # GOAL-20261111-109 EC-04：配对消融读数表 + MIN_CORPUS 门
    "tools/goal109_closeout_assertions.py",
    "tools/verify_goal109_closeout.py",  # GOAL-20261111-109 EC-07：消融收口
    "tools/goal110_closeout_assertions.py",
    "tools/verify_goal110_closeout.py",  # GOAL-20261111-110 EC-05：证据处置闭环收口
    "tools/goal111_closeout_assertions.py",
    "tools/verify_goal111_closeout.py",  # GOAL-20261111-111 EC-05：面板判词可核验收口
    "tools/goal112_closeout_assertions.py",
    "tools/verify_goal112_closeout.py",  # GOAL-20261111-112 EC-06：生成级启用面收口
    "tools/goal113_closeout_assertions.py",
    "tools/verify_goal113_closeout.py",  # GOAL-20261114-113 EC-10：记忆最后一米收口
    "tools/goal114_closeout_assertions.py",  # GOAL-20261117-114 EC-10：配对消融读数
    "tools/verify_goal114_closeout.py",  # GOAL-20261117-114 EC-10：配对消融读数收口
    "tools/charter_progress.py",
    "tools/check_ledger_run_attribution.py",
    # ZCode 侧门禁：技能正文只经 Skill 工具加载（纯收紧 ⇒ 只增不删）。
    "tools/zcode-hooks/skill_invocation_guard.py",
    "tools/zcode-hooks/skill_index_context.py",
    # GOAL-20261120-116 EC-02：外部基准适配器（契约见 tests/benchmarks/…）。
    "tools/rcb_agent.py",
    # GOAL-20261125-117 EC-01：完成率基线读数（交付型：跑真模型、逐次落盘、可续跑）。
    "tools/goal117_baseline_support.py",
    "tools/goal117_completion_baseline.py",
    "tools/goal117_closeout_assertions.py",  # GOAL-20261125-117 EC-09：收口验证器 + 断言集。
    "tools/verify_goal116_closeout.py",
    "tools/verify_goal117_closeout.py",
    "tools/goal118_closeout_assertions.py",
    "tools/verify_goal118_closeout.py",
    "tools/goal116_closeout_assertions.py",
    "tools/verify_run_reproducibility.py",  # GOAL-117 EC-03：审计制品的 recheck_command。
    "tools/goal119_completion_ab.py",  # GOAL-20261130-119 EC-06：A/B 读数（交付型）
    "tools/goal119_closeout_assertions.py",  # GOAL-20261130-119 EC-09：读数面断言集
    "tools/verify_goal119_closeout.py",
    "tools/goal120_live_experiments.py",
    "tools/goal120_live_config.py",
    "tools/goal120_run_support.py",
    "tools/goal120_closeout_assertions.py",
    "tools/verify_goal120_closeout.py",  # GOAL-20261201-120 EC-07
    "tools/goal122_authored_readings.py",
    "tools/goal122_readings_support.py",
    "tools/goal122_closeout_assertions.py",
    "tools/verify_goal122_closeout.py",
    # GOAL-123 EC-03 记录面入口；GOAL-124 的见证判定、复验读数、刷新入口与收口资产。
    "tools/run_record_witness.py",
    "tools/goal123_closeout_assertions.py",
    "tools/verify_goal123_closeout.py",
    "tools/witness_marker.py",
    "tools/goal124_backend_readings.py",
    "tools/goal124_backend_recheck.py",
    "tools/refresh_free_model_catalog.py",
    "tools/goal124_closeout_assertions.py",
    "tools/verify_goal124_closeout.py",
    # GOAL-125 收口资产（前端调用点/页面身份 + 自托管交付两处阻断）。
    "tools/goal125_closeout_assertions.py",
    "tools/verify_goal125_closeout.py",
    # GOAL-126 收口资产（循环稳态 + 出网白名单）。
    "tools/goal126_closeout_assertions.py",
    "tools/verify_goal126_closeout.py",
    "tools/goal126_live_support.py",
    "tools/goal126_live_readings.py",
    "tools/goal127_closeout_assertions.py",
    "tools/verify_goal127_closeout.py",
    # GOAL-128 EC-04：跨进程工作树门锁（两个见证入口共享它取锁）。
    "tools/gate_lock.py",
    # GOAL-128 收口资产（八 EC 断言集 + 收口验证器）。
    "tools/goal128_closeout_assertions.py",
    "tools/verify_goal128_closeout.py",
    # GOAL-129 收口资产（七 EC 断言集 + 收口验证器）。
    "tools/goal129_closeout_assertions.py",
    "tools/verify_goal129_closeout.py",
    # GOAL-130 收口资产（八 EC 断言集 + 收口验证器）。
    "tools/goal130_closeout_assertions.py",
    "tools/verify_goal130_closeout.py",
    # GOAL-131 收口资产（十 EC 断言集 + 收口验证器）。
    "tools/goal131_closeout_assertions.py",
    "tools/verify_goal131_closeout.py",
    # GOAL-132 收口资产（八 EC 断言集 + 收口验证器）与 live run 工具。
    "tools/goal132_closeout_assertions.py",
    "tools/verify_goal132_closeout.py",
    "tools/goal132_live_run.py",
    # GOAL-130 EC-06：Command Code 五模型只读能力 probe 入口。
    "tools/probe_commandcode_capabilities.py",
)


def tools_python_scripts() -> tuple[str, ...]:
    """`tools/` 下的全部 `.py`（**不**跟随符号链接：悬空链接会让 `rglob` 炸）。"""
    found: list[str] = []
    for base, directories, files in os.walk(ROOT / TOOLS_DIR, followlinks=False):
        directories[:] = [item for item in directories if item != "__pycache__"]
        for name in files:
            if name.endswith(".py"):
                found.append(Path(base).joinpath(name).relative_to(ROOT).as_posix())
    return tuple(sorted(found))


def doc_named_scripts() -> tuple[str, ...]:
    """规范页点名的 `tools/**.py`（推导出射程，不需手改清单）。

    只认**真实路径形态**；`tools/**.py` 这类通配写法是散文泛指、**不是**点名（把它
    当路径会让射程引用一个不存在的文件 —— 本判据第一次自跑就抓到了这一点）。
    """
    text = CONVENTIONS_DOC.read_text(encoding="utf-8") if CONVENTIONS_DOC.is_file() else ""
    named: set[str] = set()
    for token in text.replace("`", " ").split():
        cleaned = token.strip("()[]<>,.;:\"'")
        if _SCRIPT_PATH.fullmatch(cleaned):
            named.add(cleaned)
    return tuple(sorted(named))


def scope() -> tuple[str, ...]:
    """射程 = 必备清单 ∪ 规范页点名。"""
    return tuple(sorted(set(IN_SCOPE) | set(doc_named_scripts())))


def test_the_pinned_scope_contains_the_entry_and_the_assertion_set() -> None:
    """射程的**下界来自判据源码**：必备清单里必须有入口与标准收口断言集。"""
    required = ("tools/two_tree_recheck.py", "tools/closeout_recheck_assertions.py")
    missing = [item for item in required if item not in IN_SCOPE]
    assert not missing, f"必备清单缺少 {missing} ⇒ 射程下界不能只靠文档"
    assert set(IN_SCOPE) <= set(scope()), "推导出的射程吞掉了必备清单"


def test_doc_named_scripts_exist_and_join_the_scope() -> None:
    """规范页点名的脚本必须**存在**，且自动进入射程。"""
    named = doc_named_scripts()
    assert named, "规范页没有点名任何 tools/ 脚本 ⇒ 推导面失效"
    for relative in named:
        assert ROOT.joinpath(*relative.split("/")).is_file(), f"规范页点名的 {relative} 不存在"
        assert relative in scope(), f"规范页点名的 {relative} 没有进入射程"


def test_scope_partitions_every_tools_script_explicitly() -> None:
    """**清单增删必须显式**：`tools/` 下每个 `.py` 都恰好落在射程内或登记在案。"""
    inventory = set(tools_python_scripts())
    in_scope = set(scope())
    legacy = dict(LEGACY_OUT_OF_SCOPE)
    overlap = sorted(in_scope & set(legacy))
    assert not overlap, f"同一条脚本既在射程内又被登记为遗留：{overlap}"
    unclassified = sorted(inventory - in_scope - set(legacy))
    assert not unclassified, (
        f"这些 tools/ 脚本没有分类（新增脚本必须显式决定是否纳入射程）：{unclassified}"
    )
    stale = sorted((in_scope | set(legacy)) - inventory)
    assert not stale, f"清单引用了不存在的脚本（清单已陈旧）：{stale}"
    missing_reasons = sorted(path for path, reason in LEGACY_OUT_OF_SCOPE if not reason.strip())
    assert not missing_reasons, f"这些遗留条目没有给出理由：{missing_reasons}"
    assert len(legacy) >= 30, f"遗留清单只有 {len(legacy)} 条 ⇒ 疑似被清空"


def test_in_scope_scripts_are_formatted() -> None:
    problems = format_problems(ROOT, scope())
    assert not problems, "; ".join(problems)


def test_in_scope_scripts_pass_ruff_check() -> None:
    problems = lint_problems(ROOT, scope())
    assert not problems, "; ".join(problems)


def test_in_scope_scripts_pass_mypy() -> None:
    problems = typecheck_problems(ROOT, scope())
    assert not problems, "; ".join(problems)


def test_in_scope_scripts_respect_the_size_limits() -> None:
    problems = size_problems(ROOT, scope())
    assert not problems, "; ".join(problems)


def _broken_tree(directory: Path) -> Path:
    """一棵最小的「树」：一个同时违反四道门的脚本（去格式化 / 未用导入 / 未注解 / 超长函数）。"""
    target = directory / "tools" / "broken_probe.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(f"    step_{index} = {index}" for index in range(60))
    target.write_text(
        "import os\n\n\ndef broken(x):\n" + body + "\n    return 'single-quoted'\n",
        encoding="utf-8",
        newline="\n",
    )
    return target


def test_every_gate_actually_detects_a_broken_script(tmp_path: Path) -> None:
    """**判据自身按压**：四道门各自都能在一个人造坏脚本上报出问题（不是恒真）。

    没有这一例，「四道门全绿」可能只是四个**空转**的函数。
    """
    _broken_tree(tmp_path)
    relative = ["tools/broken_probe.py"]
    detected = {
        "format": format_problems(tmp_path, relative),
        "lint": lint_problems(tmp_path, relative),
        "mypy": typecheck_problems(tmp_path, relative),
        "size": size_problems(tmp_path, relative),
    }
    silent = sorted(name for name, problems in detected.items() if not problems)
    assert not silent, f"这些门在人造坏脚本上**没有**报出问题 ⇒ 门是空转的：{silent}"
