import { useState, type Dispatch, type SetStateAction } from "react";
import { api } from "../../api/client";
import type {
  AgentSpecDto,
  ModelReadDto,
  PreflightReportDto,
  RoleDefinitionDto,
  TeamTemplateDto,
} from "../../api/types";
import { ResourceBoundary } from "../../components/ResourceBoundary";
import { useCommand } from "../../hooks/useCommand";
import { useResource, type ResourceState } from "../../hooks/useResource";
import { useI18n } from "../../i18n/useI18n";
import styles from "../shared/LivePage.module.css";
import { AgentCreateDialog } from "./AgentCreateDialog";
import { AgentCatalog } from "./TeamAgentCatalog";
import { RoleDefinitions, TeamTemplates } from "./TeamDefinitions";
import { TeamPreflight } from "./TeamPreflight";
import { TeamPageHeader } from "./TeamPageHeader";
import { TeamWorkflowFooter } from "./TeamWorkflowFooter";

export function TeamPage() {
  const { language } = useI18n();
  const zh = language === "zh";
  const agents = useResource("team-agents", () => api.listAgents());
  const models = useResource("team-models", () => api.listModels());
  const roles = useResource("team-roles", () => api.listRoles());
  const templates = useResource("team-templates", () => api.listTeamTemplates());
  const preflight = useCommand((path: string) => api.compileAndPreflight(path));
  const settings = useResource("team-project-settings", () => api.getProjectSettings());
  const referenceProtocol = settings.data?.reference_protocol ?? null;
  const [creating, setCreating] = useState(false);
  const checkReference = () => {
    if (referenceProtocol === null) return;
    void preflight.run(referenceProtocol);
  };
  const afterSave = () => {
    agents.reload();
    checkReference();
  };
  const refresh = () => {
    agents.reload();
    models.reload();
    roles.reload();
    templates.reload();
    settings.reload();
  };
  return (
    <TeamPagesection
      {...{
        zh,
        refresh,
        agents,
        models,
        afterSave,
        roles,
        templates,
        preflight,
        checkReference,
        creating,
        setCreating,
        referenceProtocol,
      }}
    />
  );
}

interface TeamPagesectionProps {
  zh: boolean;
  refresh: () => void;
  agents: ResourceState<AgentSpecDto[]>;
  models: ResourceState<ModelReadDto[]>;
  afterSave: () => void;
  roles: ResourceState<RoleDefinitionDto[]>;
  templates: ResourceState<TeamTemplateDto[]>;
  preflight: {
    run: (argument: string) => Promise<void>;
    pending: boolean;
    result: PreflightReportDto | null;
    error: string | null;
  };
  checkReference: () => void;
  creating: boolean;
  setCreating: Dispatch<SetStateAction<boolean>>;
  referenceProtocol: string | null;
}

function TeamPagesection({
  zh,
  refresh,
  agents,
  models,
  afterSave,
  roles,
  templates,
  preflight,
  checkReference,
  creating,
  setCreating,
  referenceProtocol,
}: TeamPagesectionProps) {
  return (
    <section className={styles.page} data-testid="team-page">
      <TeamPageHeader {...{ zh, refresh, setCreating }} />
      <ResourceBoundary state={agents}>
        {agents.data !== null && (
          <AgentCatalog
            agents={agents.data}
            models={models.phase === "ready" ? models.data : null}
            onSaved={afterSave}
            onChanged={refresh}
          />
        )}
      </ResourceBoundary>
      <ResourceBoundary state={models}>{null}</ResourceBoundary>
      <DefinitionsSplit roles={roles} templates={templates} onChanged={refresh} />
      <TeamPreflight
        protocol={referenceProtocol}
        report={preflight.result}
        error={preflight.error}
        pending={preflight.pending}
        onCheck={checkReference}
      />
      <TeamWorkflowFooter zh={zh} />
      <AgentCreateDialog
        open={creating}
        onClose={() => {
          setCreating(false);
        }}
        roles={roles.data}
        models={models.data}
        onCreated={afterSave}
      />
    </section>
  );
}

function DefinitionsSplit({
  roles,
  templates,
  onChanged,
}: {
  roles: ResourceState<RoleDefinitionDto[]>;
  templates: ResourceState<TeamTemplateDto[]>;
  onChanged: () => void;
}) {
  return (
    <div className={styles.split}>
      <ResourceBoundary state={roles}>
        {roles.data !== null && <RoleDefinitions roles={roles.data} onChanged={onChanged} />}
      </ResourceBoundary>
      <ResourceBoundary state={templates}>
        {templates.data !== null && (
          <TeamTemplates templates={templates.data} onChanged={onChanged} />
        )}
      </ResourceBoundary>
    </div>
  );
}
