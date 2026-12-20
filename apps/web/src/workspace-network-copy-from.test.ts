import assert from "node:assert/strict";
import test from "node:test";

import {
  NETWORK_LAYOUT_FORMAT,
  NETWORK_OPTIONS_DEFAULTS,
  buildNetworkLayoutFile,
  parseNetworkLayoutObject,
  renderCopyFromDialog,
  renderNetworkOptionsBody,
  serializeNetworkLayoutFile,
  type NetworkCopySource,
} from "./workspace-network-options.js";
import { buildActivityNetworkLayoutMetadata } from "./workspace-view.js";
import { createWorkspaceState, withActivities, withRelationships } from "./workspace-model.js";
import { networkOptionsStorageKey, storeNetworkOptions, storeNetworkPositions } from "./workspace-network-options.js";

const CONTEXT = { tenant_id: "tenant-1", project_id: "project-1" };

function activity(id: string, name: string) {
  return { id, wbsId: "W-1", code: id, name, cells: {} };
}

function relationship(id: string, predecessorId: string, successorId: string) {
  return { id, predecessorId, successorId, type: "FS" as const, lagValue: "0", lagUnit: "working-day", recordRevision: 1 };
}

test("stored layout metadata parses only well-formed Activity Network settings", () => {
  const file = buildNetworkLayoutFile({
    name: "Project Layout",
    options: { ...NETWORK_OPTIONS_DEFAULTS, organize: "centered", verticalSpacing: 1.5 },
    positions: { A: { x: 26, y: 26 }, B: { x: 400, y: 120 } },
    positioned: ["B"],
  });
  assert.equal(file.format, NETWORK_LAYOUT_FORMAT);
  const parsed = parseNetworkLayoutObject(JSON.parse(JSON.stringify(file)));
  assert.ok(parsed);
  assert.equal(parsed?.name, "Project Layout");
  assert.equal(parsed?.options.organize, "centered");
  assert.equal(parsed?.options.verticalSpacing, 1.5);
  assert.deepEqual(parsed?.positions, { A: { x: 26, y: 26 }, B: { x: 400, y: 120 } });
  assert.deepEqual(parsed?.positioned, ["B"]);
  assert.equal(parseNetworkLayoutObject(null), null);
  assert.equal(parseNetworkLayoutObject({ format: "other", name: "x" }), null);
  assert.equal(parseNetworkLayoutObject({ format: NETWORK_LAYOUT_FORMAT, name: "" }), null);
  assert.equal(parseNetworkLayoutObject("not an object"), null);
});

test("Copy From dialog lists stored layouts and disables layouts without Activity Network settings", () => {
  const file = buildNetworkLayoutFile({
    name: "User Layout",
    options: { ...NETWORK_OPTIONS_DEFAULTS, order: "shortest-top" },
    positions: { A: { x: 10, y: 10 } },
    positioned: ["A"],
  });
  const sources: NetworkCopySource[] = [
    { scope: "project", name: "Project Layout", revision: 2, layout: null },
    { scope: "user", name: "User Layout", revision: 5, layout: file },
  ];
  const html = renderCopyFromDialog("en", sources);
  assert.match(html, /data-network-copy-from-dialog/);
  assert.match(html, /Copy From/);
  assert.match(html, /Select the layout containing the Activity Network settings/);
  assert.equal((html.match(/data-network-copy-source-row/g) ?? []).length, 2);
  assert.match(html, /data-network-copy-source value="0" disabled/);
  assert.match(html, /Project layout — Project Layout <small>\(rev 2\)<\/small>/);
  assert.match(html, /This layout does not carry Activity Network settings\./);
  assert.match(html, /data-network-copy-source value="1">/);
  assert.match(html, /User layout — User Layout/);
  assert.match(html, /data-network-copy-from-open/);
  assert.match(html, /data-network-copy-from-cancel/);
  assert.match(html, /data-network-copy-from-error/);

  const empty = renderCopyFromDialog("en", []);
  assert.match(empty, /data-network-copy-from-empty/);
  assert.match(empty, /No saved activity layout is available to copy from\./);
  const fa = renderCopyFromDialog("fa-IR", sources);
  assert.match(fa, /کپی از/);
  assert.match(fa, /چیدمان کاربر/);
  assert.match(fa, /این چیدمان تنظیمات شبکهٔ فعالیت را در خود ندارد/);
});

test("Activity Network Options exposes Help's Copy From button", () => {
  const body = renderNetworkOptionsBody("en", NETWORK_OPTIONS_DEFAULTS, "layout");
  assert.match(body, /data-network-options-copy-from[^>]*>Copy From…</);
  const fa = renderNetworkOptionsBody("fa-IR", NETWORK_OPTIONS_DEFAULTS, "layout");
  assert.match(fa, /data-network-options-copy-from[^>]*>کپی از…</);
});

test("saving a layout metadata snapshot carries the current network options and positions", () => {
  const store = new Map<string, string>();
  const storage = {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
  } as unknown as Storage;
  const previousWindow = (globalThis as { window?: unknown }).window;
  (globalThis as { window?: unknown }).window = { localStorage: storage };
  try {
    let state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
    state = withActivities(state, [activity("A", "Kickoff"), activity("B", "Design")]);
    state = withRelationships(state, [relationship("R1", "A", "B")]);
    storeNetworkOptions(
      storage,
      CONTEXT,
      "schedule",
      { ...NETWORK_OPTIONS_DEFAULTS, organize: "centered", boxTemplate: { preset: "compact", totalWidth: 210 } },
    );
    storeNetworkPositions(
      storage,
      CONTEXT,
      "schedule",
      { B: { x: 500, y: 300 } },
    );
    const container = { querySelectorAll: () => [] };
    const file = buildActivityNetworkLayoutMetadata(container as unknown as HTMLElement, state, "Project Layout");
    assert.equal(file.name, "Project Layout");
    assert.equal(file.options.organize, "centered");
    assert.equal(file.options.boxTemplate.preset, "compact");
    assert.equal(file.options.boxTemplate.totalWidth, 210);
    assert.deepEqual(file.positioned, ["B"]);
    assert.deepEqual(file.positions.B, { x: 500, y: 300 });
    assert.equal(file.positions.A?.x, 26);
    const round = parseNetworkLayoutObject(JSON.parse(serializeNetworkLayoutFile({ ...file })));
    assert.ok(round);
    assert.equal(round?.options.organize, "centered");
    assert.ok(store.has(networkOptionsStorageKey(CONTEXT)));
  } finally {
    if (previousWindow === undefined) delete (globalThis as { window?: unknown }).window;
    else (globalThis as { window?: unknown }).window = previousWindow;
  }
});
