/**
 * Typed client for the Update Progress family (`p6-update-progress.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/update-progress`, served by
 * `src/construction_pm/http/update_progress_routes.py` over
 * `src/construction_pm/update_progress_api.py`. The routes and their answers are asserted in
 * `tests/test_update_progress_routes.py` and `tests/test_update_progress_production_composition.py`;
 * this file is the browser's reading of that same contract, never a second opinion about the
 * arithmetic. A document the server did not send stops here as `INVALID_UPDATE_PROGRESS_RESPONSE`
 * rather than rendering as a blank cell.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.6 "Update progress for spotlighted activities", printed "Page 13 of 61" — the steps the
 *     window walks, and the two scopes ("all highlighted activities in the Gantt Chart, or … the
 *     activities that have been selected").
 *   - Ch.14 "Update Progress dialog box", printed "Page 181 of 187" and "Page 182 of 187" — the
 *     fields, the recalculate switch, and the four Apply bullets each plan row names by formula.
 *   - Ch.12, p.489 — the Admin > Project "Apply Actuals" option, the box both POSTs answer to.
 *
 * Five wire facts the window depends on, stated so the UI cannot drift:
 *
 * 1. `GET …/counts` is the one read in this family without an envelope: the service answers the
 *    counts themselves (`highlighted`, `refused`, `facts`, `facts_source`), so this file parses it
 *    by field type and treats a server-side refusal (`error`) as data the window shows, not as a
 *    transport failure.
 * 2. A plan is an answer, not a form field: `POST /plan` returns the document `POST /run` banks,
 *    with `writes: false`. The window shows what the server promised and sends the same body again
 *    to apply it.
 * 3. `content_sha256` of a plan is the digest of the plan document *before* the router added
 *    `writes` and `content_sha256` to it, so a witness can re-derive it from `plan` alone.
 * 4. `applied` (the written counts) is on the `POST /run` answer only; a receipt read back from the
 *    register carries `verified` (the re-derived digest) instead. Both are optional here on purpose.
 * 5. `settings_revision` comes from the row and a run bumps it. A stale dialog is refused with
 *    `UPDATE_PROGRESS_SETTINGS_STALE` (409), which is why the window re-reads the row after Apply.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const UPDATE_PROGRESS_API_VERSION = "p6-update-progress.v1" as const;

export const UPDATE_PROGRESS_LIST_LIMIT_DEFAULT = 50;
export const UPDATE_PROGRESS_LIST_LIMIT_MAX = 200;

export type UpdateProgressScopeMode = "all_highlighted" | "selected";
// The live register answers this pair, and the row's own choices carry the same values:
// `by_duration_type` and `always`. `always` is not `always_recalculate` — that string is the
// catalogue's sentence key for what the switch does, and sending it as a mode is refused with
// UPDATE_PROGRESS_RECALCULATE_MODE_INVALID. The live witness records both facts.
export type UpdateProgressRecalculateMode = "by_duration_type" | "always";

/** Every code this family can put on the wire, transport refusals included. */
export type UpdateProgressErrorCode =
  | "UPDATE_PROGRESS_NEW_DATA_DATE_MISSING"
  | "UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD"
  | "UPDATE_PROGRESS_RECALCULATE_MODE_INVALID"
  | "UPDATE_PROGRESS_SCOPE_MODE_INVALID"
  | "UPDATE_PROGRESS_LIMIT_INVALID"
  | "UPDATE_PROGRESS_SETTINGS_REVISION_INVALID"
  | "UPDATE_PROGRESS_RUN_ID_INVALID"
  | "UPDATE_PROGRESS_SELECTED_IDS_INVALID"
  | "UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING"
  | "UPDATE_PROGRESS_SETTINGS_MISSING"
  | "UPDATE_PROGRESS_NOTHING_TO_APPLY"
  | "UPDATE_PROGRESS_SETTINGS_STALE"
  | "UPDATE_PROGRESS_ACTIVITY_WRITE_REFUSED"
  | "UPDATE_PROGRESS_SETTINGS_WRITE_REFUSED"
  | "UPDATE_PROGRESS_ASSIGNMENT_UNITS_UNWRITABLE"
  | "UPDATE_PROGRESS_ASSIGNMENT_WRITE_REFUSED"
  | "UPDATE_PROGRESS_RUN_REFUSED"
  | "UPDATE_PROGRESS_RUN_NOT_FOUND"
  | "UPDATE_PROGRESS_RUN_UNREADABLE"
  | "UPDATE_PROGRESS_RUN_TAMPERED"
  | "UPDATE_PROGRESS_ACTIVITY_NOT_FOUND"
  | "UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED"
  | "INVALID_UPDATE_PROGRESS_RESPONSE"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "PRIVILEGE_DENIED"
  | "MODULE_ACCESS_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  | "REQUEST_BODY_INVALID";

/** One named formula per Help sentence, so a cell can be pointed at the sentence behind it. */
export type UpdateProgressFormula =
  | "actual_start_is_planned_start_when_earlier"
  | "remaining_is_early_finish_minus_new_data_date"
  | "actual_duration_is_original_minus_remaining"
  | "actual_units_is_percent_complete_times_at_complete"
  | "remaining_units_follow_the_new_data_date"
  | "actual_finish_is_planned_finish_when_earlier";

/** Where the "Units Percent Complete" operand came from, reported rather than relabelled. */
export type UpdateProgressRatioBasis =
  | "RATIO_FROM_UNITS_PERCENT"
  | "RATIO_FROM_UNITS_RATIO"
  | "RATIO_FROM_DURATION_PERCENT"
  | "RATIO_MISSING";

export const UPDATE_PROGRESS_FORMULAS: readonly UpdateProgressFormula[] = [
  "actual_start_is_planned_start_when_earlier",
  "remaining_is_early_finish_minus_new_data_date",
  "actual_duration_is_original_minus_remaining",
  "actual_units_is_percent_complete_times_at_complete",
  "remaining_units_follow_the_new_data_date",
  "actual_finish_is_planned_finish_when_earlier",
];

export const UPDATE_PROGRESS_RATIO_BASES: readonly UpdateProgressRatioBasis[] = [
  "RATIO_FROM_UNITS_PERCENT",
  "RATIO_FROM_UNITS_RATIO",
  "RATIO_FROM_DURATION_PERCENT",
  "RATIO_MISSING",
];

const SNAPSHOT_KEYS = [
  "actual_start",
  "actual_finish",
  "expected_finish",
  "original_duration",
  "percent_complete",
  "planned_finish",
  "remaining_duration",
] as const;

export type UpdateProgressScope = Readonly<{
  tenant_id: string;
  project_id: string;
  project_revision: number;
}>;

/**
 * The activity-master fields a plan promises to move, before and after.
 *
 * A row the scope refused carries an empty snapshot (`before: {}`), because the server promised
 * nothing for it; that arrives here as `null` rather than as a row of dashes the engine never said.
 * `actual_duration` is on the "after" side only and is reported, never written — Help's
 * "Actual Duration = Original Duration - Remaining Duration" has no CUBI column.
 */
export type UpdateProgressSnapshot = Readonly<{
  actual_start: string | null;
  actual_finish: string | null;
  actual_duration: number | null;
  remaining_duration: number | null;
  original_duration: number | null;
  percent_complete: string | null;
  planned_finish: string | null;
  expected_finish: string | null;
}>;

/** The dates that are not columns on the activity master, and where the window read them. */
export type UpdateProgressScheduleFacts = Readonly<{
  planned_start: string | null;
  early_finish: string | null;
  planned_finish: string | null;
  source: string;
}>;

/** One resource assignment of a row, with the units the Apply writes for it. */
export type UpdateProgressAssignment = Readonly<{
  assignment_id: string;
  resource_id: string;
  actual_units: string | null;
  remaining_units: string | null;
  planned_units: string | null;
  at_complete_units: string | null;
  target_actual_units: string | null;
  target_remaining_units: string | null;
  formulas: readonly string[];
}>;

/** One activity row of a plan: the server's promise, field by field. */
export type UpdateProgressActivityRow = Readonly<{
  activity_id: string;
  name: string;
  status: string;
  duration_type: string;
  percent_complete_type: string;
  in_scope: boolean;
  scope_reason: string;
  changed: boolean;
  treated_as_units: boolean;
  /** Null on a row the scope refused: the server promised no arithmetic for it. */
  before: UpdateProgressSnapshot | null;
  after: UpdateProgressSnapshot | null;
  formulas: readonly UpdateProgressFormula[];
  limitations: readonly string[];
  ratio_basis: UpdateProgressRatioBasis;
  ratio: string | null;
  day_basis: string;
  at_complete_units: string | null;
  schedule_facts: UpdateProgressScheduleFacts | null;
  assignments: readonly UpdateProgressAssignment[];
}>;

export type UpdateProgressCountsIn = Readonly<{
  considered: number;
  in_scope: number;
  changed: number;
  refused: number;
}>;

/** The arithmetic totals one Apply reports, per Help's four bullets. */
export type UpdateProgressTotals = Readonly<{
  changed: number;
  days_moved: number;
  actual_starts_written: number;
  actual_finishes_written: number;
  remaining_recomputed: number;
  units_recomputed: number;
  refused: number;
}>;

/** The document `POST /plan` answers, and the `plan` field of a receipt. */
export type UpdateProgressPlan = Readonly<{
  kind: "p6_update_progress_plan";
  contract: string;
  project_name: string | null;
  current_data_date: string | null;
  new_data_date: string;
  recalculate_mode: UpdateProgressRecalculateMode;
  scope_mode: UpdateProgressScopeMode;
  scope_basis: string;
  settings_revision: number | null;
  counts: UpdateProgressCountsIn;
  formula_names: readonly string[];
  limitation_codes: readonly string[];
  rows: readonly UpdateProgressActivityRow[];
  totals: UpdateProgressTotals;
  /** `null` when the document does not say: a plan inside a receipt has no writes flag. */
  writes: boolean | null;
  content_sha256: string;
}>;

/** What a written run moved, named on the `POST /run` answer only. */
export type UpdateProgressApplied = Readonly<{
  activities_updated: number;
  assignment_units_updated: number;
  progress_events_recorded: number;
  data_date_moved_to: string;
  settings_revision: number;
}>;

/** The register entry: `POST /run` banks it, `GET …/runs/<id>` reads it back with `verified`. */
export type UpdateProgressReceipt = Readonly<{
  kind: "p6_update_progress_run";
  contract_version: string;
  run_id: string;
  scope: UpdateProgressScope;
  actor_user_id: string;
  requested_at: string;
  scope_mode: UpdateProgressScopeMode;
  recalculate_mode: UpdateProgressRecalculateMode;
  previous_data_date: string | null;
  new_data_date: string;
  settings_revision: number;
  updated_activity_ids: readonly string[];
  progress_event_ids: readonly string[];
  totals: UpdateProgressTotals;
  plan: UpdateProgressPlan | null;
  content_sha256: string;
  help: Readonly<Record<string, string>>;
  applied: UpdateProgressApplied | null;
  verified: boolean | null;
  /** The register's own columns, which a read-back has and the write answer does not: `applied`
   * counted the writes as they happened, so a past run is read through these three instead. */
  considered_count: number | null;
  changed_count: number | null;
  refused_count: number | null;
}>;

/** One row of the runs register: the index columns, never the plan document. */
export type UpdateProgressRunSummary = Readonly<{
  run_id: string;
  requested_at: string;
  scope_mode: UpdateProgressScopeMode;
  recalculate_mode: UpdateProgressRecalculateMode;
  previous_data_date: string | null;
  new_data_date: string;
  settings_revision: number;
  considered_count: number;
  changed_count: number;
  refused_count: number;
  content_sha256: string;
  actor_user_id: string;
}>;

export type UpdateProgressRunList = Readonly<{
  kind: "p6_update_progress_run_list";
  contract_version: string;
  scope: UpdateProgressScope;
  count: number;
  runs: readonly UpdateProgressRunSummary[];
}>;

/** The dialog's own counts read, which carries no envelope (see wire fact 1). */
export type UpdateProgressCounts = Readonly<{
  highlighted: number;
  refused: number;
  facts: number;
  facts_source: string;
  /** Set when the service refused to build a window at all; the window shows it, not a blank. */
  error: string | null;
  detail: unknown;
}>;

/** What `GET …/p6/update-progress` answers: the row this project owns in the dialog. */
export type UpdateProgressRow = Readonly<{
  kind: "p6_update_progress_row";
  contract_version: string;
  scope: UpdateProgressScope;
  project_id: string;
  project_name: string;
  current_data_date: string | null;
  settings_present: boolean;
  settings_revision: number | null;
  activity_count: number;
  last_run: UpdateProgressRunSummary | null;
  scope_modes: readonly UpdateProgressModeChoice[];
  recalculate_modes: readonly UpdateProgressModeChoice[];
  help: Readonly<Record<string, string>>;
}>;

export type UpdateProgressModeChoice = Readonly<{
  value: string;
  label_en: string;
}>;

export type UpdateProgressCatalogue = Readonly<{
  kind: "p6_update_progress_catalogue";
  contract_version: string;
  scope_modes: readonly string[];
  recalculate_modes: readonly string[];
  formulas: readonly string[];
  limitations: readonly string[];
  duration_type_branches: Readonly<{
    duration_driven: readonly string[];
    units_driven: readonly string[];
    always_recalculate: string;
  }>;
  immutability: string;
  not_implemented: readonly string[];
  help: Readonly<Record<string, string>>;
}>;

/** The body both writes take; the window sends the identical object twice. */
export type UpdateProgressRequest = Readonly<{
  new_data_date: string;
  scope_mode: UpdateProgressScopeMode;
  recalculate_mode: UpdateProgressRecalculateMode;
  expected_settings_revision: number;
  selected_activity_ids?: readonly string[];
  project_name?: string;
}>;

export function updateProgressPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/update-progress`;
  return tail ? `${base}/${tail.replace(/^\//, "")}` : base;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: UpdateProgressErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.update_progress.${code.toLowerCase().replace(/^update_progress_/, "")}`,
      available_actions: [],
      ...(detail === undefined ? {} : { details: { detail } }),
    },
  };
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requiredText(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) ? value : null;
}

function nullableText(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  return typeof value === "string" ? value : null;
}

/** A date the server may not have: anything but string-or-null is a shape this window cannot show. */
function optionalDate(value: unknown): string | null | undefined {
  if (value === undefined || value === null) return null;
  return typeof value === "string" ? value : undefined;
}

/** An integer the server may not have (`remaining_duration` of a row that never started). */
function optionalInteger(value: unknown): number | null | undefined {
  if (value === undefined || value === null) return null;
  return integer(value);
}

function stringList(value: unknown): readonly string[] | null {
  if (!Array.isArray(value)) return null;
  return value.every((entry) => typeof entry === "string") ? [...(value as string[])] : null;
}

function helpMap(value: unknown): Readonly<Record<string, string>> | null {
  if (!isRecord(value)) return null;
  for (const entry of Object.values(value)) if (typeof entry !== "string") return null;
  return { ...value } as Record<string, string>;
}

/** Decimal and ratio arrive as text so precision survives JSON; the window keeps them as text. */
function numericText(value: unknown): string | null {
  if (value === undefined || value === null) return null;
  if (typeof value === "string") return value;
  // The activity master's own percent is a number on the wire (`percent_complete: 40.0`), so a
  // finite number is a value the window can show, not a contract drift to reject.
  return typeof value === "number" && Number.isFinite(value) ? String(value) : null;
}

function parseScope(value: unknown): UpdateProgressScope | null {
  if (!isRecord(value)) return null;
  const tenantId = requiredText(value.tenant_id);
  const projectId = requiredText(value.project_id);
  const revision = integer(value.project_revision);
  if (tenantId === null || projectId === null || revision === null) return null;
  return Object.freeze({ tenant_id: tenantId, project_id: projectId, project_revision: revision });
}

function parseScopeMode(value: unknown): UpdateProgressScopeMode | null {
  return value === "all_highlighted" || value === "selected" ? value : null;
}

function parseRecalculateMode(value: unknown): UpdateProgressRecalculateMode | null {
  return value === "by_duration_type" || value === "always" ? value : null;
}

/**
 * The two switch readers the window uses to decide what it may send.
 *
 * Both POST bodies carry one of these values, and the server refuses anything outside the pair it
 * advertised on the row. Reading the control through these functions instead of comparing strings in
 * the dialog is what keeps the window from ever inventing a mode the family never answered.
 */
export function updateProgressScopeMode(value: unknown): UpdateProgressScopeMode | null {
  return parseScopeMode(value);
}

export function updateProgressRecalculateMode(value: unknown): UpdateProgressRecalculateMode | null {
  return parseRecalculateMode(value);
}

function parseModeChoices(value: unknown): readonly UpdateProgressModeChoice[] | null {
  if (!Array.isArray(value)) return null;
  const choices = value.map((entry): UpdateProgressModeChoice | null => {
    if (!isRecord(entry)) return null;
    const choice = requiredText(entry.value);
    const label = requiredText(entry.label_en);
    return choice === null || label === null ? null : Object.freeze({ value: choice, label_en: label });
  });
  return choices.some((choice) => choice === null) ? null : Object.freeze(choices as UpdateProgressModeChoice[]);
}

/**
 * A promised snapshot, `null` for the empty one a refused row carries, or `undefined` when the
 * document has a value this contract does not describe — the difference the row parser needs.
 */
function parseSnapshot(value: unknown): UpdateProgressSnapshot | null | undefined {
  if (!isRecord(value)) return undefined;
  if (Object.keys(value).length === 0) return null;
  // The engine serialises a snapshot field by field, so a block with only some of them is not a
  // promise the window can show half of. `actual_duration` is the exception: it belongs to the
  // "after" side only, and is reported rather than written.
  for (const key of SNAPSHOT_KEYS) if (!(key in value)) return undefined;
  const actualStart = optionalDate(value.actual_start);
  const actualFinish = optionalDate(value.actual_finish);
  const remaining = optionalInteger(value.remaining_duration);
  const original = optionalInteger(value.original_duration);
  const plannedFinish = optionalDate(value.planned_finish);
  const expectedFinish = optionalDate(value.expected_finish);
  const actualDuration = optionalInteger(value.actual_duration);
  const percent = numericText(value.percent_complete);
  if (
    actualStart === undefined
    || actualFinish === undefined
    || remaining === undefined
    || original === undefined
    || plannedFinish === undefined
    || expectedFinish === undefined
    || actualDuration === undefined
  ) {
    return undefined;
  }
  return Object.freeze({
    actual_start: actualStart,
    actual_finish: actualFinish,
    actual_duration: actualDuration,
    remaining_duration: remaining,
    original_duration: original,
    percent_complete: percent,
    planned_finish: plannedFinish,
    expected_finish: expectedFinish,
  });
}

/** `null` when the row has no schedule facts at all, `undefined` when the block is malformed. */
function parseFacts(value: unknown): UpdateProgressScheduleFacts | null | undefined {
  if (value === null || value === undefined) return null;
  if (!isRecord(value)) return undefined;
  const plannedStart = optionalDate(value.planned_start);
  const earlyFinish = optionalDate(value.early_finish);
  const plannedFinish = optionalDate(value.planned_finish);
  const source = requiredText(value.source);
  if (plannedStart === undefined || earlyFinish === undefined || plannedFinish === undefined || source === null) {
    return undefined;
  }
  return Object.freeze({
    planned_start: plannedStart,
    early_finish: earlyFinish,
    planned_finish: plannedFinish,
    source,
  });
}

function parseAssignment(value: unknown): UpdateProgressAssignment | null {
  if (!isRecord(value)) return null;
  const assignmentId = requiredText(value.assignment_id);
  const resourceId = requiredText(value.resource_id);
  const formulas = stringList(value.formulas);
  if (
    assignmentId === null
    || resourceId === null
    || formulas === null
    || numericText(value.actual_units) === undefined
    || numericText(value.remaining_units) === undefined
    || numericText(value.planned_units) === undefined
    || numericText(value.at_complete_units) === undefined
    || numericText(value.target_actual_units) === undefined
    || numericText(value.target_remaining_units) === undefined
  ) {
    return null;
  }
  return Object.freeze({
    assignment_id: assignmentId,
    resource_id: resourceId,
    actual_units: numericText(value.actual_units),
    remaining_units: numericText(value.remaining_units),
    planned_units: numericText(value.planned_units),
    at_complete_units: numericText(value.at_complete_units),
    target_actual_units: numericText(value.target_actual_units),
    target_remaining_units: numericText(value.target_remaining_units),
    formulas,
  });
}

function parseRow(value: unknown): UpdateProgressActivityRow | null {
  if (!isRecord(value)) return null;
  const activityId = requiredText(value.activity_id);
  const name = text(value.name);
  const status = requiredText(value.status);
  const durationType = requiredText(value.duration_type);
  const before = parseSnapshot(value.before);
  const after = parseSnapshot(value.after);
  const formulas = stringList(value.formulas);
  const limitations = stringList(value.limitations);
  const assignments = Array.isArray(value.assignments) ? value.assignments.map(parseAssignment) : null;
  const ratioBasis = value.ratio_basis as UpdateProgressRatioBasis;
  if (
    activityId === null
    || name === null
    || status === null
    || durationType === null
    || before === undefined
    || after === undefined
    || formulas === null
    || limitations === null
    || assignments === null
    || assignments.some((assignment) => assignment === null)
    || !UPDATE_PROGRESS_RATIO_BASES.includes(ratioBasis)
    || typeof value.in_scope !== "boolean"
    || typeof value.changed !== "boolean"
    || typeof value.treated_as_units !== "boolean"
  ) {
    return null;
  }
  // A row with no schedule facts is a row the engine could not date, which is a state the window
  // can show. A block that is present but malformed is a different document, so the row is rejected.
  const facts = value.schedule_facts === null || value.schedule_facts === undefined
    ? null
    : parseFacts(value.schedule_facts);
  if (facts === undefined) return null;
  // A row the scope refused has to say why, because the window shows that reason in place of the
  // arithmetic it never got; a refused row with no reason would render as a silent dash.
  const scopeReason = text(value.scope_reason) ?? "";
  if (value.in_scope === false && scopeReason === "") return null;
  return Object.freeze({
    activity_id: activityId,
    name,
    status,
    duration_type: durationType,
    percent_complete_type: text(value.percent_complete_type) ?? "",
    in_scope: value.in_scope,
    scope_reason: scopeReason,
    changed: value.changed,
    treated_as_units: value.treated_as_units,
    before,
    after,
    formulas: formulas as readonly UpdateProgressFormula[],
    limitations,
    ratio_basis: ratioBasis,
    ratio: numericText(value.ratio),
    day_basis: text(value.day_basis) ?? "",
    at_complete_units: numericText(value.at_complete_units),
    schedule_facts: facts,
    assignments: Object.freeze(assignments as UpdateProgressAssignment[]),
  });
}

function parseTotals(value: unknown): UpdateProgressTotals | null {
  if (!isRecord(value)) return null;
  const changed = integer(value.changed);
  const daysMoved = integer(value.days_moved);
  const starts = integer(value.actual_starts_written);
  const finishes = integer(value.actual_finishes_written);
  const remaining = integer(value.remaining_recomputed);
  const units = integer(value.units_recomputed);
  const refused = integer(value.refused);
  if (
    changed === null
    || daysMoved === null
    || starts === null
    || finishes === null
    || remaining === null
    || units === null
    || refused === null
  ) {
    return null;
  }
  return Object.freeze({
    changed,
    days_moved: daysMoved,
    actual_starts_written: starts,
    actual_finishes_written: finishes,
    remaining_recomputed: remaining,
    units_recomputed: units,
    refused,
  });
}

function parseCountsBlock(value: unknown): UpdateProgressCountsIn | null {
  if (!isRecord(value)) return null;
  const considered = integer(value.considered);
  const inScope = integer(value.in_scope);
  const changed = integer(value.changed);
  const refused = integer(value.refused);
  if (considered === null || inScope === null || changed === null || refused === null) return null;
  return Object.freeze({ considered, in_scope: inScope, changed, refused });
}

/**
 * A plan document. `writes` and `content_sha256` are the router's additions to a preview answer;
 * the copy inside a receipt carries neither, so both are optional here and defaulted.
 */
function parsePlan(value: unknown): UpdateProgressPlan | null {
  if (!isRecord(value)) return null;
  if (value.kind !== "p6_update_progress_plan") return null;
  if (value.contract !== UPDATE_PROGRESS_API_VERSION && value.contract_version !== UPDATE_PROGRESS_API_VERSION) {
    return null;
  }
  const newDataDate = requiredText(value.new_data_date);
  const current = optionalDate(value.current_data_date);
  const scopeMode = parseScopeMode(value.scope_mode);
  const recalculateMode = parseRecalculateMode(value.recalculate_mode);
  const counts = parseCountsBlock(value.counts);
  const rows = Array.isArray(value.rows) ? value.rows.map(parseRow) : null;
  const totals = parseTotals(value.totals);
  const formulaNames = stringList(value.formula_names);
  const limitationCodes = stringList(value.limitation_codes);
  const scopeBasis = requiredText(value.scope_basis);
  const digest = typeof value.content_sha256 === "string" ? value.content_sha256 : "";
  if (
    newDataDate === null
    || current === undefined
    || scopeMode === null
    || recalculateMode === null
    || counts === null
    || rows === null
    || rows.some((row) => row === null)
    || totals === null
    || formulaNames === null
    || limitationCodes === null
    || scopeBasis === null
  ) {
    return null;
  }
  const settingsRevision
    = value.settings_revision === null || value.settings_revision === undefined
      ? null
      : integer(value.settings_revision);
  if (value.settings_revision !== null && value.settings_revision !== undefined && settingsRevision === null) {
    return null;
  }
  return Object.freeze({
    kind: "p6_update_progress_plan",
    contract: text(value.contract) ?? UPDATE_PROGRESS_API_VERSION,
    project_name: nullableText(value.project_name),
    current_data_date: current,
    new_data_date: newDataDate,
    recalculate_mode: recalculateMode,
    scope_mode: scopeMode,
    scope_basis: scopeBasis,
    settings_revision: settingsRevision,
    counts,
    formula_names: formulaNames,
    limitation_codes: limitationCodes,
    rows: Object.freeze(rows as UpdateProgressActivityRow[]),
    totals,
    writes: value.writes === undefined ? null : value.writes === true,
    content_sha256: digest,
  });
}

function parseRunSummary(value: unknown): UpdateProgressRunSummary | null {
  if (!isRecord(value)) return null;
  const runId = requiredText(value.run_id);
  const requestedAt = requiredText(value.requested_at);
  const scopeMode = parseScopeMode(value.scope_mode);
  const recalculateMode = parseRecalculateMode(value.recalculate_mode);
  const previous = optionalDate(value.previous_data_date);
  const newDataDate = requiredText(value.new_data_date);
  const settingsRevision = integer(value.settings_revision);
  const considered = integer(value.considered_count);
  const changed = integer(value.changed_count);
  const refused = integer(value.refused_count);
  const digest = requiredText(value.content_sha256);
  const actor = requiredText(value.actor_user_id);
  if (
    runId === null
    || requestedAt === null
    || scopeMode === null
    || recalculateMode === null
    || previous === undefined
    || newDataDate === null
    || settingsRevision === null
    || considered === null
    || changed === null
    || refused === null
    || digest === null
    || actor === null
  ) {
    return null;
  }
  return Object.freeze({
    run_id: runId,
    requested_at: requestedAt,
    scope_mode: scopeMode,
    recalculate_mode: recalculateMode,
    previous_data_date: previous,
    new_data_date: newDataDate,
    settings_revision: settingsRevision,
    considered_count: considered,
    changed_count: changed,
    refused_count: refused,
    content_sha256: digest,
    actor_user_id: actor,
  });
}

function parseApplied(value: unknown): UpdateProgressApplied | null {
  if (!isRecord(value)) return null;
  const activities = integer(value.activities_updated);
  const units = integer(value.assignment_units_updated);
  const events = integer(value.progress_events_recorded);
  const movedTo = requiredText(value.data_date_moved_to);
  const revision = integer(value.settings_revision);
  if (activities === null || units === null || events === null || movedTo === null || revision === null) {
    return null;
  }
  return Object.freeze({
    activities_updated: activities,
    assignment_units_updated: units,
    progress_events_recorded: events,
    data_date_moved_to: movedTo,
    settings_revision: revision,
  });
}

function parseReceipt(value: unknown): UpdateProgressReceipt | null {
  if (!isRecord(value)) return null;
  if (value.kind !== "p6_update_progress_run") return null;
  if (value.contract_version !== UPDATE_PROGRESS_API_VERSION) return null;
  const runId = requiredText(value.run_id);
  const scope = parseScope(value.scope);
  const actor = requiredText(value.actor_user_id);
  const requestedAt = requiredText(value.requested_at);
  const scopeMode = parseScopeMode(value.scope_mode);
  const recalculateMode = parseRecalculateMode(value.recalculate_mode);
  const previous = optionalDate(value.previous_data_date);
  const newDataDate = requiredText(value.new_data_date);
  const settingsRevision = integer(value.settings_revision);
  const updated = stringList(value.updated_activity_ids);
  const events = stringList(value.progress_event_ids);
  const totals = parseTotals(value.totals);
  const digest = requiredText(value.content_sha256);
  const help = helpMap(value.help);
  if (
    runId === null
    || scope === null
    || actor === null
    || requestedAt === null
    || scopeMode === null
    || recalculateMode === null
    || previous === undefined
    || newDataDate === null
    || settingsRevision === null
    || updated === null
    || events === null
    || totals === null
    || digest === null
    || help === null
  ) {
    return null;
  }
  const plan = value.plan === null || value.plan === undefined ? null : parsePlan(value.plan);
  if (value.plan !== null && value.plan !== undefined && plan === null) return null;
  // Wire fact 4: `applied` is on the write answer, `verified` on the register read.
  const applied
    = value.applied === null || value.applied === undefined ? null : parseApplied(value.applied);
  if (value.applied !== null && value.applied !== undefined && applied === null) return null;
  const verified
    = value.verified === undefined ? null : typeof value.verified === "boolean" ? value.verified : undefined;
  if (verified === undefined) return null;
  // Absent on the write answer, present on the register's: `null` means this is the document the
  // window was handed when the run finished, not a row it re-read from the register later.
  const consideredCount = integer(value.considered_count);
  const changedCount = integer(value.changed_count);
  const refusedCount = integer(value.refused_count);
  return Object.freeze({
    kind: "p6_update_progress_run",
    contract_version: UPDATE_PROGRESS_API_VERSION,
    run_id: runId,
    scope,
    actor_user_id: actor,
    requested_at: requestedAt,
    scope_mode: scopeMode,
    recalculate_mode: recalculateMode,
    previous_data_date: previous,
    new_data_date: newDataDate,
    settings_revision: settingsRevision,
    updated_activity_ids: updated,
    progress_event_ids: events,
    totals,
    plan,
    content_sha256: digest,
    help,
    applied,
    verified,
    considered_count: consideredCount,
    changed_count: changedCount,
    refused_count: refusedCount,
  });
}

function parseRunList(value: unknown): UpdateProgressRunList | null {
  if (!isRecord(value)) return null;
  if (value.kind !== "p6_update_progress_run_list") return null;
  if (value.contract_version !== UPDATE_PROGRESS_API_VERSION) return null;
  const scope = parseScope(value.scope);
  const count = integer(value.count);
  if (scope === null || count === null || !Array.isArray(value.runs)) return null;
  const runs = value.runs.map(parseRunSummary);
  if (runs.some((run) => run === null)) return null;
  return Object.freeze({
    kind: "p6_update_progress_run_list",
    contract_version: UPDATE_PROGRESS_API_VERSION,
    scope,
    count,
    runs: Object.freeze(runs as UpdateProgressRunSummary[]),
  });
}

function parseCounts(value: unknown): UpdateProgressCounts | null {
  if (!isRecord(value)) return null;
  const error = requiredText(value.error);
  const highlighted = integer(value.highlighted);
  const facts = integer(value.facts);
  if (highlighted === null || facts === null) return null;
  // Wire fact 1, second half: when the service cannot build a window at all it answers with its
  // refusal code and only the two counters it knows, so the rest are read as absent — the code is
  // what the dialog needs, and demanding all four would turn a clean refusal into a parse failure.
  const refused = integer(value.refused) ?? (error === null ? null : 0);
  const factsSource = text(value.facts_source) ?? (error === null ? null : "");
  if (refused === null || factsSource === null) return null;
  return Object.freeze({
    highlighted,
    refused,
    facts,
    facts_source: factsSource,
    error,
    detail: value.detail,
  });
}

function parseRowInfo(value: unknown): UpdateProgressRow | null {
  if (!isRecord(value)) return null;
  if (value.kind !== "p6_update_progress_row") return null;
  if (value.contract_version !== UPDATE_PROGRESS_API_VERSION) return null;
  const scope = parseScope(value.scope);
  const projectId = requiredText(value.project_id);
  const current = optionalDate(value.current_data_date);
  const activityCount = integer(value.activity_count);
  const scopeModes = parseModeChoices(value.scope_modes);
  const recalculateModes = parseModeChoices(value.recalculate_modes);
  const help = helpMap(value.help);
  if (
    scope === null
    || projectId === null
    || current === undefined
    || activityCount === null
    || scopeModes === null
    || recalculateModes === null
    || help === null
    || typeof value.settings_present !== "boolean"
  ) {
    return null;
  }
  const revision
    = value.settings_revision === null || value.settings_revision === undefined
      ? null
      : integer(value.settings_revision);
  if (value.settings_revision !== null && value.settings_revision !== undefined && revision === null) {
    return null;
  }
  const lastRun
    = value.last_run === null || value.last_run === undefined ? null : parseRunSummary(value.last_run);
  if (value.last_run !== null && value.last_run !== undefined && lastRun === null) return null;
  return Object.freeze({
    kind: "p6_update_progress_row",
    contract_version: UPDATE_PROGRESS_API_VERSION,
    scope,
    project_id: projectId,
    project_name: text(value.project_name) ?? projectId,
    current_data_date: current,
    settings_present: value.settings_present,
    settings_revision: revision,
    activity_count: activityCount,
    last_run: lastRun,
    scope_modes: scopeModes,
    recalculate_modes: recalculateModes,
    help,
  });
}

function parseCatalogue(value: unknown): UpdateProgressCatalogue | null {
  if (!isRecord(value)) return null;
  if (value.kind !== "p6_update_progress_catalogue") return null;
  if (value.contract_version !== UPDATE_PROGRESS_API_VERSION) return null;
  const scopeModes = stringList(value.scope_modes);
  const recalculateModes = stringList(value.recalculate_modes);
  const formulas = stringList(value.formulas);
  const limitations = stringList(value.limitations);
  const immutability = requiredText(value.immutability);
  const notImplemented = stringList(value.not_implemented);
  const help = helpMap(value.help);
  const branches = isRecord(value.duration_type_branches) ? value.duration_type_branches : null;
  const durationDriven = branches === null ? null : stringList(branches.duration_driven);
  const unitsDriven = branches === null ? null : stringList(branches.units_driven);
  const always = branches === null ? null : requiredText(branches.always_recalculate);
  if (
    scopeModes === null
    || recalculateModes === null
    || formulas === null
    || limitations === null
    || immutability === null
    || notImplemented === null
    || help === null
    || durationDriven === null
    || unitsDriven === null
    || always === null
  ) {
    return null;
  }
  return Object.freeze({
    kind: "p6_update_progress_catalogue",
    contract_version: UPDATE_PROGRESS_API_VERSION,
    scope_modes: scopeModes,
    recalculate_modes: recalculateModes,
    formulas,
    limitations,
    duration_type_branches: Object.freeze({
      duration_driven: durationDriven,
      units_driven: unitsDriven,
      always_recalculate: always,
    }),
    immutability,
    not_implemented: notImplemented,
    help,
  });
}

/** Every read and write lands here, so a document the server did not send stops now. */
function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>("INVALID_UPDATE_PROGRESS_RESPONSE") : { ok: true, data: parsed };
}

/** Clamp to the router's own bound: `_limit` answers 400 outside 1…200, so never send that. */
export function updateProgressListLimit(limit: number | undefined): number {
  if (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1) {
    return UPDATE_PROGRESS_LIST_LIMIT_DEFAULT;
  }
  return Math.min(limit, UPDATE_PROGRESS_LIST_LIMIT_MAX);
}

/**
 * The body for both writes.
 *
 * A preview that is not tied to a revision omits `expected_settings_revision` entirely — the
 * router only forwards it when it is present — and the selected ids are sent only for Help's
 * second radio button, because `all_highlighted` ignores them server-side.
 */
export function updateProgressRequestBody(
  row: Pick<UpdateProgressRow, "settings_revision">,
  newDate: string,
  scopeMode: UpdateProgressScopeMode,
  mode: UpdateProgressRecalculateMode,
  selectedIds: readonly string[] = [],
  projectName?: string,
): UpdateProgressRequest {
  const revision = row.settings_revision;
  const body: Record<string, unknown> = {
    new_data_date: newDate,
    scope_mode: scopeMode,
    recalculate_mode: mode,
  };
  if (typeof revision === "number") body.expected_settings_revision = revision;
  if (scopeMode === "selected") body.selected_activity_ids = [...selectedIds];
  if (projectName) body.project_name = projectName;
  return Object.freeze(body as UpdateProgressRequest);
}

/** A New Data Date must be strictly forward of the row's own date (Help Ch.6 step 2). */
export function isForwardDataDate(current: string | null, candidate: string | null): boolean {
  if (candidate === null || candidate.length === 0) return false;
  if (current === null) return true;
  return candidate > current;
}

export async function loadUpdateProgressRow(
  transport: ApiTransport,
  context: ProjectContext,
  projectName?: string,
): Promise<ApiResult<UpdateProgressRow>> {
  const query = projectName ? `?project_name=${encodeURIComponent(projectName)}` : "";
  return load(await transport.get<unknown>(`${updateProgressPath(context)}${query}`, context), parseRowInfo);
}

export async function loadUpdateProgressCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<UpdateProgressCatalogue>> {
  return load(
    await transport.get<unknown>(updateProgressPath(context, "catalogue"), context),
    parseCatalogue,
  );
}

/** The two radio buttons' counts, read against a date the dialog has not committed to. */
export async function loadUpdateProgressCounts(
  transport: ApiTransport,
  context: ProjectContext,
  newDataDate: string,
): Promise<ApiResult<UpdateProgressCounts>> {
  const query = `?new_data_date=${encodeURIComponent(newDataDate)}`;
  return load(
    await transport.get<unknown>(`${updateProgressPath(context, "counts")}${query}`, context),
    parseCounts,
  );
}

export async function planUpdateProgress(
  transport: ApiTransport,
  context: ProjectContext,
  body: UpdateProgressRequest,
): Promise<ApiResult<UpdateProgressPlan>> {
  return load(
    await transport.post<UpdateProgressRequest, unknown>(
      updateProgressPath(context, "plan"),
      body,
      context,
    ),
    parsePlan,
  );
}

export async function runUpdateProgress(
  transport: ApiTransport,
  context: ProjectContext,
  body: UpdateProgressRequest,
): Promise<ApiResult<UpdateProgressReceipt>> {
  return load(
    await transport.post<UpdateProgressRequest, unknown>(
      updateProgressPath(context, "run"),
      body,
      context,
    ),
    parseReceipt,
  );
}

export async function listUpdateProgressRuns(
  transport: ApiTransport,
  context: ProjectContext,
  limit?: number,
): Promise<ApiResult<UpdateProgressRunList>> {
  const clamped = updateProgressListLimit(limit);
  return load(
    await transport.get<unknown>(`${updateProgressPath(context, "runs")}?limit=${clamped}`, context),
    parseRunList,
  );
}

export async function openUpdateProgressRun(
  transport: ApiTransport,
  context: ProjectContext,
  runId: string,
): Promise<ApiResult<UpdateProgressReceipt>> {
  if (!runId) return fail<UpdateProgressReceipt>("UPDATE_PROGRESS_RUN_ID_INVALID", { run_id: runId });
  return load(
    await transport.get<unknown>(
      updateProgressPath(context, `runs/${encodeURIComponent(runId)}`),
      context,
    ),
    parseReceipt,
  );
}
