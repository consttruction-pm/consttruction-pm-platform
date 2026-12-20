/**
 * Display formatters behind Edit > User Preferences (Help v26, "Setting User
 * Preferences", pages 108-112).
 *
 * Every function here is presentation-only. A value is restated in another
 * unit only when the project's own persisted calendar supplies the
 * time-period factors that make the restatement exact; when a factor is
 * missing the caller keeps the canonical value rather than assuming an
 * eight-hour day or a five-day week. Costs are labelled and rounded, never
 * converted, because CUBI stores no exchange-rate table.
 */
import { formatWorkspaceCalendarDate } from "./workspace-calendar-display.js";
import type { CalendarFactorSet } from "./workspace-calendars.js";
import {
  DEFAULT_FORMATS,
  TIME_UNITS,
  type DisplayFormats,
  type TimeUnit,
  type TimeUnitFormat,
} from "./workspace-presentation.js";
import type { WorkspaceCalendarMode } from "./workspace-model.js";

/** Unit abbreviations the reference grid prints next to a time value. */
export const TIME_UNIT_ABBREVIATIONS: Record<TimeUnit, string> = {
  hour: "h",
  day: "d",
  week: "w",
  month: "mo",
  year: "yr",
};

/** Smallest to largest; the sub-unit is the step directly below the target. */
const UNIT_LADDER: readonly TimeUnit[] = TIME_UNITS;

/** Canonical `activity_master.duration_unit` values projected by the read model. */
const STORED_UNIT_ALIASES: Readonly<Record<string, TimeUnit>> = {
  hour: "hour",
  "working-hour": "hour",
  day: "day",
  "working-day": "day",
  week: "week",
  "working-week": "week",
  month: "month",
  "working-month": "month",
  year: "year",
  "working-year": "year",
};

const GREGORIAN_MONTH_NAMES = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
] as const;

/** Solar Hijri month names, used when the Jalali calendar shows a month name. */
const JALALI_MONTH_NAMES = [
  "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
  "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
] as const;

/**
 * Hours each display unit spans, taken from the calendar snapshot's
 * `time_period_factors`. A null entry means the calendar never declared that
 * period, so any restatement across it would be a guess.
 */
export type TimeFactorSet = {
  hoursPer: Record<TimeUnit, number | null>;
};

function positiveNumber(value: unknown): number | null {
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

/**
 * Build the conversion basis from a persisted calendar snapshot. Returns null
 * when the calendar declares no factors at all, which the dialog reports
 * instead of offering a silent default.
 */
export function timeFactorsFromCalendar(factors: CalendarFactorSet | null | undefined): TimeFactorSet | null {
  if (!factors) return null;
  const hoursPer: Record<TimeUnit, number | null> = {
    hour: 1,
    day: positiveNumber(factors.hours_per_day),
    week: positiveNumber(factors.hours_per_week),
    month: positiveNumber(factors.hours_per_month),
    year: positiveNumber(factors.hours_per_year),
  };
  const declared = UNIT_LADDER.some((unit) => hoursPer[unit] !== null && unit !== "hour");
  return declared ? { hoursPer } : null;
}

/** The unit a stored time cell is expressed in, or null when it is undeclared. */
export function storedTimeUnit(value: unknown): TimeUnit | null {
  if (typeof value !== "string") return null;
  // activity_master stores "working-day"; the sync payload carries "WORKING_DAY".
  const key = value.trim().toLowerCase().replace(/_/g, "-");
  return STORED_UNIT_ALIASES[key] ?? null;
}

/** True when the calendar can restate `from` into `to` exactly. */
export function canRestateTime(factors: TimeFactorSet | null, from: TimeUnit, to: TimeUnit): boolean {
  if (from === to) return true;
  if (!factors) return false;
  return factors.hoursPer[from] !== null && factors.hoursPer[to] !== null;
}

/** Restate a time quantity, or null when the factors do not support it. */
export function restateTime(
  value: number,
  from: TimeUnit,
  to: TimeUnit,
  factors: TimeFactorSet | null,
): number | null {
  if (!Number.isFinite(value)) return null;
  if (from === to) return value;
  if (!canRestateTime(factors, from, to) || !factors) return null;
  const fromHours = factors.hoursPer[from];
  const toHours = factors.hoursPer[to];
  if (fromHours === null || toHours === null || toHours === 0) return null;
  return (value * fromHours) / toHours;
}

/** Trim trailing zeros so the default two-decimal preference still prints "5". */
function trimZeros(text: string): string {
  return text.includes(".") ? text.replace(/\.?0+$/, "") : text;
}

function unitLabel(unit: TimeUnit, abbreviations?: Partial<Record<TimeUnit, string>>): string {
  const custom = abbreviations?.[unit]?.trim();
  return custom && custom.length > 0 ? custom : (TIME_UNIT_ABBREVIATIONS[unit] ?? "");
}

/** One step down the ladder, or null for hours. */
function subUnitOf(unit: TimeUnit): TimeUnit | null {
  const index = UNIT_LADDER.indexOf(unit);
  return index > 0 ? UNIT_LADDER[index - 1] ?? null : null;
}

/**
 * Format a time quantity with the preference block the caller selects.
 *
 * `storedUnit` is the unit the value actually carries. When the calendar cannot
 * support the requested display unit the value is printed in its stored unit,
 * so the grid never shows a number the project's own data cannot prove.
 */
export function formatTimeQuantity(
  value: number,
  storedUnit: TimeUnit | null,
  format: TimeUnitFormat,
  factors: TimeFactorSet | null,
  abbreviations?: Partial<Record<TimeUnit, string>>,
): string | null {
  if (!Number.isFinite(value)) return null;
  // An undeclared stored unit cannot be labelled or restated without asserting
  // something the data does not say, so the caller keeps the raw value.
  if (!storedUnit) return null;
  const target = canRestateTime(factors, storedUnit, format.unit) ? format.unit : storedUnit;
  const numeric = restateTime(value, storedUnit, target, factors);
  if (numeric === null) return null;
  let text = trimZeros(numeric.toFixed(format.decimals));
  let usedSubUnit = false;
  if (format.subUnit) {
    const lower = subUnitOf(target);
    const whole = Math.trunc(numeric);
    const remainder = Math.abs(numeric - whole);
    const targetHours = factors?.hoursPer[target] ?? null;
    const lowerHours = lower ? factors?.hoursPer[lower] ?? null : null;
    if (lower && targetHours && lowerHours && remainder > 0) {
      const sub = trimZeros(((remainder * targetHours) / lowerHours).toFixed(format.decimals));
      if (sub !== "0" && sub !== "") {
        // A value smaller than one display unit reads in the sub-unit alone;
        // "0w 4d" would only add a unit the duration does not contain.
        text = whole === 0
          ? `${sub}${unitLabel(lower, abbreviations)}`
          : `${whole}${unitLabel(target, abbreviations)} ${sub}${unitLabel(lower, abbreviations)}`;
        usedSubUnit = true;
      }
    }
  }
  if (format.showLabel && !usedSubUnit) text = `${text} ${unitLabel(target, abbreviations)}`;
  return text;
}

/** Durations Format from the Time Units tab. */
export function formatDurationQuantity(
  value: number,
  storedUnit: TimeUnit | null,
  formats: DisplayFormats,
  factors: TimeFactorSet | null,
): string | null {
  return formatTimeQuantity(value, storedUnit, formats.durations, factors, formats.timeAbbreviations);
}

/** Units Format from the Time Units tab (work, availability, unit columns). */
export function formatWorkQuantity(
  value: number,
  storedUnit: TimeUnit | null,
  formats: DisplayFormats,
  factors: TimeFactorSet | null,
): string | null {
  return formatTimeQuantity(value, storedUnit, formats.units, factors, formats.timeAbbreviations);
}

/**
 * Time Units tab > Units/Time Format.
 *
 * A rate is stored as time units per period, so "units/duration" prints the
 * stored increment over its own period ("8h/d") and "percentage" prints the
 * same value against the hours that one record declares for that period
 * ("100%"). The percentage form is offered only when both the period and its
 * hours are stated: turning a rate into a percentage without a full-time base
 * would report capacity the database never registered. Decimals follow the
 * Units Format, which is the block the reference applies to rates.
 */
export function formatUnitsTime(
  value: number,
  period: TimeUnit | null,
  hoursPerPeriod: number | null,
  formats: DisplayFormats,
): string | null {
  if (!Number.isFinite(value)) return null;
  if (formats.unitsTime === "percent") {
    if (period === null || hoursPerPeriod === null || hoursPerPeriod <= 0) return null;
    return `${trimZeros(((value / hoursPerPeriod) * 100).toFixed(formats.units.decimals))}%`;
  }
  if (period === null) return null;
  const amount = trimZeros(value.toFixed(formats.units.decimals));
  return formats.units.showLabel
    ? `${amount} ${unitLabel("hour", formats.timeAbbreviations)}/${unitLabel(period, formats.timeAbbreviations)}`
    : `${amount}${unitLabel("hour", formats.timeAbbreviations)}/${unitLabel(period, formats.timeAbbreviations)}`;
}

/**
 * One stored rate triple (value, time basis, hours per basis) in the preferred
 * form.
 *
 * The numbers stay as recorded; the preference only selects the form. An
 * incomplete triple prints the stored number, because a percentage without a
 * full-time base or a unit without a declared period would report a rate the
 * database never registered.
 */
export function formatStoredRate(
  value: string | null,
  basis: string | null,
  hoursPerPeriod: string | null,
  formats: DisplayFormats,
): string | null {
  if (value === null) return null;
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return null;
  const hours = hoursPerPeriod === null ? null : Number(hoursPerPeriod);
  return (
    formatUnitsTime(
      numeric,
      storedTimeUnit(basis),
      hours === null || !Number.isFinite(hours) ? null : hours,
      formats,
    ) ?? value
  );
}

/**
 * Numbers for unit-typed columns.
 *
 * The field registry marks a column as counting units without stating which
 * time dimension a unit carries, so the Units Format supplies its decimal count
 * and nothing else; an abbreviation appears only when the data itself declares
 * the unit.
 */
export function formatUnitCount(
  value: number,
  format: TimeUnitFormat,
  storedUnit: TimeUnit | null,
  abbreviations?: Partial<Record<TimeUnit, string>>,
): string | null {
  if (!Number.isFinite(value)) return null;
  const text = trimZeros(value.toFixed(format.decimals));
  if (!storedUnit) return text;
  return format.showLabel ? `${text} ${unitLabel(storedUnit, abbreviations)}` : text;
}

type DateParts = {
  year: number;
  month: number;
  day: number;
  /** Locale-rendered digits, so a Jalali date keeps Persian numerals. */
  yearText: string;
  monthText: string;
  dayText: string;
};

const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
const ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";

function toAsciiDigits(text: string): string {
  return text.replace(/[۰-۹٠-٩]/g, (character) => {
    const persian = PERSIAN_DIGITS.indexOf(character);
    if (persian >= 0) return String(persian);
    const arabic = ARABIC_DIGITS.indexOf(character);
    return arabic >= 0 ? String(arabic) : character;
  });
}

function partsFromIso(value: string): DateParts | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const utc = new Date(Date.UTC(year, month - 1, day));
  if (
    Number.isNaN(utc.getTime())
    || utc.getUTCFullYear() !== year
    || utc.getUTCMonth() !== month - 1
    || utc.getUTCDate() !== day
  ) {
    return null;
  }
  return { year, month, day, yearText: match[1], monthText: match[2], dayText: match[3] };
}

const JALALI_PARTS = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
  timeZone: "UTC",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Calendar components of a canonical ISO date in the active display calendar. */
function displayDateParts(value: string, mode: WorkspaceCalendarMode): DateParts | null {
  const iso = partsFromIso(value);
  if (!iso) return null;
  if (mode !== "jalali") return iso;
  const utc = new Date(Date.UTC(iso.year, iso.month - 1, iso.day));
  const parts = JALALI_PARTS.formatToParts(utc);
  const text = (type: Intl.DateTimeFormatPartTypes): string => parts.find((part) => part.type === type)?.value ?? "";
  const year = Number(toAsciiDigits(text("year")));
  const month = Number(toAsciiDigits(text("month")));
  const day = Number(toAsciiDigits(text("day")));
  // If the runtime cannot produce Jalali components the caller keeps the
  // existing formatter's output rather than inventing one.
  if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) return null;
  return { year, month, day, yearText: text("year"), monthText: text("month"), dayText: text("day") };
}

function stripPad(text: string): string {
  return text.replace(/^[0۰]+(?=.)/, "");
}

/**
 * Dates tab > Date Format plus the Options that shape it. The order changes how
 * a date reads; it never moves the stored day. Month names are an independent
 * option (Options > Month name) and follow the active calendar: Gregorian
 * labels in the Latin form the grid already uses, Jalali labels in Persian.
 */
export function formatDisplayDate(
  value: string,
  mode: WorkspaceCalendarMode,
  formats: DisplayFormats = DEFAULT_FORMATS,
): string {
  // A date view takes the day component only; showing a clock is formatDisplayDateTime's
  // job. The canonical branch below handed the whole argument back untouched, so a
  // datetime read as "2026-03-05T14:07:00" under the default formats and as "2026-03-05"
  // under every other choice — the preview disagreed with itself.
  const date = value.slice(0, 10);
  if (formats.dateOrder === "year-first" && formats.fourDigitYear && formats.separator === "-"
    && !formats.monthName && formats.leadingZeroes) {
    // The canonical layout is what the runtime already printed.
    return formatWorkspaceCalendarDate(date, mode);
  }
  const parts = displayDateParts(date, mode);
  if (!parts) return formatWorkspaceCalendarDate(value, mode);
  const year = formats.fourDigitYear ? parts.yearText : parts.yearText.slice(-2);
  const month = formats.monthName
    ? (mode === "jalali" ? JALALI_MONTH_NAMES[parts.month - 1] : GREGORIAN_MONTH_NAMES[parts.month - 1]) ?? parts.monthText
    : formats.leadingZeroes ? parts.monthText : stripPad(parts.monthText);
  const day = formats.leadingZeroes ? parts.dayText : stripPad(parts.dayText);
  const separator = formats.separator || "-";
  const tokens = formats.dateOrder === "year-first"
    ? [year, month, day]
    : formats.dateOrder === "day-first"
      ? [day, month, year]
      : [month, day, year];
  return tokens.join(separator);
}

/**
 * The Dates tab without the year. A chart tick has room for the day and month
 * only, so it keeps the same order, separator and month-name rules as
 * formatDisplayDate and drops the year. Under the shipped defaults this is the
 * MM-DD text the tick already printed.
 */
export function formatDisplayDayTick(
  value: string,
  mode: WorkspaceCalendarMode,
  formats: DisplayFormats = DEFAULT_FORMATS,
): string {
  const parts = displayDateParts(value.slice(0, 10), mode);
  if (!parts) return value.slice(5, 10);
  const month = formats.monthName
    ? (mode === "jalali" ? JALALI_MONTH_NAMES[parts.month - 1] : GREGORIAN_MONTH_NAMES[parts.month - 1]) ?? parts.monthText
    : formats.leadingZeroes ? parts.monthText : stripPad(parts.monthText);
  const day = formats.leadingZeroes ? parts.dayText : stripPad(parts.dayText);
  const separator = formats.separator || "-";
  const tokens = formats.dateOrder === "year-first"
    ? [month, day]
    : formats.dateOrder === "day-first"
      ? [day, month]
      : [month, day];
  return tokens.join(separator);
}

/**
 * Dates tab > Time. Only a value that actually carries a time of day gains a
 * time string; a schedule date stays a date. "Show minutes" off prints the
 * hour alone, and the 12-hour form keeps the AM/PM suffix the reference uses.
 */
export function formatDisplayDateTime(
  value: string,
  mode: WorkspaceCalendarMode,
  formats: DisplayFormats,
): string {
  const date = formatDisplayDate(value.slice(0, 10), mode, formats);
  if (formats.timeDisplay === "none") return date;
  const match = /[T ](\d{2}):(\d{2})/.exec(value);
  if (!match) return date;
  const hour = Number(match[1]);
  const minute = match[2];
  if (formats.timeDisplay === "24h") {
    const hourText = formats.leadingZeroes ? String(hour).padStart(2, "0") : String(hour);
    return formats.showMinutes ? `${date} ${hourText}:${minute}` : `${date} ${hourText}`;
  }
  const suffix = hour >= 12 ? "PM" : "AM";
  const clock = hour % 12 === 0 ? 12 : hour % 12;
  const clockText = formats.leadingZeroes ? String(clock).padStart(2, "0") : String(clock);
  return formats.showMinutes ? `${date} ${clockText}:${minute} ${suffix}` : `${date} ${clockText} ${suffix}`;
}

/**
 * Currency symbols for the view currencies the administration page offers.
 * An unknown ISO code prints the code itself, exactly as the reference does
 * when no symbol is defined, so a cost is never labelled with someone else's
 * sign.
 */
export const CURRENCY_SYMBOLS: Readonly<Record<string, string>> = {
  USD: "$",
  CAD: "C$",
  AUD: "A$",
  SGD: "S$",
  HKD: "HK$",
  EUR: "€",
  GBP: "£",
  CHF: "CHF",
  SEK: "kr",
  NOK: "kr",
  DKK: "kr",
  PLN: "zł",
  CZK: "Kč",
  HUF: "Ft",
  RUB: "₽",
  UAH: "₴",
  TRY: "₺",
  JPY: "¥",
  CNY: "¥",
  KRW: "₩",
  INR: "₹",
  PKR: "₨",
  BDT: "৳",
  IDR: "Rp",
  MYR: "RM",
  PHP: "₱",
  THB: "฿",
  VND: "₫",
  IRR: "﷼",
  SAR: "﷼",
  AED: "د.إ",
  QAR: "﷼",
  KWD: "د.ك",
  BHD: ".د.ب",
  OMR: "ر.ع.",
  JOD: "د.ا",
  IQD: "د.ع",
  ILS: "₪",
  EGP: "E£",
  NGN: "₦",
  KES: "KSh",
  GHS: "₵",
  ZAR: "R",
  BRL: "R$",
  MXN: "MX$",
  ARS: "$",
  UYU: "$U",
};

/** Currencies the Currency tab lists, ordered so the common ones read first. */
export const VIEW_CURRENCIES: readonly string[] = [
  "USD", "EUR", "GBP", "AED", "SAR", "QAR", "KWD", "BHD", "OMR", "JOD", "IQD", "IRR", "TRY", "ILS", "EGP", "NGN", "ZAR", "CHF", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RUB", "UAH", "JPY", "CNY", "KRW", "INR", "PKR", "BDT", "IDR", "MYR", "PHP", "THB", "VND", "CAD", "AUD", "SGD", "HKD", "BRL", "MXN", "ARS", "KES", "GHS",
];

/**
 * Currency tab > Specify a format for currency. The number stays in the
 * currency the ledger stored; the preference only decides whether the symbol
 * and the decimal digits appear. Grouping is not a preference: Help (p.370)
 * fixes the application's number format to a dot decimal and a comma thousands
 * separator, so it is always applied.
 */
export function formatCostValue(value: number | string, formats: DisplayFormats): string | null {
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric)) return null;
  const decimals = formats.showCurrencyDecimals ? 2 : 0;
  const fixed = numeric.toFixed(decimals);
  const negative = fixed.startsWith("-");
  const unsigned = negative ? fixed.slice(1) : fixed;
  const [integer, fraction] = unsigned.split(".");
  const grouped = (integer ?? "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const number = fraction ? `${grouped}.${fraction}` : grouped;
  const symbol = formats.showCurrencySymbol && formats.currency
    ? CURRENCY_SYMBOLS[formats.currency] ?? formats.currency
    : "";
  return `${negative ? "-" : ""}${symbol}${symbol ? " " : ""}${number}`;
}

/** Whether a column carries time quantities that the Time Units tab governs. */
export function isDurationColumn(dataType: string, unit: string | null | undefined): boolean {
  return dataType === "duration" || unit === "working-time";
}

/** Whether a column carries a monetary amount the Currency tab governs. */
export function isCostColumn(dataType: string, unit: string | null | undefined): boolean {
  return dataType === "cost" || unit === "currency";
}

/** Whether a column carries work units rather than a duration. */
export function isWorkUnitColumn(dataType: string, unit: string | null | undefined): boolean {
  return dataType === "unit" || unit === "units";
}
