/** Deterministic browser test transport fixtures; never imported by product code. */
import type {
  AgentSpecDto,
  ApprovalDto,
  ClusterViewDto,
  CostViewDto,
  DryRunProjectionDto,
  ExperimentViewDto,
  ModelReadDto,
  PreflightReportDto,
  ProbeResultDto,
  ProjectSettingsDto,
  RoleDefinitionDto,
  RunDetailDto,
  RunTelemetryDto,
  TaskDto,
  TrendViewDto,
} from "../../src/api/types";
import { claimsView, eventFrame, evidenceRecord, usageView } from "../unit/consoleFixtures";
import { DRAFT, ENDPOINT, VALID_YAML } from "./stub-api";

export { claimsView, eventFrame, evidenceRecord, usageView, DRAFT, ENDPOINT, VALID_YAML };

export const RUN: RunDetailDto = {
  id: "run-one",
  project_id: "example-project",
  protocol_id: "controlled-protocol",
  state: "RUNNING",
  manifest_digest: "sha256:manifest",
  manifest_semantic_digest: "sha256:semantic",
  protocol_body_digest: "sha256:body",
  paused_dispatch: null,
  // GOAL-004 cycle 6：RUNNING 的 run 被判成"有活的租约持有者"（读面任何状态都给）。
  dispatch: {
    kind: "WORKER_CLAIM",
    retry: { scheduled: 0, due: 0, next_retry_at: null },
    holders: [
      {
        task_id: "task-one",
        worker_id: "worker-one",
        fence: 1,
        expires_at: "2026-09-09T00:05:00Z",
      },
    ],
  },
  // GOAL-20261008-037 EC-01：独立 run（不属于任何研究程序）—— 与后端 DTO 同步。
  program_id: null,
  program_index: null,
  // GOAL-20261101-103 EC-01：相级进度（本夹具协议无相 ⇒ 空数组；null 才是"读不到"）。
  phases: [],
  // GOAL-118 EC-04：三层预算同账（本夹具无程序、无回边 ⇒ 三层都读得到，但消耗为 0/空）。
  loop_budget: {
    layers: [
      {
        layer: "task_retry",
        limit: 1,
        consumed: null,
        source: "contracts=research:1; usage=none",
        stop_reason: null,
      },
      {
        layer: "phase_iteration",
        limit: 0,
        consumed: 0,
        source: "on_result=none; phase.started iterations",
        stop_reason: null,
      },
      {
        layer: "program_run",
        limit: null,
        consumed: null,
        source: "run is not part of a program",
        stop_reason: null,
      },
    ],
  },
  created_at: "2026-09-09T00:00:00Z",
  updated_at: "2026-09-09T00:00:00Z",
  // GOAL-005 cycle 6 = EC-06：这条 run 带冻结正文 ⇒ 重建能力自足（不缺事实）。
  rebuild: { status: "SELF_CONTAINED", missing: [] },
  // GOAL-007 cycle 4 = EC-04：读面执行体（本夹具的 run 由受控 demo 执行体跑）。
  execution: { execution_backend: "fake", runtime_fingerprint: null },
};

export const MODEL: ModelReadDto = {
  id: "model-one",
  endpoint_id: ENDPOINT.id,
  model_name: "test-model",
  display_name: "Test model",
  enabled: true,
  capabilities: {},
  version: "model-v1",
  // GOAL-008 EC-02：声明参数是读面字段；夹具带值，渲染分支才被门覆盖。
  context_window_tokens: 512000,
  thinking_intensity: "MAX",
};

export const AGENT: AgentSpecDto = {
  id: "agent-one",
  role: "experiment_engineer",
  model_binding: { mode: "INHERIT", value: null },
  workspace_policy: null,
  skill_refs: [],
  capability_refs: [],
  max_context_tokens: null,
  max_iterations: null,
  runtime_kind: null,
  budget_policy_ref: null,
  version: "agent-v1",
};

export const ROLE: RoleDefinitionDto = {
  id: "experiment_engineer",
  role_type: "experiment_engineer",
  category: "experiment",
  activation_default: "REQUIRED_BY_PROTOCOL",
  requested_capabilities: [],
  hard_model_capabilities: { all_of: [], any_of: [] },
  default_model_profile: null,
  workspace_policy: "read_only",
  default_skills: [],
  review_panel_role: "NONE",
};

export const APPROVAL: ApprovalDto = {
  id: "approval-one",
  run_id: RUN.id,
  action: "Publish deliverable",
  risk: "HIGH",
  context: "External publication requires approval",
  policy_source: "policy:publication",
  status: "PENDING",
  version: "approval-v1",
};

export const SETTINGS: ProjectSettingsDto = {
  project_id: "example-project",
  team_template_id: "standard",
  default_model_profile_id: null,
  budget_policy_id: "low_cost",
  workspace_backend: "openhands_docker",
  compute_profile: null,
  policy_id: "default-deny",
  reference_protocol: "ai_ml_research_v0_4_0.yaml",
};

export const PREFLIGHT: PreflightReportDto = {
  status: "WARN",
  findings: [
    {
      code: "PROVIDER_FINGERPRINT_UNAVAILABLE",
      severity: "WARNING",
      message: "The provider fingerprint is unavailable",
      subject_ref: MODEL.id,
    },
  ],
  estimated_cost: null,
  estimated_cost_currency: null,
  reserved_budget_ref: null,
  unresolved_risks: ["Provider fingerprint unavailable"],
};

export const PROJECTION: DryRunProjectionDto = {
  role_counts: { experiment_engineer: 1 },
  agent_models: { "agent-one": "model-one" },
  tools: {},
  workspaces: {},
  compute_profiles: {},
  budget_reservations: [],
  estimated_cost_minor: null,
  estimated_cost_currency: null,
  approval_actions: [],
};

export const TELEMETRY: RunTelemetryDto = {
  run_id: RUN.id,
  manifest_digest: RUN.manifest_digest,
  exporter_config_digest: "sha256:exporter",
  generated_at: RUN.updated_at,
  tasks: { total: 1, succeeded: 0, failed: 0, cancelled: 0, queued: 0, leased: 1, other: 0 },
  outbox: { pending: null, status: "UNKNOWN", unavailable_reason: "read model unavailable" },
  sink: { enabled: false, dropped: 0, unlinked: 0, last_error: null },
};

export const COST: CostViewDto = {
  run_id: RUN.id,
  pricing_version: "fixture-v1",
  pricing_digest: "sha256:pricing",
  pricing_frozen: true,
  pricing_degraded_reason: "Provider usage missing",
  total: {
    status: "USAGE_UNKNOWN",
    minor_units: null,
    currency: "JPY",
    effective_from: null,
    calculation_method: null,
  },
  dimensions: [],
};

export const EXPERIMENTS: ExperimentViewDto = {
  experiments: [
    {
      experiment_run_id: "experiment-one",
      artifact_ids: ["artifact-one"],
      image_digest: "sha256:image",
      environment_digest: "sha256:environment",
      code_digest: "sha256:code",
      arm: null,
      metrics: { accuracy: 0.85 },
      reproduction_available: false,
      audit_digest: null,
      audit_status: null,
      audit_verified: null,
      audit_findings: [],
    },
  ],
  reproduction_note: "Persisted references only; reproduction is unavailable",
  arm_comparison: null,
};

export const CLUSTER: ClusterViewDto = {
  workers: [
    {
      worker_ref: "worker-one",
      state: "READY",
      protocol_version: "1",
      runtime_version: "1",
      platform: "linux",
      registration_generation: 1,
      max_concurrency: 1,
      drain_requested: false,
      last_heartbeat: RUN.updated_at,
    },
  ],
};

export const TASKS: TaskDto[] = [
  {
    task_id: "task-one",
    contract_id: "contract-one",
    agent_id: AGENT.id,
    status: "LEASED",
    attempt: 1,
  },
];

export const TREND: TrendViewDto = {
  dataset_id: null,
  truncated: false,
  segments: [],
  divergences: [],
  missing: [],
};

export const PROBE: ProbeResultDto = {
  model_id: MODEL.id,
  ok: false,
  observed_capabilities: [],
  returned_model_name: null,
  system_fingerprint: null,
  provider_fingerprint_available: false,
  error_category: "TIMEOUT",
  error_message_redacted: "Fixture timeout",
  capability_failures: [],
  probed_at: RUN.updated_at,
  fingerprint: null,
  // 未探到模型标识 ⇒ UNKNOWN（**不是**「无漂移」）。
  drift: {
    state: "UNKNOWN",
    declared_model_name: MODEL.model_name,
    returned_model_name: null,
    detail:
      "declared '" +
      MODEL.model_name +
      "'; provider did not return a model identifier " +
      "(unknown is not the same as no drift)",
  },
};
