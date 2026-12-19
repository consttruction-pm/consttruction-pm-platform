#!/usr/bin/env node
/**
 * TRK-003 — the Resource Explorer window proven in the real preview.
 *
 * Authority: Oracle P6 Professional Help v26 (G57535-02) Chapter 8 "Tracking Projects",
 * docs/reference/help/engineering-v26/pages.txt. Chapter 8 begins at the 0-based backslash-f chunk
 * index 371, so chunk index n carries the printed footer "Page {n-370} of 31"; every sentence below
 * was searched for in the chunk that cites it, so the page numbers here are re-derivable from the
 * committed corpus. The four chunks this suite quotes are printed pages 12, 13, 16 and 17.
 *
 * The clauses the window has to answer, in Help's own words:
 *   p.16 "The Resource Explorer window displays to the left of the Bottom Layout window. You select
 *         resource elements in this window to control the data that you want to display in the
 *         resource profile or spreadsheet."
 *   p.12 "You can click the Display Options bar in the Resource Explorer window to specify whether
 *         you want to display resource information in role or resource view."
 *   p.13 "To display data in the current layout for a resource element, click the element in the
 *         Resource Explorer window."
 *   p.13 "Open a Resource Analysis layout." then "Click the Display Options bar in the Resource
 *         Explorer window, then choose Select View and one of the following options: By Resource:
 *         Displays resources by resource ID. By Role: Displays all resources by role."
 *   p.17 "choose Group and Sort By and choose Default to show resources by level, List to show
 *         resources in a flat list, Primary Role to show resources grouped by their primary role, or
 *         Customize to specify more detailed group and sort options", with the Tip "the resource
 *         profile displays a total for the code or role, as well as for each resource assigned to the
 *         code or role".
 *   p.17 "choose Filter By and one of the options listed below" - View by Resource: All Active
 *         Resources, All Resources, Current Project's Resources, Customize; View by Role: All Roles,
 *         Current Project's Roles, Customize.
 *   p.13 the resource-security bullets: "When resource security is enabled (you have limited or no
 *         resource access), the layout options behave the following way."
 *
 * Everything is read from the mounted window in headless Chrome against the local full-stack preview
 * (demo personas and the seeded preview projects only - never a production deployment, and no
 * production setting is consulted or changed). The suite sends POST only to the preview's own resource
 * create form, assignment create form and assignment-period form (scenario S0); it sends no PUT, PATCH
 * or DELETE anywhere. Each read scenario checks the DOM the operator sees against the same route's own
 * JSON, so a claim about the layout is a claim about stored facts rather than about a template.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/resource-explorer-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
// The witness runs in preview-rps-01, the project every other V26 browser harness uses, and seeds its
// own facts there (scenario S0). The projects that already store assignments are the reference
// workspaces, and no reference workspace can be opened in a browser on this host: the v2 control-room
// read that the workspace bootstrap waits on measures 43-63 s there (measured 2026-12-13 through curl
// with the required X-Tenant-Id / X-Project-Id / X-Project-Revision headers - CUBI-REF-001 43.02 s,
// CUBI-REF-002 54.06 s, CUBI-REF-003 63.30 s, and three repeats of CUBI-REF-001 at 60.33/53.59/53.37 s,
// so nothing is cached), against 0.10 s for preview-rps-01. The client gives up mid-read and renders
// "محیط کار باز نشد", which is the same launcher defect e2e/launcher-reference-project.mjs records
// since 2026-12-10 ("sends POST /api/projects/<id>/open, gets a 200, and then renders nothing"); that
// harness, not this unit, owns the fix. Writing the assignments here instead keeps every claim in this
// file attached to facts the suite can point at, on a project that actually opens.
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-13";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "resource-explorer-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `resource-explorer-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const ROUTE_MARK = "/tracking/resource-explorer";
const PANE = "[data-explorer-pane]";
const LAYOUT = ".cp-resource-layout";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const intentionalRefusals = [];
const apiCalls = [];
const scenarios = [];
const screenshots = [];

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
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `resource-explorer-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/** Explorer requests the browser actually sent, narrowed by a query fragment. */
function explorerRequests(fragment = "") {
  return apiCalls.filter(
    (entry) => entry.kind === "request" && entry.url.includes(ROUTE_MARK) && entry.url.includes(fragment),
  );
}

function lastExplorerRequest() {
  const all = explorerRequests();
  return all.length ? all[all.length - 1] : null;
}

function wireParam(url, key) {
  // Read the parameter from the request as a URL. Stripping the "?" first - the shape this harness used
  // before run 10 - hands the whole remainder to new URL() as a pathname, so search is empty and every
  // searchParams.get returns null: the witness then reported "no filter_rows on the wire" about a request
  // whose own printed URL carried the exact condition document. The absence of a query is a harness
  // premise failure, so it says so instead of reading as a missing parameter.
  const parsed = new URL(url, "http://localhost");
  assert(parsed.search, `${url} has no query string to read ${key} from`);
  return parsed.searchParams.get(key);
}

// --- window state ------------------------------------------------------------

/**
 * One read of everything the witness asserts about the pane: the controls Help names, the rows the
 * projection returned, the layout the rows are supposed to drive, and the honest states.
 */
const paneState = `(() => {
  const pane = document.querySelector("[data-explorer-pane]");
  const layout = document.querySelector(".cp-resource-layout");
  const panel = document.querySelector("[data-tracking-panel='resource-analysis']");
  const box = (element) => {
    if (!element) return null;
    const bounds = element.getBoundingClientRect();
    return { x: Math.round(bounds.x), y: Math.round(bounds.y), width: Math.round(bounds.width), height: Math.round(bounds.height) };
  };
  const text = (root, selector) => (root?.querySelector(selector)?.textContent ?? "").trim();
  const list = (root, selector) => [...(root?.querySelectorAll(selector) ?? [])];
  const options = (name) => list(pane, '[name="' + name + '"] option').map((option) => ({
    value: option.value,
    label: option.textContent.trim(),
  }));
  const rows = list(pane, "[data-explorer-element]").map((row) => ({
    key: row.getAttribute("data-explorer-element"),
    selected: row.getAttribute("aria-selected") === "true",
    name: text(row, "td.cp-explorer-name span"),
    indent: row.querySelector("td.cp-explorer-name")?.style.getPropertyValue("--cp-explorer-depth") ?? null,
    cells: list(row, "td").map((cell) => cell.textContent.trim()),
    detached: Boolean(row.querySelector(".cp-explorer-detached")),
  }));
  const groups = list(pane, "[data-explorer-group]").map((row) => ({
    key: row.getAttribute("data-explorer-group"),
    label: text(row, "td.cp-explorer-name span"),
    members: text(row, ".cp-explorer-count"),
    cells: list(row, "td").map((cell) => cell.textContent.trim()),
  }));
  const resourceRows = list(document, "[data-tracking-resource]").map((row) => ({
    id: row.getAttribute("data-tracking-resource"),
    scoped: row.getAttribute("data-explorer-scoped") === "true",
    // The tracking read model's own columns are Resource, Type, Assignments, Activities,
    // Planned Units, ... (workspace-tracking.ts renderResources), so index 4 is planned units.
    cells: list(row, "td").map((cell) => cell.textContent.trim()),
  }));
  return {
    status: pane?.dataset.explorerStatus ?? null,
    trackingStatus: document.querySelector("[data-tracking-page]")?.dataset.trackingStatus ?? null,
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    direction: getComputedStyle(document.querySelector(".cp-workspace") || document.body).direction,
    lang: document.documentElement.lang ?? "",
    innerWidth,
    pageOverflow: document.documentElement.scrollWidth > innerWidth + 1,
    present: Boolean(pane),
    layoutChildren: list(layout, ":scope > *").map((child) => ({
      className: child.className,
      isPane: child.matches("[data-explorer-pane]"),
      hasResourceTable: Boolean(child.querySelector("[data-tracking-resource-table]")),
    })),
    paneBox: box(pane),
    tableBox: box(document.querySelector("[data-tracking-resource-table]")),
    paneLabel: pane?.getAttribute("aria-label") ?? "",
    viewButtons: list(pane, "[data-explorer-view]").map((button) => ({
      view: button.getAttribute("data-explorer-view"),
      label: button.textContent.trim(),
      pressed: button.getAttribute("aria-pressed") === "true",
    })),
    barTitle: text(pane, ".cp-explorer-bar-title"),
    filterLabels: list(pane, '[name="explorer-filter"] option').map((option) => option.textContent.trim()),
    filterValue: pane?.querySelector('[name="explorer-filter"]')?.value ?? null,
    filterFieldOptions: (() => {
      // The conditions editor's own field list, which is the only way the page can show whether the
      // controls are reachable at all: run 9 found the row rendered while no field select existed,
      // because an unclosed <select> in the editor head swallowed it.
      const select = pane?.querySelector('select[name^="explorer-filter-field-"]');
      return select ? [...select.options].map((option) => option.value).filter(Boolean).join(",") : "";
    })(),
    groupOptions: options("explorer-group"),
    groupValue: pane?.querySelector('[name="explorer-group"]')?.value ?? null,
    groupFieldOptions: options("explorer-group-field"),
    sortOptions: options("explorer-sort"),
    sortValue: pane?.querySelector('[name="explorer-sort"]')?.value ?? null,
    hasConditionsButton: Boolean(pane?.querySelector('[data-explorer-action="filter-rows"]')),
    filterEditorOpen: Boolean(pane?.querySelector("[data-explorer-filter-editor]")),
    filterRows: list(pane, "[data-explorer-filter-row]").map((row, index) => ({
      field: row.querySelector('[name="explorer-filter-field-' + index + '"]')?.value ?? null,
      is: row.querySelector('[name="explorer-filter-op-' + index + '"]')?.value ?? null,
      value: row.querySelector('[name="explorer-filter-value-' + index + '"]')?.value ?? null,
      valueDisabled: Boolean(row.querySelector('[name="explorer-filter-value-' + index + '"]')?.disabled),
    })),
    columnPickerOpen: Boolean(pane?.querySelector("[data-explorer-columns]")),
    columnBoxes: list(pane, '[name="explorer-column"]').map((box) => ({
      field: box.value,
      checked: box.checked,
      label: box.closest("label")?.textContent.trim() ?? "",
    })),
    headers: list(pane, "[data-explorer-table] thead th").map((cell) => cell.textContent.trim()),
    rows,
    groups,
    totalsCells: list(pane, "[data-explorer-totals] td").map((cell) => cell.textContent.trim()),
    totalsLabel: text(pane, "[data-explorer-totals] th"),
    footerCount: text(pane, "[data-explorer-count]"),
    basisScope: text(pane, "[data-explorer-basis-scope]"),
    basisHint: text(pane, "[data-explorer-basis]"),
    warningCodes: list(pane, "[data-explorer-warning]").map((item) => item.getAttribute("data-explorer-warning")),
    selectionIsHint: pane?.querySelector("[data-explorer-selection]")?.tagName === "P",
    selectionChips: list(pane, ".cp-explorer-chip").map((chip) => ({
      label: chip.querySelector("em")?.textContent.trim() ?? "",
      value: chip.querySelector("strong")?.textContent.trim() ?? "",
    })),
    periods: list(pane, "[data-explorer-period]").map((item) => ({
      bucket: item.getAttribute("data-explorer-period"),
      units: item.querySelector("strong")?.textContent.trim() ?? "",
    })),
    unknown: text(pane, "[data-explorer-unknown]"),
    superseded: text(pane, "[data-explorer-superseded]"),
    hasClearSelection: Boolean(pane?.querySelector('[data-explorer-action="clear-selection"]')),
    loadingState: Boolean(pane?.querySelector("[data-explorer-loading]")),
    errorCode: pane?.querySelector("[data-explorer-error]")?.getAttribute("data-explorer-error") ?? null,
    emptyText: text(pane, "[data-explorer-empty]"),
    layoutResourceRows: resourceRows,
    layoutTotalsLabel: text(document, "[data-tracking-resource-totals] th"),
    layoutTotalsCells: list(document, "[data-tracking-resource-totals] td").map((cell) => cell.textContent.trim()),
    layoutEmpty: Boolean(document.querySelector("[data-tracking-panel='resource-analysis'] [data-tracking-empty]")),
    layoutUnavailableReason: document.querySelector("[data-tracking-resource-unavailable]")?.dataset.reason ?? null,
    counts: {
      rows: rows.length,
      groups: groups.length,
      periods: list(pane, "[data-explorer-period]").length,
    },
  };
})()`;

/** Index of a rendered data column by its header label, so no position is assumed. */
function column(headers, wanted) {
  const index = headers.indexOf(wanted);
  assert(index >= 0, `the pane has no ${wanted} column: ${headers.join(",")}`);
  return index;
}

async function state(page) {
  return page.evaluate(paneState);
}

/** The same route, read straight from the server with the browser's session. */
async function directRead(page, query = "") {
  const path = `/api/projects/${projectId}/tracking/resource-explorer${query}`;
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, { credentials: "same-origin", headers: { accept: "application/json" } });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct explorer read ${query} returned ${result.status}: ${JSON.stringify(result.body)}`);
  return result.body;
}

async function waitPane(page, wanted = "loaded", timeoutMs = 120000) {
  const started = Date.now();
  const deadline = started + timeoutMs;
  while (Date.now() < deadline) {
    const status = await page.evaluate(`document.querySelector(${JSON.stringify(PANE)})?.dataset.explorerStatus ?? null`);
    if (status === wanted) return true;
    // The host is a 2-core machine shared with the owner's other lines, and a reference-project read
    // can take half a minute; a waiting witness says so each minute instead of going silent.
    if ((Date.now() - started) % 60000 < 250) {
      log(`      waiting for explorer status "${wanted}" (currently ${status ?? "absent"}, ${Math.round((Date.now() - started) / 1000)}s)`);
    }
    await sleep(250);
  }
  throw new Error(`the explorer pane never reached status "${wanted}" (last: ${await page.evaluate(`document.querySelector(${JSON.stringify(PANE)})?.dataset.explorerStatus ?? "absent"`)})`);
}

async function clickSelector(page, selector, label) {
  const done = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(selector)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(done, `${label} is missing or disabled`);
}

async function setSelect(page, name, value, label) {
  const done = await page.evaluate(`(() => {
    const select = document.querySelector(${JSON.stringify(PANE)} + ' [name="${name}"]');
    if (!select) return false;
    select.value = ${JSON.stringify(String(value))};
    if (select.value !== ${JSON.stringify(String(value))}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(done, `${label || name} did not accept ${value}`);
  await waitPane(page);
}

async function setFilterRow(page, index, part, value) {
  // Answers why a step failed, not just that it did. Run 11's "filter row 0 op did not accept is empty"
  // read as a contract gap while the real cause was that Apply had closed the editor, so a missing node
  // and a value the select genuinely refuses now say different things.
  const result = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(PANE)} + ' [name="explorer-filter-${part}-${index}"]');
    if (!input) return "no such control in the pane";
    if (input.tagName !== "SELECT" && input.disabled) return "the control is disabled";
    input.value = ${JSON.stringify(String(value))};
    if (input.value !== ${JSON.stringify(String(value))}) return "refused: options are " + [...(input.options ?? [])].map((o) => o.value).join("|");
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return "";
  })()`);
  assert(!result, `filter row ${index} ${part} did not accept ${value} (${result})`);
}

async function loginAs(page, role) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("form.persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected sign-out status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form.persona", "persona cards after sign-out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('form.persona button[name="role"][value="${role}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${role} persona card is missing`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, `${role} project selection`, 25000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
  await sleep(1000);
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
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

async function openTracking(page) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="tracking"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Tracking menu button is missing");
  // The tracking read pulls the whole assignment set through the register projection, and on this
  // 2-core host a cold first read of a project with real assignments measures tens of seconds, so a
  // 30 s wait times out on correct behaviour alone.
  await page.waitFor(
    `document.querySelector("[data-tracking-page]")?.dataset.trackingStatus === "loaded"`,
    "tracking read",
    150000,
  );
  await sleep(200);
}

/** Help p.13 step 1 of "Specify how resources are listed": "Open a Resource Analysis layout." */
async function openResourceAnalysis(page) {
  await page.click('[data-tracking-view="resource-analysis"]');
  await page.waitFor(
    `document.querySelector("[data-tracking-panel]")?.dataset.trackingPanel === "resource-analysis"`,
    "resource analysis panel",
    60000,
  );
  await page.waitFor(
    `Boolean(document.querySelector(${JSON.stringify(PANE)}))`,
    "resource explorer pane",
    60000,
  );
  await waitPane(page);
}

async function openMenu(page, key, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  await page.waitForSelector(selector, label, 30000);
  await sleep(400);
}

/**
 * The facts the explorer is allowed to display. They are written through the same forms an operator
 * uses - [data-resource-create-form] (workspace-resources.ts:893) and [data-assignment-form]
 * (workspace-assignments.ts) - because the projects that already store assignments are the reference
 * workspaces, and no reference workspace opens in a browser on this host (see the header note). Every
 * id is namespaced "R-E2E-" / "A-E2E-" so the seeded rows are identifiable in the evidence, and the
 * shape is deliberately uneven: three roles, two resources sharing a role, one resource with no
 * assignment, so grouping, filtering and the totals rollup each have something to disagree about.
 */
const SEED_RESOURCES = [
  { id: "R-E2E-CIVIL", name: "E2E Civil Crew", units: "2", uom: "h" },
  { id: "R-E2E-PIPING", name: "E2E Piping Crew", units: "1", uom: "h" },
  { id: "R-E2E-ELECT", name: "E2E Electrical Crew", units: "1", uom: "h" },
  { id: "R-E2E-IDLE", name: "E2E Unassigned Inspector", units: "1", uom: "h" },
];
const SEED_ASSIGNMENTS = [
  { id: "A-E2E-1", resource: "R-E2E-CIVIL", role: "R-E2E-CONSTRUCTION", activityIndex: 0, units: "8", cost: "1200.50" },
  { id: "A-E2E-2", resource: "R-E2E-CIVIL", role: "R-E2E-CONSTRUCTION", activityIndex: 1, units: "12", cost: "2400.00" },
  { id: "A-E2E-3", resource: "R-E2E-PIPING", role: "R-E2E-ENGINEERING", activityIndex: 0, units: "6", cost: "900.25" },
  { id: "A-E2E-4", resource: "R-E2E-PIPING", role: "R-E2E-ENGINEERING", activityIndex: 2, units: "4", cost: "600.00" },
  { id: "A-E2E-5", resource: "R-E2E-ELECT", role: "R-E2E-ENGINEERING", activityIndex: 1, units: "3", cost: "450.75" },
  { id: "A-E2E-6", resource: "R-E2E-ELECT", role: "R-E2E-COMMISSIONING", activityIndex: 3, units: "5", cost: "750.00" },
  { id: "A-E2E-7", resource: "R-E2E-CIVIL", role: "R-E2E-COMMISSIONING", activityIndex: 2, units: "2", cost: "300.00" },
  { id: "A-E2E-8", resource: "R-E2E-PIPING", role: "R-E2E-CONSTRUCTION", activityIndex: 3, units: "10", cost: "1500.00" },
];
// The explorer's period strip is fed by p6_resource_assignment_period, and nothing else in the preview
// seed writes that table. These rows go in through the assignments window's own Spreadsheet panel form
// ([data-assignment-period-form], workspace-assignments.ts:1158-1162, POSTing to
// /api/projects/<id>/p6/resource-assignment-periods at project_lifecycle_routes.py:8749), which is the
// path Help p.16 names when it says the explorer's elements "control the data that you want to display
// in the resource profile or spreadsheet". The two starts on A-E2E-1 are deliberately in different
// months and different weeks, so the element's bucket count equals the stored row count under every
// scale the pane offers (day, week and month) rather than only under the default.
const SEED_PERIODS = [
  { assignment: "A-E2E-1", start: "2026-10-05", units: "5", cost: "750.25" },
  { assignment: "A-E2E-1", start: "2026-11-09", units: "3", cost: "450.25" },
  { assignment: "A-E2E-3", start: "2026-12-07", units: "6", cost: "900.25" },
];

async function seedResource(page, spec) {
  await page.click("[data-resource-action='new']");
  await page.waitForSelector("[data-resource-create-form]", "resource create form", 20000);
  await page.setInput("[data-resource-create-form] input[name='resource-id']", spec.id);
  await page.setInput("[data-resource-create-form] input[name='resource-name']", spec.name);
  await page.setInput("[data-resource-create-form] input[name='resource-units']", spec.units);
  await page.setInput("[data-resource-create-form] input[name='resource-uom']", spec.uom);
  await page.click("[data-resource-create-form] button[type='submit']");
  const seen = await page
    .waitForSelector(`[data-resource-row][data-resource-id="${spec.id}"]`, `resource row ${spec.id}`, 30000)
    .then(() => true)
    .catch(() => false);
  const notice = await page.evaluate(
    `document.querySelector("[data-resource-notice]")?.textContent ?? "(no notice)"`,
  );
  assert(seen, `resource ${spec.id} never appeared in the register; the form answered "${notice}"`);
}

async function seedAssignment(page, spec) {
  await page.click("[data-assignment-action='new']");
  await page.waitForSelector("[data-assignment-form]", "assignment create form", 20000);
  // The resource and activity selectors are filled by an async dictionary read that resolves after the
  // form is first painted (workspace-assignments.ts:1481 "void loadResources()", rendered at 1476), and
  // that resolution repaints the whole form. Filling before it settles loses the typed values, and
  // filling after an empty paint reads zero options, so the suite waits for real options first.
  const filled = await page
    .waitFor(
      `[...document.querySelectorAll('[data-assignment-form] select[name="resource-id"] option')]
        .some((option) => option.value !== "")`,
      "assignment resource dictionary",
      30000,
    )
    .then(() => true)
    .catch(() => false);
  if (!filled) {
    const err = await page.evaluate(
      `document.querySelector("[data-assignment-resource-error]")?.textContent ?? "(no error notice)"`,
    );
    assert(false, `the assignment form never offered a resource to assign: ${err}`);
  }
  await sleep(1200);
  const activities = await page.evaluate(`(() => {
    const select = document.querySelector('[data-assignment-form] select[name="activity-id"]');
    if (!select) return [];
    return [...select.querySelectorAll("option")].map((option) => option.value).filter((value) => value !== "");
  })()`);
  assert(activities.length > 0, "the assignment form offers no activity to assign work to");
  const activityId = activities[Math.min(spec.activityIndex, activities.length - 1)];
  const resourceOptions = await page.evaluate(`(() => {
    const select = document.querySelector('[data-assignment-form] select[name="resource-id"]');
    if (!select) return [];
    return [...select.querySelectorAll("option")].map((option) => option.value).filter((value) => value !== "");
  })()`);
  assert(
    resourceOptions.includes(spec.resource),
    `resource ${spec.resource} is not offered by the dictionary selector: ${resourceOptions.join(",")}`,
  );
  await page.setInput("[data-assignment-form] input[name='assignment-id']", spec.id);
  await page.setSelect("[data-assignment-form] select[name='activity-id']", activityId);
  await page.setSelect("[data-assignment-form] select[name='resource-id']", spec.resource);
  await page.setInput("[data-assignment-form] input[name='role-id']", spec.role);
  await page.setInput("[data-assignment-form] input[name='units']", spec.units);
  await page.setInput("[data-assignment-form] input[name='unit']", "hour");
  await page.setInput("[data-assignment-form] input[name='planned-cost']", spec.cost);
  await page.setInput("[data-assignment-form] input[name='currency']", "USD");
  const stuck = await page.evaluate(`(() => {
    const form = document.querySelector("[data-assignment-form]");
    if (!form) return null;
    const value = (name) => {
      const field = form.querySelector('[name="' + name + '"]');
      return field ? field.value : null;
    };
    return {
      assignmentId: value("assignment-id"),
      resourceId: value("resource-id"),
      roleId: value("role-id"),
      units: value("units"),
    };
  })()`);
  assert(
    stuck && stuck.assignmentId === spec.id && stuck.resourceId === spec.resource && stuck.units === spec.units,
    `the form repainted under the seed and lost the typed values: ${JSON.stringify(stuck)}`,
  );
  await page.click("[data-assignment-form] button[type='submit']");
  const seen = await page
    .waitForSelector(`[data-assignment-row][data-assignment-id="${spec.id}"]`, `assignment row ${spec.id}`, 30000)
    .then(() => true)
    .catch(() => false);
  const notice = await page.evaluate(
    `document.querySelector("[data-assignment-notice]")?.textContent ?? "(no notice)"`,
  );
  assert(seen, `assignment ${spec.id} never appeared in the register; the form answered "${notice}"`);
  return activityId;
}

/**
 * Adds one time-phased period to a stored assignment: select its row, open the Spreadsheet panel, fill
 * the three fields, submit. The panel is only rendered once the stored-period read resolves
 * (workspace-assignments.ts:1145-1154), and the form only exists for a selected assignment, so waiting
 * for the form covers both. Success is the "Period saved." notice plus the row reappearing in the panel
 * after the reload at 1450.
 */
async function seedPeriod(page, spec) {
  await page.click(`[data-assignment-row][data-assignment-id="${spec.assignment}"]`);
  await page.click("[data-assignment-tab='spreadsheet']");
  const formReady = await page
    .waitForSelector("[data-assignment-period-form]", `period form for ${spec.assignment}`, 20000)
    .then(() => true)
    .catch(() => false);
  if (!formReady) {
    const panel = await page.evaluate(
      `document.querySelector('[data-assignment-panel="spreadsheet"]')?.textContent ?? "(no spreadsheet panel)"`,
    );
    assert(false, `the spreadsheet panel offers no period form for ${spec.assignment}: ${panel.slice(0, 140)}`);
  }
  await page.setInput("[data-assignment-period-form] input[name='period-start']", spec.start);
  await page.setInput("[data-assignment-period-form] input[name='period-units']", spec.units);
  await page.setInput("[data-assignment-period-form] input[name='period-cost']", spec.cost);
  await page.click("[data-assignment-period-form] button[type='submit']");
  const saved = await page
    .waitForSelector(
      `[data-assignment-period-row][data-period-start="${spec.start}"]`,
      `period row ${spec.assignment} ${spec.start}`,
      30000,
    )
    .then(() => true)
    .catch(() => false);
  const notice = await page.evaluate(
    `document.querySelector("[data-assignment-period-notice]")?.textContent ?? "(no notice)"`,
  );
  assert(
    saved,
    `period ${spec.start} for ${spec.assignment} never appeared in the panel; the form answered "${notice}"`,
  );
}

/** Reads the stored facts back through the same routes the panes use, so the seed is proven, not assumed. */
async function readStoredFacts(page) {
  return page.evaluate(`(async () => {
    const base = "/api/projects/${projectId}/p6/";
    const [resources, assignments, periods] = await Promise.all([
      fetch(base + "resources").then((response) => response.json()),
      fetch(base + "resource-assignments").then((response) => response.json()),
      fetch(base + "resource-assignment-periods")
        .then((response) => (response.ok ? response.json() : { periods: [], routeStatus: response.status }))
        .catch(() => ({ periods: [], routeStatus: 0 })),
    ]);
    return {
      resources: (resources.resources ?? []).map((item) => item.resource?.resource_id).filter(Boolean),
      assignments: (assignments.assignments ?? []).map((item) => item.assignment?.assignment_id).filter(Boolean),
      periods: (periods.periods ?? [])
        .map((item) => item.period)
        .filter(Boolean)
        .map((item) => ({
          key: String(item.assignment_id) + "|" + String(item.period_start).slice(0, 10),
          resourceId: String(item.resource_id),
          bucket: String(item.period_start).slice(0, 10),
        })),
      periodsRouteStatus: periods.routeStatus ?? 200,
    };
  })()`, { awaitPromise: true });
}

async function viewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await sleep(400);
}

const report = {
  contract: "resource-explorer.v1",
  baseUrl,
  projectId,
  gitHead: gitHead(),
  testedCodeSha,
  capturedAt: new Date().toISOString(),
  scenarios,
  screenshots,
  exceptions,
  consoleErrors,
  apiFailures,
  intentionalRefusals,
  apiCalls,
  counts: {},
};

function writeReport() {
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`, "utf8");
  writeFileSync(join(evidenceDir, "witness-report.json"), `${JSON.stringify(report, null, 2)}\n`, "utf8");
}

async function main() {
  log(`CUBI Resource Explorer V26 E2E - ${baseUrl} (project ${projectId})`);
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes(ROUTE_MARK)) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes(ROUTE_MARK)) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  let servedBundle = null;

  try {
    await page.navigate(`${baseUrl}/app?view=live`, null, "first load").catch(() => {});
    await loginAs(page, "admin");
    await setLanguage(page, "en");
    servedBundle = await page.evaluate(`(async () => {
      // Hash the file the document actually points at, read out of the DOM instead of assumed: the
      // preview serves the workspace bundle from the src in app.html, so a hardcoded path could
      // name bytes the page never loaded.
      const script = document.querySelector('script[src*="main.bundle"]');
      if (!script) return null;
      const requested = new URL(script.getAttribute("src"), location.href).href;
      const response = await fetch(requested);
      const buffer = await response.arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", buffer);
      return {
        src: script.getAttribute("src"),
        url: response.url,
        status: response.status,
        bytes: buffer.byteLength,
        sha256: [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join(""),
      };
    })()`, { awaitPromise: true });

    await viewport(page, 1366, 768);
    // S0 writes through the operator forms, so it runs before any read scenario and is skipped for a
    // fact that already exists: a rerun against a warm database must not 409 on its own ids.
    await scenario("S0", "the explorer's facts are seeded through the resource, assignment and period forms", async () => {
      const before = await readStoredFacts(page);
      await openMenu(page, "resources", "[data-resource-action='new']", "resources window");
      for (const spec of SEED_RESOURCES) {
        if (before.resources.includes(spec.id)) continue;
        await seedResource(page, spec);
      }
      await openMenu(page, "assignments", "[data-assignment-action='new']", "assignments window");
      const created = [];
      for (const spec of SEED_ASSIGNMENTS) {
        if (before.assignments.includes(spec.id)) continue;
        created.push(await seedAssignment(page, spec));
      }
      const after = await readStoredFacts(page);
      const missingResources = SEED_RESOURCES.map((s) => s.id).filter((id) => !after.resources.includes(id));
      const missingAssignments = SEED_ASSIGNMENTS.map((s) => s.id).filter((id) => !after.assignments.includes(id));
      assert(missingResources.length === 0, `resources the forms did not store: ${missingResources.join(",")}`);
      assert(missingAssignments.length === 0, `assignments the forms did not store: ${missingAssignments.join(",")}`);
      // Time-phased rows last, because a period needs its assignment to exist. The panel reloads the
      // whole period list after each save, so one seeded row is visible while the next is typed.
      const storedKeys = new Set(before.periods.map((row) => row.key));
      let periodsWritten = 0;
      for (const spec of SEED_PERIODS) {
        if (storedKeys.has(`${spec.assignment}|${spec.start}`)) continue;
        await seedPeriod(page, spec);
        periodsWritten += 1;
      }
      const settled = await readStoredFacts(page);
      const missingPeriods = SEED_PERIODS.map((s) => `${s.assignment}|${s.start}`).filter(
        (key) => !settled.periods.some((row) => row.key === key),
      );
      assert(
        missingPeriods.length === 0,
        `periods the form did not store: ${missingPeriods.join(",")} (route status ${settled.periodsRouteStatus})`,
      );
      return {
        resourcesStored: settled.resources.length,
        assignmentsStored: settled.assignments.length,
        periodsStored: settled.periods.length,
        periodsWritten,
        writtenThisRun: created.length + periodsWritten,
      };
    });
    await openTracking(page);

    await scenario("S1", "Resource Analysis opens the explorer beside the layout rows, from stored facts", async () => {
      assert(servedBundle?.sha256 && servedBundle.status === 200, `the served bundle is not identified: ${JSON.stringify(servedBundle)}`);
      await openResourceAnalysis(page);
      const view = await state(page);
      // Help p.16: "The Resource Explorer window displays to the left of the Bottom Layout window."
      assert(view.layoutChildren.length === 2, `the resource layout holds ${view.layoutChildren.length} children: ${JSON.stringify(view.layoutChildren)}`);
      assert(view.layoutChildren[0].isPane, "the explorer is not the first child of the resource layout");
      assert(view.layoutChildren[1].hasResourceTable, "the layout's resource table is not beside the explorer");
      assert(view.paneBox && view.paneBox.width >= 240 && view.paneBox.height > 120, `the pane box is ${JSON.stringify(view.paneBox)}`);
      assert(view.status === "loaded", `pane status is ${view.status}`);
      assert(view.counts.rows > 0, "the explorer lists no resource rows for the seeded project");
      assert(view.rows.every((row) => row.key.startsWith("resource:")), `element keys are not resource-keyed: ${view.rows.map((row) => row.key).join(",")}`);
      // The rows are the projection's rows, in the projection's order.
      const read = await directRead(page, "?view=resource");
      assert(read.contract_version === "resource-explorer.v1", `contract_version is ${read.contract_version}`);
      assert(
        view.rows.map((row) => row.key).join(",") === read.elements.map((element) => element.key).join(","),
        `the DOM lists ${view.rows.length} rows, the route returns ${read.elements.length}`,
      );
      assert(view.footerCount === `${read.elements.length} rows`, `the footer reads "${view.footerCount}"`);
      // The matrix claim is that the values come from stored data, so the totals row has to be the
      // route's rollup of persisted assignments rather than a constant. The column is found by its
      // header rather than by position, because the visible set is the operator's choice.
      const assignmentColumn = column(view.headers, "Assignments");
      const totalsAssignment = read.totals.assignment_count;
      const shownAssignment = view.rows.reduce((sum, row) => sum + (Number(row.cells[assignmentColumn]) || 0), 0);
      assert(Number.isFinite(totalsAssignment), `route totals are ${JSON.stringify(read.totals)}`);
      assert(shownAssignment === totalsAssignment, `the column adds to ${shownAssignment}, the route totals ${totalsAssignment}`);
      // The totals row's first data column is the row label, so its cells start one column late.
      assert(
        Number(view.totalsCells[assignmentColumn - 1]) === totalsAssignment,
        `the totals row reads ${view.totalsCells.join(",")} against ${totalsAssignment}`,
      );
      // The matrix row this unit closes is that the explorer's resource values "agree with the
      // Tracking views". Both halves are on screen now: the explorer's own column and the tracking
      // read model's resource table, from two different routes.
      const plannedColumn = column(view.headers, "Planned Units");
      const layoutById = new Map(view.layoutResourceRows.map((row) => [row.id, row.cells[4]]));
      const rowByKey = new Map(view.rows.map((row) => [row.key, row]));
      const compared = read.elements
        .map((element) => {
          const id = element.key.slice("resource:".length);
          return [
            id,
            // The contract carries the rollups flat on the element (resource_explorer.py's Element
            // projection, pinned by apps/web/src/resource-explorer.test.ts), not nested under a
            // "values" bag, so the comparison reads the field the route actually answers with.
            String(element.planned_units ?? ""),
            rowByKey.get(element.key)?.cells[plannedColumn],
            layoutById.get(id),
          ];
        })
        .filter((entry) => entry[3] !== undefined);
      assert(compared.length > 0, "the explorer and the tracking table share no resource row");
      const mismatched = compared.filter((entry) => !(entry[1] === entry[2] && entry[2] === entry[3]));
      assert(
        mismatched.length === 0,
        `route, pane and tracking table disagree on planned units: ${JSON.stringify(mismatched.slice(0, 4))}`,
      );
      await capture(page, "s1-pane-beside-rows");
      return {
        bundle: servedBundle,
        rows: view.counts.rows,
        totalsAssignment,
        basis: read.basis,
        headers: view.headers,
      };
    });

    await scenario("S2", "Display Options > Select View switches By Resource to By Role on the wire", async () => {
      const before = await state(page);
      // Help p.13 names the two options; the pane offers exactly them.
      assert(before.viewButtons.length === 2, `Select View offers ${before.viewButtons.length} options`);
      const labels = before.viewButtons.map((button) => button.label).join(",");
      assert(/By Resource/.test(labels) && /By Role/.test(labels), `Select View reads ${labels}`);
      assert(before.viewButtons.find((button) => button.view === "resource")?.pressed, "By Resource is not the pressed view");
      assert(before.barTitle.includes("Display Options"), `the bar title is ${before.barTitle}`);

      await clickSelector(page, `${PANE} [data-explorer-view="role"]`, "By Role");
      await waitPane(page);
      const after = await state(page);
      const request = lastExplorerRequest();
      assert(request?.url.includes("view=role"), `the role view never reached the wire: ${request?.url}`);
      assert(after.viewButtons.find((button) => button.view === "role")?.pressed, "By Role did not become the pressed view");
      assert(after.counts.rows > 0, "the role view lists no rows for the seeded project");
      assert(after.rows.every((row) => row.key.startsWith("role:")), `role element keys are wrong: ${after.rows.map((row) => row.key).join(",")}`);
      const read = await directRead(page, "?view=role");
      assert(read.elements.every((element) => element.kind === "role"), "the route returned a non-role element in role view");
      assert(read.elements.every((element) => Array.isArray(element.resource_ids)), "role rows carry no resource list");
      // The By Role view cannot group by a resource's primary role, and the pane says so by omitting
      // the option rather than letting the projection refuse it.
      assert(!after.groupOptions.some((option) => option.value === "primary_role"), "the role view still offers Primary Role");
      assert(after.sortOptions.some((option) => option.value === "resource_count"), "the role view has no Resource Count sort");
      // Help p.17: View by Role lists exactly three Filter By options.
      assert(
        after.filterLabels.join(",") === "All Roles,Current Project's Roles,Customize",
        `role Filter By reads ${after.filterLabels.join(",")}`,
      );
      await capture(page, "s2-by-role");
      return {
        resourceRows: before.counts.rows,
        roleRows: after.counts.rows,
        request: request?.url,
        groupOptions: after.groupOptions.map((option) => option.value),
        filterLabels: after.filterLabels,
      };
    });

    await scenario("S3", "clicking an element drives the current layout with that element's data", async () => {
      await clickSelector(page, `${PANE} [data-explorer-view="resource"]`, "By Resource");
      await waitPane(page);
      const read = await directRead(page, "?view=resource");
      // Pick a row the layout can actually scope: an element whose stored resource ids appear in the
      // tracking read model's own resource rows.
      const layoutIds = new Set((await state(page)).layoutResourceRows.map((row) => row.id));
      // A resource element names one resource (element.resource_id); only a role element carries a list
      // (element.resource_ids), which S2 pins - so the overlap test reads whichever the element has.
      const elementResourceIds = (element) =>
        element.resource_ids ?? (element.resource_id ? [element.resource_id] : []);
      const candidate = read.elements.find((element) =>
        elementResourceIds(element).some((id) => layoutIds.has(id)));
      assert(candidate, `no explorer element overlaps the layout rows (${[...layoutIds].join(",")})`);
      const clicked = await page.evaluate(`(() => {
        const row = document.querySelector(${JSON.stringify(PANE)} + ' [data-explorer-element="' + ${JSON.stringify(candidate.key)} + '"]');
        if (!row) return false;
        row.click();
        return true;
      })()`);
      assert(clicked, `the row ${candidate.key} is not in the pane`);
      await waitPane(page);
      const request = lastExplorerRequest();
      assert(
        request?.url.includes(`selected=${encodeURIComponent(candidate.key)}`),
        `the click did not send the element key: ${request?.url}`,
      );
      const scoped = await state(page);
      const fresh = await directRead(page, `?view=resource&selected=${encodeURIComponent(candidate.key)}`);
      // Help p.13: "To display data in the current layout for a resource element, click the element
      // in the Resource Explorer window."
      assert(scoped.rows.some((row) => row.selected), "the clicked row is not marked selected");
      assert(!scoped.selectionIsHint, "the selection strip is still the click-a-row hint");
      assert(scoped.hasClearSelection, "the pane offers no way back to the unscoped layout");
      const expected = fresh.selection.resource_ids;
      assert(expected.length > 0, `the route scoped the selection to ${expected.length} resources`);
      assert(
        scoped.layoutResourceRows.length === expected.length,
        `the layout shows ${scoped.layoutResourceRows.length} rows for ${expected.length} selected resources`,
      );
      assert(scoped.layoutResourceRows.every((row) => row.scoped), "the scoped rows are not marked as scoped");
      assert(
        scoped.layoutResourceRows.map((row) => row.id).sort().join(",") === [...expected].sort().join(","),
        `the layout rows are ${scoped.layoutResourceRows.map((row) => row.id).join(",")}, the element holds ${expected.join(",")}`,
      );
      assert(scoped.layoutTotalsLabel === "Selection total", `the totals row reads ${scoped.layoutTotalsLabel}`);
      // The Tip's other half (p.17): the profile shows the element's own total, not the project's.
      const routePlanned = fresh.selection.totals.planned_units ?? null;
      const chip = scoped.selectionChips.find((entry) => entry.label === "Planned Units");
      assert(chip, `the selection strip carries ${JSON.stringify(scoped.selectionChips)}`);
      assert(
        chip.value === (routePlanned === null ? "—" : String(routePlanned)),
        `the strip shows ${chip.value} against the route total ${JSON.stringify(routePlanned)}`,
      );
      assert(
        routePlanned === null || scoped.layoutTotalsCells.includes(String(routePlanned)),
        `the layout totals row is ${JSON.stringify(scoped.layoutTotalsCells)}, the element total is ${JSON.stringify(routePlanned)}`,
      );
      // The bucket strip is the client's rendering of the selection's own period rollup
      // (resource-explorer.ts:843-850 over selection.totals.periods, rolled in resource_explorer.py at
      // 443-465 and 598-655), and that rollup is built from p6_resource_assignment_period rows
      // (resource_explorer.py:874-891). basis.periods only names the source - it reads
      // "persisted_assignment_periods" whenever the repository is wired, whether or not it holds a row,
      // and "unavailable" only when there is no repository at all (738-741) - so the strip is compared
      // with the stored table rather than with that label.
      const storedForSelection = (await readStoredFacts(page)).periods.filter((row) =>
        expected.includes(row.resourceId),
      );
      const routeBuckets = fresh.selection.totals.periods;
      assert(
        storedForSelection.length > 0,
        `the seed left no stored periods for the selected resources (${expected.join(",")})`,
      );
      assert(
        routeBuckets.length === storedForSelection.length,
        `the route rolls ${routeBuckets.length} buckets from ${storedForSelection.length} stored period rows: ${JSON.stringify(routeBuckets)}`,
      );
      assert(
        scoped.counts.periods === routeBuckets.length,
        `the strip draws ${scoped.counts.periods} buckets, the route returns ${routeBuckets.length}`,
      );
      assert(
        scoped.periods.map((period) => period.bucket).join(",") ===
          routeBuckets.map((bucket) => bucket.bucket).join(","),
        `the strip labels are ${scoped.periods.map((period) => period.bucket).join(",")}, the route buckets are ${routeBuckets.map((bucket) => bucket.bucket).join(",")}`,
      );
      assert(
        scoped.periods.every((period) => /^\d{4}-\d{2}-\d{2}$/.test(period.bucket)),
        `bucket labels are ${scoped.periods.map((period) => period.bucket).join(",")}`,
      );
      // The unavailable branch is pinned from the other side too: with a wired repository the pane must
      // not tell the operator that no periods are stored (resource-explorer.ts:873-874).
      assert(
        fresh.basis.periods === "persisted_assignment_periods",
        `basis.periods reads ${JSON.stringify(fresh.basis.periods)}`,
      );
      assert(
        !scoped.basisHint.includes("no assignment periods are stored"),
        `the basis hint claims periods are absent: ${scoped.basisHint}`,
      );
      await capture(page, "s3-clicked-element");

      await clickSelector(page, `${PANE} [data-explorer-action="clear-selection"]`, "Clear selection");
      await waitPane(page);
      const cleared = await state(page);
      assert(cleared.selectionIsHint, "clearing left a selection behind");
      assert(cleared.layoutResourceRows.every((row) => !row.scoped), "the layout still reports scoped rows");
      assert(cleared.layoutTotalsLabel === "Total", `after clearing the totals row reads ${cleared.layoutTotalsLabel}`);
      assert(cleared.layoutResourceRows.length > scoped.layoutResourceRows.length, "the unscoped layout did not widen back");
      return {
        clicked: candidate.key,
        selectedResources: expected,
        scopedRows: scoped.layoutResourceRows.length,
        unscopedRows: cleared.layoutResourceRows.length,
        periods: scoped.counts.periods,
        periodBuckets: scoped.periods.map((period) => period.bucket),
        storedPeriodRows: storedForSelection.map((row) => row.key),
        basisPeriods: fresh.basis.periods,
        totalsLabel: cleared.layoutTotalsLabel,
      };
    });

    await scenario("S4", "Group and Sort By offers Help's four options and its Tip holds in the DOM", async () => {
      const initial = await state(page);
      const values = initial.groupOptions.map((option) => option.value).join(",");
      // Help p.17 words the four as Default (level), List, Primary Role, Customize.
      assert(values === "level,list,primary_role,customize", `Group and Sort By reads ${values}`);
      assert(initial.groupValue === "level", `default group is ${initial.groupValue}`);
      assert(/Default/.test(initial.groupOptions[0].label) && /level/.test(initial.groupOptions[0].label), `first label is ${initial.groupOptions[0].label}`);
      // "Default to show resources by level" is the hierarchy: the pane indents each row by its level
      // rather than banding rows under a header, so this grouping adds no header of its own.
      assert(initial.counts.groups === 0, `level grouping renders ${initial.counts.groups} header rows`);
      assert(initial.rows.every((row) => row.indent !== null), "level rows carry no depth marker");

      // Tip (p.17): "the resource profile displays a total for the code or role, as well as for each
      // resource assigned to the code or role." Every header has to carry its members' total.
      const read = await directRead(page, "?view=resource&group=primary_role");
      await setSelect(page, "explorer-group", "primary_role", "Group and Sort By");
      const grouped = await state(page);
      assert(grouped.counts.groups > 0, "primary role grouping renders no headers");
      const role = read.groups.find((entry) => entry.element_count > 1) ?? read.groups[0];
      const header = grouped.groups.find((entry) => entry.key === role.key);
      assert(header, `the header ${role.key} is not rendered`);
      const members = grouped.rows.filter((row) => role.element_keys.includes(row.key));
      assert(members.length === role.element_count, `${role.key} renders ${members.length} members, the route groups ${role.element_count}`);
      const assignmentIndex = column(grouped.headers, "Assignments");
      const sum = members.reduce((total, row) => total + (Number(row.cells[assignmentIndex]) || 0), 0);
      assert(Number(header.cells[assignmentIndex]) === sum, `the ${role.label} header shows ${header.cells[assignmentIndex]} against its members' ${sum}`);
      assert(header.members === String(role.element_count), `the header count badge reads ${header.members} against ${role.element_count}`);
      await capture(page, "s4-primary-role");

      // "List to show resources in a flat list" - no headers at all.
      await setSelect(page, "explorer-group", "list", "Group and Sort By");
      const flat = await state(page);
      assert(flat.counts.groups === 0, `the flat list still renders ${flat.counts.groups} headers`);
      assert(flat.counts.rows === grouped.counts.rows, `the flat list shows ${flat.counts.rows} rows against ${grouped.counts.rows} grouped`);
      assert(flat.rows.every((row) => row.indent === "0" || row.indent === null), "flat rows keep a hierarchy indent");
      await capture(page, "s4-flat-list");

      // "Customize to specify more detailed group and sort options" - the second field is the
      // documented custom form, and it travels on the wire.
      await setSelect(page, "explorer-group", "customize", "Group and Sort By");
      const custom = await state(page);
      assert(custom.groupFieldOptions.length > 0, "Customize offers no field to group by");
      assert(explorerRequests("group_field=").length >= 1, "the custom group field never reached the wire");
      assert(custom.sortValue !== null, "the custom form has no sort field");
      await setSelect(page, "explorer-group-field", "parent_resource_id", "group field");
      const byParent = await state(page);
      assert(byParent.counts.groups > 0, "grouping by parent resource renders no headers");
      await capture(page, "s4-customize");
      return {
        options: initial.groupOptions.map((option) => option.value),
        roleGroups: read.groups.length,
        checkedGroup: { key: role.key, label: role.label, header: header.cells[assignmentIndex], members: sum },
        flatHeaders: flat.counts.groups,
        customFields: custom.groupFieldOptions.map((option) => option.value),
      };
    });

    await scenario("S5", "Filter By lists Help's options and Customize sends its conditions as JSON", async () => {
      await setSelect(page, "explorer-group", "level", "Group and Sort By");
      const resource = await state(page);
      // Help p.17, View by Resource. The page names the four options; it never states the order they are
      // offered in, and the product's RESOURCE_FILTERS (resource-explorer.ts:28) puts All Resources
      // first while the corpus bullets run All Active Resources first, so the set is compared sorted and
      // "Customize" is pinned to the end because Conditions depends on it. The ordering difference is
      // recorded in the evidence as an owner decision, not asserted away.
      assert(
        resource.filterLabels.slice().sort().join(",") ===
          ["All Active Resources", "All Resources", "Current Project's Resources", "Customize"].sort().join(","),
        `resource Filter By reads ${resource.filterLabels.join(",")}`,
      );
      assert(
        resource.filterLabels[resource.filterLabels.length - 1] === "Customize",
        `resource Filter By ends on ${resource.filterLabels.join(",")}`,
      );
      await setSelect(page, "explorer-filter", "all", "Filter By");
      const all = await state(page);
      assert(explorerRequests("filter=all&").length >= 1, "All Resources never reached the wire");
      const allRead = await directRead(page, "?view=resource&filter=all");
      // The enterprise scope is the documented divergence: p.17 says "All Resources: Displays all
      // resources defined for the enterprise.", and a project-scoped store cannot answer that, so the
      // read says so out loud.
      const divergence = (allRead.divergence ?? []).map((entry) => entry.code).join(",");
      assert(divergence.includes("ENTERPRISE_FILTER_SCOPE_PROJECT"), `the read reports divergence ${divergence || "nothing"}`);
      assert(all.basisHint.length > 0, "the pane hides the divergence the route reported");
      // Not just "something is said": the sentence has to be the route's own divergence detail.
      const divergenceDetail = (allRead.divergence ?? [])[0]?.detail ?? "";
      assert(divergenceDetail.length > 0, `the read carries no divergence detail: ${JSON.stringify(allRead.divergence)}`);
      assert(
        all.basisHint.includes(divergenceDetail.slice(0, 40)),
        `the pane's basis block reads "${all.basisHint}", the route says "${divergenceDetail}"`,
      );

      // Customize: the conditions are the three columns Help's filter table has.
      assert(resource.hasConditionsButton, "Display Options offers no Conditions control");
      await clickSelector(page, `${PANE} [data-explorer-action="filter-rows"]`, "Conditions");
      const editor = await state(page);
      assert(editor.filterEditorOpen, "the conditions editor did not open");
      await clickSelector(page, `${PANE} [data-explorer-action="add-filter-row"]`, "Add condition");
      const withRow = await state(page);
      assert(withRow.filterRows.length === 1, `the editor holds ${withRow.filterRows.length} rows`);
      assert(withRow.filterValue === "customize", `adding a condition left Filter By on ${withRow.filterValue}`);
      // The row has to be reachable, not just present in the markup: run 9 failed here because the
      // editor's Match <select> was never closed, so the parser nested the button and the row inside it
      // and no explorer-filter-field-N control existed on the page. The list is also view-scoped by
      // explorerFilterFieldsFor (resource-explorer.ts:493-497), and this is the resource view.
      assert(
        withRow.filterFieldOptions ===
          "resource_id,name,resource_type,primary_role,unit_of_measure,is_active,parent_resource_id",
        `the resource view's condition offers [${withRow.filterFieldOptions}]`,
      );
      // "is one of" values legitimately carry commas, which is why the condition goes over the wire as
      // one JSON document instead of a comma-joined form encoding.
      const commaValue = "labor,material";
      await setFilterRow(page, 0, "field", "resource_type");
      await setFilterRow(page, 0, "op", "is one of");
      await setFilterRow(page, 0, "value", commaValue);
      await clickSelector(page, `${PANE} [data-explorer-action="apply-filter"]`, "Apply");
      await waitPane(page);
      const applied = lastExplorerRequest();
      const encoded = wireParam(applied.url, "filter_rows");
      assert(encoded, `no filter_rows on the wire: ${applied.url}`);
      const rowsOnWire = JSON.parse(encoded);
      assert(
        rowsOnWire.length === 1 && rowsOnWire[0].field === "resource_type" && rowsOnWire[0].is === "is one of" && rowsOnWire[0].value === commaValue,
        `the wire carries ${encoded}`,
      );
      const afterApply = await state(page);
      assert(afterApply.status === "loaded", `the customize read left the pane on ${afterApply.status} ${afterApply.errorCode ?? ""}`);

      // Apply commits and collapses the editor. Run 11 failed here with "filter row 0 op did not accept
      // is empty", which the read-only probe showed was a missing node rather than a refused option: after
      // Apply the pane holds editorOpen false and no explorer-filter-*-0 control at all, while Filter By
      // stays on customize. The conditions are not thrown away - reopening restores the applied row - so
      // the witness pins both halves instead of assuming the editor stays open.
      assert(afterApply.filterEditorOpen === false, "the conditions editor stayed open after Apply");
      assert(afterApply.filterRows.length === 0, `Apply left ${afterApply.filterRows.length} row controls on screen`);
      await clickSelector(page, `${PANE} [data-explorer-action="filter-rows"]`, "Conditions");
      const reopened = await state(page);
      assert(reopened.filterEditorOpen, "Conditions did not reopen after Apply");
      assert(
        reopened.filterRows.length === 1 &&
          reopened.filterRows[0].field === "resource_type" &&
          reopened.filterRows[0].is === "is one of" &&
          reopened.filterRows[0].value === commaValue,
        `reopening the editor restored ${JSON.stringify(reopened.filterRows)}`,
      );

      // A unary operator takes no value, and the projection refuses a blank one, so the pane disables
      // the field and sends null. The disabled state exists only while the editor is open, so it is read
      // before Apply rather than after it.
      await setFilterRow(page, 0, "op", "is empty");
      const unaryRow = (await state(page)).filterRows[0];
      assert(unaryRow.valueDisabled, "the value field stays editable for an operator that takes none");
      await clickSelector(page, `${PANE} [data-explorer-action="apply-filter"]`, "Apply");
      await waitPane(page);
      const unaryUrl = lastExplorerRequest().url;
      const unaryEncoded = wireParam(unaryUrl, "filter_rows");
      // An operator that takes no value still sends the condition: the wire document holds
      // "value":null, it does not drop the parameter. Without this assertion JSON.parse(null) answers
      // null and the next line fails with a TypeError that hides which of the two happened.
      assert(unaryEncoded, `a unary condition sent no filter_rows at all: ${unaryUrl}`);
      const unaryWire = JSON.parse(unaryEncoded);
      assert(unaryWire[0].value === null, `a unary condition sent value ${JSON.stringify(unaryWire[0].value)}`);
      await capture(page, "s5-customize-conditions");

      // Back to a documented option so the scenarios after this one read a plain list.
      await setSelect(page, "explorer-filter", "current_project", "Filter By");
      const cleared = await state(page);
      assert(cleared.filterEditorOpen === false || cleared.filterRows.length === 0, "leaving Customize kept the conditions");

      // The same editor in By Role offers the role dictionary's columns instead, which is what Help's
      // "View by Role ... Customize" row implies (printed p. 17) and what explorerFilterFieldsFor
      // ("role") declares. Switching Select View resets the query (workspace-tracking.ts:1086-1100), so
      // the conditions do not survive it - and the pane is put back on By Resource for the scenarios
      // that follow.
      await clickSelector(page, `${PANE} [data-explorer-view="role"]`, "By Role");
      await waitPane(page);
      await clickSelector(page, `${PANE} [data-explorer-action="filter-rows"]`, "Conditions");
      await clickSelector(page, `${PANE} [data-explorer-action="add-filter-row"]`, "Add condition");
      const roleEditor = await state(page);
      assert(
        roleEditor.filterFieldOptions === "role_id,name,parent_role_id",
        `the role view's condition offers [${roleEditor.filterFieldOptions}]`,
      );
      await clickSelector(page, `${PANE} [data-explorer-view="resource"]`, "By Resource");
      await waitPane(page);
      const backToResource = await state(page);
      assert(
        backToResource.viewButtons.find((button) => button.view === "resource")?.pressed,
        "the pane did not return to the resource view",
      );
      assert(backToResource.filterEditorOpen === false, "the conditions editor survived the view switch");
      return {
        resourceOptions: resource.filterLabels,
        resourceFilterFields: withRow.filterFieldOptions,
        roleFilterFields: roleEditor.filterFieldOptions,
        divergence,
        wireRows: rowsOnWire,
        unaryWire,
        allRows: all.counts.rows,
      };
    });

    await scenario("S6", "resource security and refusals are reported, not hidden", async () => {
      const resourceRead = await directRead(page, "?view=resource");
      // Help p.13 documents what happens "When resource security is enabled (you have limited or no
      // resource access)", so the read has to name the grant it applied. resource_security.py resolves
      // it in a documented precedence order.
      const security = resourceRead.security;
      assert(security, "the resource read carries no security basis");
      assert(
        ["all", "nodes", "none", "unconfigured"].includes(security.mode),
        `security mode is ${JSON.stringify(security.mode)}`,
      );
      assert(typeof security.reason === "string" && security.reason.length > 0, `security reason is ${JSON.stringify(security.reason)}`);
      assert(typeof security.unrestricted === "boolean", "the read does not say whether the grant is unrestricted");
      const roleRead = await directRead(page, "?view=role");
      // By Role is a role dictionary read, so the resource grant is not consulted for it; the read says
      // so with a null basis rather than pretending the filter applied.
      assert(roleRead.security === null, `the role view reports security ${JSON.stringify(roleRead.security)}`);
      const view = await state(page);
      assert(view.basisScope === resourceRead.basis.scope, `the footer scope reads ${view.basisScope} against ${resourceRead.basis.scope}`);
      if (!security.unrestricted) {
        assert(view.basisHint.includes(security.reason), `the hint hides the reason ${security.reason}: ${view.basisHint}`);
      }
      // A role list is already keyed by role, so group=primary_role on top of view=role has no referent and
      // the server answers with its own code instead of silently becoming List. The UI never sends that
      // pair (apps/web/src/resource-explorer.ts:705 drops primary_role from the role view's groups), so the
      // only way to reach the refusal is out of band. Run 12 asserted rows > 0 after the impossible-
      // condition step, which legitimately leaves the pane at zero rows, so the two assertions contradicted
      // each other rather than the product: the refusal check now runs against the pane that still holds
      // its rows, and it asserts the pane is undisturbed rather than guessing what it should show.
      const beforeRefusal = view.counts.rows;
      assert(beforeRefusal > 0, `the pane holds ${beforeRefusal} rows before the refusal check`);
      const refusalPath = `/api/projects/${projectId}/tracking/resource-explorer?view=role&group=primary_role`;
      const refusal = await page.evaluate(
        `fetch(${JSON.stringify(refusalPath)}, {
            headers: { Accept: "application/json" },
          }).then((response) => response.json().then((body) => ({ status: response.status, code: body.code })))`,
        { awaitPromise: true },
      );
      assert(refusal.status === 400, `the inapplicable grouping answered ${refusal.status}`);
      assert(
        refusal.code === "RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE",
        `the inapplicable grouping answered ${JSON.stringify(refusal)}`,
      );
      // Recorded with what the server actually answered, after both assertions passed, so S8 can exempt
      // this one response by url and status instead of by a pattern that might also cover a real failure.
      intentionalRefusals.push({ url: refusalPath, status: refusal.status, code: refusal.code });
      const afterRefusal = await state(page);
      assert(
        afterRefusal.status === "loaded" && afterRefusal.counts.rows === beforeRefusal,
        `an out-of-band refusal moved the pane from ${beforeRefusal} rows to ${afterRefusal.counts.rows} (${afterRefusal.status}${afterRefusal.errorCode ? "/" + afterRefusal.errorCode : ""})`,
      );

      // A condition nothing can match must come back as the documented empty state, not as invented rows.
      await clickSelector(page, `${PANE} [data-explorer-action="filter-rows"]`, "Conditions");
      await clickSelector(page, `${PANE} [data-explorer-action="add-filter-row"]`, "Add condition");
      await setFilterRow(page, 0, "field", "resource_type");
      await setFilterRow(page, 0, "op", "is");
      await setFilterRow(page, 0, "value", "no-such-resource-type");
      await clickSelector(page, `${PANE} [data-explorer-action="apply-filter"]`, "Apply");
      await waitPane(page);
      const empty = await state(page);
      assert(empty.status === "loaded", `an impossible condition left the pane on ${empty.status}/${empty.errorCode}`);
      assert(empty.counts.rows === 0, `the impossible condition still rendered ${empty.counts.rows} rows`);
      assert(
        empty.emptyText.includes("No resource matches this filter") ||
          empty.warningCodes.includes("RESOURCE_EXPLORER_FILTER_ROWS_EMPTY"),
        `the empty case reports ${JSON.stringify({ emptyText: empty.emptyText, warnings: empty.warningCodes })}`,
      );
      await capture(page, "s6-honest-empty");
      await setSelect(page, "explorer-filter", "current_project", "Filter By");
      const back = await state(page);
      assert(back.counts.rows > 0, "returning to a documented filter did not restore the rows");
      return {
        security,
        roleSecurity: roleRead.security,
        basisScope: view.basisScope,
        emptyReportedAs: empty.emptyText || empty.warningCodes.join(","),
        restoredRows: back.counts.rows,
      };
    });

    await scenario("S7", "the pane reads right-to-left in Persian and fits the tested widths", async () => {
      await setLanguage(page, "fa");
      await openTracking(page);
      await openResourceAnalysis(page);
      const fa = await state(page);
      assert(fa.status === "loaded", `the pane is ${fa.status} in Persian`);
      assert(fa.direction === "rtl", `the workspace direction is ${fa.direction}`);
      assert(fa.lang.startsWith("fa"), `the document language is ${fa.lang}`);
      assert(fa.paneLabel.includes("کاوشگر منبع"), `the pane label is ${fa.paneLabel}`);
      assert(fa.viewButtons.every((button) => /بر پایه/.test(button.label)), `Select View labels are ${fa.viewButtons.map((button) => button.label).join(",")}`);
      assert(fa.rows.length > 0, "no rows in Persian");
      // The divergence sentence the operator is shown is the Persian one, not the contract's English
      // text (resource-explorer.ts divergenceLabel).
      assert(
        fa.basisHint.includes("فرهنگ‌های همین پروژه را می‌خوانند"),
        `the Persian basis block reads "${fa.basisHint}"`,
      );
      // The hierarchy indent is a logical property, so it must move with the reading direction rather
      // than stay a fixed left padding.
      const indent = await page.evaluate(`(() => {
        const pane = document.querySelector(${JSON.stringify(PANE)});
        const shallow = pane?.querySelector('td.cp-explorer-name[style*="--cp-explorer-depth:0"]');
        const deep = pane?.querySelector('td.cp-explorer-name[style*="--cp-explorer-depth:1"]');
        const start = (node) => (node ? getComputedStyle(node).paddingInlineStart : null);
        return { shallow: start(shallow), deep: start(deep), direction: shallow ? getComputedStyle(shallow).direction : null };
      })()`);
      if (indent.deep !== null) {
        assert(parseFloat(indent.deep) > parseFloat(indent.shallow), `depth indent does not grow: ${JSON.stringify(indent)}`);
      }
      await capture(page, "s7-persian-rtl");
      const widths = [];
      for (const [width, height] of [[1280, 720], [1366, 768], [1920, 1080]]) {
        await viewport(page, width, height);
        const sized = await state(page);
        assert(sized.status === "loaded", `the pane lost its read at ${width}x${height}`);
        assert(!sized.pageOverflow, `the document overflows ${width}px horizontally`);
        assert(sized.paneBox && sized.paneBox.width > 180, `the pane collapses at ${width}x${height}: ${JSON.stringify(sized.paneBox)}`);
        widths.push({ width, height, pane: sized.paneBox.width, overflow: sized.pageOverflow });
        await capture(page, `s7-${width}x${height}`);
      }
      await setLanguage(page, "en");
      await openTracking(page);
      await openResourceAnalysis(page);
      return { direction: fa.direction, indent, widths, rows: fa.rows.length };
    });

    await scenario("S8", "no explorer request failed and the page stayed clean", async () => {
      const responses = apiCalls.filter((entry) => entry.kind === "response");
      const failed = responses.filter((entry) => entry.status >= 400);
      // Exactly one non-2xx response is the witness's own doing: S6 asks for group=primary_role on
      // view=role precisely because no UI path can produce that pair, and asserts the server refuses it.
      // The exemption is a full url-plus-status match against what S6 recorded after its assertions
      // passed, and the count is pinned to one, so it cannot absorb a genuine failure - anything else the
      // page requested still fails this scenario. Run 13 found this the hard way: the deliberate 400 was
      // in the same tally, so the clean-page check failed on a request made to prove a refusal.
      const unexpected = failed.filter(
        (entry) => !intentionalRefusals.some((i) => i.url === entry.url && i.status === entry.status),
      );
      assert(unexpected.length === 0, `explorer requests failed: ${JSON.stringify(unexpected.slice(0, 5))}`);
      assert(
        intentionalRefusals.length === 1,
        `${intentionalRefusals.length} intentional refusals recorded, expected only the S6 probe`,
      );
      assert(
        failed.length === unexpected.length + 1,
        `the S6 refusal is not among the failed responses: ${JSON.stringify(failed.slice(0, 5))}`,
      );
      assert(responses.length >= 8, `only ${responses.length} explorer responses were seen`);
      assert(exceptions.length === 0, `page exceptions: ${exceptions.slice(0, 3).join(" | ")}`);
      assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
      assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures.slice(0, 3))}`);
      const methods = explorerRequests().reduce((acc, entry) => {
        acc[entry.method] = (acc[entry.method] ?? 0) + 1;
        return acc;
      }, {});
      return { explorerResponses: responses.length, methods, bundleSha256: servedBundle?.sha256 ?? null, refusedProbe: intentionalRefusals[0] ?? null };
    });

    report.counts = {
      scenarios: scenarios.length,
      passed: scenarios.filter((entry) => entry.status === "pass").length,
      explorerCalls: explorerRequests().length,
      exceptions: exceptions.length,
      consoleErrors: consoleErrors.length,
      apiFailures: apiFailures.length,
    };
    report.servedBundle = servedBundle;
    writeReport();
    log(`\nOK ${report.counts.passed}/${report.counts.scenarios} scenarios, ${report.counts.explorerCalls} explorer requests`);
    log(`Bundle sha256 ${servedBundle?.sha256 ?? "unrecorded"}`);
    log(`Artifacts: ${outDir}`);
    await chrome.stop().catch(() => {});
    process.exitCode = 0;
  } catch (error) {
    writeReport();
    log(`\nFAILED ${String(error && error.stack ? error.stack : error)}`);
    log(`Artifacts: ${outDir}`);
    try {
      await capture(page, "failure");
    } catch {
      /* the failure screenshot is best-effort */
    }
    await chrome.stop().catch(() => {});
    process.exitCode = 1;
  }
}

try {
  await main().catch((error) => {
    log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
    process.exitCode = 1;
  });
} finally {
  // The harness calls main() from module scope, so this is the only teardown it has. Nothing else
  // will stop the preview it booted, and a report written inside main() is already on disk here.
  if (witness) await witness.stop();
}
