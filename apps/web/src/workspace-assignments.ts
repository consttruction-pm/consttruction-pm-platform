import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  assignmentCurve,
  bucketEntryIsReadable,
  bucketIsEditable,
  bucketRefusal,
  buildFutureBucketPayload,
  DEFAULT_BUCKET_INTERVAL,
  FUTURE_BUCKET_TIMESCALES,
  linkedBucketPair,
  type FutureBucketDraft,
  type FutureBucketTimescale,
} from "./future-buckets.js";
import { buildResourceChoices, loadResourceDictionary, type ResourceDictionaryEntry } from "./resource-dictionary.js";
import { loadCalendarCatalogue, type WorkspaceCalendarRecord } from "./workspace-calendars.js";
import { formatCostValue, formatDisplayDate, formatDisplayDayTick, formatStoredRate } from "./workspace-formats.js";
import {
  DEFAULT_PRESENTATION,
  TIME_UNITS,
  type DisplayFormats,
  type TimeUnit,
  type WorkspacePresentation,
} from "./workspace-presentation.js";
import type { WorkspaceCalendarMode } from "./workspace-model.js";
import { industrySayArgs } from "./workspace-terminology.js";

export const ASSIGNMENT_READ_API_VERSION = "p6-resource-read-api.v1";
export const ASSIGNMENT_WRITE_API_VERSION = "p6-resource-write-api.v1";

export type AssignmentRecord = {
  assignmentId: string;
  activityId: string;
  resourceId: string;
  roleId: string | null;
  units: string | null;
  actualUnits: string | null;
  remainingUnits: string | null;
  plannedCost: string | null;
  actualCost: string | null;
  remainingCost: string | null;
  unit: string | null;
  currency: string | null;
  calendarId: string | null;
  calendarVersion: string | null;
  note: string | null;
  isDriving: boolean | null;
  unitsPerTime: string | null;
  unitsPerTimePeriod: string | null;
  hoursPerUnitsTimePeriod: string | null;
};

export type AssignmentPeriod = {
  assignmentId: string;
  activityId: string;
  resourceId: string;
  periodStart: string;
  units: string;
  cost: string;
  // RES-007: the second series the 'Edit Future Periods' box names (PDF p. 492), and the
  // provenance that decides whether the cell is still the user's to change.
  remainingUnits: string | null;
  remainingCost: string | null;
  origin: string | null;
};

export type AssignmentPeriodInput = {
  assignmentId: string;
  activityId: string;
  resourceId: string;
  periodStart: string;
  units: string;
  cost: string;
};

export type AssignmentActivityOption = {
  id: string;
  code: string;
  name: string;
};

export type AssignmentInput = {
  assignmentId: string;
  activityId: string;
  resourceId: string;
  roleId: string | null;
  units: string | null;
  unit: string | null;
  plannedCost: string | null;
  currency: string | null;
  calendarId: string | null;
  calendarVersion: string | null;
  note: string | null;
  /**
   * Assignment Units/Time (Help p.694): the rate, the time basis it is quoted
   * in and the hours that basis carries. The service stores them as one fact, so
   * the client rejects a half-entered triple instead of guessing the rest. An
   * editor that never offered rates leaves all three absent.
   */
  unitsPerTime?: string | null;
  unitsPerTimePeriod?: string | null;
  hoursPerUnitsTimePeriod?: string | null;
};

export type AssignmentColumnKey =
  | "assignment"
  | "activity"
  | "resource"
  | "role"
  | "units"
  | "actualUnits"
  | "remainingUnits"
  | "unit"
  | "unitsPerTime"
  | "plannedCost"
  | "actualCost"
  | "remainingCost"
  | "currency"
  | "calendar"
  | "driving"
  | "note";

/** Columns that carry a monetary amount, so the Currency tab governs their form. */
const ASSIGNMENT_COST_KEYS = new Set<AssignmentColumnKey>([
  "plannedCost",
  "actualCost",
  "remainingCost",
]);

export type AssignmentGroupBy = "none" | "resource" | "activity" | "role";

export type AssignmentSort = { column: AssignmentColumnKey; dir: "asc" | "desc" } | null;

export type AssignmentFilters = {
  query: string;
  resourceId: string;
  activityId: string;
};

export type AssignmentViewPrefs = {
  groupBy: AssignmentGroupBy;
  sort: AssignmentSort;
  columns: AssignmentColumnKey[];
};

export type AssignmentGroupTotals = {
  units: string | null;
  plannedCost: string | null;
  actualCost: string | null;
};

export type AssignmentGroup = {
  key: string;
  label: string;
  rows: AssignmentRecord[];
  totals: AssignmentGroupTotals;
};

export type AssignmentProfilePoint = {
  periodStart: string;
  units: string;
  cost: string;
};

export type AssignmentProfile = {
  points: AssignmentProfilePoint[];
  totalUnits: string | null;
  totalCost: string | null;
  maxUnits: string | null;
};

export type AssignmentPageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  activities: readonly AssignmentActivityOption[];
  canWrite: boolean;
  /** User preferences that decide the Units/Time display form (Help p.108). */
  presentation?: WorkspacePresentation;
  /** Calendar the period dates are read in, from the same state the grid uses. */
  calendarMode?: WorkspaceCalendarMode;
};

export const ASSIGNMENT_STORAGE_KEY = "cubi.assignments.view.v1";

/** The five time bases an assignment rate may be quoted in (Help p.108, p.694). */
const RATE_BASIS_LABELS: Record<TimeUnit, [string, string]> = {
  hour: ["Hour", "ساعت"],
  day: ["Day", "روز"],
  week: ["Week", "هفته"],
  month: ["Month", "ماه"],
  year: ["Year", "سال"],
};

type ColumnDefinition = {
  key: AssignmentColumnKey;
  en: string;
  fa: string;
  numeric: boolean;
};

export const ASSIGNMENT_COLUMNS: readonly ColumnDefinition[] = [
  { key: "assignment", en: "Assignment ID", fa: "شناسه تخصیص", numeric: false },
  { key: "activity", en: "Activity", fa: "فعالیت", numeric: false },
  { key: "resource", en: "Resource", fa: "منبع", numeric: false },
  { key: "role", en: "Role", fa: "نقش", numeric: false },
  { key: "units", en: "Budgeted Units", fa: "واحد بودجه", numeric: true },
  { key: "actualUnits", en: "Actual Units", fa: "واحد واقعی", numeric: true },
  { key: "remainingUnits", en: "Remaining Units", fa: "واحد باقی‌مانده", numeric: true },
  { key: "unit", en: "Unit", fa: "واحد", numeric: false },
  { key: "unitsPerTime", en: "Units / Time", fa: "واحد / زمان", numeric: true },
  { key: "plannedCost", en: "Planned Cost", fa: "هزینه برنامه‌ای", numeric: true },
  { key: "actualCost", en: "Actual Cost", fa: "هزینه واقعی", numeric: true },
  { key: "remainingCost", en: "Remaining Cost", fa: "هزینه باقی‌مانده", numeric: true },
  { key: "currency", en: "Currency", fa: "ارز", numeric: false },
  { key: "calendar", en: "Calendar", fa: "تقویم", numeric: false },
  { key: "driving", en: "Driving", fa: "تعیین‌کننده", numeric: false },
  { key: "note", en: "Note", fa: "یادداشت", numeric: false },
];

const NUMERIC_COLUMNS = new Set<AssignmentColumnKey>(
  ASSIGNMENT_COLUMNS.filter((column) => column.numeric).map((column) => column.key),
);

const DEFAULT_COLUMNS: AssignmentColumnKey[] = [
  "assignment", "activity", "resource", "role", "units", "unit", "plannedCost", "currency",
];

const GROUP_BY_VALUES: readonly AssignmentGroupBy[] = ["none", "resource", "activity", "role"];

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
  };
}

function assignmentPath(context: ProjectContext, assignmentId?: string): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/resource-assignments`;
  return assignmentId ? `${base}/${encodeURIComponent(assignmentId)}` : base;
}

function periodPath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/resource-assignment-periods`;
}

function optionalText(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error("INVALID_ASSIGNMENT_RECORD");
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function decimalText(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string" && typeof value !== "number") {
    throw new Error("INVALID_ASSIGNMENT_RECORD");
  }
  const trimmed = String(value).trim();
  if (!trimmed) return null;
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) throw new Error("INVALID_ASSIGNMENT_RECORD");
  return trimmed;
}

export function parseAssignment(value: unknown): AssignmentRecord {
  if (!isRecord(value)) throw new Error("INVALID_ASSIGNMENT_RECORD");
  if (value.contract_version !== ASSIGNMENT_READ_API_VERSION && value.contract_version !== ASSIGNMENT_WRITE_API_VERSION) {
    throw new Error("INVALID_ASSIGNMENT_RESPONSE");
  }
  if (value.kind !== "resource_assignment") {
    throw new Error("INVALID_ASSIGNMENT_RESPONSE");
  }
  const payload = value.assignment;
  if (!isRecord(payload)) throw new Error("INVALID_ASSIGNMENT_RESPONSE");
  const { assignment_id, activity_id, resource_id, is_driving } = payload;
  if (
    typeof assignment_id !== "string" || !assignment_id.trim() ||
    typeof activity_id !== "string" || !activity_id.trim() ||
    typeof resource_id !== "string" || !resource_id.trim()
  ) {
    throw new Error("INVALID_ASSIGNMENT_RECORD");
  }
  if (is_driving !== undefined && is_driving !== null && typeof is_driving !== "boolean") {
    throw new Error("INVALID_ASSIGNMENT_RECORD");
  }
  return {
    assignmentId: assignment_id,
    activityId: activity_id,
    resourceId: resource_id,
    roleId: optionalText(payload.role_id),
    units: decimalText(payload.units),
    actualUnits: decimalText(payload.actual_units),
    remainingUnits: decimalText(payload.remaining_units),
    plannedCost: decimalText(payload.planned_cost),
    actualCost: decimalText(payload.actual_cost),
    remainingCost: decimalText(payload.remaining_cost),
    unit: optionalText(payload.unit),
    currency: optionalText(payload.currency),
    calendarId: optionalText(payload.calendar_id),
    calendarVersion: optionalText(payload.calendar_version),
    note: optionalText(payload.note),
    isDriving: typeof is_driving === "boolean" ? is_driving : null,
    unitsPerTime: decimalText(payload.units_per_time),
    unitsPerTimePeriod: optionalText(payload.units_per_time_period),
    hoursPerUnitsTimePeriod: decimalText(payload.hours_per_units_time_period),
  };
}

export async function loadAssignments(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly AssignmentRecord[]>> {
  const result = await transport.get<unknown>(assignmentPath(context), context);
  if (!result.ok) return result;
  const payload = result.data;
  if (!isRecord(payload) || payload.contract_version !== ASSIGNMENT_READ_API_VERSION || !Array.isArray(payload.assignments)) {
    return localError("INVALID_ASSIGNMENT_LIST");
  }
  try {
    return { ok: true, data: payload.assignments.map((item) => parseAssignment(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ASSIGNMENT_LIST");
  }
}

/**
 * One stored bucket, read out of the row the contract puts under ``period``.
 *
 * Kept apart from the envelope check so the list read, a single fetch and a write answer all
 * validate the same fields, including the second series (PDF p. 492) that a plain row omits.
 */
function periodFields(payload: Record<string, unknown>): AssignmentPeriod {
  const { assignment_id, activity_id, resource_id, period_start } = payload;
  if (
    typeof assignment_id !== "string" || !assignment_id.trim() ||
    typeof activity_id !== "string" || !activity_id.trim() ||
    typeof resource_id !== "string" || !resource_id.trim() ||
    typeof period_start !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(period_start)
  ) {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_RECORD");
  }
  let units: string | null;
  let cost: string | null;
  try {
    units = decimalText(payload.units);
    cost = decimalText(payload.cost);
  } catch {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_RECORD");
  }
  if (units === null || cost === null) throw new Error("INVALID_ASSIGNMENT_PERIOD_RECORD");
  let remainingUnits: string | null;
  let remainingCost: string | null;
  try {
    // Absent is not zero: a bucket typed without the Remaining cell has no second series,
    // and the grid has to be able to tell that from a stored zero (PDF p. 247).
    remainingUnits = decimalText(payload.remaining_units);
    remainingCost = decimalText(payload.remaining_cost);
  } catch {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_RECORD");
  }
  return {
    assignmentId: assignment_id,
    activityId: activity_id,
    resourceId: resource_id,
    periodStart: period_start,
    units,
    cost,
    remainingUnits,
    remainingCost,
    origin: optionalText(payload.origin),
  };
}

export function parseAssignmentPeriod(value: unknown): AssignmentPeriod {
  if (!isRecord(value)) throw new Error("INVALID_ASSIGNMENT_PERIOD_RECORD");
  if (value.contract_version !== ASSIGNMENT_READ_API_VERSION && value.contract_version !== ASSIGNMENT_WRITE_API_VERSION) {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_RESPONSE");
  }
  if (value.kind !== "resource_assignment_period") {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_RESPONSE");
  }
  const payload = value.period;
  if (!isRecord(payload)) throw new Error("INVALID_ASSIGNMENT_PERIOD_RESPONSE");
  return periodFields(payload);
}

export async function loadAssignmentPeriods(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly AssignmentPeriod[]>> {
  const result = await transport.get<unknown>(periodPath(context), context);
  if (!result.ok) return result;
  const payload = result.data;
  if (!isRecord(payload) || payload.contract_version !== ASSIGNMENT_READ_API_VERSION || !Array.isArray(payload.periods)) {
    return localError("INVALID_ASSIGNMENT_PERIOD_LIST");
  }
  try {
    return { ok: true, data: payload.periods.map((item) => parseAssignmentPeriod(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ASSIGNMENT_PERIOD_LIST");
  }
}

/** Shape of a decimal the service accepts; the value still has to be positive. */
const DECIMAL_SHAPE = /^\d+(\.\d+)?$/;

/** A rate and its conversion base are counts of hours, so zero and negatives fail. */
function positiveDecimal(raw: string): boolean {
  return DECIMAL_SHAPE.test(raw) && Number(raw) > 0;
}

function normalizedDecimal(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) throw new Error("INVALID_ASSIGNMENT_NUMBER");
  return trimmed;
}

export function buildAssignmentPayload(input: AssignmentInput): Record<string, unknown> {
  if (!input.assignmentId.trim() || !input.activityId.trim() || !input.resourceId.trim()) {
    throw new Error("ASSIGNMENT_FIELDS_REQUIRED");
  }
  const calendarId = input.calendarId?.trim() ? input.calendarId.trim() : null;
  const calendarVersion = input.calendarVersion?.trim() ? input.calendarVersion.trim() : null;
  if ((calendarId === null) !== (calendarVersion === null)) {
    throw new Error("INCOMPLETE_CALENDAR_REFERENCE");
  }
  // The service stores Units/Time as one indivisible fact: rate, basis and the
  // hours that basis carries. The same rules run here so the form reports the
  // defect instead of posting a payload the backend is certain to reject.
  const rate = input.unitsPerTime?.trim() ?? "";
  const ratePeriod = input.unitsPerTimePeriod?.trim().toLowerCase() ?? "";
  const rateHours = input.hoursPerUnitsTimePeriod?.trim() ?? "";
  if (rate || ratePeriod || rateHours) {
    if (!rate || !ratePeriod || !rateHours) throw new Error("INCOMPLETE_ASSIGNMENT_UNITS_PER_TIME");
    if (!positiveDecimal(rate)) throw new Error("INVALID_ASSIGNMENT_UNITS_PER_TIME");
    if (!(TIME_UNITS as readonly string[]).includes(ratePeriod)) {
      throw new Error("INVALID_ASSIGNMENT_UNITS_PER_TIME_PERIOD");
    }
    if (!positiveDecimal(rateHours)) throw new Error("INVALID_ASSIGNMENT_UNITS_PER_TIME_CONVERSION");
  }
  return {
    contract_version: ASSIGNMENT_WRITE_API_VERSION,
    assignment_id: input.assignmentId.trim(),
    activity_id: input.activityId.trim(),
    resource_id: input.resourceId.trim(),
    role_id: input.roleId?.trim() ? input.roleId.trim() : null,
    units: normalizedDecimal(input.units ?? ""),
    unit: input.unit?.trim() ? input.unit.trim() : null,
    planned_cost: normalizedDecimal(input.plannedCost ?? ""),
    currency: input.currency?.trim() ? input.currency.trim() : null,
    calendar_id: calendarId,
    calendar_version: calendarVersion,
    note: input.note?.trim() ? input.note.trim() : null,
    units_per_time: rate ? normalizedDecimal(rate) : null,
    units_per_time_period: rate ? ratePeriod : null,
    hours_per_units_time_period: rate ? normalizedDecimal(rateHours) : null,
  };
}

export async function saveAssignment(
  transport: ApiTransport,
  context: ProjectContext,
  input: AssignmentInput,
): Promise<ApiResult<AssignmentRecord>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildAssignmentPayload(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "ASSIGNMENT_FIELDS_REQUIRED");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    assignmentPath(context),
    payload,
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseAssignment(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ASSIGNMENT_RESPONSE");
  }
}

export function buildAssignmentPeriodPayload(input: AssignmentPeriodInput): Record<string, unknown> {
  if (!input.assignmentId.trim() || !input.activityId.trim() || !input.resourceId.trim()) {
    throw new Error("ASSIGNMENT_PERIOD_FIELDS_REQUIRED");
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(input.periodStart.trim())) {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_START");
  }
  const units = normalizedDecimal(input.units);
  const cost = normalizedDecimal(input.cost);
  if (units === null || cost === null) throw new Error("ASSIGNMENT_PERIOD_VALUES_REQUIRED");
  return {
    assignment_id: input.assignmentId.trim(),
    activity_id: input.activityId.trim(),
    resource_id: input.resourceId.trim(),
    period_start: input.periodStart.trim(),
    units,
    cost,
  };
}

export async function saveAssignmentPeriod(
  transport: ApiTransport,
  context: ProjectContext,
  input: AssignmentPeriodInput,
): Promise<ApiResult<AssignmentPeriod>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildAssignmentPeriodPayload(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "ASSIGNMENT_PERIOD_FIELDS_REQUIRED");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    periodPath(context),
    payload,
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseAssignmentPeriod(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ASSIGNMENT_PERIOD_RESPONSE");
  }
}

/**
 * The three verbs the 'Edit Future Periods' box grants over one bucket (PDF p. 492),
 * plus the even spread of an entered total (PDF p. 247).
 *
 * The cell goes out exactly as the user typed it — "1d" stays "1d" — because the
 * conversion into the assignment's own Unit/Time is the server's, off the same factors the
 * preview in ``future-buckets.ts`` uses. Sending a pre-converted number would let the
 * browser's idea of an hours-per-day win over the stored one.
 */
function futureBucketCellPath(
  context: ProjectContext,
  assignmentId: string,
  periodStart: string,
): string {
  return `${periodPath(context)}/${encodeURIComponent(assignmentId.trim())}/${encodeURIComponent(periodStart.trim())}`;
}

function periodResult(result: ApiResult<unknown>): ApiResult<AssignmentPeriod> {
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseAssignmentPeriod(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ASSIGNMENT_PERIOD_RESPONSE");
  }
}

export async function planFutureBucket(
  transport: ApiTransport,
  context: ProjectContext,
  draft: FutureBucketDraft,
): Promise<ApiResult<AssignmentPeriod>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildFutureBucketPayload(draft);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "FUTURE_BUCKET_FIELDS_REQUIRED");
  }
  return periodResult(
    await transport.post<Record<string, unknown>, unknown>(
      `${periodPath(context)}/plan`,
      payload,
      context,
      crypto.randomUUID(),
    ),
  );
}

/** Re-type a stored bucket: PUT on the cell itself, which is what PDF p. 248 edits. */
export async function editFutureBucket(
  transport: ApiTransport,
  context: ProjectContext,
  draft: FutureBucketDraft,
): Promise<ApiResult<AssignmentPeriod>> {
  if (!transport.put) return localError("TRANSPORT_VERB_UNAVAILABLE");
  let payload: Record<string, unknown>;
  try {
    payload = buildFutureBucketPayload(draft);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "FUTURE_BUCKET_FIELDS_REQUIRED");
  }
  delete payload.assignment_id;
  delete payload.period_start;
  return periodResult(
    await transport.put<Record<string, unknown>, unknown>(
      futureBucketCellPath(context, draft.assignmentId, draft.periodStart),
      payload,
      context,
    ),
  );
}

export type FutureBucketDeletion = { assignmentId: string; periodStart: string; deleted: boolean };

export async function deleteFutureBucket(
  transport: ApiTransport,
  context: ProjectContext,
  input: { assignmentId: string; periodStart: string },
): Promise<ApiResult<FutureBucketDeletion>> {
  if (!transport.delete) return localError("TRANSPORT_VERB_UNAVAILABLE");
  if (!input.assignmentId.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(input.periodStart.trim())) {
    return localError("INVALID_ASSIGNMENT_PERIOD_START");
  }
  const result = await transport.delete<Record<string, unknown>, unknown>(
    futureBucketCellPath(context, input.assignmentId, input.periodStart),
    {},
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (!isRecord(payload) || payload.kind !== "resource_assignment_period_delete") {
    return localError("INVALID_ASSIGNMENT_PERIOD_RESPONSE");
  }
  return {
    ok: true,
    data: {
      assignmentId: String(payload.assignment_id ?? ""),
      periodStart: String(payload.period_start ?? ""),
      deleted: payload.deleted === true,
    },
  };
}


type DecimalParts = { negative: boolean; whole: string; fraction: string };

function decimalParts(value: string): DecimalParts {
  const negative = value.startsWith("-");
  const body = negative ? value.slice(1) : value;
  const [whole = "0", fraction = ""] = body.split(".");
  return {
    negative: negative && (whole !== "0" || /[1-9]/.test(fraction)),
    whole,
    fraction,
  };
}

function scaledDecimal(value: string, scale: number): bigint {
  const parts = decimalParts(value);
  const magnitude = BigInt(`${parts.whole}${parts.fraction.padEnd(scale, "0")}`);
  return parts.negative ? -magnitude : magnitude;
}

function formatScaledDecimal(total: bigint, scale: number): string {
  const negative = total < 0n;
  const digits = (negative ? -total : total).toString().padStart(scale + 1, "0");
  const whole = digits.slice(0, digits.length - scale) || "0";
  const fraction = scale > 0 ? digits.slice(digits.length - scale).replace(/0+$/, "") : "";
  return `${negative ? "-" : ""}${whole}${fraction ? `.${fraction}` : ""}`;
}

/** Exact decimal sum over stored API strings; null when no value is present. */
export function addDecimalText(values: readonly (string | null | undefined)[]): string | null {
  const usable = values.filter((value): value is string => typeof value === "string" && value.trim() !== "");
  if (!usable.length) return null;
  const scale = Math.max(...usable.map((value) => decimalParts(value).fraction.length));
  let total = 0n;
  for (const value of usable) total += scaledDecimal(value, scale);
  return formatScaledDecimal(total, scale);
}

export function compareDecimalText(left: string | null, right: string | null): number {
  if (left === null && right === null) return 0;
  if (left === null) return 1;
  if (right === null) return -1;
  const scale = Math.max(decimalParts(left).fraction.length, decimalParts(right).fraction.length);
  const a = scaledDecimal(left, scale);
  const b = scaledDecimal(right, scale);
  return a === b ? 0 : a < b ? -1 : 1;
}

/**
 * Units/Time is one stored fact with three components: the rate, the time basis
 * it is quoted in, and the hours that basis carries for this record (Help v26
 * p.108, p.694). The basis vocabulary is the same one the Time Units tab offers.
 */
export const RESOURCE_RATE_BASES = TIME_UNITS;

export type ResourceRateBasis = TimeUnit;

export type AssignmentRate = {
  assignmentId: string;
  unitsPerTime: string;
  basis: ResourceRateBasis;
  hoursPerTimePeriod: string;
};

const RATE_DECIMAL = /^-?\d+(\.\d+)?$/;

/** Parse a stored rate; null when any component of the fact is absent. */
export function parseAssignmentRate(record: AssignmentRecord): AssignmentRate | null {
  const units = record.unitsPerTime?.trim() ?? "";
  const basis = record.unitsPerTimePeriod?.trim().toLowerCase() ?? "";
  const hours = record.hoursPerUnitsTimePeriod?.trim() ?? "";
  if (!units || !RATE_DECIMAL.test(units)) return null;
  if (!hours || !RATE_DECIMAL.test(hours) || compareDecimalText(hours, "0") <= 0) return null;
  if (!(RESOURCE_RATE_BASES as readonly string[]).includes(basis)) return null;
  return {
    assignmentId: record.assignmentId,
    unitsPerTime: units,
    basis: basis as ResourceRateBasis,
    hoursPerTimePeriod: hours,
  };
}

/**
 * Display form of a stored Units/Time rate under the Time Units preference.
 *
 * Only the form comes from the preference ("8h/d" or "100%"); the period and its
 * hours stay the record's own facts, so an assignment quoted in hours per day is
 * never restated into a rate the project calendar did not declare.
 */
export function formatAssignedRate(row: AssignmentRecord, formats: DisplayFormats): string | null {
  return formatStoredRate(row.unitsPerTime, row.unitsPerTimePeriod, row.hoursPerUnitsTimePeriod, formats);
}

export function cellValue(
  row: AssignmentRecord,
  key: AssignmentColumnKey,
  activityLabel: (id: string) => string,
  drivingLabels: { yes: string; no: string },
): string | null {
  switch (key) {
    case "assignment": return row.assignmentId;
    case "activity": return activityLabel(row.activityId);
    case "resource": return row.resourceId;
    case "role": return row.roleId;
    case "units": return row.units;
    case "actualUnits": return row.actualUnits;
    case "remainingUnits": return row.remainingUnits;
    case "unit": return row.unit;
    case "unitsPerTime": return row.unitsPerTime;
    case "plannedCost": return row.plannedCost;
    case "actualCost": return row.actualCost;
    case "remainingCost": return row.remainingCost;
    case "currency": return row.currency;
    case "calendar": return row.calendarId;
    case "driving": return row.isDriving === null ? null : row.isDriving ? drivingLabels.yes : drivingLabels.no;
    case "note": return row.note;
    default: return null;
  }
}

export function filterAssignments(
  rows: readonly AssignmentRecord[],
  filters: AssignmentFilters,
  activityLabel: (id: string) => string = (id) => id,
): AssignmentRecord[] {
  const query = filters.query.trim().toLowerCase();
  return rows.filter((row) => {
    if (filters.resourceId && row.resourceId !== filters.resourceId) return false;
    if (filters.activityId && row.activityId !== filters.activityId) return false;
    if (!query) return true;
    const haystack = [
      row.assignmentId,
      row.activityId,
      activityLabel(row.activityId),
      row.resourceId,
      row.roleId ?? "",
      row.note ?? "",
    ].join(" ").toLowerCase();
    return haystack.includes(query);
  });
}

export function sortAssignments(
  rows: readonly AssignmentRecord[],
  sort: AssignmentSort,
  activityLabel: (id: string) => string = (id) => id,
  drivingLabels: { yes: string; no: string } = { yes: "Yes", no: "No" },
): AssignmentRecord[] {
  if (!sort) return [...rows];
  const direction = sort.dir === "desc" ? -1 : 1;
  return rows
    .map((row, index) => ({ row, index }))
    .sort((a, b) => {
      if (NUMERIC_COLUMNS.has(sort.column)) {
        const compared = compareDecimalText(
          cellValue(a.row, sort.column, activityLabel, drivingLabels),
          cellValue(b.row, sort.column, activityLabel, drivingLabels),
        );
        if (compared !== 0) return compared * direction;
      } else {
        const left = cellValue(a.row, sort.column, activityLabel, drivingLabels) ?? "";
        const right = cellValue(b.row, sort.column, activityLabel, drivingLabels) ?? "";
        const compared = left.localeCompare(right, "en", { numeric: true, sensitivity: "base" });
        if (compared !== 0) return compared * direction;
      }
      return a.index - b.index;
    })
    .map((entry) => entry.row);
}

export function groupAssignments(
  rows: readonly AssignmentRecord[],
  groupBy: AssignmentGroupBy,
  activityLabel: (id: string) => string = (id) => id,
  unassignedLabel = "Unassigned",
): AssignmentGroup[] {
  if (groupBy === "none") return [];
  const groups = new Map<string, AssignmentGroup>();
  for (const row of rows) {
    const key = groupBy === "resource"
      ? row.resourceId
      : groupBy === "activity"
        ? row.activityId
        : row.roleId ?? "";
    const label = key
      ? groupBy === "activity" ? activityLabel(key) : key
      : unassignedLabel;
    let group = groups.get(key);
    if (!group) {
      group = { key, label, rows: [], totals: { units: null, plannedCost: null, actualCost: null } };
      groups.set(key, group);
    }
    group.rows.push(row);
  }
  return [...groups.values()]
    .map((group) => ({
      ...group,
      totals: {
        units: addDecimalText(group.rows.map((row) => row.units)),
        plannedCost: addDecimalText(group.rows.map((row) => row.plannedCost)),
        actualCost: addDecimalText(group.rows.map((row) => row.actualCost)),
      },
    }))
    .sort((a, b) => a.label.localeCompare(b.label, "en", { numeric: true, sensitivity: "base" }));
}

export function buildAssignmentProfile(
  periods: readonly AssignmentPeriod[],
  assignmentId: string,
): AssignmentProfile {
  const points = periods
    .filter((period) => period.assignmentId === assignmentId)
    .slice()
    .sort((a, b) => a.periodStart.localeCompare(b.periodStart))
    .map((period) => ({ periodStart: period.periodStart, units: period.units, cost: period.cost }));
  const unitValues = points.map((point) => point.units);
  return {
    points,
    totalUnits: addDecimalText(unitValues),
    totalCost: addDecimalText(points.map((point) => point.cost)),
    maxUnits: points.length
      ? unitValues.reduce((max, value) => (compareDecimalText(value, max) > 0 ? value : max), unitValues[0])
      : null,
  };
}

export function reviseAssignmentId(baseId: string, existingIds: Iterable<string>): string {
  const existing = new Set(existingIds);
  const match = /^(.*)-R(\d+)$/.exec(baseId);
  const stem = match ? match[1] : baseId;
  let revision = match ? Number(match[2]) + 1 : 2;
  let candidate = `${stem}-R${revision}`;
  while (existing.has(candidate)) {
    revision += 1;
    candidate = `${stem}-R${revision}`;
  }
  return candidate;
}

export function defaultAssignmentViewPrefs(): AssignmentViewPrefs {
  return { groupBy: "none", sort: null, columns: [...DEFAULT_COLUMNS] };
}

export function loadAssignmentViewPrefs(
  storage: Pick<Storage, "getItem"> | null,
  projectId: string,
): AssignmentViewPrefs {
  const defaults = defaultAssignmentViewPrefs();
  if (!storage) return defaults;
  try {
    const raw = storage.getItem(`${ASSIGNMENT_STORAGE_KEY}.${projectId}`);
    if (!raw) return defaults;
    const parsed: unknown = JSON.parse(raw);
    if (!isRecord(parsed)) return defaults;
    const groupBy = GROUP_BY_VALUES.includes(parsed.groupBy as AssignmentGroupBy)
      ? (parsed.groupBy as AssignmentGroupBy)
      : defaults.groupBy;
    let sort: AssignmentSort = null;
    if (isRecord(parsed.sort)) {
      const column = parsed.sort.column;
      const dir = parsed.sort.dir;
      if (
        typeof column === "string" &&
        ASSIGNMENT_COLUMNS.some((entry) => entry.key === column) &&
        (dir === "asc" || dir === "desc")
      ) {
        sort = { column: column as AssignmentColumnKey, dir };
      }
    }
    const columns: AssignmentColumnKey[] = [];
    if (Array.isArray(parsed.columns)) {
      for (const key of parsed.columns) {
        if (
          typeof key === "string" &&
          ASSIGNMENT_COLUMNS.some((entry) => entry.key === key) &&
          !columns.includes(key as AssignmentColumnKey)
        ) {
          columns.push(key as AssignmentColumnKey);
        }
      }
    }
    return {
      groupBy,
      sort,
      columns: columns.length ? columns : defaults.columns,
    };
  } catch {
    return defaults;
  }
}

export function saveAssignmentViewPrefs(
  storage: Pick<Storage, "setItem"> | null,
  projectId: string,
  prefs: AssignmentViewPrefs,
): void {
  if (!storage) return;
  try {
    storage.setItem(`${ASSIGNMENT_STORAGE_KEY}.${projectId}`, JSON.stringify(prefs));
  } catch {
    // A blocked storage quota must not break the window.
  }
}

type PageState = {
  status: "loading" | "loaded" | "error";
  errorCode: string | null;
  assignments: readonly AssignmentRecord[];
  periods: readonly AssignmentPeriod[];
  periodsStatus: "loading" | "loaded" | "error";
  periodsErrorCode: string | null;
  selectedId: string | null;
  tab: "general" | "spreadsheet" | "profile";
  mode: "browse" | "create";
  draft: AssignmentInput;
  busy: boolean;
  notice: { kind: "ok" | "error"; message: string } | null;
  groupBy: AssignmentGroupBy;
  collapsed: Set<string>;
  sort: AssignmentSort;
  filters: AssignmentFilters;
  columns: Set<AssignmentColumnKey>;
  periodDraft: {
    periodStart: string;
    units: string;
    cost: string;
    // RES-007: the Planned/Remaining pair the box names, the vocabulary the grid is
    // displayed in, the interval that decides which cells stay open, and the bucket under
    // edit (PDF pp. 247, 248, 492).
    remainingUnits: string;
    remainingCost: string;
    timescale: string;
    interval: string;
    linkPlannedAndAtCompletion: boolean;
    notStarted: boolean;
    editing: string | null;
  };
  periodBusy: boolean;
  periodNotice: { kind: "ok" | "error"; message: string } | null;
  // RES-007 D6: the Planned/Remaining mirror is a project fact, not a per-cell choice —
  // Help calls it "the project option … (Project Details, Calculations tab)" on the very
  // page that teaches future-period entry (engineering-v26 pages.txt:13519-13528, printed
  // p.52 of 68) and defines it on the Calculations tab (pages.txt:39727-39736).
  projectLink: boolean;
  projectLinkError: string | null;
  calendars: readonly WorkspaceCalendarRecord[];
  calendarError: string | null;
  resourceDictionary: readonly ResourceDictionaryEntry[];
  resourceDictionaryError: string | null;
};

/**
 * The stored Project Details > Calculations link option, read through the settings
 * contract the schedule panel already owns.
 *
 * A record written before the option existed answers without the key, and Help's own
 * unmarked checkbox is what that means (pages.txt:39734-39736), so an absent field, a
 * refused read and a non-boolean value all settle on `false` rather than on a guess.
 */
export async function loadProjectLinkOption(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<{ link: boolean; errorCode: string | null }> {
  const result = await transport.get<Record<string, unknown>>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/schedule/settings`,
    context,
  );
  if (!result.ok) return { link: false, errorCode: result.error.code };
  return { link: result.data?.link_planned_and_at_completion === true, errorCode: null };
}

function emptyDraft(): AssignmentInput {
  return {
    assignmentId: "",
    activityId: "",
    resourceId: "",
    roleId: null,
    units: null,
    unit: null,
    plannedCost: null,
    currency: null,
    calendarId: null,
    calendarVersion: null,
    note: null,
    unitsPerTime: null,
    unitsPerTimePeriod: null,
    hoursPerUnitsTimePeriod: null,
  };
}

/**
 * The display choices that outlive one bucket's form.
 *
 * The timescale and interval are how the grid is being read, not part of the cell, so
 * clearing a form must not silently put the panel back to the finest bucket (PDF p. 248).
 */
function bucketFormVocabulary(
  draft: PageState["periodDraft"],
): Pick<PageState["periodDraft"], "timescale" | "interval" | "linkPlannedAndAtCompletion" | "notStarted"> {
  return {
    timescale: draft.timescale,
    interval: draft.interval,
    linkPlannedAndAtCompletion: draft.linkPlannedAndAtCompletion,
    notStarted: draft.notStarted,
  };
}

/**
 * PDF p. 247: with the link option marked, a value typed in one field populates the other
 * while it is being typed. render() would rebuild the form and drop the caret mid-entry, so
 * the preview is written into the live inputs instead. It only ever touches the field the
 * user has not typed in, which is the same rule the rendered form applies through
 * linkedBucketPair, so the keystroke and the repaint cannot disagree.
 */
function syncPeriodMirror(host: HTMLElement, draft: PageState["periodDraft"]): void {
  const remaining = host.querySelector<HTMLInputElement>('[name="period-remaining-units"]');
  if (!remaining) return;
  const preview = linkedBucketPair({
    linkPlannedAndAtCompletion: draft.linkPlannedAndAtCompletion,
    notStarted: draft.notStarted,
    planned: draft.units.trim() ? draft.units.trim() : null,
    remaining: draft.remainingUnits.trim() ? draft.remainingUnits.trim() : null,
  });
  if (draft.remainingUnits.trim()) return;
  if (preview.remaining !== null) {
    remaining.value = preview.remaining;
    remaining.dataset.bucketLinked = "true";
  } else {
    remaining.value = "";
    delete remaining.dataset.bucketLinked;
  }
}

export function emptyPeriodDraft(
  interval: FutureBucketTimescale = DEFAULT_BUCKET_INTERVAL,
  // The mirror arrives from Project Details > Calculations, so a fresh form starts from the
  // stored project option rather than from an off state this project never chose.
  linkPlannedAndAtCompletion = false,
): PageState["periodDraft"] {
  return {
    periodStart: "",
    units: "",
    cost: "",
    remainingUnits: "",
    remainingCost: "",
    timescale: "week",
    // Help printed page 54 of 68 makes this the stored User Preferences > Resource Analysis
    // interval; DEFAULT_BUCKET_INTERVAL remains only the value before any preference exists.
    interval,
    linkPlannedAndAtCompletion,
    notStarted: false,
    editing: null,
  };
}

function draftFromAssignment(record: AssignmentRecord, assignmentId: string): AssignmentInput {
  return {
    assignmentId,
    activityId: record.activityId,
    resourceId: record.resourceId,
    roleId: record.roleId,
    units: record.units,
    unit: record.unit,
    plannedCost: record.plannedCost,
    currency: record.currency,
    calendarId: record.calendarId,
    calendarVersion: record.calendarVersion,
    note: record.note,
    unitsPerTime: record.unitsPerTime,
    unitsPerTimePeriod: record.unitsPerTimePeriod,
    hoursPerUnitsTimePeriod: record.hoursPerUnitsTimePeriod,
  };
}

function storageOrNull(): Storage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

/**
 * Repaint hooks for mounted Assignment Activity Pages. The page owns its browse
 * state, so a preference change is pushed into the live page instead of
 * remounting it and losing the selection.
 */
const assignmentPageRefreshers = new WeakMap<HTMLElement, (options: AssignmentPageOptions) => void>();

/**
 * Apply fresh page options to an already mounted page, mounting it when this is
 * the first call. Display preferences reach the canonical grid and details here.
 */
export function updateWorkspaceAssignmentsPage(host: HTMLElement, options: AssignmentPageOptions): void {
  // Stamped for the workspace renderer's preservation check: the same node is
  // reattached across a rebuild only while its project and locale are current.
  host.dataset.pageProject = options.context.project_id;
  host.dataset.pageLocale = options.locale;
  const refresh = assignmentPageRefreshers.get(host);
  if (!refresh) {
    mountWorkspaceAssignmentsPage(host, options);
    return;
  }
  refresh(options);
}

export function mountWorkspaceAssignmentsPage(host: HTMLElement, options: AssignmentPageOptions): void {
  if (host.dataset.assignmentsMounted === "true") return;
  host.dataset.assignmentsMounted = "true";
  const { transport, context, locale, activities, canWrite } = options;
  let pagePresentation = options.presentation ?? DEFAULT_PRESENTATION;
  let pageCalendarMode: WorkspaceCalendarMode = options.calendarMode ?? "gregorian";
  const prefs = loadAssignmentViewPrefs(storageOrNull(), context.project_id);
  const state: PageState = {
    status: "loading",
    errorCode: null,
    assignments: [],
    periods: [],
    periodsStatus: "loading",
    periodsErrorCode: null,
    selectedId: null,
    tab: "general",
    mode: "browse",
    draft: emptyDraft(),
    busy: false,
    notice: null,
    groupBy: prefs.groupBy,
    collapsed: new Set(),
    sort: prefs.sort,
    filters: { query: "", resourceId: "", activityId: "" },
    columns: new Set(prefs.columns),
    periodDraft: emptyPeriodDraft(pagePresentation.resourceAnalysis.interval, false),
    periodBusy: false,
    periodNotice: null,
    projectLink: false,
    projectLinkError: null,
    calendars: [],
    calendarError: null,
    resourceDictionary: [],
    resourceDictionaryError: null,
  };

  const say = (en: string, fa: string): string => text(locale, en, fa);
  const selected = (): AssignmentRecord | null =>
    state.assignments.find((item) => item.assignmentId === state.selectedId) ?? null;
  const activityLabel = (id: string): string => {
    const activity = activities.find((item) => item.id === id);
    return activity ? `${activity.code} ${activity.name}` : id;
  };
  const drivingLabels = { yes: say("Yes", "بله"), no: say("No", "خیر") };
  const columnLabel = (column: ColumnDefinition): string => say(column.en, column.fa);
  const visibleColumns = (): ColumnDefinition[] =>
    ASSIGNMENT_COLUMNS.filter((column) => state.columns.has(column.key));
  const rateFormats = (): DisplayFormats => pagePresentation.formats;
  /** Cost text under the Currency tab: symbol and decimals only, never a rate. */
  const costText = (value: string | null): string =>
    value === null ? "—" : formatCostValue(value, rateFormats()) ?? value;
  /* Period dates are display text, so the Dates tab governs them; the stored ISO
     stays in data-period-start and in the <input type="date"> the form reads. */
  const day = (value: string): string => formatDisplayDate(value, pageCalendarMode, pagePresentation.formats);
  const dayTick = (value: string): string => formatDisplayDayTick(value, pageCalendarMode, pagePresentation.formats);
  /** Grid/detail text for one cell; Units/Time and costs follow the preferences. */
  const cellDisplay = (item: AssignmentRecord, key: AssignmentColumnKey): string => {
    if (key === "unitsPerTime") return formatAssignedRate(item, rateFormats()) ?? "—";
    const raw = cellValue(item, key, activityLabel, drivingLabels);
    if (raw === null) return "—";
    if (ASSIGNMENT_COST_KEYS.has(key)) return costText(raw);
    return raw;
  };

  function currentPrefs(): AssignmentViewPrefs {
    return {
      groupBy: state.groupBy,
      sort: state.sort,
      columns: ASSIGNMENT_COLUMNS.filter((column) => state.columns.has(column.key)).map((column) => column.key),
    };
  }

  function persistPrefs(): void {
    saveAssignmentViewPrefs(storageOrNull(), context.project_id, currentPrefs());
  }

  function filteredRows(): AssignmentRecord[] {
    const filtered = filterAssignments(state.assignments, state.filters, activityLabel);
    return sortAssignments(filtered, state.sort, activityLabel, drivingLabels);
  }

  function renderRegister(): string {
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading resource assignments…", "در حال خواندن تخصیص‌های منابع…"))}</div>`;
    }
    if (state.status === "error") {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(say("Resource assignments could not be read", "خواندن تخصیص‌های منابع ناموفق بود"))} (${escapeHtml(state.errorCode ?? "unknown")})</div>`;
    }
    if (!state.assignments.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("No resource assignments are stored for this project.", "هیچ تخصیص منبعی برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = filteredRows();
    if (!rows.length) {
      return `<div class="cp-calendar-empty" data-assignment-filtered-empty>${escapeHtml(say("No assignment matches the current filter.", "هیچ تخصیصی با فیلتر فعلی مطابقت ندارد."))}</div>`;
    }
    const columns = visibleColumns();
    const header = columns.map((column) => {
      const active = state.sort?.column === column.key;
      const indicator = active ? (state.sort?.dir === "desc" ? " ▼" : " ▲") : "";
      const ariaSort = active ? (state.sort?.dir === "desc" ? "descending" : "ascending") : "none";
      return `<th data-assignment-sort="${column.key}" aria-sort="${ariaSort}" tabindex="0">${escapeHtml(columnLabel(column))}${indicator}</th>`;
    }).join("");
    const rowHtml = (item: AssignmentRecord): string => {
      const active = item.assignmentId === state.selectedId;
      return `<tr data-assignment-row data-assignment-id="${escapeHtml(item.assignmentId)}" tabindex="0" role="button" aria-selected="${active}" class="${active ? "is-selected" : ""}">${columns.map((column) => `<td>${escapeHtml(cellDisplay(item, column.key))}</td>`).join("")}</tr>`;
    };
    let body: string;
    if (state.groupBy === "none") {
      body = rows.map(rowHtml).join("");
    } else {
      const groups = groupAssignments(rows, state.groupBy, activityLabel, say("Unassigned", "بدون نقش"));
      body = groups.map((group) => {
        const collapsed = state.collapsed.has(`${state.groupBy}:${group.key}`);
        const totals = [
          `${say("Units", "واحد")}: ${group.totals.units ?? "—"}`,
          `${say(...industrySayArgs("Planned Cost", "هزینه برنامه‌ای"))}: ${costText(group.totals.plannedCost)}`,
          `${say("Actual Cost", "هزینه واقعی")}: ${costText(group.totals.actualCost)}`,
        ].join(" · ");
        const groupRow = `<tr class="cp-assignment-group-row" data-assignment-group-row="${escapeHtml(group.key)}"><td colspan="${columns.length}"><button type="button" class="cp-assignment-group-toggle" data-assignment-group-toggle="${escapeHtml(group.key)}" aria-expanded="${!collapsed}">${collapsed ? "▸" : "▾"}</button> <strong>${escapeHtml(group.label)}</strong> <span data-assignment-group-count>(${group.rows.length})</span> <span class="cp-assignment-group-totals" data-assignment-group-totals>${escapeHtml(totals)}</span></td></tr>`;
        return groupRow + (collapsed ? "" : group.rows.map(rowHtml).join(""));
      }).join("");
    }
    return `<div class="cp-register-table-wrap"><table><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function renderToolbar(): string {
    const resourceOptions = [...new Set(state.assignments.map((item) => item.resourceId))]
      .sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
    const resourceSelect = `<select data-assignment-filter="resource" aria-label="${escapeHtml(say("Filter by resource", "فیلتر بر اساس منبع"))}"><option value="">${escapeHtml(say("All resources", "همه منابع"))}</option>${resourceOptions.map((id) => `<option value="${escapeHtml(id)}"${state.filters.resourceId === id ? " selected" : ""}>${escapeHtml(id)}</option>`).join("")}</select>`;
    const activityOptions = [...new Set(state.assignments.map((item) => item.activityId))]
      .sort((a, b) => activityLabel(a).localeCompare(activityLabel(b), "en", { numeric: true }));
    const activitySelect = `<select data-assignment-filter="activity" aria-label="${escapeHtml(say("Filter by activity", "فیلتر بر اساس فعالیت"))}"><option value="">${escapeHtml(say("All activities", "همه فعالیت‌ها"))}</option>${activityOptions.map((id) => `<option value="${escapeHtml(id)}"${state.filters.activityId === id ? " selected" : ""}>${escapeHtml(activityLabel(id))}</option>`).join("")}</select>`;
    const groupOptions = GROUP_BY_VALUES.map((value) => `<option value="${value}"${state.groupBy === value ? " selected" : ""}>${escapeHtml(value === "none" ? say("None", "بدون گروه") : value === "resource" ? say("Resource", "منبع") : value === "activity" ? say("Activity", "فعالیت") : say("Role", "نقش"))}</option>`).join("");
    const columnChecks = ASSIGNMENT_COLUMNS.map((column) => `<label><input type="checkbox" data-assignment-column="${column.key}"${state.columns.has(column.key) ? " checked" : ""}> ${escapeHtml(columnLabel(column))}</label>`).join("");
    return `<div class="cp-register-toolbar">
      <strong>${escapeHtml(say("Resource Assignments", "تخصیص منابع"))}</strong>
      <div class="cp-assignment-toolbar-controls">
        <label>${escapeHtml(say("Group by", "گروه‌بندی بر اساس"))} <select data-assignment-group>${groupOptions}</select></label>
        <input type="search" data-assignment-filter="query" value="${escapeHtml(state.filters.query)}" placeholder="${escapeHtml(say("Search assignments", "جستجوی تخصیص‌ها"))}" aria-label="${escapeHtml(say("Search assignments", "جستجوی تخصیص‌ها"))}">
        ${resourceSelect}
        ${activitySelect}
        <details class="cp-assignment-columns"><summary>${escapeHtml(say("Columns", "ستون‌ها"))}</summary><div class="cp-assignment-columns-panel" data-assignment-columns>${columnChecks}</div></details>
        ${canWrite ? `<button type="button" data-assignment-action="new" ${state.busy ? "disabled" : ""}>${escapeHtml(say("New Assignment", "تخصیص جدید"))}</button>
        <button type="button" data-assignment-action="revise" ${state.busy || !selected() ? "disabled" : ""} title="${escapeHtml(say("Copy the selected assignment into a new revision", "رونوشت تخصیص انتخاب‌شده در یک بازنگری جدید"))}">${escapeHtml(say("Revise", "بازنگری"))}</button>` : ""}
        <button type="button" data-assignment-action="reload" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button>
      </div>
    </div>`;
  }

  function activityOptions(current: string): string {
    const known = activities.some((item) => item.id === current);
    const first = current && !known
      ? `<option value="${escapeHtml(current)}" selected>${escapeHtml(current)}</option>`
      : `<option value="">${escapeHtml(say("Select an activity", "یک فعالیت انتخاب کنید"))}</option>`;
    return first + activities.map((item) => {
      const label = `${item.code} ${item.name}`;
      return `<option value="${escapeHtml(item.id)}"${item.id === current ? " selected" : ""}>${escapeHtml(label)}</option>`;
    }).join("");
  }

  /**
   * Resource choices come from the stored project dictionary, never from the
   * ids already used by existing assignments and never from free text. A
   * stored reference that is inactive or missing is preserved but marked so
   * revising an assignment does not silently drop it; the API still rejects it.
   */
  function resourceOptions(current: string): string {
    const placeholder = `<option value="">${escapeHtml(say("Select a stored resource", "یک منبع ذخیره‌شده انتخاب کنید"))}</option>`;
    return placeholder + buildResourceChoices(state.resourceDictionary, current).map((choice) => {
      const label = choice.isActive ? choice.label : `${choice.label} — ${say("unavailable", "در دسترس نیست")}`;
      return `<option value="${escapeHtml(choice.resourceId)}"${choice.resourceId === current ? " selected" : ""}>${escapeHtml(label)}</option>`;
    }).join("");
  }

  function renderForm(): string {
    const draft = state.draft;
    const knownRoles = [...new Set(state.assignments.map((item) => item.roleId).filter((item): item is string => !!item))];
    return `<form data-assignment-form class="cp-assignment-fields">
      <label>${escapeHtml(say("Assignment ID", "شناسه تخصیص"))}<input name="assignment-id" value="${escapeHtml(draft.assignmentId)}" required></label>
      <label>${escapeHtml(say("Activity", "فعالیت"))}<select name="activity-id" required>${activityOptions(draft.activityId)}</select></label>
      <label>${escapeHtml(say("Resource", "منبع"))}<select name="resource-id" required>${resourceOptions(draft.resourceId)}</select></label>
      <label>${escapeHtml(say("Role", "نقش"))}<input name="role-id" value="${escapeHtml(draft.roleId ?? "")}" list="cp-assignment-roles"></label>
      <label>${escapeHtml(say(...industrySayArgs("Budgeted Units", "واحد بودجه")))}<input name="units" value="${escapeHtml(draft.units ?? "")}" inputmode="decimal"></label>
      <label>${escapeHtml(say("Unit", "واحد"))}<input name="unit" value="${escapeHtml(draft.unit ?? "")}"></label>
      <label>${escapeHtml(say("Units / Time", "واحد / زمان"))}<input name="units-per-time" value="${escapeHtml(draft.unitsPerTime ?? "")}" inputmode="decimal"></label>
      <label>${escapeHtml(say("Time Basis", "مبنای زمان"))}<select name="units-per-time-period"><option value="">${escapeHtml(say("Not set", "تنظیم نشده"))}</option>${TIME_UNITS.map((basis) => `<option value="${basis}"${draft.unitsPerTimePeriod === basis ? " selected" : ""}>${escapeHtml(say(RATE_BASIS_LABELS[basis][0], RATE_BASIS_LABELS[basis][1]))}</option>`).join("")}</select></label>
      <label>${escapeHtml(say("Hours / Time Period", "ساعت / دوره زمان"))}<input name="hours-per-units-time-period" value="${escapeHtml(draft.hoursPerUnitsTimePeriod ?? "")}" inputmode="decimal"></label>
      <label>${escapeHtml(say(...industrySayArgs("Planned Cost", "هزینه برنامه‌ای")))}<input name="planned-cost" value="${escapeHtml(draft.plannedCost ?? "")}" inputmode="decimal"></label>
      <label>${escapeHtml(say("Currency", "ارز"))}<input name="currency" value="${escapeHtml(draft.currency ?? "")}"></label>
      <label>${escapeHtml(say("Calendar", "تقویم"))}<select name="calendar"><option value="">${escapeHtml(say("Project default", "پیش‌فرض پروژه"))}</option>${state.calendars.map((calendar) => {
        const value = `${calendar.calendarId}|${calendar.calendarVersion}`;
        const selected = calendar.calendarId === draft.calendarId && calendar.calendarVersion === draft.calendarVersion;
        return `<option value="${escapeHtml(value)}"${selected ? " selected" : ""}>${escapeHtml(`${calendar.calendarId} @ ${calendar.calendarVersion} — ${calendar.name}`)}</option>`;
      }).join("")}</select></label>
      <label class="cp-assignment-note">${escapeHtml(say("Note", "یادداشت"))}<input name="note" value="${escapeHtml(draft.note ?? "")}"></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Create assignment", "ایجاد تخصیص"))}</button><button type="button" data-assignment-action="cancel">${escapeHtml(say("Cancel", "لغو"))}</button></div>
      ${state.calendarError ? `<p class="cp-register-notice" data-assignment-calendar-error>${escapeHtml(say("Stored calendars could not be read", "خواندن تقویم‌های ذخیره‌شده ناموفق بود"))} (${escapeHtml(state.calendarError)})</p>` : ""}
      ${state.resourceDictionaryError ? `<p class="cp-register-notice" data-assignment-resource-error>${escapeHtml(say("Stored resources could not be read", "خواندن منابع ذخیره‌شده ناموفق بود"))} (${escapeHtml(state.resourceDictionaryError)})</p>` : ""}
      <datalist id="cp-assignment-roles">${knownRoles.map((id) => `<option value="${escapeHtml(id)}"></option>`).join("")}</datalist>
    </form>
    <p class="cp-register-notice">${escapeHtml(say("Stored assignments are immutable facts. A revision is stored as a new assignment ID so the previous fact stays auditable.", "تخصیص‌های ذخیره‌شده حقایق تغییرناپذیرند. بازنگری با شناسهٔ تخصیص جدید ذخیره می‌شود تا حقیقت قبلی قابل حسابرسی بماند."))}</p>`;
  }

  function renderGeneral(item: AssignmentRecord): string {
    const row = (label: string, value: string | null): string =>
      `<label>${escapeHtml(label)}<input readonly value="${escapeHtml(value ?? say("Not provided", "ارائه نشده"))}"></label>`;
    const money = (value: string | null): string | null => (value === null ? null : costText(value));
    return `<div class="cp-assignment-fields">
      ${row(say("Assignment ID", "شناسه تخصیص"), item.assignmentId)}
      ${row(say("Activity", "فعالیت"), activityLabel(item.activityId))}
      ${row(say("Resource", "منبع"), item.resourceId)}
      ${row(say("Role", "نقش"), item.roleId)}
      ${row(say(...industrySayArgs("Budgeted Units", "واحد بودجه")), item.units)}
      ${row(say("Actual Units", "واحد واقعی"), item.actualUnits)}
      ${row(say("Remaining Units", "واحد باقی‌مانده"), item.remainingUnits)}
      ${row(say(...industrySayArgs("Planned Cost", "هزینه برنامه‌ای")), money(item.plannedCost))}
      ${row(say("Actual Cost", "هزینه واقعی"), money(item.actualCost))}
      ${row(say("Remaining Cost", "هزینه باقی‌مانده"), money(item.remainingCost))}
      ${row(say("Units / Time", "واحد / زمان"), formatAssignedRate(item, rateFormats()))}
      ${row(say("Units / Time Period", "دوره واحد / زمان"), item.unitsPerTimePeriod)}
      ${row(say("Hours / Units Time Period", "ساعت / دوره واحد زمان"), item.hoursPerUnitsTimePeriod)}
      ${row(say("Calendar", "تقویم"), item.calendarId)}
      ${row(say("Driving", "تعیین‌کننده"), item.isDriving === null ? null : item.isDriving ? say("Yes", "بله") : say("No", "خیر"))}
      ${row(say("Note", "یادداشت"), item.note)}
    </div>
    <p class="cp-register-notice">${escapeHtml(say("Stored assignments are immutable. Revise copies this fact into a new assignment ID so the previous fact stays auditable.", "تخصیص‌های ذخیره‌شده تغییرناپذیرند. بازنگری این حقیقت را در شناسهٔ تخصیص جدید رونوشت می‌کند تا حقیقت قبلی قابل حسابرسی بماند."))}</p>`;
  }

  function selectedPeriods(item: AssignmentRecord): AssignmentPeriod[] {
    return state.periods
      .filter((period) => period.assignmentId === item.assignmentId)
      .slice()
      .sort((a, b) => a.periodStart.localeCompare(b.periodStart));
  }

  // The write feedback (PDF p. 492's enter/modify/delete verbs answer the user) must survive
  // the reload that follows it: the loading and error templates used to drop the element, so
  // "Bucket deleted." vanished behind "Reading stored assignment periods…" and stayed gone if
  // the reload failed. All three templates carry it.
  function periodNoticeHtml(): string {
    return state.periodNotice
      ? `<p class="cp-calendar-notice" data-assignment-period-notice data-state="${state.periodNotice.kind}" role="status">${escapeHtml(state.periodNotice.message)}</p>`
      : "";
  }

  function renderSpreadsheet(item: AssignmentRecord): string {
    const heading = `<strong>${escapeHtml(say("Spreadsheet", "صفحه‌گسترده"))}</strong>`;
    if (state.periodsStatus === "loading") {
      return `<div data-assignment-panel="spreadsheet">${heading}<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading stored assignment periods…", "در حال خواندن دوره‌های ذخیره‌شدهٔ تخصیص…"))}</div>${periodNoticeHtml()}</div>`;
    }
    if (state.periodsStatus === "error") {
      return `<div data-assignment-panel="spreadsheet">${heading}<div class="cp-calendar-empty" role="alert">${escapeHtml(say("Stored assignment periods could not be read", "خواندن دوره‌های ذخیره‌شدهٔ تخصیص ناموفق بود"))} (${escapeHtml(state.periodsErrorCode ?? "unknown")})</div>${periodNoticeHtml()}</div>`;
    }
    const periods = selectedPeriods(item);
    const draft = state.periodDraft;
    // PDF p. 248: the interval preference decides which buckets are open, and a finer one is
    // gray rather than refused after the fact.
    const editable = bucketIsEditable({ timescale: draft.timescale, interval: draft.interval });
    const refusal = bucketRefusal({ timescale: draft.timescale, interval: draft.interval });
    // PDF p. 245: a bucket typed by hand is what puts Manual on the assignment's Curve.
    const curve = assignmentCurve(periods.map((period) => period.origin));
    // PDF p. 247: the option fills the other field for not started work, both directions.
    const preview = linkedBucketPair({
      linkPlannedAndAtCompletion: draft.linkPlannedAndAtCompletion,
      notStarted: draft.notStarted,
      planned: draft.units.trim() ? draft.units.trim() : null,
      remaining: draft.remainingUnits.trim() ? draft.remainingUnits.trim() : null,
    });
    const unitCell = (value: string | null): string =>
      value === null ? "—" : escapeHtml(value);
    const timescaleSelect = (name: string, value: string): string =>
      `<select name="${name}">${FUTURE_BUCKET_TIMESCALES.map(
        (option) => `<option value="${option}"${option === value ? " selected" : ""}>${escapeHtml(
          say(option.replace(/_/g, " "), option === "financial_period" ? "دورهٔ مالی" : option === "hour" ? "ساعت" : option === "day" ? "روز" : option === "week" ? "هفته" : option === "month" ? "ماه" : option === "quarter" ? "فصل" : "سال"),
        )}</option>`,
      ).join("")}</select>`;
    const bucketVocabulary = bucketEntryIsReadable(draft.units)
      ? null
      : say(
          "This cell is not a bucket entry: enter a number, optionally with h, d, w, mo, q or yr.",
          "این خانه ورودیٔ دوره نیست: یک عدد بنویسید و در صورت نیاز با h، d، w، mo، q یا yr.",
        );
    const table = periods.length
      ? `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Period Start", "شروع دوره"))}</th><th>${escapeHtml(say(...industrySayArgs("Planned Units", "واحدهای برنامه‌ای")))}</th><th>${escapeHtml(say("Remaining (Early) Units", "واحدهای باقی‌مانده (زودرس)"))}</th><th>${escapeHtml(say("Cost", "هزینه"))}</th><th>${escapeHtml(say("Source", "منبع"))}</th><th>${escapeHtml(say("Bucket", "دوره"))}</th></tr></thead><tbody>${periods.map((period) => {
        const own = period.origin === null || period.origin.toUpperCase() === "MANUAL";
        return `<tr data-assignment-period-row data-period-start="${escapeHtml(period.periodStart)}" data-bucket-origin="${escapeHtml(period.origin ?? "IMPORTED")}"${editable ? "" : " data-bucket-editable=\"false\""}><td>${escapeHtml(day(period.periodStart))}</td><td>${escapeHtml(period.units)}</td><td>${unitCell(period.remainingUnits)}</td><td>${escapeHtml(costText(period.cost))}</td><td>${escapeHtml(say(own ? "Manual" : "Imported", own ? "دستی" : "واردشده"))}</td><td class="cp-assignment-period-actions"><button type="button" data-assignment-action="period-edit" data-period-start="${escapeHtml(period.periodStart)}"${editable ? "" : " disabled"}>${escapeHtml(say("Edit", "ویرایش"))}</button><button type="button" data-assignment-action="period-delete" data-period-start="${escapeHtml(period.periodStart)}"${editable && own ? "" : " disabled"} title="${escapeHtml(say("Only a bucket you entered can be deleted here.", "فقط دوره‌ای را می‌توانید اینجا حذف کنید که خودتان وارد کرده‌اید."))}">${escapeHtml(say("Delete", "حذف"))}</button></td></tr>`;
      }).join("")}<tr class="cp-assignment-group-row" data-assignment-period-totals><td>${escapeHtml(say("Total", "جمع"))}</td><td>${escapeHtml(addDecimalText(periods.map((period) => period.units)) ?? "—")}</td><td>${escapeHtml(addDecimalText(periods.map((period) => period.remainingUnits)) ?? "—")}</td><td>${escapeHtml(costText(addDecimalText(periods.map((period) => period.cost))))}</td><td></td><td></td></tr></tbody></table></div>`
      : `<div class="cp-calendar-empty" data-assignment-period-empty>${escapeHtml(say("No time-phased period is stored for this assignment.", "هیچ دورهٔ زمان‌محوری برای این تخصیص ذخیره نشده است."))}</div>`;
    return `<div data-assignment-panel="spreadsheet" data-bucket-timescale="${escapeHtml(draft.timescale)}" data-bucket-interval="${escapeHtml(draft.interval)}" data-project-link-state="${state.projectLink ? "on" : "off"}"${curve ? ` data-assignment-curve="${escapeHtml(curve)}"` : ""}>
      ${heading}
      ${curve ? `<p class="cp-calendar-hint" data-assignment-curve-cell>${escapeHtml(say(`Curve: ${curve}`, `منحنی: ${say("Manual", "دستی")}`))}</p>` : ""}
      ${table}
      <form data-assignment-period-form class="cp-assignment-period-fields">
        <label>${escapeHtml(say("Period Start", "شروع دوره"))}<input type="date" name="period-start" value="${escapeHtml(draft.periodStart)}" required></label>
        <label>${escapeHtml(say(...industrySayArgs("Planned Units", "واحدهای برنامه‌ای")))}<input name="period-units" value="${escapeHtml(draft.units)}" inputmode="decimal" placeholder="${escapeHtml(say("8, 1d, 3h", "8، 1d، 3h"))}"${editable ? "" : " disabled"} required></label>
        <label>${escapeHtml(say("Remaining (Early) Units", "واحدهای باقی‌مانده (زودرس)"))}<input name="period-remaining-units" value="${escapeHtml(preview.remaining ?? draft.remainingUnits)}" inputmode="decimal"${editable ? "" : " disabled"}${preview.remaining !== null && !draft.remainingUnits.trim() ? " data-bucket-linked=\"true\"" : ""}></label>
        <label>${escapeHtml(say("Cost", "هزینه"))}<input name="period-cost" value="${escapeHtml(draft.cost)}" inputmode="decimal"${editable ? "" : " disabled"}></label>
        <label>${escapeHtml(say("Timescale", "مقیاس زمانی"))}${timescaleSelect("period-timescale", draft.timescale)}</label>
        <label>${escapeHtml(say("Interval for time-distributed calculations", "بازهٔ محاسبات منابع زمان‌توزیع"))}${timescaleSelect("period-interval", draft.interval)}</label>
        <label class="cp-bucket-link-state" data-bucket-link-state="${draft.linkPlannedAndAtCompletion ? "on" : "off"}" title="${escapeHtml(say("This option belongs to Project Details, then the Calculations tab, and applies to the whole project.", "این گزینه در جزئیات پروژه و زبانهٔ محاسبات است و بر کل پروژه اعمال می‌شود."))}"><input type="checkbox" name="period-link" disabled${draft.linkPlannedAndAtCompletion ? " checked" : ""}> ${escapeHtml(say("Link Budgeted or Planned and At Completion for not started activities (Project Details, Calculations tab)", "پیوند بودجه‌ای/برنامه‌ای با زمان‌اتمام برای فعالیت‌های شروع‌نشده (جزئیات پروژه، زبانهٔ محاسبات)"))}</label>
        <label><input type="checkbox" name="period-not-started"${draft.notStarted ? " checked" : ""}> ${escapeHtml(say("Activity has not started", "فعالیت شروع نشده است"))}</label>
        <div class="cp-calendar-panel-actions"><button type="submit"${editable && !state.periodBusy ? "" : " disabled"}>${escapeHtml(draft.editing ? say("Save bucket", "ذخیرهٔ دوره") : say("Enter bucket", "ثبت دوره"))}</button>${draft.editing ? `<button type="button" data-assignment-action="period-cancel">${escapeHtml(say("Stop editing", "خروج از ویرایش"))}</button>` : ""}</div>
        ${state.projectLinkError ? `<p class="cp-calendar-notice" data-bucket-link-error="${escapeHtml(state.projectLinkError)}" role="status">${escapeHtml(say("The project's link option could not be read, so the grid shows it unmarked.", "گزینهٔ پیوند پروژه خوانده نشد؛ به همین دلیل بدون علامت نشان داده می‌شود."))}</p>` : ""}
        ${!editable ? `<p class="cp-calendar-notice" data-bucket-refusal data-code="${escapeHtml(refusal ?? "")}" role="status">${escapeHtml(say(`Buckets finer than the ${draft.interval} interval are not editable.`, `دوره‌های ریزتر از بازهٔ ${draft.interval} قابل ویرایش نیستند.`))}</p>` : ""}
        ${bucketVocabulary ? `<p class="cp-calendar-notice" data-bucket-entry-refusal role="status">${escapeHtml(bucketVocabulary)}</p>` : ""}
      </form>
      ${periodNoticeHtml()}
    </div>`;
  }

  function renderProfile(item: AssignmentRecord): string {
    const profile = buildAssignmentProfile(state.periods, item.assignmentId);
    const heading = `<strong>${escapeHtml(say("Profile", "نیم‌رخ"))}</strong>`;
    if (!profile.points.length) {
      return `<div data-assignment-panel="profile">${heading}<div class="cp-calendar-empty" data-assignment-profile-empty>${escapeHtml(say("The profile needs stored assignment periods for this assignment.", "نیم‌رخ به دوره‌های ذخیره‌شدهٔ این تخصیص نیاز دارد."))}</div></div>`;
    }
    const max = profile.maxUnits === null ? 0 : Number(profile.maxUnits);
    const bars = profile.points.map((point) => {
      const value = Number(point.units);
      const height = max > 0 && Number.isFinite(value) ? Math.max(2, Math.round((value / max) * 100)) : 0;
      return `<div class="cp-assignment-profile-bar" data-assignment-profile-bar data-period-start="${escapeHtml(point.periodStart)}" data-units="${escapeHtml(point.units)}" title="${escapeHtml(`${day(point.periodStart)}: ${point.units} / ${costText(point.cost)}`)}"><b style="height:${height}%"></b><em>${escapeHtml(dayTick(point.periodStart))}</em></div>`;
    }).join("");
    return `<div data-assignment-panel="profile">
      ${heading}
      <p class="cp-calendar-hint" data-assignment-profile-summary>${escapeHtml(say(
        `Units ${profile.totalUnits ?? "—"} · Cost ${costText(profile.totalCost)} · Peak ${profile.maxUnits ?? "—"} over ${profile.points.length} period(s)`,
        `واحد ${profile.totalUnits ?? "—"} · هزینه ${costText(profile.totalCost)} · اوج ${profile.maxUnits ?? "—"} در ${profile.points.length} دوره`,
      ))}</p>
      <div class="cp-assignment-profile-bars" role="img" aria-label="${escapeHtml(say("Stored units by period", "واحدهای ذخیره‌شده به تفکیک دوره"))}">${bars}</div>
    </div>`;
  }

  function renderDetails(): string {
    if (state.mode === "create") return renderForm();
    const item = selected();
    if (!item) {
      return `<p>${escapeHtml(say("Select an assignment from the register to read its stored values.", "برای خواندن مقادیر ذخیره‌شده، یک تخصیص را از فهرست انتخاب کنید."))}</p>`;
    }
    if (state.tab === "spreadsheet") return renderSpreadsheet(item);
    if (state.tab === "profile") return renderProfile(item);
    return renderGeneral(item);
  }

  function render(): void {
    host.innerHTML = `${renderToolbar()}
      ${renderRegister()}
      <section class="cp-register-details"><header><strong>${escapeHtml(say("Assignment Details", "جزئیات تخصیص"))}</strong><span>${selected() ? escapeHtml(selected()?.assignmentId ?? "") : escapeHtml(say("No selection", "بدون انتخاب"))}</span></header>
        <div class="cp-register-detail-tabs" role="tablist" aria-label="${escapeHtml(say("Assignment detail tabs", "زبانه‌های جزئیات تخصیص"))}">
          ${([["general", "General", "عمومی"], ["spreadsheet", "Spreadsheet", "صفحه‌گسترده"], ["profile", "Profile", "نیم‌رخ"]] as const).map(([key, en, fa]) => `<button type="button" role="tab" aria-selected="${state.tab === key}" class="${state.tab === key ? "is-active" : ""}" data-assignment-tab="${key}">${escapeHtml(say(en, fa))}</button>`).join("")}
        </div>
        <div class="cp-register-detail-content">${renderDetails()}</div>
      </section>
      ${state.notice ? `<p class="cp-calendar-notice" data-assignment-notice data-state="${state.notice.kind}" role="status">${escapeHtml(state.notice.message)}</p>` : ""}`;
  }

  assignmentPageRefreshers.set(host, (next) => {
    const presentation = next.presentation ?? DEFAULT_PRESENTATION;
    const calendarMode = next.calendarMode ?? "gregorian";
    const hadFormats = presentation.formats === pagePresentation.formats;
    const hadAnalysis = presentation.resourceAnalysis === pagePresentation.resourceAnalysis;
    if (hadFormats && hadAnalysis && calendarMode === pageCalendarMode) return;
    pagePresentation = presentation;
    pageCalendarMode = calendarMode;
    // Help printed page 54 of 68: the interval that decides which buckets are editable is the
    // user's stored preference, so saving it in Edit > User Preferences re-arms the open grid
    // instead of leaving it on whatever the previous request carried.
    if (!hadAnalysis) state.periodDraft.interval = presentation.resourceAnalysis.interval;
    render();
  });

  async function reload(keepSelection: string | null): Promise<void> {
    state.status = "loading";
    state.periodsStatus = "loading";
    render();
    const [assignmentResult, periodResult] = await Promise.all([
      loadAssignments(transport, context),
      loadAssignmentPeriods(transport, context),
    ]);
    if (assignmentResult.ok) {
      state.status = "loaded";
      state.errorCode = null;
      state.assignments = assignmentResult.data;
      state.selectedId = keepSelection && assignmentResult.data.some((item) => item.assignmentId === keepSelection) ? keepSelection : null;
    } else {
      state.status = "error";
      state.errorCode = assignmentResult.error.code;
    }
    if (periodResult.ok) {
      state.periodsStatus = "loaded";
      state.periodsErrorCode = null;
      state.periods = periodResult.data;
    } else {
      state.periodsStatus = "error";
      state.periodsErrorCode = periodResult.error.code;
    }
    render();
  }

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const groupToggle = target.closest<HTMLElement>("[data-assignment-group-toggle]");
    if (groupToggle?.dataset.assignmentGroupToggle !== undefined) {
      const key = `${state.groupBy}:${groupToggle.dataset.assignmentGroupToggle}`;
      if (state.collapsed.has(key)) state.collapsed.delete(key);
      else state.collapsed.add(key);
      render();
      return;
    }
    const sortHeader = target.closest<HTMLElement>("[data-assignment-sort]");
    if (sortHeader?.dataset.assignmentSort) {
      const column = sortHeader.dataset.assignmentSort as AssignmentColumnKey;
      state.sort = state.sort?.column === column
        ? { column, dir: state.sort.dir === "asc" ? "desc" : "asc" }
        : { column, dir: "asc" };
      persistPrefs();
      render();
      return;
    }
    const tab = target.closest<HTMLElement>("[data-assignment-tab]")?.dataset.assignmentTab;
    if (tab === "general" || tab === "spreadsheet" || tab === "profile") {
      state.tab = tab;
      state.notice = null;
      render();
      // Opening the spreadsheet re-reads the project's link option, because the box on that tab is a
      // reflection of a project fact rather than a value this page owns: a mark changed on Project
      // Details > Calculations during the same visit has to reach the grid without a page reload. Only
      // the mirror flag is refreshed, so a cell typed on this tab is never discarded by the read.
      if (tab === "spreadsheet") void loadProjectLink();
      return;
    }
    const row = target.closest<HTMLElement>("[data-assignment-row]");
    if (row?.dataset.assignmentId) {
      state.selectedId = row.dataset.assignmentId;
      state.mode = "browse";
      state.notice = null;
      state.periodNotice = null;
      // Another assignment's bucket inherits the interval the grid is being read at; only
      // the cell itself starts empty.
      state.periodDraft = { ...emptyPeriodDraft(pagePresentation.resourceAnalysis.interval, state.projectLink), ...bucketFormVocabulary(state.periodDraft) };
      render();
      return;
    }
    const action = target.closest<HTMLElement>("[data-assignment-action]")?.dataset.assignmentAction;
    if (!action) return;
    if (action === "new") {
      state.mode = "create";
      state.draft = emptyDraft();
      state.notice = null;
      render();
      return;
    }
    if (action === "revise") {
      const item = selected();
      if (!item) return;
      state.mode = "create";
      state.draft = draftFromAssignment(item, reviseAssignmentId(item.assignmentId, state.assignments.map((entry) => entry.assignmentId)));
      state.notice = null;
      render();
      return;
    }
    if (action === "period-edit") {
      const periodStart = target.closest<HTMLElement>("[data-period-start]")?.dataset.periodStart;
      const item = selected();
      const period = item && periodStart
        ? state.periods.find(
            (row) => row.assignmentId === item.assignmentId && row.periodStart === periodStart,
          )
        : undefined;
      if (!period) return;
      state.periodDraft = {
        ...emptyPeriodDraft(pagePresentation.resourceAnalysis.interval, state.projectLink),
        ...bucketFormVocabulary(state.periodDraft),
        periodStart: period.periodStart,
        units: period.units,
        cost: period.cost,
        remainingUnits: period.remainingUnits ?? "",
        remainingCost: period.remainingCost ?? "",
        editing: period.periodStart,
      };
      state.periodNotice = null;
      render();
      return;
    }
    if (action === "period-cancel") {
      state.periodDraft = { ...emptyPeriodDraft(pagePresentation.resourceAnalysis.interval, state.projectLink), ...bucketFormVocabulary(state.periodDraft) };
      state.periodNotice = null;
      render();
      return;
    }
    if (action === "period-delete") {
      const periodStart = target.closest<HTMLElement>("[data-period-start]")?.dataset.periodStart;
      const item = selected();
      if (!item || !periodStart || state.periodBusy) return;
      void (async () => {
        state.periodBusy = true;
        state.periodNotice = null;
        render();
        const result = await deleteFutureBucket(transport, context, {
          assignmentId: item.assignmentId,
          periodStart,
        });
        state.periodBusy = false;
        if (!result.ok) {
          state.periodNotice = {
            kind: "error",
            message: `${say("Bucket was not deleted", "دوره حذف نشد")} (${result.error.code})`,
          };
          render();
          return;
        }
        state.periodNotice = {
          kind: "ok",
          message: result.data.deleted
            ? say("Bucket deleted.", "دوره حذف شد.")
            : say("No bucket was stored for that period.", "برای آن دوره‌ای ذخیره نشده بود."),
        };
        await reload(item.assignmentId);
      })();
      return;
    }
    if (action === "cancel") {
      state.mode = "browse";
      state.notice = null;
      render();
      return;
    }
    if (action === "reload") {
      void reload(state.selectedId);
    }
  });

  host.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const header = (event.target as HTMLElement).closest<HTMLElement>("[data-assignment-sort]");
    if (header?.dataset.assignmentSort) {
      event.preventDefault();
      header.click();
      return;
    }
    const row = (event.target as HTMLElement).closest<HTMLElement>("[data-assignment-row]");
    if (!row?.dataset.assignmentId) return;
    event.preventDefault();
    state.selectedId = row.dataset.assignmentId;
    state.mode = "browse";
    state.notice = null;
    render();
  });

  host.addEventListener("input", (event) => {
    const target = event.target as HTMLInputElement;
    if (target.dataset.assignmentFilter === "query") {
      state.filters.query = target.value;
      const existing = host.querySelector<HTMLElement>(".cp-register-table-wrap") ?? host.querySelector<HTMLElement>("[data-assignment-filtered-empty]");
      const replacement = document.createElement("div");
      replacement.innerHTML = renderRegister();
      const next = replacement.firstElementChild;
      if (!next) return;
      if (existing) existing.replaceWith(next);
      else host.querySelector(".cp-register-toolbar")?.insertAdjacentElement("afterend", next);
      return;
    }
    if (!target.name) return;
    if (target.name === "period-start") state.periodDraft.periodStart = target.value;
    if (target.name === "period-units") state.periodDraft.units = target.value;
    if (target.name === "period-remaining-units") state.periodDraft.remainingUnits = target.value;
    if (target.name === "period-units" || target.name === "period-remaining-units") {
      syncPeriodMirror(host, state.periodDraft);
    }
    if (target.name === "period-remaining-cost") state.periodDraft.remainingCost = target.value;
    if (target.name === "period-cost") state.periodDraft.cost = target.value;
    if (target.name === "assignment-id") state.draft.assignmentId = target.value;
    if (target.name === "role-id") state.draft.roleId = target.value;
    if (target.name === "units") state.draft.units = target.value;
    if (target.name === "unit") state.draft.unit = target.value;
    if (target.name === "units-per-time") state.draft.unitsPerTime = target.value || null;
    if (target.name === "hours-per-units-time-period") state.draft.hoursPerUnitsTimePeriod = target.value || null;
    if (target.name === "planned-cost") state.draft.plannedCost = target.value;
    if (target.name === "currency") state.draft.currency = target.value;
    if (target.name === "note") state.draft.note = target.value;
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    if (target.matches("select[data-assignment-group]")) {
      state.groupBy = target.value as AssignmentGroupBy;
      state.collapsed.clear();
      persistPrefs();
      render();
      return;
    }
    if (target.dataset.assignmentColumn) {
      const key = target.dataset.assignmentColumn as AssignmentColumnKey;
      if ((target as HTMLInputElement).checked) state.columns.add(key);
      else state.columns.delete(key);
      if (!state.columns.size) state.columns.add("assignment");
      persistPrefs();
      render();
      return;
    }
    if (target.dataset.assignmentFilter === "resource") {
      state.filters.resourceId = target.value;
      render();
      return;
    }
    if (target.dataset.assignmentFilter === "activity") {
      state.filters.activityId = target.value;
      render();
      return;
    }
    // Bucket vocabulary is a display decision, so changing it redraws the panel: the
    // interval decides which cells stay open (PDF p. 248) and the link option decides which
    // field the module fills for not started work (PDF p. 247).
    if (target.name === "period-timescale") {
      state.periodDraft.timescale = target.value;
      render();
      return;
    }
    if (target.name === "period-interval") {
      state.periodDraft.interval = target.value;
      render();
      return;
    }
    // No period-link branch: the box is disabled because the option is the project's own —
    // Help's "the project option … (Project Details, Calculations tab)" on printed p.52 of 68 —
    // and loadProjectLink is what refreshes the value the grid mirrors.
    if (target.name === "period-not-started") {
      state.periodDraft.notStarted = (target as HTMLInputElement).checked;
      render();
      return;
    }
    if (target.name === "activity-id") state.draft.activityId = target.value;
    if (target.name === "resource-id") state.draft.resourceId = target.value;
    if (target.name === "units-per-time-period") state.draft.unitsPerTimePeriod = target.value || null;
    if (target.name === "calendar") {
      const [calendarId, calendarVersion] = target.value.split("|");
      state.draft.calendarId = calendarId || null;
      state.draft.calendarVersion = calendarVersion || null;
    }
  });

  host.addEventListener("submit", (event) => {
    const form = event.target as HTMLFormElement;
    if (form.matches("[data-assignment-form]")) {
      event.preventDefault();
      if (state.busy) return;
      void (async () => {
        state.busy = true;
        render();
        const result = await saveAssignment(transport, context, state.draft);
        state.busy = false;
        if (!result.ok) {
          state.notice = {
            kind: "error",
            message: `${say("Assignment was not saved", "تخصیص ذخیره نشد")} (${result.error.code})`,
          };
          render();
          return;
        }
        state.notice = { kind: "ok", message: say("Assignment saved.", "تخصیص ذخیره شد.") };
        state.mode = "browse";
        await reload(result.data.assignmentId);
      })();
      return;
    }
    if (form.matches("[data-assignment-period-form]")) {
      event.preventDefault();
      const item = selected();
      if (!item || state.periodBusy) return;
      void (async () => {
        state.periodBusy = true;
        state.periodNotice = null;
        render();
        // The cell the user typed goes to the plan/edit leg, not to the plain period POST:
        // that one is the reference-file shape and stays immutable provenance.
        const draft = {
          assignmentId: item.assignmentId,
          periodStart: state.periodDraft.periodStart,
          plannedUnits: state.periodDraft.units,
          plannedCost: state.periodDraft.cost,
          remainingUnits: state.periodDraft.remainingUnits,
          remainingCost: state.periodDraft.remainingCost,
          timescale: state.periodDraft.timescale,
          interval: state.periodDraft.interval,
          linkPlannedAndAtCompletion: state.periodDraft.linkPlannedAndAtCompletion,
          notStarted: state.periodDraft.notStarted,
        };
        const editing = state.periodDraft.editing !== null;
        const result = editing
          ? await editFutureBucket(transport, context, draft)
          : await planFutureBucket(transport, context, draft);
        state.periodBusy = false;
        if (!result.ok) {
          state.periodNotice = {
            kind: "error",
            message: `${say("Bucket was not saved", "دوره ذخیره نشد")} (${result.error.code})`,
          };
          render();
          return;
        }
        state.periodDraft = { ...emptyPeriodDraft(pagePresentation.resourceAnalysis.interval, state.projectLink), ...bucketFormVocabulary(state.periodDraft) };
        state.periodNotice = {
          kind: "ok",
          // PDF p. 248: what arrives in the cell is the assignment's own Unit/Time, which is
          // the number worth telling the user about.
          message: say(
            `Bucket saved as ${result.data.units} ${editing ? "(re-typed)" : ""}.`,
            `دوره با ${result.data.units} ذخیره شد${editing ? " (بازنویسی شد)" : ""}.`,
          ),
        };
        await reload(state.selectedId);
      })();
    }
  });

  async function loadCalendars(): Promise<void> {
    const result = await loadCalendarCatalogue(transport, context);
    if (result.ok) {
      state.calendars = result.data;
      state.calendarError = null;
    } else {
      state.calendars = [];
      state.calendarError = result.error.code;
    }
    render();
  }

  async function loadResources(): Promise<void> {
    const result = await loadResourceDictionary(transport, context);
    if (result.ok) {
      state.resourceDictionary = result.data;
      state.resourceDictionaryError = null;
    } else {
      state.resourceDictionary = [];
      state.resourceDictionaryError = result.error.code;
    }
    render();
  }

  async function loadProjectLink(): Promise<void> {
    const { link, errorCode } = await loadProjectLinkOption(transport, context);
    state.projectLink = link;
    state.projectLinkError = errorCode;
    // The open form follows the project, so a preview painted before the read finished
    // cannot leave the user planning a pair the server will not mirror.
    state.periodDraft.linkPlannedAndAtCompletion = link;
    render();
  }

  void reload(null);
  void loadCalendars();
  void loadResources();
  void loadProjectLink();
}
