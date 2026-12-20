import assert from "node:assert/strict";
import test from "node:test";

import {
  NETWORK_LAYOUT_FORMAT,
  NETWORK_LAYOUT_MAX_POSITIONS,
  NETWORK_OPTIONS_DEFAULTS,
  applyNetworkLayoutFile,
  buildNetworkLayoutFile,
  networkLayoutErrorMessage,
  networkLayoutFileName,
  networkLayoutNameTaken,
  networkLayoutNamesStorageKey,
  parseNetworkLayoutFile,
  readNetworkLayoutFile,
  readNetworkLayoutNames,
  readNetworkOptions,
  readNetworkPositions,
  rememberNetworkLayoutName,
  renderOpenNetworkPositionsDialog,
  renderSaveNetworkPositionsDialog,
  sanitizeNetworkLayoutName,
  serializeNetworkLayoutFile,
} from "./workspace-network-options.js";
import { createWorkspaceState, withActivities, withRelationships } from "./workspace-model.js";
import { renderMainWorkspace, workspaceMenuItems, type WorkspaceContextTarget } from "./workspace-view.js";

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

const CONTEXT = { tenant_id: "tenant-1", project_id: "project-1" };
const OPTIONS = {
  ...NETWORK_OPTIONS_DEFAULTS,
  organize: "centered" as const,
  verticalSpacing: 2,
  boxTemplate: {
    preset: "custom" as const,
    fields: [
      { field: "id" as const, width: 150, height: 18 },
      { field: "start" as const, width: 120, height: 20 },
    ],
    totalWidth: 240,
    fontFamily: "Arial",
    backColor: "#f0f0f0",
    boxColor: "#112233",
  },
};

function activity(id: string, name: string) {
  return { id, wbsId: "W-1", code: id, name, cells: {} };
}

function relationship(id: string, predecessorId: string, successorId: string) {
  return { id, predecessorId, successorId, type: "FS" as const, lagValue: "0", lagUnit: "working-day", recordRevision: 1 };
}

test("an ANP layout file round-trips options, template, positions and the positioned list", () => {
  const raw = serializeNetworkLayoutFile({
    name: "  Night shift / v2  ",
    options: OPTIONS,
    positions: { A: { x: 26, y: 26 }, B: { x: 500, y: 210 } },
    positioned: ["B", "missing", "B"],
  });
  const parsed = parseNetworkLayoutFile(raw);
  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.equal(parsed.file.format, NETWORK_LAYOUT_FORMAT);
  assert.equal(parsed.file.name, "Night shift v2");
  assert.equal(parsed.file.options.organize, "centered");
  assert.equal(parsed.file.options.verticalSpacing, 2);
  assert.deepEqual(parsed.file.options.boxTemplate, OPTIONS.boxTemplate);
  assert.deepEqual(parsed.file.positions, { A: { x: 26, y: 26 }, B: { x: 500, y: 210 } });
  assert.deepEqual(parsed.file.positioned, ["B"]);
  assert.equal(parseNetworkLayoutFile(serializeNetworkLayoutFile({ ...parsed.file })).ok, true);
});

test("layout names and filenames are sanitized and invalid files are refused by code", () => {
  assert.equal(sanitizeNetworkLayoutFileSafe(" night / shift : 1 "), "night shift 1");
  assert.equal(networkLayoutFileName("night/shift"), "night shift.anp");
  assert.equal(networkLayoutFileName(""), "activity-network.anp");
  assert.deepEqual(parseNetworkLayoutFile("{not json"), { ok: false, error: "NETWORK_LAYOUT_FILE_INVALID" });
  assert.deepEqual(parseNetworkLayoutFile("[]"), { ok: false, error: "NETWORK_LAYOUT_FILE_INVALID" });
  assert.deepEqual(parseNetworkLayoutFile(JSON.stringify({ format: "other.v1", name: "x" })), {
    ok: false,
    error: "NETWORK_LAYOUT_FORMAT_UNSUPPORTED",
  });
  assert.deepEqual(parseNetworkLayoutFile(JSON.stringify({ format: NETWORK_LAYOUT_FORMAT, name: "  " })), {
    ok: false,
    error: "NETWORK_LAYOUT_NAME_REQUIRED",
  });
  const huge: Record<string, { x: number; y: number }> = {};
  for (let index = 0; index <= NETWORK_LAYOUT_MAX_POSITIONS; index += 1) huge[`A${index}`] = { x: 0, y: 0 };
  assert.deepEqual(
    parseNetworkLayoutFile(JSON.stringify({ format: NETWORK_LAYOUT_FORMAT, name: "Big", positions: huge, positioned: [] })),
    { ok: false, error: "NETWORK_LAYOUT_TOO_LARGE" },
  );
  const built = buildNetworkLayoutFile({ name: "", options: OPTIONS, positions: {} });
  assert.equal(built.name, "Activity Network");
  assert.deepEqual(built.positioned, []);
});

function sanitizeNetworkLayoutFileSafe(value: string): string {
  return sanitizeNetworkLayoutName(value);
}

test("readNetworkLayoutFile reads file text and fails closed on a missing or throwing reader", async () => {
  const content = serializeNetworkLayoutFile({ name: "Shift", options: OPTIONS, positions: { A: { x: 1, y: 2 } }, positioned: ["A"] });
  const ok = await readNetworkLayoutFile({ text: async () => content });
  assert.equal(ok.ok, true);
  if (ok.ok) assert.equal(ok.file.name, "Shift");
  assert.deepEqual(await readNetworkLayoutFile({ text: async () => "{bad" }), { ok: false, error: "NETWORK_LAYOUT_FILE_INVALID" });
  assert.deepEqual(await readNetworkLayoutFile({ text: async () => { throw new Error("denied"); } }), {
    ok: false,
    error: "NETWORK_LAYOUT_FILE_INVALID",
  });
  assert.deepEqual(await readNetworkLayoutFile(null), { ok: false, error: "NETWORK_LAYOUT_FILE_INVALID" });
});

test("saved layout names stay unique per project/window in browser storage", () => {
  const storage = memoryStorage();
  assert.equal(networkLayoutNamesStorageKey(CONTEXT), "cubi:workspace:network-layout-names:v1:tenant-1:project-1:schedule");
  assert.deepEqual(readNetworkLayoutNames(storage, CONTEXT), []);
  assert.equal(networkLayoutNameTaken(storage, CONTEXT, "schedule", "Shift"), false);
  assert.deepEqual(rememberNetworkLayoutName(storage, CONTEXT, "schedule", "Shift"), ["Shift"]);
  assert.equal(networkLayoutNameTaken(storage, CONTEXT, "schedule", " shift "), true);
  assert.deepEqual(rememberNetworkLayoutName(storage, CONTEXT, "schedule", "Shift"), ["Shift"], "a repeat does not duplicate");
  assert.deepEqual(readNetworkLayoutNames(storage, { ...CONTEXT, project_id: "other" }), []);
  storage.rows.set(networkLayoutNamesStorageKey(CONTEXT), "not-json");
  assert.deepEqual(readNetworkLayoutNames(storage, CONTEXT), []);
});

test("applying a layout file writes its options and only positioned boxes that exist in the project", () => {
  const storage = memoryStorage();
  const parsed = parseNetworkLayoutFile(serializeNetworkLayoutFile({
    name: "Shift",
    options: OPTIONS,
    positions: { A: { x: 10, y: 20 }, B: { x: 30, y: 40 }, GONE: { x: 50, y: 60 } },
    positioned: ["B", "GONE"],
  }));
  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.equal(readNetworkOptions(storage, CONTEXT).organize, "top");
  assert.deepEqual(readNetworkPositions(storage, CONTEXT), {});
  const applied = applyNetworkLayoutFile(storage, CONTEXT, "schedule", parsed.file, new Set(["A", "B"]));
  assert.equal(applied.options.organize, "centered");
  assert.equal(applied.options.boxTemplate.totalWidth, 240);
  assert.deepEqual(applied.positions, { B: { x: 30, y: 40 } });
  assert.deepEqual(readNetworkPositions(storage, CONTEXT), { B: { x: 30, y: 40 } });
  assert.equal(readNetworkOptions(storage, CONTEXT).verticalSpacing, 2);
});

test("Save/Open Network Positions dialogs carry Help's name field, file picker and localised errors", () => {
  const save = renderSaveNetworkPositionsDialog("en", "Activity Network");
  assert.match(save, /data-network-save-positions-dialog/);
  assert.match(save, /Save Network Positions/);
  assert.match(save, /data-network-save-positions-name[^>]*maxlength="80"[^>]*value="Activity Network"/);
  assert.match(save, /data-network-save-positions-save/);
  assert.match(save, /data-network-positions-cancel/);
  assert.match(save, /data-network-save-positions-error/);
  assert.match(save, /never carries project data/);
  const open = renderOpenNetworkPositionsDialog("en");
  assert.match(open, /data-network-open-positions-dialog/);
  assert.match(open, /Open Network Positions/);
  assert.match(open, /type="file" data-network-open-positions-file accept="\.anp,\.json,application\/json"/);
  assert.match(open, /data-network-open-positions-open/);
  assert.match(open, /data-network-open-positions-error/);
  const fa = renderSaveNetworkPositionsDialog("fa-IR", "شبکه");
  assert.match(fa, /ذخیرهٔ موقعیت‌های شبکه/);
  assert.match(fa, /data-network-save-positions-save/);
  const faOpen = renderOpenNetworkPositionsDialog("fa-IR");
  assert.match(faOpen, /بازکردن موقعیت‌های شبکه/);
  assert.match(networkLayoutErrorMessage("en", "NETWORK_LAYOUT_FORMAT_UNSUPPORTED"), /not a CUBI Activity Network layout/);
  assert.match(networkLayoutErrorMessage("fa-IR", "NETWORK_LAYOUT_NAME_TAKEN"), /پیش‌تر در این مرورگر ذخیره شده/);
  assert.match(networkLayoutErrorMessage("en", "NETWORK_LAYOUT_FILE_INVALID"), /could not be read/);
});

test("Layout Options exposes Help's Save and Open Network Positions entries only with loaded network logic", () => {
  const previousWindow = (globalThis as { window?: unknown }).window;
  const store = new Map<string, string>();
  (globalThis as { window?: unknown }).window = {
    localStorage: { getItem: (key: string) => store.get(key) ?? null, setItem: (key: string, value: string) => store.set(key, value) },
  };
  try {
    let state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
    state = withActivities(state, [activity("A", "Kickoff"), activity("B", "Design")]);
    const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
    renderMainWorkspace(container as unknown as HTMLElement, state);
    assert.doesNotMatch(container.innerHTML, /data-network-save-positions/);
    state = withRelationships(state, [relationship("R1", "A", "B")]);
    renderMainWorkspace(container as unknown as HTMLElement, state);
    assert.match(container.innerHTML, /data-layout-options-dialog/);
    assert.match(container.innerHTML, /data-network-save-positions[^>]*>Save Network Positions…</);
    assert.match(container.innerHTML, /data-network-open-positions[^>]*>Open Network Positions…</);

    const record = { state, options: {} };
    const empty: WorkspaceContextTarget = { kind: "network-empty", anchor: {} as HTMLElement };
    const commands = workspaceMenuItems(record as never, empty).map((item) => item.command);
    assert.ok(commands.includes("network-save-positions"));
    assert.ok(commands.includes("network-open-positions"));
  } finally {
    if (previousWindow === undefined) delete (globalThis as { window?: unknown }).window;
    else (globalThis as { window?: unknown }).window = previousWindow;
  }
});
