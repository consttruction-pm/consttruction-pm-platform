import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { translateUiString } from "./workspace-ui-translations.js";
import { loadFinancialPeriods, type FinancialPeriod } from "./workspace-administration.js";
import {
  loadPeriodActuals,
  periodActualErrorNotice,
  savePeriodActual,
  type PeriodActualInput,
  type StoredPeriodActual,
} from "./workspace-period-actuals.js";

export const ACTIVITY_API_VERSION = "p6-activity-master-api.v1";
export const PROGRESS_HISTORY_API_VERSION = "p6-activity-progress-history-api.v1";

export const PROGRESS_STATUSES = ["Not Started", "In Progress", "Completed"] as const;
export type ProgressStatus = (typeof PROGRESS_STATUSES)[number];

export type ProgressActivity = {
  activityId: string;
  name: string;
  status: string;
  statusCode: string;
  percentComplete: number | null;
  actualStart: string | null;
  actualFinish: string | null;
  remainingDuration: number | null;
  recordRevision: number;
};

export type ProgressInput = {
  percentComplete: string;
  actualStart: string;
  actualFinish: string;
  remainingDuration: string;
  status: string;
};

export type ProgressFieldChange = {
  field: string;
  before: string | null;
  after: string | null;
};

export type ProgressOutOfSequenceFinding = {
  code: string;
  relationshipId: string;
  predecessorId: string;
  relationshipType: string;
};

export type ProgressHistoryEvent = {
  eventId: string;
  activityId: string;
  recordedAt: string;
  actorUserId: string;
  fromRecordRevision: number;
  toRecordRevision: number;
  changes: readonly ProgressFieldChange[];
  outOfSequence: boolean;
  findings: readonly ProgressOutOfSequenceFinding[];
};

export type ProgressHistoryPoint = {
  toRecordRevision: number;
  percentComplete: string | null;
};

export type ProgressHistoryReview = {
  evaluatedEventId: string;
  isOutOfSequence: boolean;
  findings: readonly ProgressOutOfSequenceFinding[];
};

export type ProgressHistory = {
  events: readonly ProgressHistoryEvent[];
  trend: readonly ProgressHistoryPoint[];
  review: ProgressHistoryReview | null;
};

export type ProgressPageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  initialActivityId?: string | null;
  onUpdated?: (activity: ProgressActivity) => void | Promise<void>;
};

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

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

function optionalText(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error(code);
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function optionalPercent(value: unknown, code: string): number | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 100) {
    throw new Error(code);
  }
  return value;
}

function optionalDuration(value: unknown, code: string): number | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) throw new Error(code);
  return value;
}

function activitiesPath(context: ProjectContext, activityId?: string): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/activities`;
  return activityId ? `${base}/${encodeURIComponent(activityId)}` : base;
}

export function parseProgressActivity(value: unknown): ProgressActivity {
  if (!isRecord(value)) throw new Error("INVALID_ACTIVITY_RECORD");
  if (value.contract_version !== ACTIVITY_API_VERSION) throw new Error("INVALID_ACTIVITY_RESPONSE");
  if (value.kind !== "p6_activity_master") throw new Error("INVALID_ACTIVITY_RESPONSE");
  const payload = value.activity;
  if (!isRecord(payload)) throw new Error("INVALID_ACTIVITY_RESPONSE");
  const { activity_id, name, status, status_code, record_revision } = payload;
  if (
    typeof activity_id !== "string" || !activity_id.trim() ||
    typeof name !== "string" ||
    typeof status !== "string" || !status.trim() ||
    typeof status_code !== "string" || !status_code.trim()
  ) {
    throw new Error("INVALID_ACTIVITY_RECORD");
  }
  if (typeof record_revision !== "number" || !Number.isInteger(record_revision) || record_revision < 1) {
    throw new Error("INVALID_ACTIVITY_RECORD");
  }
  return {
    activityId: activity_id,
    name,
    status,
    statusCode: status_code,
    percentComplete: optionalPercent(payload.percent_complete, "INVALID_ACTIVITY_RECORD"),
    actualStart: optionalText(payload.actual_start, "INVALID_ACTIVITY_RECORD"),
    actualFinish: optionalText(payload.actual_finish, "INVALID_ACTIVITY_RECORD"),
    remainingDuration: optionalDuration(payload.remaining_duration, "INVALID_ACTIVITY_RECORD"),
    recordRevision: record_revision,
  };
}

export async function loadProgressActivities(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly ProgressActivity[]>> {
  const result = await transport.get<unknown>(activitiesPath(context), context);
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== ACTIVITY_API_VERSION ||
    !Array.isArray(payload.activities)
  ) {
    return localError("INVALID_ACTIVITY_LIST");
  }
  try {
    return { ok: true, data: payload.activities.map((item) => parseProgressActivity(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ACTIVITY_LIST");
  }
}

function validDate(value: string, code: string): string {
  if (!ISO_DATE.test(value)) throw new Error(code);
  const parsed = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    throw new Error(code);
  }
  return value;
}

function resolvedDate(raw: string, original: string | null, code: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  validDate(trimmed, code);
  // Preserve a stored timestamp when the date part was not changed; the form
  // only edits the calendar day, and the server must not lose the time part.
  if (original && original.slice(0, 10) === trimmed) return original;
  return trimmed;
}

export function buildProgressPayload(
  activity: ProgressActivity,
  input: ProgressInput,
  origin: { actualStart: string | null; actualFinish: string | null } = {
    actualStart: activity.actualStart,
    actualFinish: activity.actualFinish,
  },
): Record<string, unknown> {
  if (!Number.isInteger(activity.recordRevision) || activity.recordRevision < 1) {
    throw new Error("EXPECTED_REVISION_REQUIRED");
  }
  if (!(PROGRESS_STATUSES as readonly string[]).includes(input.status)) {
    throw new Error("INVALID_ACTIVITY_STATUS");
  }
  const percentRaw = input.percentComplete.trim();
  let percent: number | null = null;
  if (percentRaw) {
    if (!/^\d+(\.\d+)?$/.test(percentRaw)) throw new Error("INVALID_PERCENT_COMPLETE");
    percent = Number(percentRaw);
    if (!Number.isFinite(percent) || percent > 100) throw new Error("INVALID_PERCENT_COMPLETE");
  }
  const remainingRaw = input.remainingDuration.trim();
  let remaining: number | null = null;
  if (remainingRaw) {
    if (!/^\d+$/.test(remainingRaw)) throw new Error("INVALID_REMAINING_DURATION");
    remaining = Number(remainingRaw);
    if (!Number.isSafeInteger(remaining)) throw new Error("INVALID_REMAINING_DURATION");
  }
  const actualStart = resolvedDate(input.actualStart, origin.actualStart, "INVALID_ACTUAL_START");
  const actualFinish = resolvedDate(input.actualFinish, origin.actualFinish, "INVALID_ACTUAL_FINISH");
  if (actualFinish && !actualStart) throw new Error("FINISH_REQUIRES_START");
  if (actualStart && actualFinish && actualFinish.slice(0, 10) < actualStart.slice(0, 10)) {
    throw new Error("FINISH_BEFORE_START");
  }
  if (actualFinish && remaining !== null && remaining !== 0) {
    throw new Error("COMPLETED_REMAINING_DURATION");
  }
  if (actualFinish && percent !== null && percent !== 100) {
    throw new Error("COMPLETED_PERCENT_REQUIRED");
  }
  return {
    contract_version: ACTIVITY_API_VERSION,
    expected_revision: activity.recordRevision,
    percent_complete: percent,
    actual_start: actualStart,
    actual_finish: actualFinish,
    remaining_duration: remaining,
    status: input.status,
  };
}

export async function saveProgress(
  transport: ApiTransport,
  context: ProjectContext,
  activity: ProgressActivity,
  input: ProgressInput,
): Promise<ApiResult<ProgressActivity>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildProgressPayload(activity, input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_PROGRESS_INPUT");
  }
  if (!transport.patch) return localError("PROGRESS_TRANSPORT_UNAVAILABLE");
  // Call the optional method on the transport itself: the fetch transport uses
  // `this.request`, so a detached function reference would lose its receiver.
  const result = await transport.patch<Record<string, unknown>, unknown>(
    activitiesPath(context, activity.activityId),
    payload,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseProgressActivity(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ACTIVITY_RESPONSE");
  }
}

/** The two whole days P6 records for an interruption of progress, together with what the Status tab
 * needs to enter them honestly: the stored actual start (Help, printed p.4 of 68 — "The activity must
 * have an actual start date before you can enter a suspend date"), the stored actual finish (an
 * integrity guard this project derives from the recorded finish, not a Help sentence) and the
 * revision the PATCH carries. */
export type SuspendResumeRecord = {
  activityId: string;
  recordRevision: number;
  actualStart: string | null;
  actualFinish: string | null;
  activityType: string;
  suspendDate: string | null;
  resumeDate: string | null;
};

export type SuspendResumeInput = {
  suspendDate: string;
  resumeDate: string;
};

function optionalStoredDay(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error("INVALID_ACTIVITY_RECORD");
  return value.slice(0, 10);
}

export function parseSuspendResume(value: unknown): SuspendResumeRecord {
  if (!isRecord(value)) throw new Error("INVALID_ACTIVITY_RECORD");
  if (value.contract_version !== ACTIVITY_API_VERSION) throw new Error("INVALID_ACTIVITY_RESPONSE");
  if (value.kind !== "p6_activity_master") throw new Error("INVALID_ACTIVITY_RESPONSE");
  const payload = value.activity;
  if (!isRecord(payload)) throw new Error("INVALID_ACTIVITY_RESPONSE");
  const { activity_id, record_revision, activity_type } = payload;
  if (typeof activity_id !== "string" || !activity_id.trim()) throw new Error("INVALID_ACTIVITY_RECORD");
  if (typeof record_revision !== "number" || !Number.isInteger(record_revision) || record_revision < 1) {
    throw new Error("INVALID_ACTIVITY_RECORD");
  }
  if (typeof activity_type !== "string" || !activity_type.trim()) throw new Error("INVALID_ACTIVITY_RECORD");
  return {
    activityId: activity_id,
    recordRevision: record_revision,
    actualStart: optionalStoredDay(payload.actual_start),
    actualFinish: optionalStoredDay(payload.actual_finish),
    activityType: activity_type,
    suspendDate: optionalStoredDay(payload.suspend_date),
    resumeDate: optionalStoredDay(payload.resume_date),
  };
}

/** Codes the server uses for the same rules, so a rejected entry reads the same here and there. */
export const SUSPEND_RESUME_ERROR_CODES = {
  resumeWithoutSuspend: "RESUME_DATE_WITHOUT_SUSPEND_DATE",
  actualStartRequired: "SUSPEND_DATE_REQUIRES_ACTUAL_START",
  notAfterActualStart: "SUSPEND_DATE_NOT_AFTER_ACTUAL_START",
  notAfterSuspend: "RESUME_DATE_NOT_AFTER_SUSPEND_DATE",
  notBeforeActualFinish: "RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH",
  activityTypeNotAllowed: "SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT",
} as const;

const SUSPEND_RESUME_WRITABLE_TYPES: readonly string[] = ["Task Dependent", "Resource Dependent"];

export function suspendResumeBlockReason(
  record: SuspendResumeRecord,
  input: SuspendResumeInput,
): string | null {
  const suspend = input.suspendDate.trim();
  const resume = input.resumeDate.trim();
  // Help, printed p.16 of 61: only Task Dependent and Resource Dependent activities can be suspended.
  if ((suspend || resume) && !SUSPEND_RESUME_WRITABLE_TYPES.includes(record.activityType)) {
    return SUSPEND_RESUME_ERROR_CODES.activityTypeNotAllowed;
  }
  if (resume && !suspend) return SUSPEND_RESUME_ERROR_CODES.resumeWithoutSuspend;
  if (suspend) {
    if (!record.actualStart) return SUSPEND_RESUME_ERROR_CODES.actualStartRequired;
    if (suspend <= record.actualStart) return SUSPEND_RESUME_ERROR_CODES.notAfterActualStart;
  }
  // Same order as suspend_resume_violation() on the server, so a blocked entry names the first rule
  // both sides agree on.
  if (resume) {
    if (suspend && resume <= suspend) return SUSPEND_RESUME_ERROR_CODES.notAfterSuspend;
    if (record.actualFinish && resume >= record.actualFinish) {
      return SUSPEND_RESUME_ERROR_CODES.notBeforeActualFinish;
    }
  }
  return null;
}

export function buildSuspendResumePayload(
  record: SuspendResumeRecord,
  input: SuspendResumeInput,
): Record<string, unknown> {
  const suspend = resolvedDate(input.suspendDate.trim(), record.suspendDate, "INVALID_SUSPEND_DATE");
  const resume = resolvedDate(input.resumeDate.trim(), record.resumeDate, "INVALID_RESUME_DATE");
  const blocked = suspendResumeBlockReason(record, { suspendDate: suspend ?? "", resumeDate: resume ?? "" });
  if (blocked) throw new Error(blocked);
  if (!Number.isInteger(record.recordRevision) || record.recordRevision < 1) {
    throw new Error("EXPECTED_REVISION_REQUIRED");
  }
  // Both keys are always sent: the PATCH distinguishes an omitted field from an explicit null, and
  // clearing a suspend date has to be expressible without also clearing the resume date by accident.
  return {
    contract_version: ACTIVITY_API_VERSION,
    expected_revision: record.recordRevision,
    suspend_date: suspend,
    resume_date: resume,
  };
}

export async function loadSuspendResume(
  transport: ApiTransport,
  context: ProjectContext,
  activityId: string,
): Promise<ApiResult<SuspendResumeRecord>> {
  const result = await transport.get<unknown>(activitiesPath(context, activityId), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseSuspendResume(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ACTIVITY_RESPONSE");
  }
}

export async function saveSuspendResume(
  transport: ApiTransport,
  context: ProjectContext,
  record: SuspendResumeRecord,
  input: SuspendResumeInput,
): Promise<ApiResult<SuspendResumeRecord>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildSuspendResumePayload(record, input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_SUSPEND_DATE");
  }
  if (!transport.patch) return localError("PROGRESS_TRANSPORT_UNAVAILABLE");
  const result = await transport.patch<Record<string, unknown>, unknown>(
    activitiesPath(context, record.activityId),
    payload,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseSuspendResume(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_ACTIVITY_RESPONSE");
  }
}

function historyPath(context: ProjectContext, activityId: string): string {
  return `${activitiesPath(context, activityId)}/progress-history`;
}

function historyText(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error("INVALID_PROGRESS_HISTORY");
  return value;
}

function historyRevision(value: unknown): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1) {
    throw new Error("INVALID_PROGRESS_HISTORY");
  }
  return value;
}

function parseFieldChange(value: unknown): ProgressFieldChange {
  if (!isRecord(value) || typeof value.field !== "string" || !value.field.trim()) {
    throw new Error("INVALID_PROGRESS_HISTORY");
  }
  return {
    field: value.field,
    before: historyText(value.before),
    after: historyText(value.after),
  };
}

function parseFinding(value: unknown): ProgressOutOfSequenceFinding {
  if (
    !isRecord(value) ||
    typeof value.code !== "string" || !value.code.trim() ||
    typeof value.relationship_id !== "string" || !value.relationship_id.trim() ||
    typeof value.predecessor_id !== "string" || !value.predecessor_id.trim() ||
    typeof value.relationship_type !== "string" || !value.relationship_type.trim()
  ) {
    throw new Error("INVALID_PROGRESS_HISTORY");
  }
  return {
    code: value.code,
    relationshipId: value.relationship_id,
    predecessorId: value.predecessor_id,
    relationshipType: value.relationship_type,
  };
}

function parseFindings(value: unknown): readonly ProgressOutOfSequenceFinding[] {
  if (!Array.isArray(value)) throw new Error("INVALID_PROGRESS_HISTORY");
  return value.map((item) => parseFinding(item));
}

function parseHistoryEvent(value: unknown): ProgressHistoryEvent {
  if (!isRecord(value)) throw new Error("INVALID_PROGRESS_HISTORY");
  const sequence = value.out_of_sequence;
  if (
    typeof value.event_id !== "string" || !value.event_id.trim() ||
    typeof value.activity_id !== "string" || !value.activity_id.trim() ||
    typeof value.recorded_at !== "string" || !value.recorded_at.trim() ||
    typeof value.actor_user_id !== "string" || !value.actor_user_id.trim() ||
    !Array.isArray(value.changes) ||
    !isRecord(sequence) ||
    typeof sequence.is_out_of_sequence !== "boolean"
  ) {
    throw new Error("INVALID_PROGRESS_HISTORY");
  }
  return {
    eventId: value.event_id,
    activityId: value.activity_id,
    recordedAt: value.recorded_at,
    actorUserId: value.actor_user_id,
    fromRecordRevision: historyRevision(value.from_record_revision),
    toRecordRevision: historyRevision(value.to_record_revision),
    changes: value.changes.map((item) => parseFieldChange(item)),
    outOfSequence: sequence.is_out_of_sequence,
    findings: parseFindings(sequence.findings),
  };
}

function parseHistoryReview(value: unknown): ProgressHistoryReview | null {
  if (value === null || value === undefined) return null;
  if (
    !isRecord(value) ||
    typeof value.evaluated_event_id !== "string" || !value.evaluated_event_id.trim() ||
    typeof value.is_out_of_sequence !== "boolean"
  ) {
    throw new Error("INVALID_PROGRESS_HISTORY");
  }
  return {
    evaluatedEventId: value.evaluated_event_id,
    isOutOfSequence: value.is_out_of_sequence,
    findings: parseFindings(value.findings),
  };
}

export function parseProgressHistory(value: unknown): ProgressHistory {
  if (
    !isRecord(value) ||
    value.contract_version !== PROGRESS_HISTORY_API_VERSION ||
    value.kind !== "p6_activity_progress_history" ||
    !Array.isArray(value.events) ||
    !Array.isArray(value.percent_complete_trend)
  ) {
    throw new Error("INVALID_PROGRESS_HISTORY");
  }
  return {
    events: value.events.map((item) => parseHistoryEvent(item)),
    trend: value.percent_complete_trend.map((item) => {
      if (!isRecord(item)) throw new Error("INVALID_PROGRESS_HISTORY");
      return {
        toRecordRevision: historyRevision(item.to_record_revision),
        percentComplete: historyText(item.percent_complete),
      };
    }),
    review: parseHistoryReview(value.out_of_sequence_review),
  };
}

export async function loadProgressHistory(
  transport: ApiTransport,
  context: ProjectContext,
  activityId: string,
): Promise<ApiResult<ProgressHistory>> {
  const result = await transport.get<unknown>(historyPath(context, activityId), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseProgressHistory(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_PROGRESS_HISTORY");
  }
}

type PageState = {
  status: "loading" | "loaded" | "error";
  errorCode: string | null;
  activities: readonly ProgressActivity[];
  selectedActivityId: string | null;
  origin: { actualStart: string | null; actualFinish: string | null };
  historyStatus: "idle" | "loading" | "loaded" | "error";
  history: ProgressHistory | null;
  historyError: string | null;
  periodsStatus: "idle" | "loading" | "loaded" | "error";
  periods: readonly FinancialPeriod[];
  periodsError: string | null;
  periodActualsStatus: "idle" | "loading" | "loaded" | "error";
  periodActuals: readonly StoredPeriodActual[];
  periodActualsError: string | null;
  periodDraft: { periodId: string; units: string; cost: string; unit: string; currency: string; note: string };
  periodBusy: boolean;
  periodNotice: { kind: "ok" | "error"; message: string } | null;
  busy: boolean;
  notice: { kind: "ok" | "error"; message: string } | null;
};

function progressFieldLabel(locale: string, field: string): string {
  const base = locale.split("-")[0];
  const labels: Record<string, [string, string]> = {
    percent_complete: ["% Complete", "درصد پیشرفت"],
    actual_start: ["Actual Start", "شروع واقعی"],
    actual_finish: ["Actual Finish", "پایان واقعی"],
    remaining_duration: ["Remaining Duration", "مدت باقی‌مانده"],
    remaining_start: ["Remaining Start", "شروع باقی‌مانده"],
    expected_finish: ["Expected Finish", "پایان پیش‌بینی‌شده"],
    status: ["Status", "وضعیت"],
    status_code: ["Status Code", "کد وضعیت"],
  };
  const entry = labels[field];
  if (!entry) return field;
  return base === "fa" ? entry[1] : entry[0];
}

function findingLabels(findings: readonly ProgressOutOfSequenceFinding[]): string {
  return findings
    .map((finding) => `${finding.code} (${finding.predecessorId})`)
    .join(", ");
}

function statusLabel(locale: string, status: string): string {
  const base = locale.split("-")[0];
  if (base === "fa") {
    if (status === "Not Started") return "شروع‌نشده";
    if (status === "In Progress") return "در حال اجرا";
    if (status === "Completed") return "تکمیل‌شده";
    return status;
  }
  return translateUiString(locale, status) ?? status;
}

function displayValue(value: string | number | null, missing: string): string {
  return value === null || value === "" ? missing : String(value);
}

export function mountWorkspaceProgressPage(host: HTMLElement, options: ProgressPageOptions): void {
  if (host.dataset.progressMounted === "true") return;
  host.dataset.progressMounted = "true";
  const { transport, context, locale, onUpdated } = options;
  const state: PageState = {
    status: "loading",
    errorCode: null,
    activities: [],
    selectedActivityId: null,
    origin: { actualStart: null, actualFinish: null },
    historyStatus: "idle",
    history: null,
    historyError: null,
    periodsStatus: "idle",
    periods: [],
    periodsError: null,
    periodActualsStatus: "idle",
    periodActuals: [],
    periodActualsError: null,
    periodDraft: { periodId: "", units: "", cost: "", unit: "", currency: "", note: "" },
    periodBusy: false,
    periodNotice: null,
    busy: false,
    notice: null,
  };
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const missing = say("Not recorded", "ثبت نشده");
  const selectedActivity = (): ProgressActivity | null =>
    state.activities.find((item) => item.activityId === state.selectedActivityId) ?? null;

  function select(activity: ProgressActivity): void {
    state.selectedActivityId = activity.activityId;
    state.origin = { actualStart: activity.actualStart, actualFinish: activity.actualFinish };
    state.notice = null;
  }

  async function loadHistory(activityId: string | null): Promise<void> {
    if (!activityId) {
      state.historyStatus = "idle";
      state.history = null;
      state.historyError = null;
      render();
      return;
    }
    const selection = state.selectedActivityId;
    state.historyStatus = "loading";
    state.history = null;
    state.historyError = null;
    render();
    const result = await loadProgressHistory(transport, context, activityId);
    // A different row may have been selected while the request was in flight.
    if (state.selectedActivityId !== selection) return;
    if (result.ok) {
      state.historyStatus = "loaded";
      state.history = result.data;
    } else {
      state.historyStatus = "error";
      state.historyError = result.error.code;
    }
    render();
  }

  function renderTrend(history: ProgressHistory): string {
    const points = history.trend
      .map((point) => ({
        revision: point.toRecordRevision,
        value: point.percentComplete === null ? null : Number(point.percentComplete),
      }))
      .filter((point): point is { revision: number; value: number } =>
        point.value !== null && Number.isFinite(point.value),
      );
    if (!points.length) {
      return `<p class="cp-register-notice">${escapeHtml(say("No percent-complete updates recorded yet.", "هنوز به‌روزرسانی درصد پیشرفت ثبت نشده است."))}</p>`;
    }
    const width = 160;
    const height = 40;
    const pad = 3;
    const x = (index: number): number =>
      points.length === 1 ? width / 2 : pad + (index * (width - 2 * pad)) / (points.length - 1);
    const y = (value: number): number =>
      height - pad - (Math.min(100, Math.max(0, value)) / 100) * (height - 2 * pad);
    const coords = points
      .map((point, index) => `${x(index).toFixed(1)},${y(point.value).toFixed(1)}`)
      .join(" ");
    const dots = points
      .map((point, index) => `<circle cx="${x(index).toFixed(1)}" cy="${y(point.value).toFixed(1)}" r="2" />`)
      .join("");
    const labels = points.map((point) => `r${point.revision}: ${point.value}%`).join(" · ");
    return `<div class="cp-progress-trend" data-progress-trend><svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(say("Percent complete trend", "روند درصد پیشرفت"))}"><polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${coords}" />${dots}</svg><span>${escapeHtml(labels)}</span></div>`;
  }

  function renderHistory(): string {
    if (!state.selectedActivityId) {
      return `<p>${escapeHtml(say("Select an activity to review its recorded progress updates.", "برای مرور به‌روزرسانی‌های ثبت‌شده، یک فعالیت را انتخاب کنید."))}</p>`;
    }
    if (state.historyStatus === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading progress history…", "در حال خواندن تاریخچهٔ پیشرفت…"))}</div>`;
    }
    if (state.historyStatus === "error") {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(say("Progress history could not be read", "خواندن تاریخچهٔ پیشرفت ناموفق بود"))} (${escapeHtml(state.historyError ?? "unknown")})</div>`;
    }
    const history = state.history;
    if (!history || history.events.length === 0) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("No progress updates are recorded for this activity yet.", "هنوز به‌روزرسانی پیشرفتی برای این فعالیت ثبت نشده است."))}</div>`;
    }
    const rows = history.events
      .map((event) => {
        const changes = event.changes
          .map((change) =>
            `${escapeHtml(progressFieldLabel(locale, change.field))}: ${escapeHtml(change.before ?? "—")} → ${escapeHtml(change.after ?? "—")}`,
          )
          .join("<br>");
        const sequence = event.outOfSequence
          ? `<span class="cp-progress-sequence-flag" data-progress-sequence="out" title="${escapeHtml(findingLabels(event.findings))}">${escapeHtml(say("Out of sequence", "خارج از توالی"))}</span>`
          : `<span data-progress-sequence="in">${escapeHtml(say("In sequence", "در توالی"))}</span>`;
        return `<tr data-progress-history-row data-event-id="${escapeHtml(event.eventId)}"><td>${event.toRecordRevision}</td><td>${escapeHtml(event.recordedAt)}</td><td>${escapeHtml(event.actorUserId)}</td><td>${changes}</td><td>${sequence}</td></tr>`;
      })
      .join("");
    const review = history.review;
    const reviewLine = review
      ? review.isOutOfSequence
        ? `<p class="cp-calendar-notice" data-progress-sequence-review data-state="warning">${escapeHtml(say("Out of sequence", "خارج از توالی"))}: ${escapeHtml(findingLabels(review.findings))}</p>`
        : `<p class="cp-register-notice" data-progress-sequence-review data-state="ok">${escapeHtml(say("Latest update is in sequence with stored predecessor logic.", "آخرین به‌روزرسانی با منطق پیش‌نیاز ذخیره‌شده در توالی است."))}</p>`
      : "";
    return `${renderTrend(history)}${reviewLine}<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Revision", "ویرایش"))}</th><th>${escapeHtml(say("Recorded", "زمان ثبت"))}</th><th>${escapeHtml(say("Actor", "ثبت‌کننده"))}</th><th>${escapeHtml(say("Changes", "تغییرات"))}</th><th>${escapeHtml(say("Sequence", "توالی"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function periodStatusLabel(status: FinancialPeriod["status"]): string {
    return status === "OPEN" ? say("Open", "باز") : say("Closed", "بسته");
  }

  async function loadPeriods(): Promise<void> {
    state.periodsStatus = "loading";
    state.periodsError = null;
    render();
    const result = await loadFinancialPeriods(transport, context);
    if (result.ok) {
      state.periodsStatus = "loaded";
      state.periods = result.data;
      if (!state.periodDraft.periodId && result.data.length) {
        const preferred = result.data.find((item) => item.status === "OPEN") ?? result.data[0];
        state.periodDraft.periodId = preferred.periodId;
      }
    } else {
      state.periodsStatus = "error";
      state.periodsError = result.error.code;
    }
    render();
  }

  async function loadStoredPeriodActuals(): Promise<void> {
    state.periodActualsStatus = "loading";
    state.periodActualsError = null;
    render();
    const result = await loadPeriodActuals(transport, context);
    if (result.ok) {
      state.periodActualsStatus = "loaded";
      state.periodActuals = result.data;
    } else {
      state.periodActualsStatus = "error";
      state.periodActualsError = result.error.code;
    }
    render();
  }

  function renderPeriodActuals(): string {
    const item = selectedActivity();
    const periods = state.periods;
    const periodOptions = periods
      .map(
        (period) =>
          `<option value="${escapeHtml(period.periodId)}"${period.periodId === state.periodDraft.periodId ? " selected" : ""}>${escapeHtml(`${period.name} · ${period.startDate} – ${period.endDate} · ${periodStatusLabel(period.status)}`)}</option>`,
      )
      .join("");
    const disabled = state.periodBusy || !item || !periods.length || !state.periodDraft.periodId;
    const scopeHint = !item
      ? `<p class="cp-register-notice">${escapeHtml(say("Select an activity from the register above to store its period performance.", "برای ذخیرهٔ عملکرد دوره، یک فعالیت را از فهرست بالا انتخاب کنید."))}</p>`
      : state.periodsStatus === "loading"
        ? `<p class="cp-calendar-empty" role="status">${escapeHtml(say("Reading financial periods…", "در حال خواندن دوره‌های مالی…"))}</p>`
        : state.periodsStatus === "error"
          ? `<p class="cp-calendar-empty" role="alert">${escapeHtml(say("Financial periods could not be read", "خواندن دوره‌های مالی ناموفق بود"))} (${escapeHtml(state.periodsError ?? "unknown")})</p>`
          : !periods.length
            ? `<p class="cp-register-notice">${escapeHtml(say("No financial periods are stored for this project. Add one in Administration › Financial Periods before storing period performance.", "هیچ دورهٔ مالی برای این پروژه ذخیره نشده است. پیش از ذخیرهٔ عملکرد دوره، یکی را در مدیریت › دوره‌های مالی اضافه کنید."))}</p>`
            : "";
    const form = `<form data-period-actual-form class="cp-progress-fields">
      <label>${escapeHtml(say("Activity", "فعالیت"))}<input readonly value="${escapeHtml(item ? `${item.activityId} — ${item.name}` : "")}" placeholder="${escapeHtml(say("Select an activity above", "یک فعالیت را بالا انتخاب کنید"))}"></label>
      <label>${escapeHtml(say("Financial period", "دورهٔ مالی"))}<select name="period-id"${periods.length ? "" : " disabled"}>${periodOptions || `<option value="">${escapeHtml(say("No period stored", "دوره‌ای ذخیره نشده"))}</option>`}</select></label>
      <label>${escapeHtml(say("Actual units", "واحد واقعی"))}<input name="period-units" inputmode="decimal" value="${escapeHtml(state.periodDraft.units)}" placeholder="${escapeHtml(missing)}"></label>
      <label>${escapeHtml(say("Actual cost", "هزینهٔ واقعی"))}<input name="period-cost" inputmode="decimal" value="${escapeHtml(state.periodDraft.cost)}" placeholder="${escapeHtml(missing)}"></label>
      <label>${escapeHtml(say("Unit", "واحد"))}<input name="period-unit" value="${escapeHtml(state.periodDraft.unit)}" placeholder="${escapeHtml(say("optional", "اختیاری"))}"></label>
      <label>${escapeHtml(say("Currency", "ارز"))}<input name="period-currency" value="${escapeHtml(state.periodDraft.currency)}" placeholder="${escapeHtml(say("optional", "اختیاری"))}"></label>
      <label class="cp-expense-note">${escapeHtml(say("Note", "یادداشت"))}<input name="period-note" value="${escapeHtml(state.periodDraft.note)}" placeholder="${escapeHtml(say("optional", "اختیاری"))}"></label>
      <div class="cp-calendar-panel-actions"><button type="submit"${disabled ? " disabled" : ""}>${escapeHtml(say("Store period actual", "ذخیرهٔ واقعی دوره"))}</button><button type="button" data-progress-action="reload-periods"${state.periodBusy ? " disabled" : ""}>${escapeHtml(say("Reload stored periods", "بارگذاری دوبارهٔ دوره‌های ذخیره‌شده"))}</button></div>
    </form>`;
    let stored = "";
    if (state.periodActualsStatus === "loading") {
      stored = `<p class="cp-calendar-empty" role="status">${escapeHtml(say("Reading stored period actuals…", "در حال خواندن واقعی‌های ذخیره‌شدهٔ دوره…"))}</p>`;
    } else if (state.periodActualsStatus === "error") {
      stored = `<p class="cp-calendar-empty" role="alert">${escapeHtml(say("Stored period actuals could not be read", "خواندن واقعی‌های ذخیره‌شدهٔ دوره ناموفق بود"))} (${escapeHtml(state.periodActualsError ?? "unknown")})</p>`;
    } else if (!state.periodActuals.length) {
      stored = `<p class="cp-calendar-empty">${escapeHtml(say("No period performance is stored for this project yet.", "هنوز عملکرد دوره‌ای برای این پروژه ذخیره نشده است."))}</p>`;
    } else {
      const rows = state.periodActuals
        .map(
          (actual) =>
            `<tr data-period-actual-row data-actual-id="${escapeHtml(actual.actualId)}"><td>${escapeHtml(actual.activityId)}</td><td>${escapeHtml(actual.periodId)}</td><td>${escapeHtml(displayValue(actual.actualUnits, missing))}</td><td>${escapeHtml(displayValue(actual.actualCost, missing))}</td><td>${escapeHtml(displayValue(actual.unit, missing))}</td><td>${escapeHtml(displayValue(actual.currency, missing))}</td><td>${escapeHtml(displayValue(actual.note, missing))}</td></tr>`,
        )
        .join("");
      stored = `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Activity", "فعالیت"))}</th><th>${escapeHtml(say("Period", "دوره"))}</th><th>${escapeHtml(say("Actual Units", "واحد واقعی"))}</th><th>${escapeHtml(say("Actual Cost", "هزینهٔ واقعی"))}</th><th>${escapeHtml(say("Unit", "واحد"))}</th><th>${escapeHtml(say("Currency", "ارز"))}</th><th>${escapeHtml(say("Note", "یادداشت"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    }
    return `${scopeHint}${form}${stored}<p class="cp-register-notice">${escapeHtml(say("Stored period actuals are immutable: one record per activity and financial period. A different value for the same pair is rejected rather than overwritten, and this page never recalculates dates, remaining work or cost.", "واقعی‌های ذخیره‌شدهٔ دوره تغییرناپذیرند: یک رکورد برای هر فعالیت و دورهٔ مالی. مقدار متفاوت برای همان جفت به‌جای بازنویسی رد می‌شود و این صفحه هرگز تاریخ‌ها، کار باقی‌مانده یا هزینه را بازمحاسبه نمی‌کند."))}</p>`;
  }

  function renderRegister(): string {
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading activity progress…", "در حال خواندن پیشرفت فعالیت‌ها…"))}</div>`;
    }
    if (state.status === "error") {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(say("Activity progress could not be read", "خواندن پیشرفت فعالیت‌ها ناموفق بود"))} (${escapeHtml(state.errorCode ?? "unknown")})</div>`;
    }
    if (!state.activities.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("No activities are stored for this project.", "هیچ فعالیتی برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = state.activities.map((item) => {
      const active = item.activityId === state.selectedActivityId;
      return `<tr data-progress-row data-activity-id="${escapeHtml(item.activityId)}" tabindex="0" role="button" aria-selected="${active}" class="${active ? "is-selected" : ""}"><td><strong>${escapeHtml(item.activityId)}</strong></td><td>${escapeHtml(item.name)}</td><td>${escapeHtml(statusLabel(locale, item.status))}</td><td>${escapeHtml(displayValue(item.percentComplete, missing))}</td><td>${escapeHtml(displayValue(item.actualStart, missing))}</td><td>${escapeHtml(displayValue(item.actualFinish, missing))}</td><td>${escapeHtml(displayValue(item.remainingDuration, missing))}</td><td>${escapeHtml(String(item.recordRevision))}</td></tr>`;
    }).join("");
    return `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Activity ID", "شناسه فعالیت"))}</th><th>${escapeHtml(say("Activity Name", "نام فعالیت"))}</th><th>${escapeHtml(say("Status", "وضعیت"))}</th><th>${escapeHtml(say("% Complete", "درصد پیشرفت"))}</th><th>${escapeHtml(say("Actual Start", "شروع واقعی"))}</th><th>${escapeHtml(say("Actual Finish", "پایان واقعی"))}</th><th>${escapeHtml(say("Remaining Duration", "مدت باقی‌مانده"))}</th><th>${escapeHtml(say("Revision", "ویرایش"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderEditor(): string {
    const item = selectedActivity();
    if (!item) {
      return `<p>${escapeHtml(say("Select an activity from the register to update its stored progress.", "برای به‌روزرسانی پیشرفت ذخیره‌شده، یک فعالیت را از فهرست انتخاب کنید."))}</p>`;
    }
    const statusOptions = PROGRESS_STATUSES.map((value) =>
      `<option value="${escapeHtml(value)}"${value === item.status ? " selected" : ""}>${escapeHtml(statusLabel(locale, value))}</option>`
    ).join("");
    return `<form data-progress-form class="cp-progress-fields">
      <label>${escapeHtml(say("Activity", "فعالیت"))}<input readonly value="${escapeHtml(`${item.activityId} — ${item.name}`)}"></label>
      <label>${escapeHtml(say("Status", "وضعیت"))}<select name="status">${statusOptions}</select></label>
      <label>${escapeHtml(say("% Complete", "درصد پیشرفت"))}<input name="percent-complete" inputmode="decimal" value="${escapeHtml(item.percentComplete === null ? "" : String(item.percentComplete))}" placeholder="${escapeHtml(missing)}"></label>
      <label>${escapeHtml(say("Actual Start", "شروع واقعی"))}<input name="actual-start" type="date" value="${escapeHtml(item.actualStart ? item.actualStart.slice(0, 10) : "")}"></label>
      <label>${escapeHtml(say("Actual Finish", "پایان واقعی"))}<input name="actual-finish" type="date" value="${escapeHtml(item.actualFinish ? item.actualFinish.slice(0, 10) : "")}"></label>
      <label>${escapeHtml(say("Remaining Duration", "مدت باقی‌مانده"))}<input name="remaining-duration" inputmode="numeric" value="${escapeHtml(item.remainingDuration === null ? "" : String(item.remainingDuration))}" placeholder="${escapeHtml(missing)}"></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save progress", "ذخیره پیشرفت"))}</button><button type="button" data-progress-action="reload" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Reload stored values", "بارگذاری مقادیر ذخیره‌شده"))}</button></div>
    </form>`;
  }

  function render(): void {
    const parkedFocus = captureFocusedControl(); host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Activity Progress", "پیشرفت فعالیت‌ها"))}</strong><div><button type="button" data-progress-action="refresh" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button><button type="button" data-rail-action="activities">${escapeHtml(say("Open Schedule", "بازکردن زمان‌بندی"))}</button></div></div>
      ${renderRegister()}
      <div class="cp-progress-details-grid">
        <section class="cp-register-details"><header><strong>${escapeHtml(say("Progress Details", "جزئیات پیشرفت"))}</strong><span>${escapeHtml(state.selectedActivityId ?? say("No selection", "بدون انتخاب"))}</span></header><div class="cp-register-detail-content">${renderEditor()}</div></section>
        <section class="cp-register-details" data-progress-history><header><strong>${escapeHtml(say("Update History", "تاریخچهٔ به‌روزرسانی"))}</strong><span>${escapeHtml(state.history ? String(state.history.events.length) : say("No selection", "بدون انتخاب"))}</span></header><div class="cp-register-detail-content">${renderHistory()}</div></section>
      </div>
      <section class="cp-register-details cp-period-actuals" data-progress-period-actuals><header><strong>${escapeHtml(say("Stored Period Performance", "عملکرد ذخیره‌شدهٔ دوره"))}</strong><span>${escapeHtml(state.periodActualsStatus === "loaded" ? `${state.periodActuals.length} ${say("stored", "ذخیره‌شده")}` : say("Not read", "خوانده نشده"))}</span></header><div class="cp-register-detail-content">${renderPeriodActuals()}</div></section>
      <p class="cp-register-notice">${escapeHtml(say("Progress values are validated and stored by the shared activity service. Schedule dates are recalculated only by Run Schedule on the Schedule page; this page does not compute dates.", "مقادیر پیشرفت توسط سرویس مشترک فعالیت اعتبارسنجی و ذخیره می‌شوند. تاریخ‌های زمان‌بندی فقط با اجرای زمان‌بندی در صفحهٔ زمان‌بندی بازمحاسبه می‌شوند؛ این صفحه تاریخ محاسبه نمی‌کند."))}</p>
      ${state.periodNotice ? `<p class="cp-calendar-notice" data-period-actual-notice data-state="${state.periodNotice.kind}" role="status">${escapeHtml(state.periodNotice.message)}</p>` : ""}
      ${state.notice ? `<p class="cp-calendar-notice" data-progress-notice data-state="${state.notice.kind}" role="status">${escapeHtml(state.notice.message)}</p>` : ""}`;
    // Keep the selected register row visible after an in-place re-render.
    const activeRow = host.querySelector<HTMLElement>("[data-progress-row].is-selected");
    if (activeRow && typeof activeRow.scrollIntoView === "function") {
      activeRow.scrollIntoView({ block: "nearest" });
    }
    restoreFocusedControl(parkedFocus);
  }

  type ParkedFocus = {
    name: string | null;
    tag: string;
    path: number[];
    start: number | null;
    end: number | null;
  };

  /**
   * Every repaint of this panel replaces host.innerHTML, which detaches whatever held the
   * caret and leaves document.activeElement on <body>. So the commands that park the caret
   * here - Tools > Store Period Performance (main.ts:4108), its Alt+T, O chord, the rail
   * button - lose it again to the first read that returns, and a user mid-entry loses the
   * caret position too. Capture where the caret was before the swap and put it back after:
   * by name when the control has one, otherwise by its child path from host, accepted only
   * when the tag matches so a changed row count cannot move the caret into another control.
   * The Progress unit tests mount this page over a stub host with no document at all, hence
   * the guard rather than a bare activeElement read.
   */
  function captureFocusedControl(): ParkedFocus | null {
    if (typeof document === "undefined") return null;
    const active = document.activeElement;
    if (!active || active.nodeType !== 1 || !host.contains(active)) return null;
    const path: number[] = [];
    let walk: HTMLElement | null = active as HTMLElement;
    while (walk && walk !== host) {
      const parent: HTMLElement | null = walk.parentElement;
      if (!parent) return null;
      path.push(Array.from(parent.children).indexOf(walk));
      walk = parent;
    }
    const field = active as HTMLInputElement;
    const isField = typeof field.setSelectionRange === "function";
    return {
      name: active.getAttribute("name"),
      tag: active.tagName,
      path,
      start: isField && typeof field.selectionStart === "number" ? field.selectionStart : null,
      end: isField && typeof field.selectionEnd === "number" ? field.selectionEnd : null,
    };
  }

  function restoreFocusedControl(parked: ParkedFocus | null): void {
    if (!parked) return;
    let target: HTMLElement | null =
      parked.name && !parked.name.includes('"') ? host.querySelector<HTMLElement>(`[name="${parked.name}"]`) : null;
    if (!target) {
      let node: HTMLElement = host;
      for (let depth = parked.path.length - 1; depth >= 0; depth -= 1) {
        const next = Array.from(node.children)[parked.path[depth]] as HTMLElement | undefined;
        if (!next) return;
        node = next;
      }
      if (node.tagName === parked.tag) target = node;
    }
    if (!target) return;
    target.focus({ preventScroll: true });
    const field = target as HTMLInputElement;
    if (typeof field.setSelectionRange === "function" && parked.start !== null && parked.end !== null) {
      try {
        field.setSelectionRange(parked.start, parked.end);
      } catch {
        // the restored control rejects the range; the caret keeps its default position
      }
    }
  }

  function readForm(form: HTMLFormElement): ProgressInput {
    const read = (name: string): string =>
      form.querySelector<HTMLInputElement | HTMLSelectElement>(`[name="${name}"]`)?.value ?? "";
    return {
      status: read("status"),
      percentComplete: read("percent-complete"),
      actualStart: read("actual-start"),
      actualFinish: read("actual-finish"),
      remainingDuration: read("remaining-duration"),
    };
  }

  function readPeriodDraft(form: HTMLFormElement): PageState["periodDraft"] {
    const read = (name: string): string =>
      form.querySelector<HTMLInputElement | HTMLSelectElement>(`[name="${name}"]`)?.value ?? "";
    return {
      periodId: read("period-id"),
      units: read("period-units"),
      cost: read("period-cost"),
      unit: read("period-unit"),
      currency: read("period-currency"),
      note: read("period-note"),
    };
  }

  async function savePeriodActualForm(form: HTMLFormElement): Promise<void> {
    const item = selectedActivity();
    const draft = readPeriodDraft(form);
    state.periodDraft = draft;
    if (!item) {
      state.periodNotice = {
        kind: "error",
        message: periodActualErrorNotice("PERIOD_ACTUAL_SCOPE_REQUIRED", locale),
      };
      render();
      return;
    }
    const input: PeriodActualInput = {
      activityId: item.activityId,
      periodId: draft.periodId,
      actualUnits: draft.units,
      actualCost: draft.cost,
      unit: draft.unit,
      currency: draft.currency,
      note: draft.note,
    };
    state.periodBusy = true;
    state.periodNotice = null;
    render();
    const result = await savePeriodActual(transport, context, input);
    state.periodBusy = false;
    if (!result.ok) {
      state.periodNotice = { kind: "error", message: periodActualErrorNotice(result.error.code, locale) };
      render();
      return;
    }
    state.periodNotice = {
      kind: "ok",
      message: say(`Period actual stored for ${draft.periodId}.`, `واقعی دوره برای ${draft.periodId} ذخیره شد.`),
    };
    state.periodDraft = { ...draft, units: "", cost: "", note: "" };
    await loadStoredPeriodActuals();
  }

  async function reload(keepSelection: string | null): Promise<void> {
    state.status = "loading";
    render();
    const result = await loadProgressActivities(transport, context);
    if (result.ok) {
      state.status = "loaded";
      state.errorCode = null;
      state.activities = result.data;
      const next = keepSelection
        ? result.data.find((item) => item.activityId === keepSelection) ?? null
        : null;
      if (next) select(next);
      else {
        state.selectedActivityId = null;
        state.origin = { actualStart: null, actualFinish: null };
      }
    } else {
      state.status = "error";
      state.errorCode = result.error.code;
    }
    render();
    void loadHistory(state.selectedActivityId);
  }

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const row = target.closest<HTMLElement>("[data-progress-row]");
    if (row?.dataset.activityId) {
      const activity = state.activities.find((item) => item.activityId === row.dataset.activityId);
      if (activity) {
        select(activity);
        void loadHistory(activity.activityId);
      }
      return;
    }
    const action = target.closest<HTMLElement>("[data-progress-action]")?.dataset.progressAction;
    if (!action) return;
    if (action === "refresh") void reload(state.selectedActivityId);
    if (action === "reload-periods") {
      void loadPeriods();
      void loadStoredPeriodActuals();
    }
    if (action === "reload") {
      const item = selectedActivity();
      if (item) {
        select(item);
        render();
      }
    }
  });

  host.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const target = event.target as HTMLElement;
    const row = target.closest<HTMLElement>("[data-progress-row]");
    if (!row?.dataset.activityId) return;
    event.preventDefault();
    const activity = state.activities.find((item) => item.activityId === row.dataset.activityId);
    if (activity) {
      select(activity);
      void loadHistory(activity.activityId);
    }
  });

  host.addEventListener("submit", (event) => {
    const form = event.target as HTMLFormElement;
    if (form.matches("[data-period-actual-form]")) {
      event.preventDefault();
      if (state.periodBusy) return;
      void savePeriodActualForm(form);
      return;
    }
    if (!form.matches("[data-progress-form]")) return;
    event.preventDefault();
    const item = selectedActivity();
    if (!item || state.busy) return;
    const input = readForm(form);
    void (async () => {
      state.busy = true;
      state.notice = null;
      render();
      try {
        const result = await saveProgress(transport, context, item, input);
        state.busy = false;
        if (!result.ok) {
          state.notice = {
            kind: "error",
            message: `${say("Progress was not saved", "پیشرفت ذخیره نشد")} (${result.error.code})`,
          };
          render();
          return;
        }
        state.notice = { kind: "ok", message: say("Progress saved.", "پیشرفت ذخیره شد.") };
        await reload(result.data.activityId);
        if (onUpdated) await onUpdated(result.data);
      } catch (error) {
        state.busy = false;
        state.notice = {
          kind: "error",
          message: `${say("Progress was not saved", "پیشرفت ذخیره نشد")} (${error instanceof Error ? error.message : "PROGRESS_SAVE_FAILED"})`,
        };
        render();
      }
    })();
  });

  void reload(options.initialActivityId ?? null);
  void loadPeriods();
  void loadStoredPeriodActuals();
}
