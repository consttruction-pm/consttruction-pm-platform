import type { ProjectContext } from "./client.js";
import type { CalendarFactorSet } from "./workspace-calendars.js";
import type { WorkspaceControlSummary } from "./workspace-control-intelligence.js";
import type { WorkspaceSiteDailyLog } from "./workspace-site-log.js";
import type { WorkspaceEquipmentStatus, WorkspaceTimecard } from "./workspace-field-ops.js";
import type { WorkspaceFieldIssue } from "./workspace-field-issues.js";
import type { WorkspaceChangeNotice, WorkspaceChangeCase, WorkspaceClaimRecord, WorkspaceChangeClaimImpact } from "./workspace-change-claim.js";
import type { WorkspaceDocument } from "./workspace-document.js";
import type { WorkspaceProcurementRecord } from "./workspace-procurement.js";
import type { WorkspaceInspection, WorkspaceQualityRecord, WorkspaceSafetyObservation, WorkspacePunchItem } from "./workspace-field-assurance.js";
import type { WorkspaceSmartGuide } from "./workspace-smart-guide.js";
import type { FieldRegistry, LayoutDefinition } from "./p6-field-layout-foundation.js";
import { addField, removeField, reorderFields, updateFieldPresentation } from "./p6-field-layout-foundation.js";
import { clampGanttPanDays, clampGanttZoom } from "./workspace-gantt.js";
import { getWorkspaceLocaleDirection, localizeWorkspaceLabel, translateWorkspaceText } from "./workspace-localization.js";

export type WorkspaceLocale = string;
export type WorkspaceCalendarMode = "jalali" | "gregorian";

export type WorkspaceCalendarRecord = {
  calendarId: string;
  calendarVersion: string;
  kind: string;
  calendarType: string;
  name: string;
  recordRevision: number;
  baseCalendarId?: string | null;
  baseCalendarVersion?: string | null;
};

export type WorkspaceCalendarCatalog = {
  status: "not-loaded" | "loaded" | "unavailable";
  calendars: readonly WorkspaceCalendarRecord[];
  errorCode: string | null;
};

/**
 * Version-bound non-working facts of the project's primary calendar.
 *
 * The Gantt may only shade days the persisted calendar snapshot marks as
 * non-working; it never derives a workweek from the schedule dates. An empty
 * weekday list means the snapshot could not establish a workweek, so no
 * shading is attempted instead of guessing.
 */
export type WorkspaceProjectCalendar = {
  status: "not-loaded" | "loaded" | "unavailable";
  calendarId: string | null;
  calendarVersion: string | null;
  /** Python weekday numbers: Monday = 0 ... Sunday = 6. */
  workingWeekdays: readonly number[];
  /** Canonical ISO Gregorian holiday dates stored in the calendar snapshot. */
  holidays: readonly string[];
  /**
   * Canonical ISO Gregorian dates the persisted calendar exceptions make
   * working even though the snapshot calls them holidays/weekends. Counted by
   * the Shared Core projection, never inferred in the browser.
   */
  workingDates: readonly string[];
  /**
   * Canonical ISO Gregorian dates the persisted calendar exceptions make
   * non-working even though the snapshot calls them working days.
   */
  nonWorkingDates: readonly string[];
  /**
   * Hours per time period taken from the same version-bound calendar snapshot.
   * The Time Units tab may only restate hours, days, weeks and months with
   * these factors; a calendar that declares none converts nothing.
   */
  factors: CalendarFactorSet;
  errorCode: string | null;
  /**
   * Set when the exception projection could not be read. Base weekend/holiday
   * shading stays valid in that case; no exception shading is claimed.
   */
  dayFactsErrorCode: string | null;
};

/** No declared hours per time period, so no time unit can be restated. */
export const EMPTY_CALENDAR_FACTORS: CalendarFactorSet = Object.freeze({
  hours_per_day: null,
  hours_per_week: null,
  hours_per_month: null,
  hours_per_year: null,
});

export type WorkspacePanel = "project_wbs" | "activity_grid" | "gantt" | "details";
export type WorkspaceMenuKey =
  | "project"
  | "wbs"
  | "schedule"
  | "progress"
  | "resources"
  | "assignments"
  | "roles"
  | "calendars"
  | "cost"
  | "expenses"
  | "documents"
  | "reports"
  | "tracking"
  | "issues"
  | "risks"
  | "thresholds"
  | "control"
  | "settings"
  | "administration"
  | "exchange"
  | "backup";

export type WorkspaceColumnDataType =
  | "text"
  | "integer"
  | "decimal"
  | "double"
  | "percentage"
  | "cost"
  | "unit"
  | "date"
  | "datetime"
  | "duration"
  | "boolean"
  | "enum"
  | "object-id"
  | "object-id-array"
  | "string-array"
  | "complex"
  | "spread";

export type WorkspaceCellValue = string | number | boolean | null;

export type WorkspaceColumn = {
  id: string;
  label: string;
  dataType: WorkspaceColumnDataType;
  /**
   * Unit family from the field registry ("currency", "percent", "working-time",
   * "units"). Edit > User Preferences only applies to columns whose own type
   * says so, so a column without a hint is never reformatted on a guess.
   */
  unit?: string | null;
  editable: boolean;
  formula: string | null;
  width: number;
  alignment: "start" | "center" | "end";
  pinned: boolean;
  frozen: boolean;
};

export type WorkspaceGanttData = {
  /** ISO-8601 values already resolved by the authoritative schedule engine. */
  start: string;
  finish: string;
  progressPercent: number;
  critical: boolean;
};

export type WorkspaceActivityRow = {
  id: string;
  wbsId: string;
  code: string;
  name: string;
  /** Display-ready typed values; the Web client never evaluates formulas. */
  cells?: Readonly<Record<string, WorkspaceCellValue>>;
  /** Display-only schedule result projected from Shared Core. */
  gantt?: WorkspaceGanttData;
};

export type WorkspaceWbsStatus = "planned" | "active" | "inactive" | "what_if";
export type WorkspaceWbsPercentCompleteTechnique = "activities" | "milestones";

/** A weighted milestone owned by one WBS element (P6 WBS Milestones). */
export type WorkspaceWbsMilestone = {
  id: string;
  name: string;
  weight: number;
  completed: boolean;
  sequenceNumber: number;
};

export type WorkspaceWbsNode = {
  id: string;
  parentKind: "project" | "wbs";
  parentWbsId: string | null;
  /** The node-local code; it is not the concatenated P6 WBS display path. */
  localCode: string;
  name: string;
  sequenceNumber: number;
  recordRevision: number;
  /** Absent until the authoritative WBS read has supplied the field. */
  status?: WorkspaceWbsStatus;
  percentCompleteTechnique?: WorkspaceWbsPercentCompleteTechnique;
  /** Weighted roll-up when the technique is milestones; null otherwise. */
  percentComplete?: number | null;
  milestones?: readonly WorkspaceWbsMilestone[];
};

export type WorkspaceRelationshipType = "FS" | "SS" | "FF" | "SF";

export type WorkspaceRelationshipRow = {
  id: string;
  predecessorId: string;
  successorId: string;
  type: WorkspaceRelationshipType;
  /** Canonical decimal text persisted for the lag; the client never recalculates it. */
  lagValue: string;
  lagUnit: string;
  recordRevision: number;
  /**
   * The per-relationship lag-calendar override (Help Schedule Options, engineering
   * pages.txt:32043-32048) as the Logic panel last read it. Left undefined when the
   * row has never been fetched, which renders as "Follow the project option" rather
   * than a stored choice the panel cannot prove.
   */
  lagCalendarOption?: string | null;
  lagCalendarId?: string | null;
  lagCalendarVersion?: string | null;
};

/** Read-only result facts returned by the authoritative shared scheduling service. */
export type AuthoritativeScheduledActivity = {
  start: string;
  finish: string;
  duration?: number;
  critical?: boolean;
  early_start?: string;
  early_finish?: string;
  late_start?: string;
  late_finish?: string;
  // The server serializes absent optional facts as JSON null.
  total_float?: number | null;
  free_float?: number | null;
  float_path?: number | null;
  float_path_order?: number | null;
};

export type AuthoritativeScheduleFacts = {
  calculation_run_identity?: string;
  project_finish?: string;
  activity_count?: number;
  activities: Readonly<Record<string, AuthoritativeScheduledActivity>>;
};

export type WorkspaceActivitySort = {
  readonly columnId: string;
  readonly direction: "asc" | "desc";
};

/** One ordered sort level; the first level is the toolbar's primary field. */
export type WorkspaceActivitySortLevel = WorkspaceActivitySort;

/**
 * Activity-table grouping; WBS is the professional default for schedule views.
 * The value mirrors the primary group level: it stays ``"wbs"`` while a WBS
 * band is the outer band, and ``"none"`` for a flat table or a field-first plan.
 * The ordered plan itself lives in ``activityGroupLevels``.
 */
export type WorkspaceActivityGroupBy = "wbs" | "none";

/**
 * One ordered group level. ``fieldId`` is ``"wbs"`` or a groupable activity
 * field (see ``workspace-grouping.ts``). Direction only orders sibling bands.
 */
export type WorkspaceActivityGroupLevel = {
  readonly fieldId: string;
  readonly direction: "asc" | "desc";
};

/** Presentation-only zoom of the Gantt time axis; schedule dates never change. */
export type WorkspaceGanttScale = "day" | "week" | "month" | "quarter" | "year";

export type WorkspaceState = {
  context: ProjectContext;
  locale: WorkspaceLocale;
  direction: "rtl" | "ltr";
  calendarMode: WorkspaceCalendarMode;
  calendarCatalog: WorkspaceCalendarCatalog;
  projectCalendar: WorkspaceProjectCalendar;
  ganttScale: WorkspaceGanttScale;
  /**
   * Help v26 "Move around a Gantt Chart" (user-guide printed p.9 of 37,
   * `pages.txt` 10908-10922) gives two pointer gestures on the timescale that
   * are neither a scale change: dragging the **major** time unit moves through
   * time, dragging the **minor** time unit expands or contracts the visible
   * area. They are carried here as presentation-only numbers: a whole-day shift
   * of the drawn window and a multiplier on its width. No schedule value, bar,
   * or relationship depends on either one.
   */
  ganttPanDays: number;
  ganttZoom: number;
  showGanttRelationships: boolean;
  /**
   * CB-69 - Help v26 Ch.2 "Tools Toolbar", printed p.32 of 93
   * (engineering pages.txt:3155-3162): "Enables or disables the Progress
   * Spotlight feature. When Progress Spotlight is enabled, the module highlights
   * the activities that fall between the last data date and the new data date in
   * the Gantt Chart." Ch.6 "Progress Spotlight" (:15039-15059) adds how the two
   * dates are chosen: the feature opens a band one increment of the displayed
   * timescale wide from the stored data date, and "To increase/decrease the area
   * between the previous data date and the new date by one or more timescale
   * increments, drag the data date line in the Gantt Chart" (:15110-15112).
   *
   * So the state carries only the two things Help makes the user choose: whether
   * the feature is on, and how many timescale increments wide the band is. The
   * dates themselves are never stored - `spotlightWindow()` reads them off the
   * project's data date and the displayed scale, so a re-schedule moves the band
   * with the data date instead of leaving a stale pair behind.
   */
  progressSpotlight: boolean;
  spotlightSpan: number;
  activeMenu: WorkspaceMenuKey;
  visiblePanels: Record<WorkspacePanel, boolean>;
  selectedWbsId: string | null;
  selectedActivityId: string | null;
  /**
   * Ctrl/Cmd-click and Shift-click selection in the Activities table and
   * Gantt. ``selectedActivityId`` stays the primary row (the one whose details
   * are shown); this list carries every selected row. Older states without the
   * list fall back to the single primary id.
   */
  selectedActivityIds?: readonly string[];
  /** Fixed end of a Shift-click range, set by the last Ctrl/Cmd-click. */
  selectionAnchorId?: string | null;
  columns: readonly WorkspaceColumn[];
  activities: readonly WorkspaceActivityRow[];
  wbsNodes: readonly WorkspaceWbsNode[];
  relationships: readonly WorkspaceRelationshipRow[];
  activityFilter: string;
  activityGroupBy: WorkspaceActivityGroupBy;
  /**
   * Ordered group plan from the Group and Sort dialog (max three levels).
   * An empty plan is a flat table. ``activityGroupBy`` mirrors its first level.
   */
  activityGroupLevels: readonly WorkspaceActivityGroupLevel[];
  activitySort: WorkspaceActivitySort | null;
  /** Ordered multi-level sort from the Group and Sort dialog (max three). */
  activitySortLevels: readonly WorkspaceActivitySortLevel[];
  controlSummary: WorkspaceControlSummary | null;
  smartGuide: WorkspaceSmartGuide | null;
  siteDailyLogs: readonly WorkspaceSiteDailyLog[];
  timecards: readonly WorkspaceTimecard[];
  equipmentReports: readonly WorkspaceEquipmentStatus[];
  fieldIssues: readonly WorkspaceFieldIssue[];
  changeNotices: readonly WorkspaceChangeNotice[];
  changeCases: readonly WorkspaceChangeCase[];
  claims: readonly WorkspaceClaimRecord[];
  changeClaimImpacts: readonly WorkspaceChangeClaimImpact[];
  documents: readonly WorkspaceDocument[];
  procurementRecords: readonly WorkspaceProcurementRecord[];
  inspections: readonly WorkspaceInspection[];
  qualityRecords: readonly WorkspaceQualityRecord[];
  safetyObservations: readonly WorkspaceSafetyObservation[];
  punchItems: readonly WorkspacePunchItem[];
  /** Authoritative P6 field metadata consumed by the Web presentation layer. */
  p6FieldRegistry: FieldRegistry | null;
  /** Authoritative/persisted layout projection for the current workspace view. */
  p6Layout: LayoutDefinition | null;
};

export const DEFAULT_WORKSPACE_COLUMNS: readonly WorkspaceColumn[] = [
  { id: "activity_id", label: "Activity ID", dataType: "text", editable: false, formula: null, width: 120, alignment: "start", pinned: false, frozen: false },
  { id: "activity_code", label: "Code", dataType: "text", editable: false, formula: null, width: 100, alignment: "start", pinned: false, frozen: false },
  { id: "activity_name", label: "Activity Name", dataType: "text", editable: false, formula: null, width: 260, alignment: "start", pinned: false, frozen: false },
  { id: "start", label: "Start", dataType: "date", editable: false, formula: null, width: 120, alignment: "end", pinned: false, frozen: false },
  { id: "finish", label: "Finish", dataType: "date", editable: false, formula: null, width: 120, alignment: "end", pinned: false, frozen: false },
  { id: "duration", label: "Duration", dataType: "duration", editable: false, formula: null, width: 110, alignment: "end", pinned: false, frozen: false },
  { id: "progress", label: "Progress", dataType: "decimal", editable: false, formula: null, width: 100, alignment: "end", pinned: false, frozen: false },
];

const DEFAULT_WORKSPACE_COLUMN_LABELS: Record<WorkspaceLocale, Record<string, string>> = {
  en: { activity_id: "Activity ID", activity_code: "Code", activity_name: "Activity Name", start: "Start", finish: "Finish", duration: "Duration", progress: "Progress" },
  fa: { activity_id: "شناسه فعالیت", activity_code: "کد", activity_name: "نام فعالیت", start: "شروع", finish: "پایان", duration: "مدت", progress: "پیشرفت" },
};

export function getDefaultWorkspaceColumns(locale: WorkspaceLocale = "en"): readonly WorkspaceColumn[] {
  return DEFAULT_WORKSPACE_COLUMNS.map((column) => {
    const localized = translateWorkspaceText(
      locale,
      `column.${column.id}`,
      DEFAULT_WORKSPACE_COLUMN_LABELS[locale.split("-")[0]]?.[column.id] ?? column.label,
    );
    return Object.freeze({ ...column, label: localizeWorkspaceLabel(locale, localized) });
  });
}

export function createWorkspaceState(
  context: ProjectContext,
  locale: WorkspaceLocale = "en",
  calendarMode: WorkspaceCalendarMode = "gregorian",
): WorkspaceState {
  validateContext(context);
  return {
    context: Object.freeze({ ...context }),
    locale,
    direction: getWorkspaceLocaleDirection(locale),
    calendarMode,
    calendarCatalog: { status: "not-loaded", calendars: [], errorCode: null },
    projectCalendar: { status: "not-loaded", calendarId: null, calendarVersion: null, workingWeekdays: [], holidays: [], workingDates: [], nonWorkingDates: [], factors: EMPTY_CALENDAR_FACTORS, errorCode: null, dayFactsErrorCode: null },
    ganttScale: "month",
    ganttPanDays: 0,
    ganttZoom: 1,
    showGanttRelationships: true,
    progressSpotlight: false,
    spotlightSpan: 1,
    activeMenu: "schedule",
    visiblePanels: {
      project_wbs: true,
      activity_grid: true,
      gantt: true,
      details: true,
    },
    selectedWbsId: null,
    selectedActivityId: null,
    columns: getDefaultWorkspaceColumns(locale),
    activities: [],
    wbsNodes: [],
    relationships: [],
    activityFilter: "",
    activityGroupBy: "wbs",
    activityGroupLevels: Object.freeze([Object.freeze({ fieldId: "wbs", direction: "asc" as const })]),
    activitySort: Object.freeze({ columnId: "wbs", direction: "asc" }),
    activitySortLevels: Object.freeze([Object.freeze({ columnId: "wbs", direction: "asc" })]),
    controlSummary: null,
    smartGuide: null,
    siteDailyLogs: [],
    timecards: [],
    equipmentReports: [],
    fieldIssues: [],
    changeNotices: [],
    changeCases: [],
    claims: [],
    changeClaimImpacts: [],
    documents: [],
    procurementRecords: [],
    inspections: [],
    qualityRecords: [],
    safetyObservations: [],
    punchItems: [],
    p6FieldRegistry: null,
    p6Layout: null,
  };
}

export function selectWbs(state: WorkspaceState, wbsId: string | null): WorkspaceState {
  return {
    ...state,
    selectedWbsId: wbsId,
    selectedActivityId: null,
    selectedActivityIds: [],
    selectionAnchorId: null,
  };
}

export function selectedActivityIdList(state: WorkspaceState): readonly string[] {
  return state.selectedActivityIds ?? (state.selectedActivityId ? [state.selectedActivityId] : []);
}

export function selectActivity(state: WorkspaceState, activityId: string | null): WorkspaceState {
  const exists = activityId === null || state.activities.some((activity) => activity.id === activityId);
  if (!exists) {
    throw new Error("ACTIVITY_NOT_FOUND");
  }
  return {
    ...state,
    selectedActivityId: activityId,
    selectedActivityIds: activityId ? [activityId] : [],
    selectionAnchorId: activityId,
  };
}

/** Ctrl/Cmd-click: add or remove one row while keeping the other selections. */
export function toggleActivitySelection(state: WorkspaceState, activityId: string): WorkspaceState {
  if (!state.activities.some((activity) => activity.id === activityId)) {
    throw new Error("ACTIVITY_NOT_FOUND");
  }
  const current = selectedActivityIdList(state);
  const removing = current.includes(activityId);
  const ids = removing ? current.filter((id) => id !== activityId) : [...current, activityId];
  // Adding focuses the clicked row; removing keeps the current primary while
  // it is still selected, otherwise the last remaining row becomes primary.
  const primary = removing
    ? state.selectedActivityId && ids.includes(state.selectedActivityId)
      ? state.selectedActivityId
      : ids[ids.length - 1] ?? null
    : activityId;
  return {
    ...state,
    selectedActivityId: primary,
    selectedActivityIds: ids,
    selectionAnchorId: removing ? state.selectionAnchorId ?? primary : activityId,
  };
}

/**
 * Shift-click: select the inclusive range between the fixed anchor and the
 * target in the order the rows are displayed. The target becomes the primary
 * row while the anchor stays fixed for the next range click.
 */
export function selectActivityRange(
  state: WorkspaceState,
  activityId: string,
  orderedIds: readonly string[],
): WorkspaceState {
  if (!state.activities.some((activity) => activity.id === activityId)) {
    throw new Error("ACTIVITY_NOT_FOUND");
  }
  const anchor = state.selectionAnchorId ?? state.selectedActivityId ?? activityId;
  const from = orderedIds.indexOf(anchor);
  const to = orderedIds.indexOf(activityId);
  if (from < 0 || to < 0) return selectActivity(state, activityId);
  const [start, end] = from <= to ? [from, to] : [to, from];
  const ids = orderedIds.slice(start, end + 1);
  return {
    ...state,
    selectedActivityId: activityId,
    selectedActivityIds: [...ids],
    selectionAnchorId: anchor,
  };
}

export function setActivityFilter(state: WorkspaceState, filterText: string): WorkspaceState {
  const normalized = filterText.slice(0, 200);
  if (normalized === state.activityFilter) return state;
  return { ...state, activityFilter: normalized };
}

export function setActivitySort(
  state: WorkspaceState,
  columnId: string | null,
  direction: "asc" | "desc" = "asc",
): WorkspaceState {
  if (columnId === null) {
    if (state.activitySort === null && state.activitySortLevels.length === 0) return state;
    return { ...state, activitySort: null, activitySortLevels: Object.freeze([]) };
  }
  // WBS is a grouping/sorting key even when the WBS field is not a visible table column.
  if (columnId !== "wbs" && !state.columns.some((column) => column.id === columnId)) {
    throw new Error("SORT_COLUMN_NOT_FOUND");
  }
  const next = Object.freeze({ columnId, direction });
  if (sameSortLevels(state.activitySortLevels, [next])) return state;
  return { ...state, activitySort: next, activitySortLevels: Object.freeze([next]) };
}

/**
 * Replaces the ordered sort plan from the Group and Sort dialog. Up to three
 * levels are accepted; duplicate fields collapse to their first position so a
 * field can never be compared twice. The first level stays the toolbar value.
 */
export function setActivitySortLevels(
  state: WorkspaceState,
  levels: readonly WorkspaceActivitySortLevel[],
): WorkspaceState {
  const seen = new Set<string>();
  const normalized: WorkspaceActivitySortLevel[] = [];
  for (const level of levels) {
    if (normalized.length >= 3) break;
    if (seen.has(level.columnId)) continue;
    if (level.columnId !== "wbs" && !state.columns.some((column) => column.id === level.columnId)) continue;
    seen.add(level.columnId);
    normalized.push(Object.freeze({
      columnId: level.columnId,
      direction: level.direction === "desc" ? "desc" : "asc",
    }));
  }
  if (sameSortLevels(state.activitySortLevels, normalized)) return state;
  return {
    ...state,
    activitySort: normalized[0] ?? null,
    activitySortLevels: Object.freeze(normalized),
  };
}

function sameSortLevels(
  left: readonly WorkspaceActivitySortLevel[],
  right: readonly WorkspaceActivitySortLevel[],
): boolean {
  if (left.length !== right.length) return false;
  return left.every((level, index) =>
    level.columnId === right[index]?.columnId && level.direction === right[index]?.direction,
  );
}

export function setActivityGroupBy(
  state: WorkspaceState,
  groupBy: WorkspaceActivityGroupBy,
): WorkspaceState {
  if (groupBy !== "wbs" && groupBy !== "none") throw new Error("INVALID_ACTIVITY_GROUP_BY");
  // WBS toggling replaces the outer band but keeps any deeper field levels the
  // user added in the Group and Sort dialog.
  const levels = groupBy === "wbs"
    ? [{ fieldId: "wbs", direction: "asc" as const }, ...state.activityGroupLevels.filter((level) => level.fieldId !== "wbs")]
    : [];
  return setActivityGroupLevels(state, levels);
}

/**
 * Replaces the ordered group plan. Levels are trimmed to three, a field can
 * appear only once, and an empty plan is a flat table. The legacy
 * ``activityGroupBy`` flag mirrors whether the outer band is WBS so the tree
 * actions, menus and chrome keep their existing meaning.
 */
export function setActivityGroupLevels(
  state: WorkspaceState,
  levels: readonly WorkspaceActivityGroupLevel[],
): WorkspaceState {
  const seen = new Set<string>();
  const normalized: WorkspaceActivityGroupLevel[] = [];
  for (const level of levels) {
    if (normalized.length >= 3) break;
    const fieldId = typeof level.fieldId === "string" ? level.fieldId.trim() : "";
    if (fieldId === "" || seen.has(fieldId)) continue;
    seen.add(fieldId);
    normalized.push(Object.freeze({
      fieldId,
      direction: level.direction === "desc" ? "desc" : "asc",
    }));
  }
  const groupBy: WorkspaceActivityGroupBy = normalized[0]?.fieldId === "wbs" ? "wbs" : "none";
  const sameLevels = state.activityGroupLevels.length === normalized.length
    && state.activityGroupLevels.every((level, index) =>
      level.fieldId === normalized[index]?.fieldId && level.direction === normalized[index]?.direction);
  if (sameLevels && state.activityGroupBy === groupBy) return state;
  return {
    ...state,
    activityGroupBy: groupBy,
    activityGroupLevels: Object.freeze(normalized),
  };
}

export function toggleActivitySortDirection(state: WorkspaceState): WorkspaceState {
  if (!state.activitySort) return state;
  const direction = state.activitySort.direction === "asc" ? "desc" : "asc";
  const levels = state.activitySortLevels.length > 1
    ? state.activitySortLevels.map((level, index) =>
      index === 0 ? Object.freeze({ ...level, direction }) : level)
    : Object.freeze([Object.freeze({ columnId: state.activitySort!.columnId, direction })]);
  return {
    ...state,
    activitySort: Object.freeze({ columnId: state.activitySort.columnId, direction }),
    activitySortLevels: Object.freeze(levels),
  };
}

export function setLocale(state: WorkspaceState, locale: WorkspaceLocale): WorkspaceState {
  return {
    ...state,
    locale,
    direction: getWorkspaceLocaleDirection(locale),
    columns: state.p6Layout ? state.columns : getDefaultWorkspaceColumns(locale),
  };
}

export function setCalendarMode(
  state: WorkspaceState,
  calendarMode: WorkspaceCalendarMode,
): WorkspaceState {
  return { ...state, calendarMode };
}

export function setGanttScale(
  state: WorkspaceState,
  ganttScale: WorkspaceGanttScale,
): WorkspaceState {
  if (ganttScale !== "day" && ganttScale !== "week" && ganttScale !== "month" && ganttScale !== "quarter" && ganttScale !== "year") {
    throw new Error("INVALID_GANTT_SCALE");
  }
  if (state.ganttScale === ganttScale) return state;
  return { ...state, ganttScale };
}

/**
 * Help's major-time-unit drag, expressed as the whole-day shift it applied to
 * the drawn window. Clamped rather than refused: the gesture is continuous and
 * its limit is a drawing bound, not an input the operator can be wrong about.
 */
export function setGanttPanDays(
  state: WorkspaceState,
  ganttPanDays: number,
): WorkspaceState {
  const next = clampGanttPanDays(ganttPanDays);
  if (state.ganttPanDays === next) return state;
  return { ...state, ganttPanDays: next };
}

/**
 * Help's minor-time-unit drag, expressed as the multiplier on the visible area.
 * It never touches ``ganttScale``: expanding the area past the widest drawn
 * scale is still the same scale, only wider.
 */
export function setGanttZoom(state: WorkspaceState, ganttZoom: number): WorkspaceState {
  const next = clampGanttZoom(ganttZoom);
  if (state.ganttZoom === next) return state;
  return { ...state, ganttZoom: next };
}

/** Toggles relationship-link drawing only; it never alters schedule relationships. */
export function setGanttRelationshipsVisible(
  state: WorkspaceState,
  visible: boolean,
): WorkspaceState {
  if (typeof visible !== "boolean") throw new Error("INVALID_GANTT_RELATIONSHIP_VISIBILITY");
  if (state.showGanttRelationships === visible) return state;
  return { ...state, showGanttRelationships: visible };
}

/**
 * CB-69 - turns Progress Spotlight on or off. Help's Tools Toolbar row is a
 * two-way command ("Enables or disables the Progress Spotlight feature",
 * engineering pages.txt:3156), so the same press that opened the band closes it,
 * and closing drops a widened span back to Help's one-increment default rather
 * than remembering a drag forever.
 */
export function setProgressSpotlight(
  state: WorkspaceState,
  enabled: boolean,
): WorkspaceState {
  if (typeof enabled !== "boolean") throw new Error("INVALID_PROGRESS_SPOTLIGHT_STATE");
  if (!enabled) {
    if (state.progressSpotlight === false && state.spotlightSpan === 1) return state;
    return { ...state, progressSpotlight: false, spotlightSpan: 1 };
  }
  if (state.progressSpotlight === true) return state;
  return { ...state, progressSpotlight: true };
}

/**
 * CB-69 - Ch.6 "Highlight activities for updating" (engineering
 * pages.txt:15110-15112): "To increase/decrease the area between the previous
 * data date and the new date by one or more timescale increments, drag the data
 * date line in the Gantt Chart." The span is a whole, positive number of
 * increments - the band cannot be zero wide, and a fraction of an increment is
 * not something the displayed timescale can show.
 *
 * The setter is absolute rather than relative because both of its routes measure
 * one target from where the gesture started - a pointer drag sums its own pixels,
 * an arrow key steps the number printed on the handle - so a rerender that lands
 * mid-gesture cannot drift the band the way an accumulating step would. Setting a
 * span implies Help's "when Progress Spotlight is enabled" state, because a gesture
 * that widens the band is a gesture on a band that exists.
 */
export function setProgressSpotlightSpan(
  state: WorkspaceState,
  span: number,
): WorkspaceState {
  if (!Number.isFinite(span)) throw new Error("INVALID_SPOTLIGHT_STEP");
  const next = Math.min(3650, Math.max(1, Math.round(span)));
  if (state.progressSpotlight === true && state.spotlightSpan === next) return state;
  return { ...state, progressSpotlight: true, spotlightSpan: next };
}

/**
 * CB-69 - the band P6 highlights between.
 *
 * Help makes the new data date a function of two things the user already sees:
 * the stored data date and "the date interval you are showing for the timescale"
 * (engineering pages.txt:15046-15048 - "P6 Professional automatically uses the
 * date interval you are showing for the timescale to select the new data date.
 * For example, if the minimum date interval for the timescale is set to Day, the
 * new data date will be the next day"), widened by whole increments when the data
 * date line is dragged (:15110-15112).
 *
 * The pair is derived, never stored: an absent or unparseable data date - or one the
 * calendar does not have, like 2026-02-29 - returns null so no band is painted, and the
 * steps are calendar-aware because a Month increment has to land on the same day of the
 * next month, not 30 days on, and must stop at Feb 28 rather than overflow into March.
 * Both ends are inclusive - Ch.6 counts an activity that finished on the new data
 * date inside the spotlight ("started, progressed, or finished between the
 * previous data date and the new data date", :15072-15073).
 */
export function spotlightWindow(
  dataDate: string | null | undefined,
  scale: WorkspaceGanttScale,
  span: number,
): { from: string; to: string; increments: number } | null {
  if (typeof dataDate !== "string") return null;
  const startMs = Date.parse(`${dataDate.slice(0, 10)}T00:00:00Z`);
  if (!Number.isFinite(startMs)) return null;
  const increments = Math.min(3650, Math.max(1, Math.round(Number.isFinite(span) ? span : 1)));
  const base = new Date(startMs);
  const iso = (value: Date) => value.toISOString().slice(0, 10);
  const day = base.getUTCDate();
  // A date the calendar does not have - "2026-02-29" in a common year - still parses, by rolling over into
  // March. The band is defined as starting at the data date, so an unround-tripable input paints no band
  // rather than a curtain that begins a day late.
  if (iso(base) !== dataDate.slice(0, 10)) return null;
  let end: Date;
  if (scale === "week") end = new Date(startMs + 7 * increments * 86400000);
  // "day" is Help's smallest increment and the fallback for anything else.
  else if (scale !== "month" && scale !== "quarter" && scale !== "year") end = new Date(startMs + increments * 86400000);
  else {
    // A Month/Quarter/Year increment must land on the same day of the month it walks into, and Date
    // arithmetic cannot do that on its own: Jan 31 + 1 month overflows to Mar 3. The target month's own
    // length is the clamp, so a monthly band from Jan 31 ends Feb 28 - Feb 29 in a leap year - and a
    // quarterly one ends Nov 30 rather than Dec 1.
    const months = scale === "year" ? 12 * increments : scale === "quarter" ? 3 * increments : increments;
    const target = new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth() + months, 1));
    const lastDay = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
    target.setUTCDate(Math.min(day, lastDay));
    end = target;
  }
  return { from: iso(base), to: iso(end), increments };
}

/**
 * CB-69 - does this activity fall inside the spotlighted band? The toolbar
 * reference says the module "highlights the activities that fall between the last
 * data date and the new data date in the Gantt Chart" (engineering
 * pages.txt:3159-3162); Ch.6 names the same set as activities that "have started,
 * progressed, or finished between the previous data date and the new data date"
 * (:15072-15073). On the dates the row projection carries (`start`, `finish` -
 * workspace-model.ts:149-155) all three readings are one predicate: some part of
 * the activity's span lies in the band, which includes an activity long enough to
 * cover the whole band.
 *
 * The "progressed" clause has a dated half this projection does not carry: an
 * actuals entry inside the band is not part of WorkspaceGanttData, so an activity
 * that neither starts nor finishes inside the band is not spotlighted here even if
 * it was statused during it. That is stated in the ledger row, not hidden.
 */
export function isSpotlightedActivity(
  band: { from: string; to: string } | null | undefined,
  row: WorkspaceActivityRow,
): boolean {
  if (!band) return false;
  const gantt = row.gantt;
  if (!gantt) return false;
  const start = typeof gantt.start === "string" ? gantt.start.slice(0, 10) : "";
  const finish = typeof gantt.finish === "string" ? gantt.finish.slice(0, 10) : "";
  if (!start || !finish) return false;
  return start <= band.to && finish >= band.from;
}

export function setSmartGuide(
  state: WorkspaceState,
  smartGuide: WorkspaceSmartGuide | null,
): WorkspaceState {
  return { ...state, smartGuide };
}

export function setControlSummary(
  state: WorkspaceState,
  controlSummary: WorkspaceControlSummary | null,
): WorkspaceState {
  return { ...state, controlSummary };
}

export function setSiteDailyLogs(
  state: WorkspaceState,
  siteDailyLogs: readonly WorkspaceSiteDailyLog[],
): WorkspaceState {
  return {
    ...state,
    siteDailyLogs: siteDailyLogs.map((log) => Object.freeze({ ...log, entries: [...log.entries] })),
  };
}

export function setFieldOperations(
  state: WorkspaceState,
  timecards: readonly WorkspaceTimecard[],
  equipmentReports: readonly WorkspaceEquipmentStatus[],
): WorkspaceState {
  return {
    ...state,
    timecards: timecards.map((card) => Object.freeze({ ...card })),
    equipmentReports: equipmentReports.map((report) => Object.freeze({ ...report })),
  };
}

export function setFieldIssues(
  state: WorkspaceState,
  fieldIssues: readonly WorkspaceFieldIssue[],
): WorkspaceState {
  return {
    ...state,
    fieldIssues: fieldIssues.map((issue) =>
      Object.freeze({ ...issue, activityIds: [...issue.activityIds] }),
    ),
  };
}

export function setFieldAssurance(
  state: WorkspaceState,
  assurance: {
    inspections: readonly WorkspaceInspection[];
    qualityRecords: readonly WorkspaceQualityRecord[];
    safetyObservations: readonly WorkspaceSafetyObservation[];
    punchItems: readonly WorkspacePunchItem[];
  },
): WorkspaceState {
  return {
    ...state,
    inspections: assurance.inspections.map((item) =>
      Object.freeze({ ...item, checklist: item.checklist.map((entry) => Object.freeze({ ...entry })) }),
    ),
    qualityRecords: assurance.qualityRecords.map((item) =>
      Object.freeze({ ...item, activityIds: [...item.activityIds] }),
    ),
    safetyObservations: assurance.safetyObservations.map((item) =>
      Object.freeze({ ...item, activityIds: [...item.activityIds] }),
    ),
    punchItems: assurance.punchItems.map((item) =>
      Object.freeze({ ...item, activityIds: [...item.activityIds] }),
    ),
  };
}

export function setChangeClaimRecords(
  state: WorkspaceState,
  records: {
    changeNotices: readonly WorkspaceChangeNotice[];
    changeCases: readonly WorkspaceChangeCase[];
    claims: readonly WorkspaceClaimRecord[];
    changeClaimImpacts: readonly WorkspaceChangeClaimImpact[];
  },
): WorkspaceState {
  return {
    ...state,
    changeNotices: records.changeNotices.map((item) => Object.freeze({ ...item, scheduleRefs: [...item.scheduleRefs], costRefs: [...item.costRefs], dependencyRefs: [...item.dependencyRefs] })),
    changeCases: records.changeCases.map((item) => Object.freeze({ ...item, scheduleRefs: [...item.scheduleRefs], costRefs: [...item.costRefs], dependencyRefs: [...item.dependencyRefs], impactLinkIds: [...item.impactLinkIds], implementationActivityIds: [...item.implementationActivityIds] })),
    claims: records.claims.map((item) => Object.freeze({ ...item, scheduleRefs: [...item.scheduleRefs], costRefs: [...item.costRefs], impactLinkIds: [...item.impactLinkIds] })),
    changeClaimImpacts: records.changeClaimImpacts.map((item) => Object.freeze({ ...item })),
  };
}

export function setDocuments(
  state: WorkspaceState,
  documents: readonly WorkspaceDocument[],
): WorkspaceState {
  return {
    ...state,
    documents: documents.map((document) =>
      Object.freeze({
        ...document,
        linkedEntityRefs: Object.freeze([...document.linkedEntityRefs]),
      }),
    ),
  };
}

export function setProcurementRecords(
  state: WorkspaceState,
  records: readonly WorkspaceProcurementRecord[],
): WorkspaceState {
  return {
    ...state,
    procurementRecords: records.map((record) =>
      Object.freeze({
        ...record,
        activityIds: Object.freeze([...record.activityIds]),
      }),
    ),
  };
}

export function setP6Presentation(
  state: WorkspaceState,
  registry: FieldRegistry,
  layout: LayoutDefinition,
): WorkspaceState {
  if (layout.revision < 0 || !Number.isInteger(layout.revision)) {
    throw new Error("INVALID_P6_LAYOUT_REVISION");
  }
  if (registry.registry_version !== "p6-field-registry.v1") {
    throw new Error("UNSUPPORTED_P6_FIELD_REGISTRY");
  }
  const fields = new Map(registry.fields.map((field) => [field.field_id, field]));
  const columns = layout.columns
    .filter((column) => column.visible)
    .sort((a, b) => a.order - b.order)
    .map((column) => {
      const field = fields.get(column.field_id);
      if (!field) throw new Error("P6_LAYOUT_FIELD_NOT_FOUND");
      return Object.freeze({
        id: field.field_id,
        label: column.label ?? field.display_name,
        dataType: toWorkspaceColumnDataType(field.data_type),
        // The registry's unit hint is what lets the User Preferences formatters
        // recognise a duration, cost or unit column by family rather than name.
        unit: field.unit ?? null,
        editable: field.writable && !field.computed,
        // Computed formula columns carry the server-side expression; the grid
        // only displays the evaluated cell that the workspace read returns.
        formula: field.formula ?? null,
        width: column.width,
        alignment: column.alignment,
        pinned: column.pinned,
        frozen: column.frozen,
      });
    });
  return { ...state, columns: Object.freeze(columns), p6FieldRegistry: registry, p6Layout: layout };
}

export function addP6Field(state: WorkspaceState, fieldId: string): WorkspaceState {
  if (!state.p6FieldRegistry || !state.p6Layout) throw new Error("P6_PRESENTATION_NOT_INITIALIZED");
  const field = state.p6FieldRegistry.fields.find((item) => item.field_id === fieldId);
  if (!field) throw new Error("P6_FIELD_NOT_FOUND");

  const existing = state.p6Layout.columns.find((column) => column.field_id === fieldId);
  if (existing) {
    if (existing.visible) throw new Error("FIELD_ALREADY_IN_LAYOUT");
    return setP6Presentation(state, state.p6FieldRegistry, updateFieldPresentation(state.p6Layout, fieldId, { visible: true }));
  }

  return setP6Presentation(state, state.p6FieldRegistry, addField(state.p6Layout, field));
}

export function addP6Fields(state: WorkspaceState, fieldIds: readonly string[]): WorkspaceState {
  if (!state.p6FieldRegistry || !state.p6Layout) throw new Error("P6_PRESENTATION_NOT_INITIALIZED");
  let layout = state.p6Layout;
  const seen = new Set<string>();
  for (const fieldId of fieldIds) {
    if (seen.has(fieldId)) continue;
    seen.add(fieldId);
    const field = state.p6FieldRegistry.fields.find((item) => item.field_id === fieldId);
    if (!field) throw new Error("P6_FIELD_NOT_FOUND");
    // addField throws when a visible column already holds the field, so a
    // caller can never duplicate a column through the bulk path.
    layout = addField(layout, field);
  }
  return setP6Presentation(state, state.p6FieldRegistry, layout);
}

export function removeP6Field(state: WorkspaceState, fieldId: string): WorkspaceState {
  if (!state.p6FieldRegistry || !state.p6Layout) throw new Error("P6_PRESENTATION_NOT_INITIALIZED");
  return setP6Presentation(state, state.p6FieldRegistry, removeField(state.p6Layout, fieldId));
}

export function reorderP6Fields(state: WorkspaceState, orderedFieldIds: readonly string[]): WorkspaceState {
  if (!state.p6FieldRegistry || !state.p6Layout) throw new Error("P6_PRESENTATION_NOT_INITIALIZED");
  return setP6Presentation(state, state.p6FieldRegistry, reorderFields(state.p6Layout, orderedFieldIds));
}

export function updateP6FieldPresentation(
  state: WorkspaceState,
  fieldId: string,
  patch: Parameters<typeof updateFieldPresentation>[2],
): WorkspaceState {
  if (!state.p6FieldRegistry || !state.p6Layout) throw new Error("P6_PRESENTATION_NOT_INITIALIZED");
  return setP6Presentation(state, state.p6FieldRegistry, updateFieldPresentation(state.p6Layout, fieldId, patch));
}

/** Maps a registry data type onto the column vocabulary the grid formats with. */
export function toWorkspaceColumnDataType(dataType: string): WorkspaceColumnDataType {
  switch (dataType) {
    case "string":
      return "text";
    case "integer":
    case "decimal":
    case "double":
    case "percentage":
    case "cost":
    case "unit":
    case "date":
    case "datetime":
    case "duration":
    case "boolean":
    case "enum":
    case "object-id":
    case "object-id-array":
    case "string-array":
    case "complex":
    case "spread":
      return dataType;
    default:
      return "text";
  }
}

export function addFormulaColumn(state: WorkspaceState, column: WorkspaceColumn): WorkspaceState {
  if (column.formula === null || !column.formula.trim()) {
    throw new Error("FORMULA_REQUIRED");
  }
  if (state.columns.some((existing) => existing.id === column.id)) {
    throw new Error("COLUMN_ALREADY_EXISTS");
  }
  return {
    ...state,
    columns: [...state.columns, Object.freeze({ ...column })],
  };
}

export function withWbsNodes(
  state: WorkspaceState,
  nodes: readonly WorkspaceWbsNode[],
): WorkspaceState {
  const nodesById = new Map<string, WorkspaceWbsNode>();
  let rootCount = 0;
  for (const node of nodes) {
    if (
      !node.id ||
      nodesById.has(node.id) ||
      !node.name.trim() ||
      !node.localCode.trim() ||
      (node.parentKind !== "project" && node.parentKind !== "wbs") ||
      !Number.isSafeInteger(node.sequenceNumber) ||
      node.sequenceNumber < 0 ||
      !Number.isSafeInteger(node.recordRevision) ||
      node.recordRevision < 1
    ) {
      throw new Error("INVALID_WBS_NODES");
    }
    if (node.parentKind === "project") {
      if (node.parentWbsId !== null) throw new Error("INVALID_WBS_PARENT");
      rootCount += 1;
    } else if (!node.parentWbsId || node.parentWbsId === node.id) {
      throw new Error("INVALID_WBS_PARENT");
    }
    nodesById.set(node.id, node);
  }
  if (nodes.length && rootCount !== 1) throw new Error("INVALID_WBS_ROOT");

  for (const node of nodes) {
    if (node.parentKind === "wbs" && !nodesById.has(node.parentWbsId ?? "")) {
      throw new Error("INVALID_WBS_PARENT");
    }
    const visited = new Set<string>();
    let current: WorkspaceWbsNode | undefined = node;
    while (current?.parentKind === "wbs") {
      if (visited.has(current.id)) throw new Error("WORKSPACE_WBS_CYCLE");
      visited.add(current.id);
      current = nodesById.get(current.parentWbsId ?? "");
    }
  }
  for (const activity of state.activities) {
    if (!nodesById.has(activity.wbsId)) throw new Error("INVALID_ACTIVITY_WBS_REFERENCE");
  }

  return {
    ...state,
    wbsNodes: nodes.map((node) => Object.freeze({ ...node })),
    selectedWbsId: state.selectedWbsId && nodesById.has(state.selectedWbsId)
      ? state.selectedWbsId
      : null,
  };
}

/**
 * Projects authoritative date results into the activity grid and Gantt view.
 * It does not calculate or infer schedule values in the client.
 */
export function applyAuthoritativeScheduleFacts(
  state: WorkspaceState,
  facts: AuthoritativeScheduleFacts,
): WorkspaceState {
  if (!facts || typeof facts.activities !== "object" || facts.activities === null || Array.isArray(facts.activities)) {
    throw new Error("INVALID_AUTHORITATIVE_SCHEDULE_FACTS");
  }
  const rows = state.activities.map((activity) => {
    const scheduled = facts.activities[activity.id];
    if (!scheduled) return activity;
    if (
      typeof scheduled.start !== "string" ||
      typeof scheduled.finish !== "string" ||
      !Number.isFinite(Date.parse(scheduled.start)) ||
      !Number.isFinite(Date.parse(scheduled.finish)) ||
      Date.parse(scheduled.finish) < Date.parse(scheduled.start) ||
      (scheduled.duration !== undefined && (typeof scheduled.duration !== "number" || !Number.isFinite(scheduled.duration) || scheduled.duration < 0)) ||
      (scheduled.critical !== undefined && typeof scheduled.critical !== "boolean")
    ) {
      throw new Error("INVALID_AUTHORITATIVE_ACTIVITY_RESULT:" + activity.id);
    }
    for (const key of ["early_start", "early_finish", "late_start", "late_finish"] as const) {
      const value = scheduled[key];
      if (value !== undefined && (typeof value !== "string" || !Number.isFinite(Date.parse(value)))) {
        throw new Error("INVALID_AUTHORITATIVE_ACTIVITY_RESULT:" + activity.id);
      }
    }
    for (const key of ["total_float", "free_float", "float_path", "float_path_order"] as const) {
      const value = scheduled[key];
      if (value === undefined || value === null) continue;
      if (typeof value !== "number" || !Number.isFinite(value)) {
        throw new Error("INVALID_AUTHORITATIVE_ACTIVITY_RESULT:" + activity.id);
      }
    }
    const progressCell = activity.cells?.progress;
    const progressPercent = activity.gantt?.progressPercent ??
      (typeof progressCell === "number" && Number.isFinite(progressCell) ? Math.max(0, Math.min(100, progressCell)) : 0);
    const gantt = Object.freeze({
      start: scheduled.start,
      finish: scheduled.finish,
      progressPercent,
      critical: scheduled.critical ?? false,
    });
    const cells: Record<string, WorkspaceCellValue> = {
      ...(activity.cells ?? {}),
      start: scheduled.start,
      finish: scheduled.finish,
    };
    if (scheduled.duration !== undefined) cells.duration = scheduled.duration;
    // Persisted P6 presentation columns are keyed by registry field IDs. The
    // same authoritative facts therefore populate those cells too; the browser
    // neither recalculates nor renames schedule results.
    if (scheduled.early_start !== undefined) cells["activity.early_start"] = scheduled.early_start;
    if (scheduled.early_finish !== undefined) cells["activity.early_finish"] = scheduled.early_finish;
    if (scheduled.late_start !== undefined) cells["activity.late_start"] = scheduled.late_start;
    if (scheduled.late_finish !== undefined) cells["activity.late_finish"] = scheduled.late_finish;
    if (scheduled.total_float !== undefined) cells["activity.total_float"] = scheduled.total_float;
    if (scheduled.free_float !== undefined) cells["activity.free_float"] = scheduled.free_float;
    if (scheduled.float_path !== undefined && scheduled.float_path !== null) cells["activity.float_path"] = scheduled.float_path;
    if (scheduled.float_path_order !== undefined && scheduled.float_path_order !== null) cells["activity.float_path_order"] = scheduled.float_path_order;
    if (scheduled.critical !== undefined) cells["activity.is_critical"] = scheduled.critical;
    return Object.freeze({
      ...activity,
      cells: Object.freeze(cells),
      gantt,
    });
  });
  if (rows.every((activity, index) => activity === state.activities[index])) return state;
  return { ...state, activities: Object.freeze(rows) };
}

/**
 * Projects the authoritative baseline window of the current baseline into the
 * activity cells the grid, Gantt and details already read. The dates come from
 * the stored baseline record; the browser neither derives nor shifts them. A
 * baseline fact that is missing for an activity simply leaves that activity
 * without a baseline bar instead of borrowing another date.
 */
export type BaselineDateFacts = {
  baselineId: string;
  name: string;
  activities: Readonly<Record<string, { start: string; finish: string }>>;
};

const BASELINE_START_CELL = "activity.baseline_start";
const BASELINE_FINISH_CELL = "activity.baseline_finish";

function isStoredDate(value: unknown): value is string {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value));
}

export function applyBaselineDateFacts(
  state: WorkspaceState,
  facts: BaselineDateFacts | null | undefined,
): WorkspaceState {
  if (!facts) return state;
  let changed = false;
  const rows = state.activities.map((activity) => {
    const dates = facts.activities[activity.id];
    const previous = activity.cells ?? {};
    if (!dates) {
      if (!(BASELINE_START_CELL in previous) && !(BASELINE_FINISH_CELL in previous)) return activity;
      const cells = { ...previous };
      delete cells[BASELINE_START_CELL];
      delete cells[BASELINE_FINISH_CELL];
      changed = true;
      return Object.freeze({ ...activity, cells: Object.freeze(cells) });
    }
    if (!isStoredDate(dates.start) || !isStoredDate(dates.finish) || Date.parse(dates.finish) < Date.parse(dates.start)) {
      throw new Error(`INVALID_BASELINE_DATE_FACT:${activity.id}`);
    }
    if (previous[BASELINE_START_CELL] === dates.start && previous[BASELINE_FINISH_CELL] === dates.finish) return activity;
    changed = true;
    return Object.freeze({
      ...activity,
      cells: Object.freeze({
        ...previous,
        [BASELINE_START_CELL]: dates.start,
        [BASELINE_FINISH_CELL]: dates.finish,
      }),
    });
  });
  return changed ? { ...state, activities: Object.freeze(rows) } : state;
}

export function withActivities(
  state: WorkspaceState,
  activities: readonly WorkspaceActivityRow[],
): WorkspaceState {
  const ids = new Set<string>();
  for (const activity of activities) {
    if (ids.has(activity.id) || !activity.id || !activity.wbsId || !activity.name) {
      throw new Error("INVALID_ACTIVITY_ROWS");
    }
    ids.add(activity.id);
    if (activity.gantt) {
      validateGanttData(activity.gantt);
    }
    if (activity.cells) {
      validateCells(activity.cells);
    }
  }

  const selectedActivityIds = selectedActivityIdList(state).filter((id) => ids.has(id));
  const selectedActivityId =
    state.selectedActivityId && selectedActivityIds.includes(state.selectedActivityId)
      ? state.selectedActivityId
      : selectedActivityIds[selectedActivityIds.length - 1] ?? null;
  const selectionAnchorId =
    state.selectionAnchorId && selectedActivityIds.includes(state.selectionAnchorId)
      ? state.selectionAnchorId
      : selectedActivityId;

  return {
    ...state,
    activities: activities.map((activity) =>
      Object.freeze({
        ...activity,
        cells: activity.cells ? Object.freeze({ ...activity.cells }) : undefined,
        gantt: activity.gantt ? Object.freeze({ ...activity.gantt }) : undefined,
      }),
    ),
    selectedActivityId,
    selectedActivityIds,
    selectionAnchorId,
  };
}

export function withRelationships(
  state: WorkspaceState,
  relationships: readonly WorkspaceRelationshipRow[],
): WorkspaceState {
  const activityIds = new Set(state.activities.map((activity) => activity.id));
  const ids = new Set<string>();
  for (const relationship of relationships) {
    if (
      !relationship.id ||
      ids.has(relationship.id) ||
      !relationship.predecessorId ||
      !relationship.successorId ||
      relationship.predecessorId === relationship.successorId ||
      !activityIds.has(relationship.predecessorId) ||
      !activityIds.has(relationship.successorId) ||
      !["FS", "SS", "FF", "SF"].includes(relationship.type) ||
      !/^-?\d+(\.\d+)?$/.test(relationship.lagValue) ||
      !relationship.lagUnit ||
      !Number.isSafeInteger(relationship.recordRevision) ||
      relationship.recordRevision < 1
    ) {
      throw new Error("INVALID_WORKSPACE_RELATIONSHIPS");
    }
    ids.add(relationship.id);
  }
  return {
    ...state,
    relationships: relationships.map((relationship) => Object.freeze({ ...relationship })),
  };
}

function validateContext(context: ProjectContext): void {
  if (
    !context.tenant_id ||
    !context.project_id ||
    !Number.isInteger(context.revision) ||
    context.revision < 0
  ) {
    throw new Error("INVALID_PROJECT_CONTEXT");
  }
}

function validateGanttData(gantt: WorkspaceGanttData): void {
  const start = Date.parse(gantt.start);
  const finish = Date.parse(gantt.finish);
  if (
    !gantt.start ||
    !gantt.finish ||
    Number.isNaN(start) ||
    Number.isNaN(finish) ||
    finish < start ||
    !Number.isFinite(gantt.progressPercent) ||
    gantt.progressPercent < 0 ||
    gantt.progressPercent > 100 ||
    typeof gantt.critical !== "boolean"
  ) {
    throw new Error("INVALID_GANTT_DATA");
  }
}

function validateCells(cells: Readonly<Record<string, WorkspaceCellValue>>): void {
  for (const [key, value] of Object.entries(cells)) {
    if (!key.trim()) {
      throw new Error("INVALID_ACTIVITY_CELL");
    }
    if (
      value !== null &&
      typeof value !== "string" &&
      typeof value !== "number" &&
      typeof value !== "boolean"
    ) {
      throw new Error("INVALID_ACTIVITY_CELL");
    }
    if (typeof value === "number" && !Number.isFinite(value)) {
      throw new Error("INVALID_ACTIVITY_CELL");
    }
  }
}