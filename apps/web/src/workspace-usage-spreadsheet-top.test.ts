// ACT-015 (top half): the Activity Usage Spreadsheet in the Activities window's TOP layout.
// Help v26 Ch.7, printed p.37 of 48 (engineering-v26/pages.txt:19673-19692):
//   :19680 "Display the Activity Usage Spreadsheet in the top or bottom layout of the Activities window."
//   :19685-19688 "The Activity Usage Spreadsheet is split into two panes. The left pane displays the
//                 Activity Table, including all the columns, grouping, sorting, and filtering options
//                 defined for the Activity Table. The right pane displays timescaled spreadsheet data for
//                 each activity; you can specify the data fields you want to include."
//   :19732-19738 "Display the Activity Usage Spreadsheet - With the Activities window active, do one of
//                 the following: Choose View, Show on Top or Show on Bottom, Activity Usage Spreadsheet.
//                 Click the Layout Options bar and choose Show on Top or Show on Bottom, ..."
// These tests pin the top-layout half: availability, persistence, the split markup, the mirrored row
// set, the Layout Options bar's entries, the shared repaint, and the Page Setup print mark.
import assert from "node:assert/strict";
import test from "node:test";

import type { AssignmentPeriod } from "./workspace-assignments.js";
import { createWorkspaceState, withActivities } from "./workspace-model.js";
import {
  WORKSPACE_TOP_LAYOUTS,
  isWorkspaceTopLayoutAvailable,
  readWorkspaceTopLayout,
  renderMainWorkspace,
  renderUsageSurfaces,
  storeWorkspaceTopLayout,
  topLayoutForCommand,
} from "./workspace-view.js";
// CI's `npm run typecheck` uses the default tsconfig, which typechecks the test files too;
// `ActivityUsageSource` is exported by its owning module, not re-exported through workspace-view.ts.
import type { ActivityUsageSource } from "./workspace-activity-usage.js";
import {
  ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  activityUsageScopedKey,
  storeActivityUsageFields,
  storeActivityUsageSpreadsheetOptions,
} from "./workspace-usage-spreadsheet-options.js";

const CONTEXT = { tenant_id: "tenant-1", project_id: "project-1" };
const TOP_LAYOUT_KEY = "cubi:workspace:top-layout:tenant-1:project-1:schedule";

function memoryStorage(seed: Record<string, string> = {}) {
  const rows = new Map(Object.entries(seed));
  return {
    rows,
    getItem: (key: string) => rows.get(key) ?? null,
    setItem: (key: string, value: string) => {
      rows.set(key, String(value));
    },
    removeItem: (key: string) => {
      rows.delete(key);
    },
  };
}

type Storageish = ReturnType<typeof memoryStorage>;

function withWindow<T>(storage: Storageish, run: () => T): T {
  const previous = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", { value: { localStorage: storage }, configurable: true });
  try {
    return run();
  } finally {
    if (previous) Object.defineProperty(globalThis, "window", previous);
    else delete (globalThis as unknown as { window?: unknown }).window;
  }
}

function period(activityId: string, periodStart: string, units: string, cost: string): AssignmentPeriod {
  return {
    assignmentId: `AS-${activityId}`,
    activityId,
    resourceId: "R1",
    periodStart,
    units,
    cost,
    remainingUnits: null,
    remainingCost: null,
    origin: "MANUAL",
  };
}

// Deliberately out of table order: the spreadsheet must follow the Activity Table, not the read.
const storedPeriods: AssignmentPeriod[] = [
  period("A120", "2026-11-01", "4", "400"),
  period("A110", "2026-10-01", "3", "300"),
  period("A130", "2026-10-01", "5", "500"),
];

const loadedSource: ActivityUsageSource = { status: "loaded", errorCode: null, periods: storedPeriods };

function seededState(locale: "en" | "fa" = "en", patch: Record<string, unknown> = {}) {
  const state = withActivities(createWorkspaceState({ tenant_id: CONTEXT.tenant_id, project_id: CONTEXT.project_id, revision: 3 }, locale), [
    { id: "A110", wbsId: "W1", code: "A110", name: "Design" },
    { id: "A120", wbsId: "W1", code: "A120", name: "Procure" },
    { id: "A130", wbsId: "W2", code: "A130", name: "Build" },
  ]);
  return { ...state, activeMenu: "schedule" as const, ...patch };
}

function bareContainer() {
  return { innerHTML: "", querySelectorAll: () => [], querySelector: () => null, addEventListener: () => {}, closest: () => null };
}

function renderTop(state: ReturnType<typeof seededState>, options: Record<string, unknown>, storage: Storageish): string {
  return withWindow(storage, () => {
    const container = bareContainer();
    renderMainWorkspace(container as unknown as HTMLElement, state as never, options as never);
    return container.innerHTML;
  });
}

/** The slice the top pane painted - everything from its section to the end of the split markup. */
function topPane(html: string): string {
  const at = html.indexOf('id="cp-usage-top"');
  assert.notEqual(at, -1, "expected the top usage pane in the render");
  return html.slice(at);
}

function usageActivityOrder(html: string): string[] {
  const seen: string[] = [];
  for (const match of html.matchAll(/data-usage-activity="([^"]+)"/g)) {
    if (!seen.includes(match[1])) seen.push(match[1]);
  }
  return seen;
}

function tableActivityOrder(html: string): string[] {
  const grid = html.slice(html.indexOf('id="cp-activity-grid"'), html.indexOf('id="cp-usage-top"'));
  return [...grid.matchAll(/<tr role="row" data-activity-id="([^"]+)"/g)].map((match) => match[1]);
}

// ------------------------------------------------------------- availability, then persistence

test("the top layout admits the Activity Usage Spreadsheet only over stored periods", () => {
  const state = seededState();
  assert.deepEqual(WORKSPACE_TOP_LAYOUTS, ["table-only", "table-gantt", "activity-network", "activity-usage-spreadsheet"]);
  // Help :19680 puts this surface in either layout; the data behind it is the stored assignment
  // periods, so an absent, empty or failed read keeps the layout unchosen instead of drawing zeros.
  assert.equal(isWorkspaceTopLayoutAvailable("activity-usage-spreadsheet", state, loadedSource), true);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-usage-spreadsheet", state, undefined), false);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-usage-spreadsheet", state, { status: "loading", errorCode: null, periods: [] }), false);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-usage-spreadsheet", state, { status: "error", errorCode: "E", periods: [] }), false);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-usage-spreadsheet", state, { status: "loaded", errorCode: null, periods: [] }), false);
  // The other three entries keep their own rules; the usage read is not a precondition for them.
  assert.equal(isWorkspaceTopLayoutAvailable("table-gantt", state, undefined), true);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-network", state, undefined), false);
});

test("the chosen top layout persists per tenant, project and window", () => {
  const storage = memoryStorage();
  withWindow(storage, () => {
    const state = seededState();
    assert.equal(readWorkspaceTopLayout(state, loadedSource), "table-gantt");
    storeWorkspaceTopLayout(state, "activity-usage-spreadsheet");
    assert.equal(storage.rows.get(TOP_LAYOUT_KEY), "activity-usage-spreadsheet");
    assert.equal(readWorkspaceTopLayout(state, loadedSource), "activity-usage-spreadsheet");
    // A second project keeps its own layout, and an unread usage source cannot hold the choice.
    const other = { ...state, context: { tenant_id: CONTEXT.tenant_id, project_id: "project-2", revision: 1 } };
    assert.equal(readWorkspaceTopLayout(other, loadedSource), "table-gantt");
    assert.equal(readWorkspaceTopLayout(state, { status: "loading", errorCode: null, periods: [] }), "table-gantt");
    // Junk from another build never reaches the grid.
    storage.setItem(TOP_LAYOUT_KEY, "resource-usage-spreadsheet");
    assert.equal(readWorkspaceTopLayout(state, loadedSource), "table-gantt");
  });
});

// ------------------------------------------------------------------------ the split itself

test("Activities paints the Activity Table beside the top usage spreadsheet", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const html = renderTop(seededState(), { activityUsage: loadedSource }, storage);
  // Help :19685-19688 names two panes: the table's own columns/grouping/sorting/filtering, then the
  // timescaled data. The split carries the chosen layout and the table keeps its identity.
  assert.match(html, /<section class="cp-p6-split" data-panel-split data-top-layout="activity-usage-spreadsheet"/);
  assert.match(html, /id="cp-activity-grid"/);
  assert.match(html, /<section id="cp-usage-top" class="cp-panel cp-usage cp-usage-top" data-usage-top-pane data-workspace-menu="schedule" tabindex="-1">/);
  assert.match(html, /<div class="cp-p6-usage-top-head"><h2>Activity Usage Spreadsheet<\/h2><\/div>/);
  assert.match(topPane(html), /<div class="cp-p6-usage-top-body" data-usage-top-body><div class="cp-usage-surface" data-usage-view="spreadsheet"[^>]*data-usage-pane="top">/);
  // The Gantt is not painted while the spreadsheet owns the third column, and the pane's own heading
  // id keeps the page free of a second `cp-usage-heading`.
  assert.doesNotMatch(html, /id="cp-gantt"/);
  assert.equal((html.match(/id="cp-usage-top-heading"/g) ?? []).length, 1);
  assert.doesNotMatch(html, /id="cp-usage-heading"/);
  // The splitter explains the pair it resizes.
  assert.match(html, /aria-label="Resize table and Activity Usage Spreadsheet"/);
  // Read-only: Help :19716 "You cannot change the data in the Activity Usage Spreadsheet."
  assert.match(topPane(html), /data-usage-source>Read-only projection of 3 stored assignment period\(s\) across 3 activity\(ies\)/);
});

test("the top usage pane localizes its head, its splitter and its notes", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const html = renderTop(seededState("fa", { activityFilter: "zzz-nothing" }), { activityUsage: loadedSource }, storage);
  assert.match(html, /<h2>صفحه‌گستردهٔ مصرف فعالیت<\/h2>/);
  assert.match(html, /aria-label="تغییر اندازهٔ جدول و صفحه‌گستردهٔ مصرف فعالیت"/);
  assert.match(topPane(html), /data-usage-status="empty"[^>]*>هیچ فعالیتی در جدول فعالیت‌ها نمایان نیست، بنابراین صفحه‌گسترده ردیفی برای نمایش ندارد\.</);
});

test("the top and bottom usage surfaces can show at once, each with its own heading", () => {
  const storage = memoryStorage({
    [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet",
    "cubi:workspace:bottom-layout:tenant-1:project-1:schedule": "usage-spreadsheet",
  });
  const html = renderTop(seededState(), { activityUsage: loadedSource }, storage);
  const top = topPane(html);
  const bottomAt = html.indexOf('data-bottom-surface="usage-spreadsheet"');
  assert.notEqual(bottomAt, -1, "the bottom pane keeps its own usage surface");
  const bottom = html.slice(bottomAt);
  assert.equal((top.match(/data-usage-pane="top"/g) ?? []).length, 1);
  assert.match(bottom, /data-usage-pane="bottom"/);
  assert.equal((html.match(/id="cp-usage-top-heading"/g) ?? []).length, 1);
  assert.equal((html.match(/id="cp-usage-heading"/g) ?? []).length, 1);
});

// ---------------------------------------------------------- the table's order and row set are mirrored

test("the top spreadsheet follows the Activity Table's order, filter and collapse", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const html = renderTop(seededState(), { activityUsage: loadedSource }, storage);
  // The periods arrive as A120, A110, A130; :19685-19688 makes the table the source of both order and
  // membership, so the right pane reads in table order.
  assert.deepEqual(tableActivityOrder(html), ["A110", "A120", "A130"]);
  assert.deepEqual(usageActivityOrder(topPane(html)), ["A110", "A120", "A130"]);

  const filtered = renderTop(seededState("en", { activityFilter: "Procure" }), { activityUsage: loadedSource }, storage);
  assert.deepEqual(tableActivityOrder(filtered), ["A120"]);
  assert.deepEqual(usageActivityOrder(topPane(filtered)), ["A120"]);
  assert.match(topPane(filtered), /data-usage-source>Read-only projection of 1 stored assignment period\(s\) across 1 activity\(ies\)/);
});

test("an emptied Activity Table explains the top spreadsheet instead of claiming no data", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const hidden = renderTop(seededState("en", { activityFilter: "zzz-nothing" }), { activityUsage: loadedSource }, storage);
  // The project does store periods; the table filter is what emptied this half, and the pane says so.
  assert.match(topPane(hidden), /data-usage-status="empty" data-usage-empty>No activity is visible in the Activity Table, so the spreadsheet has no rows to show\.</);
  assert.doesNotMatch(topPane(hidden), /No assignment period is stored for this project/);

  // A visible activity with no period of its own is a different cause.
  const unassigned = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const partial = renderTop(
    seededState("en", { activityFilter: "Build" }),
    { activityUsage: { status: "loaded", errorCode: null, periods: [period("A120", "2026-10-01", "4", "400")] } },
    unassigned,
  );
  assert.deepEqual(tableActivityOrder(partial), ["A130"]);
  assert.match(topPane(partial), /No stored assignment period belongs to the activities the Activity Table shows\./);
});

// --------------------------------------------------------------------- the Layout Options bar

test("the Layout Options bar offers Show on Top and names Help's rule for the rest", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const html = renderTop(seededState(), { activityUsage: loadedSource }, storage);
  // Help :19735-19736 is this bar. The spreadsheet entry is selectable and carries the citation.
  assert.match(
    html,
    /<option value="activity-usage-spreadsheet" selected title="Help Ch\.7 p\.37 of 48: display the Activity Usage Spreadsheet in the top or bottom layout of the Activities window\.">Activity Usage Spreadsheet<\/option>/,
  );
  // Version 26 reaches the other three usage views only through Show on Bottom, so they stay disabled
  // here - labelled and explained rather than silent placeholders.
  assert.match(
    html,
    /<option value="activity-usage-profile" disabled title="Help Ch\.7 p\.27 of 48: the Activity Usage Profile is displayed with View, Show on Bottom\.">Activity Usage Profile<\/option>/,
  );
  assert.match(
    html,
    /<option value="resource-usage-spreadsheet" disabled title="Help Ch\.7 p\.40 of 48: in the Activities window the Resource Usage Spreadsheet is available only in the bottom layout\.">Resource Usage Spreadsheet<\/option>/,
  );
  assert.match(
    html,
    /<option value="resource-usage-profile" disabled title="Help Ch\.7 p\.29 of 48: in the Activities window the Resource Usage Profile is available only in the bottom layout\.">Resource Usage Profile<\/option>/,
  );
  assert.match(html, /Version 26 puts only the Activity Usage Spreadsheet in the top layout \(Ch\.7 printed p\.37 of 48\)/);

  // Without stored periods the same entry is disabled, so the bar cannot select an empty projection.
  const unavailable = renderTop(seededState(), { activityUsage: { status: "loading", errorCode: null, periods: [] } }, memoryStorage());
  assert.match(unavailable, /<option value="activity-usage-spreadsheet" disabled title="Help Ch\.7 p\.37 of 48/);
  assert.doesNotMatch(unavailable, /id="cp-usage-top"/);

  // Persian labels and reasons come from the same uiText table as everything else.
  const fa = renderTop(seededState("fa"), { activityUsage: loadedSource }, memoryStorage({ "cubi:workspace:top-layout:tenant-1:project-1:schedule": "activity-usage-spreadsheet" }));
  assert.match(fa, /<option value="activity-usage-spreadsheet" selected title="راهنمای فصل ۷، ص ۳۷ از ۴۸[^"]*">صفحه‌گستردهٔ مصرف فعالیت<\/option>/);
  assert.match(fa, /<option value="resource-usage-profile" disabled title="راهنمای فصل ۷، ص ۲۹ از ۴۸[^"]*">نیم‌رخ مصرف منبع<\/option>/);
});

// -------------------------------------------------------------------------- one repaint seam

test("a usage preference change repaints both halves through the shared seam", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet", "cubi:workspace:bottom-layout:tenant-1:project-1:schedule": "usage-spreadsheet" });
  const state = seededState();
  withWindow(storage, () => {
    // Help :19781-19794 keeps one Selected Options list for the surface; a change made from either
    // half must not leave the other showing the previous fields.
    const painted = bareContainer();
    renderMainWorkspace(painted as unknown as HTMLElement, state as never, { activityUsage: loadedSource } as never);
    assert.deepEqual(usageActivityOrder(topPane(painted.innerHTML)), ["A110", "A120", "A130"]);

    storeActivityUsageFields(storage, CONTEXT, ["budgeted_cost"]);
    storeActivityUsageSpreadsheetOptions(storage, CONTEXT, {
      ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
      calculateAverage: true,
      divideIntervalTotalsBy: "2",
    });

    const body = { innerHTML: "<stale/>" };
    const aside = { innerHTML: "<stale/>", hidden: false, dataset: {}, setAttribute: () => undefined };
    const main = { dataset: {} };
    const host = {
      innerHTML: "",
      querySelector: (selector: string) => (selector === "[data-usage-top-body]" ? body : selector === ".cp-main[data-details-split]" ? main : selector === "#cp-details" ? aside : null),
      querySelectorAll: () => [],
      addEventListener: () => undefined,
      closest: () => null,
    };
    renderUsageSurfaces(host as unknown as HTMLElement, state as never, { activityUsage: loadedSource } as never);

    assert.match(body.innerHTML, /data-usage-fields="budgeted_cost"/);
    assert.match(body.innerHTML, /data-usage-avg-divisor="2"/);
    assert.match(body.innerHTML, /data-usage-pane="top"/);
    assert.deepEqual(usageActivityOrder(body.innerHTML), ["A110", "A120", "A130"]);
    assert.match(aside.innerHTML, /data-usage-fields="budgeted_cost"/);
    assert.match(aside.innerHTML, /data-usage-pane="bottom"/);
    // The seam repaints the body only: an open dialog inside the section survives.
    assert.equal(host.innerHTML, "", "the repaint must not rewrite the whole workspace");
  });
});

test("the seam leaves the top half alone while another layout owns it", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "table-gantt" });
  const state = seededState();
  withWindow(storage, () => {
    const body = { innerHTML: "<untouched/>" };
    const host = {
      innerHTML: "",
      querySelector: (selector: string) => (selector === "[data-usage-top-body]" ? body : null),
      querySelectorAll: () => [],
      addEventListener: () => undefined,
      closest: () => null,
    };
    renderUsageSurfaces(host as unknown as HTMLElement, state as never, { activityUsage: loadedSource } as never);
    assert.equal(body.innerHTML, "<untouched/>");
  });
});

// ------------------------------------------------------------------- View ▸ Show on Top routing

test("the Show on Top commands map to the layouts the renderer knows", () => {
  // Help :19734 is the menu route and :19735-19736 the Layout Options bar route; both must land on one
  // of WORKSPACE_TOP_LAYOUTS, and the usage row must obey the same availability gate as the bar.
  const state = seededState();
  assert.equal(topLayoutForCommand("view.top-usage-spreadsheet"), "activity-usage-spreadsheet");
  assert.equal(topLayoutForCommand("view.top-table"), "table-only");
  assert.equal(topLayoutForCommand("view.top-table-gantt"), "table-gantt");
  assert.equal(topLayoutForCommand("view.top-network"), "activity-network");
  assert.equal(topLayoutForCommand("view.bottom-usage-spreadsheet"), null);
  assert.equal(topLayoutForCommand("project.schedule"), null);
  // Every selectable value of the type is reachable by exactly one command.
  const mapped = ["view.top-table", "view.top-table-gantt", "view.top-network", "view.top-usage-spreadsheet"].map(topLayoutForCommand);
  assert.deepEqual(mapped, [...WORKSPACE_TOP_LAYOUTS]);
  // The command the shell row carries, gated exactly as main.ts gates it.
  const usageLayout = topLayoutForCommand("view.top-usage-spreadsheet");
  assert.equal(usageLayout && isWorkspaceTopLayoutAvailable(usageLayout, state, loadedSource), true);
  assert.equal(usageLayout && isWorkspaceTopLayoutAvailable(usageLayout, state, undefined), false);
  withWindow(memoryStorage(), () => {
    if (!usageLayout) assert.fail("the usage command must resolve to a layout");
    storeWorkspaceTopLayout(state, usageLayout);
    assert.equal(readWorkspaceTopLayout(state, loadedSource), "activity-usage-spreadsheet");
  });
});

// --------------------------------------------------------------------------- Page Setup printing
test("the top spreadsheet carries the Page Setup print mark for the surface", () => {
  const storage = memoryStorage({ [TOP_LAYOUT_KEY]: "activity-usage-spreadsheet" });
  const state = seededState();
  const on = renderTop(state, { activityUsage: loadedSource, pageSetup: { options: { print: { spreadsheet: true } } } }, storage);
  assert.doesNotMatch(topPane(on).slice(0, 260), /data-print-include="off"/);
  const off = renderTop(state, { activityUsage: loadedSource, pageSetup: { options: { print: { spreadsheet: false } } } }, storage);
  // The same mark the bottom usage surface obeys (CB-31) keeps this half off the sheet when unticked.
  assert.match(off.slice(off.indexOf('id="cp-usage-top"'), off.indexOf('id="cp-usage-top"') + 260), /data-print-include="off"/);
});
