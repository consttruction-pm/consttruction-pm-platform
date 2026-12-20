/**
 * HTTP client for the scenario (Reflection) service — Line 2.
 *
 * The routes mirror the Help G57535-02 journey: Create Reflection (printed
 * p.19-20 of 61, “In the context menu, click Create Reflection.”) and the *Preview Changes
 * to Project* dialog (p.21-22 of 61, “If there are any changes to merge, the system responds
 * by displaying the Preview Changes to Project dialog box.”, and p.112-114 of 187, “Use the
 * Preview Changes to Project dialog box to choose which changes made to a reflection should
 * be merged into the source project.”). Every response is shape-checked before it reaches a
 * caller,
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

/** One grid line of the *Preview Changes to Project* dialog (p.112-113, “Field:
 *  Identifies the fields that have changed in the reflection. Value before merging:
 *  Identifies data that populates this field in the source project.”). */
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

/**
 * One record the merge leaves in the source project, read out of the answer's own list rather than
 * off the grid.
 *
 * The sheet's manual-deletion sentence names kinds of element; the plan knows which records of
 * those kinds it refused, and says so once per record. A grid row is the wrong carrier for that
 * accounting: the operator can collapse a band, and a collapsed band takes its rows out of the
 * grid and out of the printout. This list is what the instruction "delete the listed records from
 * the source project by hand" points at.
 */
export type ScenarioManualDeletionRecord = Readonly<{
  domain: string;
  entity_id: string;
  activity_id: string;
  status: string;
  help_status: string;
  title: string;
  reason: string;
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

export type ScenarioXerBackup = Readonly<{
  requested: boolean;
  created: boolean;
  would_create?: boolean;
  name?: string;
  format?: string;
  encoding?: string;
  bytes?: number;
  sha256?: string;
  tables?: Readonly<Record<string, number>>;
  content?: string;
  reason?: string;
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
  xer_backup?: ScenarioXerBackup;
  warnings: readonly string[];
  next_actions: readonly string[];
  next_action_keys: readonly string[];
  warning_keys: readonly string[];
  manual_deletion_required: readonly ScenarioManualDeletionRecord[];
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

/**
 * The Projects register's right-click answer for one row (pp.24-25 of 61, corpus 15651-15687).
 * The codes are menu reasons, never HTTP statuses: `hidden_reason` names the row shape p.25 hides the
 * merge entry for, `blockers` carry the service's own refusal codes for the rules a
 * client must not evaluate for itself, and `divergences` state the clauses this product
 * cannot observe (pp.24-25, corpus 15653-15675) instead of dropping them.
 */
export const SCENARIO_MENU_STATE_CONTRACT_VERSION = "cubi-scenario-menu-state.v1" as const;

export type ScenarioMenuBlocker = Readonly<{
  code: string;
  on: readonly string[];
  detail: Readonly<Record<string, unknown>>;
}>;

export type ScenarioMenuDivergence = Readonly<{
  code: string;
  clause: string;
  note: string;
}>;

export type ScenarioMenuState = Readonly<{
  contract_version: typeof SCENARIO_MENU_STATE_CONTRACT_VERSION;
  kind: "scenario_menu_state";
  tenant_id: string;
  project_id: string;
  what_if_status: boolean;
  has_source_link: boolean;
  source_project_id: string;
  link_status: string;
  create_reflection: Readonly<{ visible: boolean; enabled: boolean; reason_code: string }>;
  merge_reflection: Readonly<{
    visible: boolean;
    enabled: boolean;
    hidden_reason: string;
    blockers: readonly ScenarioMenuBlocker[];
    source: Readonly<Record<string, unknown>>;
  }>;
  divergences: readonly ScenarioMenuDivergence[];
}>;

export const SCENARIO_SOURCE_LINKS_CONTRACT_VERSION = "cubi-scenario-source-links.v1" as const;

/**
 * One register row's Source Project answer (Help G57535-02 p.24, “The system responds by
 * displaying the name of the Project ID in the Source Project field of reflection projects.
 * Note that this field is read-only.”).
 *
 * The field shows the source's Project ID and is read-only, so this carries only what
 * the repository stores for the link — the same row :meth:`require_reflection` reads when
 * a merge resolves its source (DEC-014). Nothing here may be edited: the link is written
 * by Create Reflection and stamped by the merge, never by the column.
 */
export type ScenarioSourceLink = Readonly<{
  project_id: string;
  source_project_id: string;
  source_revision: number;
  status: string;
  created_at: string;
}>;

export type ScenarioSourceLinks = Readonly<{
  contract_version: typeof SCENARIO_SOURCE_LINKS_CONTRACT_VERSION;
  kind: "scenario_source_links";
  requested: number;
  /** Readable rows that are not reflections: the field is empty for them. */
  unlinked: readonly string[];
  /** Reflections whose stored source no longer resolves for this session (p.24's delete rule). */
  orphaned: readonly string[];
  links: Readonly<Record<string, ScenarioSourceLink>>;
}>;

export type ScenarioCreateReflectionRequest = Readonly<{  name?: string;
  reflection_project_id?: string;
  /**
   * The Copy Baselines dialog's answer (G57535-02 p.20 of 61, corpus 15422-15424, and the
   * dialog's own definition at 30097-30107).
   *
   * Help marks a set of baselines — “mark checkbox(s) in the Copy column” — so the list is the
   * documented shape, and the server validates every id against the source's real baselines
   * before it writes anything (`tests/test_scenario_service.py`). `true` is the "all" answer the
   * service suite has always sent; no dialog produces it, because no dialog can show a baseline
   * the read did not return.
   */
  options?: Readonly<{ copy_baselines?: boolean | readonly string[] }>;
}>;

export const SCENARIO_COPY_BASELINES_CONTRACT_VERSION =
  "cubi-scenario-copy-baselines.v1" as const;

/**
 * One row of the Copy Baselines dialog.
 *
 * “Project Name/Baseline Name: The Project baselines that are available.” and “Project Baseline:
 * A read-only checkbox column that is marked if the baseline is selected as the project baseline.
 * You can select which baseline is the project baseline in the Assign Baselines dialog box.”
 * (corpus 30099-30102). The marker travels as a flag the dialog renders but never writes: the
 * slot belongs to the Assign Baselines dialog, and a Copy dialog that could clear it would be a
 * second writer of one field (DEC-014).
 */
export type ScenarioCopyBaselineRow = Readonly<{
  baseline_id: string;
  name: string;
  baseline_type: string;
  project_name: string;
  is_project_baseline: boolean;
}>;

/**
 * The Copy Baselines dialog's content, read before the operator marks anything.
 *
 * `baselines` doubles as the dialog's visibility answer: corpus 15420-15421 says a source with
 * no baselines is reflected without the dialog, so an empty list is the direct-create case and no
 * separate flag exists to disagree with it. `max_copy` is the Admin Preferences number the Copy
 * column is bounded by, `null` when the asking account is not bound (corpus 30103-30107).
 */
export type ScenarioCopyBaselinesAnswer = Readonly<{
  contract_version: typeof SCENARIO_COPY_BASELINES_CONTRACT_VERSION;
  kind: "scenario_copy_baselines";
  source: ScenarioProjectSummary;
  baselines: readonly ScenarioCopyBaselineRow[];
  max_copy: number | null;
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
  /** "replace" refreshes the reflection from the source after the merge. */
  after_merging?: "keep" | "delete" | "replace";
  /** Build the source project's .xer backup before the merge (DEC-022). */
  xer_backup?: boolean;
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

/**
 * One record of the manual-deletion list. `title` and `activity_id` are what the operator searches
 * for in the source project, so an answer that omits them is not blank on our side: the empty
 * string says the record has no name to show, which the label then fills from the entity id.
 */
function parseManualDeletionRecord(value: unknown): ScenarioManualDeletionRecord | null {
  if (!isRecord(value)) return null;
  const required = ["domain", "entity_id", "status", "reason"] as const;
  if (required.some((key) => typeof value[key] !== "string")) return null;
  const optional = ["activity_id", "help_status", "title"] as const;
  if (optional.some((key) => value[key] !== undefined && value[key] !== null && typeof value[key] !== "string")) return null;
  return Object.freeze({
    domain: value.domain as string,
    entity_id: value.entity_id as string,
    activity_id: String(value.activity_id ?? ""),
    status: value.status as string,
    help_status: String(value.help_status ?? ""),
    title: String(value.title ?? ""),
    reason: value.reason as string,
  });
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
  // `xer_backup` is additive: an older server omits it, while a present value must
  // still be a shape this client can trust (requested/created booleans, string payload).
  let xerBackup: ScenarioXerBackup | undefined;
  if (value.xer_backup !== undefined) {
    if (!isRecord(value.xer_backup)) return null;
    const raw = value.xer_backup;
    const requested = parseBoolean(raw.requested);
    const created = parseBoolean(raw.created);
    if (requested === null || created === null) return null;
    const normalized: Record<string, unknown> = { requested, created };
    for (const key of ["name", "format", "encoding", "sha256", "content", "reason"]) {
      const item = raw[key];
      if (item === undefined) continue;
      if (typeof item !== "string") return null;
      normalized[key] = item;
    }
    if (raw.would_create !== undefined) {
      const would = parseBoolean(raw.would_create);
      if (would === null) return null;
      normalized.would_create = would;
    }
    if (raw.bytes !== undefined) {
      const bytes = parseNumber(raw.bytes);
      if (bytes === null) return null;
      normalized.bytes = bytes;
    }
    if (raw.tables !== undefined) {
      if (!isRecord(raw.tables)) return null;
      const tables: Record<string, number> = {};
      for (const [key, item] of Object.entries(raw.tables)) {
        const count = parseNumber(item);
        if (count === null) return null;
        tables[key] = count;
      }
      normalized.tables = Object.freeze(tables);
    }
    xerBackup = Object.freeze(normalized as ScenarioXerBackup);
  }
  // `next_action_keys` is additive to the v1 answer, so its absence is an older payload
  // rather than a broken one: the interface then reads the English sentence it pairs
  // with. A value that is present and not a list is still a contract failure.
  if (value.next_action_keys !== undefined && !Array.isArray(value.next_action_keys)) return null;
  // `warning_keys` is additive for the same reason and is read the same way: an answer
  // without it is an older server, not a broken one, and the dialog prints the sentences.
  if (value.warning_keys !== undefined && !Array.isArray(value.warning_keys)) return null;
  // `manual_deletion_required` is additive to the v1 answer the same way its keys are: an older
  // payload that reports the refusals only as grid rows is readable, it just has no record list.
  // A value that is present and is not a list, or holds a record this client cannot name, is a
  // contract failure — silently dropping half of a work order is how a record stays in the source.
  if (value.manual_deletion_required !== undefined && !Array.isArray(value.manual_deletion_required)) return null;
  const manualDeletions = value.manual_deletion_required === undefined
    ? []
    : (value.manual_deletion_required as unknown[]).map(parseManualDeletionRecord);
  if (manualDeletions.some((record) => record === null)) return null;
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
    ...(xerBackup ? { xer_backup: xerBackup } : {}),
    warnings: Object.freeze([...value.warnings as string[]]),
    warning_keys: Object.freeze(
      Array.isArray(value.warning_keys) ? [...value.warning_keys as string[]] : [],
    ),
    next_actions: Object.freeze([...value.next_actions as string[]]),
    next_action_keys: Object.freeze(
      Array.isArray(value.next_action_keys) ? [...value.next_action_keys as string[]] : [],
    ),
    manual_deletion_required: Object.freeze(manualDeletions as ScenarioManualDeletionRecord[]),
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

/**
 * A text field the service is allowed to leave empty, checked for being a string rather
 * than for carrying words: `source_project_id` and `link_status` are "" on a row that has
 * no source link, and `reason_code` / `hidden_reason` are "" when there is nothing to
 * refuse. Requiring non-empty text there would reject the honest answer for every row
 * whose entry is enabled, which is the opposite of what a shape check is for.
 */
function optionalText(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function parseMenuState(value: unknown): ScenarioMenuState | null {
  if (!isRecord(value)) return null;
  if (value.contract_version !== SCENARIO_MENU_STATE_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_menu_state") return null;
  const heads = ["tenant_id", "project_id"] as const;
  if (heads.some((key) => requireText(value[key]) === null)) return null;
  const emptiable = ["source_project_id", "link_status"] as const;
  if (emptiable.some((key) => optionalText(value[key]) === null)) return null;
  const flags = [value.what_if_status, value.has_source_link];
  if (flags.some((flag) => parseBoolean(flag) === null)) return null;

  const create = value.create_reflection;
  if (!isRecord(create)) return null;
  const createFlags = [create.visible, create.enabled];
  if (createFlags.some((flag) => parseBoolean(flag) === null)) return null;
  if (optionalText(create.reason_code) === null) return null;

  const merge = value.merge_reflection;
  if (!isRecord(merge)) return null;
  const mergeFlags = [merge.visible, merge.enabled];
  if (mergeFlags.some((flag) => parseBoolean(flag) === null)) return null;
  if (optionalText(merge.hidden_reason) === null) return null;
  if (!Array.isArray(merge.blockers) || !isRecord(merge.source)) return null;
  const blockers: ScenarioMenuBlocker[] = [];
  for (const item of merge.blockers) {
    if (!isRecord(item) || requireText(item.code) === null) return null;
    if (!Array.isArray(item.on) || item.on.some((entry) => typeof entry !== "string")) return null;
    blockers.push(
      Object.freeze({
        code: item.code as string,
        on: Object.freeze([...(item.on as string[])]),
        detail: Object.freeze(isRecord(item.detail) ? { ...item.detail } : {}),
      }),
    );
  }

  const divergences: ScenarioMenuDivergence[] = [];
  if (!Array.isArray(value.divergences)) return null;
  for (const item of value.divergences) {
    if (!isRecord(item)) return null;
    const fields = ["code", "clause", "note"] as const;
    if (fields.some((key) => requireText(item[key]) === null)) return null;
    divergences.push(
      Object.freeze({
        code: item.code as string,
        clause: item.clause as string,
        note: item.note as string,
      }),
    );
  }

  return Object.freeze({
    contract_version: SCENARIO_MENU_STATE_CONTRACT_VERSION,
    kind: "scenario_menu_state",
    tenant_id: value.tenant_id as string,
    project_id: value.project_id as string,
    what_if_status: value.what_if_status as boolean,
    has_source_link: value.has_source_link as boolean,
    source_project_id: value.source_project_id as string,
    link_status: value.link_status as string,
    create_reflection: Object.freeze({
      visible: create.visible as boolean,
      enabled: create.enabled as boolean,
      reason_code: create.reason_code as string,
    }),
    merge_reflection: Object.freeze({
      visible: merge.visible as boolean,
      enabled: merge.enabled as boolean,
      hidden_reason: merge.hidden_reason as string,
      blockers: Object.freeze(blockers),
      source: Object.freeze({ ...merge.source }),
    }),
    divergences: Object.freeze(divergences),
  });
}

function emptySourceLinks(): ScenarioSourceLinks {
  return Object.freeze({
    contract_version: SCENARIO_SOURCE_LINKS_CONTRACT_VERSION,
    kind: "scenario_source_links",
    requested: 0,
    unlinked: Object.freeze([]) as readonly string[],
    orphaned: Object.freeze([]) as readonly string[],
    links: Object.freeze({}) as Readonly<Record<string, ScenarioSourceLink>>,
  });
}

function parseSourceLinks(value: unknown): ScenarioSourceLinks | null {
  if (!isRecord(value)) return null;
  if (value.contract_version !== SCENARIO_SOURCE_LINKS_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_source_links") return null;
  const requested = parseNumber(value.requested);
  if (requested === null) return null;
  const lists = {} as Record<"unlinked" | "orphaned", string[]>;
  for (const key of ["unlinked", "orphaned"] as const) {
    const entries = value[key];
    if (!Array.isArray(entries) || entries.some((entry) => requireText(entry) === null)) return null;
    lists[key] = entries as string[];
  }
  if (!isRecord(value.links)) return null;
  const links: Record<string, ScenarioSourceLink> = {};
  for (const [projectId, entry] of Object.entries(value.links)) {
    if (!isRecord(entry)) return null;
    // A link stored under one row and naming another would put a source on the wrong
    // project, so the key and the payload have to agree before anything is rendered.
    if (requireText(entry.project_id) !== projectId) return null;
    const fields = ["source_project_id", "status", "created_at"] as const;
    if (fields.some((key) => requireText(entry[key]) === null)) return null;
    if (parseNumber(entry.source_revision) === null) return null;
    links[projectId] = Object.freeze({
      project_id: projectId,
      source_project_id: entry.source_project_id as string,
      source_revision: entry.source_revision as number,
      status: entry.status as string,
      created_at: entry.created_at as string,
    });
  }
  return Object.freeze({
    contract_version: SCENARIO_SOURCE_LINKS_CONTRACT_VERSION,
    kind: "scenario_source_links",
    requested,
    unlinked: Object.freeze(lists.unlinked),
    orphaned: Object.freeze(lists.orphaned),
    links: Object.freeze(links),
  });
}

function parseCopyBaselineRow(value: unknown): ScenarioCopyBaselineRow | null {
  if (!isRecord(value)) return null;
  const baselineId = requireText(value.baseline_id);
  const name = requireText(value.name);
  const projectName = requireText(value.project_name);
  const baselineType = requireText(value.baseline_type);
  const marked = parseBoolean(value.is_project_baseline);
  if (baselineId === null || name === null || projectName === null) return null;
  if (baselineType === null || marked === null) return null;
  return Object.freeze({
    baseline_id: baselineId,
    name,
    project_name: projectName,
    baseline_type: baselineType,
    is_project_baseline: marked,
  });
}

function parseCopyBaselinesAnswer(value: unknown): ScenarioCopyBaselinesAnswer | null {
  if (!isRecord(value)) return null;
  if (value.contract_version !== SCENARIO_COPY_BASELINES_CONTRACT_VERSION) return null;
  if (value.kind !== "scenario_copy_baselines") return null;
  const source = parseProjectSummary(value.source);
  if (!source) return null;
  if (!Array.isArray(value.baselines)) return null;
  const rows: ScenarioCopyBaselineRow[] = [];
  const seen = new Set<string>();
  for (const entry of value.baselines) {
    const row = parseCopyBaselineRow(entry);
    // Two rows for one baseline id would let the operator mark the same baseline twice and send
    // a list the server collapses to one, so the count on screen would not be the count copied.
    if (!row || seen.has(row.baseline_id)) return null;
    seen.add(row.baseline_id);
    rows.push(row);
  }
  // The field must be there and be either the tab's number or an explicit null: guessed bounds
  // are how a dialog starts refusing markings the create would have accepted.
  if (!("max_copy" in value)) return null;
  let maxCopy: number | null = null;
  if (value.max_copy !== null) {
    const bound = parseNumber(value.max_copy);
    if (bound === null) return null;
    maxCopy = bound;
  }
  return Object.freeze({
    contract_version: SCENARIO_COPY_BASELINES_CONTRACT_VERSION,
    kind: "scenario_copy_baselines",
    source,
    baselines: Object.freeze(rows),
    max_copy: maxCopy,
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

  /**
   * p.20 of 61 (corpus 15420-15424): what the Copy Baselines dialog shows. A read, like menu-state and the
   * Source Project column — nothing is written and nothing is audited, and an empty
   * `baselines` list is Help's own instruction to skip the dialog and create the
   * reflection directly (corpus 15420-15421).
   */
  async copyBaselines(
    context: ProjectContext,
    sourceProjectId: string,
  ): Promise<ApiResult<ScenarioCopyBaselinesAnswer>> {
    const result = await this.transport.get<unknown>(
      projectScenarioPath(sourceProjectId, "copy-baselines"),
      context,
    );
    if (!result.ok) return result;
    const parsed = parseCopyBaselinesAnswer(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioCopyBaselinesAnswer>();
  }

  /**
   * p.19-20: the Create Reflection command, including its Copy Baselines answer.
   */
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

  /**
   * pp.24-25 (corpus 15656-15687): the row's own menu answer. The register reads it instead
   * of judging authority itself, so a greyed-out entry and a refused merge always say the same thing.
   */
  async getMenuState(context: ProjectContext, projectId: string): Promise<ApiResult<ScenarioMenuState>> {
    const result = await this.transport.get<unknown>(
      projectScenarioPath(projectId, "menu-state"),
      context,
    );
    if (!result.ok) return result;
    const parsed = parseMenuState(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioMenuState>();
  }

  /**
   * p.24: the Source Project field for a page of register rows, in one read — the sheet
   * adds the column with “In the General section of the Available Options column, select
   * Source Project and click to move the Source Project field into the Selected Options
   * column.”, and the field it then prints is read-only.
   *
   * The register renders many rows at once, so the column is asked for as a batch instead
   * of one request per row. An empty page of rows is answered locally: there is nothing
   * for the server to look up, and a request would only produce an empty answer.
   */
  async getSourceLinks(
    context: ProjectContext,
    projectIds: readonly string[],
  ): Promise<ApiResult<ScenarioSourceLinks>> {
    const ids: string[] = [];
    for (const projectId of projectIds) {
      const trimmed = projectId.trim();
      if (trimmed && !ids.includes(trimmed)) ids.push(trimmed);
    }
    if (!ids.length) return { ok: true, data: emptySourceLinks() };
    const result = await this.transport.get<unknown>(
      `/api/scenario/source-links?projects=${encodeURIComponent(ids.join(","))}`,
      context,
    );
    if (!result.ok) return result;
    const parsed = parseSourceLinks(result.data);
    return parsed ? { ok: true, data: parsed } : invalidResponse<ScenarioSourceLinks>();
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
