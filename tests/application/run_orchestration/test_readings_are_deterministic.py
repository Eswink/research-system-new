"""GOAL-20261202-122 EC-04：判词与配对**都由落盘事实决定**（`W-28` / `W-29`）。

**两件事，两条独立的判据**：

1. **退出码为 0 也写进判词**（`W-28`）：`execution_failure_reason` 此前在 `exit_code == 0`
   时落回 `"execution failed"` ⇒ 「判词可由落盘事实重算」对**成功退出**不成立。现在
   `None` 才落回旧文案；`0` 写 `execution failed (exit code 0)`（进程正常退出，失败在
   输出契约那一侧 —— 与「provider 没跑起来」是两件事）。
2. **脚本前后配对只认 `supersedes` 链**（`W-29`）：`script_readings` 此前用「id 后缀 +
   只在一侧出现 + 排序末项」三个启发式叠起来猜前后两版。现在：有唯一链 ⇒ 跟链；
   无链时两侧各恰一份且内容不同 ⇒ 直接配；其余 ⇒ `ScriptPairingError` **点名拒绝**，
   **不**取排序末项。

**反证臂**：把 `0` 分支改回 `not exit_code` ⇒ 第 1 条红；去掉无链时的拒绝（退回「取末项」）
⇒ 第 2 条红。
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from packages.application.experiments.classification import execution_failure_reason
from packages.application.run_orchestration import script_readings as readings
from packages.domain.workspace import ExecutionStatus

_PLAN = ":research_plan"


def _plan_body(script: str) -> str:
    return json.dumps({
        "content": json.dumps({
            "experiment_design": {"script_source": "authored", "script_text": script}
        })
    })


def _snapshot(**items: str) -> dict[str, str]:
    """`{artifact id: body}`（键名里的 `__` 换成 `:`，便于写成 kwargs）。"""
    return {key.replace("__", ":"): value for key, value in items.items()}


class TestTheExitCodeIsAlwaysNamed:
    """`W-28`：退出码在场就写进判词 —— 包括 `0`。"""

    def test_exit_code_zero_is_written(self) -> None:
        reason = execution_failure_reason(ExecutionStatus.FAILED, 0)
        assert reason == "execution failed (exit code 0)", reason

    def test_a_non_zero_exit_code_is_still_written(self) -> None:
        assert execution_failure_reason(ExecutionStatus.FAILED, 3) == (
            "execution failed (exit code 3)"
        )

    def test_a_missing_exit_code_keeps_the_old_text(self) -> None:
        """`None`（provider 没跑起来）⇒ 逐字回到既有文案，不编一个数。"""
        assert execution_failure_reason(ExecutionStatus.FAILED, None) == "execution failed"
        assert execution_failure_reason(ExecutionStatus.FAILED) == "execution failed"

    def test_a_timeout_never_carries_an_exit_code(self) -> None:
        """被杀掉的进程的退出码不是脚本的状态读数 ⇒ 超时逐字不带它。"""
        assert execution_failure_reason(ExecutionStatus.TIMED_OUT, 137) == "execution timed out"

    def test_the_criterion_bites(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """按压：退回「0 当没写」⇒ 第 1 条必红。"""
        import packages.application.experiments.classification as module

        def old_style(status: Any, exit_code: int | None = None) -> str | None:
            if status is ExecutionStatus.TIMED_OUT:
                return "execution timed out"
            if status is ExecutionStatus.FAILED:
                return (
                    "execution failed"
                    if not exit_code
                    else f"execution failed (exit code {exit_code})"
                )
            return None

        monkeypatch.setattr(module, "execution_failure_reason", old_style)
        assert module.execution_failure_reason(ExecutionStatus.FAILED, 0) == "execution failed", (
            "按压后仍带退出码 ⇒ 这条臂没咬合"
        )


class TestTheScriptPairFollowsTheChain:
    """`W-29`：有 `supersedes` 链 ⇒ 前 = 父、后 = 尖端（与 id 排序无关）。"""

    def test_a_chain_decides_the_pair_even_when_ids_sort_the_other_way(self) -> None:
        """父 id **字典序更大**（`zzz` > `aaa`）：按 id 取末项会选错，按链取不会。"""
        parent = f"zzz{_PLAN}"
        child = f"aaa{_PLAN}"
        before = {parent: _plan_body("print('v1')")}
        after = {parent: _plan_body("print('v1')"), child: _plan_body("print('v2')")}
        out = readings.script_readings(before, after, supersedes={child: parent})
        assert out["plan_before"] == parent, out
        assert out["plan_after"] == child, out
        assert out["changed"] is True, out

    def test_the_digests_match_the_written_bodies(self) -> None:
        parent, child = f"a{_PLAN}", f"b{_PLAN}"
        before = {parent: _plan_body("print('v1')")}
        after = {**before, child: _plan_body("print('v2')\nprint('more')")}
        out = readings.script_readings(before, after, supersedes={child: parent})
        assert out["digest_before"] == readings.text_digest("print('v1')"), out
        assert out["digest_after"] == readings.text_digest("print('v2')\nprint('more')"), out
        assert out["lines_before"] == 1 and out["lines_after"] == 2, out

    def test_no_script_in_the_artifact_is_not_a_pairing_error(self) -> None:
        """「这份计划没写脚本」是事实 ⇒ 字段 `None`，不抛（与歧义分开）。"""
        parent, child = f"a{_PLAN}", f"b{_PLAN}"
        before = {parent: json.dumps({"content": "prose only"})}
        after = {**before, child: json.dumps({"content": "prose only"})}
        out = readings.script_readings(before, after, supersedes={child: parent})
        assert out["digest_before"] is None and out["digest_after"] is None, out
        assert out["changed"] is False, out


class TestAnUnpairedScriptIsRefusedByName:
    """无链 ⇒ **点名拒绝**，不取排序末项（`W-29` 的靶子）。"""

    def test_two_plans_without_a_chain_are_refused(self) -> None:
        before = {f"a{_PLAN}": _plan_body("print('v1')")}
        after = {**before, f"b{_PLAN}": _plan_body("print('v2')")}
        with pytest.raises(readings.ScriptPairingError, match="supersedes chain"):
            readings.script_readings(before, after)

    def test_the_refusal_names_both_sides(self) -> None:
        before = {f"a{_PLAN}": _plan_body("print('v1')")}
        after = {**before, f"b{_PLAN}": _plan_body("print('v2')")}
        with pytest.raises(readings.ScriptPairingError) as caught:
            readings.script_readings(before, after)
        message = str(caught.value)
        assert f"a{_PLAN}" in message and f"b{_PLAN}" in message, message

    def test_an_unchanged_single_plan_is_refused(self) -> None:
        """两侧同 id 且内容相同 ⇒ 没有第二版可比较 ⇒ 点名（不写一个「无变化」的假读数）。"""
        same = {f"a{_PLAN}": _plan_body("print('v1')")}
        with pytest.raises(readings.ScriptPairingError, match="no second version"):
            readings.script_readings(same, dict(same))

    def test_a_single_plan_rewritten_in_place_is_paired(self) -> None:
        """同 id 但内容不同 ⇒ 可配（这是「同一条任务改写」的形态，不是歧义）。"""
        before = {f"a{_PLAN}": _plan_body("print('v1')")}
        after = {f"a{_PLAN}": _plan_body("print('v2')")}
        out = readings.script_readings(before, after)
        assert out["plan_before"] == out["plan_after"] == f"a{_PLAN}", out
        assert out["changed"] is True, out

    def test_three_plans_without_a_chain_are_refused(self) -> None:
        """三份且无链 ⇒ 同样点名（不因为「有一份只在一侧」就猜）。"""
        before = {f"a{_PLAN}": _plan_body("print('v1')")}
        after = {
            **before,
            f"b{_PLAN}": _plan_body("print('v2')"),
            f"c{_PLAN}": _plan_body("print('v3')"),
        }
        with pytest.raises(readings.ScriptPairingError, match="supersedes chain"):
            readings.script_readings(before, after)

    def test_the_criterion_bites(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """按压：退回「取排序末项」⇒ 上一条必不红（证明判据咬的是那个启发式）。"""
        monkeypatch.setattr(readings, "_unlinked_pair", lambda *args: (args[2][-1], args[3][-1]))
        before = {f"a{_PLAN}": _plan_body("print('v1')")}
        after = {**before, f"b{_PLAN}": _plan_body("print('v2')")}
        out = readings.script_readings(before, after)
        assert out["plan_after"] == f"b{_PLAN}", "按压后应退回「取末项」的旧行为"


class TestTheChainReaderReadsTheStore:
    """`plan_supersedes` 从制品店读父指针（快照只有文本，链在 meta 上）。"""

    def test_it_returns_only_artifacts_carrying_a_parent(self) -> None:
        from adapters.fakes import FakeArtifactStore
        from packages.domain.artifacts import Artifact
        from packages.domain.core import Digest

        store = FakeArtifactStore()
        body = b"{}"
        for artifact_id, parent in ((f"a{_PLAN}", None), (f"b{_PLAN}", f"a{_PLAN}")):
            store.put(
                Artifact(
                    id=artifact_id,
                    digest=Digest.of_bytes(body),
                    size_bytes=len(body),
                    media_type="application/json",
                    storage_uri=None,
                    created_by="system:test",
                    supersedes=parent,
                ),
                body,
            )
        assert readings.plan_supersedes(store, [f"a{_PLAN}", f"b{_PLAN}"]) == {
            f"b{_PLAN}": f"a{_PLAN}"
        }

    def test_an_absent_artifact_contributes_nothing(self) -> None:
        from adapters.fakes import FakeArtifactStore

        assert readings.plan_supersedes(FakeArtifactStore(), [f"ghost{_PLAN}"]) == {}
