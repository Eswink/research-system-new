#!/usr/bin/env python3
"""跑全量 m0 并留下**可校验的见证**（GOAL-20261020-090）。

**它补哪一格**：m0 的证据**只在它实际运行的那棵工作树上成立**。既有协议
（`docs/architecture/LOCAL_GATE_PROTOCOL.md` 的「记录面覆盖」）规定了顺序
「写记录 → 记录面判据 → 全量门」，但那条纪律此前**只靠人记住**：GOAL-089 的收口
为此多跑了三次全量 m0（每次约 16 分钟独占），因为每多一次记录提交，上一次的终态行
就失效一次。散文没有咬住它 —— 本入口给纪律装上一个**证据面**。

**做法**（三步，全部机械）：

1. 跑门前算**受判面指纹**：`git rev-parse HEAD` + 工作树的脏文件清单（路径 + 状态码）
   + 每个脏文件的 `sha256`。它回答「门跑的是**哪棵树**」。
2. 跑 `run_all_checks --profile m0 --keep-going`（canonical 调用，`uv run` 语义由调用方保证）。
3. 无论红绿，把 `{verdict, terminal_line, fingerprint}` 写进
   `.cursor/plans/goals/evidence/M0-WITNESS.json`（**树内**、内容寻址、可复核）。

**判据**（`tests/tooling/test_m0_witness_matches_the_tree.py`）读这份见证并重算**当前**树的
指纹，两者相等 ⇒ 「最后一次 m0 覆盖的就是现在这棵树」。不相等 ⇒ 判红并点名差在哪个文件
⇒ 「记录写完又改了树却没重跑门」这一类不再隐形。

**边界（如实登记）**：

* 见证是**过程事实**，不是「门一定过了」：`verdict` 字段如实记录红绿，红也照记
  （否则「跑过但红了」会退化成「没跑过」）。
* 它**不**校验 `run_all_checks` 有没有真的执行完 23 项 —— 那是终态行的职责
  （`PASS: profile=m0; 23 deterministic checks`），本入口只把该行原样抄进见证。
* 它**不**替代 CI：本地见证说明「本地这棵树跑过」，CI 说明「推送后的树跑过」，两者
  覆盖的对象不同。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from gate_lock import GateLockBusy  # noqa: E402
from gate_lock import acquire as acquire_gate_lock  # noqa: E402
from witness_marker import marker_payload  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WITNESS = ROOT / ".cursor" / "plans" / "goals" / "evidence" / "M0-WITNESS.json"
#: **进行中标记**（见 `main` 的注释）：存在 ⇒ 本次 m0 正由本入口运行，见证尚未写。
#: 落点与见证同目录；`SELF_REFERENTIAL` 里一并排除（否则它自己会改动受判面）。
MARKER = ROOT / ".cursor" / "plans" / "goals" / "evidence" / "M0-WITNESS.in-progress"
RUNNER = ROOT / ".cursor" / "skills" / "cursor-framework-check" / "scripts" / "run_all_checks.py"
GREEN = "PASS: profile=m0; 23 deterministic checks"

#: 受判面的根：门实际检查的那些目录。见证只对这些目录里的改动敏感 ——
#: 改 `docs/` 里的普通说明页也算（`docs-consistency` 会读），所以这里取**门的收集面**
#: 而不是「产品代码」的窄面。`scratch/` 与 `.venv` 在 gitignore 里，天然不出现。
#:
#: **`.cursor/` 不在这里**（GOAL-20261202-123 EC-03 的两层见证）：它此前让整枚见证
#: 「写记录就失效」—— 实测受判面 10,762 个文件、其中 `.cursor/plans/**` 2,412 个，
#: 于是每补一行台账都要重跑一次 16–20 分钟的全量 m0。记录面改由
#: `tools/run_record_witness.py` 单独取证，两枚**互不顶替**：产品面改动让这枚红、
#: 记录面改动让它绿。**不要**把 `.cursor/` 加回来（`test_m0_witness_matches_the_tree.py`
#: 有一条显式断言钉住这一点）。
WATCHED_PREFIXES: tuple[str, ...] = (
    "apps/",
    "services/",
    "packages/",
    "adapters/",
    "tests/",
    "tools/",
    "examples/",
    "schemas/",
    "docs/",
    "Makefile",
    "pyproject.toml",
    "package.json",
    "pnpm-lock.yaml",
    "uv.lock",
)


#: **自我指涉边界**：见证文件本身**不在**受判面里。
#: 若把见证算进去，写见证这个动作就改变了它所描述的那棵树 ⇒ 每次写都自我失效
#: （GOAL-090 实测：`--skip-run` 写完立刻判红，差的正是这个文件）。
#: 这与宪章「自我指涉边界在收口 tip 那一行闭合」是同一手法：被描述者不参与描述。
#:
#: `.cursor/` 整片已不在 `WATCHED_PREFIXES` 里，所以这几条现在是**双保险**：
#: 记录见证（`tools/run_record_witness.py`）的受判面 = `.cursor/`，它必须把
#: **两枚**见证都排除，否则「重封 m0 见证」会让记录见证失效（反之亦然）。
SELF_REFERENTIAL: frozenset[str] = frozenset({
    ".cursor/plans/goals/evidence/M0-WITNESS.json",
    ".cursor/plans/goals/evidence/M0-WITNESS.in-progress",
    ".cursor/plans/goals/evidence/RECORD-WITNESS.json",
    ".cursor/plans/goals/evidence/RECORD-WITNESS.in-progress",
})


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


def tree_fingerprint() -> dict[str, object]:
    """当前树的指纹：HEAD + **受判面文件内容**的 blob 哈希清单。

    **两次 CI 判红定下的口径**（GOAL-090 实测，两次都是本地全绿、CI 判红）：

    1. **不能是「脏文件清单」**（第一版）：本地跑门时工作树有未提交改动、CI 是干净检出
       ⇒ 同一个提交在两处指纹**永远不相等** ⇒ 判据在 CI 上恒红。
    2. **也不能是「工作树字节的 sha256」**（第二版）：本仓 `.gitattributes` 是
       `* text=auto eol=lf` ⇒ Windows 工作树检出为 CRLF、Linux 为 LF ⇒ 同一份内容在
       两个平台字节不同（实测 489 个文件 hash 全不同）⇒ 仍然恒红。

    **最终口径 = `git hash-object`**：它取的是 git **归一化之后**的 blob 内容哈希，
    与平台行尾无关、与工作树是否干净无关 ⇒ 干净检出与「已提交 + 工作树同内容」给出
    **同一个**指纹；只有**内容**真的变了才变。这问的正是「门看到的内容现在还在不在」。

    `git hash-object` 按批调用（`--stdin-paths`）一次算完 4500+ 个文件，避免逐文件起进程。
    """
    head = _git("rev-parse", "HEAD").strip()
    tracked = [line for line in _git("ls-files", "-z").split("\0") if line]
    watched = [relative for relative in tracked if _watched(relative)]
    present = [relative for relative in watched if (ROOT / relative).is_file()]
    missing = [relative for relative in watched if relative not in set(present)]
    hashes = _hash_objects(present)
    files: list[dict[str, str]] = [
        {"path": relative, "sha256": hashes[relative]} for relative in present
    ]
    # 被跟踪但工作树里已删除 ⇒ 记为空哈希（这也是一种内容状态，不能静默略过）。
    files.extend({"path": relative, "sha256": ""} for relative in missing)
    files.sort(key=lambda item: item["path"])
    return {"head": head, "files": files}


def covered_files(fingerprint: dict[str, object]) -> list[dict[str, str]]:
    """指纹里**参与覆盖判定**的部分 = 受判面文件的内容清单（**不含 HEAD**）。

    **为什么把 HEAD 排除在比较之外**（GOAL-090 第三次 CI 实测）：见证在提交**之前**的
    工作树上写下，而 CI 检查的是那个提交**之后**的 HEAD ⇒ 两次运行的 `head` 必然不同，
    即使受判面**一个字节都没变**（实测：`3ad1279b` 的 CI 报「内容变了/新增 0 项、
    见证有而当前没有 0 项」，只因 HEAD 从 `67ea1e87` 变成 `3ad1279b`）。

    提交**不改内容** ⇒ 它不该影响「门看到的内容还在不在」。`head` 仍留在见证里
    （供人读「这是在哪次提交上跑的」），但**不参与**覆盖判定。
    这与「见证绑定的是内容、不是 git 状态」是同一条纪律的第二次应用。
    """
    files = fingerprint.get("files", [])
    assert isinstance(files, list)
    return files


def _hash_objects(paths: list[str]) -> dict[str, str]:
    """`git hash-object` 批量取 blob 哈希（**归一化后**的内容哈希，跨平台可比）。

    为什么不用 `hashlib.sha256(工作树字节)`：本仓 `.gitattributes` 是
    `* text=auto eol=lf` ⇒ Windows 检出 CRLF、Linux 检出 LF，字节不同而内容相同。
    实测：同一提交在 CI 上 489 个文件 hash 全不同 ⇒ 判据恒红。
    `hash-object` 走 git 自己的归一化，因此是**唯一**跨平台稳定的口径。
    """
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


def fingerprint_digest(fingerprint: dict[str, object]) -> str:
    """指纹的稳定摘要（见证与判据用同一个算法，避免两边各算一套）。"""
    canonical = json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _terminal_line(log: str) -> str:
    for line in log.splitlines():
        if line.startswith("PASS: profile=m0;") or line.startswith("FAILED:"):
            return line.strip()
    return ""


def _run_gate(head: str) -> tuple[str, int]:
    """跑一次 canonical 全量 m0（带**进行中标记**）；返回（日志, 退出码）。

    **标记为什么必须在 `subprocess.run` 之前写下、在 `finally` 里删**：
    见证在门**跑完之后**才写，而见证判据**本身就在门里**跑 ⇒ 结构上不可能在同一次
    运行里判绿。标记让判据区分「没跑过」（判红）与「正由见证入口跑着」（跳过并点名）。
    """
    MARKER.write_bytes(json.dumps(marker_payload(pid=os.getpid(), head=head)).encode("utf-8"))
    command = [sys.executable, "-B", str(RUNNER), "--profile", "m0", "--keep-going"]
    print(f"$ {' '.join(command)}", flush=True)
    try:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        log = (completed.stdout or "") + (completed.stderr or "")
        sys.stdout.write(log)
        return log, completed.returncode
    finally:
        MARKER.unlink(missing_ok=True)


def _record(
    before: dict[str, object],
    after: dict[str, object],
    log: str,
    code: int,
) -> dict[str, object]:
    """见证的内容（纯数据；写盘与打印都用它，避免两边各算一套）。"""
    terminal = _terminal_line(log)
    return {
        "ran_at_head": before["head"],
        "fingerprint_before": before,
        "fingerprint_after": after,
        "tree_changed_during_the_run": before != after,
        "terminal_line": terminal,
        "green": terminal == GREEN,
        "exit_code": code,
        "note": (
            "见证绑定的是**跑门那一刻**的树。之后任何受判文件改动都会让 "
            "tests/tooling/test_m0_witness_matches_the_tree.py 判红"
            "（除非重跑本入口）。"
        ),
    }


def verify_only() -> int:
    """只重算当前树指纹并与**已有**见证比对（**不跑门、不写见证**）。

    它是顺序纪律的**只读一面**（GOAL-20261020-091 EC-06）：跑完门、提交之前想确认
    「刚才那次 m0 覆盖的还是这棵树吗」时用它 —— 它**不改变**见证，因此用它检查不会把
    「谁覆盖了什么」这件事搅混（写见证会；那正是 GOAL-090 三次 CI 判红的形态）。

    退出码表达**三态**（与判据的三态逐条对应）：
    `0` = 覆盖成立；`1` = 指纹不等（逐条点名差在哪个文件）；`2` = 见证缺失/不可解析。
    """
    if not WITNESS.is_file():
        # 用 `_label()` 而不是 `relative_to`：见证路径可被注入（判据用它测第三态），
        # 注入值不一定是树内路径，`relative_to` 会抛 `ValueError` 而不是报第三态。
        print(f"覆盖不成立：见证不存在（{_label(WITNESS)}）", flush=True)
        return 2
    try:
        recorded = json.loads(WITNESS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"覆盖不成立：见证不可解析（{error}）", flush=True)
        return 2
    current = tree_fingerprint()
    before = _rows(recorded.get("fingerprint_after"))
    now = _rows(current)
    if before == now:
        print(f"覆盖成立：见证覆盖的就是当前这棵树（{len(now)} 个受判面文件）", flush=True)
        return 0
    added = sorted(now - before)
    removed = sorted(before - now)
    print(
        f"覆盖不成立：见证与当前树的内容不同 ⇒ 最后一次全量 m0 跑的不是这份内容。"
        f" 内容变了/新增 {len(added)} 项；见证里有而当前没有 {len(removed)} 项。",
        flush=True,
    )
    for path, digest in (added + removed)[:10]:
        print(f"  {path}  {digest}", flush=True)
    print(
        "修法：若刚跑完门又改了树，**重跑门**（不要改判据）："
        " uv run --frozen --no-sync python -B tools/run_m0_with_witness.py",
        flush=True,
    )
    return 1


def _label(path: Path) -> str:
    """路径的可读标签（树内 ⇒ 相对路径；树外 ⇒ 原样）—— 判据会注入树外路径。"""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _rows(fingerprint: object) -> set[tuple[str, str]]:
    """指纹 → `(路径, 内容哈希)` 集合（覆盖判定用的那一面；与判据同一口径）。"""
    files = fingerprint.get("files", []) if isinstance(fingerprint, dict) else []
    return {(str(item.get("path")), str(item.get("sha256"))) for item in files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run m0 and write a tree-bound witness.")
    parser.add_argument(
        "--keep-going", action="store_true", default=True, help="传给 runner（默认开）"
    )
    parser.add_argument("--skip-run", action="store_true", help="只重算并写指纹（调试用）")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="只比对已有见证与当前树（不跑门、不写见证；退出码表达三态）",
    )
    args = parser.parse_args(argv)

    if args.verify_only:
        return verify_only()

    # GOAL-20261217-128 EC-04：非只读入口取跨进程门锁（与记录见证共享 `gate` 锁）；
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
        log, code = ("", 0) if args.skip_run else _run_gate(str(before["head"]))
        after = tree_fingerprint()
        record = _record(before, after, log, code)
        WITNESS.parent.mkdir(parents=True, exist_ok=True)
        WITNESS.write_bytes(
            (json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode(
                "utf-8"
            )
        )
        print(f"\nwitness: {WITNESS.relative_to(ROOT)}", flush=True)
        print(f"fingerprint: {fingerprint_digest(after)}", flush=True)
        print(f"tree changed during the run: {record['tree_changed_during_the_run']}", flush=True)
        return code
    finally:
        if lock is not None:
            lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
