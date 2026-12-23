/**
 * Browser-local presentation model for the activity table and Gantt chart.
 *
 * These values only change appearance. They never participate in scheduling,
 * never rewrite start/finish/progress facts and never travel through the
 * schedule data contracts. The model is stored in the same project layout
 * metadata the field layout uses so a reload and another browser session show
 * the same saved presentation.
 */
import type { WorkspaceActivityRow, WorkspaceCalendarMode } from "./workspace-model.js";
import {
  EMPTY_ACTIVITY_FILTERS,
  normalizeActivityFilterState,
  type ActivityFilterState,
} from "./workspace-activity-filters.js";
// Help v26, printed page 54 of 68 (corpus 13618-13640) makes the interval that decides which
// future-period buckets are editable a user preference. The bucket vocabulary already lives in
// future-buckets.ts, which imports nothing, so the preference reuses it instead of restating it.
import {
  DEFAULT_BUCKET_INTERVAL,
  FUTURE_BUCKET_TIMESCALES,
  type FutureBucketTimescale,
} from "./future-buckets.js";

export const GANTT_BAR_KINDS = ["task", "critical", "summary", "milestone", "progress", "actual", "baseline"] as const;
export type GanttBarKind = (typeof GANTT_BAR_KINDS)[number];

export const GANTT_BAR_SHAPES = ["bar", "line", "triangle-up", "triangle-down", "diamond", "circle", "none"] as const;
export type GanttBarShape = (typeof GANTT_BAR_SHAPES)[number];

export const GANTT_BAR_PATTERNS = ["solid", "striped", "hatched", "outline"] as const;
export type GanttBarPattern = (typeof GANTT_BAR_PATTERNS)[number];

export type GanttBarRow = 1 | 2 | 3;

export const GANTT_BAR_FILTERS = ["all", "task", "critical", "noncritical", "milestone", "summary", "in-progress", "completed", "not-started"] as const;
export type GanttBarFilter = (typeof GANTT_BAR_FILTERS)[number];

export const GANTT_LABEL_FIELDS = ["none", "activity-id", "activity-name", "finish-id-name", "duration", "progress"] as const;
export type GanttBarLabelField = (typeof GANTT_LABEL_FIELDS)[number];

export const GANTT_LABEL_POSITIONS = ["inside-left", "inside-center", "inside-right", "above", "below", "right"] as const;
export type GanttBarLabelPosition = (typeof GANTT_LABEL_POSITIONS)[number];

export const TABLE_FONT_FAMILIES = ["system", "segoe", "cairo", "tahoma", "consolas"] as const;
export type TableFontFamily = (typeof TABLE_FONT_FAMILIES)[number];

export type GanttBarStyle = {
  visible: boolean;
  filter: GanttBarFilter;
  row: GanttBarRow;
  /** Height in CSS pixels inside the activity row. */
  height: number;
  startShape: GanttBarShape;
  bodyShape: GanttBarShape;
  finishShape: GanttBarShape;
  startColor: string;
  bodyColor: string;
  finishColor: string;
  borderColor: string;
  /** Bar Styles > pattern of the body (Help v26 p.13 step 6, the second field). */
  pattern: GanttBarPattern;
  /** Bar Styles > pattern of the Start Endpoint (Help v26 p.13 step 6, the first field). */
  startPattern: GanttBarPattern;
  /** Bar Styles > pattern of the Finish Endpoint (Help v26 p.13 step 6, the end field). */
  finishPattern: GanttBarPattern;
  labelField: GanttBarLabelField;
  labelPosition: GanttBarLabelPosition;
  /** Bar Settings > "Calendar nonwork time": neck the bar at nonwork weeks. */
  necking: boolean;
  /**
   * Bar Settings > "Show bar when collapsed": draw this bar on a collapsed
   * WBS/grouping band using the band's derived start and finish.
   */
  showWhenCollapsed: boolean;
  /**
   * Bar Settings > "Show bar for grouping bands": draw this bar as a summary
   * bar only, spanning the derived dates of a WBS/grouping band.
   */
  showForGroupingBands: boolean;
};

export type GanttSightLines = {
  /** Horizontal lines immediately above every summary (WBS) band. */
  beforeSummaries: boolean;
  /** Horizontal line interval in rows; 0 hides the minor horizontal lines. */
  rowInterval: number;
  /** Vertical lines at every tick of the visible timescale, in addition to periods. */
  minorVertical: boolean;
};

export type GanttLegend = {
  visible: boolean;
  position: "top" | "bottom";
};

export type GanttDataDateLine = {
  visible: boolean;
  style: "solid" | "dashed" | "dotted";
  /** Thickness in pixels, 1..10. Only a solid line supports more than 1. */
  thickness: number;
  color: string;
};

export type GanttProgressLine = {
  /**
   * Completion-percentage point line: joins the persisted progress point of
   * every drawn bar. Ahead/behind interpretation additionally needs the
   * project Data Date, which is drawn separately when one exists.
   */
  visible: boolean;
  color: string;
  thickness: number;
};

export type GanttChartSettings = {
  showBarLabels: boolean;
  labelFontSize: number;
  labelColor: string;
  /**
   * Shade calendar non-working days behind the bars. This is a display switch:
   * it never changes the calendar, the snapshot or any schedule date. The
   * per-bar "Calendar nonwork time" setting remains the separate necking
   * option documented for a bar's Bar Settings.
   */
  showCalendarNonWorkingTime: boolean;
  sightLines: GanttSightLines;
  legend: GanttLegend;
  dataDateLine: GanttDataDateLine;
  progressLine: GanttProgressLine;
};

export type TablePresentation = {
  fontFamily: TableFontFamily;
  fontSize: number;
  textColor: string;
  backgroundColor: string;
  /** Fixed height, or the previous height when the mode is "keep". */
  rowHeight: number;
  rowHeightMode: "keep" | "fixed" | "content";
  showIcons: boolean;
  lineNumbers: boolean;
};

export type GanttBarStyleSet = Record<GanttBarKind, GanttBarStyle>;

export const GANTT_TIMESCALE_LINES = [2, 3] as const;
export type GanttTimescaleLines = (typeof GANTT_TIMESCALE_LINES)[number];

export const GANTT_TIMESCALE_FORMATS = ["primary", "ordinal"] as const;
export type GanttTimescaleFormat = (typeof GANTT_TIMESCALE_FORMATS)[number];

export const GANTT_TIMESCALE_TYPES = ["calendar", "week-of-year"] as const;
export type GanttTimescaleType = (typeof GANTT_TIMESCALE_TYPES)[number];

/** Date intervals documented for the Timescale dialog that this runtime can render. */
export const GANTT_TIMESCALE_INTERVALS = ["year-quarter", "year-month", "quarter-month", "month-week", "week-day"] as const;
export type GanttTimescaleInterval = (typeof GANTT_TIMESCALE_INTERVALS)[number];

export const GANTT_ORDINAL_INTERVALS = ["day", "week", "month", "quarter", "year"] as const;
export type GanttOrdinalInterval = (typeof GANTT_ORDINAL_INTERVALS)[number];

export type GanttTimescale = {
  /** Number of header rows: two (period plus ticks) or three (year, period, ticks). */
  lines: GanttTimescaleLines;
  dateFormat: GanttTimescaleFormat;
  type: GanttTimescaleType;
  interval: GanttTimescaleInterval;
  /** ISO date the ordinal numbering starts from; null uses the chart's first date. */
  ordinalStart: string | null;
  ordinalInterval: GanttOrdinalInterval;
  /** Timescale header font size and colours; the grid itself is unchanged. */
  fontSize: number;
  textColor: string;
  backgroundColor: string;
};

export type WbsBandLabels = {
  /** Show the grouping field title ("WBS") at the start of the band. */
  title: boolean;
  /** Show the WBS code in the hierarchy cell. */
  code: boolean;
  /** Show the WBS name in the name column. */
  name: boolean;
};

/**
 * The information types View > Chart Box Template offers for a WBS chart box
 * (Help v26 p.129: "To change the displayed information, choose View, Chart Box
 * Template, then an information type"). Every entry reads a field the WBS core
 * already returns, so a template can never ask for data the product does not have.
 */
export const WBS_CHART_BOX_FIELDS = ["code", "name", "activities", "sequence", "revision"] as const;
export type WbsChartBoxField = (typeof WBS_CHART_BOX_FIELDS)[number];

/**
 * Help v26, "Chart Box Template dialog box" (engineering-v26/pages.txt:29786-29795,
 * PDF p.555 / printed p.34 of 187) gives every element in the box a Field Name, a
 * Width and a Height, states that "Total Width: The total width of all data elements
 * included in the box", and offers Add / Delete / Shift Up / Shift Down over the list.
 * So the box is an ordered list of sized elements, not a set of ticks: the size a row
 * carries is what the chart paints, and the order the rows are shifted into is what
 * "Sample Box: Shows the data elements selected for the box, in the order in which
 * they will appear in the box" promises the user.
 */
export type WbsChartBoxSize = { width: number; height: number };

/** The dialog accepts a size in CSS pixels per element; these are the honest bounds. */
export const CHART_BOX_WIDTH_LIMITS = { min: 40, max: 400 } as const;
export const CHART_BOX_HEIGHT_LIMITS = { min: 10, max: 60 } as const;

/**
 * Starting sizes per element, taken from what the chart paints today: the code line is
 * short, the name line is the widest, and the count/sequence/revision lines are small
 * text at the band's own line height.
 */
export const DEFAULT_CHART_BOX_SIZES: Record<WbsChartBoxField, WbsChartBoxSize> = {
  code: { width: 92, height: 14 },
  name: { width: 184, height: 16 },
  activities: { width: 104, height: 14 },
  sequence: { width: 80, height: 14 },
  revision: { width: 72, height: 14 },
};

export function cloneChartBoxSizes(sizes: Record<WbsChartBoxField, WbsChartBoxSize>): Record<WbsChartBoxField, WbsChartBoxSize> {
  return Object.fromEntries(
    WBS_CHART_BOX_FIELDS.map((field) => [field, { ...sizes[field] }]),
  ) as Record<WbsChartBoxField, WbsChartBoxSize>;
}

/** Help's "Total Width" row: the sum of the Width column over the elements in the box. */
export function chartBoxTotalWidth(
  template: readonly WbsChartBoxField[],
  sizes: Record<WbsChartBoxField, WbsChartBoxSize>,
): number {
  return template.reduce((total, field) => total + (sizes[field]?.width ?? 0), 0);
}

/**
 * The width a painted box needs for its widest element. Help's Total Width is the sum of the
 * Width column (pages.txt:29791) and is what the dialog reports, while CUBI stacks the elements
 * one under another inside the box — so the box is as wide as its widest line, not as wide as
 * their sum. Keeping the two numbers apart is what stops the preview from inventing a layout the
 * chart never draws.
 */
export function chartBoxBoxWidth(
  template: readonly WbsChartBoxField[],
  sizes: Record<WbsChartBoxField, WbsChartBoxSize>,
): number {
  return template.reduce((widest, field) => Math.max(widest, sizes[field]?.width ?? 0), 0);
}

export type WbsPresentation = {
  /** One colour per WBS depth, level 1 first. The last entry applies to deeper levels. */
  levelColors: string[];
  /** Band typeface, independent of the activity table font. */
  fontFamily: TableFontFamily;
  /** Band font size in CSS pixels. */
  fontSize: number;
  /** "auto" keeps the readable per-level ink; "custom" uses textColor. */
  inkMode: "auto" | "custom";
  textColor: string;
  /** Minimum band row height in CSS pixels. */
  rowHeight: number;
  labels: WbsBandLabels;
  /** Chart View > Chart Font and Colors > Back Color: the chart surface behind the boxes. */
  chartBackColor: string;
  /** Chart View > Chart Font and Colors > Box Color: the fill of each WBS chart box. */
  chartBoxColor: string;
  /** Chart View > Chart Box Template: the information types drawn in a box, in order. */
  chartBoxTemplate: WbsChartBoxField[];
  /** Help's Width/Height column, one entry per information type. */
  chartBoxSizes: Record<WbsChartBoxField, WbsChartBoxSize>;
};

export type ChromeVisibility = {
  titleBar: boolean;
  menuBar: boolean;
  statusBar: boolean;
  toolRails: boolean;
};

/**
 * Time units the reference product offers in Edit > User Preferences >
 * Time Units. The stored vocabulary is the one the scheduling core persists
 * (`working-hour` / `working-day` in activity_master.duration_unit); week,
 * month and year are display units that require calendar time-period factors.
 */
export const TIME_UNITS = ["hour", "day", "week", "month", "year"] as const;
export type TimeUnit = (typeof TIME_UNITS)[number];

/** One "Units Format" / "Durations Format" block of the Time Units tab. */
export type TimeUnitFormat = {
  unit: TimeUnit;
  /** Show the remainder in the next smaller unit (1w 3d). */
  subUnit: boolean;
  /** Decimal digits for the value; the reference allows 0-4. */
  decimals: number;
  /** Print the unit abbreviation after the value. */
  showLabel: boolean;
};

/** Date order for every displayed date (Dates tab > Date Format). */
export const DATE_ORDERS = ["year-first", "day-first", "month-first"] as const;
export type DateOrder = (typeof DATE_ORDERS)[number];

/** Dates tab > Time: whether and how a time-of-day is printed. */
export const TIME_DISPLAYS = ["none", "am-pm", "24h"] as const;
export type TimeDisplay = (typeof TIME_DISPLAYS)[number];

/** Dates tab > Options > Separator: the characters the reference offers. */
export const DATE_SEPARATORS = ["-", "/", ".", ",", " "] as const;

/**
 * Time Units tab > Units/Time Format. The reference offers the two forms only;
 * a value can be shown as a percentage when the data states the full-time base.
 */
export const UNITS_TIME_DISPLAYS = ["percent", "units-duration"] as const;
export type UnitsTimeDisplay = (typeof UNITS_TIME_DISPLAYS)[number];

/**
 * Edit > User Preferences > Application: "Specify how to display code values".
 * The reference offers the stored code value or its description, and applies the
 * choice to every window that prints a user-defined code.
 */
export const CODE_DISPLAYS = ["value", "description"] as const;
export type CodeDisplay = (typeof CODE_DISPLAYS)[number];

/**
 * Edit > User Preferences values that change how numbers and dates read on
 * screen. They never convert stored data: a cost keeps its ledger currency and
 * a duration keeps its stored unit unless the project's own calendar supplies
 * the factors needed to restate it.
 */
export type DisplayFormats = {
  /** Units Format: work, resource availability and unit-typed columns. */
  units: TimeUnitFormat;
  /** Durations Format: activity duration columns and bar duration labels. */
  durations: TimeUnitFormat;
  /** Units/Time Format: percentage or units per duration. */
  unitsTime: UnitsTimeDisplay;
  /** Dates tab > Date Format order. */
  dateOrder: DateOrder;
  /** Dates tab > Time. */
  timeDisplay: TimeDisplay;
  /** Dates tab > Options > Month name. */
  monthName: boolean;
  /** Dates tab > Options > 4-digit year. */
  fourDigitYear: boolean;
  /** Dates tab > Options > Leading zeroes. */
  leadingZeroes: boolean;
  /** Dates tab > Options > Separator between day, month and year. */
  separator: string;
  /** Dates tab > Options > Show minutes. */
  showMinutes: boolean;
  /** Currency tab: ISO-4217 code of the view currency, or "" for none. */
  currency: string;
  /** Application tab > Specify how to display code values. */
  codeDisplay: CodeDisplay;
  /** Currency tab > Show Currency Symbol. */
  showCurrencySymbol: boolean;
  /** Currency tab > Show Decimal Digits. */
  showCurrencyDecimals: boolean;
  /**
   * ADM-004c: the administrator's five time-period abbreviations (Help ch.14 printed
   * p.173: "For each time period increment, specify the abbreviation you want to use
   * when displaying time unit values"). Empty or absent means the built-in labels.
   */
  timeAbbreviations?: Partial<Record<TimeUnit, string>>;
};

export type WorkspacePresentation = {
  table: TablePresentation;
  /** V26 View menu: show or hide the desktop chrome bars and tool rails. */
  chrome: ChromeVisibility;
  bars: GanttBarStyleSet;
  timescale: GanttTimescale;
  wbs: WbsPresentation;
  gantt: GanttChartSettings;
  /** Edit > User Preferences: Time Units, Dates and Currency display settings. */
  formats: DisplayFormats;
  /**
   * Edit > User Preferences > Resource Analysis tab: Help's "Interval for time-distributed
   * resource calculations", the minimum bucket granularity the future-period grid allows.
   */
  resourceAnalysis: ResourceAnalysisSettings;
  /** Saved activity filters and the currently applied filter. */
  filters: ActivityFilterState;
};

/**
 * The User Preferences > Resource Analysis setting Help prints at corpus 13625-13628:
 * "your user preference setting for 'Interval for time-distributed resource calculations'
 * (User Preferences, Resource Analysis tab) determines the minimum timescale interval in
 * which you can enter or edit data ... if you display daily timescale intervals, the buckets
 * are not editable" (printed page 54 of 68, PDF 248-249).
 */
export type ResourceAnalysisSettings = {
  interval: FutureBucketTimescale;
};

/** CUBI's unset state, the same value `resources.future_periods` documents as its default. */
export const DEFAULT_RESOURCE_ANALYSIS: ResourceAnalysisSettings = {
  interval: DEFAULT_BUCKET_INTERVAL,
};

/** The interval words the tab offers: the bucket vocabulary itself, finest to coarsest. */
export const RESOURCE_ANALYSIS_INTERVALS: readonly FutureBucketTimescale[] = FUTURE_BUCKET_TIMESCALES;

export function normalizeResourceAnalysis(value: unknown): ResourceAnalysisSettings {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  return { interval: oneOf(RESOURCE_ANALYSIS_INTERVALS, input.interval, DEFAULT_RESOURCE_ANALYSIS.interval) };
}

export type GanttBarFacts = {
  critical: boolean;
  milestone: boolean;
  summary: boolean;
  status: string;
  progress: number;
  hasActual: boolean;
  hasBaseline: boolean;
};

export const DEFAULT_CHROME: ChromeVisibility = {
  titleBar: true,
  menuBar: true,
  statusBar: true,
  toolRails: true,
};

const DEFAULT_TABLE: TablePresentation = {
  fontFamily: "tahoma",
  fontSize: 11,
  textColor: "#000000",
  backgroundColor: "#ffffff",
  // The reference activity grid uses 18px leaf rows; WBS bands stay legible
  // through their bold level ink rather than a taller uniform row.
  rowHeight: 18,
  rowHeightMode: "fixed",
  showIcons: true,
  lineNumbers: false,
};

/**
 * WBS band palette taken from the reference desktop schedule: saturated blue,
 * light green and yellow for the first three levels, then light tints that keep
 * black text readable. The band fills every column of the row and the same
 * colour draws the level spine in the hierarchy gutter.
 */
export const DEFAULT_WBS_LEVEL_COLORS = [
  "#0000ff",
  "#80ff80",
  "#ffff00",
  "#ffb3b3",
  "#b3d9ff",
  "#d9b3ff",
] as const;

/** Per-level text ink matching the reference (yellow on blue, black, blue). */
export const DEFAULT_WBS_LEVEL_INKS = [
  "#ffff00",
  "#000000",
  "#0000ff",
  "#000000",
  "#000000",
  "#000000",
] as const;

export const MAX_WBS_LEVELS = DEFAULT_WBS_LEVEL_COLORS.length;

const DEFAULT_WBS: WbsPresentation = {
  levelColors: [...DEFAULT_WBS_LEVEL_COLORS],
  fontFamily: "tahoma",
  fontSize: 11,
  inkMode: "auto",
  textColor: "#000000",
  rowHeight: 22,
  labels: { title: false, code: true, name: true },
  // Chart View defaults to what the surface already painted: a plain canvas, a
  // white box, and the code, name and record facts the WBS core returns.
  chartBackColor: "#ffffff",
  chartBoxColor: "#ffffff",
  chartBoxTemplate: [...WBS_CHART_BOX_FIELDS].filter((field) => field !== "activities"),
  chartBoxSizes: cloneChartBoxSizes(DEFAULT_CHART_BOX_SIZES),
};

const DEFAULT_TIMESCALE: GanttTimescale = {
  lines: 2,
  dateFormat: "primary",
  type: "calendar",
  interval: "quarter-month",
  ordinalStart: null,
  ordinalInterval: "week",
  fontSize: 11,
  textColor: "#000000",
  backgroundColor: "#f0f0f0",
};

function bar(style: Partial<GanttBarStyle> & Pick<GanttBarStyle, "bodyColor">): GanttBarStyle {
  return {
    visible: true,
    filter: "all",
    row: 1,
    height: 14,
    startShape: "none",
    bodyShape: "bar",
    finishShape: "none",
    startColor: style.bodyColor,
    finishColor: style.bodyColor,
    borderColor: style.bodyColor,
    pattern: "solid",
    startPattern: "solid",
    finishPattern: "solid",
    labelField: "none",
    labelPosition: "right",
    necking: true,
    showWhenCollapsed: false,
    showForGroupingBands: false,
    ...style,
  };
}

const DEFAULT_GANTT: GanttChartSettings = {
  showBarLabels: true,
  labelFontSize: 10,
  labelColor: "#000000",
  showCalendarNonWorkingTime: true,
  sightLines: { beforeSummaries: false, rowInterval: 0, minorVertical: false },
  legend: { visible: false, position: "bottom" },
  dataDateLine: { visible: true, style: "solid", thickness: 1, color: "#c00000" },
  progressLine: { visible: false, color: "#7030a0", thickness: 1 },
};

/**
 * Defaults that reproduce the values this runtime already printed: ISO
 * year-first dates, no unit label, two decimal places with trailing zeros
 * trimmed and no currency symbol. Changing a preference is what alters the
 * grid, not the presence of the preference.
 */
export const DEFAULT_FORMATS: DisplayFormats = {
  units: { unit: "day", subUnit: false, decimals: 2, showLabel: false },
  durations: { unit: "day", subUnit: false, decimals: 2, showLabel: false },
  unitsTime: "units-duration",
  dateOrder: "year-first",
  timeDisplay: "none",
  monthName: false,
  fourDigitYear: true,
  leadingZeroes: true,
  separator: "-",
  showMinutes: true,
  currency: "",
  showCurrencySymbol: false,
  showCurrencyDecimals: true,
  codeDisplay: "value",
  timeAbbreviations: {},
};

export const DEFAULT_PRESENTATION: WorkspacePresentation = {
  table: { ...DEFAULT_TABLE },
  chrome: { ...DEFAULT_CHROME },
  filters: EMPTY_ACTIVITY_FILTERS,
  timescale: { ...DEFAULT_TIMESCALE },
  wbs: {
    ...DEFAULT_WBS,
    levelColors: [...DEFAULT_WBS_LEVEL_COLORS],
    labels: { ...DEFAULT_WBS.labels },
    chartBoxTemplate: [...DEFAULT_WBS.chartBoxTemplate],
    chartBoxSizes: cloneChartBoxSizes(DEFAULT_WBS.chartBoxSizes),
  },
  formats: {
    ...DEFAULT_FORMATS,
    units: { ...DEFAULT_FORMATS.units },
    durations: { ...DEFAULT_FORMATS.durations },
    timeAbbreviations: {},
  },
  resourceAnalysis: { ...DEFAULT_RESOURCE_ANALYSIS },
  gantt: {
    ...DEFAULT_GANTT,
    sightLines: { ...DEFAULT_GANTT.sightLines },
    legend: { ...DEFAULT_GANTT.legend },
    dataDateLine: { ...DEFAULT_GANTT.dataDateLine },
    progressLine: { ...DEFAULT_GANTT.progressLine },
  },
  bars: {
    // P6 desktop defaults: blue task bars, red critical bars, black summary and
    // milestone markers, green actuals and a grey baseline line. Every bar uses
    // a square 1px black border so the timetable keeps the reference outline.
    // The reference prints "Finish, Activity ID, Activity Name" to the right of
    // every bar, and draws the milestone as a black down triangle.
    task: bar({ bodyColor: "#0000ff", borderColor: "#000000", filter: "task", height: 9, labelField: "finish-id-name" }),
    critical: bar({ bodyColor: "#ff0000", borderColor: "#000000", filter: "critical", height: 9, labelField: "finish-id-name" }),
    summary: bar({ bodyColor: "#000000", borderColor: "#000000", filter: "summary", height: 5, startShape: "triangle-down", finishShape: "triangle-down", labelField: "finish-id-name", showForGroupingBands: true }),
    milestone: bar({ bodyColor: "#000000", borderColor: "#000000", filter: "milestone", bodyShape: "triangle-down", height: 9, labelField: "finish-id-name" }),
    progress: bar({ bodyColor: "#17365d", borderColor: "#17365d", filter: "all", height: 4 }),
    actual: bar({ bodyColor: "#008000", borderColor: "#004d00", filter: "all", row: 2, height: 4 }),
    baseline: bar({ bodyColor: "#808080", borderColor: "#808080", filter: "all", row: 3, height: 3, bodyShape: "line" }),
  },
};

const HEX_COLOR = /^#[0-9a-f]{6}$/i;

export function isHexColor(value: unknown): value is string {
  return typeof value === "string" && HEX_COLOR.test(value);
}

function color(value: unknown, fallback: string): string {
  if (isHexColor(value)) return value.toLowerCase();
  if (typeof value === "string") {
    const short = /^#([0-9a-f])([0-9a-f])([0-9a-f])$/i.exec(value.trim());
    if (short) return `#${short[1]}${short[1]}${short[2]}${short[2]}${short[3]}${short[3]}`.toLowerCase();
  }
  return fallback;
}

function clampInteger(value: unknown, min: number, max: number, fallback: number): number {
  const number = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(number)) return fallback;
  return Math.min(max, Math.max(min, Math.round(number)));
}

function oneOf<T extends string>(values: readonly T[], value: unknown, fallback: T): T {
  return typeof value === "string" && (values as readonly string[]).includes(value) ? value as T : fallback;
}

function boolean(value: unknown, fallback: boolean): boolean {
  return typeof value === "boolean" ? value : fallback;
}

export function normalizeBarStyle(value: unknown, fallback: GanttBarStyle): GanttBarStyle {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const row = clampInteger(input.row, 1, 3, fallback.row) as GanttBarRow;
  return {
    visible: boolean(input.visible, fallback.visible),
    filter: oneOf(GANTT_BAR_FILTERS, input.filter, fallback.filter),
    row,
    height: clampInteger(input.height, 3, 24, fallback.height),
    startShape: oneOf(GANTT_BAR_SHAPES, input.startShape, fallback.startShape),
    bodyShape: oneOf(GANTT_BAR_SHAPES, input.bodyShape, fallback.bodyShape),
    finishShape: oneOf(GANTT_BAR_SHAPES, input.finishShape, fallback.finishShape),
    startColor: color(input.startColor, fallback.startColor),
    bodyColor: color(input.bodyColor, fallback.bodyColor),
    finishColor: color(input.finishColor, fallback.finishColor),
    borderColor: color(input.borderColor, fallback.borderColor),
    pattern: oneOf(GANTT_BAR_PATTERNS, input.pattern, fallback.pattern),
    startPattern: oneOf(GANTT_BAR_PATTERNS, input.startPattern, fallback.startPattern),
    finishPattern: oneOf(GANTT_BAR_PATTERNS, input.finishPattern, fallback.finishPattern),
    labelField: oneOf(GANTT_LABEL_FIELDS, input.labelField, fallback.labelField),
    labelPosition: oneOf(GANTT_LABEL_POSITIONS, input.labelPosition, fallback.labelPosition),
    necking: boolean(input.necking, fallback.necking),
    showWhenCollapsed: boolean(input.showWhenCollapsed, fallback.showWhenCollapsed),
    showForGroupingBands: boolean(input.showForGroupingBands, fallback.showForGroupingBands),
  };
}

export function normalizeGanttSettings(
  value: unknown,
  fallback: GanttChartSettings = DEFAULT_GANTT,
): GanttChartSettings {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const sight = input.sightLines && typeof input.sightLines === "object" ? input.sightLines as Record<string, unknown> : {};
  const legend = input.legend && typeof input.legend === "object" ? input.legend as Record<string, unknown> : {};
  const dataDate = input.dataDateLine && typeof input.dataDateLine === "object" ? input.dataDateLine as Record<string, unknown> : {};
  const progress = input.progressLine && typeof input.progressLine === "object" ? input.progressLine as Record<string, unknown> : {};
  const lineThickness = (raw: unknown, base: number): number => clampInteger(raw, 1, 10, base);
  return {
    showBarLabels: boolean(input.showBarLabels, fallback.showBarLabels),
    labelFontSize: clampInteger(input.labelFontSize, 8, 16, fallback.labelFontSize),
    labelColor: color(input.labelColor, fallback.labelColor),
    showCalendarNonWorkingTime: boolean(input.showCalendarNonWorkingTime, fallback.showCalendarNonWorkingTime),
    sightLines: {
      beforeSummaries: boolean(sight.beforeSummaries, fallback.sightLines.beforeSummaries),
      rowInterval: clampInteger(sight.rowInterval, 0, 10, fallback.sightLines.rowInterval),
      minorVertical: boolean(sight.minorVertical, fallback.sightLines.minorVertical),
    },
    legend: {
      visible: boolean(legend.visible, fallback.legend.visible),
      position: legend.position === "top" ? "top" : legend.position === "bottom" ? "bottom" : fallback.legend.position,
    },
    dataDateLine: {
      visible: boolean(dataDate.visible, fallback.dataDateLine.visible),
      style: oneOf(["solid", "dashed", "dotted"] as const, dataDate.style, fallback.dataDateLine.style),
      thickness: lineThickness(dataDate.thickness, fallback.dataDateLine.thickness),
      color: color(dataDate.color, fallback.dataDateLine.color),
    },
    progressLine: {
      visible: boolean(progress.visible, fallback.progressLine.visible),
      color: color(progress.color, fallback.progressLine.color),
      thickness: lineThickness(progress.thickness, fallback.progressLine.thickness),
    },
  };
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export function isIsoDate(value: unknown): value is string {
  return typeof value === "string" && ISO_DATE.test(value) && Number.isFinite(Date.parse(`${value}T00:00:00Z`));
}

export function normalizeTimescale(value: unknown, fallback: GanttTimescale = DEFAULT_TIMESCALE): GanttTimescale {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  return {
    lines: input.lines === 2 ? 2 : input.lines === 3 ? 3 : fallback.lines,
    dateFormat: oneOf(GANTT_TIMESCALE_FORMATS, input.dateFormat, fallback.dateFormat),
    type: oneOf(GANTT_TIMESCALE_TYPES, input.type, fallback.type),
    interval: oneOf(GANTT_TIMESCALE_INTERVALS, input.interval, fallback.interval),
    ordinalStart: isIsoDate(input.ordinalStart) ? input.ordinalStart : null,
    ordinalInterval: oneOf(GANTT_ORDINAL_INTERVALS, input.ordinalInterval, fallback.ordinalInterval),
    fontSize: clampInteger(input.fontSize, 8, 16, fallback.fontSize),
    textColor: color(input.textColor, fallback.textColor),
    backgroundColor: color(input.backgroundColor, fallback.backgroundColor),
  };
}

export function normalizeWbs(value: unknown, fallback: WbsPresentation = DEFAULT_PRESENTATION.wbs): WbsPresentation {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const source = Array.isArray(input.levelColors) ? input.levelColors : [];
  const labelsInput = input.labels && typeof input.labels === "object" ? input.labels as Record<string, unknown> : {};
  return {
    levelColors: Array.from({ length: MAX_WBS_LEVELS }, (_, index) =>
      color(source[index], fallback.levelColors[index] ?? DEFAULT_WBS_LEVEL_COLORS[Math.min(index, MAX_WBS_LEVELS - 1)]),
    ),
    fontFamily: oneOf(TABLE_FONT_FAMILIES, input.fontFamily, fallback.fontFamily),
    fontSize: clampInteger(input.fontSize, 9, 16, fallback.fontSize),
    inkMode: oneOf(["auto", "custom"] as const, input.inkMode, fallback.inkMode),
    textColor: color(input.textColor, fallback.textColor),
    rowHeight: clampInteger(input.rowHeight, 18, 40, fallback.rowHeight),
    labels: {
      title: boolean(labelsInput.title, fallback.labels.title),
      code: boolean(labelsInput.code, fallback.labels.code),
      name: boolean(labelsInput.name, fallback.labels.name),
    },
    chartBackColor: color(input.chartBackColor, fallback.chartBackColor),
    chartBoxColor: color(input.chartBoxColor, fallback.chartBoxColor),
    chartBoxTemplate: normalizeChartBoxTemplate(input.chartBoxTemplate, fallback.chartBoxTemplate),
    chartBoxSizes: normalizeChartBoxSizes(input.chartBoxSizes, fallback.chartBoxSizes),
  };
}

/**
 * Help's Chart Box Template dialog stores an ordered list: "Sample Box: Shows the data
 * elements selected for the box, in the order in which they will appear in the box"
 * (engineering-v26/pages.txt:29786) and Shift Up / Shift Down move a row inside that
 * order (pages.txt:29794-29795). The saved order is therefore the rendering contract, so
 * this keeps it as written and only drops unknown or repeated entries, keeping the first
 * mention of a field. An empty selection still falls back to the default field list: a
 * chart box with no content is never a valid layout.
 */
function normalizeChartBoxTemplate(value: unknown, fallback: readonly WbsChartBoxField[]): WbsChartBoxField[] {
  const source = Array.isArray(value) ? value.filter((item): item is WbsChartBoxField =>
    WBS_CHART_BOX_FIELDS.includes(item as WbsChartBoxField),
  ) : [];
  const seen = new Set<WbsChartBoxField>();
  const ordered = source.filter((field) => (seen.has(field) ? false : (seen.add(field), true)));
  if (ordered.length) return ordered;
  return fallback.filter((field) => WBS_CHART_BOX_FIELDS.includes(field));
}

/** Width/Height per element, clamped to the range the dialog accepts. */
function normalizeChartBoxSizes(
  value: unknown,
  fallback: Record<WbsChartBoxField, WbsChartBoxSize>,
): Record<WbsChartBoxField, WbsChartBoxSize> {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  return cloneChartBoxSizes(
    Object.fromEntries(WBS_CHART_BOX_FIELDS.map((field) => {
      const size = input[field] && typeof input[field] === "object" ? input[field] as Record<string, unknown> : {};
      return [field, {
        width: clampInteger(size.width, CHART_BOX_WIDTH_LIMITS.min, CHART_BOX_WIDTH_LIMITS.max, fallback[field].width),
        height: clampInteger(size.height, CHART_BOX_HEIGHT_LIMITS.min, CHART_BOX_HEIGHT_LIMITS.max, fallback[field].height),
      }];
    })) as Record<WbsChartBoxField, WbsChartBoxSize>,
  );
}

/** Colour for a zero-based WBS depth; deeper levels reuse the last colour. */
export function wbsLevelColor(wbs: WbsPresentation, depth: number): string {
  const index = Math.max(0, Math.min(wbs.levelColors.length - 1, Math.round(depth)));
  return wbs.levelColors[index] ?? DEFAULT_WBS_LEVEL_COLORS[MAX_WBS_LEVELS - 1];
}

function channelLuminance(value: number): number {
  const channel = value / 255;
  return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
}

function colorLuminance(hex: string): number {
  const value = Number.parseInt(hex.slice(1), 16);
  return 0.2126 * channelLuminance((value >> 16) & 255)
    + 0.7152 * channelLuminance((value >> 8) & 255)
    + 0.0722 * channelLuminance(value & 255);
}

function contrastRatio(left: string, right: string): number {
  const a = colorLuminance(left);
  const b = colorLuminance(right);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

/**
 * Text ink for a WBS band. The reference uses yellow on blue, black on green
 * and blue on yellow; a custom palette falls back to black or white when that
 * pairing would drop below a readable contrast.
 */
export function wbsLevelInk(wbs: WbsPresentation, depth: number): string {
  const index = Math.max(0, Math.min(MAX_WBS_LEVELS - 1, Math.round(depth)));
  const background = wbsLevelColor(wbs, depth);
  const preferred = DEFAULT_WBS_LEVEL_INKS[index] ?? "#000000";
  if (contrastRatio(background, preferred) >= 3) return preferred;
  return colorLuminance(background) > 0.45 ? "#000000" : "#ffffff";
}

/**
 * Band text ink: the readable per-level default, or the explicit band colour
 * when the user chose a custom ink. A custom colour is applied unchanged; the
 * dialog shows the contrast concern rather than overriding the choice.
 */
export function wbsBandInk(wbs: WbsPresentation, depth: number): string {
  return wbs.inkMode === "custom" ? wbs.textColor : wbsLevelInk(wbs, depth);
}

function timeFormat(value: unknown, fallback: TimeUnitFormat): TimeUnitFormat {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  return {
    unit: oneOf(TIME_UNITS, input.unit, fallback.unit),
    subUnit: boolean(input.subUnit, fallback.subUnit),
    decimals: clampInteger(input.decimals, 0, 4, fallback.decimals),
    showLabel: boolean(input.showLabel, fallback.showLabel),
  };
}

/**
 * Edit > User Preferences display settings. A stored currency code is kept only
 * when it is a three-letter ISO-4217 token, the same rule the administration
 * preferences apply; anything else falls back rather than printing a stray
 * symbol in front of a cost.
 */
function normalizeTimeAbbreviations(value: unknown): Partial<Record<TimeUnit, string>> {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const out: Partial<Record<TimeUnit, string>> = {};
  for (const unit of TIME_UNITS) {
    const raw = input[unit];
    if (typeof raw !== "string") continue;
    const trimmed = raw.trim();
    if (trimmed.length > 0 && trimmed.length <= 12) out[unit] = trimmed;
  }
  return out;
}

export function normalizeFormats(value: unknown, fallback: DisplayFormats = DEFAULT_FORMATS): DisplayFormats {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const currency = typeof input.currency === "string" ? input.currency.trim().toUpperCase() : "";
  // The reference offers a fixed separator list; an unknown stored character is
  // ignored rather than rendering a date with a separator no preference chose.
  const separator = typeof input.separator === "string" ? input.separator : "";
  return {
    units: timeFormat(input.units, fallback.units),
    durations: timeFormat(input.durations, fallback.durations),
    unitsTime: oneOf(UNITS_TIME_DISPLAYS, input.unitsTime, fallback.unitsTime),
    codeDisplay: oneOf(CODE_DISPLAYS, input.codeDisplay, fallback.codeDisplay),
    dateOrder: oneOf(DATE_ORDERS, input.dateOrder, fallback.dateOrder),
    timeDisplay: oneOf(TIME_DISPLAYS, input.timeDisplay, fallback.timeDisplay),
    monthName: boolean(input.monthName, fallback.monthName),
    fourDigitYear: boolean(input.fourDigitYear, fallback.fourDigitYear),
    leadingZeroes: boolean(input.leadingZeroes, fallback.leadingZeroes),
    separator: (DATE_SEPARATORS as readonly string[]).includes(separator) ? separator : fallback.separator,
    showMinutes: boolean(input.showMinutes, fallback.showMinutes),
    currency: /^[A-Z]{3}$/.test(currency) ? currency : "",
    showCurrencySymbol: boolean(input.showCurrencySymbol, fallback.showCurrencySymbol),
    showCurrencyDecimals: boolean(input.showCurrencyDecimals, fallback.showCurrencyDecimals),
    timeAbbreviations: normalizeTimeAbbreviations(input.timeAbbreviations),
  };
}

export function normalizePresentation(value: unknown): WorkspacePresentation {
  const input = value && typeof value === "object" ? value as Record<string, unknown> : {};
  const tableInput = input.table && typeof input.table === "object" ? input.table as Record<string, unknown> : {};
  const barsInput = input.bars && typeof input.bars === "object" ? input.bars as Record<string, unknown> : {};
  const bars = {} as GanttBarStyleSet;
  for (const kind of GANTT_BAR_KINDS) {
    bars[kind] = normalizeBarStyle(barsInput[kind], DEFAULT_PRESENTATION.bars[kind]);
  }
  const chromeInput = input.chrome && typeof input.chrome === "object" ? input.chrome as Record<string, unknown> : {};
  return {
    chrome: {
      titleBar: boolean(chromeInput.titleBar, DEFAULT_CHROME.titleBar),
      menuBar: boolean(chromeInput.menuBar, DEFAULT_CHROME.menuBar),
      statusBar: boolean(chromeInput.statusBar, DEFAULT_CHROME.statusBar),
      toolRails: boolean(chromeInput.toolRails, DEFAULT_CHROME.toolRails),
    },
    table: {
      fontFamily: oneOf(TABLE_FONT_FAMILIES, tableInput.fontFamily, DEFAULT_TABLE.fontFamily),
      fontSize: clampInteger(tableInput.fontSize, 9, 16, DEFAULT_TABLE.fontSize),
      textColor: color(tableInput.textColor, DEFAULT_TABLE.textColor),
      backgroundColor: color(tableInput.backgroundColor, DEFAULT_TABLE.backgroundColor),
      rowHeight: clampInteger(tableInput.rowHeight, 18, 40, DEFAULT_TABLE.rowHeight),
      rowHeightMode: oneOf(["keep", "fixed", "content"] as const, tableInput.rowHeightMode, DEFAULT_TABLE.rowHeightMode),
      showIcons: boolean(tableInput.showIcons, DEFAULT_TABLE.showIcons),
      lineNumbers: boolean(tableInput.lineNumbers, DEFAULT_TABLE.lineNumbers),
    },
    bars,
    timescale: normalizeTimescale(input.timescale),
    wbs: normalizeWbs(input.wbs),
    gantt: normalizeGanttSettings(input.gantt),
    formats: normalizeFormats(input.formats),
    resourceAnalysis: normalizeResourceAnalysis(input.resourceAnalysis),
    filters: normalizeActivityFilterState(input.filters),
  };
}

export function presentationFontFamily(family: TableFontFamily): string {
  switch (family) {
    case "segoe": return '"Segoe UI", "Vazirmatn", system-ui, sans-serif';
    case "cairo": return '"Cairo", "Vazirmatn", "Segoe UI", sans-serif';
    case "tahoma": return 'Tahoma, "Segoe UI", sans-serif';
    case "consolas": return 'Consolas, "Courier New", monospace';
    default: return 'system-ui, -apple-system, "Segoe UI", Roboto, "Vazirmatn", sans-serif';
  }
}

export function barKindMatchesFilter(filter: GanttBarFilter, facts: GanttBarFacts): boolean {
  switch (filter) {
    case "all": return true;
    case "task": return !facts.summary && !facts.milestone;
    case "critical": return facts.critical;
    case "noncritical": return !facts.critical;
    case "milestone": return facts.milestone;
    case "summary": return facts.summary;
    case "in-progress": return facts.progress > 0 && facts.progress < 100;
    case "completed": return facts.progress >= 100 || facts.status.toLowerCase() === "completed";
    case "not-started": return facts.progress <= 0 && (facts.status === "" || facts.status.toLowerCase() === "not started");
    default: return false;
  }
}

const PRIMARY_PRECEDENCE: readonly GanttBarKind[] = ["milestone", "summary", "critical", "task"];

/**
 * Selects the single primary bar style for an activity. Specialised styles win
 * over the generic task bar so one activity never draws two overlapping
 * primary bars. Hiding a specialised style deliberately falls back to the task
 * style instead of leaving the row blank.
 */
export function selectPrimaryBarKind(bars: GanttBarStyleSet, facts: GanttBarFacts): GanttBarKind | null {
  for (const kind of PRIMARY_PRECEDENCE) {
    const style = bars[kind];
    if (style.visible && barKindMatchesFilter(style.filter, facts)) return kind;
  }
  return null;
}

export function hasActualDates(activity: WorkspaceActivityRow): boolean {
  const cells = activity.cells ?? {};
  const start = cells["activity.actual_start"] ?? cells["actual_start"];
  const finish = cells["activity.actual_finish"] ?? cells["actual_finish"];
  return typeof start === "string" && start.trim() !== "" && typeof finish === "string" && finish.trim() !== "";
}

export function hasBaselineDates(activity: WorkspaceActivityRow): boolean {
  const cells = activity.cells ?? {};
  const start = cells["activity.baseline_start"] ?? cells["baseline_start"];
  const finish = cells["activity.baseline_finish"] ?? cells["baseline_finish"];
  return typeof start === "string" && start.trim() !== "" && typeof finish === "string" && finish.trim() !== "";
}

export function presentationDataAvailability(activities: readonly WorkspaceActivityRow[]): { actual: boolean; baseline: boolean } {
  let actual = false;
  let baseline = false;
  for (const activity of activities) {
    if (!actual && hasActualDates(activity)) actual = true;
    if (!baseline && hasBaselineDates(activity)) baseline = true;
    if (actual && baseline) break;
  }
  return { actual, baseline };
}

export function activityBarFacts(activity: WorkspaceActivityRow, bar: { critical: boolean; milestone: boolean; progressPercent: number }): GanttBarFacts {
  const cells = activity.cells ?? {};
  const type = String(cells["activity.activity_type"] ?? cells.activity_type ?? "").toLowerCase();
  const status = String(cells["activity.activity_status"] ?? cells.status ?? "");
  return {
    critical: bar.critical,
    milestone: bar.milestone,
    summary: type === "wbs summary" || type === "wbs_summary",
    status,
    progress: bar.progressPercent,
    hasActual: hasActualDates(activity),
    hasBaseline: hasBaselineDates(activity),
  };
}

export type GanttLabelFormat = {
  calendarMode?: WorkspaceCalendarMode;
  locale?: string;
  /**
   * Restate an activity duration with the Time Units preference. The view
   * supplies it because the factors come from the project calendar; when it is
   * absent, or refuses the value, the label keeps the stored text.
   */
  formatDuration?: (value: number, storedUnit: string | null) => string | null;
};

/**
 * Bar labels print the desktop reference's short date (`16-Aug-26`), not the
 * ISO value the date columns keep for sorting and comparison. The parts are
 * assembled by hand because locale short-date order and spellings differ.
 */
export function formatGanttLabelDate(value: string, format: GanttLabelFormat = {}): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!match) return value;
  const date = new Date(`${match[1]}-${match[2]}-${match[3]}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;
  if (format.calendarMode !== "jalali") {
    const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(match[2]) - 1];
    return month ? `${match[3]}-${month}-${match[1].slice(2)}` : value;
  }
  try {
    const parts = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
      timeZone: "UTC", day: "2-digit", month: "short", year: "2-digit",
    }).formatToParts(date);
    const part = (type: string): string => parts.find((item) => item.type === type)?.value ?? "";
    const day = part("day");
    const month = part("month");
    const year = part("year");
    return day && month && year ? `${day}-${month}-${year}` : value;
  } catch {
    return value;
  }
}

/** `Finish, Activity ID  Activity Name`, exactly as the reference labels bars. */
export function ganttFinishIdName(finish: string | undefined, activityId: string, name: string, format: GanttLabelFormat = {}): string {
  const date = finish ? formatGanttLabelDate(finish, format) : "";
  const identity = name ? `${activityId}  ${name}` : activityId;
  return date ? `${date}, ${identity}` : identity;
}

export function barLabelText(
  field: GanttBarLabelField,
  bar: { activityId: string; progressPercent: number },
  activity: WorkspaceActivityRow | undefined,
  format: GanttLabelFormat = {},
): string {
  switch (field) {
    case "activity-id": return bar.activityId;
    case "activity-name": return activity?.name ?? "";
    case "finish-id-name": return ganttFinishIdName(activity?.gantt?.finish, bar.activityId, activity?.name ?? "", format);
    case "duration": {
      const value = activity?.cells?.duration;
      if (value === undefined || value === null) return "";
      const numeric = typeof value === "number" ? value : Number(value);
      const unit = activity?.cells?.duration_unit;
      const formatted = Number.isFinite(numeric) && format.formatDuration
        ? format.formatDuration(numeric, typeof unit === "string" ? unit : null)
        : null;
      return formatted ?? String(value);
    }
    case "progress": return `${bar.progressPercent}%`;
    default: return "";
  }
}
