import type { WorkspaceMenuKey } from "./workspace-model.js";
import { isWorkspaceWindowKey } from "./workspace-windows.js";
import {
  readStoredValue,
  writeStoredValue,
  type PreferenceStorage,
} from "./workspace-preferences.js";

/**
 * WS-011 — the tab-group tiling plane.
 *
 * Help v26 "Tile windows horizontally or vertically" (pages.txt:1718-1769) describes one arrangement per
 * workspace area ("You can create a maximum of one tab group for each main window", :1726) that splits the
 * area into tab groups: "When you tile horizontally, the workspace is split into top and bottom tab
 * groups. When you tile vertically, the workspace is split into left and right tab groups" (:1723-1724).
 * Every open window tab lives in exactly one group ("you can not display the same window tab in more than
 * one tab group", :1725-1726) and each group holds as many tabs as the user needs (:1724-1725).
 *
 * This module is the pure half of that plane: no DOM, no `window`, no fetch. The arrangement is modelled as
 * bands stacked top to bottom (the horizontal splitters of :1767) whose groups run side by side (the
 * vertical ones), because that is the shape the two documented commands produce:
 *
 *   * `View, Tab Groups, New Horizontal Tab Group` moves the active tab out "as the last group on the
 *     bottom" (:1738-1740) - a new band appended after every existing one;
 *   * `View, Tab Groups, New Vertical Tab Group` moves it "as the last group on the outer-most side"
 *     (:1753-1755) - a new group appended at the trailing edge of its band, which is the right edge in a
 *     left-to-right workspace and the left edge once the document is `dir="rtl"`;
 *   * `View, Tab Groups, Merge all Tab Groups` "remove[s] all tab groupings and display[s] all open tabs in
 *     one tab group" (:1762-1763).
 *
 * Dragging does the same thing through geometry: `dropTargetForTab` turns a pointer position into the
 * rectangular-outline target Help asks the user to wait for (:1741-1752, :1756-1761). Storage is a browser
 * preference owned by the host, exactly like the open-window set in workspace-windows.ts, and the decoded
 * value is re-validated against the windows that are really open, so a stale blob can never invent a
 * surface this build does not render.
 */
export const WORKSPACE_TAB_GROUPS_STORAGE_KEY = "cubi:workspace-tab-groups";

/** Splitter bounds. A group never collapses to nothing and never takes the whole area. */
export const MIN_TAB_GROUP_SPLIT = 10;
export const MAX_TAB_GROUP_SPLIT = 90;
export const DEFAULT_TAB_GROUP_SPLIT = 50;

/**
 * How close to the outer edge a pointer has to be before the drag offers a new band or a new column instead
 * of dropping into the group underneath it. Measured against the shorter side of the area, so the band is
 * reachable on a narrow window too.
 */
export const TAB_GROUP_EDGE_RATIO = 0.2;

/** Decode bounds for a hostile blob only; the model itself caps nothing, per pages.txt:1724-1725. */
const MAX_DECODED_BANDS = 24;
const MAX_DECODED_GROUPS = 24;

export type TabGroupOrientation = "horizontal" | "vertical";

export type WorkspaceTabGroup = {
  id: string;
  /** Tab order inside this group; each key appears in at most one group (:1725-1726). */
  windows: WorkspaceMenuKey[];
  /** The tab whose title bar this group paints (:1730-1732); null only for an empty group. */
  active: WorkspaceMenuKey | null;
};

export type WorkspaceTabBand = {
  id: string;
  /** Groups left to right (`right to left` under `dir="rtl"`), separated by vertical splitters. */
  groups: WorkspaceTabGroup[];
};

export type TabGroupArrangement = {
  bands: WorkspaceTabBand[];
  /** Band heights as a percentage of the tiled area, one entry per band, summing to 100. */
  heights: number[];
  /** Group widths per band, keyed by band id, one entry per group, summing to 100. */
  widths: Record<string, number[]>;
};

export type TabGroupRefusal = "TAB_GROUP_NOT_OPEN" | "TAB_GROUP_LAST_WINDOW";
export type TabGroupResult = { ok: true; arrangement: TabGroupArrangement } | { ok: false; reason: TabGroupRefusal };

export type TabGroupDropTarget =
  | { kind: "new-band" }
  | { kind: "new-column" }
  | { kind: "merge-into", bandId: string, groupId: string }
  | { kind: "none" };

export type TabGroupRect = { x: number; y: number; width: number; height: number };

function clone(arrangement: TabGroupArrangement): TabGroupArrangement {
  return {
    bands: arrangement.bands.map((band) => ({
      id: band.id,
      groups: band.groups.map((group) => ({ id: group.id, windows: [...group.windows], active: group.active })),
    })),
    heights: [...arrangement.heights],
    widths: Object.fromEntries(Object.entries(arrangement.widths).map(([k, v]) => [k, [...v]])),
  };
}

/** `band-3`, `group-7`: deterministic so a stored arrangement and a test can name the same id. */
function nextId(prefix: string, taken: readonly string[]): string {
  let highest = 0;
  for (const id of taken) {
    if (!id.startsWith(prefix + "-")) continue;
    const n = Number.parseInt(id.slice(prefix.length + 1), 10);
    if (Number.isFinite(n) && n > highest) highest = n;
  }
  return `${prefix}-${highest + 1}`;
}

function allGroupIds(arrangement: TabGroupArrangement): string[] {
  return arrangement.bands.flatMap((band) => band.groups.map((group) => group.id));
}

/** Scale a list of positive weights so it reads as percentages of 100. */
function normalizePercents(values: readonly number[]): number[] {
  const safe = values.map((v) => (Number.isFinite(v) && v > 0 ? v : 0));
  const total = safe.reduce((sum, v) => sum + v, 0);
  if (total <= 0) return values.map(() => 100 / Math.max(1, values.length));
  const scaled = safe.map((v) => (v * 100) / total);
  // Keep the printed sum exactly 100 by handing the rounding remainder to the largest entry.
  const rounded = scaled.map((v) => Math.round(v * 100) / 100);
  const drift = Math.round((100 - rounded.reduce((s, v) => s + v, 0)) * 100) / 100;
  if (rounded.length && drift !== 0) {
    const at = rounded.indexOf(Math.max(...rounded));
    rounded[at] = Math.round((rounded[at] + drift) * 100) / 100;
  }
  return rounded;
}

export function evenSplit(count: number): number[] {
  return normalizePercents(new Array(Math.max(1, count)).fill(1));
}

/**
 * The share one side of a bar holds of the pair that bar divides. `heights` and `widths` are total-relative -
 * they sum to 100 across the area - while the bar Help describes resizes the two neighbours it sits between
 * (:1766-1768), so the value a bar announces is its side's share of that pair. With two bands the two views
 * agree; with a third band the area's 33% pair is still a 50/50 split, and announcing 33 would promise a
 * keyboard step the bar does not perform.
 */
export function pairSplitPercent(values: readonly number[], gap: number): number {
  const first = values[gap];
  const second = values[gap + 1];
  if (typeof first !== "number" || typeof second !== "number") return DEFAULT_TAB_GROUP_SPLIT;
  const pair = first + second;
  if (!(pair > 0)) return DEFAULT_TAB_GROUP_SPLIT;
  return (first / pair) * 100;
}

/** The untiled state Help ends at after Merge all Tab Groups: one band, one group, every open tab. */
export function createTabGroupArrangement(
  windows: readonly WorkspaceMenuKey[],
  active: WorkspaceMenuKey | null,
): TabGroupArrangement {
  const keys = dedupe(windows);
  const group: WorkspaceTabGroup = {
    id: "group-1",
    windows: keys,
    active: keys.includes(active as WorkspaceMenuKey) ? active : keys[0] ?? null,
  };
  return { bands: [{ id: "band-1", groups: [group] }], heights: [100], widths: { "band-1": [100] } };
}

function dedupe(values: readonly WorkspaceMenuKey[]): WorkspaceMenuKey[] {
  const seen = new Set<WorkspaceMenuKey>();
  const kept: WorkspaceMenuKey[] = [];
  for (const value of values) {
    if (seen.has(value)) continue;
    seen.add(value);
    kept.push(value);
  }
  return kept;
}

export type TabGroupLocation = { bandId: string; groupId: string; bandIndex: number; groupIndex: number };

export function locateTabGroupWindow(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
): TabGroupLocation | null {
  for (let b = 0; b < arrangement.bands.length; b++) {
    const band = arrangement.bands[b];
    for (let g = 0; g < band.groups.length; g++) {
      if (band.groups[g].windows.includes(key)) {
        return { bandId: band.id, groupId: band.groups[g].id, bandIndex: b, groupIndex: g };
      }
    }
  }
  return null;
}

export function tabGroupOfWindow(arrangement: TabGroupArrangement, key: WorkspaceMenuKey): WorkspaceTabGroup | null {
  const at = locateTabGroupWindow(arrangement, key);
  return at ? arrangement.bands[at.bandIndex].groups[at.groupIndex] : null;
}

/** Every open tab in visual order: band by band, top to bottom, trailing edge last inside a band. */
export function flattenTabGroupWindows(arrangement: TabGroupArrangement): WorkspaceMenuKey[] {
  return dedupe(arrangement.bands.flatMap((band) => band.groups.flatMap((group) => group.windows)));
}

export function isTabGroupTiled(arrangement: TabGroupArrangement): boolean {
  return arrangement.bands.length > 1 || (arrangement.bands[0]?.groups.length ?? 0) > 1;
}

/**
 * Help's note at :1730-1731: a group with a single tab paints only the active tab title bar, not a tab, so
 * the tab strip is suppressed. A group with two or more tabs keeps the strip.
 */
export function tabGroupShowsStrip(group: WorkspaceTabGroup): boolean {
  return group.windows.length > 1;
}

/**
 * Which of Help's two sentences the arrangement satisfies: bands stacked top and bottom are the horizontal
 * tiling of :1723, groups side by side inside one band are the vertical tiling of :1724. Both at once is a
 * legitimate shape (step 2 then step 3 of the procedure) and is reported as `mixed` so the painted frame can
 * name what it is showing instead of guessing from the last command pressed.
 */
export function tabGroupTiling(arrangement: TabGroupArrangement): TabGroupOrientation | "mixed" {
  const stacked = arrangement.bands.length > 1;
  const sideBySide = arrangement.bands.some((band) => band.groups.length > 1);
  if (stacked && sideBySide) return "mixed";
  if (sideBySide) return "vertical";
  return "horizontal";
}

/**
 * Clicking a tab in a group makes it that group's active tab (:1726-1731 — the title bar names the active
 * tab of each group). Every other group keeps its own active tab, which is what makes the arrangement
 * readable after a switch: the windows beside the clicked one are undisturbed.
 */
export function activateTabGroupWindow(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
): TabGroupArrangement {
  const at = locateTabGroupWindow(arrangement, key);
  if (!at) return arrangement;
  const next = clone(arrangement);
  next.bands[at.bandIndex].groups[at.groupIndex].active = key;
  return next;
}

/** Removes a window from the group that holds it and prunes whatever became empty. */
function detachWindow(arrangement: TabGroupArrangement, key: WorkspaceMenuKey): TabGroupArrangement {
  const next = clone(arrangement);
  for (const band of next.bands) {
    for (const group of band.groups) {
      const at = group.windows.indexOf(key);
      if (at < 0) continue;
      group.windows.splice(at, 1);
      if (group.active === key) group.active = group.windows[Math.min(at, group.windows.length - 1)] ?? null;
    }
  }
  return pruneArrangement(next);
}

/** Drops empty groups and bands and repairs the size arrays. Never leaves zero bands. */
function pruneArrangement(arrangement: TabGroupArrangement): TabGroupArrangement {
  const next = clone(arrangement);
  const heights: number[] = [];
  const widths: Record<string, number[]> = {};
  for (let i = 0; i < next.bands.length; i++) {
    const band = next.bands[i];
    band.groups = band.groups.filter((group) => group.windows.length > 0);
    if (!band.groups.length) continue;
    heights.push(next.heights[i] ?? 100);
    widths[band.id] = band.groups.map((_, g) => next.widths[band.id]?.[g] ?? 100 / band.groups.length);
  }
  if (!next.bands.length || !heights.length) {
    return { bands: [], heights: [], widths: {} };
  }
  next.bands = next.bands.filter((band) => band.groups.length > 0);
  next.heights = normalizePercents(heights);
  next.widths = widths;
  return next;
}

/**
 * `New Horizontal Tab Group` (:1738-1740): the active tab leaves its group and becomes a new band after
 * every existing one, so it reads as the last group on the bottom. Existing proportions survive - the new
 * band starts the same size as the band the tab came from - and a splitter drag can move them again.
 */
export function tileHorizontally(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
  openWindows: readonly WorkspaceMenuKey[],
): TabGroupResult {
  const open = dedupe(openWindows);
  const located = locateTabGroupWindow(arrangement, key);
  if (!located || !open.includes(key)) return { ok: false, reason: "TAB_GROUP_NOT_OPEN" };
  // Moving the only tab in the workspace would leave nothing behind, and a group cannot be empty.
  if (open.length < 2) return { ok: false, reason: "TAB_GROUP_LAST_WINDOW" };
  const sourceHeight = arrangement.heights[located.bandIndex] ?? 100;
  let next = detachWindow(arrangement, key);
  const bandId = nextId("band", next.bands.map((band) => band.id));
  const groupId = nextId("group", allGroupIds(next));
  next.bands.push({ id: bandId, groups: [{ id: groupId, windows: [key], active: key }] });
  next.heights = normalizePercents([...next.heights, sourceHeight]);
  next.widths[bandId] = [100];
  return { ok: true, arrangement: next };
}

/**
 * `New Vertical Tab Group` (:1753-1755): the active tab becomes a new group at the trailing edge of its
 * band, which is the outer-most side of the screen. Staying inside the band is what makes an L-shaped
 * arrangement possible at all - a group belongs to one band, and a band is one horizontal strip.
 */
export function tileVertically(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
  openWindows: readonly WorkspaceMenuKey[],
): TabGroupResult {
  const open = dedupe(openWindows);
  const located = locateTabGroupWindow(arrangement, key);
  if (!located || !open.includes(key)) return { ok: false, reason: "TAB_GROUP_NOT_OPEN" };
  if (open.length < 2) return { ok: false, reason: "TAB_GROUP_LAST_WINDOW" };
  const next = detachWindow(arrangement, key);
  const band = next.bands.find((item) => item.id === located.bandId) ?? next.bands[next.bands.length - 1];
  if (!band) return { ok: false, reason: "TAB_GROUP_LAST_WINDOW" };
  const sourceWidth = arrangement.widths[located.bandId]?.[located.groupIndex] ?? 100;
  const groupId = nextId("group", allGroupIds(next));
  band.groups.push({ id: groupId, windows: [key], active: key });
  const widths = next.widths[band.id] ?? band.groups.slice(0, -1).map(() => 100 / Math.max(1, band.groups.length - 1));
  next.widths[band.id] = normalizePercents([...widths, sourceWidth]);
  return { ok: true, arrangement: pruneWidths(next) };
}

/** Sizes arrays must stay the same length as the groups they describe. */
function pruneWidths(arrangement: TabGroupArrangement): TabGroupArrangement {
  const next = clone(arrangement);
  for (const band of next.bands) {
    const widths = (next.widths[band.id] ?? []).slice(0, band.groups.length);
    while (widths.length < band.groups.length) widths.push(100 / band.groups.length);
    next.widths[band.id] = normalizePercents(widths);
  }
  for (const id of Object.keys(next.widths)) {
    if (!next.bands.some((band) => band.id === id)) delete next.widths[id];
  }
  return next;
}

/** `Merge all Tab Groups` (:1762-1763): every open tab back into one group, splitters gone. */
export function mergeAllTabGroups(
  arrangement: TabGroupArrangement,
  active: WorkspaceMenuKey | null,
): TabGroupArrangement {
  const windows = flattenTabGroupWindows(arrangement);
  const keep = windows.includes(active as WorkspaceMenuKey) ? active : windows[0] ?? null;
  return createTabGroupArrangement(windows, keep);
}

/**
 * Drag a tab into another group (:1759-1761) or reorder it inside one. The window is detached first, so a
 * tab can never end up in two groups, and the insertion index is read after that detach, which is what the
 * outline under the target's title bar shows.
 */
export function moveTabGroupWindow(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
  target: { bandId: string; groupId: string; index?: number },
): TabGroupResult {
  const located = locateTabGroupWindow(arrangement, key);
  if (!located) return { ok: false, reason: "TAB_GROUP_NOT_OPEN" };
  const next = detachWindow(arrangement, key);
  const band = next.bands.find((item) => item.id === target.bandId);
  const group = band?.groups.find((item) => item.id === target.groupId);
  if (!band || !group) return { ok: false, reason: "TAB_GROUP_NOT_OPEN" };
  const index = Math.min(group.windows.length, Math.max(0, target.index ?? group.windows.length));
  group.windows.splice(index, 0, key);
  group.active = group.active ?? key;
  return { ok: true, arrangement: pruneWidths(next) };
}

/** Drop the tab at the trailing edge of its band as a brand-new group (the drag form of :1753-1755). */
export function dropTabIntoBand(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
  bandId: string,
): TabGroupResult {
  const located = locateTabGroupWindow(arrangement, key);
  if (!located) return { ok: false, reason: "TAB_GROUP_NOT_OPEN" };
  const band = arrangement.bands.find((item) => item.id === bandId);
  if (!band) return tileHorizontally(arrangement, key, flattenTabGroupWindows(arrangement));
  return tileVertically(arrangement, key, flattenTabGroupWindows(arrangement));
}

/** A newly opened window joins the group that is on screen, at the end of its tabs (:1724-1725). */
export function addWindowToTabGroups(
  arrangement: TabGroupArrangement,
  key: WorkspaceMenuKey,
  active: WorkspaceMenuKey | null,
): TabGroupArrangement {
  if (locateTabGroupWindow(arrangement, key)) return arrangement;
  const next = clone(arrangement);
  const host = active ? locateTabGroupWindow(next, active) : null;
  const home = host
    ? next.bands[host.bandIndex].groups[host.groupIndex]
    : next.bands[0]?.groups[0];
  if (!home) return createTabGroupArrangement([...flattenTabGroupWindows(next), key], key);
  home.windows.push(key);
  return pruneWidths(next);
}

/**
 * Keep the arrangement honest against the windows the host actually has open: closed tabs are dropped, tabs
 * that were opened since the last write join the group that is on screen, and the surviving ids are pruned.
 * Runs on hydration and after every window open/close.
 */
export function syncTabGroupArrangement(
  arrangement: TabGroupArrangement,
  openWindows: readonly WorkspaceMenuKey[],
  active: WorkspaceMenuKey | null,
): TabGroupArrangement {
  const open = new Set(dedupe(openWindows));
  const next = clone(arrangement);
  for (const band of next.bands) {
    for (const group of band.groups) {
      group.windows = group.windows.filter((key) => open.has(key));
      if (!group.windows.includes(group.active as WorkspaceMenuKey)) {
        group.active = group.windows.includes(active as WorkspaceMenuKey)
          ? active
          : group.windows[0] ?? null;
      }
    }
  }
  let pruned = pruneWidths(pruneArrangement(next));
  const missing = [...open].filter((key) => !flattenTabGroupWindows(pruned).includes(key));
  const wanted = active && open.has(active) ? active : pruned.bands[0]?.groups[0]?.active ?? null;
  for (const key of missing) pruned = addWindowToTabGroups(pruned, key, wanted);
  if (!pruned.bands.length) return createTabGroupArrangement([...open], active);
  // Re-detect duplicates a hand-written blob may smuggle in: the first group to name a tab keeps it.
  const seen = new Set<WorkspaceMenuKey>();
  for (const band of pruned.bands) {
    for (const group of band.groups) {
      group.windows = group.windows.filter((key) => (seen.has(key) ? false : (seen.add(key), true)));
      if (!group.windows.includes(group.active as WorkspaceMenuKey)) group.active = group.windows[0] ?? null;
    }
    band.groups = band.groups.filter((group) => group.windows.length > 0);
  }
  pruned = pruneWidths(pruneArrangement(pruned));
  return pruned.bands.length ? pruned : createTabGroupArrangement([...open], active);
}

/**
 * Splitter drag (:1766-1768). `percent` is the first side's share of the pair the bar divides, so a bar
 * between a 60% and a 40% band can move the whole 100 points between them without touching any other band.
 */
/**
 * One splitter bar. `gap` is the index of the pair it divides: a row gap numbers the bands, a column gap
 * numbers the groups inside the band the bar sits in.
 */
export type TabGroupSplitRef = { kind: "row"; gap: number } | { kind: "column"; bandId: string; gap: number };

export function resizeTabGroupSplit(
  arrangement: TabGroupArrangement,
  split: TabGroupSplitRef,
  percent: number,
): TabGroupArrangement {
  const clamped = Math.min(MAX_TAB_GROUP_SPLIT, Math.max(MIN_TAB_GROUP_SPLIT, Number.isFinite(percent) ? percent : DEFAULT_TAB_GROUP_SPLIT));
  const next = clone(arrangement);
  if (split.kind === "row") {
    const a = next.heights[split.gap];
    const b = next.heights[split.gap + 1];
    if (typeof a !== "number" || typeof b !== "number") return arrangement;
    const pair = a + b;
    next.heights[split.gap] = (clamped / 100) * pair;
    next.heights[split.gap + 1] = pair - next.heights[split.gap];
    next.heights = normalizePercents(next.heights);
    return next;
  }
  const widths = next.widths[split.bandId];
  const a = widths?.[split.gap];
  const b = widths?.[split.gap + 1];
  if (!widths || typeof a !== "number" || typeof b !== "number") return arrangement;
  const pair = a + b;
  widths[split.gap] = (clamped / 100) * pair;
  widths[split.gap + 1] = pair - widths[split.gap];
  next.widths[split.bandId] = normalizePercents(widths);
  return next;
}

/** Keyboard step for a splitter bar, matching the aria-valuenow contract the other bars expose. */
export function stepTabGroupSplit(percent: number, delta: number): number {
  return Math.min(MAX_TAB_GROUP_SPLIT, Math.max(MIN_TAB_GROUP_SPLIT, Math.round(percent) + delta));
}

/**
 * Percent of the pair a bar divides, read from the pointer (:1766-1768). A row bar measures top against
 * bottom, a column bar measures the leading group against the trailing one, and `rtl` flips the column axis
 * because the outer-most side of a Persian workspace is the left edge (:1753-1755). The result is not
 * clamped: the caller may read a point outside the pair mid-drag, and `resizeTabGroupSplit` is what applies
 * MIN/MAX_TAB_GROUP_SPLIT when the value is committed. A collapsed pair answers 50 instead of NaN, which is
 * what keeps a zero-height band from poisoning the live paint.
 */
export function tabGroupSplitPercent(input: {
  orientation: "row" | "column";
  rect: TabGroupRect;
  point: { x: number; y: number };
  rtl?: boolean;
}): number {
  if (input.orientation === "row") {
    if (!(input.rect.height > 0)) return DEFAULT_TAB_GROUP_SPLIT;
    return ((input.point.y - input.rect.y) / input.rect.height) * 100;
  }
  if (!(input.rect.width > 0)) return DEFAULT_TAB_GROUP_SPLIT;
  const share = ((input.point.x - input.rect.x) / input.rect.width) * 100;
  return input.rtl ? 100 - share : share;
}

/**
 * Which rectangular outline a drag would form. The outer bands are checked before the interiors so a drop
 * near the edge of a group still creates a new band or column, which is what :1741-1752 and :1756-1761
 * describe; inside a group the outline is the "tab under the active tab title bar" of :1759-1761.
 */
export function dropTargetForTab(input: {
  point: { x: number; y: number };
  area: TabGroupRect;
  groups: readonly { bandId: string; groupId: string; rect: TabGroupRect }[];
  /** The workspace paints right to left, so the outer-most vertical side is the left edge. */
  rtl?: boolean;
}): TabGroupDropTarget {
  const { point, area, groups, rtl } = input;
  if (
    point.x < area.x || point.y < area.y ||
    point.x > area.x + area.width || point.y > area.y + area.height
  ) {
    return { kind: "none" };
  }
  const band = Math.max(8, area.height * TAB_GROUP_EDGE_RATIO);
  if (point.y >= area.y + area.height - band) return { kind: "new-band" };
  const column = Math.max(8, Math.min(area.width * TAB_GROUP_EDGE_RATIO, band));
  const onTrailing = rtl ? point.x <= area.x + column : point.x >= area.x + area.width - column;
  if (onTrailing) return { kind: "new-column" };
  for (const group of groups) {
    const inside =
      point.x >= group.rect.x && point.x <= group.rect.x + group.rect.width &&
      point.y >= group.rect.y && point.y <= group.rect.y + group.rect.height;
    if (inside) return { kind: "merge-into", bandId: group.bandId, groupId: group.groupId };
  }
  return { kind: "none" };
}

/* ------------------------------------------------------------------ storage */

export function tabGroupStorageKey(projectId: string): string {
  return `${WORKSPACE_TAB_GROUPS_STORAGE_KEY}:${encodeURIComponent(projectId)}`;
}

export function encodeTabGroupArrangement(arrangement: TabGroupArrangement): string {
  return JSON.stringify({
    v: 1,
    bands: arrangement.bands.map((band) => ({
      id: band.id,
      groups: band.groups.map((group) => ({ id: group.id, windows: group.windows, active: group.active })),
    })),
    heights: arrangement.heights.map((h) => Math.round(h * 100) / 100),
    widths: Object.fromEntries(
      Object.entries(arrangement.widths).map(([id, list]) => [id, list.map((w) => Math.round(w * 100) / 100)]),
    ),
  });
}

function asNumberArray(value: unknown, length: number): number[] {
  if (!Array.isArray(value)) return evenSplit(length);
  const out: number[] = [];
  for (let i = 0; i < length; i++) {
    const raw = Number(value[i]);
    out.push(Number.isFinite(raw) && raw > 0 ? raw : 100 / Math.max(1, length));
  }
  return normalizePercents(out);
}

/**
 * Reads a stored arrangement back without trusting it: ids are re-issued when they collide, unknown window
 * keys are dropped, a tab named twice keeps the first group, and sizes are clamped. `null` means nothing
 * usable was stored, which the host reads as "not tiled".
 */
export function decodeTabGroupArrangement(
  raw: string | null,
  openWindows: readonly WorkspaceMenuKey[],
): TabGroupArrangement | null {
  if (!raw) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
  const record = parsed as Record<string, unknown>;
  if (!Array.isArray(record.bands) || !record.bands.length) return null;
  const open = new Set(dedupe(openWindows));
  const seenWindows = new Set<WorkspaceMenuKey>();
  const seenIds = new Set<string>();
  const bands: WorkspaceTabBand[] = [];
  const takenGroupIds: string[] = [];
  for (const rawBand of record.bands.slice(0, MAX_DECODED_BANDS)) {
    if (!rawBand || typeof rawBand !== "object" || Array.isArray(rawBand)) continue;
    const band = rawBand as Record<string, unknown>;
    if (!Array.isArray(band.groups)) continue;
    const groups: WorkspaceTabGroup[] = [];
    for (const rawGroup of band.groups.slice(0, MAX_DECODED_GROUPS)) {
      if (!rawGroup || typeof rawGroup !== "object" || Array.isArray(rawGroup)) continue;
      const group = rawGroup as Record<string, unknown>;
      if (!Array.isArray(group.windows)) continue;
      const windows: WorkspaceMenuKey[] = [];
      for (const value of group.windows) {
        if (typeof value !== "string" || !isWorkspaceWindowKey(value)) continue;
        if (!open.has(value) || seenWindows.has(value)) continue;
        seenWindows.add(value);
        windows.push(value);
      }
      if (!windows.length) continue;
      const active = typeof group.active === "string" && windows.includes(group.active as WorkspaceMenuKey)
        ? (group.active as WorkspaceMenuKey)
        : windows[0];
      let id = typeof group.id === "string" && group.id.trim() ? group.id.trim() : "";
      if (!id || seenIds.has(id)) id = nextId("group", [...takenGroupIds]);
      seenIds.add(id);
      takenGroupIds.push(id);
      groups.push({ id, windows, active });
    }
    if (!groups.length) continue;
    let id = typeof band.id === "string" && band.id.trim() ? band.id.trim() : "";
    if (!id || seenIds.has(id)) id = nextId("band", bands.map((item) => item.id));
    seenIds.add(id);
    bands.push({ id, groups });
  }
  if (!bands.length) return null;
  const widths: Record<string, number[]> = {};
  const storedWidths = record.widths && typeof record.widths === "object" && !Array.isArray(record.widths)
    ? (record.widths as Record<string, unknown>)
    : {};
  for (const band of bands) {
    widths[band.id] = asNumberArray(storedWidths[band.id], band.groups.length);
  }
  return { bands, heights: asNumberArray(record.heights, bands.length), widths };
}

/**
 * The arrangement is a browser-local presentation preference, scoped to the project tab that owns it, the
 * same way the open-window set is (workspace-windows.ts:181-183). Nothing is sent to the server: tiling a
 * window changes how the workspace is divided, not what the project stores.
 */
export function readTabGroupArrangement(
  projectId: string,
  openWindows: readonly WorkspaceMenuKey[],
  active: WorkspaceMenuKey | null,
  storage: PreferenceStorage | null = browserStorage(),
): TabGroupArrangement {
  const decoded = decodeTabGroupArrangement(readStoredValue(tabGroupStorageKey(projectId), storage), openWindows);
  if (!decoded) return createTabGroupArrangement(openWindows, active);
  return syncTabGroupArrangement(decoded, openWindows, active);
}

export function rememberTabGroupArrangement(
  projectId: string,
  arrangement: TabGroupArrangement,
  openWindows: readonly WorkspaceMenuKey[],
  active: WorkspaceMenuKey | null,
  storage: PreferenceStorage | null = browserStorage(),
): void {
  const synced = syncTabGroupArrangement(arrangement, openWindows, active);
  if (!isTabGroupTiled(synced)) {
    // Untiling is the default; keeping no row means a fresh browser reads the same thing.
    writeStoredValue(tabGroupStorageKey(projectId), null, storage);
    return;
  }
  writeStoredValue(tabGroupStorageKey(projectId), encodeTabGroupArrangement(synced), storage);
}

function browserStorage(): PreferenceStorage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}
