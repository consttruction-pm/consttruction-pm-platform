/**
 * The Tracking Layouts register window (Help v26 User Guide Ch.8 "Tracking Projects",
 * G57535-02, printed pp.1-31) — TRK-002.
 *
 * Citation rule for this file: the corpus is the committed `docs/reference/help/engineering-v26/pages.txt`,
 * chapter 8 begins at `\f` index 371, so index *n* carries the footer `Page {n-370} of 31`. Each
 * "printed Page k" below names a sentence read off that page, not a page guessed from a heading.
 *
 * Line 3's audit (`docs/workspace/evidence/line3-audit-followup-2026-12-07/
 * trk-002-tracking-layout-register.md`) left TRK-002 NOT_AUDITED for one reason: the register
 * was *reachable* — `construction_pm/http/tracking_layout_routes.py` serves all ten verbs and
 * the Postgres store keeps them across restarts — but nothing in the web client opened it, so
 * no operator could click "Enterprise, Tracking, then … View, Layout, Open". This module is
 * that window. It is the client half of the same contract, and it stays the client half:
 *
 *   - the vocabulary (four kinds, three availabilities, the pane per kind, the operator, sort,
 *     timescale and profile lists) is a copy of the model's tuples in
 *     `construction_pm/tracking_layout.py`, and the `/catalogue` response re-states the two
 *     that decide the shape of a layout — `kinds` (with the top pane each kind owns) and
 *     `availability` — so the window renders the server's answer when it has one;
 *   - every bound the form enforces (`LAYOUT_NAME_MAX`, `LAYOUT_COLUMNS_MAX`,
 *     `FILTER_ROWS_MAX`, contiguous column order, unique field ids, the unary-operator value
 *     ban) is the bound `TrackingLayout.validate()` refuses on, and the window refuses it
 *     first *with the field named* instead of letting a POST die with a code;
 *   - the register is presentation only. A layout document can never carry activity ids,
 *     dates or money (`_DOCUMENT_KEYS` is a strict allow-list), and this window never sends a
 *     key outside it, so a save cannot smuggle project data.
 *
 * Help basis, quoted where the UI wording comes from. Page numbers below are the printed footers
 * of the corpus, re-read page by page (the derivation is stated above; each quote was found on the
 * page it is attributed to):
 *   - p.1: "You can create four types of tracking layouts: Project Bar Charts, Project
 *     Gantt/Profiles, Project Tables, and Resource Analyses."
 *   - p.2 "Open a tracking layout": "Choose Enterprise, Tracking, then choose View, Layout,
 *     Open."; the same page defines the four kinds and tips that in the Open Layout dialog
 *     "[icon] identifies global tracking layouts. Layouts assigned to specific users are
 *     identified by [icon]" — the marker column here.
 *   - p.2 "Share a layout with other users": available to All Users when first created, or
 *     "Save an existing layout using a different name and then specify that it be available to
 *     All Users or Another User. If you specify Another User, select a specific user."; the
 *     three-row wording itself — "available to All Users, the Current User, or Another User. If
 *     you select Another User, click in the User field, then select the user" — is p.3, under
 *     "Save a tracking layout".
 *   - p.3: Save / Save As, Export ("The layout is saved in Primavera Layout File (.PLF)
 *     format"), Import, Delete ("Select the layout you want to delete, then click Delete.", then
 *     step 3 "Click Yes."), Expand All / Collapse All.
 *   - p.4: hide/show the bottom ("choose View, Show on Bottom, No Bottom Layout"), top and left
 *     columns ("Hide Left Columns"); "Change the table font, color, and row height"; "Define
 *     columns for a tracking layout".
 *   - p.6: "Filter a tracking layout" — the Parameter/Is/Value table, "select Any of the Following
 *     or All of the Following", the "Is column … search condition or comparison operator", Add,
 *     Delete, and the tip "To change the order of the filter criteria, select an item, then click
 *     [up]/[down]"; "Group and sort a tracking layout using standard settings" (project, EPS/WBS,
 *     OBS, WBS category).
 *   - p.7: "Group and sort a tracking layout using custom settings" ("View, Group and Sort By,
 *     Customize"); p.8 the timescale; p.11 "Project Gantt/Profiles" and the date format.
 *
 * Two words in this window are the contract's, not Help's, and are labelled as such where they
 * appear: the list operators "is one of"/"is not one of" (a whitespace-normalised search of
 * `pages.txt` finds them nowhere in the Engineering guide, so they trace to
 * `tracking_layout.FILTER_OPERATORS`, while p.6 only says the Is column takes "the filter's search
 * condition or comparison operator"), and the audit action names the register logs.
 *
 * What the register does *not* do, and the window says so rather than faking it: it has no
 * restore route (`/revisions` is read-only history), and a layout's kind cannot change after
 * creation because `KIND_TOP_PANE` ties the kind to the top window it may show.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { getWorkspaceLocaleDirection, translateWorkspaceUiText } from "./workspace-localization.js";
import type { P6Field } from "./p6-field-layout-foundation.js";
import {
  BAR_TIMESCALES,
  BOTTOM_LAYOUT_PANES,
  FILTER_COMBINATORS,
  FILTER_OPERATORS,
  GROUP_STANDARDS,
  LAYOUT_DATE_FORMATS,
  LAYOUT_SORT_DIRECTIONS,
  LAYOUT_SORTS,
  PROFILE_ACTUALS,
  PROFILE_BASIS,
  PROFILE_HISTOGRAMS,
  PROFILE_RESOURCE_CLASSES,
  PROFILE_SERIES_DEPICTIONS,
  PROFILE_SERIES_SOURCES,
  TIMESCALE_INCREMENTS,
  TRACKING_LAYOUT_AVAILABILITY,
  TRACKING_LAYOUT_COLUMNS_MAX,
  TRACKING_LAYOUT_FILTER_ROWS_MAX,
  TRACKING_LAYOUT_KINDS,
  TRACKING_LAYOUT_LIST_LIMIT_DEFAULT,
  TRACKING_LAYOUT_LIST_LIMIT_MAX,
  TRACKING_LAYOUT_NAME_MAX,
  TOP_LAYOUT_PANES,
  UNARY_FILTER_OPERATORS,
  VISIBILITY_EXPANDS,
  documentBody,
  deleteTrackingLayout,
  exportTrackingLayout,
  importTrackingLayout,
  listTrackingLayouts,
  loadTrackingLayoutCatalogue,
  loadTrackingLayoutRevisions,
  newLayoutDocument,
  openTrackingLayout,
  parseExchangeDocument,
  copyTrackingLayout,
  saveTrackingLayout,
  shareTrackingLayout,
  updateTrackingLayout,
} from "./tracking-layout-api.js";
import type {
  GanttBarDraft,
  LayoutColumnDraft,
  LayoutFilterDraft,
  LayoutPane,
  LayoutPaneDraft,
  ProfileOptionsDraft,
  TrackingLayoutAvailability,
  TrackingLayoutCatalogue,
  TrackingLayoutDocument,
  TrackingLayoutEntry,
  TrackingLayoutKind,
  TrackingLayoutRevisions,
  TrackingExchangeDocument,
} from "./tracking-layout-api.js";

/** The three panes of the window: the Open dialog, the layout editor, the revision history. */
export type TrackingLayoutsTab = "open" | "design" | "revisions";

/**
 * The layout an Issue Navigator jump asked this register to open.
 *
 * Help's Tracking button "display[s] the selected issue's details with its assigned tracking
 * layout" (Issue Navigator dialog box, printed Page 92 of 187), so the jump has to land on a
 * document, not merely on the list. The register opens from a command rather than from a project
 * tab, so the request is parked here and claimed by the first read that runs. One register is on
 * screen at a time, which is why a single slot is enough — and why the request is spent on that
 * read whether or not the list held the id, exactly as the Project Issues register spends a jump
 * for a record that was deleted in the meantime.
 */
let pendingLayoutReveal: string | null = null;

export function requestTrackingLayoutReveal(layoutId: string): void {
  pendingLayoutReveal = layoutId.trim() || null;
}

/** Spend the parked request, so a repaint of the register cannot repeat the same jump. */
export function takeTrackingLayoutReveal(): string | null {
  const wanted = pendingLayoutReveal;
  pendingLayoutReveal = null;
  return wanted;
}

export type TrackingLayoutsWindowOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** Only disables the write controls a reader would be refused on anyway; the server decides. */
  canRecord: boolean;
  /**
   * `p6-field-registry.v1` fields when the workspace has them. They name the columns and
   * filter fields the activities table can actually render; without them the window still
   * works but the field lists are free text, because the register itself stores any
   * non-blank field id.
   */
  fields?: readonly P6Field[];
  /** The signed-in account, so the "Current User" row can name it (printed Page 3's wording). */
  currentUserId?: string;
  /**
   * The directory behind the "Another User" field (printed Page 3: "If you select Another User,
   * click in the User field, then select the user"). It is a loader rather than a list because
   * `GET /p6/users` is an admin route: a tracker's account reads the layout register but not the
   * directory, and the window then falls back to an id field instead of pretending the names
   * arrived.
   */
  users?: () => Promise<readonly TrackingLayoutUser[]>;
  onClosed?: () => void;
};

/** What the availability picker needs from the directory; the caller decides where it comes from. */
export type TrackingLayoutUser = { userId: string; loginName: string; personalName?: string };

/** The window's working copy: the wire document with mutable arrays, the shape the form edits. */
export type TrackingLayoutDraft = {
  layout_id: string;
  name: string;
  kind: TrackingLayoutKind;
  available_to: TrackingLayoutAvailability;
  shared_user_id: string | null;
  revision: number;
  top: LayoutPaneDraft;
  bottom: LayoutPaneDraft;
  visibility_expand: string;
  group_sort: { standard: string; sort: string; direction: string };
  timescale: { major: string; minor: string; date_format: string };
  filter: LayoutFilterDraft;
  notes: string | null;
};

export type TrackingLayoutProblem = { field: string; code: string };

type Notice = { kind: "ok" | "warn" | "error"; message: string };

// ---------------------------------------------------------------- labels

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Help's own words for the four kinds (p.2 "Types of tracking layouts", summarised on p.1). */
const KIND_LABELS: Record<string, { en: string; fa: string }> = {
  "project-table": { en: "Project Table", fa: "جدول پروژه" },
  "project-bar-chart": { en: "Project Bar Chart", fa: "نمودار میله‌ای پروژه" },
  "project-gantt-profile": { en: "Project Gantt/Profile", fa: "گانت/پروفایل پروژه" },
  "resource-analysis": { en: "Resource Analysis", fa: "تحلیل منابع" },
};

/** p.2: "available to All Users, the Current User, or Another User". */
const AVAILABILITY_LABELS: Record<string, { en: string; fa: string }> = {
  "current-user": { en: "Current User", fa: "کاربر فعلی" },
  "all-users": { en: "All Users", fa: "همهٔ کاربران" },
  "another-user": { en: "Another User", fa: "کاربر دیگر" },
};

const PANE_LABELS: Record<string, { en: string; fa: string }> = {
  table: { en: "Table", fa: "جدول" },
  "bar-chart": { en: "Bar Chart", fa: "نمودار میله‌ای" },
  gantt: { en: "Gantt Chart", fa: "نمودار گانت" },
  profile: { en: "Profile", fa: "پروفایل" },
  spreadsheet: { en: "Spreadsheet", fa: "صفحه گسترده" },
  hidden: { en: "No Bottom Layout", fa: "بدون چیدمان پایینی" },
  timesheet: { en: "Timesheet", fa: "برگه ساعت کار" },
};

const GROUP_LABELS: Record<string, { en: string; fa: string }> = {
  none: { en: "Custom / none", fa: "سفارشی / بدون" },
  project: { en: "Project", fa: "پروژه" },
  "eps-wbs": { en: "EPS/WBS", fa: "EPS/WBS" },
  obs: { en: "OBS", fa: "OBS" },
  "wbs-category": { en: "WBS Category", fa: "دستهٔ WBS" },
};

const SORT_LABELS: Record<string, { en: string; fa: string }> = {
  activity_id: { en: "Activity ID", fa: "شناسهٔ فعالیت" },
  name: { en: "Name", fa: "نام" },
  start: { en: "Start", fa: "آغاز" },
  finish: { en: "Finish", fa: "پایان" },
  total_float: { en: "Total Float", fa: "شناوری کل" },
  percent_complete: { en: "Total Path Float", fa: "شناوری مسیر کل" },
  status: { en: "Status", fa: "وضعیت" },
};

const INCREMENT_LABELS: Record<string, { en: string; fa: string }> = {
  day: { en: "Day", fa: "روز" },
  week: { en: "Week", fa: "هفته" },
  month: { en: "Month", fa: "ماه" },
  quarter: { en: "Quarter", fa: "فصل" },
  year: { en: "Year", fa: "سال" },
  "fiscal-year": { en: "Fiscal Year", fa: "سال مالی" },
  "fiscal-period": { en: "Fiscal Period", fa: "دورهٔ مالی" },
};

const BAR_TIMESCALE_LABELS: Record<string, { en: string; fa: string }> = {
  current: { en: "Current", fa: "جاری" },
  forecast: { en: "Forecast", fa: "پیش‌بینی" },
  expected: { en: "Expected", fa: "انتظاری" },
  target: { en: "Target", fa: "هدف" },
  actual: { en: "Actual", fa: "عملی" },
  remaining: { en: "Remaining", fa: "باقی‌مانده" },
  projected: { en: "Projected", fa: "پیش‌شمول" },
};

const SERIES_SOURCE_LABELS: Record<string, { en: string; fa: string }> = {
  baseline: { en: "Baseline", fa: "خط مبنا" },
  actual: { en: "Actual", fa: "عملی" },
  remaining: { en: "Remaining", fa: "باقی‌مانده" },
  forecast: { en: "Forecast", fa: "پیش‌بینی" },
  projected: { en: "Projected", fa: "پیش‌شمول" },
};

const RESOURCE_CLASS_LABELS: Record<string, { en: string; fa: string }> = {
  labor: { en: "Labor", fa: "نیروی انسانی" },
  nonlabor: { en: "Nonlabor", fa: "غیرنیروی انسانی" },
  material: { en: "Material", fa: "مصالح" },
  expense: { en: "Expense", fa: "هزینه" },
};

function say(locale: string, en: string, fa: string): string {
  return translateWorkspaceUiText(locale as never, en, fa);
}

function pair(
  table: Record<string, { en: string; fa: string }>,
  key: string,
  locale: string,
): string {
  const entry = table[key];
  return entry ? say(locale, entry.en, entry.fa) : key;
}

export function layoutKindLabel(kind: string, locale: string): string {
  return pair(KIND_LABELS, kind, locale);
}

export function layoutAvailabilityLabel(availability: string, locale: string): string {
  return pair(AVAILABILITY_LABELS, availability, locale);
}

export function layoutPaneLabel(pane: string, locale: string): string {
  return pair(PANE_LABELS, pane, locale);
}

export function layoutGroupLabel(standard: string, locale: string): string {
  return pair(GROUP_LABELS, standard, locale);
}

export function layoutSortLabel(sort: string, locale: string): string {
  return pair(SORT_LABELS, sort, locale);
}

export function layoutIncrementLabel(increment: string, locale: string): string {
  return pair(INCREMENT_LABELS, increment, locale);
}

export function layoutBarTimescaleLabel(timescale: string, locale: string): string {
  return pair(BAR_TIMESCALE_LABELS, timescale, locale);
}

export function layoutSeriesSourceLabel(source: string, locale: string): string {
  return pair(SERIES_SOURCE_LABELS, source, locale);
}

export function layoutResourceClassLabel(resourceClass: string, locale: string): string {
  return pair(RESOURCE_CLASS_LABELS, resourceClass, locale);
}

/** p.6 step 2: "select Any of the Following or All of the Following". */
export function layoutCombinatorLabel(combinator: string, locale: string): string {
  return combinator === "any"
    ? say(locale, "Any of the following", "هریک از موارد زیر")
    : say(locale, "All of the following", "همهٔ موارد زیر");
}

/** p.6 step 4 names the column "Is"; the operators are the register's own comparison set. */
export function layoutOperatorLabel(operator: string, locale: string): string {
  const labels: Record<string, { en: string; fa: string }> = {
    is: { en: "is", fa: "equals" },
    "is not": { en: "is not", fa: "not equals" },
    "is one of": { en: "is one of", fa: "in" },
    "is not one of": { en: "is not one of", fa: "not in" },
    contains: { en: "contains", fa: "contains" },
    "does not contain": { en: "does not contain", fa: "not contains" },
    "begins with": { en: "begins with", fa: "begins" },
    "ends with": { en: "ends with", fa: "ends" },
    "is greater than": { en: "is greater than", fa: ">" },
    "is greater than or equal to": { en: "is greater than or equal to", fa: ">=" },
    "is less than": { en: "is less than", fa: "<" },
    "is less than or equal to": { en: "is less than or equal to", fa: "<=" },
    "is empty": { en: "is empty", fa: "empty" },
    "is not empty": { en: "is not empty", fa: "not empty" },
  };
  const entry = labels[operator];
  return entry ? say(locale, entry.en, entry.fa) : operator;
}

/** p.2 and its Open Layout tip: a global layout is the one available to All Users. */
export function isGlobalLayout(entry: Pick<TrackingLayoutEntry, "available_to">): boolean {
  return entry.available_to === "all-users";
}

/** The marker column's glyph, so the list reads like Help's Open Layout dialog. */
export function layoutMarker(entry: Pick<TrackingLayoutEntry, "available_to">, locale: string): string {
  return isGlobalLayout(entry)
    ? say(locale, "Global layout", "چیدمان سراسری")
    : say(locale, "User layout", "چیدمان کاربر");
}

// ---------------------------------------------------------------- drafts

function cloneColumn(column: LayoutColumnDraft): LayoutColumnDraft {
  return { ...column };
}

function cloneSeries(item: ProfileOptionsDraft["series"][number]): ProfileOptionsDraft["series"][number] {
  return { ...item };
}

function cloneProfile(profile: ProfileOptionsDraft | null): ProfileOptionsDraft | null {
  if (profile === null) return null;
  return {
    basis: profile.basis,
    actuals: profile.actuals,
    resource_classes: [...profile.resource_classes],
    series: profile.series.map(cloneSeries),
    earned_value_cumulative: profile.earned_value_cumulative,
    histogram: profile.histogram,
  };
}

/** The stored pane, loosened back into the shape the form edits. */
export function paneDraft(pane: LayoutPane | LayoutPaneDraft): LayoutPaneDraft {
  return {
    pane: pane.pane,
    visible: pane.visible,
    show_left_columns: pane.show_left_columns,
    columns: pane.columns.map(cloneColumn),
    bars: pane.bars.map((bar) => ({ ...bar })),
    timescale_fields: [...pane.timescale_fields],
    profile: cloneProfile((pane.profile ?? null) as ProfileOptionsDraft | null),
  };
}

/** The document the register answered with, as the draft the Design tab edits. */
export function draftFromDocument(layout: TrackingLayoutDocument): TrackingLayoutDraft {
  return {
    layout_id: layout.layout_id,
    name: layout.name,
    kind: layout.kind as TrackingLayoutKind,
    available_to: layout.available_to as TrackingLayoutAvailability,
    shared_user_id: layout.shared_user_id,
    revision: layout.revision,
    top: paneDraft(layout.top),
    bottom: paneDraft(layout.bottom),
    visibility_expand: layout.visibility_expand,
    group_sort: { ...layout.group_sort },
    timescale: { ...layout.timescale },
    filter: { combinator: layout.filter.combinator, rows: layout.filter.rows.map((row) => ({ ...row })) },
    notes: layout.notes,
  };
}

/**
 * A new layout, built by the register's own default document so the window cannot invent a
 * shape the model would refuse: `KIND_TOP_PANE` still decides the top pane, and every other
 * value is the one `newLayoutDocument` writes for an untouched layout.
 *
 * The identity stays empty because `POST` assigns it (`layout_id or self._new_id()` and
 * `revision 0` in `TrackingLayoutService.save_layout`); a draft that carried either would be a
 * claim the create route has no reason to accept, and `draftCreateBody` drops both keys.
 */
export function newLayoutDraft(kind: TrackingLayoutKind, name: string): TrackingLayoutDraft {
  const body = newLayoutDocument(kind, name);
  return draftFromDocument({ ...body, layout_id: "", revision: 0 } as unknown as TrackingLayoutDocument);
}

/**
 * The document the `PUT` sends: the form's edits plus the revision being *created*.
 *
 * `TrackingLayoutSqliteStore.save` reads the submitted revision as the head it is writing
 * (`if layout.revision != head_revision + 1: TRACKING_LAYOUT_REVISION_CONFLICT`), and the route's
 * own cycle test saves `{"revision": 1}` over a head of 0 (tests/test_tracking_layout_http_routes.py,
 * "Save the next revision"). Sending the revision the window opened at would make every Save a
 * stale write. The replay branch above it is what keeps a retry cheap: the same next revision with
 * the same canonical body returns the stored head rather than stacking a second revision.
 */
export function draftUpdateDocument(draft: TrackingLayoutDraft): TrackingLayoutDocument {
  return { ...draft, revision: draft.revision + 1 } as unknown as TrackingLayoutDocument;
}

/** The body the `PUT` sends: the form's edits at the revision being created. */
export function draftUpdateBody(draft: TrackingLayoutDraft): Record<string, unknown> {
  return documentBody({ ...draftUpdateDocument(draft), top: draft.top, bottom: draft.bottom });
}

/** The draft the `POST` sends: the same document without the identity the register assigns. */
export function draftCreateBody(draft: TrackingLayoutDraft): Record<string, unknown> {
  return newLayoutDocument(draft.kind, draft.name, {
    available_to: draft.available_to,
    shared_user_id: sharedUserFor(draft.available_to, draft.shared_user_id),
    notes: draft.notes,
    top: draft.top,
    bottom: draft.bottom,
    visibility_expand: draft.visibility_expand,
    group_sort: draft.group_sort,
    timescale: draft.timescale,
    filter: draft.filter,
  });
}

/**
 * The user the register may be told about, given the audience it is being written for.
 *
 * `TrackingLayout.validate` refuses an id that comes with any audience but "another-user"
 * (`TRACKING_LAYOUT_SHARED_USER_FORBIDDEN`, src/construction_pm/tracking_layout.py:570, pinned by
 * tests/test_tracking_layout_store.py::test_sharing_lands_as_a_new_revision_and_keeps_the_old_audience),
 * and the draft keeps the id the operator picked last even once the field is hidden. So the id
 * travels with the audience that gives it meaning and nowhere else; a window switched back to
 * All Users sends a null, not the ghost of the previous share.
 */
export function sharedUserFor(
  availability: TrackingLayoutAvailability,
  userId: string | null | undefined,
): string | null {
  if (availability !== "another-user") return null;
  const trimmed = (userId ?? "").trim();
  return trimmed === "" ? null : trimmed;
}

/** p.2: "Save an existing layout using a different name" — the `/copy` body. */
export function saveAsBody(
  name: string,
  availability: TrackingLayoutAvailability,
  userId: string | null,
): { name: string; available_to: string; shared_user_id: string | null } {
  return { name: name.trim(), available_to: availability, shared_user_id: sharedUserFor(availability, userId) };
}

/** p.2: changing only the availability of a stored layout — the `/share` body. */
export function shareBody(
  availability: TrackingLayoutAvailability,
  userId: string | null,
  revision: number,
): { available_to: string; shared_user_id: string | null; revision: number } {
  return { available_to: availability, shared_user_id: sharedUserFor(availability, userId), revision };
}

/** The list limit the route accepts (`_limit` clamps the same way; the window shows the clamp). */
export function clampLayoutLimit(raw: unknown): number {
  const value = typeof raw === "number" ? raw : Number.parseInt(String(raw ?? ""), 10);
  if (!Number.isFinite(value)) return TRACKING_LAYOUT_LIST_LIMIT_DEFAULT;
  return Math.max(1, Math.min(TRACKING_LAYOUT_LIST_LIMIT_MAX, Math.trunc(value)));
}

/**
 * The Open dialog's own filtering. `GET /p6/tracking-layouts` has no search parameter — only
 * `kind` and `limit` — so the name filter is what the window does to the rows it was given,
 * and the kind filter is sent as well so a large register is not truncated to the wrong page.
 */
export function filterLayoutEntries(
  entries: readonly TrackingLayoutEntry[],
  options: { kind: string; query: string },
): TrackingLayoutEntry[] {
  const query = options.query.trim().toLowerCase();
  return entries.filter((entry) => {
    if (options.kind && entry.kind !== options.kind) return false;
    if (!query) return true;
    return entry.name.toLowerCase().includes(query) || entry.owner.toLowerCase().includes(query);
  });
}

/**
 * The fields a column may name. The register stores any non-blank field id, so without the
 * field registry the window still edits what the layout already holds; the picker is only
 * about what can be *added*.
 */
export function availableLayoutFields(
  fields: readonly P6Field[],
  pane: LayoutPaneDraft,
): P6Field[] {
  const used = new Set(pane.columns.map((column) => column.field_id));
  return fields.filter((field) => !used.has(field.field_id));
}

/** p.4: a filter names a field; `filterable === false` is the registry saying it cannot. */
export function filterableLayoutFields(fields: readonly P6Field[]): P6Field[] {
  return fields.filter((field) => field.filterable !== false);
}

/** The value control Help's Value column implies: an enum field is picked, not typed. */
export function layoutFieldAllowedValues(field: P6Field | undefined): readonly string[] {
  return field && Array.isArray(field.allowed_values) ? field.allowed_values : [];
}

/** The server refuses a value for these (`TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN`). */
export function operatorTakesNoValue(operator: string): boolean {
  return UNARY_FILTER_OPERATORS.includes(operator);
}

/**
 * The two operators that compare against a *list* of values, which the register stores as one
 * comma-joined string (`tracking_layout.LayoutFilterRow.value` is a plain optional string, so the
 * list is presentation, not a wire type). The words are the contract's, not Help's: p.6 only says
 * the Is column takes "the filter's search condition or comparison operator", and neither phrase
 * "is one of" nor "is not one of" occurs anywhere in `pages.txt`, so this cites
 * `tracking_layout.FILTER_OPERATORS` rather than a page.
 */
export const LIST_FILTER_OPERATORS: readonly string[] = ["is one of", "is not one of"];

/** The stored comma list as the tokens it holds, trimmed and without blanks. */
export function splitFilterValue(value: string | null): string[] {
  if (!value) return [];
  return value
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item !== "");
}

/** Does this comparison want a value list rather than a single value? */
export function operatorTakesValueList(operator: string): boolean {
  return LIST_FILTER_OPERATORS.includes(operator);
}

/**
 * The Value cell as the register stores it. A multiple selection contributes every chosen token
 * joined by ", "; anything else contributes its own text, and an empty control stores no value.
 */
export function filterValueFrom(target: HTMLElement, fallback: string): string | null {
  const select = target as HTMLSelectElement;
  if (select.multiple) {
    const picked = Array.from(select.selectedOptions ?? [])
      .map((option) => option.value)
      .filter((item) => item !== "");
    return picked.length > 0 ? picked.join(", ") : null;
  }
  return fallback === "" ? null : fallback;
}

/**
 * The selector that finds the same control again after a re-render.
 *
 * The window's controls are identified by one dataset attribute plus the numbered row they sit in,
 * so those two are enough to name a field again; anything without either (a button, a table) is not
 * a place the operator is typing, so it does not need restoring.
 */
export function focusSelectorOf(
  dataset: Record<string, string | undefined>,
  row: string | undefined,
): string | null {
  const named: Array<[string, string]> = [
    ["trklCell", "data-trkl-cell"],
    ["trklColumn", "data-trkl-column"],
    ["trklBar", "data-trkl-bar"],
    ["trklFilter", "data-trkl-filter"],
    ["trklSeries", "data-trkl-series"],
    ["trklProfileClass", "data-trkl-profile-class"],
    ["trklImport", "data-trkl-import"],
  ];
  for (const [key, attribute] of named) {
    const value = dataset[key];
    if (!value) continue;
    const scoped = row === undefined ? "" : `[data-trkl-index="${esc(row)}"] `;
    return `${scoped}[${attribute}="${esc(value)}"]`;
  }
  return null;
}

/** p.6 tip "To change the order of the filter criteria, select an item, then click [up]/[down]". */
export function moveFilterRow(
  filter: LayoutFilterDraft,
  index: number,
  delta: number,
): LayoutFilterDraft {
  const rows = [...filter.rows];
  if (index < 0 || index >= rows.length) return { ...filter, rows };
  const target = Math.max(0, Math.min(rows.length - 1, index + delta));
  if (target === index) return { ...filter, rows };
  const [moved] = rows.splice(index, 1);
  rows.splice(target, 0, moved);
  return { ...filter, rows };
}

/** Column order must stay contiguous (`TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED`). */
export function movePaneColumn(
  pane: LayoutPaneDraft,
  index: number,
  delta: number,
): LayoutPaneDraft {
  const columns = [...pane.columns];
  if (index < 0 || index >= columns.length) return { ...pane, columns };
  const target = Math.max(0, Math.min(columns.length - 1, index + delta));
  if (target === index) return { ...pane, columns };
  const [moved] = columns.splice(index, 1);
  columns.splice(target, 0, moved);
  return { ...pane, columns: columns.map((column, position) => ({ ...column, order: position })) };
}

/** The column the add-row writes: defaults are the ones a P6 table shows for a new field. */
export function newColumn(fieldId: string, label: string | null, position: number): LayoutColumnDraft {
  return {
    field_id: fieldId,
    visible: true,
    order: position,
    label,
    width: 14,
    alignment: "start",
    pinned: false,
    frozen: false,
  };
}

/**
 * A bar row for the Gantt/bar-chart panes (p.10: "You can include up to three bars for any data
 * category"): the id is derived from the name.
 */
export function newBar(name: string, index: number): GanttBarDraft {
  const slug = name.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return {
    bar_id: slug || `bar-${index + 1}`,
    name: name.trim(),
    timescale: "current",
    filter_id: null,
    visible: true,
  };
}

/** A filter row (p.6): an empty Parameter/Is/Value triple the user fills in. */
export function newFilterRow(): LayoutFilterDraft["rows"][number] {
  return { field: "", is: "is", value: null };
}

/** The kind's top pane, straight from the model's mapping the catalogue also reports. */
export function topPaneForKind(
  kind: string,
  catalogue: TrackingLayoutCatalogue | null,
): string {
  const fromCatalogue = catalogue?.kinds.find((item) => item.kind === kind)?.top_pane;
  if (fromCatalogue) return fromCatalogue;
  return kind === "project-bar-chart"
    ? "bar-chart"
    : kind === "project-gantt-profile" || kind === "resource-analysis"
      ? "gantt"
      : "table";
}

/** The bottom panes the kind may show, from the catalogue when the server supplied it. */
export function bottomPanesForKind(
  kind: string,
  catalogue: TrackingLayoutCatalogue | null,
): readonly string[] {
  const fromCatalogue = catalogue?.kinds.find((item) => item.kind === kind)?.bottom_panes;
  if (fromCatalogue && fromCatalogue.length > 0) return fromCatalogue;
  if (kind === "project-table") return ["hidden"];
  return BOTTOM_LAYOUT_PANES;
}

/**
 * The refusals `TrackingLayout.validate()` would answer with, found before the request goes
 * out. The codes are the server's so the two halves name the same problem.
 */
export function validateLayoutDraft(draft: TrackingLayoutDraft): TrackingLayoutProblem[] {
  const problems: TrackingLayoutProblem[] = [];
  const name = draft.name.trim();
  if (!name || name !== draft.name || name.length > TRACKING_LAYOUT_NAME_MAX) {
    problems.push({ field: "name", code: "TRACKING_LAYOUT_NAME" });
  }
  if (!TRACKING_LAYOUT_KINDS.includes(draft.kind)) problems.push({ field: "kind", code: "TRACKING_LAYOUT_KIND" });
  const availability = TRACKING_LAYOUT_AVAILABILITY as readonly string[];
  if (!availability.includes(draft.available_to)) {
    problems.push({ field: "available_to", code: "TRACKING_LAYOUT_AVAILABILITY" });
  }
  if (draft.available_to === "another-user" && !(draft.shared_user_id ?? "").trim()) {
    problems.push({ field: "shared_user_id", code: "TRACKING_LAYOUT_SHARED_USER_REQUIRED" });
  }
  if (draft.available_to !== "another-user" && (draft.shared_user_id ?? "").trim()) {
    problems.push({ field: "shared_user_id", code: "TRACKING_LAYOUT_SHARED_USER_FORBIDDEN" });
  }
  if (!VISIBILITY_EXPANDS.includes(draft.visibility_expand as never)) {
    problems.push({ field: "visibility_expand", code: "TRACKING_LAYOUT_VISIBILITY_EXPAND" });
  }
  for (const [side, pane] of [["top", draft.top], ["bottom", draft.bottom]] as const) {
    const panes: readonly string[] = side === "top" ? TOP_LAYOUT_PANES : BOTTOM_LAYOUT_PANES;
    if (!panes.includes(pane.pane)) problems.push({ field: `${side}.pane`, code: "TRACKING_LAYOUT_PANE" });
    if (side === "top" && pane.pane !== topPaneForKind(draft.kind, null)) {
      problems.push({ field: "top.pane", code: "TRACKING_LAYOUT_KIND_PANE_MISMATCH" });
    }
    if (pane.columns.length > TRACKING_LAYOUT_COLUMNS_MAX) {
      problems.push({ field: `${side}.columns`, code: "TRACKING_LAYOUT_COLUMNS_LIMIT" });
    }
    const ids = pane.columns.map((column) => column.field_id);
    if (ids.some((id) => !id.trim() || id.length > 120)) {
      problems.push({ field: `${side}.columns`, code: "TRACKING_LAYOUT_COLUMN_FIELD" });
    }
    if (new Set(ids).size !== ids.length) {
      problems.push({ field: `${side}.columns`, code: "TRACKING_LAYOUT_COLUMN_DUPLICATE" });
    }
    if (pane.columns.map((column, position) => column.order === position).includes(false)) {
      problems.push({ field: `${side}.columns`, code: "TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED" });
    }
    if (pane.columns.some((column) => !["start", "center", "end"].includes(column.alignment) || column.width < 0)) {
      problems.push({ field: `${side}.columns`, code: "TRACKING_LAYOUT_COLUMN_PRESENTATION" });
    }
    if (pane.bars.some((bar) => !bar.name.trim() || bar.name.length > TRACKING_LAYOUT_NAME_MAX)) {
      problems.push({ field: `${side}.bars`, code: "TRACKING_LAYOUT_BAR_NAME" });
    }
    if (pane.bars.some((bar) => !BAR_TIMESCALES.includes(bar.timescale as never))) {
      problems.push({ field: `${side}.bars`, code: "TRACKING_LAYOUT_BAR_TIMESCALE" });
    }
    if (pane.timescale_fields.some((field) => !field.trim())) {
      problems.push({ field: `${side}.timescale_fields`, code: "TRACKING_LAYOUT_TIMESCALE_FIELD" });
    }
    const profile = pane.profile;
    if (profile !== null) {
      if (!PROFILE_BASIS.includes(profile.basis as never)) {
        problems.push({ field: `${side}.profile.basis`, code: "TRACKING_LAYOUT_PROFILE_BASIS" });
      }
      if (!PROFILE_ACTUALS.includes(profile.actuals as never)) {
        problems.push({ field: `${side}.profile.actuals`, code: "TRACKING_LAYOUT_PROFILE_ACTUALS" });
      }
      if (!PROFILE_HISTOGRAMS.includes(profile.histogram as never)) {
        problems.push({ field: `${side}.profile.histogram`, code: "TRACKING_LAYOUT_PROFILE_HISTOGRAM" });
      }
      if (profile.resource_classes.some((item) => !PROFILE_RESOURCE_CLASSES.includes(item as never))) {
        problems.push({ field: `${side}.profile.resource_classes`, code: "TRACKING_LAYOUT_PROFILE_RESOURCE_CLASS" });
      }
      if (
        profile.series.some(
          (item) =>
            !PROFILE_SERIES_SOURCES.includes(item.source as never) ||
            !PROFILE_SERIES_DEPICTIONS.includes(item.depiction as never),
        )
      ) {
        problems.push({ field: `${side}.profile.series`, code: "TRACKING_LAYOUT_PROFILE_SERIES" });
      }
    }
  }
  if (!GROUP_STANDARDS.includes(draft.group_sort.standard as never)) {
    problems.push({ field: "group_sort.standard", code: "TRACKING_LAYOUT_GROUP_STANDARD" });
  }
  if (!LAYOUT_SORTS.includes(draft.group_sort.sort as never)) {
    problems.push({ field: "group_sort.sort", code: "TRACKING_LAYOUT_SORT" });
  }
  if (!LAYOUT_SORT_DIRECTIONS.includes(draft.group_sort.direction as never)) {
    problems.push({ field: "group_sort.direction", code: "TRACKING_LAYOUT_SORT_DIRECTION" });
  }
  if (
    !TIMESCALE_INCREMENTS.includes(draft.timescale.major as never) ||
    !TIMESCALE_INCREMENTS.includes(draft.timescale.minor as never)
  ) {
    problems.push({ field: "timescale", code: "TRACKING_LAYOUT_TIMESCALE_INCREMENT" });
  }
  if (!LAYOUT_DATE_FORMATS.includes(draft.timescale.date_format as never)) {
    problems.push({ field: "timescale.date_format", code: "TRACKING_LAYOUT_DATE_FORMAT" });
  }
  const filter = draft.filter;
  if (!FILTER_COMBINATORS.includes(filter.combinator as never)) {
    problems.push({ field: "filter.combinator", code: "TRACKING_LAYOUT_FILTER_COMBINATOR" });
  }
  if (filter.rows.length > TRACKING_LAYOUT_FILTER_ROWS_MAX) {
    problems.push({ field: "filter.rows", code: "TRACKING_LAYOUT_FILTER_ROWS_LIMIT" });
  }
  filter.rows.forEach((row, index) => {
    if (!row.field.trim() || row.field.length > 120) {
      problems.push({ field: `filter.rows.${index}.field`, code: "TRACKING_LAYOUT_FILTER_FIELD" });
    }
    if (!FILTER_OPERATORS.includes(row.is as never)) {
      problems.push({ field: `filter.rows.${index}.is`, code: "TRACKING_LAYOUT_FILTER_OPERATOR" });
    }
    if (operatorTakesNoValue(row.is)) {
      if (row.value !== null) {
        problems.push({ field: `filter.rows.${index}.value`, code: "TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN" });
      }
    } else if (row.value === null || row.value === "") {
      problems.push({ field: `filter.rows.${index}.value`, code: "TRACKING_LAYOUT_FILTER_VALUE_REQUIRED" });
    }
  });
  return problems;
}

/** The window's text for one refusal, in Help's terms where Help names the control. */
export function layoutProblemText(problem: TrackingLayoutProblem, locale: string): string {
  const field = problem.field;
  const messages: Record<string, { en: string; fa: string }> = {
    TRACKING_LAYOUT_NAME: {
      en: `The layout name is required, must not gain or lose spaces, and must be ${TRACKING_LAYOUT_NAME_MAX} characters or fewer`,
      fa: `نام چیدمان لازم است، نباید فاصلهٔ اضافی داشته باشد و باید حداکثر ${TRACKING_LAYOUT_NAME_MAX} نویسه باشد`,
    },
    TRACKING_LAYOUT_SHARED_USER_REQUIRED: {
      en: "Another User needs a user in the User field (Help p.3: \"click in the User field, then select the user\")",
      fa: "برای «کاربر دیگر» باید یک کاربر در فیلد کاربر انتخاب شود",
    },
    TRACKING_LAYOUT_SHARED_USER_FORBIDDEN: {
      en: "Only Another User takes a user; Current User and All Users are audiences without one",
      fa: "فقط «کاربر دیگر» کاربر می‌گیرد؛ «کاربر فعلی» و «همهٔ کاربران» بدون کاربر هستند",
    },
    TRACKING_LAYOUT_KIND_PANE_MISMATCH: {
      en: "The Top Layout window must match the layout's kind",
      fa: "پنجرهٔ چیدمان بالایی باید با نوع چیدمان یکی باشد",
    },
    TRACKING_LAYOUT_COLUMN_DUPLICATE: { en: "A column cannot appear twice in one pane", fa: "یک ستون نمی‌تواند دوباره در یک پنل بیاید" },
    TRACKING_LAYOUT_COLUMN_FIELD: { en: "Every column needs a field", fa: "هر ستون باید یک فیلد داشته باشد" },
    TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED: { en: "Column order must be continuous", fa: "ترتیب ستون‌ها باید پیوسته باشد" },
    TRACKING_LAYOUT_COLUMNS_LIMIT: {
      en: `A pane holds at most ${TRACKING_LAYOUT_COLUMNS_MAX} columns`,
      fa: `هر پنل حداکثر ${TRACKING_LAYOUT_COLUMNS_MAX} ستون دارد`,
    },
    TRACKING_LAYOUT_COLUMN_PRESENTATION: {
      en: "Alignment is start, center or end, and the width cannot be negative",
      fa: "تراز فقط شروع، وسط یا پایان است و عرض نمی‌تواند منفی باشد",
    },
    TRACKING_LAYOUT_FILTER_ROWS_LIMIT: {
      en: `A filter holds at most ${TRACKING_LAYOUT_FILTER_ROWS_MAX} rows`,
      fa: `فیلتر حداکثر ${TRACKING_LAYOUT_FILTER_ROWS_MAX} سطر دارد`,
    },
    TRACKING_LAYOUT_FILTER_FIELD: { en: "Every filter row names a Parameter", fa: "هر سطر فیلتر باید یک پارامتر داشته باشد" },
    TRACKING_LAYOUT_FILTER_OPERATOR: { en: "The Is cell needs one of the listed comparisons", fa: "سلول «هست» باید یکی از مقایسه‌های فهرست‌شده باشد" },
    TRACKING_LAYOUT_FILTER_VALUE_REQUIRED: { en: "This comparison needs a Value", fa: "این مقایسه به یک مقدار نیاز دارد" },
    TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN: {
      en: "An empty/not-empty comparison takes no Value",
      fa: "مقایسهٔ خالی/پرشده هیچ مقدار نمی‌گیرد",
    },
    TRACKING_LAYOUT_BAR_NAME: { en: "Every bar needs a name", fa: "هر میله باید نام داشته باشد" },
    TRACKING_LAYOUT_BAR_TIMESCALE: { en: "A bar's timescale is one of Current, Forecast, Expected, Target, Actual, Remaining or Projected", fa: "مقیاس زمانی میله باید یکی از جاری، پیش‌بینی، انتظاری، هدف، عملی، باقی‌مانده یا پیش‌شمول باشد" },
    TRACKING_LAYOUT_TIMESCALE_FIELD: { en: "A timescale field cannot be blank", fa: "فیلد مقیاس زمانی نمی‌تواند خالی باشد" },
  };
  const entry = messages[problem.code];
  const detail = entry ? say(locale, entry.en, entry.fa) : problem.code;
  // A row-scoped refusal points at the row first: an operator reading "Filter row 3 · Value" knows
  // which line to look at, which the bare field label cannot say.
  const hint = problemRowHint(field, locale);
  if (hint) return `${hint}: ${detail}`;
  return `${fieldLabel(field, locale)}: ${detail}`;
}

const FIELD_LABELS: Record<string, { en: string; fa: string }> = {
  name: { en: "Name", fa: "نام" },
  kind: { en: "Type", fa: "نوع" },
  available_to: { en: "Available To", fa: "در دسترس" },
  shared_user_id: { en: "User", fa: "کاربر" },
  notes: { en: "Notes", fa: "یادداشت" },
  visibility_expand: { en: "Show", fa: "نمایش" },
  top: { en: "Top Layout window", fa: "پنجرهٔ چیدمان بالایی" },
  bottom: { en: "Bottom Layout window", fa: "پنجرهٔ چیدمان پایینی" },
  "top.pane": { en: "Top Layout window", fa: "پنجرهٔ چیدمان بالایی" },
  "bottom.pane": { en: "Bottom layout", fa: "چیدمان پایینی" },
  "top.columns": { en: "Top columns", fa: "ستون‌های بالایی" },
  "bottom.columns": { en: "Bottom columns", fa: "ستون‌های پایینی" },
  "top.bars": { en: "Bars", fa: "میله‌ها" },
  "bottom.bars": { en: "Bars", fa: "میله‌ها" },
  "top.timescale_fields": { en: "Timescale fields", fa: "فیلدهای مقیاس زمانی" },
  "bottom.timescale_fields": { en: "Timescale fields", fa: "فیلدهای مقیاس زمانی" },
  "group_sort.standard": { en: "Group By", fa: "گروه‌بندی" },
  "group_sort.sort": { en: "Sort By", fa: "مرتب‌سازی" },
  "group_sort.direction": { en: "Order", fa: "ترتیب" },
  timescale: { en: "Timescale", fa: "مقیاس زمانی" },
  "timescale.date_format": { en: "Date format", fa: "قالب تاریخ" },
  "filter.combinator": { en: "Filter", fa: "فیلتر" },
  "filter.rows": { en: "Filter", fa: "فیلتر" },
  field: { en: "Parameter", fa: "پارامتر" },
  is: { en: "Is", fa: "هست" },
  value: { en: "Value", fa: "مقدار" },
  columns: { en: "Columns", fa: "ستون‌ها" },
  bars: { en: "Bars", fa: "میله‌ها" },
  series: { en: "Series", fa: "سری‌ها" },
  profile: { en: "Profile Settings", fa: "تنظیمات پروفایل" },
};

/**
 * A problem's dotted field path as the control the operator can find: `top.columns` is the Top
 * Layout window's column table, `filter.rows.2.value` is the third filter row's Value cell.
 */
function fieldLabel(field: string, locale: string): string {
  const parts = field.split(".");
  for (let depth = parts.length; depth > 0; depth -= 1) {
    const key = parts.slice(0, depth).join(".");
    const entry = FIELD_LABELS[key];
    if (entry) return say(locale, entry.en, entry.fa);
  }
  const entry = FIELD_LABELS[parts[parts.length - 1]];
  return entry ? say(locale, entry.en, entry.fa) : field;
}

/** `filter.rows.2.value` → "Filter row 3 · Value", the line the operator can find. */
function problemRowHint(field: string, locale: string): string {
  const match = /^(\w+\.\w+)\.(\d+)\.(\w+)$/.exec(field);
  if (!match) return "";
  const label = fieldLabel(match[1], locale);
  // The cell is named by its own leaf: the longest-prefix walk would answer with the table
  // (`filter.rows.value` → "Filter") instead of the column inside the row.
  const leaf = FIELD_LABELS[match[3]];
  const column = leaf ? say(locale, leaf.en, leaf.fa) : fieldLabel(match[3], locale);
  return `${label} ${say(locale, "row", "سطر")} ${Number(match[2]) + 1} · ${column}`;
}

/** Export file name, in the shape the sibling column exchange already uses. */
export function layoutExchangeFileName(name: string): string {
  const slug = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9\u0600-\u06FF_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `${slug || "tracking-layout"}.cubi-tracking-layout.json`;
}

/**
 * An imported file, read before it is posted. The register validates the same document on the
 * server (`layout_from_exchange_document`); failing here turns a raw code into the message the
 * window can show, and never sends a body the importer would refuse.
 */
export function parseLayoutExchangeText(
  text: string,
):
  | { ok: true; document: TrackingExchangeDocument }
  | { ok: false; code: "TRACKING_LAYOUT_IMPORT_NOT_JSON" | "TRACKING_LAYOUT_IMPORT_SHAPE" } {
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return { ok: false, code: "TRACKING_LAYOUT_IMPORT_NOT_JSON" };
  }
  const document = parseExchangeDocument(parsed);
  if (document === null) return { ok: false, code: "TRACKING_LAYOUT_IMPORT_SHAPE" };
  return { ok: true, document };
}

// ---------------------------------------------------------------- mount

/**
 * The register window. Reads `GET /catalogue` then `GET /p6/tracking-layouts`, and from there
 * every verb the route table serves: open, save, save-as, share, export, import, delete,
 * revisions. Nothing here computes a layout's effect — the register is presentation, and the
 * window keeps it that way by only ever sending the document's own keys.
 */
export function mountWorkspaceTrackingLayoutsPage(
  host: HTMLElement,
  options: TrackingLayoutsWindowOptions,
): void {
  const { transport, context, locale, canRecord } = options;
  const fields = options.fields ?? [];
  const fieldById = new Map(fields.map((field) => [field.field_id, field]));

  const state: {
    status: "loading" | "ready" | "error";
    tab: TrackingLayoutsTab;
    errorCode: string | null;
    busy: boolean;
    notice: Notice | null;
    catalogue: TrackingLayoutCatalogue | null;
    list: TrackingLayoutEntry[];
    truncated: boolean;
    query: string;
    kindFilter: string;
    limit: number;
    selectedId: string;
    draft: TrackingLayoutDraft | null;
    dirty: boolean;
    problems: TrackingLayoutProblem[];
    newKind: TrackingLayoutKind;
    newName: string;
    newBar: string;
    addColumn: { top: string; bottom: string };
    importText: string;
    revisions: TrackingLayoutRevisions | null;
    users: readonly TrackingLayoutUser[];
    currentUserId: string;
  } = {
    status: "loading",
    tab: "open",
    errorCode: null,
    busy: false,
    notice: null,
    catalogue: null,
    list: [],
    truncated: false,
    query: "",
    kindFilter: "",
    limit: TRACKING_LAYOUT_LIST_LIMIT_DEFAULT,
    selectedId: "",
    draft: null,
    dirty: false,
    problems: [],
    newKind: "project-table",
    newName: "",
    newBar: "",
    addColumn: { top: "", bottom: "" },
    importText: "",
    revisions: null,
    users: [],
    currentUserId: options.currentUserId ?? "",
  };

  function errorMessage(result: ApiResult<unknown>): string {
    if (result.ok) return "";
    const code = result.error.code;
    const known: Record<string, { en: string; fa: string }> = {
      SESSION_REQUIRED: { en: "The session expired; sign in again to read the register", fa: "نشست تمام شده؛ برای خواندن دفترچه دوباره وارد شوید" },
      TRACKING_LAYOUT_NAME_EXISTS: { en: "A layout with that name already exists in this project", fa: "چیدمانی با این نام از قبل در این پروژه هست" },
      TRACKING_LAYOUT_REVISION_CONFLICT: { en: "Another user saved this layout first; re-open it before saving", fa: "این چیدمان توسط کاربر دیگری ذخیره شده؛ قبل از ذخیره دوباره باز کنید" },
      TRACKING_LAYOUT_NOT_FOUND: { en: "The layout is no longer in the register", fa: "چیدمان دیگر در دفترچه نیست" },
      TRACKING_LAYOUT_DELETE_GUARD: { en: "A layout assigned to a threshold, issue or project site cannot be deleted", fa: "چیدمانی که به آستانه، مسئله یا سایت پروژه بسته شده قابل حذف نیست" },
      TRACKING_LAYOUT_REVISION_REQUIRED: { en: "The register needs the revision the window was showing", fa: "دفترچه به ویرایشی که پنجره نمایش می‌داد نیاز دارد" },
    };
    const entry = known[code];
    return entry ? `${say(locale, entry.en, entry.fa)} (${code})` : code;
  }

  function setNotice(notice: Notice): void {
    state.notice = notice;
    render();
  }

  async function reload(): Promise<void> {
    state.busy = true;
    render();
    const [catalogue, list] = await Promise.all([
      loadTrackingLayoutCatalogue(transport, context),
      listTrackingLayouts(transport, context, { limit: state.limit, kind: state.kindFilter || null }),
    ]);
    state.busy = false;
    if (!catalogue.ok || !list.ok) {
      const code = (!catalogue.ok ? catalogue.error.code : (list as Extract<ApiResult<unknown>, { ok: false }>).error.code) ?? "unknown";
      state.errorCode = code;
      if (state.status === "ready") {
        // A re-read that drops must not rewrite a write the register already accepted. The witness
        // hit exactly this (run 9, S4): `POST …/share` answered 200, the background refresh behind
        // it failed, and clearing the notice left the frame in its full-page error state showing
        // only `NETWORK_ERROR` -- a refusal shape for a change that landed. The last good list stays
        // on screen, labelled as the last read, and the write's own answer stays in front of it.
        state.notice = {
          kind: "warn",
          message: `${state.notice?.kind === "ok" ? `${state.notice.message} ` : ""}${say(
            locale,
            `The list could not be refreshed (${code}); what is shown is the last read.`,
            `فهرست تازه‌خوانی نشد (${code}); نمایش‌داده‌شده آخرین خواندهٔ موفق است.`,
          )}`,
        };
        render();
        return;
      }
      state.status = "error";
      state.notice = null;
      render();
      return;
    }
    state.status = "ready";
    state.errorCode = null;
    state.catalogue = catalogue.data;
    state.list = [...list.data.layouts];
    state.truncated = state.list.length >= state.limit;
    if (!state.catalogue.kinds.some((item) => item.kind === state.newKind)) {
      state.newKind = (state.catalogue.kinds[0]?.kind ?? "project-table") as TrackingLayoutKind;
    }
    // A jump from the Issue Navigator is claimed here, on the read that first knows which layouts
    // this account can open. Not finding one is reported rather than ignored: the issue still
    // carries the reference, and the register is the place that says whether it resolves.
    const reveal = takeTrackingLayoutReveal();
    if (reveal && state.list.some((entry) => entry.layout_id === reveal)) {
      void openLayout(reveal);
      return;
    }
    if (reveal) {
      state.notice = {
        kind: "warn",
        message: say(
          locale,
          `The tracking layout the issue names (${reveal}) is not in this project's register.`,
          `چیدمان رهگیری که مسئله نام می‌برد (${reveal}) در دفترچهٔ این پروژه نیست.`,
        ),
      };
    }
    render();
  }

  async function openLayout(layoutId: string): Promise<void> {
    state.busy = true;
    render();
    const result = await openTrackingLayout(transport, context, layoutId);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: errorMessage(result) };
      render();
      return;
    }
    state.selectedId = layoutId;
    state.draft = draftFromDocument(result.data.layout);
    state.dirty = false;
    state.problems = [];
    state.tab = "design";
    state.revisions = null;
    state.notice = {
      kind: "ok",
      message: say(
        locale,
        `Opened "${result.data.layout.name}" (revision ${result.data.layout.revision}).`,
        `چیدمان «${result.data.layout.name}» (ویرایش ${result.data.layout.revision}) باز شد.`,
      ),
    };
    render();
  }

  async function loadRevisions(): Promise<void> {
    const layoutId = state.selectedId;
    if (!layoutId) return;
    state.busy = true;
    render();
    const result = await loadTrackingLayoutRevisions(transport, context, layoutId);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: errorMessage(result) };
      render();
      return;
    }
    state.revisions = result.data;
    state.tab = "revisions";
    render();
  }

  function applyDraft(next: TrackingLayoutDraft): void {
    state.draft = next;
    state.dirty = true;
    state.problems = validateLayoutDraft(next);
    render();
  }

  function patchTop(patch: Partial<LayoutPaneDraft>): void {
    if (!state.draft) return;
    applyDraft({ ...state.draft, top: { ...state.draft.top, ...patch } });
  }

  function patchBottom(patch: Partial<LayoutPaneDraft>): void {
    if (!state.draft) return;
    applyDraft({ ...state.draft, bottom: { ...state.draft.bottom, ...patch } });
  }

  function setColumn(side: "top" | "bottom", index: number, patch: Partial<LayoutColumnDraft>): void {
    const pane = side === "top" ? state.draft?.top : state.draft?.bottom;
    if (!state.draft || !pane) return;
    const columns = pane.columns.map((column, position) =>
      position === index ? { ...column, ...patch } : column,
    );
    const next: LayoutPaneDraft = { ...pane, columns };
    applyDraft(side === "top" ? { ...state.draft, top: next } : { ...state.draft, bottom: next });
  }

  function setFilterRow(index: number, patch: Partial<LayoutFilterDraft["rows"][number]>): void {
    if (!state.draft) return;
    const rows = state.draft.filter.rows.map((row, position) =>
      position === index ? { ...row, ...patch } : row,
    );
    applyDraft({ ...state.draft, filter: { ...state.draft.filter, rows } });
  }

  function setProfile(patch: Partial<ProfileOptionsDraft>): void {
    const pane = state.draft?.bottom;
    if (!state.draft || !pane) return;
    const base: ProfileOptionsDraft =
      pane.profile ?? {
        basis: "cost",
        actuals: "actual-to-date",
        resource_classes: ["labor"],
        series: [{ source: "baseline", depiction: "date", visible: true, color: null }],
        earned_value_cumulative: false,
        histogram: "regular",
      };
    applyDraft({ ...state.draft, bottom: { ...pane, profile: { ...base, ...patch } } });
  }

  async function withBusyRun<T>(
    run: () => Promise<ApiResult<T>>,
    onOk: (data: T) => void,
  ): Promise<void> {
    state.busy = true;
    render();
    const result = await run();
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: errorMessage(result) };
      render();
      return;
    }
    onOk(result.data);
  }

  async function createLayout(): Promise<void> {
    const draft = newLayoutDraft(state.newKind, state.newName.trim());
    const problems = validateLayoutDraft(draft);
    if (problems.length > 0) {
      state.problems = problems;
      state.draft = draft;
      state.tab = "design";
      state.notice = { kind: "warn", message: layoutProblemText(problems[0], locale) };
      render();
      return;
    }
    await withBusyRun(
      () => saveTrackingLayout(transport, context, draftCreateBody(draft)),
      (write) => {
        state.selectedId = write.layout.layout_id;
        state.draft = draftFromDocument(write.layout);
        state.dirty = false;
        state.problems = [];
        state.tab = "design";
        state.newName = "";
        state.notice = {
          kind: "ok",
          message: say(
            locale,
            `Created "${write.layout.name}" (revision ${write.layout.revision}).`,
            `چیدمان «${write.layout.name}» (ویرایش ${write.layout.revision}) ساخته شد.`,
          ),
        };
        void reload();
        render();
      },
    );
  }

  async function saveLayout(): Promise<void> {
    const draft = state.draft;
    if (!draft) return;
    const problems = validateLayoutDraft(draft);
    state.problems = problems;
    if (problems.length > 0) {
      state.notice = { kind: "warn", message: layoutProblemText(problems[0], locale) };
      render();
      return;
    }
    if (!draft.layout_id) {
      await withBusyRun(
        () => saveTrackingLayout(transport, context, draftCreateBody(draft)),
        (write) => {
          state.selectedId = write.layout.layout_id;
          state.draft = draftFromDocument(write.layout);
          state.dirty = false;
          state.notice = { kind: "ok", message: say(locale, "Layout saved.", "چیدمان ذخیره شد.") };
          void reload();
          render();
        },
      );
      return;
    }
    await withBusyRun(
      () => updateTrackingLayout(transport, context, draftUpdateDocument(draft)),
      (write) => {
        state.draft = draftFromDocument(write.layout);
        state.dirty = false;
        state.notice = {
          kind: "ok",
          message: say(
            locale,
            `Layout saved as revision ${write.layout.revision}.`,
            `چیدمان به ویرایش ${write.layout.revision} ذخیره شد.`,
          ),
        };
        void reload();
        render();
      },
    );
  }

  async function shareLayout(): Promise<void> {
    const draft = state.draft;
    if (!draft || !draft.layout_id) return;
    await withBusyRun(
      () =>
        shareTrackingLayout(
          transport,
          context,
          draft.layout_id,
          shareBody(draft.available_to, draft.shared_user_id, draft.revision),
        ),
      (write) => {
        state.draft = draftFromDocument(write.layout);
        state.dirty = false;
        state.notice = {
          kind: "ok",
          message: say(
            locale,
            `Availability is now ${layoutAvailabilityLabel(write.layout.available_to, locale)}.`,
            `دسترس‌پذیری اکنون «${layoutAvailabilityLabel(write.layout.available_to, locale)}» شد.`,
          ),
        };
        void reload();
        render();
      },
    );
  }

  async function copyLayout(): Promise<void> {
    const draft = state.draft;
    if (!draft || !draft.layout_id) return;
    const copyName = `${draft.name} copy`.slice(0, TRACKING_LAYOUT_NAME_MAX);
    await withBusyRun(
      () =>
        copyTrackingLayout(
          transport,
          context,
          draft.layout_id,
          saveAsBody(copyName, draft.available_to, draft.shared_user_id),
        ),
      (write) => {
        state.selectedId = write.layout.layout_id;
        state.draft = draftFromDocument(write.layout);
        state.dirty = false;
        state.notice = {
          kind: "ok",
          message: say(locale, `Saved as "${write.layout.name}".`, `به نام «${write.layout.name}» ذخیره شد.`),
        };
        void reload();
        render();
      },
    );
  }

  async function deleteLayout(layoutId: string, revision: number, name: string): Promise<void> {
    const yes = say(locale, `Delete the layout "${name}"?`, `چیدمان «${name}» حذف شود؟`);
    if (typeof globalThis.confirm === "function" && !globalThis.confirm(yes)) {
      render();
      return;
    }
    await withBusyRun(
      () => deleteTrackingLayout(transport, context, layoutId, revision),
      () => {
        if (state.selectedId === layoutId) {
          state.selectedId = "";
          state.draft = null;
          state.tab = "open";
          state.revisions = null;
        }
        state.notice = { kind: "ok", message: say(locale, "Layout deleted.", "چیدمان حذف شد.") };
        void reload();
        render();
      },
    );
  }

  async function exportLayout(layoutId: string, fallbackName: string): Promise<void> {
    await withBusyRun(
      () => exportTrackingLayout(transport, context, layoutId),
      (exchange) => {
        const body = JSON.stringify(exchange, null, 2);
        const anchor = (globalThis as { document?: Document }).document?.createElement("a");
        if (anchor && typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
          const url = URL.createObjectURL(new Blob([body], { type: "application/json" }));
          anchor.href = url;
          anchor.download = layoutExchangeFileName(exchange.name || fallbackName);
          anchor.rel = "noopener";
          anchor.click();
          setTimeout(() => URL.revokeObjectURL(url), 0);
        }
        state.importText = body;
        state.notice = {
          kind: "ok",
          message: say(
            locale,
            "Exported the layout document. P6 opens the same content as a .PLF layout file.",
            "سند چیدمان صادر شد. P6 محتوای مشابه را به صورت پروندهٔ ‪.PLF‬ باز می‌کند.",
          ),
        };
        render();
      },
    );
  }

  async function importLayout(text: string): Promise<void> {
    const parsed = parseLayoutExchangeText(text);
    if (!parsed.ok) {
      state.notice = { kind: "error", message: importErrorText(parsed.code, locale) };
      render();
      return;
    }
    await withBusyRun(
      () => importTrackingLayout(transport, context, parsed.document),
      (write) => {
        state.selectedId = write.layout.layout_id;
        state.draft = draftFromDocument(write.layout);
        state.dirty = false;
        state.tab = "design";
        state.notice = {
          kind: "ok",
          message: say(
            locale,
            `Imported "${write.layout.name}" as revision ${write.layout.revision}, owned by you.`,
            `چیدمان «${write.layout.name}» به عنوان ویرایش ${write.layout.revision} و مالکیت شما درون‌ریزی شد.`,
          ),
        };
        void reload();
        render();
      },
    );
  }

  function importErrorText(code: string, atLocale: string): string {
    if (code === "TRACKING_LAYOUT_IMPORT_NOT_JSON") {
      return say(atLocale, "The selected file is not JSON; choose a layout file this window exported.",
        "پروندهٔ انتخابی JSON نیست؛ پرونده‌ای که همین پنجره صادر کرده را انتخاب کنید.");
    }
    return say(atLocale, "The file is not a CUBI tracking layout (format cubi-tracking-layout.v1).",
      "پرونده چیدمان رهگیری CUBI نیست (قالب cubi-tracking-layout.v1).");
  }

  // ------------------------------------------------------------------ markup

  function toolbar(): string {
    const tabs: Array<[TrackingLayoutsTab, string]> = [
      ["open", say(locale, "Open a layout", "بازکردن چیدمان")],
      ["design", say(locale, "Layout", "چیدمان")],
      ["revisions", say(locale, "Revisions", "ویرایش‌ها")],
    ];
    return `<div class="cp-register-toolbar"><strong>${esc(
      say(locale, "Tracking Layouts", "چیدمان‌های رهگیری"),
    )}</strong><div class="cp-register-tabs" role="tablist" aria-label="${esc(
      say(locale, "Tracking Layouts register", "دفترچهٔ چیدمان‌های رهگیری"),
    )}">${tabs
      .map(
        ([tab, label]) =>
          `<button type="button" role="tab" aria-selected="${state.tab === tab}" data-trkl-tab="${tab}" ${
            tab !== "open" && !state.selectedId ? "disabled" : ""
          }>${esc(label)}</button>`,
      )
      .join("")}<button type="button" data-trkl-action="reload">${esc(
      say(locale, "Refresh", "به‌روزرسانی"),
    )}</button></div></div>`;
  }

  function notice(): string {
    // The HTTP layer already decided what this account may do; the window says so rather than
    // leaving a row of greyed buttons unexplained (Help p.2 "Share a layout with other users":
    // availability is a permission, and an operator who cannot change it still needs to be able
    // to open one).
    const readOnly = canRecord
      ? ""
      : `<p class="cp-register-notice" data-trkl-notice="readonly" role="status">${esc(
          say(
            locale,
            "This account may read the register but not change it: it can open, export and import its own layouts, and cannot save, share or delete one.",
            "این حساب فقط می‌تواند دفترچه را بخواند و نه تغییرش دهد: می‌تواند چیدمان را باز و صادر و درون‌ریزی کند اما نمی‌تواند ذخیره، اشتراک یا حذف کند.",
          ),
        )}</p>`;
    if (state.busy) {
      return `${readOnly}<p class="cp-register-notice" role="status">${esc(
        say(locale, "Reading the register…", "در حال خواندن دفترچه…"),
      )}</p>`;
    }
    if (!state.notice) return readOnly;
    const cls = state.notice.kind === "error" ? "cp-calendar-notice" : "cp-register-notice";
    const role = state.notice.kind === "error" ? "alert" : "status";
    return `${readOnly}<p class="${cls}" data-trkl-notice="${state.notice.kind}" role="${role}">${esc(state.notice.message)}</p>`;
  }

  function filters(): string {
    const kindOptions = (
      state.catalogue?.kinds.length ? state.catalogue.kinds.map((item) => item.kind) : [...TRACKING_LAYOUT_KINDS]
    ) as string[];
    return `<div class="cp-register-filters"><label>${esc(
      say(locale, "Type", "نوع"),
    )}<select data-trkl-cell="kind-filter"><option value="">${esc(
      say(locale, "All types", "همهٔ انواع"),
    )}</option>${kindOptions
      .map(
        (kind) =>
          `<option value="${esc(kind)}" ${state.kindFilter === kind ? "selected" : ""}>${esc(
            layoutKindLabel(kind, locale),
          )}</option>`,
      )
      .join("")}</select></label><label>${esc(
      say(locale, "Name contains", "نام شامل"),
    )}<input type="search" data-trkl-cell="query" value="${esc(state.query)}" placeholder="${esc(
      say(locale, "filter the list", "پالایش فهرست"),
    )}"></label><label>${esc(say(locale, "Show up to", "نمایش حداکثر"))}<input type="number" min="1" max="${TRACKING_LAYOUT_LIST_LIMIT_MAX}" data-trkl-cell="limit" value="${
      state.limit
    }"></label><button type="button" data-trkl-action="reload">${esc(
      say(locale, "Apply", "اعمال"),
    )}</button></div>`;
  }

  function createRow(): string {
    const kindOptions = (
      state.catalogue?.kinds.length ? state.catalogue.kinds.map((item) => item.kind) : [...TRACKING_LAYOUT_KINDS]
    ) as string[];
    return `<div class="cp-register-filters" data-trkl-block="new"><label>${esc(
      say(locale, "New layout type", "نوع چیدمان جدید"),
    )}<select data-trkl-cell="new-kind" ${canRecord ? "" : "disabled"}>${kindOptions
      .map(
        (kind) =>
          `<option value="${esc(kind)}" ${state.newKind === kind ? "selected" : ""}>${esc(
            layoutKindLabel(kind, locale),
          )}</option>`,
      )
      .join("")}</select></label><label>${esc(
      say(locale, "New layout name", "نام چیدمان جدید"),
    )}<input type="text" maxlength="${TRACKING_LAYOUT_NAME_MAX}" data-trkl-cell="new-name" value="${esc(
      state.newName,
    )}" ${canRecord ? "" : "disabled"} placeholder="${esc(
      say(locale, "up to 80 characters", "حداکثر ۸۰ نویسه"),
    )}"></label><button type="button" data-trkl-action="create" ${canRecord && state.newName.trim() ? "" : "disabled"}>${esc(
      say(locale, "New", "جدید"),
    )}</button></div>`;
  }

  function openTab(): string {
    const rows = filterLayoutEntries(state.list, { kind: "", query: state.query });
    if (rows.length === 0) {
      return `<div class="cp-calendar-empty">${esc(
        state.list.length === 0
          ? say(
              locale,
              "The register holds no tracking layouts for this project yet. Create one, or import an exported file.",
              "دفترچه هنوز هیچ چیدمان رهگیری برای این پروژه ندارد. یکی بسازید یا پروندهٔ صادرشده را درون‌ریزی کنید.",
            )
          : say(locale, "No layout matches the filter.", "هیچ چیدمانی با این پالایش هم‌خوان نیست."),
      )}</div>`;
    }
    return `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${esc(
      say(locale, "Scope", "دامنه"),
    )}</th><th>${esc(say(locale, "Name", "نام"))}</th><th>${esc(
      say(locale, "Type", "نوع"),
    )}</th><th>${esc(say(locale, "Available To", "در دسترس"))}</th><th>${esc(
      say(locale, "Rev", "ویرایش"),
    )}</th><th>${esc(say(locale, "Owner", "مالک"))}</th><th>${esc(
      say(locale, "Actions", "عمل‌ها"),
    )}</th></tr></thead><tbody>${rows
      .map(
        (entry) =>
          `<tr data-trkl-layout="${esc(entry.layout_id)}"><td title="${esc(
            layoutMarker(entry, locale),
          )}">${isGlobalLayout(entry) ? "◈" : "◇"}</td><td><strong>${esc(
            entry.name,
          )}</strong></td><td>${esc(layoutKindLabel(entry.kind, locale))}</td><td>${esc(
            layoutAvailabilityLabel(entry.available_to, locale),
          )}${
            entry.available_to === "another-user" && entry.owner
              ? ` · ${esc(entry.owner)}`
              : ""
          }</td><td>${entry.revision}</td><td>${esc(entry.owner)}</td><td><button type="button" data-trkl-action="open" data-trkl-layout-id="${esc(
            entry.layout_id,
          )}">${esc(say(locale, "Open", "بازکردن"))}</button><button type="button" data-trkl-action="export" data-trkl-layout-id="${esc(
            entry.layout_id,
          )}" data-trkl-name="${esc(entry.name)}">${esc(
            say(locale, "Export", "صادور"),
          )}</button><button type="button" data-trkl-action="delete" data-trkl-layout-id="${esc(
            entry.layout_id,
          )}" data-trkl-revision="${entry.revision}" data-trkl-name="${esc(
            entry.name,
          )}" ${canRecord ? "" : "disabled"}>${esc(say(locale, "Delete", "حذف"))}</button></td></tr>`,
      )
      .join("")}</tbody></table></div>${
      state.truncated
        ? `<p class="cp-register-notice">${esc(
            say(
              locale,
              `The register returns at most ${TRACKING_LAYOUT_LIST_LIMIT_MAX} layouts per read; raise "Show up to" or filter by type.`,
              `هر خواندن حداکثر ${TRACKING_LAYOUT_LIST_LIMIT_MAX} چیدمان برمی‌گرداند؛ «نمایش حداکثر» را بالا ببرید یا بر اساس نوع پالایش کنید.`,
            ),
          )}</p>`
        : ""
    }`;
  }

  function importBlock(): string {
    return `<div class="cp-register-filters" data-trkl-block="import"><label>${esc(
      say(locale, "Import a layout file", "درون‌ریزی پروندهٔ چیدمان"),
    )}<input type="file" accept="application/json,.json,.plf.json" data-trkl-import hidden><button type="button" data-trkl-action="pick-import" ${
      canRecord ? "" : "disabled"
    }>${esc(say(locale, "Import", "درون‌ریزی"))}</button></label><textarea rows="3" cols="40" data-trkl-cell="import-text" placeholder="${esc(
      say(locale, "…or paste the exported document here", "…یا سند صادرشده را اینجا بچسبانید"),
    )}" ${canRecord ? "" : "disabled"}>${esc(state.importText)}</textarea><button type="button" data-trkl-action="import" ${
      canRecord && state.importText.trim() ? "" : "disabled"
    }>${esc(say(locale, "Import pasted document", "درون‌ریزی سند چسبانده‌شده"))}</button></div>`;
  }

  function columnTable(side: "top" | "bottom"): string {
    const pane = side === "top" ? state.draft?.top : state.draft?.bottom;
    if (!pane) return "";
    const addable = availableLayoutFields(fields, pane);
    const rows = pane.columns.map((column, index) => {
      const field = fieldById.get(column.field_id);
      const label = column.label ?? field?.display_name ?? column.field_id;
      return `<tr data-trkl-pane="${side}" data-trkl-index="${index}"><td><input type="checkbox" data-trkl-column="visible" ${
        column.visible ? "checked" : ""
      } ${canRecord ? "" : "disabled"}></td><td>${esc(column.field_id)}${
        field ? "" : ` <em>(${esc(say(locale, "not in the field registry", "در فهرست فیلدها نیست"))})</em>`
      }</td><td><input type="text" data-trkl-column="label" value="${esc(label)}" ${
        canRecord ? "" : "disabled"
      }></td><td><input type="number" min="0" step="0.5" data-trkl-column="width" value="${
        column.width
      }" ${canRecord ? "" : "disabled"}></td><td><select data-trkl-column="alignment" ${
        canRecord ? "" : "disabled"
      }>${["start", "center", "end"]
        .map(
          (alignment) =>
            `<option value="${alignment}" ${column.alignment === alignment ? "selected" : ""}>${esc(
              say(
                locale,
                alignment === "start" ? "Left" : alignment === "center" ? "Center" : "Right",
                alignment === "start" ? "چپ" : alignment === "center" ? "وسط" : "راست",
              ),
            )}</option>`,
        )
        .join("")}</select></td><td><input type="checkbox" data-trkl-column="pinned" ${
        column.pinned ? "checked" : ""
      } ${canRecord ? "" : "disabled"}></td><td><input type="checkbox" data-trkl-column="frozen" ${
        column.frozen ? "checked" : ""
      } ${canRecord ? "" : "disabled"}></td><td><button type="button" data-trkl-action="column-up" data-trkl-pane="${side}" data-trkl-index="${index}" ${
        canRecord && index > 0 ? "" : "disabled"
      }>↑</button><button type="button" data-trkl-action="column-down" data-trkl-pane="${side}" data-trkl-index="${index}" ${
        canRecord && index < pane.columns.length - 1 ? "" : "disabled"
      }>↓</button><button type="button" data-trkl-action="column-remove" data-trkl-pane="${side}" data-trkl-index="${index}" ${
        canRecord ? "" : "disabled"
      }>${esc(say(locale, "Remove", "برداشتن"))}</button></td></tr>`;
    });
    const adder =
      addable.length > 0
        ? `<select data-trkl-cell="add-column-${side}" ${canRecord ? "" : "disabled"}><option value="">${esc(
            say(locale, "Add a column…", "افزودن ستون…"),
          )}</option>${addable
            .map(
              (field) =>
                `<option value="${esc(field.field_id)}">${esc(
                  `${field.display_name} · ${field.subject_area}`,
                )}</option>`,
            )
            .join("")}</select><button type="button" data-trkl-action="column-add" data-trkl-pane="${side}" ${
            canRecord ? "" : "disabled"
          }>${esc(say(locale, "Add", "افزودن"))}</button>`
        : fields.length === 0
          ? `<p class="cp-register-notice">${esc(
              say(
                locale,
                "The field registry was not loaded, so columns are listed by id only. The register accepts any field id; a column the activities table cannot render stays hidden there.",
                "فهرست فیلدها بارگذاری نشده، پس ستون‌ها فقط با شناسه نشان داده می‌شوند. دفترچه هر شناسه‌ای را می‌پذیرد؛ اما ستونی که جدول فعالیت‌ها نشناخت در آنجا نمایش داده نمی‌شود.",
              ),
            )}</p>`
          : "";
    return `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${esc(
      say(locale, "Show", "نمایش"),
    )}</th><th>${esc(say(locale, "Field", "فیلد"))}</th><th>${esc(
      say(locale, "Title", "عنوان"),
    )}</th><th>${esc(say(locale, "Width", "عرض"))}</th><th>${esc(
      say(locale, "Alignment", "تراز"),
    )}</th><th>${esc(say(locale, "Pinned", "میخکوب"))}</th><th>${esc(
      say(locale, "Frozen", "ثابت"),
    )}</th><th>${esc(say(locale, "Order", "ترتیب"))}</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>${adder}${
      pane.columns.length > TRACKING_LAYOUT_COLUMNS_MAX
        ? `<p class="cp-calendar-notice" role="alert">${esc(
            say(locale, `A pane holds at most ${TRACKING_LAYOUT_COLUMNS_MAX} columns.`, `هر پنل حداکثر ${TRACKING_LAYOUT_COLUMNS_MAX} ستون دارد.`),
          )}</p>`
        : ""
    }`;
  }

  function barsBlock(side: "top" | "bottom"): string {
    const pane = side === "top" ? state.draft?.top : state.draft?.bottom;
    if (!pane || pane.columns.length === 0) return "";
    if (side !== "top") return "";
    return `<fieldset data-trkl-block="bars"><legend>${esc(
      say(locale, "Bars", "میله‌ها"),
    )}</legend><table class="cp-register-table"><tbody>${pane.bars
      .map(
        (bar, index) =>
          `<tr data-trkl-pane="${side}" data-trkl-index="${index}"><td><input type="text" data-trkl-bar="name" value="${esc(
            bar.name,
          )}" ${canRecord ? "" : "disabled"}></td><td><select data-trkl-bar="timescale" ${
            canRecord ? "" : "disabled"
          }>${BAR_TIMESCALES.map(
            (item) =>
              `<option value="${item}" ${bar.timescale === item ? "selected" : ""}>${esc(
                layoutBarTimescaleLabel(item, locale),
              )}</option>`,
          ).join("")}</select></td><td><input type="checkbox" data-trkl-bar="visible" ${
            bar.visible ? "checked" : ""
          } ${canRecord ? "" : "disabled"}></td><td><button type="button" data-trkl-action="bar-remove" data-trkl-pane="${side}" data-trkl-index="${index}" ${
            canRecord ? "" : "disabled"
          }>${esc(say(locale, "Delete", "حذف"))}</button></td></tr>`,
      )
      .join("")}</tbody></table><label>${esc(
      say(locale, "Add a bar", "افزودن میله"),
    )}<input type="text" data-trkl-cell="new-bar" ${canRecord ? "" : "disabled"}></label><button type="button" data-trkl-action="bar-add" ${
      canRecord ? "" : "disabled"
    }>${esc(say(locale, "Add", "افزودن"))}</button></fieldset>`;
  }

  function profileBlock(): string {
    const pane = state.draft?.bottom;
    if (!pane || pane.profile === null) return "";
    const profile = pane.profile;
    return `<fieldset data-trkl-block="profile"><legend>${esc(
      say(locale, "Profile Settings", "تنظیمات پروفایل"),
    )}</legend><label>${esc(say(locale, "Basis", "مبنای"))}<select data-trkl-cell="profile-basis" ${
      canRecord ? "" : "disabled"
    }>${PROFILE_BASIS.map(
      (item) =>
        `<option value="${item}" ${profile.basis === item ? "selected" : ""}>${esc(
          say(locale, item === "cost" ? "Cost" : "Units", item === "cost" ? "هزینه" : "ساعت/تعداد"),
        )}</option>`,
    ).join("")}</select></label><label>${esc(
      say(locale, "Actuals", "عملکرد"),
    )}<select data-trkl-cell="profile-actuals" ${canRecord ? "" : "disabled"}>${PROFILE_ACTUALS.map(
      (item) =>
        `<option value="${item}" ${profile.actuals === item ? "selected" : ""}>${esc(
          say(
            locale,
            item === "actual-to-date" ? "Actual to Date" : "Past Period Actuals",
            item === "actual-to-date" ? "عملکرد تا امروز" : "عملکرد دوره‌های گذشته",
          ),
        )}</option>`,
    ).join("")}</select></label><fieldset><legend>${esc(
      say(locale, "Resource classes", "طبقات منبع"),
    )}</legend>${PROFILE_RESOURCE_CLASSES.map(
      (item) =>
        `<label><input type="checkbox" data-trkl-profile-class="${item}" ${
          profile.resource_classes.includes(item) ? "checked" : ""
        } ${canRecord ? "" : "disabled"}> ${esc(layoutResourceClassLabel(item, locale))}</label>`,
    ).join("")}</fieldset><label>${esc(
      say(locale, "Histogram", "هیستوگرام"),
    )}<select data-trkl-cell="profile-histogram" ${canRecord ? "" : "disabled"}>${PROFILE_HISTOGRAMS.map(
      (item) =>
        `<option value="${item}" ${profile.histogram === item ? "selected" : ""}>${esc(
          say(locale, item === "regular" ? "Regular" : "Stacked", item === "regular" ? "معمولی" : "انباشته"),
        )}</option>`,
    ).join("")}</select></label><label><input type="checkbox" data-trkl-cell="profile-ev-cumulative" ${
      profile.earned_value_cumulative ? "checked" : ""
    } ${canRecord ? "" : "disabled"}> ${esc(
      say(locale, "Earned value as cumulative", "ارزش کسب‌شده به صورت تجمعی"),
    )}</label><table class="cp-register-table"><thead><tr><th>${esc(
      say(locale, "Series", "سری"),
    )}</th><th>${esc(say(locale, "Depiction", "نمایش"))}</th><th>${esc(
      say(locale, "Show", "نمایش"),
    )}</th><th>${esc(say(locale, "Color", "رنگ"))}</th><th></th></tr></thead><tbody>${profile.series
      .map(
        (item, index) =>
          `<tr data-trkl-index="${index}"><td><select data-trkl-series="source" ${
            canRecord ? "" : "disabled"
          }>${PROFILE_SERIES_SOURCES.map(
            (source) =>
              `<option value="${source}" ${item.source === source ? "selected" : ""}>${esc(
                layoutSeriesSourceLabel(source, locale),
              )}</option>`,
          ).join("")}</select></td><td><select data-trkl-series="depiction" ${
            canRecord ? "" : "disabled"
          }>${PROFILE_SERIES_DEPICTIONS.map(
            (depiction) =>
              `<option value="${depiction}" ${item.depiction === depiction ? "selected" : ""}>${esc(
                say(locale, depiction === "date" ? "By Date" : "Cumulative", depiction === "date" ? "بر اساس تاریخ" : "تجمعی"),
              )}</option>`,
          ).join("")}</select></td><td><input type="checkbox" data-trkl-series="visible" ${
            item.visible ? "checked" : ""
          } ${canRecord ? "" : "disabled"}></td><td><input type="color" data-trkl-series="color" value="${esc(
            item.color ?? "#4b7bbf",
          )}" ${canRecord ? "" : "disabled"}></td><td><button type="button" data-trkl-action="series-remove" data-trkl-index="${index}" ${
            canRecord ? "" : "disabled"
          }>${esc(say(locale, "Delete", "حذف"))}</button></td></tr>`,
      )
      .join("")}</tbody></table><button type="button" data-trkl-action="series-add" ${
      canRecord ? "" : "disabled"
    }>${esc(say(locale, "Add series", "افزودن سری"))}</button></fieldset>`;
  }

  function filterBlock(): string {
    const filter = state.draft?.filter;
    if (!filter) return "";
    const choices = filterableLayoutFields(fields);
    return `<fieldset data-trkl-block="filter"><legend>${esc(
      say(locale, "Filter", "فیلتر"),
    )}</legend><select data-trkl-cell="filter-combinator" ${canRecord ? "" : "disabled"}>${FILTER_COMBINATORS.map(
      (item) =>
        `<option value="${item}" ${filter.combinator === item ? "selected" : ""}>${esc(
          layoutCombinatorLabel(item, locale),
        )}</option>`,
    ).join("")}</select><table class="cp-register-table"><thead><tr><th>${esc(
      say(locale, "Parameter", "پارامتر"),
    )}</th><th>${esc(say(locale, "Is", "هست"))}</th><th>${esc(
      say(locale, "Value", "مقدار"),
    )}</th><th>${esc(say(locale, "Order", "ترتیب"))}</th></tr></thead><tbody>${
      filter.rows.length === 0
        ? `<tr><td colspan="4">${esc(
            say(locale, "No filter rows: the layout shows every row its pane can reach.", "بدون سطر فیلتر: چیدمان همهٔ سطرها را نشان می‌دهد."),
          )}</td></tr>`
        : filter.rows
            .map((row, index) => {
              const field = fieldById.get(row.field);
              const allowed = layoutFieldAllowedValues(field);
              const needsNoValue = operatorTakesNoValue(row.is);
              // The contract's list operators (see LIST_FILTER_OPERATORS: the words are the
              // register's, not p.6's) take a value *list*, so the enum renders as a multiple
              // selection whose tokens are joined back into the one string the register stores.
              const takesList = operatorTakesValueList(row.is);
              const chosen = new Set(splitFilterValue(row.value));
              const valueControl =
                allowed.length > 0 && !needsNoValue
                  ? `<select data-trkl-filter="value" ${takesList ? 'multiple size="3"' : ""} ${
                      canRecord ? "" : "disabled"
                    }>${
                      takesList
                        ? ""
                        : `<option value="">${esc(say(locale, "select a value", "یک مقدار انتخاب کنید"))}</option>`
                    }${allowed
                      .map(
                        (item) =>
                          `<option value="${esc(item)}" ${chosen.has(item) ? "selected" : ""}>${esc(item)}</option>`,
                      )
                      .join("")}</select>`
                  : `<input type="text" data-trkl-filter="value" value="${esc(row.value ?? "")}" ${
                      needsNoValue || !canRecord ? "disabled" : ""
                    }>`;
              return `<tr data-trkl-index="${index}"><td>${
                choices.length > 0
                  ? `<select data-trkl-filter="field" ${canRecord ? "" : "disabled"}><option value="">${esc(
                      say(locale, "select a field", "یک فیلد انتخاب کنید"),
                    )}</option>${choices
                      .map(
                        (item) =>
                          `<option value="${esc(item.field_id)}" ${row.field === item.field_id ? "selected" : ""}>${esc(
                            item.display_name,
                          )}</option>`,
                      )
                      .join("")}${
                      row.field && !choices.some((item) => item.field_id === row.field)
                        ? `<option value="${esc(row.field)}" selected>${esc(row.field)} (${esc(
                            say(locale, "not filterable here", "اینجا پالایش‌پذیر نیست"),
                          )})</option>`
                        : ""
                    }</select>`
                  : `<input type="text" data-trkl-filter="field" value="${esc(row.field)}" ${
                      canRecord ? "" : "disabled"
                    }>`
              }</td><td><select data-trkl-filter="is" ${canRecord ? "" : "disabled"}>${FILTER_OPERATORS.map(
                (item) =>
                  `<option value="${esc(item)}" ${row.is === item ? "selected" : ""}>${esc(
                    layoutOperatorLabel(item, locale),
                  )}</option>`,
              ).join("")}</select></td><td>${valueControl}</td><td><button type="button" data-trkl-action="filter-up" data-trkl-index="${index}" ${
                canRecord && index > 0 ? "" : "disabled"
              }>↑</button><button type="button" data-trkl-action="filter-down" data-trkl-index="${index}" ${
                canRecord && index < filter.rows.length - 1 ? "" : "disabled"
              }>↓</button><button type="button" data-trkl-action="filter-remove" data-trkl-index="${index}" ${
                canRecord ? "" : "disabled"
              }>${esc(say(locale, "Delete", "حذف"))}</button></td></tr>`;
            })
            .join("")
    }</tbody></table><button type="button" data-trkl-action="filter-add" ${
      canRecord && filter.rows.length < TRACKING_LAYOUT_FILTER_ROWS_MAX ? "" : "disabled"
    }>${esc(say(locale, "Add", "افزودن"))}</button><p class="cp-register-notice">${esc(
      say(locale, `Filter rows: ${filter.rows.length} of ${TRACKING_LAYOUT_FILTER_ROWS_MAX}.`, `سطرهای فیلتر: ${filter.rows.length} از ${TRACKING_LAYOUT_FILTER_ROWS_MAX}.`),
    )}</p></fieldset>`;
  }

  function designTab(): string {
    const draft = state.draft;
    if (!draft) {
      return `<div class="cp-calendar-empty">${esc(
        say(locale, "Open a layout from the list to edit it.", "برای ویرایش، چیدمان را از فهرست باز کنید."),
      )}</div>`;
    }
    const bottomChoices = bottomPanesForKind(draft.kind, state.catalogue);
    const availabilityChoices = state.catalogue?.availability.length
      ? state.catalogue.availability
      : TRACKING_LAYOUT_AVAILABILITY;
    return `<div class="cp-admin-body">
      ${identityBlock(draft, availabilityChoices as readonly string[])}
      <fieldset data-trkl-block="top"><legend>${esc(
        say(locale, "Top Layout window", "پنجرهٔ چیدمان بالایی"),
      )}</legend><label><input type="checkbox" data-trkl-cell="top-visible" ${
        draft.top.visible ? "checked" : ""
      } ${canRecord ? "" : "disabled"}> ${esc(
        say(locale, "Show top window", "نمایش پنجرهٔ بالایی"),
      )}</label><label><input type="checkbox" data-trkl-cell="top-left-columns" ${
        draft.top.show_left_columns ? "checked" : ""
      } ${canRecord ? "" : "disabled"}> ${esc(
        say(locale, "Show left columns", "نمایش ستون‌های چپ"),
      )}</label><p>${esc(
        say(
          locale,
          `A ${layoutKindLabel(draft.kind, locale)} layout owns a ${layoutPaneLabel(draft.top.pane, locale)} top window; the register refuses a layout that contradicts its own type.`,
          `چیدمان از نوع «${layoutKindLabel(draft.kind, locale)}» پنجرهٔ بالایی «${layoutPaneLabel(draft.top.pane, locale)}» دارد؛ دفترچه چیدمانی که با نوع خودش نخواند را می‌پذیرد نه، رد می‌کند.`,
        ),
      )}</p>${columnTable("top")}${barsBlock("top")}</fieldset>
      <fieldset data-trkl-block="bottom"><legend>${esc(
        say(locale, "Bottom Layout window", "پنجرهٔ چیدمان پایینی"),
      )}</legend><label><input type="checkbox" data-trkl-cell="bottom-visible" ${
        draft.bottom.visible ? "checked" : ""
      } ${canRecord ? "" : "disabled"}> ${esc(
        say(locale, "Show bottom window", "نمایش پنجرهٔ پایینی"),
      )}</label><label>${esc(say(locale, "Bottom layout", "چیدمان پایینی"))}<select data-trkl-cell="bottom-pane" ${
        canRecord ? "" : "disabled"
      }>${bottomChoices
        .map(
          (pane) =>
            `<option value="${esc(pane)}" ${draft.bottom.pane === pane ? "selected" : ""}>${esc(
              layoutPaneLabel(pane, locale),
            )}</option>`,
        )
        .join("")}</select></label>${draft.bottom.pane === "spreadsheet" ? columnTable("bottom") : ""}${
        draft.bottom.pane === "profile" ? profileBlock() : ""
      }</fieldset>
      <fieldset data-trkl-block="group"><legend>${esc(
        say(locale, "Group and Sort By", "گروه‌بندی و مرتب‌سازی"),
      )}</legend><label>${esc(say(locale, "Standard", "استاندارد"))}<select data-trkl-cell="group-standard" ${
        canRecord ? "" : "disabled"
      }>${GROUP_STANDARDS.map(
        (item) =>
          `<option value="${item}" ${draft.group_sort.standard === item ? "selected" : ""}>${esc(
            layoutGroupLabel(item, locale),
          )}</option>`,
      ).join("")}</select></label><label>${esc(
        say(locale, "Sort By", "مرتب‌سازی بر اساس"),
      )}<select data-trkl-cell="group-sort" ${canRecord ? "" : "disabled"}>${LAYOUT_SORTS.map(
        (item) =>
          `<option value="${item}" ${draft.group_sort.sort === item ? "selected" : ""}>${esc(
            layoutSortLabel(item, locale),
          )}</option>`,
      ).join("")}</select></label><label>${esc(
        say(locale, "Order", "ترتیب"),
      )}<select data-trkl-cell="group-direction" ${canRecord ? "" : "disabled"}>${LAYOUT_SORT_DIRECTIONS.map(
        (item) =>
          `<option value="${item}" ${draft.group_sort.direction === item ? "selected" : ""}>${esc(
            say(locale, item === "asc" ? "Ascending" : "Descending", item === "asc" ? "افزاینده" : "کاهنده"),
          )}</option>`,
      ).join("")}</select></label><label>${esc(
        say(locale, "Show", "نمایش"),
      )}<select data-trkl-cell="visibility-expand" ${canRecord ? "" : "disabled"}>${VISIBILITY_EXPANDS.map(
        (item) =>
          `<option value="${item}" ${draft.visibility_expand === item ? "selected" : ""}>${esc(
            say(
              locale,
              item === "all" ? "All rows" : "Highest level rows",
              item === "all" ? "همهٔ سطرها" : "سطرهای بالاترین سطح",
            ),
          )}</option>`,
      ).join("")}</select></label></fieldset>
      <fieldset data-trkl-block="timescale"><legend>${esc(
        say(locale, "Timescale", "مقیاس زمانی"),
      )}</legend><label>${esc(say(locale, "Major", "عمده"))}<select data-trkl-cell="time-major" ${
        canRecord ? "" : "disabled"
      }>${TIMESCALE_INCREMENTS.map(
        (item) =>
          `<option value="${item}" ${draft.timescale.major === item ? "selected" : ""}>${esc(
            layoutIncrementLabel(item, locale),
          )}</option>`,
      ).join("")}</select></label><label>${esc(
        say(locale, "Minor", "فرعی"),
      )}<select data-trkl-cell="time-minor" ${canRecord ? "" : "disabled"}>${TIMESCALE_INCREMENTS.map(
        (item) =>
          `<option value="${item}" ${draft.timescale.minor === item ? "selected" : ""}>${esc(
            layoutIncrementLabel(item, locale),
          )}</option>`,
      ).join("")}</select></label><label>${esc(
        say(locale, "Date format", "قالب تاریخ"),
      )}<select data-trkl-cell="time-format" ${canRecord ? "" : "disabled"}>${LAYOUT_DATE_FORMATS.map(
        (item) =>
          `<option value="${item}" ${draft.timescale.date_format === item ? "selected" : ""}>${esc(item)}</option>`,
      ).join("")}</select></label></fieldset>
      ${filterBlock()}
      ${problemsBlock()}
    </div>`;
  }

  function identityBlock(draft: TrackingLayoutDraft, availabilityChoices: readonly string[]): string {
    const users = state.users ?? [];
    /**
     * Help p.3 words the choice as "available to All Users, the Current User, or Another User".
     * The register stores the id, so the row that means "you" names the account the shell is
     * signed in as; without it the row stays Help's generic wording rather than guessing.
     */
    const availabilityLabel = (item: string): string => {
      const label = layoutAvailabilityLabel(item, locale);
      if (item !== "current-user" || !state.currentUserId) return label;
      const me = users.find((user) => user.userId === state.currentUserId);
      return `${label} (${esc(me?.personalName || me?.loginName || state.currentUserId)})`;
    };
    return `<fieldset data-trkl-block="identity"><legend>${esc(
      say(locale, "Layout", "چیدمان"),
    )}</legend><label>${esc(say(locale, "Name", "نام"))}<input type="text" maxlength="${
      TRACKING_LAYOUT_NAME_MAX
    }" data-trkl-cell="name" value="${esc(draft.name)}" ${canRecord ? "" : "disabled"}></label><span>${esc(
      layoutKindLabel(draft.kind, locale),
    )}</span><input type="hidden" data-trkl-cell="kind" value="${esc(draft.kind)}"><span>${esc(
      say(locale, `Revision ${draft.revision}`, `ویرایش ${draft.revision}`),
    )}</span><fieldset><legend>${esc(
      say(locale, "Available To", "در دسترس"),
    )}</legend>${availabilityChoices
      .map(
        (item) =>
          `<label><input type="radio" name="trkl-availability" data-trkl-cell="available-to" value="${esc(
            item,
          )}" ${draft.available_to === item ? "checked" : ""} ${canRecord ? "" : "disabled"}> ${availabilityLabel(
            item,
          )}</label>`,
      )
      .join("")}</fieldset>${
      draft.available_to === "another-user"
        ? `<label>${esc(say(locale, "User", "کاربر"))}${
            users.length > 0
              ? `<select data-trkl-cell="shared-user" ${canRecord ? "" : "disabled"}><option value="">${esc(
                  say(locale, "select a user", "یک کاربر انتخاب کنید"),
                )}</option>${users
                  .map(
                    (user) =>
                      `<option value="${esc(user.userId)}" ${
                        draft.shared_user_id === user.userId ? "selected" : ""
                      }>${esc(user.personalName || user.loginName)} (${esc(user.loginName)})</option>`,
                  )
                  .join("")}</select>`
              : `<input type="text" data-trkl-cell="shared-user" value="${esc(
                  draft.shared_user_id ?? "",
                )}" ${canRecord ? "" : "disabled"} placeholder="${esc(
                  say(locale, "user id", "شناسهٔ کاربر"),
                )}">`
          }</label>`
        : ""
    }${
      draft.available_to === "another-user" && users.length === 0
        ? `<p class="cp-register-notice">${esc(
            say(
              locale,
              "The user directory was not readable from this window, so the User field takes an id; the register stores what you type.",
              "فهرست کاربران از این پنجره قابل خواندن نبود، پس فیلد کاربر شناسه را می‌گیرد؛ دفترچه همان چیزی را که بنویسید ذخیره می‌کند.",
            ),
          )}</p>`
        : ""
    }<label>${esc(say(locale, "Notes", "یادداشت"))}<textarea rows="2" data-trkl-cell="notes" ${
      canRecord ? "" : "disabled"
    }>${esc(draft.notes ?? "")}</textarea></label><div>${
      canRecord
        ? `<button type="button" data-trkl-action="save">${esc(
            say(locale, "Save", "ذخیره"),
          )}</button><button type="button" data-trkl-action="save-as">${esc(
            say(locale, "Save As", "ذخیره به عنوان"),
          )}</button><button type="button" data-trkl-action="share">${esc(
            say(locale, "Apply availability", "اعمال دسترس‌پذیری"),
          )}</button>`
        : `<p class="cp-register-notice">${esc(
            say(
              locale,
              "This account may read the register but not change it; Save, Save As and Delete stay disabled.",
              "این حساب فقط می‌تواند دفترچه را بخواند؛ ذخیره، ذخیرهٔ به‌عنوان و حذف غیرفعال می‌مانند.",
            ),
          )}</p>`
    }<button type="button" data-trkl-action="revert" ${state.dirty ? "" : "disabled"}>${esc(
      say(locale, "Revert", "بازگردانی"),
    )}</button><button type="button" data-trkl-action="revisions">${esc(
      say(locale, "Revisions", "ویرایش‌ها"),
    )}</button><button type="button" data-trkl-action="export-current">${esc(
      say(locale, "Export", "صادور"),
    )}</button><button type="button" data-trkl-action="delete-current" ${canRecord ? "" : "disabled"}>${esc(
      say(locale, "Delete", "حذف"),
    )}</button></div>${
      state.dirty
        ? `<p class="cp-calendar-notice">${esc(
            say(
              locale,
              "Unsaved changes. Saving writes a new revision of the layout document; it never touches activities, dates or money.",
              "تغییرات ذخیره‌نشده. ذخیره فقط یک ویرایش جدید از سند چیدمان می‌نویسد و هرگز فعالیت، تاریخ یا هزینه را تغییر نمی‌دهد.",
            ),
          )}</p>`
        : ""
    }</fieldset>`;
  }

  function problemsBlock(): string {
    if (state.problems.length === 0) return "";
    return `<ul class="cp-register-notice" data-trkl-block="problems">${state.problems
      .slice(0, 12)
      .map(
        (problem) =>
          `<li data-trkl-problem="${esc(problem.code)}">${esc(
            layoutProblemText(problem, locale),
          )}${esc(problemRowHint(problem.field, locale))}</li>`,
      )
      .join("")}${
      state.problems.length > 12
        ? `<li>+${state.problems.length - 12}</li>`
        : ""
    }</ul>`;
  }

  function revisionsTab(): string {
    const revisions = state.revisions;
    if (!revisions) {
      return `<div class="cp-calendar-empty">${esc(
        say(locale, "Loading the layout's stored revisions…", "در حال خواندن ویرایش‌های ذخیره‌شده…"),
      )}</div>`;
    }
    return `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${esc(
      say(locale, "Rev", "ویرایش"),
    )}</th><th>${esc(say(locale, "Name", "نام"))}</th><th>${esc(
      say(locale, "Type", "نوع"),
    )}</th><th>${esc(say(locale, "Available To", "در دسترس"))}</th><th>${esc(
      say(locale, "Columns", "ستون‌ها"),
    )}</th><th>${esc(say(locale, "Filter rows", "سطرهای فیلتر"))}</th></tr></thead><tbody>${revisions.revisions
      .map(
        (item) =>
          `<tr data-trkl-revision="${item.revision}"><td>${item.revision}</td><td>${esc(item.name)}</td><td>${esc(
            layoutKindLabel(item.kind, locale),
          )}</td><td>${esc(layoutAvailabilityLabel(item.available_to, locale))}</td><td>${
            item.top.columns.length
          }</td><td>${item.filter.rows.length}</td></tr>`,
      )
      .join("")}</tbody></table></div><p class="cp-register-notice">${esc(
      say(
        locale,
        "The register keeps the layout documents it has stored. It serves no restore verb, so an earlier revision can be read here but re-created only through New or Save As.",
        "دفترچه اسناد چیدمان ذخیره‌شده را نگه می‌دارد اما فرمان بازگردانی ندارد؛ ویرایش گذشته را اینجا می‌خوانید و تنها با «جدید» یا «ذخیرهٔ به‌عنوان» دوباره ساخته می‌شود.",
      ),
    )}</p>`;
  }

  /**
   * Replace the window's markup, then hand the caret back to the control the operator was using.
   *
   * Every edit re-renders, because the tables, the problem list and the Save state all derive from
   * the draft. Without this, typing one character into a name or a filter value would rebuild the
   * field and drop the caret, which is what makes a layout register unusable rather than wrong.
   */
  function paint(html: string): void {
    const active = typeof document === "undefined" ? null : (document.activeElement as HTMLElement | null);
    const selector =
      active && active !== host && host.contains(active)
        ? focusSelectorOf(active.dataset, active.closest<HTMLElement>("[data-trkl-index]")?.dataset.trklIndex)
        : null;
    const caret =
      selector && typeof (active as HTMLInputElement | null)?.selectionStart === "number"
        ? (active as HTMLInputElement).selectionStart
        : null;
    host.innerHTML = html;
    if (!selector) return;
    const next = host.querySelector<HTMLElement>(selector);
    if (!next) return;
    next.focus();
    if (caret !== null && typeof (next as HTMLInputElement).setSelectionRange === "function") {
      (next as HTMLInputElement).setSelectionRange(caret, caret);
    }
  }

  function render(): void {
    if (state.status === "loading") {
      paint(`${toolbar()}<div class="cp-calendar-empty" role="status">${esc(
        say(locale, "Reading the tracking layout register…", "در حال خواندن دفترچهٔ چیدمان‌های رهگیری…"),
      )}</div>`);
      return;
    }
    if (state.status === "error") {
      paint(`${toolbar()}<div class="cp-calendar-empty" role="alert">${esc(
        say(locale, "The register could not be read", "خواندن دفترچه ناموفق بود"),
      )} (${esc(state.errorCode ?? "unknown")})</div><div><button type="button" data-trkl-action="reload">${esc(
        say(locale, "Try again", "تلاش دوباره"),
      )}</button></div>`);
      return;
    }
    paint(`${toolbar()}${notice()}${
      state.tab === "open"
        ? `${filters()}${createRow()}${openTab()}${importBlock()}`
        : state.tab === "design"
          ? designTab()
          : revisionsTab()
    }`);
  }

  // ---------------------------------------------------------------- events

  host.addEventListener("click", async (event) => {
    const tab = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-trkl-tab]");
    if (tab?.dataset.trklTab) {
      state.tab = tab.dataset.trklTab as TrackingLayoutsTab;
      if (state.tab === "revisions" && !state.revisions) void loadRevisions();
      else render();
      return;
    }
    const element = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-trkl-action]");
    if (!element) return;
    const action = element.dataset.trklAction;
    const index = Number(element.dataset.trklIndex ?? -1);
    const side = (element.dataset.trklPane === "bottom" ? "bottom" : "top") as "top" | "bottom";
    const layoutId = element.dataset.trklLayoutId ?? "";
    switch (action) {
      case "reload":
        void reload();
        return;
      case "open":
        void openLayout(layoutId);
        return;
      case "export":
        void exportLayout(layoutId, element.dataset.trklName ?? layoutId);
        return;
      case "delete":
        void deleteLayout(layoutId, Number(element.dataset.trklRevision ?? 0), element.dataset.trklName ?? "");
        return;
      case "delete-current":
        if (state.draft) void deleteLayout(state.draft.layout_id, state.draft.revision, state.draft.name);
        return;
      case "export-current":
        if (state.draft) void exportLayout(state.draft.layout_id, state.draft.name);
        return;
      case "create":
        void createLayout();
        return;
      case "save":
        void saveLayout();
        return;
      case "share":
        void shareLayout();
        return;
      case "save-as":
        void copyLayout();
        return;
      case "revisions":
        void loadRevisions();
        return;
      case "revert": {
        if (!state.selectedId) return;
        state.problems = [];
        void openLayout(state.selectedId);
        return;
      }
      case "pick-import":
        host.querySelector<HTMLInputElement>("[data-trkl-import]")?.click();
        return;
      case "import":
        void importLayout(state.importText);
        return;
      case "column-up":
        if (state.draft) {
          const pane = side === "top" ? state.draft.top : state.draft.bottom;
          applyDraft({
            ...state.draft,
            [side]: movePaneColumn(pane, index, -1),
          } as TrackingLayoutDraft);
        }
        return;
      case "column-down":
        if (state.draft) {
          const pane = side === "top" ? state.draft.top : state.draft.bottom;
          applyDraft({
            ...state.draft,
            [side]: movePaneColumn(pane, index, 1),
          } as TrackingLayoutDraft);
        }
        return;
      case "column-remove":
        if (state.draft) {
          const pane = side === "top" ? state.draft.top : state.draft.bottom;
          const columns = pane.columns
            .filter((_, position) => position !== index)
            .map((column, position) => ({ ...column, order: position }));
          const next: LayoutPaneDraft = { ...pane, columns };
          applyDraft(side === "top" ? { ...state.draft, top: next } : { ...state.draft, bottom: next });
        }
        return;
      case "column-add": {
        const fieldId = state.addColumn[side];
        if (!state.draft || !fieldId) return;
        const pane = side === "top" ? state.draft.top : state.draft.bottom;
        const next: LayoutPaneDraft = {
          ...pane,
          columns: [
            ...pane.columns,
            newColumn(fieldId, fieldById.get(fieldId)?.display_name ?? null, pane.columns.length),
          ],
        };
        state.addColumn = { ...state.addColumn, [side]: "" };
        applyDraft(side === "top" ? { ...state.draft, top: next } : { ...state.draft, bottom: next });
        return;
      }
      case "bar-add": {
        const name = state.newBar;
        if (!state.draft || !name.trim()) return;
        const pane = state.draft.top;
        state.newBar = "";
        applyDraft({ ...state.draft, top: { ...pane, bars: [...pane.bars, newBar(name, pane.bars.length)] } });
        return;
      }
      case "bar-remove": {
        if (!state.draft) return;
        const pane = state.draft.top;
        applyDraft({ ...state.draft, top: { ...pane, bars: pane.bars.filter((_, position) => position !== index) } });
        return;
      }
      case "filter-add":
        if (state.draft) {
          applyDraft({
            ...state.draft,
            filter: { ...state.draft.filter, rows: [...state.draft.filter.rows, newFilterRow()] },
          });
        }
        return;
      case "filter-remove":
        if (state.draft) {
          applyDraft({
            ...state.draft,
            filter: { ...state.draft.filter, rows: state.draft.filter.rows.filter((_, position) => position !== index) },
          });
        }
        return;
      case "filter-up":
        if (state.draft) applyDraft({ ...state.draft, filter: moveFilterRow(state.draft.filter, index, -1) });
        return;
      case "filter-down":
        if (state.draft) applyDraft({ ...state.draft, filter: moveFilterRow(state.draft.filter, index, 1) });
        return;
      case "series-add": {
        const pane = state.draft?.bottom;
        if (!state.draft || !pane?.profile) return;
        setProfile({
          series: [
            ...pane.profile.series,
            { source: "actual", depiction: "date", visible: true, color: null },
          ],
        });
        return;
      }
      case "series-remove": {
        const pane = state.draft?.bottom;
        if (!state.draft || !pane?.profile) return;
        setProfile({ series: pane.profile.series.filter((_, position) => position !== index) });
        return;
      }
      default:
        return;
    }
  });

  /**
   * The one form editor for the whole window.
   *
   * Both `input` (as the operator types) and `change` (when a control is committed) are routed
   * here, so a dropdown cannot edit a field the text box would treat differently. That shared
   * route is also why every control writes an *absolute* value -- the text, or the element's own
   * `checked` state -- instead of toggling: one click on a checkbox fires `input` and then
   * `change`, and a toggle would undo itself.
   */
  function applyFormEvent(target: HTMLElement | null): void {
    if (!target) return;
    // Declared below with the other handlers; block-level function declarations are hoisted.
    const importInput = target.closest<HTMLInputElement>("[data-trkl-import]");
    if (importInput) {
      void readImportFile(importInput);
      return;
    }
    const availability = target.closest<HTMLInputElement>("[data-trkl-cell='available-to']");
    if (availability && state.draft) {
      const chosen = availability.value as TrackingLayoutAvailability;
      // The id belongs to the audience, not to the session: switching away from Another User
      // drops it, so a later Save cannot carry a share the operator has just taken back.
      applyDraft({ ...state.draft, available_to: chosen, shared_user_id: sharedUserFor(chosen, state.draft.shared_user_id) });
      return;
    }
    /** Read a chosen layout file, and refuse it here if it is not the exchange document. */
    async function readImportFile(input: HTMLInputElement): Promise<void> {
      const file = input.files?.[0];
      input.value = "";
      if (!file) return;
      let text = "";
      try {
        text = await file.text();
      } catch {
        text = "";
      }
      const parsed = parseLayoutExchangeText(text);
      if (!parsed.ok) {
        state.notice = {
          kind: "error",
          message: say(
            locale,
            `The layout file is not JSON, or not a CUBI tracking-layout document (${parsed.code})`,
            `پروندهٔ چیدمان یا JSON نیست یا سند چیدمان CUBI نیست (${parsed.code})`,
          ),
        };
        render();
        return;
      }
      state.importText = text;
      void importLayout(text);
    }

    const cell = target.dataset.trklCell;
    const value =
      (target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | null)?.value ?? "";
    const checked = (target as HTMLInputElement).checked;
    // Rows are edited by their own dataset, not by `data-trkl-cell`, and they are the majority of
    // the Design tab's controls, so they are served before the named cells.
    if (applyRowEdits(target)) return;
    // The list on the Open tab exists before any layout is opened, so these cannot require a draft.
    switch (cell) {
      case "query":
        state.query = value;
        render();
        return;
      case "new-bar":
        // The pickers hold their choice in state instead of being read back off the DOM, so the
        // Add buttons work from the window's own record of what was selected.
        state.newBar = value;
        return;
      case "import-text":
        state.importText = value;
        render();
        return;
      case "kind-filter":
        state.kindFilter = value;
        void reload();
        return;
      case "limit":
        state.limit = clampLayoutLimit(value);
        void reload();
        return;
      case "new-kind":
        state.newKind = value as TrackingLayoutKind;
        render();
        return;
      case "new-name":
        state.newName = value;
        render();
        return;
      case "add-column-top":
        state.addColumn = { ...state.addColumn, top: value };
        return;
      case "add-column-bottom":
        state.addColumn = { ...state.addColumn, bottom: value };
        return;
    }

    // Everything below belongs to an opened document. It is read into a local because `state.draft`
    // loses its non-null narrowing across the render calls above, and each branch has to hand a
    // whole draft back to `applyDraft`.
    const draft = state.draft;
    if (!draft) return;
    switch (cell) {
      case "name":
        applyDraft({ ...draft, name: value });
        return;
      case "notes":
        applyDraft({ ...draft, notes: value === "" ? null : value });
        return;
      case "shared-user":
        applyDraft({ ...draft, shared_user_id: sharedUserFor(draft.available_to, value) });
        return;
      case "visibility-expand":
        applyDraft({ ...draft, visibility_expand: value });
        return;
      // Every checkbox is written from the element's own `checked` state, never from a toggle: the
      // same click arrives as `input` and then `change`, so a toggle would undo itself.
      case "top-visible":
        patchTop({ visible: checked });
        return;
      case "top-left-columns":
        patchTop({ show_left_columns: checked });
        return;
      case "bottom-visible":
        patchBottom({ visible: checked });
        return;
      case "bottom-pane": {
        const pane = draft.bottom;
        const next: LayoutPaneDraft = {
          ...pane,
          pane: value,
          profile:
            value === "profile"
              ? (pane.profile ?? {
                  basis: "cost",
                  actuals: "actual-to-date",
                  resource_classes: ["labor"],
                  series: [{ source: "baseline", depiction: "date", visible: true, color: null }],
                  earned_value_cumulative: false,
                  histogram: "regular",
                })
              : pane.profile,
        };
        applyDraft({ ...draft, bottom: next });
        return;
      }
      case "group-standard":
        applyDraft({ ...draft, group_sort: { ...draft.group_sort, standard: value } });
        return;
      case "group-sort":
        applyDraft({ ...draft, group_sort: { ...draft.group_sort, sort: value } });
        return;
      case "group-direction":
        applyDraft({ ...draft, group_sort: { ...draft.group_sort, direction: value } });
        return;
      case "time-major":
        applyDraft({ ...draft, timescale: { ...draft.timescale, major: value } });
        return;
      case "time-minor":
        applyDraft({ ...draft, timescale: { ...draft.timescale, minor: value } });
        return;
      case "time-format":
        applyDraft({ ...draft, timescale: { ...draft.timescale, date_format: value } });
        return;
      case "filter-combinator":
        applyDraft({ ...draft, filter: { ...draft.filter, combinator: value } });
        return;
      case "profile-basis":
        setProfile({ basis: value });
        return;
      case "profile-actuals":
        setProfile({ actuals: value });
        return;
      case "profile-histogram":
        setProfile({ histogram: value });
        return;
      case "profile-ev-cumulative":
        setProfile({ earned_value_cumulative: checked });
        return;
      default:
        return;
    }
  }

  /**
   * The table editors: one pass over the row's dataset, because a column, bar, filter row and
   * profile series all identify themselves the same way (a cell name inside a numbered row).
   *
   * The row index and the pane side are read off the row element rather than the control: the
   * window writes `data-trkl-index` on the `<tr>`, so a control that asks for its own index would
   * find none and the edit would silently do nothing.
   *
   * Returns whether the control belonged to a row, so the caller knows not to fall through.
   */
  function applyRowEdits(target: HTMLElement): boolean {
    const dataset = target.dataset;
    const index = Number(target.closest<HTMLElement>("[data-trkl-index]")?.dataset.trklIndex ?? -1);
    const side = target.closest<HTMLElement>("[data-trkl-pane]")?.dataset.trklPane;
    const value = (target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement)?.value ?? "";
    const checked = (target as HTMLInputElement).checked;

    const columnCell = dataset.trklColumn;
    if (columnCell && (side === "top" || side === "bottom") && index >= 0) {
      if (columnCell === "label") setColumn(side, index, { label: value === "" ? null : value });
      else if (columnCell === "width") setColumn(side, index, { width: Number(value) || 0 });
      else if (columnCell === "alignment") setColumn(side, index, { alignment: value });
      else if (columnCell === "visible") setColumn(side, index, { visible: checked });
      else if (columnCell === "pinned") setColumn(side, index, { pinned: checked });
      else if (columnCell === "frozen") setColumn(side, index, { frozen: checked });
      return true;
    }

    const barCell = dataset.trklBar;
    if (barCell && state.draft) {
      const bars = state.draft.top.bars.map((bar, position) => {
        if (position !== index) return bar;
        if (barCell === "name") return { ...bar, name: value };
        if (barCell === "timescale") return { ...bar, timescale: value };
        return { ...bar, visible: checked };
      });
      applyDraft({ ...state.draft, top: { ...state.draft.top, bars } });
      return true;
    }

    const filterCell = dataset.trklFilter;
    if (filterCell && state.draft) {
      if (filterCell === "field") {
        // The value vocabulary belongs to the parameter (Status offers the status codes, Total
        // Float takes a number), so picking a new Parameter empties the Value cell.
        setFilterRow(index, { field: value, value: null });
      } else if (filterCell === "is") {
        setFilterRow(index, {
          is: value,
          value: operatorTakesNoValue(value) ? null : (state.draft.filter.rows[index]?.value ?? null),
        });
      } else {
        setFilterRow(index, { value: filterValueFrom(target, value) });
      }
      return true;
    }

    const seriesCell = dataset.trklSeries;
    const profile = state.draft?.bottom.profile;
    if (seriesCell && profile) {
      const series = profile.series.map((item, position) => {
        if (position !== index) return item;
        if (seriesCell === "source") return { ...item, source: value };
        if (seriesCell === "depiction") return { ...item, depiction: value };
        if (seriesCell === "color") return { ...item, color: value };
        return { ...item, visible: checked };
      });
      setProfile({ series });
      return true;
    }

    const profileClass = dataset.trklProfileClass;
    if (profileClass && profile) {
      setProfile({
        resource_classes: checked
          ? [...new Set([...profile.resource_classes, profileClass])]
          : profile.resource_classes.filter((item) => item !== profileClass),
      });
      return true;
    }
    return false;
  }

  host.addEventListener("input", (event) => formEvent(event));
  host.addEventListener("change", (event) => formEvent(event));

  /** Shared tail of the two routes, so a select and a text box reach the same editor. */
  function formEvent(event: Event): void {
    applyFormEvent(event.target as HTMLElement | null);
  }

  host.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key !== "Enter") return;
    const target = event.target as HTMLElement | null;
    if (target?.dataset.trklCell === "new-name") {
      event.preventDefault();
      void createLayout();
    }
  });

  /** The directory is a convenience: read it once, and fall back to a plain id field. */
  if (options.users) {
    void options
      .users()
      .then((users) => {
        state.users = users;
        if (state.draft?.available_to === "another-user") render();
      })
      .catch(() => {
        state.users = [];
      });
  }

  void reload();
}

/**
 * Open the register as a modal, the way the Global Change and Apply Actuals windows do: the
 * frame lives on `document.body`, so it carries the shared `.cp-modal-register` scope that the
 * aliases in `apps/web/styles.css` name, and everything else stays in
 * :func:`mountWorkspaceTrackingLayoutsPage`.
 */
export function mountWorkspaceTrackingLayoutsDialog(options: TrackingLayoutsWindowOptions): void {
  if (typeof document === "undefined") return;
  document.querySelectorAll<HTMLElement>("[data-trkl-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-trkl-dialog cp-modal-register";
  dialog.dataset.trklDialog = "";
  dialog.setAttribute("dir", getWorkspaceLocaleDirection(options.locale as never));
  const body = document.createElement("div");
  body.dataset.trklHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = say(options.locale, "Close", "بستن");
  footer.innerHTML = `<button type="button" data-trkl-action="close-dialog">${esc(closeLabel)}</button>`;
  dialog.append(body, footer);
  document.body.append(dialog);

  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };
  dialog.addEventListener("click", (event) => {
    if ((event.target as HTMLElement).closest("[data-trkl-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  body.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key === "Escape") close();
  });
  body.addEventListener("workspace-tracking-layouts-close-requested", () => close());
  mountWorkspaceTrackingLayoutsPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

/**
 * The register's own surface re-exported, so a caller (and the window's tests) reads the
 * vocabulary tuples, the path builder and the copy verb from the module that presents them.
 * They stay defined in `tracking-layout-api.ts`, which mirrors the Python tuples 1:1; this only
 * avoids a second import everywhere the window is used.
 */
export {
  TRACKING_LAYOUT_AVAILABILITY,
  TRACKING_LAYOUT_KINDS,
  copyTrackingLayout,
  trackingLayoutsPath,
} from "./tracking-layout-api.js";
export type { TrackingLayoutEntry, TrackingLayoutDocument, TrackingLayoutCatalogue } from "./tracking-layout-api.js";
