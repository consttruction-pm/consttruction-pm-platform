#!/usr/bin/env node
/**
 * Version 26 Tools > Check Schedule acceptance (CB-14).
 *
 * Proves in the real preview that Help p.34's dialog is reachable from the
 * Tools menu and the Tools rail, carries the three Help tabs and the seventeen
 * evaluable checks, persists its sheet per user and project, runs the
 * authoritative schedule query when Check Schedule is pressed, divides the
 * engine's own counts by the population the server reports, grades Late
 * Activities against a baseline the run itself captures and assigns (S4b: an
 * empty slot reported unrun, an assigned slot scored, a slipped activity
 * caught), links a not started activity behind recorded completed work and requires Invalid
 * Progress Dates to name it rather than print the clean zero the dead read produced (S4c),
 * writes the CSV report through "Save Report To", and returns to the shipped values through
 * the dialog's Default action.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/schedule-check-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it as the first thing the finally does, because the CI
 *   witness job builds and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a
 *   preview you already serve; then nothing is booted and nothing is stopped.
 */

import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-07";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "schedule-check-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `schedule-check-v26-${evidenceDate}`);
const downloadDir = join(outDir, "downloads");
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });
mkdirSync(downloadDir, { recursive: true });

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
  const file = `schedule-check-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

const dialogSelector = 'dialog[data-desktop-dialog="check-schedule"]';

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

async function openCheckSchedule(page, via = "rail") {
  const result = await page.evaluate(`(() => {
    if (${JSON.stringify(via)} === "menu") {
      // Open the Tools menu with its own trigger, then click the visible row it
      // shows, which is the exact element an operator operates.
      const trigger = [...document.querySelectorAll('[data-desktop-menu="tools"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!trigger) return "no Tools trigger";
      trigger.click();
      const row = [...document.querySelectorAll('[data-desktop-item="tools.check-schedule"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!row) return "no visible Tools row";
      if (row.hasAttribute("disabled")) return "row disabled";
      row.click();
      return "clicked";
    }
    const rail = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="tools.check-schedule"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!rail) return "no rail button";
    if (rail.hasAttribute("disabled")) return "rail button disabled";
    rail.click();
    return "clicked";
  })()`);
  assert(result === "clicked", `Check Schedule ${via} entry: ${result}`);
  await page.waitForSelector(`${dialogSelector}[open]`, "check schedule dialog", 8000);
  await sleep(250);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { open: false };
    const value = (name) => dialog.querySelector('[name="checkTarget' + name + '"]')?.value ?? "";
    const threshold = (name) => dialog.querySelector('[name="checkThreshold' + name + '"]')?.value ?? "";
    const checked = (name) => Boolean(dialog.querySelector('[name="checkEnabled' + name + '"]')?.checked);
    const panels = [...dialog.querySelectorAll("[data-schedule-check-panel]")].map((panel) => ({
      id: panel.getAttribute("data-schedule-check-panel"),
      hidden: panel.hasAttribute("hidden"),
    }));
    const rows = [...dialog.querySelectorAll("[data-schedule-check-result]")].map((row) => ({
      rule: row.getAttribute("data-schedule-check-result"),
      status: row.getAttribute("data-status"),
      base: row.getAttribute("data-schedule-check-base"),
      populationSize: row.getAttribute("data-schedule-check-population"),
      cells: [...row.children].map((cell) => (cell.textContent || "").trim()),
    }));
    return {
      open: true,
      title: dialog.querySelector("h2")?.textContent?.trim() ?? "",
      tabs: [...dialog.querySelectorAll("[data-schedule-check-tab]")].map((tab) => tab.getAttribute("data-schedule-check-tab")),
      panels,
      ruleRows: dialog.querySelectorAll("[data-schedule-check-rule]").length,
      // The "Not offered" block, so a note that names a shipped analysis is caught here
      // rather than by an operator who believes the checkbox above.
      unevaluated: [...dialog.querySelectorAll("[data-schedule-check-unevaluated]")].map((note) => ({
        id: note.getAttribute("data-schedule-check-unevaluated"),
        text: (note.textContent || "").trim(),
      })),
      targets: {
        OPEN_START: value("OPEN_START"),
        OPEN_FINISH: value("OPEN_FINISH"),
        NEGATIVE_LAG: value("NEGATIVE_LAG"),
        LONG_LAG: value("LONG_LAG"),
        INVALID_PROGRESS_DATE: value("INVALID_PROGRESS_DATE"),
        ACTIVITY_CONSTRAINT: value("ACTIVITY_CONSTRAINT"),
      },
      enabled: {
        OPEN_FINISH: checked("OPEN_FINISH"),
        LONG_LAG: checked("LONG_LAG"),
        INVALID_PROGRESS_DATE: checked("INVALID_PROGRESS_DATE"),
        ACTIVITY_CONSTRAINT: checked("ACTIVITY_CONSTRAINT"),
      },
      // Help's Check Schedule Thresholds fields (pages.txt:16284-16286, printed p. 36 of 61).
      // Long Lags ships a value; Large Float and Large Durations are the operator's to type.
      thresholds: {
        LONG_LAG: threshold("LONG_LAG"),
        LARGE_FLOAT: threshold("LARGE_FLOAT"),
        LARGE_DURATION: threshold("LARGE_DURATION"),
      },
      summary: dialog.querySelector("[data-schedule-check-summary]")?.textContent?.trim() ?? "",
      rows,
      reportFileName: dialog.querySelector("[data-schedule-check-report-name]")?.value ?? "",
      reportSaveDisabled: Boolean(dialog.querySelector("[data-schedule-check-report-save]")?.disabled),
      projects: [...dialog.querySelectorAll('[name="scheduleCheckCopyFrom"] option')].map((option) => option.textContent?.trim() ?? ""),
    };
  })()`);
}

async function setTarget(page, rule, value) {
  const changed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="checkTarget${rule}"]');
    if (!input) return false;
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value === ${JSON.stringify(String(value))};
  })()`);
  assert(changed, `target for ${rule} did not accept ${value}`);
}

/** Types an operator threshold, the half of the sheet Help leaves to the user. */
async function setThreshold(page, rule, value) {
  const changed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="checkThreshold${rule}"]');
    if (!input) return false;
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value === ${JSON.stringify(String(value))};
  })()`);
  assert(changed, `threshold for ${rule} did not accept ${value}`);
}

async function toggleRule(page, rule, checked) {
  const changed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="checkEnabled${rule}"]');
    if (!input) return false;
    input.checked = ${checked ? "true" : "false"};
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.checked === ${checked ? "true" : "false"};
  })()`);
  assert(changed, `checkbox for ${rule} did not accept ${checked}`);
}

async function press(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(dialogSelector)} + ' ' + ${JSON.stringify(selector)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `dialog button ${selector} is missing or disabled`);
  await sleep(250);
}

/**
 * Reads a row's findings count. An analysis that saw fewer records than the project holds prints
 * "findings / base" - Help shrinks the base on several rows and the percentage beside it is measured
 * over that base - so the bare number is only the first half of the cell.
 */
function findingsCount(row) {
  const [head] = row.cells[2].split("/");
  return Number(head.trim());
}

/**
 * Runs the check a second time and returns the rows that *this* run wrote. The dialog keeps the
 * previous report on screen, so waiting on the rows would witness a stale answer; the query is
 * counted before the press and the poll only ends once a request after that press has been
 * answered with a 200.
 */
async function runCheckAgain(page) {
  const before = apiCalls.filter((call) => call.kind === "response" && call.status === 200).length;
  await press(page, "[data-schedule-check-run]");
  for (let attempt = 0; attempt < 90; attempt += 1) {
    await sleep(300);
    if (apiCalls.filter((call) => call.kind === "response" && call.status === 200).length <= before) continue;
    const state = await dialogState(page);
    if (state.open && state.rows.length === 17) return state;
  }
  throw new Error("a repeated Check Schedule run never answered");
}

function downloadFiles() {
  if (!existsSync(downloadDir)) return [];
  return readdirSync(downloadDir).filter((name) => name.endsWith(".csv"));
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
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes("/api/v1/schedule/query") || url.includes("/api/schedule/query")) {
      apiCalls.push({ kind: "request", method: params.request.method, url, at: Date.now() });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/v1/schedule/query") || url.includes("/api/schedule/query")) {
      apiCalls.push({ kind: "response", status: params.response.status, url, at: Date.now() });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-schedule-check-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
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
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "schedule-check-v26.json"), json);
    writeFileSync(join(evidenceDir, "schedule-check-v26.json"), json);
  }

  try {
    // A re-run must not count the previous run's report as this run's download.
    for (const name of existsSync(downloadDir) ? readdirSync(downloadDir) : []) {
      if (name.endsWith(".csv")) rmSync(join(downloadDir, name), { force: true });
    }
    await page.cdp.send("Browser.setDownloadBehavior", {
      behavior: "allow",
      downloadPath: downloadDir,
      eventsEnabled: true,
    });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const plannerClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(plannerClicked, "Planner login button is missing");
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1500);
    // The assertions are written against the English catalog; a previous session
    // may have left another locale in the shared preview profile.
    await setLanguage(page, "en");

    await scenario("S1", "Tools > Check Schedule opens Help's parameter sheet from the menu and the rail", async () => {
      await openCheckSchedule(page, "menu");
      const state = await dialogState(page);
      assert(state.open, "dialog did not open");
      assert(state.title === "Check Schedule", `dialog title is ${state.title}`);
      assert(state.tabs.join(",") === "relationships,dates,constraints", `tabs are ${state.tabs.join(",")}`);
      assert(state.ruleRows === 17, `expected seventeen Help checks, saw ${state.ruleRows}`);
      assert(state.targets.OPEN_FINISH === "10", `OPEN_FINISH default target is ${state.targets.OPEN_FINISH}`);
      assert(state.targets.LONG_LAG === "5", `LONG_LAG default target is ${state.targets.LONG_LAG}`);
      // Help ships a threshold for Long Lags and none for the two analyses it leaves to the
      // operator (pages.txt:16284-16286 and 30719-30733), so exactly one field starts filled.
      assert(state.thresholds.LONG_LAG === "44", `Long Lags threshold field starts at ${state.thresholds.LONG_LAG}`);
      assert(state.thresholds.LARGE_FLOAT === "", `Large Float must start empty, saw "${state.thresholds.LARGE_FLOAT}"`);
      assert(state.thresholds.LARGE_DURATION === "", `Large Durations must start empty, saw "${state.thresholds.LARGE_DURATION}"`);
      assert(state.enabled.LONG_LAG && state.enabled.INVALID_PROGRESS_DATE, "defaults must leave every check on");
      assert(state.enabled.OPEN_FINISH && state.enabled.ACTIVITY_CONSTRAINT, "defaults must leave every check on");
      // Help's list at engineering-v26 pages.txt:16221-16238 names nineteen checks. Seventeen of them
      // are the checkboxes above - the book's one "Logic" bullet is answered by two rows and its two
      // invalid-progress bullets by one - and the dialog has to name what it still cannot run, the
      // Baseline family (Baseline and BEI) and Links to Closed Projects, as two notes. An
      // entry that names a shipped analysis here would contradict the sheet the operator just read.
      assert(state.unevaluated.length === 2, `the not-offered block lists ${state.unevaluated.length} gaps`);
      const notOffered = state.unevaluated.map((note) => note.text).join(" | ");
      for (const shipped of ["Positive Lags", "Long Lags", "Relationship Types", "Out of Sequence", "Resource / Cost", "Dangling", "Invalid Progress", "Large Float", "Large Durations", "Late Activities"]) {
        assert(!notOffered.includes(shipped), `the not-offered block still names ${shipped}`);
      }
      assert(notOffered.includes("baseline"), "the not-offered block lost its reasons");
      assert(state.reportSaveDisabled, "the report download must stay disabled before a run");
      assert(state.projects.length >= 1, "Use Check Schedule parameters from must list the open project");
      await capture(page, "s1-dialog");
      // Close, then reach the same dialog from the rail.
      await page.evaluate(`document.querySelector(${JSON.stringify(dialogSelector)})?.close()`);
      await sleep(200);
      await openCheckSchedule(page, "rail");
      const again = await dialogState(page);
      assert(again.open, "the rail entry did not open the dialog");
      return { targets: state.targets, rows: state.ruleRows, notOffered: state.unevaluated.map((note) => note.id), projects: state.projects.length };
    });

    await scenario("S2", "the tab strip switches Help's three tabs without losing the sheet", async () => {
      const clicked = await page.evaluate(`(() => {
        const tab = document.querySelector(${JSON.stringify(dialogSelector)} + ' [data-schedule-check-tab="constraints"]');
        if (!tab) return false;
        tab.click();
        return true;
      })()`);
      assert(clicked, "constraints tab is missing");
      await sleep(200);
      const state = await dialogState(page);
      const byId = new Map(state.panels.map((panel) => [panel.id, panel.hidden]));
      assert(byId.get("constraints") === false, "constraints panel must be visible");
      assert(byId.get("relationships") === true && byId.get("dates") === true, "other panels must be hidden");
      const back = await page.evaluate(`(() => {
        const tab = document.querySelector(${JSON.stringify(dialogSelector)} + ' [data-schedule-check-tab="relationships"]');
        if (!tab) return false;
        tab.click();
        return true;
      })()`);
      assert(back, "relationships tab is missing");
      await sleep(200);
      await capture(page, "s2-tabs");
      return { constraintsHidden: state.panels.find((panel) => panel.id === "constraints")?.hidden };
    });

    await scenario("S3", "Save keeps the sheet per user and project, and a reload restores it", async () => {
      await setTarget(page, "OPEN_FINISH", 3);
      await toggleRule(page, "ACTIVITY_CONSTRAINT", false);
      await setThreshold(page, "LARGE_FLOAT", 12);
      await press(page, '[name="scheduleCheckAction"][value="save"]');
      await page.waitForSelector(`${dialogSelector}[open]`, "check schedule dialog after save", 8000);
      await sleep(300);
      let state = await dialogState(page);
      assert(state.targets.OPEN_FINISH === "3", `saved target reopens as ${state.targets.OPEN_FINISH}`);
      assert(state.enabled.ACTIVITY_CONSTRAINT === false, "saved checkbox reopens unchecked");
      assert(state.thresholds.LARGE_FLOAT === "12", `saved threshold reopens as ${state.thresholds.LARGE_FLOAT}`);
      assert(state.thresholds.LONG_LAG === "44", "Help's shipped Long Lags threshold is still the starting point");

      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid", "activity grid after reload");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
      await sleep(1200);
      await openCheckSchedule(page, "menu");
      state = await dialogState(page);
      assert(state.targets.OPEN_FINISH === "3", `after reload the target is ${state.targets.OPEN_FINISH}`);
      assert(state.enabled.ACTIVITY_CONSTRAINT === false, "after reload the checkbox is still off");
      // The threshold is part of the per-project sheet Help describes, so it survives a reload the
      // same way a target does - and the sentence beside it now carries the operator's number.
      assert(state.thresholds.LARGE_FLOAT === "12", `after reload the threshold is ${state.thresholds.LARGE_FLOAT}`);
      await capture(page, "s3-persisted");
      return { openFinishTarget: state.targets.OPEN_FINISH, largeFloat: state.thresholds.LARGE_FLOAT };
    });

    await scenario("S4", "Check Schedule runs the authoritative query and grades the engine's counts", async () => {
      const before = apiCalls.filter((call) => call.kind === "request").length;
      await press(page, "[data-schedule-check-run]");
      // The run re-renders the shell; wait for the report rows in the fresh dialog.
      let state = null;
      for (let attempt = 0; attempt < 60; attempt += 1) {
        await sleep(400);
        state = await dialogState(page);
        if (state.open && state.rows.length > 0) break;
        if (state.open && !state.summary.startsWith("No report yet")) break;
      }
      assert(state?.open, "dialog closed during the run");
      assert(state.rows.length === 17, `expected seventeen result rows, saw ${state.rows.length}`);
      const statuses = state.rows.map((row) => row.status);
      assert(statuses.every((status) => ["pass", "fail", "skipped"].includes(status)), `statuses are ${statuses.join(",")}`);
      const population = /(\d+) activities \/ (\d+) relationships/.exec(state.summary);
      assert(population, `summary does not report the server population: ${state.summary}`);
      assert(Number(population[1]) > 0, "the project must report a positive activity population");
      // Fail-closed census: the progress-date analysis runs only against a data date. When
      // the engine could not run it, the row must carry the engine's reason and show no
      // percentage; a bare zero would read as "checked and clean".
      const progress = state.rows.find((row) => row.rule === "INVALID_PROGRESS_DATE");
      assert(progress, "the Invalid Progress Dates row is missing from the report");
      if (progress.status === "skipped") {
        const reason = progress.cells[6].replace(/^Not checked/, "").trim();
        assert(reason.length > 0, `an unrun analysis must state why, saw "${progress.cells[6]}"`);
        assert(progress.cells[3] === "—", `an unrun analysis shows no percentage, saw "${progress.cells[3]}"`);
      } else {
        assert(progress.cells[2].length > 0, "a run analysis reports its count");
      }
      // The threshold the sheet typed is the threshold the answer was measured against: the engine
      // echoes what it applied inside the same block, and the row prints that echo rather than the
      // browser's own field. A row whose numbers disagreed would be "skipped", never graded.
      const largeFloat = state.rows.find((row) => row.rule === "LARGE_FLOAT");
      assert(largeFloat, "the Large Float row is missing from the report");
      assert(largeFloat.cells[5] === "12", `Large Float was measured against ${largeFloat.cells[5]}, not the sheet's 12`);
      if (largeFloat.status !== "skipped") {
        assert(largeFloat.cells[3] !== "—", "a graded threshold row must state its percentage");
        assert(largeFloat.cells[6].startsWith(largeFloat.status === "pass" ? "Pass" : "Fail"), `row says ${largeFloat.cells[6]}`);
      }
      // Large Durations was left empty, exactly as Help leaves it: unrun, with the reason named.
      const largeDuration = state.rows.find((row) => row.rule === "LARGE_DURATION");
      assert(largeDuration, "the Large Durations row is missing from the report");
      assert(largeDuration.status === "skipped", `an unset threshold cannot be graded, saw ${largeDuration.status}`);
      assert(largeDuration.cells[3] === "—", "an unrun threshold row shows no percentage");
      assert(/threshold/i.test(largeDuration.cells[6]), `the row must say the threshold is missing, saw "${largeDuration.cells[6]}"`);
      assert(state.rows.find((row) => row.rule === "LONG_LAG")?.cells[5] === "44", "Long Lags keeps Help's shipped threshold");
      // Late Activities is the one row whose reference lives outside the snapshot: the project's
      // assigned baseline window. So the engine either reads it and answers over its own shrunk base,
      // or leaves the rule out of `rules` and says in the census that there was nothing to compare
      // against. What it may never do is print a clean zero for a comparison nobody made.
      const late = state.rows.find((row) => row.rule === "LATE_ACTIVITIES");
      assert(late, "the Late Activities row is missing from the report");
      if (late.status === "skipped") {
        const reason = late.cells[6].replace(/^Not checked/, "").trim();
        assert(/baseline/i.test(reason), `the baseline analysis must name the baseline, saw "${reason}"`);
        assert(late.cells[3] === "—", `an unrun baseline analysis shows no percentage, saw "${late.cells[3]}"`);
      } else {
        assert(late.cells[3] !== "—", "a graded baseline analysis must state its percentage");
        assert(findingsCount(late) <= Number(late.base), `${late.cells[2]} late activities cannot exceed a base of ${late.base}`);
        assert(Number(late.base) <= Number(late.populationSize), `the baseline base ${late.base} exceeds the project's ${late.populationSize} activities`);
        if (Number(late.base) < Number(late.populationSize)) {
          assert(late.cells[2].includes("/"), `a shrunk base must be printed beside the count, saw "${late.cells[2]}"`);
        }
      }
      const graded = state.rows.filter((row) => row.status !== "skipped");
      assert(graded.length >= 10, `expected graded rows, saw ${graded.length}`);
      // The engine answered for this exact run: the query was really posted.
      assert(apiCalls.filter((call) => call.kind === "request").length > before, "no schedule query was posted");
      const answered = apiCalls.filter((call) => call.kind === "response" && call.status === 200);
      assert(answered.length > 0, "the schedule query never answered 200");
      await capture(page, "s4-results");
      return {
        summary: state.summary,
        statuses,
        population: { activities: Number(population[1]), relationships: Number(population[2]) },
      };
    });

    await scenario("S4b", "an assigned project baseline makes Late Activities grade, and a slipped activity is caught", async () => {
      // S4 just witnessed the honest empty answer: the preview boots with no Project Baseline
      // assigned, so the analysis reports itself unrun instead of scoring activities against nothing.
      // Help's sentence (p. 52 of 187) only means anything once an operator assigns a baseline, so
      // this scenario takes the two shipped steps - Tools > Summarize's capture endpoint and the
      // Assign Baselines slot for the Project Baseline field - and checks the schedule again.
      const projectId = "preview-rps-01";
      const lateRow = (row) => row.rule === "LATE_ACTIVITIES";
      const projectRevision = async () => Number(await page.evaluate(`(async () => {
        const body = await (await fetch("/api/projects")).json().catch(() => null);
        const project = (body?.projects || []).find((item) => item.project_id === ${JSON.stringify(projectId)});
        return project?.revision ?? null;
      })()`, { awaitPromise: true }));

      const captured = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/baselines/capture`)}, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-baseline-capture-api.v1",
            expected_revision: ${await projectRevision()},
            baseline_id: "CB14-LATE",
            name: "CB-14 Late Activities witness",
            baseline_type: "PRIMARY",
            currency: "USD",
          }),
        });
        const body = await response.json().catch(() => null);
        return {
          status: response.status,
          code: body?.code ?? null,
          activities: Number(body?.counts?.activities ?? 0),
        };
      })()`, { awaitPromise: true });
      assert(captured.status === 201 || captured.status === 200, `baseline capture refused: ${JSON.stringify(captured)}`);
      assert(captured.activities > 0, `the captured baseline stored no activity windows: ${JSON.stringify(captured)}`);

      const assigned = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/baselines/CB14-LATE/assign`)}, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-baseline-assignment-api.v1",
            expected_revision: ${await projectRevision()},
            role: "PROJECT",
            replace: false,
          }),
        });
        const body = await response.json().catch(() => null);
        return { status: response.status, code: body?.code ?? null };
      })()`, { awaitPromise: true });
      assert(assigned.status === 200, `baseline assignment refused: ${JSON.stringify(assigned)}`);

      const gradedState = await runCheckAgain(page);
      const gradedRow = gradedState.rows.find(lateRow);
      assert(gradedRow, "the Late Activities row disappeared once a baseline was assigned");
      // The census cannot hide behind the missing baseline any more: the row is graded, so it prints
      // a percentage over its own base, and that base stays inside the project's population.
      assert(gradedRow.status === "pass" || gradedRow.status === "fail",
        `an assigned baseline must grade the analysis, saw ${gradedRow.status}: ${gradedRow.cells[6]}`);
      assert(gradedRow.cells[3] !== "—", "a graded baseline analysis must state its percentage");
      const gradedBase = Number(gradedRow.base);
      assert(gradedBase >= 1 && gradedBase <= Number(gradedRow.populationSize),
        `the baseline base ${gradedBase} is outside the project's ${gradedRow.populationSize} activities`);
      const gradedCount = findingsCount(gradedRow);
      assert(Number.isSafeInteger(gradedCount), `the graded row prints no readable count: ${JSON.stringify(gradedRow.cells)}`);
      assert(gradedCount <= gradedBase, `${gradedRow.cells[2]} exceeds its own base of ${gradedBase}`);
      // A baseline captured from the live schedule has nothing late in it yet, and the row says so over
      // the base it actually judged - the shrunk base is printed beside the count, not hidden.
      if (gradedBase < Number(gradedRow.populationSize)) {
        assert(gradedRow.cells[2].includes("/"), `a shrunk base must be printed with its count, saw "${gradedRow.cells[2]}"`);
      }

      // And now make Help's sentence actually true rather than merely gradeable: stretch the longest
      // remaining activity past the window the baseline just stored, through the same Activity Master
      // patch the Details editor writes. A rule that only ever printed zeros in the served app is not
      // witnessed, however honest its census is.
      const candidates = await page.evaluate(`(async () => {
        const body = await (await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/activities`)})).json().catch(() => null);
        return (body?.activities || [])
          .map((item) => item?.activity)
          .filter((row) => row && row.activity_id
            && Number(row.remaining_duration) > 0
            && ["Not Started", "In Progress"].includes(row.status))
          .map((row) => ({ id: row.activity_id, revision: row.record_revision, remaining: Number(row.remaining_duration) }))
          .sort((left, right) => right.remaining - left.remaining)
          .slice(0, 3);
      })()`, { awaitPromise: true });
      assert(candidates.length > 0, `no activity is open enough to slip: ${JSON.stringify(candidates)}`);

      let late = { count: 0, tried: [] };
      let row = gradedRow;
      for (const candidate of candidates) {
        const slipped = await page.evaluate(`(async () => {
          const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/activities`)} + "/" + ${JSON.stringify(candidate.id)}, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: ${Number(candidate.revision)},
              remaining_duration: ${Number(candidate.remaining) + 20},
            }),
          });
          const body = await response.json().catch(() => null);
          return { status: response.status, code: body?.code ?? null };
        })()`, { awaitPromise: true });
        assert(slipped.status === 200, `the activity edit on ${candidate.id} was refused: ${JSON.stringify(slipped)}`);
        row = (await runCheckAgain(page)).rows.find(lateRow);
        assert(row, "the Late Activities row vanished after the schedule was slipped");
        late = { count: findingsCount(row), tried: [...late.tried, candidate.id] };
        if (Number.isSafeInteger(late.count) && late.count >= 1) break;
      }
      assert(late.count >= 1,
        `stretching ${late.tried.join(", ")} by 20 working days left the analysis at ${late.count} late activities: ${JSON.stringify(row.cells)}`);
      assert(row.cells[3] !== "—", "a graded baseline analysis must state its percentage");
      assert(late.count <= Number(row.base) && Number(row.base) <= Number(row.populationSize),
        `the late count ${late.count} escaped its base ${row.base} of ${row.populationSize}`);
      // The comparison the row scored is the baseline the operator assigned, not some other window:
      // the same run's summary still reports the project's own population.
      const population = /(\d+) activities \/ (\d+) relationships/.exec(gradedState.summary);
      assert(population && Number(gradedRow.populationSize) === Number(population[1]),
        `the graded row reports a population of ${gradedRow.populationSize} against the summary "${gradedState.summary}"`);
      await capture(page, "s4b-baseline-graded");
      return {
        baseline: { id: "CB14-LATE", activities: captured.activities, assign: assigned.status },
        graded: { status: gradedRow.status, count: gradedCount, base: gradedBase },
        slipped: late.tried,
        late: { count: late.count, base: Number(row.base), percent: row.cells[3], status: row.status },
      };
    });

    await scenario("S4c", "a not started activity the calculation leaves before the data date is caught by Invalid Progress Dates", async () => {
      // Help p.52's first case: "invalid dates for not started activities are start dates earlier
      // than the data date". The demo project has none at rest, because its not started work is
      // reached through the in-progress activity ahead of it and that work is anchored to the
      // data date. What does leave a start behind is new work linked to an activity that has
      // already finished - how the case arrives in practice - so the scenario creates it through
      // the shipped activity and relationship records and requires the row to answer with it.
      // Before this unit the row could not: its date map was built from
      // ``activities[id].early_start``, an attribute no ScheduledActivity publishes, so the
      // comparison never ran and the row printed a clean zero over the whole population.
      const projectId = "preview-rps-01";
      const activityId = "CB14-PAST-START";
      const relationshipId = "CB14-PAST-START-FS";
      // The row's own numbers, printed for both sides of the change. A scenario that only asserts
      // a final count cannot say which half failed: an analysis that judged nothing, one that
      // judged everything and found it clean, or a run that never saw the new activity at all.
      const readProgress = async (label) => {
        const state = await runCheckAgain(page);
        const row = state.rows.find((candidate) => candidate.rule === "INVALID_PROGRESS_DATE");
        assert(row, `the Invalid Progress Dates row vanished from the report (${label})`);
        const measured = {
          count: findingsCount(row),
          base: Number(row.base),
          population: Number(row.populationSize),
          status: row.status,
          percent: row.cells[3],
          cells: row.cells,
        };
        log(`  S4c ${label}: ${JSON.stringify({ ...measured, cells: undefined })} cells=${JSON.stringify(row.cells)}`);
        return measured;
      };
      const before = await readProgress("at rest");
      assert(before.status !== "skipped", `the progress-date analysis was left unrun at rest: ${JSON.stringify(before.cells)}`);
      assert(before.count === 0, `the demo project should hold no invalid progress date at rest, saw ${JSON.stringify(before.cells)}`);
      // Every stored activity carries a date this analysis can judge, so nothing leaves the base.
      assert(before.base === before.population,
        `at rest every activity is judgeable, saw a base of ${before.base} of ${before.population}`);

      // The finished work the new activity will hang behind, read from the same records the
      // Activities view edits. The scenario names no fixture identifier of its own: it takes the
      // activity with the latest actual finish, which is the one whose successor lands furthest
      // behind a data date the project has already passed.
      const roster = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/activities`)});
        const body = await response.json().catch(() => null);
        return { status: response.status, code: body?.code ?? null, rows: (body?.activities ?? []).map((entry) => entry.activity ?? entry) };
      })()`, { awaitPromise: true });
      assert(roster.status === 200, `the activity records could not be read: ${JSON.stringify(roster).slice(0, 200)}`);
      const finished = (roster.rows ?? [])
        .filter((row) => row && row.status === "Completed" && typeof row.actual_finish === "string" && row.wbs_id)
        .sort((left, right) => (left.actual_finish < right.actual_finish ? 1 : -1));
      assert(finished.length >= 1, "the preview project holds no completed activity with a recorded finish to link behind");
      const anchor = finished[0];

      const created = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/activities`)}
          , {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              activity_id: ${JSON.stringify(activityId)},
              name: "Check Schedule witness - not started behind finished work",
              short_name: ${JSON.stringify(activityId)},
              duration_unit: "working-day",
              duration_value: "2",
              percent_complete_type: "DURATION",
              activity_type: "Task Dependent",
              status: "Not Started",
              status_code: "Planned",
              wbs_id: ${JSON.stringify(anchor.wbs_id)},
            }),
          });
        const body = await response.json().catch(() => null);
        return { status: response.status, code: body?.code ?? null };
      })()`, { awaitPromise: true });
      assert(created.status === 200 || created.status === 201, `the witness activity was refused: ${JSON.stringify(created)}`);

      const linked = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/relationships`)}
          , {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              relationship_id: ${JSON.stringify(relationshipId)},
              predecessor_id: ${JSON.stringify(anchor.activity_id)},
              successor_id: ${JSON.stringify(activityId)},
              relationship_type: "FS",
              lag_value: "0",
              lag_unit: "working-day",
            }),
          });
        const body = await response.json().catch(() => null);
        return { status: response.status, code: body?.code ?? null };
      })()`, { awaitPromise: true });
      assert(linked.status === 200 || linked.status === 201, `the witness relationship was refused: ${JSON.stringify(linked)}`);

      const caught = await readProgress(`after ${anchor.activity_id} gained a not started successor`);
      assert(caught.status !== "skipped", "a project with invalid progress dates must be analysed, not skipped");
      assert(caught.population === before.population + 1,
        `the population did not grow with the new activity: ${caught.population} after ${before.population}`);
      // The new activity is inside the analysis, not outside it. An activity the calculation
      // never places would leave the base and report a clean percentage over a smaller set.
      assert(caught.base === caught.population,
        `the new activity left the analysis instead of being judged: base ${caught.base} of ${caught.population}`);
      // Exactly one activity became invalid: the one the calculation left in the past. Nothing
      // else in the project moved, so a count that grew by more than that would say the row is
      // grading on something other than the dates it names.
      assert(caught.count === before.count + 1,
        `a not started activity behind finished work moved the row from ${before.count} to ${caught.count} findings`);
      // Help's sheet defaults this rule to a target of zero, so one finding is a failed run.
      assert(caught.status === "fail", `an invalid progress date must fail a zero target: ${JSON.stringify(caught.cells)}`);
      assert(caught.percent !== "—", "a graded progress-date row must state its percentage");
      await capture(page, "s4c-invalid-progress-date");
      return {
        predecessor: { activity_id: anchor.activity_id, actual_finish: anchor.actual_finish },
        activity: activityId,
        before: { count: before.count, base: before.base, population: before.population, status: before.status },
        after: { count: caught.count, base: caught.base, percent: caught.percent, status: caught.status },
      };
    });

    await scenario("S5", "Save Report To downloads the same rows as a CSV", async () => {
      assert(downloadFiles().length === 0, "the download directory must start empty");
      await press(page, "[data-schedule-check-report-save]");
      let files = [];
      for (let attempt = 0; attempt < 25; attempt += 1) {
        await sleep(200);
        files = downloadFiles();
        if (files.length > 0) break;
      }
      assert(files.length === 1, `expected one downloaded report, saw ${files.length}`);
      const text = readFileSync(join(downloadDir, files[0]), "utf8");
      const lines = text.split(/\r?\n/).filter((line) => line.length > 0);
      assert(/^Parameter,Tab,Severity,Population,Population size,Analysed base,Findings,Percent,Target percent,Threshold working days,Result,Not analysed reason$/.test(lines[0]), `unexpected header ${lines[0]}`);
      // Every graded row must state the population its analysis read, and a finding cannot
      // belong to an activity that analysis excluded.
      const columns = /^(.*?),(relationships|dates|constraints),(ERROR|WARNING|INFO),(activities|relationships),(\d+),(\d+),(\d+),/;
      for (const line of lines.slice(1)) {
        const fields = columns.exec(line);
        assert(fields, `report row lost its columns: ${line}`);
        const [, , , , , populationSize, analysedBase, findings] = fields;
        assert(Number(findings) <= Number(analysedBase), `${fields[1]} reports ${findings} findings over a base of ${analysedBase}`);
        assert(Number(analysedBase) <= Number(populationSize), `${fields[1]} read more than the project holds: ${analysedBase} of ${populationSize}`);
      }
      assert(lines.length === 18, `expected seventeen parameter rows, saw ${lines.length - 1}`);
      assert(text.includes("Logic - Activities missing predecessors"), "the report lost Help's parameter names");
      // A saved report outlives the sheet that produced it, so the number each threshold count was
      // measured against travels in its own column. The label field carries no comma, so the
      // fixed-position split below is the same column the header names tenth.
      const largeFloatLine = lines.find((line) => line.startsWith("Large Float - "));
      assert(largeFloatLine, "the saved report lost the Large Float row");
      assert(largeFloatLine.split(",")[9] === "12", `Large Float states threshold ${largeFloatLine.split(",")[9]}, not the sheet's 12`);
      // An unset threshold has no number to write into Help's sentence, so the row carries the
      // analysis's own name and the empty column says why: scheduleCheckParameterLabel shortens
      // "Large Durations - Activities with a remaining duration greater than {threshold} working
      // days" to its Help heading rather than print a sentence with a hole in it (pinned in
      // src/workspace-schedule-check.test.ts beside the set-threshold case above).
      const largeDurationLine = lines.find((line) => line.startsWith("Large Durations,"));
      assert(largeDurationLine, "the saved report lost the Large Durations row");
      const largeDurationFields = largeDurationLine.split(",");
      assert(largeDurationFields[9] === "", `an unset threshold must save as an empty column, saw "${largeDurationFields[9]}"`);
      assert(largeDurationFields[10] === "skipped", `an unset threshold cannot be graded, saw ${largeDurationFields[10]}`);
      assert(largeDurationLine.includes("threshold is set"), "the skipped row lost the reason it was skipped");

      assert(/,pass|,fail|,skipped/.test(text), "the report carries no graded result");
      copyFileSync(join(downloadDir, files[0]), join(evidenceDir, files[0]));
      return { file: files[0], lines: lines.length };
    });

    await scenario("S6", "Default returns every check to Help's shipped values", async () => {
      await press(page, "[data-dialog-default]");
      await page.waitForSelector(`${dialogSelector}[open]`, "check schedule dialog after default", 8000);
      await sleep(300);
      const state = await dialogState(page);
      assert(state.targets.OPEN_FINISH === "10", `Default left the target at ${state.targets.OPEN_FINISH}`);
      assert(state.enabled.ACTIVITY_CONSTRAINT === true, "Default must switch the check back on");
      // Default restores Help's shipped threshold and takes back the ones Help never shipped.
      assert(state.thresholds.LONG_LAG === "44", `Default left Long Lags at ${state.thresholds.LONG_LAG}`);
      assert(state.thresholds.LARGE_FLOAT === "", `Default invented a Large Float threshold: ${state.thresholds.LARGE_FLOAT}`);
      assert(state.rows.length === 0, "Default clears the session report");
      assert(state.summary.startsWith("No report yet"), `summary after Default is ${state.summary}`);
      await capture(page, "s6-default");
      return { target: state.targets.OPEN_FINISH, longLag: state.thresholds.LONG_LAG };
    });

    assert(exceptions.length === 0, `page threw ${exceptions.length} exception(s): ${exceptions[0] ?? ""}`);
    assert(apiFailures.length === 0, `API 5xx during the run: ${apiFailures.map((item) => item.url).join(", ")}`);
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeReport();
    log(`\nScenarios: ${report.passed} pass, ${report.failed} fail`);
    if (report.failed > 0) process.exitCode = 1;
    await chrome.stop();
  }
}

await main();
