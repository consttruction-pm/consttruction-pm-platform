#!/usr/bin/env node
/**
 * TOOLS-002 browser witness: Tools > Disable Auto-Reorganization observed in the served Preview.
 *
 * Help v26 Ch.11 says "By default, when you add, edit, or remove data in a window (for example, the
 * Activities or Projects window), the module automatically reorganizes data in the active window
 * according to the group and sort criteria specified for the window. You can disable this feature
 * temporarily per view (Tools, Disable Auto-Reorganization)" (engineering pages.txt:24287-24291,
 * printed page 26 of 31), that "A square outline surrounding the icon on the menu or in the toolbar
 * indicates that Auto-Reorganization is currently disabled" (:24329-24330), that the switch acts on the
 * active window only (:24338-24339), and that "when you change views, apply a filter, cut, copy, paste,
 * or refresh data, P6 Professional will reorganize the data, regardless of whether Disable
 * Auto-Reorganization is enabled or disabled" (:24299-24301).
 *
 * The unit suites already prove the controller and the shell (`workspace-auto-reorg.test.ts`,
 * `workspace-auto-reorg-shell.test.ts`). This file proves the part only the served app can prove: that
 * the <Shift>+<F12> chord reaches `main.ts`, that the command flips the real window's painted rows, and
 * that an activity created through the real POST joins the order the window shows instead of the order
 * the criteria would give it.
 *
 * Nothing is mocked. The runtime comes from `witness-boot.mjs` - `ensurePreview` attaches to `CUBI_PREVIEW_URL`
 * when one is exported and otherwise boots the same temporary SQLite preview
 * `python -m construction_pm.preview` builds, on a random port, `--reset`), the session is the product's
 * own persona login, and every value asserted here is painted in the DOM or written through the page's
 * own fetch calls. The run writes nothing into the repository: the report lands in the OS temp dir and
 * the gitignored `e2e/artifacts/` tree, per the owner's 2026-12-18 directive.
 *
 * HS-007 added the two fields the CI verdict step needs and were the reason this harness could not be witnessed:
 * `stampWitnessReport` writes `status` from the scenario list, and `testedCodeSha` binds the artifact to the code
 * state under test. Before it, a walk of all seven scenarios and a run that never reached its report step produced
 * artifacts the gate read identically, as `problems=[status_absent; testedCodeSha_absent]` (HS-003's booking).
 *
 * Usage:
 *   CUBI_PYTHON="<abs interpreter>" node apps/web/e2e/auto-reorg-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node apps/web/e2e/auto-reorg-v26.mjs   # against a running preview
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  waitForHttp,
} from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const PROJECT = "preview-rps-01";
// Clause 4 of the witness rule: an artifact has to name the code state it proves. The CI leg exports the
// sha it checked out; a local run binds whatever HEAD the worktree is on.
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const FIRST = { id: "E2E-AR-01", name: "AAA E2E auto-reorg first" };
const SECOND = { id: "E2E-AR-02", name: "AAA E2E auto-reorg second" };
const outDir = join(artifactsDir, "auto-reorg-v26");
const reportDir = join(tmpdir(), "auto-reorg-v26");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const scenarios = [];
const observations = [];

/** The cell that carries the activity name, resolved from the painted header row, never assumed. */
let nameColumn = null;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    // A clause with no surface to witness reports itself through this sentinel, so an untested
    // branch is recorded as a skip and never dressed up as a pass.
    if (details.__skipped) {
      record(id, name, "skipped", { reason: details.__skipped });
      return { skipped: true };
    }
    record(id, name, "pass", details);
    return details;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

/**
 * What the served grid actually offers: header ids and labels, and the toolbar's own sort/group state.
 *
 * The run records this before it asserts anything, so a layout whose name column is not the model's
 * default id shows up in the report instead of turning the order checks into a comparison of empty cells.
 */
async function gridShape(page) {
  return page.evaluate(`(() => {
    const grid = document.querySelector("#cp-activity-grid");
    if (!grid) return null;
    const sort = grid.querySelector("[data-activity-sort]");
    const group = grid.querySelector("[data-activity-group]");
    return {
      headers: [...grid.querySelectorAll("thead th[data-column-id]")].map((th) => ({
        id: th.dataset.columnId,
        label: (th.textContent || "").replace(/\\s+/g, " ").trim(),
      })),
      sortValue: sort ? sort.value : null,
      sortOptions: sort ? [...sort.options].map((option) => option.value) : [],
      groupValue: group ? group.value : null,
      rowCount: grid.querySelectorAll("tbody tr[data-activity-id]").length,
    };
  })()`);
}

/**
 * The Activities grid's painted order, read from the row nodes themselves.
 *
 * The name is taken from the cell whose `data-column-id` the header walk resolved, so a layout that
 * reorders or renames columns cannot make this probe read the wrong cell.
 */
async function paintedRows(page) {
  return page.evaluate(`(() => {
    const grid = document.querySelector("#cp-activity-grid");
    if (!grid) return null;
    const column = ${JSON.stringify(nameColumn ?? "")};
    const rows = [...grid.querySelectorAll("tbody tr[data-activity-id]")];
    return rows.map((row) => {
      const cell = column ? row.querySelector(\`[data-column-id="\${column}"]\`) : null;
      return {
        id: row.dataset.activityId,
        name: cell ? (cell.textContent || "").replace(/\\s+/g, " ").trim() : null,
        visible: row.getClientRects().length > 0,
      };
    });
  })()`);
}

async function waitRows(page, predicate, label, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await paintedRows(page);
    if (last && predicate(last)) return last;
    await sleep(200);
  }
  throw new Error(`TIMEOUT waiting for ${label}; painted ${(last ?? []).map((row) => row.id).join(",")}`);
}

/**
 * Puts the caret back on a painted grid row.
 *
 * Help's chord belongs to the window, and the shell keeps one typing rule for its command chords: while a
 * field owns the caret the key stays with the field (`<F5>` is covered by the same rule in
 * workspace-desktop-shell.test.ts). The scenario needs the grid focused the way an operator would have it
 * after finishing with the filter box, and it says so instead of hiding the step.
 */
async function focusGrid(page) {
  return page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    if (!row) return { focused: null, before: null };
    const previous = document.activeElement;
    const before = previous && previous.closest && previous.closest("input, textarea, select")
      ? (previous.getAttribute("data-activity-filter") !== null ? "activity-filter" : previous.tagName)
      : null;
    row.focus();
    const active = document.activeElement;
    return {
      before: before ? String(before) : null,
      focused: active ? active.tagName : null,
      onRow: Boolean(active && active.closest && active.closest("#cp-activity-grid")),
    };
  })()`);
}

/** The switch's two painted indicators: Help's menu check and the toolbar button's pressed state. */
async function switchState(page) {
  return page.evaluate(`(() => {
    const item = document.querySelector('[data-desktop-item="tools.auto-reorg"]');
    const button = document.querySelector('[data-toolbar-command="toolbar.auto-reorg"]');
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    return {
      menuPresent: Boolean(item),
      menuChecked: item ? item.getAttribute("aria-checked") === "true" || item.classList.contains("is-checked") : null,
      menuLabel: item ? (item.textContent || "").replace(/\\s+/g, " ").trim() : null,
      menuDisabled: item ? item.hasAttribute("disabled") || item.getAttribute("aria-disabled") === "true" : null,
      menuPainted: popup ? !popup.hidden && popup.getClientRects().length > 0 : false,
      toolbarPresent: Boolean(button),
      toolbarPressed: button ? button.getAttribute("aria-pressed") === "true" : null,
      toolbarGlyph: button ? Boolean(button.querySelector("svg path")) : false,
    };
  })()`);
}

/**
 * Opens the Tools menu the way the shell binds it and reports what the row actually looks like while open.
 *
 * Help's indicator is on the menu as well as the toolbar ("A square outline surrounding the icon on the
 * menu or in the toolbar", engineering pages.txt:24329-24330), so the menu half is read from the painted
 * popup: the trigger's `aria-expanded`, the popup's rectangles, the row's check cell and its classes.
 */
async function openToolsMenu(page) {
  const clicked = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return false;
    trigger.click();
    return true;
  })()`);
  if (!clicked) return { triggerFound: false };
  await page.waitFor(
    `(() => { const p = document.querySelector('[data-desktop-popup="tools"]'); return Boolean(p && !p.hidden && p.getClientRects().length > 0); })()`,
    "Tools fly-out painted",
    8000,
  ).catch(() => null);
  return page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    const row = popup ? popup.querySelector('[data-desktop-item="tools.auto-reorg"]') : null;
    const check = row ? row.querySelector(".cp-menubar-item-check") : null;
    const box = row ? row.getBoundingClientRect() : null;
    return {
      triggerFound: true,
      triggerExpanded: trigger ? trigger.getAttribute("aria-expanded") === "true" : null,
      popupPainted: Boolean(popup && !popup.hidden && popup.getClientRects().length > 0),
      rowPainted: Boolean(row && box && box.width > 0 && box.height > 0),
      rowCheckedClass: row ? row.classList.contains("is-checked") : null,
      rowAriaChecked: row ? row.getAttribute("aria-checked") === "true" : null,
      checkGlyph: check ? (check.textContent || "").trim() : null,
    };
  })()`);
}

/** Help's chord, dispatched the way the browser dispatches it: raw key down and up with Shift held. */
async function pressShiftF12(page) {
  const base = { key: "F12", code: "F12", windowsVirtualKeyCode: 123, nativeVirtualKeyCode: 123 };
  const installed = await page.evaluate(`(() => {
    window.__t002 = { keydown: 0, prevented: false };
    const handler = (event) => {
      if (event.key !== "F12") return;
      window.__t002.keydown += 1;
      window.__t002.prevented = event.defaultPrevented;
    };
    // Registered last so the shell's own listener runs first and its preventDefault is visible here.
    document.addEventListener("keydown", handler, false);
    window.__t002Handler = handler;
    return true;
  })()`);
  assert(installed, "could not install the keydown observer");
  await page.cdp.send("Input.dispatchKeyEvent", { type: "rawKeyDown", modifiers: 8, ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", modifiers: 8, ...base });
  await sleep(700);
  return page.evaluate(`(() => {
    const seen = window.__t002 ?? null;
    if (window.__t002Handler) document.removeEventListener("keydown", window.__t002Handler);
    return seen;
  })()`);
}

async function typeInto(page, selector, value) {
  const typed = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return false;
    element.value = ${JSON.stringify(value)};
    element.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`);
  assert(typed, `${selector} not found for typing`);
  await sleep(500);
}

/**
 * Ask the served API, from inside the page's own session, whether the row it just created exists.
 *
 * A created activity that paints nowhere could mean the write never landed or that the client lost a row
 * the server has; only the server's own answer separates the two, so the probe asks it rather than
 * guessing from the DOM.
 */
async function serverActivities(page) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/activities`)}, { headers: { accept: "application/json" } });
    if (!response.ok) return { status: response.status, ids: null };
    const body = await response.json().catch(() => null);
    const items = Array.isArray(body) ? body : (body?.activities ?? body?.items ?? []);
    const ids = (Array.isArray(items) ? items : []).map((item) => item.activity_id ?? item.id ?? null).filter(Boolean);
    return { status: response.status, count: ids.length, ids: ids.slice(0, 40) };
  })()`, { awaitPromise: true });
}

async function createActivity(page, activity) {
  const before = apiWrites.length;
  await page.click("#cp-activity-grid [data-activity-create-open]");
  await page.waitFor(
    `(() => { const form = document.querySelector("[data-activity-create-form]"); return Boolean(form && form.getClientRects().length > 0); })()`,
    "activity create drawer",
  );
  await page.setInput("[data-activity-create-form] input[name='activity_id']", activity.id);
  await page.setInput("[data-activity-create-form] input[name='name']", activity.name);
  await page.setInput("[data-activity-create-form] input[name='duration_value']", "5");
  await page.evaluate(`(() => {
    const form = document.querySelector("[data-activity-create-form]");
    if (form) form.requestSubmit();
    return true;
  })()`);
  try {
    await waitRows(page, (rows) => rows.some((row) => row.id === activity.id), `created activity ${activity.id}`);
  } catch (error) {
    const server = await serverActivities(page);
    const detail = await page.evaluate(`(() => ({
      counts: document.querySelector("[data-activity-counts]")?.textContent?.replace(/\\s+/g, " ").trim() ?? null,
      notice: document.querySelector("[data-operation-notice],[data-scenario-operation-notice]")?.textContent?.replace(/\\s+/g, " ").trim() ?? null,
      drawerError: document.querySelector("[data-activity-create-form] [data-form-error], [data-activity-create-form] .cp-form-error")?.textContent?.trim() ?? null,
      group: document.querySelector("#cp-activity-grid [data-activity-group]")?.value ?? null,
      sort: document.querySelector("#cp-activity-grid [data-activity-sort]")?.value ?? null,
    }))()`);
    throw new Error(`${error.message} | server ${JSON.stringify(server)} | page ${JSON.stringify(detail)}`);
  }
  return apiWrites.slice(before);
}

/**
 * A real ascending order: every name present, at least one strict increase, and no inversion.
 *
 * The strict pair is what keeps a grid of empty cells from passing, which is how the first draft of this
 * probe scored its S1 as a pass while reading no name at all.
 */
function isAscending(rows) {
  if (rows.length < 2) return false;
  if (rows.some((row) => !row.name)) return false;
  let strict = 0;
  for (let index = 1; index < rows.length; index += 1) {
    const compare = String(rows[index - 1].name).localeCompare(String(rows[index].name), "en");
    if (compare > 0) return false;
    if (compare < 0) strict += 1;
  }
  return strict > 0;
}

async function main() {
  let chrome = null;
  let url = baseUrl;
  let threw = null;
  let report = null;

  try {
    // The boot comes before the first request that needs a runtime: the witness workflow starts no preview, so an
    // attach-only harness resolved a port nobody was listening on.
    witness = await ensurePreview(baseUrl, log);
    url = witness.baseUrl;
    log(`Preview runtime: ${url}`);
    const health = await waitForHttp(`${url}/preview/health`, 15000);
    assert(health.status === "ok", "preview health status");

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const method = params.request?.method;
      if (method && method !== "GET") apiWrites.push({ method, url: params.request.url });
    });

    report = {
      contract: "cubi-tools002-auto-reorg.v1",
      baseUrl: url,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "matrix line 112 — TOOLS-002 Tools > Disable Auto-Reorganization",
      clauses: [
        "the window reorganizes on add by default",
        "the window keeps the group and sort criteria the operator chose across a data write",
        "the chord marks Help's menu check and the toolbar pressed state",
        "the created row keeps the shown order while the switch is off",
        "Help's always-reorganize action releases the hold and keeps the switch",
        "switching back on follows the criteria at once",
        "the switch belongs to one window only",
      ],
      project: PROJECT,
      scenarios,
      observations,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
    await sleep(900);

    // A flat, name-sorted scope makes "the criteria place" of a created row unambiguous. Group none and
    // sort name are both Help's always-reorganize actions, so they run before the switch is touched.
    await scenario("01", "the Activities grid sorts by Activity Name in the served app", async () => {
      const shape = await gridShape(page);
      assert(shape, "#cp-activity-grid is not in the served document");
      observations.push({ at: "before sort", ...shape });
      nameColumn = shape.headers.find((header) => /activity name|نام فعالیت|نام/i.test(header.label))?.id
        ?? (shape.headers.some((header) => header.id === "activity_name") ? "activity_name" : null);
      assert(nameColumn, `no activity-name column is painted; headers: ${shape.headers.map((h) => `${h.id}=${h.label}`).join(", ")}`);
      // The served select lists the layout's own criteria ids, which are the P6 field ids
      // ("activity.name"), not the model's column ids ("activity_name"), so the probe binds whichever
      // the running layout actually offers.
      const nameSort = ["activity.name", "activity_name", "name"].find((value) => shape.sortOptions.includes(value));
      assert(nameSort, `the served sort select offers no name criterion; options: ${shape.sortOptions.join(",")}`);
      await page.setSelect("#cp-activity-grid [data-activity-group]", "none");
      await sleep(400);
      await page.setSelect("#cp-activity-grid [data-activity-sort]", nameSort);
      await sleep(900);
      const after = await gridShape(page);
      observations.push({ at: "after sort", ...after });
      assert(after.sortValue === nameSort, `the sort select reads ${after.sortValue}, not ${nameSort}`);
      assert(after.groupValue === "none", `the group select reads ${after.groupValue}, not none`);
      const rows = await waitRows(page, (list) => list.length > 5 && list.every((row) => row.name), "the sorted scope to paint");
      assert(isAscending(rows), `the painted order is not the name order: ${rows.slice(0, 6).map((row) => `${row.id}/${row.name}`).join(" | ")}`);
      return {
        nameColumn,
        nameSort,
        painted: rows.length,
        first: rows[0]?.name,
        last: rows[rows.length - 1]?.name,
        headers: after.headers.map((header) => header.id),
      };
    });

    await scenario("02", "control: while the switch is on, a created activity takes its criteria place", async () => {
      const state = await switchState(page);
      assert(state.menuPresent && state.toolbarPresent, `the switch's surfaces are missing: ${JSON.stringify(state)}`);
      assert(state.menuChecked === false && state.toolbarPressed === false, `Help's default is enabled: ${JSON.stringify(state)}`);
      const before = await paintedRows(page);
      const shapeBefore = await gridShape(page);
      const posts = await createActivity(page, FIRST);
      const after = await paintedRows(page);
      const shapeAfter = await gridShape(page);
      observations.push({ at: "after the first create", ...shapeAfter });
      assert(shapeAfter.sortValue, `the create reset the window's sort criteria to none: ${JSON.stringify(shapeAfter)}`);
      assert(shapeAfter.sortValue === shapeBefore?.sortValue, `the create changed the criteria from ${shapeBefore?.sortValue} to ${shapeAfter.sortValue}`);
      assert(posts.some((entry) => entry.method === "POST"), `creating the activity issued no POST: ${JSON.stringify(posts)}`);
      assert(after.some((row) => row.id === FIRST.id), "the created row is not painted");
      assert(isAscending(after), `the window did not reorganize on add: ${after.map((row) => row.name).slice(0, 6).join(" | ")}`);
      const index = after.findIndex((row) => row.id === FIRST.id);
      // "AAA …" sorts ahead of every seeded name, so its criteria place is the first row.
      assert(index === 0, `the created row painted at ${index} of ${after.length}, not at its criteria place 0`);
      return { criteriaIndex: index, painted: after.length, posts: posts.map((entry) => `${entry.method} ${entry.url}`) };
    });

    await scenario("03", "<Shift>+<F12> answers with Help's menu check and the toolbar's pressed state", async () => {
      const seen = await pressShiftF12(page);
      assert(seen && seen.keydown >= 1, `the page saw no keydown: ${JSON.stringify(seen)}`);
      assert(seen.prevented === true, "the shell did not claim the chord (defaultPrevented stayed false)");
      const state = await switchState(page);
      assert(state.menuChecked === true, `the menu row is not checked: ${JSON.stringify(state)}`);
      assert(state.toolbarPressed === true, `the toolbar button is not pressed: ${JSON.stringify(state)}`);
      assert(state.toolbarGlyph, "the toolbar button paints no glyph");
      // Help's row keeps its name in both states; the state shows as the check, not as a renamed row.
      assert(/Disable Auto-Reorganization|بازآرایی/i.test(state.menuLabel ?? ""), `unexpected row label: ${state.menuLabel}`);
      const paintedMenu = await openToolsMenu(page);
      assert(paintedMenu.triggerFound, "the Tools menu trigger is not in the served document");
      assert(
        paintedMenu.popupPainted && paintedMenu.rowPainted,
        `the Tools fly-out did not paint Help's row: ${JSON.stringify(paintedMenu)}`,
      );
      assert(
        paintedMenu.rowCheckedClass === true && paintedMenu.rowAriaChecked === true,
        `the open row carries no checked state: ${JSON.stringify(paintedMenu)}`,
      );
      assert(paintedMenu.checkGlyph === "✓", `the row's check cell stayed empty: ${JSON.stringify(paintedMenu)}`);
      // Put the menu away again so the scenarios that follow work on the grid, as an operator would.
      const closed = await page.evaluate(`(() => {
        const trigger = document.querySelector('[data-desktop-menu="tools"]');
        if (trigger) trigger.click();
        const popup = document.querySelector('[data-desktop-popup="tools"]');
        return Boolean(popup && (popup.hidden || popup.getClientRects().length === 0));
      })()`);
      await sleep(300);
      return { keydown: seen, ...state, toolsMenu: paintedMenu, menuClosed: closed };
    });

    await scenario("04", "with the switch off, a created activity keeps the order the window shows", async () => {
      const before = await paintedRows(page);
      await createActivity(page, SECOND);
      const after = await paintedRows(page);
      const index = after.findIndex((row) => row.id === SECOND.id);
      assert(index === after.length - 1, `the created row painted at ${index}, not at the end of the held order (${after.length} rows)`);
      assert(!isAscending(after), "the window reorganized although the switch is off");
      const survivors = after.filter((row) => row.id !== SECOND.id).map((row) => row.id);
      assert(
        JSON.stringify(survivors) === JSON.stringify(before.map((row) => row.id)),
        `the held order moved other rows: ${survivors.slice(0, 6).join(",")} vs ${before.slice(0, 6).join(",")}`,
      );
      const state = await switchState(page);
      assert(state.menuChecked === true, "the add released the switch itself");
      return {
        paintedIndex: index,
        painted: after.length,
        criteriaIndex: [...after]
          .map((row) => row.name)
          .filter((name) => name)
          .sort((a, b) => String(a).localeCompare(String(b), "en"))
          .indexOf(String(SECOND.name)),
        heldNames: after.slice(0, 4).map((row) => row.name),
      };
    });

    await scenario("05", "applying a filter reorganizes while the switch stays off", async () => {
      await typeInto(page, "#cp-activity-grid [data-activity-filter]", "E2E");
      const filtered = await waitRows(page, (rows) => rows.length >= 2, "the filtered scope to paint");
      assert(
        filtered.every((row) => row.id === FIRST.id || row.id === SECOND.id),
        `the filter kept unrelated rows: ${filtered.map((row) => row.id).join(",")}`,
      );
      await typeInto(page, "#cp-activity-grid [data-activity-filter]", "");
      const rows = await waitRows(page, (list) => list.length > 5, "the whole scope back");
      const firstOf = rows.findIndex((row) => row.id === FIRST.id);
      const secondOf = rows.findIndex((row) => row.id === SECOND.id);
      // "AAA … first" sorts ahead of "AAA … second", so the released order puts them at 0 and 1 instead of
      // leaving the second one at the end of the held order.
      assert(
        firstOf === 0 && secondOf === 1,
        `the released repaint did not follow the criteria: ${FIRST.id} at ${firstOf}, ${SECOND.id} at ${secondOf}`,
      );
      assert(isAscending(rows), `the released order is not the criteria order: ${rows.slice(0, 6).map((row) => row.name).join(" | ")}`);
      const state = await switchState(page);
      assert(state.menuChecked === true, "Help's always-reorganize action switched the feature back on");
      return { firstIndex: firstOf, secondIndex: secondOf, menuChecked: state.menuChecked };
    });

    await scenario("06", "pressing the chord again follows the criteria at once", async () => {
      // Half one, recorded rather than worked around: the caret still sits in the filter box that scenario
      // 05 typed into, and the shell's typing rule keeps the key with the field (same rule as <F5>).
      const inField = await switchState(page);
      const whileTyping = await pressShiftF12(page);
      const afterTyping = await switchState(page);
      const typingGuarded = whileTyping.prevented === false && afterTyping.menuChecked === inField.menuChecked;
      // Half two: with the grid focused, as it is when the operator works on the window, the chord runs.
      // The press is repeated, bounded, so the proof is "a press from the grid flips it back" whichever way
      // the typing rule above landed.
      const checkedBefore = inField.menuChecked;
      let presses = 0;
      let state = afterTyping;
      while (state.menuChecked === checkedBefore && presses < 3) {
        const focus = await focusGrid(page);
        assert(focus.onRow, `the grid row did not take focus: ${JSON.stringify(focus)}`);
        await pressShiftF12(page);
        presses += 1;
        state = await switchState(page);
      }
      assert(state.menuChecked === false, `the row stayed checked after ${presses} presses: ${JSON.stringify(state)}`);
      assert(state.toolbarPressed === false, "the toolbar button stayed pressed");
      const rows = await waitRows(page, (list) => list.length > 5, "the scope to repaint");
      assert(isAscending(rows), `the window did not reorganize when the switch returned: ${rows.slice(0, 6).map((row) => row.name).join(" | ")}`);
      return {
        ascending: true,
        painted: rows.length,
        pressesFromGrid: presses,
        typingRule: typingGuarded,
        chordWhileTyping: whileTyping,
        focusOnRow: true,
      };
    });

    await scenario("07", "the switch belongs to one window only", async () => {
      await focusGrid(page);
      await pressShiftF12(page);
      const activities = await switchState(page);
      assert(activities.menuChecked === true, "the chord did not switch the Activities window off");
      const opened = await page.evaluate(`(() => {
        const trigger = document.querySelector('[data-desktop-window="project"]')
          || document.querySelector('[data-rail-action="project"]')
          || document.querySelector('[data-window-tab="project"]');
        if (!trigger) return false;
        trigger.click();
        return true;
      })()`);
      if (!opened) return { __skipped: "no Projects window entrance was reachable from this shell state" };
      await page.waitForSelector("[data-project-row]", "the Projects register", 20000).catch(() => null);
      await sleep(700);
      const projects = await switchState(page);
      assert(
        projects.menuChecked === false,
        `the Projects window shows the Activities window's switch: ${JSON.stringify(projects)}`,
      );
      await page.evaluate(`(() => {
        const trigger = document.querySelector('[data-desktop-window="schedule"]')
          || document.querySelector('[data-rail-action="schedule"]')
          || document.querySelector('[data-window-tab="schedule"]');
        if (trigger) trigger.click();
        return Boolean(trigger);
      })()`);
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "the Activities grid back", 20000);
      await sleep(700);
      const back = await switchState(page);
      assert(back.menuChecked === true, "returning to the Activities window lost its switch");
      await focusGrid(page);
      await pressShiftF12(page);
      return {
        activitiesChecked: activities.menuChecked,
        projectsChecked: projects.menuChecked,
        backChecked: back.menuChecked,
        restored: (await switchState(page)).menuChecked === false,
      };
    });

    log("\nWitness complete.");
  } catch (error) {
    threw = error;
    report = report ?? {};
    report.fatal = String(error && error.stack ? error.stack : error);
    // HS-007: the crash joins the scenario list. The stamp computes the verdict from that list alone, so a run
    // that threw after every leg passed would otherwise serialise status=passed over a dead process.
    record("FATAL", "the run reaches its report step without throwing", "fail", { stack: report.fatal });
  } finally {
    // Released first, before anything is serialised: `witness-boot.mjs` asks for the stop to be the first line
    // of the teardown so a hung page cannot keep the preview alive, and line 5's guard pins the six harnesses that
    // serialise before they release and refuses a seventh. The comment avoids naming the write call: the guard scans
    // this window on raw source and its own words read as a write site.
    if (witness?.stop) await witness.stop();
    if (report) {
      report.finishedAt = new Date().toISOString();
      report.exitStatus = threw ? 1 : 0;
      stampWitnessReport(report, scenarios);
      const name = `${gitHead().slice(0, 9)}-auto-reorg.json`;
      writeFileSync(join(reportDir, name), `${JSON.stringify(report, null, 2)}\n`);
      writeFileSync(join(outDir, `${gitHead().slice(0, 9)}-auto-reorg.json`), `${JSON.stringify(report, null, 2)}\n`);
      log(`report: ${join(reportDir, name)}`);
    }
    if (chrome?.stop) await chrome.stop();
  }
  if (threw) {
    log(`FAILED: ${threw}`);
    process.exit(1);
  }
  process.exit(0);
}

await main();
