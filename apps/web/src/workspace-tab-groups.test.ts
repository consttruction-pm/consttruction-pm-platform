import assert from "node:assert/strict";
import test from "node:test";

import type { WorkspaceMenuKey } from "./workspace-model.js";
import {
  DEFAULT_TAB_GROUP_SPLIT,
  MAX_TAB_GROUP_SPLIT,
  MIN_TAB_GROUP_SPLIT,
  activateTabGroupWindow,
  addWindowToTabGroups,
  createTabGroupArrangement,
  decodeTabGroupArrangement,
  dropTabIntoBand,
  dropTargetForTab,
  encodeTabGroupArrangement,
  evenSplit,
  flattenTabGroupWindows,
  isTabGroupTiled,
  locateTabGroupWindow,
  mergeAllTabGroups,
  moveTabGroupWindow,
  pairSplitPercent,
  readTabGroupArrangement,
  rememberTabGroupArrangement,
  resizeTabGroupSplit,
  stepTabGroupSplit,
  syncTabGroupArrangement,
  tabGroupShowsStrip,
  tabGroupSplitPercent,
  tabGroupTiling,
  tileHorizontally,
  tileVertically,
  type TabGroupArrangement,
} from "./workspace-tab-groups.js";

type Keys = readonly WorkspaceMenuKey[];

/** All 21 surfaces the build can render, straight from workspace-model.ts:86-107. */
const ALL_KEYS: WorkspaceMenuKey[] = ["project", "wbs", "schedule", "progress", "resources", "assignments", "roles",
  "calendars", "cost", "expenses", "documents", "reports", "tracking", "issues", "risks", "thresholds", "control",
  "settings", "administration", "exchange", "backup"];

function untiled(windows: Keys, active: WorkspaceMenuKey | null = windows[0] ?? null): TabGroupArrangement {
  return createTabGroupArrangement(windows, active);
}

/**
 * The facts Help states about a tiled workspace, checked after every operation: one tab in at most one group
 * (pages.txt:1725-1726), no empty group left behind, and size arrays that still describe the regions they
 * belong to. Written as a helper so a regression fails on the operation that caused it.
 */
function assertArrangement(arrangement: TabGroupArrangement, windows: Keys): void {
  const seen = new Set<WorkspaceMenuKey>();
  for (const band of arrangement.bands) {
    assert.ok(band.groups.length > 0, "a band never survives without a group");
    assert.equal(arrangement.widths[band.id]?.length, band.groups.length, "widths match the band's groups");
    assert.ok(
      Math.abs((arrangement.widths[band.id] ?? []).reduce((s, w) => s + w, 0) - 100) < 0.05,
      `band ${band.id} widths sum to 100: ${JSON.stringify(arrangement.widths[band.id])}`,
    );
    for (const group of band.groups) {
      assert.ok(group.windows.length > 0, "a group never survives without a tab");
      assert.ok(group.windows.includes(group.active as WorkspaceMenuKey), "a group's active tab is one of its own");
      for (const key of group.windows) {
        assert.ok(!seen.has(key), `tab ${key} appears in more than one group`);
        seen.add(key);
      }
    }
  }
  assert.equal(arrangement.heights.length, arrangement.bands.length, "heights match the band count");
  assert.ok(Math.abs(arrangement.heights.reduce((s, h) => s + h, 0) - 100) < 0.05, "heights sum to 100");
  assert.deepEqual(
    [...flattenTabGroupWindows(arrangement)].sort(),
    [...new Set(windows)].sort(),
    "every open window lives in the arrangement exactly once",
  );
}

function columnsOf(arrangement: TabGroupArrangement): string[][][] {
  return arrangement.bands.map((band) => band.groups.map((group) => [...group.windows]));
}

function tiled(): { arrangement: TabGroupArrangement; windows: Keys } {
  const windows: Keys = ["schedule", "wbs", "project", "resources"];
  const result = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(result.ok);
  return { arrangement: result.arrangement, windows };
}

function fakeStore(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (key: string) => (data.has(key) ? (data.get(key) as string) : null),
    setItem: (key: string, value: string) => { data.set(key, value); },
    removeItem: (key: string) => { data.delete(key); },
  };
}

/* --------------------------------------------------------- the untiled default */

test("an untouched workspace is one band holding every open tab in the host's order", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const arrangement = untiled(windows, "wbs");
  assert.equal(arrangement.bands.length, 1);
  assert.equal(arrangement.bands[0].groups.length, 1);
  assert.deepEqual(arrangement.bands[0].groups[0].windows, [...windows]);
  assert.equal(arrangement.bands[0].groups[0].active, "wbs");
  assert.equal(isTabGroupTiled(arrangement), false);
  assertArrangement(arrangement, windows);
});

test("a group with one tab shows only the active tab title bar, and two tabs bring the strip back", () => {
  // pages.txt:1730-1732 "only the active tab title bar appears, not a tab, when only one tab is open".
  assert.equal(tabGroupShowsStrip(untiled(["schedule"], "schedule").bands[0].groups[0]), false);
  const pair = untiled(["schedule", "wbs"], "wbs");
  assert.equal(tabGroupShowsStrip(pair.bands[0].groups[0]), true);
  assert.equal(pair.bands[0].groups[0].active, "wbs", "the title bar names the currently active tab");
});

/* ------------------------------------------------------------ New Horizontal */

test("New Horizontal Tab Group puts the moved tab in a last band, below every existing group", () => {
  // pages.txt:1738-1740: "a new tab group at the bottom of the screen ... the last group on the bottom".
  const { arrangement, windows } = tiled();
  assert.equal(arrangement.bands.length, 2);
  assert.deepEqual(columnsOf(arrangement), [[["wbs", "project", "resources"]], [["schedule"]]]);
  assert.deepEqual(arrangement.heights, [50, 50], "the new band starts the size of the band it came from");
  assertArrangement(arrangement, windows);
});

test("a second horizontal tiling appends below the first, so stacked groups read top to bottom", () => {
  const first = tiled();
  const second = tileHorizontally(first.arrangement, "wbs", first.windows);
  assert.ok(second.ok);
  assert.equal(second.arrangement.bands.length, 3);
  assert.deepEqual(columnsOf(second.arrangement), [[["project", "resources"]], [["schedule"]], [["wbs"]]]);
  assert.deepEqual(
    second.arrangement.bands.map((band) => band.id),
    ["band-1", "band-2", "band-3"],
    "a new band is named after the ones already there, not reused",
  );
  assertArrangement(second.arrangement, first.windows);
});

test("tiling refuses the last movable tab and a tab that is not open", () => {
  const alone = tileHorizontally(untiled(["schedule"], "schedule"), "schedule", ["schedule"]);
  assert.deepEqual(alone, { ok: false, reason: "TAB_GROUP_LAST_WINDOW" });
  const { arrangement, windows } = tiled();
  assert.deepEqual(tileHorizontally(arrangement, "reports", windows), { ok: false, reason: "TAB_GROUP_NOT_OPEN" });
  assert.deepEqual(tileVertically(arrangement, "reports", windows), { ok: false, reason: "TAB_GROUP_NOT_OPEN" });
  // The refusal returns no arrangement at all, so a dead command cannot repaint the workspace.
  assertArrangement(arrangement, windows);
});

/* -------------------------------------------------------------- New Vertical */

test("New Vertical Tab Group appends the moved tab at the trailing edge of its own band", () => {
  // pages.txt:1753-1755: "at the side of the screen ... the last group on the outer-most side".
  const windows: Keys = ["schedule", "wbs", "project"];
  const result = tileVertically(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(result.ok);
  assert.equal(result.arrangement.bands.length, 1, "a vertical tiling adds no band");
  assert.deepEqual(columnsOf(result.arrangement), [[["wbs", "project"], ["schedule"]]]);
  assert.deepEqual(result.arrangement.widths["band-1"], [50, 50]);
  assertArrangement(result.arrangement, windows);
});

test("horizontal then vertical tiling keeps an L-shaped arrangement, one group per band edge", () => {
  const windows: Keys = ["schedule", "wbs", "project", "resources"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  const side = tileVertically(bottom.arrangement, "wbs", windows);
  assert.ok(side.ok);
  assert.deepEqual(columnsOf(side.arrangement), [[["project", "resources"], ["wbs"]], [["schedule"]]]);
  assert.equal(side.arrangement.bands[0].groups[1].id, "group-3", "ids keep counting up across bands");
  assertArrangement(side.arrangement, windows);
});

/* ------------------------------------------------------- unlimited tabs, once */

test("one group holds every tab the user opens and no tab ever lands in two groups", () => {
  // pages.txt:1724-1726: "as many window tabs as necessary ... not ... the same window tab in more than one".
  const arrangement = untiled(ALL_KEYS, "schedule");
  assert.equal(arrangement.bands[0].groups[0].windows.length, ALL_KEYS.length);
  assert.equal(tabGroupShowsStrip(arrangement.bands[0].groups[0]), true);
  assertArrangement(arrangement, ALL_KEYS);

  const side = tileVertically(arrangement, "wbs", ALL_KEYS);
  assert.ok(side.ok);
  const band = side.arrangement.bands[0];
  // Drag the tab back into the group that already had it: it moves, it does not copy.
  const moved = moveTabGroupWindow(side.arrangement, "wbs", { bandId: band.id, groupId: band.groups[0].id, index: 1 });
  assert.ok(moved.ok);
  assert.equal(flattenTabGroupWindows(moved.arrangement).filter((k) => k === "wbs").length, 1);
  assert.equal(moved.arrangement.bands[0].groups.length, 1, "the group the tab left was empty, so it is gone");
  assert.equal(moved.arrangement.bands[0].groups[0].windows[1], "wbs", "the drop index is honoured");
  assertArrangement(moved.arrangement, ALL_KEYS);
});

/* ------------------------------------------------------------------- merge */

test("Merge all Tab Groups returns one group holding every open tab in visual order", () => {
  // pages.txt:1762-1763: "remove all tab groupings and display all open tabs in one tab group".
  const { arrangement, windows } = tiled();
  const merged = mergeAllTabGroups(arrangement, "schedule");
  assert.deepEqual(columnsOf(merged), [[["wbs", "project", "resources", "schedule"]]]);
  assert.equal(merged.bands[0].groups[0].active, "schedule");
  assert.deepEqual(merged.heights, [100]);
  assert.equal(isTabGroupTiled(merged), false);
  assertArrangement(merged, windows);
  // Merging a workspace that was never tiled is a no-op shape, so the menu item can never corrupt it.
  assert.deepEqual(columnsOf(mergeAllTabGroups(untiled(windows, "schedule"), "schedule")),
    [[["schedule", "wbs", "project", "resources"]]]);
});

/* ------------------------------------------------ drag into an existing group */

test("dragging a tab into an existing group moves it and retires the group it emptied", () => {
  const windows: Keys = ["schedule", "wbs", "project", "resources"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  const band = bottom.arrangement.bands[0];
  const moved = moveTabGroupWindow(bottom.arrangement, "wbs", { bandId: band.id, groupId: band.groups[0].id, index: 0 });
  assert.ok(moved.ok);
  assert.deepEqual(columnsOf(moved.arrangement), [[["wbs", "project", "resources"]], [["schedule"]]]);
  assertArrangement(moved.arrangement, windows);
  // Dragging schedule back leaves its band empty, which must disappear rather than paint a blank row.
  const back = moveTabGroupWindow(moved.arrangement, "schedule", {
    bandId: moved.arrangement.bands[0].id,
    groupId: moved.arrangement.bands[0].groups[0].id,
    index: 3,
  });
  assert.ok(back.ok);
  assert.equal(back.arrangement.bands.length, 1);
  assert.deepEqual(flattenTabGroupWindows(back.arrangement), ["wbs", "project", "resources", "schedule"]);
  assertArrangement(back.arrangement, windows);
  // A target that does not exist changes nothing.
  assert.deepEqual(moveTabGroupWindow(moved.arrangement, "schedule", { bandId: "band-9", groupId: "group-9" }),
    { ok: false, reason: "TAB_GROUP_NOT_OPEN" });
});

test("dropTabIntoBand takes the column form inside a band and the band form for a band that is not there", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const intoOwnBand = dropTabIntoBand(untiled(windows, "schedule"), "schedule", "band-1");
  assert.ok(intoOwnBand.ok);
  assert.deepEqual(columnsOf(intoOwnBand.arrangement), [[["wbs", "project"], ["schedule"]]]);
  const unknownBand = dropTabIntoBand(untiled(windows, "schedule"), "schedule", "band-9");
  assert.ok(unknownBand.ok);
  assert.equal(unknownBand.arrangement.bands.length, 2, "a band that is not there is a request for a new one");
  assertArrangement(intoOwnBand.arrangement, windows);
  assertArrangement(unknownBand.arrangement, windows);
});

/* --------------------------------------------------------------- splitters */

test("the horizontal splitter divides only the pair it sits between, and clamps at the bounds", () => {
  // pages.txt:1766-1768: "Drag the horizontal splitter bar to increase or decrease the size of the top and
  // bottom tab groups; drag the vertical splitter bar ... the left and right tab groups."
  const { arrangement, windows } = tiled();
  assert.deepEqual(arrangement.heights, [50, 50]);
  assert.deepEqual(resizeTabGroupSplit(arrangement, { kind: "row", gap: 0 }, 80).heights, [80, 20]);
  assert.deepEqual(resizeTabGroupSplit(arrangement, { kind: "row", gap: 0 }, 140).heights,
    [MAX_TAB_GROUP_SPLIT, 100 - MAX_TAB_GROUP_SPLIT]);
  assert.deepEqual(resizeTabGroupSplit(arrangement, { kind: "row", gap: 0 }, -40).heights,
    [MIN_TAB_GROUP_SPLIT, 100 - MIN_TAB_GROUP_SPLIT]);
  // A bar that is not there is ignored instead of throwing the whole workspace out of shape.
  assert.deepEqual(resizeTabGroupSplit(arrangement, { kind: "row", gap: 5 }, 70).heights, arrangement.heights);
  assertArrangement(resizeTabGroupSplit(arrangement, { kind: "row", gap: 0 }, 80), windows);

  const three = tileHorizontally(tiled().arrangement, "wbs", windows);
  assert.ok(three.ok);
  const middle = resizeTabGroupSplit(three.arrangement, { kind: "row", gap: 1 }, 70);
  assert.deepEqual(middle.heights.slice(0, 1), three.arrangement.heights.slice(0, 1),
    "the first band is not part of the second bar's pair");
  assert.ok(Math.abs(middle.heights[1] + middle.heights[2] - (three.arrangement.heights[1] + three.arrangement.heights[2])) < 0.05,
    "the pair keeps its combined share");
  assertArrangement(middle, windows);
});

test("the vertical splitter resizes one band's columns and leaves band heights alone", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const side = tileVertically(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(side.ok);
  assert.deepEqual(side.arrangement.widths["band-1"], [50, 50]);
  const widened = resizeTabGroupSplit(side.arrangement, { kind: "column", bandId: "band-1", gap: 0 }, 65);
  assert.deepEqual(widened.widths["band-1"], [65, 35]);
  assert.deepEqual(widened.heights, [100], "a vertical bar leaves the band height alone");
  assert.deepEqual(resizeTabGroupSplit(side.arrangement, { kind: "column", bandId: "band-7", gap: 0 }, 65).widths,
    side.arrangement.widths, "an unknown band has no bars");
  assertArrangement(widened, windows);
});

test("a keyboard step on a splitter bar stays inside the same bounds a drag does", () => {
  assert.equal(stepTabGroupSplit(50, 10), 60);
  assert.equal(stepTabGroupSplit(88, 10), MAX_TAB_GROUP_SPLIT);
  assert.equal(stepTabGroupSplit(11, -10), MIN_TAB_GROUP_SPLIT);
});

test("a bar announces its share of the pair it divides, not of the whole area", () => {
  // heights/widths are total-relative - they sum to 100 across the area - while the bar Help describes moves
  // only the two neighbours it sits between (:1766-1768). With two bands the two readings agree; a third band
  // is where feeding the raw total to the bar would announce a value the bar does not perform.
  assert.equal(pairSplitPercent(tiled().arrangement.heights, 0), 50, "two even bands: the pair is the whole area");

  const windows: Keys = ["schedule", "wbs", "project"];
  const three = tileHorizontally(tiled().arrangement, "wbs", windows);
  assert.ok(three.ok);
  assert.deepEqual(three.arrangement.heights, [33.34, 33.33, 33.33], "three stacked bands divide the area");
  assert.ok(Math.abs(pairSplitPercent(three.arrangement.heights, 0) - 50) < 0.05,
    "an even third is still a 50/50 pair");
  assert.equal(pairSplitPercent([50, 25, 25], 1), 50, "a narrow middle band reads 50 of its own pair, not 25");

  const widened = resizeTabGroupSplit(three.arrangement, { kind: "row", gap: 0 }, 70);
  assert.deepEqual(widened.heights, [46.67, 20, 33.33]);
  assert.ok(Math.abs(pairSplitPercent(widened.heights, 0) - 70) < 0.05,
    "the percent the bar was dragged to is the percent it reads back");
  assert.ok(widened.heights[0] < 60, "the area share it paints is a different number");
  assert.ok(Math.abs(pairSplitPercent(widened.heights, 1) - 37.5) < 0.05,
    "the next bar follows because the two bars share a band, so the render recomputes instead of storing one");
  // A keyboard Home, or any sync that writes the announced value back, must land exactly where it was.
  assert.deepEqual(resizeTabGroupSplit(widened, { kind: "row", gap: 0 }, pairSplitPercent(widened.heights, 0)).heights,
    widened.heights);
  // A missing or collapsed bar answers the middle instead of NaN, so a zero-height band cannot poison the paint.
  assert.equal(pairSplitPercent([100], 1), DEFAULT_TAB_GROUP_SPLIT);
  assert.equal(pairSplitPercent([0, 0, 100], 0), DEFAULT_TAB_GROUP_SPLIT);
});

/* --------------------------------------------------- drag-to-tile outlines */

const AREA = { x: 0, y: 0, width: 1000, height: 800 };
const TOP = { x: 0, y: 0, width: 1000, height: 400 };
const BOTTOM = { x: 0, y: 400, width: 1000, height: 400 };
const GROUPS = [
  { bandId: "band-1", groupId: "group-1", rect: TOP },
  { bandId: "band-2", groupId: "group-2", rect: BOTTOM },
];

test("a drag near the bottom edge forms a new band, one near the trailing edge a new column", () => {
  assert.deepEqual(dropTargetForTab({ point: { x: 500, y: 660 }, area: AREA, groups: GROUPS }), { kind: "new-band" });
  assert.deepEqual(dropTargetForTab({ point: { x: 900, y: 200 }, area: AREA, groups: GROUPS }), { kind: "new-column" });
  // A right-to-left document mirrors the outer-most side onto the left edge.
  assert.deepEqual(dropTargetForTab({ point: { x: 100, y: 200 }, area: AREA, groups: GROUPS, rtl: true }),
    { kind: "new-column" });
  assert.deepEqual(dropTargetForTab({ point: { x: 100, y: 200 }, area: AREA, groups: GROUPS }),
    { kind: "merge-into", bandId: "band-1", groupId: "group-1" });
  assert.deepEqual(dropTargetForTab({ point: { x: 500, y: 300 }, area: AREA, groups: GROUPS }),
    { kind: "merge-into", bandId: "band-1", groupId: "group-1" });
  assert.deepEqual(dropTargetForTab({ point: { x: 500, y: 500 }, area: AREA, groups: GROUPS }),
    { kind: "merge-into", bandId: "band-2", groupId: "group-2" });
  assert.deepEqual(dropTargetForTab({ point: { x: 1200, y: 200 }, area: AREA, groups: GROUPS }), { kind: "none" });
});

test("the edge bands scale down so a drop zone stays reachable on a narrow area", () => {
  const narrow = { x: 0, y: 0, width: 120, height: 160 };
  const groups = [{ bandId: "band-1", groupId: "group-1", rect: narrow }];
  assert.deepEqual(dropTargetForTab({ point: { x: 116, y: 80 }, area: narrow, groups }), { kind: "new-column" });
  assert.deepEqual(dropTargetForTab({ point: { x: 60, y: 155 }, area: narrow, groups }), { kind: "new-band" });
  assert.deepEqual(dropTargetForTab({ point: { x: 60, y: 80 }, area: narrow, groups }),
    { kind: "merge-into", bandId: "band-1", groupId: "group-1" });
});

/* ------------------------------------------------------------- open / close */

test("opening a window joins the group on screen; closing one prunes what it leaves empty", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  const opened = addWindowToTabGroups(bottom.arrangement, "documents", "wbs");
  assert.deepEqual(columnsOf(opened), [[["wbs", "project", "documents"]], [["schedule"]]], "the active group receives it");
  assertArrangement(opened, [...windows, "documents"]);
  // Opening the same tab again must not put it in a second group.
  assert.deepEqual(columnsOf(addWindowToTabGroups(opened, "documents", "schedule")), columnsOf(opened));

  const synced = syncTabGroupArrangement(opened, ["wbs", "project", "documents"], "schedule");
  assert.deepEqual(columnsOf(synced), [[["wbs", "project", "documents"]]]);
  assert.equal(synced.bands.length, 1, "the band that only held the closed tab is gone");
  assertArrangement(synced, ["wbs", "project", "documents"]);
});

test("a group re-picks its title-bar tab when that tab closes", () => {
  const windows: Keys = ["schedule", "wbs", "project", "resources"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  assert.equal(bottom.arrangement.bands[0].groups[0].active, "wbs");
  const closed = syncTabGroupArrangement(bottom.arrangement, ["schedule", "project", "resources"], "schedule");
  assert.deepEqual(columnsOf(closed), [[["project", "resources"]], [["schedule"]]]);
  assert.equal(closed.bands[0].groups[0].active, "project", "the group falls back to its own first tab");
  assert.equal(closed.bands[1].groups[0].active, "schedule", "and a group that keeps its tab keeps its title bar");
  assertArrangement(closed, ["schedule", "project", "resources"]);
});

test("an arrangement emptied by closes falls back to one group over what is left", () => {
  const windows: Keys = ["schedule", "wbs"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  const synced = syncTabGroupArrangement(bottom.arrangement, ["wbs"], "wbs");
  assert.deepEqual(columnsOf(synced), [[["wbs"]]]);
  assertArrangement(synced, ["wbs"]);
});

/* ------------------------------------------------------------------ survives */

test("a tiled workspace survives a reload: the stored row rebuilds the same bands, groups and sizes", () => {
  const store = fakeStore();
  const windows: Keys = ["schedule", "wbs", "project", "resources"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  const side = tileVertically(bottom.arrangement, "wbs", windows);
  assert.ok(side.ok);

  rememberTabGroupArrangement("project-1", side.arrangement, windows, "schedule", store);
  const raw = store.data.get("cubi:workspace-tab-groups:project-1");
  assert.ok(raw, "the arrangement is written under the project's own key");
  const revived = readTabGroupArrangement("project-1", windows, "schedule", store);
  assert.deepEqual(columnsOf(revived), columnsOf(side.arrangement));
  assert.deepEqual(revived.heights, side.arrangement.heights);
  assert.deepEqual(Object.keys(revived.widths).sort(), Object.keys(side.arrangement.widths).sort());
  assert.deepEqual(revived.widths, side.arrangement.widths);
  assertArrangement(revived, windows);

  // Two project tabs keep two arrangements, the same way the open-window set does (:181-183 of windows.ts).
  rememberTabGroupArrangement("project-2", untiled(["schedule", "wbs"], "schedule"), ["schedule", "wbs"], "schedule", store);
  assert.equal(store.data.has("cubi:workspace-tab-groups:project-2"), false, "an untiled workspace stores nothing");
  assert.equal(readTabGroupArrangement("project-2", ["schedule", "wbs"], "schedule", store).bands.length, 1);
  assert.equal(store.data.get("cubi:workspace-tab-groups:project-1"), raw, "the other project's row is untouched");
});

test("merging away the tiling clears the stored row instead of storing a one-group arrangement", () => {
  const store = fakeStore();
  const windows: Keys = ["schedule", "wbs", "project"];
  const bottom = tileHorizontally(untiled(windows, "schedule"), "schedule", windows);
  assert.ok(bottom.ok);
  rememberTabGroupArrangement("p", bottom.arrangement, windows, "schedule", store);
  assert.ok(store.data.has("cubi:workspace-tab-groups:p"));
  rememberTabGroupArrangement("p", mergeAllTabGroups(bottom.arrangement, "schedule"), windows, "schedule", store);
  assert.equal(store.data.has("cubi:workspace-tab-groups:p"), false);
  assert.equal(readTabGroupArrangement("p", windows, "schedule", store).bands.length, 1);
});

/* ------------------------------------------------- a stale blob is not trusted */

test("a stored row that names windows this build cannot render, or repeats a tab, is repaired on read", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const hostile = JSON.stringify({
    v: 1,
    bands: [
      { id: "band-1", groups: [{ id: "group-1", windows: ["schedule", "not-a-window", "schedule"], active: "ghost" }] },
      { id: "band-1", groups: [{ id: "group-1", windows: ["wbs"], active: "wbs" }] },
      { id: "band-3", groups: [{ id: "group-3", windows: ["project", "schedule"], active: "project" }] },
      { id: "band-4", groups: [{ id: "group-4", windows: ["nonsense"], active: "nonsense" }] },
    ],
    heights: [10, "x", -5, 7],
    widths: { "band-1": [3], "band-3": [] },
  });
  const decoded = decodeTabGroupArrangement(hostile, windows);
  assert.ok(decoded);
  const synced = syncTabGroupArrangement(decoded, windows, "schedule");
  assertArrangement(synced, windows);
  assert.equal(synced.bands.length, 3, "the band whose only tab does not exist is gone");
  assert.equal(new Set(synced.bands.map((band) => band.id)).size, 3, "colliding ids are re-issued");
  assert.equal(new Set(flattenTabGroupWindows(synced)).size, 3, "schedule is kept by the first group that named it");
  assert.equal(flattenTabGroupWindows(synced).filter((k) => k === "schedule").length, 1);
  for (const junk of ["", null, "not json", "[]", "{}", '"band-1"', "3", '{"bands":[]}']) {
    assert.equal(decodeTabGroupArrangement(junk as string | null, windows), null, `${junk} is not an arrangement`);
  }
  assert.equal(readTabGroupArrangement("p", windows, "wbs", fakeStore()).bands.length, 1, "no row means untiled");
  assert.equal(readTabGroupArrangement("p", windows, "wbs", fakeStore({ "cubi:workspace-tab-groups:p": "not json" })).bands.length, 1);
});

test("an arrangement whose stored sizes do not add up is rescaled, not rejected", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const stored = JSON.stringify({
    v: 1,
    bands: [
      { id: "b1", groups: [{ id: "g1", windows: ["schedule"], active: "schedule" }, { id: "g2", windows: ["wbs"], active: "wbs" }] },
      { id: "b2", groups: [{ id: "g3", windows: ["project"], active: "project" }] },
    ],
    heights: [300, 100],
    widths: { b1: [25, 75], b2: [900] },
  });
  const decoded = decodeTabGroupArrangement(stored, windows);
  assert.ok(decoded);
  assert.deepEqual(decoded.heights, [75, 25], "the ratio between the bands is what survives");
  assert.deepEqual(decoded.widths.b1, [25, 75]);
  assert.deepEqual(decoded.widths.b2, [100], "one column fills its band however the blob numbered it");
  assertArrangement(syncTabGroupArrangement(decoded, windows, "schedule"), windows);
});

/* ---------------------------------------------------------------- non-vacuity */

test("the invariant checker really rejects a duplicated tab, a lost tab and a size array out of step", () => {
  const windows: Keys = ["schedule", "wbs", "project"];
  const good = untiled(windows, "schedule");
  assert.doesNotThrow(() => assertArrangement(good, windows));

  const duplicated: TabGroupArrangement = JSON.parse(JSON.stringify(good));
  duplicated.bands[0].groups.push({ id: "group-2", windows: ["schedule"], active: "schedule" });
  duplicated.widths["band-1"] = [50, 50];
  assert.throws(() => assertArrangement(duplicated, windows), /more than one group/);

  const lost: TabGroupArrangement = JSON.parse(JSON.stringify(good));
  lost.bands[0].groups[0].windows = ["schedule", "wbs"];
  assert.throws(() => assertArrangement(lost, windows), /exactly once/);

  const misaligned: TabGroupArrangement = JSON.parse(JSON.stringify(good));
  misaligned.heights = [40, 60];
  assert.throws(() => assertArrangement(misaligned, windows), /heights match the band count/);

  const collapsed: TabGroupArrangement = JSON.parse(JSON.stringify(good));
  collapsed.widths["band-1"] = [70, 30];
  assert.throws(() => assertArrangement(collapsed, windows), /widths match the band's groups/);
});

test("encode and decode are exact inverses, and evenSplit really divides 100", () => {
  const { arrangement } = tiled();
  const back = decodeTabGroupArrangement(encodeTabGroupArrangement(arrangement), flattenTabGroupWindows(arrangement));
  assert.deepEqual(back, arrangement);
  assert.deepEqual(evenSplit(1), [100]);
  assert.deepEqual(evenSplit(3), [33.34, 33.33, 33.33]);
  assert.equal(evenSplit(7).reduce((s, h) => s + h, 0).toFixed(2), "100.00");
  assert.deepEqual(evenSplit(0), [100], "a zero-count request still describes one region");
});

test("locating a tab reports the band and group that hold it", () => {
  const { arrangement } = tiled();
  assert.deepEqual(locateTabGroupWindow(arrangement, "schedule"), { bandId: "band-2", groupId: "group-2", bandIndex: 1, groupIndex: 0 });
  assert.deepEqual(locateTabGroupWindow(arrangement, "project"), { bandId: "band-1", groupId: "group-1", bandIndex: 0, groupIndex: 0 });
  assert.equal(locateTabGroupWindow(arrangement, "reports"), null);
});

/* --------------------------------------------------- which group shows which tab */

test("clicking a tab changes only its own group's active tab", () => {
  const { arrangement, windows } = tiled();
  const before = arrangement.bands[1].groups[0].active;
  const next = activateTabGroupWindow(arrangement, "project");
  assert.equal(next.bands[0].groups[0].active, "project", "the clicked group follows the tab (:1726-1731)");
  assert.equal(next.bands[1].groups[0].active, before, "the other group keeps what it was showing");
  assert.notEqual(next, arrangement, "the arrangement is replaced, not mutated");
  assert.equal(activateTabGroupWindow(arrangement, "reports"), arrangement, "a tab no group holds changes nothing");
  assertArrangement(next, windows);
});

test("the arrangement reports the tiling Help asked for, and both shapes at once as mixed", () => {
  const stacked = tiled();
  assert.equal(tabGroupTiling(stacked.arrangement), "horizontal", "bands stacked top and bottom (:1723)");
  assert.equal(tabGroupTiling(untiled(stacked.windows)), "horizontal", "an untiled arrangement is not yet a tiling");

  const side: Keys = ["schedule", "wbs", "project"];
  const divided = tileVertically(untiled(side, "schedule"), "schedule", side);
  assert.ok(divided.ok);
  assert.equal(tabGroupTiling(divided.arrangement), "vertical", "groups side by side inside one band (:1724)");

  const both = tileVertically(stacked.arrangement, "wbs", stacked.windows);
  assert.ok(both.ok);
  assert.equal(tabGroupTiling(both.arrangement), "mixed", "step 2 then step 3 of the procedure (:1744-1745)");
});

test("a splitter bar measures the pair it divides and flips its axis in a right-to-left workspace", () => {
  const rect = { x: 0, y: 0, width: 200, height: 100 };
  assert.equal(tabGroupSplitPercent({ orientation: "row", rect, point: { x: 10, y: 25 } }), 25);
  assert.equal(tabGroupSplitPercent({ orientation: "column", rect, point: { x: 50, y: 10 } }), 25);
  assert.equal(tabGroupSplitPercent({ orientation: "column", rect, point: { x: 50, y: 10 }, rtl: true }), 75,
    "the outer-most side is the left edge in Persian (:1753-1755)");
  // A collapsed pair divides nothing; the bar answers with the middle rather than NaN, so a zero-height band
  // cannot poison the live paint mid-drag.
  assert.equal(tabGroupSplitPercent({ orientation: "row", rect: { ...rect, height: 0 }, point: { x: 0, y: 0 } }), DEFAULT_TAB_GROUP_SPLIT);
  assert.equal(tabGroupSplitPercent({ orientation: "column", rect: { ...rect, width: 0 }, point: { x: 0, y: 0 } }), DEFAULT_TAB_GROUP_SPLIT);
  // Unclamped on purpose: a pointer can leave the pair while the button is still held down.
  assert.equal(tabGroupSplitPercent({ orientation: "row", rect, point: { x: 0, y: 130 } }), 130);
});

