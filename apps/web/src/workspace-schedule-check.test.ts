import assert from "node:assert/strict";
import test from "node:test";

import type { ScheduleCheck, ScheduleCheckRule } from "./schedule-cycle.js";
import {
  SCHEDULE_CHECK_PARAMETERS,
  SCHEDULE_CHECK_STORAGE_PREFIX,
  SCHEDULE_CHECK_TABS,
  SCHEDULE_CHECK_UNEVALUATED,
  defaultScheduleCheckSettings,
  evaluateScheduleCheck,
  formatScheduleCheckPercent,
  isScheduleCheckTab,
  parseScheduleCheckSettings,
  readScheduleCheckAction,
  readScheduleCheckForm,
  readScheduleCheckSettings,
  renderScheduleCheckCsv,
  scheduleCheckDefaultFileName,
  scheduleCheckParameter,
  scheduleCheckParameterLabel,
  scheduleCheckParametersForTab,
  scheduleCheckReportFileName,
  scheduleCheckStorageKey,
  scheduleCheckThresholdRequest,
  writeScheduleCheckSettings,
  type ScheduleCheckSettings,
} from "./workspace-schedule-check.js";

function storage(): Pick<Storage, "getItem" | "setItem" | "removeItem"> & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => { data.set(key, value); },
    removeItem: (key: string) => { data.delete(key); },
  };
}

function form(entries: Record<string, string | string[]>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) {
    if (Array.isArray(value)) for (const item of value) data.append(key, item);
    else data.append(key, value);
  }
  return data;
}

/**
 * The parsed shape always states an index row's two counts, even when the row is a plain finding count
 * and has none. A fixture says the same thing with nulls instead of leaving the keys out, so it cannot
 * drift from what the reader hands the sheet.
 */
function plainRule(rule: Omit<ScheduleCheckRule, "numerator" | "denominator">): ScheduleCheckRule {
  return { ...rule, numerator: null, denominator: null };
}

function checkWith(patch: Partial<ScheduleCheck> = {}): ScheduleCheck {
  return {
    contractVersion: "p6-schedule-check.v1",
    snapshotId: "S-1",
    snapshotHash: "h".repeat(64),
    calculationRunIdentity: "r".repeat(64),
    scope: { projectId: "P1", projectRevision: 7 },
    population: { activities: 100, relationships: 200 },
    populationExposed: true,
    total: 4,
    counts: { error: 0, warning: 4, info: 0 },
    rules: [
      plainRule({ ruleId: "OPEN_START", severity: "WARNING", count: 5, analysed: null }),
      plainRule({ ruleId: "OPEN_FINISH", severity: "WARNING", count: 15, analysed: null }),
      plainRule({ ruleId: "NEGATIVE_LAG", severity: "WARNING", count: 4, analysed: null }),
      plainRule({ ruleId: "NEGATIVE_FLOAT", severity: "ERROR", count: 0, analysed: null }),
      plainRule({ ruleId: "MANDATORY_CONSTRAINT", severity: "WARNING", count: 6, analysed: null }),
      plainRule({ ruleId: "ACTIVITY_CONSTRAINT", severity: "INFO", count: 25, analysed: null }),
      // Resource / Cost answers over a base the engine shrank twice: Help's excluded kinds, then the
      // activities the assignment read could not describe. The percentage must use 60, not 100.
      plainRule({ ruleId: "RESOURCE_COST", severity: "WARNING", count: 12, analysed: 60 }),
    ],
    findings: [],
    notRun: [],
    // The engine echoes the thresholds it applied, in working days, under the request's own keys.
    thresholds: { LONG_LAG_WORKING_DAYS: "44" },
    thresholdsExposed: true,
    ...patch,
  };
}

test("Help's sheet declares the three tabs and the nineteen evaluable parameters", () => {
  assert.deepEqual(SCHEDULE_CHECK_TABS.map((tab) => tab.id), ["relationships", "dates", "constraints"]);
  assert.equal(scheduleCheckParametersForTab("relationships").length, 10);
  assert.equal(scheduleCheckParametersForTab("dates").length, 7);
  assert.equal(scheduleCheckParametersForTab("constraints").length, 2);
  for (const parameter of SCHEDULE_CHECK_PARAMETERS) {
    assert.ok(SCHEDULE_CHECK_TABS.some((tab) => tab.id === parameter.tab), `${parameter.ruleId} sits on a Help tab`);
    assert.ok(parameter.helpPage > 0, `${parameter.ruleId} names its Help page`);
    // A threshold key is the engine's, not a browser invention: it has to be one the schedule
    // query reads and echoes back.
    if (parameter.thresholdKey) {
      assert.match(parameter.thresholdKey, /^[A-Z_]+_WORKING_DAYS$/);
      assert.ok(parameter.label.en.includes("{threshold}"), `${parameter.ruleId} prints its threshold`);
    }
  }
  assert.deepEqual(
    SCHEDULE_CHECK_PARAMETERS.filter((parameter) => parameter.thresholdKey).map((parameter) => parameter.ruleId),
    ["LONG_LAG", "LARGE_FLOAT", "LARGE_DURATION"],
  );
  // Help states exactly one analysis as a ratio the schedule has to reach ("the acceptable ratio of
  // completed activities … as expressed as a percentage", engineering-v26 pages.txt:30764-30767). Every
  // other row counts findings that should stay under a target, so the direction flag cannot be set on
  // one of them without turning a clean schedule into a failing one.
  assert.deepEqual(
    SCHEDULE_CHECK_PARAMETERS.filter((parameter) => parameter.indexTargetIsFloor).map((parameter) => parameter.ruleId),
    ["BASELINE_EXECUTION_INDEX"],
  );
  assert.deepEqual(
    scheduleCheckParametersForTab("dates").map((parameter) => parameter.ruleId),
    ["NEGATIVE_FLOAT", "LARGE_FLOAT", "LARGE_DURATION", "INVALID_PROGRESS_DATE", "LATE_ACTIVITIES", "MISSING_BASELINE", "BASELINE_EXECUTION_INDEX"],
  );
  assert.equal(isScheduleCheckTab("dates"), true);
  assert.equal(isScheduleCheckTab("header"), false);
});

test("the settings register fails closed on drift instead of clamping", () => {
  const drift = parseScheduleCheckSettings({
    enabled: { OPEN_START: false, UNKNOWN_RULE: false, OPEN_FINISH: "no" },
    targetPercent: { OPEN_START: 12.5, NEGATIVE_LAG: 101, NEGATIVE_FLOAT: -1, UNKNOWN_RULE: 5 },
    thresholdDays: {
      LONG_LAG_WORKING_DAYS: 60,
      LARGE_FLOAT_WORKING_DAYS: -3,
      LARGE_DURATION_WORKING_DAYS: "twelve",
      NOT_A_THRESHOLD_KEY: 5,
    },
  });
  assert.equal(drift.enabled.OPEN_START, false);
  assert.equal(drift.enabled.OPEN_FINISH, true, "a non-boolean state falls back to the shipped default");
  assert.equal("UNKNOWN_RULE" in drift.enabled, false);
  assert.equal(drift.targetPercent.OPEN_START, 12.5);
  assert.equal(drift.targetPercent.NEGATIVE_LAG, 0, "an out-of-range target keeps the shipped value");
  assert.equal(drift.targetPercent.NEGATIVE_FLOAT, 0);
  assert.equal(drift.thresholdDays.LONG_LAG_WORKING_DAYS, 60, "an operator threshold is the sheet's own number");
  assert.equal(drift.thresholdDays.LARGE_FLOAT_WORKING_DAYS, undefined, "a negative threshold is refused, not clamped");
  assert.equal(drift.thresholdDays.LARGE_DURATION_WORKING_DAYS, undefined, "a threshold that is not a number is refused");
  assert.equal("NOT_A_THRESHOLD_KEY" in drift.thresholdDays, false, "no field on the sheet owns that key");
  assert.equal(parseScheduleCheckSettings("garbage").enabled.OPEN_START, true);
  assert.deepEqual(parseScheduleCheckSettings("garbage").thresholdDays, defaultScheduleCheckSettings().thresholdDays);
});

test("settings round-trip per user and per project", () => {
  const store = storage();
  const settings = defaultScheduleCheckSettings();
  settings.enabled.OPEN_FINISH = false;
  settings.targetPercent.NEGATIVE_LAG = 2.5;
  settings.thresholdDays.LARGE_FLOAT_WORKING_DAYS = 12;
  writeScheduleCheckSettings("u1", "P1", settings, store);
  assert.ok(store.data.has(`${SCHEDULE_CHECK_STORAGE_PREFIX}:u1:P1`));
  const read = readScheduleCheckSettings("u1", "P1", store);
  assert.equal(read.enabled.OPEN_FINISH, false);
  assert.equal(read.targetPercent.NEGATIVE_LAG, 2.5);
  assert.equal(read.thresholdDays.LARGE_FLOAT_WORKING_DAYS, 12);
  assert.deepEqual(scheduleCheckThresholdRequest(read), {
    LONG_LAG_WORKING_DAYS: 44,
    LARGE_FLOAT_WORKING_DAYS: 12,
  }, "an unset Large Durations threshold is not sent at all");
  // Another project is untouched by the first project's sheet.
  assert.equal(readScheduleCheckSettings("u1", "P2", store).enabled.OPEN_FINISH, true);
  assert.equal(readScheduleCheckSettings("u1", "P2", store).thresholdDays.LARGE_FLOAT_WORKING_DAYS, undefined);
  assert.equal(scheduleCheckStorageKey("", ""), `${SCHEDULE_CHECK_STORAGE_PREFIX}:anon:none`);
});

test("the form reader treats an unchecked box as off and keeps a valid target", () => {
  const previous: ScheduleCheckSettings = defaultScheduleCheckSettings();
  previous.thresholdDays.LARGE_DURATION_WORKING_DAYS = 50;
  const settings = readScheduleCheckForm(
    form({
      checkEnabledOPEN_START: "1",
      checkTargetOPEN_START: "7.5",
      // OPEN_FINISH omitted: the checkbox is unchecked in the browser.
      checkTargetOPEN_FINISH: "not-a-number",
      checkThresholdLONG_LAG: "30",
      checkThresholdLARGE_FLOAT: "",
      checkThresholdLARGE_DURATION: "plenty",
    }),
    previous,
  );
  assert.equal(settings.enabled.OPEN_START, true);
  assert.equal(settings.enabled.OPEN_FINISH, false);
  assert.equal(settings.targetPercent.OPEN_START, 7.5);
  assert.equal(settings.targetPercent.OPEN_FINISH, previous.targetPercent.OPEN_FINISH);
  assert.equal(settings.thresholdDays.LONG_LAG_WORKING_DAYS, 30);
  // An empty field is Help's "no threshold": the analysis goes unrun instead of inheriting a value.
  assert.equal(settings.thresholdDays.LARGE_FLOAT_WORKING_DAYS, undefined);
  // An unreadable one keeps what the sheet held, which is what the field then shows again.
  assert.equal(settings.thresholdDays.LARGE_DURATION_WORKING_DAYS, previous.thresholdDays.LARGE_DURATION_WORKING_DAYS);
  assert.equal(readScheduleCheckAction("run"), "run");
  assert.equal(readScheduleCheckAction("delete"), null);
});

/**
 * Help prints the threshold inside the analysis sentence ("greater than the value you specify",
 * engineering-v26 pages.txt:30719-30733, printed p. 52 of 187), so the sheet has to say the number
 * it actually used. Hours appear only at Help's own shipped pair: converting an operator value
 * would need the calendar's hours per day, which this dialog never reads.
 */
test("the parameter sentence carries the threshold that ran", () => {
  const longLag = SCHEDULE_CHECK_PARAMETERS.find((parameter) => parameter.ruleId === "LONG_LAG")!;
  const largeFloat = SCHEDULE_CHECK_PARAMETERS.find((parameter) => parameter.ruleId === "LARGE_FLOAT")!;
  assert.equal(
    scheduleCheckParameterLabel(longLag, 44).en,
    "Long Lags - Relationships with a lag duration greater than 44 working days (352 hours)",
  );
  assert.equal(
    scheduleCheckParameterLabel(longLag, 30).en,
    "Long Lags - Relationships with a lag duration greater than 30 working days",
    "the hour pair is Help's default's, not a conversion",
  );
  assert.equal(
    scheduleCheckParameterLabel(largeFloat, null).en,
    "Large Float",
    "an unset threshold shortens the sentence instead of leaving a hole",
  );
  assert.equal(
    scheduleCheckParameterLabel(largeFloat, 10).en,
    "Large Float - Activities with a total float greater than 10 working days",
  );
});

test("a check compares the server's counts with the user's targets", () => {
  const settings = defaultScheduleCheckSettings();
  const report = evaluateScheduleCheck(checkWith(), settings, "2026-12-07T08:00:00.000Z");
  const rows = new Map(report.rows.map((row) => [row.ruleId, row]));

  // 5 of 100 activities = 5% <= 10% target.
  assert.equal(rows.get("OPEN_START")!.percent, 5);
  assert.equal(rows.get("OPEN_START")!.status, "pass");
  // 15% > 10%.
  assert.equal(rows.get("OPEN_FINISH")!.status, "fail");
  // 4 of 200 relationships = 2% > 0% target, divided by the relationship population.
  assert.equal(rows.get("NEGATIVE_LAG")!.population, "relationships");
  assert.equal(rows.get("NEGATIVE_LAG")!.percent, 2);
  assert.equal(rows.get("NEGATIVE_LAG")!.status, "fail");
  assert.equal(rows.get("NEGATIVE_FLOAT")!.status, "pass");
  assert.equal(rows.get("MANDATORY_CONSTRAINT")!.status, "fail", "6% exceeds the 5% default");
  assert.equal(rows.get("ACTIVITY_CONSTRAINT")!.status, "pass", "25% equals the target");
  // 12 of the 60 activities the assignment read could describe = 20% > the 10% target, and the base
  // the row prints is the shrunk one so the reader can see what was divided.
  assert.equal(rows.get("RESOURCE_COST")!.percent, 20);
  assert.equal(rows.get("RESOURCE_COST")!.baseSize, 60);
  assert.equal(rows.get("RESOURCE_COST")!.populationSize, 100);
  assert.equal(rows.get("RESOURCE_COST")!.status, "fail");
  assert.deepEqual(report.totals, { pass: 3, fail: 4, skipped: 12, findings: 4 }, "the threshold rows wait for the operator's number and the three baseline rows for a baseline this fixture never answers");
  assert.deepEqual(report.population, { activities: 100, relationships: 200 });
  assert.equal(report.snapshotId, "S-1");
});

test("unchecked parameters, empty populations and old servers never produce a percentage", () => {
  const settings = defaultScheduleCheckSettings();
  settings.enabled.OPEN_FINISH = false;
  const unchecked = evaluateScheduleCheck(checkWith(), settings);
  assert.equal(unchecked.rows.find((row) => row.ruleId === "OPEN_FINISH")!.status, "skipped");
  assert.equal(unchecked.rows.find((row) => row.ruleId === "OPEN_FINISH")!.percent, null);

  const empty = evaluateScheduleCheck(checkWith({ population: { activities: 0, relationships: 0 } }), defaultScheduleCheckSettings());
  assert.ok(empty.rows.every((row) => row.status === "skipped"), "an empty population has nothing to fail");
  // An answer whose own base exceeds the population it reports is contradictory, and the client
  // divides by neither number: it says the percentage cannot be trusted instead of picking one.
  const impossible = empty.rows.find((row) => row.ruleId === "RESOURCE_COST")!;
  assert.equal(impossible.percent, null);
  assert.match(impossible.notRunReason ?? "", /no percentage of it can be trusted/);

  const oldServer = evaluateScheduleCheck(
    checkWith({ population: { activities: 0, relationships: 0 }, populationExposed: false }),
    defaultScheduleCheckSettings(),
  );
  assert.equal(oldServer.populationExposed, false);
  assert.ok(oldServer.rows.every((row) => row.status === "skipped"));
});

test("the report text is a CSV with Help's parameters and the targets that were judged", () => {
  const report = evaluateScheduleCheck(checkWith(), defaultScheduleCheckSettings(), "2026-12-07T08:00:00.000Z");
  const csv = renderScheduleCheckCsv(report);
  const lines = csv.split("\r\n");
  assert.equal(lines.length, 1 + report.rows.length);
  assert.match(
    lines[0],
    /^Parameter,Tab,Severity,Population,Population size,Analysed base,Findings,Index numerator,Index denominator,Percent,Target percent,Target direction,Threshold working days,Result,Not analysed reason$/,
  );
  assert.equal(lines[1], "Logic - Activities missing predecessors,relationships,WARNING,activities,100,100,5,,,5,10,at most,,pass,");
  assert.equal(formatScheduleCheckPercent(null, "en"), "—");
  assert.equal(scheduleCheckReportFileName("P 1/x", "2026-12-07T08:09:10.000Z"), "check-schedule-P_1_x-20261207-080910.csv");
  assert.match(scheduleCheckDefaultFileName("P1"), /^check-schedule-P1-\d{8}-\d{6}\.csv$/);
});

/**
 * The engine's census, not the browser's guess: a declared analysis that could not run
 * leaves the block's `rules` and arrives in `not_run` with a reason, so the sheet marks
 * the row unchecked and says who caused it. Without this, an unrun analysis would print a
 * zero that reads as a clean result.
 */
test("an analysis the engine could not run is marked with the engine's reason", () => {
  const census = checkWith({
    rules: checkWith().rules.filter((rule) => rule.ruleId !== "INVALID_PROGRESS_DATE"),
    notRun: [{ ruleId: "INVALID_PROGRESS_DATE", reason: "no data date is set, so Help's progress-date cases have no reference date" }],
  });
  const report = evaluateScheduleCheck(census, defaultScheduleCheckSettings());
  const row = report.rows.find((item) => item.ruleId === "INVALID_PROGRESS_DATE")!;

  assert.equal(row.status, "skipped");
  assert.equal(row.count, 0);
  assert.equal(row.percent, null);
  assert.match(row.notRunReason ?? "", /no data date is set/);
  // A row that ran carries no reason, and an unchecked row's skip is the operator's own.
  assert.equal(report.rows.find((item) => item.ruleId === "OPEN_START")!.notRunReason, null);
  const unchecked = evaluateScheduleCheck(census, {
    ...defaultScheduleCheckSettings(),
    enabled: { ...defaultScheduleCheckSettings().enabled, INVALID_PROGRESS_DATE: false },
  });
  assert.equal(unchecked.rows.find((item) => item.ruleId === "INVALID_PROGRESS_DATE")!.notRunReason, null);
  const rowLine = renderScheduleCheckCsv(report)
    .split("\r\n")
    .find((line) => line.startsWith("Invalid Progress Dates"));
  assert.ok(rowLine, "the unrun analysis is still a row in the saved report");
  assert.match(rowLine!, /,dates,INFO,activities,100,100,0,,,,0,at most,,skipped,"no data date is set, so Help's progress-date cases have no reference date"$/);
});

/**
 * Help's Late Activities row (engineering-v26 pages.txt:30742-30749, printed p. 52 of 187) answers two
 * things the sheet cannot decide alone: what the project baseline says about each activity, and which
 * activities it excludes ("Milestones, WBS Summary activities, and Level of Effort activities"). Both
 * come from the server, which prints the shrunk base under `rules[].analysed`, so the percentage here
 * divides by the activities the baseline could actually describe.
 */
test("late activities divides by the base the baseline read could describe", () => {
  const settings = defaultScheduleCheckSettings();
  const late = (count: number) => checkWith({
    rules: [...checkWith().rules, plainRule({ ruleId: "LATE_ACTIVITIES", severity: "WARNING", count, analysed: 40 })],
  });

  const failing = evaluateScheduleCheck(late(5), settings).rows.find((row) => row.ruleId === "LATE_ACTIVITIES")!;
  assert.equal(failing.population, "activities");
  assert.equal(failing.percent, 12.5, "5 of the 40 activities the baseline covers, not of the 100 in the project");
  assert.equal(failing.baseSize, 40);
  assert.equal(failing.populationSize, 100);
  assert.equal(failing.status, "fail", "the shipped target lets 10% of activities run past the baseline");
  assert.equal(failing.thresholdKey, null, "Help gives this analysis a target only, never a threshold");
  assert.match(failing.label.en, /^Late Activities - Activities scheduled to finish later than the project baseline$/);

  const passing = evaluateScheduleCheck(late(4), settings).rows.find((row) => row.ruleId === "LATE_ACTIVITIES")!;
  assert.equal(passing.percent, 10);
  assert.equal(passing.status, "pass", "4 of 40 is exactly the target the sheet ships");
});

/**
 * The same rule with no baseline behind it is a different answer. The engine leaves the rule out of
 * `rules` and says so in its census, and the sheet must print that sentence instead of the 0% a row
 * with nothing to compare would otherwise look like.
 */
test("late activities with nothing to compare against reads as unchecked, not clean", () => {
  const gap = checkWith({
    notRun: [{ ruleId: "LATE_ACTIVITIES", reason: "this project has no project baseline assigned, so Late Activities has nothing to compare against" }],
  });
  const report = evaluateScheduleCheck(gap, defaultScheduleCheckSettings());
  const row = report.rows.find((item) => item.ruleId === "LATE_ACTIVITIES")!;
  assert.equal(row.status, "skipped");
  assert.equal(row.count, 0);
  assert.equal(row.percent, null);
  assert.match(row.notRunReason ?? "", /no project baseline assigned/);
  const csvLine = renderScheduleCheckCsv(report).split("\r\n").find((line) => line.startsWith("Late Activities"));
  assert.ok(csvLine, "the unrun baseline analysis is still a row in the saved report");
  assert.match(csvLine!, /,dates,INFO,activities,100,100,0,,,,10,at most,,skipped,"this project has no project baseline assigned/);

  // And the dialog's "analyses this build cannot offer yet" note no longer lists a baseline analysis.
  // The one gap left on Help's list is the cross-project one, which no single project's calculation
  // input can answer.
  assert.deepEqual(
    SCHEDULE_CHECK_UNEVALUATED.map((entry) => entry.id),
    ["other-projects"],
  );
  for (const ruleId of ["LATE_ACTIVITIES", "MISSING_BASELINE", "BASELINE_EXECUTION_INDEX"]) {
    assert.ok(scheduleCheckParameter(ruleId), `${ruleId} has its row on the sheet`);
  }
});

/**
 * Help shrinks the population several analyses read: "Completed, WBS Summary, and Level of Effort
 * activities are not included in this analysis" (engineering-v26 pages.txt:30724-30728, printed
 * p. 52 of 187) and the same for the constraint tab at p. 39. The server prints that base as
 * `rules[].analysed`; dividing the shrunken count by the whole project would let a schedule of
 * mostly finished work pass a check that only looked at a quarter of it.
 */
test("a percentage divides by the population the analysis actually read", () => {
  const settings = defaultScheduleCheckSettings();
  const shrunk = evaluateScheduleCheck(
    checkWith({
      rules: [
        // 6 of 12 activities the Logic analysis could see, in a project of 100.
        plainRule({ ruleId: "OPEN_START", severity: "WARNING", count: 6, analysed: 12 }),
        plainRule({ ruleId: "NEGATIVE_LAG", severity: "WARNING", count: 4, analysed: 8 }),
        plainRule({ ruleId: "MANDATORY_CONSTRAINT", severity: "WARNING", count: 2, analysed: 40 }),
        plainRule({ ruleId: "ACTIVITY_CONSTRAINT", severity: "INFO", count: 25, analysed: null }),
      ],
    }),
    settings,
  );
  const rows = new Map(shrunk.rows.map((row) => [row.ruleId, row]));

  assert.equal(rows.get("OPEN_START")!.populationSize, 100);
  assert.equal(rows.get("OPEN_START")!.analysedSize, 12);
  assert.equal(rows.get("OPEN_START")!.baseSize, 12);
  assert.equal(rows.get("OPEN_START")!.percent, 50, "6 of 12, not 6 of 100");
  // 50% against a 10% target fails, where the whole-project division used to read 6% and pass.
  assert.equal(rows.get("OPEN_START")!.status, "fail");
  assert.equal(rows.get("NEGATIVE_LAG")!.percent, 50, "the relationship base shrinks too");
  assert.equal(rows.get("MANDATORY_CONSTRAINT")!.percent, 5);
  assert.equal(rows.get("MANDATORY_CONSTRAINT")!.status, "pass");
  // A rule with no exclusion clause keeps the block's population as its base.
  assert.equal(rows.get("ACTIVITY_CONSTRAINT")!.analysedSize, null);
  assert.equal(rows.get("ACTIVITY_CONSTRAINT")!.baseSize, 100);
  assert.equal(rows.get("ACTIVITY_CONSTRAINT")!.percent, 25);

  const csv = renderScheduleCheckCsv(shrunk).split("\r\n");
  assert.equal(csv[1], "Logic - Activities missing predecessors,relationships,WARNING,activities,100,12,6,,,50,10,at most,,fail,");

  // An analysed base of zero is a population Help emptied completely: nothing was read, so the
  // row must not claim a clean 0% either.
  const emptied = evaluateScheduleCheck(
    checkWith({ rules: [plainRule({ ruleId: "OPEN_START", severity: "WARNING", count: 0, analysed: 0 })] }),
    settings,
  );
  const emptyRow = emptied.rows.find((row) => row.ruleId === "OPEN_START")!;
  assert.equal(emptyRow.measurable, false);
  assert.equal(emptyRow.percent, null);
  assert.equal(emptyRow.status, "skipped");
});

/**
 * Help makes the threshold the operator's ("The Check Schedule Thresholds option allows you to
 * modify the thresholds for Long Lags, Large Float, and Large Durations", engineering-v26
 * pages.txt:16284-16286, printed p. 36 of 61), and a count over "float greater than x" is only
 * meaningful with x. So the sheet sends its numbers, reads the applied ones back out of the same
 * answer, and declines to judge a row whose answer was measured against another value.
 */
test("a threshold row is judged against the number the engine says it applied", () => {
  const settings = defaultScheduleCheckSettings();
  settings.thresholdDays.LARGE_FLOAT_WORKING_DAYS = 10;
  settings.thresholdDays.LARGE_DURATION_WORKING_DAYS = 10;
  const answered = {
    rules: [
      plainRule({ ruleId: "LARGE_FLOAT", severity: "WARNING" as const, count: 20, analysed: 100 }),
      plainRule({ ruleId: "LARGE_DURATION", severity: "WARNING" as const, count: 40, analysed: 100 }),
    ],
    thresholds: {
      LONG_LAG_WORKING_DAYS: "44",
      LARGE_FLOAT_WORKING_DAYS: "10",
      LARGE_DURATION_WORKING_DAYS: "25",
    },
  };
  const report = evaluateScheduleCheck(checkWith(answered), settings);
  const rows = new Map(report.rows.map((row) => [row.ruleId, row]));

  // 20 of the 100 activities the analysis read, against the sheet's own 10 working days.
  assert.equal(rows.get("LARGE_FLOAT")!.appliedThresholdDays, 10);
  assert.equal(rows.get("LARGE_FLOAT")!.thresholdMatches, true);
  assert.equal(rows.get("LARGE_FLOAT")!.percent, 20);
  assert.equal(rows.get("LARGE_FLOAT")!.status, "pass", "20% of a 25% target");
  assert.equal(rows.get("LARGE_FLOAT")!.notRunReason, null);

  // The same 40 findings counted against 25 working days are not the sheet's 10: a pass here would
  // certify a measurement nobody asked for, and a fail would report one nobody set.
  const stale = rows.get("LARGE_DURATION")!;
  assert.equal(stale.appliedThresholdDays, 25);
  assert.equal(stale.askedThresholdDays, 10);
  assert.equal(stale.thresholdMatches, false);
  assert.equal(stale.percent, null);
  assert.equal(stale.status, "skipped");
  assert.match(stale.notRunReason ?? "", /measured against 25 working days while the sheet holds 10 working days/);

  // The saved report names the number its count was measured against.
  const line = renderScheduleCheckCsv(report)
    .split("\r\n")
    .find((row) => row.startsWith("Large Float - Activities with a total float greater than 10 working days"));
  assert.ok(line, "the threshold is written into the parameter sentence");
  assert.match(line!, /,dates,WARNING,activities,100,100,20,,,20,25,at most,10,pass,$/);
});

/**
 * An unset threshold is not a zero. Help prints no default for either analysis, so the engine
 * leaves the rule out of "rules" and names it in its not_run census; the row has to read "not
 * checked" and say whose decision that was.
 */
test("an analysis with no threshold is unrun, not clean", () => {
  const report = evaluateScheduleCheck(
    checkWith({
      notRun: [
        { ruleId: "LARGE_FLOAT", reason: "no Large Float threshold is set, and Help prints no default value for this analysis" },
        { ruleId: "LARGE_DURATION", reason: "no Large Durations threshold is set, and Help prints no default value for this analysis" },
      ],
    }),
    defaultScheduleCheckSettings(),
  );
  for (const ruleId of ["LARGE_FLOAT", "LARGE_DURATION"]) {
    const row = report.rows.find((item) => item.ruleId === ruleId)!;
    assert.equal(row.askedThresholdDays, null, `${ruleId} ships no threshold`);
    assert.equal(row.appliedThresholdDays, null);
    assert.equal(row.count, 0);
    assert.equal(row.percent, null);
    assert.equal(row.status, "skipped");
    assert.match(row.notRunReason ?? "", /threshold is set/);
  }
  // Unchecked by the operator wins over the engine's silence: the sheet already says that.
  const unchecked = evaluateScheduleCheck(
    checkWith({ notRun: [] }),
    { ...defaultScheduleCheckSettings(), enabled: { ...defaultScheduleCheckSettings().enabled, LARGE_FLOAT: false } },
  );
  const off = unchecked.rows.find((row) => row.ruleId === "LARGE_FLOAT")!;
  assert.equal(off.status, "skipped");
  assert.equal(off.notRunReason, null);
});

/**
 * A server older than the thresholds echo still applied its own shipped numbers. Only Help's
 * printed default can be defended from outside; anything the operator typed has to be refused.
 */
test("an answer without a threshold echo cannot be judged against a typed number", () => {
  const settings = defaultScheduleCheckSettings();
  settings.thresholdDays.LARGE_FLOAT_WORKING_DAYS = 12;
  const oldServer = evaluateScheduleCheck(
    checkWith({
      thresholds: {},
      thresholdsExposed: false,
      rules: [
        plainRule({ ruleId: "LONG_LAG", severity: "WARNING" as const, count: 5, analysed: null }),
        plainRule({ ruleId: "LARGE_FLOAT", severity: "WARNING" as const, count: 30, analysed: null }),
      ],
    }),
    settings,
  );
  const rows = new Map(oldServer.rows.map((row) => [row.ruleId, row]));

  // Long Lags still holds Help's own 44 working days, which is the number that old build used.
  assert.equal(rows.get("LONG_LAG")!.thresholdMatches, true);
  assert.equal(rows.get("LONG_LAG")!.percent, 2.5);
  assert.equal(rows.get("LONG_LAG")!.status, "pass");
  // Large Float was measured against something the sheet cannot name.
  assert.equal(rows.get("LARGE_FLOAT")!.thresholdMatches, false);
  assert.equal(rows.get("LARGE_FLOAT")!.status, "skipped");
  assert.match(rows.get("LARGE_FLOAT")!.notRunReason ?? "", /reports no applied thresholds/);
});

/**
 * Help's Baseline row (engineering-v26 pages.txt:16234-16236, printed p. 36 of 61) states no exclusion
 * and no tolerated share: an activity the assigned baseline has no row for is a gap. So the percentage
 * divides by the activities in the project - the base the engine did not shrink - and the shipped target
 * of zero means one finding is already a fail.
 */
test("missing baseline counts every activity the assigned baseline has no row for", () => {
  const settings = defaultScheduleCheckSettings();
  const parameter = scheduleCheckParameter("MISSING_BASELINE")!;
  assert.equal(parameter.defaultTargetPercent, 0, "a row the baseline never took is not a variance to tolerate");
  assert.equal(parameter.indexTargetIsFloor, undefined, "this row states findings, not a ratio to reach");

  const row = (count: number) =>
    evaluateScheduleCheck(
      checkWith({ rules: [...checkWith().rules, plainRule({ ruleId: "MISSING_BASELINE", severity: "WARNING", count, analysed: null })] }),
      settings,
    ).rows.find((item) => item.ruleId === "MISSING_BASELINE")!;

  const failing = row(3);
  assert.equal(failing.baseSize, 100, "Help names no exclusion, so the base is the whole activity list");
  assert.equal(failing.analysedSize, null);
  assert.equal(failing.percent, 3);
  assert.equal(failing.status, "fail");
  assert.equal(failing.numerator, null);
  assert.equal(row(0).status, "pass");
  assert.match(failing.label.en, /^Baseline - Activities missing assigned baseline$/);
});

/**
 * BEI is the one row in Help's sheet that is not a share of findings: "the number of completed
 * activities in the project against the number of baseline activities calculated to finish before the
 * open project's data date" (engineering-v26 pages.txt:30750-30764, printed p. 52 of 187), and the
 * target is "the acceptable ratio … as expressed as a percentage" (:30764-30767) - a floor to reach.
 * Dividing the finding count by the base would print the complement of the index and label it BEI, and
 * comparing it to the target as "at most" would fail a schedule that finished everything.
 */
test("BEI divides by its own two counts and passes at the floor", () => {
  const settings = defaultScheduleCheckSettings();
  const beiCheck = (patch: Partial<ScheduleCheckRule> = {}): ScheduleCheck =>
    checkWith({
      rules: [
        ...checkWith().rules,
        {
          ruleId: "BASELINE_EXECUTION_INDEX",
          severity: "WARNING",
          count: 2,
          analysed: 3,
          numerator: 1,
          denominator: 3,
          ...patch,
        },
      ],
    });
  const bei = (patch: Partial<ScheduleCheckRule>) =>
    evaluateScheduleCheck(beiCheck(patch), settings).rows.find((row) => row.ruleId === "BASELINE_EXECUTION_INDEX")!;

  const short = bei({});
  assert.equal(short.baseSize, 3, "the index divides by the baseline activities the data date expected done");
  assert.equal(short.percent, 33.33, "1 of 3, not the 2 findings over the 3 or the 100 in the project");
  assert.equal(short.numerator, 1);
  assert.equal(short.denominator, 3);
  assert.equal(short.count, 2, "the findings stay what they are: the outstanding baseline activities");
  assert.equal(short.targetIsFloor, true);
  assert.equal(short.targetPercent, 90);
  assert.equal(short.status, "fail");

  // Completed work the baseline never covers lifts the numerator past its own denominator. Help's
  // definition allows it, so the row must read as an index over 100% and pass, not be clamped.
  const ahead = bei({ numerator: 4, count: 0, analysed: 3 });
  assert.equal(ahead.percent, 133.33);
  assert.equal(ahead.status, "pass");
  assert.equal(bei({ numerator: 3 }).status, "pass", "exactly the floor the sheet ships is a pass");

  const csvLine = renderScheduleCheckCsv(evaluateScheduleCheck(beiCheck(), settings))
    .split("\r\n")
    .find((line) => line.startsWith("BEI - Baseline Execution Index"));
  assert.ok(csvLine, "the index is a row in the saved report");
  assert.match(csvLine!, /,dates,WARNING,activities,100,3,2,1,3,33\.33,90,at least,,fail,$/);
});

/**
 * Two ways an index row can arrive without the numbers it is a ratio of, and neither is a score. An
 * older server that answers BEI with a bare count cannot be divided by hand - the findings are the
 * complement of the index. And a project with no baseline assigned leaves the rule out of the answer
 * entirely, which is the engine's sentence rather than the sheet's.
 */
test("an index row with no terms to divide is unchecked, never inferred", () => {
  const settings = defaultScheduleCheckSettings();
  const bare = evaluateScheduleCheck(
    checkWith({ rules: [...checkWith().rules, plainRule({ ruleId: "BASELINE_EXECUTION_INDEX", severity: "WARNING", count: 2, analysed: 3 })] }),
    settings,
  ).rows.find((row) => row.ruleId === "BASELINE_EXECUTION_INDEX")!;
  assert.equal(bare.percent, null, "findings over a base is not BEI");
  assert.equal(bare.status, "skipped");
  assert.match(bare.notRunReason ?? "", /states no completed-versus-due counts/);

  const unrun = evaluateScheduleCheck(
    checkWith({ notRun: [{ ruleId: "BASELINE_EXECUTION_INDEX", reason: "this project has no project baseline assigned, so BEI has no baseline activities to be due against" }] }),
    settings,
  ).rows.find((row) => row.ruleId === "BASELINE_EXECUTION_INDEX")!;
  assert.equal(unrun.status, "skipped");
  assert.equal(unrun.percent, null);
  assert.match(unrun.notRunReason ?? "", /no project baseline assigned/);

  // A denominator larger than the project the same answer reports is a self-contradictory answer, not
  // a wider base: refusing it keeps a schedule that was never measured from reading as judged.
  const impossible = evaluateScheduleCheck(
    checkWith({ rules: [...checkWith().rules, { ruleId: "BASELINE_EXECUTION_INDEX", severity: "WARNING", count: 0, analysed: null, numerator: 1, denominator: 120 }] }),
    settings,
  ).rows.find((row) => row.ruleId === "BASELINE_EXECUTION_INDEX")!;
  assert.equal(impossible.status, "skipped");
  assert.equal(impossible.percent, null);
  assert.match(impossible.notRunReason ?? "", /reports 120 activities for this analysis but only 100 in the project/);
});
