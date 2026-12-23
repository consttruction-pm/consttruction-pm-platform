import type { WorkspaceActivityRow, WorkspaceGanttScale, WorkspaceRelationshipRow, WorkspaceRelationshipType } from "./workspace-model.js";
import type { GanttOrdinalInterval, GanttTimescaleInterval } from "./workspace-presentation.js";

export type GanttScale = {
  startMs: number;
  endMs: number;
  rangeMs: number;
};

export type GanttBarGeometry = {
  activityId: string;
  leftPercent: number;
  widthPercent: number;
  progressPercent: number;
  critical: boolean;
  /** Zero-duration milestones (identical authoritative start and finish). */
  milestone: boolean;
};

export type GanttAxisTick = {
  key: string;
  atMs: number;
  leftPercent: number;
  /** Canonical ISO Gregorian date used by the presentation formatter. */
  date: string;
};

export type GanttLinkGeometry = {
  relationshipId: string;
  type: WorkspaceRelationshipType;
  predecessorId: string;
  successorId: string;
  critical: boolean;
  /** Horizontal anchor as a percentage of the shared timeline track. */
  fromX: number;
  toX: number;
  /** Horizontal position of the vertical routing lane between both anchors. */
  laneX: number;
  /** Vertical anchor in pixels from the first display row's top edge. */
  fromY: number;
  toY: number;
  /** SVG path in a 0..100 x 0..rowsHeight viewBox; one Y unit is one pixel. */
  path: string;
  /** Persisted lag/lead, null when the relationship has no offset. */
  lag: { value: string; unit: string } | null;
};

export type GanttLinkOptions = {
  /** Rendered height of one display row in pixels. */
  rowHeight?: number;
  /**
   * Vertical centre of every display row, in pixels from the row surface top.
   * Supplied when rows have different heights (taller WBS bands).
   */
  rowCenters?: readonly number[];
  /** Horizontal separation between a bar edge and the routed lane, in percent. */
  laneGapPercent?: number;
  /**
   * SVG units per horizontal percent. The Gantt uses 10 so the viewBox is
   * 0..1000 wide while its Y range stays exactly one unit per pixel; this keeps
   * arrowheads from stretching with the pane width.
   */
  xUnits?: number;
};

const DEFAULT_ROW_HEIGHT = 22;

/** Zoom levels from finest to coarsest. */
export const GANTT_SCALE_ORDER: readonly WorkspaceGanttScale[] = ["day", "week", "month", "quarter", "year"];

/**
 * Timeline width each zoom level needs before it scrolls. Zoom only changes the
 * resolution of the shared timeline, so a finer scale is always wider.
 */
export const GANTT_CONTENT_WIDTH: Record<WorkspaceGanttScale, number> = {
  day: 1600,
  week: 1100,
  month: 800,
  quarter: 640,
  year: 520,
};

/**
 * Picks the finest zoom whose whole timeline fits the visible Gantt pane, so
 * "Fit" never introduces horizontal scrolling of its own. When even the
 * coarsest scale is wider than the pane the chart stays at year. A pane that
 * has not been laid out yet (0/NaN width) keeps the documented month default.
 */
export function fitGanttScale(viewportWidthPx: number): WorkspaceGanttScale {
  if (!Number.isFinite(viewportWidthPx) || viewportWidthPx <= 0) return "month";
  for (const scale of GANTT_SCALE_ORDER) {
    if (GANTT_CONTENT_WIDTH[scale] <= viewportWidthPx) return scale;
  }
  return "year";
}

/**
 * Help v26 "Move around a Gantt Chart" (user-guide-v26 printed p.9 of 37, `pages.txt`
 * 10908-10922) describes two axis gestures that the five zoom buttons cannot produce:
 * dragging on the **major** time unit moves backward or forward through time, and dragging on
 * the **minor** time unit expands or contracts the visible area. The five discrete scales give
 * neither a free window position nor a continuous width, so both gestures are modelled here as
 * presentation-only numbers: a whole-day shift of the visible window, and one multiplier on the
 * scale's own width. Neither touches an activity date.
 */
export const GANTT_DAY_MS = 86_400_000;

/** A pan further than ten years is a lost-pointer artefact, not a request. */
export const GANTT_PAN_DAYS_LIMIT = 3_650;

/** The visible area stops contracting at half the scale's own width and stretching at twelve times. */
export const GANTT_ZOOM_MIN = 0.5;
export const GANTT_ZOOM_MAX = 12;

export function clampGanttPanDays(days: number): number {
  if (!Number.isFinite(days)) return 0;
  return Math.max(-GANTT_PAN_DAYS_LIMIT, Math.min(GANTT_PAN_DAYS_LIMIT, Math.round(days)));
}

/**
 * One-twentieth steps mirror the network view's own zoom idiom, so a dragged axis produces the
 * same grain of change as the zoom the layout already offers elsewhere.
 */
export function clampGanttZoom(zoom: number): number {
  if (!Number.isFinite(zoom)) return 1;
  return Math.min(GANTT_ZOOM_MAX, Math.max(GANTT_ZOOM_MIN, Math.round(zoom * 20) / 20));
}

/**
 * Pixel width the timeline occupies at one zoom. With the multiplier at 1 this is exactly
 * GANTT_CONTENT_WIDTH, so the five documented scales keep their measured widths.
 */
export function ganttContentWidthPx(scale: WorkspaceGanttScale, zoom: number): number {
  return Math.round(GANTT_CONTENT_WIDTH[scale] * clampGanttZoom(zoom));
}

/**
 * Shifts the visible window without changing its length: the bars keep their relative geometry and
 * empty time appears at the edge the view moved away from, which is what a pan looks like in P6.
 */
export function panGanttScale(scale: GanttScale | null, days: number): GanttScale | null {
  if (!scale) return null;
  const shift = clampGanttPanDays(days) * GANTT_DAY_MS;
  if (!shift) return scale;
  return {
    startMs: scale.startMs + shift,
    endMs: scale.endMs + shift,
    rangeMs: scale.rangeMs,
  };
}

/**
 * One row pitch drives the table, the Gantt rows, the bar centre and every
 * relationship anchor. Rows use border-box sizing, so the border is part of
 * the declared height and the pitch equals the row height.
 */
export function ganttRowPitch(rowHeight: number): number {
  if (!Number.isFinite(rowHeight)) return DEFAULT_ROW_HEIGHT;
  return Math.max(14, Math.min(48, Math.round(rowHeight)));
}

/** Vertical centre of display row `index`, in pixels from the row surface top. */
export function ganttRowCenter(index: number, rowHeight: number): number {
  const pitch = ganttRowPitch(rowHeight);
  return index * pitch + pitch / 2;
}

/** Total pixel height of `count` display rows. */
export function ganttRowsHeight(count: number, rowHeight: number): number {
  return Math.max(0, count) * ganttRowPitch(rowHeight);
}

/** Per-row vertical metrics; grouped bands may be taller than activity rows. */
export type GanttRowMetric = { height: number; top: number; center: number };

/**
 * Cumulative row geometry for a display list. Activity rows use the table row
 * pitch; WBS and field-group bands use the band height from the band
 * presentation so the table band and its Gantt summary row keep the same
 * vertical extent.
 */
export function ganttDisplayMetrics(
  rows: readonly { kind: string }[],
  rowHeight: number,
  bandHeight: number,
): { metrics: GanttRowMetric[]; total: number } {
  // Every rendered Gantt row includes the 1 px rule the table row carries
  // below its cell, so the chart advances at exactly the table's rate.
  const pitch = ganttRowPitch(rowHeight) + 1;
  const band = ganttRowPitch(bandHeight) + 1;
  let top = 0;
  const metrics = rows.map((row) => {
    const height = row.kind === "wbs" || row.kind === "fieldGroup" ? band : pitch;
    const metric = Object.freeze({ height, top, center: top + height / 2 });
    top += height;
    return metric;
  });
  return { metrics, total: top };
}

/** A bar label rendered somewhere other than its configured side. */
export type GanttResolvedLabelPosition = GanttBarStyleLike["labelPosition"] | "left";

type GanttBarStyleLike = { labelPosition: "inside-left" | "inside-center" | "inside-right" | "above" | "below" | "right" };

/**
 * Bars that finish at the right edge of the timeline would push their label
 * past the plotted content, where the scrollable chart clips it. The desktop
 * reference mirrors those labels to the left of the bar instead of truncating
 * them. A bar that also starts at the left edge has no room for a mirrored
 * label, so the label moves inside its finish edge instead of being clipped.
 */
export function resolveGanttLabelPosition(
  configured: GanttBarStyleLike["labelPosition"],
  bar: { leftPercent: number; widthPercent: number },
  edgePercent = 78,
  mirrorRoomPercent = 15,
): GanttResolvedLabelPosition {
  if (configured === "inside-left" || configured === "inside-center" || configured === "inside-right") return configured;
  const finish = bar.leftPercent + bar.widthPercent;
  if (!Number.isFinite(finish) || finish < edgePercent) return configured;
  return Number.isFinite(bar.leftPercent) && bar.leftPercent >= mirrorRoomPercent ? "left" : "inside-right";
}

const ganttScaleCache = new WeakMap<readonly WorkspaceActivityRow[], GanttScale | null>();
const ganttGeometryCache = new WeakMap<object, { scale: GanttScale; start: string; finish: string; progressPercent: number; critical: boolean; geometry: GanttBarGeometry | null }>();

export function createGanttScale(activities: readonly WorkspaceActivityRow[]): GanttScale | null {
  const cached = ganttScaleCache.get(activities);
  if (cached !== undefined) return cached;

  const dates = activities
    .map((activity) => activity.gantt)
    .filter((gantt): gantt is NonNullable<WorkspaceActivityRow["gantt"]> => Boolean(gantt))
    .flatMap((gantt) => [Date.parse(gantt.start), Date.parse(gantt.finish)])
    .filter((value) => Number.isFinite(value));

  if (!dates.length) {
    return null;
  }

  const startMs = Math.min(...dates);
  const endMs = Math.max(...dates);
  const scale = {
    startMs,
    endMs,
    rangeMs: Math.max(1, endMs - startMs),
  };
  ganttScaleCache.set(activities, scale);
  return scale;
}

/**
 * Converts already-scheduled datetimes into screen geometry only.
 * It never calculates or changes schedule dates, durations, lags, or progress.
 */
export function createGanttBarGeometry(
  activity: WorkspaceActivityRow,
  scale: GanttScale,
): GanttBarGeometry | null {
  const gantt = activity.gantt;
  const cached = ganttGeometryCache.get(activity);
  if (cached &&
      cached.scale === scale &&
      cached.start === gantt?.start &&
      cached.finish === gantt?.finish &&
      cached.progressPercent === gantt?.progressPercent &&
      cached.critical === gantt?.critical) {
    return cached.geometry;
  }

  if (!gantt) {
    ganttGeometryCache.set(activity, {
      scale,
      start: "",
      finish: "",
      progressPercent: 0,
      critical: false,
      geometry: null,
    });
    return null;
  }

  const startMs = Date.parse(gantt.start);
  const endMs = Date.parse(gantt.finish);
  if (!Number.isFinite(startMs) || !Number.isFinite(endMs)) {
    ganttGeometryCache.set(activity, {
      scale,
      start: gantt.start,
      finish: gantt.finish,
      progressPercent: gantt.progressPercent,
      critical: gantt.critical,
      geometry: null,
    });
    return null;
  }

  const leftPercent = clampPercent(((startMs - scale.startMs) / scale.rangeMs) * 100);
  const rightPercent = clampPercent(((endMs - scale.startMs) / scale.rangeMs) * 100);
  const widthPercent = Math.max(1, rightPercent - leftPercent);

  const geometry = {
    activityId: activity.id,
    leftPercent,
    widthPercent,
    progressPercent: clampPercent(gantt.progressPercent),
    critical: gantt.critical,
    milestone: endMs === startMs,
  };
  ganttGeometryCache.set(activity, {
    scale,
    start: gantt.start,
    finish: gantt.finish,
    progressPercent: gantt.progressPercent,
    critical: gantt.critical,
    geometry,
  });
  return geometry;
}

const DAY_MS = 86_400_000;
const MAX_AXIS_TICKS = 40;

export type GanttTimescaleUnit = "year" | "quarter" | "month" | "week";

export type GanttPeriodGroup = {
  key: string;
  unit: GanttTimescaleUnit;
  startMs: number;
  endMs: number;
  leftPercent: number;
  widthPercent: number;
  /** Canonical ISO date of the group's first day. */
  date: string;
};

/**
 * The coarser unit displayed above the tick row for a documented date
 * interval. Week/Day intervals are grouped by month, Month/Week by month,
 * Quarter/Month by quarter and both Year intervals by year.
 */
export function timescaleMajorUnit(interval: GanttTimescaleInterval): GanttTimescaleUnit {
  switch (interval) {
    case "year-quarter":
    case "year-month":
      return "year";
    case "quarter-month":
      return "quarter";
    case "month-week":
    case "week-day":
      return "month";
  }
}

/** Tick density that matches the finer unit of a documented interval. */
export function timescaleTickScale(interval: GanttTimescaleInterval): WorkspaceGanttScale {
  switch (interval) {
    case "year-quarter":
      return "quarter";
    case "year-month":
    case "quarter-month":
      return "month";
    case "month-week":
      return "week";
    case "week-day":
      return "day";
  }
}

function boundaryAt(dateMs: number, unit: GanttTimescaleUnit): number {
  const date = new Date(dateMs);
  switch (unit) {
    case "year":
      return Date.UTC(date.getUTCFullYear(), 0, 1);
    case "quarter":
      return Date.UTC(date.getUTCFullYear(), Math.floor(date.getUTCMonth() / 3) * 3, 1);
    case "month":
      return Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), 1);
    case "week": {
      const day = Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate());
      const weekday = new Date(day).getUTCDay();
      return day - ((weekday + 6) % 7) * DAY_MS;
    }
  }
}

function nextBoundary(atMs: number, unit: GanttTimescaleUnit): number {
  const date = new Date(atMs);
  switch (unit) {
    case "year":
      return Date.UTC(date.getUTCFullYear() + 1, 0, 1);
    case "quarter":
      return Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 3, 1);
    case "month":
      return Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 1);
    case "week":
      return atMs + 7 * DAY_MS;
  }
}

/**
 * Groups the same authoritative date range used by the bars into header
 * spans. Group boundaries are real calendar boundaries; no date is rounded or
 * moved for scheduling purposes.
 */
export function createGanttPeriodGroups(
  scale: GanttScale,
  unit: GanttTimescaleUnit,
): readonly GanttPeriodGroup[] {
  const groups: GanttPeriodGroup[] = [];
  let at = boundaryAt(scale.startMs, unit);
  let guard = 0;
  while (at <= scale.endMs && guard < 300) {
    const next = nextBoundary(at, unit);
    const visibleStart = Math.max(at, scale.startMs);
    const visibleEnd = Math.min(next, scale.endMs);
    if (visibleEnd > visibleStart) {
      const leftPercent = clampPercent(((visibleStart - scale.startMs) / scale.rangeMs) * 100);
      const rightPercent = clampPercent(((visibleEnd - scale.startMs) / scale.rangeMs) * 100);
      const date = new Date(Math.max(at, scale.startMs)).toISOString().slice(0, 10);
      groups.push(Object.freeze({
        key: `${unit}:${new Date(at).toISOString().slice(0, 10)}`,
        unit,
        startMs: at,
        endMs: next,
        leftPercent,
        widthPercent: Math.max(0.5, rightPercent - leftPercent),
        date,
      }));
    }
    at = next;
    guard += 1;
  }
  return Object.freeze(groups);
}

export type GanttNonWorkingBand = {
  key: string;
  kind: "weekend" | "holiday";
  /** First non-working day in the band, canonical ISO Gregorian. */
  fromDate: string;
  /** Last non-working day in the band, canonical ISO Gregorian. */
  toDate: string;
  days: number;
  leftPercent: number;
  widthPercent: number;
};

export type GanttCalendarFacts = {
  /** Python weekday numbers: Monday = 0 ... Sunday = 6. */
  workingWeekdays: readonly number[];
  /** Canonical ISO Gregorian holiday dates. */
  holidays: readonly string[];
  /**
   * Canonical ISO Gregorian dates a persisted calendar exception makes
   * working. Wins over holidays and the weekend rule.
   */
  workingDates?: readonly string[];
  /**
   * Canonical ISO Gregorian dates a persisted calendar exception makes
   * non-working. Wins over the working-weekday rule.
   */
  nonWorkingDates?: readonly string[];
};

/**
 * Days the persisted project calendar marks as non-working, grouped into
 * contiguous bands so a weekend or holiday run paints as one block instead of
 * one element per day. Weekdays and holidays come from the version-bound
 * calendar snapshot; no workweek is inferred from the schedule dates.
 *
 * A calendar with no declared working weekday cannot be interpreted, so it
 * produces no bands rather than shading the entire chart.
 */
export function createGanttNonWorkingBands(
  scale: GanttScale,
  calendar: GanttCalendarFacts,
  maxDays = 20000,
): readonly GanttNonWorkingBand[] {
  if (
    !Number.isFinite(scale.startMs) || !Number.isFinite(scale.endMs) ||
    !Number.isFinite(scale.rangeMs) || scale.rangeMs <= 0 || scale.endMs < scale.startMs
  ) {
    return [];
  }
  const workingWeekdays = new Set(calendar.workingWeekdays.filter((day) => Number.isInteger(day) && day >= 0 && day <= 6));
  if (!workingWeekdays.size) return [];
  const holidays = new Set(calendar.holidays.filter((date) => /^\d{4}-\d{2}-\d{2}$/.test(date)));
  const workingDates = new Set((calendar.workingDates ?? []).filter((date) => /^\d{4}-\d{2}-\d{2}$/.test(date)));
  const nonWorkingDates = new Set((calendar.nonWorkingDates ?? []).filter((date) => /^\d{4}-\d{2}-\d{2}$/.test(date)));

  const firstDay = Math.floor(scale.startMs / DAY_MS) * DAY_MS;
  const lastDay = Math.floor(scale.endMs / DAY_MS) * DAY_MS;
  const dayCount = Math.floor((lastDay - firstDay) / DAY_MS) + 1;
  if (!Number.isFinite(dayCount) || dayCount < 1 || dayCount > maxDays) return [];

  const bands: GanttNonWorkingBand[] = [];
  let open: { kind: "weekend" | "holiday"; fromMs: number; toMs: number; days: number } | null = null;
  const flush = (): void => {
    if (!open) return;
    const fromMs = Math.max(open.fromMs, scale.startMs);
    const toMs = Math.min(open.toMs, scale.endMs);
    if (toMs > fromMs) {
      const fromDate = new Date(open.fromMs).toISOString().slice(0, 10);
      const toDate = new Date(open.toMs - DAY_MS).toISOString().slice(0, 10);
      bands.push(Object.freeze({
        key: `${open.kind}:${fromDate}`,
        kind: open.kind,
        fromDate,
        toDate,
        days: open.days,
        leftPercent: clampPercent(((fromMs - scale.startMs) / scale.rangeMs) * 100),
        widthPercent: Math.max(0.05, clampPercent(((toMs - scale.startMs) / scale.rangeMs) * 100) - clampPercent(((fromMs - scale.startMs) / scale.rangeMs) * 100)),
      }));
    }
    open = null;
  };

  for (let at = firstDay; at <= lastDay; at += DAY_MS) {
    const date = new Date(at).toISOString().slice(0, 10);
    // Python's date.weekday() runs Monday = 0 ... Sunday = 6.
    const weekday = (new Date(at).getUTCDay() + 6) % 7;
    // Persisted-exception overrides are authoritative over the snapshot's
    // holidays and weekday rule; both lists come from the Shared Core
    // projection, so this only orders facts, it never reclassifies a day.
    const kind = workingDates.has(date)
      ? null
      : nonWorkingDates.has(date) || holidays.has(date)
        ? "holiday"
        : workingWeekdays.has(weekday) ? null : "weekend";
    if (!kind) {
      flush();
      continue;
    }
    if (open && open.kind === kind) {
      open.toMs = at + DAY_MS;
      open.days += 1;
    } else {
      flush();
      open = { kind, fromMs: at, toMs: at + DAY_MS, days: 1 };
    }
  }
  flush();
  return Object.freeze(bands);
}

/** ISO-8601 week number for a date, used by the "Week of Year" timescale type. */
export function isoWeekNumber(dateMs: number): number {
  const date = new Date(dateMs);
  const day = Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate());
  const weekday = (new Date(day).getUTCDay() + 6) % 7;
  const thursday = day - weekday * DAY_MS + 3 * DAY_MS;
  const yearStart = Date.UTC(new Date(thursday).getUTCFullYear(), 0, 1);
  return Math.floor((thursday - yearStart) / (7 * DAY_MS)) + 1;
}

/**
 * Sequential number of a date from the ordinal start. Dates before the start
 * are negative, matching the reference description.
 */
export function ordinalNumberAt(
  dateMs: number,
  startMs: number,
  interval: GanttOrdinalInterval,
): number {
  const date = new Date(dateMs);
  const start = new Date(startMs);
  const dayDiff = Math.floor(
    (Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate())
      - Date.UTC(start.getUTCFullYear(), start.getUTCMonth(), start.getUTCDate())) / DAY_MS,
  );
  switch (interval) {
    case "day":
      return dayDiff + 1;
    case "week":
      return Math.floor(dayDiff / 7) + 1;
    case "month":
      return (date.getUTCFullYear() - start.getUTCFullYear()) * 12 + date.getUTCMonth() - start.getUTCMonth() + 1;
    case "quarter":
      return (date.getUTCFullYear() - start.getUTCFullYear()) * 4
        + Math.floor(date.getUTCMonth() / 3) - Math.floor(start.getUTCMonth() / 3) + 1;
    case "year":
      return date.getUTCFullYear() - start.getUTCFullYear() + 1;
  }
}

/**
 * Builds axis ticks from the same authoritative date range as the bars.
 * The zoom only selects which canonical dates receive a label; it never
 * derives, rounds or shifts a schedule date.
 */
export function createGanttAxisTicks(
  scale: GanttScale,
  mode: WorkspaceGanttScale,
): readonly GanttAxisTick[] {
  const ticks: number[] = [scale.startMs];
  if (mode === "day") {
    for (let at = Math.floor(scale.startMs / DAY_MS) * DAY_MS + DAY_MS; at <= scale.endMs; at += DAY_MS) {
      ticks.push(at);
    }
  } else if (mode === "week") {
    let at = Math.floor(scale.startMs / DAY_MS) * DAY_MS;
    do {
      at += DAY_MS;
    } while (new Date(at).getUTCDay() !== 1);
    for (; at <= scale.endMs; at += 7 * DAY_MS) {
      ticks.push(at);
    }
  } else if (mode === "month") {
    const start = new Date(scale.startMs);
    for (let at = Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 1); at <= scale.endMs;) {
      ticks.push(at);
      const current = new Date(at);
      at = Date.UTC(current.getUTCFullYear(), current.getUTCMonth() + 1, 1);
    }
  } else if (mode === "quarter") {
    const start = new Date(scale.startMs);
    const nextQuarterMonth = Math.floor(start.getUTCMonth() / 3) * 3 + 3;
    for (let at = Date.UTC(start.getUTCFullYear(), nextQuarterMonth, 1); at <= scale.endMs;) {
      ticks.push(at);
      const current = new Date(at);
      at = Date.UTC(current.getUTCFullYear(), current.getUTCMonth() + 3, 1);
    }
  } else {
    const start = new Date(scale.startMs);
    for (let at = Date.UTC(start.getUTCFullYear() + 1, 0, 1); at <= scale.endMs;) {
      ticks.push(at);
      const current = new Date(at);
      at = Date.UTC(current.getUTCFullYear() + 1, 0, 1);
    }
  }

  const selected = ticks.length > MAX_AXIS_TICKS
    ? ticks.filter((_, index) => index % Math.ceil(ticks.length / MAX_AXIS_TICKS) === 0 || index === ticks.length - 1)
    : ticks;

  const seen = new Set<string>();
  return Object.freeze(selected.map((atMs) => {
    const date = new Date(atMs).toISOString().slice(0, 10);
    let key = date;
    for (let suffix = 2; seen.has(key); suffix += 1) key = `${date}#${suffix}`;
    seen.add(key);
    return Object.freeze({
      key,
      atMs,
      leftPercent: clampPercent(((atMs - scale.startMs) / scale.rangeMs) * 100),
      date,
    });
  }));
}

/**
 * Routes persisted relationship links between already-computed bar positions.
 * Link type semantics come from the stored relationship; nothing is converted.
 */
export function createGanttLinkGeometry(
  relationships: readonly WorkspaceRelationshipRow[],
  bars: readonly GanttBarGeometry[],
  /** Display-row index per activity, so WBS bands do not shift the link path. */
  rowIndexByActivity?: ReadonlyMap<string, number>,
  options: GanttLinkOptions = {},
): readonly GanttLinkGeometry[] {
  if (!relationships.length || !bars.length) return [];
  const rowHeight = ganttRowPitch(options.rowHeight ?? DEFAULT_ROW_HEIGHT);
  const gap = options.laneGapPercent ?? 1.5;
  const xUnits = Number.isFinite(options.xUnits) && (options.xUnits as number) > 0 ? options.xUnits as number : 1;
  const barIndexByActivity = new Map<string, number>();
  bars.forEach((bar, index) => barIndexByActivity.set(bar.activityId, index));
  const links: GanttLinkGeometry[] = [];
  // Each successive link gets its own routing lane so parallel relationships
  // between the same rows stay visually separate instead of overprinting.
  let laneOrdinal = 0;
  for (const relationship of relationships) {
    const fromBarIndex = barIndexByActivity.get(relationship.predecessorId);
    const toBarIndex = barIndexByActivity.get(relationship.successorId);
    if (fromBarIndex === undefined || toBarIndex === undefined) continue;
    const from = bars[fromBarIndex];
    const to = bars[toBarIndex];
    // A milestone is a point: both relationship edges meet at its date.
    const fromStart = from.leftPercent;
    const fromFinish = from.milestone ? from.leftPercent : from.leftPercent + from.widthPercent;
    const toStart = to.leftPercent;
    const toFinish = to.milestone ? to.leftPercent : to.leftPercent + to.widthPercent;
    const fromRow = rowIndexByActivity?.get(relationship.predecessorId) ?? fromBarIndex;
    const toRow = rowIndexByActivity?.get(relationship.successorId) ?? toBarIndex;
    const fromY = options.rowCenters?.[fromRow] ?? ganttRowCenter(fromRow, rowHeight);
    const toY = options.rowCenters?.[toRow] ?? ganttRowCenter(toRow, rowHeight);
    const route = relationshipRoute(relationship.type, fromStart, fromFinish, toStart, toFinish, gap, laneOrdinal);
    laneOrdinal += 1;
    const lagNumber = Number(relationship.lagValue);
    const lag = Number.isFinite(lagNumber) && lagNumber !== 0 && relationship.lagValue.trim() !== ""
      ? Object.freeze({ value: relationship.lagValue, unit: relationship.lagUnit })
      : null;
    links.push(Object.freeze({
      relationshipId: relationship.id,
      type: relationship.type,
      predecessorId: relationship.predecessorId,
      successorId: relationship.successorId,
      critical: from.critical && to.critical,
      fromX: route.fromX,
      toX: route.toX,
      laneX: route.laneX,
      fromY,
      toY,
      path: `M ${round(route.fromX * xUnits)} ${round(fromY)} H ${round(route.laneX * xUnits)} V ${round(toY)} H ${round(route.toX * xUnits)}`,
      lag,
    }));
  }
  return Object.freeze(links);
}

function relationshipRoute(
  type: WorkspaceRelationshipType,
  fromStart: number,
  fromFinish: number,
  toStart: number,
  toFinish: number,
  gap: number,
  laneOrdinal: number,
): { fromX: number; toX: number; laneX: number } {
  let fromX: number;
  let toX: number;
  let laneX: number;
  const laneOffset = gap + (laneOrdinal % 4) * 0.8;
  if (type === "SS") {
    fromX = fromStart;
    toX = toStart;
    // Start-to-start enters the successor's start edge from its left, even
    // when the successor starts earlier than the predecessor.
    laneX = Math.min(fromX, toX) - laneOffset;
  } else if (type === "FF") {
    fromX = fromFinish;
    toX = toFinish;
    laneX = Math.max(fromX, toX) + laneOffset;
  } else if (type === "SF") {
    fromX = fromStart;
    toX = toFinish;
    laneX = Math.max(fromX, toX) + laneOffset;
  } else {
    fromX = fromFinish;
    toX = toStart;
    // Finish-to-start normally has room between the two edges; when the
    // successor overlaps, route around both bars instead of through them.
    laneX = toX > fromX + 0.5
      ? Math.min(toX - 0.2, Math.max(fromX + 0.2, fromX + laneOffset))
      : Math.max(fromX, toX) + laneOffset;
  }
  return {
    fromX: clampPercent(fromX),
    toX: clampPercent(toX),
    laneX: Math.max(0.2, Math.min(99.8, laneX)),
  };
}

function round(value: number): number {
  return Math.round(value * 100) / 100;
}

function clampPercent(value: number): number {
  return Math.max(0, Math.min(100, value));
}

/** Bar edge used when drawing a relationship in the Gantt chart. */
export type GanttLinkEdge = "start" | "finish";

/**
 * Relationship type implied by the two bar edges a user connects, exactly as
 * the V26 Help defines drawing in the Gantt chart: finish→start is FS,
 * finish→finish is FF, start→finish is SF and start→start is SS.
 */
export function relationshipTypeFromEdges(from: GanttLinkEdge, to: GanttLinkEdge): WorkspaceRelationshipType {
  if (from === "finish") return to === "start" ? "FS" : "FF";
  return to === "finish" ? "SF" : "SS";
}

export type GanttProgressRelation = "behind" | "on" | "ahead";

/**
 * Reads a progress point against the Data Date the way P6 does: a point left
 * of the date is behind schedule, on the date is on schedule, and right of the
 * date is ahead. Half a day either side counts as "on" because the chart only
 * knows calendar days, not the activity's time of day.
 */
export function progressPointRelation(
  xPercent: number,
  dataDatePercent: number,
  rangeMs: number,
): GanttProgressRelation | null {
  if (!Number.isFinite(xPercent) || !Number.isFinite(dataDatePercent)) return null;
  if (!Number.isFinite(rangeMs) || rangeMs <= 0) return null;
  const tolerance = (86_400_000 / rangeMs) * 100 * 0.5;
  if (xPercent < dataDatePercent - tolerance) return "behind";
  if (xPercent > dataDatePercent + tolerance) return "ahead";
  return "on";
}
