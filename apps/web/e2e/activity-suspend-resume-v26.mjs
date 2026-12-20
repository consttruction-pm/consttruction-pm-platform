#!/usr/bin/env node
/**
 * PRO-004 — suspend and resume an activity's progress, witnessed in the running preview.
 *
 * Help v26 gives the entry rules, the placement and the effect, and this harness measures all three on
 * the served build rather than trusting the unit tests that already cover them:
 *
 * * *Suspend or resume an activity's progress*, printed p.16 of 61 (pages.txt:15181-15211) — the Status
 *   tab is where the two dates are entered, and the Note states the actual-start precondition and the
 *   Task Dependent / Resource Dependent window.
 * * Activity field dictionary, printed p.4 of 68 (pages.txt:10820-10833) — "When you enter a suspend
 *   date, the activity is suspended at the beginning of the specified day", and the suspended time "is
 *   considered nonworktime based on activity and resource calendar definitions".
 * * *Manually Planning Future Period Assignments* FAQ, printed p.45 of 68 (pages.txt:13069-13080) —
 *   "any work that is planned to occur during the suspend time is pushed out to the resume date".
 *
 * The ten scenarios therefore walk the pane (read, write, refusal before any request), the served route
 * (the same rules as stable codes), and the served forward pass through Tools > Schedule: the baseline
 * run places A130's five remaining working days on 2026-10-12..16, an interruption of 2026-10-14..19
 * pushes the finish to 2026-10-21, and clearing the dates returns it to 2026-10-16 — which is also the
 * proof that the run leaves the preview fixture as it found it.
 *
 * Writes stay inside the throw-away preview database copy named in the health payload; the harness
 * records every PATCH it causes so the count is evidence, not assumption.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/activity-suspend-resume-v26.mjs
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
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-12";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const TARGET = "A130";       // In Progress, Task Dependent, actual start 2026-10-07, 5 remaining days
/** The route the date rules are asserted on, spelled out so a claim can name it without a template hole. */
const TARGET_PATH = `/api/projects/${PROJECT}/p6/activities/${TARGET}`;
const NOT_STARTED = "A140";  // Not Started, Task Dependent — Help's actual-start precondition subject
const RUN = "2026-10-14";    // the stop
const RES = "2026-10-19";    // the resumption
const BASELINE_FINISH = "2026-10-16";
const SUSPENDED_FINISH = "2026-10-21";
const FORM = '#cp-details [data-details-form="suspend-resume"]';
const SUSPEND_INPUT = "#detail-form-suspend-resume-suspend";
const RESUME_INPUT = "#detail-form-suspend-resume-resume";

const outDir = join(artifactsDir, "activity-suspend-resume-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `activity-suspend-resume-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
// Scenario 08 asserts four route rejections (three date rules on TARGET, plus the activity-type rule when the
// fixture has a qualifying activity). Those responses are the evidence, so each assertion registers a claim
// here and the shared attribution consumes one captured 4xx per claim. A refusal captured anywhere else, or a
// fifth one, stays unexplained and the artifact stays red (CB-52).
const apiClaims = [];
let activeScenario = null;
let judgedNoise = null;
const writes = [];
let initialLocale = "";
let servedBundle = null;
let recoverPage = async () => {};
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
  activeScenario = id;
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    await recoverPage();
  } finally {
    // Anything the recovery walk or a late response still produces cannot be pinned to this scenario.
    activeScenario = null;
  }
}

async function capture(page, name) {
  const file = `activity-suspend-resume-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/** The preview calendar is a plain Monday-to-Friday week and its exception list came back empty, so
 *  the expected placements below are derived with the same arithmetic Help counts in. */
const DAY_MS = 86400000;
function dayNumber(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  return Date.UTC(year, month - 1, day);
}
function shiftDays(iso, days) {
  return new Date(dayNumber(iso) + days * DAY_MS).toISOString().slice(0, 10);
}
function isWorkingDay(iso) {
  const weekday = new Date(dayNumber(iso)).getUTCDay();
  return weekday >= 1 && weekday <= 5;
}
function workingDaysBetween(fromExclusive, toInclusive) {
  let count = 0;
  for (let cursor = shiftDays(fromExclusive, 1); cursor <= toInclusive; cursor = shiftDays(cursor, 1)) {
    if (isWorkingDay(cursor)) count += 1;
  }
  return count;
}
function workingDaysInclusive(fromInclusive, toInclusive) {
  return workingDaysBetween(shiftDays(fromInclusive, -1), toInclusive);
}
function addWorkingDays(startInclusive, count) {
  let cursor = isWorkingDay(startInclusive) ? startInclusive : shiftDays(startInclusive, 1);
  for (let placed = 1; placed < count; placed += 1) {
    do { cursor = shiftDays(cursor, 1); } while (!isWorkingDay(cursor));
  }
  return cursor;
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
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`);
  await sleep(900);
}

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("button[name=\\"role\\"]"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, 'button[name="role"]', "persona buttons after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('button[name="role"][value="planner"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1400);
}

/** Opens the details pane for one activity and lands on its Status tab. */
async function openStatusTab(page, activityId) {
  await page.evaluate(`(() => {
    const pane = document.querySelector("#cp-details");
    const hidden = !pane || pane.hidden || pane.getClientRects().length === 0;
    if (!hidden) return "already";
    const toggle = [...document.querySelectorAll(".cp-details-toggle")].find((button) => button.getClientRects().length);
    toggle?.click();
    return toggle ? "clicked" : "missing";
  })()`);
  await sleep(900);
  const selected = await page.evaluate(`(() => {
    const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
      .find((candidate) => candidate.dataset.activityId === ${JSON.stringify(activityId)});
    if (!row) return false;
    row.scrollIntoView({ block: "center" });
    row.click();
    return true;
  })()`);
  assert(selected, `${activityId} is not in the activity grid`);
  await sleep(1200);
  const tabbed = await page.evaluate(`(() => {
    const tab = document.querySelector('#cp-details [data-detail-tab="status"]');
    if (!tab) return false;
    tab.click();
    return true;
  })()`);
  assert(tabbed, "the Status tab is missing from the details pane");
  // The tab paints before its authoritative reads answer, so wait for the suspend read to settle: the
  // notice disappears once GET .../activities/<id> has returned.
  await page.waitFor(`(() => {
    const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
    return Boolean(panel) && !panel.querySelector("[data-details-loading]") && Boolean(panel.querySelector(${JSON.stringify(FORM)}));
  })()`, `${activityId} suspend/resume pane`, 20000);
  await sleep(400);
}

function paneReadExpression() {
  return `(() => {
    const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
    const fields = [...(panel?.querySelectorAll(".cp-detail-field") ?? [])].map((field) => ({
      label: (field.querySelector(".cp-detail-label")?.textContent ?? "").trim(),
      value: (field.querySelector(".cp-detail-value")?.textContent ?? "").trim(),
      empty: field.querySelector(".cp-detail-value")?.classList.contains("is-empty") ?? null,
    }));
    const form = panel?.querySelector(${JSON.stringify(FORM)}) ?? null;
    const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
      .find((candidate) => candidate.dataset.activityId === ${JSON.stringify(TARGET)});
    return {
      selected: panel?.querySelector(".cp-detail-selected")?.textContent?.trim().slice(0, 60) ?? null,
      suspendField: fields.find((field) => /^suspend$/i.test(field.label)) ?? null,
      resumeField: fields.find((field) => /^resume$/i.test(field.label)) ?? null,
      form: form ? {
        inputs: [...form.querySelectorAll("input")].map((input) => ({ name: input.name, type: input.type, value: input.value })),
        submitLabel: form.querySelector("button[type=submit]")?.textContent?.trim() ?? "",
        message: form.querySelector("[data-details-form-message]")?.textContent?.trim() ?? "",
        messageInvalid: form.querySelector("[data-details-form-message]")?.getAttribute("data-invalid") ?? null,
      } : null,
      hints: [...(panel?.querySelectorAll(".cp-detail-hint") ?? [])].map((hint) => hint.textContent.replace(/\\s+/g, " ").trim()),
      gridFinish: row ? [...row.querySelectorAll("td")].map((cell) => cell.textContent.trim()).slice(5, 7) : null,
      dir: document.documentElement.dir ?? getComputedStyle(document.body).direction,
      lang: document.documentElement.lang,
    };
  })()`;
}

async function paneRead(page) {
  return page.evaluate(paneReadExpression());
}

/**
 * Reads the pane until it says what the scenario expects.
 *
 * A save is not a re-render: the submit handler reloads the activity and the list from the project
 * service before the Status tab repaints, which the probe measured at roughly two seconds on a cold
 * seeded database. Reading once after a fixed sleep therefore races the reload rather than the feature,
 * so every post-submit expectation polls within a bound and still asserts on the settled state.
 */
async function paneUntil(page, describe, predicate, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const pane = await paneRead(page);
    if (predicate(pane)) return pane;
    if (Date.now() >= deadline) {
      assert(false, `${describe}; the pane settled at ${JSON.stringify({
        suspend: pane.suspendField?.value ?? null,
        resume: pane.resumeField?.value ?? null,
        message: pane.form?.message ?? null,
      })}`);
    }
    await sleep(400);
  }
}

async function enterDates(page, { suspend, resume }) {
  const set = await page.evaluate(`(() => {
    const form = document.querySelector(${JSON.stringify(FORM)});
    if (!form) return false;
    const write = (selector, value) => {
      const input = form.querySelector(selector);
      if (!input) return false;
      input.value = value ?? "";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return input.value === (value ?? "");
    };
    return write(${JSON.stringify(SUSPEND_INPUT)}, ${JSON.stringify(suspend ?? "")})
      && write(${JSON.stringify(RESUME_INPUT)}, ${JSON.stringify(resume ?? "")});
  })()`);
  assert(set, "the suspend/resume inputs refused the entered days");
  await sleep(250);
}

async function submitPane(page) {
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector(${JSON.stringify(FORM)});
    if (!form) return false;
    if (typeof form.requestSubmit === "function") form.requestSubmit();
    else form.querySelector("button[type=submit]")?.click();
    return true;
  })()`);
  assert(submitted, "the suspend/resume form is gone before submit");
  await sleep(1200);
}

/** One authoritative schedule calculation through the same panel a user opens with F9. */
async function runSchedule(page) {
  const opened = await page.evaluate(`(() => {
    const panel = document.querySelector("#cp-schedule-run");
    return Boolean(panel && panel.getClientRects().length);
  })()`);
  if (!opened) {
    await key(page, "F9", "F9", 120);
    await page.waitFor('Boolean(document.querySelector("#cp-schedule-run [data-run-schedule]"))', "schedule run panel", 12000);
  }
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector("#cp-schedule-run [data-run-schedule]");
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the schedule calculate control is missing or disabled");
  await page.waitFor(`(() => {
    const row = [...document.querySelectorAll("#cp-schedule-run [data-run-results] tr")]
      .find((candidate) => candidate.querySelector("td")?.textContent?.trim() === ${JSON.stringify(TARGET)});
    return Boolean(row && row.querySelectorAll("td").length >= 3 && /\\d{4}-\\d{2}-\\d{2}/.test(row.textContent));
  })()`, "schedule result row for the target activity", 45000);
  return scheduleRow(page);
}

async function scheduleRow(page) {
  const row = await page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("#cp-schedule-run [data-run-results] tr")];
    const target = rows.find((candidate) => candidate.querySelector("td")?.textContent?.trim() === ${JSON.stringify(TARGET)});
    if (!target) return null;
    return [...target.querySelectorAll("td")].map((cell) => cell.textContent.replace(/\\s+/g, " ").trim());
  })()`);
  assert(row, "the schedule results carry no row for the target activity");
  const dates = row.filter((value) => /^\d{4}-\d{2}-\d{2}$/u.test(value));
  assert(dates.length >= 2, `the schedule row for ${TARGET} does not name a start and a finish: ${JSON.stringify(row)}`);
  return { cells: row, start: dates[0], finish: dates[1], snapshot: await scheduleStamp(page) };
}

async function scheduleStamp(page) {
  return page.evaluate(`(() => {
    const text = document.querySelector("#cp-schedule-run [data-run-results]")?.innerText ?? "";
    const snapshot = text.match(/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/u)?.[1] ?? null;
    const hash = text.match(/([0-9a-f]{64})/u)?.[1] ?? null;
    return { snapshot, hash };
  })()`);
}

async function key(page, keyName, code, keyCode) {
  const base = { key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode };
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await sleep(900);
}

/** Reads the stored record straight from the served route, as the authority on what the pane wrote.
 *  An absent key and a stored null are reported apart: the first would mean the read path does not
 *  carry the pair at all, the second is an activity with no interruption. */
async function serverRecord(page, activityId) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/`)} + ${JSON.stringify(activityId)}, { credentials: "same-origin" });
    const body = await response.json().catch(() => null);
    const activity = body?.activity ?? null;
    const day = (key) => !(key in (activity ?? {})) ? "(absent)" : activity[key];
    return {
      status: response.status,
      hasSuspendKey: "suspend_date" in (activity ?? {}),
      hasResumeKey: "resume_date" in (activity ?? {}),
      suspend: day("suspend_date"),
      resume: day("resume_date"),
      actualStart: activity?.actual_start ?? null,
      actualFinish: activity?.actual_finish ?? null,
      activityType: activity?.activity_type ?? null,
      remainingDuration: activity?.remaining_duration ?? null,
      revision: activity?.record_revision ?? null,
    };
  })()`, { awaitPromise: true });
}

/** The status date the project is scheduled from, read the same way the Schedule panel reads it. */
async function dataDate(page) {
  const settings = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/schedule/settings`)}, { credentials: "same-origin" });
    const body = await response.json().catch(() => null);
    return { status: response.status, dataDate: body?.schedule_options?.data_date ?? body?.data_date ?? null };
  })()`, { awaitPromise: true });
  assert(settings.status === 200 && settings.dataDate, `the served settings carry no status date: ${JSON.stringify(settings)}`);
  return settings.dataDate;
}

function writeCount() {
  return writes.length;
}

function writeReport() {
  const report = {
    kind: "activity-suspend-resume-v26",
    help: "G57535-02 v26 pages.txt:15181-15211 (printed p.16 of 61), 10820-10833 (printed p.4 of 68), 13069-13080 (printed p.45 of 68), 42320-42321 (printed p.64 of 79)",
    command: "Activity Details > Status > Suspend / Resume + Tools > Schedule (F9)",
    baseUrl,
    project: PROJECT,
    targetActivity: TARGET,
    // Clause 4: the gate attributes an artifact only to a code state it names itself, and it refuses when
    // gitHead and testedCodeSha disagree.
    gitHead: gitHead(),
    testedCodeSha,
    initialLocale,
    servedBundle,
    interruption: { suspend: RUN, resume: RES },
    expected: {
      baselineFinish: BASELINE_FINISH,
      suspendedFinish: SUSPENDED_FINISH,
      suspendedWorkingDays: workingDaysInclusive(RUN, shiftDays(RES, -1)),
      remainingDuration: 5,
    },
    generatedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    // One entry per assertion that held in scenario 08, in the same "url status" shape the earlier
    // write-derived list used, so a reader can compare the claim pool against rawApiFailures.
    expectedApiFailures: apiClaims.map((claim) => `${claim.urlPath} ${claim.status}`),
    writes,
  };
  // Scenario 08 asks the route to reject three writes, so those 400s are the evidence, not defects. The
  // shared attribution consumes a captured 4xx against the assertion that provoked it — same scenario, same
  // url, same status, one per claim — and leaves `apiFailures` holding only the unexplained responses. The
  // previous version derived the excuse from `writes`, which meant any failing write could excuse itself;
  // now a refusal nobody asserted stays in the judged array and the artifact reads red.
  judgedNoise = attributeWitnessNoise(report, "apiFailures", apiClaims);
  report.unexpectedApiFailures = report.apiFailures;
  report.noiseClaims = { apiFailures: apiClaims };
  report.noiseAttribution = { apiFailures: judgedNoise };
  // The verdict is stamped here rather than in main's teardown because `report` is a local of
  // this function: a stamp outside it is a ReferenceError, and the artifact never reaches the gate.
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const database = health.database ?? null;
  assert(database && !/production/i.test(database), `the preview health payload does not name a throw-away database: ${database}`);
  assert(health.production === false, "the preview health payload must report production=false");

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
  const pending = new Map();
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    const url = params.request?.url ?? "";
    if (!/\/api\//.test(url)) return;
    pending.set(params.requestId, { method, url: url.replace(baseUrl, ""), body: (params.request.postData ?? "").slice(0, 400) });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const entry = pending.get(params.requestId);
    const response = params.response ?? {};
    if (response.status >= 400) apiFailures.push({ url: response.url, status: response.status, scenario: activeScenario });
    if (!entry) return;
    if (entry.method === "PATCH" || entry.method === "POST") {
      writes.push({ ...entry, status: response.status });
    }
  });

  recoverPage = async () => {
    // A red scenario must not leave the interruption standing on the shared fixture: close whatever is
    // open, then clear the pair straight through the route the pane uses.
    await page.evaluate(`(() => {
      document.querySelectorAll("dialog[open]").forEach((element) => element.close());
      return true;
    })()`).catch(() => {});
    await page.evaluate(`(async () => {
      const path = ${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/${TARGET}`)};
      const read = await (await fetch(path, { credentials: "same-origin" })).json().catch(() => null);
      const activity = read?.activity ?? null;
      if (!activity || (activity.suspend_date === null && activity.resume_date === null)) return "clean";
      const response = await fetch(path, {
        method: "PATCH",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          contract_version: "p6-activity-master-api.v1",
          expected_revision: activity.record_revision,
          suspend_date: null,
          resume_date: null,
        }),
      });
      return \`recovered \${response.status}\`;
    })()`, { awaitPromise: true }).catch(() => "recovery unavailable");
    await sleep(400);
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await page.navigate(`${baseUrl}/app?view=live`, null, "first load").catch(() => {});
    await loginAsPlanner(page);
    initialLocale = await page.evaluate('(() => document.documentElement.lang ?? "")()');
    await setLanguage(page, "en");
    servedBundle = await page.evaluate(`(async () => {
      // The bytes the document actually loaded, hashed from the URL its own script tag names: a witness
      // that cannot identify them cannot claim it tested this build.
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

    await scenario("01", "the Status tab reads the interruption instead of inventing it, and states Help's placement", async () => {
      assert(servedBundle && servedBundle.status === 200 && servedBundle.sha256, `the bundle the page loaded is not identified: ${JSON.stringify(servedBundle)}`);
      await openStatusTab(page, TARGET);
      const pane = await paneRead(page);
      const stored = await serverRecord(page, TARGET);
      assert(pane.suspendField && pane.resumeField, `the Status tab shows no Suspend/Resume pair: ${JSON.stringify(pane)}`);
      assert(pane.suspendField.value === "Not available" && pane.resumeField.value === "Not available",
        `the pane claims dates the record does not hold: ${JSON.stringify([pane.suspendField, pane.resumeField])}`);
      assert(stored.hasSuspendKey && stored.hasResumeKey, `the served record does not carry the pair: ${JSON.stringify(stored)}`);
      assert(stored.suspend === null && stored.resume === null, `the served record is not the empty pair the pane shows: ${JSON.stringify(stored)}`);
      assert(pane.form, "the suspend/resume form is missing for a writable planner");
      const names = pane.form.inputs.map((input) => input.name);
      assert(JSON.stringify(names) === JSON.stringify(["suspendDate", "resumeDate"]), `the form fields are ${JSON.stringify(names)}`);
      assert(pane.form.inputs.every((input) => input.type === "date"), `the fields are not date controls: ${JSON.stringify(pane.form.inputs)}`);
      assert(pane.hints.some((hint) => /beginning of the specified day/i.test(hint)),
        `no beginning-of-day sentence in ${JSON.stringify(pane.hints)}`);
      await capture(page, "01-status-tab-read");
      return {
        selected: pane.selected,
        fields: [pane.suspendField, pane.resumeField],
        bundle: `${servedBundle.sha256.slice(0, 16)}…/${servedBundle.bytes}`,
        hint: pane.hints.find((hint) => /beginning of the specified day/i.test(hint))?.slice(0, 120),
        record: stored,
      };
    });

    await scenario("02", "the unbroken schedule places the remaining work from the status date", async () => {
      const statusDate = await dataDate(page);
      const stored = await serverRecord(page, TARGET);
      const remaining = Number(stored.remainingDuration);
      assert(remaining > 0, `${TARGET} has no remaining work to witness: ${JSON.stringify(stored)}`);
      const baseline = addWorkingDays(statusDate, remaining);
      const before = await runSchedule(page);
      assert(before.start === stored.actualStart,
        `the result row names ${before.start} as the start, not the recorded actual start ${stored.actualStart}`);
      assert(before.finish === baseline, `the baseline finish is ${before.finish}, not ${baseline} (${remaining} working days from ${statusDate})`);
      assert(before.finish === BASELINE_FINISH, `the baseline finish moved off the witnessed day ${BASELINE_FINISH}: ${before.finish}`);
      assert(stored.suspend === null && stored.resume === null, `the baseline run must not touch the dates: ${JSON.stringify(stored)}`);
      await capture(page, "02-schedule-baseline");
      return {
        statusDate,
        remainingDuration: remaining,
        start: before.start,
        finish: before.finish,
        snapshot: before.snapshot,
        snapshotHash: before.snapshot.hash,
        writes: writeCount(),
      };
    });

    await scenario("03", "a planner's suspend and resume dates save with one PATCH and come back from the route", async () => {
      await openStatusTab(page, TARGET);
      const patchesBefore = writes.filter((entry) => entry.method === "PATCH").length;
      await enterDates(page, { suspend: RUN, resume: RES });
      await submitPane(page);
      const patches = writes.filter((entry) => entry.method === "PATCH");
      assert(patches.length === patchesBefore + 1, `${patches.length - patchesBefore} PATCHes were sent for one save, expected 1`);
      const sent = patches[patches.length - 1];
      assert(/\/p6\/activities\/A130/.test(sent.url), `the save went to ${sent.url}`);
      const payload = JSON.parse(sent.body);
      assert(payload.suspend_date === RUN && payload.resume_date === RES, `the payload is ${sent.body}`);
      assert(payload.contract_version && payload.expected_revision !== undefined, `the payload lacks its contract or revision: ${sent.body}`);
      assert(sent.status === 200, `the served route answered ${sent.status} for a valid pair`);
      const pane = await paneUntil(page, "the pane shows the saved pair after its reload",
        (state) => state.suspendField?.value === RUN && state.resumeField?.value === RES);
      assert(pane.suspendField.value === RUN && pane.resumeField.value === RES,
        `the pane shows ${JSON.stringify([pane.suspendField.value, pane.resumeField.value])} after the save`);
      const stored = await serverRecord(page, TARGET);
      assert(stored.suspend === RUN && stored.resume === RES, `the record reads back ${JSON.stringify(stored)}`);
      await capture(page, "03-saved-dates");
      return { url: sent.url, payload, responseStatus: sent.status, fields: [pane.suspendField.value, pane.resumeField.value], revision: stored.revision };
    });

    await scenario("04", "the served forward pass pushes the interrupted work out to the resume date", async () => {
      const statusDate = await dataDate(page);
      const stored = await serverRecord(page, TARGET);
      const remaining = Number(stored.remainingDuration);
      const after = await runSchedule(page);
      const suspendedDays = workingDaysInclusive(RUN, shiftDays(RES, -1));
      const workDaysBeforeStop = workingDaysInclusive(statusDate, shiftDays(RUN, -1));
      const expected = addWorkingDays(RES, remaining - workDaysBeforeStop);
      assert(workDaysBeforeStop > 0 && workDaysBeforeStop < remaining,
        `the chosen window is not inside the remaining span: ${workDaysBeforeStop} of ${remaining} working days run before it`);
      // Help suspends the progress, not the record: the start the panel and the result row name stays the
      // actual start, and only the placement of the unfinished work moves.
      assert(after.start === stored.actualStart, `the interruption moved the start to ${after.start} instead of leaving ${stored.actualStart}`);
      assert(after.finish === expected,
        `the finish should be ${expected} (${remaining - workDaysBeforeStop} working days from the resume date), got ${after.finish}`);
      assert(after.finish === SUSPENDED_FINISH, `the finish is ${after.finish}, not the witnessed ${SUSPENDED_FINISH}`);
      assert(workingDaysBetween(BASELINE_FINISH, after.finish) === suspendedDays,
        `the finish moved ${workingDaysBetween(BASELINE_FINISH, after.finish)} working days, the window held ${suspendedDays}`);
      const grid = await page.evaluate(`(() => {
        const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
          .find((candidate) => candidate.dataset.activityId === ${JSON.stringify(TARGET)});
        return row ? [...row.querySelectorAll("td")].map((cell) => cell.textContent.trim()).slice(5, 7) : null;
      })()`);
      assert(grid && grid[1] === after.finish, `the grid still paints ${JSON.stringify(grid)} while the calculation says ${after.finish}`);
      await capture(page, "04-pushed-out-to-resume");
      return {
        start: after.start,
        finish: after.finish,
        statusDate,
        remainingDuration: remaining,
        suspendedWorkingDays: suspendedDays,
        workDaysBeforeStop,
        gridDates: grid,
        snapshot: after.snapshot,
        snapshotHash: after.snapshot.hash,
      };
    });

    await scenario("05", "a resume date without a suspend date is refused in the pane before any request", async () => {
      const patchesBefore = writes.filter((entry) => entry.method === "PATCH").length;
      await openStatusTab(page, TARGET);
      const before = await serverRecord(page, TARGET);
      await enterDates(page, { suspend: "", resume: "2026-10-30" });
      await submitPane(page);
      const pane = await paneUntil(page, "the pane refuses a resume date with no suspend date",
        (state) => /suspend date before a resume date/i.test(state.form?.message ?? ""));
      const patches = writes.filter((entry) => entry.method === "PATCH").length;
      assert(patches === patchesBefore, `a refused entry still sent ${patches - patchesBefore} PATCHes`);
      assert(/suspend date before a resume date/i.test(pane.form.message), `the refusal reads ${JSON.stringify(pane.form.message)}`);
      const stored = await serverRecord(page, TARGET);
      // Read against the record this scenario found, not the one scenario 03 wrote: a refusal must leave
      // whatever the planner had stored exactly as it was.
      assert(stored.suspend === before.suspend && stored.resume === before.resume
        && stored.revision === before.revision,
        `the stored pair moved under a refused entry: before ${JSON.stringify([before.suspend, before.resume, before.revision])}, after ${JSON.stringify([stored.suspend, stored.resume, stored.revision])}`);
      await capture(page, "05-resume-without-suspend");
      return { message: pane.form.message, patchCalls: patches - patchesBefore, stored: [stored.suspend, stored.resume] };
    });

    await scenario("06", "a stop that does not interrupt recorded progress is refused with Help's rule", async () => {
      const patchesBefore = writes.filter((entry) => entry.method === "PATCH").length;
      await openStatusTab(page, TARGET);
      // 2026-10-05 sits before the actual start of 2026-10-07: Help's dictionary requires the stop to
      // interrupt work that has already started.
      await enterDates(page, { suspend: "2026-10-05", resume: "" });
      await submitPane(page);
      const pane = await paneUntil(page, "the pane refuses a stop that precedes the actual start",
        (state) => /must be later than the actual start date/i.test(state.form?.message ?? ""));
      const patches = writes.filter((entry) => entry.method === "PATCH").length;
      assert(patches === patchesBefore, `an out-of-order stop still sent ${patches - patchesBefore} PATCHes`);
      assert(/must be later than the actual start date/i.test(pane.form.message), `the refusal reads ${JSON.stringify(pane.form.message)}`);
      await capture(page, "06-suspend-before-actual-start");
      return { message: pane.form.message, actualStart: (await serverRecord(page, TARGET)).actualStart, patchCalls: patches - patchesBefore };
    });

    await scenario("07", "an activity with no actual start cannot take a suspend date", async () => {
      const patchesBefore = writes.filter((entry) => entry.method === "PATCH").length;
      await openStatusTab(page, NOT_STARTED);
      const stored = await serverRecord(page, NOT_STARTED);
      assert(stored.actualStart === null, `${NOT_STARTED} already has an actual start: ${JSON.stringify(stored)}`);
      await enterDates(page, { suspend: "2026-10-14", resume: "2026-10-19" });
      await submitPane(page);
      const pane = await paneUntil(page, "the pane refuses a stop on an activity that never started",
        (state) => /must have an actual start date before you can enter a suspend date/i.test(state.form?.message ?? ""));
      const patches = writes.filter((entry) => entry.method === "PATCH").length;
      assert(patches === patchesBefore, `a not-started activity sent ${patches - patchesBefore} PATCHes`);
      assert(/must have an actual start date before you can enter a suspend date/i.test(pane.form.message),
        `the refusal reads ${JSON.stringify(pane.form.message)}`);
      await capture(page, "07-actual-start-required");
      return { activity: NOT_STARTED, message: pane.form.message, patchCalls: patches - patchesBefore };
    });

    await scenario("08", "the served route applies the same rules and answers with the codes the pane localises", async () => {
      const untouched = await serverRecord(page, TARGET);
      const rejected = await page.evaluate(`(async () => {
        const path = ${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/`)} + ${JSON.stringify(TARGET)};
        const read = await (await fetch(path, { credentials: "same-origin" })).json();
        const revision = read.activity.record_revision;
        const send = async (body) => {
          const response = await fetch(path, {
            method: "PATCH",
            credentials: "same-origin",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ contract_version: "p6-activity-master-api.v1", expected_revision: revision, ...body }),
          });
          const payload = await response.json().catch(() => null);
          return { status: response.status, code: payload?.code ?? null };
        };
        return {
          beforeRevision: revision,
          notAfterActualStart: await send({ suspend_date: "2026-10-05", resume_date: null }),
          resumeWithoutSuspend: await send({ suspend_date: null, resume_date: "2026-10-30" }),
          notAfterSuspend: await send({ suspend_date: "2026-10-19", resume_date: "2026-10-14" }),
          activityTypeNotAllowed: null,
        };
      })()`, { awaitPromise: true });
      assert(rejected.notAfterActualStart.status === 400, `the out-of-order stop returned ${JSON.stringify(rejected.notAfterActualStart)}`);
      assert(rejected.notAfterActualStart.code === "SUSPEND_DATE_NOT_AFTER_ACTUAL_START", JSON.stringify(rejected.notAfterActualStart));
      assert(rejected.resumeWithoutSuspend.status === 400 && rejected.resumeWithoutSuspend.code === "RESUME_DATE_WITHOUT_SUSPEND_DATE", JSON.stringify(rejected.resumeWithoutSuspend));
      assert(rejected.notAfterSuspend.status === 400 && rejected.notAfterSuspend.code === "RESUME_DATE_NOT_AFTER_SUSPEND_DATE", JSON.stringify(rejected.notAfterSuspend));
      // One claim per assertion that just held, written out so the parity instrument can pair each claim with
      // the rule it excuses. All three share the target's path and status, so the pool only empties the judged
      // array when the route really refused three times: two refusals leave one claim unused, a fourth refusal
      // nobody asserted stays unexplained, and the artifact reads red either way.
      apiClaims.push({ scenario: activeScenario, status: 400, urlPath: TARGET_PATH, reason: "scenario 08 asserts 400 SUSPEND_DATE_NOT_AFTER_ACTUAL_START on the target activity" });
      apiClaims.push({ scenario: activeScenario, status: 400, urlPath: TARGET_PATH, reason: "scenario 08 asserts 400 RESUME_DATE_WITHOUT_SUSPEND_DATE on the target activity" });
      apiClaims.push({ scenario: activeScenario, status: 400, urlPath: TARGET_PATH, reason: "scenario 08 asserts 400 RESUME_DATE_NOT_AFTER_SUSPEND_DATE on the target activity" });
      const stored = await serverRecord(page, TARGET);
      assert(stored.suspend === untouched.suspend && stored.resume === untouched.resume
        && stored.revision === untouched.revision,
        `the rejected writes changed the record: ${JSON.stringify(untouched)} became ${JSON.stringify(stored)}`);
      // Help's own window rule: a Level of Effort activity cannot hold the pair. The preview fixture has
      // one, so the code is read from the record the pane would have edited.
      const typeRule = await page.evaluate(`(async () => {
        const list = await (await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/activities`)}, { credentials: "same-origin" })).json();
        const activities = (list.activities ?? []).map((entry) => entry.activity ?? entry);
        const other = activities.find((entry) => !["Task Dependent", "Resource Dependent"].includes(entry.activity_type));
        if (!other) return { skipped: "no non Task/Resource Dependent activity in the preview fixture" };
        const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/`)} + other.activity_id, {
          method: "PATCH",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ contract_version: "p6-activity-master-api.v1", expected_revision: other.record_revision, suspend_date: "2026-10-14", resume_date: "2026-10-19" }),
        });
        const payload = await response.json().catch(() => null);
        return { activity: other.activity_id, type: other.activity_type, status: response.status, code: payload?.code ?? null };
      })()`, { awaitPromise: true });
      if (!typeRule.skipped) {
        assert(typeRule.code === "SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT", `the type rule answered ${JSON.stringify(typeRule)}`);
        assert(typeRule.status === 400, `the type rule returned ${typeRule.status}`);
        // The claim names the activity the request went to, and attribution matches the path exactly, so this
        // can neither borrow one of TARGET's entries nor lend one of its own to them.
        apiClaims.push({ scenario: activeScenario, status: 400, urlPath: `/api/projects/${PROJECT}/p6/activities/${typeRule.activity}`, reason: "scenario 08 asserts 400 SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT on the type-rule activity" });
      }
      await capture(page, "08-server-codes");
      return { ...rejected, typeRule, stillStored: [stored.suspend, stored.resume] };
    });

    await scenario("09", "clearing both dates restores the fixture and the schedule returns to its baseline", async () => {
      await openStatusTab(page, TARGET);
      const patchesBefore = writes.filter((entry) => entry.method === "PATCH").length;
      await enterDates(page, { suspend: "", resume: "" });
      await submitPane(page);
      const patches = writes.filter((entry) => entry.method === "PATCH");
      assert(patches.length === patchesBefore + 1, `${patches.length - patchesBefore} PATCHes cleared the pair, expected 1`);
      const cleared = patches[patches.length - 1];
      const payload = JSON.parse(cleared.body);
      assert(payload.suspend_date === null && payload.resume_date === null, `the clear sent ${cleared.body}`);
      assert(cleared.status === 200, `the served route answered ${cleared.status} to the clear`);
      const pane = await paneUntil(page, "the pane shows the cleared pair after its reload",
        (state) => state.suspendField?.value === "Not available" && state.resumeField?.value === "Not available");
      const after = await runSchedule(page);
      assert(after.finish === BASELINE_FINISH, `the schedule did not return to ${BASELINE_FINISH}, got ${after.finish}`);
      const stored = await serverRecord(page, TARGET);
      assert(stored.suspend === null && stored.resume === null, `the fixture did not end clean: ${JSON.stringify(stored)}`);
      await capture(page, "09-cleared-restored");
      return { patch: { url: cleared.url, payload, status: cleared.status }, finish: after.finish, fields: [pane.suspendField.value, pane.resumeField.value] };
    });

    await scenario("10", "the Persian pane renders the pair, the rule and the refusal without an English remnant", async () => {
      await setLanguage(page, "fa");
      await openStatusTab(page, TARGET);
      const pane = await paneRead(page);
      assert(pane.dir === "rtl", `direction is ${pane.dir}`);
      assert(/تاریخ توقف/.test(pane.form.submitLabel + JSON.stringify(pane.form.inputs)) || /تاریخ توقف/.test(pane.hints.join(" ")),
        `the Persian form lost its field name: ${JSON.stringify(pane)}`);
      assert(/آغاز همان روز/.test(pane.hints.join(" ")), `the beginning-of-day sentence is not Persian: ${JSON.stringify(pane.hints)}`);
      await enterDates(page, { suspend: "", resume: "2026-10-30" });
      await submitPane(page);
      const refused = await paneUntil(page, "the Persian pane states the refusal",
        (state) => /پیش از تاریخ ازسرگیری باید تاریخ توقف/.test(state.form?.message ?? ""));
      assert(/پیش از تاریخ ازسرگیری باید تاریخ توقف/.test(refused.form.message), `the Persian refusal reads ${JSON.stringify(refused.form.message)}`);
      assert(!/Enter a suspend date|beginning of the specified day/i.test(JSON.stringify(refused.form) + refused.hints),
        "an English UI string survived in the Persian pane");
      const stored = await serverRecord(page, TARGET);
      assert(stored.suspend === null && stored.resume === null, `the Persian scenario left the fixture dirty: ${JSON.stringify(stored)}`);
      await capture(page, "10-suspend-fa-rtl");
      await setLanguage(page, "en");
      return { dir: refused.dir, message: refused.form.message, hint: refused.hints.find((hint) => /آغاز همان روز/.test(hint))?.slice(0, 120) };
    });

    const failed = scenarios.filter((entry) => entry.status === "fail");
    if (failed.length) {
      process.exitCode = 1;
      log(`\n${scenarios.length - failed.length}/${scenarios.length} suspend/resume scenarios passed, ${failed.length} failed: ${failed.map((entry) => entry.id).join(", ")}`);
    } else {
      log(`\nAll ${scenarios.length} suspend/resume scenarios passed`);
    }
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a
    // passing artifact: this catch sits in main while the stamp lives in writeReport, which is why
    // the same-shape rule from batch 8 could not see it.
    scenarios.push({ id: "activity-suspend-resume-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    log(`writes: ${writes.length} (${writes.map((entry) => `${entry.method} ${entry.url.split("/api/")[1] ?? entry.url}=${entry.status}`).join(", ")})`);
    log(`exceptions: ${exceptions.length}, console errors: ${consoleErrors.length}, ` +
      `4xx responses: ${apiFailures.length} captured, ${judgedNoise?.claimed ?? 0} attributed to an asserted refusal, ` +
      `${judgedNoise?.unclaimed ?? apiFailures.length} unexplained (${judgedNoise?.unusedClaims ?? 0} claims unused)`);
    await chrome.stop();
  }
}

await main();
