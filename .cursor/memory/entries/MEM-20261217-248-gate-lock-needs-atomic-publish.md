---
id: MEM-20261217-248
title: "跨进程文件锁不能先建后写：空文件窗口会被输家读成陈旧锁并接管"
status: ACTIVE
created_at: 2026-12-17
updated_at: 2026-12-17
scope: repository
confidence: 0.92
review_after: 2027-06-17
source_plans:
  - .cursor/plans/tasks/PLAN-20261217-133-model-pool-and-concurrency-hardening.md
source_rechecks:
  - .cursor/plans/rechecks/RECHECK-20261217-128-model-pool-and-concurrency-hardening.md
supersedes: []
tags: [gate-lock, file-lock, race, atomic-publish, goal128]
---
# 跨进程文件锁不能先建后写：空文件窗口会被输家读成陈旧锁并接管

## 做了什么

GOAL-20261217-128 EC-04 的 `tools/gate_lock.py` 用跨进程文件锁互斥两见证入口
（`.cursor/runtime/gate.lock`，内容含 pid + 获取时间 + token）。第一版用
`os.open(O_CREAT|O_EXCL)` 创建锁文件后再写入内容；抢锁测试偶发**两个赢家**。

## 为什么这样做

- `O_CREAT|O_EXCL` 只保证「创建」原子，**写入不是原子的一步**：赢家创建出空文件后、
  写完 JSON 前，输家打开同一个文件读到空/不可解析内容；`_is_stale` 把「不可解析」
  当陈旧锁处理 ⇒ 输家删掉并接管 ⇒ 两个进程同时持锁。
- 因此锁的发布必须**原子**：先写临时文件（同目录），再用 `os.link(tmp, lock)`
  发布（link 在目标已存在时抛 `FileExistsError`，是原子的「仅当不存在才出现」），
  最后删除临时文件。Windows 上 `os.link` 已存在目标抛 `FileExistsError` 或
  `PermissionError`，两者都按「已占用」处理；不要用 `os.rename`（它会静默覆盖）。
- 判陈旧只认**可解析的持有者记录**（pid 不活 / 超时）；不可解析只应发生在
  「发布不是原子」的形态里 —— 修好发布后它不是合法状态，仍按陈旧接管但要记名。

## 怎么做与复现

1. `tools/gate_lock.py`：`_try_create` 写 `.tmp-<pid>-<token>` → `os.link` → unlink 临时文件；
   失败抛 `GateLockBusy` 并带持有者 pid 与获取时间。
2. 复现：`uv run --frozen --no-sync python -B -m pytest tests/tooling/test_gate_lock.py -q`
   （9 passed：一赢家 / 死 pid 接管 / 幂等释放 / 持有者点名 / 两入口共享锁目录 /
   `--verify-only` 不取锁 / 两入口被占时 exit 3）。
3. 反证：把发布改回 `O_CREAT|O_EXCL` + 后写 ⇒ 并发抢锁用例偶发两个赢家。

## 适用边界

- 只覆盖两见证入口（`run_m0_with_witness.py` / `run_record_witness.py`）；其他工具
  的并发互斥仍靠纪律（GOAL 残余 `W-4`）。
- 陈旧判定靠 pid 存活（Windows 走 `tasklist` CSV、POSIX 走 `os.kill(pid,0)`）与
  6 小时超时；跨机器共享文件系统不适用。

## 来源

- `RECHECK-20261217-128-model-pool-and-concurrency-hardening.md`（EC-04）
- `GOAL-20261217-128` 的 EC-04 / `W-4`
- `tests/tooling/test_gate_lock.py`、`tools/gate_lock.py`
