#!/usr/bin/env node
/**
 * Served-preview browser witness for ACT-015 - the Activity Usage Spreadsheet in the Activities
 * window's TOP layout (merged as 2733cdb36, #2633).
 *
 * Why this harness exists: line 3 shipped ACT-015 with code and unit tests and left
 * docs/workspace/evidence/line3-act015-top-spreadsheet-2026-12-21/register.md at status WIRED_READ, so
 * nothing has yet driven the route in a real browser against the served app. This file does that: it
 * boots the full-stack preview through witness-boot's ensurePreview (construction_pm.preview, its own
 * temp SQLite, --reset, planner persona, no mocks, no fixture standing in for the read model), seeds
 * the assignment periods the layout needs through the authoritative resource write API, and then walks
 * the three Help routes to the top sheet.
 *
 * Help authority (docs/reference/help/engineering-v26/pages.txt, ch. 7):
 *   printed p. 37 of 48 (:19680)      "Display the Activity Usage Spreadsheet in the top or bottom
 *                                     layout of the Activities window."
 *   printed p. 37 of 48 (:19685-19688) "The Activity Usage Spreadsheet is split into two panes. The
 *                                     left pane displays the Activity Table, including all the columns,
 *                                     grouping, sorting, and filtering options defined for the Activity
 *                                     Table. The right pane displays timescaled spreadsheet data for
 *                                     each activity; you can specify the data fields you want to
 *                                     include."
 *   printed p. 38 of 48 (:19716)      "You cannot change the data in the Activity Usage Spreadsheet."
 *   printed p. 38 of 48 (:19734-19738) the three routes: View > Show on Top, the Layout Options bar,
 *                                     and the Top Layout toolbar button.
 *   ch. 2 printed p. 79 of 93 (pages.txt:6005 section header, :6045-6048 the row, :6096 the footer)
 *                                     "Shows or hides the Activity Usage Spreadsheet in the top
 *                                     layout", "Displays by default? No", enabled when the active
 *                                     window is Activities - which is what scenario 07 measures against
 *                                     the rail WS-003 shipped in 32262b5d1.
 *   printed p. 27 / p. 29 / p. 40 of 48  the Activity Usage Profile, the Resource Usage Profile and the
 *                                     Resource Usage Spreadsheet are bottom-only, which is why the bar's
 *                                     other usage entries stay disabled.
 *
 * Usage:
 *   CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/activity-usage-spreadsheet-top-v26.mjs
 *
 * Set CUBI_PREVIEW_URL to attach to a preview you already serve; then nothing is booted and nothing is
 * stopped. The artifact directory is this file's stem because the witness workflow derives its verdict
 * target from the harness name.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "activity-usage-spreadsheet-top-v26");
mkdirSync(outDir, { recursive: true });

const PROJECT = "preview-rps-01";
const RESOURCE = "RPS-CIVIL-CREW";
// The same fixture shape activity-usage-v26.mjs uses for the bottom pane, so the two witnesses agree
// about what "stored periods" means, and the top half must project exactly these rows.
const ASSIGNMENTS = [
  { assignment_id: "AS-TOP-A130-1", activity_id: "A130", units: "8", planned_cost: "800" },
  { assignment_id: "AS-TOP-A130-2", activity_id: "A130", units: "2", planned_cost: "200.25" },
  { assignment_id: "AS-TOP-A160", activity_id: "A160", units: "10", planned_cost: "1040.50" },
  { assignment_id: "AS-TOP-A170", activity_id: "A170", units: "3", planned_cost: "110" },
];
const PERIODS = [
  { assignment_id: "AS-TOP-A130-1", activity_id: "A130", period_start: "2026-10-01", units: "5", cost: "500" },
  { assignment_id: "AS-TOP-A130-1", activity_id: "A130", period_start: "2026-11-01", units: "3", cost: "300" },
  { assignment_id: "AS-TOP-A130-2", activity_id: "A130", period_start: "2026-10-01", units: "2", cost: "200.25" },
  { assignment_id: "AS-TOP-A160", activity_id: "A160", period_start: "2026-10-01", units: "4", cost: "400" },
  { assignment_id: "AS-TOP-A160", activity_id: "A160", period_start: "2026-12-01", units: "6", cost: "640.50" },
  { assignment_id: "AS-TOP-A170", activity_id: "A170", period_start: "2026-11-01", units: "1", cost: "90" },
];
const TOP_VALUES = [
  "table-only",
  "table-gantt",
  "activity-network",
  "activity-usage-spreadsheet",
  "activity-usage-profile",
  "resource-usage-spreadsheet",
  "resource-usage-profile",
];
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07"];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const apiReads = [];
const scenarios = [];
const screenshots = [];
let trackWrites = false;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function pageEval(page, payload, options = {}) {
  return page.evaluate(payload, { awaitPromise: true, ...options });
}

async function clickVisible(page, selector, label) {
  const clicked = await pageEval(page, `(() => {
    const node = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((entry) => entry.getClientRects().length > 0);
    if (!node) return "missing";
    if (node.hasAttribute("disabled")) return "disabled";
    node.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `${label} is not clickable: ${clicked}`);
  await sleep(700);
}

async function capture(page, name) {
  const file = `activity-usage-spreadsheet-top-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  const changed = await pageEval(page, `(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(900);
}

async function openMenu(page, menu) {
  const opened = await pageEval(page, `(() => {
    const trigger = document.querySelector('[data-desktop-menu=${JSON.stringify(menu)}]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") === "true") return true;
    trigger.click();
    return true;
  })()`);
  assert(opened, `menu trigger missing: ${menu}`);
  await sleep(250);
}

/** Presses a desktop menu row the way a user does, and refuses a row the shell greyed out. */
async function runMenuCommand(page, menu, command) {
  await openMenu(page, menu);
  const clicked = await pageEval(page, `(() => {
    const item = [...document.querySelectorAll('[data-desktop-command=${JSON.stringify(command)}]')]
      .find((entry) => entry.getClientRects().length > 0);
    if (!item || item.hasAttribute("disabled")) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `menu command is missing or disabled: ${command}`);
  await sleep(1100);
}

/** Reads a desktop menu row's painted state without pressing it. */
async function menuRowState(page, menu, command) {
  await openMenu(page, menu);
  return pageEval(page, `(() => {
    const item = [...document.querySelectorAll('[data-desktop-command=${JSON.stringify(command)}]')]
      .find((entry) => entry.getClientRects().length > 0)
      ?? document.querySelector('[data-desktop-command=${JSON.stringify(command)}]');
    if (!item) return { present: false };
    const note = item.querySelector(".cp-menubar-item-reason, .cp-dialog-availability-note");
    return {
      present: true,
      disabled: item.hasAttribute("disabled"),
      checked: item.getAttribute("aria-checked") ?? (item.classList.contains("is-checked") ? "true" : "false"),
      reason: (note?.textContent ?? item.getAttribute("title") ?? "").trim(),
      label: (item.querySelector(".cp-menubar-item-label")?.textContent ?? item.textContent ?? "").trim(),
    };
  })()`);
}

/**
 * Open the Layout Options bar dialog and wait for it, repeating only the press.
 *
 * A /app reload renders progressively (project, layout revision, grid, then the menubar), so the button
 * that answered clickVisible can be replaced by the next repaint before its handler has opened the dialog.
 * Run 50782690963 measured that on the served preview: scenario 01's open passed, the open right after
 * scenario 02's reload (line 761) timed out at the 20 s budget with the click itself reporting "clicked",
 * and scenarios 03-07 inherited that same abort. apps/web/e2e/activity-shortcuts-v26.mjs:193-221 documents
 * and repairs the identical race for a keystroke, so the predicate stays exactly as it was and only the
 * press repeats; each failed attempt records what the page really held, so a bar that genuinely never
 * opens shows up as diagnostics rather than as a flaky wait.
 */
async function openLayoutOptions(page) {
  const OPENED = 'document.querySelector("[data-layout-options-dialog]")?.open === true';
  const seen = [];
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await clickVisible(page, "[data-layout-options-open]", "Layout Options bar");
    try {
      await page.waitFor(OPENED, `layout options dialog (attempt ${attempt})`, 4000);
      await sleep(250);
      return;
    } catch (error) {
      seen.push({
        attempt,
        ...(await pageEval(page, `(() => {
          const dialog = document.querySelector("[data-layout-options-dialog]");
          return {
            visibleBars: [...document.querySelectorAll("[data-layout-options-open]")]
              .filter((node) => node.getClientRects().length > 0).length,
            dialogInDom: Boolean(dialog),
            dialogOpen: dialog ? dialog.open : null,
            otherOpenDialogs: [...document.querySelectorAll("dialog[open]")]
              .map((node) => node.getAttribute("data-desktop-dialog") || "layout-options"),
            splitLayout: document.querySelector(".cp-p6-split[data-top-layout]")?.dataset.topLayout ?? null,
            ready: document.readyState,
          };
        })()`)),
      });
      await sleep(600);
    }
  }
  await page.waitFor(OPENED, `layout options dialog, after ${JSON.stringify(seen)}`);
  await sleep(250);
}

async function closeLayoutOptions(page) {
  await pageEval(page, `(() => {
    document.querySelector("[data-layout-options-close]")?.click();
    return true;
  })()`);
  await sleep(250);
}

/** Every top-layout option the bar lists, as the running page carries it. */
async function topOptionState(page) {
  return pageEval(page, `(() => {
    const select = document.querySelector("[data-top-layout]");
    if (!select) return { present: false, options: [] };
    return {
      present: true,
      value: select.value,
      options: [...select.querySelectorAll("option")].map((option) => ({
        value: option.value,
        label: (option.textContent || "").trim(),
        disabled: option.disabled,
        selected: option.selected,
        title: (option.getAttribute("title") ?? "").trim(),
      })),
    };
  })()`);
}

/**
 * The whole top-layout surface in one read: the split's stamp, the pane's identity, the heading ids
 * both halves carry, the mirrored row order, and the controls the sheet would edit if it let anyone.
 */
async function topSheetState(page) {
  return pageEval(page, `(() => {
    const split = document.querySelector(".cp-p6-split[data-top-layout]");
    const top = document.querySelector("#cp-usage-top");
    const body = top?.querySelector("[data-usage-top-body]");
    const surface = top?.querySelector("[data-usage-pane]") ?? null;
    const headings = [...document.querySelectorAll("[data-usage-pane] h3, .cp-p6-usage-top-head h2")].map((node) => ({
      tag: node.tagName.toLowerCase(),
      id: node.id || null,
      text: (node.textContent || "").trim(),
    }));
    const tableRows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")];
    return {
      splitLayout: split?.getAttribute("data-top-layout") ?? null,
      // [data-resize-handle] matches the per-column width handles first (workspace-view.ts:4647, "Resize
      // <label> column"); the top/bottom pane splitter is the table-gantt one at :4652.
      splitterLabel: split?.querySelector('[data-resize-handle="table-gantt"]')?.getAttribute("aria-label") ?? null,
      topPresent: Boolean(top),
      topPaneAttr: Boolean(top?.hasAttribute("data-usage-top-pane")),
      topPrintInclude: top?.getAttribute("data-print-include") ?? null,
      surfaceAttrs: surface ? { ...surface.dataset } : null,
      paneStamps: {
        top: [...document.querySelectorAll('[data-usage-pane="top"]')].length,
        bottom: [...document.querySelectorAll('[data-usage-pane="bottom"]')].length,
      },
      headings,
      headingIds: headings.map((heading) => heading.id).filter(Boolean),
      view: surface?.dataset.usageView ?? null,
      // The selected-field order the grid must follow, read off the painted surface rather than remembered.
      usageFields: (surface?.dataset.usageFields ?? "").split(" ").filter(Boolean),
      status: top?.querySelector("[data-usage-status]")?.dataset.usageStatus ?? null,
      emptyText: (top?.querySelector("[data-usage-empty]")?.textContent ?? "").trim(),
      periods: [...(top?.querySelectorAll("[data-usage-period]") ?? [])].map((cell) => cell.dataset.usagePeriod),
      rows: [...(top?.querySelectorAll("[data-usage-row]") ?? [])].map((row) => ({
        activityId: row.dataset.activityId,
        fieldId: row.dataset.usageField ?? null,
        cells: [...row.querySelectorAll("[data-usage-cell]")].map((cell) => ({
          period: cell.dataset.periodStart,
          value: cell.dataset.value,
        })),
        total: row.dataset.usageRowTotal ?? null,
      })),
      // One <th data-usage-activity> per activity, carrying rowspan = the selected field count (:533-536).
      activityHeaders: [...(top?.querySelectorAll("[data-usage-activity]") ?? [])].map((head) => ({
        id: head.dataset.usageActivity,
        rowspan: head.getAttribute("rowspan"),
      })),
      grandTotal: top?.querySelector("[data-usage-grand-total]")?.dataset.value ?? null,
      tableVisibleIds: tableRows.map((row) => row.dataset.activityId),
      editable: [...(top?.querySelectorAll('input, textarea, select, [contenteditable="true"], [data-activity-edit]') ?? [])].map((node) => ({
        tag: node.tagName.toLowerCase(),
        // Identity comes from hasAttribute, not from a truthiness read: the pane paints
        // data-usage-metric / data-usage-scope as valueless flags (workspace-activity-usage.ts:407, :422)
        // and keeps the chosen value on the surface element, so dataset.usageScope is "" and a
        // truthiness test would report the pane's own scope select as an unidentified control.
        attr: node.hasAttribute("data-usage-metric") ? "data-usage-metric"
          : node.hasAttribute("data-usage-scope") ? "data-usage-scope"
          : node.getAttribute("name") || node.id || null,
        // Recorded apart from attr because a contenteditable host can carry an id, and an id-stamped
        // in-place editor must not slip past the read-only claim as "identified".
        ce: (node.getAttribute("contenteditable") || "").toLowerCase() === "true",
      })),
      cellCount: (top?.querySelectorAll("[data-usage-cell]") ?? []).length,
      storageKeys: Object.keys(localStorage).filter((key) => /top-layout|topLayout/.test(key)),
    };
  })()`);
}

async function seed(page, periods, options = {}) {
  const result = await pageEval(page, `(async () => {
    const base = "/api/projects/${PROJECT}/p6/";
    const out = [];
    const post = async (path, body) => {
      const response = await fetch(base + path, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      });
      let payload = null;
      try { payload = await response.json(); } catch { payload = null; }
      out.push({ path, status: response.status, ok: response.ok, code: payload?.code ?? null });
    };
    for (const assignment of ${JSON.stringify(ASSIGNMENTS)}) {
      await post("resource-assignments", {
        contract_version: "p6-resource-write-api.v1",
        assignment_id: assignment.assignment_id,
        activity_id: assignment.activity_id,
        resource_id: "${RESOURCE}",
        role_id: null,
        units: assignment.units,
        unit: "hour",
        planned_cost: assignment.planned_cost,
        currency: "USD",
        calendar_id: null,
        calendar_version: null,
        note: "ACT-015 top-layout E2E fixture",
      });
    }
    for (const period of ${JSON.stringify(periods)}) {
      await post("resource-assignment-periods", {
        assignment_id: period.assignment_id,
        activity_id: period.activity_id,
        resource_id: "${RESOURCE}",
        period_start: period.period_start,
        units: period.units,
        cost: period.cost,
      });
    }
    return out;
  })()`);
  const failed = result.filter((entry) => !entry.ok && !(options.allowExists && entry.code === "ALREADY_EXISTS"));
  assert(failed.length === 0, `seed writes failed: ${JSON.stringify(failed.slice(0, 3))}`);
  return result.map((entry) => [entry.path, entry.status]);
}

async function storedPeriods(page) {
  return pageEval(page, `(async () => {
    const response = await fetch("/api/projects/${PROJECT}/p6/resource-assignment-periods");
    const payload = await response.json();
    return (payload.periods ?? []).map((item) => [item.activity_id, item.period_start]);
  })()`);
}

/** The Options panel's print marks, read without pressing anything. */
async function printMarks(page) {
  await page.waitFor("document.querySelector('dialog[data-desktop-dialog=\"page-setup\"]')?.open === true", "page setup dialog");
  return pageEval(page, `(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="page-setup"]');
    const panel = dialog?.querySelector('[data-page-setup-panel="options"]');
    const box = (key) => {
      // Mirrors the product's own reader (workspace-dialogs.ts:2032): the marks carry a name, not an id, and
      // each key paints a hidden "off" companion before the checkbox, so an unfiltered [name=] query would
      // grade the hidden input. The label carries data-page-setup-print-unavailable when the view has no such
      // pane (:1717-1720), which is the "greyed out" state Help's Page Setup row describes.
      const input = dialog?.querySelector('input[type="checkbox"][name="pageSetupPrint' + key[0].toUpperCase() + key.slice(1) + '"]');
      if (!input) return null;
      const label = input.closest("label");
      const note = label?.querySelector(".cp-dialog-availability-note");
      return {
        present: true,
        checked: Boolean(input.checked),
        disabled: Boolean(input.disabled),
        unavailable: Boolean(label?.hasAttribute("data-page-setup-print-unavailable")),
        note: (note?.textContent ?? "").trim(),
      };
    };
    const prefix = "cubi:workspace-page-setup:v1:";
    const stored = {};
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith(prefix)) continue;
      try { stored[key.slice(prefix.length)] = JSON.parse(localStorage.getItem(key)); } catch { stored[key.slice(prefix.length)] = "unparseable"; }
    }
    return {
      panelHidden: panel ? panel.hasAttribute("hidden") : null,
      activityTable: box("activityTable"),
      ganttChart: box("ganttChart"),
      profile: box("profile"),
      spreadsheet: box("spreadsheet"),
      traceLogic: box("traceLogic"),
      hasApply: Boolean(dialog?.querySelector("[data-page-setup-apply]")),
      stored,
    };
  })()`);
}

async function openPageSetup(page) {
  const opened = await pageEval(page, `(() => {
    const trigger = [...document.querySelectorAll('[data-desktop-menu="workspace"], [data-desktop-menu="file"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!trigger) return "no menu trigger";
    trigger.click();
    const row = [...document.querySelectorAll('[data-desktop-item="file.page-setup"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!row) return "no Page Setup row";
    if (row.hasAttribute("disabled")) return "row disabled";
    row.click();
    return "clicked";
  })()`);
  assert(opened === "clicked", `File > Page Setup could not be pressed: ${opened}`);
  await sleep(700);
}

async function setPrintMark(page, key, want) {
  // Same selector the product uses for its own read-back (workspace-dialogs.ts:2032): name, not id, and the
  // checkbox rather than the hidden "off" companion that precedes it. The name is resolved here so the page
  // receives one literal selector string, the shape every other payload in this harness ships.
  const name = `pageSetupPrint${key[0].toUpperCase()}${key.slice(1)}`;
  const result = await pageEval(page, `(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="page-setup"]');
    const input = dialog?.querySelector('input[type="checkbox"][name=${JSON.stringify(name)}]');
    if (!input) return "missing";
    if (input.disabled) return "disabled";
    if (input.checked !== ${JSON.stringify(want)}) input.click();
    return input.checked ? "on" : "off";
  })()`);
  assert(result === (want ? "on" : "off"), `${name} could not be set to ${String(want)}: ${result}`);
  await clickVisible(page, "dialog[data-desktop-dialog=\"page-setup\"] [data-page-setup-apply]", "Page Setup apply");
  await sleep(600);
}

/** The facts the sheet displays, reduced to one comparable string. */
function sheetSignature(state) {
  return JSON.stringify({
    layout: state.splitLayout,
    view: state.view,
    headings: state.headingIds,
    periods: state.periods,
    rows: state.rows.map((row) => [row.activityId, row.fieldId, row.total, row.cells.map((cell) => cell.period + ":" + cell.value).join(" ")]),
    fields: state.usageFields,
    grandTotal: state.grandTotal,
  });
}

/** Activities whose seeded periods give them a row once the table leaves them visible. */
const SEEDED_ACTIVITY_IDS = [...new Set(PERIODS.map((period) => period.activity_id))];

/** The activities the sheet paints, in first-appearance order, one entry per activity. */
function sheetActivityOrder(state) {
  return [...new Set(state.rows.map((row) => row.activityId))];
}

/**
 * The Help Ch.7 shape of the top sheet, asserted instead of a one-row-per-table-row guess.
 * workspace-activity-usage.ts:123-128 records that "in the top layout the spreadsheet shows the activities
 * the Activity Table leaves visible (Help Ch.7 :19685-19688)", and :511-547 paints each of those activities
 * with one <tr data-usage-row> per selected field in Selected Options order, the activity owner cell carrying
 * rowspan = the field count. So the sheet is (table-visible ∩ owners-of-stored-periods) x selected fields -
 * CI witness run 50750235661 was red precisely because this harness compared the pair-expanded rows
 * ["A130","A130","A160","A160","A170","A170"] against the table's 14 unique ids.
 */
function assertSheetMirrorsTable(state, label, options = {}) {
  // CI witness run 50773307653 reported the sheet activities against an empty owner list, and lifting this helper
  // out to drive it with synthetic states shows why: the helper was reading period.activityId while the seeded
  // rows carry activity_id, so SEEDED_ACTIVITY_IDS was [undefined]. A property-name slip in the oracle silently
  // grades a correct sheet as wrong, so the helper now also refuses to run against an empty table read unless the
  // scenario collapsed it on purpose, and the honest shape is a passing case in that control.
  if (state.tableVisibleIds.length === 0 && options.allowEmptyTable !== true) {
    assert(false, `${label}: the reader saw no [data-activity-id] table rows, so the visible-owners oracle would be vacuous`);
  }
  const wanted = state.tableVisibleIds.filter((id) => SEEDED_ACTIVITY_IDS.includes(id));
  assert(
    JSON.stringify(sheetActivityOrder(state)) === JSON.stringify(wanted),
    `${label}: sheet activities ${JSON.stringify(sheetActivityOrder(state))} vs table-visible owners of stored periods ${JSON.stringify(wanted)}`,
  );
  assert(state.usageFields.length > 0, `${label}: the painted surface carries no data-usage-fields list`);
  const groups = new Map();
  for (const row of state.rows) {
    const seq = groups.get(row.activityId) ?? [];
    seq.push(row.fieldId);
    groups.set(row.activityId, seq);
  }
  for (const [activityId, fieldSeq] of groups) {
    assert(
      JSON.stringify(fieldSeq) === JSON.stringify(state.usageFields),
      `${label}: ${activityId} paints the field rows ${JSON.stringify(fieldSeq)} instead of the selected order ${JSON.stringify(state.usageFields)}`,
    );
  }
  assert(
    state.rows.length === wanted.length * state.usageFields.length,
    `${label}: ${state.rows.length} rows for ${wanted.length} activities x ${state.usageFields.length} fields`,
  );
  assert(
    JSON.stringify(state.activityHeaders.map((head) => head.id)) === JSON.stringify(wanted),
    `${label}: activity header cells ${JSON.stringify(state.activityHeaders.map((head) => head.id))} vs ${JSON.stringify(wanted)}`,
  );
  if (state.usageFields.length > 1) {
    assert(
      state.activityHeaders.every((head) => head.rowspan === String(state.usageFields.length)),
      `${label}: header rowspans ${JSON.stringify(state.activityHeaders.map((head) => head.rowspan))} while ${state.usageFields.length} fields are selected`,
    );
  }
}

/** The table's hide/show control, from whichever of the two surfaces the build paints. */
async function setTableCollapse(page, wantCollapsed) {
  const selector = wantCollapsed ? "[data-wbs-collapse-all]" : "[data-wbs-expand-all]";
  const command = wantCollapsed ? "view.collapse-all" : "view.expand-all";
  const pressed = await pageEval(page, `(() => {
    const node = [...document.querySelectorAll(${JSON.stringify(selector)})].find((entry) => entry.getClientRects().length > 0);
    if (!node || node.hasAttribute("disabled")) return false;
    node.click();
    return true;
  })()`);
  if (pressed) {
    await sleep(900);
    return "toolbar";
  }
  await runMenuCommand(page, "view", command);
  return "menu";
}

/**
 * The Top Layout toolbar exactly as the served page paints it. Help's Ch.2 table (engineering
 * pages.txt:6005 header, :6045-6048 the Activity Usage Spreadsheet row, "Page 79 of 93" footer at
 * :6096) is what the "Displays by default? No" column below is measured against.
 */
async function topRailState(page) {
  return pageEval(page, `(() => {
    const family = document.querySelector('[data-tool-family="top-layout"]');
    const buttons = [...(family?.querySelectorAll("[data-tool-command-id]") ?? [])].map((node) => ({
      id: node.getAttribute("data-tool-command-id"),
      command: node.getAttribute("data-desktop-command") ?? null,
      pressed: node.getAttribute("aria-pressed") === "true",
      disabled: node.hasAttribute("disabled") || node.getAttribute("data-tool-disabled") === "true",
      reason: (node.querySelector(".cp-tool-reason")?.textContent ?? "").trim(),
      painted: node.getClientRects().length > 0,
    }));
    return {
      familyPresent: Boolean(family),
      buttons,
      ids: buttons.map((button) => button.id),
      addRemovePresent: Boolean(family?.querySelector("[data-tool-add-remove]")),
    };
  })()`);
}

/** Opens the family's Add or Remove Buttons menu and reads one row without pressing it. */
async function railMenuRow(page, commandId) {
  const opened = await pageEval(page, `(() => {
    const trigger = document.querySelector('[data-tool-family="top-layout"] [data-tool-add-remove]');
    if (!trigger) return "no-trigger";
    trigger.click();
    const menu = document.querySelector(".cp-tool-menu[data-tool-menu]");
    if (!menu) return "no-menu";
    // The page stamps the open menu's kind with setAttribute("data-tool-menu", kind), so the harness reads
    // the painted value instead of selecting on a literal the sources never contain.
    if (menu.dataset.toolMenu !== "add-remove") return "wrong-menu:" + menu.dataset.toolMenu;
    if (!menu.querySelector("[data-tool-menu-inner]")) return "empty-menu";
    const row = menu.querySelector('[data-tool-menu-action="toggle-button"][data-tool-command=${JSON.stringify(commandId)}]');
    if (!row) return "no-row";
    return {
      checked: row.getAttribute("aria-checked"),
      disabled: row.hasAttribute("disabled"),
      label: (row.querySelector(".cp-tool-menu-label")?.textContent ?? "").trim(),
      title: row.getAttribute("title") ?? "",
      hasReset: Boolean(menu.querySelector('[data-tool-menu-action="reset-family"][data-tool-family="top-layout"]')),
    };
  })()`);
  assert(typeof opened === "object", `the top-layout Add or Remove Buttons menu could not be read: ${opened}`);
  await sleep(250);
  return opened;
}

/** Presses one row of that menu, then closes it the way the page's own escape handler does. */
async function pressRailMenuRow(page, action, commandId = null) {
  const rowSelector = `[data-tool-menu-action="${action}"]`
    + (commandId ? `[data-tool-command="${commandId}"]` : "");
  const pressed = await pageEval(page, `(() => {
    const menu = document.querySelector(".cp-tool-menu[data-tool-menu]");
    if (!menu || menu.dataset.toolMenu !== "add-remove") return "menu-not-open";
    const row = menu.querySelector(${JSON.stringify(rowSelector)});
    if (!row) return "missing";
    if (row.hasAttribute("disabled")) return "disabled";
    row.click();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    return "clicked";
  })()`);
  assert(pressed === "clicked", `rail menu row ${action}/${String(commandId)} is unusable: ${pressed}`);
  await sleep(600);
}

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  let threw = null;
  let report = null;

  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (!url.includes("/api/")) return;
    if (params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
    if (String(params.request?.method ?? "GET") === "GET") apiReads.push(url.replace(baseUrl, ""));
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    const url = params.request?.url ?? "";
    if (!url.includes("/api/")) return;
    if (method === "GET" || method === "OPTIONS") return;
    apiWrites.push({ method, url: url.replace(baseUrl, ""), at: new Date().toISOString() });
  });

  try {
    report = {
      contract: "cubi-activity-usage-spreadsheet-top-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      project: PROJECT,
      seededAssignments: ASSIGNMENTS.map((item) => item.assignment_id),
      seededPeriods: PERIODS.map((item) => [item.activity_id, item.period_start, item.units, item.cost]),
      helpAuthority: {
        topLayout: "ch.7 printed p.37 of 48 (:19680)",
        twoPanes: "ch.7 printed p.37 of 48 (:19685-19688)",
        readOnly: "ch.7 printed p.38 of 48 (:19716)",
        routes: "ch.7 printed p.38 of 48 (:19734-19738)",
        toolbarRoute: "ch.2 printed p.79 of 93 (:6005 header, :6045-6048 row, :6096 footer)",
        bottomOnly: "ch.7 printed pp.27, 29, 40 of 48",
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await pageEval(page, `(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1400);
    await setLanguage(page, "en");

    await scenario("01", "the window opens on Help's default table-and-Gantt top layout and the bar lists seven top layouts with Help's bottom-only entries disabled", async () => {
      const before = await topSheetState(page);
      // Help Ch.2 prints "Displays by default? Yes" for BOTH the table row (pages.txt:6012-6014) and the
      // Gantt chart row (:6015-6017), inside the chunk whose footer reads "Page 78 of 93" (:6034), and
      // workspace-desktop-shell.ts:1577 falls back to "table-gantt" when nothing is stored. CI run
      // 50746784774 measured that default on the served preview; an earlier draft asserted "table-only"
      // here, which is a harness error against a product that matches Help.
      assert(before.splitLayout === "table-gantt", `initial top layout is ${String(before.splitLayout)}`);
      assert(before.topPresent === false, "the top usage pane is painted before the layout is chosen");
      assert((await storedPeriods(page)).length === 0, "the reset preview already stores assignment periods");
      const dataWrites = apiWrites.filter((entry) => !entry.url.endsWith("/open"));
      assert(dataWrites.length === 0, `reading the window issued ${dataWrites.length} non-session write(s): ${JSON.stringify(dataWrites.slice(0, 3))}`);

      await openLayoutOptions(page);
      const options = await topOptionState(page);
      assert(options.present, "the Layout Options bar carries no [data-top-layout] select");
      assert(
        JSON.stringify(options.options.map((option) => option.value)) === JSON.stringify(TOP_VALUES),
        `top layout entries are ${JSON.stringify(options.options.map((option) => option.value))}`,
      );
      const byValue = Object.fromEntries(options.options.map((option) => [option.value, option]));
      const expectedCites = { "activity-usage-profile": "27", "resource-usage-spreadsheet": "40", "resource-usage-profile": "29" };
      for (const [value, page48] of Object.entries(expectedCites)) {
        assert(byValue[value]?.disabled, `${value} is selectable although Help keeps it in the bottom layout only`);
        const cite = (byValue[value].title.match(/p\.(\d+) of 48/) ?? [])[1] ?? null;
        assert(cite === page48, `${value} title cites p.${String(cite)} of 48, Help names p.${page48} of 48`);
      }
      const sheet = byValue["activity-usage-spreadsheet"];
      assert(sheet, "the Activity Usage Spreadsheet entry is missing from the bar");
      assert(/p\.37 of 48/.test(sheet.title), `the spreadsheet entry title is "${sheet.title}"`);
      assert(sheet.disabled, "the spreadsheet entry is enabled although the project stores no assignment periods");

      const row = await menuRowState(page, "view", "view.top-usage-spreadsheet");
      assert(row.present, "View > Show on Top has no Activity Usage Spreadsheet row");
      assert(row.disabled, "the Show on Top row is enabled although the project stores no assignment periods");
      assert(/no assignment periods/i.test(row.reason), `the row's painted reason is "${row.reason}"`);
      await closeLayoutOptions(page);
      await capture(page, "01-bar-before-seeding");
      return {
        splitLayout: before.splitLayout,
        entries: options.options.map((option) => option.value + (option.disabled ? ":disabled" : "")),
        sheetTitle: sheet.title,
        menuReason: row.reason,
        writes: apiWrites.length,
      };
    });

    let barState = null;
    let menuSignature = null;
    await scenario("02", "stored periods enable the entry, and the bar's choice paints the split's top pane with its own heading and pane stamp", async () => {
      const seeded = await seed(page, PERIODS);
      assert((await storedPeriods(page)).length === PERIODS.length, "the service did not store every seeded period");
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after seeding");
      await sleep(900);
      await openLayoutOptions(page);
      const options = await topOptionState(page);
      const sheet = options.options.find((option) => option.value === "activity-usage-spreadsheet");
      assert(sheet && !sheet.disabled, "the spreadsheet entry stayed disabled once the project stores periods");
      await page.setSelect("[data-top-layout]", "activity-usage-spreadsheet");
      await page.waitFor('document.querySelector(".cp-p6-split[data-top-layout]")?.dataset.topLayout === "activity-usage-spreadsheet"', "top layout repaint");
      await page.waitFor('document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length > 0', "the table half repaints its rows under the sheet");
      await sleep(1200);
      barState = await topSheetState(page);
      await closeLayoutOptions(page);
      assert(barState.topPresent, "the top pane is missing after the bar chose the spreadsheet");
      assert(barState.topPaneAttr, "the top pane carries no data-usage-top-pane stamp");
      assert(barState.paneStamps.top === 1, `top pane stamps = ${barState.paneStamps.top}`);
      assert(barState.view === "spreadsheet", `surface view is ${String(barState.view)}`);
      assert(barState.headingIds.includes("cp-usage-top-heading"), `heading ids are ${JSON.stringify(barState.headingIds)}`);
      assert(!barState.headingIds.includes("cp-usage-heading"), "the top half reuses the bottom pane's heading id");
      assert(barState.splitterLabel === "Resize table and Activity Usage Spreadsheet", `splitter label is ${String(barState.splitterLabel)}`);
      assert(JSON.stringify(barState.periods) === JSON.stringify(["2026-10-01", "2026-11-01", "2026-12-01"]), `period columns ${JSON.stringify(barState.periods)}`);
      assert(barState.rows.length > 0, "the top sheet painted no rows although periods are stored");
      assertSheetMirrorsTable(barState, "the bar route");
      await capture(page, "02-top-sheet-from-the-bar");
      return {
        seeded: seeded.length,
        layout: barState.splitLayout,
        cells: barState.cellCount,
        rows: barState.rows.map((row) => [row.activityId, row.fieldId, row.cells.length, row.total]),
        fields: barState.usageFields,
        grandTotal: barState.grandTotal,
        headings: barState.headingIds,
      };
    });

    await scenario("03", "View > Show on Top reaches the identical layout because both routes read one command table", async () => {
      await openLayoutOptions(page);
      await page.setSelect("[data-top-layout]", "table-only");
      await page.waitFor('document.querySelector(".cp-p6-split[data-top-layout]")?.dataset.topLayout === "table-only"', "revert to table-only");
      await closeLayoutOptions(page);
      await sleep(600);
      const gone = await topSheetState(page);
      assert(gone.topPresent === false, "the top pane survived reverting the layout to the table");
      await runMenuCommand(page, "view", "view.top-usage-spreadsheet");
      await page.waitFor('document.querySelector("#cp-usage-top") !== null', "menu route paints the top pane");
      await sleep(900);
      menuSignature = sheetSignature(await topSheetState(page));
      assert(menuSignature === sheetSignature(barState), `the two routes disagree: bar ${sheetSignature(barState).slice(0, 160)} vs menu ${menuSignature.slice(0, 160)}`);
      const row = await menuRowState(page, "view", "view.top-usage-spreadsheet");
      assert(row.present && !row.disabled, `the Show on Top row is ${JSON.stringify(row)}`);
      assert(row.checked === "true", `the pressed row reports aria-checked ${String(row.checked)}`);
      await capture(page, "03-top-sheet-from-the-view-menu");
      return { layout: JSON.parse(menuSignature).layout, agreement: true, rowChecked: row.checked };
    });

    await scenario("04", "the top sheet carries no editable control, and an emptied table says so instead of blaming the stored data", async () => {
      const state = await topSheetState(page);
      assert(state.topPresent, "the top pane vanished before the read-only leg ran");
      const editors = state.editable.filter((node) => node.tag === "input" || node.tag === "textarea" || node.ce || node.attr === null);
      assert(editors.length === 0, `the top sheet exposes ${editors.length} editable control(s): ${JSON.stringify(editors.slice(0, 4))}`);
      assert(state.editable.every((node) => node.attr === "data-usage-metric" || node.attr === "data-usage-scope"), `the pane's controls are ${JSON.stringify(state.editable)}`);
      assert(state.cellCount > 0, "the sheet painted no value cells, so the read-only claim would be vacuous");

      const beforeCells = JSON.stringify(state.rows);
      const writesBefore = apiWrites.length;
      await pageEval(page, `(() => {
        const cell = document.querySelector("#cp-usage-top [data-usage-cell]");
        if (!cell) return false;
        cell.click();
        cell.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
        return true;
      })()`);
      await sleep(700);
      const afterClick = await topSheetState(page);
      assert(JSON.stringify(afterClick.rows) === beforeCells, "clicking a value cell changed the sheet's data");
      assert(apiWrites.length === writesBefore, `a cell interaction issued ${apiWrites.length - writesBefore} API write(s)`);
      assert(afterClick.editable.every((node) => node.attr === "data-usage-metric" || node.attr === "data-usage-scope"), `a cell interaction opened ${JSON.stringify(afterClick.editable)}`);

      const tableBefore = afterClick.tableVisibleIds.length;
      const collapseVia = await setTableCollapse(page, true);
      await sleep(600);
      const collapsed = await topSheetState(page);
      assertSheetMirrorsTable(collapsed, "the collapsed table", { allowEmptyTable: true });
      let emptyCause = null;
      if (collapsed.tableVisibleIds.length === 0) {
        assert(collapsed.emptyText.length > 0, "an emptied table left the top half with no explanation at all");
        assert(/Activity Table/i.test(collapsed.emptyText), `the empty state blames something else: "${collapsed.emptyText}"`);
        assert(!/stores no|no stored|assignment period belongs/i.test(collapsed.emptyText), `the empty state denies the stored data: "${collapsed.emptyText}"`);
        emptyCause = collapsed.emptyText;
      }
      assert((await storedPeriods(page)).length === PERIODS.length, "collapsing the table lost the stored periods, so the sentence would have been true");
      await capture(page, "04-collapsed-table-top-sheet");
      await clickVisible(page, "[data-wbs-expand-all]", "Expand All");
      await sleep(900);
      const restored = await topSheetState(page);
      assert(restored.tableVisibleIds.length === tableBefore, `expanding returned ${restored.tableVisibleIds.length} of ${tableBefore} rows`);
      assertSheetMirrorsTable(restored, "the expanded table");
      return {
        editable: state.editable.map((node) => node.attr),
        cells: state.cellCount,
        tableRowsBefore: tableBefore,
        tableRowsCollapsed: collapsed.tableVisibleIds.length,
        sheetRowsCollapsed: collapsed.rows.length,
        emptyCause,
        storedPeriods: (await storedPeriods(page)).length,
      };
    });

    await scenario("05", "Page Setup offers the Spreadsheet mark while the sheet is paned on top, and the mark drives the pane's print inclusion", async () => {
      const before = await topSheetState(page);
      assert(before.topPresent && before.splitLayout === "activity-usage-spreadsheet", `the sheet is not paned on top: ${JSON.stringify({ top: before.topPresent, layout: before.splitLayout })}`);
      await openPageSetup(page);
      const marks = await printMarks(page);
      assert(marks.spreadsheet?.present, "Page Setup's Options panel has no Spreadsheet mark");
      assert(marks.spreadsheet.disabled === false, `the Spreadsheet mark is greyed out while the sheet is the top pane (${JSON.stringify(marks.spreadsheet)})`);
      assert(marks.spreadsheet.unavailable === false, `the Options row says the sheet is not in the current view (${JSON.stringify(marks.spreadsheet)})`);
      // Non-vacuity: the name-based lookup has to resolve every sibling mark too, or "found the
      // spreadsheet box" would only prove the reader stopped crashing on one key.
      assert(marks.activityTable?.present && marks.ganttChart?.present && marks.profile?.present && marks.traceLogic?.present,
        `the Options panel is missing sibling marks: ${JSON.stringify({ table: marks.activityTable, gantt: marks.ganttChart, profile: marks.profile, trace: marks.traceLogic })}`);
      const writesBefore = apiWrites.length;

      await setPrintMark(page, "spreadsheet", false);
      const off = await topSheetState(page);
      assert(off.topPrintInclude === "off", `unmarked sheet prints with data-print-include=${String(off.topPrintInclude)}`);
      const storedOff = await printMarks(page);
      assert(storedOff.spreadsheet.checked === false, "the mark came back checked after the apply");

      await setPrintMark(page, "spreadsheet", true);
      const on = await topSheetState(page);
      assert(on.topPrintInclude === null, `marked sheet still carries data-print-include=${String(on.topPrintInclude)}`);
      assert(apiWrites.length === writesBefore, `the mark round trip issued ${apiWrites.length - writesBefore} API write(s)`);
      const stored = (await printMarks(page)).stored;
      await pageEval(page, `(() => { document.querySelector('dialog[data-desktop-dialog="page-setup"]')?.close(); return true; })()`);
      await sleep(400);
      await capture(page, "05-page-setup-spreadsheet-mark");
      return {
        marks: { profile: marks.profile?.disabled, spreadsheet: marks.spreadsheet?.disabled, trace: marks.traceLogic?.disabled },
        availabilityNote: marks.spreadsheet.note,
        offAttribute: off.topPrintInclude,
        onAttribute: on.topPrintInclude,
        storedKeys: Object.keys(stored),
        writes: apiWrites.length - writesBefore,
      };
    });

    await scenario("06", "the layout survives a reload, reverting returns the window to the table, and the whole walk wrote nothing but the seed", async () => {
      const keys = (await topSheetState(page)).storageKeys;
      await page.reload("#cp-usage-top", "reload keeps the chosen top layout");
      await page.waitFor('document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length > 0', "reload repaints the table rows");
      await sleep(1000);
      const reloaded = await topSheetState(page);
      assert(reloaded.splitLayout === "activity-usage-spreadsheet", `after reload the layout is ${String(reloaded.splitLayout)}`);
      assertSheetMirrorsTable(reloaded, "after reload");
      await openLayoutOptions(page);
      await page.setSelect("[data-top-layout]", "table-only");
      await page.waitFor('document.querySelector(".cp-p6-split[data-top-layout]")?.dataset.topLayout === "table-only"', "final revert");
      await closeLayoutOptions(page);
      await sleep(700);
      const reverted = await topSheetState(page);
      assert(reverted.topPresent === false, "the top pane is still painted after the layout was reverted");
      assert(reverted.splitLayout === "table-only", `reverted layout is ${String(reverted.splitLayout)}`);
      await capture(page, "06-back-to-table-only");

      const seedPaths = ["/resource-assignments", "/resource-assignment-periods"];
      const seedWrites = apiWrites.filter((entry) => seedPaths.some((path) => entry.url.endsWith(path)));
      const sessionWrites = apiWrites.filter((entry) => entry.url.endsWith("/open"));
      const otherWrites = apiWrites.filter((entry) => !seedPaths.some((path) => entry.url.endsWith(path)) && !entry.url.endsWith("/open"));
      assert(seedWrites.length === ASSIGNMENTS.length + PERIODS.length, `seed wrote ${seedWrites.length} of ${ASSIGNMENTS.length + PERIODS.length} expected rows`);
      assert(otherWrites.length === 0, `the witnessed interactions issued ${otherWrites.length} write(s): ${JSON.stringify(otherWrites.slice(0, 4))}`);
      assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
      assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
      report.ledger = {
        apiReads: apiReads.length,
        seedWrites: seedWrites.length,
        sessionWrites: sessionWrites.length,
        interactionWrites: otherWrites.length,
        layoutStorageKeys: keys,
        exceptions: exceptions.length,
        consoleErrors: consoleErrors.length,
        api5xx: apiFailures.length,
      };
      return { ...report.ledger, finalLayout: reverted.splitLayout };
    });

    await scenario("07", "the third Help route - the Top Layout toolbar - reaches the same sheet, is hidden by default exactly as Ch.2 prints, and writes nothing", async () => {
      const railBefore = await topRailState(page);
      assert(railBefore.familyPresent, 'the rails carry no [data-tool-family="top-layout"] family at all');
      assert(railBefore.addRemovePresent, "the top-layout family exposes no Add or Remove Buttons control");
      assert(
        !railBefore.ids.includes("top.usage-spreadsheet"),
        `the sheet button sits on the default rail although Help prints "Displays by default? No": ${JSON.stringify(railBefore.ids)}`,
      );
      for (const id of ["top.table", "top.gantt", "top.network", "top.relationships"]) {
        assert(railBefore.ids.includes(id), `Help prints ${id} as displaying by default and the rail does not carry it`);
      }

      const writesBefore = apiWrites.length;
      const row = await railMenuRow(page, "top.usage-spreadsheet");
      assert(row.checked === "false", `the add/remove row reads aria-checked=${String(row.checked)} for a button Help hides by default`);
      assert(/Activity Usage Spreadsheet/i.test(row.label), `the add/remove row is labelled "${row.label}"`);
      assert(row.hasReset, "the add/remove menu carries no Reset Toolbar row for this family");
      await pressRailMenuRow(page, "toggle-button", "top.usage-spreadsheet");

      const railAdded = await topRailState(page);
      const button = railAdded.buttons.find((entry) => entry.id === "top.usage-spreadsheet");
      assert(button, `the rail did not gain the button after the add: ${JSON.stringify(railAdded.ids)}`);
      assert(button.command === "view.top-usage-spreadsheet", `the rail button routes to ${String(button.command)}`);
      assert(button.disabled === false, `the rail button is still greyed although the project stores periods: "${button.reason}"`);
      assert(button.pressed === false, "the rail button reads pressed while the table is the painted pane");

      await clickVisible(page, '[data-tool-family="top-layout"] [data-tool-command-id="top.usage-spreadsheet"]', "Top Layout toolbar button");
      await page.waitFor('document.querySelector("#cp-usage-top") !== null', "the toolbar route paints the top pane");
      await sleep(900);
      const viaRail = await topSheetState(page);
      const railSignature = sheetSignature(viaRail);
      assert(railSignature === menuSignature, `the toolbar route and the menu route disagree: rail ${railSignature.slice(0, 170)} vs menu ${String(menuSignature).slice(0, 170)}`);
      const pressedNow = (await topRailState(page)).buttons.find((entry) => entry.id === "top.usage-spreadsheet");
      assert(pressedNow.pressed, "the rail button does not read pressed while its own pane is painted");

      await clickVisible(page, '[data-tool-family="top-layout"] [data-tool-command-id="top.table"]', "Top Layout toolbar Table button");
      await page.waitFor('document.querySelector(".cp-p6-split[data-top-layout]")?.dataset.topLayout === "table-only"', "the toolbar route hides the pane again");
      await sleep(700);
      const hidden = await topSheetState(page);
      assert(hidden.topPresent === false, "the top pane survived the toolbar's own hide");

      await railMenuRow(page, "top.usage-spreadsheet");
      await pressRailMenuRow(page, "reset-family");
      const railReset = await topRailState(page);
      assert(!railReset.ids.includes("top.usage-spreadsheet"), "Reset Toolbar left the added button on the rail");
      const storedKeys = await pageEval(page, `(() => Object.keys(localStorage).filter((key) => key.startsWith("cubi:workspace-toolbars:v2:")))()`);
      assert(apiWrites.length === writesBefore, `the toolbar walk issued ${apiWrites.length - writesBefore} API write(s)`);
      await capture(page, "07-top-layout-toolbar-route");
      report.toolbar = {
        defaultIds: railBefore.ids,
        addedCommand: button.command,
        railSignatureMatchesMenu: railSignature === menuSignature,
        resetRestoresDefault: !railReset.ids.includes("top.usage-spreadsheet"),
        storageKeys: storedKeys,
        writes: apiWrites.length - writesBefore,
      };
      return report.toolbar;
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way CB-58 pins it (apps/web/e2e/witness-boot.test.mjs): the runtime is
    // the scarce resource on this host, the artifact is the valuable one, and a harness that writes first
    // would join the LATE_RELEASE debt list a new harness may not enter. The release is caught so a failed
    // teardown cannot swallow the report.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
      page.cdp.close();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // Abort guard: stampWitnessReport certifies the survivors, so an unfinished leg must be recorded as
      // failed rather than silently reducing the scenario count the verdict gate reads.
      const seen = new Set(scenarios.map((entry) => entry.id));
      for (const id of SCENARIO_IDS) {
        if (seen.has(id)) continue;
        scenarios.push({
          id,
          name: "did not run",
          status: "fail",
          error: threw ? String(threw.stack ?? threw) : "the harness stopped before this scenario",
          at: new Date().toISOString(),
        });
      }
      report.threw = threw ? String(threw.stack ?? threw) : null;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${SCENARIO_IDS.length} scenarios passed`);
  if (failed.length) {
    for (const entry of failed) log(`FAILED ${entry.id}: ${String(entry.error ?? entry.name).split("\n")[0]}`);
  }
  if (failed.length || threw) process.exitCode = 1;
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
