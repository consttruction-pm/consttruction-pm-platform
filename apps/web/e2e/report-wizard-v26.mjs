#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 Report Wizard (Help p.16, Tools > Report Wizard…).
 *
 * It drives the real local full-stack preview on project preview-rps-01 with
 * headless Chrome through the DevTools protocol. Every subject, field and
 * parameter the dialog offers is read from the live p6-report-api.v1 catalogue
 * routes, and Finish/Run go through the dialog's own controls, so a definition
 * is stored and materialized by the server rather than by this script. Nothing
 * is mocked and no page fixture is injected.
 *
 * Scenarios cover the catalogue-driven subject step, the ordered column editor,
 * the parameter filter step, client-side refusal before a request, create with
 * revision 1, modify through the Load path with a revision bump, a real run with
 * and without a bound filter, the refusal to run an unstored definition, the
 * Viewer's write denial, and the Persian right-to-left layout.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4198 node e2e/report-wizard-v26.mjs
 *   (no CUBI_PREVIEW_URL: the shared witness boot starts a preview of its own, which is how the
 *    CI browser-witness leg runs this file - see witness-boot.mjs)
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// HS-011: no localhost default. The witness workflow starts no preview, so a default port here made a CI run
// boot Chrome, poll /preview/health against nothing, and die at PREVIEW_DID_NOT_START - the shape
// tests/test_witness_ci_boot_contract.py is written around. With an empty target `ensurePreview` boots a
// managed preview on a free port with its own temp database; a developer who exports CUBI_PREVIEW_URL still
// attaches to their own server and nothing is booted or stopped.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-08";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "report-wizard-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `report-wizard-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const wizardReportId = `E2E-WIZ-${stamp}`;
const deniedReportId = `E2E-WIZ-VIEWER-${stamp}`;
const DIALOG = 'dialog[data-desktop-dialog="report-wizard"]';

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
// The status value scenario 05 derives from the project's own rows, reused by the
// modify scenario so the filter claim survives a rename.
let boundStatus = null;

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

/** Everything the wizard dialog promises, read from the rendered controls. */
const wizardState = `(() => {
  const dialog = document.querySelector(${JSON.stringify(DIALOG)});
  const value = (name) => dialog?.querySelector(\`[name="\${name}"]\`)?.value ?? null;
  const text = (node) => (node?.textContent ?? "").trim();
  const run = dialog?.querySelector("[data-report-wizard-run]");
  const bindings = [...(dialog?.querySelectorAll("[data-report-wizard-binding]") ?? [])].map((row) => {
    const key = row.dataset.reportWizardBinding;
    const control = row.querySelector(\`[name="reportWizardParam\${key}"]\`);
    const ask = row.querySelector(\`[name="reportWizardParamRequired\${key}"]\`);
    return { key, type: row.dataset.type, value: control ? control.value : null, ask: Boolean(ask?.checked) };
  });
  return {
    open: Boolean(dialog?.open),
    heading: text(dialog?.querySelector("h2")),
    step: value("reportWizardStep"),
    columns: (value("reportWizardColumns") ?? "").split(",").filter(Boolean),
    hiddenModify: value("reportWizardModify"),
    hiddenRevision: value("reportWizardRevision"),
    error: text(dialog?.querySelector("[data-report-wizard-error]")) || null,
    busy: Boolean(dialog?.querySelector("[data-report-wizard-busy]")),
    tabs: [...(dialog?.querySelectorAll("[data-report-wizard-step]") ?? [])].map((tab) => tab.dataset.reportWizardStep),
    visiblePanel: [...(dialog?.querySelectorAll("[data-report-wizard-panel]") ?? [])]
      .filter((panel) => !panel.hidden)
      .map((panel) => panel.dataset.reportWizardPanel),
    subjects: [...(dialog?.querySelectorAll('select[name="reportWizardSubject"] option') ?? [])].map((option) => option.value),
    subjectSelected: dialog?.querySelector('select[name="reportWizardSubject"]')?.value ?? null,
    subjectDisabled: Boolean(dialog?.querySelector('select[name="reportWizardSubject"]')?.disabled),
    targets: [...(dialog?.querySelectorAll('select[name="reportWizardTarget"] option') ?? [])].map((option) => option.value),
    available: [...(dialog?.querySelectorAll("[data-report-wizard-available]") ?? [])].map((row) => row.dataset.reportWizardAvailable),
    chosen: [...(dialog?.querySelectorAll("[data-report-wizard-chosen]") ?? [])].map((row) => ({
      key: row.dataset.reportWizardChosen,
      order: text(row.querySelector(".cp-wizard-order")),
    })),
    bindings,
    reportId: value("reportWizardId"),
    reportIdReadonly: Boolean(dialog?.querySelector('input[name="reportWizardId"]')?.readOnly),
    name: value("reportWizardName"),
    finishDisabled: Boolean(dialog?.querySelector("[data-report-wizard-finish]")?.disabled),
    runDisabled: Boolean(dialog?.querySelector("[data-report-wizard-run-submit]")?.disabled),
    run: run
      ? {
          count: text(dialog?.querySelector("[data-report-wizard-run-count]")),
          headers: [...run.querySelectorAll("thead th")].map((cell) => text(cell)),
          rows: [...run.querySelectorAll("tbody tr")].map((row) => [...row.querySelectorAll("td")].map((cell) => text(cell))),
        }
      : null,
    definition: [...(dialog?.querySelectorAll("[data-report-wizard-definition] li") ?? [])].map((item) => text(item)),
    unevaluated: [...(dialog?.querySelectorAll('[data-report-wizard-panel="finish"] .cp-dialog-group') ?? [])]
      .filter((group) => text(group.querySelector("legend")) === "Not offered")
      .flatMap((group) => [...group.querySelectorAll("p")].map((note) => text(note))),
  };
})()`;

/** The reports register, used to prove a wizard answer really got stored. */
const registerState = `(() => {
  const page = document.querySelector("[data-reports-page]");
  return {
    heading: page?.querySelector(":scope > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
    rows: [...(page?.querySelectorAll("[data-report-row]") ?? [])].map((row) => ({
      id: row.dataset.reportId,
      cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim()),
    })),
  };
})()`;

async function capture(page, name) {
  const file = `report-wizard-v26/${name}.png`;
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

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(`(async () => {
      const response = await fetch("/preview/logout", { method: "POST", redirect: "manual" });
      return response.status;
    })()`, { awaitPromise: true });
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
  await setLanguage(page, "en");
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-wizard-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

/**
 * Opens the wizard through the menu row Help documents, then waits for the
 * catalogue read the host performs when the dialog opens.
 */
async function openWizard(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-desktop-menu="tools"]');
    if (menu && menu.getAttribute("aria-expanded") !== "true") menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor('document.querySelector(\'[data-desktop-popup="tools"]\')?.hidden === false', "Tools popup open");
  await page.click('[data-desktop-item="tools.generate-report"]');
  await page.waitForSelector(`${DIALOG}[open]`, "report wizard dialog", 25000);
  await page.waitFor(
    `document.querySelectorAll(${JSON.stringify(`${DIALOG} select[name="reportWizardSubject"] option`)}).length > 0`,
    "report catalogue loaded into the wizard",
    25000,
  );
  await sleep(300);
}

/** Walks the wizard's own Next/Back buttons, never a state setter. */
async function wizardGoto(page, direction) {
  await page.click(`${DIALOG} [data-report-wizard-goto="${direction}"]`);
  await sleep(350);
}

async function wizardClick(page, selector) {
  await page.click(`${DIALOG} ${selector}`);
  await sleep(300);
}

async function openReports(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-desktop-menu="tools"]');
    if (menu && menu.getAttribute("aria-expanded") !== "true") menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor('document.querySelector(\'[data-desktop-popup="tools"]\')?.hidden === false', "Tools popup open");
  await page.click('[data-desktop-submenu-trigger="tools.reports"]');
  await sleep(200);
  await page.click('[data-desktop-item="tools.reports.window"]');
  await page.waitForSelector("[data-reports-page] .cp-register-toolbar strong", "reports register", 25000);
  await page.waitFor(
    `!document.querySelector("[data-reports-page]")?.textContent.includes("Reading report definitions")`,
    "report register settled",
  );
  await sleep(400);
}

function parseRunCount(note) {
  const match = /^(\d+) rows from run (\S+?) on report revision (\d+)/.exec(note ?? "");
  return match ? { rows: Number(match[1]), runId: match[2], revision: Number(match[3]) } : null;
}

async function main() {
  // The boot comes first: a browser against a port nobody is listening on is the failure this
  // harness carried in CI, and the health call below is the first thing that needs the runtime.
  witness = await ensurePreview(baseUrl, log);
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
    contract: "cubi-report-wizard-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Planner");

    await scenario("01", "جادوگر از Tools با فرهنگ واقعی سرور باز می‌شود", async () => {
      await openWizard(page);
      const state = await page.evaluate(wizardState);
      assert(state.open, "the wizard dialog is not open");
      assert(state.heading === "Report Wizard", `dialog heading ${state.heading}`);
      assert(state.error === null, `wizard reported ${state.error} before the catalogue loaded`);
      assert(state.finishDisabled === false, "Finish stayed disabled after the catalogue loaded");
      assert(state.tabs.join(",") === "subject,fields,filter,finish", `step tabs ${JSON.stringify(state.tabs)}`);
      assert(state.visiblePanel.join(",") === "subject", `visible panels ${JSON.stringify(state.visiblePanel)}`);
      const catalogue = await api(page, "GET", `/api/projects/${PROJECT}/reports/catalogue`);
      assert(catalogue.status === 200 && catalogue.body.contract_version === "p6-report-api.v1", `catalogue ${JSON.stringify(catalogue)}`);
      const served = catalogue.body.subjects.map((entry) => entry.subject).join(",");
      assert(state.subjects.join(",") === served, `wizard subjects ${JSON.stringify(state.subjects)} vs served ${served}`);
      assert(state.subjects.includes("activities"), `wizard subjects ${JSON.stringify(state.subjects)}`);
      // The Modify list is the server's register, in the server's order, with the
      // "create a new report" entry first.
      const list = await api(page, "GET", `/api/projects/${PROJECT}/reports`);
      assert(list.status === 200, `report list ${JSON.stringify(list)}`);
      assert(state.targets[0] === "", `target select starts with ${JSON.stringify(state.targets)}`);
      assert(
        JSON.stringify(state.targets.slice(1)) === JSON.stringify(list.body.reports.map((item) => item.report_id)),
        `target options ${JSON.stringify(state.targets)} vs stored ${JSON.stringify(list.body.reports.map((item) => item.report_id))}`,
      );
      // The Tools flyout rows whose contract is missing say so instead of looking live.
      const tools = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll('[data-desktop-popup="tools"] [data-desktop-item]')];
        return rows.filter((row) => /^tools\\.reports\\.|^tools\\.publish/.test(row.dataset.desktopItem ?? "")).map((row) => ({
          id: row.dataset.desktopItem,
          disabled: row.hasAttribute("disabled"),
          reason: (row.querySelector(".cp-menubar-item-reason")?.textContent ?? "").trim(),
        }));
      })()`);
      const byId = new Map(tools.map((row) => [row.id, row]));
      // These two rows were disabled when this scenario was written, in CB-15's first half (`57eaa9802`, #2288 -
      // the flyout and the wizard). CB-15's second half (`c499e8708`, #2297) made both of them stored contracts, so
      // the reason strings this line used to demand no longer exist on any tree. Liveness is not asserted on the
      // registry's word alone: `report-organizations-v26` scenario 01 asserts these same two rows are live and its
      // scenarios 02-09 open both dialogs and store on the contract, witnessed in CI on run 51258612381.
      assert(byId.get("tools.reports.groups")?.disabled === false && !byId.get("tools.reports.groups").reason, `groups row ${JSON.stringify(byId.get("tools.reports.groups"))}`);
      assert(byId.get("tools.reports.batch")?.disabled === false && !byId.get("tools.reports.batch").reason, `batch row ${JSON.stringify(byId.get("tools.reports.batch"))}`);
      assert(byId.get("tools.reports.window")?.disabled === false, "the Reports window row must stay reachable");
      await capture(page, "01-wizard-subject");
      return { subjects: state.subjects, tabs: state.tabs, tools };
    });

    await scenario("02", "گام ستون‌ها دقیقاً فیلدهای اعلام‌شدهٔ همان موضوع را می‌دهد", async () => {
      await page.setSelect(`${DIALOG} select[name="reportWizardSubject"]`, "activities");
      await wizardGoto(page, "next");
      const state = await page.evaluate(wizardState);
      assert(state.step === "fields", `step after Next ${state.step}`);
      assert(state.subjectSelected === "activities", `selected subject ${state.subjectSelected}`);
      const definition = await api(page, "GET", `/api/projects/${PROJECT}/reports`);
      assert(definition.status === 200, `report list ${definition.status}`);
      const catalogue = await api(page, "GET", `/api/projects/${PROJECT}/reports/catalogue`);
      const declared = catalogue.body.subjects.find((entry) => entry.subject === "activities").fields.map((field) => field.key);
      const listed = [...state.available, ...state.chosen.map((row) => row.key)].sort();
      assert(listed.join(",") === [...declared].sort().join(","), `field rows ${JSON.stringify(listed)} vs declared ${JSON.stringify(declared)}`);
      assert(state.chosen.length === 0, `a fresh draft chose columns ${JSON.stringify(state.chosen)}`);
      assert(state.columns.join(",") === "", `hidden column list ${state.columns}`);
      // Add in a chosen order, then move the first row down: the order the report
      // prints in is the order the editor shows, so it has to survive the edit.
      for (const key of ["activity_id", "name", "status"]) {
        await wizardClick(page, `[data-report-wizard-edit="add"][data-report-wizard-column="${key}"]`);
      }
      const added = await page.evaluate(wizardState);
      assert(added.columns.join(",") === "activity_id,name,status", `column order after adds ${JSON.stringify(added.columns)}`);
      assert(added.chosen.map((row) => row.order).join(",") === "1,2,3", `order badges ${JSON.stringify(added.chosen)}`);
      assert(added.available.includes("activity_id") === false, "an added field stayed in the available list");
      await wizardClick(page, `[data-report-wizard-edit="down"][data-report-wizard-column="activity_id"]`);
      const moved = await page.evaluate(wizardState);
      assert(moved.columns.join(",") === "name,activity_id,status", `column order after Move down ${JSON.stringify(moved.columns)}`);
      assert(moved.definition.length > 0, "the definition read-back disappeared after a column edit");
      // Removing everything must be expressible: an empty list stays empty rather
      // than being refilled from the stored draft.
      await wizardClick(page, '[data-report-wizard-edit="none"]');
      const emptied = await page.evaluate(wizardState);
      assert(emptied.columns.length === 0, `Remove all left ${JSON.stringify(emptied.columns)}`);
      assert(emptied.chosen.length === 0, `Remove all left rows ${JSON.stringify(emptied.chosen)}`);
      await capture(page, "02-wizard-fields");
      return { declared, columns: moved.columns };
    });

    await scenario("03", "Finish بدون ستون هیچ درخواستی به سرور نمی‌فرستد", async () => {
      await wizardGoto(page, "next");
      await wizardGoto(page, "next");
      const before = await api(page, "GET", `/api/projects/${PROJECT}/reports`);
      await page.setInput(`${DIALOG} input[name="reportWizardId"]`, wizardReportId);
      await page.setInput(`${DIALOG} input[name="reportWizardName"]`, "E2E Wizard Without Columns");
      await wizardClick(page, "[data-report-wizard-finish]");
      await sleep(600);
      const state = await page.evaluate(wizardState);
      assert((state.error ?? "").includes("WIZARD_COLUMNS_REQUIRED"), `validation error ${state.error}`);
      const after = await api(page, "GET", `/api/projects/${PROJECT}/reports`);
      assert(JSON.stringify(after.body.reports.map((item) => item.report_id)) === JSON.stringify(before.body.reports.map((item) => item.report_id)), "an invalid definition reached the server");
      await capture(page, "03-refused-empty-columns");
      return { error: state.error, reports: after.body.reports.length };
    });

    await scenario("04", "پایان، تعریف را با ستون‌های مرتب و بازنگری ۱ ذخیره می‌کند", async () => {
      await wizardGoto(page, "prev");
      await wizardGoto(page, "prev");
      for (const key of ["activity_id", "name", "status"]) {
        await wizardClick(page, `[data-report-wizard-edit="add"][data-report-wizard-column="${key}"]`);
      }
      await wizardGoto(page, "next");
      const filters = await page.evaluate(wizardState);
      const declaredParams = filters.bindings.map((binding) => binding.key);
      assert(declaredParams.includes("status"), `activities parameters ${JSON.stringify(declaredParams)}`);
      // The binding is left unset here on purpose: the first stored definition has
      // no filter, so scenario 05 can read the whole population and then narrow it.
      const statusBinding = filters.bindings.find((binding) => binding.key === "status");
      assert(statusBinding?.value === "" && statusBinding?.ask === false, `filter step pre-bound ${JSON.stringify(statusBinding)}`);
      await wizardGoto(page, "next");
      await page.setInput(`${DIALOG} input[name="reportWizardId"]`, wizardReportId);
      await page.setInput(`${DIALOG} input[name="reportWizardName"]`, "E2E Wizard Activities");
      await page.setInput(`${DIALOG} input[name="reportWizardDescription"]`, "Created by the Report Wizard E2E probe.");
      await wizardClick(page, "[data-report-wizard-finish]");
      await page.waitFor(
        `(() => {
          const dialog = document.querySelector(${JSON.stringify(DIALOG)});
          return Boolean(dialog?.open) && !dialog.querySelector("[data-report-wizard-busy]") &&
            !dialog.querySelector("[data-report-wizard-error]") &&
            dialog.querySelector('[name="reportWizardModify"]')?.value === ${JSON.stringify(wizardReportId)};
        })()`,
        "wizard finished storing the definition",
        25000,
      );
      const state = await page.evaluate(wizardState);
      assert(state.hiddenModify === wizardReportId, `stored id in the draft ${state.hiddenModify}`);
      assert(state.hiddenRevision === "1", `stored revision in the draft ${state.hiddenRevision}`);
      assert(state.reportIdReadonly, "the Report ID stayed editable after storing a definition");
      assert(state.runDisabled === false, "Run stayed disabled for a report the server now stores");
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/reports/${wizardReportId}`);
      assert(stored.status === 200, `stored read ${JSON.stringify(stored)}`);
      assert(stored.body.record_revision === 1, `stored revision ${stored.body.record_revision}`);
      assert(stored.body.columns.join(",") === "activity_id,name,status", `stored columns ${JSON.stringify(stored.body.columns)}`);
      assert(stored.body.subject === "activities", `stored subject ${stored.body.subject}`);
      assert((stored.body.parameters ?? []).length === 0, `unbound definition stored bindings ${JSON.stringify(stored.body.parameters)}`);
      // The register is behind the modal, so the dialog is dismissed the way a
      // user closes it before switching windows.
      await wizardClick(page, "[data-dialog-cancel]");
      await sleep(300);
      await openReports(page);
      const register = await page.evaluate(registerState);
      const row = register.rows.find((item) => item.id === wizardReportId);
      assert(row, `wizard report missing from the register ${JSON.stringify(register.rows)}`);
      assert(row.cells[1] === "Activities", `register subject ${JSON.stringify(row.cells)}`);
      assert(row.cells[2] === "3", `register column count ${JSON.stringify(row.cells)}`);
      assert(row.cells[3] === "1", `register revision ${JSON.stringify(row.cells)}`);
      await wizardClick(page, "[data-dialog-cancel]");
      await capture(page, "04-stored-definition");
      return { revision: stored.body.record_revision, columns: stored.body.columns };
    });

    await scenario("05", "اجرای واقعی سطور را می‌خواند و پالایش بسته‌شده دقیقاً همان‌ها را نگه می‌دارد", async () => {
      // Population first, read from the register's own run of the unbound
      // definition the wizard stored: no filter is applied, so every activity row
      // is printed and the status column shows what the data actually contains.
      await page.click(`[data-report-row][data-report-id="${wizardReportId}"]`);
      await page.waitFor(
        `document.querySelector('[data-report-row][data-report-id="${wizardReportId}"]')?.classList.contains("is-selected") ?? false`,
        "wizard report selected in the register",
      );
      await sleep(400);
      await page.click('[data-report-action="run"]');
      await page.waitFor(
        `document.querySelector("[data-report-run-preview]")?.querySelectorAll("[data-report-run-row]").length > 0`,
        "register run printed rows",
        25000,
      );
      await sleep(400);
      const registerRun = await page.evaluate(`(() => {
        const run = document.querySelector("[data-report-run-preview]");
        return {
          meta: run?.querySelector("[data-report-run-meta]")?.textContent?.trim() ?? null,
          headers: [...run.querySelectorAll("thead th")].map((cell) => (cell.textContent ?? "").trim()),
          rows: [...run.querySelectorAll("[data-report-run-row]")].map((row) => [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim())),
        };
      })()`);
      assert(registerRun.headers.join(",") === "activity_id,name,status", `register run headers ${JSON.stringify(registerRun.headers)}`);
      const total = registerRun.rows.length;
      assert(total > 0, "the unbound run printed nothing");
      const tally = new Map();
      for (const row of registerRun.rows) tally.set(row[2], (tally.get(row[2]) ?? 0) + 1);
      const [chosenStatus, chosenCount] = [...tally.entries()].sort((left, right) => right[1] - left[1])[0];
      boundStatus = chosenStatus;
      assert(chosenCount > 0 && chosenCount <= total, `status tally ${JSON.stringify([...tally.entries()])}`);
      // Now bind that value through the wizard and re-run: the server filters the
      // stored rows, so the wizard preview has to hold exactly those rows.
      await openWizard(page);
      await page.setSelect(`${DIALOG} select[name="reportWizardTarget"]`, wizardReportId);
      await wizardClick(page, 'button[name="reportWizardAction"][value="modify"]');
      await page.waitFor(
        `document.querySelector(${JSON.stringify(`${DIALOG} input[name="reportWizardId"]`)})?.value === ${JSON.stringify(wizardReportId)}`,
        "wizard loaded the stored definition",
        20000,
      );
      const loaded = await page.evaluate(wizardState);
      assert(loaded.columns.join(",") === "activity_id,name,status", `loaded columns ${JSON.stringify(loaded.columns)}`);
      assert(loaded.hiddenRevision === "1", `loaded revision ${loaded.hiddenRevision}`);
      await wizardGoto(page, "next");
      await page.setSelect(`${DIALOG} select[name="reportWizardParamstatus"]`, chosenStatus);
      await wizardGoto(page, "next");
      const bound = await page.evaluate(wizardState);
      assert(bound.bindings.find((entry) => entry.key === "status")?.value === chosenStatus, `binding after Next ${JSON.stringify(bound.bindings)}`);
      await wizardClick(page, "[data-report-wizard-finish]");
      await page.waitFor(
        `(() => {
          const dialog = document.querySelector(${JSON.stringify(DIALOG)});
          return !dialog.querySelector("[data-report-wizard-busy]") && !dialog.querySelector("[data-report-wizard-error]") &&
            dialog.querySelector('[name="reportWizardRevision"]')?.value === "2";
        })()`,
        "wizard stored the bound definition at revision 2",
        25000,
      );
      const rebound = await page.evaluate(wizardState);
      assert(rebound.runDisabled === false, "Run went dead after rebinding");
      await wizardClick(page, "[data-report-wizard-run-submit]");
      await page.waitFor(
        `(() => {
          const dialog = document.querySelector(${JSON.stringify(DIALOG)});
          return /revision 2/.test(dialog?.querySelector("[data-report-wizard-run-count]")?.textContent ?? "") &&
            !dialog.querySelector("[data-report-wizard-busy]");
        })()`,
        "filtered wizard run settled",
        25000,
      );
      const filtered = await page.evaluate(wizardState);
      const filteredRun = parseRunCount(filtered.run?.count);
      assert(filteredRun, `run note ${filtered.run?.count}`);
      assert(filteredRun.revision === 2, `run read revision ${filteredRun.revision}`);
      assert(filteredRun.rows === chosenCount, `filtered rows ${filteredRun.rows} vs ${chosenCount} rows of status ${chosenStatus} in the ${total} unfiltered rows`);
      assert(filtered.run.rows.every((row) => row[2] === chosenStatus), `filtered cells ${JSON.stringify(filtered.run.rows.slice(0, 3))}`);
      assert(filtered.run.headers.length === 3, `filtered headers ${JSON.stringify(filtered.run.headers)}`);
      assert(filteredRun.rows <= total, `filtered run exceeded the population ${filteredRun.rows} > ${total}`);
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/reports/${wizardReportId}`);
      const binding = (stored.body.parameters ?? []).find((entry) => entry.key === "status");
      assert(binding?.default === chosenStatus, `stored binding ${JSON.stringify(stored.body.parameters)}`);
      await capture(page, "05-run-and-filter");
      return { total, statuses: [...tally.entries()], chosenStatus, chosenCount, filtered: filteredRun.rows, runId: filteredRun.runId };
    });

    await scenario("06", "بارگذاری یک گزارش ذخیره‌شده عنوان را ویرایش و بازنگری را بالا می‌برد", async () => {
      const before = await api(page, "GET", `/api/projects/${PROJECT}/reports/${wizardReportId}`);
      assert(before.status === 200, `definition read ${JSON.stringify(before)}`);
      const revision = before.body.record_revision;
      await wizardClick(page, "[data-dialog-cancel]");
      await sleep(400);
      await openWizard(page);
      const subjectPanel = await page.evaluate(wizardState);
      assert(subjectPanel.targets.includes(wizardReportId), `target select ${JSON.stringify(subjectPanel.targets)}`);
      await page.setSelect(`${DIALOG} select[name="reportWizardTarget"]`, wizardReportId);
      await wizardClick(page, 'button[name="reportWizardAction"][value="modify"]');
      await page.waitFor(
        `document.querySelector(${JSON.stringify(`${DIALOG} input[name="reportWizardId"]`)})?.value === ${JSON.stringify(wizardReportId)}`,
        "wizard prefilled the stored definition",
        20000,
      );
      const loaded = await page.evaluate(wizardState);
      assert(loaded.reportId === wizardReportId, `prefilled id ${loaded.reportId}`);
      assert(loaded.reportIdReadonly, "a loaded definition stayed renamable by id");
      assert(loaded.name === "E2E Wizard Activities", `prefilled title ${loaded.name}`);
      assert(loaded.hiddenRevision === String(revision), `prefilled revision ${loaded.hiddenRevision} vs stored ${revision}`);
      assert(loaded.columns.join(",") === "activity_id,name,status", `prefilled columns ${JSON.stringify(loaded.columns)}`);
      assert(loaded.bindings.some((binding) => binding.key === "status" && binding.value === boundStatus), `prefilled bindings ${JSON.stringify(loaded.bindings)}`);
      await page.setInput(`${DIALOG} input[name="reportWizardName"]`, "E2E Wizard Activities Renamed");
      await wizardClick(page, "[data-report-wizard-finish]");
      await page.waitFor(
        `document.querySelector(${JSON.stringify(`${DIALOG} input[name="reportWizardRevision"]`)})?.value === ${JSON.stringify(String(revision + 1))}`,
        `wizard stored revision ${revision + 1}`,
        25000,
      );
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/reports/${wizardReportId}`);
      assert(stored.status === 200 && stored.body.record_revision === revision + 1, `renamed read ${JSON.stringify(stored.body)}`);
      assert(stored.body.name === "E2E Wizard Activities Renamed", `renamed title ${stored.body.name}`);
      assert(stored.body.columns.join(",") === "activity_id,name,status", `renamed columns ${JSON.stringify(stored.body.columns)}`);
      // The rename must not have dropped the filter bound in scenario 05.
      const kept = (stored.body.parameters ?? []).find((entry) => entry.key === "status");
      assert(kept?.default === boundStatus, `bindings after rename ${JSON.stringify(stored.body.parameters)}`);
      await openReports(page);
      const register = await page.evaluate(registerState);
      const row = register.rows.find((item) => item.id === wizardReportId);
      assert(row?.cells[3] === String(revision + 1), `register revision ${JSON.stringify(row?.cells)}`);
      await capture(page, "06-modified-revision");
      return { revision: stored.body.record_revision, name: stored.body.name, binding: kept };
    });

    await scenario("07", "اجرای تعریف ذخیره‌نشده رد می‌شود و چیزی نوشته نمی‌شود", async () => {
      await wizardClick(page, "[data-dialog-cancel]");
      await sleep(400);
      await openWizard(page);
      const unbound = await api(page, "GET", `/api/projects/${PROJECT}/reports`);
      assert(unbound.status === 200, `report list ${unbound.status}`);
      await page.setSelect(`${DIALOG} select[name="reportWizardSubject"]`, "activities");
      await wizardGoto(page, "next");
      await wizardClick(page, '[data-report-wizard-edit="all"]');
      await wizardGoto(page, "next");
      await wizardGoto(page, "next");
      await page.setInput(`${DIALOG} input[name="reportWizardId"]`, `${wizardReportId}-UNSTORED`);
      await page.setInput(`${DIALOG} input[name="reportWizardName"]`, "E2E Wizard Unstored");
      assert((await page.evaluate(wizardState)).runDisabled, "Run looked live for an unstored definition");
      const run = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-report-wizard-run-submit]`)});
        button.disabled = false;
        button.click();
        return true;
      })()`);
      assert(run, "the run submit is missing");
      await sleep(700);
      const state = await page.evaluate(wizardState);
      assert((state.error ?? "").includes("REPORT_NOT_STORED"), `unstored run answer ${state.error}`);
      assert(state.run === null, "an unstored definition produced a run table");
      const after = await api(page, "GET", `/api/projects/${PROJECT}/reports`);
      assert(after.body.reports.every((item) => item.report_id !== `${wizardReportId}-UNSTORED`), "Run stored a definition");
      await capture(page, "07-unstored-run-refused");
      return { error: state.error, reports: after.body.reports.length };
    });

    await scenario("08", "نقش Viewer تعریف نمی‌سازد: پیام مجوز و فهرست بی‌تغییر", async () => {
      await wizardClick(page, "[data-dialog-cancel]");
      await sleep(300);
      await loginAs(page, "Viewer");
      await openWizard(page);
      const state0 = await page.evaluate(wizardState);
      assert(state0.subjects.length > 0 && state0.finishDisabled === false, `viewer wizard ${JSON.stringify({ subjects: state0.subjects, finishDisabled: state0.finishDisabled })}`);
      await page.setSelect(`${DIALOG} select[name="reportWizardSubject"]`, "activities");
      await wizardGoto(page, "next");
      await wizardClick(page, `[data-report-wizard-edit="add"][data-report-wizard-column="activity_id"]`);
      await wizardGoto(page, "next");
      await wizardGoto(page, "next");
      await page.setInput(`${DIALOG} input[name="reportWizardId"]`, deniedReportId);
      await page.setInput(`${DIALOG} input[name="reportWizardName"]`, "Viewer must not write");
      await wizardClick(page, "[data-report-wizard-finish]");
      await page.waitFor(
        `(() => {
          const dialog = document.querySelector(${JSON.stringify(DIALOG)});
          return Boolean(dialog?.querySelector("[data-report-wizard-error]")) && !dialog.querySelector("[data-report-wizard-busy]");
        })()`,
        "wizard refused the viewer write",
        25000,
      );
      const refused = await page.evaluate(wizardState);
      assert((refused.error ?? "").includes("REPORT_PERMISSION_DENIED"), `viewer answer ${refused.error}`);
      await wizardClick(page, "[data-dialog-cancel]");
      await openReports(page);
      const register = await page.evaluate(registerState);
      assert(register.rows.every((item) => item.id !== deniedReportId), `viewer report stored ${JSON.stringify(register.rows)}`);
      const read = await api(page, "GET", `/api/projects/${PROJECT}/reports/${deniedReportId}`);
      assert(read.status === 404 && read.body.code === "REPORT_NOT_FOUND", `denied report read ${JSON.stringify(read)}`);
      await capture(page, "08-viewer-write-denied");
      return { error: refused.error, rows: register.rows.length };
    });

    await scenario("09", "جادوگر در 1280×720 فارسی راست‌به‌چپ و بدون سرریز باز می‌شود", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await loginAs(page, "Planner");
      await setLanguage(page, "fa");
      await openWizard(page);
      const state = await page.evaluate(wizardState);
      assert(state.heading === "جادوگر گزارش", `Persian heading ${state.heading}`);
      assert(state.error === null, `wizard error ${state.error}`);
      const layout = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(DIALOG)});
        const bounds = dialog?.getBoundingClientRect();
        return {
          direction: getComputedStyle(dialog?.querySelector("form") ?? document.body).direction,
          width: bounds?.width ?? 0,
          right: bounds?.right ?? 0,
          bottom: bounds?.bottom ?? 0,
          innerWidth,
          innerHeight,
          openRows: dialog?.querySelectorAll('[data-report-wizard-panel]:not([hidden]) li').length ?? 0,
          help: Boolean(dialog?.querySelector("[data-dialog-help]")),
          text: dialog?.textContent ?? "",
        };
      })()`);
      assert(layout.direction === "rtl", `dialog direction ${layout.direction}`);
      assert(layout.width > 0 && layout.right <= layout.innerWidth + 1, `dialog overflows horizontally ${JSON.stringify(layout)}`);
      assert(layout.bottom <= layout.innerHeight + 1, `dialog overflows vertically ${JSON.stringify(layout.bottom)}`);
      assert(layout.help, "the dialog lost its Help button");
      assert(!/Oracle|Primavera/i.test(layout.text), "the wizard leaks external product branding");
      await capture(page, "09-wizard-1280x720-fa");
      return { heading: state.heading, direction: layout.direction, width: Math.round(layout.width) };
    });

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } catch (error) {
    // A fatal has to reach the list the stamp scores. Without this clause the artifact of a run that threw
    // outside a recorded leg carries `status: passed`, because the legs that did run all passed and the
    // teardown serialises on its way out - the round-7 shape HS-007 booked for `edit-replace-v26`, where the
    // fatal was written onto the report instead of into the scenario list.
    const fatal = String(error && error.stack ? error.stack : error);
    report.fatal = fatal;
    record("fatal", "the walk threw outside its recorded legs", "fail", { error: fatal });
    throw error;
  } finally {
    const cleanup = await finalCleanup(page).catch((error) => ({ error: String(error) }));
    report.cleanup = cleanup;
    // Released before anything is serialised, and only after the cleanup: those DELETE calls are the
    // witness talking to the preview it booted. A write that threw between these two lines used to
    // leave the runner holding the port, which is the ordering line 5's guard refuses a seventh of.
    if (witness?.stop) await witness.stop();
    report.finishedAt = new Date().toISOString();
    // The gate reads `status`. Without the stamp the artifact of a run where every scenario passed
    // is indistinguishable from a run that never reached this line, which is how both files were
    // booked as `status_absent` rather than as witnessed.
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "report-wizard-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "report-wizard-v26.json"), JSON.stringify(report, null, 2));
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

/** Leaves no wizard definition behind in the preview repository. */
async function finalCleanup(page) {
  const removed = [];
  for (const id of [wizardReportId]) {
    const read = await api(page, "GET", `/api/projects/${PROJECT}/reports/${id}`);
    if (read.status !== 200) {
      removed.push({ id, status: read.status });
      continue;
    }
    const deleted = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/${id}`, {
      expected_revision: read.body.record_revision,
    });
    removed.push({ id, status: deleted.status, code: deleted.body?.code ?? null, revision: read.body.record_revision });
  }
  return { removed };
}

main().catch(async (error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  // The teardown inside main releases what it booted. This clause covers the paths that never reach it - a boot
  // that throws on an unhealthy health check, or a Chrome that will not start - so a failed run cannot leave the
  // runner holding the port. On the walked path the runtime is already stopped and a second stop is a no-op.
  if (witness?.stop) await witness.stop().catch(() => {});
  process.exit(1);
});
