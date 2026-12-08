/**
 * HTTP client for the scenario (Reflection) service — Line 2.
 *
 * The routes mirror the Help G57535-02 journey: Create Reflection (printed
 * p.19-20 of 61) and the *Preview Changes to Project* dialog (p.21-22 of 61 and
 * p.112-114 of 187). Every response is shape-checked before it reaches a caller,
 * the same discipline the AI action client applies to its contract.
 *
 * The server is the authority: unsupported dialog boxes (.xer backup, delete /
 * replace reflection — DEC-003/DEC-004) are refused by name with a reason, and
 * the client surfaces that reason rather than hiding the box.
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";

export const SCENARIO_SERVICE_CONTRACT_VERSION = "scenario-service.v1" as const;
export const SCENARIO_MERGE_CONTRACT_VERSION = "scenario-merge.v1" as const;

/** The stored source link for one reflection project (ScenarioRecord.as_dict). */
export type ScenarioRecord = Readonly<{
  tenant_id: string;
  project_id: string;
  source_tenant_id: string;
  source_project_id: string;
  source_revision: number;
  created_by: string;
  created_at: string;
  status: string;
}>;

/** A project the service names in a response (the lifecycle's project DTO). */
export type ScenarioProjectSummary = Readonly<{
  tenant_id: string;
  project_id: string;
  name: string;
  revision: number;
  settings_revision: number;
  status: string;
}>;

/** What the create copy actually moved (ScenarioCopyReport). */
export type ScenarioCopyReport = Readonly<{
  wbs_elements: number;
  milestones: number;
  activities: number;
  relationships: number;
  source_root_mapped: boolean;
  baselines: number;
  baseline_activities: number;
}>;

export type ScenarioReflection = Readonly<{
  contract_version: typeof SCENARIO_SERVICE_CONTRACT_VERSION;
  kind: "scenario_reflection";
  scenario: ScenarioRecord;
  source: ScenarioProjectSummary;
  reflection: ScenarioProjectSummary;
  /** Present on create; the read route answers the stored link only. */
  copy: ScenarioCopyReport | null;
}>;

export type ScenarioReflectionList = Readonly<{
  contract_version: typeof SCENARIO_SERVICE_CONTRACT_VERSION;
  kind: "scenario_reflection_list";
  source: ScenarioProjectSummary;
  reflections: readonly ScenarioRecord[];
}>;

/** One grid line of the *Preview Changes to Project* dialog (p.112-113). */
export type ScenarioMergeGridRow = Readonly<{
  domain: string;
  subject_area: string;
  band: string;
  activity_id: string;
  entity_id: string;
  status: string;
  classification: string;
  field: string;
  label: string;
  value_before_merging: string;
  value_after_merging: string;
  merge_selectable: boolean;
  marked: boolean;
  will_apply: boolean;
  operation: string;
  not_applied_reason: string;
}>;

export type ScenarioBaselineOutcome = Readonly<{
  requested: boolean;
  created: boolean;
  would_create: boolean;
  baseline_id: string;
  name: string;
  reason: string;
  currency?: string;
}>;

export type ScenarioMergeResponse = Readonly<{
  contract_version: typeof SCENARIO_MERGE_CONTRACT_VERSION;
  kind: "scenario_merge";
  merge_id: string;
  outcome: "preview" | "applied";
  dry_run: boolean;
  applied: boolean;
  run_id: string;
  applied_run_id: string;
  scenario: ScenarioRecord;
  source: Readonly<{ project_id: string; revision: number; status: string }>;
  reflection: Readonly<{ project_id: string; revision: number; status: string }>;
  grid: readonly ScenarioMergeGridRow[];
  counts: Readonly<Record<string, number>>;
  scheduling_fields_applied: readonly string[];
  baseline: ScenarioBaselineOutcome;
  after_merging: Readonly<{ requested: string; applied: string }>;
  warnings: readonly string[];
  next_actions: readonly string[];
}>;

export type ScenarioMergeJournalEntry = Readonly<{
  merge_id: string;
  tenant_id: string;
  scenario_project_id: string;
  source_project_id: string;
  source_revision_before: number;
  source_revision_after: number;
  reflection_revision: number;
  actor_user_id: string;
  recorded_at: string;
  outcome: string;
  run_id: string;
  detail: Readonly<Record<string, unknown>>;
}>;

export type ScenarioMergeHistory = Readonly<{
  contract_version: typeof SCENARIO_MERGE_CONTRACT_VERSION;
  kind: "scenario_merge_history";
  merges: readonly ScenarioMergeJournalEntry[];
}>;

export type ScenarioCreateReflectionRequest = Readonly<{
  name?: string;
  reflection_project_id?: string;
  options?: Readonly<{ copy_baselines?: boolean }>;
}>;

/**
 * The merge request the dialog sends. The server derives the default selection
 * ("all activity check boxes marked") when no selection is given; an explicit
 * `activity_ids` list is what a partially cleared grid produces. Mode "none" is
 * deliberately not typeable: a cleared grid disables Merge Changes locally, and
 * the server refuses it with SCENARIO_SELECTION_EMPTY if asked anyway.
 */
export type ScenarioMergeSelection = Readonly<{
  mode?: "all";
  activity_ids?: readonly string[];
}>;

export type ScenarioMergeOptions = Readonly<{
  baseline_copy?: boolean;
  /** Explicit ISO currency override; the capture otherwise reads the cost rows. */
  baseline_currency?: string;
}>;

export type ScenarioMergeRequest = Readonly<{
  selection?: ScenarioMergeSelection;
  options?: ScenarioMergeOptions;
  run_id?: string;
}>;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function invalidResponse<T>(): ApiResult<T> {
  const error: ClientError = {
    code: "INVALID_SCENARIO_RESPONSE",
    retryable: false,
    message_key: "error.scenario.invalid_response",
    available_actions: ["refresh"],
  };
  return { ok: false, error };
}

function requireText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function parseNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function parseBoolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function parseScenarioRecord(value: unknown): ScenarioRecord | null {
  if (!isRecord(value)) return null;
  const fields = [
    "tenant_id", "project_id", "source_tenant_id", "source_project_id",
    "created_by", "created_at", "status",
  ] as const;
  if (fields.some((key) => requireText(value[key]) === null)) return null;
  const sourceRevision = parseNumber(value.source_revision);
  if (sourceRevision === null) return null;
  return Object.freeze({
    tenant_id: value.tenant_id as string,
    project_id: value.project_id as string,
    source_tenant_id: value.source_tenant_id as string,
    source_project_id: value.source_project_id as string,
    source_revision: sourceRevision,
    created_by: value.created_by as string,
    created_at: value.created_at as string,
    status: value.status as string,
  });
}

function parseProjectSummary(value: unknown): ScenarioProjectSummary | null {
  if (!isRecord(value)) return null;
  const fields = ["tenant_id", "project_id", "name", "status"] as const;
  if (fields.some((key) => requireText(value[key]) === null)) return null;
  const revision = parseNumber(value.revision);
  const settingsRevision = parseNumber(value.settings_revision);
  if (revision === null || settingsRevision === null) return null;
  return Object.freeze({
    tenant_id: value.tenant_id as string,
    project_id: value.project_id as string,
    name: value.name as string,
    revision,
    settings_revision: settingsRevision,
    status: value.status as string,
  });
}

function parseCopyReport(value: unknown): ScenarioCopyReport | null {
  if (!isRecord(value)) return null;
  const counts = ["wbs_elements", "milestones", "activities", "relationships", "baselines", "baseline_activities"] as const;
  if (counts.some((key) => parseNumber(value[key]) === null)) return null;
  const rootMapped = parseBoolean(value.source_root_mapped);
  if (rootMapped === null) return null;
  return Object.freeze({
    wbs_elements: value.wbs_elements as number,
    milestones: value.milestones as number,
    activities: value.activities as number,
    relationships: value.relationships as number,
    source_root_mapped: rootMapped,
    baselines: value.baselines as number,
    baseline_activities: value.baseline_activities as number,
  });
}

function parseReflection(value: unknown, expectCopy: boolean): ScenarioReflection | null {
  if (!isRecord(value) || value.contract_version !== SCENARIO_SERVICE_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_reflection") return null;
  const scenario = parseScenarioRecord(value.scenario);
  const source = parseProjectSummary(value.source);
  const reflection = parseProjectSummary(value.reflection);
  if (!scenario || !source || !reflection) return null;
  if (expectCopy && value.copy === undefined) return null;
  const copy = value.copy === undefined || value.copy === null ? null : parseCopyReport(value.copy);
  if (expectCopy && copy === null) return null;
  return Object.freeze({
    contract_version: SCENARIO_SERVICE_CONTRACT_VERSION,
    kind: "scenario_reflection",
    scenario,
    source,
    reflection,
    copy,
  });
}

function parseReflectionList(value: unknown): ScenarioReflectionList | null {
  if (!isRecord(value) || value.contract_version !== SCENARIO_SERVICE_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_reflection_list") return null;
  const source = parseProjectSummary(value.source);
  if (!source || !Array.isArray(value.reflections)) return null;
  const records = value.reflections.map(parseScenarioRecord);
  if (records.some((record) => record === null)) return null;
  return Object.freeze({
    contract_version: SCENARIO_SERVICE_CONTRACT_VERSION,
    kind: "scenario_reflection_list",
    source,
    reflections: Object.freeze(records as ScenarioRecord[]),
  });
}

function parseGridRow(value: unknown): ScenarioMergeGridRow | null {
  if (!isRecord(value)) return null;
  const textFields = [
    "domain", "band", "activity_id", "entity_id", "status", "field",
    "value_before_merging", "value_after_merging",
  ] as const;
  if (textFields.some((key) => typeof value[key] !== "string")) return null;
  const flags = ["merge_selectable", "marked", "will_apply"] as const;
  if (flags.some((key) => parseBoolean(value[key]) === null)) return null;
  return Object.freeze({ ...value } as ScenarioMergeGridRow);
}

function parseMergeResponse(value: unknown): ScenarioMergeResponse | null {
  if (!isRecord(value) || value.contract_version !== SCENARIO_MERGE_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_merge") return null;
  if (value.outcome !== "preview" && value.outcome !== "applied") return null;
  const textFields = ["merge_id", "run_id", "applied_run_id"] as const;
  if (textFields.some((key) => typeof value[key] !== "string")) return null;
  const dryRun = parseBoolean(value.dry_run);
  const applied = parseBoolean(value.applied);
  if (dryRun === null || applied === null || dryRun === applied) return null;
  const scenario = parseScenarioRecord(value.scenario);
  if (!scenario) return null;
  const endpoint = (candidate: unknown): { project_id: string; revision: number; status: string } | null => {
    if (!isRecord(candidate) || requireText(candidate.project_id) === null || requireText(candidate.status) === null) return null;
    const revision = parseNumber(candidate.revision);
    if (revision === null) return null;
    return { project_id: candidate.project_id as string, revision, status: candidate.status as string };
  };
  const source = endpoint(value.source);
  const reflection = endpoint(value.reflection);
  if (!source || !reflection || !Array.isArray(value.grid)) return null;
  const grid = value.grid.map(parseGridRow);
  if (grid.some((row) => row === null)) return null;
  if (!isRecord(value.counts) || !isRecord(value.baseline) || !isRecord(value.after_merging)) return null;
  const counts: Record<string, number> = {};
  for (const [key, item] of Object.entries(value.counts)) {
    const parsedCount = parseNumber(item);
    if (parsedCount === null) return null;
    counts[key] = parsedCount;
  }
  const baselineRequested = parseBoolean(value.baseline.requested);
  const baselineCreated = parseBoolean(value.baseline.created);
  // `would_create` is a preview-only field (scenario_merge._preview_baseline):
  // the apply answer reports requested/created and omits it entirely, so an
  // absent field is a faithful "nothing would be created", not a broken answer.
  const baselineWould = parseBoolean(value.baseline.would_create) ?? false;
  if (baselineRequested === null || baselineCreated === null) return null;
  if (!Array.isArray(value.scheduling_fields_applied) || !Array.isArray(value.warnings) || !Array.isArray(value.next_actions)) return null;
  return Object.freeze({
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    kind: "scenario_merge",
    merge_id: value.merge_id as string,
    outcome: value.outcome,
    dry_run: dryRun,
    applied,
    run_id: value.run_id as string,
    applied_run_id: value.applied_run_id as string,
    scenario,
    source: Object.freeze(source),
    reflection: Object.freeze(reflection),
    grid: Object.freeze(grid as ScenarioMergeGridRow[]),
    counts: Object.freeze(counts),
    scheduling_fields_applied: Object.freeze([...value.scheduling_fields_applied as string[]]),
    baseline: Object.freeze({
      ...value.baseline,
      would_create: baselineWould,
    } as ScenarioBaselineOutcome),
    after_merging: Object.freeze({
      requested: String(value.after_merging.requested ?? ""),
      applied: String(value.after_merging.applied ?? ""),
    }),
    warnings: Object.freeze([...value.warnings as string[]]),
    next_actions: Object.freeze([...value.next_actions as string[]]),
  });
}

function parseHistory(value: unknown): ScenarioMergeHistory | null {
  if (!isRecord(value) || value.contract_version !== SCENARIO_MERGE_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_merge_history") return null;
  if (!Array.isArray(value.merges)) return null;
  const entries: ScenarioMergeJournalEntry[] = [];
  for (const item of value.merges) {
    if (!isRecord(item) || requireText(item.merge_id) === null || requireText(item.outcome) === null) return null;
    const before = parseNumber(item.source_revision_before);
    const after = parseNumber(item.source_revision_after);
    const reflectionRevision = parseNumber(item.reflection_revision);
    if (before === null || after === null || reflectionRevision === null) return null;
    if (!isRecord(item.detail)) return null;
    entries.push(Object.freeze({
      merge_id: item.merge_id as string,
      tenant_id: String(item.tenant_id ?? ""),
      scenario_project_id: String(item.scenario_project_id ?? ""),
      source_project_id: String(item.source_project_id ?? ""),
      source_revision_before: before,
      source_revision_after: after,
      reflection_revision: reflectionRevision,
      actor_user_id: String(item.actor_user_id ?? ""),
      recorded_at: String(item.recorded_at ?? ""),
      outcome: item.outcome as string,
      run_id: String(item.run_id ?? ""),
      detail: Object.freeze({ ...item.detail }),
    }));
  }
  return Object.freeze({
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    kind: "scenario_merge_history",
    merges: Object.freeze(entries),
  });
}

function projectScenarioPath(projectId: string, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(projectId)}/scenario`;
  return tail ? `${base}/${tail}` : base;
}

export class ScenarioClient {
  constructor(private readonly transport: ApiTransport) {}

  /** p.19-20: every reflection of one source project this session may read. */
  async listReflections(context: ProjectContext, sourceProjectId: string): Promise<ApiResult<ScenarioReflectionList>> {
    const result = await this.transport.get<unknown>(
      projectScenarioPath(sourceProjectId, "reflections"),
      context,
    );
    if (!result.ok) return result;
    const parsed = parseReflectionList(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioReflectionList>();
  }

  /** p.19-20: the Create Reflection command, including its Copy Baselines answer. */
  async createReflection(
    context: ProjectContext,
    sourceProjectId: string,
    request: ScenarioCreateReflectionRequest = {},
  ): Promise<ApiResult<ScenarioReflection>> {
    const result = await this.transport.post<ScenarioCreateReflectionRequest, unknown>(
      projectScenarioPath(sourceProjectId, "reflections"),
      { ...request },
      context,
    );
    if (!result.ok) return result;
    const parsed = parseReflection(result.data, true);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioReflection>();
  }

  /** p.24: the stored source link for one reflection, or the 404 refusal. */
  async getReflection(context: ProjectContext, reflectionProjectId: string): Promise<ApiResult<ScenarioReflection>> {
    const result = await this.transport.get<unknown>(
      projectScenarioPath(reflectionProjectId),
      context,
    );
    if (!result.ok) return result;
    const parsed = parseReflection(result.data, false);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioReflection>();
  }

  /** p.21/p.112: preview the grid; the server writes nothing in this call. */
  async previewMerge(context: ProjectContext, reflectionProjectId: string, request: ScenarioMergeRequest = {}): Promise<ApiResult<ScenarioMergeResponse>> {
    const result = await this.transport.post<ScenarioMergeRequest, unknown>(
      projectScenarioPath(reflectionProjectId, "merge/preview"),
      { ...request },
      context,
    );
    if (!result.ok) return result;
    const parsed = parseMergeResponse(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioMergeResponse>();
  }

  /** p.22: apply the marked changes; run_id pins the grid the user saw. */
  async merge(context: ProjectContext, reflectionProjectId: string, request: ScenarioMergeRequest): Promise<ApiResult<ScenarioMergeResponse>> {
    const result = await this.transport.post<ScenarioMergeRequest, unknown>(
      projectScenarioPath(reflectionProjectId, "merge"),
      { ...request },
      context,
    );
    if (!result.ok) return result;
    const parsed = parseMergeResponse(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioMergeResponse>();
  }

  /** p.24: the merge log for one reflection, oldest first. */
  async mergeHistory(context: ProjectContext, reflectionProjectId: string): Promise<ApiResult<ScenarioMergeHistory>> {
    const result = await this.transport.get<unknown>(
      projectScenarioPath(reflectionProjectId, "merge/history"),
      context,
    );
    if (!result.ok) return result;
    const parsed = parseHistory(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioMergeHistory>();
  }
}
