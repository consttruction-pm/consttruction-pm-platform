import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  buildBaselineCapturePayload,
  buildCashFlowQuery,
  buildEarnedValuePayload,
  buildFinancialPeriodPayload,
  captureBaseline,
  createFinancialPeriod,
  loadBaselineActivityDates,
  BASELINE_API_VERSION,
  loadBaselines,
  loadCashFlow,
  loadFinancialPeriods,
  loadScheduleDataDate,
  measureEarnedValue,
  mountWorkspaceCostPage,
  parseBaselineActivities,
  parseBaseline,
  parseCashFlow,
  parseEarnedValue,
  parseFinancialPeriod,
  parseScheduleDataDate,
} from "./workspace-cost.js";
import { BASELINE_CURRENT_PROJECT_VALUE } from "./baseline-maintain.js";
import {
  ETC_METHODS,
  earnedValueChoiceLabel,
  EVM_METHOD_CHOICES,
  EVM_METHOD_PROJECT_DEFAULT,
} from "./workspace-cost.js";
// The one vocabulary the guide printed, shared between the dialog that stores the tab and the
// window that measures with it. Imported rather than restated so a test cannot bless a paraphrase.
import { EV_CHOICE_LABELS } from "./workspace-administration.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 7 };

function periodEnvelope(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: "p6-financial-period-api.v1",
    kind: "p6_financial_period",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    financial_period: {
      period_id: "FY-2026-Q4",
      name: "Q4 2026",
      start_date: "2026-10-01",
      end_date: "2026-12-31",
      status: "OPEN",
      ...overrides,
    },
  };
}

function baselineEnvelope(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: "p6-baseline-api.v1",
    kind: "p6_baseline",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    baseline: {
      baseline_id: "BL-1",
      name: "Approved baseline",
      baseline_type: "PRIMARY",
      source_revision: 6,
      created_at: "2026-10-01T00:00:00+00:00",
      notes: null,
      ...overrides,
    },
  };
}

function earnedValueEnvelope(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: "p6-earned-value-read-model.v1",
    kind: "p6_earned_value_read_model",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    baseline_id: "BL-1",
    data_date: "2026-10-12",
    currency: "USD",
    pv_method: "LINEAR_WORKING_DAYS_ACTIVITY_BUDGET",
    activities: [],
    wbs_rollups: [],
    cost_adjustments: [],
    earned_value: {
      planned_value: "1200.00",
      earned_value: "900.00",
      actual_cost: "800.00",
      cost_variance: "100.00",
      schedule_variance: "-300.00",
      cost_performance_index: "1.125",
      schedule_performance_index: "0.75",
      etc_method: "PF_ONE",
      budget_at_completion: "3500.00",
      estimate_to_complete: "2600.00",
      estimate_at_completion: "3400.00",
      variance_at_completion: "100.00",
      performance_factor: "1",
      ...overrides,
    },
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

test("financial period list reads the versioned contract and fails closed on bad rows", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const ok = await loadFinancialPeriods(
    transportWith(
      {
        "GET /api/projects/project-1/p6/financial-periods": {
          ok: true,
          data: {
            contract_version: "p6-financial-period-api.v1",
            financial_periods: [periodEnvelope(), periodEnvelope({ period_id: "FY-2027-Q1", name: "Q1 2027" })],
          },
        },
      },
      calls,
    ),
    CONTEXT,
  );
  assert.ok(ok.ok);
  assert.deepEqual(ok.data.map((item) => item.periodId), ["FY-2026-Q4", "FY-2027-Q1"]);
  assert.deepEqual(calls.gets, [{ path: "/api/projects/project-1/p6/financial-periods" }]);

  const bad = await loadFinancialPeriods(
    transportWith(
      {
        "GET /api/projects/project-1/p6/financial-periods": {
          ok: true,
          data: {
            contract_version: "p6-financial-period-api.v1",
            financial_periods: [periodEnvelope({ status: "PENDING" })],
          },
        },
      },
      { gets: [], posts: [] },
    ),
    CONTEXT,
  );
  assert.equal(bad.ok, false);
  assert.equal(bad.ok ? "" : bad.error.code, "INVALID_FINANCIAL_PERIOD_RECORD");
});

test("financial period records require the expected envelope and a valid status", () => {
  assert.deepEqual(parseFinancialPeriod(periodEnvelope()), {
    periodId: "FY-2026-Q4",
    name: "Q4 2026",
    startDate: "2026-10-01",
    endDate: "2026-12-31",
    status: "OPEN",
  });
  assert.throws(() => parseFinancialPeriod(periodEnvelope({ status: "UNKNOWN" })), /INVALID_FINANCIAL_PERIOD_RECORD/);
  assert.throws(() => parseFinancialPeriod(periodEnvelope({ period_id: " " })), /INVALID_FINANCIAL_PERIOD_RECORD/);
  assert.throws(() => parseFinancialPeriod({ ...periodEnvelope(), kind: "p6_baseline" }), /INVALID_FINANCIAL_PERIOD_RESPONSE/);
});

test("financial period payload validates identifiers, dates and order before writing", () => {
  assert.deepEqual(
    buildFinancialPeriodPayload({
      periodId: " FY-2026-Q4 ",
      name: " Q4 2026 ",
      startDate: "2026-10-01",
      endDate: "2026-12-31",
      status: "OPEN",
    }),
    {
      period_id: "FY-2026-Q4",
      name: "Q4 2026",
      start_date: "2026-10-01",
      end_date: "2026-12-31",
      status: "OPEN",
    },
  );
  assert.throws(() => buildFinancialPeriodPayload({ periodId: "", name: "Q4", startDate: "2026-10-01", endDate: "2026-12-31", status: "OPEN" }), /PERIOD_ID_REQUIRED/);
  assert.throws(() => buildFinancialPeriodPayload({ periodId: "P1", name: "", startDate: "2026-10-01", endDate: "2026-12-31", status: "OPEN" }), /PERIOD_NAME_REQUIRED/);
  assert.throws(() => buildFinancialPeriodPayload({ periodId: "P1", name: "Q4", startDate: "2026-13-01", endDate: "2026-12-31", status: "OPEN" }), /INVALID_PERIOD_START/);
  assert.throws(() => buildFinancialPeriodPayload({ periodId: "P1", name: "Q4", startDate: "2026-12-31", endDate: "2026-10-01", status: "OPEN" }), /PERIOD_END_BEFORE_START/);
  assert.throws(() => buildFinancialPeriodPayload({ periodId: "P1", name: "Q4", startDate: "2026-10-01", endDate: "2026-12-31", status: "PENDING" }), /INVALID_PERIOD_STATUS/);
});

test("create financial period posts the typed payload and reads the stored record", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await createFinancialPeriod(
    transportWith(
      {
        "POST /api/projects/project-1/p6/financial-periods": { ok: true, data: periodEnvelope() },
      },
      calls,
    ),
    CONTEXT,
    { periodId: "FY-2026-Q4", name: "Q4 2026", startDate: "2026-10-01", endDate: "2026-12-31", status: "OPEN" },
  );
  assert.ok(result.ok);
  assert.equal(result.data.periodId, "FY-2026-Q4");
  assert.deepEqual(calls.posts, [
    {
      path: "/api/projects/project-1/p6/financial-periods",
      request: {
        period_id: "FY-2026-Q4",
        name: "Q4 2026",
        start_date: "2026-10-01",
        end_date: "2026-12-31",
        status: "OPEN",
      },
    },
  ]);
});

test("baseline list reads the versioned contract and preserves the source revision", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await loadBaselines(
    transportWith(
      {
        "GET /api/projects/project-1/p6/baselines": {
          ok: true,
          data: { contract_version: "p6-baseline-api.v1", baselines: [baselineEnvelope()] },
        },
      },
      calls,
    ),
    CONTEXT,
  );
  assert.ok(result.ok);
  assert.deepEqual(result.data[0], {
    baselineId: "BL-1",
    name: "Approved baseline",
    baselineType: "PRIMARY",
    sourceRevision: 6,
    createdAt: "2026-10-01T00:00:00+00:00",
  });
  assert.deepEqual(calls.gets, [{ path: "/api/projects/project-1/p6/baselines" }]);
  assert.throws(() => parseBaseline(baselineEnvelope({ source_revision: 1.5 })), /INVALID_BASELINE_RECORD/);
});

test("schedule settings supply the stored Data Date without inventing one", async () => {
  assert.equal(
    parseScheduleDataDate({
      contract_version: "p6-project-schedule-settings-api.v1",
      kind: "project_schedule_settings",
      schedule_options: { data_date: "2026-10-12" },
    }),
    "2026-10-12",
  );
  assert.equal(
    parseScheduleDataDate({
      contract_version: "p6-project-schedule-settings-api.v1",
      kind: "project_schedule_settings",
      schedule_options: { data_date: null },
    }),
    null,
  );
  assert.throws(
    () =>
      parseScheduleDataDate({
        contract_version: "p6-project-schedule-settings-api.v1",
        kind: "project_schedule_settings",
        schedule_options: { data_date: "12/10/2026" },
      }),
    /INVALID_SCHEDULE_DATA_DATE/,
  );

  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await loadScheduleDataDate(
    transportWith(
      {
        "GET /api/projects/project-1/p6/schedule/settings": {
          ok: true,
          data: {
            contract_version: "p6-project-schedule-settings-api.v1",
            kind: "project_schedule_settings",
            schedule_options: { data_date: "2026-10-12" },
          },
        },
      },
      calls,
    ),
    CONTEXT,
  );
  assert.deepEqual(result, { ok: true, data: "2026-10-12" });
  assert.deepEqual(calls.gets, [{ path: "/api/projects/project-1/p6/schedule/settings" }]);
});

test("earned-value results are read exactly as the shared read model returns them", () => {
  assert.deepEqual(parseEarnedValue(earnedValueEnvelope()), {
    baselineId: "BL-1",
    dataDate: "2026-10-12",
    currency: "USD",
    pvMethod: "LINEAR_WORKING_DAYS_ACTIVITY_BUDGET",
    plannedValue: "1200.00",
    earnedValue: "900.00",
    actualCost: "800.00",
    costVariance: "100.00",
    scheduleVariance: "-300.00",
    costPerformanceIndex: "1.125",
    schedulePerformanceIndex: "0.75",
    etcMethod: "PF_ONE",
    budgetAtCompletion: "3500.00",
    estimateToComplete: "2600.00",
    estimateAtCompletion: "3400.00",
    varianceAtCompletion: "100.00",
    performanceFactor: "1",
  });
  assert.equal(parseEarnedValue(earnedValueEnvelope({ cost_performance_index: null })).costPerformanceIndex, null);
  assert.throws(() => parseEarnedValue({ ...earnedValueEnvelope(), kind: "p6_earned_value" }), /INVALID_EARNED_VALUE_RESPONSE/);
  assert.throws(() => parseEarnedValue(earnedValueEnvelope({ planned_value: "n/a" })), /INVALID_EARNED_VALUE_RECORD/);
});

test("earned-value payload carries only the selection, never computed values", () => {
  assert.deepEqual(
    buildEarnedValuePayload({
      baselineId: "BL-1",
      dataDate: "2026-10-12",
      currency: "USD",
      etcMethod: "PF_CPI",
      performanceFactor: "9",
    }),
    {
      contract_version: "p6-earned-value-read-model.v1",
      baseline_id: "BL-1",
      data_date: "2026-10-12",
      currency: "USD",
      etc_method: "PF_CPI",
    },
  );
  assert.deepEqual(
    buildEarnedValuePayload({
      baselineId: "BL-1",
      dataDate: "2026-10-12",
      currency: "USD",
      etcMethod: "USER_PF",
      performanceFactor: "1.2",
    }),
    {
      contract_version: "p6-earned-value-read-model.v1",
      baseline_id: "BL-1",
      data_date: "2026-10-12",
      currency: "USD",
      etc_method: "USER_PF",
      performance_factor: "1.2",
    },
  );
  assert.throws(() => buildEarnedValuePayload({ baselineId: "", dataDate: "2026-10-12", currency: "USD", etcMethod: "PF_ONE", performanceFactor: "" }), /BASELINE_REQUIRED/);
  assert.throws(() => buildEarnedValuePayload({ baselineId: "BL-1", dataDate: "", currency: "USD", etcMethod: "PF_ONE", performanceFactor: "" }), /DATA_DATE_REQUIRED/);
  assert.throws(() => buildEarnedValuePayload({ baselineId: "BL-1", dataDate: "2026-02-30", currency: "USD", etcMethod: "PF_ONE", performanceFactor: "" }), /INVALID_DATA_DATE/);
  assert.throws(() => buildEarnedValuePayload({ baselineId: "BL-1", dataDate: "2026-10-12", currency: "", etcMethod: "PF_ONE", performanceFactor: "" }), /CURRENCY_REQUIRED/);
  assert.throws(() => buildEarnedValuePayload({ baselineId: "BL-1", dataDate: "2026-10-12", currency: "USD", etcMethod: "GUESS", performanceFactor: "" }), /INVALID_ETC_METHOD/);
  assert.throws(() => buildEarnedValuePayload({ baselineId: "BL-1", dataDate: "2026-10-12", currency: "USD", etcMethod: "USER_PF", performanceFactor: "0" }), /INVALID_PERFORMANCE_FACTOR/);
});

test("measure earned value posts the selection and returns the authoritative result", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await measureEarnedValue(
    transportWith(
      {
        "POST /api/projects/project-1/p6/earned-value": { ok: true, data: earnedValueEnvelope() },
      },
      calls,
    ),
    CONTEXT,
    { baselineId: "BL-1", dataDate: "2026-10-12", currency: "USD", etcMethod: "PF_ONE", performanceFactor: "" },
  );
  assert.ok(result.ok);
  assert.equal(result.data.estimateAtCompletion, "3400.00");
  assert.deepEqual(calls.posts, [
    {
      path: "/api/projects/project-1/p6/earned-value",
      request: {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: "BL-1",
        data_date: "2026-10-12",
        currency: "USD",
        etc_method: "PF_ONE",
      },
    },
  ]);

  const failed = await measureEarnedValue(
    transportWith(
      {
        "POST /api/projects/project-1/p6/earned-value": {
          ok: false,
          error: { code: "EVM_BASELINE_ACTIVITIES_EMPTY:BL-1", retryable: false, message_key: "error.p6.baseline.not_found", available_actions: [] },
        },
      },
      { gets: [], posts: [] },
    ),
    CONTEXT,
    { baselineId: "BL-1", dataDate: "2026-10-12", currency: "USD", etcMethod: "PF_ONE", performanceFactor: "" },
  );
  assert.equal(failed.ok, false);
  assert.equal(failed.ok ? "" : failed.error.code, "EVM_BASELINE_ACTIVITIES_EMPTY:BL-1");
});

function captureEnvelope(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: "p6-baseline-capture-api.v1",
    kind: "p6_baseline_capture",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    baseline: {
      baseline_id: "BL-CAP",
      name: "Captured",
      baseline_type: "USER_SELECTED",
      source_revision: 7,
      created_at: "2026-11-12T00:00:00+00:00",
      notes: null,
      ...overrides,
    },
    snapshot: {
      snapshot_id: "snap-1",
      calculation_run_identity: "run-1",
      project_finish: "2026-12-31",
      activity_count: 3,
    },
    currency: "USD",
    counts: { activities: 3, budgeted_cost: "1700" },
    excluded_activity_ids: [],
    unattributed_expense_ids: [],
    replayed: false,
  };
}

test("baseline capture payload carries the selection, never calculated schedule facts", () => {
  assert.deepEqual(
    buildBaselineCapturePayload(
      {
        baselineId: " BL-CAP ",
        name: " Captured ",
        baselineType: "SECONDARY",
        notes: "  ",
        currency: " USD ",
      },
      7,
    ),
    {
      contract_version: "p6-baseline-capture-api.v1",
      expected_revision: 7,
      baseline_id: "BL-CAP",
      name: "Captured",
      baseline_type: "SECONDARY",
      currency: "USD",
    },
  );
  const minimal = buildBaselineCapturePayload(
    { baselineId: "BL-CAP", name: "Captured", baselineType: "PRIMARY", notes: "n", currency: "" },
    0,
  );
  assert.equal("currency" in minimal, false);
  assert.equal(minimal.notes, "n");
  assert.throws(
    () => buildBaselineCapturePayload({ baselineId: "", name: "x", baselineType: "PRIMARY", notes: "", currency: "" }, 7),
    /BASELINE_ID_REQUIRED/,
  );
  assert.throws(
    () => buildBaselineCapturePayload({ baselineId: "B", name: " ", baselineType: "PRIMARY", notes: "", currency: "" }, 7),
    /BASELINE_NAME_REQUIRED/,
  );
  assert.throws(
    () => buildBaselineCapturePayload({ baselineId: "B", name: "n", baselineType: "GUESS" as never, notes: "", currency: "" }, 7),
    /INVALID_BASELINE_TYPE/,
  );
  assert.throws(
    () => buildBaselineCapturePayload({ baselineId: "B", name: "n", baselineType: "PRIMARY", notes: "", currency: "" }, 1.5),
    /INVALID_EXPECTED_REVISION/,
  );
});

test("capture baseline posts the revision and returns the stored baseline record", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await captureBaseline(
    transportWith(
      { "POST /api/projects/project-1/p6/baselines/capture": { ok: true, data: captureEnvelope() } },
      calls,
    ),
    CONTEXT,
    { baselineId: "BL-CAP", name: "Captured", baselineType: "USER_SELECTED", notes: "", currency: "USD" },
  );
  assert.ok(result.ok);
  assert.deepEqual(result.data, {
    baselineId: "BL-CAP",
    name: "Captured",
    baselineType: "USER_SELECTED",
    sourceRevision: 7,
    createdAt: "2026-11-12T00:00:00+00:00",
  });
  assert.deepEqual(calls.posts, [
    {
      path: "/api/projects/project-1/p6/baselines/capture",
      request: {
        contract_version: "p6-baseline-capture-api.v1",
        expected_revision: 7,
        baseline_id: "BL-CAP",
        name: "Captured",
        baseline_type: "USER_SELECTED",
        currency: "USD",
      },
    },
  ]);

  const wrongKind = await captureBaseline(
    transportWith(
      { "POST /api/projects/project-1/p6/baselines/capture": { ok: true, data: { ...captureEnvelope(), kind: "p6_baseline" } } },
      { gets: [], posts: [] },
    ),
    CONTEXT,
    { baselineId: "BL-CAP", name: "Captured", baselineType: "USER_SELECTED", notes: "", currency: "" },
  );
  assert.equal(wrongKind.ok, false);
  assert.equal(wrongKind.ok ? "" : wrongKind.error.code, "INVALID_BASELINE_CAPTURE_RESPONSE");

  const conflict = await captureBaseline(
    transportWith(
      {
        "POST /api/projects/project-1/p6/baselines/capture": {
          ok: false,
          error: { code: "BASELINE_CAPTURE_TARGET_EXISTS", retryable: false, message_key: "error.p6.baseline.exists", available_actions: [] },
        },
      },
      { gets: [], posts: [] },
    ),
    CONTEXT,
    { baselineId: "BL-CAP", name: "Captured", baselineType: "USER_SELECTED", notes: "", currency: "" },
  );
  assert.equal(conflict.ok ? "" : conflict.error.code, "BASELINE_CAPTURE_TARGET_EXISTS");
});

test("baseline windows are read from the stored baseline activity contract", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await loadBaselineActivityDates(
    transportWith(
      {
        "GET /api/projects/project-1/p6/baselines/BL-1/activities": {
          ok: true,
          data: {
            contract_version: "p6-baseline-activity-api.v1",
            kind: "p6_baseline_activity_list",
            baseline_id: "BL-1",
            activities: [
              { activity_id: "A100", planned_start: "2026-10-05", planned_finish: "2026-10-09" },
              { activity_id: "A120", planned_start: "2026-10-12", planned_finish: "2026-10-20" },
            ],
          },
        },
      },
      calls,
    ),
    CONTEXT,
    "BL-1",
  );
  assert.ok(result.ok);
  assert.deepEqual(result.data, [
    { activityId: "A100", plannedStart: "2026-10-05", plannedFinish: "2026-10-09" },
    { activityId: "A120", plannedStart: "2026-10-12", plannedFinish: "2026-10-20" },
  ]);
  assert.deepEqual(calls.gets, [{ path: "/api/projects/project-1/p6/baselines/BL-1/activities" }]);
  assert.deepEqual(calls.posts, []);
});

test("a baseline window with an invalid or inverted date is rejected, not repaired", () => {
  const base = {
    contract_version: "p6-baseline-activity-api.v1",
    kind: "p6_baseline_activity_list",
    activities: [{ activity_id: "A100", planned_start: "2026-10-10", planned_finish: "2026-10-09" }],
  };
  assert.throws(() => parseBaselineActivities(base), /INVALID_BASELINE_ACTIVITY_ROW/);
  assert.throws(
    () => parseBaselineActivities({ ...base, activities: [{ activity_id: "A100", planned_start: "10/10/2026", planned_finish: "2026-10-11" }] }),
    /INVALID_BASELINE_ACTIVITY_ROW/,
  );
  assert.throws(
    () => parseBaselineActivities({ contract_version: "p6-baseline-api.v1", kind: "p6_baseline_activity_list", activities: [] }),
    /INVALID_BASELINE_ACTIVITY_RESPONSE/,
  );
});


function cashFlowEnvelope(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: "p6-cash-flow-read-model.v1",
    kind: "p6_cash_flow_read_model",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    query: {
      from_date: "2026-11-01",
      to_date: "2026-12-31",
      currency: "USD",
      granularity: "MONTH",
      group_by: "WBS",
    },
    periods: [
      { period_start: "2026-11-01", period_end: "2026-11-30" },
      { period_start: "2026-12-01", period_end: "2026-12-31" },
    ],
    rows: [
      {
        group_key: "WBS-1",
        currency: "USD",
        expense_count: 1,
        planned_total: "1000.00",
        actual_total: "600.00",
        buckets: [
          { period_start: "2026-11-01", period_end: "2026-11-30", planned: "1000.00", actual: "600.00" },
          { period_start: "2026-12-01", period_end: "2026-12-31", planned: "0.00", actual: "0.00" },
        ],
      },
    ],
    planned_total: "1000.00",
    actual_total: "600.00",
    expense_count: 1,
    unattributed_expense_count: 1,
    unattributed_planned: "70.00",
    unattributed_actual: "0.00",
    out_of_range_expense_count: 0,
    other_currency_expense_count: 2,
    ...overrides,
  };
}

test("cash flow parses server buckets without summing or converting", () => {
  const parsed = parseCashFlow(cashFlowEnvelope());
  assert.equal(parsed.groupBy, "WBS");
  assert.deepEqual(parsed.periods, [
    { periodStart: "2026-11-01", periodEnd: "2026-11-30" },
    { periodStart: "2026-12-01", periodEnd: "2026-12-31" },
  ]);
  assert.equal(parsed.rows[0].buckets[0].planned, "1000.00");
  assert.equal(parsed.rows[0].buckets[1].actual, "0.00");
  assert.equal(parsed.plannedTotal, "1000.00");
  assert.equal(parsed.unattributedPlanned, "70.00");
  assert.equal(parsed.otherCurrencyExpenseCount, 2);
});

test("cash flow fails closed on contract, granularity, grouping and bucket drift", () => {
  assert.throws(() => parseCashFlow({ ...cashFlowEnvelope(), contract_version: "v0" }), /INVALID_CASH_FLOW_RESPONSE/);
  assert.throws(() => parseCashFlow({ ...cashFlowEnvelope(), kind: "p6_baseline" }), /INVALID_CASH_FLOW_RESPONSE/);
  assert.throws(
    () => parseCashFlow(cashFlowEnvelope({ query: { ...cashFlowEnvelope().query, granularity: "WEEK" } })),
    /INVALID_CASH_FLOW_RESPONSE/,
  );
  assert.throws(
    () => parseCashFlow(cashFlowEnvelope({ query: { ...cashFlowEnvelope().query, group_by: "COST_ACCOUNT" } })),
    /INVALID_CASH_FLOW_RESPONSE/,
  );
  const shortBuckets = cashFlowEnvelope() as Record<string, unknown>;
  shortBuckets.rows = [{ ...(cashFlowEnvelope().rows[0] as object), buckets: [(cashFlowEnvelope().rows[0] as { buckets: unknown[] }).buckets[0]] }];
  assert.throws(() => parseCashFlow(shortBuckets), /INVALID_CASH_FLOW_ROW/);
  const badAmount = cashFlowEnvelope() as Record<string, unknown>;
  badAmount.planned_total = "1,000";
  assert.throws(() => parseCashFlow(badAmount), /INVALID_CASH_FLOW_RESPONSE/);
});

test("cash flow query validation mirrors the server window rules", () => {
  assert.equal(
    buildCashFlowQuery({
      fromDate: " 2026-11-01 ",
      toDate: "2026-12-31",
      currency: "USD",
      granularity: "MONTH",
      groupBy: "ACTIVITY",
    }),
    "from_date=2026-11-01&to_date=2026-12-31&currency=USD&granularity=MONTH&group_by=ACTIVITY",
  );
  assert.throws(
    () => buildCashFlowQuery({ fromDate: "2026-12-31", toDate: "2026-11-01", currency: "USD", granularity: "MONTH", groupBy: "NONE" }),
    /CASH_FLOW_RANGE_INVALID/,
  );
  assert.throws(
    () => buildCashFlowQuery({ fromDate: "2026-11-01", toDate: "2026-11-30", currency: "usd", granularity: "MONTH", groupBy: "NONE" }),
    /INVALID_CASH_FLOW_CURRENCY/,
  );
  assert.throws(
    () => buildCashFlowQuery({ fromDate: "2026-11-01", toDate: "2026-11-30", currency: "USD", granularity: "MONTH", groupBy: "COST_ACCOUNT" }),
    /INVALID_CASH_FLOW_GROUP_BY/,
  );
});

test("loadCashFlow reads the cost endpoint and preserves an error result", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const ok = await loadCashFlow(
    transportWith(
      {
        "GET /api/projects/project-1/cost/cash-flow?from_date=2026-11-01&to_date=2026-12-31&currency=USD&granularity=MONTH&group_by=WBS":
          { ok: true, data: cashFlowEnvelope() },
      },
      calls,
    ),
    CONTEXT,
    { fromDate: "2026-11-01", toDate: "2026-12-31", currency: "USD", granularity: "MONTH", groupBy: "WBS" },
  );
  assert.ok(ok.ok);
  assert.equal(ok.data.actualTotal, "600.00");
  assert.deepEqual(calls.gets, [
    {
      path: "/api/projects/project-1/cost/cash-flow?from_date=2026-11-01&to_date=2026-12-31&currency=USD&granularity=MONTH&group_by=WBS",
    },
  ]);

  const denied = await loadCashFlow(
    transportWith(
      {
        "GET /api/projects/project-1/cost/cash-flow?from_date=2026-11-01&to_date=2026-11-30&currency=USD&granularity=MONTH&group_by=NONE":
          { ok: false, error: { code: "AUTHORIZATION_DENIED", retryable: false, message_key: "error.authorization.denied", available_actions: [] } },
      },
      { gets: [], posts: [] },
    ),
    CONTEXT,
    { fromDate: "2026-11-01", toDate: "2026-11-30", currency: "USD", granularity: "MONTH", groupBy: "NONE" },
  );
  assert.equal(denied.ok, false);
  assert.equal(denied.ok ? "" : denied.error.code, "AUTHORIZATION_DENIED");
});

// ---------------------------------------------------------------- assign dialog click routing
//
// The Assign dialog's footer buttons and an optional row-level control share [data-baseline-assign-action].
// The router read that attribute first and bailed out unless the click had a [data-role] ancestor with
// a matching [data-baseline-assign-role="<role>"] select. Neither condition can hold for a dialog click:
// no view in this window renders that select attribute, and the dialog is mounted at the panel root
// (workspace-cost.ts:1106), outside every [data-role] cell (workspace-cost.ts:953). So a click on
// Assign returned out of the whole handler before the dialog branch below it could run, and the request
// never left the page — Cancel still worked because the guard only matched action "assign". The browser
// witness apps/web/e2e/tools005b-baseline-source-v26.mjs caught the dead Assign as WAIT_TIMEOUT at
// scenario S2; these cases pin both buttons where CI can see the route without Chrome.

const settle = async (rounds = 8): Promise<void> => {
  for (let round = 0; round < rounds; round += 1) await new Promise((resolve) => setTimeout(resolve, 0));
};

/** A click target that answers the product's own closest(selector) probes from its dataset alone. */
function dataNode(dataset: Record<string, string>, extra: Record<string, unknown> = {}): Record<string, unknown> {
  const camel = (attribute: string): string =>
    attribute.replace(/-([a-z])/g, (_match, letter: string) => letter.toUpperCase());
  const node: Record<string, unknown> = {
    dataset,
    ...extra,
    closest: (selector: string) => {
      const attribute = selector.replace(/^\[|\]$/g, "");
      if (!attribute.startsWith("data-")) return null;
      return dataset[camel(attribute.slice(5))] === undefined ? null : node;
    },
    matches: (selector: string) => (extra.probeMatches as string | undefined) === selector,
  };
  return node;
}

function costHostWith(select: { value: string }): {
  host: HTMLElement;
  click: (node: Record<string, unknown>) => void;
  change: (node: Record<string, unknown>) => void;
  submit: (node: Record<string, unknown>) => void;
} {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    // The row-level select the router looks for is deliberately absent: that is the markup state the
    // Cost window is actually in, and the reason the dialog click used to vanish.
    querySelector: (selector: string) => (selector === "[data-baseline-assign-select]" ? select : null),
    querySelectorAll: () => [],
    contains: () => true,
    appendChild: () => undefined,
  };
  const fire = (type: string, node: Record<string, unknown>): void => {
    listeners.get(type)?.({ target: node, preventDefault: () => undefined } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (node) => fire("click", node),
    change: (node) => fire("change", node),
    submit: (node) => fire("submit", node),
  };
}

function summaryEnvelope() {
  return {
    contract_version: "p6-baseline-summary-api.v1",
    kind: "p6_baseline_summary",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
    roles: { PROJECT: null, PRIMARY: null, SECONDARY: null, TERTIARY: null, USER_SELECTED: null },
    assigned_roles: [],
    unassigned_roles: ["PROJECT", "PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"],
  };
}

function dialogTransport(posts: { path: string; request: unknown }[]): ApiTransport {
  const notSeeded: ApiResult<never> = {
    ok: false,
    error: { code: "STUB_NOT_SEEDED", retryable: false, message_key: "error.stub.not_seeded", available_actions: [] },
  };
  return {
    async get(path) {
      if (path.endsWith("/p6/baselines/summary")) return { ok: true, data: summaryEnvelope() } as ApiResult<never>;
      return notSeeded;
    },
    async post(path, request) {
      posts.push({ path, request });
      if (path.endsWith("/assign")) {
        return {
          ok: true,
          data: {
            contract_version: "p6-baseline-assignment-api.v1",
            assignment: {
              role: "PROJECT",
              source_kind: "CURRENT_PROJECT",
              baseline_id: null,
              name: null,
              baseline_type: null,
              assigned_at: "2026-12-18T01:00:00+00:00",
              assigned_by: "preview-user",
            },
          },
        } as ApiResult<never>;
      }
      return notSeeded;
    },
  };
}

test("the assign dialog's Assign button posts the source the select carries", async () => {
  const posts: { path: string; request: unknown }[] = [];
  const select = { value: BASELINE_CURRENT_PROJECT_VALUE };
  const { host, click } = costHostWith(select);
  mountWorkspaceCostPage(host, {
    transport: dialogTransport(posts),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();
  click(dataNode({ baselineDialogAction: "open-assign", role: "PROJECT" }));
  await settle();
  assert.match(host.innerHTML, /data-baseline-dialog="assign"/);

  click(dataNode({ baselineAssignAction: "assign" }));
  await settle();

  assert.equal(posts.length, 1, `the dialog click reached the network ${posts.length} times`);
  assert.deepEqual(posts[0], {
    path: "/api/projects/project-1/p6/baselines/roles/PROJECT/assign",
    request: {
      contract_version: "p6-baseline-assignment-api.v1",
      source_kind: "CURRENT_PROJECT",
      expected_revision: 7,
      replace: false,
    },
  });
  assert.match(host.innerHTML, /class="cp-baseline-success"/);
  assert.match(host.innerHTML, /Baseline assigned successfully\./);
  assert.doesNotMatch(host.innerHTML, /class="cp-baseline-error"/);
});

test("the assign dialog's Cancel closes the dialog and posts nothing", async () => {
  const posts: { path: string; request: unknown }[] = [];
  const { host, click } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: dialogTransport(posts),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();
  click(dataNode({ baselineDialogAction: "open-assign", role: "PROJECT" }));
  await settle();
  assert.match(host.innerHTML, /data-baseline-dialog="assign"/);

  click(dataNode({ baselineAssignAction: "cancel" }));
  await settle();

  assert.deepEqual(posts, []);
  assert.doesNotMatch(host.innerHTML, /data-baseline-dialog="assign"/);
});

// ---------------------------------------------------------------- BASE-001 maintain-baselines click routing
//
// Help's own command is "Choose Project, Maintain Baselines. Select the baseline you want to delete,
// click Delete, then click Yes" (engineering-v26 ch. Creating Baselines, printed p. 11 of 61). The two
// clicks are the product's guard against removing a snapshot, so the routing legs below pin that the
// first click renders the confirmation and sends nothing, and only the second one leaves the page —
// after which the register is re-read rather than patched locally.

function maintainTransport(state: { deletes: Array<{ path: string; request: unknown }>; listRounds: { n: number } }): ApiTransport {
  const stub: ApiResult<never> = {
    ok: false,
    error: { code: "STUB_NOT_SEEDED", retryable: false, message_key: "error.stub.not_seeded", available_actions: [] },
  };
  return {
    async get(path) {
      if (path.endsWith("/p6/baselines/summary")) return { ok: true, data: summaryEnvelope() } as ApiResult<never>;
      if (path.endsWith("/p6/baselines")) {
        state.listRounds.n += 1;
        const baselines = state.deletes.length
          ? []
          : [
              baselineEnvelope({
                baseline_id: "BL-9",
                name: "February checkpoint",
                baseline_type: "SECONDARY",
                source_revision: 5,
                created_at: "2026-12-01T00:00:00Z",
              }),
            ];
        return { ok: true, data: { contract_version: BASELINE_API_VERSION, baselines } } as ApiResult<never>;
      }
      return stub;
    },
    async post(path, request) {
      return stub;
    },
    async delete(path, request) {
      state.deletes.push({ path, request });
      return {
        ok: true,
        data: {
          contract_version: "p6-baseline-delete.v1",
          kind: "p6_baseline_deleted",
          scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
          baseline_id: "BL-9",
          name: "February checkpoint",
          baseline_type: "SECONDARY",
          source_revision: 5,
          activities_deleted: 2,
          rollup_rows_cleared: 3,
        },
      } as ApiResult<never>;
    },
  };
}

test("the Maintain Baselines button opens Help's stored list with a Delete on the free snapshot", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host, click } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();
  assert.match(host.innerHTML, /data-baseline-dialog-action="open-maintain"[^>]*>Maintain Baselines</);

  click(dataNode({ baselineDialogAction: "open-maintain" }));
  await settle();
  assert.match(host.innerHTML, /data-baseline-dialog="maintain"/);
  assert.match(host.innerHTML, /data-baseline-row="BL-9"/);
  assert.match(host.innerHTML, /data-baseline-maintain-action="delete" data-baseline-id="BL-9"/);
  assert.deepEqual(state.deletes, [], "opening the register must not delete anything");
});

test("the first click only asks the question Help's second click answers", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host, click } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();
  click(dataNode({ baselineDialogAction: "open-maintain" }));
  await settle();
  click(dataNode({ baselineMaintainAction: "delete", baselineId: "BL-9" }));
  await settle();

  assert.match(host.innerHTML, /Delete the baseline BL-9 — February checkpoint\?/);
  assert.match(host.innerHTML, /data-baseline-maintain-action="yes"/);
  assert.match(host.innerHTML, /data-baseline-maintain-action="no"/);
  assert.deepEqual(state.deletes, [], "the confirmation must not reach the network");
});

test("the maintain dialog's Yes sends one DELETE and the register comes back from the server", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host, click } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();
  const seededRounds = state.listRounds.n;
  click(dataNode({ baselineDialogAction: "open-maintain" }));
  await settle();
  click(dataNode({ baselineMaintainAction: "delete", baselineId: "BL-9" }));
  await settle();
  click(dataNode({ baselineMaintainAction: "yes" }));
  await settle();

  assert.deepEqual(state.deletes, [
    {
      path: "/api/projects/project-1/p6/baselines/BL-9",
      request: { contract_version: "p6-baseline-delete.v1", expected_revision: 7 },
    },
  ]);
  assert.match(
    host.innerHTML,
    /Baseline BL-9 deleted; 2 baseline activity windows and 3 project-baseline rows were removed with it\./
  );
  // The snapshot is gone from three registers, so the list is re-read: the row disappears and the
  // empty-register line takes its place, while the receipt stays on screen.
  assert.ok(state.listRounds.n > seededRounds, "the register must reload after a delete");
  assert.equal(host.innerHTML.includes('data-baseline-row="BL-9"'), false);
  assert.match(host.innerHTML, /No baselines are stored for this project\./);
  assert.match(host.innerHTML, /data-baseline-dialog="maintain"/);
});

test("a read-only operator is not offered the delete register at all", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "en",
    canWrite: false,
    canApprove: false,
  });
  await settle();
  assert.equal(host.innerHTML.includes('data-baseline-dialog-action="open-maintain"'), false);
  assert.deepEqual(state.deletes, []);
});

// ------------------------------------------------- PRO-003c: the Earned Value tab answers the Cost window
//
// Ch. 14 printed p. 57 of 187 opens the tab with "The Earned Value tab enables you to specify default
// settings for calculating earned value" (:30972), and its five ETC bullets are the only wording the
// guide prints for a method (:30989-31003). The glossary then makes that technique the answer, not a
// hint: "Computed as either the remaining total cost for the activity (Remaining Total Cost), or as
// PF * (Budget at Completion - Earned Value Cost), depending on the earned-value technique selected
// for the activity's WBS" (:37919-37922). CUBI stores the technique on the project's Earned Value tab
// only - no per-WBS technique exists in src - so the window defers to that one stored default.
// The read model already resolves an unnamed measurement from it (p6_earned_value_read_model.py:560-567).
// The Cost window defeated that on every submit: its state opened on "REMAINING_COST" and always sent
// the key, so an administrator's answer could never reach the one window that measures. These cases
// hold the four halves of the fix - the request that names nothing, the panel that opens on the tab,
// the wording that stays the guide's own, and the cell that says who decided.

function methodOptions(html: string): Array<{ value: string; label: string; selected: boolean }> {
  const form = /<form data-cost-evm-form[\s\S]*?<\/form>/.exec(html) ?? [""];
  return [...form[0].matchAll(/<option value="([^"]*)"[^>]*>([^<]*)<\/option>/g)]
    .map((match) => ({
      value: match[1],
      label: match[2],
      selected: match[0].includes("selected"),
    }))
    .filter((option) => EVM_METHOD_CHOICES.includes(option.value));
}

test("the earned-value panel opens on the Earned Value tab rather than on a method of its own", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();

  const options = methodOptions(host.innerHTML);
  assert.deepEqual(
    options.map((option) => option.value),
    [EVM_METHOD_PROJECT_DEFAULT, ...ETC_METHODS],
    "the tab's answer comes first, then the guide's five methods",
  );
  const selected = options.filter((option) => option.selected);
  assert.deepEqual(selected.map((option) => option.value), [EVM_METHOD_PROJECT_DEFAULT]);
  assert.match(selected[0].label, /Earned Value tab default/);
});

test("the panel names each method the way the Earned Value tab prints it, never by its stored spelling", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();

  for (const option of methodOptions(host.innerHTML).filter((item) => item.value !== "")) {
    assert.equal(
      option.label,
      EV_CHOICE_LABELS[option.value].en,
      `${option.value} is painted with the guide's wording, not a paraphrase`,
    );
  }
  // Every stored spelling whose guide label differs from itself must not leak into the option text.
  assert.doesNotMatch(host.innerHTML, />PF_CPI</);
  assert.doesNotMatch(host.innerHTML, />REMAINING_COST</);
});

test("the Persian panel says where the unnamed method comes from too", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const { host } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: maintainTransport(state),
    context: CONTEXT,
    locale: "fa",
    canWrite: true,
    canApprove: false,
  });
  await settle();

  const options = methodOptions(host.innerHTML);
  assert.match(options[0].label, /پیش‌فرض زبانهٔ ارزش کسب‌شده/);
  const remaining = options.find((option) => option.value === "REMAINING_COST");
  assert.equal(remaining?.label, EV_CHOICE_LABELS.REMAINING_COST.fa);
});

test("naming no method leaves the key out of the request so the stored tab answers", () => {
  assert.deepEqual(
    buildEarnedValuePayload({
      baselineId: "BL-1",
      dataDate: "2026-10-12",
      currency: "USD",
      etcMethod: EVM_METHOD_PROJECT_DEFAULT,
      performanceFactor: "",
    }),
    {
      contract_version: "p6-earned-value-read-model.v1",
      baseline_id: "BL-1",
      data_date: "2026-10-12",
      currency: "USD",
    },
  );
  // A factor left in the field from an earlier USER_PF measurement travels with nothing: the tab
  // that answers brings its own factor, and the window does not overwrite an administrator's cell.
  assert.deepEqual(
    buildEarnedValuePayload({
      baselineId: "BL-1",
      dataDate: "2026-10-12",
      currency: "USD",
      etcMethod: EVM_METHOD_PROJECT_DEFAULT,
      performanceFactor: "1.5",
    }),
    {
      contract_version: "p6-earned-value-read-model.v1",
      baseline_id: "BL-1",
      data_date: "2026-10-12",
      currency: "USD",
    },
  );
});

test("an unnamed measurement still posts, and a named one still names", async () => {
  const calls = { gets: [] as { path: string }[], posts: [] as { path: string; request: unknown }[] };
  const result = await measureEarnedValue(
    transportWith(
      { "POST /api/projects/project-1/p6/earned-value": { ok: true, data: earnedValueEnvelope() } },
      calls,
    ),
    CONTEXT,
    { baselineId: "BL-1", dataDate: "2026-10-12", currency: "USD", etcMethod: "", performanceFactor: "" },
  );
  assert.ok(result.ok);
  assert.deepEqual(calls.posts[0].request, {
    contract_version: "p6-earned-value-read-model.v1",
    baseline_id: "BL-1",
    data_date: "2026-10-12",
    currency: "USD",
  });
  assert.equal(result.ok ? result.data.etcMethod : "", "PF_ONE", "the answer carries the effective method");
});

/** Posts the panel's own form through the mount, the way the submit listener receives it. */
async function submitEarnedValue(
  submit: (node: Record<string, unknown>) => void,
  fields: Record<string, string>,
): Promise<void> {
  const real = globalThis.FormData;
  class StubFormData {
    constructor(_form: unknown) {}
    get(key: string): string | null {
      return fields[key] ?? null;
    }
  }
  globalThis.FormData = StubFormData as unknown as typeof FormData;
  try {
    submit({ matches: (selector: string) => selector === "[data-cost-evm-form]" });
    for (let round = 0; round < 12; round += 1) await new Promise((resolve) => setTimeout(resolve, 0));
  } finally {
    globalThis.FormData = real;
  }
}

test("the measured panel says who set the method - the Earned Value tab, or this measurement", async () => {
  const state = { deletes: [] as Array<{ path: string; request: unknown }>, listRounds: { n: 0 } };
  const posts: Array<{ path: string; request: unknown }> = [];
  const inner = maintainTransport(state);
  const { host, submit } = costHostWith({ value: BASELINE_CURRENT_PROJECT_VALUE });
  mountWorkspaceCostPage(host, {
    transport: {
      async get(path, context) {
        return inner.get(path, context);
      },
      async post(path, request, context, idempotencyKey) {
        posts.push({ path, request });
        if (path.endsWith("/p6/earned-value")) {
          return { ok: true, data: earnedValueEnvelope() } as ApiResult<never>;
        }
        return inner.post(path, request, context, idempotencyKey);
      },
      async delete(path, request, context) {
        if (!inner.delete) throw new Error("maintainTransport always carries a delete leg");
        return inner.delete(path, request, context);
      },
    } as ApiTransport,
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    canApprove: false,
  });
  await settle();

  const form = {
    "evm-baseline": "BL-9",
    "evm-data-date": "2026-10-12",
    "evm-currency": "USD",
    "evm-performance-factor": "",
  };
  await submitEarnedValue(submit, { ...form, "evm-etc-method": EVM_METHOD_PROJECT_DEFAULT });
  const unnamed = posts.find((call) => call.path.endsWith("/p6/earned-value"));
  assert.ok(unnamed, "the panel's submit never reached the read model");
  assert.equal(
    "etc_method" in (unnamed?.request as Record<string, unknown>),
    false,
    `the panel's own submit named a method: ${JSON.stringify(unnamed?.request)}`,
  );
  assert.ok(
    host.innerHTML.includes('<label>Method set by<input readonly value="Earned Value tab (Admin Preferences)">'),
    "an unnamed measurement did not credit the tab it was answered by",
  );
  assert.ok(
    host.innerHTML.includes(`<label>ETC Method<input readonly value="${EV_CHOICE_LABELS.PF_ONE.en}">`),
    "the tab's answer was painted in wording the window invented",
  );

  await submitEarnedValue(submit, { ...form, "evm-etc-method": "PF_CPI" });
  assert.ok(
    host.innerHTML.includes('<label>Method set by<input readonly value="This measurement">'),
    "a measurement that named PF_CPI still credited the tab",
  );
});

test("a method the guide does not name is shown as stored, never dressed in borrowed wording", () => {
  const passthrough = (en: string, fa: string) => en;
  assert.equal(earnedValueChoiceLabel("PF_CPI", passthrough), EV_CHOICE_LABELS.PF_CPI.en);
  assert.equal(
    earnedValueChoiceLabel("LINEAR_WORKING_DAYS_ACTIVITY_BUDGET", passthrough),
    "LINEAR_WORKING_DAYS_ACTIVITY_BUDGET",
    "the answer's pv_method names the spread, not the tab; the panel shows it as stored",
  );
  assert.equal(
    earnedValueChoiceLabel("PERIOD_BUCKET_PV", passthrough),
    "PERIOD_BUCKET_PV",
  );
});
