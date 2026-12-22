/**
 * The Tracking Layouts register window, driven against the shapes
 * `construction_pm/tracking_layout.py` and `tracking_layout_api.py` actually serve.
 *
 * The fixtures are not invented. `catalogue` is the `catalogue()` response (kinds with their
 * `KIND_TOP_PANE` and the three bottom panes each kind may show); `storedLayout` is a
 * `TrackingLayout.as_document()` with a full pane set; `entryRow` is `as_entry()`. The
 * vocabulary the tests assert against is imported from `tracking-layout-api.ts`, which mirrors
 * the model's tuples, so a drift on either side fails here rather than in the deployment.
 *
 * What these tests hold the window to:
 *   - it reads only the two routes the register serves for a list (`/catalogue` and `GET` with
 *     `limit`/`kind`; there is no search parameter), and filters the name itself;
 *   - every write body stays inside `_DOCUMENT_KEYS`, the strict allow-list that keeps a layout
 *     presentation-only, and the create body omits the identity the register assigns;
 *   - the client-side validation refuses exactly what `TrackingLayout.validate()` refuses, and
 *     refuses it *before* the request, so the code the operator sees names the field;
 *   - `/share` carries the revision the route requires, `/copy` carries the new name, and
 *     `DELETE` carries `revision` in its body (`TRACKING_LAYOUT_REVISION_REQUIRED` otherwise);
 *   - a read-only account is not offered a write control, and the revisions tab says there is
 *     no restore verb instead of inventing one.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { ApiTransport, ProjectContext } from "./client.js";
import {
  TRACKING_LAYOUT_AVAILABILITY,
  TRACKING_LAYOUT_KINDS,
  availableLayoutFields,
  bottomPanesForKind,
  clampLayoutLimit,
  copyTrackingLayout,
  draftCreateBody,
  draftFromDocument,
  draftUpdateBody,
  draftUpdateDocument,
  filterLayoutEntries,
  filterValueFrom,
  focusSelectorOf,
  isGlobalLayout,
  layoutCombinatorLabel,
  layoutExchangeFileName,
  layoutKindLabel,
  layoutProblemText,
  moveFilterRow,
  movePaneColumn,
  mountWorkspaceTrackingLayoutsDialog,
  mountWorkspaceTrackingLayoutsPage,
  newBar,
  newColumn,
  newFilterRow,
  newLayoutDraft,
  operatorTakesNoValue,
  operatorTakesValueList,
  parseLayoutExchangeText,
  requestTrackingLayoutReveal,
  saveAsBody,
  shareBody,
  sharedUserFor,
  splitFilterValue,
  takeTrackingLayoutReveal,
  topPaneForKind,
  trackingLayoutsPath,
  validateLayoutDraft,
} from "./workspace-tracking-layouts.js";
import type { TrackingLayoutProblem } from "./workspace-tracking-layouts.js";
import { TRACKING_LAYOUT_CONTRACT, TRACKING_LAYOUT_EXCHANGE_FORMAT } from "./tracking-layout-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "prj-01", revision: 7 };
const BASE = "/api/projects/prj-01/p6/tracking-layouts";
const LAYOUT_ID = "tl-64dc2e0ee6af23bf";

const catalogue = {
  contract_version: TRACKING_LAYOUT_CONTRACT,
  kind: "tracking_layout_catalogue",
  kinds: [
    { kind: "project-table", top_pane: "table", bottom_panes: ["profile", "spreadsheet", "hidden"] },
    { kind: "project-bar-chart", top_pane: "bar-chart", bottom_panes: ["profile", "spreadsheet", "hidden"] },
    { kind: "project-gantt-profile", top_pane: "gantt", bottom_panes: ["profile", "spreadsheet", "hidden"] },
    { kind: "resource-analysis", top_pane: "gantt", bottom_panes: ["profile", "spreadsheet", "hidden"] },
  ],
  availability: [...TRACKING_LAYOUT_AVAILABILITY],
};

const entryRow = {
  layout_id: LAYOUT_ID,
  name: "Earned value over time",
  kind: "project-gantt-profile",
  available_to: "all-users",
  revision: 4,
  owner: "hasan",
  created_by: "hasan",
};

const otherRow = {
  layout_id: "tl-00000000000000aa",
  name: "Resource forecast",
  kind: "resource-analysis",
  available_to: "current-user",
  revision: 0,
  owner: "mahsa",
  created_by: "mahsa",
};

function column(fieldId: string, order: number, patch: Record<string, unknown> = {}) {
  return {
    field_id: fieldId,
    visible: true,
    order,
    label: null,
    width: 14,
    alignment: "start",
    pinned: false,
    frozen: false,
    ...patch,
  };
}

const storedLayout = {
  schema_version: TRACKING_LAYOUT_CONTRACT,
  layout_id: LAYOUT_ID,
  name: entryRow.name,
  kind: entryRow.kind,
  available_to: entryRow.available_to,
  shared_user_id: null,
  revision: entryRow.revision,
  top: {
    pane: "gantt",
    visible: true,
    show_left_columns: true,
    columns: [column("activity_id", 0), column("name", 1, { alignment: "start", width: 40, frozen: true })],
    bars: [
      { bar_id: "target", name: "Target", timescale: "target", filter_id: null, visible: true },
      { bar_id: "actual", name: "Actual", timescale: "actual", filter_id: null, visible: true },
    ],
    timescale_fields: ["start", "finish"],
    profile: null,
  },
  bottom: {
    pane: "profile",
    visible: true,
    show_left_columns: false,
    columns: [],
    bars: [],
    timescale_fields: [],
    profile: {
      basis: "cost",
      actuals: "actual-to-date",
      resource_classes: ["labor", "nonlabor"],
      series: [
        { source: "baseline", depiction: "cumulative", visible: true, color: "#3f7fbf" },
        { source: "actual", depiction: "cumulative", visible: true, color: null },
      ],
      earned_value_cumulative: true,
      histogram: "stacked",
    },
  },
  visibility_expand: "all",
  group_sort: { standard: "eps-wbs", sort: "start", direction: "asc" },
  timescale: { major: "month", minor: "week", date_format: "yyyy-MM-dd" },
  filter: {
    combinator: "any",
    rows: [
      { field: "status", is: "is one of", value: "Not Started, In Progress" },
      { field: "total_float", is: "is less than", value: "0" },
    ],
  },
  notes: "Ch.8 sample: earned value profile",
};

const writeBody = (layout: unknown) => ({
  contract_version: TRACKING_LAYOUT_CONTRACT,
  kind: "tracking_layout_document",
  layout,
  visibility: { can_view: true, can_edit: true, can_delete: true },
});

const revisionsBody = {
  contract_version: TRACKING_LAYOUT_CONTRACT,
  kind: "tracking_layout_revisions",
  layout_id: LAYOUT_ID,
  revisions: [
    { ...storedLayout, revision: 4 },
    { ...storedLayout, revision: 3, name: `${storedLayout.name} (rev 3)` },
  ],
};

const exchangeBody = {
  format: TRACKING_LAYOUT_EXCHANGE_FORMAT,
  name: entryRow.name,
  layout: storedLayout,
};

type Handlers = Record<string, (call: Call) => HandlerResult>;
type Call = { path: string; body: unknown };
type HandlerResult = { ok: true; data: unknown } | { ok: false; error: { code: string; retryable?: boolean; message_key?: string; available_actions?: string[] } };

/** `workspace-global-changes.test.ts`'s stub transport: match on `METHOD path`, record the call. */
function server(handlers: Handlers) {
  const calls: Array<{ method: string; path: string; body: unknown }> = [];
  const answer = (method: string, path: string, body: unknown): HandlerResult => {
    const call: Call = { path, body };
    calls.push({ method, path, body });
    const exact = handlers[`${method} ${path}`];
    if (exact) return exact(call);
    const prefix = Object.keys(handlers).find(
      (key) => key.startsWith(`${method} `) && path.startsWith(key.slice(method.length + 1)),
    );
    if (prefix) return handlers[prefix]!(call);
    return { ok: false, error: { code: `UNSCRIPTED_${method}` } };
  };
  const send =
    (method: string) =>
    async (path: string, body?: unknown): Promise<unknown> => {
      const result = answer(method, path, body);
      return result.ok
        ? { ok: true, data: result.data }
        : { ok: false, error: { code: result.error.code, retryable: false, message_key: "", available_actions: [] } };
    };
  return {
    calls,
    transport: {
      get: send("GET"),
      post: send("POST"),
      put: send("PUT"),
      delete: send("DELETE"),
    } as unknown as ApiTransport,
  };
}

function defaultServer(extra: Handlers = {}) {
  return server({
    [`GET ${BASE}/catalogue`]: () => ({ ok: true, data: catalogue }),
    [`GET ${BASE}?limit=100`]: () => ({
      ok: true,
      data: { contract_version: TRACKING_LAYOUT_CONTRACT, kind: "tracking_layout_list", layouts: [entryRow, otherRow] },
    }),
    [`GET ${BASE}/${LAYOUT_ID}`]: () => ({ ok: true, data: writeBody(storedLayout) }),
    [`PUT ${BASE}/${LAYOUT_ID}`]: () => ({
      ok: true,
      data: writeBody({ ...storedLayout, revision: storedLayout.revision + 1 }),
    }),
    [`POST ${BASE}/${LAYOUT_ID}/copy`]: (call) => ({
      ok: true,
      data: writeBody({ ...storedLayout, ...asRecord(call.body), layout_id: "tl-copy", revision: 0 }),
    }),
    [`POST ${BASE}/${LAYOUT_ID}/share`]: (call) => ({
      ok: true,
      data: writeBody({ ...storedLayout, ...asRecord(call.body), revision: storedLayout.revision + 1 }),
    }),
    [`DELETE ${BASE}/${LAYOUT_ID}`]: () => ({
      ok: true,
      data: { contract_version: TRACKING_LAYOUT_CONTRACT, kind: "tracking_layout_deleted", layout_id: LAYOUT_ID },
    }),
    [`GET ${BASE}/${LAYOUT_ID}/export`]: () => ({ ok: true, data: exchangeBody }),
    [`GET ${BASE}/${LAYOUT_ID}/revisions`]: () => ({ ok: true, data: revisionsBody }),
    [`POST ${BASE}/import`]: () => ({ ok: true, data: writeBody({ ...storedLayout, layout_id: "tl-import", revision: 0 }) }),
    [`POST ${BASE}`]: (call) => ({
      ok: true,
      data: writeBody({ ...(call.body as object), layout_id: "tl-new", revision: 0, ...({ name: (call.body as { name: string }).name }) }),
    }),
    ...extra,
  });
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

/** Same guard for the arrays inside a body, so a shape assertion reads the list rather than `unknown`. */
function asList(value: unknown): Array<Record<string, unknown>> {
  return Array.isArray(value) ? value.map(asRecord) : [];
}

/** The dataset keys this window reads, so `closest()` resolves the way the DOM would. */
const DATASET_KEYS = [
  "trklTab", "trklAction", "trklLayoutId", "trklRevision", "trklName", "trklPane", "trklIndex",
  "trklCell", "trklColumn", "trklBar", "trklFilter", "trklSeries", "trklProfileClass", "trklImport",
];

function attributeOf(key: string): string {
  return `data-${key.replace(/([A-Z])/g, "-$1").toLowerCase()}`;
}

function selectorHits(selector: string, dataset: Record<string, string>): boolean {
  for (const key of DATASET_KEYS) {
    const value = dataset[key];
    if (value === undefined) continue;
    const attribute = attributeOf(key);
    if (selector === `[${attribute}]` || selector === `[${attribute}='${value}']`) return true;
  }
  return false;
}

function mountHost(): {
  host: HTMLElement;
  click: (dataset: Record<string, string>, extra?: Record<string, unknown>) => void;
  change: (dataset: Record<string, string>, value: string, extra?: Record<string, unknown>) => void;
  input: (dataset: Record<string, string>, value: string, extra?: Record<string, unknown>) => void;
  html: () => string;
} {
  // A list, not a map: the DOM runs every listener for a type, and keeping only the last one would
  // hide a second registration instead of showing the double edit it causes.
  const listeners = new Map<string, Array<(event: Event) => void>>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) =>
      listeners.set(type, [...(listeners.get(type) ?? []), listener]),
    dispatchEvent: () => true,
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
    appendChild: () => undefined,
  };
  const fire = (type: string, dataset: Record<string, string>, extra: Record<string, unknown> = {}): void => {
    const self: Record<string, unknown> = {
      dataset,
      value: "",
      checked: false,
      files: [],
      ...extra,
      closest: (selector: string) => (selectorHits(selector, dataset) ? self : null),
      matches: (selector: string) => selectorHits(selector, dataset),
    };
    for (const listener of listeners.get(type) ?? []) listener({ type, target: self } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (dataset, extra) => fire("click", dataset, extra),
    change: (dataset, value, extra) => fire("change", dataset, { ...extra, value }),
    input: (dataset, value, extra) => fire("input", dataset, { ...extra, value }),
    html: () => host.innerHTML,
  };
}

const settle = async (): Promise<void> => {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
};

async function open(
  options: {
    canRecord?: boolean;
    extra?: Handlers;
    fields?: boolean;
    currentUserId?: string;
    users?: readonly unknown[];
  } = {},
) {
  const stub = defaultServer(options.extra);
  const { host, click, change, input, html } = mountHost();
  mountWorkspaceTrackingLayoutsPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canRecord: options.canRecord ?? true,
    fields: options.fields === false ? [] : FIELDS,
    ...(options.currentUserId ? { currentUserId: options.currentUserId } : {}),
    ...(options.users ? { users: async () => options.users as never } : {}),
  });
  await settle();
  return { host, stub, click, change, input, html };
}

/** A miniature `p6-field-registry.v1`: the columns and filterable fields the table can render. */
const FIELDS = [
  { field_id: "activity_id", subject_area: "Activity", p6_field: "activity_id", display_name: "Activity ID", data_type: "s", writable: true, computed: false, disposition: "core", filterable: true, allowed_values: null },
  { field_id: "name", subject_area: "Activity", p6_field: "name", display_name: "Activity Name", data_type: "s", writable: true, computed: false, disposition: "core", filterable: true, allowed_values: null },
  { field_id: "status", subject_area: "Activity", p6_field: "status", display_name: "Status", data_type: "s", writable: false, computed: true, disposition: "core", filterable: true, allowed_values: ["Not Started", "In Progress", "Completed"] },
  { field_id: "total_float", subject_area: "Time", p6_field: "total_float", display_name: "Total Float", data_type: "i", writable: false, computed: true, disposition: "core", filterable: true, allowed_values: null },
  { field_id: "baseline_cost", subject_area: "Cost", p6_field: "baseline_cost", display_name: "Baseline Cost", data_type: "c", writable: false, computed: true, disposition: "core", filterable: false, allowed_values: null },
] as never;

const writtenDocument = (draft: unknown) => draft as Record<string, unknown>;

test("the window reads only the register's two list routes, with the clamped limit", async () => {
  const { stub, html } = await open();
  const paths = stub.calls.map((call) => `${call.method} ${call.path}`);
  assert.deepEqual(paths, [`GET ${BASE}/catalogue`, `GET ${BASE}?limit=100`]);
  assert.match(html(), /Earned value over time/);
  assert.match(html(), /Resource forecast/);
  // p.1 tip: the marker column separates a global layout from a user's own.
  assert.match(html(), /data-trkl-layout="tl-64dc2e0ee6af23bf"><td title="[^"]*">◈<\/td>/);
  assert.match(html(), /data-trkl-layout="tl-00000000000000aa"><td title="[^"]*">◇<\/td>/);
});

test("a refused read is shown as the register's code, with a retry that re-reads", async () => {
  const { stub, click, html } = await open({
    extra: {
      [`GET ${BASE}?limit=100`]: () => ({ ok: false, error: { code: "SESSION_REQUIRED" } }),
    },
  });
  assert.match(html(), /could not be read/);
  assert.match(html(), /SESSION_REQUIRED/);
  click({ trklAction: "reload" });
  await settle();
  assert.ok(stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}?limit=100`));
});

test("the name filter is the window's own; the route only takes kind and limit", async () => {
  const { input, html } = await open();
  input({ trklCell: "query" }, "forecast");
  assert.match(html(), /Resource forecast/);
  assert.doesNotMatch(html(), /Earned value over time/);
});

test("clampLayoutLimit matches the route's own clamp", () => {
  assert.equal(clampLayoutLimit(0), 1);
  assert.equal(clampLayoutLimit(-25), 1);
  assert.equal(clampLayoutLimit("99999"), 500);
  assert.equal(clampLayoutLimit("abc"), 100);
  assert.equal(clampLayoutLimit(250.7), 250);
});

test("filterLayoutEntries is case-insensitive over name and owner", () => {
  const rows = [entryRow, otherRow] as never;
  assert.deepEqual(filterLayoutEntries(rows, { kind: "", query: "MAHSA" }).map((row) => row.layout_id), [otherRow.layout_id]);
  assert.deepEqual(filterLayoutEntries(rows, { kind: "", query: "" }).length, 2);
  assert.deepEqual(filterLayoutEntries(rows, { kind: "resource-analysis", query: "" }).map((row) => row.layout_id), [otherRow.layout_id]);
  assert.equal(isGlobalLayout(entryRow), true);
  assert.equal(isGlobalLayout(otherRow), false);
});

test("the catalogue decides the bottom panes, and the kind decides the top pane", () => {
  for (const kind of TRACKING_LAYOUT_KINDS) {
    assert.equal(topPaneForKind(kind, catalogue as never), { "project-table": "table", "project-bar-chart": "bar-chart", "project-gantt-profile": "gantt", "resource-analysis": "gantt" }[kind]);
    assert.deepEqual([...bottomPanesForKind(kind, catalogue as never)], ["profile", "spreadsheet", "hidden"]);
  }
  // Without a catalogue the model's mapping still decides (the audit's `KIND_TOP_PANE`).
  assert.equal(topPaneForKind("project-bar-chart", null), "bar-chart");
  assert.deepEqual([...bottomPanesForKind("project-table", null)], ["hidden"]);
});

test("a new draft is the register's own default document, with no identity of its own", () => {
  for (const kind of TRACKING_LAYOUT_KINDS) {
    const draft = newLayoutDraft(kind as never, "Sample");
    assert.equal(draft.layout_id, "");
    assert.equal(draft.top.pane, topPaneForKind(kind, catalogue as never));
    assert.deepEqual(validateLayoutDraft(draft), []);
    const body = draftCreateBody(draft);
    assert.ok(!("layout_id" in body), "a create body must not claim an id");
    assert.ok(!("revision" in body), "a create body must not claim a revision");
    // Everything else in the document is there, and nothing outside `_DOCUMENT_KEYS` is.
    assert.deepEqual(
      Object.keys(body).sort(),
      DOCUMENT_KEYS.filter((key) => key !== "layout_id" && key !== "revision").sort(),
    );
    assert.deepEqual(draft.top.columns, [], "a new layout starts with the register's empty pane");
    assert.deepEqual(validateLayoutDraft(draftFromDocument(storedLayout as never)), []);
  }
});

/** `_DOCUMENT_KEYS`, the strict allow-list `layout_from_payload` enforces. */
const DOCUMENT_KEYS = [
  "schema_version", "layout_id", "name", "kind", "available_to", "shared_user_id", "revision",
  "top", "bottom", "visibility_expand", "group_sort", "timescale", "filter", "notes",
];

test("the update body is the stored document plus the edits, and nothing outside the allow-list", () => {
  const draft = draftFromDocument(storedLayout as never);
  const body = draftUpdateBody(draft);
  assert.equal(body.layout_id, LAYOUT_ID);
  // The `PUT` names the revision it is creating, not the one the window opened (see below).
  assert.equal(body.revision, 5);
  assert.deepEqual(Object.keys(body).sort(), [...DOCUMENT_KEYS].sort());
  // The pane keys are the model's too: nothing here can smuggle a project value.
  for (const pane of [asRecord(body.top), asRecord(body.bottom)]) {
    assert.deepEqual(Object.keys(pane).sort(), ["bars", "columns", "pane", "profile", "show_left_columns", "timescale_fields", "visible"]);
  }
  const topColumns = asList(asRecord(body.top).columns);
  assert.equal(topColumns.length, 2, "the stored top pane's columns survive the update body");
  assert.deepEqual(Object.keys(topColumns[0]).sort(), [
    "alignment", "field_id", "frozen", "label", "order", "pinned", "visible", "width",
  ]);
});

test("the `PUT` names the revision it is creating, the way the register's save() reads it", () => {
  /**
   * `TrackingLayoutSqliteStore.save` treats the submitted revision as the head it is writing
   * (`layout.revision != head_revision + 1` -> `TRACKING_LAYOUT_REVISION_CONFLICT`), and
   * tests/test_tracking_layout_store.py::test_a_real_change_lands_on_the_next_revision_and_keeps_the_old_body
   * and the HTTP cycle test's "Save the next revision" step both send head + 1. A client that sent
   * the revision it opened would have every Save refused, which is what the preview browser run
   * caught (`Layout saved as revision` never appeared, and the notice carried the conflict code).
   */
  const draft = draftFromDocument(storedLayout as never);
  assert.equal(draft.revision, 4, "the fixture is a layout opened at revision 4");
  assert.equal(draftUpdateDocument(draft).revision, 5, "the update document is the next revision");
  assert.equal(draftUpdateBody(draft).revision, 5, "the update body is the next revision");
  // The draft itself is untouched: the window keeps showing the revision it read until the
  // response arrives, so a refused write cannot silently advance the client's idea of the head.
  assert.equal(draft.revision, 4, "building a body must not move the draft");
  const again = draftUpdateDocument(draftFromDocument({ ...storedLayout, revision: 5 } as never));
  assert.equal(again.revision, 6, "a second save over the new head names the next revision");
});

test("validateLayoutDraft refuses exactly what TrackingLayout.validate refuses", () => {
  const base = draftFromDocument(storedLayout as never);
  assert.deepEqual(validateLayoutDraft(base), []);

  const codes = (problems: TrackingLayoutProblem[]): string[] => problems.map((problem) => problem.code);

  assert.deepEqual(codes(validateLayoutDraft({ ...base, name: "  " })), ["TRACKING_LAYOUT_NAME"]);
  assert.deepEqual(codes(validateLayoutDraft({ ...base, name: " padded " })), ["TRACKING_LAYOUT_NAME"]);
  assert.deepEqual(codes(validateLayoutDraft({ ...base, name: "x".repeat(81) })), ["TRACKING_LAYOUT_NAME"]);
  assert.deepEqual(codes(validateLayoutDraft({ ...base, available_to: "another-user", shared_user_id: null })), [
    "TRACKING_LAYOUT_SHARED_USER_REQUIRED",
  ]);
  assert.ok(codes(validateLayoutDraft({ ...base, top: { ...base.top, pane: "table" } })).includes("TRACKING_LAYOUT_KIND_PANE_MISMATCH"));
  const duplicated = { ...base, top: { ...base.top, columns: [column("activity_id", 0), column("activity_id", 1) as never] } };
  assert.ok(codes(validateLayoutDraft(duplicated)).includes("TRACKING_LAYOUT_COLUMN_DUPLICATE"));
  const skipped = { ...base, top: { ...base.top, columns: [column("activity_id", 0), column("name", 5) as never] } };
  assert.ok(codes(validateLayoutDraft(skipped)).includes("TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED"));
  const negative = { ...base, top: { ...base.top, columns: [column("activity_id", 0, { width: -1 }) as never] } };
  assert.ok(codes(validateLayoutDraft(negative)).includes("TRACKING_LAYOUT_COLUMN_PRESENTATION"));
  const blankField = { ...base, top: { ...base.top, columns: [column("  ", 0) as never] } };
  assert.ok(codes(validateLayoutDraft(blankField)).includes("TRACKING_LAYOUT_COLUMN_FIELD"));
  // p.4: the unary comparisons take no value, the rest require one.
  assert.equal(operatorTakesNoValue("is empty"), true);
  const valueless = { ...base, filter: { ...base.filter, rows: [{ field: "status", is: "is", value: null }] } };
  assert.deepEqual(codes(validateLayoutDraft(valueless as never)), ["TRACKING_LAYOUT_FILTER_VALUE_REQUIRED"]);
  const unaryWithValue = { ...base, filter: { ...base.filter, rows: [{ field: "status", is: "is empty", value: "x" }] } };
  assert.deepEqual(codes(validateLayoutDraft(unaryWithValue as never)), ["TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN"]);
  const manyRows = { ...base, filter: { ...base.filter, rows: Array.from({ length: 41 }, () => ({ field: "status", is: "is", value: "In Progress" })) } };
  assert.ok(codes(validateLayoutDraft(manyRows as never)).includes("TRACKING_LAYOUT_FILTER_ROWS_LIMIT"));
  assert.deepEqual(codes(validateLayoutDraft({ ...base, group_sort: { ...base.group_sort, standard: "wbs-code" } })), ["TRACKING_LAYOUT_GROUP_STANDARD"]);
  assert.deepEqual(codes(validateLayoutDraft({ ...base, timescale: { ...base.timescale, major: "hour" } })), ["TRACKING_LAYOUT_TIMESCALE_INCREMENT"]);
  assert.deepEqual(codes(validateLayoutDraft({ ...base, timescale: { ...base.timescale, date_format: "yyyy" } })), ["TRACKING_LAYOUT_DATE_FORMAT"]);
  assert.deepEqual(codes(validateLayoutDraft({ ...base, bottom: { ...base.bottom, bars: [newBar("  ", 0)] } })), ["TRACKING_LAYOUT_BAR_NAME"]);
});

test("the refusal names the control the operator can find", () => {
  const text = layoutProblemText({ field: "filter.rows.2.value", code: "TRACKING_LAYOUT_FILTER_VALUE_REQUIRED" }, "en");
  assert.match(text, /Filter/);
  assert.match(text, /Value/);
  assert.match(text, /row 3/);
  assert.match(layoutProblemText({ field: "name", code: "TRACKING_LAYOUT_NAME" }, "en"), /Name: /);
  // An unmapped code still says which field and which code, rather than rendering nothing.
  assert.match(layoutProblemText({ field: "notes", code: "SOMETHING_NEW" }, "en"), /Notes: SOMETHING_NEW/);
  assert.match(layoutCombinatorLabel("any", "fa"), /هریک/);
  assert.match(layoutKindLabel("resource-analysis", "fa"), /تحلیل منابع/);
});

test("column and filter re-ordering keep the document's invariants", () => {
  const pane = draftFromDocument(storedLayout as never).top;
  const moved = movePaneColumn(pane, 0, 1);
  assert.deepEqual(moved.columns.map((item) => item.field_id), ["name", "activity_id"]);
  assert.deepEqual(moved.columns.map((item) => item.order), [0, 1]);
  assert.deepEqual(movePaneColumn(pane, 0, -1).columns.map((item) => item.field_id), ["activity_id", "name"]);
  assert.deepEqual(availableLayoutFields(FIELDS as never, pane).map((field) => field.field_id), [
    "status",
    "total_float",
    "baseline_cost",
  ]);
  assert.deepEqual(newColumn("status", "Status", 2).order, 2);
  assert.deepEqual(newFilterRow(), { field: "", is: "is", value: null });
  assert.equal(newBar("  My Bar  ", 3).bar_id, "my-bar");

  const filter = draftFromDocument(storedLayout as never).filter;
  assert.deepEqual(moveFilterRow(filter, 0, 1).rows.map((row) => row.field), ["total_float", "status"]);
  assert.deepEqual(moveFilterRow(filter, 1, 1).rows.map((row) => row.field), ["status", "total_float"]);
  assert.deepEqual(moveFilterRow(filter, 9, -1).rows.length, 2);
});

test("the register keeps one owner per event type, and every edit is absolute", () => {
  // A second `change` listener would double-apply every edit, and the page's own test host runs
  // one handler per type, so a duplicate is invisible until it reaches a browser.
  const source = readFileSync(new URL("./workspace-tracking-layouts.ts", import.meta.url), "utf8");
  const mounted = source.slice(source.indexOf("export function mountWorkspaceTrackingLayoutsPage"));
  const types = [...mounted.matchAll(/host\.addEventListener\("(\w+)"/g)].map((match) => match[1]);
  assert.deepEqual(
    types.filter((type, index) => types.indexOf(type) !== index),
    [],
    `one listener per event type: ${types.join(", ")}`,
  );
  assert.deepEqual(types.slice().sort(), ["change", "click", "input", "keydown"]);
  // The same click arrives as `input` and then `change`, so a toggle would undo itself; the window
  // writes the element's own state instead.
  assert.doesNotMatch(mounted, /(visible|show_left_columns|earned_value_cumulative):\s*!/);
  // The `PUT` must go out with the bumped document, not the draft as read: the pure helpers above
  // prove the rule, and this proves the write path uses it instead of spreading the draft.
  assert.match(
    source,
    /updateTrackingLayout\(transport, context, draftUpdateDocument\(draft\)\)/,
    "Save must send the next revision through draftUpdateDocument",
  );
});

test("a re-render names the control the operator was using, and its row", () => {
  // The window rebuilds its markup on every edit, so the caret survives only if the control can be
  // found again from what the render wrote out.
  assert.equal(focusSelectorOf({ trklCell: "new-name" }, undefined), '[data-trkl-cell="new-name"]');
  assert.equal(
    focusSelectorOf({ trklFilter: "value" }, "2"),
    '[data-trkl-index="2"] [data-trkl-filter="value"]',
  );
  assert.equal(
    focusSelectorOf({ trklProfileClass: "labor" }, undefined),
    '[data-trkl-profile-class="labor"]',
  );
  assert.equal(focusSelectorOf({ trklAction: "save" }, undefined), null, "a button is not a caret");
  assert.equal(focusSelectorOf({}, undefined), null);
});

test("the value list follows the comparison, and one select reads back as the stored string", () => {
  assert.equal(operatorTakesValueList("is one of"), true);
  assert.equal(operatorTakesValueList("is greater than"), false);
  assert.deepEqual(splitFilterValue("Not Started, In Progress"), ["Not Started", "In Progress"]);
  assert.deepEqual(splitFilterValue(null), []);
  assert.deepEqual(splitFilterValue(" , "), []);
  // The register stores `LayoutFilterRow.value` as one string, so a multiple selection joins back.
  const multi = {
    multiple: true,
    value: "Not Started",
    selectedOptions: [{ value: "Not Started" }, { value: "Completed" }],
  } as unknown as HTMLElement;
  assert.equal(filterValueFrom(multi, "Not Started"), "Not Started, Completed");
  const none = { multiple: true, value: "Not Started", selectedOptions: [] } as unknown as HTMLElement;
  assert.equal(filterValueFrom(none, "Not Started"), null, "choosing no value stores none");
  const text = { multiple: false, value: "42", selectedOptions: [] } as unknown as HTMLElement;
  assert.equal(filterValueFrom(text, "42"), "42");
  assert.equal(filterValueFrom(text, ""), null);
});

test("open reads the document and shows the register's answer, not a reconstruction", async () => {
  const { click, html } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  assert.match(html(), /Earned value over time/);
  assert.match(html(), /Revision 4/);
  assert.match(html(), /All Users/);
  // p.5: the standard grouping is one of the documented four, and it came from the document.
  assert.match(html(), /<option value="eps-wbs" selected/);
  assert.match(html(), /<option value="stacked" selected/);
  assert.match(html(), /#3f7fbf/);
});

test("an invalid edit refuses before the request and names the server's code", async () => {
  const { change, click, html, stub } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  change({ trklCell: "name" }, "   ");
  const before = stub.calls.length;
  click({ trklAction: "save" });
  await settle();
  assert.equal(stub.calls.length, before, "a refused document must not reach the register");
  assert.match(html(), /data-trkl-notice="warn"/);
  assert.match(html(), /data-trkl-problem="TRACKING_LAYOUT_NAME"/);
});

test("save sends the whole document with its revision and takes the register's answer", async () => {
  const { change, click, html, stub } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  change({ trklCell: "group-sort" }, "total_float");
  click({ trklAction: "save" });
  await settle();
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.ok(put, "the window must PUT the layout document");
  const body = writtenDocument(put.body);
  assert.equal(body.layout_id, LAYOUT_ID);
  // The guard is the revision being written, which the register reads as head + 1: the window
  // opened revision 4, so the `PUT` names 5 (see draftUpdateDocument for the server rule).
  assert.equal(body.revision, 5, "the window must send the next revision as the guard");
  assert.deepEqual(asRecord(body.group_sort).sort, "total_float");
  assert.match(html(), /revision 5/);
});

test("Save As uses /copy with the new name, and availability changes use /share with the revision", async () => {
  const { change, click, html, stub } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  click({ trklAction: "save-as" });
  await settle();
  const copy = stub.calls.find((call) => call.path === `${BASE}/${LAYOUT_ID}/copy`);
  assert.ok(copy, "Save As must call /copy");
  assert.deepEqual(copy.body, { name: `${entryRow.name} copy`, available_to: "all-users", shared_user_id: null });

  // Help p.3 ("Save As, type a new name for the layout"): a copy is its own layout, so the window
  // moves onto what /copy answered with. The register row proves it -- the copy is listed under the
  // name the route gave it.
  assert.match(html(), /Saved as &quot;[^&]*copy&quot;\./);

  // Availability belongs to one layout, so the share below is proven against the opened original
  // rather than the copy the previous step left selected.
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  change({ trklCell: "available-to" }, "current-user");
  click({ trklAction: "share" });
  await settle();
  const share = stub.calls.find((call) => call.path === `${BASE}/${LAYOUT_ID}/share`);
  assert.ok(share, "the availability control must call /share");
  // `_revision_field` answers 400 TRACKING_LAYOUT_REVISION_REQUIRED without this.
  assert.deepEqual(share.body, { available_to: "current-user", shared_user_id: null, revision: 4 });
});

test("Save As leaves the window editing the copy, so the next verb names the copy", async () => {
  // The identity has to move with /copy's answer: a share sent against the source layout would
  // change the wrong record while the register shows the copy.
  const { change, click, stub } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  click({ trklAction: "save-as" });
  await settle();
  change({ trklCell: "available-to" }, "another-user");
  click({ trklAction: "share" });
  await settle();
  const share = stub.calls.find((call) => call.method === "POST" && call.path.endsWith("/share"));
  assert.ok(share, "an availability change on the copy must still reach /share");
  assert.equal(share.path, `${BASE}/tl-copy/share`);
  assert.deepEqual(share.body, { available_to: "another-user", shared_user_id: null, revision: 0 });
});

test("the Current User row names the signed-in account, and only when it is known", async () => {
  // Help p.3 words the choice as "the Current User"; the register stores an id, so the row shows
  // whose account that is when the shell says so, and keeps Help's wording when it does not.
  const { click, html } = await open({
    currentUserId: "u-1",
    users: [{ userId: "u-1", loginName: "hasan", personalName: "Hasan Foroughi" }],
  });
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  assert.match(html(), /Current User \(Hasan Foroughi\)/);

  const bare = await open();
  bare.click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  assert.match(bare.html(), /Current User<\/label>/);
  assert.doesNotMatch(bare.html(), /Current User \(/, "no account, no invented name");
});

test("the bodies the two availability verbs send are the route's own shapes", () => {
  assert.deepEqual(saveAsBody("  Copy Name  ", "another-user", "mahsa"), {
    name: "Copy Name",
    available_to: "another-user",
    shared_user_id: "mahsa",
  });
  assert.deepEqual(shareBody("all-users", null, 7), { available_to: "all-users", shared_user_id: null, revision: 7 });
});

/**
 * The audience owns the id.
 *
 * Found in the real browser (witness S4, run 8): a layout opened as Another User/reza keeps
 * `shared_user_id` in the draft once the operator switches the radio to All Users, because the
 * User field is merely hidden. The old body builders forwarded it, and the register answered
 * `TRACKING_LAYOUT_SHARED_USER_FORBIDDEN` — so the last audience change of a session could never
 * be applied. `set_availability` refuses the combination
 * (tests/test_tracking_layout_store.py::test_sharing_lands_as_a_new_revision_and_keeps_the_old_audience),
 * so the window must not offer it.
 */
test("an audience that takes no user never sends the id the previous audience left behind", () => {
  assert.equal(sharedUserFor("another-user", "reza"), "reza");
  assert.equal(sharedUserFor("another-user", "  reza  "), "reza", "the register trims the same way");
  for (const audience of ["current-user", "all-users"] as const) {
    assert.equal(sharedUserFor(audience, "reza"), null, `${audience} is an audience without a user`);
  }
  assert.equal(sharedUserFor("another-user", ""), null, "a blank is the absence of a user, not an empty id");
  assert.equal(sharedUserFor("another-user", null), null);
  assert.deepEqual(shareBody("all-users", "reza", 7), { available_to: "all-users", shared_user_id: null, revision: 7 });
  assert.deepEqual(saveAsBody("Copy", "current-user", "reza"), {
    name: "Copy",
    available_to: "current-user",
    shared_user_id: null,
  });
});

test("switching the audience away from Another User drops the id from the /share body", async () => {
  const shared = { ...storedLayout, available_to: "another-user", shared_user_id: "reza" };
  // No directory: the id field is what the register renders, and it is the field that keeps the
  // stale value visible (the witness run hit the bug through exactly this shape).
  const { change, click, html, stub } = await open({
    users: [],
    extra: { [`GET ${BASE}/${LAYOUT_ID}`]: () => ({ ok: true, data: writeBody(shared) }) },
  });
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  assert.match(html(), /value="reza"/, "the stored share is shown when the layout opens");
  change({ trklCell: "available-to" }, "all-users");
  click({ trklAction: "share" });
  await settle();
  const share = stub.calls.find((call) => call.method === "POST" && call.path.endsWith("/share"));
  assert.ok(share, "the audience change must reach /share");
  assert.deepEqual(share.body, { available_to: "all-users", shared_user_id: null, revision: 4 });
});

test("a draft that still carries an id for a broad audience is refused before the request", () => {
  const codes = (problems: TrackingLayoutProblem[]): string[] => problems.map((problem) => problem.code);
  const base = draftFromDocument(storedLayout as never);
  assert.deepEqual(
    codes(validateLayoutDraft({ ...base, available_to: "all-users", shared_user_id: "reza" })).filter((code) =>
      code.startsWith("TRACKING_LAYOUT_SHARED_USER"),
    ),
    ["TRACKING_LAYOUT_SHARED_USER_FORBIDDEN"],
  );
  // The reverse half stays open: the same draft with the id cleared is the register's own default.
  assert.deepEqual(validateLayoutDraft({ ...base, available_to: "all-users", shared_user_id: null }), []);
});

test("a failed re-read after a write keeps the write's answer and names the stale list", async () => {
  // Witness run 9, S4: `POST …/share` answered 200, the re-read the write starts dropped, and the
  // old reload cleared `state.notice`, so the window showed only NETWORK_ERROR for a change the
  // register had accepted. The operator has to see both halves of that.
  let reads = 0;
  const { change, click, html } = await open({
    extra: {
      [`GET ${BASE}?limit=100`]: () => {
        reads += 1;
        if (reads === 1) {
          return {
            ok: true,
            data: { contract_version: TRACKING_LAYOUT_CONTRACT, kind: "tracking_layout_list", layouts: [entryRow, otherRow] },
          };
        }
        return { ok: false, error: { code: "NETWORK_ERROR" } };
      },
    },
  });
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  change({ trklCell: "available-to" }, "all-users");
  click({ trklAction: "share" });
  await settle();
  assert.match(html(), /Availability is now All Users/, "the accepted write stays on screen");
  assert.match(html(), /could not be refreshed \(NETWORK_ERROR\)/, "the dropped re-read is said too");
  assert.match(html(), /what is shown is the last read/, "the list on screen is labelled stale, not current");
  assert.match(html(), /data-trkl-notice="warn"/, "a stale list is a warning, not a refused write");
  assert.doesNotMatch(html(), /cp-calendar-empty/, "the window does not fall back to the full-page error state");
});

test("delete sends the revision the route requires", async () => {
  const { click, stub } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  click({ trklAction: "delete", trklLayoutId: LAYOUT_ID, trklRevision: "4", trklName: entryRow.name });
  await settle();
  const call = stub.calls.find((item) => item.method === "DELETE");
  assert.ok(call, "the list row's Delete must reach the register");
  assert.equal(call.path, `${BASE}/${LAYOUT_ID}`);
  assert.deepEqual(call.body, { revision: 4 });
});

test("export reads the exchange document and import posts it back verbatim", async () => {
  const { click, input, change, stub, html } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  click({ trklAction: "export-current", trklLayoutId: LAYOUT_ID });
  await settle();
  assert.ok(stub.calls.some((call) => call.path === `${BASE}/${LAYOUT_ID}/export`));
  // The exported text is parked in the paste box, so the round trip is visible and testable.
  input({ trklCell: "import-text" }, JSON.stringify(exchangeBody));
  click({ trklAction: "import" });
  await settle();
  const posted = stub.calls.find((call) => call.path === `${BASE}/import`);
  assert.ok(posted, "the pasted document must be posted to /import");
  assert.deepEqual(posted.body, exchangeBody);
  assert.match(html(), /Imported/);
});

test("a file chosen through the input is read and posted, and a foreign file is refused", async () => {
  const { change, stub, html } = await open();
  change({ trklImport: "" }, "", { files: [{ text: async () => JSON.stringify(exchangeBody) }] });
  await settle();
  const posted = stub.calls.find((call) => call.path === `${BASE}/import`);
  assert.ok(posted, "the chosen file must be posted to /import");
  assert.deepEqual(posted.body, exchangeBody);
  assert.match(html(), /Imported/);

  const second = await open();
  second.change({ trklImport: "" }, "", { files: [{ text: async () => "not json at all" }] });
  await settle();
  assert.ok(!second.stub.calls.some((call) => call.path === `${BASE}/import`), "a file that will not parse must not be posted");
  assert.match(second.html(), /not JSON/);
});

test("the exchange reader refuses a foreign file without posting it", () => {
  assert.deepEqual(parseLayoutExchangeText("{"), { ok: false, code: "TRACKING_LAYOUT_IMPORT_NOT_JSON" });
  assert.deepEqual(parseLayoutExchangeText(JSON.stringify({ format: "cubi-layout.v1" })), {
    ok: false,
    code: "TRACKING_LAYOUT_IMPORT_SHAPE",
  });
  const good = parseLayoutExchangeText(JSON.stringify(exchangeBody));
  assert.equal(good.ok, true);
  assert.equal(layoutExchangeFileName("Earned value over time"), "earned-value-over-time.cubi-tracking-layout.json");
  assert.equal(layoutExchangeFileName(""), "tracking-layout.cubi-tracking-layout.json");
});

test("revisions reads the history and says there is no restore verb", async () => {
  const { click, html, stub } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  click({ trklAction: "revisions" });
  await settle();
  assert.ok(
    stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}/${LAYOUT_ID}/revisions`),
    "the Revisions control must read /revisions, not guess the history",
  );
  assert.match(html(), /no restore verb/);
  // Both stored revisions are listed, newest first, with the presentation counts the register gives.
  assert.match(html(), /<td>4<\/td><td>Earned value over time<\/td>/);
  assert.match(html(), /<td>3<\/td>/);
  // Each row carries the revision it lists, so a browser run can compare the rendered history
  // against the server's own `/revisions` payload rather than counting unnamed table rows.
  assert.deepEqual(
    [...html().matchAll(/<tr data-trkl-revision="(\d+)">/g)].map((match) => Number(match[1])),
    [4, 3],
    "the revisions tab rows are named, newest first",
  );
  assert.doesNotMatch(html(), /data-trkl-action="restore"/, "the route serves no restore verb");
});

test("create sends the register's default document for the chosen kind", async () => {
  const { change, click, stub } = await open();
  change({ trklCell: "new-kind" }, "resource-analysis");
  change({ trklCell: "new-name" }, "Resource forecast 2027");
  click({ trklAction: "create" });
  await settle();
  const post = stub.calls.find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "New must POST the register");
  const body = writtenDocument(post.body);
  assert.equal(body.kind, "resource-analysis");
  assert.equal(body.name, "Resource forecast 2027");
  assert.equal(asRecord(body.top).pane, "gantt");
  assert.ok(!("layout_id" in body));
});

test("a read-only account is offered no write control, but can still open and export", async () => {
  const { click, html } = await open({ canRecord: false });
  assert.match(html(), /may read the register but not change it/);
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  assert.doesNotMatch(html(), /data-trkl-action="save"/);
  assert.doesNotMatch(html(), /data-trkl-action="save-as"/);
  assert.match(html(), /data-trkl-action="delete-current"[^>]*disabled/);
  assert.match(html(), /data-trkl-action="export-current"/);
});

test("adding a column and a bar keeps the pane normalised", async () => {
  const { click, change, input, html } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  change({ trklCell: "add-column-top" }, "status");
  click({ trklAction: "column-add", trklPane: "top" });
  assert.match(html(), /Status/);
  input({ trklCell: "new-bar" }, "Forecast bars");
  click({ trklAction: "bar-add" });
  assert.match(html(), /data-trkl-bar="name" value="Forecast bars"/);
  const problems = /data-trkl-block="problems"/;
  assert.doesNotMatch(html(), problems, "the window's own edits must stay inside the vocabulary");
});

test("filter rows edit through the registry: an enum field is picked, a unary row is emptied", async () => {
  const { click, change, input, html } = await open();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  // Row 0 is `status is one of …`; the registry says Status is an enum, so it renders a select, and
  // the list comparison makes it a multiple one carrying both stored tokens.
  assert.match(html(), /<select data-trkl-filter="value" multiple/);
  assert.match(html(), /<option value="In Progress" selected>/);
  assert.match(html(), /<option value="Not Started" selected>/);
  input({ trklFilter: "is", trklIndex: "0" }, "is empty");
  assert.match(html(), /data-trkl-filter="value"[^>]*disabled/, "an empty comparison takes no value");
  click({ trklAction: "filter-add" });
  assert.match(html(), /Filter rows: 3 of 40/);
  input({ trklFilter: "field", trklIndex: "2" }, "total_float");
  input({ trklFilter: "value", trklIndex: "2" }, "5");
  change({ trklCell: "filter-combinator" }, "all");
  assert.doesNotMatch(html(), /data-trkl-block="problems"/);
});

test("the user directory feeds the Another User picker, and its absence degrades to an id field", async () => {
  const stub = defaultServer();
  const { host, click, change, html } = mountHost();
  mountWorkspaceTrackingLayoutsPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canRecord: true,
    fields: FIELDS as never,
    users: async () => [{ userId: "mahsa", loginName: "mahsa", personalName: "Mahsa R." }],
  });
  await settle();
  click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  change({ trklCell: "available-to" }, "another-user");
  assert.match(html(), /<select data-trkl-cell="shared-user"/, "a directory is a picker");
  assert.match(html(), /Mahsa R\./);
  assert.doesNotMatch(html(), /user directory was not readable/);

  // The other half of the title, proven here because the preview's `/administration/users` really
  // does answer `{"users": []}`: an unreadable directory shows an id field and says so, rather than
  // leaving a blank select for the operator to guess at.
  const bare = await open({ users: [] });
  bare.click({ trklAction: "open", trklLayoutId: LAYOUT_ID });
  await settle();
  bare.change({ trklCell: "available-to" }, "another-user");
  assert.match(bare.html(), /<input type="text" data-trkl-cell="shared-user"/, "no directory is an id field");
  assert.match(bare.html(), /user directory was not readable/);
});

test("the list route is re-read with the kind the operator picked", async () => {
  const { change, stub } = await open();
  change({ trklCell: "kind-filter" }, "resource-analysis");
  await settle();
  assert.ok(
    stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}?limit=100&kind=resource-analysis`),
    "the kind must be sent as the route's own parameter",
  );
});

test("the register's path builder is the one surface the window uses", () => {
  assert.equal(trackingLayoutsPath(context), BASE);
  assert.equal(trackingLayoutsPath(context, `/${LAYOUT_ID}/revisions`), `${BASE}/${LAYOUT_ID}/revisions`);
});

test("copyTrackingLayout and the window agree on the /copy body shape", async () => {
  const stub = defaultServer();
  const result = await copyTrackingLayout(stub.transport, context, LAYOUT_ID, saveAsBody("Copied", "all-users", null));
  assert.equal(result.ok, true);
});

/**
 * A `document` thin enough to see the dialog frame and nothing else.
 *
 * The page itself is tested through the host above; this exists only for the four things a test
 * cannot see from a returned string: which classes the frame carries (the CSS register depends on
 * them), that a second open replaces the first, that the window is shown modally, and that closing
 * it runs the shell's callback once.
 */
type FakeElement = {
  tagName: string;
  className: string;
  dataset: Record<string, string>;
  attrs: Record<string, string>;
  innerHTML: string;
  children: FakeElement[];
  parent: FakeElement | null;
  open: boolean;
  shownModal: boolean;
  listeners: Map<string, Array<(event: Event) => void>>;
  setAttribute(name: string, value: string): void;
  append(...kids: FakeElement[]): void;
  remove(): void;
  addEventListener(type: string, fn: (event: Event) => void): void;
  dispatchEvent(event: unknown): boolean;
  closest(): FakeElement;
  contains(node: FakeElement): boolean;
  querySelectorAll(selector: string): FakeElement[];
  focus(): void;
  showModal(): void;
  close(): void;
};

function makeElement(tagName: string): FakeElement {
  const el: FakeElement = {
    tagName,
    className: "",
    dataset: {},
    attrs: {},
    innerHTML: "",
    children: [],
    parent: null,
    open: false,
    shownModal: false,
    listeners: new Map<string, Array<(event: Event) => void>>(),
    setAttribute: (name: string, value: string) => {
      el.attrs[name] = value;
    },
    append: (...kids: FakeElement[]) => {
      for (const kid of kids) {
        kid.parent = el;
        el.children.push(kid);
      }
    },
    remove: () => {
      if (el.parent) el.parent.children = el.parent.children.filter((kid) => kid !== el);
      el.parent = null;
    },
    addEventListener: (type: string, fn: (event: Event) => void) => {
      el.listeners.set(type, [...(el.listeners.get(type) ?? []), fn]);
    },
    dispatchEvent: (event: unknown) => {
      const asEvent = event as { type: string };
      for (const fn of el.listeners.get(asEvent.type) ?? []) fn(asEvent as Event);
      return true;
    },
    // Good enough for the one selector the close path asks about; the frame has no ancestors.
    closest: () => el,
    contains: (node: FakeElement) => node === el || el.children.some((kid) => kid.contains(node)),
    querySelectorAll: (selector: string) => (selector === "[data-trkl-dialog]" ? el.children : []),
    focus: () => undefined,
    showModal: () => {
      el.open = true;
      el.shownModal = true;
    },
    close: () => {
      el.open = false;
      el.dispatchEvent({ type: "close", target: el });
    },
  };
  return el;
}

function withFakeDom(run: (body: FakeElement) => Promise<void> | void): Promise<void> {
  const body = makeElement("body");
  const holder = globalThis as unknown as { document?: unknown };
  holder.document = {
    body,
    activeElement: null,
    createElement: (tag: string) => makeElement(tag),
    querySelectorAll: (selector: string) => body.querySelectorAll(selector),
  };
  return Promise.resolve()
    .then(() => run(body))
    .then(undefined, (error) => {
      delete holder.document;
      throw error;
    })
    .then(() => {
      delete holder.document;
    });
}

test("the dialog frame carries the shared register scope, opens once, and closes once", () =>
  withFakeDom(async (body) => {
    const stub = defaultServer();
    let closes = 0;
    const options = {
      transport: stub.transport,
      context,
      locale: "en",
      canRecord: true,
      onClosed: () => {
        closes += 1;
      },
    };
    mountWorkspaceTrackingLayoutsDialog(options);
    const dialog = body.children[0];
    assert.ok(dialog, "the register opens a dialog on document.body, not inside the app shell");
    assert.equal(dialog.tagName, "dialog");
    // `workspace-modal-register-css.test.ts` proves the stylesheet reaches these three classes.
    assert.deepEqual(dialog.className.split(" "), [
      "cp-desktop-dialog",
      "cp-trkl-dialog",
      "cp-modal-register",
    ]);
    assert.equal(dialog.attrs.dir, "ltr");
    assert.ok(
      dialog.children.some((kid) => "trklHost" in kid.dataset),
      "the window mounts into its own host, so the footer stays outside the re-rendered area",
    );
    assert.ok(dialog.shownModal, "the window must be shown modally, not appended unshown");
    await settle();

    mountWorkspaceTrackingLayoutsDialog(options);
    assert.equal(body.children.length, 1, "a second open replaces the register instead of stacking it");

    const second = body.children[0];
    second.close();
    assert.equal(closes, 1, "onClosed runs exactly once per close");
    assert.equal(body.children.length, 0, "a closed dialog must not stay on the body");
  }));

test("the dialog direction follows the locale", () =>
  withFakeDom((body) => {
    const stub = defaultServer();
    mountWorkspaceTrackingLayoutsDialog({
      transport: stub.transport,
      context,
      locale: "fa",
      canRecord: true,
    });
    assert.equal(body.children[0].attrs.dir, "rtl");
  }));

test("a close request from the page closes the frame", () =>
  withFakeDom(async (body) => {
    const stub = defaultServer();
    let closes = 0;
    mountWorkspaceTrackingLayoutsDialog({
      transport: stub.transport,
      context,
      locale: "en",
      canRecord: true,
      onClosed: () => {
        closes += 1;
      },
    });
    const dialog = body.children[0];
    await settle();
    const host = dialog.children.find((kid) => "trklHost" in kid.dataset);
    assert.ok(host, "the page host must exist before a close can be requested");
    host.dispatchEvent({ type: "workspace-tracking-layouts-close-requested", target: host });
    assert.equal(closes, 1, "delete and export flows ask the frame to close through this event");
  }));

test("the register dialog is one of the frames the modal scope test watches", () => {
  // Kept as a source pin so the dialog cannot lose its scope class without a failing test:
  // `workspace-modal-register-css.test.ts` reads FRAME_SOURCES, which lists this module.
  const source = readFileSync(new URL("./workspace-tracking-layouts.ts", import.meta.url), "utf8");
  const frame = /dialog\.className = "([^"]*)"/.exec(source);
  assert.ok(frame, "the window must set the dialog frame class before styling it");
  assert.deepEqual(frame[1].split(" "), ["cp-desktop-dialog", "cp-trkl-dialog", "cp-modal-register"]);
  const cssSources = readFileSync(
    new URL("./workspace-modal-register-css.test.ts", import.meta.url),
    "utf8",
  );
  assert.match(cssSources, /"workspace-tracking-layouts\.ts"/, "the CSS reach test must watch this frame too");
});

test("the shell runs the register from the command Help names", () => {
  // Help p.2 ("Choose Enterprise, Tracking, then choose View, Layout, Open") reaches the register
  // through View > Layout > Open, so the window is only delivered
  // once a menu row, a Display Options rail row and a handler exist. These are source pins rather
  // than behavioural tests because the shell's own suites (`workspace-desktop-shell.test.ts`,
  // `workspace-toolbars.test.ts`, `workspace-command-help.test.ts`) assert the invariants of those
  // registries; what has to stay true here is that this command is present in each of them.
  const shell = readFileSync(new URL("./workspace-desktop-shell.ts", import.meta.url), "utf8");
  assert.match(shell, /\| "view\.tracking-layouts"/, "the command must be part of the shell's command type");
  assert.match(
    shell,
    /\{ id: "view\.tracking-layouts", label: \{ en: "Tracking Layouts…", fa: "[^"]*" \}, command: "view\.tracking-layouts" \}/,
    "the View menu needs a row that runs it, in both locales",
  );
  const rails = readFileSync(new URL("./workspace-toolbar-registry.ts", import.meta.url), "utf8");
  assert.match(rails, /cmd\("view\.tracking-layouts"/, "the Layout rail needs the register");
  const help = readFileSync(new URL("./workspace-command-help.ts", import.meta.url), "utf8");
  assert.match(
    help,
    /"view\.tracking-layouts": "[^"]*Ch\.8[^"]*printed p\.2[^"]*"/,
    "the command must record its Help evidence by chapter and printed page, in either registry",
  );
  const icons = readFileSync(new URL("./workspace-command-icons.ts", import.meta.url), "utf8");
  assert.match(icons, /"view\.tracking-layouts": "\w+"/, "the menu row needs a glyph");
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  assert.match(main, /case "view\.tracking-layouts":/, "the command needs a handler");
  assert.match(
    main,
    /mountWorkspaceTrackingLayoutsDialog\(\{[\s\S]{0,700}?fields: state\.p6FieldRegistry\?\.fields/,
    "the handler must hand the window the field registry it documents",
  );
  // The window's own tests prove what it does with these two; the shell must actually pass them,
  // or the availability row and the write gates would be dead options in the deployed client.
  assert.match(
    main,
    /currentUserId: activeWorkspaceUserId,/,
    "the Current User row needs the signed-in account from the shell",
  );
  assert.match(
    main,
    /canRecord: canWriteProject\(activeWorkspaceRoles\),[\s\S]{0,400}?currentUserId/,
    "the register must gate its writes on the project's own privilege read",
  );
});

// The window's wording is attributed to Help pages, so the attribution is tested against the corpus
// rather than trusted. Chapter 8 of G57535-02 is the tracking chapter: it starts at `\f` chunk index
// 371, so index n carries the footer `Page {n-370} of 31`. This proves that rule from the printed
// footers first, then checks that each quoted sentence is on the page this unit cites. A corpus
// reshuffle fails here instead of quietly leaving a citation pointing at the wrong text.
test("the Help pages this window cites really carry the sentences it quotes", () => {
  const corpus = readFileSync(
    new URL("../../../docs/reference/help/engineering-v26/pages.txt", import.meta.url),
    "utf8",
  );
  const chunks = corpus.split("\f");
  const chapterStart = 371;
  const page = (printed: number): string => {
    const chunk = chunks[chapterStart + printed - 1] ?? "";
    assert.match(chunk, new RegExp(`Page ${printed} of 31`), `chunk for printed page ${printed}`);
    return chunk.replace(/\s+/g, " ");
  };
  assert.match(page(1), /Tracking Projects/, "printed page 1 is the tracking chapter's title page");
  assert.match(page(1), /You can create four types of tracking layouts: Project Bar Charts, Project Gantt\/Profiles, Project Tables, and Resource Analyses\./);
  assert.match(page(2), /Choose Enterprise, Tracking, then choose View, Layout, Open\./);
  assert.match(page(2), /Types of tracking layouts/);
  assert.match(page(2), /identifies global tracking layouts/);
  assert.match(page(2), /If you specify Another User, select a specific user\./);
  assert.match(page(3), /available to All Users, the Current User, or Another User/);
  assert.match(page(3), /click in the User field, then select the user/);
  assert.match(page(3), /saved in Primavera Layout File \(\. ?PLF\) format/);
  assert.match(page(3), /then click Delete\./);
  assert.match(page(3), /3\. Click Yes\./, "the confirmation is Help's own step, not an invention");
  assert.match(page(4), /View, Show on Bottom, No Bottom Layout/);
  assert.match(page(4), /Hide Top Window/);
  assert.match(page(4), /Hide Left Columns/);
  assert.match(page(4), /font, color, and row height/);
  assert.match(page(6), /Any of the Following or All of the Following/);
  assert.match(page(6), /search condition or comparison operator/);
  assert.match(page(6), /To change the order of the filter criteria/);
  assert.match(page(7), /Group and Sort By, Customize/);
  assert.match(page(8), /timescaled layout/);
  assert.match(page(10), /You can include up to three bars for any data category/);
  assert.match(page(11), /Project Gantt\/Profiles/);

  // The two list operators are the contract's vocabulary, not Help's, and that is only true because
  // the corpus never says them. If a future guide does, this assertion is the place that learns it.
  const chapter = Array.from({ length: 31 }, (_, i) => page(i + 1)).join(" ");
  assert.doesNotMatch(chapter, /is one of/, "the guide would now own this operator wording");
  assert.doesNotMatch(chapter, /is not one of/, "the guide would now own this operator wording");

  // Citations in this unit are printed pages, never PDF positions.
  const moduleSource = readFileSync(new URL("./workspace-tracking-layouts.ts", import.meta.url), "utf8");
  assert.doesNotMatch(moduleSource, /p\.\d{3}/, "cite the printed footer, not a PDF page index");
});

// ---------------------------------------------------------------- ISSUE-002: a jump from an issue

test("an issue's tracking-layout link parks one reveal and spends it once", () => {
  requestTrackingLayoutReveal(LAYOUT_ID);
  assert.equal(takeTrackingLayoutReveal(), LAYOUT_ID);
  // A second read must not replay the jump; the operator's own next reload would re-open a document
  // they had already closed.
  assert.equal(takeTrackingLayoutReveal(), null);

  // The newest request wins, because it is the row the operator is looking at.
  requestTrackingLayoutReveal(LAYOUT_ID);
  requestTrackingLayoutReveal("tl-00000000000000aa");
  assert.equal(takeTrackingLayoutReveal(), "tl-00000000000000aa");

  // A blank reference is no reference at all.
  requestTrackingLayoutReveal("   ");
  assert.equal(takeTrackingLayoutReveal(), null);
});

test("a reveal for a layout this account can open lands on its document", async () => {
  requestTrackingLayoutReveal(LAYOUT_ID);
  const first = await open();
  await settle();

  assert.ok(
    first.stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}/${LAYOUT_ID}`),
    "the register opens the layout the issue names, not just its row",
  );
  assert.match(first.html(), /Opened &quot;Earned value over time&quot; \(revision 4\)\./);
  assert.doesNotMatch(first.html(), /data-trkl-notice="warn"/);

  // The request was spent: a fresh window for the same project starts on the list, and a plain
  // refresh in this one does not re-open the document the operator may have moved away from.
  const second = await open();
  assert.equal(
    second.stub.calls.filter((call) => call.path === `${BASE}/${LAYOUT_ID}`).length,
    0,
    "a parked reveal must not survive into the next mount",
  );
  first.click({ trklAction: "reload" });
  await settle();
  assert.equal(
    first.stub.calls.filter((call) => call.method === "GET" && call.path === `${BASE}/${LAYOUT_ID}`).length,
    1,
    "the reveal is claimed once, by the read that first knew the list",
  );
});

test("a reveal for a layout the register does not list says so instead of opening nothing", async () => {
  requestTrackingLayoutReveal("tl-gone");
  const { stub, html } = await open();
  await settle();

  assert.equal(
    stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}/tl-gone`),
    false,
    "an unresolved reference is never fetched as if it existed",
  );
  assert.match(html(), /data-trkl-notice="warn"/);
  assert.match(html(), /tl-gone/);
  assert.match(html(), /is not in this project&#39;s register/);
  // The list itself stays readable, because the issue's own assignment is the operator's business.
  assert.match(html(), /Earned value over time/);
  assert.equal(takeTrackingLayoutReveal(), null);
});
