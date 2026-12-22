import { API_REQUEST_TIMEOUT_MS } from "./client.js";
import { withCsrfHeader } from "./csrf.js";
import type { ApiResult, ClientError } from "./client.js";

export type Session = {
  session_id: string;
  user_id: string;
  tenant_id: string;
  roles: string[];
  expires_at: string;
};

export type ProjectSummary = {
  project_id: string;
  tenant_id: string;
  name: string;
  revision: number;
  description?: string;
  start_date?: string | null;
  date_system?: "gregorian" | "jalali" | string;
  primary_calendar_id?: string | null;
  /** Optimistic token for metadata edits; never the workspace data revision. */
  settings_revision?: number;
  /** V26 General tab status: active, inactive, planned or what_if. */
  status?: ProjectStatus;
  /**
   * CUBI Business Domain (the EPS-level classification in P6 terms). The
   * empty string means the project has not been classified yet.
   */
  business_domain?: BusinessDomain | "";
  /** Responsible manager recorded on the project (OBS reference when available). */
  obs_responsible_manager?: string;
  /**
   * Reference into the tenant-wide Responsibility Structure (the enterprise
   * OBS hierarchy). The empty string means the project is unassigned.
   */
  obs_id?: string;
  /** Optional absolute http(s) project web-site address. */
  website_url?: string;
  checkout_state?: "checked_in" | "checked_out";
  checked_out_by?: string;
  checked_out_at?: string | null;
  /** V26 Defaults tab: applied to newly created activities only. */
  default_activity_type?: string;
  default_percent_complete_type?: string;
  default_duration_type?: string;
  default_cost_account_id?: string;
  activity_id_prefix?: string;
  activity_id_suffix?: string;
  activity_id_increment?: number;
  increment_activity_id?: boolean;
};

export type BusinessDomain =
  | "construction"
  | "oil_gas"
  | "infrastructure"
  | "industrial"
  | "energy"
  | "other";

export type ProjectStatus = "active" | "inactive" | "planned" | "what_if";

export type ProjectStatusEvent = {
  event_id: string;
  tenant_id: string;
  project_id: string;
  from_status: ProjectStatus;
  to_status: ProjectStatus;
  actor_user_id: string;
  recorded_at: string;
  settings_revision: number;
};

export type ProjectDefaultsApplicationEvent = {
  event_id: string;
  tenant_id: string;
  project_id: string;
  activity_id: string;
  applied_activity_type: string;
  applied_percent_complete_type: string;
  applied_duration_type: string;
  applied_cost_account_id: string;
  actor_user_id: string;
  recorded_at: string;
};

export type ProjectMetadataInput = {
  name: string;
  description: string;
  start_date: string | null;
  date_system: "gregorian" | "jalali";
  primary_calendar_id?: string | null;
  business_domain?: BusinessDomain | "";
  /** Responsible manager recorded on the project (OBS reference when available). */
  obs_responsible_manager?: string;
  /** Tenant-wide Responsibility Structure node this project belongs to. */
  obs_id?: string;
  /** Optional absolute http(s) project web-site address. */
  website_url?: string;
  default_activity_type?: string;
  default_percent_complete_type?: string;
  default_duration_type?: string;
  default_cost_account_id?: string;
  activity_id_prefix?: string;
  activity_id_suffix?: string;
  activity_id_increment?: number;
  increment_activity_id?: boolean;
};

export type ProjectScheduleSettings = {
  contract_version: "p6-project-schedule-settings-api.v1";
  kind: "project_schedule_settings";
  scope: { tenant_id: string; project_id: string; project_revision: number };
  record_revision: number;
  mode: "DATE_BASED" | "TIME_AWARE";
  project_calendar: {
    calendar_id: string;
    calendar_version: string;
    kind: string;
    system: "gregorian" | "jalali";
  };
  project_start: string;
  project_finish: string | null;
  schedule_options: Record<string, unknown>;
  project_leveling_priority: number;
  /**
   * Help v26 Ch.16 'Project Details, Calculations tab' (engineering-v26 pages.txt:39727-39736):
   * "Link Planned or Budget and At Completion for not started activities: When this option is
   * checked, Budgeted or Planned, Remaining, and At Completion values are set to equal for not
   * started activities." The server always answers it, so the read model types it as present.
   */
  link_planned_and_at_completion: boolean;
};

export type ProjectScheduleSettingsInput = {
  contract_version: "p6-project-schedule-settings-api.v1";
  expected_record_revision: number;
  mode: "DATE_BASED" | "TIME_AWARE";
  project_calendar_id: string;
  project_calendar_version: string;
  project_calendar_system: "gregorian" | "jalali";
  project_start: string;
  project_finish: string | null;
  schedule_options: Record<string, unknown>;
  project_leveling_priority: number;
  /**
   * Optional because a window that edits one project fact must not have to restate the others:
   * Tools > Level Resources sends only the priority, and the route keeps the stored link option
   * when the key is absent. Sending it is what Project Details > Calculations does.
   */
  link_planned_and_at_completion?: boolean;
};

export type ProjectCreateMetadata = {
  description?: string;
  start_date?: string | null;
  date_system?: "gregorian" | "jalali";
  business_domain?: BusinessDomain | "";
  obs_responsible_manager?: string;
  website_url?: string;
  default_activity_type?: string;
  default_percent_complete_type?: string;
  default_duration_type?: string;
  default_cost_account_id?: string;
  activity_id_prefix?: string;
  activity_id_suffix?: string;
  activity_id_increment?: number;
  increment_activity_id?: boolean;
};

export type CostAccountOption = {
  account_id: string;
  name: string;
  parent_account_id: string | null;
  description?: string | null;
};

export type CostAccountList = {
  contract_version: string;
  cost_accounts: Array<{
    contract_version?: string;
    kind?: string;
    scope?: { tenant_id: string; project_id: string; project_revision: number };
    cost_account: CostAccountOption;
  }>;
};

export type OBSNode = {
  obs_id: string;
  parent_obs_id: string | null;
  code: string;
  name: string;
  manager_user_id: string;
  sequence_number: number;
};

export type OBSNodeList = {
  contract_version: string;
  obs_nodes: OBSNode[];
};

export type ProjectContext = {
  tenant_id: string;
  project_id: string;
  revision: number;
  user_id: string;
};

/** `DELETE /api/projects/<id>` — the route answers with the service's own delete result. */
export type ProjectDeleteResult = {
  deleted: boolean;
  result: {
    tenant_id?: string;
    project_id?: string;
    deleted?: boolean;
    /** Rows the cascade removed, keyed by table name. */
    removed?: Record<string, number>;
  };
};

export type SessionApi = {
  getSession(): Promise<ApiResult<Session>>;
  login?(email: string, password: string): Promise<ApiResult<Session>>;
  logout?(): Promise<ApiResult<null>>;
  listProjects(): Promise<ApiResult<{ projects: ProjectSummary[] }>>;
  listSharedProjects?(): Promise<ApiResult<{ projects: ProjectSummary[] }>>;
  openProject(projectId: string): Promise<ApiResult<{ context: ProjectContext }>>;
  createProject(
    projectId: string,
    name: string,
    metadata?: ProjectCreateMetadata,
  ): Promise<ApiResult<{ context: ProjectContext }>>;
  getProject?(projectId: string): Promise<ApiResult<{ project: ProjectSummary }>>;
  /**
   * SC-41: Help v26 p.24's register command ("what happens to the reflection when I delete the
   * source project"). The body is the service's cascade census, so a witness can read which tables
   * actually lost rows instead of trusting the menu label.
   */
  deleteProject?(projectId: string): Promise<ApiResult<ProjectDeleteResult>>;
  updateProject?(
    projectId: string,
    metadata: ProjectMetadataInput,
    expectedRevision: number,
  ): Promise<ApiResult<{ project: ProjectSummary }>>;
  setProjectStatus?(
    projectId: string,
    status: ProjectStatus,
    expectedRevision: number,
  ): Promise<ApiResult<{ contract_version: string; project: ProjectSummary }>>;
  projectStatusHistory?(
    projectId: string,
  ): Promise<ApiResult<{ contract_version: string; events: ProjectStatusEvent[] }>>;
  listCostAccounts?(projectId: string): Promise<ApiResult<CostAccountList>>;
  listOBSNodes?(projectId: string): Promise<ApiResult<OBSNodeList>>;
  projectDefaultsHistory?(
    projectId: string,
  ): Promise<
    ApiResult<{ contract_version: string; events: ProjectDefaultsApplicationEvent[] }>
  >;
  setProjectCheckout?(
    projectId: string,
    checkedOut: boolean,
    expectedRevision: number,
  ): Promise<ApiResult<{ contract_version: string; project: ProjectSummary }>>;
  getProjectScheduleSettings?(
    projectId: string,
  ): Promise<ApiResult<ProjectScheduleSettings>>;
  saveProjectScheduleSettings?(
    projectId: string,
    settings: ProjectScheduleSettingsInput,
  ): Promise<ApiResult<ProjectScheduleSettings>>;
};

export class FetchSessionApi implements SessionApi {
  constructor(private readonly baseUrl: string) {}

  getSession() { return this.request<Session>("/api/session"); }

  login(email: string, password: string) {
    return this.request<Session>("/api/session", "POST", { email, password });
  }

  async logout(): Promise<ApiResult<null>> {
    const result = await this.request<null>("/api/session", "DELETE");
    return result.ok ? { ok: true, data: null } : result;
  }
  listProjects() { return this.request<{ projects: ProjectSummary[] }>("/api/projects"); }
  listSharedProjects() { return this.request<{ projects: ProjectSummary[] }>("/api/shared-projects"); }

  openProject(projectId: string) {
    return this.request<{ context: ProjectContext }>(
      `/api/projects/${encodeURIComponent(projectId)}/open`, "POST",
    );
  }

  createProject(
    projectId: string,
    name: string,
    metadata?: ProjectCreateMetadata,
  ) {
    return this.request<{ context: ProjectContext }>("/api/projects", "POST", {
      project_id: projectId, name, ...metadata,
    });
  }

  getProject(projectId: string) {
    return this.request<{ project: ProjectSummary }>(
      `/api/projects/${encodeURIComponent(projectId)}`,
    );
  }

  deleteProject(projectId: string) {
    return this.request<ProjectDeleteResult>(
      `/api/projects/${encodeURIComponent(projectId)}`, "DELETE",
    );
  }

  updateProject(
    projectId: string,
    metadata: ProjectMetadataInput,
    expectedRevision: number,
  ) {
    return this.request<{ project: ProjectSummary }>(
      `/api/projects/${encodeURIComponent(projectId)}`,
      "PATCH",
      { ...metadata, expected_revision: expectedRevision },
    );
  }

  setProjectStatus(
    projectId: string,
    status: ProjectStatus,
    expectedRevision: number,
  ) {
    return this.request<{ contract_version: string; project: ProjectSummary }>(
      `/api/projects/${encodeURIComponent(projectId)}/status`,
      "POST",
      { status, expected_revision: expectedRevision },
    );
  }

  projectStatusHistory(projectId: string) {
    return this.request<{ contract_version: string; events: ProjectStatusEvent[] }>(
      `/api/projects/${encodeURIComponent(projectId)}/status-history`,
    );
  }

  listCostAccounts(projectId: string) {
    return this.request<CostAccountList>(
      `/api/projects/${encodeURIComponent(projectId)}/p6/cost-accounts`,
    );
  }

  listOBSNodes(projectId: string) {
    return this.request<OBSNodeList>(
      `/api/projects/${encodeURIComponent(projectId)}/p6/obs-nodes`,
    );
  }

  projectDefaultsHistory(projectId: string) {
    return this.request<{
      contract_version: string;
      events: ProjectDefaultsApplicationEvent[];
    }>(`/api/projects/${encodeURIComponent(projectId)}/defaults-history`);
  }

  setProjectCheckout(projectId: string, checkedOut: boolean, expectedRevision: number) {
    return this.request<{ contract_version: string; project: ProjectSummary }>(
      `/api/projects/${encodeURIComponent(projectId)}/checkout`,
      "POST",
      { checked_out: checkedOut, expected_revision: expectedRevision },
    );
  }

  getProjectScheduleSettings(projectId: string) {
    return this.request<ProjectScheduleSettings>(
      `/api/projects/${encodeURIComponent(projectId)}/p6/schedule/settings`,
    );
  }

  saveProjectScheduleSettings(
    projectId: string,
    settings: ProjectScheduleSettingsInput,
  ) {
    return this.request<ProjectScheduleSettings>(
      `/api/projects/${encodeURIComponent(projectId)}/p6/schedule/settings`,
      "POST",
      settings,
    );
  }

  private async request<T>(
    path: string, method: "GET" | "POST" | "PATCH" | "DELETE" = "GET", body?: unknown,
  ): Promise<ApiResult<T>> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), API_REQUEST_TIMEOUT_MS);
    try {
      const response = await fetch(new URL(path, this.baseUrl), {
        method, credentials: "include",
        headers: withCsrfHeader(
          method,
          body === undefined ? {} : { "Content-Type": "application/json" },
        ),
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
      });
      const payload = await response.json().catch(() => null);
      if (response.ok) return { ok: true, data: payload as T };
      return {
        ok: false,
        error: {
          code: String(payload?.code ?? "API_ERROR"),
          retryable: Boolean(payload?.retryable ?? false),
          message_key: String(payload?.message_key ?? "error.api"),
          available_actions: Array.isArray(payload?.available_actions)
            ? payload.available_actions.map(String) : [],
        },
      };
    } catch {
      const error: ClientError = {
        code: controller.signal.aborted ? "NETWORK_TIMEOUT" : "NETWORK_ERROR",
        retryable: true,
        message_key: "error.network", available_actions: ["retry"],
      };
      return { ok: false, error };
    } finally {
      clearTimeout(timeout);
    }
  }
}

export function toWorkspaceContext(context: ProjectContext) {
  return {
    tenant_id: context.tenant_id,
    project_id: context.project_id,
    revision: context.revision,
  };
}
