#!/usr/bin/env python3
"""跑**记录面**门并留下可校验的见证（GOAL-20261202-123 EC-03 / EC-04）。

**它补哪一格**：`tools/run_m0_with_witness.py` 的受判面此前包含整个 `.cursor/`
（实测 10,762 个文件，其中 `.cursor/plans/**` 2,412 个）。后果是**写记录就失效**：
每补一行台账、每回填一个 run id，那枚见证立刻与当前树不等 ⇒ 必须再跑一次 16–20 分钟的
全量 m0。而收口顺序又把「翻终态 + 复检定稿」排在封见证之后 ⇒ 结构上必然多跑一次。

EC-03 把两件事拆开：m0 见证只管**产品面**（`WATCHED_PREFIXES` 去掉 `.cursor/`），
记录面由**本入口**单独取证。两枚见证**互不顶替**：

| 改动 | m0 见证 | 记录见证 |
| --- | --- | --- |
| 只改产品面 | **红**（须重跑） | 绿 |
| 只改记录面 | 绿 | **红**（须重跑） |
| 两边都改 | 红 | 红 |

**射程（EC-04 的硬约束，不得只取 `tests/tooling`）**：`tests/architecture/python/
test_record_face_is_covered_by_the_gate.py` 要求记录面覆盖**按行为**取证，且覆盖者
**在门里**。framework 八项里只有 `validate_bundle.py` 与 `governance-check/validate.py`
直接读 `.cursor/plans`；记录面判据还散在 `tests/architecture/python`
（`test_reproducibility_wording.py` 的 `_scan_files`、治理的 `iter_cursor_text_files`）。
所以 `CHECKS` 逐条列出**实际运行的** check，且包含那些覆盖者 —— 删掉任何一条都会让
`test_record_witness_matches_the_tree.py` 与覆盖判据同时判红（不得靠删判据达成收窄）。

**边界（如实登记）**：

- 本见证**不跑产品测试**（它只证明记录面）；产品面由 `M0-WITNESS.json` 证明。
- 它同样**如实记录红绿**：`green` 为 `False` 的见证仍写盘（「跑过但红了」不得退化成
  「没跑过」），由判据报告出来。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from gate_lock import GateLockBusy  # noqa: E402
from gate_lock import acquire as acquire_gate_lock  # noqa: E402
from witness_marker import marker_payload  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / ".cursor" / "plans" / "goals" / "evidence"
WITNESS = EVIDENCE / "RECORD-WITNESS.json"
MARKER = EVIDENCE / "RECORD-WITNESS.in-progress"
GREEN = "PASS: record-witness; 5 checks"

#: 受判面 = **记录面**（与 `test_record_face_is_covered_by_the_gate.RECORD_FACE_ROOTS` 同源，
#: 另含 `.cursor/` 下其余记录资产：规则、hook、skill 脚本与 releases）。
#: 为什么整片 `.cursor/`：治理的 `iter_cursor_text_files()` 扫的就是整片；只取
#: `.cursor/plans` 会让 `.cursor/skills/**` 的改动既不进产品见证也不进本见证（空洞）。
WATCHED_PREFIXES: tuple[str, ...] = (".cursor/",)

#: **自我指涉边界**：两枚见证（含进行中标记）都不在受判面里。
#: 与 `run_m0_with_witness.py` 的 `SELF_REFERENTIAL` 同手法：被描述者不参与描述，
#: 否则「写见证」这个动作就会让它自己失效。
SELF_REFERENTIAL: frozenset[str] = frozenset({
    ".cursor/plans/goals/evidence/RECORD-WITNESS.json",
    ".cursor/plans/goals/evidence/RECORD-WITNESS.in-progress",
    ".cursor/plans/goals/evidence/M0-WITNESS.json",
    ".cursor/plans/goals/evidence/M0-WITNESS.in-progress",
})

#: **两枚见证互不顶替的实现细节**：`tests/tooling` 里混着一条**产品面**判据 ——
#: `test_m0_witness_matches_the_tree.py::test_the_witness_is_for_the_tree_we_are_looking_at`
#: 断言的是 `M0-WITNESS.json` 覆盖当前产品面。若记录见证把它一起跑，产品面一改动就让
#: 记录见证变红 ⇒ 两层见证退化成一层（实测踩到：收窄 `.cursor/` 之后，`tests/tooling`
#: 的整片跑被这条产品面判据拖红，而记录面本身一个字节都没坏）。
#: 所以**显式 deselect** 那一条，并把它写进 `CHECKS` 读数面（不是偷偷少跑）。
DESELECTED: tuple[str, ...] = (
    "tests/tooling/test_m0_witness_matches_the_tree.py::"
    "test_the_witness_is_for_the_tree_we_are_looking_at",
)

#: 实际运行的 check（**逐条可读**，这是 EC-04 的读数面）。
#: 前两条是记录面判据的归属目录；后三条是 framework 组里直接读 `.cursor/` 的覆盖者
#: （`validate_bundle` / 治理）与规范页门。
CHECKS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "pytest-tests-tooling",
        (
            "-m",
            "pytest",
            "tests/tooling",
            "-q",
            *tuple(f"--deselect={item}" for item in DESELECTED),
        ),
    ),
    ("pytest-tests-architecture-python", ("-m", "pytest", "tests/architecture/python", "-q")),
    (
        "validate-bundle",
        ("-B", ".cursor/skills/system-spec-check/scripts/validate_bundle.py"),
    ),
    (
        "governance-check",
        ("-B", ".cursor/skills/governance-check/scripts/validate.py"),
    ),
    ("docs-consistency", ("-B", "tools/docs_consistency_check.py")),
)


def _git(*args: str) -> str:
    result = subprocess.run(
        ("git", *args), cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {result.stderr.strip()[:300]}")
    return result.stdout


def _watched(relative: str) -> bool:
    if relative in SELF_REFERENTIAL:
        return False
    return any(relative == prefix or relative.startswith(prefix) for prefix in WATCHED_PREFIXES)


def _hash_objects(paths: Sequence[str]) -> dict[str, str]:
    """`git hash-object` 批量取 blob 哈希（与 m0 见证同一口径，理由见那边的 docstring）。"""
    if not paths:
        return {}
    payload = "".join(relative + "\n" for relative in paths).encode("utf-8")
    result = subprocess.run(
        ("git", "hash-object", "--stdin-paths"),
        cwd=ROOT,
        input=payload,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace")[:300]
        raise SystemExit(f"git hash-object failed: {detail}")
    lines = result.stdout.decode("utf-8").split()
    if len(lines) != len(paths):
        raise SystemExit(f"git hash-object returned {len(lines)} hashes for {len(paths)} paths")
    return {relative: digest for relative, digest in zip(paths, lines, strict=True)}


def tree_fingerprint() -> dict[str, object]:
    """受判面（`.cursor/` 去掉自我指涉项）的内容指纹：HEAD + 逐文件 blob 哈希。"""
    head = _git("rev-parse", "HEAD").strip()
    tracked = [line for line in _git("ls-files", "-z").split("\0") if line]
    watched = [relative for relative in tracked if _watched(relative)]
    present = [relative for relative in watched if (ROOT / relative).is_file()]
    present_set = set(present)
    missing = [relative for relative in watched if relative not in present_set]
    hashes = _hash_objects(present)
    files: list[dict[str, str]] = [
        {"path": relative, "sha256": hashes[relative]} for relative in present
    ]
    files.extend({"path": relative, "sha256": ""} for relative in missing)
    files.sort(key=lambda item: item["path"])
    return {"head": head, "files": files}


def fingerprint_digest(fingerprint: dict[str, object]) -> str:
    canonical = json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def covered_files(fingerprint: dict[str, object]) -> list[dict[str, str]]:
    """参与覆盖判定的部分 = 内容清单（**不含 HEAD**，理由同 m0 见证）。"""
    files = fingerprint.get("files", [])
    assert isinstance(files, list)
    return files


def _run_checks() -> tuple[list[dict[str, object]], str]:
    """逐条跑 `CHECKS`；返回（逐条读数, 终态行）。

    **红也照记**：退出码与首行输出进 `checks[i]`，`green` 只在全绿时为真。
    """
    results: list[dict[str, object]] = []
    for name, arguments in CHECKS:
        command = [sys.executable, *arguments]
        print(f"$ {' '.join(command)}", flush=True)
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
        )
        combined = (completed.stdout or "") + (completed.stderr or "")
        print(combined, flush=True)
        results.append({
            "name": name,
            "command": " ".join(arguments),
            "exit_code": completed.returncode,
            "passed": completed.returncode == 0,
            "deselected": list(DESELECTED) if name == "pytest-tests-tooling" else [],
        })
    ok = True
    for item in results:
        if not item.get("passed"):
            ok = False
    names = ", ".join(str(item["name"]) for item in results if not item.get("passed"))
    terminal = GREEN if ok else f"FAILED: record-witness; failed checks: {names}"
    return results, terminal


def _record(
    before: dict[str, object],
    after: dict[str, object],
    checks: Sequence[dict[str, object]],
    terminal: str,
) -> dict[str, object]:
    return {
        "ran_at_head": before["head"],
        "fingerprint_before": before,
        "fingerprint_after": after,
        "tree_changed_during_the_run": before != after,
        "terminal_line": terminal,
        "green": terminal == GREEN,
        "checks": list(checks),
        "note": (
            "记录面见证：受判面 = .cursor/（两枚见证自身在自我指涉边界外）。"
            "它与 M0-WITNESS.json 互不顶替：产品面改动不该让本见证失效，"
            "记录面改动不该让 m0 见证失效。"
        ),
    }


def verify_only() -> int:
    """只重算当前树指纹并与已有见证比对（不跑门、不写见证）。退出码三态 0/1/2。"""
    if not WITNESS.is_file():
        print(f"覆盖不成立：见证不存在（{_label(WITNESS)}）", flush=True)
        return 2
    try:
        recorded = json.loads(WITNESS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"覆盖不成立：见证不可解析（{error}）", flush=True)
        return 2
    before = _rows(recorded.get("fingerprint_after"))
    now = _rows(tree_fingerprint())
    if before == now:
        print(f"覆盖成立：见证覆盖的就是当前这棵树（{len(now)} 个受判面文件）", flush=True)
        return 0
    added = sorted(now - before)
    removed = sorted(before - now)
    print(
        f"覆盖不成立：内容变了/新增 {len(added)} 项；见证里有而当前没有 {len(removed)} 项。",
        flush=True,
    )
    for path, digest in (added + removed)[:10]:
        print(f"  {path}  {digest}", flush=True)
    print(
        "修法：uv run --frozen --no-sync python -B tools/run_record_witness.py",
        flush=True,
    )
    return 1


def _label(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _rows(fingerprint: object) -> set[tuple[str, str]]:
    files = fingerprint.get("files", []) if isinstance(fingerprint, dict) else []
    return {(str(item.get("path")), str(item.get("sha256"))) for item in files}


def _run_and_write(args: argparse.Namespace) -> int:
    """非只读路径：取门锁 → 跑 checks → 写见证 → 释放（守 50 行函数上限）。"""
    # GOAL-20261217-128 EC-04：非只读入口取跨进程门锁（与 m0 见证共享 `gate` 锁）；
    # 第二窗口抢不到 ⇒ 明确拒绝（退出非 0、点名持有者），不静默并发。
    lock = None
    if not args.skip_run:
        try:
            lock = acquire_gate_lock("gate")
        except GateLockBusy as busy:
            print(f"refused: {busy}", flush=True)
            return 3
    try:
        before = tree_fingerprint()
        if args.skip_run:
            checks: list[dict[str, object]] = []
            terminal = ""
        else:
            MARKER.write_bytes(
                json.dumps(marker_payload(pid=os.getpid(), head=str(before["head"]))).encode(
                    "utf-8"
                )
            )
            try:
                checks, terminal = _run_checks()
            finally:
                MARKER.unlink(missing_ok=True)
        after = tree_fingerprint()
        record = _record(before, after, checks, terminal)
        WITNESS.parent.mkdir(parents=True, exist_ok=True)
        WITNESS.write_bytes(
            (json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode(
                "utf-8"
            )
        )
        print(f"\nwitness: {WITNESS.relative_to(ROOT)}", flush=True)
        print(f"fingerprint: {fingerprint_digest(after)}", flush=True)
        print(f"tree changed during the run: {record['tree_changed_during_the_run']}", flush=True)
        return 0 if record["green"] or args.skip_run else 1
    finally:
        if lock is not None:
            lock.release()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the record-face checks and write a witness.")
    parser.add_argument("--skip-run", action="store_true", help="只重算并写指纹（调试用）")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="只比对已有见证与当前树（不跑门、不写见证；退出码表达三态）",
    )
    args = parser.parse_args(argv)
    if args.verify_only:
        return verify_only()
    return _run_and_write(args)


if __name__ == "__main__":
    raise SystemExit(main())
