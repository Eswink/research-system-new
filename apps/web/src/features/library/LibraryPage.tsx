import { useState } from "react";

import { api } from "../../api/client";
import type { LibraryResourceDto, ResourceKind } from "../../api/types";
import { Chip } from "../../components/Chip";
import { ResourceBoundary } from "../../components/ResourceBoundary";
import { EmptyState } from "../../components/States";
import { Table } from "../../components/Table";
import { useAsyncAction } from "../../hooks/useAsyncAction";
import { useResource, type ResourceState } from "../../hooks/useResource";
import { useI18n } from "../../i18n/useI18n";
import { LibraryDetailDrawer } from "./LibraryDetailDrawer";
import { libraryColumns } from "./libraryColumns";
import styles from "../shared/LivePage.module.css";
import { PageHeader } from "../shared/PageHeader";
import { ResourceCreateBar } from "./ResourceCreateBar";

/**
 * 库目录 live 页（EC-03 第一批）：prompts / datasets / notebooks 三页共享，
 * 按 kind 实例化。承载用户标注的目录事实（名称/描述/标签/内容引用），
 * 不伪造内容存储、版本树或 A-B。
 *
 * GOAL-125 EC-02：单件读面（`GET /library/{resource_id}`）与单件写面
 * （`PATCH /library/{resource_id}`）此前都只有 client 方法、没有调用点 ⇒ 本轮接进：
 * 「详情」开抽屉（读单件）、「归档/恢复」改 `status`（写单件，成功以随后的列表重载为准）。
 */
export function LibraryPage({
  kind,
  title,
  kicker,
  description,
}: {
  kind: ResourceKind;
  title: string;
  kicker: string;
  description: string;
}) {
  const { language } = useI18n();
  const zh = language === "zh";
  const [nonce, setNonce] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const resources = useResource(`${kind}-${String(nonce)}`, () => api.listLibrary(kind));
  const refresh = (): void => {
    setNonce((n) => n + 1);
  };
  const status = useAsyncAction(refresh);
  const toggleStatus = (row: LibraryResourceDto): void => {
    status.run(() => api.updateLibrary(row.id, { status: flipStatus(row.status) }));
  };
  return (
    <section className={styles.page} data-testid={`library-${kind}-page`}>
      <LibraryHeader
        title={title}
        kicker={kicker}
        description={description}
        count={resources.data === null ? null : resources.data.length}
      />
      <ResourceCreateBar kind={kind} zh={zh} onCreated={refresh} />
      <LibraryBody
        state={resources}
        kind={kind}
        zh={zh}
        error={status.error}
        onOpen={setOpenId}
        onToggleStatus={toggleStatus}
      />
      <LibraryDetailDrawer
        resourceId={openId}
        onClose={() => {
          setOpenId(null);
        }}
      />
    </section>
  );
}

/** 单件写面（PATCH /library/{id}）只改 status：ACTIVE ⇄ ARCHIVED。 */
function flipStatus(status: LibraryResourceDto["status"]): "ACTIVE" | "ARCHIVED" {
  return status === "ACTIVE" ? "ARCHIVED" : "ACTIVE";
}

function LibraryBody({
  state,
  kind,
  zh,
  error,
  onOpen,
  onToggleStatus,
}: {
  state: ResourceState<LibraryResourceDto[]>;
  kind: ResourceKind;
  zh: boolean;
  error: string | null;
  onOpen: (id: string | null) => void;
  onToggleStatus: (row: LibraryResourceDto) => void;
}) {
  return (
    <>
      {error !== null && (
        <p className={styles.notice} role="status">
          {error}
        </p>
      )}
      <LibraryTable
        state={state}
        kind={kind}
        zh={zh}
        onOpen={onOpen}
        onToggleStatus={onToggleStatus}
      />
    </>
  );
}

function LibraryHeader({
  title,
  kicker,
  description,
  count,
}: {
  title: string;
  kicker: string;
  description: string;
  count: number | null;
}) {
  return (
    <PageHeader
      title={title}
      kicker={kicker}
      description={description}
      actions={count !== null && <Chip tone="accent">{String(count)}</Chip>}
    />
  );
}

function LibraryTable({
  state,
  kind,
  zh,
  onOpen,
  onToggleStatus,
}: {
  state: ResourceState<LibraryResourceDto[]>;
  kind: ResourceKind;
  zh: boolean;
  onOpen: (id: string | null) => void;
  onToggleStatus: (row: LibraryResourceDto) => void;
}) {
  return (
    <ResourceBoundary state={state}>
      {state.data !== null &&
        (state.data.length === 0 ? (
          <EmptyState message={zh ? "尚无条目" : "No entries yet"} />
        ) : (
          <Table
            columns={libraryColumns(kind, zh, {
              onOpen: (row) => {
                onOpen(row.id);
              },
              onToggleStatus,
            })}
            rows={state.data}
            rowKey={(row: LibraryResourceDto) => row.id}
            ariaLabel={zh ? "库条目" : "Library entries"}
          />
        ))}
    </ResourceBoundary>
  );
}
