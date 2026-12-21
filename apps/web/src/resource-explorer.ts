/**
 * TRK-003 — the Resource Explorer window of the Tracking Bottom Layout.
 *
 * Help G57535-02 Ch. 8 places this pane in the left half of the Tracking Bottom
 * Layout "when a Resource Analysis layout is open" (printed p. 12 of 31) and says
 * the user can "arrange the resource information in this window according to
 * resource or role and … filter, group and sort resources, and specify which column
 * data you want to display" (printed p. 13 of 31). The pane is a reader only: it
 * sends GET requests against `/api/projects/{id}/tracking/resource-explorer` and
 * every number it shows came from that projection, which in turn reads the stored
 * resource master, assignments, assignment periods and role dictionary.
 *
 * The option lists below are the Help's own, so a missing option is visible as a
 * missing option: Select View ▸ By Resource / By Role (printed p. 13), Filter By ▸
 * All Active Resources, All Resources, Current Project's Resources, Customize for
 * resources and All Roles, Current Project's Roles, Customize for roles (printed
 * p. 17), and Group and Sort By ▸ Default (level), List, Primary Role, Customize
 * (printed p. 16).
 */

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { industrySayArgs } from "./workspace-terminology.js";

export const RESOURCE_EXPLORER_API_VERSION = "resource-explorer.v1";

export const EXPLORER_VIEWS = ["resource", "role"] as const;
export type ExplorerView = (typeof EXPLORER_VIEWS)[number];

export const RESOURCE_FILTERS = ["all", "all_active", "current_project", "customize"] as const;
export const ROLE_FILTERS = ["all", "current_project", "customize"] as const;
export type ExplorerFilter = (typeof RESOURCE_FILTERS)[number];

export const EXPLORER_GROUPS = ["level", "list", "primary_role", "customize"] as const;
export type ExplorerGroup = (typeof EXPLORER_GROUPS)[number];

export const EXPLORER_SCALES = ["day", "week", "month"] as const;
export type ExplorerScale = (typeof EXPLORER_SCALES)[number];

export const EXPLORER_DIRECTIONS = ["asc", "desc"] as const;
export type ExplorerDirection = (typeof EXPLORER_DIRECTIONS)[number];

export const RESOURCE_GROUP_FIELDS = [
  "resource_type",
  "primary_role",
  "unit_of_measure",
  "is_active",
  "parent_resource_id",
] as const;
export const ROLE_GROUP_FIELDS = ["parent_role_id", "name"] as const;

export const RESOURCE_SORTS = [
  "resource_id",
  "name",
  "resource_type",
  "primary_role",
  "assignment_count",
  "activity_count",
  "planned_units",
  "actual_units",
  "remaining_units",
  "planned_cost",
  "actual_cost",
  "remaining_cost",
  "level",
] as const;
export const ROLE_SORTS = [
  "role_id",
  "name",
  "resource_count",
  "assignment_count",
  "activity_count",
  "planned_units",
  "actual_units",
  "remaining_units",
  "planned_cost",
  "actual_cost",
  "remaining_cost",
] as const;

export const FILTER_FIELDS = [
  "resource_id",
  "name",
  "resource_type",
  "primary_role",
  "unit_of_measure",
  "is_active",
  "parent_resource_id",
  "role_id",
  "parent_role_id",
] as const;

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

const UNARY_OPERATORS = new Set(["is empty", "is not empty"]);

/** Columns the pane can tick on without a second round-trip (printed p. 13). */
export const DEFAULT_VISIBLE_COLUMNS: Record<ExplorerView, string[]> = {
  resource: [
    "resource_id",
    "name",
    "resource_type",
    "primary_role",
    "assignment_count",
    "planned_units",
    "actual_units",
    "remaining_units",
  ],
  role: [
    "role_id",
    "name",
    "resource_count",
    "assignment_count",
    "planned_units",
    "actual_units",
    "remaining_units",
  ],
};

export type ExplorerFilterRow = { field: string; is: string; value: string | null };

export type ExplorerQuery = {
  view: ExplorerView;
  filter: string;
  group: ExplorerGroup;
  groupField: string | null;
  sort: string | null;
  direction: ExplorerDirection;
  scale: ExplorerScale;
  combinator: "all" | "any";
  filterRows: ExplorerFilterRow[];
  selected: string[];
};

export const DEFAULT_EXPLORER_QUERY: ExplorerQuery = {
  view: "resource",
  filter: "current_project",
  group: "level",
  groupField: null,
  sort: null,
  direction: "asc",
  scale: "week",
  combinator: "all",
  filterRows: [],
  selected: [],
};

export type ExplorerScope = {
  tenantId: string;
  projectId: string;
  projectRevision: number;
};

export type ExplorerPeriod = { bucket: string; units: string; cost: string };

export type ExplorerValue = string | number | boolean | null;

export type ExplorerElement = {
  key: string;
  kind: ExplorerView;
  groupKey: string | null;
  groupLabel: string | null;
  treeLevel: number | null;
  detached: boolean;
  values: Record<string, ExplorerValue>;
  resourceIds: string[];
  periods: ExplorerPeriod[];
};

export type ExplorerGroupRow = {
  key: string;
  label: string;
  elementKeys: string[];
  elementCount: number;
  values: Record<string, ExplorerValue>;
  periods: ExplorerPeriod[];
};

export type ExplorerColumn = { field: string; numeric: boolean };

export type ExplorerWarning = { code: string; count: number | null; ids: string[] };

export type ExplorerRead = {
  contractVersion: typeof RESOURCE_EXPLORER_API_VERSION;
  scope: ExplorerScope;
  basis: Record<string, string>;
  divergence: Array<{ code: string; detail: string }>;
  security: { mode: string; reason: string; unrestricted: boolean; visibleCount: number | null } | null;
  columns: ExplorerColumn[];
  elements: ExplorerElement[];
  groups: ExplorerGroupRow[];
  totals: Record<string, ExplorerValue>;
  selection: {
    requested: string[];
    resolved: string[];
    unknown: string[];
    superseded: string[];
    resourceIds: string[];
    periodBasis: string;
    totals: Record<string, ExplorerValue>;
    periods: ExplorerPeriod[];
  };
  warnings: ExplorerWarning[];
};

const INVALID = "INVALID_EXPLORER_RESPONSE";

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

export function escapeExplorerHtml(value: string): string {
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

function fail(code: string): never {
  throw new Error(code);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
  };
}

function requiredText(value: unknown, code: string): string {
  if (typeof value !== "string" || !value.trim()) fail(code);
  return value;
}

function optionalText(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") fail(code);
  return value === "" ? null : value;
}

function requiredInteger(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) fail(code);
  return value;
}

function optionalInteger(value: unknown, code: string): number | null {
  if (value === null || value === undefined) return null;
  return requiredInteger(value, code);
}

function stringList(value: unknown, code: string): string[] {
  if (value === null || value === undefined) return [];
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== "string")) fail(code);
  return [...(value as string[])];
}

/** Scalar fields only: the pane renders these into the ticked columns. */
function scalarValues(record: Record<string, unknown>): Record<string, ExplorerValue> {
  const values: Record<string, ExplorerValue> = {};
  for (const [key, raw] of Object.entries(record)) {
    if (typeof raw === "string" || typeof raw === "number" || typeof raw === "boolean") {
      values[key] = raw;
    } else if (raw === null) {
      values[key] = null;
    }
  }
  return values;
}

function decimalText(value: unknown, code: string): string {
  if (typeof value !== "string" || !/^-?\d+(\.\d+)?$/.test(value)) fail(code);
  return value;
}

function parsePeriods(value: unknown): ExplorerPeriod[] {
  if (!Array.isArray(value)) fail(INVALID);
  return value.map((entry) => {
    if (!isRecord(entry)) fail(INVALID);
    const bucket = requiredText(entry.bucket, INVALID);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(bucket)) fail(INVALID);
    return { bucket, units: decimalText(entry.units, INVALID), cost: decimalText(entry.cost, INVALID) };
  });
}

function parseScope(value: unknown): ExplorerScope {
  if (!isRecord(value)) fail(INVALID);
  return {
    tenantId: requiredText(value.tenant_id, INVALID),
    projectId: requiredText(value.project_id, INVALID),
    projectRevision: requiredInteger(value.project_revision, INVALID),
  };
}

function parseTotals(value: unknown): Record<string, ExplorerValue> {
  if (!isRecord(value)) fail(INVALID);
  const totals: Record<string, ExplorerValue> = {};
  for (const [key, raw] of Object.entries(value)) {
    if (key === "periods") continue;
    if (typeof raw === "string" || typeof raw === "number" || typeof raw === "boolean" || raw === null) {
      totals[key] = raw;
    }
  }
  return totals;
}

function parseElement(value: unknown): ExplorerElement {
  if (!isRecord(value)) fail(INVALID);
  const key = requiredText(value.key, INVALID);
  const kind = value.kind;
  if (kind !== "resource" && kind !== "role") fail(INVALID);
  if (!key.startsWith(`${kind}:`)) fail(INVALID);
  const groupKey = optionalText(value.group_key, INVALID);
  const resourceIds = stringList(value.resource_ids, INVALID);
  const resourceId = optionalText(value.resource_id, INVALID);
  if (kind === "resource" && resourceId === null) fail(INVALID);
  if (kind === "resource" && !resourceIds.length && resourceId) resourceIds.push(resourceId);
  const treeLevel = value.tree_level;
  if (treeLevel !== null && treeLevel !== undefined && typeof treeLevel !== "number") fail(INVALID);
  return {
    key,
    kind,
    groupKey,
    groupLabel: optionalText(value.group_label, INVALID),
    treeLevel: typeof treeLevel === "number" ? treeLevel : null,
    detached: value.detached === true,
    values: scalarValues(value),
    resourceIds: [...new Set(resourceIds)].sort(),
    periods: parsePeriods(value.periods),
  };
}

function parseGroupRow(value: unknown): ExplorerGroupRow {
  if (!isRecord(value)) fail(INVALID);
  const elementKeys = stringList(value.element_keys, INVALID);
  const elementCount = requiredInteger(value.element_count, INVALID);
  if (elementKeys.length !== elementCount) fail(INVALID);
  return {
    key: requiredText(value.key, INVALID),
    label: requiredText(value.label, INVALID),
    elementKeys,
    elementCount,
    values: parseTotals(value),
    periods: parsePeriods(value.periods),
  };
}

function parseWarnings(value: unknown): ExplorerWarning[] {
  if (value === null || value === undefined) return [];
  if (!Array.isArray(value)) fail(INVALID);
  return value.map((entry) => {
    if (!isRecord(entry)) fail(INVALID);
    return {
      code: requiredText(entry.code, INVALID),
      count: optionalInteger(entry.count, INVALID),
      ids: stringList(entry.resource_ids, INVALID),
    };
  });
}

function parseSelection(value: unknown): ExplorerRead["selection"] {
  if (!isRecord(value)) fail(INVALID);
  const requested = stringList(value.requested, INVALID);
  const resolved = stringList(value.resolved, INVALID);
  const unknown = stringList(value.unknown, INVALID);
  const superseded = stringList(value.superseded, INVALID);
  // Every answer must be about a key the pane actually asked for, otherwise the
  // selection strip would describe a click that never happened.
  for (const key of [...resolved, ...unknown, ...superseded]) {
    if (!requested.includes(key)) fail(INVALID);
  }
  if (resolved.some((key) => unknown.includes(key))) fail(INVALID);
  const totals = parseTotals(value.totals);
  if (!isRecord(value.totals)) fail(INVALID);
  return {
    requested,
    resolved,
    unknown,
    superseded,
    resourceIds: stringList(value.resource_ids, INVALID),
    periodBasis: requiredText(value.period_basis, INVALID),
    totals,
    periods: parsePeriods(value.totals.periods),
  };
}

export function parseExplorerRead(value: unknown): ExplorerRead {
  if (!isRecord(value)) fail(INVALID);
  if (value.contract_version !== RESOURCE_EXPLORER_API_VERSION) fail(INVALID);
  if (!Array.isArray(value.columns)) fail(INVALID);
  const columns: ExplorerColumn[] = value.columns.map((entry) => {
    if (!isRecord(entry) || typeof entry.numeric !== "boolean") fail(INVALID);
    return { field: requiredText(entry.field, INVALID), numeric: entry.numeric };
  });
  if (new Set(columns.map((column) => column.field)).size !== columns.length) fail(INVALID);
  if (!isRecord(value.basis)) fail(INVALID);
  const basis: Record<string, string> = {};
  for (const [key, raw] of Object.entries(value.basis)) {
    if (typeof raw !== "string") fail(INVALID);
    basis[key] = raw;
  }
  if (!Array.isArray(value.elements) || !Array.isArray(value.groups)) fail(INVALID);
  const elements = value.elements.map(parseElement);
  const keys = elements.map((element) => element.key);
  if (new Set(keys).size !== keys.length) fail(INVALID);
  const groups = value.groups.map(parseGroupRow);
  const groupKeys = groups.map((group) => group.key);
  if (new Set(groupKeys).size !== groupKeys.length) fail(INVALID);
  const members: Record<string, ExplorerElement[]> = {};
  for (const element of elements) {
    if (element.groupKey === null) continue;
    if (!groupKeys.includes(element.groupKey)) fail(INVALID);
    (members[element.groupKey] ??= []).push(element);
  }
  for (const group of groups) {
    const listed = members[group.key] ?? [];
    if (listed.length !== group.elementCount) fail(INVALID);
    if (new Set(group.elementKeys).size !== group.elementKeys.length) fail(INVALID);
    for (const key of group.elementKeys) {
      if (!keys.includes(key)) fail(INVALID);
      const owner = elements.find((element) => element.key === key)?.groupKey;
      if (owner !== group.key) fail(INVALID);
    }
    // A header row that does not equal the sum of its own members would be the
    // exact defect the Help's Tip warns about, so the client refuses it.
    const summed = listed.reduce((total, element) => total + Number(element.values.assignment_count ?? 0), 0);
    if (summed !== Number(group.values.assignment_count ?? 0)) fail(INVALID);
  }
  if (groups.length && elements.some((element) => element.groupKey === null)) fail(INVALID);
  const totals = parseTotals(value.totals);
  const summedElements = elements.reduce((total, element) => total + Number(element.values.assignment_count ?? 0), 0);
  if (summedElements !== Number(totals.assignment_count ?? 0)) fail(INVALID);
  if (!Array.isArray(value.divergence)) fail(INVALID);
  const divergence = value.divergence.map((entry) => {
    if (!isRecord(entry)) fail(INVALID);
    return { code: requiredText(entry.code, INVALID), detail: requiredText(entry.detail, INVALID) };
  });
  let security: ExplorerRead["security"] = null;
  if (value.security !== null && value.security !== undefined) {
    if (!isRecord(value.security)) fail(INVALID);
    security = {
      mode: requiredText(value.security.mode, INVALID),
      reason: requiredText(value.security.reason, INVALID),
      unrestricted: value.security.unrestricted === true,
      visibleCount: optionalInteger(value.security.visible_count, INVALID),
    };
  }
  return {
    contractVersion: RESOURCE_EXPLORER_API_VERSION,
    scope: parseScope(value.scope),
    basis,
    divergence,
    security,
    columns,
    elements,
    groups,
    totals,
    selection: parseSelection(value.selection),
    warnings: parseWarnings(value.warnings),
  };
}

export function explorerFiltersFor(view: ExplorerView): readonly string[] {
  return view === "role" ? ROLE_FILTERS : RESOURCE_FILTERS;
}

export function explorerSortsFor(view: ExplorerView): readonly string[] {
  return view === "role" ? ROLE_SORTS : RESOURCE_SORTS;
}

export function explorerGroupFieldsFor(view: ExplorerView): readonly string[] {
  return view === "role" ? ROLE_GROUP_FIELDS : RESOURCE_GROUP_FIELDS;
}

export function explorerFilterFieldsFor(view: ExplorerView): string[] {
  return view === "role"
    ? ["role_id", "name", "parent_role_id"]
    : ["resource_id", "name", "resource_type", "primary_role", "unit_of_measure", "is_active", "parent_resource_id"];
}

/** The query the projection documents, with the pane's defaults left implicit. */
export function explorerPath(context: ProjectContext, query: ExplorerQuery): string {
  const params = new URLSearchParams();
  params.set("view", query.view);
  params.set("filter", query.filter);
  params.set("group", query.group);
  if (query.group === "customize" && query.groupField) params.set("group_field", query.groupField);
  if (query.sort) params.set("sort", query.sort);
  if (query.direction !== "asc") params.set("direction", query.direction);
  if (query.scale !== "week") params.set("scale", query.scale);
  if (query.filterRows.length) {
    params.set("filter_combinator", query.combinator);
    params.set(
      "filter_rows",
      JSON.stringify(
        query.filterRows.map((row) => ({
          field: row.field,
          is: row.is,
          // "is empty"/"is not empty" take no value; the projection refuses a
          // blank one as RESOURCE_EXPLORER_FILTER_VALUE_FORBIDDEN.
          value: UNARY_OPERATORS.has(row.is) ? null : row.value,
        })),
      ),
    );
  }
  if (query.selected.length) params.set("selected", query.selected.join(","));
  return `/api/projects/${encodeURIComponent(context.project_id)}/tracking/resource-explorer?${params.toString()}`;
}

export async function loadResourceExplorer(
  transport: ApiTransport,
  context: ProjectContext,
  query: ExplorerQuery,
): Promise<ApiResult<ExplorerRead>> {
  const result = await transport.get<unknown>(explorerPath(context, query), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseExplorerRead(result.data) };
  } catch {
    return localError(INVALID);
  }
}

// --- labels ------------------------------------------------------------------

const VIEW_LABELS: Record<ExplorerView, [string, string]> = {
  resource: ["By Resource", "بر پایه منبع"],
  role: ["By Role", "بر پایه نقش"],
};

const FILTER_LABELS: Record<string, [string, string]> = {
  all: ["All Resources", "همه منابع"],
  all_active: ["All Active Resources", "همه منابع فعال"],
  current_project: ["Current Project's Resources", "منابع پروژه جاری"],
  customize: ["Customize", "سفارشی"],
};

const ROLE_FILTER_LABELS: Record<string, [string, string]> = {
  all: ["All Roles", "همه نقش‌ها"],
  current_project: ["Current Project's Roles", "نقش‌های پروژه جاری"],
  customize: ["Customize", "سفارشی"],
};

const GROUP_LABELS: Record<ExplorerGroup, [string, string]> = {
  level: ["Default (level)", "پیش‌فرض (سطح)"],
  list: ["List", "فهرست"],
  primary_role: ["Primary Role", "نقش اصلی"],
  customize: ["Customize", "سفارشی"],
};

const FIELD_LABELS: Record<string, [string, string]> = {
  resource_id: ["Resource ID", "شناسه منبع"],
  role_id: ["Role ID", "شناسه نقش"],
  name: ["Name", "نام"],
  resource_type: ["Resource Type", "نوع منبع"],
  primary_role: ["Primary Role", "نقش اصلی"],
  unit_of_measure: ["Unit", "واحد"],
  is_active: ["Active", "فعال"],
  parent_resource_id: ["Parent Resource", "منبع والد"],
  parent_role_id: ["Parent Role", "نقش والد"],
  assignment_count: ["Assignments", "تخصیص‌ها"],
  activity_count: ["Activities", "فعالیت‌ها"],
  resource_count: ["Resources", "منابع"],
  level: ["Level", "سطح"],
  planned_units: ["Planned Units", "واحد برنامه‌ای"],
  actual_units: ["Actual Units", "واحد واقعی"],
  remaining_units: ["Remaining Units", "واحد باقی‌مانده"],
  planned_cost: ["Planned Cost", "هزینه برنامه‌ای"],
  actual_cost: ["Actual Cost", "هزینه واقعی"],
  remaining_cost: ["Remaining Cost", "هزینه باقی‌مانده"],
  currency: ["Currency", "ارز"],
  in_master: ["In dictionary", "در فرهنگ"],
  in_dictionary: ["In dictionary", "در فرهنگ"],
  synthetic: ["Derived", "مشتق"],
};

export function explorerFieldLabel(field: string, locale: string): string {
  const pair = FIELD_LABELS[field];
  if (!pair) return field.replaceAll("_", " ");
  // A field name the printed table never spells is returned untouched; one it does spell
  // - planned_units reads "Planned Units" on p. 9 - follows the stored industry.
  return text(locale, ...industrySayArgs(pair[0], pair[1]));
}

export function explorerFilterLabel(view: ExplorerView, filter: string, locale: string): string {
  const table = view === "role" ? ROLE_FILTER_LABELS : FILTER_LABELS;
  const pair = table[filter];
  return pair ? text(locale, pair[0], pair[1]) : filter;
}

export function explorerGroupLabel(group: ExplorerGroup, locale: string): string {
  const pair = GROUP_LABELS[group];
  return text(locale, pair[0], pair[1]);
}

function warningLabel(code: string, locale: string): string {
  const table: Record<string, [string, string]> = {
    RESOURCE_EXPLORER_MASTER_UNAVAILABLE: [
      "The resource dictionary is not configured for this deployment, so rows come from assignments alone.",
      "فرهنگ منابع برای این استقرار پیکربندی نشده؛ سطرهای زیر فقط از تخصیص‌ها آمده‌اند.",
    ],
    RESOURCE_EXPLORER_ASSIGNMENT_SOURCE_UNAVAILABLE: [
      "No assignment store is configured, so every resource reads zero.",
      "انبار تخصیص پیکربندی نشده است؛ بنابراین هر منبع صفر خوانده می‌شود.",
    ],
    RESOURCE_EXPLORER_ROLE_DICTIONARY_UNAVAILABLE: [
      "The role dictionary is unavailable, so no resource has a primary role.",
      "فرهنگ نقش در دسترس نیست؛ هیچ منبعی نقش اصلی ندارد.",
    ],
    RESOURCE_EXPLORER_ROLE_MASTER_UNAVAILABLE: [
      "The role dictionary is not configured for this deployment.",
      "فرهنگ نقش برای این استقرار پیکربندی نشده است.",
    ],
    RESOURCE_EXPLORER_PERIOD_SOURCE_UNAVAILABLE: [
      "Time-phased assignment periods are not stored, so no buckets are drawn.",
      "مقادیر زمان‌بندی‌شده تخصیص ذخیره نشده؛ بازه‌ای ترسیم نمی‌شود.",
    ],
    RESOURCE_EXPLORER_ASSIGNMENT_WITHOUT_ROLE: [
      "Some assignments store no role, so they are grouped under an Unassigned row.",
      "برخی تخصیص‌ها نقش ندارند؛ زیر سطر «بدون نقش» گروه‌بندی شده‌اند.",
    ],
    RESOURCE_EXPLORER_FILTER_ROWS_EMPTY: [
      "Customize was chosen with no condition, so nothing is filtered out.",
      "سفارشی بدون هیچ شرط انتخاب شده؛ بنابراین چیزی فیلتر نمی‌شود.",
    ],
    RESOURCE_EXPLORER_SECURITY_CARVEOUT: [
      "Resource security is set, but this project's assignment rows stay readable.",
      "امنیت منبع فعال است، اما سطرهای تخصیص این پروژه خواندنی می‌مانند.",
    ],
  };
  const pair = table[code];
  return pair ? text(locale, pair[0], pair[1]) : code;
}

/**
 * A divergence entry's own text is the server's sentence, written once for the contract. The pane is
 * bilingual, so a known code is translated here exactly as a warning code is; an unrecognised code keeps
 * the server detail rather than being reduced to its identifier.
 */
function divergenceLabel(entry: { code: string; detail: string }, locale: string): string {
  const table: Record<string, [string, string]> = {
    ENTERPRISE_FILTER_SCOPE_PROJECT: [
      entry.detail,
      "گزینه‌های All Resources، All Active Resources و All Roles فرهنگ‌های همین پروژه را می‌خوانند؛ محصول مرجع کل سازمان را می‌خواند و منابع پروژهٔ جاری را در همهٔ پروژه‌های انتخاب‌شده جمع می‌کند.",
    ],
  };
  const pair = table[entry.code];
  return pair ? text(locale, pair[0], pair[1]) : entry.detail;
}

function valueText(value: ExplorerValue, locale: string): string {
  if (value === null || value === "") return "—";
  if (typeof value === "boolean") return value ? text(locale, "Yes", "بله") : text(locale, "No", "خیر");
  return String(value);
}

// --- rendering ---------------------------------------------------------------

export type ExplorerPaneInput = {
  locale: string;
  query: ExplorerQuery;
  status: "loading" | "loaded" | "error";
  errorCode: string | null;
  read: ExplorerRead | null;
  visibleColumns: string[];
  filterEditorOpen: boolean;
  columnPickerOpen: boolean;
};

function optionsHtml(values: readonly string[], selected: string, labelFor: (value: string) => string): string {
  return values
    .map(
      (value) =>
        `<option value="${escapeExplorerHtml(value)}" ${value === selected ? "selected" : ""}>${escapeExplorerHtml(labelFor(value))}</option>`,
    )
    .join("");
}

function renderControls(input: ExplorerPaneInput): string {
  const { locale, query } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const filters = explorerFiltersFor(query.view);
  const sorts = explorerSortsFor(query.view);
  const groupFields = explorerGroupFieldsFor(query.view);
  // The By Role view is already keyed by role, so the resource-only "Primary Role"
  // grouping is not offered there; the projection refuses it as
  // RESOURCE_EXPLORER_GROUP_NOT_SUPPORTED.
  const groupOptions =
    query.view === "role" ? EXPLORER_GROUPS.filter((group) => group !== "primary_role") : EXPLORER_GROUPS;
  const selectedSort = query.sort ?? (query.view === "role" ? "role_id" : "resource_id");
  const viewButtons = EXPLORER_VIEWS.map(
    (view) =>
      `<button type="button" data-explorer-view="${view}" aria-pressed="${view === query.view}" class="${view === query.view ? "is-selected" : ""}">${escapeExplorerHtml(text(locale, VIEW_LABELS[view][0], VIEW_LABELS[view][1]))}</button>`,
  ).join("");
  const groupFieldSelect =
    query.group === "customize"
      ? `<label>${escapeExplorerHtml(say("Group by", "گروه‌بندی بر"))}<select name="explorer-group-field">${optionsHtml(groupFields, query.groupField ?? groupFields[0], (field) => explorerFieldLabel(field, locale))}</select></label>`
      : "";
  const filterEditorButton = filters.includes("customize")
    ? `<button type="button" data-explorer-action="filter-rows" aria-expanded="${input.filterEditorOpen}" class="${input.filterEditorOpen ? "is-open" : ""}">${escapeExplorerHtml(say("Conditions", "شروط"))}${query.filterRows.length ? ` (${query.filterRows.length})` : ""}</button>`
    : "";
  return `<div class="cp-explorer-bar"><span class="cp-explorer-bar-title">${escapeExplorerHtml(say("Display Options", "گزینه‌های نمایش"))}</span><div class="cp-explorer-control" role="group" aria-label="${escapeExplorerHtml(say("Select View", "انتخاب نمای"))}"><span>${escapeExplorerHtml(say("Select View", "انتخاب نما"))}</span>${viewButtons}</div><label>${escapeExplorerHtml(say("Filter By", "پالایش بر"))}<select name="explorer-filter">${optionsHtml(filters, query.filter, (value) => explorerFilterLabel(query.view, value, locale))}</select></label>${filterEditorButton}<label>${escapeExplorerHtml(say("Group and Sort By", "گروه و ترتیب"))}<select name="explorer-group">${groupOptions.map((group) => `<option value="${group}" ${group === query.group ? "selected" : ""}>${escapeExplorerHtml(explorerGroupLabel(group, locale))}</option>`).join("")}</select></label>${groupFieldSelect}<label>${escapeExplorerHtml(say("Sort", "ترتیب"))}<select name="explorer-sort">${optionsHtml(sorts, selectedSort, (field) => explorerFieldLabel(field, locale))}</select></label><label>${escapeExplorerHtml(say("Direction", "جهت"))}<select name="explorer-direction">${optionsHtml(EXPLORER_DIRECTIONS, query.direction, (value) => value)}</select></label><button type="button" data-explorer-action="columns" aria-expanded="${input.columnPickerOpen}" class="${input.columnPickerOpen ? "is-open" : ""}">${escapeExplorerHtml(say("Columns", "ستون‌ها"))}</button><button type="button" data-explorer-action="refresh" ${input.status === "loading" ? "disabled" : ""}>${escapeExplorerHtml(say("Refresh", "به‌روزرسانی"))}</button></div>`;
}

function renderFilterEditor(input: ExplorerPaneInput): string {
  if (!input.filterEditorOpen) return "";
  const { locale, query } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const fields = explorerFilterFieldsFor(query.view);
  const rows = query.filterRows.length
    ? query.filterRows
    : [{ field: fields[0], is: "is", value: "" }];
  const body = rows
    .map(
      (row, index) =>
        `<div class="cp-explorer-row" data-explorer-filter-row="${index}"><select name="explorer-filter-field-${index}">${optionsHtml(fields, row.field, (field) => explorerFieldLabel(field, locale))}</select><select name="explorer-filter-op-${index}">${optionsHtml(FILTER_OPERATORS, row.is, (op) => op)}</select><input name="explorer-filter-value-${index}" type="text" value="${escapeExplorerHtml(row.value ?? "")}" ${UNARY_OPERATORS.has(row.is) ? "disabled" : ""} aria-label="${escapeExplorerHtml(say("Value", "مقدار"))}"/><button type="button" data-explorer-action="remove-filter-row" data-explorer-row-index="${index}" aria-label="${escapeExplorerHtml(say("Remove condition", "حذف شرط"))}">×</button></div>`,
    )
    .join("");
  // The browser witness found this: the combinator's <select> was left unclosed, so the parser put the
  // "Add condition" button and the whole condition row inside it. The row's markup existed in the string
  // (data-explorer-filter-row counted 1) while no select named explorer-filter-field-N was ever reachable,
  // so Customize could not be filled in from the page at all. The label closes with the select it labels,
  // and the two buttons become siblings, so clicking one cannot activate the combinator instead.
  return `<div class="cp-explorer-filter" data-explorer-filter-editor><div class="cp-explorer-filter-head"><label>${escapeExplorerHtml(say("Match", "برازش"))}<select name="explorer-combinator">${optionsHtml(["all", "any"], query.combinator, (value) => (value === "all" ? say("all conditions", "همه شروط") : say("any condition", "هر شرط")))}</select></label><button type="button" data-explorer-action="add-filter-row">${escapeExplorerHtml(say("Add condition", "افزودن شرط"))}</button><button type="button" data-explorer-action="apply-filter">${escapeExplorerHtml(say("Apply", "اعمال"))}</button></div>${body}</div>`;
}

function renderColumnPicker(input: ExplorerPaneInput): string {
  if (!input.columnPickerOpen || !input.read) return "";
  const { locale, read, visibleColumns } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const boxes = read.columns
    .map(
      (column) =>
        `<label class="cp-explorer-column"><input type="checkbox" name="explorer-column" value="${escapeExplorerHtml(column.field)}" ${visibleColumns.includes(column.field) ? "checked" : ""}/>${escapeExplorerHtml(explorerFieldLabel(column.field, locale))}</label>`,
    )
    .join("");
  return `<div class="cp-explorer-columns" data-explorer-columns><strong>${escapeExplorerHtml(say("Column data to display", "داده ستون‌های نمایش"))}</strong><div class="cp-explorer-column-list">${boxes}</div><p>${escapeExplorerHtml(say("The list follows the projection's column set for this view.", "فهرست از ستون‌های همان نما برای این تصویر داده می‌آید."))}</p></div>`;
}

function renderTable(input: ExplorerPaneInput): string {
  const read = input.read;
  if (!read) return "";
  const { locale, query } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const columns = read.columns.filter((column) => input.visibleColumns.includes(column.field));
  const head = columns
    .map((column) => `<th scope="col">${escapeExplorerHtml(explorerFieldLabel(column.field, locale))}</th>`)
    .join("");
  const rowHtml = (
    key: string,
    kind: "element" | "group",
    values: Record<string, ExplorerValue>,
    depth: number,
    selected: boolean,
    label: string,
    extra: string,
  ): string => {
    const cells = columns
      .map((column, index) => {
        const value = valueText(values[column.field] ?? null, locale);
        const first =
          index === 0
            ? `<td class="cp-explorer-name" style="--cp-explorer-depth:${depth}"><span>${escapeExplorerHtml(label || value)}</span>${extra}</td>`
            : `<td>${value}</td>`;
        return first;
      })
      .join("");
    return `<tr data-explorer-${kind}="${escapeExplorerHtml(key)}" aria-selected="${selected}" class="${selected ? "is-selected" : ""}" tabindex="0">${cells}</tr>`;
  };
  const selectedKeys = new Set(query.selected);
  const labelFor = (values: Record<string, ExplorerValue>, key: string): string =>
    typeof values.name === "string" && values.name ? values.name : key.split(":").slice(1).join(":");
  const body = read.groups.length
    ? read.groups
        .map((group) => {
          const header = rowHtml(
            group.key,
            "group",
            { ...group.values, name: group.label },
            0,
            selectedKeys.has(group.key),
            group.label,
            `<span class="cp-explorer-count">${group.elementCount}</span>`,
          );
          const children = group.elementKeys
            .map((elementKey) => {
              const element = read.elements.find((entry) => entry.key === elementKey);
              if (!element) return "";
              return rowHtml(
                element.key,
                "element",
                element.values,
                1,
                selectedKeys.has(element.key),
                labelFor(element.values, element.key),
                element.detached ? `<span class="cp-explorer-detached" title="${escapeExplorerHtml(say("Parent row is filtered out", "سطر والد پالایش شده است"))}">↳</span>` : "",
              );
            })
            .join("");
          return `${header}${children}`;
        })
        .join("")
    : read.elements
        .map((element) =>
          rowHtml(
            element.key,
            "element",
            element.values,
            element.treeLevel ?? 0,
            selectedKeys.has(element.key),
            labelFor(element.values, element.key),
            element.detached ? `<span class="cp-explorer-detached" title="${escapeExplorerHtml(say("Parent row is filtered out", "سطر والد پالایش شده است"))}">↳</span>` : "",
          ),
        )
        .join("");
  const totalsRow = `<tr data-explorer-totals><th scope="row">${escapeExplorerHtml(say("Total", "جمع"))}</th>${columns
    .slice(1)
    .map((column) => `<td>${valueText(read.totals[column.field] ?? null, locale)}</td>`)
    .join("")}</tr>`;
  if (!read.elements.length) {
    return `<div class="cp-explorer-empty" data-explorer-empty>${escapeExplorerHtml(say("No resource matches this filter.", "هیچ منبعی با این پالایش مطابقت ندارد."))}</div>`;
  }
  return `<div class="cp-table-scroll cp-explorer-scroll"><table class="cp-register-table cp-explorer-table" data-explorer-table><caption>${escapeExplorerHtml(say("Resource Explorer", "کاوشگر منبع"))}</caption><thead><tr>${head}</tr></thead><tbody>${body}${totalsRow}</tbody></table></div>`;
}

function renderSelection(input: ExplorerPaneInput): string {
  const read = input.read;
  if (!read) return "";
  const { locale } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const selection = read.selection;
  if (!selection.resolved.length) {
    return `<p class="cp-explorer-hint" data-explorer-selection>${escapeExplorerHtml(say("Click a row to drive the current layout with that element's data.", "برای هدایت چیدمان جاری با داده یک عنصر، روی سطر آن کلیک کنید."))}</p>`;
  }
  const totals = selection.totals;
  const chips = [
    ["planned_units", say(...industrySayArgs("Planned Units", "واحد برنامه‌ای"))],
    ["actual_units", say("Actual Units", "واحد واقعی")],
    ["remaining_units", say("Remaining Units", "واحد باقی‌مانده")],
    ["assignment_count", say("Assignments", "تخصیص‌ها")],
  ]
    .filter(([field]) => totals[field] !== undefined)
    .map(
      ([field, label]) =>
        `<span class="cp-explorer-chip"><em>${escapeExplorerHtml(label)}</em><strong>${valueText(totals[field] ?? null, locale)}</strong></span>`,
    )
    .join("");
  const buckets = selection.periods.length
    ? `<ol class="cp-explorer-periods">${selection.periods
        .map(
          (period) =>
            `<li data-explorer-period="${escapeExplorerHtml(period.bucket)}"><span>${escapeExplorerHtml(period.bucket)}</span><strong>${escapeExplorerHtml(period.units)}</strong><em>${escapeExplorerHtml(period.cost)}</em></li>`,
        )
        .join("")}</ol>`
    : "";
  const notes = [
    selection.unknown.length
      ? `<span data-explorer-unknown>${escapeExplorerHtml(say("Not in this filter:", "در این پالایش نیست:"))} ${escapeExplorerHtml(selection.unknown.join(", "))}</span>`
      : "",
    selection.superseded.length
      ? `<span data-explorer-superseded>${escapeExplorerHtml(say("Counted inside the selected group:", "شمارش‌شده در گروه انتخاب‌شده:"))} ${escapeExplorerHtml(selection.superseded.join(", "))}</span>`
      : "",
  ].join("");
  return `<div class="cp-explorer-selection" data-explorer-selection>${chips}${notes}<button type="button" data-explorer-action="clear-selection">${escapeExplorerHtml(say("Clear selection", "پاک کردن انتخاب"))}</button>${buckets}</div>`;
}

function renderStatus(input: ExplorerPaneInput): string {
  const { locale, status, errorCode, read } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  if (status === "loading") {
    return `<div class="cp-explorer-empty" role="status" data-explorer-loading>${escapeExplorerHtml(say("Reading resource and role facts…", "در حال خواندن واقعیت‌های منبع و نقش…"))}</div>`;
  }
  if (status === "error") {
    return `<div class="cp-explorer-empty" role="alert" data-explorer-error="${escapeExplorerHtml(errorCode ?? "unknown")}">${escapeExplorerHtml(explorerErrorText(errorCode ?? "unknown", locale))}</div>`;
  }
  if (!read) return "";
  const parts: string[] = [];
  if (read.basis.periods === "unavailable") {
    parts.push(say("Time-phased columns stay empty because no assignment periods are stored.", "ستون‌های زمان‌بندی‌شده خالی می‌مانند چون دوره‌ای ذخیره نشده است."));
  }
  if (read.security && !read.security.unrestricted) {
    parts.push(
      say(
        `Resource security limits this view (${read.security.reason}).`,
        `امنیت منبع این نما را محدود می‌کند (${read.security.reason}).`,
      ),
    );
  }
  for (const entry of read.divergence) {
    parts.push(divergenceLabel(entry, locale));
  }
  const warnings = read.warnings.length
    ? `<ul class="cp-explorer-warnings" data-explorer-warnings>${read.warnings
        .map(
          (warning) =>
            `<li data-explorer-warning="${escapeExplorerHtml(warning.code)}">${escapeExplorerHtml(warningLabel(warning.code, locale))}${warning.count === null ? "" : ` · ${warning.count}`}${warning.ids.length ? ` · ${escapeExplorerHtml(warning.ids.join(", "))}` : ""}</li>`,
        )
        .join("")}</ul>`
    : "";
  return `${parts.length ? `<p class="cp-explorer-hint" data-explorer-basis>${escapeExplorerHtml(parts.join(" "))}</p>` : ""}${warnings}`;
}

export function explorerErrorText(code: string, locale: string): string {
  const table: Record<string, [string, string]> = {
    RESOURCE_EXPLORER_SCALE: ["The selected time scale is not one the projection supports.", "مقیاس زمان انتخاب‌شده در تصویر داده پشتیبانی نمی‌شود."],
    RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE: ["This grouping does not apply to the selected view.", "این گروه‌بندی برای نمای انتخاب‌شده معنا ندارد."],
    RESOURCE_EXPLORER_FILTER_FIELD_UNAVAILABLE: ["The condition names a field the projection cannot supply.", "شرط فیلدی را نام می‌برد که تصویر داده نمی‌دهد."],
    RESOURCE_EXPLORER_FILTER_VALUE_REQUIRED: ["The condition needs a value.", "شرط به یک مقدار نیاز دارد."],
    INVALID_EXPLORER_RESPONSE: ["The explorer response did not match its contract, so nothing was shown.", "پاسخ کاوشگر با قراردادش هم‌خوان نبود؛ چیزی نمایش داده نشد."],
    RESOURCE_EXPLORER_READ_NOT_AUTHORIZED: ["This account may not read the project's tracking data.", "این حساب اجازه خواندن داده رهگیری پروژه را ندارد."],
    PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED: ["This project is not open to this account.", "این پروژه برای این حساب باز نیست."],
  };
  const pair = table[code];
  return pair ? text(locale, pair[0], pair[1]) : code;
}

/** The whole left pane, as one HTML string the tracking page owns. */
export function renderExplorerPane(input: ExplorerPaneInput): string {
  const { locale, status, read } = input;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  // The read's honesty block - divergence, security limit, missing period source, warnings - belongs to
  // the loaded view as much as to the error one, because those notices qualify the rows the operator is
  // looking at. While the loaded branch skipped renderStatus entirely, the pane showed rows while hiding
  // the route's own ENTERPRISE_FILTER_SCOPE_PROJECT statement (resource_explorer.py:1175-1182 attaches it
  // to every read). With a landed read renderStatus returns nothing but that block, so the loading and
  // error branches below are unchanged.
  const body =
    status === "loaded" && read
      ? `${renderStatus(input)}${renderTable(input)}${renderSelection(input)}`
      : renderStatus(input);
  const identity = read
    ? `${read.elements.length} ${say("rows", "سطر")}`
    : "";
  return `<section class="cp-explorer-pane" data-explorer-pane data-explorer-status="${status}" aria-label="${escapeExplorerHtml(say("Resource Explorer", "کاوشگر منبع"))}">${renderControls(input)}${renderFilterEditor(input)}${renderColumnPicker(input)}<div class="cp-explorer-body" data-explorer-body>${body}</div><footer class="cp-explorer-foot"><span data-explorer-count>${escapeExplorerHtml(identity)}</span>${status === "loaded" ? `<span data-explorer-basis-scope>${escapeExplorerHtml(read?.basis.scope ?? "")}</span>` : ""}</footer></section>`;
}

export function defaultVisibleColumns(view: ExplorerView): string[] {
  return [...DEFAULT_VISIBLE_COLUMNS[view]];
}
