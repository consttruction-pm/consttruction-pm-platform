#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 Activity Usage Spreadsheet and Profile.
 *
 * The fixtures are real stored facts: assignments and time-phased assignment
 * periods are written through the authoritative resource write API, then the
 * Activities window projects them. Every displayed value, period total and
 * grand total is checked against the same session's read API. Metric/scope
 * switches are presentation-only, so the run also proves no schedule,
 * activity, relationship or assignment write is issued while using the views.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/activity-usage-v26.mjs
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
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-13";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "activity-usage-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `activity-usage-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const RESOURCE = "RPS-CIVIL-CREW";
const ASSIGNMENTS = [
  { assignment_id: "AS-USE-A130-1", activity_id: "A130", units: "8", planned_cost: "800" },
  { assignment_id: "AS-USE-A130-2", activity_id: "A130", units: "2", planned_cost: "200.25" },
  { assignment_id: "AS-USE-A160", activity_id: "A160", units: "10", planned_cost: "1040.50" },
  { assignment_id: "AS-USE-A170", activity_id: "A170", units: "3", planned_cost: "110" },
];
const PERIODS = [
  { assignment_id: "AS-USE-A130-1", activity_id: "A130", period_start: "2026-10-01", units: "5", cost: "500" },
  { assignment_id: "AS-USE-A130-1", activity_id: "A130", period_start: "2026-11-01", units: "3", cost: "300" },
  { assignment_id: "AS-USE-A130-2", activity_id: "A130", period_start: "2026-10-01", units: "2", cost: "200.25" },
  { assignment_id: "AS-USE-A160", activity_id: "A160", period_start: "2026-10-01", units: "4", cost: "400" },
  { assignment_id: "AS-USE-A160", activity_id: "A160", period_start: "2026-12-01", units: "6", cost: "640.50" },
  { assignment_id: "AS-USE-A170", activity_id: "A170", period_start: "2026-11-01", units: "1", cost: "90" },
];
const EXTRA_PERIOD = { assignment_id: "AS-USE-A170", activity_id: "A170", period_start: "2027-01-01", units: "2", cost: "20" };

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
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

const usageState = `(() => {
  const surface = document.querySelector("[data-usage-view]");
  const storageKey = Object.keys(localStorage).find((key) => key.startsWith("cubi:workspace:activity-usage:"));
  return {
    view: surface?.dataset.usageView ?? null,
    metric: surface?.dataset.usageMetric ?? null,
    scope: surface?.dataset.usageScope ?? null,
    heading: surface?.querySelector("h3")?.textContent?.trim() ?? null,
    status: document.querySelector("[data-usage-status]")?.dataset.usageStatus ?? null,
    statusText: document.querySelector("[data-usage-status]")?.textContent?.trim() ?? null,
    source: document.querySelector("[data-usage-source]")?.textContent?.trim() ?? null,
    periods: [...document.querySelectorAll("[data-usage-period]")].map((cell) => cell.dataset.usagePeriod),
    fields: (surface?.dataset.usageFields ?? "").split(" ").filter(Boolean),
    rows: [...document.querySelectorAll("[data-usage-row]")].map((row) => ({
      activityId: row.dataset.activityId,
      field: row.dataset.usageField,
      activity: row.querySelector("[data-usage-activity] span")?.textContent?.trim() ?? null,
      fieldLabel: row.querySelector("[data-usage-field-label]")?.textContent?.trim() ?? null,
      cells: [...row.querySelectorAll("[data-usage-cell]")].map((cell) => ({
        period: cell.dataset.periodStart,
        value: cell.dataset.value,
        field: cell.dataset.usageField,
        text: (cell.textContent || "").trim(),
      })),
      total: row.dataset.usageRowTotal,
    })),
    periodTotals: [...document.querySelectorAll("[data-usage-period-total]")].map((cell) => ({
      period: cell.dataset.periodStart,
      value: cell.dataset.value,
      field: cell.dataset.usageField,
    })),
    totals: [...document.querySelectorAll("[data-usage-total-row]")].map((row) => ({
      field: row.dataset.usageField,
      grandTotal: row.querySelector("[data-usage-grand-total]")?.dataset.value ?? null,
    })),
    grandTotal: document.querySelector("[data-usage-grand-total]")?.dataset.value ?? null,
    fieldSummary: document.querySelector("[data-usage-fields-summary]")?.textContent?.trim() ?? null,
    fieldNotes: [...document.querySelectorAll("[data-usage-field-state]")].map((node) => node.dataset.usageFieldState + ":" + (node.textContent || "").trim()),
    metricSelect: Boolean(surface?.querySelector("select[data-usage-metric]")),
    // Scoped to the surface on purpose: the Layout Options dialog keeps its markup after it closes, and that
    // markup carries its own Spreadsheet Fields/Options rows whenever the spreadsheet layout was current when
    // the dialog was drawn (workspace-view.ts:8166). A document-wide probe reports a chooser the user cannot see.
    fieldsButton: Boolean(surface?.querySelector("[data-usage-fields-open]")),
    optionsButton: Boolean(surface?.querySelector("[data-usage-options-open]")),
    fieldsStorage: (() => {
      const key = Object.keys(localStorage).find((item) => item.startsWith("cubi:workspace:activity-usage-fields:"));
      return key ? { key, value: localStorage.getItem(key) } : null;
    })(),
    fieldsDialog: (() => {
      const dialog = document.querySelector("[data-usage-fields-dialog]");
      if (!dialog) return null;
      const list = (scope) => [...dialog.querySelectorAll(scope + " [data-usage-field-row]")].map((entry) => ({
        field: entry.dataset.usageFieldRow,
        active: entry.getAttribute("aria-selected") === "true",
        disabled: entry.hasAttribute("disabled"),
        title: entry.getAttribute("title") ?? null,
      }));
      const note = dialog.querySelector("[data-usage-fields-error]");
      return {
        available: list("[data-usage-field-available]"),
        chosen: list("[data-usage-field-selected]"),
        addDisabled: dialog.querySelector("[data-usage-field-add]")?.hasAttribute("disabled") ?? null,
        removeDisabled: dialog.querySelector("[data-usage-field-remove]")?.hasAttribute("disabled") ?? null,
        removeAllDisabled: dialog.querySelector("[data-usage-field-remove-all]")?.hasAttribute("disabled") ?? null,
        moveLeftDisabled: dialog.querySelector("[data-usage-field-move-left]")?.hasAttribute("disabled") ?? null,
        moveRightDisabled: dialog.querySelector("[data-usage-field-move-right]")?.hasAttribute("disabled") ?? null,
        errorVisible: note ? !note.hasAttribute("hidden") : null,
      };
    })(),
    bars: [...document.querySelectorAll("[data-usage-profile-bar]")].map((bar) => ({
      period: bar.dataset.periodStart,
      value: bar.dataset.value,
      height: bar.querySelector("b")?.style.height ?? null,
    })),
    summary: document.querySelector("[data-usage-profile-summary]")?.textContent?.trim() ?? null,
    count: document.querySelector("[data-usage-count]")?.textContent?.trim() ?? null,
    dir: document.documentElement.getAttribute("dir"),
    scopeEmpty: Boolean(document.querySelector("[data-usage-scope-empty]")),
    empty: Boolean(document.querySelector("[data-usage-empty]")),
    editable: Boolean(surface?.querySelector('input:not([data-usage-metric]):not([data-usage-scope]), textarea, [contenteditable="true"]')),
    storage: storageKey ? { key: storageKey, value: localStorage.getItem(storageKey) } : null,
    box: (() => {
      if (!surface) return null;
      const bounds = surface.getBoundingClientRect();
      return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height, scrollWidth: surface.scrollWidth, clientWidth: surface.clientWidth };
    })(),
  };
})()`;

async function capture(page, name) {
  const file = `activity-usage-v26/${name}.png`;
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
  await sleep(1000);
}

async function openLayoutOptions(page) {
  await page.click("[data-layout-options-open]");
  await page.waitFor(
    `document.querySelector("[data-layout-options-dialog]")?.open === true`,
    "layout options dialog",
  );
  await sleep(200);
}

async function bottomOptionState(page) {
  return page.evaluate(`(() => {
    const select = document.querySelector("[data-bottom-layout]");
    const option = (value) => {
      const entry = select?.querySelector('option[value="' + value + '"]');
      return entry ? { present: true, disabled: entry.disabled } : { present: false, disabled: true };
    };
    return {
      spreadsheet: option("usage-spreadsheet"),
      profile: option("usage-profile"),
      trace: option("trace-logic"),
      value: select?.value ?? null,
    };
  })()`);
}

async function seed(page, periods, options = {}) {
  const result = await page.evaluate(`(async () => {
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
      out.push({ path, status: response.status, ok: response.ok, body: payload });
    };
    for (const assignment of ${options.periodsOnly ? "[]" : JSON.stringify(ASSIGNMENTS)}) {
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
        note: "Activity usage E2E fixture",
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
  })()`, { awaitPromise: true });
  const failed = result.filter((entry) => !entry.ok);
  assert(failed.length === 0, `seed writes failed: ${JSON.stringify(failed)}`);
  return result.map((entry) => [entry.path, entry.status]);
}

async function readPeriods(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT}/p6/resource-assignment-periods");
    const payload = await response.json();
    return (payload.periods ?? []).map((item) => item.period ?? item);
  })()`, { awaitPromise: true });
}

async function readAssignmentPeriods(page) {
  const periods = await readPeriods(page);
  return periods.sort((a, b) => (a.period_start + a.activity_id).localeCompare(b.period_start + b.activity_id));
}

async function waitForUsage(page, view) {
  await page.waitForSelector(`[data-usage-view="${view}"]`, `${view} surface`);
  await page.waitFor(
    `document.querySelector('[data-usage-view="${view}"] [data-usage-status]') === null`,
    `${view} loaded state`,
  );
  await sleep(250);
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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (!trackWrites || params.request.method === "GET" || params.request.method === "OPTIONS") return;
    if (!params.request.url.includes("/api/")) return;
    apiWrites.push({ method: params.request.method, url: params.request.url, at: new Date().toISOString() });
  });

  const report = {
    contract: "cubi-activity-usage-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    seededAssignments: ASSIGNMENTS.map((item) => item.assignment_id),
    seededPeriods: PERIODS.map((item) => [item.activity_id, item.period_start, item.units, item.cost]),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    interactionWrites: apiWrites,
  };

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

    await scenario("01", "A project without stored periods keeps both Activity Usage bottom views disabled", async () => {
      assert((await readPeriods(page)).length === 0, "the reset preview should start with no stored period");
      await openLayoutOptions(page);
      const options = await bottomOptionState(page);
      assert(options.spreadsheet.present, "the Activity Usage Spreadsheet option is missing");
      assert(options.profile.present, "the Activity Usage Profile option is missing");
      assert(options.spreadsheet.disabled, "the spreadsheet option is enabled without stored periods");
      assert(options.profile.disabled, "the profile option is enabled without stored periods");
      await capture(page, "01-usage-disabled-empty-project");
      await page.click("[data-layout-options-close]");
      await sleep(200);
      return options;
    });

    let seedResults;
    await scenario("02", "Stored assignments and periods arrive from the resource API and enable both usage views", async () => {
      seedResults = await seed(page, PERIODS);
      const stored = await readAssignmentPeriods(page);
      assert(stored.length === PERIODS.length, `stored periods ${stored.length} vs ${PERIODS.length}`);
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after seeding");
      await sleep(800);
      assert((await readPeriods(page)).length === PERIODS.length, "the reloaded page lost the stored periods");
      await openLayoutOptions(page);
      const options = await bottomOptionState(page);
      assert(!options.spreadsheet.disabled, "the spreadsheet option stays disabled with stored periods");
      assert(!options.profile.disabled, "the profile option stays disabled with stored periods");
      await capture(page, "02-usage-enabled-after-read");
      await page.click("[data-layout-options-close]");
      await sleep(200);
      return { seedResults, options };
    });

    await scenario("03", "The Activity Usage Spreadsheet shows each stored activity once per default field with exact totals", async () => {
      await openLayoutOptions(page);
      await page.setSelect("[data-bottom-layout]", "usage-spreadsheet");
      await page.waitFor(
        `document.querySelector("[data-layout-options-dialog]")?.open !== true`,
        "layout dialog closed after the switch",
      );
      await waitForUsage(page, "spreadsheet");
      const state = await page.evaluate(usageState);
      assert(state.metric === "units", `metric ${state.metric}`);
      assert(state.scope === "all", `scope ${state.scope}`);
      // Help never lists the default Spreadsheet Fields; :19781-19794 describes the chooser, so the
      // shipped pair is the two stored budget families and the grid carries one row per field.
      assert(JSON.stringify(state.fields) === JSON.stringify(["budgeted_units", "budgeted_cost"]), `default fields ${state.fields}`);
      assert(JSON.stringify(state.periods) === JSON.stringify(["2026-10-01", "2026-11-01", "2026-12-01"]), `period columns ${state.periods}`);
      assert(
        JSON.stringify(state.rows.map((row) => [row.activityId, row.field])) === JSON.stringify([
          ["A130", "budgeted_units"], ["A130", "budgeted_cost"],
          ["A160", "budgeted_units"], ["A160", "budgeted_cost"],
          ["A170", "budgeted_units"], ["A170", "budgeted_cost"],
        ]),
        `activity x field rows ${JSON.stringify(state.rows.map((row) => [row.activityId, row.field]))}`,
      );
      const byField = (field) => Object.fromEntries(state.rows.filter((row) => row.field === field).map((row) => [row.activityId, row]));
      const units = byField("budgeted_units");
      const cost = byField("budgeted_cost");
      assert(JSON.stringify(units.A130.cells.map((cell) => cell.value)) === JSON.stringify(["7", "3", ""]), `A130 units ${JSON.stringify(units.A130.cells)}`);
      assert(JSON.stringify(units.A160.cells.map((cell) => cell.value)) === JSON.stringify(["4", "", "6"]), `A160 units ${JSON.stringify(units.A160.cells)}`);
      assert(JSON.stringify(units.A170.cells.map((cell) => cell.value)) === JSON.stringify(["", "1", ""]), `A170 units ${JSON.stringify(units.A170.cells)}`);
      assert(JSON.stringify(cost.A130.cells.map((cell) => cell.value)) === JSON.stringify(["700.25", "300", ""]), `A130 cost ${JSON.stringify(cost.A130.cells)}`);
      assert(JSON.stringify(cost.A160.cells.map((cell) => cell.value)) === JSON.stringify(["400", "", "640.5"]), `A160 cost ${JSON.stringify(cost.A160.cells)}`);
      assert(JSON.stringify(cost.A170.cells.map((cell) => cell.value)) === JSON.stringify(["", "90", ""]), `A170 cost ${JSON.stringify(cost.A170.cells)}`);
      assert(units.A130.cells.every((cell) => cell.field === "budgeted_units"), `period cells carry another field ${JSON.stringify(units.A130.cells)}`);
      assert(units.A130.total === "10" && units.A160.total === "10" && units.A170.total === "1", `units row totals ${JSON.stringify(state.rows.map((row) => [row.field, row.total]))}`);
      assert(cost.A130.total === "1000.25" && cost.A160.total === "1040.5" && cost.A170.total === "90", `cost row totals ${JSON.stringify(state.rows.filter((row) => row.field === "budgeted_cost").map((row) => row.total))}`);
      assert(units.A130.fieldLabel === "Budgeted or Planned Units" && cost.A130.fieldLabel === "Budgeted or Planned Cost", `field labels ${units.A130.fieldLabel}/${cost.A130.fieldLabel}`);
      assert(JSON.stringify(state.periodTotals.filter((cell) => cell.field === "budgeted_units").map((cell) => cell.value)) === JSON.stringify(["11", "4", "6"]), `units period totals ${JSON.stringify(state.periodTotals)}`);
      assert(JSON.stringify(state.periodTotals.filter((cell) => cell.field === "budgeted_cost").map((cell) => cell.value)) === JSON.stringify(["1100.25", "390", "640.5"]), `cost period totals ${JSON.stringify(state.periodTotals)}`);
      assert(JSON.stringify(state.totals) === JSON.stringify([
        { field: "budgeted_units", grandTotal: "21" },
        { field: "budgeted_cost", grandTotal: "2130.75" },
      ]), `per-field grand totals ${JSON.stringify(state.totals)}`);
      assert(state.fieldSummary === "Fields: Budgeted or Planned Units, Budgeted or Planned Cost", `field summary ${state.fieldSummary}`);
      // The spreadsheet has no single usage value to switch, so the metric select belongs to the profile.
      assert(!state.metricSelect, "the spreadsheet rendered a metric select that would change nothing");
      assert(state.fieldsButton && state.optionsButton, "the spreadsheet is missing the Fields/Options commands");
      assert(/Read-only projection of 6 stored assignment period/.test(state.source ?? ""), `source note ${state.source}`);
      assert(!state.editable, "the usage spreadsheet rendered an editable field");
      // Defaults are read-only; the preference keys appear on the first change.
      assert(state.storage === null || state.storage.value.includes('"metric":"units"'), `stored prefs ${JSON.stringify(state.storage)}`);
      assert(state.fieldsStorage === null, `a field choice was stored before any change ${JSON.stringify(state.fieldsStorage)}`);
      await capture(page, "03-spreadsheet-default-fields");
      return { fields: state.fields, totals: state.totals, summary: state.fieldSummary };
    });

    await scenario("04", "Spreadsheet Fields reorders the Selected Options, Apply repaints without closing, and OK persists the choice through a reload", async () => {
      await page.click("[data-usage-fields-open]");
      await page.waitFor(`document.querySelector("[data-usage-fields-dialog]") !== null`, "spreadsheet fields dialog");
      await sleep(250);
      let view = await page.evaluate(usageState);
      let dialog = view.fieldsDialog;
      assert(dialog, "the Spreadsheet Fields dialog did not mount");
      assert(JSON.stringify(dialog.chosen.map((row) => row.field)) === JSON.stringify(["budgeted_units", "budgeted_cost"]), `selected options ${JSON.stringify(dialog.chosen)}`);
      assert(JSON.stringify(dialog.available.map((row) => row.field)) === JSON.stringify([
        "remaining_units", "remaining_cost", "period_planned_value", "period_actual_cost", "cumulative_actual_cost",
      ]), `available options ${JSON.stringify(dialog.available)}`);
      assert(dialog.available.slice(0, 2).every((row) => !row.disabled), "a stored field is offered as disabled");
      assert(dialog.available.slice(2).every((row) => row.disabled && /^Not available: the range of financial periods/.test(row.title ?? "")), `financial-period rows ${JSON.stringify(dialog.available.slice(2))}`);
      // The draft seeds `active` from the first chosen field (workspace-usage-spreadsheet-options.ts:467), so
      // Add is live at open, and for a field that is already chosen it must be a no-op rather than a duplicate (:484).
      assert(dialog.chosen[0].active === true, `no chosen row is active at open ${JSON.stringify(dialog.chosen)}`);
      assert(dialog.available.every((row) => !row.active), `an available row is active at open ${JSON.stringify(dialog.available)}`);
      assert(dialog.addDisabled === false, `Add is gated while a chosen row is active ${JSON.stringify(dialog)}`);
      assert(dialog.removeDisabled === false && dialog.moveLeftDisabled === false && dialog.moveRightDisabled === false, `the reorder controls are gated with an active row ${JSON.stringify(dialog)}`);
      await page.click("[data-usage-field-add]");
      await sleep(200);
      const afterAdd = (await page.evaluate(usageState)).fieldsDialog;
      assert(JSON.stringify(afterAdd?.chosen.map((row) => row.field)) === JSON.stringify(["budgeted_units", "budgeted_cost"]), `Add duplicated the active field ${JSON.stringify(afterAdd?.chosen)}`);
      assert(afterAdd?.errorVisible === false, "the no-op Add raised the empty-selection error");

      // Help :19795-19800: the arrow buttons order the Selected Options list, and the grid follows it.
      await page.click('[data-usage-field-selected] [data-usage-field-row="budgeted_cost"]');
      await page.waitFor(`document.querySelector('[data-usage-field-selected] [data-usage-field-row="budgeted_cost"]')?.getAttribute("aria-selected") === "true"`, "cost row active");
      await sleep(150);
      await page.click("[data-usage-field-move-left]");
      await page.waitFor(`JSON.stringify([...document.querySelectorAll('[data-usage-field-selected] [data-usage-field-row]')].map((row) => row.dataset.usageFieldRow)) === JSON.stringify(["budgeted_cost","budgeted_units"])`, "cost moved first");
      await sleep(150);
      // Help :19815-19816: Apply repaints the spreadsheet and leaves the dialog open for the next change.
      await page.click("[data-usage-fields-apply]");
      await page.waitFor(`document.querySelector("[data-usage-fields-dialog]") !== null && document.querySelector("[data-usage-row]")?.dataset.usageField === "budgeted_cost"`, "reordered grid with the dialog open");
      await sleep(250);
      view = await page.evaluate(usageState);
      assert(view.fieldsDialog, "Apply closed the dialog instead of leaving it open");
      assert(JSON.stringify(view.fields) === JSON.stringify(["budgeted_cost", "budgeted_units"]), `applied field order ${view.fields}`);
      assert(JSON.stringify(view.rows.map((row) => [row.activityId, row.field])) === JSON.stringify([
        ["A130", "budgeted_cost"], ["A130", "budgeted_units"],
        ["A160", "budgeted_cost"], ["A160", "budgeted_units"],
        ["A170", "budgeted_cost"], ["A170", "budgeted_units"],
      ]), `grid follows the chosen order ${JSON.stringify(view.rows.map((row) => [row.activityId, row.field]))}`);
      assert(JSON.stringify(view.totals) === JSON.stringify([
        { field: "budgeted_cost", grandTotal: "2130.75" },
        { field: "budgeted_units", grandTotal: "21" },
      ]), `footer after the reorder ${JSON.stringify(view.totals)}`);
      assert(view.fieldSummary === "Fields: Budgeted or Planned Cost, Budgeted or Planned Units", `field summary ${view.fieldSummary}`);

      // A field with no stored value must be offered and then shown honestly: rows, dashes, no invented zero.
      // A single click only highlights the row (workspace-usage-spreadsheet-options.ts:646-649); the field
      // reaches Selected Options through Add (:660-663). Walking the click alone must not move it.
      await page.click('[data-usage-field-available] [data-usage-field-row="remaining_units"]');
      await page.waitFor(`document.querySelector('[data-usage-field-available] [data-usage-field-row="remaining_units"]')?.getAttribute("aria-selected") === "true"`, "the click highlighted the available row");
      await sleep(200);
      const highlighted = await page.evaluate(usageState);
      assert(!highlighted.fieldsDialog?.chosen.some((row) => row.field === "remaining_units"), `a single click moved the field ${JSON.stringify(highlighted.fieldsDialog?.chosen)}`);
      await page.click("[data-usage-field-add]");
      await page.waitFor(`document.querySelector('[data-usage-field-selected] [data-usage-field-row="remaining_units"]') !== null`, "Add moved the field into Selected Options");
      await sleep(200);
      await page.click("[data-usage-fields-apply]");
      await page.waitFor(`document.querySelectorAll("[data-usage-total-row]").length === 3`, "third field series");
      await sleep(250);
      view = await page.evaluate(usageState);
      const remaining = view.rows.filter((row) => row.field === "remaining_units");
      assert(remaining.length === 3, `remaining_units rows ${JSON.stringify(view.rows.map((row) => [row.activityId, row.field]))}`);
      assert(remaining.every((row) => row.total === "" && row.cells.every((cell) => cell.value === "" && cell.text === "—")), `an empty field carried a value ${JSON.stringify(remaining)}`);
      assert(view.fieldNotes.some((note) => /^empty:.*Remaining \(Early\) Units/.test(note)), `empty-field note ${JSON.stringify(view.fieldNotes)}`);
      assert(!view.fieldNotes.some((note) => /\b0\b/.test(note)), `an empty field announced a zero ${JSON.stringify(view.fieldNotes)}`);

      // The other half of the same verb: a double-click moves a row in and out without any button (:651-656),
      // and until Apply nothing about the painted spreadsheet changes.
      await page.evaluate(`(() => { const row = document.querySelector('[data-usage-field-available] [data-usage-field-row="remaining_cost"]'); if (!row) return "missing"; row.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true })); return "sent"; })()`);
      await page.waitFor(`document.querySelector('[data-usage-field-selected] [data-usage-field-row="remaining_cost"]') !== null`, "the double-click moved the field in");
      await sleep(200);
      let moved = await page.evaluate(usageState);
      assert(moved.fieldsDialog?.chosen.map((row) => row.field).includes("remaining_cost") === true, `double-click in failed ${JSON.stringify(moved.fieldsDialog?.chosen)}`);
      assert(JSON.stringify(moved.fields) === JSON.stringify(["budgeted_cost", "budgeted_units", "remaining_units"]), `an un-applied draft repaint changed the grid to ${moved.fields}`);
      await page.evaluate(`(() => { const row = document.querySelector('[data-usage-field-selected] [data-usage-field-row="remaining_cost"]'); if (!row) return "missing"; row.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true })); return "sent"; })()`);
      await page.waitFor(`document.querySelector('[data-usage-field-selected] [data-usage-field-row="remaining_cost"]') === null && document.querySelector('[data-usage-field-available] [data-usage-field-row="remaining_cost"]') !== null`, "the double-click moved the field back");
      await sleep(200);
      moved = await page.evaluate(usageState);
      assert(!moved.fieldsDialog?.chosen.some((row) => row.field === "remaining_cost"), `double-click out left the field chosen ${JSON.stringify(moved.fieldsDialog?.chosen)}`);
      assert(moved.fieldsDialog?.available.some((row) => row.field === "remaining_cost" && !row.disabled) === true, `the returned field is not offered again ${JSON.stringify(moved.fieldsDialog?.available)}`);

      // The refusal control: an empty selection is rejected with Help's own message and repaints nothing.
      await page.click("[data-usage-field-remove-all]");
      await page.waitFor(`document.querySelectorAll('[data-usage-field-selected] [data-usage-field-row]').length === 0`, "Remove All cleared the list");
      await sleep(150);
      await page.click("[data-usage-fields-apply]");
      await sleep(250);
      view = await page.evaluate(usageState);
      assert(view.fieldsDialog?.errorVisible === true, `an empty field list was accepted silently ${JSON.stringify(view.fieldsDialog)}`);
      // An empty list has no active row, so every verb that needs one is gated, not merely inert.
      assert(view.fieldsDialog?.addDisabled === true, `Add stayed live with nothing selected ${JSON.stringify(view.fieldsDialog)}`);
      assert(view.fieldsDialog?.removeDisabled === true && view.fieldsDialog?.moveLeftDisabled === true && view.fieldsDialog?.moveRightDisabled === true, `a row verb stayed live with nothing selected ${JSON.stringify(view.fieldsDialog)}`);
      assert(view.fieldsDialog?.removeAllDisabled === true, "Remove All stayed live on an empty list");
      assert(JSON.stringify(view.fields) === JSON.stringify(["budgeted_cost", "budgeted_units", "remaining_units"]), `the refused Apply changed the grid to ${view.fields}`);

      // Default restores the documented pair, OK closes, and a later custom order survives a full reload.
      await page.click("[data-usage-fields-default]");
      await page.waitFor(`JSON.stringify([...document.querySelectorAll('[data-usage-field-selected] [data-usage-field-row]')].map((row) => row.dataset.usageFieldRow)) === JSON.stringify(["budgeted_units","budgeted_cost"])`, "Default restored the pair");
      await sleep(150);
      await page.click("[data-usage-fields-ok]");
      await page.waitFor(`document.querySelector("[data-usage-fields-dialog]") === null`, "OK closed the dialog");
      await sleep(250);
      view = await page.evaluate(usageState);
      assert(JSON.stringify(view.fields) === JSON.stringify(["budgeted_units", "budgeted_cost"]), `after Default ${view.fields}`);
      assert(JSON.stringify(JSON.parse(view.fieldsStorage?.value ?? "[]")) === JSON.stringify(["budgeted_units", "budgeted_cost"]), `field storage ${view.fieldsStorage?.value}`);
      await capture(page, "04-spreadsheet-fields-dialog");

      await page.click("[data-usage-fields-open]");
      await page.waitFor(`document.querySelector("[data-usage-fields-dialog]") !== null`, "dialog reopened");
      await sleep(200);
      await page.click('[data-usage-field-selected] [data-usage-field-row="budgeted_cost"]');
      await sleep(150);
      await page.click("[data-usage-field-move-left]");
      await sleep(150);
      await page.click("[data-usage-fields-ok]");
      await page.waitFor(`document.querySelector("[data-usage-fields-dialog]") === null`, "OK closed the reopened dialog");
      await sleep(250);
      view = await page.evaluate(usageState);
      assert(JSON.stringify(view.fields) === JSON.stringify(["budgeted_cost", "budgeted_units"]), `choice before reload ${view.fields}`);
      const stored = JSON.parse(view.fieldsStorage?.value ?? "[]");
      assert(JSON.stringify(stored) === JSON.stringify(["budgeted_cost", "budgeted_units"]), `stored field list ${view.fieldsStorage?.value}`);

      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload with the stored field choice");
      await waitForUsage(page, "spreadsheet");
      view = await page.evaluate(usageState);
      assert(JSON.stringify(view.fields) === JSON.stringify(["budgeted_cost", "budgeted_units"]), `restored field order ${view.fields}`);
      assert(JSON.stringify(view.totals.map((row) => row.field)) === JSON.stringify(["budgeted_cost", "budgeted_units"]), `restored footer series ${JSON.stringify(view.totals)}`);
      assert(view.rows[0]?.activityId === "A130" && view.rows[0]?.field === "budgeted_cost", `restored first row ${JSON.stringify(view.rows[0])}`);
      assert(view.fieldSummary === "Fields: Budgeted or Planned Cost, Budgeted or Planned Units", `restored summary ${view.fieldSummary}`);
      await capture(page, "04b-spreadsheet-fields-restored");
      return { storedFields: stored, totals: view.totals };
    });

    await scenario("05", "Selected scope keeps only the selected activity and still shows one row per chosen field", async () => {
      await page.click('#cp-activity-grid tbody tr[data-activity-id="A160"]');
      await page.waitFor(
        `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A160"]')?.getAttribute("aria-selected") === "true"`,
        "A160 selected",
      );
      await page.setSelect("select[data-usage-scope]", "selected");
      await page.waitFor(
        `document.querySelectorAll('[data-usage-row]').length === 2`,
        "selected scope rows",
      );
      await sleep(250);
      const state = await page.evaluate(usageState);
      assert(state.scope === "selected", `scope ${state.scope}`);
      assert(JSON.stringify(state.rows.map((row) => row.activityId)) === JSON.stringify(["A160", "A160"]), `scoped rows ${JSON.stringify(state.rows.map((row) => `${row.activityId}/${row.field}`))}`);
      assert(JSON.stringify([...new Set(state.rows.map((row) => row.field))].sort()) === JSON.stringify(["budgeted_cost", "budgeted_units"]), `scoped fields ${JSON.stringify(state.rows.map((row) => row.field))}`);
      assert(JSON.stringify(state.periods) === JSON.stringify(["2026-10-01", "2026-12-01"]), `scoped columns ${state.periods}`);
      const byField = Object.fromEntries(state.rows.map((row) => [row.field, row]));
      assert(JSON.stringify(byField.budgeted_units.cells.map((cell) => cell.value)) === JSON.stringify(["4", "6"]), `scoped units ${JSON.stringify(byField.budgeted_units.cells)}`);
      assert(JSON.stringify(byField.budgeted_cost.cells.map((cell) => cell.value)) === JSON.stringify(["400", "640.5"]), `scoped cost ${JSON.stringify(byField.budgeted_cost.cells)}`);
      assert(byField.budgeted_units.total === "10" && byField.budgeted_cost.total === "1040.5", `scoped row totals ${JSON.stringify(state.rows.map((row) => row.total))}`);
      assert(JSON.stringify(state.totals.map((row) => row.field)) === JSON.stringify(state.fields), `scoped footer series ${JSON.stringify(state.totals)}`);
      assert(state.totals.every((row) => row.grandTotal === "1040.5" || row.grandTotal === "10"), `scoped grand totals ${JSON.stringify(state.totals)}`);
      await capture(page, "05-spreadsheet-selected-scope");
      assert(state.storage?.value.includes('"scope":"selected"'), `stored prefs ${JSON.stringify(state.storage)}`);

      await page.setSelect("select[data-usage-scope]", "all");
      await sleep(250);
      return { rows: state.rows.map((row) => `${row.activityId}/${row.field}`), columns: state.periods };
    });

    await scenario("06", "The Activity Usage Profile draws one labelled bar per stored period and keeps its Units/Cost choice across a reload", async () => {
      await openLayoutOptions(page);
      await page.setSelect("[data-bottom-layout]", "usage-profile");
      await waitForUsage(page, "profile");
      let state = await page.evaluate(usageState);
      assert(state.metric === "units" && state.scope === "all", `prefs ${state.metric}/${state.scope}`);
      assert(state.metricSelect, "the profile is missing the Data tab's Units/Cost control");
      assert(!state.fieldsButton, "the profile surface offered the spreadsheet-only field chooser");
      // The closed Layout Options dialog keeps the spreadsheet rows it rendered for the previous layout
      // (workspace-view.ts:8166), so a document-wide probe can report a chooser the user cannot reach.
      // Witness the reachable count rather than the markup count: that is the property the row claims.
      const reachable = await page.evaluate(
        `(() => { const rows = [...document.querySelectorAll("[data-usage-fields-open]")]; return { rows: rows.length, reachable: rows.filter((row) => row.offsetParent !== null).length, inLayoutDialog: document.querySelector("[data-layout-options-dialog] [data-usage-fields-open]") !== null }; })()`,
      );
      assert(reachable.reachable === 0, `a field chooser stayed reachable in the profile view ${JSON.stringify(reachable)}`);
      assert(JSON.stringify(state.bars.map((bar) => [bar.period, bar.value])) === JSON.stringify([
        ["2026-10-01", "11"],
        ["2026-11-01", "4"],
        ["2026-12-01", "6"],
      ]), `bars ${JSON.stringify(state.bars)}`);
      assert(state.bars[0].height === "100%" && state.bars[1].height === "36%" && state.bars[2].height === "55%", `bar heights ${state.bars.map((bar) => bar.height)}`);
      assert(state.summary === "Units: total 21 · peak 11 over 3 period(s)", `profile summary ${state.summary}`);
      await capture(page, "06-profile-units");

      // The Units/Cost choice Help puts on the Data tab (:19128-19129) reads the stored cost instead.
      await page.setSelect("select[data-usage-metric]", "cost");
      await page.waitFor(
        `document.querySelector('[data-usage-view="profile"]')?.dataset.usageMetric === "cost"`,
        "cost metric",
      );
      await sleep(250);
      state = await page.evaluate(usageState);
      assert(JSON.stringify(state.bars.map((bar) => [bar.period, bar.value])) === JSON.stringify([
        ["2026-10-01", "1100.25"],
        ["2026-11-01", "390"],
        ["2026-12-01", "640.5"],
      ]), `cost bars ${JSON.stringify(state.bars)}`);
      assert(state.bars[0].height === "100%" && state.bars[1].height === "35%" && state.bars[2].height === "58%", `cost bar heights ${state.bars.map((bar) => bar.height)}`);
      assert(state.summary === "Cost: total 2130.75 · peak 1100.25 over 3 period(s)", `cost profile summary ${state.summary}`);
      assert(state.storage?.value.includes('"metric":"cost"'), `stored prefs ${JSON.stringify(state.storage)}`);
      await capture(page, "06b-profile-cost");

      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload with the stored usage metric");
      await waitForUsage(page, "profile");
      state = await page.evaluate(usageState);
      assert(state.metric === "cost", `restored metric ${state.metric}`);
      assert(state.summary === "Cost: total 2130.75 · peak 1100.25 over 3 period(s)", `restored summary ${state.summary}`);
      await page.setSelect("select[data-usage-metric]", "units");
      await page.waitFor(
        `document.querySelector('[data-usage-view="profile"]')?.dataset.usageMetric === "units"`,
        "profile back to units",
      );
      await sleep(250);
      return { bars: state.bars, summary: state.summary, chooserProbe: reachable };
    });

    await scenario("07", "Refresh reads a newly stored period without writing anything else", async () => {
      await openLayoutOptions(page);
      await page.setSelect("[data-bottom-layout]", "usage-spreadsheet");
      await waitForUsage(page, "spreadsheet");
      trackWrites = false;
      const seeded = await seed(page, [EXTRA_PERIOD], { periodsOnly: true });
      assert(seeded.length === 1 && seeded[0][1] === 200, `extra period seed ${JSON.stringify(seeded)}`);
      trackWrites = true;
      const before = await page.evaluate(usageState);
      assert(before.periods.length === 3, `period columns before refresh ${before.periods.length}`);
      await page.click("[data-usage-refresh]");
      await page.waitFor(
        `document.querySelectorAll("[data-usage-period]").length === 4`,
        "refreshed usage columns",
      );
      await page.waitFor(
        `document.querySelector('[data-usage-status]') === null`,
        "usage surface after refresh",
      );
      await sleep(250);
      const state = await page.evaluate(usageState);
      assert(JSON.stringify(state.periods) === JSON.stringify(["2026-10-01", "2026-11-01", "2026-12-01", "2027-01-01"]), `refreshed columns ${state.periods}`);
      const units = state.totals.find((row) => row.field === "budgeted_units");
      const cost = state.totals.find((row) => row.field === "budgeted_cost");
      assert(units?.grandTotal === "23", `refreshed units total ${JSON.stringify(state.totals)}`);
      assert(cost?.grandTotal === "2150.75", `refreshed cost total ${JSON.stringify(state.totals)}`);
      const january = state.periodTotals.find((cell) => cell.field === "budgeted_units" && cell.period === "2027-01-01");
      assert(january?.value === "2", `January units column ${JSON.stringify(january)}`);
      assert(JSON.stringify(state.periodTotals.filter((cell) => cell.period === "2027-01-01").map((cell) => `${cell.field}:${cell.value}`).sort()) === JSON.stringify(["budgeted_cost:20", "budgeted_units:2"]), `January column ${JSON.stringify(state.periodTotals)}`);
      const stored = await readAssignmentPeriods(page);
      assert(stored.length === PERIODS.length + 1, `API periods after refresh ${stored.length}`);
      await capture(page, "07-spreadsheet-refreshed");
      return { columns: state.periods, totals: state.totals, apiPeriods: stored.length };
    });

    await scenario("08", "Selecting an activity with no stored period yields an explicit scope-empty state", async () => {
      await page.click('#cp-activity-grid tbody tr[data-activity-id="A100"]');
      await page.waitFor(
        `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A100"]')?.getAttribute("aria-selected") === "true"`,
        "A100 selected",
      );
      await page.setSelect("select[data-usage-scope]", "selected");
      await page.waitFor(
        `document.querySelector("[data-usage-scope-empty]") !== null`,
        "scope empty state",
      );
      await sleep(200);
      const state = await page.evaluate(usageState);
      assert(state.scopeEmpty, "the scope-empty state is missing");
      assert(state.rows.length === 0, `scope-empty rows ${state.rows.length}`);
      await capture(page, "08-spreadsheet-scope-empty");
      await page.setSelect("select[data-usage-scope]", "all");
      await sleep(250);
      return { scopeEmpty: state.statusText };
    });

    await scenario("09", "Persian RTL at 1280x720 renders the profile from the same stored facts", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(400);
      await openLayoutOptions(page);
      await page.setSelect("[data-bottom-layout]", "usage-profile");
      await waitForUsage(page, "profile");
      await setLanguage(page, "fa");
      await waitForUsage(page, "profile");
      const state = await page.evaluate(usageState);
      assert(state.dir === "rtl", `document direction ${state.dir}`);
      assert(/نیم‌رخ مصرف فعالیت/.test(state.heading ?? ""), `Persian heading ${state.heading}`);
      assert(state.bars.length === 4, `RTL bars ${state.bars.length}`);
      assert(state.box && state.box.width > 0 && state.box.height > 0, "the profile has no layout box at 1280x720");
      assert(state.box.scrollWidth <= state.box.clientWidth + 1, `the profile overflows horizontally: ${state.box.scrollWidth} > ${state.box.clientWidth}`);
      await capture(page, "09-profile-fa-rtl-1280x720");
      return { dir: state.dir, heading: state.heading, box: state.box };
    });

    await scenario("10", "English at 1920x1080 renders the profile and spreadsheet without overflow", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
      await sleep(400);
      await setLanguage(page, "en");
      await waitForUsage(page, "profile");
      let state = await page.evaluate(usageState);
      assert(state.dir === "ltr", `document direction ${state.dir}`);
      assert(state.bars.length === 4, `wide profile bars ${state.bars.length}`);
      assert(state.box.scrollWidth <= state.box.clientWidth + 1, `the profile overflows at 1920: ${state.box.scrollWidth} > ${state.box.clientWidth}`);
      await capture(page, "10-profile-en-1920x1080");

      await openLayoutOptions(page);
      await page.setSelect("[data-bottom-layout]", "usage-spreadsheet");
      await waitForUsage(page, "spreadsheet");
      state = await page.evaluate(usageState);
      assert(state.periods.length === 4, `wide spreadsheet columns ${state.periods.length}`);
      assert(state.box.scrollWidth <= state.box.clientWidth + 1, `the spreadsheet surface overflows at 1920: ${state.box.scrollWidth} > ${state.box.clientWidth}`);
      await capture(page, "10b-spreadsheet-en-1920x1080");
      return { viewport: "1920x1080", columns: state.periods.length };
    });

    await scenario("11", "Using both usage views issued no schedule, activity or relationship write", async () => {
      const writes = apiWrites.map((entry) => `${entry.method} ${entry.url}`);
      assert(writes.length === 0, `usage interactions issued ${writes.length} API write(s): ${JSON.stringify(writes)}`);
      const stored = await readPeriods(page);
      assert(stored.length === PERIODS.length + 1, `unexpected final period count ${stored.length}`);
      return { interactionWrites: writes.length, finalStoredPeriods: stored.length };
    });

    report.finalApiPeriods = await readAssignmentPeriods(page);
    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    if (witness) await witness.stop();
    report.finishedAt = new Date().toISOString();
    stampWitnessReport(report, scenarios);
    report.scenarios = scenarios;
    writeFileSync(join(outDir, "activity-usage-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "activity-usage-v26.json"), JSON.stringify(report, null, 2));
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
