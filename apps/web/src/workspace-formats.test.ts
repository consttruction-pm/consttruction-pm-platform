import test from "node:test";
import assert from "node:assert/strict";

import {
  canRestateTime,
  formatCostValue,
  formatDisplayDate,
  formatDisplayDateTime,
  formatDisplayDayTick,
  formatDurationQuantity,
  formatStoredRate,
  formatTimeQuantity,
  formatUnitsTime,
  formatWorkQuantity,
  isCostColumn,
  isDurationColumn,
  isWorkUnitColumn,
  restateTime,
  storedTimeUnit,
  timeFactorsFromCalendar,
  VIEW_CURRENCIES,
} from "./workspace-formats.js";
import { DEFAULT_FORMATS, normalizeFormats } from "./workspace-presentation.js";

const factors = timeFactorsFromCalendar({
  hours_per_day: "8",
  hours_per_week: "40",
  hours_per_month: "160",
  hours_per_year: "1920",
});

test("stored duration units map to the display vocabulary", () => {
  assert.equal(storedTimeUnit("working-day"), "day");
  assert.equal(storedTimeUnit("working-hour"), "hour");
  assert.equal(storedTimeUnit("WORKING_DAY"), "day");
  assert.equal(storedTimeUnit(""), null);
  assert.equal(storedTimeUnit(null), null);
});

test("a calendar with no declared factors offers no conversion", () => {
  assert.equal(timeFactorsFromCalendar({
    hours_per_day: null,
    hours_per_week: null,
    hours_per_month: null,
    hours_per_year: null,
  }), null);
  assert.equal(timeFactorsFromCalendar(null), null);
});

test("restatement only crosses periods the calendar declared", () => {
  assert.equal(restateTime(16, "hour", "day", factors), 2);
  assert.equal(restateTime(2, "day", "hour", factors), 16);
  assert.equal(restateTime(2, "day", "week", factors), 0.4);
  const dayOnly = timeFactorsFromCalendar({
    hours_per_day: "10",
    hours_per_week: null,
    hours_per_month: null,
    hours_per_year: null,
  });
  assert.equal(canRestateTime(dayOnly, "day", "week"), false);
  assert.equal(restateTime(2, "day", "week", dayOnly), null);
  assert.equal(restateTime(2, "day", "hour", dayOnly), 20);
});

test("the duration format applies label, decimals and the stored unit", () => {
  assert.equal(
    formatTimeQuantity(5, "day", { unit: "day", subUnit: false, decimals: 2, showLabel: true }, factors),
    "5 d",
  );
  assert.equal(
    formatTimeQuantity(5.5, "day", { unit: "day", subUnit: false, decimals: 2, showLabel: false }, factors),
    "5.5",
  );
  assert.equal(
    formatTimeQuantity(5.5, "day", { unit: "day", subUnit: false, decimals: 1, showLabel: false }, factors),
    "5.5",
  );
  assert.equal(
    formatTimeQuantity(5.5, "day", { unit: "day", subUnit: false, decimals: 0, showLabel: false }, factors),
    "6",
  );
  // 56 hours in a five-day, eight-hour week reads 1w 2d.
  assert.equal(
    formatTimeQuantity(56, "hour", { unit: "week", subUnit: true, decimals: 1, showLabel: true }, factors),
    "1w 2d",
  );
  // Below one display unit the sub-unit carries the value instead of "0w 3.8d".
  assert.equal(
    formatTimeQuantity(30, "hour", { unit: "week", subUnit: true, decimals: 1, showLabel: true }, factors),
    "3.8d",
  );
  // Without a declared week the same preference keeps the stored unit.
  const dayOnly = timeFactorsFromCalendar({
    hours_per_day: "8",
    hours_per_week: null,
    hours_per_month: null,
    hours_per_year: null,
  });
  assert.equal(
    formatTimeQuantity(30, "hour", { unit: "week", subUnit: false, decimals: 0, showLabel: true }, dayOnly),
    "30 h",
  );
});

test("a value with no declared unit is never labelled", () => {
  assert.equal(
    formatTimeQuantity(5, null, { unit: "day", subUnit: false, decimals: 2, showLabel: true }, factors),
    null,
  );
});

test("durations and units follow their own preference blocks", () => {
  const formats = normalizeFormats({
    durations: { unit: "day", showLabel: true, decimals: 0 },
    units: { unit: "hour", showLabel: true, decimals: 1 },
  });
  assert.equal(formatDurationQuantity(16, "hour", formats, factors), "2 d");
  assert.equal(
    // Same number, different block: the Units Format keeps the stored unit.
    formatTimeQuantity(16, "hour", formats.units, factors),
    "16 h",
  );});

test("defaults reproduce the values the grid already printed", () => {
  assert.equal(DEFAULT_FORMATS.dateOrder, "year-first");
  assert.equal(DEFAULT_FORMATS.showCurrencySymbol, false);
  assert.equal(DEFAULT_FORMATS.currency, "");
  assert.equal(DEFAULT_FORMATS.separator, "-");
  assert.equal(DEFAULT_FORMATS.unitsTime, "units-duration");
  assert.equal(formatDisplayDate("2026-03-05", "gregorian", DEFAULT_FORMATS), "2026-03-05");
  assert.equal(formatTimeQuantity(5, "day", DEFAULT_FORMATS.durations, factors), "5");
});

test("the date format reorders without moving the day", () => {
  const dayFirst = normalizeFormats({ dateOrder: "day-first" });
  assert.equal(formatDisplayDate("2026-03-05", "gregorian", dayFirst), "05-03-2026");
  const monthFirst = normalizeFormats({ dateOrder: "month-first", leadingZeroes: false });
  assert.equal(formatDisplayDate("2026-03-05", "gregorian", monthFirst), "3-5-2026");
  // Options > Separator is one control, applied to whichever order is chosen.
  const slashed = normalizeFormats({ dateOrder: "day-first", separator: "/" });
  assert.equal(formatDisplayDate("2026-03-05", "gregorian", slashed), "05/03/2026");
  // Options > Month name is independent of the order.
  const monthName = normalizeFormats({ dateOrder: "day-first", monthName: true, fourDigitYear: false });
  assert.equal(formatDisplayDate("2026-03-05", "gregorian", monthName), "05-Mar-26");
  // Options > 4-digit year off shortens only the year.
  const shortYear = normalizeFormats({ dateOrder: "year-first", fourDigitYear: false });
  assert.equal(formatDisplayDate("2026-03-05", "gregorian", shortYear), "26-03-05");
  // An unparsable string is never rewritten into a guess.
  assert.equal(formatDisplayDate("not-a-date", "gregorian", dayFirst), "not-a-date");
  // A separator outside the reference list is rejected rather than rendered.
  assert.equal(normalizeFormats({ separator: "<" }).separator, "-");
});

test("a date view takes only the day out of a timestamp", () => {
  // The canonical shortcut returned its argument untouched, so the default
  // formats printed a whole ISO timestamp while every other choice printed a
  // date. A date is the day component in both paths; the clock belongs to
  // formatDisplayDateTime.
  assert.equal(formatDisplayDate("2026-03-05T14:07:00", "gregorian", DEFAULT_FORMATS), "2026-03-05");
  assert.equal(
    formatDisplayDate("2026-03-05T14:07:00", "gregorian", normalizeFormats({ dateOrder: "day-first" })),
    "05-03-2026",
  );
  for (const mode of ["gregorian", "jalali"] as const) {
    for (const formats of [DEFAULT_FORMATS, normalizeFormats({ dateOrder: "day-first", monthName: true })]) {
      assert.equal(
        formatDisplayDate("2026-03-05T14:07:00", mode, formats),
        formatDisplayDate("2026-03-05", mode, formats),
      );
    }
  }
});

test("a chart tick drops the year but keeps the preferred day and month", () => {
  // The shipped form is what the profile already printed, so the preference costs
  // nothing when it is left alone.
  assert.equal(formatDisplayDayTick("2026-03-05T14:07:00", "gregorian", DEFAULT_FORMATS), "03-05");
  assert.equal(
    formatDisplayDayTick("2026-03-05", "gregorian", normalizeFormats({ dateOrder: "day-first", monthName: true, separator: "/" })),
    "05/Mar",
  );
  assert.equal(
    formatDisplayDayTick("2026-03-05", "gregorian", normalizeFormats({ dateOrder: "month-first", monthName: true, leadingZeroes: false })),
    "Mar-5",
  );
  // A Jalali project gets its own day and month, not the Gregorian MM-DD slice.
  const jalali = formatDisplayDayTick("2026-03-05", "jalali", DEFAULT_FORMATS);
  assert.notEqual(jalali, "03-05");
  assert.doesNotMatch(jalali, /\d{4}/);
});

test("the jalali calendar keeps its own year, month and digits", () => {
  const dayFirst = normalizeFormats({ dateOrder: "day-first", separator: "/" });
  assert.equal(formatDisplayDate("2026-03-05", "jalali", dayFirst), "۱۴/۱۲/۱۴۰۴");
  const monthName = normalizeFormats({ dateOrder: "day-first", monthName: true });
  assert.equal(formatDisplayDate("2026-03-05", "jalali", monthName), "۱۴-اسفند-۱۴۰۴");
  const shortYear = normalizeFormats({ dateOrder: "day-first", fourDigitYear: false, separator: "/" });
  assert.equal(formatDisplayDate("2026-03-05", "jalali", shortYear), "۱۴/۱۲/۰۴");
});

test("decimal places are a maximum so a stored value gains no precision", () => {
  // Help offers a decimal count; CUBI never prints zeros the stored value does
  // not carry, so "5" stays "5" and only an explicit rounding changes it.
  assert.equal(
    formatTimeQuantity(5, "day", { unit: "day", subUnit: false, decimals: 4, showLabel: false }, factors),
    "5",
  );
  assert.equal(
    formatTimeQuantity(2.5, "day", { unit: "day", subUnit: false, decimals: 0, showLabel: true }, factors),
    "3 d",
  );
});

test("time display follows the Dates tab only when a time exists", () => {
  const h24 = normalizeFormats({ dateOrder: "day-first", separator: "/", timeDisplay: "24h" });
  assert.equal(formatDisplayDateTime("2026-03-05T14:30:00", "gregorian", h24), "05/03/2026 14:30");
  const clock = normalizeFormats({ dateOrder: "day-first", separator: "/", timeDisplay: "am-pm", leadingZeroes: false });
  assert.equal(formatDisplayDateTime("2026-03-05T09:05:00", "gregorian", clock), "5/3/2026 9:05 AM");
  const none = normalizeFormats({ dateOrder: "day-first", separator: "/", timeDisplay: "none" });
  assert.equal(formatDisplayDateTime("2026-03-05T09:05:00", "gregorian", none), "05/03/2026");
  assert.equal(formatDisplayDateTime("2026-03-05", "gregorian", h24), "05/03/2026");
  // Options > Show minutes off leaves the hour alone in both clocks.
  const hoursOnly = normalizeFormats({ dateOrder: "day-first", separator: "/", timeDisplay: "24h", showMinutes: false });
  assert.equal(formatDisplayDateTime("2026-03-05T14:30:00", "gregorian", hoursOnly), "05/03/2026 14");
  const hoursClock = normalizeFormats({ dateOrder: "day-first", separator: "/", timeDisplay: "am-pm", showMinutes: false });
  assert.equal(formatDisplayDateTime("2026-03-05T00:30:00", "gregorian", hoursClock), "05/03/2026 12 AM");
});

test("units/time reads as a rate or a percentage on declared data only", () => {
  const asRate = normalizeFormats({ units: { unit: "day", decimals: 2, showLabel: false } });
  assert.equal(formatUnitsTime(8, "day", 8, asRate), "8h/d");
  // The Units Format supplies the decimals and the unit label.
  // The Units Format supplies the label; decimals stay a maximum, so a whole
  // rate gains no ".0" it never had in storage.
  const labelled = normalizeFormats({ units: { unit: "hour", decimals: 1, showLabel: true } });
  assert.equal(formatUnitsTime(4, "day", 8, labelled), "4 h/d");
  assert.equal(formatUnitsTime(4.25, "day", 8, labelled), "4.3 h/d");
  const asPercent = normalizeFormats({ unitsTime: "percent" });
  assert.equal(formatUnitsTime(8, "day", 8, asPercent), "100%");
  assert.equal(formatUnitsTime(4, "day", 10, asPercent), "40%");
  // No declared period, or no declared hours, means no percentage is claimed.
  assert.equal(formatUnitsTime(8, null, 8, asPercent), null);
  assert.equal(formatUnitsTime(8, "day", null, asPercent), null);
  assert.equal(formatUnitsTime(8, "day", 0, asPercent), null);
});

test("ADM-004c: the stored Admin Preferences abbreviations label time values", () => {
  // Help ch.14 printed p.173: "For each time period increment, specify the abbreviation you
  // want to use when displaying time unit values". A stored map overrides only the units it names.
  const custom = normalizeFormats({
    units: { unit: "day", decimals: 0, showLabel: true },
    durations: { unit: "day", decimals: 0, showLabel: true },
    timeAbbreviations: { day: "روز", hour: "ساعت", week: "wk", bogus: "x", year: "" },
  });
  assert.deepEqual(custom.timeAbbreviations, { day: "روز", hour: "ساعت", week: "wk" });
  assert.equal(formatDurationQuantity(5, "day", custom, factors), "5 روز");
  assert.equal(formatWorkQuantity(5, "day", custom, factors), "5 روز");
  assert.equal(formatUnitsTime(8, "day", 8, custom), "8 ساعت/روز");
  // Units the row does not name keep the built-in labels; empty duration cells keep defaults.
  assert.equal(formatDurationQuantity(5, "day", normalizeFormats({ durations: { showLabel: true } }), factors), "5 d");
  const defaulted = normalizeFormats({ timeAbbreviations: { day: "x".repeat(13) } });
  assert.deepEqual(defaulted.timeAbbreviations, {});
});

test("a stored rate triple prints only what its own components support", () => {
  assert.equal(formatStoredRate("8", "day", "8", DEFAULT_FORMATS), "8h/d");
  // Canonical duration-unit spellings carry the same period.
  assert.equal(formatStoredRate("8", "WORKING_DAY", "8", DEFAULT_FORMATS), "8h/d");
  assert.equal(formatStoredRate("8", "day", "8", normalizeFormats({ unitsTime: "percent" })), "100%");
  // An unknown or missing basis leaves the stored number alone.
  assert.equal(formatStoredRate("8", "fortnight", "8", DEFAULT_FORMATS), "8");
  assert.equal(formatStoredRate("8", null, "8", DEFAULT_FORMATS), "8");
  assert.equal(formatStoredRate(null, "day", "8", DEFAULT_FORMATS), null);
  assert.equal(formatStoredRate("8", "day", null, normalizeFormats({ unitsTime: "percent" })), "8");
});

test("the currency tab labels and rounds without converting", () => {
  const usd = normalizeFormats({
    currency: "USD",
    showCurrencySymbol: true,
    showCurrencyDecimals: true,
  });
  assert.equal(formatCostValue(1234567.891, usd), "$ 1,234,567.89");
  assert.equal(formatCostValue(-1200, usd), "-$ 1,200.00");
  const noDecimals = normalizeFormats({
    currency: "USD",
    showCurrencySymbol: true,
    showCurrencyDecimals: false,
  });
  assert.equal(formatCostValue(1200.6, noDecimals), "$ 1,201");
  const noSymbol = normalizeFormats({ currency: "EUR", showCurrencySymbol: false });
  assert.equal(formatCostValue("250.5", noSymbol), "250.50");
  const exotic = normalizeFormats({ currency: "BTN", showCurrencySymbol: true });
  assert.equal(formatCostValue(10, exotic), "BTN 10.00");
  // Help p.370 fixes the number format to a dot decimal and a comma separator,
  // so grouping is never a preference the user can turn off.
  assert.equal(normalizeFormats({}).currency, "");
  assert.equal(formatCostValue(1500, normalizeFormats({})), "1,500.00");
});

test("an invalid stored currency never prints a symbol", () => {
  assert.equal(normalizeFormats({ currency: "dollars" }).currency, "");
  assert.equal(normalizeFormats({ currency: "usd" }).currency, "USD");
  assert.equal(normalizeFormats({ durations: { decimals: 99 } }).durations.decimals, 4);
  assert.equal(normalizeFormats({ durations: { unit: "fortnight" } }).durations.unit, "day");
  assert.ok(VIEW_CURRENCIES.includes("USD"));
});

test("column families come from the canonical type and unit hints", () => {
  assert.equal(isDurationColumn("duration", null), true);
  assert.equal(isDurationColumn("double", "working-time"), true);
  assert.equal(isDurationColumn("text", null), false);
  assert.equal(isCostColumn("cost", null), true);
  assert.equal(isCostColumn("double", "currency"), true);
  assert.equal(isCostColumn("text", null), false);
  assert.equal(isWorkUnitColumn("unit", null), true);
  assert.equal(isWorkUnitColumn("double", "units"), true);
});
