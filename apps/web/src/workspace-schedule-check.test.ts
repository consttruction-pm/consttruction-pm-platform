import assert from "node:assert/strict";
import test from "node:test";

import type { ScheduleCheck } from "./schedule-cycle.js";
import {
  SCHEDULE_CHECK_PARAMETERS,
  SCHEDULE_CHECK_STORAGE_PREFIX,
  SCHEDULE_CHECK_TABS,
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
  scheduleCheckParametersForTab,
  scheduleCheckReportFileName,
  scheduleCheckStorageKey,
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
      { ruleId: "OPEN_START", severity: "WARNING", count: 5, analysed: null },
      { ruleId: "OPEN_FINISH", severity: "WARNING", count: 15, analysed: null },
      { ruleId: "NEGATIVE_LAG", severity: "WARNING", count: 4, analysed: null },
      { ruleId: "NEGATIVE_FLOAT", severity: "ERROR", count: 0, analysed: null },
      { ruleId: "MANDATORY_CONSTRAINT", severity: "WARNING", count: 6, analysed: null },
      { ruleId: "ACTIVITY_CONSTRAINT", severity: "INFO", count: 25, analysed: null },
    ],
    findings: [],
    notRun: [],
    ...patch,
  };
}

test("Help's sheet declares the three tabs and the thirteen evaluable parameters", () => {
  assert.deepEqual(SCHEDULE_CHECK_TABS.map((tab) => tab.id), ["relationships", "dates", "constraints"]);
  assert.equal(scheduleCheckParametersForTab("relationships").length, 9);
  assert.equal(scheduleCheckParametersForTab("dates").length, 2);
  assert.equal(scheduleCheckParametersForTab("constraints").length, 2);
  for (const parameter of SCHEDULE_CHECK_PARAMETERS) {
    assert.ok(SCHEDULE_CHECK_TABS.some((tab) => tab.id === parameter.tab), `${parameter.ruleId} sits on a Help tab`);
    assert.ok(parameter.helpPage > 0, `${parameter.ruleId} names its Help page`);
  }
  assert.equal(isScheduleCheckTab("dates"), true);
  assert.equal(isScheduleCheckTab("header"), false);
});

test("the settings register fails closed on drift instead of clamping", () => {
  const drift = parseScheduleCheckSettings({
    enabled: { OPEN_START: false, UNKNOWN_RULE: false, OPEN_FINISH: "no" },
    targetPercent: { OPEN_START: 12.5, NEGATIVE_LAG: 101, NEGATIVE_FLOAT: -1, UNKNOWN_RULE: 5 },
  });
  assert.equal(drift.enabled.OPEN_START, false);
  assert.equal(drift.enabled.OPEN_FINISH, true, "a non-boolean state falls back to the shipped default");
  assert.equal("UNKNOWN_RULE" in drift.enabled, false);
  assert.equal(drift.targetPercent.OPEN_START, 12.5);
  assert.equal(drift.targetPercent.NEGATIVE_LAG, 0, "an out-of-range target keeps the shipped value");
  assert.equal(drift.targetPercent.NEGATIVE_FLOAT, 0);
  assert.equal(parseScheduleCheckSettings("garbage").enabled.OPEN_START, true);
});

test("settings round-trip per user and per project", () => {
  const store = storage();
  const settings = defaultScheduleCheckSettings();
  settings.enabled.OPEN_FINISH = false;
  settings.targetPercent.NEGATIVE_LAG = 2.5;
  writeScheduleCheckSettings("u1", "P1", settings, store);
  assert.ok(store.data.has(`${SCHEDULE_CHECK_STORAGE_PREFIX}:u1:P1`));
  const read = readScheduleCheckSettings("u1", "P1", store);
  assert.equal(read.enabled.OPEN_FINISH, false);
  assert.equal(read.targetPercent.NEGATIVE_LAG, 2.5);
  // Another project is untouched by the first project's sheet.
  assert.equal(readScheduleCheckSettings("u1", "P2", store).enabled.OPEN_FINISH, true);
  assert.equal(scheduleCheckStorageKey("", ""), `${SCHEDULE_CHECK_STORAGE_PREFIX}:anon:none`);
});

test("the form reader treats an unchecked box as off and keeps a valid target", () => {
  const previous: ScheduleCheckSettings = defaultScheduleCheckSettings();
  const settings = readScheduleCheckForm(
    form({
      checkEnabledOPEN_START: "1",
      checkTargetOPEN_START: "7.5",
      // OPEN_FINISH omitted: the checkbox is unchecked in the browser.
      checkTargetOPEN_FINISH: "not-a-number",
    }),
    previous,
  );
  assert.equal(settings.enabled.OPEN_START, true);
  assert.equal(settings.enabled.OPEN_FINISH, false);
  assert.equal(settings.targetPercent.OPEN_START, 7.5);
  assert.equal(settings.targetPercent.OPEN_FINISH, previous.targetPercent.OPEN_FINISH);
  assert.equal(readScheduleCheckAction("run"), "run");
  assert.equal(readScheduleCheckAction("delete"), null);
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
  assert.deepEqual(report.totals, { pass: 3, fail: 3, skipped: 7, findings: 4 });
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
    /^Parameter,Tab,Severity,Population,Population size,Analysed base,Findings,Percent,Target percent,Result,Not analysed reason$/,
  );
  assert.equal(lines[1], "Logic - Activities missing predecessors,relationships,WARNING,activities,100,100,5,5,10,pass,");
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
  assert.match(rowLine!, /,dates,INFO,activities,100,100,0,,0,skipped,"no data date is set, so Help's progress-date cases have no reference date"$/);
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
        { ruleId: "OPEN_START", severity: "WARNING", count: 6, analysed: 12 },
        { ruleId: "NEGATIVE_LAG", severity: "WARNING", count: 4, analysed: 8 },
        { ruleId: "MANDATORY_CONSTRAINT", severity: "WARNING", count: 2, analysed: 40 },
        { ruleId: "ACTIVITY_CONSTRAINT", severity: "INFO", count: 25, analysed: null },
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
  assert.equal(csv[1], "Logic - Activities missing predecessors,relationships,WARNING,activities,100,12,6,50,10,fail,");

  // An analysed base of zero is a population Help emptied completely: nothing was read, so the
  // row must not claim a clean 0% either.
  const emptied = evaluateScheduleCheck(
    checkWith({ rules: [{ ruleId: "OPEN_START", severity: "WARNING", count: 0, analysed: 0 }] }),
    settings,
  );
  const emptyRow = emptied.rows.find((row) => row.ruleId === "OPEN_START")!;
  assert.equal(emptyRow.measurable, false);
  assert.equal(emptyRow.percent, null);
  assert.equal(emptyRow.status, "skipped");
});
