import assert from "node:assert/strict";
import test from "node:test";

import type { AssignmentPeriod } from "./workspace-assignments.js";
import { createWorkspaceState } from "./workspace-model.js";
import {
  renderMainWorkspace,
  workspaceMenuItems,
  type WorkspaceContextTarget,
} from "./workspace-view.js";
import {
  ACTIVITY_USAGE_DEFAULT_PREFS,
  buildActivityUsageSpreadsheet,
  renderActivityUsage,
  type ActivityUsageFieldId,
} from "./workspace-activity-usage.js";
import {
  ACTIVITY_USAGE_DEFAULT_FIELDS,
  ACTIVITY_USAGE_FIELD_CATALOGUE,
  ACTIVITY_USAGE_FIELD_PRESETS,
  ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON,
  ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  ACTIVITY_USAGE_STORED_FIELD_IDS,
  activityUsageAverageDivisor,
  activityUsageFieldDefinition,
  activityUsageFieldLabel,
  activityUsageMetricField,
  activityUsageScopedKey,
  activityUsageSectionLabel,
  activityUsageSpreadsheetMenuItems,
  addActivityUsageField,
  addAllActivityUsageFields,
  createActivityUsageFieldsDraft,
  hoursPerTimeperiod,
  moveActivityUsageField,
  moveActiveActivityUsageField,
  normalizeActivityUsageFields,
  normalizeActivityUsageSpreadsheetOptions,
  positiveDecimalText,
  readActivityUsageFields,
  readActivityUsageSpreadsheetOptions,
  removeAllActivityUsageFields,
  removeActivityUsageField,
  renderActivityUsageFieldsBody,
  renderActivityUsageFieldsDialog,
  renderActivityUsageOptionsBody,
  renderActivityUsageOptionsDialog,
  selectActivityUsageField,
  storeActivityUsageFields,
  storeActivityUsageSpreadsheetOptions,
  workingDaysInInterval,
} from "./workspace-usage-spreadsheet-options.js";

const CONTEXT = { tenant_id: "tenant-1", project_id: "preview-rps-01" };

function memoryStorage() {
  const rows = new Map<string, string>();
  return {
    rows,
    getItem: (key: string) => rows.get(key) ?? null,
    setItem: (key: string, value: string) => {
      rows.set(key, value);
    },
  };
}

function period(
  assignmentId: string,
  activityId: string,
  periodStart: string,
  units: string,
  cost: string,
  remainingUnits: string | null = null,
  remainingCost: string | null = null,
): AssignmentPeriod {
  return {
    assignmentId,
    activityId,
    resourceId: "R1",
    periodStart,
    units,
    cost,
    remainingUnits,
    remainingCost,
    origin: "MANUAL",
  };
}

const activities = [
  { id: "A110", code: "A110", name: "Design" },
  { id: "A120", code: "A120", name: "Procure" },
];

const periods: AssignmentPeriod[] = [
  period("AS-1", "A120", "2026-10-01", "6", "600", "2", "200"),
  period("AS-1", "A120", "2026-11-01", "4", "400", null, null),
  period("AS-1", "A110", "2026-10-01", "2", "250", "1", "100"),
  period("AS-2", "A110", "2026-10-01", "1", "125.5", "0.5", "50"),
  period("AS-2", "A110", "2026-11-01", "3", "300", null, null),
];

function fieldsModel(fields: readonly ActivityUsageFieldId[]) {
  return buildActivityUsageSpreadsheet({
    periods,
    activities,
    metric: "units",
    scope: "all",
    fields,
  });
}

// ------------------------------------------------------------------ catalogue

test("the field catalogue carries only the stored series as selectable fields", () => {
  assert.deepEqual(
    ACTIVITY_USAGE_FIELD_CATALOGUE.map((field) => [field.id, field.section, field.kind, field.stored]),
    [
      ["budgeted_units", "time-interval", "units", true],
      ["budgeted_cost", "time-interval", "cost", true],
      ["remaining_units", "time-interval", "units", true],
      ["remaining_cost", "time-interval", "cost", true],
      ["period_planned_value", "financial-period", "cost", false],
      ["period_actual_cost", "financial-period", "cost", false],
      ["cumulative_actual_cost", "financial-period", "cost", false],
    ],
  );
  assert.deepEqual([...ACTIVITY_USAGE_STORED_FIELD_IDS], [
    "budgeted_units",
    "budgeted_cost",
    "remaining_units",
    "remaining_cost",
  ]);
  assert.deepEqual([...ACTIVITY_USAGE_DEFAULT_FIELDS], ["budgeted_units", "budgeted_cost"]);
  // Help p.42 spells these two fields "Budgeted or Planned Units" and "Remaining
  // (Early) Units" (:19922-19923); the chooser keeps that wording.
  assert.equal(activityUsageFieldLabel("remaining_units", "en"), "Remaining (Early) Units");
  assert.equal(activityUsageFieldLabel("budgeted_units", "en"), "Budgeted or Planned Units");
  assert.equal(activityUsageFieldLabel("remaining_cost", "fa-IR"), "هزینهٔ باقی‌مانده (زودرس)");
  assert.equal(activityUsageFieldLabel("nope" as ActivityUsageFieldId, "en"), "nope");
  assert.equal(activityUsageFieldDefinition("period_actual_cost")?.stored, false);
  assert.equal(activityUsageFieldDefinition("ghost"), null);
  assert.equal(activityUsageMetricField("cost"), "budgeted_cost");
  assert.equal(activityUsageMetricField("units"), "budgeted_units");
  assert.equal(activityUsageSectionLabel("financial-period", "en"), "Financial Period Value");
  assert.equal(activityUsageSectionLabel("time-interval", "fa-IR"), "بازهٔ زمانی");
  // The unavailable reason is Help's own precondition (:19703-19705), stated in both locales.
  assert.match(ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON.en, /must be defined on the User Preferences, Application tab/);
  assert.match(ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON.fa, /سربرهٔ Application/);
});

test("normalizing a stored selection keeps order and refuses empties", () => {
  assert.deepEqual(
    normalizeActivityUsageFields(["remaining_cost", "budgeted_units", "remaining_cost"]),
    ["remaining_cost", "budgeted_units"],
  );
  // Unknown names, a Financial Period Value field CUBI cannot read, and junk rows
  // drop out rather than printing an empty column.
  assert.deepEqual(normalizeActivityUsageFields(["period_actual_cost", "ghost", 7, null]), [
    "budgeted_units",
    "budgeted_cost",
  ]);
  assert.deepEqual(normalizeActivityUsageFields([]), [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
  assert.deepEqual(normalizeActivityUsageFields(null), [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
  assert.deepEqual(normalizeActivityUsageFields("budgeted_units"), [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
});

test("the predefined field sets match the stored catalogue and the menu names them", () => {
  assert.deepEqual(
    ACTIVITY_USAGE_FIELD_PRESETS.map((preset) => preset.id),
    ["budgeted-units", "budgeted-cost", "budgeted-and-remaining", "all-stored"],
  );
  for (const preset of ACTIVITY_USAGE_FIELD_PRESETS) {
    assert.ok(preset.fields.length, `${preset.id} must select something`);
    for (const id of preset.fields) assert.equal(activityUsageFieldDefinition(id)?.stored, true);
  }
  assert.deepEqual([...ACTIVITY_USAGE_FIELD_PRESETS[3]!.fields], [...ACTIVITY_USAGE_STORED_FIELD_IDS]);
  const menu = activityUsageSpreadsheetMenuItems("en");
  assert.deepEqual(menu.map((item) => item.command), ["usage-fields", "usage-spreadsheet-options"]);
  assert.equal(menu[0]?.label, "Spreadsheet Fields");
  assert.deepEqual(
    menu[0]?.children?.map((child) => child.command),
    [
      "usage-fields-preset:budgeted-units",
      "usage-fields-preset:budgeted-cost",
      "usage-fields-preset:budgeted-and-remaining",
      "usage-fields-preset:all-stored",
      "usage-fields-customize",
    ],
  );
  // Help :19782 right-click path and :19700-19701 Customize path both appear; the
  // separator marks Customize apart from the predefined set.
  assert.equal(menu[0]?.children?.[4]?.label, "Customize…");
  assert.equal(menu[0]?.children?.[4]?.separatorBefore, true);
  assert.equal(menu[1]?.separatorBefore, true);
  const fa = activityUsageSpreadsheetMenuItems("fa-IR");
  assert.equal(fa[0]?.label, "فیلدهای صفحه‌گسترده");
  assert.equal(fa[1]?.label, "گزینه‌های صفحه‌گسترده…");
  assert.equal(fa[0]?.children?.[0]?.label, "واحدهای بودجه‌ای یا برنامه‌ریزی‌شده");
});

// ------------------------------------------------------------------ storage

test("the chosen fields round-trip per tenant and project", () => {
  const storage = memoryStorage();
  assert.deepEqual(readActivityUsageFields(storage, CONTEXT), [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
  assert.deepEqual(
    storeActivityUsageFields(storage, CONTEXT, ["budgeted_cost", "period_actual_cost", "budgeted_cost"]),
    ["budgeted_cost"],
  );
  assert.deepEqual(readActivityUsageFields(storage, CONTEXT), ["budgeted_cost"]);
  assert.equal(
    activityUsageScopedKey("cubi:workspace:activity-usage-fields:v1", CONTEXT),
    "cubi:workspace:activity-usage-fields:v1:tenant-1:preview-rps-01",
  );
  assert.deepEqual(readActivityUsageFields(storage, { ...CONTEXT, project_id: "other" }), [
    ...ACTIVITY_USAGE_DEFAULT_FIELDS,
  ]);
  assert.deepEqual(readActivityUsageFields(storage, { tenant_id: "tenant-2", project_id: "preview-rps-01" }), [
    ...ACTIVITY_USAGE_DEFAULT_FIELDS,
  ]);
});

test("usage field and option storage survives junk, denial and absence", () => {
  const storage = memoryStorage();
  storage.rows.set(activityUsageScopedKey("cubi:workspace:activity-usage-fields:v1", CONTEXT), "not-json");
  assert.deepEqual(readActivityUsageFields(storage, CONTEXT), [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
  storage.rows.set(
    activityUsageScopedKey("cubi:workspace:activity-usage-spreadsheet-options:v1", CONTEXT),
    '{"calculateAverage":"yes","divideIntervalTotalsBy":-4,"unitOfMeasure":"months"}',
  );
  assert.deepEqual(readActivityUsageSpreadsheetOptions(storage, CONTEXT), {
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  });
  const broken = {
    getItem: () => {
      throw new Error("denied");
    },
    setItem: () => {
      throw new Error("denied");
    },
  };
  assert.deepEqual(readActivityUsageFields(broken, CONTEXT), [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
  assert.deepEqual(storeActivityUsageFields(broken, CONTEXT, ["remaining_units"]), ["remaining_units"]);
  assert.deepEqual(readActivityUsageSpreadsheetOptions(null, CONTEXT), {
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  });
  assert.deepEqual(storeActivityUsageSpreadsheetOptions(null, CONTEXT, { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, calculateAverage: true }), {
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
    calculateAverage: true,
  });
  assert.deepEqual(storeActivityUsageFields(null, CONTEXT, ["budgeted_cost"]), ["budgeted_cost"]);
});

test("spreadsheet options round-trip and normalize each Help control", () => {
  const storage = memoryStorage();
  const chosen = {
    calculateAverage: true,
    divideIntervalTotalsBy: "40",
    baseOnHoursPerTimeperiod: false,
    unitOfMeasure: "weeks" as const,
  };
  assert.deepEqual(readActivityUsageSpreadsheetOptions(storage, CONTEXT), {
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  });
  assert.deepEqual(storeActivityUsageSpreadsheetOptions(storage, CONTEXT, chosen), chosen);
  assert.deepEqual(readActivityUsageSpreadsheetOptions(storage, CONTEXT), chosen);
  assert.deepEqual(normalizeActivityUsageSpreadsheetOptions(null), {
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  });
  assert.deepEqual(normalizeActivityUsageSpreadsheetOptions({ calculateAverage: true, divideIntervalTotalsBy: " 7.5 " }), {
    calculateAverage: true,
    divideIntervalTotalsBy: "7.5",
    baseOnHoursPerTimeperiod: false,
    unitOfMeasure: "days",
  });
  // A zero, negative or non-numeric increment cannot divide anything.
  assert.equal(positiveDecimalText("0"), null);
  assert.equal(positiveDecimalText("-2"), null);
  assert.equal(positiveDecimalText("abc"), null);
  assert.equal(positiveDecimalText(""), null);
  assert.equal(positiveDecimalText(null), null);
  assert.equal(positiveDecimalText(0), null);
  assert.equal(positiveDecimalText(8), "8");
  assert.equal(positiveDecimalText(Number.NaN), null);
  assert.deepEqual(normalizeActivityUsageSpreadsheetOptions({ unitOfMeasure: "months" }).unitOfMeasure, "days");
});

// ------------------------------------------------------------------ averaging

test("hours per timeperiod follows Help's 8h day and 40h week pattern", () => {
  // :36602-36604: 8h for a Day interval, 40h for a Week interval. Two Mondays are
  // a 7-day interval, so the automatic increment is five working days.
  assert.equal(hoursPerTimeperiod(["2026-11-02", "2026-11-09"], "weeks"), 40);
  assert.equal(workingDaysInInterval("2026-11-02", 7), 5);
  // A Thursday-to-Monday interval carries two working days.
  assert.equal(workingDaysInInterval("2026-10-01", 4), 2);
  assert.equal(hoursPerTimeperiod(["2026-10-01", "2026-10-05"], "days"), 16);
  // A single period falls back to the Unit of Measure; a weekend day still divides
  // by one workday rather than by zero.
  assert.equal(hoursPerTimeperiod(["2026-11-07"], "days"), 8);
  assert.equal(hoursPerTimeperiod([], "weeks"), null);
  assert.equal(hoursPerTimeperiod(["nonsense"], "days"), null);
  assert.equal(workingDaysInInterval("2026-11-02", 0), 0);
});

test("the average divisor resolves the three dialog controls into one increment", () => {
  const weekly = ["2026-11-02", "2026-11-09"];
  assert.deepEqual(activityUsageAverageDivisor({ ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS }, weekly), {
    divisor: null,
    basis: null,
    reason: null,
  });
  assert.deepEqual(
    activityUsageAverageDivisor({ ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, divideIntervalTotalsBy: "5" }, weekly),
    { divisor: null, basis: null, reason: null },
  );
  assert.deepEqual(
    activityUsageAverageDivisor({
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      divideIntervalTotalsBy: "5",
    }, weekly),
    { divisor: 5, basis: "manual", reason: null },
  );
  assert.deepEqual(
    activityUsageAverageDivisor({
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      baseOnHoursPerTimeperiod: true,
    }, weekly),
    { divisor: 40, basis: "hours", reason: null },
  );
  // Calculate Average with no increment says so instead of dividing by nothing.
  const stalled = activityUsageAverageDivisor({ ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, calculateAverage: true }, weekly);
  assert.equal(stalled.divisor, null);
  assert.match(stalled.reason?.en ?? "", /no positive number/);
  assert.match(stalled.reason?.fa ?? "", /تقسیم نمی‌شوند/);
  // With no readable interval, a typed increment still divides; with neither, the
  // totals stay undivided. Both say why.
  const fallback = activityUsageAverageDivisor({
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
    calculateAverage: true,
    baseOnHoursPerTimeperiod: true,
    divideIntervalTotalsBy: "3",
  }, []);
  assert.equal(fallback.divisor, 3);
  assert.equal(fallback.basis, "manual");
  assert.match(fallback.reason?.en ?? "", /typed increment is used instead/);
  const lost = activityUsageAverageDivisor({
    ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
    calculateAverage: true,
    baseOnHoursPerTimeperiod: true,
  }, []);
  assert.equal(lost.divisor, null);
  assert.match(lost.reason?.en ?? "", /shown undivided/);
});

// ------------------------------------------------------------------ model

test("multiple Selected Options fields each get their own rows and totals", () => {
  const model = fieldsModel(["budgeted_units", "budgeted_cost", "remaining_units"]);
  assert.deepEqual(model.fields, ["budgeted_units", "budgeted_cost", "remaining_units"]);
  assert.deepEqual(model.series.map((series) => [series.fieldId, series.kind, series.storedCellCount]), [
    ["budgeted_units", "units", 4],
    ["budgeted_cost", "cost", 4],
    ["remaining_units", "units", 2],
  ]);
  // The primary series stays the shape single-field callers already read.
  assert.deepEqual(model.rows.map((row) => [row.activityId, row.fieldId, row.total]), [
    ["A110", "budgeted_units", "6"],
    ["A120", "budgeted_units", "10"],
  ]);
  assert.deepEqual(model.periodTotals.map((cell) => cell.value), ["9", "7"]);
  assert.equal(model.grandTotal, "16");
  assert.equal(model.series[1]?.grandTotal, "1675.5");
  assert.deepEqual(model.series[2]?.rows.map((row) => [row.activityId, row.fieldLabel, row.total]), [
    ["A110", "Remaining (Early) Units", "1.5"],
    ["A120", "Remaining (Early) Units", "2"],
  ]);
  // Each row knows its field, so the renderer can group without guessing.
  assert.deepEqual(
    model.series.flatMap((series) => series.rows.map((row) => [row.activityId, row.fieldId])),
    [
      ["A110", "budgeted_units"],
      ["A120", "budgeted_units"],
      ["A110", "budgeted_cost"],
      ["A120", "budgeted_cost"],
      ["A110", "remaining_units"],
      ["A120", "remaining_units"],
    ],
  );
  // The November column stays null for this field instead of printing a zero.
  assert.deepEqual(model.series[2]?.periodTotals.map((cell) => cell.value), ["3.5", null]);
  assert.equal(model.series[2]?.grandTotal, "3.5");
});

test("an absent selection keeps the metric-derived single field", () => {
  const legacy = buildActivityUsageSpreadsheet({ periods, activities, metric: "cost", scope: "all" });
  assert.deepEqual(legacy.fields, ["budgeted_cost"]);
  assert.equal(legacy.series.length, 1);
  assert.equal(legacy.grandTotal, "1675.5");
  const units = buildActivityUsageSpreadsheet({
    periods,
    activities,
    metric: "units",
    scope: "all",
    fields: undefined,
  });
  assert.deepEqual(units.fields, ["budgeted_units"]);
});

test("Calculate Average divides the stored interval totals for display only", () => {
  const model = buildActivityUsageSpreadsheet({
    periods,
    activities,
    metric: "units",
    scope: "all",
    fields: ["budgeted_units"],
    spreadsheetOptions: {
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      divideIntervalTotalsBy: "2",
    },
  });
  assert.equal(model.divisor, 2);
  assert.equal(model.divisorBasis, "manual");
  assert.equal(model.divisorReason, null);
  assert.deepEqual(model.rows[0]?.values.map((cell) => cell.value), ["1.5", "1.5"]);
  assert.equal(model.rows[0]?.total, "3");
  assert.deepEqual(model.rows[1]?.values.map((cell) => cell.value), ["3", "2"]);
  assert.deepEqual(model.periodTotals.map((cell) => cell.value), ["4.5", "3.5"]);
  assert.equal(model.grandTotal, "8");
  // The automatic increment divides by the hours the interval carries.
  const weeklyPeriods = [
    period("AS-1", "A110", "2026-11-02", "80", "800"),
    period("AS-1", "A110", "2026-11-09", "40", "400"),
  ];
  const auto = buildActivityUsageSpreadsheet({
    periods: weeklyPeriods,
    activities: [{ id: "A110", code: "A110", name: "Design" }],
    metric: "units",
    scope: "all",
    fields: ["budgeted_units"],
    spreadsheetOptions: {
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      baseOnHoursPerTimeperiod: true,
      unitOfMeasure: "weeks",
    },
  });
  assert.equal(auto.divisor, 40);
  assert.equal(auto.divisorBasis, "hours");
  assert.deepEqual(auto.rows[0]?.values.map((cell) => cell.value), ["2", "1"]);
  // Marked but unusable: the projection stays the stored sum and says why.
  const stalled = buildActivityUsageSpreadsheet({
    periods,
    activities,
    metric: "units",
    scope: "all",
    fields: ["budgeted_units"],
    spreadsheetOptions: { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, calculateAverage: true },
  });
  assert.equal(stalled.divisor, null);
  assert.match(stalled.divisorReason?.en ?? "", /Calculate Average is marked/);
  assert.deepEqual(stalled.periodTotals.map((cell) => cell.value), ["9", "7"]);
});

// ------------------------------------------------------------------ renderer

function spreadsheetHtml(
  overrides: Partial<Parameters<typeof renderActivityUsage>[0]> = {},
): string {
  return renderActivityUsage({
    view: "spreadsheet",
    source: { status: "loaded", errorCode: null, periods },
    activities,
    selectedIds: [],
    locale: "en",
    prefs: ACTIVITY_USAGE_DEFAULT_PREFS,
    ...overrides,
  });
}

test("the spreadsheet renders one row group and one total row per selected field", () => {
  const html = spreadsheetHtml({ fields: ["budgeted_units", "remaining_units"] });
  assert.match(
    html,
    /<div class="cp-usage-surface" data-usage-view="spreadsheet" data-usage-metric="units" data-usage-scope="all" data-usage-fields="budgeted_units remaining_units" data-usage-pane="bottom">/,
  );
  assert.match(html, /<table class="cp-usage-table cp-usage-table-multi-field">/);
  assert.match(html, /<th scope="col" class="cp-usage-activity">Activity<\/th><th scope="col" class="cp-usage-field">Field<\/th>/);
  assert.match(html, /<th scope="row" class="cp-usage-activity" data-usage-activity="A110" rowspan="2"><span>A110 Design<\/span><small>A110<\/small><\/th>/);
  assert.match(html, /<tr data-usage-row data-activity-id="A110" data-usage-field="budgeted_units" data-usage-row-total="6">/);
  assert.match(html, /<tr data-usage-row data-activity-id="A110" data-usage-field="remaining_units" data-usage-row-total="1.5">/);
  assert.match(html, /<th scope="row" class="cp-usage-field" data-usage-field-label="remaining_units">Remaining \(Early\) Units<\/th>/);
  assert.match(html, /<td data-usage-cell data-activity-id="A110" data-period-start="2026-10-01" data-value="1.5" data-usage-field="remaining_units">1.5<\/td>/);
  assert.match(html, /<td data-usage-cell data-activity-id="A110" data-period-start="2026-11-01" data-value="" data-usage-field="remaining_units">—<\/td>/);
  assert.match(html, /<tr data-usage-total-row data-usage-field="remaining_units"><th scope="row">Total · Remaining \(Early\) Units<\/th>/);
  assert.match(html, /<td data-usage-period-total data-period-start="2026-10-01" data-value="3.5" data-usage-field="remaining_units">3.5<\/td>/);
  assert.match(html, /<td class="cp-usage-total" data-usage-grand-total data-value="3.5">3.5<\/td>/);
  // The chooser and the options dialog are reachable from the surface itself, and the
  // header states which fields the grid carries.
  assert.match(html, /<button type="button" data-usage-fields-open>Spreadsheet Fields…<\/button>/);
  assert.match(html, /<button type="button" data-usage-options-open>Spreadsheet Options…<\/button>/);
  assert.match(html, /<span class="cp-usage-fields-summary" data-usage-fields-summary>Fields: Budgeted or Planned Units, Remaining \(Early\) Units<\/span>/);
  // The units/cost dropdown belongs to the profile's Data tab; a grid that shows both
  // would carry a control that changes nothing.
  assert.doesNotMatch(html, /<select data-usage-metric/);
});

test("a single selected field keeps the plain usage grid", () => {
  const html = spreadsheetHtml({ fields: ["budgeted_cost"] });
  assert.match(html, /data-usage-fields="budgeted_cost"/);
  assert.doesNotMatch(html, /cp-usage-table-multi-field/);
  assert.doesNotMatch(html, /<th scope="col" class="cp-usage-field">Field<\/th>/);
  assert.doesNotMatch(html, /rowspan="2"/);
  assert.match(html, /<tr data-usage-total-row data-usage-field="budgeted_cost"><th scope="row">Total<\/th>/);
  assert.match(html, /Fields: Budgeted or Planned Cost/);
});

test("a selected field with no stored value says so instead of printing zeros", () => {
  const html = spreadsheetHtml({
    fields: ["budgeted_units", "budgeted_cost", "remaining_cost"],
    source: { status: "loaded", errorCode: null, periods: [period("AS-1", "A110", "2026-10-01", "5", "50")] },
  });
  assert.equal((html.match(/data-usage-field-state="empty"/g) ?? []).length, 1);
  assert.match(html, /No stored value carries Remaining \(Early\) Cost for these activities\./);
  assert.doesNotMatch(html, /carries Budgeted or Planned Cost/);
  assert.match(html, /<td data-usage-cell data-activity-id="A110" data-period-start="2026-10-01" data-value="" data-usage-field="remaining_cost">—<\/td>/);
  assert.match(html, /<tr data-usage-total-row data-usage-field="remaining_cost"><th scope="row">Total · Remaining \(Early\) Cost<\/th>/);
  assert.match(html, /<td class="cp-usage-total" data-usage-grand-total data-value="">—<\/td>/);
});

test("the spreadsheet surface names the averaging increment it applied", () => {
  const manual = spreadsheetHtml({
    fields: ["budgeted_units"],
    spreadsheetOptions: {
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      divideIntervalTotalsBy: "2",
    },
  });
  assert.match(manual, /data-usage-avg-divisor="2"/);
  assert.match(manual, /Calculate Average divides each interval total by 2\./);
  assert.match(manual, /data-usage-cell data-activity-id="A110" data-period-start="2026-10-01" data-value="1.5"/);
  // The fixture's stored periods are a month apart, so the automatic increment is the
  // working hours that interval carries (22 workdays × 8h).
  const auto = spreadsheetHtml({
    fields: ["budgeted_units"],
    spreadsheetOptions: {
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      baseOnHoursPerTimeperiod: true,
    },
  });
  assert.match(auto, /data-usage-avg-divisor="176"/);
  assert.match(auto, /divides each interval total by 176, the hours stored for the interval/);
  const stalled = spreadsheetHtml({
    fields: ["budgeted_units"],
    spreadsheetOptions: { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, calculateAverage: true },
  });
  assert.doesNotMatch(stalled, /data-usage-avg-divisor=/);
  assert.match(stalled, /interval totals are shown undivided/);
  // Averaging never rewrites the source statement.
  assert.match(stalled, /Read-only projection of 5 stored assignment period/);
});

test("the usage grid, the chooser and the options dialog localize to Persian", () => {
  const html = spreadsheetHtml({ fields: ["budgeted_units", "remaining_units"], locale: "fa-IR" });
  assert.match(html, /صفحه‌گستردهٔ مصرف فعالیت/);
  assert.match(html, /فیلدها: واحدهای بودجه‌ای یا برنامه‌ریزی‌شده، واحدهای باقی‌مانده \(زودرس\)/);
  assert.match(html, /فیلدهای صفحه‌گسترده…/);
  assert.match(html, /گزینه‌های صفحه‌گسترده…/);
  assert.match(html, /<th scope="col" class="cp-usage-field">فیلد<\/th>/);
  assert.match(html, /جمع · واحدهای باقی‌مانده \(زودرس\)/);
  const body = renderActivityUsageFieldsBody({ locale: "fa-IR", draft: createActivityUsageFieldsDraft(["budgeted_cost"]) });
  assert.match(body, /گزینه‌های موجود/);
  assert.match(body, /گزینه‌های انتخاب‌شده/);
  assert.match(body, /باید دست‌کم یک فیلد برای نمایش در صفحه‌گسترده انتخاب شود\./);
  assert.match(body, /در دسترس نیست: دامنهٔ دوره‌های مالی/);
  const options = renderActivityUsageOptionsBody({
    locale: "fa-IR",
    options: { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, calculateAverage: true, baseOnHoursPerTimeperiod: true },
    autoHours: 40,
    effective: { divisor: 40, basis: "hours", reason: null },
  });
  assert.match(options, /محاسبهٔ میانگین/);
  assert.match(options, /بر پایهٔ ساعت هر دوره/);
  assert.match(options, /جمع هر دوره بر 40 تقسیم می‌شود \(ساعت هر دوره\)\./);
});

// ------------------------------------------------------------------ dialogs

test("the field chooser lists both Help sections and blocks what CUBI cannot read", () => {
  const body = renderActivityUsageFieldsBody({
    locale: "en",
    draft: createActivityUsageFieldsDraft(["budgeted_units"]),
  });
  assert.match(body, /<div class="cp-usage-fields-group" data-usage-field-section="time-interval">/);
  assert.match(body, /<div class="cp-usage-fields-group" data-usage-field-section="financial-period">/);
  assert.match(body, /<h4>Time Interval<\/h4>/);
  assert.match(body, /<h4>Financial Period Value<\/h4>/);
  assert.match(body, /<button type="button" role="option" aria-selected="true" data-usage-field-row="budgeted_units">/);
  // Already-selected fields leave Available Options, like the reference dialog.
  assert.doesNotMatch(body, /data-usage-field-available"><button[^>]*data-usage-field-row="budgeted_units"/);
  assert.match(body, /aria-selected="true" data-usage-field-row="budgeted_units">Budgeted or Planned Units<\/button>/);
  // The Financial Period Value rows stay visible, disabled, and carry Help's own reason.
  assert.match(
    body,
    /data-usage-field-row="period_actual_cost" disabled title="Not available: the range of financial periods to display as columns must be defined on the User Preferences, Application tab, which this build does not store\.">Period Actual Cost<\/button>/,
  );
  assert.match(body, /data-usage-field-row="remaining_units">Remaining \(Early\) Units<\/button>/);
  assert.match(body, /<section class="cp-usage-fields-selected">/);
  assert.match(body, /data-usage-field-selected/);
  assert.match(body, /data-usage-field-add>Add<\/button>/);
  assert.match(body, /data-usage-field-add-all>Add All<\/button>/);
  assert.match(body, /data-usage-field-remove>Remove<\/button>/);
  assert.doesNotMatch(body, /data-usage-field-remove-all disabled/);
  assert.match(body, /data-usage-field-move-left[^>]*>◀<\/button>/);
  assert.match(body, /data-usage-field-move-right[^>]*>▶<\/button>/);
  assert.match(body, /<p class="cp-usage-fields-error" data-usage-fields-error hidden>/);
  assert.match(body, /You must select at least one field to display in the spreadsheet\./);
  assert.match(body, /data-usage-fields-default>Default<\/button>/);
  assert.match(body, /data-usage-fields-cancel>Cancel<\/button>/);
  assert.match(body, /data-usage-fields-apply>Apply<\/button>/);
  assert.match(body, /data-usage-fields-ok>OK<\/button>/);
});

test("an emptied selection disables the row actions and can show the guard", () => {
  const body = renderActivityUsageFieldsBody({
    locale: "en",
    draft: { ...removeAllActivityUsageFields(createActivityUsageFieldsDraft(["budgeted_units"])), error: "at-least-one" },
  });
  assert.match(body, /<p class="cp-usage-fields-error" data-usage-fields-error>/);
  assert.doesNotMatch(body, /data-usage-fields-error" hidden|data-usage-fields-error hidden/);
  assert.match(body, /data-usage-field-add disabled/);
  assert.match(body, /data-usage-field-remove disabled/);
  assert.match(body, /data-usage-field-remove-all disabled/);
  assert.match(body, /data-usage-field-move-left disabled/);
  assert.match(body, /<p class="cp-usage-fields-none">No field is selected\.<\/p>/);
  // An emptied Time Interval section says so instead of rendering nothing.
  const none = renderActivityUsageFieldsBody({
    locale: "fa-IR",
    draft: createActivityUsageFieldsDraft(ACTIVITY_USAGE_STORED_FIELD_IDS),
  });
  assert.match(none, /<p class="cp-usage-fields-none">هیچ فیلدی در این بخش نیست\.<\/p>/);
});

test("the dialog frame is a modal with a body the opener repaints", () => {
  const dialog = renderActivityUsageFieldsDialog({
    locale: "en",
    draft: createActivityUsageFieldsDraft(ACTIVITY_USAGE_DEFAULT_FIELDS),
  });
  assert.match(dialog, /<dialog class="cp-usage-fields-dialog" data-usage-fields-dialog aria-label="Spreadsheet Fields">/);
  assert.match(dialog, /<div data-usage-fields-body>/);
  const optionsDialog = renderActivityUsageOptionsDialog({
    locale: "en",
    options: ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
    autoHours: 40,
    effective: { divisor: null, basis: null, reason: null },
  });
  assert.match(optionsDialog, /<dialog class="cp-usage-options-dialog" data-usage-options-dialog aria-label="Spreadsheet Options">/);
  assert.match(optionsDialog, /<div data-usage-options-body>/);
});

test("the options dialog mirrors Help p.167 and keeps the divisor read-only when automatic", () => {
  const manual = renderActivityUsageOptionsBody({
    locale: "en",
    options: { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS, calculateAverage: true, divideIntervalTotalsBy: "5" },
    autoHours: 40,
    effective: { divisor: 5, basis: "manual", reason: null },
  });
  assert.match(manual, /<legend>Calculate Average<\/legend>/);
  assert.match(manual, /<input type="checkbox" data-usage-option="calculateAverage" checked>/);
  assert.match(manual, /<input type="checkbox" data-usage-option="baseOnHoursPerTimeperiod">/);
  assert.match(manual, /<input type="text" inputmode="decimal" data-usage-option="divideIntervalTotalsBy" value="5" aria-label="Divide Interval Totals By">/);
  assert.match(manual, /<option value="hours">Hours<\/option><option value="days" selected>Days<\/option><option value="weeks">Weeks<\/option>/);
  assert.match(manual, /data-usage-options-state>Each interval total is divided by 5\./);
  assert.match(manual, /Averages divide the stored interval totals for display; the stored period facts are not changed\./);
  assert.match(manual, /data-usage-options-default>Default<\/button>/);
  assert.match(manual, /data-usage-options-apply>Apply<\/button>/);
  assert.match(manual, /data-usage-options-ok>OK<\/button>/);
  const automatic = renderActivityUsageOptionsBody({
    locale: "en",
    options: {
      calculateAverage: true,
      divideIntervalTotalsBy: "5",
      baseOnHoursPerTimeperiod: true,
      unitOfMeasure: "weeks",
    },
    autoHours: 40,
    effective: { divisor: 40, basis: "hours", reason: null },
  });
  // Help :36601-36604: the field shows the automatic increment, so it is not typed here.
  assert.match(automatic, /data-usage-option="divideIntervalTotalsBy" value="40" readonly/);
  assert.match(automatic, /<option value="weeks" selected>Weeks<\/option>/);
  assert.match(automatic, /Each interval total is divided by 40 \(hours per timeperiod\)\./);
  const off = renderActivityUsageOptionsBody({
    locale: "en",
    options: ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
    autoHours: 40,
    effective: { divisor: null, basis: null, reason: null },
  });
  assert.match(off, /data-usage-options-state>Interval totals are shown as stored sums\./);
  assert.match(off, /data-usage-option="divideIntervalTotalsBy" value="" aria-label/);
});

// ------------------------------------------------------------------ draft

test("the draft applies each numbered step of Help p.39 without writing data", () => {
  let draft = createActivityUsageFieldsDraft(ACTIVITY_USAGE_DEFAULT_FIELDS);
  assert.deepEqual(draft.selected, ["budgeted_units", "budgeted_cost"]);
  assert.equal(draft.active, "budgeted_units");
  // Step 2: select it in Available Options, then Add.
  draft = selectActivityUsageField(draft, "remaining_units");
  assert.equal(draft.active, "remaining_units");
  draft = addActivityUsageField(draft, draft.active ?? "");
  assert.deepEqual(draft.selected, ["budgeted_units", "budgeted_cost", "remaining_units"]);
  // A field that is already selected only moves focus; no duplicate row appears.
  draft = addActivityUsageField(draft, "budgeted_cost");
  assert.deepEqual(draft.selected, ["budgeted_units", "budgeted_cost", "remaining_units"]);
  assert.equal(draft.active, "budgeted_cost");
  // Step 6: reorder the Selected Options list; the ends stay put.
  draft = moveActivityUsageField(draft, "remaining_units", -1);
  assert.deepEqual(draft.selected, ["budgeted_units", "remaining_units", "budgeted_cost"]);
  draft = moveActivityUsageField(draft, "remaining_units", 1);
  assert.deepEqual(draft.selected, ["budgeted_units", "budgeted_cost", "remaining_units"]);
  assert.equal(moveActivityUsageField(draft, "ghost", -1), draft);
  draft = moveActiveActivityUsageField(draft, -1);
  assert.deepEqual(draft.selected, ["budgeted_units", "remaining_units", "budgeted_cost"]);
  // Step 4: remove one, step 3: add all that is left.
  draft = removeActivityUsageField(draft, "remaining_units");
  assert.deepEqual(draft.selected, ["budgeted_units", "budgeted_cost"]);
  assert.equal(draft.active, "budgeted_units");
  draft = addAllActivityUsageFields(draft);
  assert.deepEqual(draft.selected, [...ACTIVITY_USAGE_STORED_FIELD_IDS]);
  // The Financial Period Value fields stay unavailable, and an unknown id changes nothing.
  assert.equal(addActivityUsageField(draft, "period_actual_cost"), draft);
  assert.equal(selectActivityUsageField(draft, "period_actual_cost"), draft);
  assert.equal(addActivityUsageField(draft, "ghost"), draft);
  assert.equal(selectActivityUsageField(draft, null), draft);
  // Step 5: Remove All empties the list so OK can refuse it.
  draft = removeAllActivityUsageFields(draft);
  assert.deepEqual(draft.selected, []);
  assert.equal(draft.active, null);
  assert.equal(removeActivityUsageField(draft, "budgeted_units"), draft);
  assert.equal(moveActiveActivityUsageField(draft, 1), draft);
  // Default restores the shipped pair.
  const restored = createActivityUsageFieldsDraft(ACTIVITY_USAGE_DEFAULT_FIELDS);
  assert.deepEqual(restored.selected, [...ACTIVITY_USAGE_DEFAULT_FIELDS]);
  assert.equal(restored.error, null);
});

// ------------------------------------------------------------------ view wiring

test("the spreadsheet shortcut menu reaches the chooser and the options dialog", () => {
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 3 }, "en"),
    activeMenu: "schedule" as const,
  };
  const record = { state, options: {} };
  const items = workspaceMenuItems(record as never, { kind: "usage-spreadsheet", anchor: {} as HTMLElement });
  assert.deepEqual(items.map((item) => item.command), ["usage-fields", "usage-spreadsheet-options"]);
  assert.deepEqual(
    items[0]?.children?.map((child) => child.command),
    [
      "usage-fields-preset:budgeted-units",
      "usage-fields-preset:budgeted-cost",
      "usage-fields-preset:budgeted-and-remaining",
      "usage-fields-preset:all-stored",
      "usage-fields-customize",
    ],
  );
  // Every other surface keeps its own menu; the spreadsheet rows are not global.
  const grid = workspaceMenuItems(record as never, { kind: "table-empty", anchor: {} as HTMLElement });
  assert.ok(grid.length);
  assert.equal(grid.some((item) => item.command === "usage-spreadsheet-options"), false);
});

test("the bottom spreadsheet renders the stored field choice and option state", () => {
  const rows = new Map<string, string>();
  const storage = {
    getItem: (key: string) => rows.get(key) ?? null,
    setItem: (key: string, value: string) => {
      rows.set(key, value);
    },
    removeItem: (key: string) => {
      rows.delete(key);
    },
  };
  const holder = globalThis as unknown as { window?: { localStorage: typeof storage } };
  holder.window = { localStorage: storage };
  try {
    const state = {
      ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 3 }, "en"),
      activeMenu: "schedule" as const,
    };
    storage.setItem("cubi:workspace:bottom-layout:tenant-1:preview-rps-01:schedule", "usage-spreadsheet");
    storeActivityUsageFields(storage, CONTEXT, ["budgeted_cost", "remaining_units"]);
    storeActivityUsageSpreadsheetOptions(storage, CONTEXT, {
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      divideIntervalTotalsBy: "2",
    });
    const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
    renderMainWorkspace(container as unknown as HTMLElement, state, {
      activityUsage: { status: "loaded", errorCode: null, periods },
    });
    assert.match(container.innerHTML, /data-usage-fields="budgeted_cost remaining_units"/);
    assert.match(container.innerHTML, /data-usage-avg-divisor="2"/);
    assert.match(container.innerHTML, /<td data-usage-cell data-activity-id="A110" data-period-start="2026-10-01" data-value="187.75" data-usage-field="budgeted_cost">187.75<\/td>/);
    assert.match(container.innerHTML, /<option value="usage-spreadsheet" selected>/);
    // The Layout Options bar offers the same two dialogs for this surface.
    assert.match(container.innerHTML, /data-usage-fields-open/);
    assert.match(container.innerHTML, /data-usage-options-open/);
  } finally {
    delete holder.window;
  }
});
