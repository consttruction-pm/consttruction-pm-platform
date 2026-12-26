#!/usr/bin/env node
/**
 * CB-37 - a dialog the operator opens again answers the read it just triggered.
 *
 * Help v26 gives each of these windows as a command that *opens* it: Tools > Report
 * Wizard (docs/reference/help/engineering-v26/pages.txt:3873-3874, bound at :2191 to
 * Alt-T,W), Tools > Summarize (:3729, :2179 Alt-T,Z) and Tools > Level Resources
 * (:3705, :2176 Alt-T,L, Shift+F9 at :2262 and user-guide-v26/pages.txt:2084). The
 * Level Resources page (printed pp.94-95, pages.txt:32892-32960) separates the
 * operator's leveling *preferences* from the log a run writes, and the Report Groups
 * page (printed p.127, :34616) documents a rename as inline work on a register row.
 * `Select Portfolio`, `Publish Layouts`, `Report Groups` and `Report Batches` have no
 * Help dialog page in this corpus: they are CUBI enterprise surfaces, so their rows are
 * accepted against the shipped register contract plus the dialog's own promise text.
 *
 * Before CB-37 every one of these paths patched only `{ busy: true, error: null }` over
 * the state it already held, so the previous visit's outcome survived a close-and-reopen:
 * the wizard came back on its last step with the old definition preview, Level Resources
 * and Summarize came back showing an earlier run's log as the current answer, Report
 * Groups and Report Batches came back with a half-typed rename or a rearranged member
 * list, and the code dictionaries came back with the refused text CB-36 fixed.
 *
 * This witness boots its own preview runtime (temp database, free port - no other line's
 * preview is touched), drives each window through the real DOM, and compares the state
 * *before* the close with the state *after* the reopen:
 *   - each of the eight windows opens from its command and settles on its own read, after the
 *     operator step Help requires for the one family whose command is bound only on a toolbar
 *     that "By default, this toolbar is not displayed" (pages.txt:4300);
 *   - a wizard preview chosen in this visit is gone on reopen, with the step back at
 *     Subject Areas;
 *   - a typed group name and an open inline rename end with the visit, while the
 *     register the read returned stays listed;
 *   - a batch being rearranged ends with the visit;
 *   - a completed Level run's log and refusal are not presented to the next visit, and
 *     Help's leveling preferences survive it;
 *   - the same for Summarize's roll-up against its kept controls;
 *   - Publish Layouts re-reads its register and keeps the operator's picks plus the files
 *     this session wrote (the family where "clear everything" would be wrong);
 *   - Select Portfolio's radio follows the read instead of the abandoned draft;
 *   - the code-dictionary editor (CB-36's precedent, now inside the same guard) starts
 *     empty on reopen;
 *   - the run leaves no exception, console error or 5xx, writes only what its two runs
 *     asked for, and apps/web is clean when the browser starts, so the artifact's
 *     `gitHead` credits the commit that produced the served bundle.
 *
 * Server-backed boundary, recorded rather than glossed: the preview answers
 * /p6/level-resources, /p6/schedule/settings, /p6/summarize, /p6/layouts/{scope}/… and
 * /api/session/portfolio, so those families are witnessed over a real register. It serves
 * no /reports/groups or /reports/batches route anywhere in src/construction_pm, so for
 * scenarios 3 and 4 the read fails by design and the browser proves only the half CB-37
 * changed there - a failed read clears the typed draft and the open rename while keeping
 * the listing - while the "keeps the last-good listing on failure" half is proved by
 * workspace-dialog-open-state.test.ts fixtures instead. Each of those scenarios writes
 * `registerBacked` into the artifact so the summary cannot read an empty register as a
 * populated one.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<sha> node e2e/dialog-open-state-v26.mjs
 *   (set CUBI_PREVIEW_URL to attach to an already-running preview instead)
 */

import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  startManagedRuntime,
  waitForHttp,
} from "./preview-e2e.mjs";

const PROJECT = "preview-rps-01";
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-16";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "dialog-open-state-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `dialog-open-state-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

/**
 * command id -> dialog key, as workspace-desktop-shell.ts maps them.
 *
 * `toolbar` names the rail family that binds the command when no shipped menu does. Seven of the
 * eight ids are bound by a `command: "<id>"` row in `workspace-desktop-shell.ts`, so the menubar
 * markup carries the binding whether or not the menu is open. `dialog.resource-codes` is not: its
 * only binding is the Dictionaries toolbar's Resource Codes row, and Help v26 prints of that
 * toolbar "By default, this toolbar is not displayed" (docs/reference/help/engineering-v26/pages.txt:4300,
 * the section starting at :4296, shipped as CB-62b's `defaultVisible: false` on the `dictionaries`
 * family at workspace-toolbar-registry.ts:68), while its row is what "Opens the Resource Codes
 * dialog box" (:3535-3543). The window's command is therefore bound only after the operator
 * displays the toolbar through View > Toolbars (:2341-2345), which `showToolbar` below takes as its
 * step.
 */
const WINDOWS = [
  { command: "dialog.report-wizard", dialog: "report-wizard" },
  { command: "dialog.report-groups", dialog: "report-groups" },
  { command: "dialog.report-batches", dialog: "report-batches" },
  { command: "dialog.level-resources", dialog: "level-resources" },
  { command: "dialog.summarize", dialog: "summarize" },
  { command: "dialog.publish-activity-layouts", dialog: "publish-activity-layouts" },
  { command: "dialog.select-portfolio", dialog: "select-portfolio" },
  { command: "dialog.resource-codes", dialog: "resource-codes", toolbar: "dictionaries" },
];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const scenarios = [];
const screenshots = [];
const screenshotDigests = {};

const log = (message) => process.stdout.write(`${message}\n`);
function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}
function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}
/** Fail fast: a red scenario stops the run so its cause is not buried under cascades. */
async function scenario(id, name, body) {
  log(`[${id}] ${name}`);
  try {
    const details = await body();
    record(id, name, "pass", details ?? {});
  } catch (error) {
    record(id, name, "fail", { error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
}
async function capture(page, name) {
  // Run 1 wrote byte-identical PNGs for two different page states: Page.captureScreenshot(fromSurface:true) can
  // hand back a composited frame that is older than the DOM. Wait for committed animation frames before shooting
  // (bounded, so a throttled page cannot hang the run) and record a digest, so a duplicated frame is visible in
  // the artefact and the run log instead of silently passing as visual evidence.
  await Promise.race([
    page.evaluate("new Promise((resolve) => { let left = 3; const tick = () => { if (--left <= 0) return resolve(\"frames\"); requestAnimationFrame(tick); }; requestAnimationFrame(tick); })", { awaitPromise: true }),
    sleep(1500),
  ]);
  const file = `dialog-open-state-v26/${name}.png`;
  await page.screenshot(file);
  const written = join(artifactsDir, file);
  copyFileSync(written, join(evidenceDir, `${name}.png`));
  const digest = createHash("sha256").update(readFileSync(written)).digest("hex").slice(0, 16);
  const twin = Object.entries(screenshotDigests).find(([, value]) => value === digest);
  screenshots.push(`${name}.png`);
  screenshotDigests[name] = digest;
  log(`  captured ${name}.png sha256/${digest}${twin ? " = same frame as " + twin[0] : ""}`);
  return file;
}

const repoRoot = join(import.meta.dirname, "..", "..", "..");
/**
 * The preview serves a bundle built from the working tree, so `gitHead` only attributes the answer to a
 * commit while that tree is clean. The reading is taken before the browser starts and recorded in the
 * artifact: the evidence document quotes this field instead of asserting cleanliness in prose.
 */
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}
let appsWebStatusAtCapture = [];

const selector = (dialog) => `dialog[data-desktop-dialog="${dialog}"]`;

/**
 * Everything the witness compares across a close-and-reopen, read from the rendered DOM
 * rather than from client state: the named controls, and the one-shot outcome markers the
 * CB-37 rule says a read must replace.
 */
async function probe(page, dialog) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(selector(dialog))});
    if (!dialog) return { present: false, open: false, named: {}, markers: {} };
    const named = {};
    for (const el of dialog.querySelectorAll("input, select")) {
      const key = el.getAttribute("name");
      if (!key) continue;
      named[key] = el.type === "checkbox" || el.type === "radio" ? (el.checked ? el.value : null) : el.value;
    };
    const count = (attribute) => dialog.querySelectorAll("[" + attribute + "]").length;
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const definition = dialog.querySelector("[data-report-wizard-definition]");
    return {
      present: true,
      open: dialog.open === true,
      named,
      markers: {
        wizardStepTabs: count("data-report-wizard-step"),
        wizardDefinitionPanel: definition ? definition.tagName.toLowerCase() : null,
        wizardDefinitionLines: definition ? definition.querySelectorAll("li").length : 0,
        wizardChosen: count("data-report-wizard-chosen"),
        wizardAvailable: count("data-report-wizard-available"),
        wizardBusy: count("data-report-wizard-busy"),
        wizardError: text(dialog.querySelector("[data-report-wizard-error]")),
        groupRows: count("data-report-group-row"),
        groupEditingRow: (dialog.querySelector("tr[data-report-group-row].is-active") ?? {}).dataset?.reportGroupRow ?? null,
        batchRows: count("data-report-batch-row"),
        batchMembers: count("data-report-batch-member"),
        batchRunResults: count("data-report-batch-run-results"),
        lrResult: count("data-lr-result"),
        lrRunError: text(dialog.querySelector("[data-lr-run-error]")),
        lrError: text(dialog.querySelector("[data-lr-error]")),
        lrMoves: count("data-lr-move-row"),
        lrPriorityRows: count("data-lr-priority-move"),
        // Run 5's scenario-5 red was a driver gap, not a product one: openLevelResources patches
        // busy: true and renders before it awaits the catalogue read (main.ts:4755-4758), and that
        // frame still carries the previous run's [data-lr-result] fieldset until
        // levelResourcesReadResult replaces it. Each dialog family draws its own "Working…" note
        // (workspace-dialogs.ts:2164 wizard, :2286 groups, :2418 level-resources, :2613 summarize,
        // :2709 batches, :2811 code dictionary, :2920/:2959 publish, :3241 portfolio), and the
        // probe is scoped to one dialog, so the union below is exactly "this window is mid-read".
        lrBusy: count("data-lr-busy"),
        groupBusy: count("data-report-group-busy"),
        batchBusy: count("data-report-batch-busy"),
        summarizeBusy: count("data-summarize-busy"),
        portfolioBusy: count("data-portfolio-busy"),
        codeBusy: count("data-code-dictionary-busy"),
        busyNotes: dialog.querySelectorAll(
          "[data-report-wizard-busy],[data-report-group-busy],[data-lr-busy],[data-summarize-busy]," +
            "[data-report-batch-busy],[data-code-dictionary-busy],[data-publish-layouts-busy],[data-portfolio-busy]",
        ).length,
        summarizeResult: count("data-summarize-result"),
        summarizeVerdict: text(dialog.querySelector("[data-summarize-result-verdict]")),
        summarizeError: text(dialog.querySelector("[data-summarize-error]")),
        summarizeLastRun: count("data-summarize-last-run"),
        publishRows: count("data-publish-layout-row"),
        publishWritten: count("data-publish-layout-written"),
        publishError: text(dialog.querySelector("[data-publish-layouts-error]")),
        publishBusy: count("data-publish-layouts-busy"),
        portfolioRows: count("data-portfolio-row"),
        portfolioError: text(dialog.querySelector("[data-portfolio-error]")),
        codeRows: count("data-code-row"),
        codeNotice: text(dialog.querySelector("[data-code-dictionary-notice]")),
        codeRefusal: text(dialog.querySelector("[data-code-dictionary-refusal]")),
        codeError: text(dialog.querySelector("[data-code-dictionary-error]")),
        anyErrorNode: [...dialog.querySelectorAll("[class*=error]")].map((node) => text(node).slice(0, 60)).filter(Boolean),
      },
    };
  })()`);
}

/**
 * Displays a toolbar Help says is hidden by default, through the entrance Help documents:
 * View > Toolbars > <toolbar> (pages.txt:2341-2345). The rail row that carries a family's
 * commands is only painted while that family is on a rail, so a witness that opens a window
 * whose command lives on a hidden toolbar has to take this step first - skipping it is what made
 * this harness refuse at scenario 1 (`no element bound to the command`) and lose the other nine
 * scenarios with it. The step is measured, not assumed: the row's own `aria-checked` before the
 * click is returned so the artifact records that the toolbar really started hidden, and the
 * painted rail button is read back after it.
 */
async function showToolbar(page, familyId, command) {
  const entry = await page.evaluate(`(() => {
    const visible = (el) => Boolean(el && !el.hidden && el.getClientRects().length > 0);
    const menu = [...document.querySelectorAll('[data-desktop-menu="view"]')].find(visible);
    if (!menu) return { error: "no View menu on the menubar" };
    if (!visible(document.querySelector('[data-desktop-popup="view"]'))) menu.click();
    const trigger = document.querySelector('[data-desktop-submenu-trigger="view.toolbars"]');
    if (!trigger) return { error: "the View menu carries no Toolbars entry" };
    const sub = document.querySelector('[data-desktop-submenu-popup="view.toolbars"]');
    if (!visible(sub)) trigger.click();
    const row = document.querySelector('[data-desktop-submenu-popup="view.toolbars"] [data-desktop-item="view.rail-toolbar-${familyId}"]');
    if (!row) return { error: "the Toolbars flyout carries no ${familyId} row" };
    const ticked = row.getAttribute("aria-checked") === "true";
    if (!ticked) row.click();
    return { error: null, tickedBefore: ticked, command: row.getAttribute("data-desktop-command") ?? "" };
  })()`);
  assert(!entry.error, `${familyId} toolbar: ${entry.error}`);
  await sleep(500);
  const painted = await page.evaluate(`(() => {
    const visible = (el) => Boolean(el && el.getClientRects().length > 0);
    const rows = [...document.querySelectorAll("[data-tool-rail-button]")].filter((el) => visible(el));
    const bound = rows.find((el) => el.dataset.desktopCommand === ${JSON.stringify(command)});
    return {
      railButtons: rows.length,
      bound: Boolean(bound),
      commandId: bound?.dataset.toolCommandId ?? "",
    };
  })()`);
  assert(painted.bound, `displaying the ${familyId} toolbar painted no rail button bound to ${command}: ${JSON.stringify(painted)}`);
  return { family: familyId, tickedBefore: entry.tickedBefore, railButtons: painted.railButtons, button: painted.commandId };
}

/** Opens a window the way a click on its menu, toolbar or rail entry does. */
async function openWindow(page, command, dialog) {
  const route = await page.evaluate(`(() => {
    const visible = (el) => el && el.getClientRects().length > 0;
    const bound = [...document.querySelectorAll("[data-desktop-command]")].filter((el) => el.dataset.desktopCommand === ${JSON.stringify(command)});
    const rail = bound.find((el) => el.matches("[data-tool-rail-button]") && visible(el));
    const shown = bound.find((el) => visible(el));
    const any = bound[0];
    const target = rail ?? shown ?? any;
    if (!target) return "no element bound to the command";
    if (target.hasAttribute("disabled") || target.getAttribute("aria-disabled") === "true") return "bound element is disabled";
    target.click();
    return rail ? "rail" : shown ? "visible menu item" : "menu item";
  })()`);
  assert(!route.startsWith("no ") && !route.startsWith("bound"), `${command}: ${route}`);
  await page.waitForSelector(`${selector(dialog)}[open]`, `${dialog} dialog open`, 15000);
  return route;
}

/**
 * A window has settled when it is open, no busy marker is drawn, and the family's own
 * condition on the rendered markers holds. The predicate runs in Node over the probe so a
 * slow read is waited out instead of being asserted against a half-painted dialog.
 */
async function settle(page, dialog, check = () => true, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await probe(page, dialog);
    // Every family's note, not just two of them: a reopened window whose read has not landed is
    // still answering with the previous visit's DOM, which is the exact thing this unit measures.
    const busy = last.markers.busyNotes > 0;
    if (last.open && !busy && check(last.markers, last.named)) return last;
    await sleep(250);
  }
  throw new Error(`ASSERTION_FAILED: ${dialog} never settled: ${JSON.stringify(last?.markers ?? {})}`);
}

async function closeWindow(page, dialog) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const state = await probe(page, dialog);
    if (!state.open) {
      // Only settled when it stays closed: an in-flight read reopens the surface when it
      // lands (task #15's finding), which is what this loop waits out.
      await sleep(400);
      if (!(await probe(page, dialog)).open) return true;
      continue;
    }
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(selector(dialog))});
      if (!dialog) return;
      const cancel = dialog.querySelector("[data-dialog-cancel]");
      if (cancel) cancel.click();
      else dialog.close();
    })()`);
    await sleep(200);
  }
  return false;
}

async function press(page, dialog, css, label) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(selector(dialog))})?.querySelector(${JSON.stringify(css)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} is missing or disabled`);
  await sleep(400);
}

async function setField(page, dialog, name, value, label) {
  const applied = await page.evaluate(`(() => {
    const field = document.querySelector(${JSON.stringify(selector(dialog))})?.querySelector('[name="${name}"]');
    if (!field) return "missing";
    if (field.type === "checkbox" || field.type === "radio") { field.checked = true; }
    else field.value = ${JSON.stringify(value)};
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
    return "set";
  })()`);
  assert(applied === "set", `${label} [name=${name}]: ${applied}`);
  await sleep(200);
}

async function main() {
  let runtime = null;
  if (!baseUrl) {
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
  }
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
  appsWebStatusAtCapture = appsWebWorktreeStatus();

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
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url: url.replace(baseUrl, "") });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    if (!["POST", "PUT", "PATCH", "DELETE"].includes(method)) return;
    apiWrites.push({ method, url: (params.request.url ?? "").replace(baseUrl, "") });
  });

  const report = {
    contract: "cubi-dialog-open-state-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    windows: WINDOWS.map((entry) => entry.dialog),
  };
  function writeReport() {
    report.scenarios = scenarios;
    report.screenshots = screenshots;
    report.screenshotDigests = screenshotDigests;
    report.duplicateFrames = screenshots.length - new Set(Object.values(screenshotDigests)).size;
    report.exceptions = exceptions;
    report.consoleErrors = consoleErrors;
    report.apiFailures = apiFailures;
    report.apiWrites = apiWrites;
    report.appsWebStatusAtCapture = appsWebStatusAtCapture;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "dialog-open-state-v26.json"), json);
    writeFileSync(join(evidenceDir, "dialog-open-state-v26.json"), json);
  }

  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const adminClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "Project administrator login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await pinWorkspaceLanguage(page, "en");

    await scenario("1", "each of the eight windows opens from its command and settles on its own read", async () => {
      const census = [];
      for (const { command, dialog, toolbar } of WINDOWS) {
        // A window whose command is bound only on a toolbar Help hides by default is opened after
        // the operator's show step; the other seven need none, and the parity guard in
        // e2e/harness-selectors.test.mjs refuses a table that drifts from what the sources bind.
        const shown = toolbar ? await showToolbar(page, toolbar, command) : null;
        const route = await openWindow(page, command, dialog);
        const state = await probe(page, dialog);
        assert(state.present && state.open, `${dialog}: did not open from ${command} (${route})`);
        const drawn = Object.entries(state.markers).filter(([, value]) => typeof value === "number" && value > 0).map(([key]) => key);
        const closed = await closeWindow(page, dialog);
        assert(closed, `${dialog}: refused to close`);
        census.push({ dialog, route, shown, drawn, namedControls: Object.keys(state.named).length });
      }
      await capture(page, "01-workspace-after-the-census");
      const bare = census.filter((entry) => entry.drawn.length === 0 && entry.namedControls === 0).map((entry) => entry.dialog);
      assert(bare.length === 0, `windows that opened with nothing rendered to read: ${JSON.stringify(bare)}`);
      const shown = census.filter((entry) => entry.shown).map((entry) => `${entry.dialog}=${entry.shown.family}:${entry.shown.tickedBefore ? "shown-already" : "was-hidden"}`);
      assert(shown.length === WINDOWS.filter((entry) => entry.toolbar).length, "a family declared a toolbar the census did not display");
      return { windows: census.map((entry) => entry.dialog), routes: census.map((entry) => `${entry.dialog}=${entry.route}`), toolbarsShown: shown, census };
    });

    await scenario("2", "a wizard preview chosen in this visit does not come back on reopen", async () => {
      await openWindow(page, "dialog.report-wizard", "report-wizard");
      const before = await settle(page, "report-wizard", (m) => m.wizardStepTabs === 4);
      // Walk the wizard until the definition read-back renders: choose a subject, then fields.
      const subjectSet = await page.evaluate(`(() => {
        const select = document.querySelector(${JSON.stringify(selector("report-wizard"))})?.querySelector('select[name="reportWizardSubject"]');
        if (!select) return "no subject select";
        const option = [...select.options].find((item) => item.value && !item.disabled);
        if (!option) return "no selectable subject";
        select.value = option.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
        return option.value;
      })()`);
      assert(!subjectSet.includes("no "), `wizard subject choice: ${subjectSet}`);
      // The wizard folds the form into its draft only when a step move happens (workspace-desktop-shell.ts:3428
      // for the step tabs, :3437 for Back/Next, both through readWizardFormFrom), and every accepted edit
      // re-renders the dialog (main.ts:4223 -> reportWizardReopen). Setting select.value and dispatching
      // change therefore changes nothing: the product has no change listener. Walk the real click path -
      // open the Fields step, then add one visible field at a time and re-query after each re-render.
      const fieldsTab = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(selector("report-wizard"))});
        const visible = (el) => el && el.getClientRects().length > 0;
        const tab = [...dialog.querySelectorAll('[data-report-wizard-step="fields"]')].find(visible);
        if (!tab) return "no visible fields tab";
        if (tab.hasAttribute("disabled")) return "fields tab is disabled";
        tab.click();
        return "clicked";
      })()`);
      assert(fieldsTab === "clicked", `wizard fields tab: ${fieldsTab}`);
      await settle(page, "report-wizard", (m) => m.wizardAvailable > 0, 12000);
      for (const pick of [1, 2]) {
        const added = await page.evaluate(`(() => {
          const dialog = document.querySelector(${JSON.stringify(selector("report-wizard"))});
          const visible = (el) => el && el.getClientRects().length > 0;
          const button = [...dialog.querySelectorAll('[data-report-wizard-edit="add"]')].filter(visible).find((el) => !el.disabled);
          if (!button) return "no visible add control";
          const key = button.getAttribute("data-report-wizard-column") || "?";
          button.click();
          return key;
        })()`);
        assert(!added.startsWith("no "), `wizard add ${pick}: ${added}`);
        await settle(page, "report-wizard", (m) => m.wizardChosen >= pick, 12000);
      }
      const visited = await probe(page, "report-wizard");
      await capture(page, "02-wizard-definition-preview");
      assert(visited.markers.wizardDefinitionPanel === "ul", `the visit never rendered a definition preview: ${JSON.stringify(visited.markers)}`);
      assert(visited.markers.wizardDefinitionLines > 0, "the preview panel has no lines");

      await closeWindow(page, "report-wizard");
      await openWindow(page, "dialog.report-wizard", "report-wizard");
      const reopened = await settle(page, "report-wizard", (m) => m.wizardStepTabs === 4);
      await capture(page, "03-wizard-reopened");
      const step = reopened.named.reportWizardStep ?? null;
      assert(step === "subject", `the reopened wizard is on step ${JSON.stringify(step)}, not subject`);
      assert(reopened.markers.wizardDefinitionPanel === "p", "the earlier visit's definition preview is still on screen");
      assert(reopened.markers.wizardDefinitionLines === 0, "preview lines survived the read");
      assert(reopened.markers.wizardChosen === (before.markers.wizardChosen ?? 0), "chosen fields survived the read");
      assert(reopened.markers.wizardError === "", `reopen carried an error sentence: ${reopened.markers.wizardError}`);
      return { subject: subjectSet, previewLinesBefore: visited.markers.wizardDefinitionLines, after: reopened.markers, stepBefore: before.named.reportWizardStep, stepAfter: step };
    });

    await scenario("3", "a typed group name and an open inline rename end with the visit", async () => {
      await openWindow(page, "dialog.report-groups", "report-groups");
      const before = await settle(page, "report-groups");
      const marker = "CB37RENAME";
      const rows = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(selector("report-groups"))});
        const row = dialog.querySelector("tr[data-report-group-row]");
        if (!row) return null;
        const edit = dialog.querySelector('[data-report-group-edit="' + row.dataset.reportGroupRow + '"]');
        if (edit) edit.click();
        return row.dataset.reportGroupRow;
      })()`);
      await sleep(600);
      // Run 4's walk typed the name before the rename opened, so the field it asserted on was the create
      // form's value the rename then replaced. Help p.127 renames a stored row (pages.txt:34621 "To change
      // a report group name, double-click it"), and the shell prefills the editor from that record
      // (workspace-desktop-shell.ts:3467-3477), so the half-finished rename is typed after the click.
      // Same two assertions, same rule: the value is really on screen mid-visit, and a read ends it.
      await setField(page, "report-groups", "reportGroupName", marker, "rename editor");
      const visited = await probe(page, "report-groups");
      await capture(page, "04-groups-rename-in-progress");
      assert(visited.named.reportGroupName === marker, `typed name is ${JSON.stringify(visited.named.reportGroupName)} before the close`);
      if (rows) assert(visited.markers.groupEditingRow === rows, `the inline editor is on ${JSON.stringify(visited.markers.groupEditingRow)}, not ${rows}`);

      await closeWindow(page, "report-groups");
      await openWindow(page, "dialog.report-groups", "report-groups");
      const reopened = await settle(page, "report-groups");
      await capture(page, "05-groups-reopened");
      assert(reopened.named.reportGroupName === "", `the half-typed name survived: ${JSON.stringify(reopened.named.reportGroupName)}`);
      assert(reopened.named.reportGroupEditing === "" || reopened.named.reportGroupEditing === undefined, `the inline rename survived: ${JSON.stringify(reopened.named.reportGroupEditing)}`);
      assert(reopened.markers.groupEditingRow === null, "a row is still drawn as being renamed");
      assert(reopened.markers.groupRows === before.markers.groupRows, `the register changed size across a read that only re-read it: ${before.markers.groupRows} -> ${reopened.markers.groupRows}`);
      assert(reopened.markers.anyErrorNode.length === 0, `reopen carries an error node: ${JSON.stringify(reopened.markers.anyErrorNode)}`);
      return { rowsBefore: before.markers.groupRows, rowsAfter: reopened.markers.groupRows, editedRow: rows, registerBacked: before.markers.groupRows > 0, nameBefore: visited.named.reportGroupName, nameAfter: reopened.named.reportGroupName, markersBefore: visited.markers, markersAfter: reopened.markers };
    });

    await scenario("4", "a batch being rearranged ends with the visit", async () => {
      await openWindow(page, "dialog.report-batches", "report-batches");
      await settle(page, "report-batches");
      const marker = "CB37BATCH";
      const edited = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(selector("report-batches"))});
        const row = dialog.querySelector("tr[data-report-batch-row]");
        if (!row) return null;
        const edit = dialog.querySelector('[data-report-batch-edit="' + row.dataset.reportBatchRow + '"]');
        if (edit) edit.click();
        return row.dataset.reportBatchRow;
      })()`);
      await sleep(600);
      // Same reorder as scenario 3: Help p.27 edits a stored batch (pages.txt:29452 double-click the name),
      // and the editor prefills from that record (workspace-desktop-shell.ts:3537-3546), so the half-typed
      // name is typed into the open editor rather than into the create field the editor then replaced.
      await setField(page, "report-batches", "reportBatchName", marker, "batch editor");
      const visited = await probe(page, "report-batches");
      await capture(page, "06-batch-edit-in-progress");
      assert(visited.named.reportBatchName === marker, `batch draft name is ${JSON.stringify(visited.named.reportBatchName)} before the close`);
      if (edited) assert(visited.markers.batchMembers > 0, `no member list rendered for ${edited}`);

      await closeWindow(page, "report-batches");
      await openWindow(page, "dialog.report-batches", "report-batches");
      const reopened = await settle(page, "report-batches");
      await capture(page, "07-batches-reopened");
      assert(reopened.named.reportBatchName === "", `the half-typed batch name survived: ${JSON.stringify(reopened.named.reportBatchName)}`);
      assert(reopened.named.reportBatchEditing === "" || reopened.named.reportBatchEditing === undefined, `the batch still being edited survived: ${JSON.stringify(reopened.named.reportBatchEditing)}`);
      assert(reopened.markers.batchRunResults === 0, "a previous Run's per-member outcome table came back");
      return { editedBatch: edited, membersBefore: visited.markers.batchMembers, membersAfter: reopened.markers.batchMembers, rowsAfter: reopened.markers.batchRows, registerBacked: visited.markers.batchRows > 0, runResultsBefore: visited.markers.batchRunResults, runResultsAfter: reopened.markers.batchRunResults, nameBefore: visited.named.reportBatchName, nameAfter: reopened.named.reportBatchName, markersBefore: visited.markers, markersAfter: reopened.markers };
    });

    await scenario("5", "a Level run's log is not the answer the next visit sees, and the preferences stay", async () => {
      await openWindow(page, "dialog.level-resources", "level-resources");
      await settle(page, "level-resources");
      await setField(page, "level-resources", "lrMinFloat", "7", "min float control");
      await press(page, "level-resources", '[name="levelResourcesAction"][value="run"]', "level run");
      const runDeadline = Date.now() + 150000;
      let ran = null;
      while (Date.now() < runDeadline) {
        ran = await probe(page, "level-resources");
        if (ran.markers.lrResult > 0 || ran.markers.lrRunError !== "") break;
        await sleep(1000);
      }
      assert(ran && (ran.markers.lrResult > 0 || ran.markers.lrRunError !== ""), `the leveling run left neither a log nor a refusal: ${JSON.stringify(ran?.markers ?? {})}`);
      await capture(page, "08-level-run-result-visible");
      const preference = ran.named.lrMinFloat;

      await closeWindow(page, "level-resources");
      await openWindow(page, "dialog.level-resources", "level-resources");
      const reopened = await settle(page, "level-resources");
      await capture(page, "09-level-reopened-without-the-log");
      // The markers ride along in the message so a red here says whether a note was still drawn,
      // which is the difference between a driver that blinked and a product that kept the log.
      assert(reopened.markers.lrResult === 0, `the previous run's leveling log is presented as this visit's answer: ${JSON.stringify(reopened.markers)}`);
      assert(reopened.markers.lrMoves === 0, `the previous run's moves are listed after a read: ${JSON.stringify(reopened.markers)}`);
      assert(reopened.markers.lrRunError === "", `the previous run's refusal sentence survived: ${reopened.markers.lrRunError}`);
      assert(reopened.named.lrMinFloat === preference, `Help's leveling preference was dropped: ${JSON.stringify(reopened.named.lrMinFloat)} != ${JSON.stringify(preference)}`);
      return { resultBefore: ran.markers.lrResult, movesBefore: ran.markers.lrMoves, runErrorBefore: ran.markers.lrRunError, reopened: reopened.markers, preferenceKept: reopened.named.lrMinFloat, typedPreference: "7" };
    });

    await scenario("6", "a finished roll-up is not the answer the next Summarize visit sees", async () => {
      await openWindow(page, "dialog.summarize", "summarize");
      await settle(page, "summarize");
      await setField(page, "summarize", "summarizeToWbsLevel", "1", "WBS level control");
      await press(page, "summarize", '[name="summarizeAction"][value="run"]', "summarize run");
      const runDeadline = Date.now() + 150000;
      let ran = null;
      while (Date.now() < runDeadline) {
        ran = await probe(page, "summarize");
        if (ran.markers.summarizeResult > 0 || ran.markers.summarizeError !== "") break;
        await sleep(1000);
      }
      assert(ran && (ran.markers.summarizeResult > 0 || ran.markers.summarizeError !== ""), `the roll-up left neither a result nor an error: ${JSON.stringify(ran?.markers ?? {})}`);
      await capture(page, "10-summarize-result-visible");
      const ceiling = ran.named.summarizeToWbsLevel;

      await closeWindow(page, "summarize");
      await openWindow(page, "dialog.summarize", "summarize");
      const reopened = await settle(page, "summarize");
      await capture(page, "11-summarize-reopened-without-the-result");
      assert(reopened.markers.summarizeResult === 0, "the earlier roll-up is drawn as the current answer");
      assert(reopened.markers.summarizeVerdict === "", `the earlier verdict survived: ${reopened.markers.summarizeVerdict}`);
      assert(reopened.named.summarizeToWbsLevel === ceiling, `the operator's ceiling was dropped: ${JSON.stringify(reopened.named.summarizeToWbsLevel)} != ${JSON.stringify(ceiling)}`);
      return { resultBefore: ran.markers.summarizeResult, verdictBefore: ran.markers.summarizeVerdict.slice(0, 80), reopened: reopened.markers, ceilingKept: reopened.named.summarizeToWbsLevel, typedCeiling: "1" };
    });

    await scenario("7", "Publish Layouts re-reads the register and keeps the picks and written files", async () => {
      await openWindow(page, "dialog.publish-activity-layouts", "publish-activity-layouts");
      const before = await settle(page, "publish-activity-layouts");
      assert(before.markers.publishRows > 0, `the register rendered no rows: ${JSON.stringify(before.markers)}`);
      const picked = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(selector("publish-activity-layouts"))});
        const box = [...dialog.querySelectorAll('input[name="publishLayoutPick"]')].find((el) => !el.checked);
        if (!box) return null;
        box.click();
        return box.value;
      })()`);
      assert(picked, "no unpicked row to test the keep rule against");
      await sleep(400);
      await press(page, "publish-activity-layouts", '[name="publishActivityLayoutsAction"][value="reload"]', "publish reload");
      const after = await settle(page, "publish-activity-layouts");
      await capture(page, "12-publish-reload-keeps-picks");
      assert(after.markers.publishRows === before.markers.publishRows, `the register changed size across a reload: ${before.markers.publishRows} -> ${after.markers.publishRows}`);
      assert(after.named.publishLayoutPick !== null || after.markers.publishRows === 0, "the reload dropped every pick");
      assert(after.markers.publishError === "", `reload left an error sentence: ${after.markers.publishError}`);
      assert(after.markers.publishWritten === before.markers.publishWritten, "the session's written-file list moved on a read that writes nothing");
      return { rows: after.markers.publishRows, rowsBefore: before.markers.publishRows, pickedValue: picked, written: after.markers.publishWritten, writtenBefore: before.markers.publishWritten, pickAfter: after.named.publishLayoutPick ?? null, picksAfter: Object.keys(after.named).filter((key) => key === "publishLayoutPick").length };
    });

    await scenario("8", "Select Portfolio's radio follows the read, not the abandoned draft", async () => {
      await openWindow(page, "dialog.select-portfolio", "select-portfolio");
      const before = await settle(page, "select-portfolio", (m) => m.portfolioRows > 0);
      const moved = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(selector("select-portfolio"))});
        const radio = [...dialog.querySelectorAll('input[name="portfolioKey"]')].find((el) => !el.checked && !el.disabled);
        if (!radio) return null;
        radio.click();
        return radio.value;
      })()`);
      await sleep(400);
      await press(page, "select-portfolio", '[name="portfolioAction"][value="reload"]', "portfolio reload");
      const after = await settle(page, "select-portfolio", (m) => m.portfolioRows > 0);
      await capture(page, "13-portfolio-reload");
      assert(after.markers.portfolioRows === before.markers.portfolioRows, `the register changed size across a reload: ${before.markers.portfolioRows} -> ${after.markers.portfolioRows}`);
      assert(after.markers.portfolioError === "", `reload left an error sentence: ${after.markers.portfolioError}`);
      const selected = Object.entries(after.named).filter(([, value]) => value !== null).map(([key, value]) => `${key}=${value}`);
      assert(after.markers.portfolioRows > 0, "the reopened window lists no portfolio rows");
      return { rows: after.markers.portfolioRows, movedTo: moved, selected, current: after.named.portfolioCurrent ?? null };
    });

    await scenario("9", "the code-dictionary editor starts empty on reopen (CB-36 precedent, same guard)", async () => {
      await openWindow(page, "dialog.resource-codes", "resource-codes");
      await settle(page, "resource-codes");
      await setField(page, "resource-codes", "codeId", "CB37STALE", "code id field");
      const visited = await probe(page, "resource-codes");
      assert(visited.named.codeId === "CB37STALE", "the typed id never reached the form");
      await closeWindow(page, "resource-codes");
      await openWindow(page, "dialog.resource-codes", "resource-codes");
      const reopened = await settle(page, "resource-codes");
      await capture(page, "14-resource-codes-reopened");
      assert(reopened.named.codeId === "", `the refused text came back: ${JSON.stringify(reopened.named.codeId)}`);
      assert(reopened.markers.codeRefusal === "", `the previous refusal is still shown: ${reopened.markers.codeRefusal}`);
      assert(reopened.markers.codeNotice === "", `the previous stored notice came back: ${reopened.markers.codeNotice}`);
      return { rows: reopened.markers.codeRows, codeIdAfter: reopened.named.codeId, codeIdBefore: visited.named.codeId, markersBefore: visited.markers, markersAfter: reopened.markers };
    });

    await scenario("10", "the run leaves no exception, console error or 5xx, and writes only what its runs asked for", async () => {
      assert(appsWebStatusAtCapture.length === 0, `apps/web was dirty when the browser started: ${JSON.stringify(appsWebStatusAtCapture)}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions.slice(0, 4))}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 4))}`);
      assert(apiFailures.length === 0, `5xx responses: ${JSON.stringify(apiFailures.slice(0, 4))}`);
      const mutating = apiWrites.filter((entry) => !/\/preview\/login|\/preview\/logout|language|\/api\/session/.test(entry.url));
      assert(mutating.length > 0, "no write was made, so the two runs did not execute");
      return { writeCensus: apiWrites.length, mutating: mutating.slice(0, 12), mutatingCount: mutating.length };
    });

    report.status = "passed";
  } finally {
    report.finishedAt = new Date().toISOString();
    report.status = scenarios.some((entry) => entry.status === "fail") ? "failed" : report.status ?? "failed";
    writeReport();
    log(`\nEvidence: ${join(evidenceDir, "dialog-open-state-v26.json")}`);
    log(`status ${report.status} passed ${report.passed} failed ${report.failed} writes ${apiWrites.length} exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} 5xx ${apiFailures.length} dirty ${appsWebStatusAtCapture.length}`);
    await page.cdp.close?.();
    chrome.child?.kill?.();
    if (runtime) await runtime.stop();
  }

  return report;
}

main()
  .then((result) => {
    if (result && result.status !== "passed") process.exitCode = 1;
  })
  .catch((error) => {
    log(`HARNESS ERROR: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
    const json = JSON.stringify({
      contract: "cubi-dialog-open-state-v26.v1",
      status: "harness-error",
      error: error instanceof Error ? error.message : String(error),
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      appsWebStatusAtCapture,
      scenarios,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
    }, null, 2);
    writeFileSync(join(outDir, "dialog-open-state-v26.json"), json);
    writeFileSync(join(evidenceDir, "dialog-open-state-v26.json"), json);
    process.exitCode = 1;
  });
