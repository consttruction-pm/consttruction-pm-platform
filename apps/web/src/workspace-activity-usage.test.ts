import assert from "node:assert/strict";
import test from "node:test";
import {
  ACTIVITY_USAGE_DEFAULT_PREFS,
  buildActivityUsageProfile,
  buildActivityUsageSpreadsheet,
  normalizeActivityUsagePrefs,
  readActivityUsagePrefs,
  renderActivityUsage,
  storeActivityUsagePrefs,
  type ActivityUsageSource,
} from "./workspace-activity-usage.js";
import type { AssignmentPeriod } from "./workspace-assignments.js";
import type { EarnedValuePeriodSeries, EarnedValuePeriodSeriesSource } from "./workspace-evm-period-series.js";
import { PROFILE_OPTIONS_DEFAULTS } from "./workspace-profile-options.js";

const activities = [
  { id: "A110", code: "A110", name: "Design" },
  { id: "A120", code: "A120", name: "Procure" },
];

function period(
  assignmentId: string,
  activityId: string,
  periodStart: string,
  units: string,
  cost: string,
  resourceId = "R1",
): AssignmentPeriod {
  // The second series and provenance are part of a stored row (PDF p. 492); this fixture
  // exercises ordering, so it stores a bucket with no separate remaining plan.
  return {
    assignmentId,
    activityId,
    resourceId,
    periodStart,
    units,
    cost,
    remainingUnits: null,
    remainingCost: null,
    origin: "MANUAL",
  };
}

const periods: AssignmentPeriod[] = [
  period("AS-1", "A120", "2026-11-01", "4", "400"),
  period("AS-1", "A120", "2026-10-01", "6", "600"),
  period("AS-1", "A110", "2026-10-01", "2", "250"),
  period("AS-2", "A110", "2026-10-01", "1", "125.5"),
  period("AS-2", "A110", "2026-11-01", "3", "300"),
];

function source(overrides: Partial<ActivityUsageSource> = {}): ActivityUsageSource {
  return { status: "loaded", errorCode: null, periods, ...overrides };
}

test("activity usage spreadsheet sums stored periods per activity and period", () => {
  const model = buildActivityUsageSpreadsheet({ periods, activities, metric: "units", scope: "all" });
  assert.deepEqual(model.periods, ["2026-10-01", "2026-11-01"]);
  assert.deepEqual(model.rows.map((row) => row.activityId), ["A110", "A120"]);
  assert.deepEqual(model.rows[0]?.values.map((cell) => cell.value), ["3", "3"]);
  assert.deepEqual(model.rows[1]?.values.map((cell) => cell.value), ["6", "4"]);
  assert.equal(model.rows[0]?.total, "6");
  assert.equal(model.rows[1]?.total, "10");
  // Two assignments (AS-1 2 + AS-2 1) are summed, never averaged.
  assert.deepEqual(model.periodTotals.map((cell) => cell.value), ["9", "7"]);
  assert.equal(model.grandTotal, "16");
  assert.equal(model.storedPeriodCount, 5);
  assert.equal(model.storedActivityCount, 2);
});

test("activity usage cost metric reads the stored cost, not a derived rate", () => {
  const model = buildActivityUsageSpreadsheet({ periods, activities, metric: "cost", scope: "all" });
  assert.deepEqual(model.rows[0]?.values.map((cell) => cell.value), ["375.5", "300"]);
  assert.deepEqual(model.periodTotals.map((cell) => cell.value), ["975.5", "700"]);
  assert.equal(model.grandTotal, "1675.5");
});

test("activity usage selection scope filters rows without inventing values", () => {
  const selected = buildActivityUsageSpreadsheet({
    periods,
    activities,
    metric: "units",
    scope: "selected",
    selectedIds: ["A120"],
  });
  assert.deepEqual(selected.rows.map((row) => row.activityId), ["A120"]);
  assert.deepEqual(selected.periods, ["2026-10-01", "2026-11-01"]);
  assert.equal(selected.grandTotal, "10");
  const none = buildActivityUsageSpreadsheet({
    periods,
    activities,
    metric: "units",
    scope: "selected",
    selectedIds: [],
  });
  assert.deepEqual(none.rows, []);
  assert.deepEqual(none.periods, []);
  assert.equal(none.grandTotal, null);
  assert.equal(none.storedPeriodCount, periods.length);
});

test("activity usage keeps exact decimal sums and unknown activity ids", () => {
  const exact = buildActivityUsageSpreadsheet({
    periods: [period("AS-1", "GHOST", "2026-10-01", "0.1", "0.1"), period("AS-2", "GHOST", "2026-10-01", "0.2", "0.2")],
    activities,
    metric: "units",
    scope: "all",
  });
  assert.equal(exact.rows[0]?.activityId, "GHOST");
  assert.equal(exact.rows[0]?.label, "GHOST");
  assert.equal(exact.rows[0]?.values[0]?.value, "0.3");
  assert.equal(exact.rows[0]?.total, "0.3");
});

test("activity usage profile aggregates the same stored facts into one bar per period", () => {
  const model = buildActivityUsageSpreadsheet({ periods, activities, metric: "units", scope: "all" });
  const profile = buildActivityUsageProfile(model);
  assert.deepEqual(profile.points.map((point) => [point.periodStart, point.value]), [
    ["2026-10-01", "9"],
    ["2026-11-01", "7"],
  ]);
  assert.equal(profile.total, "16");
  assert.equal(profile.peak, "9");
  assert.equal(buildActivityUsageProfile(buildActivityUsageSpreadsheet({ periods: [], activities, metric: "units", scope: "all" })).peak, null);
});

test("activity usage spreadsheet renders read-only cells, totals and escaped labels", () => {
  const html = renderActivityUsage({
    view: "spreadsheet",
    source: source(),
    activities: [{ id: "A110", code: "A110", name: "<b>Design</b>" }],
    selectedIds: [],
    locale: "en",
    prefs: ACTIVITY_USAGE_DEFAULT_PREFS,
  });
  assert.match(html, /data-usage-view="spreadsheet"/);
  assert.match(html, /data-usage-metric="units"/);
  assert.match(html, /data-usage-scope="all"/);
  assert.match(html, /data-usage-cell data-activity-id="A110" data-period-start="2026-10-01" data-value="3"/);
  assert.match(html, /data-usage-period-total data-period-start="2026-10-01" data-value="9"/);
  assert.match(html, /data-usage-grand-total data-value="16"/);
  assert.match(html, /data-usage-row-total="6"/);
  assert.doesNotMatch(html, /<b>Design<\/b>/);
  assert.match(html, /&lt;b&gt;Design&lt;\/b&gt;/);
  assert.match(html, /Read-only projection of 5 stored assignment period/);
});

test("activity usage renderer explains loading, errors, empty projects and empty scopes", () => {
  const loading = renderActivityUsage({
    view: "profile",
    source: source({ status: "loading", periods: [] }),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: ACTIVITY_USAGE_DEFAULT_PREFS,
  });
  assert.match(loading, /data-usage-status="loading"/);
  const error = renderActivityUsage({
    view: "spreadsheet",
    source: source({ status: "error", errorCode: "READ_FAILED", periods: [] }),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: ACTIVITY_USAGE_DEFAULT_PREFS,
  });
  assert.match(error, /data-usage-status="error"/);
  assert.match(error, /READ_FAILED/);
  const empty = renderActivityUsage({
    view: "spreadsheet",
    source: source({ periods: [] }),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: ACTIVITY_USAGE_DEFAULT_PREFS,
  });
  assert.match(empty, /data-usage-status="empty"/);
  const scopeEmpty = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "units", scope: "selected" },
  });
  assert.match(scopeEmpty, /data-usage-status="scope-empty"/);
});

test("activity usage profile renderer labels each bar and uses presentation prefs", () => {
  const html = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "cost", scope: "all" },
  });
  assert.match(html, /data-usage-view="profile"/);
  assert.match(html, /data-usage-metric="cost"/);
  assert.match(html, /data-usage-profile-bar data-period-start="2026-10-01" data-value="975.5"/);
  assert.match(html, /data-usage-profile-bar data-period-start="2026-11-01" data-value="700"/);
  assert.match(html, /style="height:100%"/);
  assert.match(html, /style="height:72%"/);
  assert.match(html, /data-usage-profile-summary/);
  assert.match(html, /total 1675.5/);
  assert.match(html, /peak 975.5/);
});

test("activity usage renderer localizes Persian headings and controls", () => {
  const html = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "fa-IR",
    prefs: ACTIVITY_USAGE_DEFAULT_PREFS,
  });
  assert.match(html, /نیم‌رخ مصرف فعالیت/);
  assert.match(html, /همهٔ فعالیت‌ها/);
  assert.match(html, /واحدها/);
});

test("activity usage preferences round-trip per tenant and project and survive failures", () => {
  const rows = new Map<string, string>();
  const storage = {
    getItem: (key: string) => rows.get(key) ?? null,
    setItem: (key: string, value: string) => { rows.set(key, value); },
  };
  const context = { tenant_id: "tenant-1", project_id: "preview-rps-01" };
  assert.deepEqual(readActivityUsagePrefs(storage, context), ACTIVITY_USAGE_DEFAULT_PREFS);
  storeActivityUsagePrefs(storage, context, { metric: "cost", scope: "selected" });
  assert.deepEqual(readActivityUsagePrefs(storage, context), { metric: "cost", scope: "selected" });
  assert.deepEqual(readActivityUsagePrefs(storage, { ...context, project_id: "other" }), ACTIVITY_USAGE_DEFAULT_PREFS);
  rows.set("cubi:workspace:activity-usage:tenant-1:preview-rps-01", "not-json");
  assert.deepEqual(readActivityUsagePrefs(storage, context), ACTIVITY_USAGE_DEFAULT_PREFS);
  assert.deepEqual(normalizeActivityUsagePrefs({ metric: "cost", scope: "bogus" }), { metric: "cost", scope: "all" });
  assert.deepEqual(normalizeActivityUsagePrefs(null), ACTIVITY_USAGE_DEFAULT_PREFS);
  const broken = { getItem: () => { throw new Error("denied"); }, setItem: () => { throw new Error("denied"); } };
  assert.deepEqual(readActivityUsagePrefs(broken, context), ACTIVITY_USAGE_DEFAULT_PREFS);
  assert.deepEqual(storeActivityUsagePrefs(broken, context, { metric: "cost", scope: "selected" }), { metric: "cost", scope: "selected" });
});

test("activity usage profile applies the Profile Options legend, 3D bars and background", () => {
  const html = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "units", scope: "all" },
    profileOptions: { showLegend: true, threeDBars: true, backgroundColor: "#102030", financialPeriods: false },
  });
  assert.match(html, /class="cp-usage-profile-chart is-3d" data-usage-profile-chart style="background-color:#102030"/);
  assert.match(html, /data-usage-profile-legend/);
  assert.match(html, /Units per stored period/);
  // Help p.396 options are presentation-only: the bars keep the same stored values.
  assert.match(html, /data-usage-profile-bar data-period-start="2026-10-01" data-value="9"/);
  const plain = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "units", scope: "all" },
  });
  assert.doesNotMatch(plain, /data-usage-profile-legend/);
  assert.doesNotMatch(plain, /is-3d/);
  assert.doesNotMatch(plain, /background-color:/);
});

const periodSeries: EarnedValuePeriodSeries = {
  baselineId: "BL-1",
  currency: "USD",
  dataDate: "2026-11-03",
  periodEarnedValueAvailable: false,
  periods: [
    {
      periodId: "P1", name: "Nov 1–4", startDate: "2026-11-01", endDate: "2026-11-04", status: "OPEN",
      plannedValue: "400", periodPlannedValue: "400", periodActualCost: "300",
      cumulativeActualCost: "300", actualActivityCount: 1, pvMethod: "PERCENT_COMPLETE",
    },
    {
      periodId: "P2", name: "Nov 5–13", startDate: "2026-11-05", endDate: "2026-11-13", status: "OPEN",
      plannedValue: "900", periodPlannedValue: "500", periodActualCost: "500",
      cumulativeActualCost: "800", actualActivityCount: 2, pvMethod: "PERCENT_COMPLETE",
    },
  ],
  unassignedPeriodActuals: [{ periodId: "PX", periodActualCost: "25", activityCount: 1 }],
  currentEarnedValue: {
    plannedValue: "900", earnedValue: "450", actualCost: "850", costVariance: "-400",
    scheduleVariance: "-450", costPerformanceIndex: "0.5294", schedulePerformanceIndex: "0.5",
    etcMethod: "REMAINING_COST", budgetAtCompletion: "1500", estimateToComplete: "650",
    estimateAtCompletion: "1500", varianceAtCompletion: "0", performanceFactor: null,
  },
  totals: {
    storedPeriodActualCost: "800", unassignedPeriodActualCost: "25", plannedValue: "900",
    earnedValue: "450", actualCost: "850", budgetAtCompletion: "1500",
  },
  limitations: [
    "EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT",
    "PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES",
    "PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END",
    "PERIOD_ACTUAL_COST_EXCLUDES_UNASSIGNED_PERIODS",
  ],
};

function financialProfileSource(overrides: Partial<EarnedValuePeriodSeriesSource> = {}): EarnedValuePeriodSeriesSource {
  return { status: "loaded", errorCode: null, series: periodSeries, ...overrides };
}

test("the financial-period option plots stored period PV/AC and the current EV snapshot", () => {
  const html = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "units", scope: "all" },
    profileOptions: { ...PROFILE_OPTIONS_DEFAULTS, financialPeriods: true },
    periodSeries: financialProfileSource(),
  });
  assert.match(html, /data-financial-periods data-financial-status="loaded"/);
  assert.match(html, /data-financial-period="P1"/);
  assert.match(html, /data-financial-period="P2"/);
  assert.match(html, /data-financial-period-planned-value="400"/);
  assert.match(html, /data-financial-period-actual-cost="500"/);
  assert.match(html, /data-financial-period-row="P2"/);
  assert.match(html, /data-financial-cell="cumulative-actual-cost">800/);
  assert.match(html, /data-financial-snapshot-item="ev"><dt>Earned Value<\/dt><dd>450/);
  assert.match(html, /Current Earned Value at 2026-11-03/);
  assert.match(html, /data-financial-cell="stored-period-actual-total">800/);
  assert.match(html, /data-financial-unassigned-period="PX"/);
  assert.match(html, /data-financial-limitation="EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT"/);
  assert.match(html, /historical per-period Earned Value is not stored/);
});

test("the financial-period section stays hidden while its option is off", () => {
  const html = renderActivityUsage({
    view: "profile",
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "units", scope: "all" },
    profileOptions: PROFILE_OPTIONS_DEFAULTS,
    periodSeries: financialProfileSource(),
  });
  assert.doesNotMatch(html, /data-financial-periods/);
});

test("the financial-period section reports loading and baseline/series errors honestly", () => {
  const base = {
    view: "profile" as const,
    source: source(),
    activities,
    selectedIds: [],
    locale: "en",
    prefs: { metric: "units" as const, scope: "all" as const },
    profileOptions: { ...PROFILE_OPTIONS_DEFAULTS, financialPeriods: true },
  };
  const loading = renderActivityUsage({ ...base, periodSeries: { status: "loading", errorCode: null, series: null } });
  assert.match(loading, /data-financial-status="loading"/);
  assert.doesNotMatch(loading, /data-financial-snapshot/);
  const baseline = renderActivityUsage({ ...base, periodSeries: { status: "error", errorCode: "BASELINE_REQUIRED", series: null } });
  assert.match(baseline, /No active baseline is available/);
  assert.match(baseline, /BASELINE_REQUIRED/);
  const empty = renderActivityUsage({
    ...base,
    periodSeries: { status: "loaded", errorCode: null, series: { ...periodSeries, periods: [] } },
  });
  assert.match(empty, /data-financial-status="empty"/);
  assert.match(empty, /No financial period is stored for this project/);
});
