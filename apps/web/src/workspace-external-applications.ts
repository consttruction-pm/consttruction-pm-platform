import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

/**
 * Tools > Launching External Applications client (Help v26 Ch. 11, matrix row 113).
 *
 * The dictionary is the administrator's, not this module's: two privilege boxes decide who may
 * change it ("create, modify, and remove entries in the list of global external applications" and
 * the project box), and the server answers 403 `PRIVILEGE_DENIED` when the profile has not ticked
 * one. This module only reads what the server stored, sends the seven Help tags back unchanged in
 * Help's own Y/N spelling, and renders Help's two menu rules from the served `/menu` read.
 *
 * It never claims an application ran. A launch is the resolved command line plus the server's own
 * `execution: "not_performed"` (owner decision D1 — Help's <Application> is a workstation
 * executable and this deployment has no workstation). A response that says anything else is
 * refused here rather than displayed, because the copy would then be lying.
 */

export const EXTERNAL_APPLICATION_API_VERSION = "1.0";
export const EXECUTION_NOT_PERFORMED = "not_performed";
export const EXTERNAL_APPLICATION_SCOPES = ["global", "project"] as const;
export const RESERVED_ENTRY_NAMES = ["project", "menu", "resolve", "history"] as const;
export const NO_OPEN_PROJECT_REASON = "EXTERNAL_APPLICATION_NO_OPEN_PROJECT";
export const NOT_VISIBLE_REASON = "EXTERNAL_APPLICATION_NOT_VISIBLE";

const ENTRY_NAME_CHARS = /^[A-Za-z0-9_.-]+$/;
const ENTRY_NAME_MAX_CHARS = 120;

export type ExternalApplicationScope = (typeof EXTERNAL_APPLICATION_SCOPES)[number];

export type ExternalApplicationRecord = {
  entryName: string;
  menuName: string;
  apiApplication: boolean;
  application: string;
  enableIfNoProjects: boolean;
  parameters: string;
  visibleInMenu: boolean;
  workingDir: string;
  sortOrder: number;
  revision: number;
  scope: ExternalApplicationScope;
  projectId: string;
};

export type ExternalApplicationMenuRow = {
  entryName: string;
  scope: ExternalApplicationScope;
  projectId: string;
  label: string;
  sortOrder: number;
  revision: number;
  apiApplication: boolean;
  enabled: boolean;
  disabledReason: string;
};

export type ExternalApplicationHistoryEvent = {
  entryName: string;
  revision: number;
  eventType: string;
  actorId: string;
  occurredAt: string;
  reason: string;
};

export type ExternalApplicationLaunch = {
  entryName: string;
  scope: ExternalApplicationScope;
  menuName: string;
  application: string;
  workingDir: string;
  parameters: string;
  resolvedParameters: string;
  substituted: Record<string, string>;
  withheld: string[];
  unresolved: string[];
  revision: number;
  execution: typeof EXECUTION_NOT_PERFORMED;
  executionReason: string;
};

export type ExternalApplicationInput = {
  entryName: string;
  menuName: string;
  apiApplication: boolean;
  application: string;
  enableIfNoProjects: boolean;
  parameters: string;
  visibleInMenu: boolean;
  workingDir: string;
  sortOrder: number;
};

/** The selection a Tools row resolves against (Help 23048, 23089-23091). */
export type LaunchSelection = {
  openProjects?: readonly string[];
  selectedProject?: string;
  selectedBaseline?: string;
  projectCodes?: readonly string[];
  language?: string;
  country?: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.request.invalid",
      available_actions: [],
    },
  };
}

function requiredText(value: unknown, field: string, maxChars: number): string {
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`INVALID_EXTERNAL_APPLICATION_${field}`);
  }
  if (value.length > maxChars) {
    throw new Error(`INVALID_EXTERNAL_APPLICATION_${field}`);
  }
  return value;
}

/** Help's "Possible values are Y and N" (23044-23045, 23093), plus the JSON boolean a client may send. */
function flagToBoolean(value: unknown, field: string): boolean {
  if (value === true || value === "Y") return true;
  if (value === false || value === "N" || value === undefined || value === null) return false;
  throw new Error(`INVALID_EXTERNAL_APPLICATION_${field}`);
}

function booleanToFlag(value: boolean): "Y" | "N" {
  return value ? "Y" : "N";
}

function scopeValue(value: unknown): ExternalApplicationScope {
  if (value === "global" || value === "project") return value;
  throw new Error("INVALID_EXTERNAL_APPLICATION_SCOPE");
}

export function externalApplicationPath(
  context: ProjectContext,
  scope: ExternalApplicationScope,
  entryName?: string,
  action?: string,
): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/external-applications`;
  const scoped = scope === "project" ? `${base}/project` : base;
  if (!entryName) return scoped;
  return `${scoped}/${encodeURIComponent(entryName)}${action ? `/${action}` : ""}`;
}

export function validateEntryName(value: string): string {
  const name = value.trim();
  if (!name || name.length > ENTRY_NAME_MAX_CHARS || !ENTRY_NAME_CHARS.test(name)) {
    throw new Error("INVALID_EXTERNAL_APPLICATION_ENTRY_NAME");
  }
  if ((RESERVED_ENTRY_NAMES as readonly string[]).includes(name.toLowerCase())) {
    // The name is a URL segment, so these four would address a route instead of a row.
    throw new Error("EXTERNAL_APPLICATION_ENTRY_NAME_RESERVED");
  }
  return name;
}

export function parseExternalApplication(value: unknown): ExternalApplicationRecord {
  if (!isRecord(value)) throw new Error("INVALID_EXTERNAL_APPLICATION_RECORD");
  if (value.contract_version !== EXTERNAL_APPLICATION_API_VERSION) {
    throw new Error("EXTERNAL_APPLICATION_CONTRACT_VERSION");
  }
  const revision = value.revision;
  if (typeof revision !== "number" || !Number.isInteger(revision) || revision < 1) {
    throw new Error("INVALID_EXTERNAL_APPLICATION_REVISION");
  }
  const sortOrder = value.sort_order;
  if (typeof sortOrder !== "number" || !Number.isInteger(sortOrder)) {
    throw new Error("INVALID_EXTERNAL_APPLICATION_SORT_ORDER");
  }
  return {
    entryName: requiredText(value.entry_name, "ENTRY_NAME", ENTRY_NAME_MAX_CHARS),
    menuName: requiredText(value.menu_name, "MENU_NAME", 200),
    apiApplication: flagToBoolean(value.api_application, "API_APPLICATION"),
    application: requiredText(value.application, "APPLICATION", 512),
    enableIfNoProjects: flagToBoolean(value.enable_if_no_projects, "ENABLE_IF_NO_PROJECTS"),
    // <Parameters> is the one tag Help marks "Optional." (23064), so a blank string is honest.
    parameters: typeof value.parameters === "string" ? value.parameters : "",
    visibleInMenu: flagToBoolean(value.visible_in_menu, "VISIBLE_IN_MENU"),
    workingDir: requiredText(value.working_dir, "WORKING_DIR", 512),
    sortOrder,
    revision,
    scope: scopeValue(value.scope),
    projectId: typeof value.project_id === "string" ? value.project_id : "",
  };
}

export function parseExternalApplicationMenuRow(value: unknown): ExternalApplicationMenuRow {
  if (!isRecord(value)) throw new Error("INVALID_EXTERNAL_APPLICATION_MENU_ROW");
  if (typeof value.enabled !== "boolean" || typeof value.disabled_reason !== "string") {
    // The shell renders the disabled state from this pair only; a row without it is a contract
    // change, not a row to guess at.
    throw new Error("INVALID_EXTERNAL_APPLICATION_MENU_ROW");
  }
  const sortOrder = value.sort_order;
  const revision = value.revision;
  if (typeof sortOrder !== "number" || typeof revision !== "number") {
    throw new Error("INVALID_EXTERNAL_APPLICATION_MENU_ROW");
  }
  return {
    entryName: requiredText(value.entry_name, "ENTRY_NAME", ENTRY_NAME_MAX_CHARS),
    scope: scopeValue(value.scope),
    projectId: typeof value.project_id === "string" ? value.project_id : "",
    label: requiredText(value.label_en, "MENU_NAME", 200),
    sortOrder,
    revision,
    apiApplication: value.api_application === true,
    enabled: value.enabled,
    disabledReason: value.disabled_reason,
  };
}

export function parseExternalApplicationHistoryEvent(value: unknown): ExternalApplicationHistoryEvent {
  if (!isRecord(value)) throw new Error("INVALID_EXTERNAL_APPLICATION_HISTORY_EVENT");
  return {
    entryName: typeof value.entry_name === "string" ? value.entry_name : "",
    revision: typeof value.revision === "number" ? value.revision : 0,
    eventType: requiredText(value.event_type, "EVENT_TYPE", 40),
    actorId: requiredText(value.actor_id, "ACTOR_ID", 120),
    occurredAt: requiredText(value.occurred_at, "OCCURRED_AT", 64),
    reason: typeof value.reason === "string" ? value.reason : "",
  };
}

export function parseExternalApplicationLaunch(value: unknown): ExternalApplicationLaunch {
  if (!isRecord(value)) throw new Error("INVALID_EXTERNAL_APPLICATION_LAUNCH");
  if (value.contract_version !== EXTERNAL_APPLICATION_API_VERSION) {
    throw new Error("EXTERNAL_APPLICATION_CONTRACT_VERSION");
  }
  if (value.execution !== EXECUTION_NOT_PERFORMED) {
    // Anything else would mean the server started a process, and this client must not present a
    // command line as though it had run.
    throw new Error("EXTERNAL_APPLICATION_UNEXPECTED_EXECUTION");
  }
  const substituted: Record<string, string> = {};
  if (isRecord(value.substituted)) {
    for (const [token, resolved] of Object.entries(value.substituted)) {
      if (typeof resolved === "string") substituted[token] = resolved;
    }
  }
  return {
    entryName: requiredText(value.entry_name, "ENTRY_NAME", ENTRY_NAME_MAX_CHARS),
    scope: scopeValue(value.scope),
    menuName: requiredText(value.menu_name, "MENU_NAME", 200),
    application: requiredText(value.application, "APPLICATION", 512),
    workingDir: requiredText(value.working_dir, "WORKING_DIR", 512),
    parameters: typeof value.parameters === "string" ? value.parameters : "",
    resolvedParameters: requiredText(value.resolved_parameters, "RESOLVED_PARAMETERS", 4096),
    substituted,
    withheld: Array.isArray(value.withheld) ? value.withheld.filter((t): t is string => typeof t === "string") : [],
    unresolved: Array.isArray(value.unresolved) ? value.unresolved.filter((t): t is string => typeof t === "string") : [],
    revision: typeof value.revision === "number" ? value.revision : 0,
    execution: EXECUTION_NOT_PERFORMED,
    executionReason: typeof value.execution_reason === "string" ? value.execution_reason : "",
  };
}

export function buildExternalApplicationPayload(input: ExternalApplicationInput): Record<string, unknown> {
  return {
    entry_name: validateEntryName(input.entryName),
    menu_name: requiredText(input.menuName, "MENU_NAME", 200).trim(),
    api_application: booleanToFlag(input.apiApplication),
    application: requiredText(input.application, "APPLICATION", 512).trim(),
    enable_if_no_projects: booleanToFlag(input.enableIfNoProjects),
    parameters: typeof input.parameters === "string" ? input.parameters : "",
    visible_in_menu: booleanToFlag(input.visibleInMenu),
    working_dir: requiredText(input.workingDir, "WORKING_DIR", 512).trim(),
    sort_order: input.sortOrder,
  };
}

function selectionQuery(selection?: LaunchSelection): URLSearchParams {
  const query = new URLSearchParams();
  if (selection?.openProjects) query.set("open_projects", selection.openProjects.join(","));
  if (selection?.selectedProject) query.set("selected_project", selection.selectedProject);
  if (selection?.selectedBaseline) query.set("selected_baseline", selection.selectedBaseline);
  if (selection?.projectCodes) query.set("project_codes", selection.projectCodes.join(","));
  if (selection?.language) query.set("language", selection.language);
  if (selection?.country) query.set("country", selection.country);
  return query;
}

function withSuffix(path: string, query: URLSearchParams): string {
  return query.toString() ? `${path}?${query.toString()}` : path;
}

export async function loadExternalApplications(
  transport: ApiTransport,
  context: ProjectContext,
  scope: ExternalApplicationScope = "global",
  filters?: { visibleOnly?: boolean; search?: string; limit?: number },
): Promise<ApiResult<readonly ExternalApplicationRecord[]>> {
  const query = new URLSearchParams();
  if (filters?.visibleOnly) query.set("visible", "true");
  if (filters?.search) query.set("search", filters.search);
  if (filters?.limit !== undefined) query.set("limit", String(filters.limit));
  const result = await transport.get<unknown>(
    withSuffix(externalApplicationPath(context, scope), query),
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== EXTERNAL_APPLICATION_API_VERSION ||
    !Array.isArray(payload.applications)
  ) {
    return localError("INVALID_EXTERNAL_APPLICATION_LIST");
  }
  try {
    return { ok: true, data: payload.applications.map((item) => parseExternalApplication(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EXTERNAL_APPLICATION_LIST");
  }
}

export async function loadExternalApplicationMenu(
  transport: ApiTransport,
  context: ProjectContext,
  selection?: LaunchSelection,
): Promise<ApiResult<readonly ExternalApplicationMenuRow[]>> {
  const result = await transport.get<unknown>(
    withSuffix(externalApplicationPath(context, "global", "menu"), selectionQuery(selection)),
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== EXTERNAL_APPLICATION_API_VERSION ||
    !Array.isArray(payload.items)
  ) {
    return localError("INVALID_EXTERNAL_APPLICATION_MENU");
  }
  try {
    return { ok: true, data: payload.items.map((item) => parseExternalApplicationMenuRow(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EXTERNAL_APPLICATION_MENU");
  }
}

export async function loadExternalApplicationHistory(
  transport: ApiTransport,
  context: ProjectContext,
  scope: ExternalApplicationScope,
  entryName: string,
): Promise<ApiResult<readonly ExternalApplicationHistoryEvent[]>> {
  const result = await transport.get<unknown>(
    externalApplicationPath(context, scope, entryName, "history"),
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== EXTERNAL_APPLICATION_API_VERSION ||
    !Array.isArray(payload.events)
  ) {
    return localError("INVALID_EXTERNAL_APPLICATION_HISTORY");
  }
  try {
    return { ok: true, data: payload.events.map((item) => parseExternalApplicationHistoryEvent(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EXTERNAL_APPLICATION_HISTORY");
  }
}

export async function saveExternalApplication(
  transport: ApiTransport,
  context: ProjectContext,
  scope: ExternalApplicationScope,
  input: ExternalApplicationInput,
  expectedRevision?: number,
): Promise<ApiResult<ExternalApplicationRecord>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildExternalApplicationPayload(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "EXTERNAL_APPLICATION_FIELDS_REQUIRED");
  }
  let result: ApiResult<unknown> | undefined;
  if (expectedRevision === undefined) {
    result = await transport.post<Record<string, unknown>, unknown>(
      externalApplicationPath(context, scope),
      payload,
      context,
      crypto.randomUUID(),
    );
  } else if (transport.patch) {
    result = await transport.patch<Record<string, unknown>, unknown>(
      externalApplicationPath(context, scope, payload.entry_name as string),
      { ...payload, expected_revision: expectedRevision },
      context,
    );
  }
  if (!result) return localError("TRANSPORT_UNAVAILABLE");
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseExternalApplication(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EXTERNAL_APPLICATION_RESPONSE");
  }
}

export async function deleteExternalApplication(
  transport: ApiTransport,
  context: ProjectContext,
  scope: ExternalApplicationScope,
  entryName: string,
  expectedRevision: number,
): Promise<ApiResult<{ deleted: true }>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const query = new URLSearchParams({ expected_revision: String(expectedRevision) });
  const result = await transport.delete<Record<string, unknown>, unknown>(
    withSuffix(externalApplicationPath(context, scope, entryName), query),
    {},
    context,
  );
  if (!result.ok) return result;
  return { ok: true, data: { deleted: true } };
}

export async function resolveExternalApplicationLaunch(
  transport: ApiTransport,
  context: ProjectContext,
  scope: ExternalApplicationScope,
  entryName: string,
  selection?: LaunchSelection,
): Promise<ApiResult<ExternalApplicationLaunch>> {
  const result = await transport.get<unknown>(
    withSuffix(
      externalApplicationPath(context, scope, entryName, "resolve"),
      selectionQuery(selection),
    ),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseExternalApplicationLaunch(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EXTERNAL_APPLICATION_LAUNCH");
  }
}

/**
 * The notice the Tools row shows after a launch is prepared (D1).
 *
 * Kept as one function so no caller can compose its own "started" wording: Help describes a
 * workstation process, and the only honest sentence here is the command line plus why it did not
 * run on this machine.
 */
export function launchNotice(launch: ExternalApplicationLaunch, locale: string): string {
  const persian = locale.split("-")[0] === "fa";
  const missing = launch.unresolved.length
    ? persian
      ? ` پارامترهای بی‌پاسخ: ${launch.unresolved.join(" ،")}.`
      : ` Unresolved parameters: ${launch.unresolved.join(", ")}.`
    : "";
  const withheld = launch.withheld.length
    ? persian
      ? ` رمزها ارسال نمی‌شوند: ${launch.withheld.join(" ،")}.`
      : ` Credentials withheld: ${launch.withheld.join(", ")}.`
    : "";
  return persian
    ? `خط فرمان آماده شد اما اجرا نشد، چون این سامانه ایستگاه کاری نیست: ${launch.resolvedParameters}${missing}${withheld}`
    : `Command line prepared, not executed — this deployment has no workstation: ${launch.resolvedParameters}${missing}${withheld}`;
}

/** Help 23048 + 23089-23091, in the two words the menu needs. The shell renders from this table,
 * so a reason the server ever adds shows its own code rather than a wrong sentence. */
export const DISABLED_REASON_LABELS: Record<string, { en: string; fa: string }> = {
  [NO_OPEN_PROJECT_REASON]: { en: "No project is open", fa: "هیچ پروژه‌ای باز نیست" },
  [NOT_VISIBLE_REASON]: { en: "Hidden from the Tools menu", fa: "در منو نمایش داده نمی‌شود" },
};

export function disabledReasonLabel(reason: string, locale: string): string {
  const entry = DISABLED_REASON_LABELS[reason];
  if (!entry) return reason;
  return locale.split("-")[0] === "fa" ? entry.fa : entry.en;
}
