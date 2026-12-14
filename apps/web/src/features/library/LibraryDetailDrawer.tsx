import { api } from "../../api/client";
import type { LibraryResourceDto } from "../../api/types";
import { Drawer } from "../../components/Drawer";
import { Chip } from "../../components/Chip";
import { ResourceBoundary } from "../../components/ResourceBoundary";
import { useResource } from "../../hooks/useResource";
import { useI18n } from "../../i18n/useI18n";
import { KeyValueList } from "../shared/KeyValueList";
import styles from "../shared/LivePage.module.css";

/**
 * 单件资源详情抽屉（GOAL-20261214-125 EC-02）。
 *
 * 此前库页只有列表 + 行内字段，`GET /library/{resource_id}` 的 client 方法
 * （`libraryClient.detail()`）**没有任何调用点** —— 服务端有、前端写好了、界面上点不到。
 *
 * 这里**不复制列表行里的字段**：列表已经给了 `name`/`description`/`tags`/`status`，
 * 抽屉额外给的是**单件读面自己的事实**（`created_at` / `updated_at` 与 `content_ref`
 * 的完整值），也就是列表为省宽度截断或压根没展示的那部分。
 *
 * `openId === null` 时不发请求 —— 抽屉关着还去打后端会让「未匹配请求」变成常态。
 */
export function LibraryDetailDrawer({
  resourceId,
  onClose,
}: {
  resourceId: string | null;
  onClose: () => void;
}) {
  const { language } = useI18n();
  const zh = language === "zh";
  const detail = useResource(resourceId, () => api.libraryDetail(resourceId ?? ""));
  return (
    <Drawer
      open={resourceId !== null}
      onClose={onClose}
      title={zh ? "资源详情" : "Resource detail"}
      subtitle={resourceId ?? undefined}
    >
      <div data-testid="library-detail">
        <ResourceBoundary state={detail}>
          {detail.data !== null && <LibraryDetailBody resource={detail.data} zh={zh} />}
        </ResourceBoundary>
      </div>
    </Drawer>
  );
}

function LibraryDetailBody({ resource, zh }: { resource: LibraryResourceDto; zh: boolean }) {
  return (
    <>
      <div className={styles.cardHead}>
        <h3 className={styles.cardTitle}>{resource.name}</h3>
        <Chip tone={resource.status === "ACTIVE" ? "accent" : "warn"}>{resource.status}</Chip>
      </div>
      <KeyValueList
        fields={[
          { label: "ID", value: resource.id },
          { label: zh ? "类型" : "Kind", value: resource.kind },
          { label: zh ? "项目" : "Project", value: resource.project_id },
          { label: zh ? "描述" : "Description", value: resource.description || "—" },
          {
            label: zh ? "标签" : "Tags",
            value: resource.tags.length === 0 ? "—" : resource.tags.join(", "),
          },
          {
            label: zh ? "内容引用" : "Content ref",
            value: <span className="mono">{resource.content_ref ?? "—"}</span>,
          },
          { label: zh ? "创建" : "Created", value: resource.created_at },
          { label: zh ? "更新" : "Updated", value: resource.updated_at },
        ]}
      />
    </>
  );
}
