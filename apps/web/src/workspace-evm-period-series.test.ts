import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  EVM_PERIOD_SERIES_API_VERSION,
  buildEarnedValuePeriodSeriesPayload,
  loadEarnedValuePeriodSeries,
  parseEarnedValuePeriodSeries,
} from "./workspace-evm-period-series.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 7 };

function seriesEnvelope(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: EVM_PERIOD_SERIES_API_VERSION,
    kind: "p6_earned_value_period_series",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    baseline_id: "BL-1",
    currency: "USD",
    data_date: "2026-11-03",
    period_earned_value_available: false,
    periods: [
      {
        period_id: "P1",
        name: "Nov 1–4",
        start_date: "2026-11-01",
        end_date: "2026-11-04",
        status: "OPEN",
        planned_value: "400",
        period_planned_value: "400",
        period_actual_cost: "300",
        cumulative_actual_cost: "300",
        actual_activity_count: 1,
        pv_method: "PERCENT_COMPLETE",
      },
      {
        period_id: "P2",
        name: "Nov 5–13",
        start_date: "2026-11-05",
        end_date: "2026-11-13",
        status: "OPEN",
        planned_value: "900",
        period_planned_value: "500",
        period_actual_cost: "500",
        cumulative_actual_cost: "800",
        actual_activity_count: 2,
        pv_method: "PERCENT_COMPLETE",
      },
    ],
    unassigned_period_actuals: [{ period_id: "PX", period_actual_cost: "25", activity_count: 1 }],
    current_earned_value: {
      planned_value: "900",
      earned_value: "450",
      actual_cost: "850",
      cost_variance: "-400",
      schedule_variance: "-450",
      cost_performance_index: "0.5294",
      schedule_performance_index: "0.5",
      etc_method: "REMAINING_COST",
      budget_at_completion: "1500",
      estimate_to_complete: "650",
      estimate_at_completion: "1500",
      variance_at_completion: "0",
      performance_factor: null,
    },
    totals: {
      stored_period_actual_cost: "800",
      unassigned_period_actual_cost: "25",
      planned_value: "900",
      earned_value: "450",
      actual_cost: "850",
      budget_at_completion: "1500",
    },
    limitations: [
      "EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT",
      "PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES",
      "PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END",
      "PERIOD_ACTUAL_COST_EXCLUDES_UNASSIGNED_PERIODS",
    ],
    ...overrides,
  };
}

function transportWith(
  responses: Record<string, ApiResult<unknown>>,
  calls: { gets: { path: string }[]; posts: { path: string; request: unknown }[] },
): ApiTransport {
  return {
    async get(path) {
      calls.gets.push({ path });
      const response = responses[`GET ${path}`];
      if (!response) throw new Error(`unexpected GET ${path}`);
      return response as ApiResult<never>;
    },
    async post(path, request) {
      calls.posts.push({ path, request });
      const response = responses[`POST ${path}`];
      if (!response) throw new Error(`unexpected POST ${path}`);
      return response as ApiResult<never>;
    },
  };
}

test("earned value period series parses the versioned read model", () => {
  const series = parseEarnedValuePeriodSeries(seriesEnvelope());
  assert.equal(series.baselineId, "BL-1");
  assert.equal(series.currency, "USD");
  assert.equal(series.dataDate, "2026-11-03");
  assert.equal(series.periodEarnedValueAvailable, false);
  assert.deepEqual(series.periods.map((row) => row.periodId), ["P1", "P2"]);
  assert.equal(series.periods[1]?.cumulativeActualCost, "800");
  assert.deepEqual(series.unassignedPeriodActuals, [{ periodId: "PX", periodActualCost: "25", activityCount: 1 }]);
  assert.equal(series.currentEarnedValue.earnedValue, "450");
  assert.equal(series.currentEarnedValue.performanceFactor, null);
  assert.equal(series.totals.storedPeriodActualCost, "800");
  assert.equal(series.limitations.length, 4);
});

test("earned value period series refuses payloads that claim a per-period EV", () => {
  assert.throws(
    () => parseEarnedValuePeriodSeries(seriesEnvelope({ period_earned_value_available: true })),
    /INVALID_EVM_PERIOD_SERIES_RESPONSE/,
  );
  assert.throws(
    () => parseEarnedValuePeriodSeries(seriesEnvelope({ contract_version: "p6-earned-value-read-model.v1" })),
    /INVALID_EVM_PERIOD_SERIES_RESPONSE/,
  );
  assert.throws(
    () => parseEarnedValuePeriodSeries(seriesEnvelope({ kind: "something_else" })),
    /INVALID_EVM_PERIOD_SERIES_RESPONSE/,
  );
  assert.throws(
    () => parseEarnedValuePeriodSeries(seriesEnvelope({ periods: [{}] })),
    /INVALID_EVM_PERIOD_SERIES_RECORD/,
  );
  assert.throws(() => parseEarnedValuePeriodSeries(null), /INVALID_EVM_PERIOD_SERIES_RECORD/);
});

test("earned value period series request carries only the baseline and optional selectors", () => {
  assert.deepEqual(buildEarnedValuePeriodSeriesPayload({ baselineId: " BL-1 " }), {
    contract_version: EVM_PERIOD_SERIES_API_VERSION,
    baseline_id: "BL-1",
  });
  assert.deepEqual(
    buildEarnedValuePeriodSeriesPayload({ baselineId: "BL-1", dataDate: "2026-11-03", currency: "USD" }),
    {
      contract_version: EVM_PERIOD_SERIES_API_VERSION,
      baseline_id: "BL-1",
      data_date: "2026-11-03",
      currency: "USD",
    },
  );
  assert.throws(() => buildEarnedValuePeriodSeriesPayload({ baselineId: "  " }), /BASELINE_REQUIRED/);
  assert.throws(() => buildEarnedValuePeriodSeriesPayload({ baselineId: "BL-1", dataDate: "2026-13-01" }), /INVALID_DATA_DATE/);
});

test("earned value period series posts to the project series route", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await loadEarnedValuePeriodSeries(
    transportWith(
      { "POST /api/projects/project-1/p6/earned-value/periods": { ok: true, data: seriesEnvelope() } },
      calls,
    ),
    CONTEXT,
    { baselineId: "BL-1", dataDate: "2026-11-03" },
  );
  assert.ok(result.ok);
  assert.equal(result.data.periods.length, 2);
  assert.deepEqual(calls.posts, [
    {
      path: "/api/projects/project-1/p6/earned-value/periods",
      request: {
        contract_version: EVM_PERIOD_SERIES_API_VERSION,
        baseline_id: "BL-1",
        data_date: "2026-11-03",
      },
    },
  ]);

  const rejected = await loadEarnedValuePeriodSeries(
    transportWith({}, calls),
    CONTEXT,
    { baselineId: "" },
  );
  assert.equal(rejected.ok, false);
  assert.equal(rejected.ok === false ? rejected.error.code : null, "BASELINE_REQUIRED");
});

test("earned value period series surfaces server errors unchanged", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await loadEarnedValuePeriodSeries(
    transportWith(
      {
        "POST /api/projects/project-1/p6/earned-value/periods": {
          ok: false,
          error: { code: "EVM_FINANCIAL_PERIODS_EMPTY", retryable: false, message_key: "error.p6.financial_period.not_found", available_actions: [] },
        },
      },
      calls,
    ),
    CONTEXT,
    { baselineId: "BL-1" },
  );
  assert.equal(result.ok, false);
  assert.equal(result.ok === false ? result.error.code : null, "EVM_FINANCIAL_PERIODS_EMPTY");
});
