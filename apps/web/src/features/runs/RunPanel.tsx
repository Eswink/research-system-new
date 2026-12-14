import type { RunDetailDto, TaskDto } from "../../api/types";
import { api } from "../../api/client";
import { Chip } from "../../components/Chip";
import { PanelSection } from "../../components/PanelSection";
import { ResourceBoundary } from "../../components/ResourceBoundary";
import { EmptyState } from "../../components/States";
import { useAsyncAction } from "../../hooks/useAsyncAction";
import { useI18n } from "../../i18n/useI18n";
import { KeyValueList } from "../shared/KeyValueList";
import styles from "../shared/LivePage.module.css";
import { PageHeader } from "../shared/PageHeader";
import { RunQueryBar } from "../shared/RunQueryBar";
import type { RunSelectionProps } from "../shared/useSelectedRun";
import { RunActions } from "./RunActions";
import { PhaseProgress } from "./PhaseProgress";
import { RebuildReadiness } from "./RebuildReadiness";
import { ReviewPanelSection } from "./ReviewPanelSection";
import { TimelineView } from "./TimelineView";
import { useRunTimeline } from "./useRunTimeline";

export function RunPanel(props: RunSelectionProps = {}) {
  const { language } = useI18n();
  const zh = language === "zh";
  const flow = useRunTimeline(props);
  return <RunPanelsection {...{ zh, flow }} />;
}

interface RunPanelsectionProps {
  zh: boolean;
  flow: ReturnType<typeof useRunTimeline>;
}

/**
 * 两个「这条 run 走到哪」的面板（先后顺序即信息层次）：
 * 1. **相级进度**（GOAL-20261101-103 EC-03）：十一相各一节点，回答"走到哪一步"；
 * 2. **评审判词**（GOAL-20261103-104 EC-03）：逐条原文 + 归因模型，回答"过没过门"。
 * 任务表是这两者的明细，因此都排在它前面。抽成独立组件是为了守住 50 行函数门。
 */
function RunProgressSections({ flow }: { flow: ReturnType<typeof useRunTimeline> }) {
  return (
    <>
      <ResourceBoundary state={flow.run}>
        {flow.run.data !== null && <PhaseProgress phases={flow.run.data.phases} />}
      </ResourceBoundary>
      {flow.runId === "" ? null : (
        <ReviewPanelSection
          findings={flow.reviews.data}
          advice={flow.panelAdvice.data}
          loading={flow.reviews.phase === "loading"}
          error={flow.reviews.error}
        />
      )}
    </>
  );
}

function RunPanelsection({ zh, flow }: RunPanelsectionProps) {
  return (
    <section className={styles.page} data-testid="run-panel">
      <RunPanelPageHeader {...{ zh, flow }} />
      <RunNavigation />
      <ResourceBoundary state={flow.run}>
        {flow.run.data !== null && <RunIdentity run={flow.run.data} flow={flow} />}
      </ResourceBoundary>
      <ResourceBoundary state={flow.run}>
        {flow.run.data !== null && <RebuildReadiness rebuild={flow.run.data.rebuild} />}
      </ResourceBoundary>
      <RunProgressSections flow={flow} />
      {flow.runId === "" ? (
        <div data-testid="runs-empty">
          <EmptyState
            message={
              zh
                ? "选择历史运行，或先在协议编辑器完成编译与预检。"
                : "Select a historical run, or compile and preflight a protocol first."
            }
          />
        </div>
      ) : (
        <div className={styles.split}>
          <ResourceBoundary state={flow.tasks}>
            <TaskList tasks={flow.tasks.data ?? []} onRetried={flow.tasks.reload} />
          </ResourceBoundary>
          <ResourceBoundary state={flow.replay}>
            <TimelineView events={flow.events} />
          </ResourceBoundary>
        </div>
      )}
      {flow.stream.invalidFrames > 0 && (
        <p className={styles.notice} role="status">
          {zh
            ? "忽略了格式无效或 Run 不匹配的事件帧："
            : "Ignored invalid or mismatched event frames: "}
          {flow.stream.invalidFrames}
        </p>
      )}
    </section>
  );
}

interface RunPanelPageHeaderProps {
  zh: boolean;
  flow: ReturnType<typeof useRunTimeline>;
}

function RunPanelPageHeader({ zh, flow }: RunPanelPageHeaderProps) {
  return (
    <PageHeader
      title={zh ? "运行时间线" : "Run timeline"}
      kicker="RUN / EXECUTION"
      description={
        zh
          ? "正式事件回放 + SSE 增量；运行状态来自后端，模型推理身份以 Manifest 为准。"
          : [
              "Persisted event replay plus SSE updates. Run state is backend-owned; ",
              "inference identity comes from the manifest.",
            ].join("")
      }
      actions={
        <RunQueryBar
          runId={flow.runId}
          busy={flow.run.phase === "loading"}
          onSelect={(id) => {
            if (id === flow.runId) flow.refresh();
            else flow.selectRun(id);
          }}
        />
      }
    />
  );
}

function RunNavigation() {
  const { language } = useI18n();
  return (
    <div className={styles.toolbar}>
      <a href="#/plan/protocol" className="btn primary sm" data-testid="run-start">
        {language === "zh" ? "协议 · 编译 · 预检" : "Protocol · compile · preflight"}
      </a>
      <a href="#/portfolio/runs-history" className="btn sm">
        {language === "zh" ? "选择历史运行" : "Select historical run"}
      </a>
      <span className="muted" data-testid="run-runtime-note">
        {language === "zh"
          ? "此页不会直接启动未预检运行。"
          : "This page cannot start an un-preflighted run."}
      </span>
    </div>
  );
}

function RunIdentity({
  run,
  flow,
}: {
  run: RunDetailDto;
  flow: ReturnType<typeof useRunTimeline>;
}) {
  const { language } = useI18n();
  const zh = language === "zh";
  const connection = flow.stream.connected
    ? "CONNECTED"
    : flow.stream.reconnecting
      ? "RECONNECTING"
      : "CONNECTING";
  return (
    <PanelSection
      title={zh ? "运行身份与连接" : "Run identity and connection"}
      extra={
        <RunActions
          key={run.id}
          run={run}
          busy={flow.run.phase !== "ready"}
          onChanged={flow.refresh}
        />
      }
    >
      <div className={styles.toolbar}>
        <span data-testid="run-state">
          <Chip tone="accent">{run.state}</Chip>
        </span>
        <span data-testid="run-live-state">
          <Chip>{`SSE · ${connection}`}</Chip>
        </span>
        <span className="muted">
          {zh ? "连接状态不等于执行进度" : "Connection state is not execution progress"}
        </span>
      </div>
      <RunIdentityFacts run={run} zh={zh} />
    </PanelSection>
  );
}

/** 身份事实表（含执行体与运行时指纹两行；GOAL-007 EC-04）。 */
function RunIdentityFacts({ run, zh }: { run: RunDetailDto; zh: boolean }) {
  return (
    <KeyValueList
      fields={[
        { label: "Run", value: run.id },
        { label: "Protocol", value: run.protocol_id },
        { label: "Manifest", value: run.manifest_digest ?? "NOT FROZEN" },
        {
          label: zh ? "执行体" : "Execution",
          value: <span data-testid="run-execution-backend">{executionBackendLabel(run, zh)}</span>,
        },
        {
          label: zh ? "运行时指纹" : "Runtime fingerprint",
          value: <span data-testid="run-runtime-fingerprint">{fingerprintLabel(run, zh)}</span>,
        },
      ]}
    />
  );
}

/** 执行体读面文案（GOAL-007 EC-04）：未冻结 / 未声明 / 具体基质三态分开说。 */
function executionBackendLabel(run: RunDetailDto, zh: boolean): string {
  if (run.execution === null) return zh ? "未冻结" : "NOT FROZEN";
  if (run.execution.execution_backend === null) return zh ? "未声明" : "UNDECLARED";
  return run.execution.execution_backend;
}

/** 指纹读面文案：只报**状态**，`NOT_VERIFIED` 时连同原因一起显示，不冒充指纹值。 */
function fingerprintLabel(run: RunDetailDto, zh: boolean): string {
  const fingerprint = run.execution?.runtime_fingerprint ?? null;
  if (fingerprint === null) return zh ? "未声明" : "UNDECLARED";
  if (fingerprint.status !== "VERIFIED" && fingerprint.reason) {
    return `${fingerprint.status} · ${fingerprint.reason}`;
  }
  return fingerprint.status;
}

function TaskList({ tasks, onRetried }: { tasks: TaskDto[]; onRetried: () => void }) {
  const { language } = useI18n();
  const zh = language === "zh";
  return (
    <div data-testid="run-tasks">
      <PanelSection title={zh ? "任务" : "Tasks"} count={tasks.length}>
        {tasks.length === 0 ? (
          <EmptyState message={zh ? "没有已记录任务" : "No recorded tasks"} />
        ) : (
          <ul className={styles.list}>
            {tasks.map((task) => (
              <li key={task.task_id} className={styles.card} data-testid="run-task-row">
                <div className={styles.cardHead}>
                  <strong>{task.contract_id}</strong>
                  <Chip>{task.status}</Chip>
                </div>
                <KeyValueList
                  fields={[
                    { label: "Task", value: task.task_id },
                    { label: "Agent", value: task.agent_id ?? "UNASSIGNED" },
                    { label: "Attempt", value: task.attempt },
                  ]}
                />
                <TaskRetryControl task={task} zh={zh} onRetried={onRetried} />
              </li>
            ))}
          </ul>
        )}
      </PanelSection>
    </div>
  );
}

/**
 * 单任务重试（GOAL-20261214-125 EC-01：`POST /tasks/{id}/retry` 此前只有 client 方法、
 * 无调用点 = 死代码）。只在**可重试态**出现：`FAILED` / `CANCELLED`。
 *
 * 为什么不给所有任务一个按钮：重试一个 `SUCCEEDED` 的任务会重复其副作用，服务端拒绝
 * 是最后一道网；界面不提供不该按的入口。失败原文照呈现（不翻译、不吞）。
 */
function TaskRetryControl({
  task,
  zh,
  onRetried,
}: {
  task: TaskDto;
  zh: boolean;
  onRetried: () => void;
}) {
  const action = useAsyncAction(onRetried);
  if (task.status !== "FAILED" && task.status !== "CANCELLED") return null;
  return (
    <span className={styles.cardHead}>
      <button
        type="button"
        className="btn sm"
        data-testid={`task-retry-${task.task_id}`}
        disabled={action.busy}
        onClick={() => {
          action.run(() => api.retryTask(task.task_id));
        }}
      >
        {zh ? "重试此任务" : "Retry this task"}
      </button>
      {action.error !== null && <span className={styles.metadata}>{action.error}</span>}
    </span>
  );
}
