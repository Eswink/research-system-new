---
id: MEM-20261216-247
title: "SDK 的 per-call FallbackStrategy 可被子类化接线；包装与 model_copy 共享同一实例，回退用量要手动并进主 Metrics"
status: ACTIVE
created_at: 2026-12-16
updated_at: 2026-12-16
scope: repository
confidence: 0.9
review_after: 2027-06-16
source_plans:
  - .cursor/plans/tasks/PLAN-20261215-132-research-code-orchestration-leap.md
source_rechecks:
  - .cursor/plans/rechecks/RECHECK-20261216-127-research-code-orchestration-leap.md
supersedes: []
tags: [llm-fallback, openhands-sdk, metrics, session, goal127]
---
# SDK 的 per-call FallbackStrategy 可被子类化接线；包装与 model_copy 共享同一实例，回退用量要手动并进主 Metrics

## 做了什么

GOAL-127 EC-11 把 `plan_fallback`（此前是死缝）接进会话 LLM：`adapters/openhands/llm_fallback.py`
的 `DeclaredFallbackStrategy(FallbackStrategy)` 覆写 `should_fallback` / `try_fallback`，
按声明候选选一个、只调一次、失败点名；`session_llm_factory` 在既有 URL/凭据门之后把它挂到
SDK `LLM.fallback_strategy` 上，审计经 `AgentSessionResult.fallback_audits` → `model.resolved`
事件落 canonical。

## 为什么这样做

- **只在 LLM 实例上生效**：`FallbackStrategy` 是 pydantic 模型，`fallback_strategy` 是
  `exclude=True` 的字段；实测给 `LLM` 赋值后，`Agent(llm=...)` 的包装与 `model_copy()`
  **共享同一实例**（私有 `PrivateAttr` 状态也在），所以审计能在会话终态从
  `entry.conversation.agent.llm.fallback_strategy.audits` 取回。
- **用量必须手动并账**：SDK 只把回退响应的 Metrics 合进主 LLM 的条件写在默认策略里
  （`try_fallback` 自己 merge）；自写策略若忘了
  `primary_metrics.merge(fallback_llm.metrics.diff(before))`，usage 记账会**丢掉**回退那次的
  token/费用，而 run 看起来是成功的。
- **异常类别决定是否回退**：`should_fallback` 应委托 SDK 的 `_LLM_FALLBACK_EXCEPTIONS`
  （5xx / timeout / rate limit / 连接错误），配置与鉴权类异常**不在**其中 ⇒「模型不存在」
  照旧不回退、点名失败。

## 怎么做与复现

1. 子类声明 `fallback_llms: list[str] = Field(default_factory=list)`（覆盖父类必填字段），
   状态放 `PrivateAttr`；不要试图把它写进 `model_dump`（字段本身被排除）。
2. `try_fallback` 里 `call_fn(fallback_llm)` **恰一次**；候选失败抛带名字的
   `LLMServiceUnavailableError`，不链式再退。
3. 复现：`uv run --frozen --no-sync python -B -m pytest tests/adapters/openhands/test_llm_fallback.py -q`；
   反证：把 `primary_metrics.merge(...)` 删掉 ⇒ 用量断言红；给 `should_fallback` 加
   `BadRequestError` ⇒ 配置类不回退的判据红。

## 适用边界

- 钉的是 openhands-sdk==1.42.0 的 per-call 语义：每次调用仍从主目标开始，**不**原地切换会话
  绑定的模型（`switch_llm` 不调用，审计 `session_switched` 恒 False）。
- 只回退一次、只在一个候选上；多级链式回退不是当前语义。
- SDK 升级若改 `FallbackStrategy` 的公开面，判据（`tests/adapters/openhands/test_llm_fallback.py`
  与 `tests/architecture/python/test_live_failure_paths_same_source.py`）会先红。

## 来源

- `RECHECK-20261216-127-research-code-orchestration-leap.md`
- `GOAL-20261215-127` 的 EC-11（W-1）
- `docs/integration/LIVE_MODEL_RUNBOOK.md` §7；`docs/architecture/EVENT_MODEL.md`（`model.resolved`）
