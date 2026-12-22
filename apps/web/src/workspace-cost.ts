import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { mountWorkspaceBudgetPanel } from "./workspace-budget.js";
// The Earned Value tab's own wording, shared with the Admin Preferences panel that stores it.
import { EV_CHOICE_LABELS } from "./workspace-administration.js";
import {
  loadCostAccounts,
  loadExpenses,
  type CostAccountRecord,
  type ExpenseRecord,
} from "./workspace-expenses.js";
import { translateUiString } from "./workspace-ui-translations.js";
import {
  loadBaselineSummary,
  assignBaselineRole,
  baselineAssignInput,
  baselineSlotName,
  baselineSlotSubject,
  type BaselineSummary,
  type BaselineRole,
} from "./baseline-maintain.js";
import {
  createBaselineAssignDialogState,
  createBaselineUpdateDialogState,
  createBaselineHistoryDialogState,
  createBaselineMaintainDialogState,
  renderBaselineAssignDialog,
  renderBaselineUpdateDialog,
  renderBaselineHistoryDialog,
  renderBaselineMaintainDialog,
  handleBaselineAssignAction,
  handleBaselineUpdateAction,
  handleBaselineHistoryLoad,
  handleBaselineMaintainAction,
  type BaselineAssignDialogState,
  type BaselineUpdateDialogState,
  type BaselineHistoryDialogState,
  type BaselineMaintainDialogState,
} from "./baseline-dialogs.js";

export const FINANCIAL_PERIOD_API_VERSION = "p6-financial-period-api.v1";
export const BASELINE_API_VERSION = "p6-baseline-api.v1";
export const BASELINE_CAPTURE_API_VERSION = "p6-baseline-capture-api.v1";
export const BASELINE_ACTIVITY_API_VERSION = "p6-baseline-activity-api.v1";
export const EARNED_VALUE_API_VERSION = "p6-earned-value-read-model.v1";
export const SCHEDULE_SETTINGS_API_VERSION = "p6-project-schedule-settings-api.v1";

export const ETC_METHODS = ["REMAINING_COST", "PF_ONE", "PF_CPI", "PF_CPI_SPI", "USER_PF"] as const;
export type EtcMethod = (typeof ETC_METHODS)[number];

/**
 * Ch. 14 printed p. 57 of 187 opens the Earned Value tab of Admin Preferences with "The
 * Earned Value tab enables you to specify default settings for calculating earned value"
 * (`pages.txt:30972`), and the glossary makes that default the answer for an activity whose
 * WBS says nothing: "the method for computing Estimate to Complete depends on the earned-value
 * technique selected for the activity's WBS" (ch. 15, printed p. 6 of 28, `pages.txt:37913-37914`,
 * and the ETC entry at `:37921-37922`). A measurement that names no method is what the tab
 * exists to answer, and the read model resolves one exactly that way
 * (`p6_earned_value_read_model.py:560-567`), so the Cost window needs a choice that names
 * nothing. Empty is that choice: it is omitted from the payload, and the effective method is
 * read back off the answer (`earned_value.py:168`) rather than assumed.
 */
export const EVM_METHOD_PROJECT_DEFAULT = "";
export type EtcMethodChoice = EtcMethod | typeof EVM_METHOD_PROJECT_DEFAULT;
export const EVM_METHOD_CHOICES: readonly string[] = [EVM_METHOD_PROJECT_DEFAULT, ...ETC_METHODS];

/**
 * Help's own wording for one stored method, so the window never paraphrases the guide; a value
 * the guide does not name is passed through untouched rather than dressed in a label this
 * register never read.
 */
export function earnedValueChoiceLabel(
  value: string,
  translate: (en: string, fa: string) => string,
): string {
  const entry = EV_CHOICE_LABELS[value];
  return entry ? translate(entry.en, entry.fa) : value;
}

export const BASELINE_TYPES = ["PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"] as const;
export type BaselineType = (typeof BASELINE_TYPES)[number];

export const PERIOD_STATUSES = ["OPEN", "CLOSED"] as const;

export type FinancialPeriodRecord = {
  periodId: string;
  name: string;
  startDate: string;
  endDate: string;
  status: string;
};

export type BaselineRecord = {
  baselineId: string;
  name: string;
  baselineType: string;
  sourceRevision: number;
  createdAt: string;
};

export type BaselineCaptureInput = {
  baselineId: string;
  name: string;
  baselineType: BaselineType;
  notes: string;
  currency: string;
};

export type EarnedValueResult = {
  baselineId: string;
  dataDate: string;
  currency: string;
  pvMethod: string;
  plannedValue: string;
  earnedValue: string;
  actualCost: string;
  costVariance: string;
  scheduleVariance: string;
  costPerformanceIndex: string | null;
  schedulePerformanceIndex: string | null;
  etcMethod: string;
  budgetAtCompletion: string | null;
  estimateToComplete: string;
  estimateAtCompletion: string;
  varianceAtCompletion: string | null;
  performanceFactor: string | null;
};

export type EarnedValueInput = {
  baselineId: string;
  dataDate: string;
  currency: string;
  etcMethod: string;
  performanceFactor: string;
};

export type FinancialPeriodInput = {
  periodId: string;
  name: string;
  startDate: string;
  endDate: string;
  status: string;
};

export type CostPageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  onNavigate?: (menu: "expenses" | "schedule") => void;
  /** Mirrors the server PROJECT_WRITE gate for the budget register. */
  canWrite: boolean;
  /** Mirrors the server project-admin approval gate for budget changes. */
  canApprove: boolean;
};

type CostState = {
  status: "idle" | "loading" | "loaded";
  expenses: readonly ExpenseRecord[];
  expensesError: string | null;
  accounts: readonly CostAccountRecord[];
  accountsError: string | null;
  periods: readonly FinancialPeriodRecord[];
  periodsStatus: "idle" | "loading" | "loaded" | "error";
  periodsError: string | null;
  baselines: readonly BaselineRecord[];
  baselinesStatus: "idle" | "loading" | "loaded" | "error";
  baselinesError: string | null;
  baselineSummary: BaselineSummary | null;
  baselineSummaryStatus: "idle" | "loading" | "loaded" | "error";
  baselineSummaryError: string | null;
  baselineAssignDialog: BaselineAssignDialogState;
  baselineUpdateDialog: BaselineUpdateDialogState;
  baselineHistoryDialog: BaselineHistoryDialogState;
  baselineMaintainDialog: BaselineMaintainDialogState;
  dataDate: string;
  baselineId: string;
  currency: string;
  etcMethod: EtcMethodChoice;
  performanceFactor: string;
  measuring: boolean;
  measured: EarnedValueResult | null;
  measureError: string | null;
  cashFlowInput: CashFlowInput;
  cashFlow: CashFlowResult | null;
  cashFlowError: string | null;
  cashFlowBusy: boolean;
  periodDraft: FinancialPeriodInput;
  periodMode: "browse" | "create";
  captureMode: "browse" | "create";
  captureDraft: BaselineCaptureInput;
  capturing: boolean;
  busy: boolean;
  notice: { kind: "ok" | "error"; message: string } | null;
};

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

function say(locale: string, en: string, fa: string): string {
  const base = locale.split("-")[0];
  if (base === "fa") return fa;
  if (base === "de" || base === "zh") return translateUiString(locale, en) ?? en;
  return en;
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

function requiredText(value: unknown, code: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(code);
  return value;
}

function optionalText(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error(code);
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function requiredDecimalText(value: unknown, code: string): string {
  if (value === null || value === undefined) throw new Error(code);
  if (typeof value !== "string" && typeof value !== "number") throw new Error(code);
  const trimmed = String(value).trim();
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) throw new Error(code);
  return trimmed;
}

function optionalDecimalText(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  return requiredDecimalText(value, code);
}

function isIsoDate(value: string): boolean {
  if (!ISO_DATE.test(value)) return false;
  const [year, month, day] = value.split("-").map((part) => Number.parseInt(part, 10));
  const parsed = new Date(Date.UTC(year, month - 1, day));
  return (
    parsed.getUTCFullYear() === year &&
    parsed.getUTCMonth() === month - 1 &&
    parsed.getUTCDate() === day
  );
}

function projectPath(context: ProjectContext, suffix: string): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}${suffix}`;
}

export function parseFinancialPeriod(value: unknown): FinancialPeriodRecord {
  if (!isRecord(value)) throw new Error("INVALID_FINANCIAL_PERIOD_RECORD");
  if (value.contract_version !== FINANCIAL_PERIOD_API_VERSION) {
    throw new Error("INVALID_FINANCIAL_PERIOD_RESPONSE");
  }
  if (value.kind !== "p6_financial_period") throw new Error("INVALID_FINANCIAL_PERIOD_RESPONSE");
  const payload = value.financial_period;
  if (!isRecord(payload)) throw new Error("INVALID_FINANCIAL_PERIOD_RESPONSE");
  const periodId = requiredText(payload.period_id, "INVALID_FINANCIAL_PERIOD_RECORD");
  const name = requiredText(payload.name, "INVALID_FINANCIAL_PERIOD_RECORD");
  const startDate = requiredText(payload.start_date, "INVALID_FINANCIAL_PERIOD_RECORD");
  const endDate = requiredText(payload.end_date, "INVALID_FINANCIAL_PERIOD_RECORD");
  const status = requiredText(payload.status, "INVALID_FINANCIAL_PERIOD_RECORD");
  if (status !== "OPEN" && status !== "CLOSED") {
    throw new Error("INVALID_FINANCIAL_PERIOD_RECORD");
  }
  return { periodId, name, startDate, endDate, status };
}

export async function loadFinancialPeriods(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly FinancialPeriodRecord[]>> {
  const result = await transport.get<unknown>(
    projectPath(context, "/p6/financial-periods"),
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== FINANCIAL_PERIOD_API_VERSION ||
    !Array.isArray(payload.financial_periods)
  ) {
    return localError("INVALID_FINANCIAL_PERIOD_LIST");
  }
  try {
    return {
      ok: true,
      data: payload.financial_periods.map((item) => parseFinancialPeriod(item)),
    };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_FINANCIAL_PERIOD_LIST");
  }
}

export function buildFinancialPeriodPayload(input: FinancialPeriodInput): Record<string, unknown> {
  const periodId = input.periodId.trim();
  const name = input.name.trim();
  const startDate = input.startDate.trim();
  const endDate = input.endDate.trim();
  if (!periodId) throw new Error("PERIOD_ID_REQUIRED");
  if (!name) throw new Error("PERIOD_NAME_REQUIRED");
  if (!isIsoDate(startDate)) throw new Error("INVALID_PERIOD_START");
  if (!isIsoDate(endDate)) throw new Error("INVALID_PERIOD_END");
  if (endDate < startDate) throw new Error("PERIOD_END_BEFORE_START");
  if (input.status !== "OPEN" && input.status !== "CLOSED") {
    throw new Error("INVALID_PERIOD_STATUS");
  }
  return {
    period_id: periodId,
    name,
    start_date: startDate,
    end_date: endDate,
    status: input.status,
  };
}

export async function createFinancialPeriod(
  transport: ApiTransport,
  context: ProjectContext,
  input: FinancialPeriodInput,
): Promise<ApiResult<FinancialPeriodRecord>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildFinancialPeriodPayload(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_FINANCIAL_PERIOD");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    projectPath(context, "/p6/financial-periods"),
    payload,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseFinancialPeriod(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_FINANCIAL_PERIOD_RESPONSE");
  }
}

export function parseBaseline(value: unknown): BaselineRecord {
  if (!isRecord(value)) throw new Error("INVALID_BASELINE_RECORD");
  if (value.contract_version !== BASELINE_API_VERSION) throw new Error("INVALID_BASELINE_RESPONSE");
  if (value.kind !== "p6_baseline") throw new Error("INVALID_BASELINE_RESPONSE");
  return parseBaselineMetadata(value.baseline);
}

function parseBaselineMetadata(value: unknown): BaselineRecord {
  if (!isRecord(value)) throw new Error("INVALID_BASELINE_RESPONSE");
  const payload = value;
  const baselineId = requiredText(payload.baseline_id, "INVALID_BASELINE_RECORD");
  const name = requiredText(payload.name, "INVALID_BASELINE_RECORD");
  const baselineType = requiredText(payload.baseline_type, "INVALID_BASELINE_RECORD");
  const createdAt = requiredText(payload.created_at, "INVALID_BASELINE_RECORD");
  const sourceRevision = payload.source_revision;
  if (typeof sourceRevision !== "number" || !Number.isInteger(sourceRevision) || sourceRevision < 0) {
    throw new Error("INVALID_BASELINE_RECORD");
  }
  return { baselineId, name, baselineType, sourceRevision, createdAt };
}

export async function loadBaselines(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly BaselineRecord[]>> {
  const result = await transport.get<unknown>(projectPath(context, "/p6/baselines"), context);
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== BASELINE_API_VERSION ||
    !Array.isArray(payload.baselines)
  ) {
    return localError("INVALID_BASELINE_LIST");
  }
  try {
    return { ok: true, data: payload.baselines.map((item) => parseBaseline(item)) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_BASELINE_LIST");
  }
}

/** One stored baseline activity window, read from the baseline activity endpoint. */
export type BaselineActivityDate = {
  activityId: string;
  plannedStart: string;
  plannedFinish: string;
};

function baselineIsoDate(value: unknown, code: string): string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(Date.parse(value))) {
    throw new Error(code);
  }
  return value;
}

/**
 * Parses the stored baseline windows of one baseline. The browser only
 * projects the dates the server returned; it never derives a window.
 */
export function parseBaselineActivities(value: unknown): readonly BaselineActivityDate[] {
  if (!isRecord(value)) throw new Error("INVALID_BASELINE_ACTIVITY_RESPONSE");
  if (value.contract_version !== BASELINE_ACTIVITY_API_VERSION) throw new Error("INVALID_BASELINE_ACTIVITY_RESPONSE");
  if (value.kind !== "p6_baseline_activity_list" || !Array.isArray(value.activities)) {
    throw new Error("INVALID_BASELINE_ACTIVITY_RESPONSE");
  }
  const rows: BaselineActivityDate[] = [];
  for (const activity of value.activities) {
    if (!isRecord(activity) || typeof activity.activity_id !== "string" || !activity.activity_id) {
      throw new Error("INVALID_BASELINE_ACTIVITY_ROW");
    }
    const plannedStart = baselineIsoDate(activity.planned_start, "INVALID_BASELINE_ACTIVITY_ROW");
    const plannedFinish = baselineIsoDate(activity.planned_finish, "INVALID_BASELINE_ACTIVITY_ROW");
    if (Date.parse(plannedFinish) < Date.parse(plannedStart)) {
      throw new Error("INVALID_BASELINE_ACTIVITY_ROW");
    }
    rows.push({ activityId: activity.activity_id, plannedStart, plannedFinish });
  }
  return rows;
}

export async function loadBaselineActivityDates(
  transport: ApiTransport,
  context: ProjectContext,
  baselineId: string,
): Promise<ApiResult<readonly BaselineActivityDate[]>> {
  if (!baselineId) return localError("BASELINE_ID_REQUIRED");
  const result = await transport.get<unknown>(
    projectPath(context, `/p6/baselines/${encodeURIComponent(baselineId)}/activities`),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseBaselineActivities(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_BASELINE_ACTIVITY_RESPONSE");
  }
}

export function parseScheduleDataDate(value: unknown): string | null {  if (!isRecord(value)) throw new Error("INVALID_SCHEDULE_SETTINGS_RECORD");
  if (value.contract_version !== SCHEDULE_SETTINGS_API_VERSION) {
    throw new Error("INVALID_SCHEDULE_SETTINGS_RESPONSE");
  }
  if (value.kind !== "project_schedule_settings") {
    throw new Error("INVALID_SCHEDULE_SETTINGS_RESPONSE");
  }
  if (!isRecord(value.schedule_options)) return null;
  const raw = value.schedule_options.data_date;
  if (raw === null || raw === undefined) return null;
  if (typeof raw !== "string" || !isIsoDate(raw)) {
    throw new Error("INVALID_SCHEDULE_DATA_DATE");
  }
  return raw;
}

export async function loadScheduleDataDate(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<string | null>> {
  const result = await transport.get<unknown>(
    projectPath(context, "/p6/schedule/settings"),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseScheduleDataDate(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_SCHEDULE_SETTINGS_RESPONSE");
  }
}

export function parseEarnedValue(value: unknown): EarnedValueResult {
  if (!isRecord(value)) throw new Error("INVALID_EARNED_VALUE_RECORD");
  if (value.contract_version !== EARNED_VALUE_API_VERSION) {
    throw new Error("INVALID_EARNED_VALUE_RESPONSE");
  }
  if (value.kind !== "p6_earned_value_read_model") {
    throw new Error("INVALID_EARNED_VALUE_RESPONSE");
  }
  const earned = value.earned_value;
  if (!isRecord(earned)) throw new Error("INVALID_EARNED_VALUE_RESPONSE");
  return {
    baselineId: requiredText(value.baseline_id, "INVALID_EARNED_VALUE_RECORD"),
    dataDate: requiredText(value.data_date, "INVALID_EARNED_VALUE_RECORD"),
    currency: requiredText(value.currency, "INVALID_EARNED_VALUE_RECORD"),
    pvMethod: requiredText(value.pv_method, "INVALID_EARNED_VALUE_RECORD"),
    plannedValue: requiredDecimalText(earned.planned_value, "INVALID_EARNED_VALUE_RECORD"),
    earnedValue: requiredDecimalText(earned.earned_value, "INVALID_EARNED_VALUE_RECORD"),
    actualCost: requiredDecimalText(earned.actual_cost, "INVALID_EARNED_VALUE_RECORD"),
    costVariance: requiredDecimalText(earned.cost_variance, "INVALID_EARNED_VALUE_RECORD"),
    scheduleVariance: requiredDecimalText(earned.schedule_variance, "INVALID_EARNED_VALUE_RECORD"),
    costPerformanceIndex: optionalDecimalText(
      earned.cost_performance_index,
      "INVALID_EARNED_VALUE_RECORD",
    ),
    schedulePerformanceIndex: optionalDecimalText(
      earned.schedule_performance_index,
      "INVALID_EARNED_VALUE_RECORD",
    ),
    etcMethod: requiredText(earned.etc_method, "INVALID_EARNED_VALUE_RECORD"),
    budgetAtCompletion: optionalDecimalText(
      earned.budget_at_completion,
      "INVALID_EARNED_VALUE_RECORD",
    ),
    estimateToComplete: requiredDecimalText(
      earned.estimate_to_complete,
      "INVALID_EARNED_VALUE_RECORD",
    ),
    estimateAtCompletion: requiredDecimalText(
      earned.estimate_at_completion,
      "INVALID_EARNED_VALUE_RECORD",
    ),
    varianceAtCompletion: optionalDecimalText(
      earned.variance_at_completion,
      "INVALID_EARNED_VALUE_RECORD",
    ),
    performanceFactor: optionalDecimalText(
      earned.performance_factor,
      "INVALID_EARNED_VALUE_RECORD",
    ),
  };
}

export function buildEarnedValuePayload(input: EarnedValueInput): Record<string, unknown> {
  const baselineId = input.baselineId.trim();
  const dataDate = input.dataDate.trim();
  const currency = input.currency.trim();
  if (!baselineId) throw new Error("BASELINE_REQUIRED");
  if (!dataDate) throw new Error("DATA_DATE_REQUIRED");
  if (!isIsoDate(dataDate)) throw new Error("INVALID_DATA_DATE");
  if (!currency) throw new Error("CURRENCY_REQUIRED");
  if (
    input.etcMethod !== EVM_METHOD_PROJECT_DEFAULT &&
    !ETC_METHODS.includes(input.etcMethod as EtcMethod)
  ) {
    throw new Error("INVALID_ETC_METHOD");
  }
  const payload: Record<string, unknown> = {
    contract_version: EARNED_VALUE_API_VERSION,
    baseline_id: baselineId,
    data_date: dataDate,
    currency,
  };
  // Naming nothing is the choice that lets the Earned Value tab answer, so the key stays out of
  // the request; an empty string is refused by the route's own guard
  // (`project_lifecycle_routes.py:12071-12074`, `EVM_ETC_METHOD_INVALID`).
  if (input.etcMethod !== EVM_METHOD_PROJECT_DEFAULT) {
    payload.etc_method = input.etcMethod;
  }
  if (input.etcMethod === "USER_PF") {
    const factor = input.performanceFactor.trim();
    if (!factor) throw new Error("PERFORMANCE_FACTOR_REQUIRED");
    if (!/^\d+(\.\d+)?$/.test(factor) || Number(factor) <= 0) {
      throw new Error("INVALID_PERFORMANCE_FACTOR");
    }
    payload.performance_factor = factor;
  }
  return payload;
}

export async function measureEarnedValue(
  transport: ApiTransport,
  context: ProjectContext,
  input: EarnedValueInput,
): Promise<ApiResult<EarnedValueResult>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildEarnedValuePayload(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EARNED_VALUE_REQUEST");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    projectPath(context, "/p6/earned-value"),
    payload,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseEarnedValue(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EARNED_VALUE_RESPONSE");
  }
}

export const CASH_FLOW_API_VERSION = "p6-cash-flow-read-model.v1";
export const CASH_FLOW_GRANULARITIES = ["MONTH"] as const;
export const CASH_FLOW_GROUP_BYS = ["NONE", "WBS", "ACTIVITY"] as const;
export type CashFlowGroupBy = (typeof CASH_FLOW_GROUP_BYS)[number];

export type CashFlowPeriod = { periodStart: string; periodEnd: string };

export type CashFlowBucket = CashFlowPeriod & { planned: string; actual: string };

export type CashFlowRow = {
  groupKey: string | null;
  currency: string;
  expenseCount: number;
  plannedTotal: string;
  actualTotal: string;
  buckets: readonly CashFlowBucket[];
};

export type CashFlowResult = {
  fromDate: string;
  toDate: string;
  currency: string;
  granularity: string;
  groupBy: CashFlowGroupBy;
  periods: readonly CashFlowPeriod[];
  rows: readonly CashFlowRow[];
  plannedTotal: string;
  actualTotal: string;
  expenseCount: number;
  unattributedExpenseCount: number;
  unattributedPlanned: string;
  unattributedActual: string;
  outOfRangeExpenseCount: number;
  otherCurrencyExpenseCount: number;
};

export type CashFlowInput = {
  fromDate: string;
  toDate: string;
  currency: string;
  granularity: string;
  groupBy: string;
};

function requiredCount(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new Error(code);
  }
  return value;
}

function parseCashFlowPeriod(value: unknown): CashFlowPeriod {
  if (!isRecord(value)) throw new Error("INVALID_CASH_FLOW_PERIOD");
  return {
    periodStart: baselineIsoDate(value.period_start, "INVALID_CASH_FLOW_PERIOD"),
    periodEnd: baselineIsoDate(value.period_end, "INVALID_CASH_FLOW_PERIOD"),
  };
}

function parseCashFlowRow(value: unknown, periodCount: number): CashFlowRow {
  if (!isRecord(value) || !Array.isArray(value.buckets)) {
    throw new Error("INVALID_CASH_FLOW_ROW");
  }
  if (value.buckets.length !== periodCount) {
    throw new Error("INVALID_CASH_FLOW_ROW");
  }
  const buckets = value.buckets.map((bucket): CashFlowBucket => {
    if (!isRecord(bucket)) throw new Error("INVALID_CASH_FLOW_ROW");
    return {
      periodStart: baselineIsoDate(bucket.period_start, "INVALID_CASH_FLOW_ROW"),
      periodEnd: baselineIsoDate(bucket.period_end, "INVALID_CASH_FLOW_ROW"),
      planned: requiredDecimalText(bucket.planned, "INVALID_CASH_FLOW_ROW"),
      actual: requiredDecimalText(bucket.actual, "INVALID_CASH_FLOW_ROW"),
    };
  });
  const groupKey = value.group_key;
  if (groupKey !== null && (typeof groupKey !== "string" || !groupKey.trim())) {
    throw new Error("INVALID_CASH_FLOW_ROW");
  }
  return {
    groupKey: groupKey as string | null,
    currency: requiredText(value.currency, "INVALID_CASH_FLOW_ROW"),
    expenseCount: requiredCount(value.expense_count, "INVALID_CASH_FLOW_ROW"),
    plannedTotal: requiredDecimalText(value.planned_total, "INVALID_CASH_FLOW_ROW"),
    actualTotal: requiredDecimalText(value.actual_total, "INVALID_CASH_FLOW_ROW"),
    buckets,
  };
}

/** Parses the server-computed cash-flow projection. It never sums or converts. */
export function parseCashFlow(value: unknown): CashFlowResult {
  if (!isRecord(value)) throw new Error("INVALID_CASH_FLOW_RESPONSE");
  if (value.contract_version !== CASH_FLOW_API_VERSION) {
    throw new Error("INVALID_CASH_FLOW_RESPONSE");
  }
  if (value.kind !== "p6_cash_flow_read_model") {
    throw new Error("INVALID_CASH_FLOW_RESPONSE");
  }
  const query = value.query;
  if (!isRecord(query) || !Array.isArray(value.periods) || !Array.isArray(value.rows)) {
    throw new Error("INVALID_CASH_FLOW_RESPONSE");
  }
  const granularity = requiredText(query.granularity, "INVALID_CASH_FLOW_RESPONSE");
  if (granularity !== "MONTH") throw new Error("INVALID_CASH_FLOW_RESPONSE");
  const groupBy = requiredText(query.group_by, "INVALID_CASH_FLOW_RESPONSE");
  if (!(CASH_FLOW_GROUP_BYS as readonly string[]).includes(groupBy)) {
    throw new Error("INVALID_CASH_FLOW_RESPONSE");
  }
  const periods = value.periods.map((period) => parseCashFlowPeriod(period));
  return {
    fromDate: baselineIsoDate(query.from_date, "INVALID_CASH_FLOW_RESPONSE"),
    toDate: baselineIsoDate(query.to_date, "INVALID_CASH_FLOW_RESPONSE"),
    currency: requiredText(query.currency, "INVALID_CASH_FLOW_RESPONSE"),
    granularity,
    groupBy: groupBy as CashFlowGroupBy,
    periods,
    rows: value.rows.map((row) => parseCashFlowRow(row, periods.length)),
    plannedTotal: requiredDecimalText(value.planned_total, "INVALID_CASH_FLOW_RESPONSE"),
    actualTotal: requiredDecimalText(value.actual_total, "INVALID_CASH_FLOW_RESPONSE"),
    expenseCount: requiredCount(value.expense_count, "INVALID_CASH_FLOW_RESPONSE"),
    unattributedExpenseCount: requiredCount(
      value.unattributed_expense_count,
      "INVALID_CASH_FLOW_RESPONSE",
    ),
    unattributedPlanned: requiredDecimalText(
      value.unattributed_planned,
      "INVALID_CASH_FLOW_RESPONSE",
    ),
    unattributedActual: requiredDecimalText(
      value.unattributed_actual,
      "INVALID_CASH_FLOW_RESPONSE",
    ),
    outOfRangeExpenseCount: requiredCount(
      value.out_of_range_expense_count,
      "INVALID_CASH_FLOW_RESPONSE",
    ),
    otherCurrencyExpenseCount: requiredCount(
      value.other_currency_expense_count,
      "INVALID_CASH_FLOW_RESPONSE",
    ),
  };
}

/** Builds only the report window; every amount stays server-computed. */
export function buildCashFlowQuery(input: CashFlowInput): string {
  const fromDate = input.fromDate.trim();
  const toDate = input.toDate.trim();
  const currency = input.currency.trim();
  if (!isIsoDate(fromDate)) throw new Error("INVALID_CASH_FLOW_FROM");
  if (!isIsoDate(toDate)) throw new Error("INVALID_CASH_FLOW_TO");
  if (toDate < fromDate) throw new Error("CASH_FLOW_RANGE_INVALID");
  if (!/^[A-Z]{3}$/.test(currency)) throw new Error("INVALID_CASH_FLOW_CURRENCY");
  if (!(CASH_FLOW_GRANULARITIES as readonly string[]).includes(input.granularity)) {
    throw new Error("INVALID_CASH_FLOW_GRANULARITY");
  }
  if (!(CASH_FLOW_GROUP_BYS as readonly string[]).includes(input.groupBy)) {
    throw new Error("INVALID_CASH_FLOW_GROUP_BY");
  }
  const params = new URLSearchParams({
    from_date: fromDate,
    to_date: toDate,
    currency,
    granularity: input.granularity,
    group_by: input.groupBy,
  });
  return params.toString();
}

export async function loadCashFlow(
  transport: ApiTransport,
  context: ProjectContext,
  input: CashFlowInput,
): Promise<ApiResult<CashFlowResult>> {
  let query: string;
  try {
    query = buildCashFlowQuery(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_CASH_FLOW_REQUEST");
  }
  const result = await transport.get<unknown>(
    projectPath(context, `/cost/cash-flow?${query}`),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCashFlow(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_CASH_FLOW_RESPONSE");
  }
}

function emptyCashFlowInput(): CashFlowInput {
  return { fromDate: "", toDate: "", currency: "", granularity: "MONTH", groupBy: "NONE" };
}

function emptyPeriodDraft(): FinancialPeriodInput {
  return { periodId: "", name: "", startDate: "", endDate: "", status: "OPEN" };
}

function emptyCaptureDraft(): BaselineCaptureInput {
  return { baselineId: "", name: "", baselineType: "PRIMARY", notes: "", currency: "" };
}

export function buildBaselineCapturePayload(
  input: BaselineCaptureInput,
  expectedRevision: number,
): Record<string, unknown> {
  const baselineId = input.baselineId.trim();
  const name = input.name.trim();
  if (!baselineId) throw new Error("BASELINE_ID_REQUIRED");
  if (!name) throw new Error("BASELINE_NAME_REQUIRED");
  if (!BASELINE_TYPES.includes(input.baselineType)) throw new Error("INVALID_BASELINE_TYPE");
  if (!Number.isInteger(expectedRevision) || expectedRevision < 0) {
    throw new Error("INVALID_EXPECTED_REVISION");
  }
  const payload: Record<string, unknown> = {
    contract_version: BASELINE_CAPTURE_API_VERSION,
    expected_revision: expectedRevision,
    baseline_id: baselineId,
    name,
    baseline_type: input.baselineType,
  };
  const notes = input.notes.trim();
  if (notes) payload.notes = notes;
  const currency = input.currency.trim();
  if (currency) payload.currency = currency;
  return payload;
}

export async function captureBaseline(
  transport: ApiTransport,
  context: ProjectContext,
  input: BaselineCaptureInput,
): Promise<ApiResult<BaselineRecord>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildBaselineCapturePayload(input, context.revision);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_BASELINE_CAPTURE");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    projectPath(context, "/p6/baselines/capture"),
    payload,
    context,
  );
  if (!result.ok) return result;
  try {
    const value = result.data;
    if (
      !isRecord(value) ||
      value.contract_version !== BASELINE_CAPTURE_API_VERSION ||
      value.kind !== "p6_baseline_capture"
    ) {
      throw new Error("INVALID_BASELINE_CAPTURE_RESPONSE");
    }
    return { ok: true, data: parseBaselineMetadata(value.baseline) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_BASELINE_CAPTURE_RESPONSE");
  }
}

/** Read-only Cost overview bound to the authoritative cost and EVM read models. */
export function mountWorkspaceCostPage(host: HTMLElement, options: CostPageOptions): void {
  if (host.dataset.costMounted === "true") return;
  host.dataset.costMounted = "true";

  const { transport, context, locale, onNavigate, canWrite, canApprove } = options;
  const state: CostState = {
    status: "idle",
    expenses: [],
    expensesError: null,
    accounts: [],
    accountsError: null,
    periods: [],
    periodsStatus: "idle",
    periodsError: null,
    baselines: [],
    baselinesStatus: "idle",
    baselinesError: null,
    baselineSummary: null,
    baselineSummaryStatus: "idle",
    baselineSummaryError: null,
    baselineAssignDialog: createBaselineAssignDialogState(),
    baselineUpdateDialog: createBaselineUpdateDialogState(),
    baselineHistoryDialog: createBaselineHistoryDialogState(),
    baselineMaintainDialog: createBaselineMaintainDialogState(),
    dataDate: "",
    baselineId: "",
    currency: "",
    etcMethod: EVM_METHOD_PROJECT_DEFAULT,
    performanceFactor: "",
    measuring: false,
    measured: null,
    measureError: null,
    cashFlowInput: emptyCashFlowInput(),
    cashFlow: null,
    cashFlowError: null,
    cashFlowBusy: false,
    periodDraft: emptyPeriodDraft(),
    periodMode: "browse",
    captureMode: "browse",
    captureDraft: emptyCaptureDraft(),
    capturing: false,
    busy: false,
    notice: null,
  };

  const t = (en: string, fa: string): string => say(locale, en, fa);

  function currencyOptions(): string[] {
    return [...new Set(state.expenses.map((item) => item.currency).filter((value): value is string => Boolean(value)))].sort();
  }

  function selectedBaseline(): BaselineRecord | null {
    return state.baselines.find((item) => item.baselineId === state.baselineId) ?? null;
  }

  function renderExpenses(): string {
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(t("Reading stored expenses…", "در حال خواندن هزینه‌های ذخیره‌شده…"))}</div>`;
    }
    if (state.expensesError) {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(t("Expenses could not be read", "خواندن هزینه‌ها ناموفق بود"))} (${escapeHtml(state.expensesError)})</div>`;
    }
    if (!state.expenses.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(t("No expenses are stored for this project.", "هیچ هزینه‌ای برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = state.expenses.map((item) => `<tr><td><strong>${escapeHtml(item.expenseId)}</strong></td><td>${escapeHtml(item.name)}</td><td>${escapeHtml(item.category)}</td><td>${escapeHtml(item.activityId ?? "—")}</td><td>${escapeHtml(item.expenseDate ?? "—")}</td><td>${escapeHtml(item.plannedCost ?? "—")}</td><td>${escapeHtml(item.actualCost ?? "—")}</td><td>${escapeHtml(item.remainingCost ?? "—")}</td><td>${escapeHtml(item.currency ?? "—")}</td></tr>`).join("");
    return `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(t("Expense ID", "شناسه هزینه"))}</th><th>${escapeHtml(t("Name", "نام"))}</th><th>${escapeHtml(t("Category", "دسته"))}</th><th>${escapeHtml(t("Activity", "فعالیت"))}</th><th>${escapeHtml(t("Expense Date", "تاریخ هزینه"))}</th><th>${escapeHtml(t("Planned", "برنامه‌ای"))}</th><th>${escapeHtml(t("Actual", "واقعی"))}</th><th>${escapeHtml(t("Remaining", "باقی‌مانده"))}</th><th>${escapeHtml(t("Currency", "ارز"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderAccounts(): string {
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(t("Reading cost accounts…", "در حال خواندن حساب‌های هزینه…"))}</div>`;
    }
    if (state.accountsError) {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(t("Cost accounts could not be read", "خواندن حساب‌های هزینه ناموفق بود"))} (${escapeHtml(state.accountsError)})</div>`;
    }
    if (!state.accounts.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(t("No cost accounts are stored for this project.", "هیچ حساب هزینه‌ای برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = state.accounts.map((item) => `<tr><td><strong>${escapeHtml(item.accountId)}</strong></td><td>${escapeHtml(item.name)}</td><td>${escapeHtml(item.parentAccountId ?? "—")}</td><td>${escapeHtml(item.description ?? "—")}</td></tr>`).join("");
    return `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(t("Account ID", "شناسه حساب"))}</th><th>${escapeHtml(t("Account Name", "نام حساب"))}</th><th>${escapeHtml(t("Parent Account", "حساب والد"))}</th><th>${escapeHtml(t("Description", "شرح"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderPeriodForm(): string {
    const draft = state.periodDraft;
    return `<form data-cost-period-form class="cp-expense-fields">
      <label>${escapeHtml(t("Period ID", "شناسه دوره"))}<input name="period-id" value="${escapeHtml(draft.periodId)}" required></label>
      <label>${escapeHtml(t("Period Name", "نام دوره"))}<input name="period-name" value="${escapeHtml(draft.name)}" required></label>
      <label>${escapeHtml(t("Start Date", "تاریخ شروع"))}<input name="period-start" type="date" value="${escapeHtml(draft.startDate)}" required></label>
      <label>${escapeHtml(t("End Date", "تاریخ پایان"))}<input name="period-end" type="date" value="${escapeHtml(draft.endDate)}" required></label>
      <label>${escapeHtml(t("Status", "وضعیت"))}<select name="period-status">${PERIOD_STATUSES.map((status) => `<option value="${status}" ${draft.status === status ? "selected" : ""}>${escapeHtml(status === "OPEN" ? t("Open", "باز") : t("Closed", "بسته"))}</option>`).join("")}</select></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(t("Create financial period", "ایجاد دورهٔ مالی"))}</button><button type="button" data-cost-period-action="cancel">${escapeHtml(t("Cancel", "لغو"))}</button></div>
    </form>`;
  }

  function renderPeriods(): string {
    if (state.periodsStatus === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(t("Reading financial periods…", "در حال خواندن دوره‌های مالی…"))}</div>`;
    }
    if (state.periodsError) {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(t("Financial periods could not be read", "خواندن دوره‌های مالی ناموفق بود"))} (${escapeHtml(state.periodsError)})</div>`;
    }
    if (state.periodMode === "create") return renderPeriodForm();
    if (!state.periods.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(t("No financial periods are stored for this project.", "هیچ دورهٔ مالی برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = state.periods.map((item) => `<tr><td><strong>${escapeHtml(item.periodId)}</strong></td><td>${escapeHtml(item.name)}</td><td>${escapeHtml(item.startDate)}</td><td>${escapeHtml(item.endDate)}</td><td>${escapeHtml(item.status)}</td></tr>`).join("");
    return `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(t("Period ID", "شناسه دوره"))}</th><th>${escapeHtml(t("Period Name", "نام دوره"))}</th><th>${escapeHtml(t("Start Date", "تاریخ شروع"))}</th><th>${escapeHtml(t("End Date", "تاریخ پایان"))}</th><th>${escapeHtml(t("Status", "وضعیت"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderBaselineSummary(): string {
    if (state.baselineSummaryStatus === "loading") {
      return `<div class="cp-calendar-empty">${escapeHtml(t("Loading baseline assignments…", "در حال بارگذاری انتساب خطوط مبنا…"))}</div>`;
    }
    if (state.baselineSummaryStatus === "error" || state.baselineSummaryError) {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(t("Baseline assignments could not be read", "خواندن انتساب خطوط مبنا ناموفق بود"))} (${escapeHtml(state.baselineSummaryError ?? "unknown")})</div>`;
    }
    const summary = state.baselineSummary;
    if (!summary) {
      return `<div class="cp-calendar-empty">${escapeHtml(t("No baseline assignments are stored for this project.", "هیچ انتساب خط مبنایی برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const roleLabel = (role: string): string => {
      const labels: Record<string, [string, string]> = {
        PROJECT: ["Project Baseline", "مبنای پروژه"],
        PRIMARY: ["Primary Baseline", "مبنای اصلی"],
        SECONDARY: ["Secondary Baseline", "مبنای فرعی"],
        TERTIARY: ["Tertiary Baseline", "مبنای سوم"],
      };
      const pair = labels[role] ?? [role, role];
      return t(pair[0], pair[1]);
    };
    const rows = (["PROJECT", "PRIMARY", "SECONDARY", "TERTIARY"] as const)
      .map((role) => {
        const assignment = summary.roles[role];
        const actions = canWrite
          ? `<td>
              <button type="button" data-baseline-dialog-action="open-assign" data-role="${role}" ${state.busy ? "disabled" : ""}>${escapeHtml(t("Assign", "انتساب"))}</button>
              <button type="button" data-baseline-dialog-action="open-history" data-role="${role}" ${state.busy ? "disabled" : ""}>${escapeHtml(t("History", "تاریخچه"))}</button>
            </td>`
          : `<td><button type="button" data-baseline-dialog-action="open-history" data-role="${role}" ${state.busy ? "disabled" : ""}>${escapeHtml(t("History", "تاریخچه"))}</button></td>`;
        if (!assignment) {
          return `<tr><td><strong>${escapeHtml(roleLabel(role))}</strong></td><td colspan="3"><span class="cp-muted">${escapeHtml(t("Not assigned", "انتساب‌نیافته"))}</span></td>${actions}</tr>`;
        }
        const subject = baselineSlotSubject(assignment);
        const label = baselineSlotName(assignment);
        // A live-project slot has no snapshot to print, so the id cell carries the register's dash
        // and the name cell says which choice the field holds (ch. 11 printed p. 11 of 31).
        return `<tr><td><strong>${escapeHtml(roleLabel(role))}</strong></td><td>${escapeHtml(t(subject.en, subject.fa))}</td><td>${escapeHtml(t(label.en, label.fa))}</td><td>${escapeHtml(assignment.assignedAt)}</td>${actions}</tr>`;
      })
      .join("");
    const updateButton = canWrite && state.baselines.length >= 2
      ? `<div class="cp-register-toolbar"><button type="button" data-baseline-dialog-action="open-update" ${state.busy ? "disabled" : ""}>${escapeHtml(t("Update baseline from current schedule", "به‌روزرسانی مبنا از زمان‌بندی جاری"))}</button></div>`
      : "";
    // Help's own command name for the register that deletes: Project > Maintain Baselines. It opens on
    // the stored list rather than the role table, because a snapshot exists whether or not a role names it.
    const maintainButton = canWrite
      ? `<div class="cp-register-toolbar"><button type="button" data-baseline-dialog-action="open-maintain" ${state.busy ? "disabled" : ""}>${escapeHtml(t("Maintain Baselines", "نگهداری مبناها"))}</button></div>`
      : "";
    return `${maintainButton}${updateButton}<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(t("Role", "نقش"))}</th><th>${escapeHtml(t("Baseline ID", "شناسه مبنا"))}</th><th>${escapeHtml(t("Name", "نام"))}</th><th>${escapeHtml(t("Assigned At", "زمان انتساب"))}</th><th>${escapeHtml(t("Actions", "عملیات"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  /**
   * The measurement panel. Two of its fields name a choice rather than a number, and the two come
   * from different vocabularies, so only one of them is painted in Help's wording. `etc_method`
   * answers ch. 14 printed p. 57's "Technique for computing Estimate To Complete (ETC)" section,
   * so it carries that section's own strings. `pv_method` is not the tab's "When calculating earned
   * value from a baseline use" answer - it names the spread the engine priced the row with, a
   * bucket series, a resource curve, a linear working-day spread or a mix
   * (`scheduling/evm_source.py:39-49`) - and no page prints wording for those, so the stored value
   * is shown as stored.
   */
  function renderEarnedValue(): string {
    const measured = state.measured;
    let result = "";
    if (state.measureError) {
      result = `<div class="cp-calendar-notice" data-cost-evm-notice data-state="error" role="alert">${escapeHtml(t("Earned value was not measured", "ارزش کسب‌شده محاسبه نشد"))} (${escapeHtml(state.measureError)})</div>`;
    } else if (measured) {
      const cell = (label: string, value: string | null): string => `<label>${escapeHtml(label)}<input readonly value="${escapeHtml(value ?? t("Not available", "در دسترس نیست"))}"></label>`;
      result = `<div class="cp-expense-fields" data-cost-evm-result>
        ${cell(t("Baseline", "مبنا"), measured.baselineId)}
        ${cell(t("Data Date", "تاریخ داده"), measured.dataDate)}
        ${cell(t("Currency", "ارز"), measured.currency)}
        ${cell(t("Planned Value", "ارزش برنامه‌ای"), measured.plannedValue)}
        ${cell(t("Earned Value", "ارزش کسب‌شده"), measured.earnedValue)}
        ${cell(t("Actual Cost", "هزینهٔ واقعی"), measured.actualCost)}
        ${cell(t("Cost Variance", "انحراف هزینه"), measured.costVariance)}
        ${cell(t("Schedule Variance", "انحراف زمان‌بندی"), measured.scheduleVariance)}
        ${cell(t("Cost Performance Index", "شاخص عملکرد هزینه"), measured.costPerformanceIndex)}
        ${cell(t("Schedule Performance Index", "شاخص عملکرد زمان‌بندی"), measured.schedulePerformanceIndex)}
        ${cell(t("Budget at Completion", "بودجه در تکمیل"), measured.budgetAtCompletion)}
        ${cell(t("Estimate to Complete", "برآورد تا تکمیل"), measured.estimateToComplete)}
        ${cell(t("Estimate at Completion", "برآورد در تکمیل"), measured.estimateAtCompletion)}
        ${cell(t("Variance at Completion", "انحراف در تکمیل"), measured.varianceAtCompletion)}
        ${cell(t("ETC Method", "روش برآورد تا تکمیل"), earnedValueChoiceLabel(measured.etcMethod, t))}
        ${cell(
          t("Method set by", "تنظیم‌کنندهٔ روش"),
          state.etcMethod === EVM_METHOD_PROJECT_DEFAULT
            ? t("Earned Value tab (Admin Preferences)", "زبانهٔ ارزش کسب‌شده (Admin Preferences)")
            : t("This measurement", "این اندازه‌گیری"),
        )}
        ${cell(t("Performance Factor", "ضریب عملکرد"), measured.performanceFactor)}
        ${cell(t("Planned Value Method", "روش ارزش برنامه‌ای"), measured.pvMethod)}
      </div>`;
    }
    const baselineSelect = state.baselines.length
      ? `<select name="evm-baseline">${state.baselines.map((item) => `<option value="${escapeHtml(item.baselineId)}" ${item.baselineId === state.baselineId ? "selected" : ""}>${escapeHtml(`${item.baselineId} — ${item.name}`)}</option>`).join("")}</select>`
      : `<span class="cp-muted">${escapeHtml(t("No baseline is stored.", "هیچ مبنایی ذخیره نشده است."))}</span>`;
    const currencies = currencyOptions();
    const capturePanel = !canWrite
      ? ""
      : state.captureMode === "create"
        ? `<form data-cost-capture-form class="cp-expense-fields">
      <label>${escapeHtml(t("Baseline ID", "شناسه مبنا"))}<input name="capture-baseline-id" value="${escapeHtml(state.captureDraft.baselineId)}" required></label>
      <label>${escapeHtml(t("Baseline Name", "نام مبنا"))}<input name="capture-name" value="${escapeHtml(state.captureDraft.name)}" required></label>
      <label>${escapeHtml(t("Baseline Type", "نوع مبنا"))}<select name="capture-type">${BASELINE_TYPES.map((type) => `<option value="${type}" ${state.captureDraft.baselineType === type ? "selected" : ""}>${type}</option>`).join("")}</select></label>
      <label>${escapeHtml(t("Currency", "ارز"))}<input name="capture-currency" value="${escapeHtml(state.captureDraft.currency)}" list="cp-cost-currencies" placeholder="${escapeHtml(currencies[0] ?? "")}"></label>
      <label>${escapeHtml(t("Notes", "یادداشت"))}<input name="capture-notes" value="${escapeHtml(state.captureDraft.notes)}"></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.capturing ? "disabled" : ""}>${escapeHtml(t("Capture current schedule", "ثبت زمان‌بندی جاری"))}</button><button type="button" data-cost-capture-action="cancel" ${state.capturing ? "disabled" : ""}>${escapeHtml(t("Cancel", "انصراف"))}</button></div>
    </form>`
        : `<div class="cp-register-toolbar"><span class="cp-muted">${escapeHtml(t("Capture the calculated schedule as an immutable baseline.", "زمان‌بندی محاسبه‌شده را به‌عنوان یک مبنای تغییرناپذیر ثبت کنید."))}</span><button type="button" data-cost-capture-action="new" ${state.busy || state.capturing ? "disabled" : ""}>${escapeHtml(t("Capture baseline", "ثبت مبنا"))}</button></div>`;
    const canMeasure = state.baselines.length > 0 && !state.measuring;
    const datalist = currencies.length
      ? `<datalist id="cp-cost-currencies">${currencies.map((currency) => `<option value="${escapeHtml(currency)}"></option>`).join("")}</datalist>`
      : "";
    return `<form data-cost-evm-form class="cp-expense-fields">
      <label>${escapeHtml(t("Baseline", "مبنا"))}${baselineSelect}</label>
      <label>${escapeHtml(t("Data Date", "تاریخ داده"))}<input name="evm-data-date" type="date" value="${escapeHtml(state.dataDate)}" required></label>
      <label>${escapeHtml(t("Currency", "ارز"))}<input name="evm-currency" value="${escapeHtml(state.currency)}" list="cp-cost-currencies" placeholder="${escapeHtml(currencies[0] ?? "")}" required></label>
      <label>${escapeHtml(t("ETC Method", "روش برآورد تا تکمیل"))}<select name="evm-etc-method">${EVM_METHOD_CHOICES.map((method) => `<option value="${method}" ${state.etcMethod === method ? "selected" : ""}>${escapeHtml(method === EVM_METHOD_PROJECT_DEFAULT ? t("Earned Value tab default", "پیش‌فرض زبانهٔ ارزش کسب‌شده") : earnedValueChoiceLabel(method, t))}</option>`).join("")}</select></label>
      <label>${escapeHtml(t("Performance Factor", "ضریب عملکرد"))}<input name="evm-performance-factor" value="${escapeHtml(state.performanceFactor)}" ${state.etcMethod === "USER_PF" ? "required" : "disabled"} placeholder="${escapeHtml(t("Required for USER_PF", "برای USER_PF لازم است"))}"></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${canMeasure ? "" : "disabled"}>${escapeHtml(t("Measure earned value", "محاسبهٔ ارزش کسب‌شده"))}</button></div>
      ${datalist}
    </form>
    ${capturePanel}
    ${state.baselinesStatus === "loading" ? `<p class="cp-muted">${escapeHtml(t("Reading baselines…", "در حال خواندن مبناها…"))}</p>` : ""}
    ${state.baselinesError ? `<p class="cp-calendar-notice" role="alert">${escapeHtml(t("Baselines could not be read", "خواندن مبناها ناموفق بود"))} (${escapeHtml(state.baselinesError)})</p>` : ""}
    ${!state.baselinesStatus.match(/^(idle|loading)$/) && !state.baselines.length ? `<p class="cp-register-notice">${escapeHtml(t("Earned-value measurement needs a stored baseline with baseline activities. This project has none, so no values are computed or displayed.", "محاسبهٔ ارزش کسب‌شده به یک مبنای ذخیره‌شده با فعالیت‌های مبنا نیاز دارد. این پروژه هیچ مبنایی ندارد؛ بنابراین هیچ مقداری محاسبه یا نمایش داده نمی‌شود."))}</p>` : ""}
    ${result}`;
  }

  function renderCashFlow(): string {
    const draft = state.cashFlowInput;
    const form = `<form data-cost-cash-flow-form class="cp-expense-fields">
      <label>${escapeHtml(t("From", "از"))}<input name="cash-flow-from" type="date" value="${escapeHtml(draft.fromDate)}" required></label>
      <label>${escapeHtml(t("To", "تا"))}<input name="cash-flow-to" type="date" value="${escapeHtml(draft.toDate)}" required></label>
      <label>${escapeHtml(t("Currency", "ارز"))}<input name="cash-flow-currency" value="${escapeHtml(draft.currency)}" list="cp-cost-currencies" required></label>
      <label>${escapeHtml(t("Group by", "گروه‌بندی بر اساس"))}<select name="cash-flow-group-by">${CASH_FLOW_GROUP_BYS.map((value) => `<option value="${value}" ${draft.groupBy === value ? "selected" : ""}>${escapeHtml(value)}</option>`).join("")}</select></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.cashFlowBusy ? "disabled" : ""}>${escapeHtml(t("Load cash flow", "نمایش جریان نقدی"))}</button></div>
    </form>`;
    if (state.cashFlowError) {
      return `${form}<div class="cp-calendar-notice" data-cost-cash-flow-notice data-state="error" role="alert">${escapeHtml(t("Cash flow could not be read", "خواندن جریان نقدی ناموفق بود"))} (${escapeHtml(state.cashFlowError)})</div>`;
    }
    const result = state.cashFlow;
    if (!result) return form;
    const rows: string[] = [];
    for (const row of result.rows) {
      row.buckets.forEach((bucket) => {
        rows.push(`<tr><td>${escapeHtml(bucket.periodStart)}</td><td>${escapeHtml(bucket.periodEnd)}</td><td>${escapeHtml(row.groupKey ?? t("All", "همه"))}</td><td>${escapeHtml(bucket.planned)}</td><td>${escapeHtml(bucket.actual)}</td></tr>`);
      });
      if (!row.buckets.length) {
        rows.push(`<tr><td>—</td><td>—</td><td>${escapeHtml(row.groupKey ?? t("All", "همه"))}</td><td>${escapeHtml(row.plannedTotal)}</td><td>${escapeHtml(row.actualTotal)}</td></tr>`);
      }
    }
    const table = rows.length
      ? `<div class="cp-register-table-wrap"><table data-cost-cash-flow-result><thead><tr><th>${escapeHtml(t("Period Start", "شروع دوره"))}</th><th>${escapeHtml(t("Period End", "پایان دوره"))}</th><th>${escapeHtml(t("Group", "گروه"))}</th><th>${escapeHtml(t("Planned", "برنامه‌ای"))}</th><th>${escapeHtml(t("Actual", "واقعی"))}</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`
      : `<div class="cp-calendar-empty">${escapeHtml(t("No expenses fall in this window and currency.", "هیچ هزینه‌ای در این بازه و ارز قرار نمی‌گیرد."))}</div>`;
    const totals = `<div class="cp-expense-fields" data-cost-cash-flow-totals>
      <label>${escapeHtml(t("Planned Total", "جمع برنامه‌ای"))}<input readonly value="${escapeHtml(result.plannedTotal)}"></label>
      <label>${escapeHtml(t("Actual Total", "جمع واقعی"))}<input readonly value="${escapeHtml(result.actualTotal)}"></label>
      <label>${escapeHtml(t("Expenses in Window", "هزینه‌های در بازه"))}<input readonly value="${escapeHtml(String(result.expenseCount))}"></label>
      <label>${escapeHtml(t("Undated Planned", "برنامه‌ای بدون تاریخ"))}<input readonly value="${escapeHtml(result.unattributedPlanned)}"></label>
      <label>${escapeHtml(t("Undated Actual", "واقعی بدون تاریخ"))}<input readonly value="${escapeHtml(result.unattributedActual)}"></label>
      <label>${escapeHtml(t("Other-currency Expenses", "هزینه‌های ارز دیگر"))}<input readonly value="${escapeHtml(String(result.otherCurrencyExpenseCount))}"></label>
      <label>${escapeHtml(t("Out-of-window Expenses", "هزینه‌های خارج از بازه"))}<input readonly value="${escapeHtml(String(result.outOfRangeExpenseCount))}"></label>
    </div>`;
    return `${form}${table}${totals}`;
  }

  function render(): void {
    const baseline = selectedBaseline();
    host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(t("Cost Overview", "نمای کلی هزینه"))}</strong><div><button type="button" data-cost-action="refresh" ${state.busy ? "disabled" : ""}>${escapeHtml(t("Refresh", "به‌روزرسانی"))}</button><button type="button" data-cost-action="expenses">${escapeHtml(t("Expenses register", "فهرست هزینه‌ها"))}</button><button type="button" data-cost-action="schedule">${escapeHtml(t("Schedule", "زمان‌بندی"))}</button></div></div>
      <p class="cp-register-notice">${escapeHtml(t("Every amount on this page is read from stored expenses, cost accounts, financial periods, baselines and the shared earned-value read model. This page performs no financial or earned-value calculation itself.", "همهٔ مبالغ این صفحه از هزینه‌ها، حساب‌های هزینه، دوره‌های مالی، مبناها و مدل خواندن مشترک ارزش کسب‌شده خوانده می‌شوند. این صفحه خودش هیچ محاسبهٔ مالی یا ارزش کسب‌شده انجام نمی‌دهد."))}</p>
      <section id="cp-cost-overview" class="cp-cost-panel" data-cost-section="earned-value">
        <div class="cp-register-toolbar"><strong>${escapeHtml(t("Earned Value", "ارزش کسب‌شده"))}</strong><span>${escapeHtml(baseline ? `${baseline.baselineId} — ${baseline.name}` : t("No baseline", "بدون مبنا"))}</span></div>
        ${renderEarnedValue()}
      </section>
      <section id="cp-cost-baseline-summary" class="cp-cost-panel" data-cost-section="baseline-summary">
        <div class="cp-register-toolbar"><strong>${escapeHtml(t("Baseline Assignments", "انتساب خطوط مبنا"))}</strong><span>${escapeHtml(t("Project, primary, secondary and tertiary roles", "نقش‌های پروژه، اصلی، فرعی و سوم"))}</span></div>
        ${renderBaselineSummary()}
      </section>
      <section id="cp-cost-cash-flow" class="cp-cost-panel" data-cost-section="cash-flow">
        <div class="cp-register-toolbar"><strong>${escapeHtml(t("Cash Flow", "جریان نقدی"))}</strong><span>${escapeHtml(state.cashFlow ? `${state.cashFlow.fromDate} — ${state.cashFlow.toDate}` : t("Expense timing by month", "زمان‌بندی هزینه به تفکیک ماه"))}</span></div>
        ${renderCashFlow()}
      </section>
      <section id="cp-cost-registers" class="cp-cost-panel" data-cost-section="expenses">
        <div class="cp-register-toolbar"><strong>${escapeHtml(t("Stored Expenses", "هزینه‌های ذخیره‌شده"))}</strong><span>${escapeHtml(String(state.expenses.length))}</span></div>
        ${renderExpenses()}
      </section>
      <section class="cp-cost-panel" data-cost-section="accounts">
        <div class="cp-register-toolbar"><strong>${escapeHtml(t("Cost Accounts", "حساب‌های هزینه"))}</strong><span>${escapeHtml(String(state.accounts.length))}</span></div>
        ${renderAccounts()}
      </section>
      <section class="cp-cost-panel" data-cost-section="periods">
        <div class="cp-register-toolbar"><strong>${escapeHtml(t("Financial Periods", "دوره‌های مالی"))}</strong><div>${state.periodMode === "create" ? "" : `<button type="button" data-cost-period-action="new" ${state.busy ? "disabled" : ""}>${escapeHtml(t("New Financial Period", "دورهٔ مالی جدید"))}</button>`}</div></div>
        ${renderPeriods()}
      </section>
      <section class="cp-cost-panel" data-cost-section="budget">
        <div data-budget-panel></div>
      </section>
      ${state.notice ? `<p class="cp-calendar-notice" data-cost-notice data-state="${state.notice.kind}" role="status">${escapeHtml(state.notice.message)}</p>` : ""}
      ${renderBaselineAssignDialog(locale, state.baselineAssignDialog, state.baselineSummary, state.baselines)}
      ${renderBaselineUpdateDialog(locale, state.baselineUpdateDialog, state.baselines)}
      ${renderBaselineHistoryDialog(locale, state.baselineHistoryDialog)}
      ${renderBaselineMaintainDialog(locale, state.baselineMaintainDialog, state.baselines, state.baselineSummary)}`;
    const budgetHost = host.querySelector<HTMLElement>("[data-budget-panel]");
    if (budgetHost) {
      mountWorkspaceBudgetPanel(budgetHost, {
        transport,
        context,
        locale,
        canWrite,
        canApprove,
      });
    }
  }

  function readEarnedValueInput(form: HTMLFormElement): EarnedValueInput {
    const data = new FormData(form);
    return {
      baselineId: String(data.get("evm-baseline") ?? state.baselineId),
      dataDate: String(data.get("evm-data-date") ?? ""),
      currency: String(data.get("evm-currency") ?? ""),
      etcMethod: String(data.get("evm-etc-method") ?? EVM_METHOD_PROJECT_DEFAULT),
      performanceFactor: String(data.get("evm-performance-factor") ?? ""),
    };
  }

  function readPeriodInput(form: HTMLFormElement): FinancialPeriodInput {
    const data = new FormData(form);
    return {
      periodId: String(data.get("period-id") ?? ""),
      name: String(data.get("period-name") ?? ""),
      startDate: String(data.get("period-start") ?? ""),
      endDate: String(data.get("period-end") ?? ""),
      status: String(data.get("period-status") ?? "OPEN"),
    };
  }

  function readCaptureInput(form: HTMLFormElement): BaselineCaptureInput {
    const data = new FormData(form);
    const type = String(data.get("capture-type") ?? "USER_SELECTED");
    return {
      baselineId: String(data.get("capture-baseline-id") ?? ""),
      name: String(data.get("capture-name") ?? ""),
      baselineType: (BASELINE_TYPES as readonly string[]).includes(type)
        ? (type as BaselineType)
        : "USER_SELECTED",
      notes: String(data.get("capture-notes") ?? ""),
      currency: String(data.get("capture-currency") ?? ""),
    };
  }

  function readCashFlowInput(form: HTMLFormElement): CashFlowInput {
    const data = new FormData(form);
    return {
      fromDate: String(data.get("cash-flow-from") ?? ""),
      toDate: String(data.get("cash-flow-to") ?? ""),
      currency: String(data.get("cash-flow-currency") ?? ""),
      granularity: "MONTH",
      groupBy: String(data.get("cash-flow-group-by") ?? "NONE"),
    };
  }

  async function reloadAll(): Promise<void> {
    state.status = "loading";
    state.periodsStatus = "loading";
    state.baselinesStatus = "loading";
    state.baselineSummaryStatus = "loading";
    state.busy = true;
    state.expensesError = null;
    state.accountsError = null;
    state.periodsError = null;
    state.baselinesError = null;
    state.baselineSummaryError = null;
    render();
    const [expenses, accounts, periods, baselines, dataDate, summary] = await Promise.all([
      loadExpenses(transport, context),
      loadCostAccounts(transport, context),
      loadFinancialPeriods(transport, context),
      loadBaselines(transport, context),
      loadScheduleDataDate(transport, context),
      loadBaselineSummary(transport, context),
    ]);
    state.status = "loaded";
    state.busy = false;
    if (expenses.ok) state.expenses = expenses.data;
    else state.expensesError = expenses.error.code;
    if (accounts.ok) state.accounts = accounts.data;
    else state.accountsError = accounts.error.code;
    if (periods.ok) {
      state.periods = periods.data;
      state.periodsStatus = "loaded";
    } else {
      state.periodsStatus = "error";
      state.periodsError = periods.error.code;
    }
    if (baselines.ok) {
      state.baselines = baselines.data;
      state.baselinesStatus = "loaded";
      if (!state.baselines.some((item) => item.baselineId === state.baselineId)) {
        state.baselineId = state.baselines[0]?.baselineId ?? "";
      }
    } else {
      state.baselinesStatus = "error";
      state.baselinesError = baselines.error.code;
    }
    if (summary.ok) {
      state.baselineSummary = summary.data;
      state.baselineSummaryStatus = "loaded";
    } else {
      state.baselineSummaryStatus = "error";
      state.baselineSummaryError = summary.error.code;
    }
    if (dataDate.ok && dataDate.data) state.dataDate = dataDate.data;
    if (!state.currency) {
      const currencies = currencyOptions();
      if (currencies.length === 1) state.currency = currencies[0];
    }
    if (!state.cashFlowInput.fromDate && state.periods.length) {
      const starts = state.periods.map((item) => item.startDate).sort();
      const ends = state.periods.map((item) => item.endDate).sort();
      state.cashFlowInput.fromDate = starts[0];
      state.cashFlowInput.toDate = ends[ends.length - 1];
    }
    if (!state.cashFlowInput.currency) {
      const currencies = currencyOptions();
      if (currencies.length === 1) state.cashFlowInput.currency = currencies[0];
    }
    render();
  }

  async function handleBaselineAssign(role: BaselineRole, baselineId: string): Promise<void> {
    if (!canWrite || state.busy) return;
    const summary = state.baselineSummary;
    if (!summary) return;
    const expectedRevision = summary.scope.projectRevision;
    const existing = summary.roles[role];
    const replace = existing !== null;
    state.busy = true;
    state.notice = null;
    render();
    const result = await assignBaselineRole(
      transport,
      context,
      baselineAssignInput(role, baselineId, expectedRevision, replace)
    );
    state.busy = false;
    if (!result.ok) {
      state.notice = {
        kind: "error",
        message: `${t("Baseline role was not assigned", "نقش مبنا انتساب نیافت")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.notice = {
      kind: "ok",
      message: t("Baseline role assigned successfully.", "نقش مبنا با موفقیت انتساب یافت."),
    };
    const summaryResult = await loadBaselineSummary(transport, context);
    if (summaryResult.ok) {
      state.baselineSummary = summaryResult.data;
      state.baselineSummaryStatus = "loaded";
      state.baselineSummaryError = null;
    }
    render();
  }

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const action = target.closest<HTMLElement>("[data-cost-action]")?.dataset.costAction;
    if (action === "refresh") {
      void reloadAll();
      return;
    }
    if (action === "expenses") {
      onNavigate?.("expenses");
      return;
    }
    if (action === "schedule") {
      onNavigate?.("schedule");
      return;
    }
    const periodAction = target.closest<HTMLElement>("[data-cost-period-action]")?.dataset.costPeriodAction;
    if (periodAction === "new") {
      state.periodDraft = emptyPeriodDraft();
      state.periodMode = "create";
      render();
      return;
    }
    if (periodAction === "cancel") {
      state.periodDraft = emptyPeriodDraft();
      state.periodMode = "browse";
      render();
      return;
    }
    const captureAction = target.closest<HTMLElement>("[data-cost-capture-action]")?.dataset.costCaptureAction;
    if (captureAction === "new") {
      state.captureDraft = emptyCaptureDraft();
      state.captureDraft.currency = currencyOptions()[0] ?? "";
      state.captureMode = "create";
      render();
      return;
    }
    if (captureAction === "cancel") {
      state.captureDraft = emptyCaptureDraft();
      state.captureMode = "browse";
      render();
      return;
    }
    // Two controls share this attribute: an optional row-level select named
    // [data-baseline-assign-role="<role>"], and the Assign dialog's own footer buttons. The row-level
    // markup is not rendered by any view in this window today, so this branch may only consume the
    // click when that select is actually present. Returning here whenever a [data-role] ancestor is
    // missing - which is the case for every click inside the dialog, since the dialog carries no
    // data-role - swallowed the dialog's Assign and Cancel before the action below could run, and the
    // dialog answered nothing at all.
    const assignAction = target.closest<HTMLElement>("[data-baseline-assign-action]")?.dataset.baselineAssignAction;
    const inlineRole = target.closest<HTMLElement>("[data-role]")?.dataset.role as BaselineRole | undefined;
    const inlineSelect = inlineRole
      ? host.querySelector<HTMLSelectElement>(`[data-baseline-assign-role="${inlineRole}"]`)
      : null;
    if (assignAction === "assign" && inlineRole && inlineSelect?.value) {
      void handleBaselineAssign(inlineRole, inlineSelect.value);
      return;
    }
    const baselineDialogAction = target.closest<HTMLElement>("[data-baseline-dialog-action]")?.dataset.baselineDialogAction;
    if (baselineDialogAction === "open-assign") {
      const role = target.closest<HTMLElement>("[data-role]")?.dataset.role as BaselineRole | undefined;
      if (!role) return;
      state.baselineAssignDialog = { ...state.baselineAssignDialog, open: true, role, selectedBaselineId: "", error: null, success: false };
      render();
      return;
    }
    if (baselineDialogAction === "open-update") {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, open: true };
      render();
      return;
    }
    if (baselineDialogAction === "open-maintain") {
      state.baselineMaintainDialog = { ...createBaselineMaintainDialogState(), open: true };
      render();
      return;
    }
    if (baselineDialogAction === "open-history") {
      const role = target.closest<HTMLElement>("[data-role]")?.dataset.role as BaselineRole | undefined;
      if (!role) return;
      void (async () => {
        state.baselineHistoryDialog = await handleBaselineHistoryLoad(transport, context, state.baselineHistoryDialog, role);
        render();
      })();
      return;
    }
    const assignDialogAction = assignAction;
    if (assignDialogAction) {
      void (async () => {
        const select = host.querySelector<HTMLSelectElement>("[data-baseline-assign-select]");
        const baselineId = select?.value;
        state.baselineAssignDialog = await handleBaselineAssignAction(transport, context, state.baselineAssignDialog, state.baselineSummary, assignDialogAction, baselineId);
        if (state.baselineAssignDialog.success) {
          const summaryResult = await loadBaselineSummary(transport, context);
          if (summaryResult.ok) {
            state.baselineSummary = summaryResult.data;
            state.baselineSummaryStatus = "loaded";
          }
        }
        render();
      })();
      return;
    }
    const maintainDialogAction = target.closest<HTMLElement>("[data-baseline-maintain-action]")?.dataset.baselineMaintainAction;
    if (maintainDialogAction) {
      const row = target.closest<HTMLElement>("[data-baseline-id]")?.dataset.baselineId;
      void (async () => {
        const before = state.baselineMaintainDialog.receipt;
        state.baselineMaintainDialog = await handleBaselineMaintainAction(
          transport,
          context,
          state.baselineMaintainDialog,
          state.baselineSummary,
          maintainDialogAction,
          row,
        );
        if (state.baselineMaintainDialog.receipt && state.baselineMaintainDialog.receipt !== before) {
          // The deleted snapshot is gone from three registers, so the list, the role table and the
          // project revision all come back from the server rather than being patched locally.
          const deleted = state.baselineMaintainDialog.receipt.baselineId;
          await reloadAll();
          state.baselineMaintainDialog = {
            ...state.baselineMaintainDialog,
            open: true,
            receipt: { ...state.baselineMaintainDialog.receipt },
          };
          if (state.baselineId === deleted) state.baselineId = state.baselines[0]?.baselineId ?? "";
        }
        render();
      })();
      return;
    }
    const updateDialogAction = target.closest<HTMLElement>("[data-baseline-update-action]")?.dataset.baselineUpdateAction;
    if (updateDialogAction) {
      void (async () => {
        state.baselineUpdateDialog = await handleBaselineUpdateAction(transport, context, state.baselineUpdateDialog, updateDialogAction);
        render();
      })();
      return;
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    if (target.matches("[data-baseline-assign-select]")) {
      state.baselineAssignDialog = { ...state.baselineAssignDialog, selectedBaselineId: target.value };
      render();
      return;
    }
    if (target.matches("[data-baseline-update-source]")) {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, sourceBaselineId: target.value };
      return;
    }
    if (target.matches("[data-baseline-update-target]")) {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, targetBaselineId: target.value };
      render();
      return;
    }
    if (target.matches("[data-baseline-update-name]")) {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, targetName: target.value };
      return;
    }
    if (target.matches("[data-baseline-update-type]")) {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, baselineType: target.value };
      return;
    }
    if (target.matches("[data-baseline-update-add-new]")) {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, addNewActivities: (target as HTMLInputElement).checked };
      return;
    }
    if (target.matches("[data-baseline-update-remove-missing]")) {
      state.baselineUpdateDialog = { ...state.baselineUpdateDialog, removeMissingActivities: (target as HTMLInputElement).checked };
      return;
    }
    if (target.name === "evm-baseline") {
      state.baselineId = target.value;
      state.measured = null;
      state.measureError = null;
      render();
      return;
    }
    if (target.name === "evm-etc-method") {
      state.etcMethod = target.value as EtcMethodChoice;
      const form = target.closest("form");
      const factor = form?.querySelector<HTMLInputElement>("[name='evm-performance-factor']");
      if (factor) factor.disabled = state.etcMethod !== "USER_PF";
      return;
    }
    if (target.name === "evm-currency") state.currency = target.value;
    if (target.name === "evm-data-date") state.dataDate = target.value;
    if (target.name === "evm-performance-factor") state.performanceFactor = target.value;
  });

  host.addEventListener("submit", (event) => {
    const form = event.target as HTMLFormElement;
    if (form.matches("[data-cost-cash-flow-form]")) {
      event.preventDefault();
      if (state.cashFlowBusy) return;
      const input = readCashFlowInput(form);
      state.cashFlowInput = input;
      void (async () => {
        state.cashFlowBusy = true;
        state.cashFlowError = null;
        render();
        const result = await loadCashFlow(transport, context, input);
        state.cashFlowBusy = false;
        if (!result.ok) {
          state.cashFlowError = result.error.code;
          state.cashFlow = null;
        } else {
          state.cashFlow = result.data;
        }
        render();
      })();
      return;
    }
    if (form.matches("[data-cost-period-form]")) {
      event.preventDefault();
      if (state.busy) return;
      const input = readPeriodInput(form);
      state.periodDraft = input;
      void (async () => {
        state.busy = true;
        state.notice = null;
        render();
        const result = await createFinancialPeriod(transport, context, input);
        state.busy = false;
        if (!result.ok) {
          state.notice = {
            kind: "error",
            message: `${t("Financial period was not created", "دورهٔ مالی ایجاد نشد")} (${result.error.code})`,
          };
          state.periodMode = "create";
          render();
          return;
        }
        state.notice = { kind: "ok", message: t("Financial period created.", "دورهٔ مالی ایجاد شد.") };
        state.periodMode = "browse";
        state.periodDraft = emptyPeriodDraft();
        const periods = await loadFinancialPeriods(transport, context);
        if (periods.ok) {
          state.periods = periods.data;
          state.periodsStatus = "loaded";
          state.periodsError = null;
        }
        render();
      })();
      return;
    }
    if (form.matches("[data-cost-capture-form]")) {
      event.preventDefault();
      if (state.capturing) return;
      const input = readCaptureInput(form);
      state.captureDraft = input;
      void (async () => {
        state.capturing = true;
        state.notice = null;
        render();
        const result = await captureBaseline(transport, context, input);
        state.capturing = false;
        if (!result.ok) {
          state.notice = {
            kind: "error",
            message: `${t("Baseline was not captured", "ثبت مبنا انجام نشد")} (${result.error.code})`,
          };
          state.captureMode = "create";
          render();
          return;
        }
        state.notice = {
          kind: "ok",
          message: t("Baseline captured from the calculated schedule.", "مبنا از زمان‌بندی محاسبه‌شده ثبت شد."),
        };
        state.captureMode = "browse";
        state.captureDraft = emptyCaptureDraft();
        state.baselineId = result.data.baselineId;
        state.measured = null;
        state.measureError = null;
        const baselines = await loadBaselines(transport, context);
        if (baselines.ok) {
          state.baselines = baselines.data;
          state.baselinesStatus = "loaded";
          state.baselinesError = null;
        }
        render();
      })();
      return;
    }
    if (!form.matches("[data-cost-evm-form]")) return;
    event.preventDefault();
    if (state.measuring) return;
    const input = readEarnedValueInput(form);
    state.measuring = true;
    state.measureError = null;
    state.measured = null;
    render();
    void (async () => {
      const result = await measureEarnedValue(transport, context, input);
      state.measuring = false;
      state.baselineId = input.baselineId;
      state.dataDate = input.dataDate;
      state.currency = input.currency;
      state.etcMethod = input.etcMethod as EtcMethodChoice;
      state.performanceFactor = input.performanceFactor;
      if (!result.ok) {
        state.measureError = result.error.code;
      } else {
        state.measured = result.data;
      }
      render();
    })();
  });

  render();
  void reloadAll();
}
