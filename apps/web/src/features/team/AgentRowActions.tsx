import { useState } from "react";

import { api } from "../../api/client";
import type { AgentSpecDto } from "../../api/types";
import { ErrorState } from "../../components/States";
import { useAsyncAction } from "../../hooks/useAsyncAction";
import styles from "../shared/LivePage.module.css";

/**
 * Agent 行内动作：克隆 / 删除（GOAL-20261214-125 EC-02）。
 *
 * 这两条此前**都只有 client 方法与 barrel 键、没有任何调用点**：
 * `POST /agents/{id}/clone` 与 `DELETE /agents/{id}`。
 *
 * 删除前的「确认」不是本地 state 对话框而是**两段式按钮**：第一段只改文案，
 * 第二段才发请求 —— 误点一次不会发出删除。契约基线项（examples 里的）会被服务端
 * 404 拒绝，原样把 detail 显示出来，不在前端猜「哪些能删」。
 */
export function AgentRowActions({
  agent,
  zh,
  onChanged,
}: {
  agent: AgentSpecDto;
  zh: boolean;
  onChanged: () => void;
}) {
  const action = useAsyncAction(onChanged);
  return (
    <>
      <span className={styles.cardHead} data-testid={`agent-actions-${agent.id}`}>
        <button
          type="button"
          className="btn sm ghost"
          data-testid={`agent-clone-${agent.id}`}
          disabled={action.busy}
          onClick={() => {
            action.run(() => api.cloneAgent(agent.id));
          }}
        >
          {zh ? "克隆" : "Clone"}
        </button>
        <RemoveButton agentId={agent.id} zh={zh} action={action} />
      </span>
      {action.error !== null && <ErrorState message={action.error} />}
    </>
  );
}

/** 两段式删除：第一段只改文案，第二段才发请求（误点一次不会删）。 */
function RemoveButton({
  agentId,
  zh,
  action,
}: {
  agentId: string;
  zh: boolean;
  action: ReturnType<typeof useAsyncAction>;
}) {
  const [confirming, setConfirming] = useState(false);
  const label = confirming ? (zh ? "确认删除？" : "Confirm delete?") : zh ? "删除" : "Delete";
  return (
    <button
      type="button"
      className="btn sm ghost danger"
      data-testid={`agent-remove-${agentId}`}
      disabled={action.busy}
      onClick={() => {
        if (!confirming) {
          setConfirming(true);
          return;
        }
        setConfirming(false);
        action.run(() => api.removeAgent(agentId));
      }}
    >
      {label}
    </button>
  );
}
