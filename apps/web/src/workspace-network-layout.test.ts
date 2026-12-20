import assert from "node:assert/strict";
import test from "node:test";

import { AutoReorgController } from "./workspace-auto-reorg.js";
import { createWorkspaceState, withActivities, withRelationships } from "./workspace-model.js";
import {
  buildActivityNetwork,
  layoutActivityNetwork,
  renderActivityNetwork,
} from "./workspace-network.js";
import {
  NETWORK_OPTIONS_DEFAULTS,
  NETWORK_OPTIONS_STORAGE_PREFIX,
  NETWORK_POSITIONS_STORAGE_PREFIX,
  NETWORK_SPACING_MAX,
  NETWORK_SPACING_MIN,
  clampNetworkSpacing,
  networkOptionsStorageKey,
  networkPositionsStorageKey,
  normalizeNetworkOptions,
  normalizeNetworkPositions,
  movedNetworkPosition,
  readNetworkOptions,
  readNetworkPositions,
  releaseNetworkHold,
  renderNetworkOptionsDialog,
  resolveNetworkPositions,
  storeNetworkOptions,
  storeNetworkPositions,
} from "./workspace-network-options.js";
import { renderMainWorkspace, workspaceMenuItems, type WorkspaceContextTarget } from "./workspace-view.js";
import { getDesktopMenus, type DesktopShellCapabilities, type DesktopShellState } from "./workspace-desktop-shell.js";

type Container = {
  innerHTML: string;
  querySelectorAll: () => HTMLElement[];
  addEventListener?: (type: string, listener: (event: Event) => void) => void;
};

const CONTEXT = { tenant_id: "tenant-1", project_id: "project-1" };

function memoryStorage() {
  const rows = new Map<string, string>();
  return {
    rows,
    getItem: (key: string) => rows.get(key) ?? null,
    setItem: (key: string, value: string) => {
      rows.set(key, value);
    },
  };
}

function activity(id: string, name: string, progressPercent = 0) {
  return {
    id,
    wbsId: "W-1",
    code: id,
    name,
    cells: {},
    gantt: {
      start: "2026-10-01",
      finish: "2026-10-02",
      progressPercent,
      critical: false,
    },
  };
}

function relationship(id: string, predecessorId: string, successorId: string, type: "FS" | "SS" = "FS", lagValue = "0") {
  return {
    id,
    predecessorId,
    successorId,
    type,
    lagValue,
    lagUnit: "working-day",
    recordRevision: 1,
  };
}

test("network options default to Help's layout and normalize loosely", () => {
  assert.deepEqual(NETWORK_OPTIONS_DEFAULTS, {
    organize: "top",
    adjustToShowAllRelationships: false,
    alwaysZoomToBestFit: false,
    showProgress: true,
    verticalSpacing: 1,
    horizontalSpacing: 1,
    order: "longest-top",
    boxTemplate: {
      preset: "default",
      fields: [
        { field: "id", width: 150, height: 18 },
        { field: "name", width: 170, height: 18 },
      ],
      totalWidth: 190,
      fontFamily: "ui-monospace",
      backColor: null,
      boxColor: null,
    },
  });
  assert.deepEqual(normalizeNetworkOptions(null), NETWORK_OPTIONS_DEFAULTS);
  assert.deepEqual(normalizeNetworkOptions("nope"), NETWORK_OPTIONS_DEFAULTS);
  assert.deepEqual(
    normalizeNetworkOptions({
      organize: "centered",
      adjustToShowAllRelationships: true,
      alwaysZoomToBestFit: true,
      showProgress: false,
      verticalSpacing: 9,
      horizontalSpacing: 0.1,
      order: "shortest-top",
    }),
    {
      organize: "centered",
      adjustToShowAllRelationships: true,
      alwaysZoomToBestFit: true,
      showProgress: false,
      verticalSpacing: NETWORK_SPACING_MAX,
      horizontalSpacing: NETWORK_SPACING_MIN,
      order: "shortest-top",
      boxTemplate: NETWORK_OPTIONS_DEFAULTS.boxTemplate,
    },
  );
  assert.equal(clampNetworkSpacing(Number.NaN), 1);
  assert.equal(clampNetworkSpacing(1.26), 1.25);
  assert.equal(clampNetworkSpacing("2.5"), 2.5);
  assert.deepEqual(normalizeNetworkOptions({ organize: "sideways", order: "random", showProgress: "yes" }), {
    ...NETWORK_OPTIONS_DEFAULTS,
    showProgress: true,
  });
});

test("network options and positioned boxes round-trip per project and window", () => {
  const storage = memoryStorage();
  assert.equal(
    networkOptionsStorageKey(CONTEXT, "schedule"),
    `${NETWORK_OPTIONS_STORAGE_PREFIX}:tenant-1:project-1:schedule`,
  );
  assert.equal(
    networkPositionsStorageKey(CONTEXT, "schedule"),
    `${NETWORK_POSITIONS_STORAGE_PREFIX}:tenant-1:project-1:schedule`,
  );
  assert.deepEqual(readNetworkOptions(storage, CONTEXT), NETWORK_OPTIONS_DEFAULTS);
  const chosen = normalizeNetworkOptions({ organize: "centered", verticalSpacing: 2, order: "shortest-top" });
  assert.deepEqual(storeNetworkOptions(storage, CONTEXT, "schedule", chosen), chosen);
  assert.deepEqual(readNetworkOptions(storage, CONTEXT), chosen);
  assert.deepEqual(readNetworkOptions(storage, { ...CONTEXT, project_id: "other" }), NETWORK_OPTIONS_DEFAULTS);

  assert.deepEqual(readNetworkPositions(storage, CONTEXT), {});
  const stored = storeNetworkPositions(storage, CONTEXT, "schedule", {
    A: { x: 132, y: 44 },
    B: { x: -5, y: 12.6 },
    broken: { x: "nope", y: 1 },
  });
  assert.deepEqual(stored, { A: { x: 132, y: 44 }, B: { x: 0, y: 13 } });
  assert.deepEqual(readNetworkPositions(storage, CONTEXT), stored);

  storage.rows.set(networkOptionsStorageKey(CONTEXT), "not-json");
  storage.rows.set(networkPositionsStorageKey(CONTEXT), "[]");
  assert.deepEqual(readNetworkOptions(storage, CONTEXT), NETWORK_OPTIONS_DEFAULTS);
  assert.deepEqual(readNetworkPositions(storage, CONTEXT), {});
  assert.deepEqual(readNetworkOptions(null, CONTEXT), NETWORK_OPTIONS_DEFAULTS);
  assert.deepEqual(storeNetworkPositions(null, CONTEXT, "schedule", { A: { x: 1, y: 2 } }), { A: { x: 1, y: 2 } });
});

test("network options dialog carries every Help Ch.7 layout control", () => {
  const html = renderNetworkOptionsDialog(
    "en",
    { organize: "centered", order: "shortest-top", showProgress: false, verticalSpacing: 1.5 },
  );
  assert.match(html, /data-network-options-dialog/);
  assert.match(html, /Organization Options/);
  assert.match(html, /Organize Along the Top/);
  assert.match(html, /Organize Centered/);
  assert.match(html, /value="centered" checked/);
  assert.match(html, /Adjust to Show All Relationships/);
  assert.match(html, /Always Zoom to Best Fit After Reorganize/);
  assert.match(html, /Show Progress/);
  assert.match(html, /Vertical spacing factor/);
  assert.match(html, /Horizontal spacing factor/);
  assert.match(html, /value="1\.5"/);
  assert.match(html, /Network Order Options/);
  assert.match(html, /Longest on Top/);
  assert.match(html, /Shortest on Top/);
  assert.match(html, /value="shortest-top" checked/);
  assert.match(html, /data-network-options-apply/);
  assert.match(html, /data-network-options-ok/);
  assert.match(html, /data-network-options-cancel/);
  const fa = renderNetworkOptionsDialog("fa-IR", NETWORK_OPTIONS_DEFAULTS);
  assert.match(fa, /گزینه‌های شبکهٔ فعالیت‌ها/);
  assert.match(fa, /سازمان‌دهی در مرکز/);
});

test("layout applies Network Order Options, spacing factors and Show Progress", () => {
  // Component A→B→C has a 3-level path; D→E has a 2-level path.
  const activities = [
    activity("A", "A"), activity("B", "B"), activity("C", "C"),
    activity("D", "D"), activity("E", "E"),
  ];
  const relationships = [
    relationship("R1", "A", "B"), relationship("R2", "B", "C"),
    relationship("R3", "D", "E"),
  ];
  const model = buildActivityNetwork(activities, relationships);
  const longest = layoutActivityNetwork(model, { order: "longest-top" });
  const shortest = layoutActivityNetwork(model, { order: "shortest-top" });
  assert.ok(longest.positions.B && shortest.positions.B && longest.positions.D && shortest.positions.D);
  assert.ok(longest.positions.B.y < longest.positions.D.y, "Longest on Top puts the 3-level group above the 2-level group");
  assert.ok(shortest.positions.D.y < shortest.positions.B.y, "Shortest on Top reverses the group order");

  const defaultLayout = layoutActivityNetwork(model, NETWORK_OPTIONS_DEFAULTS);
  const wide = layoutActivityNetwork(model, { horizontalSpacing: 2 });
  const tall = layoutActivityNetwork(model, { verticalSpacing: 2 });
  assert.equal(defaultLayout.positions.B.x, 312);
  assert.equal(wide.positions.B.x, 408);
  assert.equal(wide.positions.B.y, defaultLayout.positions.B.y);
  assert.ok((tall.positions.D.y ?? 0) > (defaultLayout.positions.D.y ?? 0));

  const hiddenProgress = renderActivityNetwork([activity("A", "Kickoff", 100)], [], "en", null, 1, "", {
    options: { showProgress: false },
  });
  assert.match(hiddenProgress, /data-network-show-progress="false"/);
  assert.doesNotMatch(hiddenProgress, /cp-network-node-status/);
  const shownProgress = renderActivityNetwork([activity("A", "Kickoff", 100)], [], "en", null, 1, "", {
    options: { showProgress: true },
  });
  assert.match(shownProgress, /cp-network-node-status[^>]*>100%</);
});

test("Organize Centered aligns a box to its predecessors' centre and Adjust grows skipped-level gaps", () => {
  // A and B sit on the two rows of level 0 and both own C; Centered moves C between their centres.
  const fan = buildActivityNetwork(
    [activity("A", "A"), activity("B", "B"), activity("C", "C")],
    [relationship("R1", "A", "C"), relationship("R2", "B", "C")],
  );
  const top = layoutActivityNetwork(fan, { organize: "top" });
  const centered = layoutActivityNetwork(fan, { organize: "centered" });
  assert.equal(top.positions.C?.y, 26);
  assert.equal(top.positions.B?.y, 106);
  assert.equal(centered.positions.C?.y, 66, "the mean of the two predecessor centres (57 and 137) centres C at 97");
  assert.ok((centered.positions.C?.y ?? 0) > (top.positions.C?.y ?? 0));

  // A→B→C plus A→C skips a level; with two rows, Adjust widens the vertical gap.
  const skipped = buildActivityNetwork(
    [activity("A", "A"), activity("D", "D"), activity("B", "B"), activity("C", "C")],
    [relationship("R1", "A", "B"), relationship("R2", "B", "C"), relationship("R3", "A", "C")],
  );
  const plain = layoutActivityNetwork(skipped, { adjustToShowAllRelationships: false });
  const adjusted = layoutActivityNetwork(skipped, { adjustToShowAllRelationships: true });
  assert.ok(adjusted.height > plain.height, "a skipped-level relationship widens the row gap");
});

test("positioned boxes override the calculator and render as positioned", () => {
  const activities = [activity("A", "A"), activity("B", "B")];
  const relationships = [relationship("R1", "A", "B")];
  const model = buildActivityNetwork(activities, relationships);
  const layout = layoutActivityNetwork(model, NETWORK_OPTIONS_DEFAULTS, { B: { x: 500, y: 210 } });
  assert.equal(layout.positions.B?.x, 500);
  assert.equal(layout.positions.B?.y, 210);
  assert.equal(layout.positions.A?.x, 26);
  assert.ok(layout.width >= 500 + 190 + 26);

  const html = renderActivityNetwork(activities, relationships, "en", null, 1, "", {
    options: NETWORK_OPTIONS_DEFAULTS,
    userPositions: { B: { x: 500, y: 210 } },
  });
  assert.match(html, /data-gantt-activity-id="B"[^>]*data-network-x="500" data-network-y="210" data-network-positioned="true"/);
  assert.doesNotMatch(html, /data-gantt-activity-id="A"[^>]*data-network-positioned/);
});

test("Auto-Reorganization hold keeps boxes still until reorganize or an always-reorganize action", () => {
  const controller = new AutoReorgController();
  controller.toggle("schedule"); // switched off
  const key = "t:p:schedule";
  const computed = { A: { x: 26, y: 26 }, B: { x: 312, y: 26 } };
  const first = resolveNetworkPositions({ computed, user: {}, disabled: true, controller, key, epoch: controller.epoch });
  assert.deepEqual(first, computed);
  // Data change while the switch is off: A would move to level 1, but the held snapshot keeps it.
  const moved = { A: { x: 312, y: 26 }, B: { x: 598, y: 26 }, C: { x: 26, y: 26 } };
  const held = resolveNetworkPositions({ computed: moved, user: {}, disabled: true, controller, key, epoch: controller.epoch });
  assert.deepEqual(held.A, { x: 26, y: 26 }, "existing boxes keep their held coordinates");
  assert.deepEqual(held.B, { x: 312, y: 26 });
  assert.deepEqual(held.C, { x: 26, y: 26 }, "a new box takes the calculator's slot and is held there");
  // User positions always win over the hold.
  const overridden = resolveNetworkPositions({
    computed: moved,
    user: { A: { x: 10, y: 400 } },
    disabled: true,
    controller,
    key,
    epoch: controller.epoch,
  });
  assert.deepEqual(overridden.A, { x: 10, y: 400 });
  // An always-reorganize action advances the epoch and releases the snapshot.
  controller.reorganize("schedule");
  const released = resolveNetworkPositions({ computed: moved, user: {}, disabled: true, controller, key, epoch: controller.epoch });
  assert.deepEqual(released, moved);
  // Switching back on uses the calculator directly.
  controller.toggle("schedule");
  const enabled = resolveNetworkPositions({ computed: moved, user: {}, disabled: false, controller, key, epoch: controller.epoch });
  assert.deepEqual(enabled, moved);
  // Explicit release drops the held snapshot so the next render reorganizes while still off.
  controller.toggle("schedule");
  resolveNetworkPositions({ computed, user: {}, disabled: true, controller, key, epoch: controller.epoch });
  releaseNetworkHold(controller, key);
  const afterRelease = resolveNetworkPositions({ computed: moved, user: {}, disabled: true, controller, key, epoch: controller.epoch });
  assert.deepEqual(afterRelease, moved);
});

test("network view reads stored options, repaints positioned boxes and holds under Auto-Reorganization", () => {
  const store = new Map<string, string>();
  const previousWindow = (globalThis as { window?: unknown }).window;
  (globalThis as { window?: unknown }).window = {
    localStorage: {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
    },
  };
  try {
    const topKey = "cubi:workspace:top-layout:tenant-1:project-1:schedule";
    const optionsKey = networkOptionsStorageKey(CONTEXT);
    store.set(topKey, "activity-network");
    store.set(optionsKey, JSON.stringify({
      organize: "centered",
      order: "shortest-top",
      showProgress: false,
      horizontalSpacing: 1.5,
    }));
    let state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
    state = withActivities(state, [activity("A", "Kickoff"), activity("B", "Design")]);
    state = withRelationships(state, [relationship("R1", "A", "B")]);
    const controller = new AutoReorgController();
    const container: Container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
    renderMainWorkspace(container as unknown as HTMLElement, state, { autoReorg: controller });
    assert.match(container.innerHTML, /data-network-organize="centered"/);
    assert.match(container.innerHTML, /data-network-order="shortest-top"/);
    assert.match(container.innerHTML, /data-network-show-progress="false"/);
    assert.match(container.innerHTML, /data-network-spacing-h="1\.5"/);
    assert.match(container.innerHTML, /data-network-options-open/);
    const xOfA = (html: string): number => Number(html.match(/data-gantt-activity-id="A" data-network-x="(\d+)"/)?.[1]);
    const xBefore = xOfA(container.innerHTML);
    assert.equal(xBefore, 26);

    // Switch auto-reorganization off, then add a predecessor so the calculator would move A to level 1.
    controller.toggle("schedule");
    renderMainWorkspace(container as unknown as HTMLElement, state, { autoReorg: controller });
    let next = withActivities(state, [activity("A", "Kickoff"), activity("B", "Design"), activity("D", "Start")]);
    next = withRelationships(next, [relationship("R1", "A", "B"), relationship("R2", "D", "A")]);
    renderMainWorkspace(container as unknown as HTMLElement, next, { autoReorg: controller });
    assert.equal(xOfA(container.innerHTML), xBefore, "held while Disable Auto-Reorganization is on");
    // Help's always-reorganize action releases the hold while the switch stays off.
    controller.reorganize("schedule");
    renderMainWorkspace(container as unknown as HTMLElement, next, { autoReorg: controller });
    assert.equal(xOfA(container.innerHTML), 360, "A moves to level 1 after the release (26 + 190 + 96*1.5)");
  } finally {
    if (previousWindow === undefined) delete (globalThis as { window?: unknown }).window;
    else (globalThis as { window?: unknown }).window = previousWindow;
  }
});

test("network context menus carry Help's Reorganize rows and the options dialog", () => {
  const state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const record = { state, options: {} };
  const empty: WorkspaceContextTarget = { kind: "network-empty", anchor: {} as HTMLElement };
  const emptyItems = workspaceMenuItems(record as never, empty);
  assert.deepEqual(emptyItems.map((item) => item.command), [
    "network-reorganize",
    "network-reorganize-all",
    "network-options",
    "network-save-positions",
    "network-open-positions",
  ]);
  assert.equal(emptyItems[0]?.label, "Reorganize");
  assert.equal(emptyItems[1]?.label, "Reorganize All");
  assert.match(emptyItems[2]?.label ?? "", /Activity Network Options/);

  const activityItems = workspaceMenuItems(record as never, {
    kind: "network-activity",
    activityId: "A",
    anchor: {} as HTMLElement,
  });
  const tail = activityItems.slice(-5).map((item) => item.command);
  assert.deepEqual(tail, [
    "network-reorganize",
    "network-reorganize-all",
    "network-options",
    "network-save-positions",
    "network-open-positions",
  ]);
});

test("View shows Help's Activity Network Options row gated to the Activities window and loaded logic", () => {
  const capable: DesktopShellCapabilities = {
    canUndoLayout: true,
    canRedoLayout: true,
    hasWbs: true,
    hasSelectedActivity: true,
    hasMultiSelection: true,
    hasActivities: true,
    hasRelationships: true,
    hasAssignmentPeriods: true,
    hasMultipleWindows: true,
    canOpenFieldChooser: true,
    hasLayout: true,
    groupByWbs: true,
    canWrite: true,
    hasClipboard: true,
    canAdminister: true,
  };
  const shellState = (patch: Partial<DesktopShellState> = {}): DesktopShellState => ({
    locale: "en",
    activeWindow: "schedule",
    openWindows: ["project", "schedule"],
    capabilities: { ...capable },
    ...patch,
  });
  const optionsRow = (patch: Partial<DesktopShellState> = {}) => {
    const view = getDesktopMenus(shellState(patch)).find((menu) => menu.id === "view");
    const parent = view?.items.find((item) => item.id === "view.activity-network");
    return { parent, row: parent?.submenu?.find((item) => item.id === "view.network-options") };
  };
  const enabled = optionsRow();
  assert.equal(enabled.parent?.label.en, "Activity Network");
  assert.equal(enabled.row?.command, "view.network-options");
  assert.equal(enabled.row?.label.en, "Activity Network Options…");
  assert.equal(enabled.row?.disabledReason, undefined);
  assert.ok((optionsRow({ locale: "fa" }).row?.label.fa ?? "").includes("گزینه‌های شبکهٔ فعالیت‌ها"));
  assert.ok(optionsRow({ capabilities: { ...capable, hasRelationships: false } }).row?.disabledReason);
  assert.ok(optionsRow({ activeWindow: "project" }).row?.disabledReason);
});

test("network registry helpers keep one storage key shape", () => {
  assert.match(networkOptionsStorageKey(CONTEXT), /^cubi:workspace:network-options:v1:/);
  assert.match(networkPositionsStorageKey(CONTEXT), /^cubi:workspace:network-positions:v1:/);
});

test("a box drag converts rendered pixels through the SVG scale and clamps to the canvas origin", () => {
  assert.deepEqual(movedNetworkPosition({ x: 26, y: 26 }, 150, 75, 1.5), { x: 126, y: 76 });
  assert.deepEqual(movedNetworkPosition({ x: 10, y: 10 }, -500, -500, 1), { x: 0, y: 0 });
  assert.deepEqual(movedNetworkPosition({ x: 26, y: 26 }, 12, 0, 0), { x: 38, y: 26 }, "a missing scale falls back to 1");
});
