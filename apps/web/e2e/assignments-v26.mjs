#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 Resource Assignments window.
 *
 * Every fixture is written through the real window: assignments are created by
 * the create form (POST p6-resource-write-api.v1), time-phased periods are
 * written by the Spreadsheet tab (POST resource-assignment-periods), and every
 * assertion is checked against the same session's API afterwards. The register
 * grouping, sorting, filtering, column chooser, collapse state, profile bars and
 * the append-only "Revise" flow are all exercised in the real preview runtime.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/assignments-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it as the first thing the finally does, because the CI
 *   witness job builds and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a
 *   preview you already serve; then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-11";
// The commit under test and the commit that stores this report are different facts:
// the bundle is built from the worktree before the evidence commit exists.
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "assignments-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `assignments-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const ID_A = `AS-D2B-${stamp}-A`;
const ID_B = `AS-D2B-${stamp}-B`;
const ID_C = `AS-D2B-${stamp}-C`;
// Scenario 16 stores a Units/Time fact, so it needs its own assignment rather than
// rewriting one the earlier scenarios assert against.
const ID_D = `AS-D2B-${stamp}-D`;
const RESOURCE = "RPS-CIVIL-CREW";
const ROLE = "RPS-ROLE-CIVIL";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];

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

/** Exact decimal sum over API strings, kept separate from the app code. */
function exactSum(values) {
  const parts = values.filter((value) => typeof value === "string" && value !== "").map((value) => {
    const negative = value.startsWith("-");
    const [whole = "0", fraction = ""] = (negative ? value.slice(1) : value).split(".");
    return { negative, whole, fraction };
  });
  if (!parts.length) return null;
  const scale = Math.max(...parts.map((part) => part.fraction.length));
  let total = 0n;
  for (const part of parts) {
    const scaled = BigInt(part.whole + part.fraction.padEnd(scale, "0"));
    total += part.negative ? -scaled : scaled;
  }
  const negative = total < 0n;
  const digits = (negative ? -total : total).toString().padStart(scale + 1, "0");
  const whole = scale ? digits.slice(0, digits.length - scale) : digits;
  const fraction = scale ? digits.slice(digits.length - scale).replace(/0+$/, "") : "";
  return `${negative ? "-" : ""}${whole}${fraction ? `.${fraction}` : ""}`;
}

/**
 * The cost form the register prints.
 *
 * Help fixes the application's number format at a dot decimal and a comma
 * thousands separator (p.370), and the Currency preference decides the decimal
 * digits, so a stored "1800.75" reads "1,800.75" on screen while the service keeps
 * the text it was given. The spec derives the display form from the stored decimal
 * instead of hard-coding one, so a changed fixture still produces a real expectation.
 *
 * The currency-symbol preference is tracked the same way. workspace-formats.ts:509-512
 * renders "symbol + space + number" once Edit > User Preferences sets showCurrencySymbol
 * together with a currency — scenario 16 pins the product's exact "$ 1,900.75" and never
 * switches the symbol off again — so the mirror flips at that apply and every later cost
 * expectation (scenario 19's totals row) follows the page instead of the default form.
 */
let costCurrencySymbol = "";
function displayCost(value) {
  if (typeof value !== "string" || value.trim() === "") return "—";
  const text = value.trim();
  const negative = text.startsWith("-");
  const [whole = "0", fraction = ""] = (negative ? text.slice(1) : text).split(".");
  const digits = `${fraction}00`.slice(0, 2);
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${negative ? "-" : ""}${costCurrencySymbol}${costCurrencySymbol ? " " : ""}${grouped}.${digits}`;
}

const assignmentsState = `(() => {
  const page = document.querySelector("[data-assignments-page]");
  const rows = [...document.querySelectorAll("[data-assignment-row]")].map((row) => ({
    id: row.dataset.assignmentId,
    cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()),
    selected: row.getAttribute("aria-selected") === "true",
  }));
  const headers = [...document.querySelectorAll("[data-assignments-page] th[data-assignment-sort]")].map((header) => ({
    key: header.dataset.assignmentSort,
    label: (header.textContent || "").trim(),
    ariaSort: header.getAttribute("aria-sort"),
  }));
  const groups = [...document.querySelectorAll("[data-assignment-group-row]")].map((row) => ({
    key: row.dataset.assignmentGroupRow,
    label: row.querySelector("strong")?.textContent?.trim() ?? null,
    count: row.querySelector("[data-assignment-group-count]")?.textContent?.trim() ?? null,
    totals: row.querySelector("[data-assignment-group-totals]")?.textContent?.trim() ?? null,
    expanded: row.querySelector("[data-assignment-group-toggle]")?.getAttribute("aria-expanded") === "true",
  }));
  const notice = document.querySelector("[data-assignment-notice]");
  const periodNotice = document.querySelector("[data-assignment-period-notice]");
  const details = page?.querySelector(".cp-register-details header span")?.textContent?.trim() ?? null;
  return {
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    rows,
    selectedId: rows.find((row) => row.selected)?.id ?? null,
    headers,
    groups,
    groupBy: page?.querySelector("select[data-assignment-group]")?.value ?? null,
    columns: [...document.querySelectorAll("[data-assignment-column]")].map((input) => ({
      key: input.dataset.assignmentColumn,
      checked: input.checked,
    })),
    query: page?.querySelector("[data-assignment-filter='query']")?.value ?? null,
    resourceFilter: page?.querySelector("[data-assignment-filter='resource']")?.value ?? null,
    activityFilter: page?.querySelector("[data-assignment-filter='activity']")?.value ?? null,
    activeTab: document.querySelector("[data-assignment-tab][aria-selected='true']")?.dataset.assignmentTab ?? null,
    details,
    empty: page?.querySelector(":scope > .cp-calendar-empty")?.textContent?.trim() ?? null,
    periodEmpty: document.querySelector("[data-assignment-period-empty]")?.textContent?.trim() ?? null,
    register: Boolean(page?.querySelector(".cp-register-table-wrap")),
    notice: notice ? { kind: notice.dataset.state, text: (notice.textContent || "").trim() } : null,
    periodNotice: periodNotice ? { kind: periodNotice.dataset.state, text: (periodNotice.textContent || "").trim() } : null,
    form: document.querySelector("[data-assignment-form]") ? {
      assignmentId: document.querySelector('[data-assignment-form] input[name="assignment-id"]')?.value ?? null,
      activityId: document.querySelector('[data-assignment-form] select[name="activity-id"]')?.value ?? null,
      resourceId: document.querySelector('[data-assignment-form] [name="resource-id"]')?.value ?? null,
      roleId: document.querySelector('[data-assignment-form] input[name="role-id"]')?.value ?? null,
      units: document.querySelector('[data-assignment-form] input[name="units"]')?.value ?? null,
      plannedCost: document.querySelector('[data-assignment-form] input[name="planned-cost"]')?.value ?? null,
      note: document.querySelector('[data-assignment-form] input[name="note"]')?.value ?? null,
    } : null,
    periodRows: [...document.querySelectorAll("[data-assignment-period-row]")].map((row) => ({
      start: row.dataset.periodStart,
      cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()),
      // RES-007: the first five columns are the facts, the sixth is the action pair.
      values: [...row.querySelectorAll("td")].slice(0, 5).map((cell) => (cell.textContent || "").trim()),
      origin: row.dataset.bucketOrigin ?? null,
      locked: row.dataset.bucketEditable === "false",
      editDisabled: row.querySelector("[data-assignment-action='period-edit']")?.disabled ?? null,
      deleteDisabled: row.querySelector("[data-assignment-action='period-delete']")?.disabled ?? null,
    })),
    periodTotals: [...document.querySelectorAll("[data-assignment-period-totals] td")].map((cell) => (cell.textContent || "").trim()),
    bucketHeaders: [...document.querySelectorAll("[data-assignment-panel='spreadsheet'] thead th")].map((header) => (header.textContent || "").trim()),
    bucketPanel: (() => {
      const panel = document.querySelector("[data-assignment-panel='spreadsheet']");
      return panel ? {
        timescale: panel.dataset.bucketTimescale ?? null,
        interval: panel.dataset.bucketInterval ?? null,
        curve: panel.dataset.assignmentCurve ?? null,
        curveCell: panel.querySelector("[data-assignment-curve-cell]")?.textContent?.trim() ?? null,
      } : null;
    })(),
    bucketRefusal: (() => {
      const notice = document.querySelector("[data-bucket-refusal]");
      return notice ? { code: notice.dataset.code ?? null, text: (notice.textContent || "").trim() } : null;
    })(),
    bucketEntryRefusal: document.querySelector("[data-bucket-entry-refusal]")?.textContent?.trim() ?? null,
    periodForm: document.querySelector("[data-assignment-period-form]") ? {
      unitsDisabled: document.querySelector("[data-assignment-period-form] input[name='period-units']")?.disabled ?? null,
      remainingValue: document.querySelector("[data-assignment-period-form] input[name='period-remaining-units']")?.value ?? null,
      remainingDisabled: document.querySelector("[data-assignment-period-form] input[name='period-remaining-units']")?.disabled ?? null,
      remainingLinked: document.querySelector("[data-assignment-period-form] input[name='period-remaining-units']")?.hasAttribute("data-bucket-linked") ?? null,
      timescale: document.querySelector("[data-assignment-period-form] select[name='period-timescale']")?.value ?? null,
      interval: document.querySelector("[data-assignment-period-form] select[name='period-interval']")?.value ?? null,
      link: document.querySelector("[data-assignment-period-form] input[name='period-link']")?.checked ?? null,
      notStarted: document.querySelector("[data-assignment-period-form] input[name='period-not-started']")?.checked ?? null,
      submitDisabled: document.querySelector("[data-assignment-period-form] button[type='submit']")?.disabled ?? null,
      submitLabel: (document.querySelector("[data-assignment-period-form] button[type='submit']")?.textContent || "").trim(),
      editing: Boolean(document.querySelector("[data-assignment-action='period-cancel']")),
    } : null,
    profileSummary: document.querySelector("[data-assignment-profile-summary]")?.textContent?.trim() ?? null,
    bars: [...document.querySelectorAll("[data-assignment-profile-bar]")].map((bar) => ({
      start: bar.dataset.periodStart,
      units: bar.dataset.units,
      height: bar.querySelector("b")?.style.height ?? null,
    })),
    storage: (() => {
      try { return localStorage.getItem("cubi.assignments.view.v1.${PROJECT}"); } catch { return null; }
    })(),
  };
})()`;

async function capture(page, name) {
  const file = `assignments-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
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

async function openMenu(page, key, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  await page.waitForSelector(selector, label, 20000);
  await sleep(500);
}

async function waitForRegister(page) {
  await page.waitFor(`(() => {
    const page = document.querySelector("[data-assignments-page]");
    if (!page || !page.querySelector("[data-assignment-action='new']")) return false;
    if (page.querySelector(".cp-register-table-wrap")) return true;
    const empty = page.querySelector(":scope > .cp-calendar-empty");
    return Boolean(empty && !/Reading resource assignments/.test(empty.textContent || ""));
  })()`, "assignment register");
}

async function readApi(page) {
  return page.evaluate(`(async () => {
    const base = "/api/projects/${PROJECT}/p6/";
    const [assignments, periods, resources] = await Promise.all([
      fetch(base + "resource-assignments").then((response) => response.json()),
      fetch(base + "resource-assignment-periods").then((response) => response.json()),
      fetch(base + "resources").then((response) => response.json()),
    ]);
    return {
      assignments: (assignments.assignments ?? []).map((item) => item.assignment),
      periods: (periods.periods ?? []).map((item) => item.period ?? item),
      resources: (resources.resources ?? []).map((item) => item.resource?.resource_id).filter(Boolean),
    };
  })()`, { awaitPromise: true });
}

async function formActivityOptions(page) {
  return page.evaluate(`(() => {
    const select = document.querySelector('[data-assignment-form] select[name="activity-id"]');
    if (!select) return [];
    return [...select.querySelectorAll("option")].map((option) => option.value).filter((value) => value !== "");
  })()`);
}

async function openCreateForm(page) {
  await page.click('[data-assignment-action="new"]');
  await page.waitForSelector("[data-assignment-form]", "assignment create form");
  await sleep(200);
}

async function formResourceOptions(page) {
  return page.evaluate(`(() => {
    const select = document.querySelector('[data-assignment-form] select[name="resource-id"]');
    if (!select) return null;
    return [...select.querySelectorAll("option")].map((option) => option.value).filter((value) => value !== "");
  })()`);
}

async function fillAssignmentForm(page, spec) {
  const options = await formActivityOptions(page);
  assert(options.length > 0, "the activity selector has no real activity to choose");
  const activityId = spec.activityId && options.includes(spec.activityId) ? spec.activityId : options[spec.activityIndex ?? 0];
  assert(activityId, `no activity option at index ${spec.activityIndex ?? 0}`);
  await page.setInput('[data-assignment-form] input[name="assignment-id"]', spec.assignmentId);
  await page.setSelect('[data-assignment-form] select[name="activity-id"]', activityId);
  /* The resource field became a dictionary-backed selector: resourceOptions() in
     apps/web/src/workspace-assignments.ts:919-924 renders <select name="resource-id"> from
     buildResourceChoices(state.resourceDictionary) (apps/web/src/resource-dictionary.ts:97), and the
     same list the /resources API returns. The old input[name=...] selector no longer exists, so the
     form is filled through the selector and the wanted id is asserted to be one of its real options
     instead of typed as free text. */
  const resourceOptions = await formResourceOptions(page);
  assert(Array.isArray(resourceOptions), "the assignment form has no resource selector");
  assert(resourceOptions.includes(spec.resourceId), `resource ${spec.resourceId} is not offered by the dictionary selector: ${resourceOptions.join(",")}`);
  await page.setSelect('[data-assignment-form] select[name="resource-id"]', spec.resourceId);
  await page.setInput('[data-assignment-form] input[name="role-id"]', spec.roleId ?? "");
  await page.setInput('[data-assignment-form] input[name="units"]', spec.units);
  await page.setInput('[data-assignment-form] input[name="unit"]', spec.unit ?? "hour");
  await page.setInput('[data-assignment-form] input[name="planned-cost"]', spec.plannedCost);
  await page.setInput('[data-assignment-form] input[name="currency"]', spec.currency ?? "USD");
  await page.setInput('[data-assignment-form] input[name="note"]', spec.note ?? "");
  // Units/Time is one stored fact (Help p.694): the rate, the time basis it is quoted
  // in and the hours that basis carries. Specs that do not exercise a rate leave the
  // triple untouched, so the earlier scenarios still write exactly what they wrote.
  if (spec.unitsPerTime !== undefined) {
    await page.setInput('[data-assignment-form] input[name="units-per-time"]', spec.unitsPerTime);
    await page.setSelect('[data-assignment-form] select[name="units-per-time-period"]', spec.unitsPerTimePeriod);
    await page.setInput('[data-assignment-form] input[name="hours-per-units-time-period"]', spec.hoursPerUnitsTimePeriod);
  }
  return activityId;
}

async function createAssignment(page, spec) {
  await openCreateForm(page);
  const activityId = await fillAssignmentForm(page, spec);
  await page.click('[data-assignment-form] button[type="submit"]');
  await page.waitFor(
    `document.querySelector('[data-assignment-notice][data-state="ok"]') !== null`,
    `create notice for ${spec.assignmentId}`,
  );
  await page.waitForSelector(`[data-assignment-row][data-assignment-id="${spec.assignmentId}"]`, "created assignment row");
  await sleep(300);
  return activityId;
}

async function selectAssignment(page, assignmentId) {
  await page.click(`[data-assignment-row][data-assignment-id="${assignmentId}"]`);
  await page.waitFor(
    `document.querySelector('[data-assignment-row][data-assignment-id="${assignmentId}"][aria-selected="true"]') !== null`,
    `selected ${assignmentId}`,
  );
  await sleep(250);
}

async function selectTab(page, tab, selector) {
  await page.click(`[data-assignment-tab="${tab}"]`);
  if (selector) await page.waitForSelector(selector, `${tab} panel`);
  await sleep(250);
}

/**
 * Reads the window straight after a preference apply, without clicking anything.
 * Applying Edit > User Preferences repaints the window the user is looking at, so
 * the rows it loaded, the selected assignment and the open tab all have to survive
 * it. Choosing the row again here would hide a state loss instead of measuring it,
 * which is what earlier runs of this scenario had to do.
 */
async function readPreservedPanel(page, assignmentId, tab, selector) {
  await page.waitFor(
    `(() => {
      const selected = document.querySelector('[data-assignment-row][data-assignment-id="${assignmentId}"][aria-selected="true"]');
      const open = document.querySelector('[data-assignment-tab="${tab}"][aria-selected="true"]');
      const panel = document.querySelector(${JSON.stringify(selector)});
      return Boolean(selected && open && panel);
    })()`,
    "window preserved after the preference apply",
    20000,
  );
  await sleep(250);
  const state = await page.evaluate(assignmentsState);
  assert(state.rows.length > 0, `the preference apply emptied the register: ${JSON.stringify(state.rows.map((row) => row.id))}`);
  assert(state.selectedId === assignmentId, `the preference apply dropped the selection: ${state.selectedId}`);
  assert(state.activeTab === tab, `the preference apply moved the open tab: ${state.activeTab}`);
  return state;
}

async function addPeriod(page, periodStart, units, cost) {
  await page.setInput('[data-assignment-period-form] input[name="period-start"]', periodStart);
  await page.setInput('[data-assignment-period-form] input[name="period-units"]', units);
  await page.setInput('[data-assignment-period-form] input[name="period-cost"]', cost);
  await page.click('[data-assignment-period-form] button[type="submit"]');
  await page.waitFor(
    `document.querySelector('[data-assignment-period-row][data-period-start="${periodStart}"]') !== null`,
    `stored period ${periodStart}`,
  );
  await sleep(300);
}

const prefsDialog = "dialog[data-desktop-dialog=user-preferences]";

/** Opens Edit > User Preferences through the command surface the menu item carries. */
async function openPreferences(page) {
  const clicked = await page.evaluate(`(() => {
    const element = document.querySelector('[data-desktop-command="dialog.user-preferences"]');
    if (!element) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, "Edit > User Preferences has no command element to invoke");
  await page.waitForSelector(`${prefsDialog}[open]`, "user preferences dialog", 10000);
  await sleep(300);
}

/** Sets one control inside the open preferences dialog, firing the events the dialog listens for. */
async function setPreference(page, controlSelector, value) {
  const changed = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(prefsDialog)});
    const control = dialog ? dialog.querySelector(${JSON.stringify(controlSelector)}) : null;
    if (!control) return false;
    if (control.type === "radio") {
      if (control.value !== ${JSON.stringify(String(value))}) return false;
      control.checked = true;
    } else if (control.type === "checkbox") {
      control.checked = ${JSON.stringify(Boolean(value))};
    } else {
      control.value = ${JSON.stringify(String(value))};
      if (control.value !== ${JSON.stringify(String(value))}) return false;
    }
    control.dispatchEvent(new Event("change", { bubbles: true }));
    control.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `preferences control ${controlSelector} did not accept ${value}`);
  await sleep(200);
}

/** Applies the dialog through its own OK button and waits for it to close. */
async function applyPreferences(page) {
  await page.click(`${prefsDialog} [data-dialog-ok]`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(prefsDialog)})?.open`, "preferences dialog closed", 10000);
  await sleep(500);
}

/** One register cell read by assignment id and the visible column header text. */
async function cellText(page, assignmentId, columnHeader) {
  return page.evaluate(`(() => {
    const wrap = document.querySelector('[data-assignments-page] .cp-register-table-wrap');
    if (!wrap) return "NO_TABLE";
    const headers = [...wrap.querySelectorAll("thead th")].map((cell) => (cell.textContent || "").trim());
    const index = headers.indexOf(${JSON.stringify(columnHeader)});
    if (index < 0) return "NO_HEADER:" + headers.join("|");
    const row = wrap.querySelector('[data-assignment-row][data-assignment-id="' + ${JSON.stringify(assignmentId)} + '"]');
    if (!row) return "NO_ROW";
    return (row.querySelectorAll("td")[index]?.textContent || "").trim();
  })()`);
}

/** Turns one column of the register on or off through the column chooser checkbox. */
async function toggleColumn(page, key) {
  const toggled = await page.evaluate(`(() => {
    const input = document.querySelector('[data-assignment-column="${key}"]');
    if (!input) return false;
    input.click();
    return true;
  })()`);
  assert(toggled, `column chooser has no ${key} checkbox`);
  await sleep(350);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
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
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-assignments-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    createdAssignmentIds: [ID_A, ID_B, ID_C, ID_D],
    knownGaps: [],
    closedGaps: [
      {
        id: "preferences-remount-window",
        detail: "Applying Edit > User Preferences used to repaint through renderApp, which rebuilt the window body (apps/web/src/workspace-view.ts) so the assignment register re-read its rows from the service and lost the current selection. A presentation change now reattaches the mounted windows instead of replacing them, and each window's own refresher reformats the rows already on screen; scenario 16 reads the spreadsheet and the profile tick without clicking anything after OK, which fails if the state is lost again.",
        closedIn: "apps/web/src/workspace-view.ts",
      },
    ],
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  let api;

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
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

    api = await readApi(page);
    assert(api.assignments.length === 0, `the reset preview should start with no assignment, got ${api.assignments.length}`);
    assert(api.periods.length === 0, `the reset preview should start with no period, got ${api.periods.length}`);

    await openMenu(page, "assignments", "[data-assignments-page] [data-assignment-action='new']", "assignments window");
    await waitForRegister(page);

    await scenario("01", "پنجرهٔ تخصیص‌ها ثبت خالی، هشت ستون پیش‌فرض و گروه‌بندی «هیچ» را از API نشان می‌دهد", async () => {
      const state = await page.evaluate(assignmentsState);
      assert(state.activeMenu === "assignments", `active menu is ${state.activeMenu}`);
      assert(state.rows.length === 0, `empty register has ${state.rows.length} rows`);
      assert(state.empty && /No resource assignments are stored/.test(state.empty), `empty state is ${state.empty}`);
      const visible = state.columns.filter((column) => column.checked).map((column) => column.key);
      assert(JSON.stringify(visible) === JSON.stringify([
        "assignment", "activity", "resource", "role", "units", "unit", "plannedCost", "currency",
      ]), `default columns are ${visible}`);
      assert(state.groupBy === "none", `group-by value ${state.groupBy}`);
      assert(state.storage === null, `a fresh project should not need stored preferences yet: ${state.storage}`);
      await capture(page, "01-empty-register");
      return { columns: visible };
    });

    let activityA;
    await scenario("02", "ایجاد تخصیص از فرم واقعی، خواندن دوباره از API و انتخاب پایدار سطر", async () => {
      activityA = await createAssignment(page, {
        assignmentId: ID_A,
        activityIndex: 0,
        resourceId: RESOURCE,
        roleId: ROLE,
        units: "8",
        plannedCost: "1200.50",
        note: "E2E crew assignment",
      });
      const state = await page.evaluate(assignmentsState);
      const row = state.rows.find((item) => item.id === ID_A);
      assert(row, "the created assignment is missing from the register");
      assert(row.selected, "the created assignment is not selected");
      assert(row.cells[2] === RESOURCE, `resource cell ${row.cells[2]}`);
      assert(row.cells[3] === ROLE, `role cell ${row.cells[3]}`);
      assert(row.cells[4] === "8", `units cell ${row.cells[4]}`);
      // The grid shows the Currency form; the API assertions below prove the stored
      // decimal itself is still exactly what the form was given.
      assert(row.cells[6] === displayCost("1200.50"), `planned cost cell ${row.cells[6]}`);
      assert(row.cells[7] === "USD", `currency cell ${row.cells[7]}`);

      api = await readApi(page);
      const stored = api.assignments.find((item) => item.assignment_id === ID_A);
      assert(stored, "the API does not return the created assignment");
      assert(stored.units === "8", `API units ${stored.units}`);
      assert(stored.planned_cost === "1200.50", `API planned cost ${stored.planned_cost}`);
      assert(stored.note === "E2E crew assignment", `API note ${stored.note}`);
      await capture(page, "02-created-assignment");
      return { activityId: activityA, stored };
    });

    await scenario("03", "ایجاد دوبارهٔ همان شناسه با 409 رد می‌شود و سطر ذخیره‌شده را بازنویسی نمی‌کند", async () => {
      const before = await readApi(page);
      await openCreateForm(page);
      await fillAssignmentForm(page, {
        assignmentId: ID_A,
        activityIndex: 0,
        resourceId: RESOURCE,
        roleId: ROLE,
        units: "9",
        plannedCost: "999",
        note: "Silent overwrite",
      });
      await page.click('[data-assignment-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-assignment-notice][data-state="error"]') !== null`,
        "duplicate create error notice",
      );
      await sleep(200);
      const state = await page.evaluate(assignmentsState);
      assert(/IMMUTABLE_RESOURCE_ASSIGNMENT/.test(state.notice?.text ?? ""), `duplicate notice ${state.notice?.text}`);
      assert(state.rows.length === before.assignments.length, `rows after duplicate ${state.rows.length}`);
      const after = await readApi(page);
      const stored = after.assignments.find((item) => item.assignment_id === ID_A);
      assert(stored.units === "8", `a duplicate create overwrote units to ${stored.units}`);
      assert(stored.note === "E2E crew assignment", `a duplicate create overwrote note to ${stored.note}`);
      await capture(page, "03-duplicate-rejected");
      await page.click('[data-assignment-action="cancel"]');
      await sleep(200);
      return { duplicateStatus: 409, code: "IMMUTABLE_RESOURCE_ASSIGNMENT" };
    });

    await scenario("04", "ایجاد دو تخصیص دیگر با فعالیت، منبع و نقش متفاوت برای گروه‌بندی واقعی", async () => {
      await createAssignment(page, {
        assignmentId: ID_B,
        activityIndex: 1,
        resourceId: RESOURCE,
        roleId: ROLE,
        units: "4.5",
        plannedCost: "600.25",
        note: "Second crew assignment",
      });
      await createAssignment(page, {
        assignmentId: ID_C,
        activityIndex: 0,
        resourceId: RESOURCE,
        roleId: "",
        units: "2",
        plannedCost: "100",
        note: "Unassigned role assignment",
      });
      api = await readApi(page);
      const ids = api.assignments.map((item) => item.assignment_id).sort();
      assert(JSON.stringify(ids) === JSON.stringify([ID_A, ID_B, ID_C].sort()), `API ids ${ids}`);
      const state = await page.evaluate(assignmentsState);
      assert(state.rows.length === 3, `register rows ${state.rows.length}`);
      await capture(page, "04-three-assignments");
      return { ids, activities: api.assignments.map((item) => [item.assignment_id, item.activity_id]) };
    });

    await scenario("05", "گروه‌بندی بر اساس نقش، جمع دقیق واحد و هزینه، و بدون نقش را جدا می‌کند", async () => {
      await page.setSelect("select[data-assignment-group]", "role");
      await page.waitForSelector("[data-assignment-group-row]", "role groups");
      await sleep(300);
      let state = await page.evaluate(assignmentsState);
      assert(state.groupBy === "role", `group-by value ${state.groupBy}`);
      const byRole = api.assignments.reduce((groups, item) => {
        const key = item.role_id ?? "";
        groups[key] = groups[key] ?? [];
        groups[key].push(item);
        return groups;
      }, {});
      assert(state.groups.length === Object.keys(byRole).length, `groups ${state.groups.length} vs API ${Object.keys(byRole).length}`);
      const roleGroup = state.groups.find((group) => group.label === ROLE);
      assert(roleGroup, `the ${ROLE} group is missing from ${state.groups.map((group) => group.label)}`);
      assert(roleGroup.count === "(2)", `role group count ${roleGroup.count}`);
      const roleRows = byRole[ROLE];
      // The group footer adds the two cost sums exactly (exactSum), then the Currency
      // form decides how the total reads, so the sum and the display are checked separately.
      const expectedRoleTotals = `Units: ${exactSum(roleRows.map((row) => row.units))} · Planned Cost: ${displayCost(exactSum(roleRows.map((row) => row.planned_cost)))} · Actual Cost: —`;
      assert(roleGroup.totals === expectedRoleTotals, `role totals ${roleGroup.totals} vs ${expectedRoleTotals}`);
      const unassigned = state.groups.find((group) => group.label === "Unassigned");
      assert(unassigned, `the Unassigned group is missing from ${state.groups.map((group) => group.label)}`);
      assert(unassigned.count === "(1)", `unassigned count ${unassigned.count}`);
      assert(unassigned.totals === `Units: 2 · Planned Cost: ${displayCost("100")} · Actual Cost: —`, `unassigned totals ${unassigned.totals}`);

      await page.click(`[data-assignment-group-toggle="${ROLE}"]`);
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      assert(state.groups.find((group) => group.label === ROLE)?.expanded === false, "the role group did not collapse");
      assert(state.rows.length === 1, `collapsed role group still shows ${state.rows.length} rows`);
      await capture(page, "05-role-group-collapsed");

      await page.click(`[data-assignment-group-toggle="${ROLE}"]`);
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      assert(state.rows.length === 3, `expanded role group shows ${state.rows.length} rows`);
      return { groups: state.groups };
    });

    await scenario("06", "گروه‌بندی بر اساس منبع یک گروه با جمع کل 14.5 واحد و 1900.75 هزینه می‌سازد", async () => {
      await page.setSelect("select[data-assignment-group]", "resource");
      await page.waitForSelector("[data-assignment-group-row]", "resource groups");
      await sleep(300);
      const state = await page.evaluate(assignmentsState);
      assert(state.groupBy === "resource", `group-by value ${state.groupBy}`);
      assert(state.groups.length === 1, `resource groups ${state.groups.map((group) => group.label)}`);
      assert(state.groups[0].label === RESOURCE, `resource group label ${state.groups[0].label}`);
      const expected = `Units: ${exactSum(api.assignments.map((row) => row.units))} · Planned Cost: ${displayCost(exactSum(api.assignments.map((row) => row.planned_cost)))} · Actual Cost: —`;
      assert(state.groups[0].totals === expected, `resource totals ${state.groups[0].totals} vs ${expected}`);
      assert(state.rows.length === 3, `resource group rows ${state.rows.length}`);
      await capture(page, "06-resource-group");
      return { totals: state.groups[0].totals };
    });

    await scenario("07", "مرتب‌سازی عددی ستون واحد صعودی و نزولی با نشانگر aria-sort واقعی کار می‌کند", async () => {
      await page.setSelect("select[data-assignment-group]", "none");
      await sleep(300);
      await page.click('th[data-assignment-sort="units"]');
      await sleep(250);
      let state = await page.evaluate(assignmentsState);
      const unitsHeader = state.headers.find((header) => header.key === "units");
      assert(unitsHeader?.ariaSort === "ascending", `units aria-sort ${unitsHeader?.ariaSort}`);
      assert(unitsHeader?.label.includes("▲"), `units header label ${unitsHeader?.label}`);
      assert(JSON.stringify(state.rows.map((row) => row.id)) === JSON.stringify([ID_C, ID_B, ID_A]), `ascending order ${state.rows.map((row) => row.id)}`);
      await page.click('th[data-assignment-sort="units"]');
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      const descHeader = state.headers.find((header) => header.key === "units");
      assert(descHeader?.ariaSort === "descending", `units aria-sort after toggle ${descHeader?.ariaSort}`);
      assert(descHeader?.label.includes("▼"), `units header label after toggle ${descHeader?.label}`);
      assert(JSON.stringify(state.rows.map((row) => row.id)) === JSON.stringify([ID_A, ID_B, ID_C]), `descending order ${state.rows.map((row) => row.id)}`);
      assert(/"sort":\{"column":"units","dir":"desc"\}/.test(state.storage ?? ""), `stored sort ${state.storage}`);
      await capture(page, "07-sorted-units-desc");
      return { ascending: [ID_C, ID_B, ID_A], descending: [ID_A, ID_B, ID_C] };
    });

    await scenario("08", "جستجو و فیلتر منبع و فعالیت سطرها را واقعاً محدود و سپس بازمی‌گرداند", async () => {
      await page.setInput('[data-assignment-filter="query"]', ID_B);
      await page.waitFor(
        `document.querySelectorAll("[data-assignment-row]").length === 1`,
        "search filtered rows",
      );
      let state = await page.evaluate(assignmentsState);
      assert(JSON.stringify(state.rows.map((row) => row.id)) === JSON.stringify([ID_B]), `search rows ${state.rows.map((row) => row.id)}`);
      assert(state.query === ID_B, `search input value ${state.query}`);
      await capture(page, "08-search-filter");

      await page.setInput('[data-assignment-filter="query"]', "");
      await page.waitFor(
        `document.querySelectorAll("[data-assignment-row]").length === 3`,
        "search cleared rows",
      );
      await page.setSelect('[data-assignment-filter="resource"]', RESOURCE);
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      assert(state.resourceFilter === RESOURCE, `resource filter ${state.resourceFilter}`);
      assert(state.rows.length === 3, `resource filter rows ${state.rows.length}`);
      await page.setSelect('[data-assignment-filter="resource"]', "");

      const activityC = api.assignments.find((item) => item.assignment_id === ID_C).activity_id;
      const expectedActivityRows = api.assignments.filter((item) => item.activity_id === activityC).length;
      await page.setSelect('[data-assignment-filter="activity"]', activityC);
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      assert(state.rows.length === expectedActivityRows, `activity filter rows ${state.rows.length} vs API ${expectedActivityRows}`);
      await page.setSelect('[data-assignment-filter="activity"]', "");
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      assert(state.rows.length === 3, `rows after clearing filters ${state.rows.length}`);
      return { queryRows: 1, resourceRows: 3, activityRows: expectedActivityRows };
    });

    await scenario("09", "انتخاب ستون‌ها هدر را پنهان می‌کند و پس از رفت‌وبرگشت پنجره پایدار می‌ماند", async () => {
      const toggled = await page.evaluate(`(() => {
        const input = document.querySelector('[data-assignment-column="currency"]');
        if (!input) return false;
        input.click();
        return true;
      })()`);
      assert(toggled, "the currency column checkbox is missing");
      await sleep(300);
      let state = await page.evaluate(assignmentsState);
      assert(!state.headers.some((header) => header.key === "currency"), `currency header still visible: ${state.headers.map((header) => header.key)}`);
      assert(!/currency/.test(state.storage ?? ""), `stored columns still contain currency: ${state.storage}`);
      await capture(page, "09-column-hidden");

      await openMenu(page, "resources", "[data-resources-page] [data-resource-row]", "resources window");
      await openMenu(page, "assignments", "[data-assignments-page] [data-assignment-action='new']", "assignments window again");
      await waitForRegister(page);
      state = await page.evaluate(assignmentsState);
      assert(!state.headers.some((header) => header.key === "currency"), `currency returned after remount: ${state.headers.map((header) => header.key)}`);

      const restored = await page.evaluate(`(() => {
        const input = document.querySelector('[data-assignment-column="currency"]');
        if (!input) return false;
        input.click();
        return true;
      })()`);
      assert(restored, "the currency column checkbox is missing after remount");
      await sleep(300);
      state = await page.evaluate(assignmentsState);
      assert(state.headers.some((header) => header.key === "currency"), "the currency column did not return");
      return { hiddenStorage: state.storage };
    });

    await scenario("10", "صفحه‌گسترده دو دورهٔ زمان‌محور را با POST واقعی ذخیره و جمع دقیق را نشان می‌دهد", async () => {
      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-form]");
      let state = await page.evaluate(assignmentsState);
      assert(state.activeTab === "spreadsheet", `active tab ${state.activeTab}`);
      assert(state.periodRows.length === 0, `period rows before write ${state.periodRows.length}`);
      assert(/No time-phased period/.test(state.periodEmpty ?? ""), `period empty state ${state.periodEmpty}`);

      await addPeriod(page, "2026-12-01", "8", "640.75");
      await addPeriod(page, "2027-01-01", "4", "320.25");
      state = await page.evaluate(assignmentsState);
      assert(state.periodRows.length === 2, `period rows ${state.periodRows.length}`);
      assert(JSON.stringify(state.periodRows.map((row) => row.start)) === JSON.stringify(["2026-12-01", "2027-01-01"]), `period order ${state.periodRows.map((row) => row.start)}`);
      // RES-007 widened the grid to the six columns Help's Spreadsheet tab shows
      // (G57535-02 PDF pp. 245-246, 492): the remaining series and the bucket's source
      // sit between the planned units and the actions.
      assert(JSON.stringify(state.bucketHeaders) === JSON.stringify(["Period Start", "Planned Units", "Remaining (Early) Units", "Cost", "Source", "Bucket"]), `bucket headers ${JSON.stringify(state.bucketHeaders)}`);
      assert(JSON.stringify(state.periodTotals) === JSON.stringify(["Total", "12", "—", displayCost("961"), "", ""]), `period totals ${state.periodTotals}`);
      assert(state.periodNotice?.kind === "ok", `period notice ${state.periodNotice?.text}`);

      api = await readApi(page);
      const periods = api.periods.filter((item) => item.assignment_id === ID_A).sort((a, b) => a.period_start.localeCompare(b.period_start));
      assert(periods.length === 2, `API periods ${periods.length}`);
      assert(periods[0].units === "8" && periods[0].cost === "640.75", `API first period ${JSON.stringify(periods[0])}`);
      assert(periods[1].units === "4" && periods[1].cost === "320.25", `API second period ${JSON.stringify(periods[1])}`);
      assert(periods[0].activity_id === api.assignments.find((item) => item.assignment_id === ID_A).activity_id, "period activity does not match its assignment");
      // The spreadsheet is the same window as the register, so its day column and its
      // cost column print in the forms the preferences choose; the stored strings stay
      // the ones the API returned.
      assert(JSON.stringify(state.periodRows.map((row) => row.values)) === JSON.stringify(
        periods.map((item) => [item.period_start, item.units, "—", displayCost(item.cost), "Manual"]),
      ), `period cells ${JSON.stringify(state.periodRows.map((row) => row.values))}`);
      // Both buckets were typed in this window, so each carries its own provenance and an
      // open Edit/Delete pair (PDF p. 492).
      assert(state.periodRows.every((row) => row.origin === "MANUAL" && !row.locked && row.editDisabled === false && row.deleteDisabled === false), `bucket provenance ${JSON.stringify(state.periodRows.map((row) => [row.origin, row.locked, row.editDisabled, row.deleteDisabled]))}`);
      await capture(page, "10-spreadsheet-periods");
      return { periods: periods.map((item) => [item.period_start, item.units, item.cost]) };
    });

    await scenario("11", "بازخوانی همان دوره با مقدار دیگر، ردیف ذخیره‌شده را جایگزین می‌کند (فعل modify)", async () => {
      // Help p. 492 gives the 'Edit Future Periods' box three verbs — enter, modify, delete —
      // so re-typing a bucket the user already entered replaces it rather than being refused.
      await page.setInput('[data-assignment-period-form] input[name="period-start"]', "2026-12-01");
      await page.setInput('[data-assignment-period-form] input[name="period-units"]', "9");
      await page.setInput('[data-assignment-period-form] input[name="period-cost"]', "700");
      await page.click('[data-assignment-period-form] button[type="submit"]');
      await page.waitFor(
        `(() => { const row = document.querySelector('[data-assignment-period-row][data-period-start="2026-12-01"]'); return row && row.querySelectorAll("td")[1].textContent.trim() === "9"; })()`,
        "replaced period row",
      );
      await sleep(250);
      let state = await page.evaluate(assignmentsState);
      assert(state.periodRows.length === 2, `period rows after retype ${state.periodRows.length}`);
      api = await readApi(page);
      const stored = api.periods.filter((item) => item.assignment_id === ID_A && item.period_start === "2026-12-01");
      assert(stored.length === 1, `stored rows for the day ${stored.length}`);
      assert(stored[0].units === "9" && stored[0].cost === "700", `retype did not replace the bucket: ${JSON.stringify(stored[0])}`);
      assert(state.periodRows[0].values[1] === "9", `grid still reads ${state.periodRows[0].values[1]}`);

      // Restore the fixture the later scenarios assert against, through the same verb. The
      // draft resets after a saved write, so the cell identity is typed again, not assumed.
      await page.setInput('[data-assignment-period-form] input[name="period-start"]', "2026-12-01");
      await page.setInput('[data-assignment-period-form] input[name="period-units"]', "8");
      await page.setInput('[data-assignment-period-form] input[name="period-cost"]', "640.75");
      await page.click('[data-assignment-period-form] button[type="submit"]');
      await page.waitFor(
        `(() => { const row = document.querySelector('[data-assignment-period-row][data-period-start="2026-12-01"]'); return row && row.querySelectorAll("td")[1].textContent.trim() === "8"; })()`,
        "period restored to 8",
      );
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      api = await readApi(page);
      const restored = api.periods.find((item) => item.assignment_id === ID_A && item.period_start === "2026-12-01");
      assert(restored.units === "8" && restored.cost === "640.75", `restore leg ${JSON.stringify(restored)}`);
      await capture(page, "11-retype-replaces-bucket");
      return { replaced: stored[0].units, restored: restored.units };
    });

    await scenario("12", "تب Profile مجموع و اوج دوره‌های ذخیره‌شده را با میله‌های متناسب نشان می‌دهد", async () => {
      await selectTab(page, "profile", "[data-assignment-profile-summary]");
      const state = await page.evaluate(assignmentsState);
      assert(state.activeTab === "profile", `active tab ${state.activeTab}`);
      // The summary's cost is money, so it carries the Currency form like the register.
      assert(state.profileSummary === `Units 12 · Cost ${displayCost("961")} · Peak 8 over 2 period(s)`, `profile summary ${state.profileSummary}`);
      assert(state.bars.length === 2, `profile bars ${state.bars.length}`);
      assert(JSON.stringify(state.bars.map((bar) => [bar.start, bar.units, bar.height])) === JSON.stringify([
        ["2026-12-01", "8", "100%"],
        ["2027-01-01", "4", "50%"],
      ]), `profile bars ${JSON.stringify(state.bars)}`);
      await capture(page, "12-profile");
      return { summary: state.profileSummary, bars: state.bars };
    });

    await scenario("13", "بازنگری، تخصیص را با شناسهٔ جدید -R2 ذخیره می‌کند و رکورد اصلی را دست‌نخورده نگه می‌دارد", async () => {
      await selectTab(page, "general", null);
      await selectAssignment(page, ID_A);
      await page.click('[data-assignment-action="revise"]');
      await page.waitForSelector("[data-assignment-form]", "revise form");
      await sleep(200);
      let state = await page.evaluate(assignmentsState);
      assert(state.form?.assignmentId === `${ID_A}-R2`, `revise form id ${state.form?.assignmentId}`);
      assert(state.form?.units === "8", `revise form units ${state.form?.units}`);
      assert(state.form?.plannedCost === "1200.50", `revise form planned cost ${state.form?.plannedCost}`);
      assert(state.form?.note === "E2E crew assignment", `revise form note ${state.form?.note}`);
      await page.click('[data-assignment-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-assignment-row][data-assignment-id="${ID_A}-R2"]') !== null`,
        "revised assignment row",
      );
      await sleep(300);
      state = await page.evaluate(assignmentsState);
      assert(state.rows.some((row) => row.id === `${ID_A}-R2`), "the revision row is missing");
      api = await readApi(page);
      const original = api.assignments.find((item) => item.assignment_id === ID_A);
      const revision = api.assignments.find((item) => item.assignment_id === `${ID_A}-R2`);
      assert(original.units === "8" && original.note === "E2E crew assignment", "the original assignment was modified by a revision");
      assert(revision.units === "8" && revision.planned_cost === "1200.50", `revision values ${JSON.stringify(revision)}`);

      await selectAssignment(page, `${ID_A}-R2`);
      await page.click('[data-assignment-action="revise"]');
      await page.waitForSelector("[data-assignment-form]", "second revise form");
      await sleep(200);
      state = await page.evaluate(assignmentsState);
      assert(state.form?.assignmentId === `${ID_A}-R3`, `second revise form id ${state.form?.assignmentId}`);
      await page.click('[data-assignment-action="cancel"]');
      await sleep(200);
      await capture(page, "13-revision-created");
      return { revisionId: `${ID_A}-R2`, nextRevisionId: `${ID_A}-R3` };
    });

    await scenario("14", "Refresh و رفت‌وبرگشت پنجره، ثبت و دوره‌های ذخیره‌شده را از سرور بازمی‌خوانند", async () => {
      await page.click('[data-assignment-action="reload"]');
      await waitForRegister(page);
      await page.waitFor(
        `document.querySelectorAll("[data-assignment-row]").length === 4`,
        "reloaded assignment rows",
      );
      let state = await page.evaluate(assignmentsState);
      assert(state.rows.length === 4, `rows after refresh ${state.rows.length}`);

      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      state = await page.evaluate(assignmentsState);
      assert(state.periodRows.length === 2, `period rows after refresh ${state.periodRows.length}`);
      assert(JSON.stringify(state.periodTotals) === JSON.stringify(["Total", "12", "—", displayCost("961"), "", ""]), `period totals after refresh ${state.periodTotals}`);
      await capture(page, "14-reloaded-from-server");
      return { assignments: state.rows.length, periods: state.periodRows.length };
    });

    await scenario("15", "پنجرهٔ تخصیص‌ها در 1280×720 بدون سرریز چیدمان رندر می‌شود", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(500);
      const layout = await page.evaluate(`(() => {
        const rect = (element) => {
          if (!element) return null;
          const bounds = element.getBoundingClientRect();
          return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
        };
        const page = document.querySelector("[data-assignments-page]");
        return {
          innerWidth,
          innerHeight,
          host: rect(page),
          toolbar: rect(page?.querySelector(".cp-register-toolbar")),
          register: rect(page?.querySelector(".cp-register-table-wrap")),
          details: rect(page?.querySelector(".cp-register-details")),
          rows: document.querySelectorAll("[data-assignment-row]").length,
        };
      })()`);
      assert(layout.toolbar && layout.toolbar.width > 0, "the toolbar has no layout box at 1280x720");
      assert(layout.register && layout.register.height > 0, "the register has no layout box at 1280x720");
      assert(layout.details && layout.details.height > 0, "the details pane has no layout box at 1280x720");
      assert(layout.rows === 4, `register rows at 1280x720: ${layout.rows}`);
      assert(layout.toolbar.x >= 0 && layout.toolbar.x + layout.toolbar.width <= layout.innerWidth + 1, `toolbar overflows: ${JSON.stringify(layout.toolbar)}`);
      await capture(page, "15-1280x720");
      return layout;
    });

    await scenario("16", "واحد/زمان از فرم ذخیره می‌شود و Edit > User Preferences همان شبکه را بدون بارگذاری مجدد صفحه بازمی‌گرداند", async () => {
      // The rate triple is written through the create form, so the fact has to come
      // back from the service before any display claim means anything.
      await createAssignment(page, {
        assignmentId: ID_D,
        activityIndex: 1,
        resourceId: RESOURCE,
        roleId: ROLE,
        units: "8",
        unit: "hour",
        plannedCost: "1900.75",
        currency: "USD",
        note: "Units/Time acceptance",
        unitsPerTime: "8",
        unitsPerTimePeriod: "day",
        hoursPerUnitsTimePeriod: "8",
      });
      let apiState = await readApi(page);
      const stored = apiState.assignments.find((item) => item.assignment_id === ID_D);
      assert(stored, `${ID_D} is missing from the service after the form write`);
      assert(
        stored.units_per_time === "8" && stored.units_per_time_period === "day" && stored.hours_per_units_time_period === "8",
        `stored rate ${JSON.stringify([stored.units_per_time, stored.units_per_time_period, stored.hours_per_units_time_period])}`,
      );

      await toggleColumn(page, "unitsPerTime");
      const asDuration = await cellText(page, ID_D, "Units / Time");
      assert(asDuration === "8h/d", `Units/Time column reads ${asDuration}`);
      const costBefore = await cellText(page, ID_D, "Planned Cost");
      assert(costBefore === "1,900.75", `planned cost reads ${costBefore} with the default number format`);

      // Percentage resolves against the hours this record itself declares (8h per day),
      // so 8h/d is 100% of the basis without assuming a working-day length.
      await openPreferences(page);
      await setPreference(page, 'input[name="formats.unitsTime"][value="percent"]', "percent");
      await setPreference(page, 'select[name="formats.currency"]', "USD");
      await setPreference(page, 'input[name="formats.showCurrencySymbol"]', true);
      await applyPreferences(page);
      // This apply is where the page starts printing costs as "$ 1,900.75"
      // (workspace-formats.ts:509-512, symbol + space + number). The preference stays on for
      // the rest of the run, so displayCost's mirror flips here and stays.
      costCurrencySymbol = "$";
      const afterApply = await page.evaluate(`(() => {
        const host = document.querySelector("[data-assignments-page]");
        return {
          host: Boolean(host),
          table: Boolean(host?.querySelector(".cp-register-table-wrap")),
          empty: host?.querySelector(":scope > .cp-calendar-empty")?.textContent?.trim() ?? null,
          rows: document.querySelectorAll("[data-assignment-row]").length,
          activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
        };
      })()`);
      log(`  register right after apply: ${JSON.stringify(afterApply)}`);
      await waitForRegister(page);
      const asPercent = await cellText(page, ID_D, "Units / Time");
      assert(asPercent === "100%", `Units/Time after the percentage preference reads ${asPercent}`);
      const costWithSymbol = await cellText(page, ID_D, "Planned Cost");
      assert(costWithSymbol === "$ 1,900.75", `planned cost with the USD preference reads ${costWithSymbol}`);
      await capture(page, "16-preference-percentage-units-time");

      // The stored fact is untouched by its display form: the same row still carries the
      // original rate, so switching back must restore "8h/d" rather than a converted number.
      await openPreferences(page);
      await setPreference(page, 'input[name="formats.unitsTime"][value="units-duration"]', "units-duration");
      await applyPreferences(page);
      await waitForRegister(page);
      const backToDuration = await cellText(page, ID_D, "Units / Time");
      assert(backToDuration === "8h/d", `Units/Time after switching back reads ${backToDuration}`);
      apiState = await readApi(page);
      const unchanged = apiState.assignments.find((item) => item.assignment_id === ID_D);
      assert(
        unchanged?.units_per_time === "8" && unchanged?.units_per_time_period === "day",
        `preference changed stored rate: ${JSON.stringify([unchanged?.units_per_time, unchanged?.units_per_time_period])}`,
      );

      /* Dates tab: the spreadsheet column and the profile tick are the only dates this
         window prints, and both come from the same presentation path as the grid. */
      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      const beforeDates = (await page.evaluate(assignmentsState)).periodRows;
      assert(beforeDates[0].cells[0] === "2026-12-01", `period cell before the Dates preference ${beforeDates[0].cells[0]}`);
      await openPreferences(page);
      await setPreference(page, 'input[name="formats.dateOrder"][value="day-first"]', "day-first");
      await setPreference(page, 'input[name="formats.monthName"]', true);
      await setPreference(page, 'select[name="formats.separator"]', "/");
      await applyPreferences(page);
      // Nothing is clicked between OK and this read: the register, the selected
      // assignment and the open spreadsheet are what must still be there.
      const preservedDates = await readPreservedPanel(page, ID_A, "spreadsheet", "[data-assignment-period-row]");
      const afterDates = preservedDates.periodRows;
      assert(afterDates[0].cells[0] === "01/Dec/2026", `period cell after the Dates preference ${afterDates[0].cells[0]}`);
      assert(afterDates[0].start === "2026-12-01", `data-period-start moved: ${afterDates[0].start}`);
      await capture(page, "17-preference-dates-spreadsheet");

      await selectTab(page, "profile", "[data-assignment-profile-summary]");
      const tick = await page.evaluate(`(() => ({
        label: document.querySelector("[data-assignment-profile-bar] em")?.textContent?.trim() ?? null,
        stored: document.querySelector("[data-assignment-profile-bar]")?.dataset.periodStart ?? null,
      }))()`);
      assert(tick.label === "01/Dec", `profile tick reads ${tick.label}`);
      assert(tick.stored === "2026-12-01", `profile bar data-period-start moved: ${tick.stored}`);
      await capture(page, "18-preference-dates-profile");

      await openPreferences(page);
      await setPreference(page, 'input[name="formats.dateOrder"][value="year-first"]', "year-first");
      await setPreference(page, 'input[name="formats.monthName"]', false);
      await setPreference(page, 'select[name="formats.separator"]', "-");
      await applyPreferences(page);
      // The profile tab was open when the default came back, so that is the tab that
      // has to still be open — with its tick returned to the default reading and the
      // stored day untouched.
      const restoredProfile = await readPreservedPanel(page, ID_A, "profile", "[data-assignment-profile-summary]");
      const restoredTick = await page.evaluate(`(() => ({
        label: document.querySelector("[data-assignment-profile-bar] em")?.textContent?.trim() ?? null,
        stored: document.querySelector("[data-assignment-profile-bar]")?.dataset.periodStart ?? null,
      }))()`);
      assert(restoredTick.label === "12-01", `profile tick after restoring the default reads ${restoredTick.label}`);
      assert(restoredTick.stored === "2026-12-01", `profile bar data-period-start moved: ${restoredTick.stored}`);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      const restoredDates = (await page.evaluate(assignmentsState)).periodRows;
      assert(restoredDates[0].cells[0] === "2026-12-01", `period cell after restoring ${restoredDates[0].cells[0]}`);
      return {
        storedRate: [stored.units_per_time, stored.units_per_time_period, stored.hours_per_units_time_period],
        asDuration,
        asPercent,
        costBefore,
        costWithSymbol,
        backToDuration,
        dates: { before: beforeDates[0].cells[0], after: afterDates[0].cells[0], tick: tick.label, restored: restoredDates[0].cells[0] },
        // Read straight after each apply, with no click in between.
        windowState: {
          selectedId: preservedDates.selectedId,
          tabAfterDatesApply: preservedDates.activeTab,
          tabAfterRestore: restoredProfile.activeTab,
          registerRows: preservedDates.rows.length,
          restoredTick: restoredTick.label,
        },
      };
    });

    await scenario("17", "بازهٔ محاسباتی، دورهٔ ریزتر از خودش را در شبکه خاکستری می‌کند", async () => {
      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      await page.setSelect('[data-assignment-period-form] select[name="period-interval"]', "week");
      await page.setSelect('[data-assignment-period-form] select[name="period-timescale"]', "hour");
      let state = await page.evaluate(assignmentsState);
      assert(state.bucketPanel?.interval === "week" && state.bucketPanel?.timescale === "hour", `bucket panel ${JSON.stringify(state.bucketPanel)}`);
      // G57535-02 PDF p. 248: an hour bucket under a week interval is displayed, not editable.
      assert(state.bucketRefusal?.code === "BUCKET_INTERVAL_NOT_EDITABLE", `bucket refusal ${JSON.stringify(state.bucketRefusal)}`);
      assert(/Buckets finer than the week interval are not editable/.test(state.bucketRefusal?.text ?? ""), `refusal wording ${state.bucketRefusal?.text}`);
      assert(state.periodForm?.unitsDisabled === true && state.periodForm?.submitDisabled === true, `closed form ${JSON.stringify(state.periodForm)}`);
      assert(state.periodRows.length === 2 && state.periodRows.every((row) => row.locked && row.editDisabled === true && row.deleteDisabled === true), `locked rows ${JSON.stringify(state.periodRows.map((row) => [row.locked, row.editDisabled, row.deleteDisabled]))}`);

      // The preference belongs to the form, not the row, so another assignment inherits it.
      await selectAssignment(page, ID_B);
      await selectTab(page, "spreadsheet", "[data-assignment-period-form]");
      const carried = await page.evaluate(assignmentsState);
      assert(carried.bucketPanel?.interval === "week" && carried.bucketRefusal?.code === "BUCKET_INTERVAL_NOT_EDITABLE", `inherited refusal ${JSON.stringify(carried.bucketRefusal)}`);

      await page.setSelect('[data-assignment-period-form] select[name="period-timescale"]', "week");
      await page.setSelect('[data-assignment-period-form] select[name="period-interval"]', "hour");
      await page.waitFor(
        `(() => { const panel = document.querySelector("[data-assignment-panel='spreadsheet']"); return panel && !panel.querySelector("[data-bucket-refusal]") && panel.dataset.bucketInterval === "hour"; })()`,
        "interval returned to the default",
      );
      state = await page.evaluate(assignmentsState);
      assert(state.bucketRefusal === null && state.periodForm?.submitDisabled === false, `reopen after the interval ${JSON.stringify([state.bucketRefusal, state.periodForm?.submitDisabled])}`);
      await capture(page, "17-interval-refuses-finer-bucket");
      return {
        locked: carried.periodRows.map((row) => [row.locked, row.editDisabled, row.deleteDisabled]),
        carried_code: carried.bucketRefusal?.code,
      };
    });

    await scenario("18", "دورهٔ دستی منحنی Manual را می‌سازد و گزینهٔ پیوند، باقی‌مانده (زودرس) را پر می‌کند", async () => {
      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      let state = await page.evaluate(assignmentsState);
      // PDF p. 245: the curve reads Manual because the stored buckets were typed here.
      assert(state.bucketPanel?.curve === "Manual", `curve attribute ${JSON.stringify(state.bucketPanel)}`);
      assert(/Curve: Manual/.test(state.bucketPanel?.curveCell ?? ""), `curve cell ${state.bucketPanel?.curveCell}`);

      await page.click('[data-assignment-period-form] input[name="period-link"]');
      await page.click('[data-assignment-period-form] input[name="period-not-started"]');
      await page.setInput('[data-assignment-period-form] input[name="period-start"]', "2027-02-01");
      await page.setInput('[data-assignment-period-form] input[name="period-units"]', "3");
      state = await page.evaluate(assignmentsState);
      assert(state.periodForm?.link === true && state.periodForm?.notStarted === true, `link checkboxes ${JSON.stringify(state.periodForm)}`);
      // PDF p. 247: for not started work the option fills the other field as the user types.
      assert(state.periodForm?.remainingValue === "3" && state.periodForm?.remainingLinked === true, `live mirror ${JSON.stringify(state.periodForm)}`);

      await page.click('[data-assignment-period-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-assignment-period-row][data-period-start="2027-02-01"]') !== null`,
        "mirrored bucket row",
      );
      await sleep(300);
      state = await page.evaluate(assignmentsState);
      const mirrored = state.periodRows.find((row) => row.start === "2027-02-01");
      assert(mirrored && mirrored.values[1] === "3" && mirrored.values[2] === "3" && mirrored.origin === "MANUAL", `mirrored row ${JSON.stringify(mirrored?.values)}`);
      assert(state.periodTotals[1] === "15" && state.periodTotals[2] === "3", `totals with the mirror ${JSON.stringify(state.periodTotals)}`);
      api = await readApi(page);
      const stored = api.periods.find((item) => item.assignment_id === ID_A && item.period_start === "2027-02-01");
      assert(stored && String(stored.remaining_units) === "3", `stored remaining series ${JSON.stringify(stored)}`);
      // PDF p. 247 names the mirror a project option (Project Details, Calculations tab), not a
      // per-cell tick, so it outlives one bucket's write; only the entered values reset.
      assert(state.periodForm?.link === true && state.periodForm?.notStarted === true, `option survives the write ${JSON.stringify(state.periodForm)}`);
      assert(state.periodForm?.remainingValue === "" && state.periodForm?.remainingLinked === false, `cleared mirror ${JSON.stringify(state.periodForm)}`);
      assert(state.periodForm?.editing === false, `draft still in edit mode ${JSON.stringify(state.periodForm)}`);
      await capture(page, "18-manual-curve-and-linked-remaining");
      return { curve: state.bucketPanel?.curve, mirrored: mirrored?.values, stored_remaining: stored?.remaining_units };
    });

    await scenario("19", "Edit همان دورهٔ دستی را بازنویسی و Delete آن را برمی‌دارد", async () => {
      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      await page.click('[data-assignment-period-row][data-period-start="2026-12-01"] [data-assignment-action="period-edit"]');
      let state = await page.evaluate(assignmentsState);
      assert(state.periodForm?.editing === true, `edit draft did not open ${JSON.stringify(state.periodForm)}`);
      assert(state.periodForm?.submitLabel === "Save bucket", `submit label ${state.periodForm?.submitLabel}`);
      await page.click('[data-assignment-action="period-cancel"]');
      await page.waitFor(
        `document.querySelector("[data-assignment-action='period-cancel']") === null`,
        "editing cleared",
      );
      state = await page.evaluate(assignmentsState);
      assert(state.periodForm?.editing === false && state.periodForm?.submitLabel === "Enter bucket", `cancel leg ${JSON.stringify(state.periodForm)}`);

      // PDF p. 492's delete verb, on the bucket this window typed.
      await page.click('[data-assignment-period-row][data-period-start="2027-02-01"] [data-assignment-action="period-delete"]');
      await page.waitFor(
        `document.querySelector('[data-assignment-period-row][data-period-start="2027-02-01"]') === null`,
        "bucket removed",
      );
      // Wait on the notice itself, not a fixed sleep: the delete verb's feedback is the
      // obligation, and a sleep raced the reload that follows the write (the notice now
      // survives that reload — periodNoticeHtml in workspace-assignments.ts). The text is
      // set only after the route answered deleted:true, so this also proves the write.
      await page.waitFor(
        `(() => { const el = document.querySelector("[data-assignment-period-notice]"); return Boolean(el) && /Bucket deleted/.test(el.textContent || ""); })()`,
        "delete notice rendered",
      );
      // The reload that follows the delete renders the notice but no rows until it finishes,
      // so the grid must settle before the row count is read; the assert below still prints
      // the real number if the count is wrong.
      await page.waitFor(
        `document.querySelectorAll("[data-assignment-period-row]").length > 0 || Boolean(document.querySelector("[data-assignment-period-empty]"))`,
        "grid settled after the delete",
      );
      state = await page.evaluate(assignmentsState);
      assert(state.periodNotice?.kind === "ok" && /Bucket deleted/.test(state.periodNotice?.text ?? ""), `delete notice ${JSON.stringify(state.periodNotice)}`);
      assert(state.periodRows.length === 2, `rows after delete ${state.periodRows.length}`);
      assert(JSON.stringify(state.periodTotals) === JSON.stringify(["Total", "12", "—", displayCost("961"), "", ""]), `totals after delete ${state.periodTotals}`);
      api = await readApi(page);
      assert(api.periods.filter((item) => item.assignment_id === ID_A).length === 2, `API periods for A after delete ${JSON.stringify(api.periods.map((item) => [item.assignment_id, item.period_start]))}`);
      await capture(page, "19-edit-and-delete-bucket");
      return { notice: state.periodNotice?.text, rows: state.periodRows.length, api_periods: api.periods.length };
    });

    await scenario("20", "خانه‌ای که ورودیٔ دوره نیست، واژه‌های خودش را پس می‌گیرد و چیزی ذخیره نمی‌شود", async () => {
      await selectAssignment(page, ID_A);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      await page.setInput('[data-assignment-period-form] input[name="period-start"]', "2027-03-01");
      await page.setInput('[data-assignment-period-form] input[name="period-units"]', "1m");
      let state = await page.evaluate(assignmentsState);
      // PDF pp. 161, 225: "m" is the ambiguous suffix the bucket vocabulary refuses.
      assert(/is not a bucket entry/.test(state.bucketEntryRefusal ?? ""), `entry refusal ${state.bucketEntryRefusal}`);
      await page.click('[data-assignment-period-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-assignment-period-notice][data-state="error"]') !== null`,
        "served refusal notice",
      );
      await sleep(250);
      state = await page.evaluate(assignmentsState);
      assert(/UNKNOWN_BUCKET_UNIT/.test(state.periodNotice?.text ?? ""), `notice carries the code ${state.periodNotice?.text}`);
      assert(state.periodRows.length === 2 && !state.periodRows.some((row) => row.start === "2027-03-01"), `refused bucket stored ${JSON.stringify(state.periodRows.map((row) => row.start))}`);
      api = await readApi(page);
      assert(api.periods.filter((item) => item.assignment_id === ID_A).length === 2, `API periods after refusal ${JSON.stringify(api.periods.map((item) => [item.assignment_id, item.period_start]))}`);
      await capture(page, "20-unreadable-bucket-refused");
      return { entry_refusal: state.bucketEntryRefusal, notice: state.periodNotice?.text };
    });

    api = await readApi(page);
    assert(api.assignments.length === 5, `final API assignments ${api.assignments.length}`);
    assert(api.periods.length === 2, `final API periods ${api.periods.length}`);
    report.finalApi = api;

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    if (witness) await witness.stop();
    report.finishedAt = new Date().toISOString();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "assignments-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "assignments-v26.json"), JSON.stringify(report, null, 2));
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
  }

  const failed = scenarios.filter((item) => item.status !== "pass");
  log(`\nScenarios: ${scenarios.length - failed.length} passed, ${failed.length} failed`);
  if (failed.length) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
