import assert from "node:assert/strict";
import test from "node:test";

import { renderMainWorkspace } from "./workspace-view.js";
import type { WorkspaceMenuKey } from "./workspace-model.js";
import { createWorkspaceState } from "./workspace-model.js";
import {
  activateTabGroupWindow,
  createTabGroupArrangement,
  tileHorizontally,
  tileVertically,
  type TabGroupArrangement,
} from "./workspace-tab-groups.js";

/**
 * WS-011 — the painted half of the tiling plane. `workspace-tab-groups.test.ts` proves what an arrangement
 * may contain; these tests prove the workspace renders what Help v26 "Tile windows horizontally or
 * vertically" (engineering pages.txt:1718-1769) says a tiled window area looks like, and that a group's pane
 * hosts the real window rather than a picture of it.
 */

type RenderContainer = {
  innerHTML: string;
  querySelectorAll: () => HTMLElement[];
};

function paint(
  arrangement: TabGroupArrangement | null,
  windows: WorkspaceMenuKey[],
  locale: "en" | "fa" = "en",
  active: WorkspaceMenuKey = windows[0],
): string {
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, locale),
    activeMenu: active,
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    openWindows: windows,
    tabGroups: arrangement,
  });
  return container.innerHTML;
}

function horizontalFixture(): { arrangement: TabGroupArrangement; windows: WorkspaceMenuKey[] } {
  const windows: WorkspaceMenuKey[] = ["schedule", "wbs", "project"];
  const result = tileHorizontally(createTabGroupArrangement(windows, "schedule"), "schedule", windows);
  assert.ok(result.ok, "the fixture must tile");
  return { arrangement: result.arrangement, windows };
}

function verticalFixture(): { arrangement: TabGroupArrangement; windows: WorkspaceMenuKey[] } {
  const windows: WorkspaceMenuKey[] = ["schedule", "wbs"];
  const result = tileVertically(createTabGroupArrangement(windows, "schedule"), "schedule", windows);
  assert.ok(result.ok, "the fixture must tile");
  return { arrangement: result.arrangement, windows };
}

test("an untiled workspace paints the surface it always painted, with no tiling plane in it", () => {
  const windows: WorkspaceMenuKey[] = ["schedule", "wbs"];
  const flat = createTabGroupArrangement(windows, "schedule");
  const markup = paint(flat, windows);
  assert.doesNotMatch(markup, /cp-tabgroup-host/);
  assert.doesNotMatch(markup, / data-tabgroups=/);
  // One window on screen, in the stage the rest of the app and the audit probe query by id.
  assert.equal((markup.match(/id="cp-p6-module-stage"/g) ?? []).length, 1);
  // A null arrangement is the same shape: the host has nothing to divide.
  assert.doesNotMatch(paint(null, windows), /cp-tabgroup-host/);
});

test("New Horizontal Tab Groups stacks the area into two bands with a bar between them", () => {
  const { arrangement, windows } = horizontalFixture();
  const markup = paint(arrangement, windows);
  assert.match(markup, / data-tabgroups="tiled"/);
  assert.match(markup, /class="cp-tabgroup-host"[^>]*data-tabgroup-tiling="horizontal"/);
  assert.match(markup, /data-tabgroup-band-count="2" data-tabgroup-group-count="2" data-tabgroup-window-count="3"/);
  const bands = markup.match(/class="cp-tabgroup-band"/g) ?? [];
  assert.equal(bands.length, 2);
  // :1738-1740 — the moved tab lands in a band below the last one, so the second band is the active window's.
  assert.ok(markup.indexOf('data-tabgroup-pane="group-2"') > markup.indexOf('data-tabgroup-pane="group-1"'));
  const bars = markup.match(/data-tabgroup-split="row"[^>]*role="separator" aria-orientation="horizontal"/g) ?? [];
  assert.equal(bars.length, 1, "one bar divides two bands");
});

test("New Vertical Tab Groups keeps one band and puts the new group at its outer-most edge", () => {
  const { arrangement, windows } = verticalFixture();
  const markup = paint(arrangement, windows);
  assert.match(markup, /data-tabgroup-tiling="vertical"/);
  assert.equal((markup.match(/class="cp-tabgroup-band"/g) ?? []).length, 1);
  assert.equal((markup.match(/class="cp-tabgroup-pane"/g) ?? []).length, 2);
  assert.match(markup, /data-tabgroup-split="column"[^>]*role="separator" aria-orientation="vertical"/);
  // A column bar names the band it divides groups inside, which is what the pair-relative resize reads back.
  const bar = markup.match(/<div class="cp-tabgroup-splitter cp-tabgroup-splitter-column"[^>]*>/)?.[0] ?? "";
  assert.match(bar, /data-tabgroup-band="band-1"/);
  assert.match(bar, /data-tabgroup-gap="0"/);
});

test("a group holding one tab paints that tab's title bar instead of a tab strip", () => {
  const { arrangement, windows } = horizontalFixture();
  const markup = paint(arrangement, windows);
  // group-1 keeps two windows, group-2 holds only the moved one (:1730-1732).
  const strips = markup.match(/class="cp-tabgroup-tabs" role="tablist"/g) ?? [];
  assert.equal(strips.length, 1);
  assert.match(markup, /data-tabgroup-title="group-2"[^>]*data-tabgroup-tab="schedule"/);
  assert.match(markup, /class="cp-tabgroup-title"[^>]*>.*?<span>Activities<\/span>/s);
  // The title bar is itself a drag source: :1746 lets the tab or its title bar go to an edge.
  assert.match(markup, /data-tabgroup-title="group-2"[^>]*data-tabgroup-band="band-2"/);
});

test("a group's own strip lists its windows and marks the tab that group is showing", () => {
  const { arrangement, windows } = horizontalFixture();
  const markup = paint(arrangement, windows);
  const strip = markup.slice(markup.indexOf('role="tablist"'), markup.indexOf('class="cp-tabgroup-body"'));
  const tabs = strip.match(/data-tabgroup-tab="([\w-]+)"/g) ?? [];
  assert.deepEqual(tabs, ['data-tabgroup-tab="wbs"', 'data-tabgroup-tab="project"']);
  assert.equal((strip.match(/aria-selected="true"/g) ?? []).length, 1, "exactly one tab per group is selected");
  assert.match(strip, /class="cp-tabgroup-tab is-active" role="tab" aria-selected="true" data-tabgroup-tab="wbs"/);
  // The band and group each tab belongs to travel with it, so a drop can be resolved against the model.
  assert.match(strip, /data-tabgroup-band="band-1" data-tabgroup-group="group-1"/);
});

test("every pane hosts its window's real body, under an id no other pane owns", () => {
  const { arrangement, windows } = horizontalFixture();
  const markup = paint(arrangement, windows);
  // Two panes, two distinct stages: the root stage id is unique and each group gets its own (:1727-1729).
  assert.match(markup, /id="cp-tabgroup-stage-group-1"/);
  assert.equal((markup.match(/id="cp-p6-module-stage"/g) ?? []).length, 1, "exactly one stage answers the lookup");
  // The Activities pane keeps the layout selector and the grid, and with them the stage node the untiled
  // root paints beside the region; the other pane keeps its own module stage.
  assert.match(markup, /data-tabgroup-pane="group-2"[\s\S]*cp-layout-selector-host/);
  assert.match(markup, /data-tabgroup-pane="group-2"[\s\S]*id="cp-p6-module-stage"/);
  assert.match(markup, /data-tabgroup-pane="group-1"[\s\S]*cp-tabgroup-stage-group-1/);
  const pane = markup.slice(markup.indexOf('data-tabgroup-pane="group-2"'));
  assert.match(pane, /id="cp-activity-grid"/, "the Activities pane hosts the real grid");
  assert.match(pane, /<section id="cp-p6-module-stage" class="cp-p6-module-stage"[^>]*hidden/, "and its stage node, hidden as the untiled page hides it");
});

test("the pane showing the shell's active window keeps the root stage id, and no two panes share one", () => {
  const windows: WorkspaceMenuKey[] = ["project", "wbs", "documents"];
  const result = tileHorizontally(createTabGroupArrangement(windows, "wbs"), "wbs", windows);
  assert.ok(result.ok);
  const markup = paint(result.arrangement, windows, "en", "wbs");
  assert.equal((markup.match(/id="cp-p6-module-stage"/g) ?? []).length, 1, "exactly one stage answers the lookup");
  assert.ok(markup.indexOf('id="cp-p6-module-stage"') > markup.indexOf('data-tabgroup-pane="group-2"'),
    "and it is the pane that holds the active window");
  assert.match(markup, /id="cp-tabgroup-stage-group-1"/);
  // The window bodies are reused as they are, so any id the untiled page already repeats stays repeated and
  // no more: tiling must not make a pane duplicate an id that the single-window switch was hiding.
  const repeated = (html: string): string[] => {
    const counts = new Map<string, number>();
    for (const id of html.match(/ id="[\w-]+"/g) ?? []) counts.set(id, (counts.get(id) ?? 0) + 1);
    return [...counts].filter(([, n]) => n > 1).map(([id]) => id).sort();
  };
  assert.deepEqual(
    repeated(markup).filter((id) => !repeated(paint(null, windows, "en", "wbs")).includes(id)),
    [],
    "the tiling plane introduces no new duplicate id",
  );
});

test("the root stage id follows the shell's active window, and every pane still owns a stage", () => {
  const windows: WorkspaceMenuKey[] = ["schedule", "wbs", "project"];
  const tiled = tileHorizontally(createTabGroupArrangement(windows, "wbs"), "wbs", windows);
  assert.ok(tiled.ok);
  // group-2 was tiled off and holds wbs; group-1 stayed with the rest. Activating inside a group is what
  // main.ts does through activateTabGroupWindow, so the two paints below are states the shell can hold.
  const onActivities = activateTabGroupWindow(tiled.arrangement, "schedule");
  assert.equal(onActivities.bands[0].groups[0].active, "schedule", "the group shows the window the shell picked");
  const markup = paint(onActivities, windows, "en", "schedule");
  assert.equal((markup.match(/id="cp-p6-module-stage"/g) ?? []).length, 1, "one node answers the lookup");
  assert.ok(markup.indexOf('id="cp-p6-module-stage"') < markup.indexOf('data-tabgroup-pane="group-2"'),
    "the Activities pane answers it, because Activities is the window on screen");
  const onWbs = paint(tiled.arrangement, windows, "en", "wbs");
  assert.equal((onWbs.match(/id="cp-p6-module-stage"/g) ?? []).length, 1);
  assert.ok(onWbs.indexOf('id="cp-p6-module-stage"') > onWbs.indexOf('data-tabgroup-pane="group-2"'),
    "switching the shell's window moves the id to the pane that now shows it");
  assert.match(onWbs, /data-tabgroup-pane="group-2"[^>]*>[\s\S]*?<section id="cp-p6-module-stage"/);
  assert.match(onWbs, /data-tabgroup-pane="group-1"[^>]*>[\s\S]*?<section id="cp-tabgroup-stage-group-1"/);
});

test("a pane's body leaves the single-window switch, so the root's active menu cannot hide it", () => {
  const { arrangement, windows } = horizontalFixture();
  const markup = paint(arrangement, windows);
  const pane = markup.slice(markup.indexOf('data-tabgroup-pane="group-1"'), markup.indexOf('data-tabgroup-pane="group-2"'));
  // styles.css:3392-3400 hides any [data-workspace-menu] that does not name the root's active menu. Inside a
  // group the pane IS the window, so the tiling rewrites that scoping and the rule cannot reach it.
  assert.doesNotMatch(pane, /data-workspace-menu=/);
  assert.match(pane, /data-tabgroup-menu=/);
  // The root still reports the window the rest of the shell believes is active.
  assert.match(markup, /data-active-menu="schedule"/);
});

test("the shell's own strip is gone while the area is tiled, so each tab keeps a close control", () => {
  const { arrangement, windows } = horizontalFixture();
  const markup = paint(arrangement, windows);
  const closes: string[] = markup.match(/data-window-close="([\w-]+)"/g) ?? [];
  for (const key of windows) {
    assert.ok(closes.includes(`data-window-close="${key}"`), `${key} can still be closed from its group`);
  }
  assert.match(markup, /class="cp-tabgroup-tab-close" data-window-close="wbs"/);
});

test("the bar announces the sizes the arrangement carries, in the workspace's own language", () => {
  const { arrangement, windows } = horizontalFixture();
  const resized = { ...arrangement, heights: [70, 30] };
  const english = paint(resized, windows);
  const bar = english.match(/<div class="cp-tabgroup-splitter cp-tabgroup-splitter-row"[^>]*>/)?.[0] ?? "";
  assert.match(bar, /aria-valuemin="10" aria-valuemax="90" aria-valuenow="70"/);
  assert.match(bar, /aria-label="Resize the tab group heights"/);
  assert.match(english, /data-tabgroup-band="band-1" style="flex:0 1 70\.00%"/);

  const persian = paint(resized, ["schedule", "wbs", "project"], "fa");
  assert.match(persian, /aria-label="تغییر ارتفاع گروه‌های زبانه"/);
  assert.match(persian, /<span>فعالیت‌ها<\/span>/, "the title bar names its window in the active language");
});

test("with a third region each bar announces its pair, while the bands still paint their share of the area", () => {
  // The arrangement stores total-relative sizes; Help's bar resizes only the two neighbours it divides
  // (:1766-1768), and a keyboard step moves the announced number. Two regions hide the difference; a third
  // band is where a bar that printed its area share would promise a step it does not perform.
  const windows: WorkspaceMenuKey[] = ["schedule", "wbs", "project", "resources"];
  const first = tileHorizontally(createTabGroupArrangement(windows, "schedule"), "schedule", windows);
  assert.ok(first.ok);
  const second = tileHorizontally(first.arrangement, "wbs", windows);
  assert.ok(second.ok);
  const stretched = { ...second.arrangement, heights: [46.67, 20, 33.33] };
  const markup = paint(stretched, windows);

  const rowBars = markup.match(/<div class="cp-tabgroup-splitter cp-tabgroup-splitter-row"[^>]*>/g) ?? [];
  assert.equal(rowBars.length, 2, "three stacked bands carry two bars");
  assert.match(rowBars[0] ?? "", /data-tabgroup-gap="0"[^>]*aria-valuenow="70"/, "46.67 of a 66.67 pair");
  assert.doesNotMatch(rowBars[0] ?? "", /aria-valuenow="46"/, "the area share is not what the bar promises");
  assert.match(rowBars[1] ?? "", /data-tabgroup-gap="1"[^>]*aria-valuenow="38"/, "20 of a 53.33 pair");
  // The painted sizes stay total-relative, so the three bands still add up to the area.
  assert.match(markup, /data-tabgroup-band="band-1" style="flex:0 1 46\.67%"/);
  assert.match(markup, /data-tabgroup-band="band-2" style="flex:0 1 20\.00%"/);

  const cols: WorkspaceMenuKey[] = ["schedule", "wbs", "project"];
  const split = tileVertically(createTabGroupArrangement(cols, "schedule"), "schedule", cols);
  assert.ok(split.ok);
  const again = tileVertically(split.arrangement, "wbs", cols);
  assert.ok(again.ok);
  const narrowed = {
    ...again.arrangement,
    widths: { ...again.arrangement.widths, "band-1": [50, 25, 25] },
  };
  const columnMarkup = paint(narrowed, cols);
  const columnBars = columnMarkup.match(/<div class="cp-tabgroup-splitter cp-tabgroup-splitter-column"[^>]*>/g) ?? [];
  assert.equal(columnBars.length, 2, "three groups in a band carry two bars");
  assert.match(columnBars[0] ?? "", /data-tabgroup-gap="0"[^>]*aria-valuenow="67"/, "50 of a 75 pair");
  assert.match(columnBars[1] ?? "", /data-tabgroup-gap="1"[^>]*aria-valuenow="50"/, "the even half of the trailing pair");
});

type FakeNode = {
  dataset: Record<string, string>;
  style: Record<string, string>;
  attributes: Map<string, string>;
  listeners: Map<string, (event: never) => void>;
  setAttribute: (name: string, value: string) => void;
  getAttribute: (name: string) => string | null;
  addEventListener: (type: string, listener: (event: never) => void) => void;
  removeEventListener: (type: string) => void;
  getBoundingClientRect: () => Record<string, number>;
  closest: (selector: string) => unknown;
  setPointerCapture: () => void;
  releasePointerCapture: () => void;
  parentElement?: { children: unknown[] };
};

/**
 * WS-011 — the pointer half of the bar. The browser witness can only read a page it is allowed to press on,
 * so the claim that the pair trades space *while the pointer travels* (:1766-1768, and the same pair-relative
 * contract the keyboard steps use) is proven here, where the drag is delivered straight to the shipped
 * handler instead of through a synthetic mouse.
 */
function fakeBand(id: string, top: number, height: number, basis: number): FakeNode {
  const style: Record<string, string> = { flexBasis: `${basis.toFixed(2)}%` };
  // The product writes the shorthand (`style.flex = "0 1 59.41%"`). A real element parses that back into
  // flex-basis and the next read goes through it, so the fake has to keep that round trip or it would be
  // proving a repaint that nothing, including the next move, can read.
  Object.defineProperty(style, "flex", {
    enumerable: true,
    configurable: true,
    get: () => `0 1 ${style.flexBasis}`,
    set: (value: string) => {
      const basis2 = value.split(" ").pop();
      if (basis2) style.flexBasis = basis2;
    },
  });
  const attributes = new Map<string, string>();
  return {
    dataset: { tabgroupBand: id },
    style,
    attributes,
    listeners: new Map(),
    setAttribute: (name: string, value: string) => void attributes.set(name, value),
    getAttribute: (name: string) => attributes.get(name) ?? null,
    addEventListener: () => {},
    removeEventListener: () => {},
    getBoundingClientRect: () => ({ left: 40, top, width: 1300, height, right: 1340, bottom: top + height }),
    closest: () => null,
    setPointerCapture: () => {},
    releasePointerCapture: () => {},
  };
}

function fakeBar(rect: Record<string, number>, gap: string): FakeNode {
  const attributes = new Map<string, string>();
  const bar: FakeNode = {
    dataset: { tabgroupSplit: "row", tabgroupGap: gap },
    style: {},
    attributes,
    listeners: new Map(),
    setAttribute: (name: string, value: string) => void attributes.set(name, value),
    getAttribute: (name: string) => attributes.get(name) ?? null,
    addEventListener: (type: string, listener: (event: never) => void) => void bar.listeners.set(type, listener),
    removeEventListener: (type: string) => void bar.listeners.delete(type),
    getBoundingClientRect: () => rect,
    closest: (selector: string) => (selector === "[data-tabgroup-split]" ? bar : selector === ".cp-tabgroup-host" ? {} : null),
    setPointerCapture: () => {},
    releasePointerCapture: () => {},
  };
  return bar;
}

test("dragging the bar repaints its pair while the pointer travels, moves nothing else, and commits once on release", () => {
  const { arrangement, windows } = horizontalFixture();
  const listeners = new Map<string, (event: never) => void>();
  const container = {
    innerHTML: "",
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: never) => void) => void listeners.set(type, listener),
  };
  const persisted: Array<[{ kind: string; gap: number }, number]> = [];
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    activeMenu: "schedule" as WorkspaceMenuKey,
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    openWindows: windows,
    tabGroups: arrangement,
    onTabGroupResize: (split, percent) => persisted.push([split as { kind: string; gap: number }, percent]),
  });

  // Two bands divided by the bar, plus a third band that the bar may not touch, painted the way the host
  // paints them: a stacked axis and an inline flex basis. The pair spans 200..806, so the bar at 500..506
  // sits at exactly 50% of it and a pointer at 560 is 59.41%.
  const upper = fakeBand("band-1", 200, 300, 50);
  const lower = fakeBand("band-2", 506, 300, 50);
  const outside = fakeBand("band-3", 812, 188, 30);
  const bar = fakeBar({ left: 40, top: 500, width: 1300, height: 6, right: 1340, bottom: 506 }, "0");
  bar.parentElement = { children: [upper, bar, lower, outside] };
  const pointer = (y: number) => ({
    pointerId: 1,
    button: 0,
    clientX: 690,
    clientY: y,
    target: bar,
    preventDefault: () => {},
    stopPropagation: () => {},
  });

  listeners.get("pointerdown")?.(pointer(503) as never);
  assert.ok(bar.listeners.has("pointermove"), "the bar takes the drag");
  // Nothing has been handed to the host yet: the arrangement changes when the pointer is released, not on
  // every move, which is what keeps a drag from writing the store on each pixel.
  assert.deepEqual(persisted, [], "a move committed to the host before the release");

  bar.listeners.get("pointermove")?.(pointer(560) as never);
  const grew = Number.parseFloat(upper.style.flexBasis ?? "0");
  const shrank = Number.parseFloat(lower.style.flexBasis ?? "0");
  assert.ok(grew > 50 && shrank < 50, `the pair did not trade space live: ${upper.style.flexBasis} / ${lower.style.flexBasis}`);
  assert.ok(Math.abs(grew + shrank - 100) < 0.01, `the pair stopped adding up: ${grew + shrank}`);
  assert.equal(bar.getAttribute("aria-valuenow"), "59", "the bar announces the size it painted");
  assert.equal(outside.style.flexBasis, "30.00%", "a band outside the pair moved with the bar");

  // The bar's own maximum, not the pointer's: 4000 is far below the area, and 90 is the widest pair the
  // splitter allows (MAX_TAB_GROUP_SPLIT), which is the same clamp the keyboard End key lands on.
  bar.listeners.get("pointermove")?.(pointer(4000) as never);
  assert.equal(Number.parseFloat(upper.style.flexBasis ?? "0"), 90, "the drag ignored the bar's maximum");
  assert.equal(Number.parseFloat(lower.style.flexBasis ?? "0"), 10, "the clamped side did not take the remainder");

  bar.listeners.get("pointerup")?.(pointer(4000) as never);
  assert.deepEqual(persisted, [[{ kind: "row", gap: 0 }, 90]], "the released value did not reach the host once");
  assert.equal(bar.listeners.size, 0, "the drag left its listeners on the bar");

  // Control, so the readings above are the handler and not the fixture: a bar with no band after it has no
  // pair to divide, and the same dispatch on it must bind nothing and commit nothing.
  const lone = fakeBar({ left: 40, top: 500, width: 1300, height: 6, right: 1340, bottom: 506 }, "1");
  lone.parentElement = { children: [upper, lone] };
  const loneTarget = { ...pointer(560), target: lone };
  listeners.get("pointerdown")?.(loneTarget as never);
  assert.equal(lone.listeners.size, 0, "a bar with no second side took a drag anyway");
  assert.deepEqual(persisted.length, 1, "the lone bar committed a resize");
});
