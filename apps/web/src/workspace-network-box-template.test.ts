import assert from "node:assert/strict";
import test from "node:test";

import {
  buildActivityNetwork,
  layoutActivityNetwork,
  renderActivityNetwork,
  activityNetworkFieldValue,
} from "./workspace-network.js";
import {
  NETWORK_BOX_DEFAULT_BOX_COLOR,
  NETWORK_BOX_DEFAULT_BACK_COLOR,
  NETWORK_BOX_FIELDS,
  NETWORK_BOX_MAX_FIELDS,
  NETWORK_OPTIONS_DEFAULTS,
  networkBoxFontCss,
  networkBoxPreset,
  networkBoxSize,
  networkOptionsStorageKey,
  normalizeNetworkBoxTemplate,
  normalizeNetworkOptions,
  readNetworkOptions,
  renderNetworkBoxPreview,
  renderNetworkOptionsBody,
  renderNetworkOptionsDialog,
} from "./workspace-network-options.js";
import { renderMainWorkspace } from "./workspace-view.js";
import { createWorkspaceState, withActivities, withRelationships } from "./workspace-model.js";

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

function activity(id: string, name: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    wbsId: "W-1",
    code: id,
    name,
    cells: { duration: 5, "activity.total_float": 2 },
    gantt: {
      start: "2026-10-01",
      finish: "2026-10-06",
      progressPercent: 40,
      critical: true,
    },
    ...extra,
  };
}

function relationship(id: string, predecessorId: string, successorId: string) {
  return { id, predecessorId, successorId, type: "FS" as const, lagValue: "0", lagUnit: "working-day", recordRevision: 1 };
}

const CUSTOM_TEMPLATE = {
  preset: "custom",
  fields: [
    { field: "id", width: 150, height: 18 },
    { field: "name", width: 210, height: 18 },
    { field: "start", width: 120, height: 18 },
    { field: "progress", width: 60, height: 18 },
  ],
  totalWidth: 260,
  fontFamily: "Arial",
  backColor: "#f0f0f0",
  boxColor: "#112233",
};

test("box template defaults and normalization follow Help's Activity Box Template controls", () => {
  assert.deepEqual(NETWORK_BOX_FIELDS.map((entry) => entry.id), [
    "id", "code", "name", "progress", "start", "finish", "duration", "total_float", "critical",
  ]);
  const defaults = NETWORK_OPTIONS_DEFAULTS.boxTemplate;
  assert.deepEqual(defaults, {
    preset: "default",
    fields: [
      { field: "id", width: 150, height: 18 },
      { field: "name", width: 170, height: 18 },
    ],
    totalWidth: 190,
    fontFamily: "ui-monospace",
    backColor: null,
    boxColor: null,
  });
  assert.deepEqual(networkBoxSize(defaults), { width: 190, height: 62 });
  assert.deepEqual(networkBoxPreset("compact"), {
    preset: "compact",
    fields: [{ field: "id", width: 140, height: 18 }],
    totalWidth: 170,
    fontFamily: "ui-monospace",
    backColor: null,
    boxColor: null,
  });
  assert.equal(networkBoxFontCss("Arial"), "Arial, sans-serif");
  assert.match(networkBoxFontCss("unknown"), /ui-monospace/);

  const raw = {
    preset: "custom",
    fields: [
      { field: "id", width: 9999, height: 1 },
      { field: "unknown", width: 100, height: 20 },
      { field: "duration", width: "not-a-number", height: "30" },
    ],
    totalWidth: 9999,
    fontFamily: "Comic Sans",
    backColor: "#ABCDEF",
    boxColor: "red",
  };
  assert.deepEqual(normalizeNetworkBoxTemplate(raw), {
    preset: "custom",
    fields: [
      { field: "id", width: 480, height: 12 },
      { field: "duration", width: 150, height: 30 },
    ],
    totalWidth: 480,
    fontFamily: "ui-monospace",
    backColor: "#abcdef",
    boxColor: null,
  });
  // No usable field falls back to the default template; unknown preset becomes custom.
  assert.equal(normalizeNetworkBoxTemplate({ fields: [{ field: "nope" }] }).fields.length, 2);
  assert.equal(normalizeNetworkBoxTemplate({ preset: "weird" }).preset, "custom");
  // The template never grows past the field cap.
  const many = Array.from({ length: 30 }, () => ({ field: "id", width: 100, height: 18 }));
  assert.equal(normalizeNetworkBoxTemplate({ fields: many }).fields.length, NETWORK_BOX_MAX_FIELDS);
  // Taller fields grow the box; total width sets its width.
  assert.deepEqual(
    networkBoxSize({ totalWidth: 320, fields: [{ field: "id", width: 100, height: 30 }, { field: "name", width: 100, height: 30 }, { field: "start", width: 100, height: 30 }] }),
    { width: 320, height: 110 },
  );
});

test("options stored before the box template existed upgrade to the default template", () => {
  const storage = memoryStorage();
  const context = { tenant_id: "t", project_id: "p" };
  storage.rows.set(networkOptionsStorageKey(context), JSON.stringify({ organize: "centered", verticalSpacing: 2 }));
  const loaded = readNetworkOptions(storage, context);
  assert.equal(loaded.organize, "centered");
  assert.equal(loaded.verticalSpacing, 2);
  assert.deepEqual(loaded.boxTemplate, NETWORK_OPTIONS_DEFAULTS.boxTemplate);
  const normalized = normalizeNetworkOptions({ boxTemplate: CUSTOM_TEMPLATE });
  assert.equal(normalized.boxTemplate.totalWidth, 260);
  assert.equal(normalized.boxTemplate.fields.length, 4);
});

test("Activity Box Template tab renders Help's fields, template, preview, total width and Font & Colors", () => {
  const options = normalizeNetworkOptions({ boxTemplate: CUSTOM_TEMPLATE });
  const body = renderNetworkOptionsBody("en", options, "box-template");
  assert.match(body, /data-network-options-tab="box-template" aria-selected="true"/);
  assert.match(body, /data-network-options-tab="layout" aria-selected="false"/);
  assert.match(body, /data-network-options-panel="box-template" role="tabpanel">/);
  assert.match(body, /data-network-options-panel="layout" role="tabpanel" hidden>/);
  assert.match(body, /Activity Box Template/);
  assert.match(body, /data-network-box-preset>/);
  assert.match(body, /value="default"/);
  assert.match(body, /value="compact"/);
  assert.match(body, /value="custom" selected/);
  assert.match(body, /data-network-box-sample/);
  assert.match(body, /data-network-box-sample-field="start"/);
  assert.equal((body.match(/data-network-box-field-row/g) ?? []).length, 4);
  assert.match(body, /data-network-box-field data-index="0"/);
  assert.match(body, /data-network-box-field-width data-index="0"[^>]*value="150"/);
  assert.match(body, /data-network-box-field-height data-index="0"[^>]*value="18"/);
  assert.match(body, /data-network-box-move="up" data-index="0"/);
  assert.match(body, /data-network-box-move="down" data-index="3"/);
  assert.match(body, /data-network-box-delete data-index="0"/);
  assert.match(body, /data-network-box-add/);
  assert.match(body, /data-network-box-total-width[^>]*value="260"/);
  assert.match(body, /data-network-box-font/);
  assert.match(body, /data-network-box-back[^>]*value="#f0f0f0"/);
  assert.match(body, /data-network-box-box[^>]*value="#112233"/);
  assert.match(body, /data-network-options-apply/);
  assert.match(body, /data-network-options-ok/);
  assert.match(body, /data-network-options-cancel/);

  const preview = renderNetworkBoxPreview(CUSTOM_TEMPLATE, "en");
  assert.match(preview, /width="260" height="92"/);
  assert.match(preview, /data-network-box-sample-field="name"[^>]*>Sample activity</);
  assert.match(preview, /style="fill:#112233;stroke:#9db4cc"/);
  assert.match(preview, /style="background-color:#f0f0f0"/);
  assert.match(preview, /font-family:Arial, sans-serif/);

  const defaultsPreview = renderNetworkBoxPreview(NETWORK_OPTIONS_DEFAULTS.boxTemplate, "en");
  assert.match(defaultsPreview, new RegExp(NETWORK_BOX_DEFAULT_BACK_COLOR));
  assert.match(defaultsPreview, new RegExp(NETWORK_BOX_DEFAULT_BOX_COLOR));

  const fa = renderNetworkOptionsDialog("fa-IR", options);
  assert.match(fa, /الگوی کادر فعالیت/);
  assert.match(fa, /قلم و رنگ‌ها/);
  assert.match(fa, /عرض کل/);
});

test("activity fields resolve from the loaded row and render through the custom template", () => {
  const row = activity("A", "Design");
  assert.equal(activityNetworkFieldValue(row, "id"), "A");
  assert.equal(activityNetworkFieldValue(row, "code"), "A");
  assert.equal(activityNetworkFieldValue(row, "name"), "Design");
  assert.equal(activityNetworkFieldValue(row, "progress"), "40%");
  assert.equal(activityNetworkFieldValue(row, "start"), "2026-10-01");
  assert.equal(activityNetworkFieldValue(row, "finish"), "2026-10-06");
  assert.equal(activityNetworkFieldValue(row, "duration"), "5");
  assert.equal(activityNetworkFieldValue(row, "total_float"), "2");
  assert.equal(activityNetworkFieldValue(row, "critical"), "Yes");
  assert.equal(activityNetworkFieldValue(row, "critical", "fa-IR"), "بله");
  const bare = { id: "B", wbsId: "W-1", code: "", name: "Bare", cells: {} };
  assert.equal(activityNetworkFieldValue(bare, "code"), "B");
  assert.equal(activityNetworkFieldValue(bare, "start"), "—");
  assert.equal(activityNetworkFieldValue(bare, "duration"), "—");

  const html = renderActivityNetwork(
    [activity("A", "Design"), activity("B", "Build")],
    [relationship("R1", "A", "B")],
    "en",
    null,
    1,
    "",
    { options: { ...NETWORK_OPTIONS_DEFAULTS, boxTemplate: CUSTOM_TEMPLATE } },
  );
  assert.match(html, /data-network-box-template="custom" data-network-box-width="260" data-network-box-height="92"/);
  assert.match(html, /data-network-base-width="668"/);
  assert.match(html, /data-network-box-field="id"[^>]*>A</);
  assert.match(html, /data-network-box-field="name"[^>]*>Design</);
  assert.match(html, /data-network-box-field="start"[^>]*>2026-10-01</);
  assert.match(html, /data-network-box-field="progress"[^>]*>40%</);
  assert.match(html, /<rect class="cp-network-node-surface" x="26" y="26" width="260" height="92" rx="8" style="fill:#112233" \/>/);
  assert.match(html, /class="cp-network-scroll" dir="ltr" style="background-color:#f0f0f0"/);
  assert.match(html, /data-network-box-field="name"[^>]*style="font-family:Arial, sans-serif"/);
  // The template already carries progress, so the separate Show Progress overlay is not duplicated.
  assert.doesNotMatch(html, /cp-network-node-status/);
});

test("default box template keeps the 190×62 geometry and Show Progress overlay", () => {
  const html = renderActivityNetwork(
    [activity("A", "Design"), activity("B", "Build")],
    [relationship("R1", "A", "B")],
    "en",
    null,
    1,
    "",
  );
  assert.match(html, /data-network-box-template="default" data-network-box-width="190" data-network-box-height="62"/);
  assert.match(html, /data-network-base-width="528"/);
  assert.match(html, /data-network-box-field="id"[^>]*>A</);
  assert.match(html, /data-network-box-field="name"[^>]*>Design</);
  assert.match(html, /class="cp-network-node-status"[^>]*>40%</);
  assert.doesNotMatch(html, /data-network-box-field="progress"/);
  const compact = renderActivityNetwork(
    [activity("A", "Design")],
    [],
    "en",
    null,
    1,
    "",
    { options: { boxTemplate: networkBoxPreset("compact") } },
  );
  assert.match(compact, /data-network-box-template="compact" data-network-box-width="170" data-network-box-height="62"/);
  assert.match(compact, /data-network-box-field="id"[^>]*>A</);
  assert.doesNotMatch(compact, /data-network-box-field="name"/);
});

test("box height and Total Width feed the layout so boxes never overlap", () => {
  const model = buildActivityNetwork([activity("A", "A"), activity("B", "B")], [relationship("R1", "A", "B")]);
  const defaultValue = layoutActivityNetwork(model, NETWORK_OPTIONS_DEFAULTS);
  const taller = layoutActivityNetwork(model, {
    boxTemplate: { ...CUSTOM_TEMPLATE, fields: [{ field: "id", width: 100, height: 60 }, { field: "name", width: 100, height: 60 }] },
  });
  assert.equal(taller.positions.A?.x, 26);
  assert.equal(taller.positions.B?.x, 26 + 260 + 96);
  assert.ok(taller.height > defaultValue.height);
  // Row pitch uses the taller box too: two nodes on the same level are separated by box height + row gap.
  const twoRows = buildActivityNetwork([activity("A", "A"), activity("B", "B")], []);
  const rows = layoutActivityNetwork(twoRows, {
    boxTemplate: { totalWidth: 200, fields: [{ field: "id", width: 100, height: 30 }, { field: "name", width: 100, height: 30 }] },
  });
  const ys = Object.values(rows.positions).map((position) => position.y).sort((a, b) => a - b);
  assert.equal(ys[1], ys[0]! + 20 + 60 + 18);
});

test("the workspace flattens a stored box template through the same options path", () => {
  const store = new Map<string, string>();
  const previousWindow = (globalThis as { window?: unknown }).window;
  (globalThis as { window?: unknown }).window = {
    localStorage: {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
    },
  };
  try {
    store.set("cubi:workspace:top-layout:tenant-1:project-1:schedule", "activity-network");
    store.set(networkOptionsStorageKey({ tenant_id: "tenant-1", project_id: "project-1" }), JSON.stringify({
      boxTemplate: CUSTOM_TEMPLATE,
    }));
    let state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
    state = withActivities(state, [activity("A", "Design"), activity("B", "Build")]);
    state = withRelationships(state, [relationship("R1", "A", "B")]);
    const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
    renderMainWorkspace(container as unknown as HTMLElement, state);
    assert.match(container.innerHTML, /data-network-box-template="custom" data-network-box-width="260" data-network-box-height="92"/);
    assert.match(container.innerHTML, /data-network-box-field="progress"[^>]*>40%</);
    assert.match(container.innerHTML, /style="fill:#112233"/);
  } finally {
    if (previousWindow === undefined) delete (globalThis as { window?: unknown }).window;
    else (globalThis as { window?: unknown }).window = previousWindow;
  }
});
