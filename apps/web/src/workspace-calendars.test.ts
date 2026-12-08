import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { formatJalaliDateInput, parseJalaliDateInput } from "./workspace-jalali-entry.js";
import {
  buildCalendarMonth,
  calendarMonthAnchor,
  shiftCalendarMonth,
  buildExceptionRequest,
  copyCalendar,
  createCalendar,
  deleteCalendar,
  deleteCalendarException,
  loadCalendarCatalogue,
  loadCalendarExceptions,
  loadCalendarSnapshot,
  loadCalendarUsage,
  parseCalendarUsage,
  formatWorkdayShifts,
  loadCalendarWorkHours,
  parseWorkdayShifts,
  resolveWeekStartDay,
  reviseCalendarException,
  saveCalendarException,
  saveCalendarWorkHourRule,
  updateCalendar,
  weekOrder,
  weekStartOffset,
  type CalendarExceptionInput,
} from "./workspace-calendars.js";
import { ADMIN_API_VERSION } from "./workspace-administration.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

const CALENDAR = {
  calendar_id: "CAL-PRJ",
  calendar_version: "1",
  kind: "working-time",
  calendar_type: "project",
  name: "Project calendar",
  record_revision: 3,
};

const SNAPSHOT = {
  contract_version: "p6-calendar-read-api.v1",
  kind: "calendar_snapshot",
  scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
  calendar: CALENDAR,
  snapshot: {
    kind: "working-time",
    system: "gregorian",
    working_weekdays: [5, 6, 0, 1, 2],
    holidays: ["2026-01-01"],
    daily_intervals: { "0": [["08:00", "12:00"], ["13:00", "17:00"]] },
    time_period_factors: {
      hours_per_day: "8",
      hours_per_week: "40",
      hours_per_month: "173.33",
      hours_per_year: "2080",
    },
  },
};

type Calls = {
  gets: { path: string; context: ProjectContext }[];
  posts: { path: string; request: unknown; idempotencyKey?: string }[];
  patches: { path: string; request: unknown }[];
  puts: { path: string; request: unknown }[];
  deletes: { path: string; request: unknown }[];
};

function transportWith(
  result: ApiResult<unknown>,
  calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] },
): ApiTransport {
  return {
    async get(path, context) {
      calls.gets.push({ path, context });
      return result as ApiResult<never>;
    },
    async post(path, request, _context, idempotencyKey) {
      calls.posts.push({ path, request, idempotencyKey });
      return result as ApiResult<never>;
    },
    async patch(path, request) {
      calls.patches.push({ path, request });
      return result as ApiResult<never>;
    },
    async put(path, request) {
      calls.puts.push({ path, request });
      return result as ApiResult<never>;
    },
    async delete(path, request) {
      calls.deletes.push({ path, request });
      return result as ApiResult<never>;
    },
  };
}

test("calendar snapshot read preserves persisted working time and factors", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const result = await loadCalendarSnapshot(transportWith({ ok: true, data: SNAPSHOT }, calls), CONTEXT, "CAL-PRJ", "1");
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(calls.gets[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1/snapshot");
  assert.deepEqual(result.data.snapshot.workingWeekdays, [5, 6, 0, 1, 2]);
  assert.deepEqual(result.data.snapshot.holidays, ["2026-01-01"]);
  assert.deepEqual(result.data.snapshot.dailyIntervals["0"], [["08:00", "12:00"], ["13:00", "17:00"]]);
  assert.equal(result.data.snapshot.factors.hours_per_month, "173.33");
  assert.equal(result.data.snapshot.system, "gregorian");
  assert.equal(result.data.calendar.recordRevision, 3);
});

test("calendar snapshot read fails closed on a different calendar reference or contract", async () => {
  const mismatch = await loadCalendarSnapshot(
    transportWith({ ok: true, data: { ...SNAPSHOT, calendar: { ...CALENDAR, calendar_id: "OTHER" } } }),
    CONTEXT,
    "CAL-PRJ",
    "1",
  );
  assert.equal(mismatch.ok, false);
  if (!mismatch.ok) assert.equal(mismatch.error.code, "CALENDAR_REFERENCE_MISMATCH");

  const wrongContract = await loadCalendarSnapshot(
    transportWith({ ok: true, data: { ...SNAPSHOT, contract_version: "v0" } }),
    CONTEXT,
    "CAL-PRJ",
    "1",
  );
  assert.equal(wrongContract.ok, false);
  if (!wrongContract.ok) assert.equal(wrongContract.error.code, "INVALID_CALENDAR_SNAPSHOT");

  const badWeekday = await loadCalendarSnapshot(
    transportWith({ ok: true, data: { ...SNAPSHOT, snapshot: { ...SNAPSHOT.snapshot, working_weekdays: [9] } } }),
    CONTEXT,
    "CAL-PRJ",
    "1",
  );
  assert.equal(badWeekday.ok, false);
  if (!badWeekday.ok) assert.equal(badWeekday.error.code, "INVALID_CALENDAR_SNAPSHOT");
});

test("calendar catalogue read uses the read contract and rejects unknown shapes", async () => {
  const ok = await loadCalendarCatalogue(
    transportWith({
      ok: true,
      data: { contract_version: "p6-calendar-read-api.v1", kind: "calendar_catalog", calendars: [CALENDAR] },
    }),
    CONTEXT,
  );
  assert.equal(ok.ok, true);
  if (ok.ok) assert.equal(ok.data[0].calendarId, "CAL-PRJ");

  const invalid = await loadCalendarCatalogue(transportWith({ ok: true, data: { kind: "calendar_catalog" } }), CONTEXT);
  assert.equal(invalid.ok, false);
  if (!invalid.ok) assert.equal(invalid.error.code, "INVALID_CALENDAR_CATALOG");
});

test("calendar exceptions are read with their stored mode, hours and intervals", async () => {
  const result = await loadCalendarExceptions(
    transportWith({
      ok: true,
      data: {
        contract_version: "p6-calendar.v1",
        exceptions: [
          { calendar_id: "CAL-PRJ", calendar_version: "1", date: "2026-01-02", mode: "nonwork", system: "gregorian", total_work_hours: null, intervals: [] },
          { calendar_id: "CAL-PRJ", calendar_version: "1", date: "2026-01-03", mode: "detailed-work-hours", system: "gregorian", total_work_hours: null, intervals: [["09:00", "12:00"]] },
        ],
      },
    }),
    CONTEXT,
    "CAL-PRJ",
    "1",
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.length, 2);
  assert.deepEqual(result.data[1].intervals, [["09:00", "12:00"]]);
});

test("calendar usage lists references and fails closed on drift", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const payload = {
    contract_version: "p6-calendar-usage-api.v1",
    kind: "calendar_usage",
    calendar: { calendar_id: "CAL-PRJ", calendar_version: "1" },
    total: 2,
    counts: { resource_assignment_calendar: 1, resource_calendar_assignment: 1 },
    usages: [
      { kind: "resource_assignment_calendar", reference_id: "ASG-1", details: { activity_id: "A100" } },
      { kind: "resource_calendar_assignment", reference_id: "R1", details: { calendar_version: null } },
    ],
  };
  const ok = await loadCalendarUsage(transportWith({ ok: true, data: payload }, calls), CONTEXT, "CAL-PRJ", "1");
  assert.equal(ok.ok, true);
  assert.equal(calls.gets[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1/uses");
  if (ok.ok) {
    assert.equal(ok.data.total, 2);
    assert.equal(ok.data.counts.resource_assignment_calendar, 1);
    assert.deepEqual(ok.data.usages[1].details, { calendar_version: null });
  }

  assert.throws(() => parseCalendarUsage({ ...payload, total: 3 }, "CAL-PRJ", "1"), /INVALID_CALENDAR_USAGE/);
  assert.throws(() => parseCalendarUsage({ ...payload, calendar: { calendar_id: "OTHER", calendar_version: "1" } }, "CAL-PRJ", "1"), /INVALID_CALENDAR_USAGE/);
  assert.throws(() => parseCalendarUsage({ ...payload, usages: [{ kind: "", reference_id: "X", details: {} }, payload.usages[1]] }, "CAL-PRJ", "1"), /INVALID_CALENDAR_USAGE/);
});

test("calendar update uses PATCH with the persisted revision and kind", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const calendar = {
    calendarId: "CAL-PRJ",
    calendarVersion: "1",
    name: "Project calendar",
    kind: "working-time",
    calendarType: "project",
    recordRevision: 3,
  };
  const result = await updateCalendar(
    transportWith({ ok: true, data: { ...CALENDAR, name: "Renamed", record_revision: 4 } }, calls),
    CONTEXT,
    calendar,
    { name: "  Renamed  ", calendarType: "project" },
  );
  assert.equal(result.ok, true);
  assert.equal(calls.patches[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1");
  assert.deepEqual(calls.patches[0].request, {
    contract_version: "p6-calendar.v1",
    calendar_id: "CAL-PRJ",
    calendar_version: "1",
    calendar_type: "project",
    kind: "working-time",
    name: "Renamed",
    expected_revision: 3,
    base_calendar_id: null,
    base_calendar_version: null,
  });

  const missingName = await updateCalendar(transportWith({ ok: true, data: CALENDAR }), CONTEXT, calendar, { name: " ", calendarType: "project" });
  assert.equal(missingName.ok, false);
  if (!missingName.ok) assert.equal(missingName.error.code, "CALENDAR_NAME_REQUIRED");
});

test("calendar update preserves, changes and clears the inherited base calendar", async () => {
  const calendar = {
    calendarId: "CAL-PRJ",
    calendarVersion: "1",
    name: "Project calendar",
    kind: "working-time",
    calendarType: "project",
    recordRevision: 3,
    baseCalendarId: "CAL-GLOBAL",
    baseCalendarVersion: "1",
  };
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const payload = (index: number) => calls.patches[index].request as Record<string, unknown>;
  const preserved = await updateCalendar(
    transportWith({ ok: true, data: { ...CALENDAR, name: "Renamed", record_revision: 4 } }, calls),
    CONTEXT,
    calendar,
    { name: "Renamed", calendarType: "project" },
  );
  assert.equal(preserved.ok, true);
  assert.equal(payload(0).base_calendar_id, "CAL-GLOBAL");
  assert.equal(payload(0).base_calendar_version, "1");

  const changedCalls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  await updateCalendar(
    transportWith({ ok: true, data: CALENDAR }, changedCalls),
    CONTEXT,
    calendar,
    { name: "Renamed", calendarType: "project", baseCalendarId: "CAL-OTHER", baseCalendarVersion: "2" },
  );
  assert.equal((changedCalls.patches[0].request as Record<string, unknown>).base_calendar_id, "CAL-OTHER");
  assert.equal((changedCalls.patches[0].request as Record<string, unknown>).base_calendar_version, "2");

  const clearedCalls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  await updateCalendar(
    transportWith({ ok: true, data: CALENDAR }, clearedCalls),
    CONTEXT,
    calendar,
    { name: "Renamed", calendarType: "project", baseCalendarId: null },
  );
  assert.equal((clearedCalls.patches[0].request as Record<string, unknown>).base_calendar_id, null);
  assert.equal((clearedCalls.patches[0].request as Record<string, unknown>).base_calendar_version, null);
});

test("calendar month grid follows the stored workweek and exceptions", () => {
  const november = buildCalendarMonth("gregorian", "2026-11-15", [0, 1, 2, 3, 4], [
    { calendarId: "CAL", calendarVersion: "1", date: "2026-11-05", mode: "nonwork", system: "gregorian", totalWorkHours: null, intervals: [], recordRevision: 1 },
  ]);
  assert.ok(november);
  assert.equal(november.system, "gregorian");
  assert.equal(november.year, 2026);
  assert.equal(november.month, 11);
  assert.equal(november.days.length, 30);
  assert.equal(november.leading, 6, "2026-11-01 is a Sunday in a Monday-first grid");
  assert.equal(november.days[0].date, "2026-11-01");
  assert.equal(november.days[0].working, false);
  assert.equal(november.days[1].working, true, "Monday is a working day");
  assert.equal(november.days[4].exception?.mode, "nonwork");
  assert.equal(november.days[4].date, "2026-11-05");

  const aban = buildCalendarMonth("jalali", "2026-11-15", [5, 6, 0, 1, 2], []);
  assert.ok(aban);
  assert.equal(aban.system, "jalali");
  assert.equal(aban.year, 1405);
  assert.equal(aban.month, 8);
  assert.equal(aban.days.length, 30, "Aban 1405 has 30 days");
  assert.equal(aban.days[0].date, "2026-10-23");
  assert.equal(aban.days.at(-1)?.date, "2026-11-21");
  assert.equal(aban.leading, 4, "1405/08/01 is a Friday in a Monday-first grid");

  assert.equal(buildCalendarMonth("gregorian", "not-a-date", [], []), null);
});

test("calendar month anchor and shift stay inside the requested system", () => {
  assert.equal(calendarMonthAnchor("gregorian", "2026-11-15"), "2026-11-01");
  assert.equal(calendarMonthAnchor("jalali", "2026-11-15"), "2026-10-23");
  assert.equal(shiftCalendarMonth("gregorian", "2026-12-15", 1), "2027-01-01");
  assert.equal(shiftCalendarMonth("gregorian", "2026-01-15", -1), "2025-12-01");
  assert.equal(shiftCalendarMonth("jalali", "2027-02-20", 1), "2027-03-21");
  assert.equal(shiftCalendarMonth("jalali", "2027-03-21", -1), "2027-02-20");
});

test("split-shift parser accepts ordered ranges and rejects overlap or malformed input", () => {
  assert.deepEqual(parseWorkdayShifts("08:00-12:00, 13:00-17:00"), [["08:00", "12:00"], ["13:00", "17:00"]]);
  assert.equal(parseWorkdayShifts("08:00-12:00, 11:00-13:00"), null);
  assert.equal(parseWorkdayShifts("8:00-12:00"), null);
  assert.equal(parseWorkdayShifts("12:00-08:00"), null);
  assert.equal(parseWorkdayShifts(""), null);
  assert.equal(formatWorkdayShifts([["08:00", "12:00"], ["13:00", "17:00"]]), "08:00-12:00, 13:00-17:00");
  assert.equal(formatWorkdayShifts([["08:00:00", "12:00:00"]]), "08:00-12:00");
});

test("calendar work hours read every stored contract and fail closed on bad rows", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const result = await loadCalendarWorkHours(
    transportWith({
      ok: true,
      data: {
        contract_version: "p6-calendar.v1",
        work_hours: [
          { kind: "standard_work_week", weekday: 0, is_working_day: true, total_work_hours: "8", intervals: [] },
          { kind: "standard_detailed_work_hours", weekday: 0, is_working_day: true, total_work_hours: null, intervals: [["08:00", "12:00"], ["13:00", "17:00"]] },
        ],
      },
    }, calls),
    CONTEXT,
    "CAL-PRJ",
    "1",
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(calls.gets[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1/work-hours");
  assert.equal(result.data.length, 2);
  assert.deepEqual(result.data[1].intervals, [["08:00", "12:00"], ["13:00", "17:00"]]);

  const invalid = await loadCalendarWorkHours(
    transportWith({ ok: true, data: { work_hours: [{ kind: "standard_work_week", weekday: 9 }] } }),
    CONTEXT,
    "CAL-PRJ",
    "1",
  );
  assert.equal(invalid.ok, false);
  if (!invalid.ok) assert.equal(invalid.error.code, "INVALID_CALENDAR_WORK_HOURS");
});

test("work hour save posts the rule and uses the master revision for edits", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const calendar = { calendarId: "CAL-PRJ", calendarVersion: "1", name: "Project calendar", kind: "working-time", calendarType: "project", recordRevision: 3 };
  const rule = { kind: "standard_work_week" as const, weekday: 0, isWorkingDay: true, totalWorkHours: "8", intervals: [] as readonly (readonly string[])[] };
  const saved = await saveCalendarWorkHourRule(
    transportWith({ ok: true, data: { kind: "standard_work_week", weekday: 0, is_working_day: true, total_work_hours: "8", intervals: [] } }, calls),
    CONTEXT,
    calendar,
    rule,
    false,
  );
  assert.equal(saved.ok, true);
  assert.deepEqual(calls.posts[0].request, {
    kind: "standard_work_week",
    weekday: 0,
    is_working_day: true,
    total_work_hours: "8",
    intervals: [],
  });

  await saveCalendarWorkHourRule(transportWith({ ok: true, data: { kind: "standard_work_week", weekday: 0, is_working_day: true, total_work_hours: "9", intervals: [] } }, calls), CONTEXT, calendar, { ...rule, totalWorkHours: "9" }, true);
  assert.equal((calls.posts[1].request as Record<string, unknown>).replace, true);
  assert.equal((calls.posts[1].request as Record<string, unknown>).expected_revision, 3);

  const missingWeekday = await saveCalendarWorkHourRule(transportWith({ ok: true, data: {} }), CONTEXT, calendar, { ...rule, weekday: null }, false);
  assert.equal(missingWeekday.ok, false);
  if (!missingWeekday.ok) assert.equal(missingWeekday.error.code, "WEEKDAY_REQUIRED");
});

test("calendar creation posts a base reference and refuses incomplete input", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const input = { calendarId: "CAL-NEW", calendarVersion: "1", calendarType: "resource", kind: "working-day", name: "Crew calendar", baseCalendarId: "CAL-PRJ", baseCalendarVersion: "1", system: "gregorian" as const };
  const created = await createCalendar(
    transportWith({ ok: true, data: { ...CALENDAR, calendar_id: "CAL-NEW", calendar_type: "resource" } }, calls),
    CONTEXT,
    input,
  );
  assert.equal(created.ok, true);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/p6/calendars");
  assert.deepEqual(calls.posts[0].request, {
    contract_version: "p6-calendar.v1",
    calendar_id: "CAL-NEW",
    calendar_version: "1",
    calendar_type: "resource",
    kind: "working-day",
    name: "Crew calendar",
    expected_revision: 0,
    base_calendar_id: "CAL-PRJ",
    base_calendar_version: "1",
    system: "gregorian",
  });
  // Without a base the request must carry a complete working week; an empty
  // one is refused instead of inventing a calendar definition.
  const noBase = await createCalendar(transportWith({ ok: true, data: CALENDAR }), CONTEXT, { ...input, baseCalendarId: "", baseCalendarVersion: "" });
  assert.equal(noBase.ok, false);
  if (!noBase.ok) assert.equal(noBase.error.code, "CALENDAR_WORKING_WEEK_REQUIRED");
  const badKind = await createCalendar(transportWith({ ok: true, data: CALENDAR }), CONTEXT, { ...input, kind: "other" });
  assert.equal(badKind.ok, false);
  if (!badKind.ok) assert.equal(badKind.error.code, "INVALID_CALENDAR_KIND");
});

test("root calendar creation sends the working week as the immutable definition", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const created = await createCalendar(
    transportWith({ ok: true, data: { ...CALENDAR, calendar_id: "CAL-ROOT", kind: "working-day" } }, calls),
    CONTEXT,
    {
      calendarId: "CAL-ROOT",
      calendarVersion: "1",
      calendarType: "project",
      kind: "working-day",
      name: "Root calendar",
      system: "gregorian",
      workingWeekdays: [5, 1, 1, 2, 3, 4],
    },
  );
  assert.equal(created.ok, true);
  assert.deepEqual(calls.posts[0].request, {
    contract_version: "p6-calendar.v1",
    calendar_id: "CAL-ROOT",
    calendar_version: "1",
    calendar_type: "project",
    kind: "working-day",
    name: "Root calendar",
    expected_revision: 0,
    definition: { system: "gregorian", working_weekdays: [1, 2, 3, 4, 5] },
  });
  const incomplete = await createCalendar(transportWith({ ok: true, data: CALENDAR }), CONTEXT, {
    calendarId: "CAL-ROOT",
    calendarVersion: "1",
    calendarType: "project",
    kind: "working-day",
    name: "Root calendar",
    baseCalendarId: "CAL-PRJ",
    system: "gregorian",
    workingWeekdays: [0],
  });
  assert.equal(incomplete.ok, false);
  if (!incomplete.ok) assert.equal(incomplete.error.code, "INCOMPLETE_BASE_CALENDAR_REFERENCE");
  const badWeekday = await createCalendar(transportWith({ ok: true, data: CALENDAR }), CONTEXT, {
    calendarId: "CAL-ROOT",
    calendarVersion: "1",
    calendarType: "project",
    kind: "working-day",
    name: "Root calendar",
    system: "gregorian",
    workingWeekdays: [7],
  });
  assert.equal(badWeekday.ok, false);
  if (!badWeekday.ok) assert.equal(badWeekday.error.code, "INVALID_CALENDAR_WEEKDAY");
});

test("calendar exception deletion targets the exact stored date", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const calendar = { calendarId: "CAL-PRJ", calendarVersion: "1", name: "Project calendar", kind: "working-time", calendarType: "project", recordRevision: 3 };
  const result = await deleteCalendarException(transportWith({ ok: true, data: { deleted: true } }, calls), CONTEXT, calendar, "2026-01-02");
  assert.equal(result.ok, true);
  assert.equal(calls.deletes[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1/exceptions/2026-01-02");
  const invalid = await deleteCalendarException(transportWith({ ok: true, data: { deleted: true } }), CONTEXT, calendar, "2026-13-01");
  assert.equal(invalid.ok, false);
  if (!invalid.ok) assert.equal(invalid.error.code, "INVALID_EXCEPTION_DATE");
});

test("calendar copy refuses a self-target and posts the target reference", async () => {
  const calendar = {
    calendarId: "CAL-PRJ",
    calendarVersion: "1",
    name: "Project calendar",
    kind: "working-time",
    calendarType: "project",
    recordRevision: 3,
  };
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const copied = await copyCalendar(
    transportWith({ ok: true, data: { ...CALENDAR, calendar_id: "CAL-2", calendar_version: "1" } }, calls),
    CONTEXT,
    calendar,
    "CAL-2",
    "1",
  );
  assert.equal(copied.ok, true);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1/copy");
  assert.deepEqual(calls.posts[0].request, { target_calendar_id: "CAL-2", target_calendar_version: "1" });

  const self = await copyCalendar(transportWith({ ok: true, data: CALENDAR }), CONTEXT, calendar, "CAL-PRJ", "1");
  assert.equal(self.ok, false);
  if (!self.ok) assert.equal(self.error.code, "CALENDAR_TARGET_ALREADY_SELECTED");
});

test("calendar delete sends the expected revision and requires a real deletion", async () => {
  const calendar = {
    calendarId: "CAL-PRJ",
    calendarVersion: "1",
    name: "Project calendar",
    kind: "working-time",
    calendarType: "project",
    recordRevision: 3,
  };
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const deleted = await deleteCalendar(transportWith({ ok: true, data: { deleted: true } }, calls), CONTEXT, calendar);
  assert.equal(deleted.ok, true);
  assert.equal(calls.deletes[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1");
  assert.deepEqual(calls.deletes[0].request, { expected_revision: 3 });

  const fake = await deleteCalendar(transportWith({ ok: true, data: { deleted: false } }), CONTEXT, calendar);
  assert.equal(fake.ok, false);
  if (!fake.ok) assert.equal(fake.error.code, "INVALID_CALENDAR_DELETE_RESPONSE");
});

test("exception request keeps modes and converts Jalali days without shifting the date", () => {
  const nonwork: CalendarExceptionInput = { date: "2026-03-21", mode: "nonwork", totalWorkHours: null, start: null, end: null };
  assert.deepEqual(buildExceptionRequest(nonwork, "gregorian"), {
    date: "2026-03-21",
    mode: "nonwork",
    system: "gregorian",
    total_work_hours: null,
    intervals: [],
  });

  const jalali = buildExceptionRequest(nonwork, "jalali");
  assert.ok(jalali);
  const typed = String(jalali.date);
  assert.equal(typed, formatJalaliDateInput("2026-03-21").replaceAll("/", "-"));
  assert.ok(parseJalaliDateInput(typed));
  assert.equal(jalali.system, "jalali");

  assert.equal(buildExceptionRequest({ ...nonwork, mode: "total-work-hours", totalWorkHours: "0" }, "gregorian")?.total_work_hours, "0");
  assert.equal(buildExceptionRequest({ ...nonwork, mode: "total-work-hours", totalWorkHours: "eight" }, "gregorian"), null);
  assert.equal(
    buildExceptionRequest({ ...nonwork, mode: "detailed-work-hours", start: "13:00", end: "12:00" }, "gregorian"),
    null,
  );
  assert.deepEqual(
    buildExceptionRequest({ ...nonwork, mode: "detailed-work-hours", start: "08:00", end: "12:00" }, "gregorian")?.intervals,
    [["08:00", "12:00"]],
  );
  assert.equal(buildExceptionRequest({ ...nonwork, date: "2026-02-30", mode: "nonwork" }, "gregorian"), null);
});

test("exception save posts to the calendar exception route and surfaces failure codes", async () => {
  const calendar = {
    calendarId: "CAL-PRJ",
    calendarVersion: "1",
    name: "Project calendar",
    kind: "working-time",
    calendarType: "project",
    recordRevision: 3,
  };
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const saved = await saveCalendarException(
    transportWith(
      { ok: true, data: { calendar_id: "CAL-PRJ", calendar_version: "1", date: "2026-01-02", mode: "nonwork", system: "gregorian", total_work_hours: null, intervals: [] } },
      calls,
    ),
    CONTEXT,
    calendar,
    "gregorian",
    { date: "2026-01-02", mode: "nonwork", totalWorkHours: null, start: null, end: null },
  );
  assert.equal(saved.ok, true);
  assert.equal(calls.posts[0].path, "/api/projects/project-1/p6/calendars/CAL-PRJ/1/exceptions");

  const rejected = await saveCalendarException(
    transportWith({ ok: false, error: { code: "CALENDAR_EXCEPTION_DUPLICATE", retryable: false, message_key: "error.test", available_actions: [] } }),
    CONTEXT,
    calendar,
    "gregorian",
    { date: "2026-01-02", mode: "nonwork", totalWorkHours: null, start: null, end: null },
  );
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "CALENDAR_EXCEPTION_DUPLICATE");
});

test("calendar creation sends the requested Jalali date system", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const created = await createCalendar(
    transportWith({ ok: true, data: { ...CALENDAR, calendar_id: "CAL-JAL", calendar_type: "resource" } }, calls),
    CONTEXT,
    {
      calendarId: "CAL-JAL", calendarVersion: "1", calendarType: "resource", kind: "working-day",
      name: "Jalali crew calendar", baseCalendarId: "CAL-PRJ", baseCalendarVersion: "1", system: "jalali",
    },
  );
  assert.equal(created.ok, true);
  assert.equal((calls.posts[0].request as Record<string, unknown>).system, "jalali");

  const invalid = await createCalendar(
    transportWith({ ok: true, data: CALENDAR }),
    CONTEXT,
    {
      calendarId: "CAL-JAL", calendarVersion: "1", calendarType: "resource", kind: "working-day",
      name: "Jalali crew calendar", baseCalendarId: "CAL-PRJ", baseCalendarVersion: "1",
      system: "hijri" as unknown as "jalali",
    },
  );
  assert.equal(invalid.ok, false);
  if (!invalid.ok) assert.equal(invalid.error.code, "INVALID_CALENDAR_SYSTEM");
});

test("exception revision sends the stored record revision and canonical date", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const calendar = { calendarId: "CAL-JAL", calendarVersion: "1", name: "Jalali calendar", kind: "working-day", calendarType: "resource", recordRevision: 2 };
  const exception = {
    calendarId: "CAL-JAL", calendarVersion: "1", date: "2026-12-25", mode: "nonwork",
    system: "jalali", totalWorkHours: null, intervals: [], recordRevision: 3,
  };
  const revised = await reviseCalendarException(
    transportWith(
      { ok: true, data: { calendar_id: "CAL-JAL", calendar_version: "1", date: "2026-12-25", mode: "total-work-hours", system: "jalali", total_work_hours: "6", intervals: [], record_revision: 4 } },
      calls,
    ),
    CONTEXT,
    calendar,
    exception,
    { date: "2026-12-25", mode: "total-work-hours", totalWorkHours: "6", start: null, end: null },
  );
  assert.equal(revised.ok, true);
  if (revised.ok) assert.equal(revised.data.recordRevision, 4);
  assert.equal(calls.puts[0].path, "/api/projects/project-1/p6/calendars/CAL-JAL/1/exceptions/2026-12-25");
  const request = calls.puts[0].request as Record<string, unknown>;
  assert.equal(request.expected_revision, 3);
  assert.equal(request.mode, "total-work-hours");
  assert.equal(request.total_work_hours, "6");

  const invalid = await reviseCalendarException(
    transportWith({ ok: true, data: {} }),
    CONTEXT,
    calendar,
    { ...exception, recordRevision: 0 },
    { date: "2026-12-25", mode: "nonwork", totalWorkHours: null, start: null, end: null },
  );
  assert.equal(invalid.ok, false);
  if (!invalid.ok) assert.equal(invalid.error.code, "EXCEPTION_REVISION_REQUIRED");
});

// -- Options > General: the Starting Day of Week reaches the calendars -------
//
// ch. 12 printed p. 5 note: "This setting applies to all global, project, and
// resource calendars", and ch. 14 printed p. 71 defines the field as "The first
// day of the week for global, project, and resource calendars". No printed page
// gives a starting value, so an unset field keeps this window's own Monday
// (Decision Register D-601 and D-602).

const WEEKDAY_NAMES = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

test("an unset or unprintable starting day keeps the window's Monday-based week", () => {
  assert.equal(weekStartOffset(""), 0);
  assert.equal(weekStartOffset(null), 0);
  assert.equal(weekStartOffset("funday"), 0);
  assert.deepEqual(weekOrder("").map((day) => day.en), WEEKDAY_NAMES);
});

test("a stored starting day rotates the seven weekday columns", () => {
  assert.equal(weekStartOffset("saturday"), 5);
  assert.deepEqual(
    weekOrder("saturday").map((day) => day.index),
    [5, 6, 0, 1, 2, 3, 4],
  );
  // Each label stays attached to its own weekday, so a column heading still acts
  // on the day it names after the rotation.
  assert.deepEqual(
    weekOrder("sunday").map((day) => [day.en, day.index]),
    [
      ["Sunday", 6],
      ["Monday", 0],
      ["Tuesday", 1],
      ["Wednesday", 2],
      ["Thursday", 3],
      ["Friday", 4],
      ["Saturday", 5],
    ],
  );
});

test("the month grid starts its weeks on the stored day", () => {
  // 2026-11-01 is a Sunday: the last column of a Monday-based week, the second
  // column of a Saturday-based one, and the first of a Sunday-based one.
  const working = [0, 1, 2, 3, 4];
  const monday = buildCalendarMonth("gregorian", "2026-11-15", working, []);
  const saturday = buildCalendarMonth("gregorian", "2026-11-15", working, [], "saturday");
  const sunday = buildCalendarMonth("gregorian", "2026-11-15", working, [], "sunday");
  const unset = buildCalendarMonth("gregorian", "2026-11-15", working, [], "funday");
  assert.equal(monday?.leading, 6);
  assert.equal(saturday?.leading, 1);
  assert.equal(sunday?.leading, 0);
  assert.equal(unset?.leading, 6);
  // Rotation moves the leading blanks only; the month's own days are untouched.
  assert.deepEqual(
    saturday?.days.map((day) => day.date),
    monday?.days.map((day) => day.date),
  );
});

test("the calendar window reads its starting day from Admin Preferences", async () => {
  const calls: Calls = { gets: [], posts: [], patches: [], puts: [], deletes: [] };
  const day = await resolveWeekStartDay(
    transportWith(
      {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          currency: "USD",
          unit_of_measure: "day",
          date_display: "gregorian",
          decimal_places: 2,
          fiscal_year_start_month: 1,
          week_start_day: "Saturday",
          revision: 3,
        },
      },
      calls,
    ),
    CONTEXT,
  );
  assert.equal(day, "saturday");
  assert.equal(calls.gets[0].path, "/api/projects/project-1/administration/preferences");
});

test("a starting day the window cannot read leaves the week Monday-based", async () => {
  const refused = await resolveWeekStartDay(
    transportWith({
      ok: false,
      error: { code: "ADMIN_REQUEST_INVALID", retryable: false, message_key: "error.test", available_actions: [] },
    }),
    CONTEXT,
  );
  assert.equal(refused, "");

  const unparseable = await resolveWeekStartDay(
    transportWith({ ok: true, data: { contract_version: "v0" } }),
    CONTEXT,
  );
  assert.equal(unparseable, "");

  const outsideTheList = await resolveWeekStartDay(
    transportWith({
      ok: true,
      data: {
        contract_version: ADMIN_API_VERSION,
        currency: "USD",
        unit_of_measure: "day",
        date_display: "gregorian",
        decimal_places: 2,
        fiscal_year_start_month: 1,
        week_start_day: "funday",
        revision: 3,
      },
    }),
    CONTEXT,
  );
  assert.equal(outsideTheList, "");
});
