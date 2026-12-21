/**
 * Activity Usage Spreadsheet field selection and Spreadsheet Options.
 *
 * Help v26 Ch.7 gives the spreadsheet's right pane two controls:
 *
 *  - "Select Activity Usage Spreadsheet fields" (printed p.39-40, corpus
 *    :19781-19816): "Right-click in the spreadsheet, then choose Spreadsheet
 *    Fields", move a field from the Available Options section to the Selected
 *    Options section, add all, remove one, remove all, move a selected field
 *    left or right, then OK, Apply, or Default. The chapter states the guard
 *    directly: "You must select at least one field to display in the
 *    spreadsheet." (:19794)
 *  - "Spreadsheet Options dialog box" (printed p.167, corpus :36592-36605):
 *    the dialog used "in the Activity Usage Spreadsheet and Resource Usage
 *    Spreadsheet to display the timescale based on an average value you
 *    specify", with Calculate Average, Divide Interval Totals By, Base on
 *    Hours Per Timeperiod (1h per hour interval, 8h per day, 40h per week) and
 *    Unit of Measure.
 *
 * Two Help statements bound what is offered here. The spreadsheet is
 * read-only ("You cannot change the data in the Activity Usage Spreadsheet",
 * :19716, printed p.38), so no control in these dialogs writes project data;
 * both persist a per-tenant, per-project presentation preference only. And the
 * tip at :19699-19705 (printed p.38) gates the Financial Period Value fields on
 * a financial-period column range defined on the User Preferences, Application
 * tab, which CUBI has no wired setting for; those fields are therefore listed in
 * Available Options as unavailable with Help's own reason instead of being
 * offered as columns that would print period actuals CUBI does not store per
 * activity.
 *
 * Help names the two sections ("the Financial Period Value section for both
 * Cumulative and Time Interval", :19701-19702) and two field labels
 * ("Budgeted or Planned Units and Remaining (Early) Units", :19922-19923,
 * printed p.42); :19677 (printed p.37) lists the value families the spreadsheet
 * reviews. It never enumerates the Available Options list or the default
 * selection, so the stored fields below are CUBI's own reading of the
 * assignment-period facts it keeps, labelled with Help's wording, and the
 * default pair is a conservative CUBI choice recorded in the matrix rather than
 * a Help quotation.
 */
import type { ContextMenuItem } from "./workspace-context-menu.js";
import { industrySayArgs } from "./workspace-terminology.js";

export type ActivityUsageFieldId =
  | "budgeted_units"
  | "budgeted_cost"
  | "remaining_units"
  | "remaining_cost"
  | "period_planned_value"
  | "period_actual_cost"
  | "cumulative_actual_cost";

export type ActivityUsageFieldSection = "time-interval" | "financial-period";

export type ActivityUsageFieldDefinition = {
  id: ActivityUsageFieldId;
  section: ActivityUsageFieldSection;
  /** What the field's numbers are: worked units or money. */
  kind: "units" | "cost";
  label: { en: string; fa: string };
  /** Whether CUBI stores the fact per activity per period today. */
  stored: boolean;
};

/** The fields whose values CUBI can read from stored assignment periods. */
export const ACTIVITY_USAGE_FIELD_CATALOGUE: readonly ActivityUsageFieldDefinition[] = Object.freeze([
  {
    id: "budgeted_units",
    section: "time-interval",
    kind: "units",
    label: { en: "Budgeted or Planned Units", fa: "واحدهای بودجه‌ای یا برنامه‌ریزی‌شده" },
    stored: true,
  },
  {
    id: "budgeted_cost",
    section: "time-interval",
    kind: "cost",
    label: { en: "Budgeted or Planned Cost", fa: "هزینهٔ بودجه‌ای یا برنامه‌ریزی‌شده" },
    stored: true,
  },
  {
    id: "remaining_units",
    section: "time-interval",
    kind: "units",
    label: { en: "Remaining (Early) Units", fa: "واحدهای باقی‌مانده (زودرس)" },
    stored: true,
  },
  {
    id: "remaining_cost",
    section: "time-interval",
    kind: "cost",
    label: { en: "Remaining (Early) Cost", fa: "هزینهٔ باقی‌مانده (زودرس)" },
    stored: true,
  },
  {
    id: "period_planned_value",
    section: "financial-period",
    kind: "cost",
    label: { en: "Period Planned Value", fa: "مقدار برنامه‌ریزی‌شدهٔ دوره" },
    stored: false,
  },
  {
    id: "period_actual_cost",
    section: "financial-period",
    kind: "cost",
    label: { en: "Period Actual Cost", fa: "هزینهٔ واقعی دوره" },
    stored: false,
  },
  {
    id: "cumulative_actual_cost",
    section: "financial-period",
    kind: "cost",
    label: { en: "Cumulative Actual Cost", fa: "هزینهٔ واقعی انباشته" },
    stored: false,
  },
]);

export const ACTIVITY_USAGE_STORED_FIELD_IDS: readonly ActivityUsageFieldId[] = Object.freeze(
  ACTIVITY_USAGE_FIELD_CATALOGUE.filter((field) => field.stored).map((field) => field.id),
);

/**
 * What the spreadsheet shows before the user chooses anything. Help documents a
 * "Default" button that restores "the default fields" (:19815-19816) but never
 * lists them, so this pair is CUBI's choice: the two stored budget families the
 * chapter names first (:19677, :19922-19923). It equals the read-only projection
 * the ACT-015 profile unit already shipped, so opening the chooser for the first
 * time changes nothing on screen.
 */
export const ACTIVITY_USAGE_DEFAULT_FIELDS: readonly ActivityUsageFieldId[] = Object.freeze([
  "budgeted_units",
  "budgeted_cost",
]);

/**
 * "Choose one of the predefined spreadsheet fields, or, to customize the
 * fields you want to display, choose Customize" (:20131-20134, and the same
 * Customize path the Activity Usage tip uses at :19700-19701).
 */
export type ActivityUsageFieldPreset = {
  id: string;
  label: { en: string; fa: string };
  fields: readonly ActivityUsageFieldId[];
};

export const ACTIVITY_USAGE_FIELD_PRESETS: readonly ActivityUsageFieldPreset[] = Object.freeze([
  {
    id: "budgeted-units",
    label: { en: "Budgeted or Planned Units", fa: "واحدهای بودجه‌ای یا برنامه‌ریزی‌شده" },
    fields: Object.freeze(["budgeted_units"] as const),
  },
  {
    id: "budgeted-cost",
    label: { en: "Budgeted or Planned Cost", fa: "هزینهٔ بودجه‌ای یا برنامه‌ریزی‌شده" },
    fields: Object.freeze(["budgeted_cost"] as const),
  },
  {
    id: "budgeted-and-remaining",
    label: { en: "Budgeted and Remaining (Early) Units", fa: "واحدهای بودجه‌ای و باقی‌مانده (زودرس)" },
    fields: Object.freeze(["budgeted_units", "remaining_units"] as const),
  },
  {
    id: "all-stored",
    label: { en: "All Stored Usage Fields", fa: "همهٔ فیلدهای ذخیره‌شدهٔ مصرف" },
    fields: ACTIVITY_USAGE_STORED_FIELD_IDS,
  },
]);

/** Help's own reason a Financial Period Value section is not offered (:19703-19705). */
export const ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON = {
  en: "Not available: the range of financial periods to display as columns must be defined on the User Preferences, Application tab, which this build does not store.",
  fa: "در دسترس نیست: دامنهٔ دوره‌های مالی که به‌صورت ستون نمایش داده می‌شوند باید در User Preferences، سربرهٔ Application تعریف شده باشد، که این نسخه آن تنظیم را ذخیره نمی‌کند.",
} as const;

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function esc(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function activityUsageFieldDefinition(id: string): ActivityUsageFieldDefinition | null {
  return ACTIVITY_USAGE_FIELD_CATALOGUE.find((field) => field.id === id) ?? null;
}

export function activityUsageFieldLabel(id: ActivityUsageFieldId, locale: string): string {
  const field = activityUsageFieldDefinition(id);
  return field ? text(locale, ...industrySayArgs(field.label.en, field.label.fa)) : id;
}

export function activityUsageSectionLabel(section: ActivityUsageFieldSection, locale: string): string {
  return section === "financial-period"
    ? text(locale, "Financial Period Value", "مقدار دورهٔ مالی")
    : text(locale, "Time Interval", "بازهٔ زمانی");
}

/** Known, stored, de-duplicated, in the given order; never empty. */
export function normalizeActivityUsageFields(input: unknown): ActivityUsageFieldId[] {
  if (!Array.isArray(input)) return [...ACTIVITY_USAGE_DEFAULT_FIELDS];
  const seen = new Set<ActivityUsageFieldId>();
  const fields: ActivityUsageFieldId[] = [];
  for (const entry of input) {
    if (typeof entry !== "string") continue;
    const definition = activityUsageFieldDefinition(entry);
    if (!definition || !definition.stored) continue;
    if (seen.has(definition.id)) continue;
    seen.add(definition.id);
    fields.push(definition.id);
  }
  return fields.length ? fields : [...ACTIVITY_USAGE_DEFAULT_FIELDS];
}

/** The metric shortcut the profile keeps, expressed as one spreadsheet field. */
export function activityUsageMetricField(metric: "units" | "cost"): ActivityUsageFieldId {
  return metric === "cost" ? "budgeted_cost" : "budgeted_units";
}

export const ACTIVITY_USAGE_FIELDS_STORAGE_PREFIX = "cubi:workspace:activity-usage-fields:v1";
export const ACTIVITY_USAGE_SPREADSHEET_OPTIONS_STORAGE_PREFIX =
  "cubi:workspace:activity-usage-spreadsheet-options:v1";

/** Mirrors the Activity Usage preference keying: one choice per tenant and plan. */
export function activityUsageScopedKey(
  prefix: string,
  context: { tenant_id?: string | null; project_id: string },
): string {
  return [prefix, encodeURIComponent(context.tenant_id ?? ""), encodeURIComponent(context.project_id)].join(":");
}

export function readActivityUsageFields(
  storage: Pick<Storage, "getItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
): ActivityUsageFieldId[] {
  if (!storage) return [...ACTIVITY_USAGE_DEFAULT_FIELDS];
  try {
    const raw = storage.getItem(activityUsageScopedKey(ACTIVITY_USAGE_FIELDS_STORAGE_PREFIX, context));
    if (!raw) return [...ACTIVITY_USAGE_DEFAULT_FIELDS];
    return normalizeActivityUsageFields(JSON.parse(raw) as unknown);
  } catch {
    return [...ACTIVITY_USAGE_DEFAULT_FIELDS];
  }
}

export function storeActivityUsageFields(
  storage: Pick<Storage, "setItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
  fields: readonly ActivityUsageFieldId[],
): ActivityUsageFieldId[] {
  const normalized = normalizeActivityUsageFields(fields);
  if (!storage) return normalized;
  try {
    storage.setItem(activityUsageScopedKey(ACTIVITY_USAGE_FIELDS_STORAGE_PREFIX, context), JSON.stringify(normalized));
  } catch {
    // A blocked storage quota must not break the view.
  }
  return normalized;
}

/* ------------------------------------------------------------------ *
 * Spreadsheet Options (Help :36592-36605)
 * ------------------------------------------------------------------ */

export type ActivityUsageUnitOfMeasure = "hours" | "days" | "weeks";

export type ActivityUsageSpreadsheetOptions = {
  calculateAverage: boolean;
  /** Positive decimal text, or null when unset; Help's Divide Interval Totals By. */
  divideIntervalTotalsBy: string | null;
  baseOnHoursPerTimeperiod: boolean;
  unitOfMeasure: ActivityUsageUnitOfMeasure;
};

export const ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS: ActivityUsageSpreadsheetOptions = Object.freeze({
  calculateAverage: false,
  divideIntervalTotalsBy: null,
  baseOnHoursPerTimeperiod: false,
  unitOfMeasure: "days",
});

/** Help's division pattern: 8h for a Day interval, 40h for a Week interval (:36602-36604). */
export const ACTIVITY_USAGE_HOURS_PER_WORKDAY = 8;
const MAX_INFERRED_INTERVAL_DAYS = 400;

export function normalizeActivityUsageSpreadsheetOptions(input: unknown): ActivityUsageSpreadsheetOptions {
  if (!isRecord(input)) return { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS };
  const rawDivisor = input.divideIntervalTotalsBy;
  return {
    calculateAverage: input.calculateAverage === true,
    divideIntervalTotalsBy: positiveDecimalText(rawDivisor),
    baseOnHoursPerTimeperiod: input.baseOnHoursPerTimeperiod === true,
    unitOfMeasure:
      input.unitOfMeasure === "hours" || input.unitOfMeasure === "weeks" ? input.unitOfMeasure : "days",
  };
}

/** Accepts "8", "7.5", " 40 "; rejects blank, zero, negative and non-numeric text. */
export function positiveDecimalText(value: unknown): string | null {
  if (typeof value === "number") {
    return Number.isFinite(value) && value > 0 ? String(value) : null;
  }
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return null;
  return Number.parseFloat(trimmed) > 0 ? trimmed : null;
}

function parseDecimal(value: string): number {
  return Number.parseFloat(value);
}

function daysBetween(start: string, end: string): number | null {
  const a = Date.parse(`${start}T00:00:00Z`);
  const b = Date.parse(`${end}T00:00:00Z`);
  if (!Number.isFinite(a) || !Number.isFinite(b) || b <= a) return null;
  return Math.round((b - a) / 86_400_000);
}

/** Monday-to-Friday days in `[start, start + days)`, matching Help's 40h week. */
export function workingDaysInInterval(start: string, days: number, cap = MAX_INFERRED_INTERVAL_DAYS): number {
  const first = Date.parse(`${start}T00:00:00Z`);
  if (!Number.isFinite(first) || days <= 0) return 0;
  const span = Math.min(days, cap);
  let workingDays = 0;
  for (let offset = 0; offset < span; offset += 1) {
    const weekday = new Date(first + offset * 86_400_000).getUTCDay();
    if (weekday >= 1 && weekday <= 5) workingDays += 1;
  }
  return workingDays;
}

/**
 * Hours carried by one timescale interval, the way Help's Base on Hours Per
 * Timeperiod reads them off the date interval (:36599-36604). The interval
 * length comes from the stored period starts; with a single period the chosen
 * Unit of Measure stands in. An interval with no working day still divides by
 * one workday rather than by zero.
 */
export function hoursPerTimeperiod(
  periodStarts: readonly string[],
  unitOfMeasure: ActivityUsageUnitOfMeasure = "days",
  hoursPerDay = ACTIVITY_USAGE_HOURS_PER_WORKDAY,
): number | null {
  const sorted = [...new Set(periodStarts.filter((value) => typeof value === "string" && value.length === 10))].sort(
    (a, b) => a.localeCompare(b),
  );
  if (!sorted.length) return null;
  const intervalDays =
    sorted.length > 1 ? daysBetween(sorted[0], sorted[1]) ?? unitIntervalDays(unitOfMeasure) : unitIntervalDays(unitOfMeasure);
  const workingDays = workingDaysInInterval(sorted[0], intervalDays);
  return Math.max(1, workingDays) * hoursPerDay;
}

function unitIntervalDays(unitOfMeasure: ActivityUsageUnitOfMeasure): number {
  if (unitOfMeasure === "hours") return 1;
  if (unitOfMeasure === "weeks") return 7;
  return 1;
}

export type ActivityUsageAverageDivisor = {
  /** The increment interval totals are divided by, or null when nothing divides. */
  divisor: number | null;
  basis: "manual" | "hours" | null;
  /** Why averaging is not in effect even though the option is marked. */
  reason: { en: string; fa: string } | null;
};

/** Resolves the dialog's three average controls into the one increment applied. */
export function activityUsageAverageDivisor(
  options: ActivityUsageSpreadsheetOptions,
  periodStarts: readonly string[],
): ActivityUsageAverageDivisor {
  if (!options.calculateAverage) return { divisor: null, basis: null, reason: null };
  if (options.baseOnHoursPerTimeperiod) {
    const auto = hoursPerTimeperiod(periodStarts, options.unitOfMeasure);
    if (auto !== null) return { divisor: auto, basis: "hours", reason: null };
    const manual = options.divideIntervalTotalsBy === null ? null : parseDecimal(options.divideIntervalTotalsBy);
    if (manual !== null && manual > 0) {
      return {
        divisor: manual,
        basis: "manual",
        reason: {
          en: "No stored period interval could be read, so the typed increment is used instead of the automatic hours per timeperiod.",
          fa: "بازهٔ دورهٔ ذخیره‌شده‌ای خوانده نشد، بنابراین عدد وارد‌شده به‌جای ساعت‌های خودکار هر دوره اعمال می‌شود.",
        },
      };
    }
    return {
      divisor: null,
      basis: null,
      reason: {
        en: "No stored period interval could be read and no increment is typed, so interval totals are shown undivided.",
        fa: "بازهٔ دورهٔ ذخیره‌شده‌ای خوانده نشد و عددی نیز وارد نشده است، بنابراین جمع‌های دوره تقسیم نمی‌شوند.",
      },
    };
  }
  const manual = options.divideIntervalTotalsBy === null ? null : parseDecimal(options.divideIntervalTotalsBy);
  if (manual !== null && manual > 0) return { divisor: manual, basis: "manual", reason: null };
  return {
    divisor: null,
    basis: null,
    reason: {
      en: "Calculate Average is marked but Divide Interval Totals By holds no positive number, so interval totals are shown undivided.",
      fa: "گزینهٔ محاسبهٔ میانگین علامت خورده است ولی Divide Interval Totals By عدد مثبتی ندارد، بنابراین جمع‌های دوره تقسیم نمی‌شوند.",
    },
  };
}

export function readActivityUsageSpreadsheetOptions(
  storage: Pick<Storage, "getItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
): ActivityUsageSpreadsheetOptions {
  if (!storage) return { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS };
  try {
    const raw = storage.getItem(
      activityUsageScopedKey(ACTIVITY_USAGE_SPREADSHEET_OPTIONS_STORAGE_PREFIX, context),
    );
    if (!raw) return { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS };
    return normalizeActivityUsageSpreadsheetOptions(JSON.parse(raw) as unknown);
  } catch {
    return { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS };
  }
}

export function storeActivityUsageSpreadsheetOptions(
  storage: Pick<Storage, "setItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
  options: ActivityUsageSpreadsheetOptions,
): ActivityUsageSpreadsheetOptions {
  const normalized = normalizeActivityUsageSpreadsheetOptions(options);
  if (!storage) return normalized;
  try {
    storage.setItem(
      activityUsageScopedKey(ACTIVITY_USAGE_SPREADSHEET_OPTIONS_STORAGE_PREFIX, context),
      JSON.stringify(normalized),
    );
  } catch {
    // A blocked storage quota must not break the view.
  }
  return normalized;
}

/* ------------------------------------------------------------------ *
 * Spreadsheet Fields dialog (Help :19781-19816)
 * ------------------------------------------------------------------ */

export type ActivityUsageFieldsDraft = {
  selected: readonly ActivityUsageFieldId[];
  /** The row under the pointer, in either list; Help's "select it" step. */
  active: ActivityUsageFieldId | null;
  /** Set when OK or Apply is attempted with no field selected. */
  error: "at-least-one" | null;
};

export function createActivityUsageFieldsDraft(
  selected: readonly ActivityUsageFieldId[],
): ActivityUsageFieldsDraft {
  const normalized = normalizeActivityUsageFields(selected);
  return { selected: normalized, active: normalized[0] ?? null, error: null };
}

export function selectActivityUsageField(
  draft: ActivityUsageFieldsDraft,
  id: string | null,
): ActivityUsageFieldsDraft {
  if (id === null) return draft;
  const definition = activityUsageFieldDefinition(id);
  if (!definition || !definition.stored) return draft;
  return { ...draft, active: definition.id };
}

/** Moving a field always selects it in the list it arrives in. */
export function addActivityUsageField(draft: ActivityUsageFieldsDraft, id: string): ActivityUsageFieldsDraft {
  const definition = activityUsageFieldDefinition(id);
  if (!definition || !definition.stored) return draft;
  if (draft.selected.includes(definition.id)) return { ...draft, active: definition.id, error: null };
  return { ...draft, selected: [...draft.selected, definition.id], active: definition.id, error: null };
}

export function addAllActivityUsageFields(draft: ActivityUsageFieldsDraft): ActivityUsageFieldsDraft {
  const selected = ACTIVITY_USAGE_STORED_FIELD_IDS.filter((id) => !draft.selected.includes(id));
  return { ...draft, selected: [...draft.selected, ...selected], error: null };
}

export function removeActivityUsageField(draft: ActivityUsageFieldsDraft, id: string): ActivityUsageFieldsDraft {
  const selected = draft.selected.filter((entry) => entry !== id);
  if (selected.length === draft.selected.length) return draft;
  return { ...draft, selected, active: selected[0] ?? null };
}

/** Help allows the list to empty; OK is what refuses it (:19794). */
export function removeAllActivityUsageFields(draft: ActivityUsageFieldsDraft): ActivityUsageFieldsDraft {
  return { ...draft, selected: [], active: null };
}

export function moveActivityUsageField(
  draft: ActivityUsageFieldsDraft,
  id: string,
  direction: -1 | 1,
): ActivityUsageFieldsDraft {
  const index = draft.selected.indexOf(id as ActivityUsageFieldId);
  if (index < 0) return draft;
  const target = index + direction;
  if (target < 0 || target >= draft.selected.length) return draft;
  const selected = [...draft.selected];
  const [moved] = selected.splice(index, 1);
  selected.splice(target, 0, moved);
  return { ...draft, selected, active: moved };
}

export function moveActiveActivityUsageField(
  draft: ActivityUsageFieldsDraft,
  direction: -1 | 1,
): ActivityUsageFieldsDraft {
  if (draft.active === null) return draft;
  return moveActivityUsageField(draft, draft.active, direction);
}

function fieldRow(
  locale: string,
  definition: ActivityUsageFieldDefinition,
  attributes: { selected: boolean; disabled?: boolean; reason?: string },
): string {
  const label = text(locale, ...industrySayArgs(definition.label.en, definition.label.fa));
  const disabled = attributes.disabled === true;
  return `<button type="button" role="option" aria-selected="${attributes.selected}" data-usage-field-row="${esc(
    definition.id,
  )}"${disabled ? " disabled" : ""}${attributes.reason ? ` title="${esc(attributes.reason)}"` : ""}>${esc(label)}</button>`;
}

export function renderActivityUsageFieldsBody(input: {
  locale: string;
  draft: ActivityUsageFieldsDraft;
}): string {
  const { locale, draft } = input;
  const availableSections = (["time-interval", "financial-period"] as const).map((section) => {
    const fields = ACTIVITY_USAGE_FIELD_CATALOGUE.filter(
      (definition) => definition.section === section && !draft.selected.includes(definition.id),
    );
    const rows = fields.length
      ? fields
          .map((definition) =>
            fieldRow(locale, definition, {
              selected: definition.id === draft.active,
              disabled: !definition.stored,
              reason: definition.stored ? undefined : text(locale, ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON.en, ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON.fa),
            }),
          )
          .join("")
      : `<p class="cp-usage-fields-none">${esc(text(locale, "No field in this section.", "هیچ فیلدی در این بخش نیست."))}</p>`;
    return `<div class="cp-usage-fields-group" data-usage-field-section="${section}">
        <h4>${esc(activityUsageSectionLabel(section, locale))}</h4>
        <div role="listbox" aria-label="${esc(activityUsageSectionLabel(section, locale))}" data-usage-field-available>${rows}</div>
      </div>`;
  });
  const selectedRows = draft.selected.length
    ? draft.selected
        .map((id) => {
          const definition = activityUsageFieldDefinition(id);
          return definition ? fieldRow(locale, definition, { selected: id === draft.active }) : "";
        })
        .join("")
    : `<p class="cp-usage-fields-none">${esc(text(locale, "No field is selected.", "هیچ فیلدی انتخاب نشده است."))}</p>`;
  const canAct = draft.active !== null && draft.selected.includes(draft.active);
  return `<header class="cp-usage-fields-head"><strong>${esc(text(locale, "Spreadsheet Fields", "فیلدهای صفحه‌گسترده"))}</strong>
      <button type="button" class="cp-usage-fields-close" data-usage-fields-cancel aria-label="${esc(text(locale, "Close", "بستن"))}">×</button>
    </header>
    <div class="cp-usage-fields-columns">
      <section class="cp-usage-fields-available">
        <h3>${esc(text(locale, "Available Options", "گزینه‌های موجود"))}</h3>
        ${availableSections.join("")}
        <div class="cp-usage-fields-actions">
          <button type="button" data-usage-field-add${draft.active === null ? " disabled" : ""}>${esc(text(locale, "Add", "افزودن"))}</button>
          <button type="button" data-usage-field-add-all>${esc(text(locale, "Add All", "افزودن همه"))}</button>
        </div>
      </section>
      <section class="cp-usage-fields-selected">
        <h3>${esc(text(locale, "Selected Options", "گزینه‌های انتخاب‌شده"))}</h3>
        <div role="listbox" aria-label="${esc(text(locale, "Selected Options", "گزینه‌های انتخاب‌شده"))}" data-usage-field-selected>${selectedRows}</div>
        <div class="cp-usage-fields-actions">
          <button type="button" data-usage-field-remove${canAct ? "" : " disabled"}>${esc(text(locale, "Remove", "حذف"))}</button>
          <button type="button" data-usage-field-remove-all${draft.selected.length ? "" : " disabled"}>${esc(text(locale, "Remove All", "حذف همه"))}</button>
          <button type="button" data-usage-field-move-left${canAct ? "" : " disabled"} aria-label="${esc(text(locale, "Move Left", "انتقال به چپ"))}">◀</button>
          <button type="button" data-usage-field-move-right${canAct ? "" : " disabled"} aria-label="${esc(text(locale, "Move Right", "انتقال به راست"))}">▶</button>
        </div>
      </section>
    </div>
    <p class="cp-usage-fields-error" data-usage-fields-error${draft.error === null ? " hidden" : ""}>${esc(
      text(locale, "You must select at least one field to display in the spreadsheet.", "باید دست‌کم یک فیلد برای نمایش در صفحه‌گسترده انتخاب شود."),
    )}</p>
    <footer class="cp-usage-fields-foot">
      <button type="button" data-usage-fields-default>${esc(text(locale, "Default", "پیش‌فرض"))}</button>
      <button type="button" data-usage-fields-cancel>${esc(text(locale, "Cancel", "انصراف"))}</button>
      <button type="button" data-usage-fields-apply>${esc(text(locale, "Apply", "اعمال"))}</button>
      <button type="button" data-usage-fields-ok>${esc(text(locale, "OK", "تأیید"))}</button>
    </footer>`;
}

export function renderActivityUsageFieldsDialog(input: {
  locale: string;
  draft: ActivityUsageFieldsDraft;
}): string {
  return `<dialog class="cp-usage-fields-dialog" data-usage-fields-dialog aria-label="${esc(
    text(input.locale, "Spreadsheet Fields", "فیلدهای صفحه‌گسترده"),
  )}">
    <div data-usage-fields-body>${renderActivityUsageFieldsBody(input)}</div>
  </dialog>`;
}

/**
 * Opens the field chooser over the workspace host. The draft is local, so
 * Cancel leaves the stored selection untouched; Apply repaints the spreadsheet
 * without closing, matching Help step 7 (:19815-19816).
 */
export function openActivityUsageFieldsDialog(input: {
  host: HTMLElement;
  locale: string;
  fields: readonly ActivityUsageFieldId[];
  onApply: (fields: readonly ActivityUsageFieldId[]) => void;
}): void {
  input.host.querySelectorAll<HTMLElement>("[data-usage-fields-dialog]").forEach((element) => element.remove());
  const template = document.createElement("template");
  let draft = createActivityUsageFieldsDraft(input.fields);
  template.innerHTML = renderActivityUsageFieldsDialog({ locale: input.locale, draft }).trim();
  const dialog = template.content.firstElementChild as HTMLDialogElement | null;
  if (!dialog) return;
  input.host.appendChild(dialog);
  const body = dialog.querySelector<HTMLElement>("[data-usage-fields-body]");

  const close = (): void => {
    dialog.remove();
  };

  const mount = (): void => {
    if (!body) return;
    body.innerHTML = renderActivityUsageFieldsBody({ locale: input.locale, draft });
    body.querySelectorAll<HTMLElement>("[data-usage-field-row]").forEach((row) => {
      const id = row.dataset.usageFieldRow ?? "";
      row.addEventListener("click", () => {
        draft = selectActivityUsageField(draft, id);
        mount();
      });
      // The reference moves an item on a double-click (Ch.5 Expenses tab, :13806).
      row.addEventListener("dblclick", () => {
        draft = draft.selected.includes(id as ActivityUsageFieldId)
          ? removeActivityUsageField(draft, id)
          : addActivityUsageField(draft, id);
        mount();
      });
    });
    body.querySelector("[data-usage-field-add]")?.addEventListener("click", () => {
      draft = draft.active === null ? draft : addActivityUsageField(draft, draft.active);
      mount();
    });
    body.querySelector("[data-usage-field-add-all]")?.addEventListener("click", () => {
      draft = addAllActivityUsageFields(draft);
      mount();
    });
    body.querySelector("[data-usage-field-remove]")?.addEventListener("click", () => {
      draft = draft.active === null ? draft : removeActivityUsageField(draft, draft.active);
      mount();
    });
    body.querySelector("[data-usage-field-remove-all]")?.addEventListener("click", () => {
      draft = removeAllActivityUsageFields(draft);
      mount();
    });
    body.querySelector("[data-usage-field-move-left]")?.addEventListener("click", () => {
      draft = moveActiveActivityUsageField(draft, -1);
      mount();
    });
    body.querySelector("[data-usage-field-move-right]")?.addEventListener("click", () => {
      draft = moveActiveActivityUsageField(draft, 1);
      mount();
    });
    body.querySelector("[data-usage-fields-default]")?.addEventListener("click", () => {
      draft = createActivityUsageFieldsDraft(ACTIVITY_USAGE_DEFAULT_FIELDS);
      mount();
    });
    body.querySelectorAll("[data-usage-fields-cancel]").forEach((button) => button.addEventListener("click", close));
    body.querySelector("[data-usage-fields-apply]")?.addEventListener("click", () => {
      if (!draft.selected.length) {
        draft = { ...draft, error: "at-least-one" };
        mount();
        return;
      }
      input.onApply(draft.selected);
    });
    body.querySelector("[data-usage-fields-ok]")?.addEventListener("click", () => {
      if (!draft.selected.length) {
        draft = { ...draft, error: "at-least-one" };
        mount();
        return;
      }
      const fields = draft.selected;
      close();
      input.onApply(fields);
    });
  };

  mount();
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("cancel", () => dialog.remove());
  dialog.showModal();
}

/* ------------------------------------------------------------------ *
 * Spreadsheet Options dialog (Help :36592-36605)
 * ------------------------------------------------------------------ */

export function renderActivityUsageOptionsBody(input: {
  locale: string;
  options: ActivityUsageSpreadsheetOptions;
  /** The automatic increment Base on Hours Per Timeperiod would apply. */
  autoHours: number | null;
  effective: ActivityUsageAverageDivisor;
}): string {
  const { locale, options, autoHours, effective } = input;
  const unitOptions = (["hours", "days", "weeks"] as const)
    .map(
      (unit) => `<option value="${unit}"${options.unitOfMeasure === unit ? " selected" : ""}>${esc(
        unit === "hours"
          ? text(locale, "Hours", "ساعت")
          : unit === "days"
            ? text(locale, "Days", "روز")
            : text(locale, "Weeks", "هفته"),
      )}</option>`,
    )
    .join("");
  const divisorValue = options.baseOnHoursPerTimeperiod
    ? autoHours === null
      ? ""
      : String(autoHours)
    : options.divideIntervalTotalsBy ?? "";
  const stateLine = !options.calculateAverage
    ? text(locale, "Interval totals are shown as stored sums.", "جمع‌های دوره همان جمع ذخیره‌شده نمایش داده می‌شود.")
    : effective.divisor === null
      ? text(locale, effective.reason?.en ?? "", effective.reason?.fa ?? "")
      : text(
          locale,
          `Each interval total is divided by ${effective.divisor}${effective.basis === "hours" ? " (hours per timeperiod)" : ""}.`,
          `جمع هر دوره بر ${effective.divisor} تقسیم می‌شود${effective.basis === "hours" ? " (ساعت هر دوره)" : ""}.`,
        );
  return `<header class="cp-usage-options-head"><strong>${esc(text(locale, "Spreadsheet Options", "گزینه‌های صفحه‌گسترده"))}</strong>
      <button type="button" class="cp-usage-options-close" data-usage-options-cancel aria-label="${esc(text(locale, "Close", "بستن"))}">×</button>
    </header>
    <fieldset>
      <legend>${esc(text(locale, "Calculate Average", "محاسبهٔ میانگین"))}</legend>
      <label><input type="checkbox" data-usage-option="calculateAverage"${options.calculateAverage ? " checked" : ""}> ${esc(
        text(locale, "Calculate Average", "محاسبهٔ میانگین"),
      )}</label>
      <label><input type="checkbox" data-usage-option="baseOnHoursPerTimeperiod"${options.baseOnHoursPerTimeperiod ? " checked" : ""}> ${esc(
        text(locale, "Base on Hours Per Timeperiod", "بر پایهٔ ساعت هر دوره"),
      )}</label>
      <label>${esc(text(locale, "Divide Interval Totals By", "تقسیم جمع دوره‌ها بر"))}
        <input type="text" inputmode="decimal" data-usage-option="divideIntervalTotalsBy" value="${esc(divisorValue)}"${
          options.baseOnHoursPerTimeperiod ? " readonly" : ""
        } aria-label="${esc(text(locale, "Divide Interval Totals By", "تقسیم جمع دوره‌ها بر"))}">
      </label>
      <label>${esc(text(locale, "Unit of Measure", "یکای اندازه"))}
        <select data-usage-option="unitOfMeasure" aria-label="${esc(text(locale, "Unit of Measure", "یکای اندازه"))}">${unitOptions}</select>
      </label>
      <p class="cp-usage-options-state" data-usage-options-state>${esc(stateLine)}</p>
      <p class="cp-usage-options-note">${esc(text(
        locale,
        "Averages divide the stored interval totals for display; the stored period facts are not changed.",
        "میانگین، جمع ذخیره‌شدهٔ هر دوره را فقط برای نمایش تقسیم می‌کند؛ حقایق ذخیره‌شدهٔ دوره تغییر نمی‌کند.",
      ))}</p>
    </fieldset>
    <footer class="cp-usage-options-foot">
      <button type="button" data-usage-options-default>${esc(text(locale, "Default", "پیش‌فرض"))}</button>
      <button type="button" data-usage-options-cancel>${esc(text(locale, "Cancel", "انصراف"))}</button>
      <button type="button" data-usage-options-apply>${esc(text(locale, "Apply", "اعمال"))}</button>
      <button type="button" data-usage-options-ok>${esc(text(locale, "OK", "تأیید"))}</button>
    </footer>`;
}

export function renderActivityUsageOptionsDialog(input: {
  locale: string;
  options: ActivityUsageSpreadsheetOptions;
  autoHours: number | null;
  effective: ActivityUsageAverageDivisor;
}): string {
  return `<dialog class="cp-usage-options-dialog" data-usage-options-dialog aria-label="${esc(
    text(input.locale, "Spreadsheet Options", "گزینه‌های صفحه‌گسترده"),
  )}">
    <div data-usage-options-body>${renderActivityUsageOptionsBody(input)}</div>
  </dialog>`;
}

/**
 * Opens the Spreadsheet Options dialog. Unit of Measure is kept as the
 * interval label Help describes; it never converts a stored number, because a
 * units/cost fact divided into another basis would be a derived value the
 * stored periods do not carry.
 */
export function openActivityUsageOptionsDialog(input: {
  host: HTMLElement;
  locale: string;
  options: ActivityUsageSpreadsheetOptions;
  periodStarts: readonly string[];
  onApply: (options: ActivityUsageSpreadsheetOptions) => void;
}): void {
  input.host.querySelectorAll<HTMLElement>("[data-usage-options-dialog]").forEach((element) => element.remove());
  const template = document.createElement("template");
  let draft: ActivityUsageSpreadsheetOptions = { ...input.options };
  const render = (): { autoHours: number | null; effective: ActivityUsageAverageDivisor } => {
    const autoHours = hoursPerTimeperiod(input.periodStarts, draft.unitOfMeasure);
    return { autoHours, effective: activityUsageAverageDivisor(draft, input.periodStarts) };
  };
  template.innerHTML = renderActivityUsageOptionsDialog({
    locale: input.locale,
    options: draft,
    ...render(),
  }).trim();
  const dialog = template.content.firstElementChild as HTMLDialogElement | null;
  if (!dialog) return;
  input.host.appendChild(dialog);
  const body = dialog.querySelector<HTMLElement>("[data-usage-options-body]");

  const close = (): void => {
    dialog.remove();
  };

  const mount = (): void => {
    if (!body) return;
    body.innerHTML = renderActivityUsageOptionsBody({ locale: input.locale, options: draft, ...render() });
    body.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-usage-option]").forEach((field) => {
      field.addEventListener("change", () => {
        const name = field.dataset.usageOption;
        if (name === "calculateAverage" || name === "baseOnHoursPerTimeperiod") {
          draft = { ...draft, [name]: (field as HTMLInputElement).checked };
        } else if (name === "divideIntervalTotalsBy") {
          const raw = (field as HTMLInputElement).value;
          draft = { ...draft, divideIntervalTotalsBy: positiveDecimalText(raw) ?? (raw.trim() === "" ? null : draft.divideIntervalTotalsBy) };
        } else if (name === "unitOfMeasure") {
          const value = (field as HTMLSelectElement).value;
          draft = {
            ...draft,
            unitOfMeasure: value === "hours" || value === "weeks" || value === "days" ? value : draft.unitOfMeasure,
          };
        }
        mount();
      });
    });
    body.querySelector("[data-usage-options-default]")?.addEventListener("click", () => {
      draft = { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS };
      mount();
    });
    body.querySelectorAll("[data-usage-options-cancel]").forEach((button) => button.addEventListener("click", close));
    body.querySelector("[data-usage-options-apply]")?.addEventListener("click", () => {
      input.onApply(draft);
    });
    body.querySelector("[data-usage-options-ok]")?.addEventListener("click", () => {
      const options = normalizeActivityUsageSpreadsheetOptions(draft);
      close();
      input.onApply(options);
    });
  };

  mount();
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("cancel", () => dialog.remove());
  dialog.showModal();
}

/**
 * The spreadsheet's shortcut menu (Help :19781-19782 "Right-click in the
 * spreadsheet, then choose Spreadsheet Fields", and the same Customize path the
 * tip at :19699-19701 uses; the options dialog is named at :36592-36594).
 */
export function activityUsageSpreadsheetMenuItems(locale: string): ContextMenuItem[] {
  const presets: ContextMenuItem[] = ACTIVITY_USAGE_FIELD_PRESETS.map((preset) => ({
    command: `usage-fields-preset:${preset.id}`,
    label: text(locale, preset.label.en, preset.label.fa),
    icon: "settings",
  }));
  return [
    {
      command: "usage-fields",
      label: text(locale, "Spreadsheet Fields", "فیلدهای صفحه‌گسترده"),
      icon: "settings",
      children: [
        ...presets,
        {
          command: "usage-fields-customize",
          label: text(locale, "Customize…", "سفارشی‌سازی…"),
          icon: "settings",
          separatorBefore: true,
        },
      ],
    },
    {
      command: "usage-spreadsheet-options",
      label: text(locale, "Spreadsheet Options…", "گزینه‌های صفحه‌گسترده…"),
      icon: "settings",
      separatorBefore: true,
    },
  ];
}
