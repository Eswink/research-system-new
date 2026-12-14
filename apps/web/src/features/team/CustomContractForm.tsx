import { useState } from "react";

import { api } from "../../api/client";
import { ErrorState } from "../../components/States";
import { useAsyncAction } from "../../hooks/useAsyncAction";
import { parseDocument, type ParseOutcome } from "./customContractDocument";
import styles from "../shared/LivePage.module.css";

/**
 * 自定义契约提交（GOAL-20261214-125 EC-02）。
 *
 * `POST /roles/custom` 与 `POST /team-templates/custom` 此前都只有 client 方法与 barrel 键、
 * **没有调用点**。两条共用一个提交器：服务端用**同一份 examples schema** 校验并构造
 * domain 对象（无第二套事实源），所以前端也不该给它造「表单字段摘要」——把整份文档
 * 原样提交，校验失败时把服务端 detail 原样显示。
 */
export function CustomContractForm({
  kind,
  zh,
  onCreated,
}: {
  kind: "role" | "team-template";
  zh: boolean;
  onCreated: () => void;
}) {
  const form = useCustomContractSubmit(kind, zh, onCreated);
  const testid = kind === "role" ? "custom-role" : "custom-team-template";
  return (
    <div className={styles.card} data-testid={`${testid}-form`}>
      <p className={styles.notice}>{CustomContractHint(zh)}</p>
      <textarea
        className={styles.code}
        rows={6}
        value={form.document}
        aria-label={zh ? "自定义契约文档（JSON）" : "Custom contract document (JSON)"}
        data-testid={`${testid}-input`}
        onChange={(event) => {
          form.setDocument(event.target.value);
        }}
      />
      <button
        type="button"
        className="btn sm"
        data-testid={`${testid}-submit`}
        disabled={form.busy || form.document.trim() === ""}
        onClick={form.submit}
      >
        {zh ? "创建" : "Create"}
      </button>
      {form.localError !== null && <ErrorState message={form.localError} />}
      {form.serverError !== null && <ErrorState message={form.serverError} />}
    </div>
  );
}

function CustomContractHint(zh: boolean): string {
  return zh
    ? "提交完整契约文档（JSON）。服务端用与 examples 相同的 schema 校验；写坏会原样给出 detail。"
    : [
        "Submit the full contract document (JSON). The server validates it against ",
        "the same schema as the examples and returns the detail verbatim on failure.",
      ].join("");
}

/** 表单状态机：本地 JSON 解析 → 提交 → 服务端 detail 原样呈现。 */
function useCustomContractSubmit(
  kind: "role" | "team-template",
  zh: boolean,
  onCreated: () => void,
) {
  const [document, setDocument] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const action = useAsyncAction(() => {
    setDocument("");
    onCreated();
  });
  const submit = (): void => {
    const parsed = parseDocument(document, zh);
    if (typeof parsed === "string") {
      setLocalError(parsed);
      return;
    }
    setLocalError(null);
    action.run(() => create(kind, parsed));
  };
  return {
    document,
    setDocument,
    localError,
    serverError: action.error,
    busy: action.busy,
    submit,
  };
}

function create(kind: "role" | "team-template", document: Record<string, unknown>) {
  return kind === "role"
    ? api.createCustomRole(document)
    : api.createCustomTeamTemplate(document);
}

export type { ParseOutcome };
