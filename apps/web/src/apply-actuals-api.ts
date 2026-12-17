/**
 * Typed client for the Apply Actuals family (`p6-apply-actuals.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/apply-actuals`, served by
 * `src/construction_pm/http/apply_actuals_routes.py` over
 * `src/construction_pm/apply_actuals_api.py`. The routes and their answers are
 * asserted in `tests/test_apply_actuals_routes.py` and
 * `tests/test_apply_actuals_production_composition.py`; this file is the browser's
 * reading of that same contract, never a second opinion about the arithmetic.
 *
 * Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02):
 *   - Ch.6 "Apply actuals", printed "Page 16 of 61" and "Page 17 of 61" — the steps this
 *     dialog walks and the two recalculation rules (`by_duration_type`, `always`).
 *   - Ch.14 "Apply Actuals dialog box", printed "Page 12 of 187" — the fields below.
 *   - Ch.12, p.489 — the Admin > Project privilege that decides whether Apply is offered.
 *
 * Four wire facts the window depends on, stated here so the UI cannot drift:
 *
 * 1. Every tail is scoped to one project. There is no multi-project endpoint: the shared
 *    data date is a UI convenience, and "shared" still means one `POST /run` per project,
 *    each with that project's own `expected_settings_revision`.
 * 2. `GET …/p6/apply-actuals` answers `period_candidates`, which are the period *ends*
 *    after the project's current data date. Those, not a calendar guessed in the browser,
 *    are what the New Data Date stepper walks through.
 * 3. A plan is an answer, not a form field: `POST /plan` returns the same document shape as
 *    `POST /run` minus the write, with `writes: false`. The window shows what the server
 *    promised and sends the same body again to apply it.
 * 4. `expected_settings_revision` comes from the row, and a run bumps it. A second run on a
 *    stale dialog is refused with `APPLY_ACTUALS_SETTINGS_STALE` (409), which is why the
 *    window re-reads the row after every apply instead of reusing the number it posted.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const APPLY_ACTUALS_API_VERSION = "p6-apply-actuals.v1" as const;

export const APPLY_ACTUALS_LIST_LIMIT_DEFAULT = 50;
export const APPLY_ACTUALS_LIST_LIMIT_MAX = 200;

export type ApplyActualsRecalculateMode = "by_duration_type" | "always";
export type ApplyActualsDataDateMode = "per_project" | "shared";

/** Every code this family can put on the wire, transport refusals included. */
export type ApplyActualsErrorCode =
  | "APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED"
  | "APPLY_ACTUALS_NEW_DATA_DATE_INVALID"
  | "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD"
  | "APPLY_ACTUALS_DATA_DATE_MODE_INVALID"
  | "APPLY_ACTUALS_MODE_INVALID"
  | "APPLY_ACTUALS_DATE_REQUIRED"
  | "APPLY_ACTUALS_LIMIT_INVALID"
  | "APPLY_ACTUALS_SETTINGS_MISSING"
  | "APPLY_ACTUALS_SETTINGS_STALE"
  | "APPLY_ACTUALS_SETTINGS_REVISION_INVALID"
  | "APPLY_ACTUALS_WINDOW_EMPTY"
  | "APPLY_ACTUALS_PERIOD_ALREADY_APPLIED"
  | "APPLY_ACTUALS_ACTIVITY_WRITE_REFUSED"
  | "APPLY_ACTUALS_SETTINGS_WRITE_REFUSED"
  | "APPLY_ACTUALS_REVISION_CONFLICT"
  | "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED"
  | "APPLY_ACTUALS_RUN_ID_REQUIRED"
  | "APPLY_ACTUALS_RUN_ID_INVALID"
  | "APPLY_ACTUALS_RUN_ID_CONFLICT"
  | "APPLY_ACTUALS_RUN_NOT_FOUND"
  | "APPLY_ACTUALS_RUN_REFUSED"
  | "APPLY_ACTUALS_RUN_UNREADABLE"
  | "APPLY_ACTUALS_RUN_TAMPERED"
  | "APPLY_ACTUALS_RUN_DIGEST_MISMATCH"
  | "APPLY_ACTUALS_ACTOR_REQUIRED"
  | "INVALID_APPLY_ACTUALS_RESPONSE"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "PRIVILEGE_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  | "REQUEST_BODY_INVALID";

/** Which of the Help's two rules produced a row's remaining duration, in the server's words. */
export type ApplyActualsFormula =
  | "remaining_is_remaining_units_over_units_per_time"
  | "remaining_is_duration_minus_actual_duration"
  | "remaining_is_duration_times_unfinished_ratio";

export type ApplyActualsProgressBasis =
  | "BASIS_ASSIGNMENT_UNITS"
  | "BASIS_PERCENT_COMPLETE"
  | "BASIS_ELAPSED_WORKING_DAYS"
  | "BASIS_NO_PROGRESS";

/** The gaps the engine states instead of hiding; the window shows them verbatim. */
export type ApplyActualsLimitation =
  | "PERCENT_COMPLETE_LEFT_AS_ENTERED"
  | "APPLY_ACTUALS_UNITS_PER_TIME_MISSING"
  | "APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND"
  | "APPLY_ACTUALS_PROGRESS_BASIS_MISSING"
  | "APPLY_ACTUALS_TIMESHEET_ANCHORS_ARE_PERIOD_ENDS"
  | "APPLY_ACTUALS_ASSIGNMENT_BUCKETS_NOT_REWRITTEN"
  | "PROJECT_OPTION_RECALCULATE_ACTUAL_UNITS_AND_COST_ABSENT";

export type ApplyActualsModeChoice = Readonly<{ value: ApplyActualsRecalculateMode; label_en: string }>;
export type ApplyActualsDataDateModeChoice = Readonly<{
  value: ApplyActualsDataDateMode;
  label_en: string;
}>;

/** Where the row stood before the window's arithmetic and where it will stand after. */
export type ApplyActualsActivityFields = Readonly<{
  actual_start: string | null;
  actual_finish: string | null;
  remaining_duration: number | null;
  remaining_start: string | null;
  percent_complete: string | null;
  percent_complete_type: string | null;
  status: string;
  status_code: string;
  duration_type: string;
  duration_value: string;
}>;

/** One activity row of a plan: the server's promise, field by field. */
export type ApplyActualsActivity = Readonly<{
  activity_id: string;
  name: string;
  duration_type: string;
  formula: ApplyActualsFormula;
  progress_basis: ApplyActualsProgressBasis;
  progress_ratio: string;
  actual_duration_days: number;
  remaining_duration: number | null;
  remaining_units: string | null;
  units_per_time: string | null;
  window_actual_units: string;
  window_actual_cost: string;
  prior_actual_units: string;
  window_period_ids: readonly string[];
  started: boolean;
  finished: boolean;
  changed: boolean;
  before: ApplyActualsActivityFields;
  after: ApplyActualsActivityFields;
  limitations: readonly ApplyActualsLimitation[];
}>;

export type ApplyActualsPeriod = Readonly<{
  period_id: string;
  name: string;
  start_date: string;
  end_date: string;
  status: string;
}>;

export type ApplyActualsWindow = Readonly<{
  period_ids: readonly string[];
  period_ids_applied_to: readonly string[];
  periods: readonly ApplyActualsPeriod[];
}>;

export type ApplyActualsTotals = Readonly<{
  activities_in_window: number;
  activities_changed: number;
  activities_started: number;
  activities_finished: number;
  applied_actual_units: string;
  applied_actual_cost: string;
}>;

export type ApplyActualsProjectStamp = Readonly<{
  project_id: string;
  project_name: string;
  current_data_date: string | null;
  planned_start: string | null;
}>;

export type ApplyActualsScope = Readonly<{
  tenant_id: string;
  project_id: string;
  project_revision: number;
}>;

/** The document `POST /plan` answers, and the `plan` field of a run receipt. */
export type ApplyActualsPlan = Readonly<{
  contract_version: typeof APPLY_ACTUALS_API_VERSION;
  kind: "p6_apply_actuals_plan";
  writes: boolean;
  new_data_date: string;
  recalculate_mode: ApplyActualsRecalculateMode;
  data_date_mode: ApplyActualsDataDateMode;
  project: ApplyActualsProjectStamp;
  scope: ApplyActualsScope;
  window: ApplyActualsWindow;
  totals: ApplyActualsTotals;
  activities: readonly ApplyActualsActivity[];
  period_candidates: readonly string[];
  limitations: readonly string[];
  help: Readonly<Record<string, string>>;
}>;

/** What a run actually moved, as the receipt states it. */
export type ApplyActualsApplied = Readonly<{
  data_date_moved_to: string;
  settings_revision: number;
  activities_updated: number;
}>;

/** The immutable register entry `POST /run` banks and `GET …/runs/<id>` reads back. */
export type ApplyActualsReceipt = Readonly<{
  contract_version: typeof APPLY_ACTUALS_API_VERSION;
  kind: "p6_apply_actuals_run";
  run_id: string;
  actor_user_id: string;
  requested_at: string;
  previous_data_date: string | null;
  new_data_date: string;
  recalculate_mode: ApplyActualsRecalculateMode;
  data_date_mode: ApplyActualsDataDateMode;
  settings_revision: number;
  content_sha256: string;
  applied_period_ids: readonly string[];
  updated_activity_ids: readonly string[];
  scope: ApplyActualsScope;
  totals: ApplyActualsTotals;
  applied: ApplyActualsApplied | null;
  plan: ApplyActualsPlan | null;
  help: Readonly<Record<string, string>>;
}>;

/** One row of the runs tab: the register index, not the whole document. */
export type ApplyActualsRunSummary = Readonly<{
  run_id: string;
  actor_user_id: string;
  requested_at: string;
  previous_data_date: string | null;
  new_data_date: string;
  recalculate_mode: ApplyActualsRecalculateMode;
  data_date_mode: ApplyActualsDataDateMode;
  settings_revision: number;
  content_sha256: string;
  activities_changed: number;
  applied_actual_units: string;
  applied_actual_cost: string;
}>;

export type ApplyActualsRunList = Readonly<{
  contract_version: typeof APPLY_ACTUALS_API_VERSION;
  kind: "p6_apply_actuals_run_list";
  count: number;
  scope: ApplyActualsScope;
  runs: readonly ApplyActualsRunSummary[];
}>;

/** The row `GET …/p6/apply-actuals` answers: what the dialog may offer at all. */
export type ApplyActualsRow = Readonly<{
  contract_version: typeof APPLY_ACTUALS_API_VERSION;
  kind: "p6_apply_actuals_row";
  project_id: string;
  project_name: string;
  project_name_source: string;
  current_data_date: string | null;
  planned_start: string | null;
  schedule_mode: string;
  settings_present: boolean;
  settings_revision: number;
  period_count: number;
  period_candidates: readonly string[];
  recalculate_modes: readonly ApplyActualsModeChoice[];
  data_date_modes: readonly ApplyActualsDataDateModeChoice[];
  last_run: ApplyActualsRunSummary | null;
  scope: ApplyActualsScope;
  help: Readonly<Record<string, string>>;
}>;

export type ApplyActualsCatalogue = Readonly<{
  contract_version: typeof APPLY_ACTUALS_API_VERSION;
  kind: "p6_apply_actuals_catalogue";
  recalculate_modes: readonly string[];
  data_date_modes: readonly string[];
  progress_bases: readonly string[];
  limitations: readonly string[];
  duration_type_branches: Readonly<{
    units_driven: readonly string[];
    duration_driven: readonly string[];
    always_recalculate: string;
  }>;
  immutability: string;
  help: Readonly<Record<string, string>>;
}>;

/** The body both writes take; the window sends the identical object twice. */
export type ApplyActualsRequest = Readonly<{
  new_data_date: string;
  recalculate_mode: ApplyActualsRecalculateMode;
  data_date_mode: ApplyActualsDataDateMode;
  expected_settings_revision: number;
}>;

export function applyActualsPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/apply-actuals`;
  return tail ? `${base}/${tail.replace(/^\//, "")}` : base;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: ApplyActualsErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.apply_actuals.${code.toLowerCase().replace(/^apply_actuals_/, "")}`,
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
  if (value === null) return null;
  return typeof value === "string" ? value : null;
}

/** A date the server may not have: anything but a string-or-null is a shape we cannot show. */
function optionalDate(value: unknown): string | null | undefined {
  if (value === undefined || value === null) return null;
  return typeof value === "string" ? value : undefined;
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

/** Decimal, cost and ratio arrive as text so precision survives JSON; keep it as text. */
function numericText(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function parseScope(value: unknown): ApplyActualsScope | null {
  if (!isRecord(value)) return null;
  const tenantId = requiredText(value.tenant_id);
  const projectId = requiredText(value.project_id);
  const revision = integer(value.project_revision);
  if (tenantId === null || projectId === null || revision === null) return null;
  return Object.freeze({ tenant_id: tenantId, project_id: projectId, project_revision: revision });
}

function parseFields(value: unknown): ApplyActualsActivityFields | null {
  if (!isRecord(value)) return null;
  const durationValue = requiredText(value.duration_value);
  const status = requiredText(value.status);
  const statusCode = requiredText(value.status_code);
  const durationType = requiredText(value.duration_type);
  if (durationValue === null || status === null || statusCode === null || durationType === null) {
    return null;
  }
  // A row that is not started carries no remaining duration: null is a value here, not a gap.
  const remaining =
    value.remaining_duration === null || value.remaining_duration === undefined
      ? null
      : integer(value.remaining_duration);
  if (value.remaining_duration !== null && value.remaining_duration !== undefined && remaining === null) {
    return null;
  }
  const percent =
    value.percent_complete === null || value.percent_complete === undefined
      ? null
      : numericText(value.percent_complete);
  if (value.percent_complete !== null && value.percent_complete !== undefined && percent === null) {
    return null;
  }
  return Object.freeze({
    actual_start: nullableText(value.actual_start) ?? null,
    actual_finish: nullableText(value.actual_finish) ?? null,
    remaining_duration: remaining,
    remaining_start: nullableText(value.remaining_start) ?? null,
    percent_complete: percent,
    percent_complete_type: nullableText(value.percent_complete_type) ?? null,
    status,
    status_code: statusCode,
    duration_type: durationType,
    duration_value: durationValue,
  });
}

function parseActivity(value: unknown): ApplyActualsActivity | null {
  if (!isRecord(value)) return null;
  const activityId = requiredText(value.activity_id);
  const name = text(value.name);
  const formula = value.formula as ApplyActualsFormula;
  const basis = value.progress_basis as ApplyActualsProgressBasis;
  if (
    activityId === null
    || name === null
    || ![
      "remaining_is_remaining_units_over_units_per_time",
      "remaining_is_duration_minus_actual_duration",
      "remaining_is_duration_times_unfinished_ratio",
    ].includes(formula)
    || ![
      "BASIS_ASSIGNMENT_UNITS",
      "BASIS_PERCENT_COMPLETE",
      "BASIS_ELAPSED_WORKING_DAYS",
      "BASIS_NO_PROGRESS",
    ].includes(basis)
  ) {
    return null;
  }
  const before = parseFields(value.before);
  const after = parseFields(value.after);
  const periodIds = stringList(value.window_period_ids);
  const limitations = stringList(value.limitations);
  const changedDays = integer(value.actual_duration_days);
  const remainingDuration =
    value.remaining_duration === null || value.remaining_duration === undefined
      ? null
      : integer(value.remaining_duration);
  if (
    before === null
    || after === null
    || periodIds === null
    || limitations === null
    || changedDays === null
    || (value.remaining_duration !== null && value.remaining_duration !== undefined && remainingDuration === null)
  ) {
    return null;
  }
  return Object.freeze({
    activity_id: activityId,
    name,
    duration_type: text(value.duration_type) ?? "",
    formula,
    progress_basis: basis,
    progress_ratio: numericText(value.progress_ratio) ?? "",
    actual_duration_days: changedDays,
    remaining_duration: remainingDuration,
    remaining_units: nullableText(value.remaining_units),
    units_per_time: nullableText(value.units_per_time),
    window_actual_units: numericText(value.window_actual_units) ?? "",
    window_actual_cost: numericText(value.window_actual_cost) ?? "",
    prior_actual_units: numericText(value.prior_actual_units) ?? "",
    window_period_ids: periodIds,
    started: value.started === true,
    finished: value.finished === true,
    changed: value.changed === true,
    before,
    after,
    limitations: limitations as readonly ApplyActualsLimitation[],
  });
}

function parseWindow(value: unknown): ApplyActualsWindow | null {
  if (!isRecord(value)) return null;
  const periodIds = stringList(value.period_ids);
  const appliedTo = stringList(value.period_ids_applied_to);
  if (periodIds === null || appliedTo === null || !Array.isArray(value.periods)) return null;
  const periods = value.periods.map((entry): ApplyActualsPeriod | null => {
    if (!isRecord(entry)) return null;
    const periodId = requiredText(entry.period_id);
    // A period the window shows without both bounds is not a period the engine can apply, so
    // a null here is a contract drift to report, not a blank cell to render.
    const start = requiredText(entry.start_date);
    const end = requiredText(entry.end_date);
    if (periodId === null || start === null || end === null) return null;
    return Object.freeze({
      period_id: periodId,
      name: text(entry.name) ?? periodId,
      start_date: start,
      end_date: end,
      status: text(entry.status) ?? "",
    });
  });
  if (periods.some((period) => period === null)) return null;
  return Object.freeze({
    period_ids: periodIds,
    period_ids_applied_to: appliedTo,
    periods: Object.freeze(periods as ApplyActualsPeriod[]),
  });
}

function parseTotals(value: unknown): ApplyActualsTotals | null {
  if (!isRecord(value)) return null;
  const inWindow = integer(value.activities_in_window);
  const changed = integer(value.activities_changed);
  const started = integer(value.activities_started);
  const finished = integer(value.activities_finished);
  const units = numericText(value.applied_actual_units);
  const cost = numericText(value.applied_actual_cost);
  if (
    inWindow === null
    || changed === null
    || started === null
    || finished === null
    || units === null
    || cost === null
  ) {
    return null;
  }
  return Object.freeze({
    activities_in_window: inWindow,
    activities_changed: changed,
    activities_started: started,
    activities_finished: finished,
    applied_actual_units: units,
    applied_actual_cost: cost,
  });
}

function parseRecalculateMode(value: unknown): ApplyActualsRecalculateMode | null {
  return value === "by_duration_type" || value === "always" ? value : null;
}

function parseDataDateMode(value: unknown): ApplyActualsDataDateMode | null {
  return value === "per_project" || value === "shared" ? value : null;
}

function parseRunSummary(value: unknown): ApplyActualsRunSummary | null {
  if (!isRecord(value)) return null;
  const runId = requiredText(value.run_id);
  const actor = text(value.actor_user_id);
  const requestedAt = requiredText(value.requested_at);
  // A banked run always names the date it moved the project to; `previous_data_date` is the
  // one that may legitimately be null (a project that never had a data date).
  const newDate = requiredText(value.new_data_date);
  const previous = optionalDate(value.previous_data_date);
  const mode = parseRecalculateMode(value.recalculate_mode);
  const dataDateMode = parseDataDateMode(value.data_date_mode);
  const revision = integer(value.settings_revision);
  const digest = requiredText(value.content_sha256);
  const changed = integer(value.activities_changed);
  const units = numericText(value.applied_actual_units);
  const cost = numericText(value.applied_actual_cost);
  if (
    runId === null
    || actor === null
    || requestedAt === null
    || newDate === null
    || previous === undefined
    || mode === null
    || dataDateMode === null
    || revision === null
    || digest === null
    || changed === null
    || units === null
    || cost === null
  ) {
    return null;
  }
  return Object.freeze({
    run_id: runId,
    actor_user_id: actor,
    requested_at: requestedAt,
    previous_data_date: previous,
    new_data_date: newDate,
    recalculate_mode: mode,
    data_date_mode: dataDateMode,
    settings_revision: revision,
    content_sha256: digest,
    activities_changed: changed,
    applied_actual_units: units,
    applied_actual_cost: cost,
  });
}

function parsePlan(value: unknown): ApplyActualsPlan | null {
  if (!isRecord(value) || value.contract_version !== APPLY_ACTUALS_API_VERSION) return null;
  if (value.kind !== "p6_apply_actuals_plan") return null;
  const mode = parseRecalculateMode(value.recalculate_mode);
  const dataDateMode = parseDataDateMode(value.data_date_mode);
  const newDataDate = requiredText(value.new_data_date);
  const project = isRecord(value.project)
    ? (() => {
      const projectId = requiredText(value.project.project_id);
      const revision = optionalDate(value.project.current_data_date);
      const plannedStart = optionalDate(value.project.planned_start);
      if (projectId === null || revision === undefined || plannedStart === undefined) return null;
      return Object.freeze({
        project_id: projectId,
        project_name: text(value.project.project_name) ?? projectId,
        current_data_date: revision,
        planned_start: plannedStart,
      }) satisfies ApplyActualsProjectStamp;
    })()
    : null;
  const scope = parseScope(value.scope);
  const window = parseWindow(value.window);
  const totals = parseTotals(value.totals);
  const help = helpMap(value.help);
  const candidates = stringList(value.period_candidates);
  const limitations = stringList(value.limitations);
  if (
    mode === null
    || dataDateMode === null
    || newDataDate === null
    || project === null
    || scope === null
    || window === null
    || totals === null
    || help === null
    || candidates === null
    || limitations === null
    || !Array.isArray(value.activities)
  ) {
    return null;
  }
  const activities = value.activities.map(parseActivity);
  if (activities.some((activity) => activity === null)) return null;
  return Object.freeze({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_plan",
    writes: value.writes === true,
    new_data_date: newDataDate,
    recalculate_mode: mode,
    data_date_mode: dataDateMode,
    project,
    scope,
    window,
    totals,
    activities: Object.freeze(activities as ApplyActualsActivity[]),
    period_candidates: candidates,
    limitations,
    help,
  });
}

function parseReceipt(value: unknown): ApplyActualsReceipt | null {
  if (!isRecord(value) || value.contract_version !== APPLY_ACTUALS_API_VERSION) return null;
  if (value.kind !== "p6_apply_actuals_run") return null;
  const runId = requiredText(value.run_id);
  const actor = requiredText(value.actor_user_id);
  const requestedAt = requiredText(value.requested_at);
  const previous = optionalDate(value.previous_data_date);
  const newDate = requiredText(value.new_data_date);
  const mode = parseRecalculateMode(value.recalculate_mode);
  const dataDateMode = parseDataDateMode(value.data_date_mode);
  const revision = integer(value.settings_revision);
  const digest = requiredText(value.content_sha256);
  const periods = stringList(value.applied_period_ids);
  const updated = stringList(value.updated_activity_ids);
  const scope = parseScope(value.scope);
  const totals = parseTotals(value.totals);
  const help = helpMap(value.help);
  if (
    runId === null
    || actor === null
    || requestedAt === null
    || previous === undefined
    || newDate === null
    || mode === null
    || dataDateMode === null
    || revision === null
    || digest === null
    || periods === null
    || updated === null
    || scope === null
    || totals === null
    || help === null
  ) {
    return null;
  }
  const plan = value.plan === undefined || value.plan === null ? null : parsePlan(value.plan);
  if (value.plan !== undefined && value.plan !== null && plan === null) return null;
  const applied = isRecord(value.applied)
    ? (() => {
      const movedTo = optionalDate(value.applied.data_date_moved_to);
      const next = integer(value.applied.settings_revision);
      const count = integer(value.applied.activities_updated);
      if (movedTo === undefined || movedTo === null || next === null || count === null) return null;
      return Object.freeze({
        data_date_moved_to: movedTo,
        settings_revision: next,
        activities_updated: count,
      }) satisfies ApplyActualsApplied;
    })()
    : null;
  if (value.applied !== undefined && value.applied !== null && applied === null) return null;
  return Object.freeze({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_run",
    run_id: runId,
    actor_user_id: actor,
    requested_at: requestedAt,
    previous_data_date: previous,
    new_data_date: newDate,
    recalculate_mode: mode,
    data_date_mode: dataDateMode,
    settings_revision: revision,
    content_sha256: digest,
    applied_period_ids: periods,
    updated_activity_ids: updated,
    scope,
    totals,
    applied,
    plan,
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
  return parsed === null ? fail<T>("INVALID_APPLY_ACTUALS_RESPONSE") : { ok: true, data: parsed };
}

function parseRow(value: unknown): ApplyActualsRow | null {
  if (!isRecord(value) || value.contract_version !== APPLY_ACTUALS_API_VERSION) return null;
  if (value.kind !== "p6_apply_actuals_row") return null;
  const projectId = requiredText(value.project_id);
  const current = optionalDate(value.current_data_date);
  const plannedStart = optionalDate(value.planned_start);
  const revision = integer(value.settings_revision);
  const periodCount = integer(value.period_count);
  const candidates = stringList(value.period_candidates);
  const scope = parseScope(value.scope);
  const help = helpMap(value.help);
  const nameSource = text(value.project_name_source);
  if (
    projectId === null
    || current === undefined
    || plannedStart === undefined
    || revision === null
    || periodCount === null
    || candidates === null
    || scope === null
    || help === null
    || nameSource === null
    || !Array.isArray(value.recalculate_modes)
    || !Array.isArray(value.data_date_modes)
  ) {
    return null;
  }
  const modes = value.recalculate_modes.map(
    (entry): ApplyActualsModeChoice | null => {
      if (!isRecord(entry)) return null;
      const mode = parseRecalculateMode(entry.value);
      const label = requiredText(entry.label_en);
      return mode === null || label === null ? null : Object.freeze({ value: mode, label_en: label });
    },
  );
  const dateModes = value.data_date_modes.map(
    (entry): ApplyActualsDataDateModeChoice | null => {
      if (!isRecord(entry)) return null;
      const choice = parseDataDateMode(entry.value);
      const label = requiredText(entry.label_en);
      return choice === null || label === null ? null : Object.freeze({ value: choice, label_en: label });
    },
  );
  if (modes.some((mode) => mode === null) || dateModes.some((mode) => mode === null)) return null;
  const lastRun =
    value.last_run === null || value.last_run === undefined
      ? null
      : parseRunSummary(value.last_run);
  if (value.last_run !== null && value.last_run !== undefined && lastRun === null) return null;
  return Object.freeze({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_row",
    project_id: projectId,
    project_name: text(value.project_name) ?? projectId,
    project_name_source: nameSource,
    current_data_date: current,
    planned_start: plannedStart,
    schedule_mode: text(value.schedule_mode) ?? "",
    settings_present: value.settings_present === true,
    settings_revision: revision,
    period_count: periodCount,
    period_candidates: candidates,
    recalculate_modes: Object.freeze(modes as ApplyActualsModeChoice[]),
    data_date_modes: Object.freeze(dateModes as ApplyActualsDataDateModeChoice[]),
    last_run: lastRun,
    scope,
    help,
  });
}

function parseCatalogue(value: unknown): ApplyActualsCatalogue | null {
  if (!isRecord(value) || value.contract_version !== APPLY_ACTUALS_API_VERSION) return null;
  if (value.kind !== "p6_apply_actuals_catalogue") return null;
  const modes = stringList(value.recalculate_modes);
  const dateModes = stringList(value.data_date_modes);
  const bases = stringList(value.progress_bases);
  const limitations = stringList(value.limitations);
  const immutability = requiredText(value.immutability);
  const help = helpMap(value.help);
  const branches = isRecord(value.duration_type_branches) ? value.duration_type_branches : null;
  const unitsDriven = branches ? stringList(branches.units_driven) : null;
  const durationDriven = branches ? stringList(branches.duration_driven) : null;
  const always = branches ? requiredText(branches.always_recalculate) : null;
  if (
    modes === null
    || dateModes === null
    || bases === null
    || limitations === null
    || immutability === null
    || help === null
    || unitsDriven === null
    || durationDriven === null
    || always === null
  ) {
    return null;
  }
  return Object.freeze({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_catalogue",
    recalculate_modes: modes,
    data_date_modes: dateModes,
    progress_bases: bases,
    limitations,
    duration_type_branches: Object.freeze({
      units_driven: unitsDriven,
      duration_driven: durationDriven,
      always_recalculate: always,
    }),
    immutability,
    help,
  });
}

function parseRunList(value: unknown): ApplyActualsRunList | null {
  if (!isRecord(value) || value.contract_version !== APPLY_ACTUALS_API_VERSION) return null;
  if (value.kind !== "p6_apply_actuals_run_list") return null;
  const count = integer(value.count);
  const scope = parseScope(value.scope);
  if (count === null || scope === null || !Array.isArray(value.runs)) return null;
  const runs = value.runs.map(parseRunSummary);
  if (runs.some((run) => run === null)) return null;
  return Object.freeze({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_run_list",
    count,
    scope,
    runs: Object.freeze(runs as ApplyActualsRunSummary[]),
  });
}

/** Clamp to the router's own bound: `_limit` answers 400 outside 1…200, so never send that. */
export function applyActualsListLimit(limit: number | undefined): number {
  if (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1) {
    return APPLY_ACTUALS_LIST_LIMIT_DEFAULT;
  }
  return Math.min(limit, APPLY_ACTUALS_LIST_LIMIT_MAX);
}

export function applyActualsRequestBody(
  row: Pick<ApplyActualsRow, "settings_revision">,
  newDate: string,
  mode: ApplyActualsRecalculateMode,
  dataDateMode: ApplyActualsDataDateMode,
): ApplyActualsRequest {
  return Object.freeze({
    new_data_date: newDate,
    recalculate_mode: mode,
    data_date_mode: dataDateMode,
    expected_settings_revision: row.settings_revision,
  });
}

export async function loadApplyActualsRow(
  transport: ApiTransport,
  context: ProjectContext,
  projectName?: string,
): Promise<ApiResult<ApplyActualsRow>> {
  const query = projectName ? `?project_name=${encodeURIComponent(projectName)}` : "";
  return load(await transport.get<unknown>(`${applyActualsPath(context)}${query}`, context), parseRow);
}

export async function loadApplyActualsCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ApplyActualsCatalogue>> {
  return load(
    await transport.get<unknown>(applyActualsPath(context, "catalogue"), context),
    parseCatalogue,
  );
}

export async function planApplyActuals(
  transport: ApiTransport,
  context: ProjectContext,
  body: ApplyActualsRequest,
): Promise<ApiResult<ApplyActualsPlan>> {
  return load(
    await transport.post<ApplyActualsRequest, unknown>(
      applyActualsPath(context, "plan"),
      body,
      context,
    ),
    parsePlan,
  );
}

export async function runApplyActuals(
  transport: ApiTransport,
  context: ProjectContext,
  body: ApplyActualsRequest,
): Promise<ApiResult<ApplyActualsReceipt>> {
  return load(
    await transport.post<ApplyActualsRequest, unknown>(
      applyActualsPath(context, "run"),
      body,
      context,
    ),
    parseReceipt,
  );
}

export async function listApplyActualsRuns(
  transport: ApiTransport,
  context: ProjectContext,
  limit?: number,
): Promise<ApiResult<ApplyActualsRunList>> {
  const clamped = applyActualsListLimit(limit);
  return load(
    await transport.get<unknown>(`${applyActualsPath(context, "runs")}?limit=${clamped}`, context),
    parseRunList,
  );
}

export async function openApplyActualsRun(
  transport: ApiTransport,
  context: ProjectContext,
  runId: string,
): Promise<ApiResult<ApplyActualsReceipt>> {
  if (!runId) return fail<ApplyActualsReceipt>("APPLY_ACTUALS_RUN_ID_REQUIRED", { run_id: runId });
  return load(
    await transport.get<unknown>(
      applyActualsPath(context, `runs/${encodeURIComponent(runId)}`),
      context,
    ),
    parseReceipt,
  );
}
