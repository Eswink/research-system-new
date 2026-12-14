import type { LibraryResourceDto, ResourceKind } from "../../api/types";
import { Chip } from "../../components/Chip";
import type { Column } from "../../components/Table";

/** 列内动作（页面注入；不把业务命令塞进 `Table` 的选中语义）。 */
export interface LibraryRowActions {
  onOpen: (row: LibraryResourceDto) => void;
  onToggleStatus: (row: LibraryResourceDto) => void;
}

/** 库条目表格列（kind 参数化；拆分以守 50 行函数限制）。 */
export function libraryColumns(
  kind: ResourceKind,
  zh: boolean,
  actions?: LibraryRowActions,
): Column<LibraryResourceDto>[] {
  const base: Column<LibraryResourceDto>[] = [
    { key: "name", header: zh ? "名称" : "Name", render: (row) => row.name },
    {
      key: "description",
      header: zh ? "描述" : "Description",
      render: (row) => row.description || "—",
    },
    {
      key: "tags",
      header: zh ? "标签" : "Tags",
      width: "180px",
      render: (row) => (row.tags.length === 0 ? "—" : row.tags.join(", ")),
    },
    {
      key: "status",
      header: zh ? "状态" : "Status",
      width: "120px",
      render: (row) => (
        <Chip tone={row.status === "ACTIVE" ? "accent" : "warn"}>{row.status}</Chip>
      ),
    },
  ];
  // prompts/datasets 额外展示内容引用（不解析、不下载，仅目录事实）。
  const content: Column<LibraryResourceDto>[] =
    kind === "notebook"
      ? []
      : [
          {
            key: "content_ref",
            header: zh ? "内容引用" : "Content ref",
            render: (row) => <span className="mono">{row.content_ref ?? "—"}</span>,
          },
        ];
  if (actions === undefined) return [...base, ...content];
  return [...base, ...content, actionColumn(zh, actions)];
}

/** 行内动作：详情（单件读面）+ 归档/恢复（PATCH 单件）。 */
function actionColumn(zh: boolean, actions: LibraryRowActions): Column<LibraryResourceDto> {
  return {
    key: "actions",
    header: zh ? "操作" : "Actions",
    width: "180px",
    render: (row) => (
      <span className="toolbar" data-testid={`library-actions-${row.id}`}>
        <button
          type="button"
          className="btn sm ghost"
          data-testid={`library-open-${row.id}`}
          onClick={() => {
            actions.onOpen(row);
          }}
        >
          {zh ? "详情" : "Detail"}
        </button>
        <button
          type="button"
          className="btn sm ghost"
          data-testid={`library-status-${row.id}`}
          onClick={() => {
            actions.onToggleStatus(row);
          }}
        >
          {row.status === "ACTIVE" ? (zh ? "归档" : "Archive") : zh ? "恢复" : "Restore"}
        </button>
      </span>
    ),
  };
}
