/**
 * Typed client for the tracking-layout register (Help v26 G57535-02 Ch.8, printed pp. 1-12).
 *
 * Server side of the same contract:
 *   - document model  `src/construction_pm/tracking_layout.py`        (`p6-tracking-layout.v1`)
 *   - register service `src/construction_pm/tracking_layout_api.py`
 *   - HTTP family      `src/construction_pm/http/tracking_layout_routes.py`
 *     namespace `/api/projects/<project>/p6/tracking-layouts`
 *   - exchange file    `cubi-tracking-layout.v1` (`GET …/{id}/export`, `POST …/import`)
 *
 * Conventions are the ones `global-change-api.ts` established: every request goes through
 * the shared `ApiTransport` (never a private `fetch`), every response is parsed fail-closed
 * into frozen types, and a shape the server did not send becomes a stable local error code
 * instead of `undefined` spreading through the window.
 *
 * Three wire facts are load-bearing here and are stated so the UI cannot drift from them:
 *
 * 1. **The document owns its revision.** `POST` creates at revision 0; `PUT`, `DELETE` and
 *    `/share` compare against the revision the window read (`TRACKING_LAYOUT_REVISION_REQUIRED`
 *    when the body names no revision at all, `TRACKING_LAYOUT_REVISION_CONFLICT` when it is
 *    stale). The window therefore re-reads after every accepted write rather than assuming.
 * 2. **An import always lands as the importer's own.** `POST /import` takes the exported file
 *    verbatim and ignores the tenant/project/owner it claims, returning revision 0 (`201`).
 * 3. **`kind` decides the top pane.** `KIND_TOP_PANE` is validated server-side
 *    (`TRACKING_LAYOUT_KIND_PANE_MISMATCH`), so the window derives the pane from the kind it
 *    was given by `/catalogue` and never lets the two disagree in the payload.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const TRACKING_LAYOUT_CONTRACT = "p6-tracking-layout.v1";
export const TRACKING_LAYOUT_EXCHANGE_FORMAT = "cubi-tracking-layout.v1";
export const TRACKING_LAYOUT_LIST_LIMIT_DEFAULT = 100;
/** `_LIST_LIMIT_MAX` in tracking_layout_routes.py; a larger page is a 400, not a clamp. */
export const TRACKING_LAYOUT_LIST_LIMIT_MAX = 500;
export const TRACKING_LAYOUT_NAME_MAX = 80;
export const TRACKING_LAYOUT_FILTER_ROWS_MAX = 40;
export const TRACKING_LAYOUT_COLUMNS_MAX = 120;

export const TRACKING_LAYOUT_KINDS = [
  "project-table",
  "project-bar-chart",
  "project-gantt-profile",
  "resource-analysis",
] as const;
export const TRACKING_LAYOUT_AVAILABILITY = ["current-user", "all-users", "another-user"] as const;
export const TOP_LAYOUT_PANES = ["table", "bar-chart", "gantt"] as const;
export const BOTTOM_LAYOUT_PANES = ["profile", "spreadsheet", "hidden"] as const;
/** p.377 "Group and Sort … standard settings": project, EPS/WBS, OBS or WBS category. */
export const GROUP_STANDARDS = ["none", "project", "eps-wbs", "obs", "wbs-category"] as const;
export const LAYOUT_SORTS = [
  "activity_id",
  "name",
  "start",
  "finish",
  "total_float",
  "percent_complete",
  "status",
] as const;
export const LAYOUT_SORT_DIRECTIONS = ["asc", "desc"] as const;
export const FILTER_COMBINATORS = ["all", "any"] as const;
export const FILTER_OPERATORS = [
  "is",
  "is not",
  "is one of",
  "is not one of",
  "contains",
  "does not contain",
  "begins with",
  "ends with",
  "is greater than",
  "is greater than or equal to",
  "is less than",
  "is less than or equal to",
  "is empty",
  "is not empty",
] as const;
/** The server refuses a value for exactly these (`TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN`). */
export const UNARY_FILTER_OPERATORS: readonly string[] = ["is empty", "is not empty"];
export const TIMESCALE_INCREMENTS = [
  "day",
  "week",
  "month",
  "quarter",
  "year",
  "fiscal-year",
  "fiscal-period",
] as const;
export const LAYOUT_DATE_FORMATS = [
  "yyyy-MM-dd",
  "MM/dd/yyyy",
  "dd/MM/yyyy",
  "dd.MM.yyyy",
] as const;
export const PROFILE_BASIS = ["cost", "units"] as const;
export const PROFILE_ACTUALS = ["actual-to-date", "past-period-actuals"] as const;
export const PROFILE_RESOURCE_CLASSES = ["labor", "nonlabor", "material", "expense"] as const;
export const PROFILE_SERIES_SOURCES = [
  "baseline",
  "actual",
  "remaining",
  "forecast",
  "projected",
] as const;
export const PROFILE_SERIES_DEPICTIONS = ["date", "cumulative"] as const;
export const PROFILE_HISTOGRAMS = ["regular", "stacked"] as const;
export const BAR_TIMESCALES = [
  "current",
  "forecast",
  "expected",
  "target",
  "actual",
  "remaining",
  "projected",
] as const;
export const VISIBILITY_EXPANDS = ["all", "highest"] as const;

export type TrackingLayoutKind = (typeof TRACKING_LAYOUT_KINDS)[number];
export type TrackingLayoutAvailability = (typeof TRACKING_LAYOUT_AVAILABILITY)[number];
export type TrackingTopPane = (typeof TOP_LAYOUT_PANES)[number];
export type TrackingBottomPane = (typeof BOTTOM_LAYOUT_PANES)[number];

export type LayoutColumnDraft = {
  field_id: string;
  visible: boolean;
  order: number;
  label: string | null;
  width: number;
  alignment: string;
  pinned: boolean;
  frozen: boolean;
};

export type LayoutColumn = Readonly<LayoutColumnDraft>;

export type FilterRowDraft = { field: string; is: string; value: string | null };
export type FilterRow = Readonly<FilterRowDraft>;

export type LayoutFilterDraft = { combinator: string; rows: FilterRowDraft[] };
export type LayoutFilter = Readonly<{ combinator: string; rows: readonly FilterRow[] }>;

export type ProfileSeriesDraft = {
  source: string;
  depiction: string;
  visible: boolean;
  color: string | null;
};
export type ProfileSeries = Readonly<ProfileSeriesDraft>;

export type ProfileOptionsDraft = {
  basis: string;
  actuals: string;
  resource_classes: string[];
  series: ProfileSeriesDraft[];
  earned_value_cumulative: boolean;
  histogram: string;
};
export type ProfileOptions = Readonly<{
  basis: string;
  actuals: string;
  resource_classes: readonly string[];
  series: readonly ProfileSeries[];
  earned_value_cumulative: boolean;
  histogram: string;
}>;

export type GanttBarDraft = {
  bar_id: string;
  name: string;
  timescale: string;
  filter_id: string | null;
  visible: boolean;
};
export type GanttBar = Readonly<GanttBarDraft>;

export type LayoutPaneDraft = {
  pane: string;
  visible: boolean;
  show_left_columns: boolean;
  columns: LayoutColumnDraft[];
  bars: GanttBarDraft[];
  timescale_fields: string[];
  profile: ProfileOptionsDraft | null;
};
export type LayoutPane = Readonly<{
  pane: string;
  visible: boolean;
  show_left_columns: boolean;
  columns: readonly LayoutColumn[];
  bars: readonly GanttBar[];
  timescale_fields: readonly string[];
  profile: ProfileOptions | null;
}>;

export type GroupSortDraft = { standard: string; sort: string; direction: string };
export type GroupSort = Readonly<GroupSortDraft>;

export type TimescaleDraft = { major: string; minor: string; date_format: string };
export type Timescale = Readonly<TimescaleDraft>;

/** The stored document, exactly as `TrackingLayout.as_document()` emits it. */
export type TrackingLayoutDocument = Readonly<{
  schema_version: string;
  layout_id: string;
  name: string;
  kind: string;
  available_to: string;
  shared_user_id: string | null;
  revision: number;
  top: LayoutPane;
  bottom: LayoutPane;
  visibility_expand: string;
  group_sort: GroupSort;
  timescale: Timescale;
  filter: LayoutFilter;
  notes: string | null;
}>;

/** The list row: enough to render the Open dialog, never the document (service `as_entry`). */
export type TrackingLayoutEntry = Readonly<{
  layout_id: string;
  name: string;
  kind: string;
  available_to: string;
  revision: number;
  owner: string;
  created_by: string;
}>;

export type TrackingLayoutCatalogue = Readonly<{
  contract_version: string;
  kind: "tracking_layout_catalogue";
  kinds: readonly Readonly<{ kind: string; top_pane: string; bottom_panes: readonly string[] }>[];
  availability: readonly string[];
}>;

export type TrackingLayoutList = Readonly<{
  contract_version: string;
  kind: "tracking_layout_list";
  layouts: readonly TrackingLayoutEntry[];
}>;

export type TrackingLayoutRevisions = Readonly<{
  contract_version: string;
  kind: "tracking_layout_revisions";
  layout_id: string;
  revisions: readonly TrackingLayoutDocument[];
}>;

/** A write answer: the service returns the stored document plus the caller's visibility. */
export type TrackingLayoutWrite = Readonly<{
  contract_version: string;
  kind: "tracking_layout_document";
  layout: TrackingLayoutDocument;
  visibility: Record<string, unknown>;
}>;

/** The file body `GET …/export` returns and `POST /import` accepts verbatim. */
export type TrackingExchangeDocument = Readonly<{
  format: string;
  name: string;
  layout: TrackingLayoutDocument;
}>;

export type TrackingLayoutDeleted = Readonly<{
  contract_version: string;
  kind: "tracking_layout_deleted";
  layout_id: string;
}>;

// ---------------------------------------------------------------- parsing

type Json = Record<string, unknown>;

function record(value: unknown): Json | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Json)
    : null;
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function optionalText(value: unknown): string | null | undefined {
  if (value === null || value === undefined) return null;
  return typeof value === "string" ? value : undefined;
}

function wholeNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && Math.round(value) === value
    ? value
    : null;
}

function realNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function flag(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function listOf(value: unknown): unknown[] | null {
  return Array.isArray(value) ? value : null;
}

function texts(value: unknown): string[] | null {
  const list = listOf(value);
  if (list === null) return null;
  const out: string[] = [];
  for (const item of list) {
    const asText = text(item);
    if (asText === null) return null;
    out.push(asText);
  }
  return out;
}

function parseColumn(value: unknown): LayoutColumn | null {
  const item = record(value);
  if (item === null) return null;
  const fieldId = text(item.field_id);
  const visible = flag(item.visible);
  const order = wholeNumber(item.order);
  const label = optionalText(item.label);
  const width = realNumber(item.width);
  const alignment = text(item.alignment);
  const pinned = flag(item.pinned);
  const frozen = flag(item.frozen);
  if (
    fieldId === null ||
    visible === null ||
    order === null ||
    label === undefined ||
    width === null ||
    alignment === null ||
    pinned === null ||
    frozen === null
  ) {
    return null;
  }
  return Object.freeze({
    field_id: fieldId,
    visible,
    order,
    label,
    width,
    alignment,
    pinned,
    frozen,
  });
}

function parseFilterRow(value: unknown): FilterRow | null {
  const item = record(value);
  if (item === null) return null;
  const field = text(item.field);
  const is = text(item.is);
  const valueText = optionalText(item.value);
  if (field === null || is === null || valueText === undefined) return null;
  return Object.freeze({ field, is, value: valueText });
}

function parseFilter(value: unknown): LayoutFilter | null {
  const item = record(value);
  if (item === null) return null;
  const combinator = text(item.combinator);
  const rows = listOf(item.rows);
  if (combinator === null || rows === null) return null;
  const parsed: FilterRow[] = [];
  for (const row of rows) {
    const one = parseFilterRow(row);
    if (one === null) return null;
    parsed.push(one);
  }
  return Object.freeze({ combinator, rows: Object.freeze(parsed) });
}

function parseSeries(value: unknown): ProfileSeries | null {
  const item = record(value);
  if (item === null) return null;
  const source = text(item.source);
  const depiction = text(item.depiction);
  const visible = flag(item.visible);
  const color = optionalText(item.color);
  if (source === null || depiction === null || visible === null || color === undefined) return null;
  return Object.freeze({ source, depiction, visible, color });
}

function parseProfile(value: unknown): ProfileOptions | null {
  if (value === null || value === undefined) return null;
  const item = record(value);
  if (item === null) return null;
  const basis = text(item.basis);
  const actuals = text(item.actuals);
  const classes = texts(item.resource_classes);
  const rawSeries = listOf(item.series);
  const cumulative = flag(item.earned_value_cumulative);
  const histogram = text(item.histogram);
  if (
    basis === null ||
    actuals === null ||
    classes === null ||
    rawSeries === null ||
    cumulative === null ||
    histogram === null
  ) {
    return null;
  }
  const series: ProfileSeries[] = [];
  for (const entry of rawSeries) {
    const one = parseSeries(entry);
    if (one === null) return null;
    series.push(one);
  }
  return Object.freeze({
    basis,
    actuals,
    resource_classes: Object.freeze(classes),
    series: Object.freeze(series),
    earned_value_cumulative: cumulative,
    histogram,
  });
}

function parseBar(value: unknown): GanttBar | null {
  const item = record(value);
  if (item === null) return null;
  const barId = text(item.bar_id);
  const name = text(item.name);
  const timescale = text(item.timescale);
  const filterId = optionalText(item.filter_id);
  const visible = flag(item.visible);
  if (barId === null || name === null || timescale === null || filterId === undefined || visible === null) {
    return null;
  }
  return Object.freeze({ bar_id: barId, name, timescale, filter_id: filterId, visible });
}

function parsePane(value: unknown): LayoutPane | null {
  const item = record(value);
  if (item === null) return null;
  const pane = text(item.pane);
  const visible = flag(item.visible);
  const showLeft = flag(item.show_left_columns);
  const rawColumns = listOf(item.columns);
  const rawBars = listOf(item.bars);
  const timeFields = texts(item.timescale_fields);
  if (
    pane === null ||
    visible === null ||
    showLeft === null ||
    rawColumns === null ||
    rawBars === null ||
    timeFields === null
  ) {
    return null;
  }
  const columns: LayoutColumn[] = [];
  for (const entry of rawColumns) {
    const one = parseColumn(entry);
    if (one === null) return null;
    columns.push(one);
  }
  const bars: GanttBar[] = [];
  for (const entry of rawBars) {
    const one = parseBar(entry);
    if (one === null) return null;
    bars.push(one);
  }
  // `profile` is null unless the pane is a profile; a malformed one is a parse failure
  // rather than a silently dropped setting, because the window can rewrite it.
  const rawProfile = item.profile;
  let profile: ProfileOptions | null = null;
  if (rawProfile !== null && rawProfile !== undefined) {
    profile = parseProfile(rawProfile);
    if (profile === null) return null;
  }
  return Object.freeze({
    pane,
    visible,
    show_left_columns: showLeft,
    columns: Object.freeze(columns),
    bars: Object.freeze(bars),
    timescale_fields: Object.freeze(timeFields),
    profile,
  });
}

function parseGroupSort(value: unknown): GroupSort | null {
  const item = record(value);
  if (item === null) return null;
  const standard = text(item.standard);
  const sort = text(item.sort);
  const direction = text(item.direction);
  if (standard === null || sort === null || direction === null) return null;
  return Object.freeze({ standard, sort, direction });
}

function parseTimescale(value: unknown): Timescale | null {
  const item = record(value);
  if (item === null) return null;
  const major = text(item.major);
  const minor = text(item.minor);
  const dateFormat = text(item.date_format);
  if (major === null || minor === null || dateFormat === null) return null;
  return Object.freeze({ major, minor, date_format: dateFormat });
}

export function parseLayoutDocument(value: unknown): TrackingLayoutDocument | null {
  const item = record(value);
  if (item === null) return null;
  const schemaVersion = text(item.schema_version);
  const layoutId = text(item.layout_id);
  const name = text(item.name);
  const kind = text(item.kind);
  const availableTo = text(item.available_to);
  const sharedUserId = optionalText(item.shared_user_id);
  const revision = wholeNumber(item.revision);
  const top = parsePane(item.top);
  const bottom = parsePane(item.bottom);
  const expand = text(item.visibility_expand);
  const groupSort = parseGroupSort(item.group_sort);
  const timescale = parseTimescale(item.timescale);
  const filter = parseFilter(item.filter);
  const notes = optionalText(item.notes);
  if (
    schemaVersion === null ||
    layoutId === null ||
    name === null ||
    kind === null ||
    availableTo === null ||
    sharedUserId === undefined ||
    revision === null ||
    top === null ||
    bottom === null ||
    expand === null ||
    groupSort === null ||
    timescale === null ||
    filter === null ||
    notes === undefined
  ) {
    return null;
  }
  return Object.freeze({
    schema_version: schemaVersion,
    layout_id: layoutId,
    name,
    kind,
    available_to: availableTo,
    shared_user_id: sharedUserId,
    revision,
    top,
    bottom,
    visibility_expand: expand,
    group_sort: groupSort,
    timescale,
    filter,
    notes,
  });
}

function parseEntry(value: unknown): TrackingLayoutEntry | null {
  const item = record(value);
  if (item === null) return null;
  const layoutId = text(item.layout_id);
  const name = text(item.name);
  const kind = text(item.kind);
  const availableTo = text(item.available_to);
  const revision = wholeNumber(item.revision);
  const owner = text(item.owner);
  const createdBy = text(item.created_by);
  if (
    layoutId === null ||
    name === null ||
    kind === null ||
    availableTo === null ||
    revision === null ||
    owner === null ||
    createdBy === null
  ) {
    return null;
  }
  return Object.freeze({ layout_id: layoutId, name, kind, available_to: availableTo, revision, owner, created_by: createdBy });
}

export function parseCatalogue(value: unknown): TrackingLayoutCatalogue | null {
  const item = record(value);
  if (item === null) return null;
  if (item.kind !== "tracking_layout_catalogue") return null;
  const contractVersion = text(item.contract_version);
  const availability = texts(item.availability);
  const rawKinds = listOf(item.kinds);
  if (contractVersion === null || availability === null || rawKinds === null) return null;
  const kinds: TrackingLayoutCatalogue["kinds"][number][] = [];
  for (const entry of rawKinds) {
    const one = record(entry);
    const kind = one === null ? null : text(one.kind);
    const topPane = one === null ? null : text(one.top_pane);
    const bottomPanes = one === null ? null : texts(one.bottom_panes);
    if (kind === null || topPane === null || bottomPanes === null) return null;
    kinds.push(Object.freeze({ kind, top_pane: topPane, bottom_panes: Object.freeze(bottomPanes) }));
  }
  return Object.freeze({
    contract_version: contractVersion,
    kind: "tracking_layout_catalogue",
    kinds: Object.freeze(kinds),
    availability: Object.freeze(availability),
  });
}

export function parseLayoutList(value: unknown): TrackingLayoutList | null {
  const item = record(value);
  if (item === null) return null;
  if (item.kind !== "tracking_layout_list") return null;
  const contractVersion = text(item.contract_version);
  const rawLayouts = listOf(item.layouts);
  if (contractVersion === null || rawLayouts === null) return null;
  const layouts: TrackingLayoutEntry[] = [];
  for (const entry of rawLayouts) {
    const one = parseEntry(entry);
    if (one === null) return null;
    layouts.push(one);
  }
  return Object.freeze({
    contract_version: contractVersion,
    kind: "tracking_layout_list",
    layouts: Object.freeze(layouts),
  });
}

export function parseLayoutWrite(value: unknown): TrackingLayoutWrite | null {
  const item = record(value);
  if (item === null) return null;
  if (item.kind !== "tracking_layout_document") return null;
  const contractVersion = text(item.contract_version);
  const layout = parseLayoutDocument(item.layout);
  const visibility = record(item.visibility);
  if (contractVersion === null || layout === null || visibility === null) return null;
  return Object.freeze({
    contract_version: contractVersion,
    kind: "tracking_layout_document",
    layout,
    visibility: visibility as Record<string, unknown>,
  });
}

export function parseLayoutRevisions(value: unknown): TrackingLayoutRevisions | null {
  const item = record(value);
  if (item === null) return null;
  if (item.kind !== "tracking_layout_revisions") return null;
  const contractVersion = text(item.contract_version);
  const layoutId = text(item.layout_id);
  const rawRevisions = listOf(item.revisions);
  if (contractVersion === null || layoutId === null || rawRevisions === null) return null;
  const revisions: TrackingLayoutDocument[] = [];
  for (const entry of rawRevisions) {
    const one = parseLayoutDocument(entry);
    if (one === null) return null;
    revisions.push(one);
  }
  return Object.freeze({
    contract_version: contractVersion,
    kind: "tracking_layout_revisions",
    layout_id: layoutId,
    revisions: Object.freeze(revisions),
  });
}

export function parseExchangeDocument(value: unknown): TrackingExchangeDocument | null {
  const item = record(value);
  if (item === null) return null;
  if (item.format !== TRACKING_LAYOUT_EXCHANGE_FORMAT) return null;
  const name = text(item.name);
  const layout = parseLayoutDocument(item.layout);
  if (name === null || layout === null) return null;
  return Object.freeze({ format: TRACKING_LAYOUT_EXCHANGE_FORMAT, name, layout });
}

export function parseDeletedLayout(value: unknown): TrackingLayoutDeleted | null {
  const item = record(value);
  if (item === null) return null;
  if (item.kind !== "tracking_layout_deleted") return null;
  const contractVersion = text(item.contract_version);
  const layoutId = text(item.layout_id);
  if (contractVersion === null || layoutId === null) return null;
  return Object.freeze({
    contract_version: contractVersion,
    kind: "tracking_layout_deleted",
    layout_id: layoutId,
  });
}

// ---------------------------------------------------------------- documents

function columnDraft(value: unknown): LayoutColumnDraft {
  const item = record(value);
  return {
    field_id: typeof item?.field_id === "string" ? item.field_id : "",
    visible: item?.visible !== false,
    order: typeof item?.order === "number" ? item.order : 0,
    label: typeof item?.label === "string" ? item.label : null,
    width: typeof item?.width === "number" ? item.width : 120,
    alignment: typeof item?.alignment === "string" ? item.alignment : "start",
    pinned: item?.pinned === true,
    frozen: item?.frozen === true,
  };
}

function paneDraft(value: unknown, pane: string): LayoutPaneDraft {
  const item = record(value);
  const columns = listOf(item?.columns) ?? [];
  const bars = listOf(item?.bars) ?? [];
  const profile = record(item?.profile);
  return {
    pane: typeof item?.pane === "string" ? item.pane : pane,
    visible: item?.visible !== false,
    show_left_columns: item?.show_left_columns !== false,
    columns: columns.map(columnDraft),
    bars: bars.map((entry) => {
      const one = record(entry);
      return {
        bar_id: typeof one?.bar_id === "string" ? one.bar_id : "",
        name: typeof one?.name === "string" ? one.name : "",
        timescale: typeof one?.timescale === "string" ? one.timescale : "current",
        filter_id: typeof one?.filter_id === "string" ? one.filter_id : null,
        visible: one?.visible !== false,
      };
    }),
    timescale_fields: (texts(item?.timescale_fields) ?? []) as string[],
    profile: profile === null ? null : profileOptionsDraft(profile),
  };
}

function profileOptionsDraft(item: Json): ProfileOptionsDraft {
  const series = listOf(item.series) ?? [];
  return {
    basis: typeof item.basis === "string" ? item.basis : "cost",
    actuals: typeof item.actuals === "string" ? item.actuals : "actual-to-date",
    resource_classes: (texts(item.resource_classes) ?? []) as string[],
    series: series.map((entry) => {
      const one = record(entry);
      return {
        source: typeof one?.source === "string" ? one.source : "baseline",
        depiction: typeof one?.depiction === "string" ? one.depiction : "date",
        visible: one?.visible !== false,
        color: typeof one?.color === "string" ? one.color : null,
      };
    }),
    earned_value_cumulative: item.earned_value_cumulative === true,
    histogram: typeof item.histogram === "string" ? item.histogram : "regular",
  };
}

/** The pane a top-level kind must carry (`KIND_TOP_PANE`, validated server-side). */
export const KIND_TOP_PANE: Readonly<Record<string, TrackingTopPane>> = Object.freeze({
  "project-table": "table",
  "project-bar-chart": "bar-chart",
  "project-gantt-profile": "gantt",
  "resource-analysis": "gantt",
});

/**
 * A new layout body: the p.1-2 defaults, with the caller's patch applied last.
 *
 * The register validates rather than repairs, so every field the model names has to be
 * present here. `layout_id`, `revision` and ownership are deliberately absent: the server
 * assigns them (`save_layout` ignores a client-chosen id), and sending them is how a
 * mis-wired window would claim another user's row.
 */
export function newLayoutDocument(
  kind: TrackingLayoutKind,
  name: string,
  patch: Partial<{
    available_to: TrackingLayoutAvailability;
    shared_user_id: string | null;
    notes: string | null;
    top: Partial<LayoutPaneDraft>;
    bottom: Partial<LayoutPaneDraft>;
    visibility_expand: string;
    group_sort: Partial<GroupSortDraft>;
    timescale: Partial<TimescaleDraft>;
    filter: Partial<LayoutFilterDraft>;
  }> = {},
): Json {
  const topPane = KIND_TOP_PANE[kind] ?? "table";
  const top = { ...paneDraft(null, topPane), ...(patch.top ?? {}) };
  top.pane = topPane;
  const bottom = { ...paneDraft(null, "hidden"), ...(patch.bottom ?? {}) };
  const body: Json = {
    schema_version: TRACKING_LAYOUT_CONTRACT,
    name,
    kind,
    available_to: patch.available_to ?? "current-user",
    shared_user_id: patch.shared_user_id ?? null,
    top,
    bottom,
    visibility_expand: patch.visibility_expand ?? "highest",
    group_sort: {
      standard: "none",
      sort: "start",
      direction: "asc",
      ...(patch.group_sort ?? {}),
    },
    timescale: {
      major: "month",
      minor: "week",
      date_format: "yyyy-MM-dd",
      ...(patch.timescale ?? {}),
    },
    filter: {
      combinator: "all",
      rows: [],
      ...(patch.filter ?? {}),
    },
    notes: patch.notes ?? null,
  };
  return body;
}

/** The document a window holds, as the body `PUT`/`POST` expects (revision included). */
export function documentBody(layout: TrackingLayoutDocument): Json {
  return {
    schema_version: TRACKING_LAYOUT_CONTRACT,
    layout_id: layout.layout_id,
    name: layout.name,
    kind: layout.kind,
    available_to: layout.available_to,
    shared_user_id: layout.shared_user_id,
    revision: layout.revision,
    top: { ...layout.top, columns: layout.top.columns.map(columnDraft), bars: [...layout.top.bars] },
    bottom: {
      ...layout.bottom,
      columns: layout.bottom.columns.map(columnDraft),
      bars: [...layout.bottom.bars],
    },
    visibility_expand: layout.visibility_expand,
    group_sort: { ...layout.group_sort },
    timescale: { ...layout.timescale },
    filter: { combinator: layout.filter.combinator, rows: [...layout.filter.rows] },
    notes: layout.notes,
  };
}

/**
 * The window's own column list, re-ordered for a pane: the register stores the list it is
 * given and only checks its shape, so the order the user sees is the order saved.
 */
export function reorderColumns(columns: readonly LayoutColumn[], from: number, to: number): LayoutColumn[] {
  const next = [...columns];
  if (from < 0 || from >= next.length) return next;
  const [moved] = next.splice(from, 1);
  const target = Math.max(0, Math.min(next.length, to));
  next.splice(target, 0, moved);
  return next.map((column, index) => ({ ...column, order: index }));
}

// ---------------------------------------------------------------- calls

export function trackingLayoutsPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/tracking-layouts`;
  return tail ? `${base}/${tail.replace(/^\//, "")}` : base;
}

function fail<T>(code: string): ApiResult<T> {
  return { ok: false, error: { code, retryable: false, message_key: `error.${code}`, available_actions: [] } };
}

function through<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
  code: string,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>(code) : { ok: true, data: parsed };
}

export async function loadTrackingLayoutCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<TrackingLayoutCatalogue>> {
  return through(
    await transport.get<unknown>(`${trackingLayoutsPath(context)}/catalogue`, context),
    parseCatalogue,
    "INVALID_TRACKING_LAYOUT_CATALOGUE",
  );
}

export async function listTrackingLayouts(
  transport: ApiTransport,
  context: ProjectContext,
  options: { limit?: number; kind?: string | null } = {},
): Promise<ApiResult<TrackingLayoutList>> {
  const limit = Math.max(
    1,
    Math.min(options.limit ?? TRACKING_LAYOUT_LIST_LIMIT_DEFAULT, TRACKING_LAYOUT_LIST_LIMIT_MAX),
  );
  const params = [`limit=${limit}`];
  if (options.kind) params.push(`kind=${encodeURIComponent(options.kind)}`);
  return through(
    await transport.get<unknown>(`${trackingLayoutsPath(context)}?${params.join("&")}`, context),
    parseLayoutList,
    "INVALID_TRACKING_LAYOUT_LIST",
  );
}

export async function openTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  layoutId: string,
): Promise<ApiResult<TrackingLayoutWrite>> {
  return through(
    await transport.get<unknown>(`${trackingLayoutsPath(context)}/${encodeURIComponent(layoutId)}`, context),
    parseLayoutWrite,
    "INVALID_TRACKING_LAYOUT_DOCUMENT",
  );
}

export async function saveTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  body: Json,
  idempotencyKey?: string,
): Promise<ApiResult<TrackingLayoutWrite>> {
  return through(
    await transport.post<Json, unknown>(trackingLayoutsPath(context), body, context, idempotencyKey),
    parseLayoutWrite,
    "INVALID_TRACKING_LAYOUT_WRITE",
  );
}

export async function updateTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  layout: TrackingLayoutDocument,
): Promise<ApiResult<TrackingLayoutWrite>> {
  if (transport.put === undefined) return fail("TRACKING_LAYOUT_PUT_UNAVAILABLE");
  return through(
    await transport.put<Json, unknown>(
      `${trackingLayoutsPath(context)}/${encodeURIComponent(layout.layout_id)}`,
      documentBody(layout),
      context,
    ),
    parseLayoutWrite,
    "INVALID_TRACKING_LAYOUT_WRITE",
  );
}

export async function copyTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  layoutId: string,
  body: { name: string; available_to: string; shared_user_id?: string | null },
): Promise<ApiResult<TrackingLayoutWrite>> {
  return through(
    await transport.post<typeof body, unknown>(
      `${trackingLayoutsPath(context)}/${encodeURIComponent(layoutId)}/copy`,
      body,
      context,
    ),
    parseLayoutWrite,
    "INVALID_TRACKING_LAYOUT_WRITE",
  );
}

/**
 * `POST …/share` changes only the availability, and the route requires the revision the
 * window was looking at (`_revision_field` → `TRACKING_LAYOUT_REVISION_REQUIRED`), so the
 * number is part of the body rather than optional: sharing blind would race a concurrent save.
 */
export async function shareTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  layoutId: string,
  body: { available_to: string; shared_user_id?: string | null; revision: number },
): Promise<ApiResult<TrackingLayoutWrite>> {
  return through(
    await transport.post<typeof body, unknown>(
      `${trackingLayoutsPath(context)}/${encodeURIComponent(layoutId)}/share`,
      body,
      context,
    ),
    parseLayoutWrite,
    "INVALID_TRACKING_LAYOUT_WRITE",
  );
}

export async function deleteTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  layoutId: string,
  revision: number,
): Promise<ApiResult<TrackingLayoutDeleted>> {
  if (transport.delete === undefined) return fail("TRACKING_LAYOUT_DELETE_UNAVAILABLE");
  return through(
    await transport.delete<{ revision: number }, unknown>(
      `${trackingLayoutsPath(context)}/${encodeURIComponent(layoutId)}`,
      { revision },
      context,
    ),
    parseDeletedLayout,
    "INVALID_TRACKING_LAYOUT_DELETE",
  );
}

export async function exportTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  layoutId: string,
): Promise<ApiResult<TrackingExchangeDocument>> {
  return through(
    await transport.get<unknown>(
      `${trackingLayoutsPath(context)}/${encodeURIComponent(layoutId)}/export`,
      context,
    ),
    parseExchangeDocument,
    "INVALID_TRACKING_LAYOUT_EXPORT",
  );
}

export async function importTrackingLayout(
  transport: ApiTransport,
  context: ProjectContext,
  document: unknown,
): Promise<ApiResult<TrackingLayoutWrite>> {
  return through(
    await transport.post<unknown, unknown>(
      `${trackingLayoutsPath(context)}/import`,
      document,
      context,
    ),
    parseLayoutWrite,
    "INVALID_TRACKING_LAYOUT_IMPORT",
  );
}

export async function loadTrackingLayoutRevisions(
  transport: ApiTransport,
  context: ProjectContext,
  layoutId: string,
): Promise<ApiResult<TrackingLayoutRevisions>> {
  return through(
    await transport.get<unknown>(
      `${trackingLayoutsPath(context)}/${encodeURIComponent(layoutId)}/revisions`,
      context,
    ),
    parseLayoutRevisions,
    "INVALID_TRACKING_LAYOUT_REVISIONS",
  );
}
