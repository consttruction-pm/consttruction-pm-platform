/**
 * Client for the financial-period Earned Value series (Help v26 p.350
 * "Display Actual and Earned Value using Financial Period data").
 *
 * The server composes three stored sources: each financial period's end date
 * times the planned value through the shared EVM core, the stored period actual
 * cost, and one current Earned Value snapshot at the Data Date. Historical
 * per-period Earned Value is not stored, so the payload marks it unavailable
 * and this client never fills it in.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const EVM_PERIOD_SERIES_API_VERSION = "p6-earned-value-period-series.v1";

export type EarnedValuePeriodFact = {
  periodId: string;
  name: string;
  startDate: string;
  endDate: string;
  status: string;
  plannedValue: string;
  periodPlannedValue: string;
  periodActualCost: string;
  cumulativeActualCost: string;
  actualActivityCount: number;
  pvMethod: string;
};

export type EarnedValueUnassignedPeriodActual = {
  periodId: string;
  periodActualCost: string;
  activityCount: number;
};

export type EarnedValuePeriodSeriesSnapshot = {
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

export type EarnedValuePeriodSeriesTotals = {
  storedPeriodActualCost: string;
  unassignedPeriodActualCost: string;
  plannedValue: string;
  earnedValue: string;
  actualCost: string;
  budgetAtCompletion: string | null;
};

export type EarnedValuePeriodSeries = {
  baselineId: string;
  currency: string;
  dataDate: string;
  periodEarnedValueAvailable: false;
  periods: readonly EarnedValuePeriodFact[];
  unassignedPeriodActuals: readonly EarnedValueUnassignedPeriodActual[];
  currentEarnedValue: EarnedValuePeriodSeriesSnapshot;
  totals: EarnedValuePeriodSeriesTotals;
  limitations: readonly string[];
};

/** What the Activity Usage Profile knows about the series for its project. */
export type EarnedValuePeriodSeriesSource = {
  status: "disabled" | "loading" | "loaded" | "error";
  errorCode: string | null;
  series: EarnedValuePeriodSeries | null;
};

export const DISABLED_EVM_PERIOD_SERIES: EarnedValuePeriodSeriesSource = Object.freeze({
  status: "disabled",
  errorCode: null,
  series: null,
});

export type EarnedValuePeriodSeriesInput = {
  baselineId: string;
  dataDate?: string | null;
  currency?: string | null;
};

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
  return value;
}

function requiredCount(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) throw new Error(code);
  return value;
}

function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function parsePeriod(value: unknown): EarnedValuePeriodFact {
  if (!isRecord(value)) throw new Error("INVALID_EVM_PERIOD_SERIES_RECORD");
  return {
    periodId: requiredText(value.period_id, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    name: requiredText(value.name, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    startDate: requiredText(value.start_date, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    endDate: requiredText(value.end_date, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    status: requiredText(value.status, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    plannedValue: requiredText(value.planned_value, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    periodPlannedValue: requiredText(value.period_planned_value, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    periodActualCost: requiredText(value.period_actual_cost, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    cumulativeActualCost: requiredText(value.cumulative_actual_cost, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    actualActivityCount: requiredCount(value.actual_activity_count, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    pvMethod: requiredText(value.pv_method, "INVALID_EVM_PERIOD_SERIES_RECORD"),
  };
}

function parseUnassigned(value: unknown): EarnedValueUnassignedPeriodActual {
  if (!isRecord(value)) throw new Error("INVALID_EVM_PERIOD_SERIES_RECORD");
  return {
    periodId: requiredText(value.period_id, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    periodActualCost: requiredText(value.period_actual_cost, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    activityCount: requiredCount(value.activity_count, "INVALID_EVM_PERIOD_SERIES_RECORD"),
  };
}

function parseSnapshot(value: unknown): EarnedValuePeriodSeriesSnapshot {
  if (!isRecord(value)) throw new Error("INVALID_EVM_PERIOD_SERIES_RESPONSE");
  return {
    plannedValue: requiredText(value.planned_value, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    earnedValue: requiredText(value.earned_value, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    actualCost: requiredText(value.actual_cost, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    costVariance: requiredText(value.cost_variance, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    scheduleVariance: requiredText(value.schedule_variance, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    costPerformanceIndex: optionalText(value.cost_performance_index, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    schedulePerformanceIndex: optionalText(value.schedule_performance_index, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    etcMethod: requiredText(value.etc_method, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    budgetAtCompletion: optionalText(value.budget_at_completion, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    estimateToComplete: requiredText(value.estimate_to_complete, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    estimateAtCompletion: requiredText(value.estimate_at_completion, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    varianceAtCompletion: optionalText(value.variance_at_completion, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    performanceFactor: optionalText(value.performance_factor, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
  };
}

function parseTotals(value: unknown): EarnedValuePeriodSeriesTotals {
  if (!isRecord(value)) throw new Error("INVALID_EVM_PERIOD_SERIES_RESPONSE");
  return {
    storedPeriodActualCost: requiredText(value.stored_period_actual_cost, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    unassignedPeriodActualCost: requiredText(value.unassigned_period_actual_cost, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    plannedValue: requiredText(value.planned_value, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    earnedValue: requiredText(value.earned_value, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    actualCost: requiredText(value.actual_cost, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
    budgetAtCompletion: optionalText(value.budget_at_completion, "INVALID_EVM_PERIOD_SERIES_RESPONSE"),
  };
}

export function parseEarnedValuePeriodSeries(value: unknown): EarnedValuePeriodSeries {
  if (!isRecord(value)) throw new Error("INVALID_EVM_PERIOD_SERIES_RECORD");
  if (value.contract_version !== EVM_PERIOD_SERIES_API_VERSION) {
    throw new Error("INVALID_EVM_PERIOD_SERIES_RESPONSE");
  }
  if (value.kind !== "p6_earned_value_period_series") {
    throw new Error("INVALID_EVM_PERIOD_SERIES_RESPONSE");
  }
  if (value.period_earned_value_available !== false) {
    // The read model serves no historical per-period Earned Value; a payload
    // that claims otherwise is not one this client can display.
    throw new Error("INVALID_EVM_PERIOD_SERIES_RESPONSE");
  }
  if (!Array.isArray(value.periods) || !Array.isArray(value.unassigned_period_actuals) || !Array.isArray(value.limitations)) {
    throw new Error("INVALID_EVM_PERIOD_SERIES_RESPONSE");
  }
  return {
    baselineId: requiredText(value.baseline_id, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    currency: requiredText(value.currency, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    dataDate: requiredText(value.data_date, "INVALID_EVM_PERIOD_SERIES_RECORD"),
    periodEarnedValueAvailable: false,
    periods: value.periods.map((row) => parsePeriod(row)),
    unassignedPeriodActuals: value.unassigned_period_actuals.map((row) => parseUnassigned(row)),
    currentEarnedValue: parseSnapshot(value.current_earned_value),
    totals: parseTotals(value.totals),
    limitations: value.limitations.map((row) => requiredText(row, "INVALID_EVM_PERIOD_SERIES_RESPONSE")),
  };
}

export function buildEarnedValuePeriodSeriesPayload(
  input: EarnedValuePeriodSeriesInput,
): Record<string, unknown> {
  const baselineId = input.baselineId.trim();
  if (!baselineId) throw new Error("BASELINE_REQUIRED");
  const payload: Record<string, unknown> = {
    contract_version: EVM_PERIOD_SERIES_API_VERSION,
    baseline_id: baselineId,
  };
  const dataDate = input.dataDate?.trim() ?? "";
  if (dataDate) {
    if (!isIsoDate(dataDate)) throw new Error("INVALID_DATA_DATE");
    payload.data_date = dataDate;
  }
  const currency = input.currency?.trim() ?? "";
  if (currency) payload.currency = currency;
  return payload;
}

export async function loadEarnedValuePeriodSeries(
  transport: ApiTransport,
  context: ProjectContext,
  input: EarnedValuePeriodSeriesInput,
): Promise<ApiResult<EarnedValuePeriodSeries>> {
  let payload: Record<string, unknown>;
  try {
    payload = buildEarnedValuePeriodSeriesPayload(input);
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EVM_PERIOD_SERIES_REQUEST");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/earned-value/periods`,
    payload,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseEarnedValuePeriodSeries(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_EVM_PERIOD_SERIES_RESPONSE");
  }
}
