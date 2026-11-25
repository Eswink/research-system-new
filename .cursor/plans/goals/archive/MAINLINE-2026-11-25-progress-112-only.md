# MAINLINE 进展记录归档 —— 序 80（GOAL-20261111-112）

（自 `MAINLINE.md` 的 `## 进展记录` **原样搬入**，保持活跃面上的原序；唯一允许的改动是相对链接基准修正：`../rechecks/` → `../../rechecks/`。活跃面保留**最近三条**。）

| 日期 | GOAL | 一句话结论 | 能力域 | RECHECK |
| --- | --- | --- | --- | --- |
| 2026-11-12 | GOAL-20261111-112 | **实验从「选择级」到「生成级」的启用面**。`W-4` 收口：三条策略约束的判定收进**唯一一张表**（`constraint_table.py`），**实验执行边界 / 工具面 / preflight 三面同判**——此前工具面丢掉约束（注释写着「解析面等价放行」）、preflight 只把键名拼成一句话。工具面的 `CapabilityResolution` 现在**携带**约束；preflight 增 `POLICY_CONSTRAINTS_INVALID` 点名未知键/类型错。**一处如实修正**：`requires_workspace_lease` 是出厂 `policy.yaml` 里早已声明的第四键，本轮把它**纳入闭集只过形状**（判成非法会让真实控制面 preflight FAIL），不假装执行。`script_source` 闭集 `shipped`/`authored` + **具名安全 profile** 作为 `authored` 的唯一放行口；**`AUTHORED_ALLOWED_BY_DEFAULT` 逐字仍 `False`**。对抗性反证 4 条 × 三面。阶梯只改「实验」一格，其余六格逐字未动。 | 复检+计划 | [RECHECK-20261112-112](../../rechecks/RECHECK-20261112-112-authored-enablement.md) |
