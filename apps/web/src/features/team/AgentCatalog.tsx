import { useState, type Dispatch, type SetStateAction } from "react";
import type { AgentSpecDto, ModelReadDto } from "../../api/types";
import { Drawer } from "../../components/Drawer";
import { PanelSection } from "../../components/PanelSection";
import { useI18n } from "../../i18n/useI18n";
import styles from "../shared/LivePage.module.css";
import { AgentBindingEditor } from "./AgentBindingEditor";
import { AgentCards } from "./TeamAgentCards";

export function AgentCatalog({
  agents,
  models,
  onSaved,
  onChanged,
}: {
  agents: AgentSpecDto[];
  models: ModelReadDto[] | null;
  onSaved: () => void;
  onChanged: () => void;
}) {
  const { language } = useI18n();
  const zh = language === "zh";
  const [editingId, setEditingId] = useState<string | null>(null);
  const [savedId, setSavedId] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const editing = agents.find((agent) => agent.id === editingId);
  const filtered = agents.filter((agent) =>
    `${agent.id} ${agent.role}`.toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase()),
  );
  const acknowledge = () => {
    setSavedId(editingId);
    setEditingId(null);
    onSaved();
  };
  return (
    <TeamPageContent
      {...{
        zh,
        agents,
        filter,
        setFilter,
        filtered,
        setEditingId,
        savedId,
        editing,
        models,
        acknowledge,
        onChanged,
      }}
    />
  );
}

interface TeamPageContentProps {
  zh: boolean;
  agents: AgentSpecDto[];
  onChanged: () => void;
  filter: string;
  setFilter: Dispatch<SetStateAction<string>>;
  filtered: AgentSpecDto[];
  setEditingId: Dispatch<SetStateAction<string | null>>;
  savedId: string | null;
  editing: AgentSpecDto | undefined;
  models: ModelReadDto[] | null;
  acknowledge: () => void;
}

function TeamPageContent({
  zh,
  agents,
  filter,
  setFilter,
  filtered,
  setEditingId,
  savedId,
  editing,
  models,
  acknowledge,
  onChanged,
}: TeamPageContentProps) {
  return (
    <>
      <TeamPagePanelSection
        {...{ zh, agents, filter, setFilter, filtered, setEditingId, onChanged }}
      />
      {savedId !== null && (
        <p role="status" className={styles.notice}>
          {savedId} ·
          {zh
            ? "后端已确认保存配置；预检状态尚未确定。"
            : "Backend confirmed configuration saved; preflight remains undetermined."}
        </p>
      )}
      <Drawer
        open={editing !== undefined}
        onClose={() => {
          setEditingId(null);
        }}
        title={zh ? "编辑模型绑定" : "Edit model binding"}
      >
        {editing !== undefined && (
          <AgentBindingEditor
            key={`${editing.id}:${editing.version}`}
            agent={editing}
            models={models}
            onSaved={acknowledge}
          />
        )}
      </Drawer>
    </>
  );
}

interface TeamPagePanelSectionProps {
  zh: boolean;
  agents: AgentSpecDto[];
  onChanged: () => void;
  filter: string;
  setFilter: Dispatch<SetStateAction<string>>;
  filtered: AgentSpecDto[];
  setEditingId: Dispatch<SetStateAction<string | null>>;
}

function TeamPagePanelSection({
  zh,
  agents,
  filter,
  setFilter,
  filtered,
  setEditingId,
  onChanged,
}: TeamPagePanelSectionProps) {
  return (
    <PanelSection
      title={zh ? "Agent 配置实例" : "Configured agent instances"}
      count={agents.length}
      extra={
        <input
          type="search"
          className="input"
          value={filter}
          aria-label={zh ? "筛选 Agent" : "Filter agents"}
          placeholder={zh ? "按 ID 或职责筛选" : "Filter ID or role"}
          onChange={(event) => {
            setFilter(event.target.value);
          }}
        />
      }
    >
      <AgentCards agents={filtered} onEdit={setEditingId} onChanged={onChanged} />
    </PanelSection>
  );
}
