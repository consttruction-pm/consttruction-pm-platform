#!/usr/bin/env node
/**
 * Version 26 Tools > Level Resources acceptance (CB-16) — DEBUG RUN.
 *
 * Proves in the real preview that the Level Resources dialog is reachable
 * from the Tools menu, the Tools rail and Help's <Shift>+<F9> chord
 * (ENG-KEY-K133), carries Help's eight option
 * controls, the thirteen Help priority rows (five of them refused by the
 * engine), the project's resource list, edits priorities locally, and that
 * Run writes the controls through the settings CAS, executes the one
 * authoritative leveled calculation and reads the run's own log document
 * back into the dialog, and S6 works the leveling register that document
 * belongs to: its rows, its verdict filter, a stored row opened by id and the
 * exchange handed to the browser -- each built from the base the catalogue
 * published rather than a reassembled namespace (SCH-005, divergence D3).
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/level-resources-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "level-resources-v26");
mkdirSync(outDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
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
  const file = `level-resources-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

const dialogSelector = 'dialog[data-desktop-dialog="level-resources"]';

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

async function openLevelResources(page, via = "rail") {
  const result = await page.evaluate(`(() => {
    if (${JSON.stringify(via)} === "menu") {
      const trigger = [...document.querySelectorAll('[data-desktop-menu="tools"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!trigger) return "no Tools trigger";
      trigger.click();
      const row = [...document.querySelectorAll('[data-desktop-item="tools.level-resources"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!row) return "no visible Tools row";
      if (row.hasAttribute("disabled")) return "row disabled";
      row.click();
      return "clicked";
    }
    const rail = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="tools.level-resources"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!rail) return "no rail button";
    if (rail.hasAttribute("disabled")) return "rail button disabled";
    rail.click();
    return "clicked";
  })()`);
  assert(result === "clicked", `Level Resources ${via} entry: ${result}`);
  await page.waitForSelector(`${dialogSelector}[open]`, "level resources dialog", 15000);
  // The host loads the catalogue asynchronously and re-renders the dialog with
  // the priority editor once it arrives; wait for that second render.
  await page.waitForSelector(`${dialogSelector} [data-lr-priority-select] option`, "leveling priority options", 15000);
  // The catalogue load keeps `busy` set until it lands, and Run stays disabled
  // while busy, so wait for the enabled control rather than a fixed sleep: on a
  // loaded machine a 250ms nap reads a dialog that is still settling.
  for (let waited = 0; waited < 20000; waited += 250) {
    const ready = await page.evaluate(`(() => {
      const button = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="levelResourcesAction"][value="run"]');
      return Boolean(button) && !button.disabled;
    })()`);
    if (ready) return;
    await sleep(250);
  }
  await sleep(250);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { open: false };
    const value = (name) => dialog.querySelector('[name="' + name + '"]')?.value ?? "";
    const checked = (name) => Boolean(dialog.querySelector('[name="' + name + '"]')?.checked);
    return {
      open: true,
      title: dialog.querySelector("h2")?.textContent?.trim() ?? "",
      source: dialog.querySelector("[data-lr-source]")?.textContent?.trim() ?? "",
      options: {
        lrExternalLimit: value("lrExternalLimit"),
        lrMinFloat: value("lrMinFloat"),
        lrOverAllocation: value("lrOverAllocation"),
        lrPreserveDates: checked("lrPreserveDates"),
        lrLevelAll: checked("lrLevelAll"),
        lrWithinFloat: checked("lrWithinFloat"),
      },
      priorityOptions: [...dialog.querySelectorAll("[data-lr-priority-select] option")].map((option) => ({
        value: option.value,
        enabled: !option.disabled,
      })),
      priorityRows: [...dialog.querySelectorAll("[data-lr-priority-row]")].map((row) => row.getAttribute("data-lr-priority-row")),
      resources: [...dialog.querySelectorAll("[data-lr-resource]")].map((label) => ({
        id: label.getAttribute("data-lr-resource"),
        checked: Boolean(label.querySelector("input")?.checked),
        disabled: Boolean(label.querySelector("input")?.disabled),
      })),
      historyRows: [...dialog.querySelectorAll("[data-lr-log-row]")].map((row) => ({
        id: row.getAttribute("data-lr-log-row"),
        logged: row.children[0]?.textContent?.trim() ?? "",
        verdict: row.children[1]?.textContent?.trim() ?? "",
      })),
      historyTable: Boolean(dialog.querySelector("[data-lr-history-table]")),
      historyEmpty: Boolean(dialog.querySelector("[data-lr-history-empty]")),
      historyError: dialog.querySelector("[data-lr-history-error]")?.textContent?.trim() ?? "",
      historyDisabled: Boolean(dialog.querySelector("[data-lr-history-load]")?.disabled),
      verdictOptions: [...dialog.querySelectorAll("[data-lr-verdict-select] option")].map((option) => option.value),
      resultLegend: dialog.querySelector("[data-lr-result] legend")?.textContent?.trim() ?? "",
      exportText: dialog.querySelector("[data-lr-export-text]")?.textContent ?? "",
      exportError: dialog.querySelector("[data-lr-export-error]")?.textContent?.trim() ?? "",
      runDisabled: Boolean(dialog.querySelector('[name="levelResourcesAction"][value="run"]')?.disabled),
      error: dialog.querySelector("[data-lr-error]")?.textContent?.trim() ?? "",
      runError: dialog.querySelector("[data-lr-run-error]")?.textContent?.trim() ?? "",
      result: dialog.querySelector("[data-lr-result]") ? {
        verdict: dialog.querySelector("[data-lr-result-verdict]")?.textContent?.trim() ?? "",
        moveRows: dialog.querySelectorAll("[data-lr-move-row]").length,
        moveEmpty: Boolean(dialog.querySelector("[data-lr-move-empty]")),
        conflictRows: dialog.querySelectorAll("[data-lr-conflict-row]").length,
      } : null,
    };
  })()`);
}

async function submit(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="levelResourcesAction"][value="${action}"]');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `submit ${action} is missing or disabled`);
}

/**
 * A real key event through CDP, not a synthetic KeyboardEvent: the shell's chord
 * handler is what the acceptance claims, so the browser must deliver the chord.
 * `modifiers` uses CDP's bitmask (Alt 1, Ctrl 2, Meta 4, Shift 8).
 */
async function pressKey(page, event) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
  await sleep(120);
}

async function waitForResult(page, timeoutMs = 120000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const state = await dialogState(page);
    if (state.result || state.runError) return state;
    await sleep(1000);
  }
  throw new Error("leveling run did not finish in time");
}

async function setPriority(page, field, order) {
  const added = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    const select = dialog?.querySelector("[data-lr-priority-select]");
    const orderSelect = dialog?.querySelector("[data-lr-priority-order]");
    const add = dialog?.querySelector("[data-lr-priority-add]");
    if (!select || !orderSelect || !add) return "missing editor";
    const option = [...select.options].find((item) => item.value === ${JSON.stringify(field)});
    if (!option || option.disabled) return "option disabled";
    select.value = ${JSON.stringify(field)};
    orderSelect.value = ${JSON.stringify(order)};
    add.click();
    return "added";
  })()`);
  assert(added === "added", `priority add: ${added}`);
}

/**
 * The leveling log's controls are unnamed buttons (`type="button"`, no draft field to
 * submit), so the walk clicks them the way a user does rather than submitting the form.
 */
async function clickInDialog(page, selector) {
  return page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(dialogSelector)} + ' ${selector}');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
}

async function setVerdictFilter(page, value) {
  const set = await page.evaluate(`(() => {
    const select = document.querySelector(${JSON.stringify(dialogSelector)} + ' [data-lr-verdict-select]');
    if (!select) return "missing";
    select.value = ${JSON.stringify(value)};
    return select.value === ${JSON.stringify(value)} ? "set" : "not offered";
  })()`);
  assert(set === "set", `verdict filter ${JSON.stringify(value)}: ${set}`);
}

async function waitForState(page, done, what, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const state = await dialogState(page);
    if (done(state)) return state;
    if (Date.now() > deadline) throw new Error(`timed out waiting for ${what}`);
    await sleep(400);
  }
}

/** Every request that stayed inside the published register base, run read included. */
function registerCalls(logBase, kind = "request") {
  return apiCalls.filter(
    (call) =>
      call.kind === kind &&
      (call.url === logBase || call.url.startsWith(`${logBase}/`) || call.url.startsWith(`${logBase}?`)),
  );
}

/** The register's own list reads: the base, with or without the filter query, no sub-route. */
function listCalls(logBase, kind = "request") {
  return registerCalls(logBase, kind).filter((call) => call.url === logBase || call.url.startsWith(`${logBase}?`));
}

async function closeDialog(page) {
  // Closing is not instantaneous from the host's point of view: an action that
  // is still in flight (S4's reload) reopens the dialog through
  // main.ts's reopen path when it lands, so the surface must be closed until it
  // stays closed rather than closed once and hoped for.
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const state = await dialogState(page);
    if (!state.open) {
      // Only settled when it stays closed: a reload still in flight reopens the
      // surface when it lands, which is the behaviour this helper waits out.
      await sleep(400);
      if (!(await dialogState(page)).open) return true;
      continue;
    }
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
      if (!dialog) return;
      const cancel = dialog.querySelector("[data-dialog-cancel]");
      if (cancel) cancel.click();
      else dialog.close();
    })()`);
    await sleep(200);
  }
  return false;
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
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
    if (url.includes("/p6/level-resources") || url.includes("/p6/schedule/settings") || url.includes("/api/v1/schedule/query") || url.includes("/p6/leveling-log")) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/p6/level-resources") || url.includes("/p6/schedule/settings") || url.includes("/api/v1/schedule/query") || url.includes("/p6/leveling-log")) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-level-resources-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "level-resources-v26.json"), JSON.stringify(report, null, 2));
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
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1500);
    // The assertions are written against the English catalog; a previous session
    // may have left another locale in the shared preview profile.
    await setLanguage(page, "en");

    await scenario("S1", "Tools > Level Resources opens Help's dialog from the menu", async () => {
      await openLevelResources(page, "menu");
      const state = await dialogState(page);
      assert(state.open, "dialog did not open");
      assert(state.title === "Level Resources", `dialog title is ${state.title}`);
      assert(state.source.length > 0, "source note is empty");
      assert("lrLevelAll" in state.options && "lrWithinFloat" in state.options, "option controls missing");
      const enabled = state.priorityOptions.filter((option) => option.enabled).map((option) => option.value);
      const disabled = state.priorityOptions.filter((option) => !option.enabled).map((option) => option.value);
      assert(state.priorityOptions.length === 13, `expected 13 Help priority rows, saw ${state.priorityOptions.length}`);
      assert(enabled.length === 8, `expected 8 engine-applied rows, saw ${enabled.length}`);
      assert(disabled.length === 5, `expected 5 non-applied rows, saw ${disabled.length}`);
      assert(state.resources.length >= 1, "resource list is empty");
      assert(!state.runDisabled, "Run must be enabled once the catalogue loads");
      await capture(page, "s1-dialog");
      await closeDialog(page);
      await sleep(250);
      return { enabled, disabled, resources: state.resources.length, source: state.source };
    });

    await scenario("S2", "The Tools rail opens the same dialog", async () => {
      await openLevelResources(page, "rail");
      const state = await dialogState(page);
      assert(state.open, "dialog did not open from the rail");
      await closeDialog(page);
      await sleep(250);
      return {};
    });

    await scenario("S3", "Priority rows edit locally and the run executes the authoritative leveled calculation", async () => {
      await openLevelResources(page, "rail");
      await setPriority(page, "total_float", "DESCENDING");
      // The add re-renders the shell; poll for the row instead of a fixed
      // sleep, so a loaded machine cannot read the pre-render dialog.
      let state = null;
      for (let waited = 0; waited < 10000; waited += 250) {
        state = await dialogState(page);
        if (state.priorityRows.includes("total_float")) break;
        await sleep(250);
      }
      assert(state && state.priorityRows.includes("total_float"), `total_float row missing after add: ${(state?.priorityRows ?? []).join(",")}`);
      await capture(page, "s3-priority-added");
      await submit(page, "run");
      state = await waitForResult(page);
      assert(state.result, `run finished without a log document: ${state.runError}`);
      assert((state.result.verdict || "").includes("Run ") || state.result.verdict.length > 0, "verdict text missing");
      assert(state.result.moveRows >= 0 && (state.result.moveRows > 0 || state.result.moveEmpty), "move table state invalid");
      const leveledCalls = apiCalls.filter((call) => call.url.includes("/api/v1/schedule/query") && call.kind === "request");
      assert(leveledCalls.length >= 1, "no authoritative schedule query was issued");
      const logReads = apiCalls.filter((call) => call.url.includes("/p6/leveling-log/by-run/"));
      assert(logReads.length >= 1, "the run's log document was not read back");
      await capture(page, "s3-run-result");
      return { verdict: state.result.verdict, moveRows: state.result.moveRows, conflictRows: state.result.conflictRows };
    });

    await scenario("S4", "Reload stored settings restores the saved controls", async () => {
      await submit(page, "reload");
      await page.waitForSelector(`${dialogSelector} [data-lr-priority-select] option`, "priority options after reload", 15000);
      await sleep(600);
      const state = await dialogState(page);
      assert(state.open, "dialog closed on reload");
      // The run in S3 persisted the edited priority through the settings CAS,
      // so "stored" now means the run's write: the reload must restore it.
      assert(state.priorityRows.includes("total_float"), "reload did not restore the run's stored priority");
      await capture(page, "s4-reload");
      return { priorityRows: state.priorityRows };
    });

    await scenario("S5", "Help's <Shift>+<F9> chord opens the dialog (ENG-KEY-K133)", async () => {
      // S4 leaves the dialog open on the stored controls, so the scenario starts
      // by closing the surface: the chord has to raise it from nothing.
      await closeDialog(page);
      await sleep(400);
      const before = await dialogState(page);
      assert(!before.open, "the dialog was already open before the chord");
      const readsBefore = apiCalls.filter((call) => call.url.includes("/p6/level-resources") && call.kind === "request").length;
      await pressKey(page, { key: "F9", code: "F9", windowsVirtualKeyCode: 120, nativeVirtualKeyCode: 120, modifiers: 8 });
      await page.waitForSelector(`${dialogSelector}[open]`, "dialog raised by Shift+F9", 15000);
      await page.waitForSelector(`${dialogSelector} [data-lr-priority-select] option`, "catalogue rows after the chord", 15000);
      const state = await dialogState(page);
      assert(state.open, "Shift+F9 did not open the dialog");
      assert(state.title === "Level Resources", `Shift+F9 raised another surface: ${state.title}`);
      const readsAfter = apiCalls.filter((call) => call.url.includes("/p6/level-resources") && call.kind === "request").length;
      assert(readsAfter > readsBefore, `the chord never reached the host's catalogue read (${readsBefore} -> ${readsAfter})`);
      await capture(page, "s5-shift-f9");
      await closeDialog(page);
      await sleep(250);
      return { catalogueReadsBefore: readsBefore, catalogueReadsAfter: readsAfter, title: state.title };
    });

    await scenario("S6", "The leveling log lists its runs, filters them, opens a stored document and exports it", async () => {
      // The register this panel reads is the one S3's run wrote. Its base comes from
      // the catalogue rather than from a reassembled namespace, and the run's own
      // by-run read is that base spelled by the server -- so comparing the two here is
      // the drift the second spelling (D3) used to allow.
      const byRun = apiCalls.find((call) => call.url.includes("/p6/leveling-log/by-run/"))?.url ?? "";
      const logBase = byRun.split("/by-run/")[0];
      assert(logBase.endsWith("/p6/leveling-log"), `no server-spelled base to compare against: ${byRun}`);

      await openLevelResources(page, "rail");
      const before = await dialogState(page);
      assert(!before.historyTable && before.historyRows.length === 0, "the register listed itself before it was asked");
      assert(!before.exportText, "an export was on screen before it was asked");
      const listReads = listCalls(logBase).length;

      assert(await clickInDialog(page, "[data-lr-history-load]"), "Show leveling log is missing or disabled");
      let state = await waitForState(
        page,
        (entry) => entry.historyRows.length > 0 || entry.historyEmpty || entry.historyError,
        "the leveling log register",
      );
      assert(!state.historyError, `register read refused: ${state.historyError}`);
      assert(state.historyRows.length >= 1, `the register holds no run although S3 logged one (empty: ${state.historyEmpty})`);
      assert(listCalls(logBase).length > listReads, "the list request never reached the published base");
      const VERDICTS = ["feasible", "over-allocated", "no-capacity-data"];
      assert(state.verdictOptions.includes(""), "the filter offers no unfiltered choice");
      for (const verdict of VERDICTS) {
        assert(state.verdictOptions.includes(verdict), `the register did not publish its own verdict ${verdict}`);
      }
      const listed = state.historyRows.map((row) => row.id);
      const target = state.historyRows[0];
      assert(VERDICTS.includes(target.verdict), `row verdict "${target.verdict}" is outside the register vocabulary`);

      await setVerdictFilter(page, target.verdict);
      const filteredReads = listCalls(logBase).length;
      assert(await clickInDialog(page, "[data-lr-history-load]"), "the filtered reload is missing or disabled");
      const filteredAnswered = () =>
        listCalls(logBase, "response").some(
          (call) => call.status === 200 && call.url.length > logBase.length + 1 && call.url.includes(`verdict=${target.verdict}`),
        );
      const answeredAt = Date.now();
      while (!filteredAnswered() && Date.now() - answeredAt < 30000) await sleep(400);
      assert(filteredAnswered(), `the filtered read to verdict=${target.verdict} never answered`);
      assert(listCalls(logBase).length > filteredReads, "the filtered reload issued no request");
      await sleep(400);
      state = await dialogState(page);
      assert(state.historyRows.length >= 1, `the filter emptied a register that held ${listed.length} rows`);
      assert(
        state.historyRows.every((row) => row.verdict === target.verdict),
        `the filter let other verdicts through: ${state.historyRows.map((row) => row.verdict).join(",")}`,
      );
      assert(
        state.historyRows.every((row) => listed.includes(row.id)),
        "the filter invented a row the unfiltered register never listed",
      );

      const openReads = registerCalls(logBase).filter((call) => call.url === `${logBase}/${target.id}`).length;
      assert(await clickInDialog(page, `[data-lr-log-open="${target.id}"]`), "the row's Open button is missing or disabled");
      state = await waitForState(page, (entry) => entry.resultLegend === `Leveling log ${target.id}`, "the stored document");
      assert(registerCalls(logBase).filter((call) => call.url === `${logBase}/${target.id}`).length > openReads, "the document read left the published base");
      assert(state.result, "the opened row rendered no document");
      await capture(page, "s6-log-opened");

      // The hand-off to the browser is the export: intercept the blob and the anchor
      // rather than letting Chrome's download take the evidence out of the page.
      await page.evaluate(`(() => {
        const create = URL.createObjectURL.bind(URL);
        const click = HTMLAnchorElement.prototype.click;
        window.__cubiLevelingExport = { blob: null, name: null };
        URL.createObjectURL = (blob) => { window.__cubiLevelingExport.blob = blob; return "blob:cubi-leveling-log"; };
        HTMLAnchorElement.prototype.click = function () { window.__cubiLevelingExport.name = this.download; };
        window.__cubiLevelingRestore = () => { URL.createObjectURL = create; HTMLAnchorElement.prototype.click = click; };
        return true;
      })()`);
      const exportReads = registerCalls(logBase).filter((call) => call.url.endsWith("/export")).length;
      assert(await clickInDialog(page, `[data-lr-log-export="${target.id}"]`), "the row's Export button is missing or disabled");
      state = await waitForState(page, (entry) => entry.exportText.length > 0 || entry.exportError.length > 0, "the exported exchange");
      const handed = await page.evaluate(`(async () => {
        const held = window.__cubiLevelingExport ?? {};
        const text = held.blob ? await held.blob.text() : null;
        window.__cubiLevelingRestore?.();
        return { text, name: held.name ?? "" };
      })()`, { awaitPromise: true });
      assert(!state.exportError, `export refused: ${state.exportError}`);
      assert(state.exportText.length > 0, "no exchange was rendered");
      assert(registerCalls(logBase).filter((call) => call.url.endsWith("/export")).length > exportReads, "the export read left the published base");
      const lines = state.exportText.split("\n");
      assert(lines[0] === `Leveling log ${target.id} - format cubi-leveling-log.v1`, `exchange header is "${lines[0]}"`);
      assert(/[0-9a-f]{64}/.test(state.exportText), "the exchange states no content hash");
      const moves = Number(state.exportText.match(/^Moves \((\d+)\)$/m)?.[1] ?? -1);
      const conflicts = Number(state.exportText.match(/^Conflicts \((\d+)\)$/m)?.[1] ?? -1);
      assert(moves === state.result.moveRows, `the exchange claims ${moves} moves, the document shows ${state.result.moveRows}`);
      assert(conflicts === state.result.conflictRows, `the exchange claims ${conflicts} conflicts, the document shows ${state.result.conflictRows}`);
      assert(handed.text === state.exportText, "the file handed to the browser is not the exchange on screen");
      assert(handed.name === `leveling-log-${target.id}.txt`, `download name is "${handed.name}"`);
      const strays = apiCalls.filter((call) => call.url.includes("leveling-log") && !call.url.startsWith(logBase));
      assert(strays.length === 0, `a register request escaped the published base: ${strays.map((call) => call.url).join(",")}`);
      await capture(page, "s6-leveling-log");
      await closeDialog(page);
      await sleep(250);
      return {
        base: logBase,
        rows: listed.length,
        opened: target.id,
        verdict: target.verdict,
        moves,
        conflicts,
        fileName: handed.name,
      };
    });
  } catch (error) {
    try {
      await capture(page, "failure");
    } catch { /* the page may already be gone */ }
    writeReport();
    await chrome.stop().catch(() => {});
    throw error;
  }

  writeReport();
  await chrome.stop();
  log(`\nArtifacts: ${outDir}`);
  if (exceptions.length || consoleErrors.length || apiFailures.length) {
    log(`EXCEPTIONS=${exceptions.length} CONSOLE_ERRORS=${consoleErrors.length} API_FAILURES=${apiFailures.length}`);
    for (const item of apiFailures) log(`  api failure ${item.status} ${item.url}`);
  }
  await chrome.stop();
}

try {
  await main().catch((error) => {
    log(String(error && error.stack ? error.stack : error));
    process.exitCode = 1;
  });
} finally {
  // The harness calls main() from module scope, so this is the only teardown it has. Nothing else
  // will stop the preview it booted, and a report written inside main() is already on disk here.
  if (witness) await witness.stop();
}
