import type { AssignmentPeriod } from "./workspace-assignments.js";
import { addDecimalText } from "./workspace-assignments.js";
import {
  DISABLED_EVM_PERIOD_SERIES,
  type EarnedValuePeriodSeries,
  type EarnedValuePeriodSeriesSource,
} from "./workspace-evm-period-series.js";
import {
  PROFILE_OPTIONS_DEFAULTS,
  profileChartBackground,
  profileChartClassName,
  renderProfileLegend,
  type ProfileOptions,
} from "./workspace-profile-options.js";
import {
  activityUsageAverageDivisor,
  activityUsageFieldDefinition,
  activityUsageFieldLabel,
  activityUsageMetricField,
  normalizeActivityUsageFields,
  type ActivityUsageAverageDivisor,
  type ActivityUsageFieldId,
  type ActivityUsageSpreadsheetOptions,
} from "./workspace-usage-spreadsheet-options.js";

export const ACTIVITY_USAGE_STORAGE_KEY = "cubi:workspace:activity-usage";

export type ActivityUsageMetric = "units" | "cost";
export type ActivityUsageScope = "all" | "selected";
export type ActivityUsageView = "spreadsheet" | "profile";
export type { ActivityUsageFieldId, ActivityUsageSpreadsheetOptions };

export type ActivityUsagePrefs = {
  metric: ActivityUsageMetric;
  scope: ActivityUsageScope;
};

export type ActivityUsageSource = {
  status: "loading" | "loaded" | "error";
  errorCode: string | null;
  /** Persisted assignment periods read from the resource read API. */
  periods: readonly AssignmentPeriod[];
};

export type ActivityUsageActivity = {
  id: string;
  code: string;
  name: string;
};

export type ActivityUsageCell = {
  periodStart: string;
  value: string | null;
};

export type ActivityUsageRow = {
  activityId: string;
  label: string;
  code: string | null;
  name: string | null;
  /** Which Selected Options field this row's values belong to (:19781-19816). */
  fieldId: ActivityUsageFieldId;
  fieldLabel: string;
  values: readonly ActivityUsageCell[];
  total: string | null;
};

/** One selected field's grid: rows, per-period column totals and a grand total. */
export type ActivityUsageFieldSeries = {
  fieldId: ActivityUsageFieldId;
  label: string;
  kind: "units" | "cost";
  rows: readonly ActivityUsageRow[];
  periodTotals: readonly ActivityUsageCell[];
  grandTotal: string | null;
  /** Cells that carry a stored number, so an empty field can say so. */
  storedCellCount: number;
};

export type ActivityUsageSpreadsheetModel = {
  metric: ActivityUsageMetric;
  scope: ActivityUsageScope;
  /** Sorted unique stored period starts; the timescaled columns. */
  periods: readonly string[];
  /** Selected fields in the order the Selected Options list carries them. */
  fields: readonly ActivityUsageFieldId[];
  series: readonly ActivityUsageFieldSeries[];
  /** The primary series' rows, kept so single-field callers read one shape. */
  rows: readonly ActivityUsageRow[];
  periodTotals: readonly ActivityUsageCell[];
  grandTotal: string | null;
  /** Interval totals are divided by this increment when averaging is on. */
  divisor: number | null;
  divisorBasis: ActivityUsageAverageDivisor["basis"];
  /** Why averaging is marked but nothing divides, localized at render time. */
  divisorReason: { en: string; fa: string } | null;
  /** Every stored period for the project, before the scope filter. */
  storedPeriodCount: number;
  storedActivityCount: number;
};

export type ActivityUsageProfileModel = {
  points: readonly ActivityUsageCell[];
  total: string | null;
  peak: string | null;
};

export type ActivityUsageRenderOptions = {
  view: ActivityUsageView;
  source: ActivityUsageSource;
  activities: readonly ActivityUsageActivity[];
  selectedIds: readonly string[];
  locale: string;
  prefs: ActivityUsagePrefs;
  /** Profile Options dialog result (Help p.350/p.396); defaults when absent. */
  profileOptions?: ProfileOptions;
  /** Financial-period Earned Value series read for this project. */
  periodSeries?: EarnedValuePeriodSeriesSource;
  /** Selected Options of the spreadsheet field chooser; defaults to the stored pair. */
  fields?: readonly ActivityUsageFieldId[];
  /** Spreadsheet Options dialog result (Help p.167). */
  spreadsheetOptions?: ActivityUsageSpreadsheetOptions;
  /**
   * Names the real cause of an empty grid. Both empty states carry it: no stored period at all, and
   * stored periods that none of the shown activities owns. The default wording assumes the bottom
   * pane's scope selection; in the top layout the spreadsheet shows the activities the Activity Table
   * leaves visible (Help Ch.7 :19685-19688), so filtering or collapsing the table can empty it without
   * any scope selection, and the caller says so instead of the module guessing.
   */
  rowsEmptyNote?: { en: string; fa: string };
  /**
   * Which pane hosts the surface. Help Ch.7 :19680 (printed p.37 of 48) admits the Activity Usage
   * Spreadsheet to *either* layout of the Activities window, so both panes can show one at once;
   * the top instance carries its own heading id so the page keeps one `cp-usage-heading`.
   */
  pane?: ActivityUsagePane;
};

/** The pane a usage surface is painted in; see `ActivityUsageRenderOptions.pane`. */
export type ActivityUsagePane = "bottom" | "top";

/** One heading id per pane - two surfaces must not share an `id`. */
function usageHeadingId(pane: ActivityUsagePane | undefined): string {
  return pane === "top" ? "cp-usage-top-heading" : "cp-usage-heading";
}

/** The surface stamp every pane carries, so a witness can tell which half painted. */
function usagePaneAttr(pane: ActivityUsagePane | undefined): string {
  return ` data-usage-pane="${pane === "top" ? "top" : "bottom"}"`;
}

export const ACTIVITY_USAGE_DEFAULT_PREFS: ActivityUsagePrefs = { metric: "units", scope: "all" };

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function escapeHtml(value: string): string {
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

export function normalizeActivityUsagePrefs(input: unknown): ActivityUsagePrefs {
  if (!isRecord(input)) return { ...ACTIVITY_USAGE_DEFAULT_PREFS };
  return {
    metric: input.metric === "cost" ? "cost" : "units",
    scope: input.scope === "selected" ? "selected" : "all",
  };
}

export function activityUsageStorageKey(context: { tenant_id?: string | null; project_id: string }): string {
  // Presentation-only preference, scoped to tenant and project so one plan's
  // chosen metric never changes another plan's usage view.
  return [
    ACTIVITY_USAGE_STORAGE_KEY,
    encodeURIComponent(context.tenant_id ?? ""),
    encodeURIComponent(context.project_id),
  ].join(":");
}

export function readActivityUsagePrefs(
  storage: Pick<Storage, "getItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
): ActivityUsagePrefs {
  if (!storage) return { ...ACTIVITY_USAGE_DEFAULT_PREFS };
  try {
    const raw = storage.getItem(activityUsageStorageKey(context));
    if (!raw) return { ...ACTIVITY_USAGE_DEFAULT_PREFS };
    return normalizeActivityUsagePrefs(JSON.parse(raw) as unknown);
  } catch {
    return { ...ACTIVITY_USAGE_DEFAULT_PREFS };
  }
}

export function storeActivityUsagePrefs(
  storage: Pick<Storage, "setItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
  prefs: ActivityUsagePrefs,
): ActivityUsagePrefs {
  const normalized = normalizeActivityUsagePrefs(prefs);
  if (!storage) return normalized;
  try {
    storage.setItem(activityUsageStorageKey(context), JSON.stringify(normalized));
  } catch {
    // A blocked storage quota must not break the view.
  }
  return normalized;
}

function activityLabel(activity: ActivityUsageActivity | undefined, id: string): string {
  if (!activity) return id;
  const parts = [activity.code, activity.name].filter((part) => part.trim() !== "");
  return parts.length ? parts.join(" ") : id;
}

/**
 * The stored fact behind one Selected Options field (Help :19781-19794). The
 * Financial Period Value fields are listed in the chooser but carry no
 * per-activity, per-period fact in this build, so they read as empty.
 */
export function activityUsageFieldReading(
  period: AssignmentPeriod,
  fieldId: ActivityUsageFieldId,
): string | null {
  switch (fieldId) {
    case "budgeted_units":
      return period.units;
    case "budgeted_cost":
      return period.cost;
    case "remaining_units":
      return period.remainingUnits;
    case "remaining_cost":
      return period.remainingCost;
    default:
      return null;
  }
}

/** Divides a decimal text by a positive increment, rounding half-up at 2 places. */
function divideDecimalText(value: string, divisor: number): string {
  const trimmed = value.trim();
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const [whole = "0", fraction = ""] = unsigned.split(".");
  const divisorText = String(divisor);
  const [divisorWhole = "0", divisorFraction = ""] = divisorText.split(".");
  if (divisorWhole === "" && divisorFraction === "") return value;
  const scale = 2;
  // numerator = value * 10^(fraction.length + divisorFraction.length + scale)
  const numerator = BigInt(`${whole || "0"}${fraction}`) * 10n ** BigInt(divisorFraction.length + scale);
  const denominator = BigInt(`${divisorWhole || "0"}${divisorFraction}`) * 10n ** BigInt(fraction.length);
  if (denominator === 0n) return value;
  const quotient = numerator / denominator;
  const remainder = numerator % denominator;
  const rounded = remainder * 2n >= denominator ? quotient + 1n : quotient;
  const digits = rounded.toString().padStart(scale + 1, "0");
  const head = digits.slice(0, digits.length - scale);
  const tail = digits.slice(digits.length - scale).replace(/0+$/, "");
  const sign = negative && rounded !== 0n ? "-" : "";
  return `${sign}${head}${tail ? `.${tail}` : ""}`;
}

/**
 * Projects the persisted assignment periods into the Activity Usage Spreadsheet
 * shape: one row per selected field per activity with stored periods, one
 * column per stored period start, and exact decimal sums across assignments. No
 * value is derived from activity dates or spread across days. When Spreadsheet
 * Options marks Calculate Average, each interval total is divided by the
 * resolved increment for display only (Help :36592-36605); the stored period
 * facts stay as they are.
 */
export function buildActivityUsageSpreadsheet(input: {
  periods: readonly AssignmentPeriod[];
  activities: readonly ActivityUsageActivity[];
  metric: ActivityUsageMetric;
  scope: ActivityUsageScope;
  selectedIds?: readonly string[];
  fields?: readonly ActivityUsageFieldId[];
  spreadsheetOptions?: ActivityUsageSpreadsheetOptions;
}): ActivityUsageSpreadsheetModel {
  const metric = input.metric === "cost" ? "cost" : "units";
  const scope = input.scope === "selected" ? "selected" : "all";
  const fields = input.fields ? normalizeActivityUsageFields(input.fields) : [activityUsageMetricField(metric)];
  const activityById = new Map(input.activities.map((activity) => [activity.id, activity]));
  const storedActivityIds = new Set(input.periods.map((period) => period.activityId));
  const selected = new Set(input.selectedIds ?? []);
  const scoped = scope === "selected"
    ? input.periods.filter((period) => selected.has(period.activityId))
    : input.periods;

  const periods = [...new Set(scoped.map((period) => period.periodStart))].sort((a, b) => a.localeCompare(b));
  const average = input.spreadsheetOptions
    ? activityUsageAverageDivisor(input.spreadsheetOptions, periods)
    : { divisor: null, basis: null, reason: null };
  const divides = average.divisor !== null && average.divisor !== 1;
  const activityIds = [...new Set(scoped.map((period) => period.activityId))];
  const order = new Map(input.activities.map((activity, index) => [activity.id, index]));
  activityIds.sort((a, b) => {
    const left = order.get(a);
    const right = order.get(b);
    if (left !== undefined && right !== undefined) return left - right;
    if (left !== undefined) return -1;
    if (right !== undefined) return 1;
    return a.localeCompare(b, "en", { numeric: true });
  });

  const series: ActivityUsageFieldSeries[] = fields.map((fieldId) => {
    const definition = activityUsageFieldDefinition(fieldId);
    const rows: ActivityUsageRow[] = activityIds.map((activityId) => {
      const activityPeriods = scoped.filter((period) => period.activityId === activityId);
      const values = periods.map((periodStart) => {
        const stored = addDecimalText(
          activityPeriods
            .filter((period) => period.periodStart === periodStart)
            .map((period) => activityUsageFieldReading(period, fieldId)),
        );
        return { periodStart, value: stored !== null && divides ? divideDecimalText(stored, average.divisor ?? 1) : stored };
      });
      const activity = activityById.get(activityId);
      return {
        activityId,
        label: activityLabel(activity, activityId),
        code: activity ? activity.code : null,
        name: activity ? activity.name : null,
        fieldId,
        fieldLabel: activityUsageFieldLabel(fieldId, "en"),
        values,
        total: addDecimalText(values.map((cell) => cell.value)),
      };
    });
    const periodTotals = periods.map((periodStart) => ({
      periodStart,
      value: addDecimalText(
        rows.map((row) => row.values.find((cell) => cell.periodStart === periodStart)?.value ?? null),
      ),
    }));
    return {
      fieldId,
      label: activityUsageFieldLabel(fieldId, "en"),
      kind: definition?.kind ?? "units",
      rows,
      periodTotals,
      grandTotal: addDecimalText(rows.map((row) => row.total)),
      storedCellCount: rows.reduce((count, row) => count + row.values.filter((cell) => cell.value !== null).length, 0),
    };
  });

  const primary = series[0];
  return {
    metric,
    scope,
    periods,
    fields,
    series,
    rows: primary?.rows ?? [],
    periodTotals: primary?.periodTotals ?? [],
    grandTotal: primary?.grandTotal ?? null,
    divisor: average.divisor,
    divisorBasis: average.basis,
    divisorReason: average.reason ?? null,
    storedPeriodCount: input.periods.length,
    storedActivityCount: storedActivityIds.size,
  };
}

/** Aggregates the same stored facts into one bar per period. */
export function buildActivityUsageProfile(model: ActivityUsageSpreadsheetModel): ActivityUsageProfileModel {
  const points = model.periodTotals.map((cell) => ({ periodStart: cell.periodStart, value: cell.value }));
  const peak = points.reduce<string | null>((max, point) => {
    if (point.value === null) return max;
    if (max === null) return point.value;
    return Number.parseFloat(point.value) > Number.parseFloat(max) ? point.value : max;
  }, null);
  return { points, total: model.grandTotal, peak };
}

function periodLabel(periodStart: string): string {
  return periodStart.length === 10 ? periodStart.slice(5) : periodStart;
}

function renderControls(
  locale: string,
  view: ActivityUsageView,
  prefs: ActivityUsagePrefs,
  storedPeriodCount: number,
  fieldLabels: readonly string[] = [],
): string {
  const metricOptions = (["units", "cost"] as const)
    .map((metric) => `<option value="${metric}"${prefs.metric === metric ? " selected" : ""}>${escapeHtml(metric === "units" ? text(locale, "Units", "واحدها") : text(locale, "Cost", "هزینه"))}</option>`)
    .join("");
  const scopeOptions = (["all", "selected"] as const)
    .map((scope) => `<option value="${scope}"${prefs.scope === scope ? " selected" : ""}>${escapeHtml(scope === "all" ? text(locale, "All activities", "همهٔ فعالیت‌ها") : text(locale, "Selected activities", "فعالیت‌های انتخاب‌شده"))}</option>`)
    .join("");
  // The spreadsheet has no single "usage value" to pick: Help puts the metric
  // choice in its Selected Options list (:19781-19794), while the profile keeps
  // the Data tab's Cost/Units radio (:19128-19129). Rendering the metric select
  // in both would leave one of them a control that changes nothing.
  const metricControl = view === "profile"
    ? `<label>${escapeHtml(text(locale, "Show", "نمایش"))} <select data-usage-metric aria-label="${escapeHtml(text(locale, "Usage value", "مقدار مصرف"))}">${metricOptions}</select></label>`
    : "";
  const spreadsheetControls = view === "spreadsheet"
    ? `<button type="button" data-usage-fields-open>${escapeHtml(text(locale, "Spreadsheet Fields…", "فیلدهای صفحه‌گسترده…"))}</button>
      <button type="button" data-usage-options-open>${escapeHtml(text(locale, "Spreadsheet Options…", "گزینه‌های صفحه‌گسترده…"))}</button>`
    : "";
  const fieldSummary = view === "spreadsheet" && fieldLabels.length
    ? `<span class="cp-usage-fields-summary" data-usage-fields-summary>${escapeHtml(text(
        locale,
        `Fields: ${fieldLabels.join(", ")}`,
        `فیلدها: ${fieldLabels.join("، ")}`,
      ))}</span>`
    : "";
  return `<div class="cp-usage-controls">
    ${metricControl}${spreadsheetControls}
    <label>${escapeHtml(text(locale, "Activities", "فعالیت‌ها"))} <select data-usage-scope aria-label="${escapeHtml(text(locale, "Activity scope", "دامنهٔ فعالیت‌ها"))}">${scopeOptions}</select></label>
    <button type="button" data-usage-refresh>${escapeHtml(text(locale, "Refresh", "به‌روزرسانی"))}</button>
    <span class="cp-usage-count" data-usage-count>${escapeHtml(text(
      locale,
      `${storedPeriodCount} stored period(s)`,
      `${storedPeriodCount} دورهٔ ذخیره‌شده`,
    ))}</span>
    ${fieldSummary}
  </div>`;
}

function renderStatus(options: ActivityUsageRenderOptions, view: ActivityUsageView): string {
  const { locale, source } = options;
  const heading = `<h3 id="${usageHeadingId(options.pane)}">${escapeHtml(view === "spreadsheet" ? text(locale, "Activity Usage Spreadsheet", "صفحه‌گستردهٔ مصرف فعالیت") : text(locale, "Activity Usage Profile", "نیم‌رخ مصرف فعالیت"))}</h3>`;
  const controls = renderControls(locale, view, options.prefs, source.periods.length);
  const paneAttr = usagePaneAttr(options.pane);
  if (source.status === "loading") {
    return `<div class="cp-usage-surface" data-usage-view="${view}"${paneAttr} data-usage-metric="${options.prefs.metric}" data-usage-scope="${options.prefs.scope}">
      ${heading}${controls}
      <div class="cp-calendar-empty" data-usage-status="loading" role="status">${escapeHtml(text(locale, "Reading stored assignment periods…", "در حال خواندن دوره‌های ذخیره‌شدهٔ تخصیص…"))}</div>
    </div>`;
  }
  if (source.status === "error") {
    return `<div class="cp-usage-surface" data-usage-view="${view}"${paneAttr} data-usage-metric="${options.prefs.metric}" data-usage-scope="${options.prefs.scope}">
      ${heading}${controls}
      <div class="cp-calendar-empty" data-usage-status="error" role="alert">${escapeHtml(text(locale, "Stored assignment periods could not be read", "خواندن دوره‌های ذخیره‌شدهٔ تخصیص ناموفق بود"))} (${escapeHtml(source.errorCode ?? "unknown")})</div>
    </div>`;
  }
  return "";
}

function renderSummary(locale: string, model: ActivityUsageSpreadsheetModel): string {
  const basis = model.divisor === null
    ? ""
    : model.divisorBasis === "hours"
      ? text(
          locale,
          ` Calculate Average divides each interval total by ${model.divisor}, the hours stored for the interval.`,
          ` محاسبهٔ میانگین، جمع هر دوره را بر ${model.divisor} (ساعت هر دوره) تقسیم می‌کند.`,
        )
      : text(
          locale,
          ` Calculate Average divides each interval total by ${model.divisor}.`,
          ` محاسبهٔ میانگین، جمع هر دوره را بر ${model.divisor} تقسیم می‌کند.`,
        );
  const stalled = model.divisorReason === null
    ? ""
    : ` ${escapeHtml(text(locale, model.divisorReason.en, model.divisorReason.fa))}`;
  return `<p class="cp-usage-source" data-usage-source${model.divisor !== null ? ` data-usage-avg-divisor="${escapeHtml(String(model.divisor))}"` : ""}>${escapeHtml(text(
    locale,
    `Read-only projection of ${model.storedPeriodCount} stored assignment period(s) across ${model.storedActivityCount} activity(ies). Values are summed stored facts by period; nothing is derived from activity dates.`,
    `نمایش فقط‌خواندنی ${model.storedPeriodCount} دورهٔ ذخیره‌شدهٔ تخصیص برای ${model.storedActivityCount} فعالیت. مقادیر، حقایق ذخیره‌شده و جمع‌شده در هر دوره‌اند و هیچ مقداری از تاریخ فعالیت‌ها استخراج نمی‌شود.`,
  ))}${basis}${stalled}</p>`;
}

function cellMarkup(row: ActivityUsageRow, cell: ActivityUsageCell): string {
  return `<td data-usage-cell data-activity-id="${escapeHtml(row.activityId)}" data-period-start="${escapeHtml(cell.periodStart)}" data-value="${escapeHtml(cell.value ?? "")}" data-usage-field="${escapeHtml(row.fieldId)}">${escapeHtml(cell.value ?? "—")}</td>`;
}

function renderSpreadsheet(options: ActivityUsageRenderOptions, model: ActivityUsageSpreadsheetModel): string {
  const { locale } = options;
  const heading = `<h3 id="${usageHeadingId(options.pane)}">${escapeHtml(text(locale, "Activity Usage Spreadsheet", "صفحه‌گستردهٔ مصرف فعالیت"))}</h3>`;
  const fieldLabels = model.series.map((series) => activityUsageFieldLabel(series.fieldId, locale));
  const controls = renderControls(locale, "spreadsheet", options.prefs, model.storedPeriodCount, fieldLabels);
  const surfaceAttrs = `data-usage-view="spreadsheet" data-usage-metric="${model.metric}" data-usage-scope="${model.scope}" data-usage-fields="${escapeHtml(model.fields.join(" "))}"${
    model.divisor === null ? "" : ` data-usage-avg-divisor="${escapeHtml(String(model.divisor))}"`
  }${usagePaneAttr(options.pane)}`;
  if (model.storedPeriodCount === 0) {
    const emptyNote = options.rowsEmptyNote
      ?? {
        en: "No assignment period is stored for this project, so the Activity Usage Spreadsheet has no values to show.",
        fa: "برای این پروژه دورهٔ تخصیصی ذخیره نشده است؛ بنابراین صفحه‌گستردهٔ مصرف فعالیت مقداری برای نمایش ندارد.",
      };
    return `<div class="cp-usage-surface" ${surfaceAttrs}>
      ${heading}${controls}
      <div class="cp-calendar-empty" data-usage-status="empty" data-usage-empty>${escapeHtml(text(locale, emptyNote.en, emptyNote.fa))}</div>
    </div>`;
  }
  if (!model.rows.length) {
    const emptyNote = options.rowsEmptyNote
      ?? {
        en: "No stored assignment period belongs to the selected activities.",
        fa: "هیچ دورهٔ تخصیص ذخیره‌شده‌ای به فعالیت‌های انتخاب‌شده تعلق ندارد.",
      };
    return `<div class="cp-usage-surface" ${surfaceAttrs}>
      ${heading}${controls}${renderSummary(locale, model)}
      <div class="cp-calendar-empty" data-usage-status="scope-empty" data-usage-scope-empty>${escapeHtml(text(locale, emptyNote.en, emptyNote.fa))}</div>
    </div>`;
  }
  const multiField = model.series.length > 1;
  const header = model.periods
    .map((periodStart) => `<th scope="col" class="cp-usage-period" data-usage-period="${escapeHtml(periodStart)}"><time datetime="${escapeHtml(periodStart)}">${escapeHtml(periodStart)}</time></th>`)
    .join("");
  // Help orders the Selected Options list left-to-right and the grid follows it,
  // so each activity carries one row per selected field in that order.
  const activityIds: string[] = [];
  const rowsByActivity = new Map<string, ActivityUsageRow[]>();
  for (const series of model.series) {
    for (const row of series.rows) {
      const existing = rowsByActivity.get(row.activityId);
      if (existing) existing.push(row);
      else {
        rowsByActivity.set(row.activityId, [row]);
        activityIds.push(row.activityId);
      }
    }
  }
  const body = activityIds.map((activityId) => {
    const rows = rowsByActivity.get(activityId) ?? [];
    return rows.map((row, index) => {
      const cells = row.values.map((cell) => cellMarkup(row, cell)).join("");
      const owner = index === 0
        ? `<th scope="row" class="cp-usage-activity" data-usage-activity="${escapeHtml(row.activityId)}"${
            multiField && rows.length > 1 ? ` rowspan="${rows.length}"` : ""
          }><span>${escapeHtml(row.label)}</span><small>${escapeHtml(row.activityId)}</small></th>`
        : "";
      const fieldCell = multiField
        ? `<th scope="row" class="cp-usage-field" data-usage-field-label="${escapeHtml(row.fieldId)}">${escapeHtml(activityUsageFieldLabel(row.fieldId, locale))}</th>`
        : "";
      return `<tr data-usage-row data-activity-id="${escapeHtml(row.activityId)}" data-usage-field="${escapeHtml(row.fieldId)}" data-usage-row-total="${escapeHtml(row.total ?? "")}">
        ${owner}${fieldCell}
        ${cells}
        <td class="cp-usage-total" data-usage-row-total-cell data-value="${escapeHtml(row.total ?? "")}">${escapeHtml(row.total ?? "—")}</td>
      </tr>`;
    }).join("");
  }).join("");
  const footRows = model.series.map((series) => {
    const footerCells = series.periodTotals
      .map((cell) => `<td data-usage-period-total data-period-start="${escapeHtml(cell.periodStart)}" data-value="${escapeHtml(cell.value ?? "")}" data-usage-field="${escapeHtml(series.fieldId)}">${escapeHtml(cell.value ?? "—")}</td>`)
      .join("");
    const label = multiField
      ? `${escapeHtml(text(locale, "Total", "جمع"))} · ${escapeHtml(activityUsageFieldLabel(series.fieldId, locale))}`
      : escapeHtml(text(locale, "Total", "جمع"));
    const empty = series.storedCellCount === 0
      ? `<p class="cp-usage-field-empty" data-usage-field-state="empty">${escapeHtml(text(
          locale,
          `No stored value carries ${activityUsageFieldLabel(series.fieldId, locale)} for these activities.`,
          `برای این فعالیت‌ها مقدار ذخیره‌شده‌ای برای ${activityUsageFieldLabel(series.fieldId, locale)} وجود ندارد.`,
        ))}</p>`
      : "";
    return { footerCells, label, empty, fieldId: series.fieldId, grandTotal: series.grandTotal };
  });
  const footer = footRows
    .map(
      (entry) => `<tr data-usage-total-row data-usage-field="${escapeHtml(entry.fieldId)}"><th scope="row">${entry.label}</th>${entry.footerCells}<td class="cp-usage-total" data-usage-grand-total data-value="${escapeHtml(entry.grandTotal ?? "")}">${escapeHtml(entry.grandTotal ?? "—")}</td></tr>`,
    )
    .join("");
  const fieldNotes = footRows.filter((entry) => entry.empty).map((entry) => entry.empty).join("");
  return `<div class="cp-usage-surface" ${surfaceAttrs}>
    ${heading}${controls}${renderSummary(locale, model)}
    <div class="cp-usage-table-wrap" data-usage-table>
      <table class="cp-usage-table${multiField ? " cp-usage-table-multi-field" : ""}">
        <thead><tr><th scope="col" class="cp-usage-activity">${escapeHtml(text(locale, "Activity", "فعالیت"))}</th>${
          multiField ? `<th scope="col" class="cp-usage-field">${escapeHtml(text(locale, "Field", "فیلد"))}</th>` : ""
        }${header}<th scope="col" class="cp-usage-total">${escapeHtml(text(locale, "Total", "جمع"))}</th></tr></thead>
        <tbody>${body}</tbody>
        <tfoot>${footer}</tfoot>
      </table>
    </div>
    ${fieldNotes}
  </div>`;
}

function barHeight(value: string | null, peak: string | null): number {
  if (value === null || peak === null) return 0;
  const numeric = Number.parseFloat(value);
  const maximum = Number.parseFloat(peak);
  if (!Number.isFinite(numeric) || !Number.isFinite(maximum) || maximum <= 0) return 0;
  return Math.max(2, Math.min(100, Math.round((numeric / maximum) * 100)));
}

function limitationText(locale: string, code: string): string {
  switch (code) {
    case "EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT":
      return text(
        locale,
        "Earned Value is the current progress snapshot at the Data Date; historical per-period Earned Value is not stored, so no per-period EV points are drawn.",
        "مقدار کسب‌شده، وضعیت فعلی پیشرفت در تاریخ داده است؛ مقدار کسب‌شدهٔ تاریخی هر دوره ذخیره نشده است، بنابراین نقطهٔ EV در هر دوره ترسیم نمی‌شود.",
      );
    case "PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES":
      return text(
        locale,
        "Period actual cost sums stored activity period actuals only; stored expenses are included in the Earned Value snapshot's actual cost, not in the period bars.",
        "هزینهٔ واقعی دوره فقط از مقادیر واقعی دوره فعالیت‌های ذخیره‌شده جمع می‌شود؛ هزینه‌های ذخیره‌شده در هزینهٔ واقعی وضعیت مقدار کسب‌شده لحاظ می‌شوند، نه در میله‌های دوره.",
      );
    case "PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END":
      return text(
        locale,
        "Planned value is time-phased by the shared Earned Value core at each financial period's end date.",
        "ارزش برنامه‌ای توسط هستهٔ مشترک مقدار کسب‌شده در تاریخ پایان هر دورهٔ مالی توزیع زمانی می‌شود.",
      );
    case "PERIOD_ACTUAL_COST_EXCLUDES_UNASSIGNED_PERIODS":
      return text(
        locale,
        "Actual cost stored against a period this project does not define is listed separately and is not part of the period bars.",
        "هزینهٔ واقعی ذخیره‌شده برای دوره‌ای که این پروژه تعریف نکرده است، جداگانه فهرست می‌شود و در میله‌های دوره نیست.",
      );
    default:
      return code;
  }
}

function renderFinancialSnapshot(series: EarnedValuePeriodSeries, locale: string): string {
  const snapshot = series.currentEarnedValue;
  const item = (key: string, label: string, value: string | null): string =>
    `<div data-financial-snapshot-item="${key}"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value ?? "—")}</dd></div>`;
  return `<div class="cp-financial-snapshot" data-financial-snapshot>
    <div class="cp-financial-snapshot-head">${escapeHtml(text(
      locale,
      `Current Earned Value at ${series.dataDate}`,
      `مقدار کسب‌شدهٔ فعلی در ${series.dataDate}`,
    ))} <span>${escapeHtml(series.currency)}</span></div>
    <dl>
      ${item("pv", text(locale, "Planned Value", "ارزش برنامه‌ای"), snapshot.plannedValue)}
      ${item("ev", text(locale, "Earned Value", "مقدار کسب‌شده"), snapshot.earnedValue)}
      ${item("ac", text(locale, "Actual Cost", "هزینهٔ واقعی"), snapshot.actualCost)}
      ${item("bac", text(locale, "Budget at Completion", "بودجهٔ پایان کار"), snapshot.budgetAtCompletion)}
      ${item("cv", text(locale, "Cost Variance", "انحراف هزینه"), snapshot.costVariance)}
      ${item("sv", text(locale, "Schedule Variance", "انحراف زمان‌بندی"), snapshot.scheduleVariance)}
      ${item("cpi", text(locale, "Cost Performance Index", "شاخص عملکرد هزینه"), snapshot.costPerformanceIndex)}
      ${item("spi", text(locale, "Schedule Performance Index", "شاخص عملکرد زمان‌بندی"), snapshot.schedulePerformanceIndex)}
    </dl>
  </div>`;
}

function renderFinancialPeriodSection(
  source: EarnedValuePeriodSeriesSource,
  locale: string,
): string {
  const heading = `<h4 class="cp-financial-heading">${escapeHtml(text(
    locale,
    "Financial Period Earned Value",
    "مقدار کسب‌شدهٔ دورهٔ مالی",
  ))}</h4>`;
  if (source.status === "loading" || source.status === "disabled") {
    return `<section class="cp-financial-periods" data-financial-periods data-financial-status="loading">${heading}
      <div class="cp-calendar-empty" data-financial-periods-status="loading" role="status">${escapeHtml(text(locale, "Reading financial periods and period actuals…", "در حال خواندن دوره‌های مالی و مقادیر واقعی دوره…"))}</div>
    </section>`;
  }
  if (source.status === "error") {
    const code = source.errorCode ?? "UNKNOWN";
    const message = code === "BASELINE_REQUIRED"
      ? text(locale, "No active baseline is available, so the financial-period series cannot be read.", "هیچ مبنای فعالی موجود نیست؛ بنابراین سری دورهٔ مالی خوانده نمی‌شود.")
      : text(locale, "The financial-period Earned Value series could not be read", "خواندن سری مقدار کسب‌شدهٔ دورهٔ مالی ناموفق بود");
    return `<section class="cp-financial-periods" data-financial-periods data-financial-status="error">${heading}
      <div class="cp-calendar-empty" data-financial-periods-status="error" role="alert">${escapeHtml(message)} (${escapeHtml(code)})</div>
    </section>`;
  }
  const series = source.series;
  if (!series || series.periods.length === 0) {
    return `<section class="cp-financial-periods" data-financial-periods data-financial-status="empty">${heading}
      <div class="cp-calendar-empty" data-financial-periods-status="empty">${escapeHtml(text(locale, "No financial period is stored for this project.", "هیچ دورهٔ مالی برای این پروژه ذخیره نشده است."))}</div>
    </section>`;
  }
  let peak = 0;
  for (const row of series.periods) {
    for (const value of [row.periodPlannedValue, row.periodActualCost]) {
      const numeric = Number.parseFloat(value);
      if (Number.isFinite(numeric) && numeric > peak) peak = numeric;
    }
  }
  const chart = series.periods.map((row) => {
    const title = `${row.name} (${row.startDate} – ${row.endDate})`;
    return `<div class="cp-financial-period-group" data-financial-period="${escapeHtml(row.periodId)}" title="${escapeHtml(title)}">
      <div class="cp-financial-period-bars">
        <b class="is-planned" data-financial-period-planned-value="${escapeHtml(row.periodPlannedValue)}" style="height:${barHeight(row.periodPlannedValue, String(peak))}%"></b>
        <b class="is-actual" data-financial-period-actual-cost="${escapeHtml(row.periodActualCost)}" style="height:${barHeight(row.periodActualCost, String(peak))}%"></b>
      </div>
      <em>${escapeHtml(row.name)}</em>
    </div>`;
  }).join("");
  const body = series.periods.map((row) => `<tr data-financial-period-row="${escapeHtml(row.periodId)}">
    <th scope="row">${escapeHtml(row.name)}</th>
    <td>${escapeHtml(`${row.startDate} – ${row.endDate}`)}</td>
    <td>${escapeHtml(row.status)}</td>
    <td data-financial-cell="planned-value">${escapeHtml(row.plannedValue)}</td>
    <td data-financial-cell="period-planned-value">${escapeHtml(row.periodPlannedValue)}</td>
    <td data-financial-cell="period-actual-cost">${escapeHtml(row.periodActualCost)}</td>
    <td data-financial-cell="cumulative-actual-cost">${escapeHtml(row.cumulativeActualCost)}</td>
    <td data-financial-cell="actual-activity-count">${escapeHtml(String(row.actualActivityCount))}</td>
  </tr>`).join("");
  const unassigned = series.unassignedPeriodActuals.length
    ? `<ul class="cp-financial-unassigned" data-financial-unassigned>
        ${series.unassignedPeriodActuals.map((row) => `<li data-financial-unassigned-period="${escapeHtml(row.periodId)}">${escapeHtml(text(
          locale,
          `${row.periodId}: ${row.periodActualCost} across ${row.activityCount} activity(ies) is stored against a period this project does not define.`,
          `${row.periodId}: ${row.periodActualCost} برای ${row.activityCount} فعالیت در دوره‌ای ذخیره شده که این پروژه تعریف نکرده است.`,
        ))}</li>`).join("")}
      </ul>`
    : "";
  const limitations = series.limitations.length
    ? `<ul class="cp-financial-limitations" data-financial-limitations>
        ${series.limitations.map((code) => `<li data-financial-limitation="${escapeHtml(code)}">${escapeHtml(limitationText(locale, code))}</li>`).join("")}
      </ul>`
    : "";
  return `<section class="cp-financial-periods" data-financial-periods data-financial-status="loaded">
    ${heading}
    <p class="cp-usage-source" data-financial-periods-source>${escapeHtml(text(
      locale,
      `Baseline ${series.baselineId} · ${series.currency} · Data Date ${series.dataDate} · ${series.periods.length} stored period(s)`,
      `مبنای ${series.baselineId} · ${series.currency} · تاریخ داده ${series.dataDate} · ${series.periods.length} دورهٔ ذخیره‌شده`,
    ))}</p>
    <div class="cp-financial-period-chart" data-financial-period-chart role="img" aria-label="${escapeHtml(text(locale, "Planned value and actual cost by financial period", "ارزش برنامه‌ای و هزینهٔ واقعی به تفکیک دورهٔ مالی"))}">${chart}</div>
    <ul class="cp-financial-period-legend" data-financial-period-legend>
      <li><i class="cp-financial-swatch is-planned" aria-hidden="true"></i>${escapeHtml(text(locale, "Planned Value (period)", "ارزش برنامه‌ای (دوره)"))}</li>
      <li><i class="cp-financial-swatch is-actual" aria-hidden="true"></i>${escapeHtml(text(locale, "Actual Cost (period)", "هزینهٔ واقعی (دوره)"))}</li>
    </ul>
    <div class="cp-usage-table-wrap" data-financial-period-table>
      <table class="cp-usage-table">
        <thead><tr>
          <th scope="col">${escapeHtml(text(locale, "Period", "دوره"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Dates", "تاریخ‌ها"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Status", "وضعیت"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Planned Value (cumulative)", "ارزش برنامه‌ای (تجمعی)"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Planned Value (period)", "ارزش برنامه‌ای (دوره)"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Actual Cost (period)", "هزینهٔ واقعی (دوره)"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Actual Cost (cumulative)", "هزینهٔ واقعی (تجمعی)"))}</th>
          <th scope="col">${escapeHtml(text(locale, "Activities", "فعالیت‌ها"))}</th>
        </tr></thead>
        <tbody>${body}</tbody>
        <tfoot><tr data-financial-totals>
          <th scope="row">${escapeHtml(text(locale, "Stored period actual cost", "هزینهٔ واقعی دوره‌های ذخیره‌شده"))}</th>
          <td colspan="6"></td>
          <td data-financial-cell="stored-period-actual-total">${escapeHtml(series.totals.storedPeriodActualCost)}</td>
        </tr></tfoot>
      </table>
    </div>
    ${unassigned}
    ${renderFinancialSnapshot(series, locale)}
    ${limitations}
  </section>`;
}

function renderProfile(options: ActivityUsageRenderOptions, model: ActivityUsageSpreadsheetModel): string {
  const { locale } = options;
  const heading = `<h3 id="cp-usage-heading">${escapeHtml(text(locale, "Activity Usage Profile", "نیم‌رخ مصرف فعالیت"))}</h3>`;
  const controls = renderControls(locale, "profile", options.prefs, model.storedPeriodCount);
  const profileOptions = options.profileOptions ?? PROFILE_OPTIONS_DEFAULTS;
  const financial = profileOptions.financialPeriods
    ? renderFinancialPeriodSection(options.periodSeries ?? DISABLED_EVM_PERIOD_SERIES, locale)
    : "";
  if (model.storedPeriodCount === 0) {
    return `<div class="cp-usage-surface" data-usage-view="profile" data-usage-metric="${model.metric}" data-usage-scope="${model.scope}">
      ${heading}${controls}
      <div class="cp-calendar-empty" data-usage-status="empty" data-usage-empty>${escapeHtml(text(locale, "No assignment period is stored for this project, so the Activity Usage Profile has no bars to draw.", "برای این پروژه دورهٔ تخصیصی ذخیره نشده است؛ بنابراین نیم‌رخ مصرف فعالیت میله‌ای برای ترسیم ندارد."))}</div>
      ${financial}
    </div>`;
  }
  if (!model.rows.length) {
    return `<div class="cp-usage-surface" data-usage-view="profile" data-usage-metric="${model.metric}" data-usage-scope="${model.scope}">
      ${heading}${controls}${renderSummary(locale, model)}
      <div class="cp-calendar-empty" data-usage-status="scope-empty" data-usage-scope-empty>${escapeHtml(text(locale, "No stored assignment period belongs to the selected activities.", "هیچ دورهٔ تخصیص ذخیره‌شده‌ای به فعالیت‌های انتخاب‌شده تعلق ندارد."))}</div>
      ${financial}
    </div>`;
  }
  const profile = buildActivityUsageProfile(model);
  const metricLabel = model.metric === "units" ? text(locale, "Units", "واحدها") : text(locale, "Cost", "هزینه");
  const chartClass = profileChartClassName("cp-usage-profile-chart", profileOptions);
  const chartStyle = profileChartBackground(profileOptions);
  const bars = profile.points.map((point) => {
    const height = barHeight(point.value, profile.peak);
    return `<div class="cp-usage-profile-bar" data-usage-profile-bar data-period-start="${escapeHtml(point.periodStart)}" data-value="${escapeHtml(point.value ?? "")}" title="${escapeHtml(`${point.periodStart}: ${point.value ?? "—"} ${metricLabel}`)}">
      <span class="cp-usage-bar-value">${escapeHtml(point.value ?? "—")}</span>
      <b style="height:${height}%"></b>
      <em>${escapeHtml(periodLabel(point.periodStart))}</em>
    </div>`;
  }).join("");
  return `<div class="cp-usage-surface" data-usage-view="profile" data-usage-metric="${model.metric}" data-usage-scope="${model.scope}">
    ${heading}${controls}${renderSummary(locale, model)}
    <p class="cp-usage-profile-summary" data-usage-profile-summary>${escapeHtml(text(
      locale,
      `${metricLabel}: total ${profile.total ?? "—"} · peak ${profile.peak ?? "—"} over ${profile.points.length} period(s)`,
      `${metricLabel}: جمع ${profile.total ?? "—"} · اوج ${profile.peak ?? "—"} در ${profile.points.length} دوره`,
    ))}</p>
    <div class="${chartClass}" data-usage-profile-chart${chartStyle ? ` style="${chartStyle}"` : ""} role="img" aria-label="${escapeHtml(text(locale, "Stored values by period", "مقادیر ذخیره‌شده به تفکیک دوره"))}">${bars}</div>
    ${profileOptions.showLegend ? renderProfileLegend("activity-usage", locale, model.metric) : ""}
    ${financial}
  </div>`;
}

/** Renders one usage surface; both views read the same persisted period rows. */
export function renderActivityUsage(options: ActivityUsageRenderOptions): string {
  const status = renderStatus(options, options.view);
  if (status) return status;
  // The profile keeps the Data tab's single Cost/Units series (:19128-19129);
  // the spreadsheet follows the Selected Options list (:19781-19794), which the
  // caller reads from storage and which defaults to the two stored budget fields.
  const model = buildActivityUsageSpreadsheet({
    periods: options.source.periods,
    activities: options.activities,
    metric: options.prefs.metric,
    scope: options.prefs.scope,
    selectedIds: options.selectedIds,
    fields: options.view === "spreadsheet" ? options.fields : undefined,
    spreadsheetOptions: options.view === "spreadsheet" ? options.spreadsheetOptions : undefined,
  });
  return options.view === "spreadsheet"
    ? renderSpreadsheet(options, model)
    : renderProfile(options, model);
}
