/**
 * Line 1, ADM-004l - the three Admin Preferences surfaces ADM-004k left unwalked, witnessed in a
 * served browser: ID Lengths, Time Periods and the Earned Value section, each through
 * paint -> change a field -> Save -> reload -> read-back.
 *
 * What Help says, and where the corpus proves it (docs/reference/help, footer-named pages):
 *   administration-v26 "Page 4 of 7" / "Page 5 of 7" (ch. 12 printed pp. 6-7):
 *     "On the ID Lengths tab, ... the maximum number of characters ... 1 to 40";
 *     "On the Time Periods tab, specify the number of hours ... per day, week, month, year".
 *   engineering-v26 "Page 87 of 187" (ch. 14 printed p. 87):
 *     "The ID Lengths tab enables you to specify the maximum number of characters for codes,
 *      from 1 to 40", then the six fields in the order the tab lists them.
 *   engineering-v26 "Page 57 of 187" (ch. 14 printed p. 57): the three Earned Value sections -
 *     "Technique for computing performance percent complete", "Technique for computing Estimate
 *     To Complete (ETC)" ("If you choose this option, type a factor in the PF field.") and
 *     "When calculating earned value from a baseline use".
 *   engineering-v26 "Page 173 of 187" (ch. 14 printed p. 173): "For each time period increment,
 *     specify the abbreviation you want to use when displaying time unit values", and both modes
 *     of the assigned-calendar checkbox. The four factor *ranges* are not on that page: they print
 *     on "Page 86 of 187" under the heading "Hours per Time Period dialog box" - the calendar-level
 *     dialog the p. 173 page sends the administrator to ("then specify the hours per time period for
 *     all defined calendars (choose Enterprise, Calendars)"). CUBI binds those four numbers to the
 *     Admin Preferences tab; recorded as a divergence, and scenario 01 reads the placeholders the
 *     dialog paints rather than claiming the tab's own page prints them.
 *
 * What this harness measures, as opposed to what the unit's own tests measure:
 * tests/test_admin_preferences_limit_pages_v26.py (8 legs) re-measures every page claim against
 * the corpus and walks the ceiling over the in-process served routes; the client contract tests
 * drive the same handlers against a fake host. Neither proves that the built bundle *paints* the
 * six ceilings with their printed ranges, that typing into a real input reaches the real row, and
 * that the dialog reads the stored answer back after a reload. That is this file's job.
 *
 * Measured facts this harness depends on (read from the tree it runs on):
 *   - a fresh preview seeds no preferences row (preview/runtime.py runs only
 *     administration.initialize()), so the first read answers revision 0, IdLengths.defaults()
 *     (40 for each of the six, p6_id_lengths.py:59), TimePeriods.defaults() 8/40/160/2080 with
 *     use_assigned_calendar_hours true and abbreviations "h"/"d"/blank (p6_time_periods.py:95-153).
 *   - the PUT route merges id_lengths, data_limits and time_periods over the module **defaults**
 *     (project_lifecycle_routes.py:8128-8136) but summarize_periods and earned_value over the
 *     **stored row** (:8144-8156). So a payload naming one ceiling would reset its tab, and the
 *     client's whole-group spread (workspace-administration.ts:8312-8327) is what keeps the
 *     siblings; scenario 02/03 assert the difference, and scenario 04 shows the Earned Value
 *     merge needs no such spread.
 *   - "Earned Value" is a fieldset of CUBI's Preferences tab (workspace-administration.ts:6147),
 *     not one of the dialog's tab buttons (:5677-5699 lists preferences, industry, data-limits,
 *     id-lengths, time-periods, ...). The Help prints it as a tab of the P6 dialog; the recorded
 *     divergence is that CUBI renders the printed tab's three sections inside one form. Scenario
 *     01 measures the fact rather than repeating the guide.
 *   - a refused save leaves the typed value in the client's draft (workspace-administration.ts:
 *     9019-9029 resets the draft only on success or on a revision conflict), so the refused box is
 *     shown as typed and marked by limitFieldHtml's data-admin-limit-outside flag (:5892-5895)
 *     while the stored row keeps its old number. Scenario 05 measures both halves.
 *   - the abbreviation inputs carry maxlength="12" but a scripted value bypasses the attribute;
 *     what bounds it is the draft's own slice to ADMIN_TIME_PERIOD_ABBREVIATION_MAX (:8338) -
 *     and the draft slices silently, so a browser user never sees the server's answer. Sent
 *     straight to the route the same over-length value is *refused*, not trimmed: TimePeriods.merged
 *     (http/project_lifecycle_routes.py:8132) runs _abbreviation_value (p6_time_periods.py:203-207)
 *     and the P6TimePeriodError clause at :8695 answers 400. Scenario 03 measures all three layers:
 *     thirteen characters typed stay thirteen in the box, store as twelve, and refuse at 400.
 *
 * Run: cd apps/web && CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/admin-preferences-three-tabs-v26.mjs
 *      (or CUBI_PREVIEW_URL=http://127.0.0.1:4193 to attach to an already-served preview)
 *
 * Output: e2e/artifacts/admin-preferences-three-tabs-v26/witness.json (gitignored) plus frames.
 * Nothing from the run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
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
  pinWorkspaceLanguage,
  waitForHttp,
} from "./preview-e2e.mjs";
import {
  attributeWitnessNoise,
  ensurePreview,
  stampWitnessReport,
} from "./witness-boot.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const PREFS_PATH = `/api/projects/${PROJECT}/administration/preferences`;
const PREFS_URL = `api/projects/${PROJECT}/administration/preferences`;
// The artifact directory is the harness stem: .github/workflows/line5-browser-witness.yml:291-305
// derives the verdict target as "apps/web/e2e/artifacts/$base" with base = the file name minus .mjs.
const outDir = join(artifactsDir, "admin-preferences-three-tabs-v26");
const reportDir = join(tmpdir(), "admin-preferences-three-tabs-v26");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

/** ch. 14 printed p. 87, in the order the tab lists them. */
const ID_LENGTH_FIELDS = [
  "projectId",
  "wbsCode",
  "resourceId",
  "activityId",
  "costAccountId",
  "roleId",
];
/** Each factor's range prints on p. 86 of 187 ("Hours per Time Period dialog box"), not on the
 *  tab's own p. 173 page; the defaults are the ones the shipped module stores. */
const TIME_PERIOD_FACTORS = [
  ["hoursPerDay", "1-24", 8],
  ["hoursPerWeek", "1-168", 40],
  ["hoursPerMonth", "1-744", 160],
  ["hoursPerYear", "1-8784", 2080],
];
/** ch. 14 printed p. 173 names one abbreviation per increment. */
const ABBREVIATION_KEYS = [
  "abbreviationHour",
  "abbreviationDay",
  "abbreviationWeek",
  "abbreviationMonth",
  "abbreviationYear",
];
/**
 * Scenario 03's over-long needle and what the guard leaves of it. The typed string is thirteen
 * characters, one over CUBI's own bound of twelve (p6_time_periods.py:145, mirrored by the client's
 * ADMIN_TIME_PERIOD_ABBREVIATION_MAX), so the twelve-character prefix is what the draft's slice and
 * the row hold. p. 173 of 187 prints no length for these five fields, so both numbers are CUBI's.
 */
const OVER_LONG_ABBREVIATION = "WEEKS_ABBREVX";
const TRIMMED_ABBREVIATION = OVER_LONG_ABBREVIATION.slice(0, 12);
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06"];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const preferenceWrites = [];
const preferenceReads = [];
const otherWrites = [];
const sessionWrites = [];
const scenarios = [];
const screenshots = [];

/** Which scenario a captured line of noise belongs to, for the attribution pass at the end. */
let active = null;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  active = id;
  log(`\n[${id}] ${name}`);
  const details = (await body()) ?? {};
  active = null;
  record(id, name, "pass", details);
  return details;
}

async function capture(page, name) {
  const file = `admin-preferences-three-tabs-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

async function openAdministration(page) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="administration"]');
    if (!trigger) return { found: false };
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return { found: true };
  })()`);
  assert(opened.found, "the administration menu is missing from the served shell");
  await sleep(300);
  let clicked = false;
  for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
    clicked = await page.evaluate(`(() => {
      const item = document.querySelector('[data-desktop-command="admin.preferences"]');
      if (!item || item.disabled || !item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Administration > Admin Preferences is missing, hidden or disabled");
  await page.waitFor(
    `Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))`,
    "administration tabs",
    90000,
  );
  await sleep(500);
}

async function openAdminTab(page, key) {
  await page.click(`[data-administration-page] [data-admin-tab="${key}"]`);
  await page.waitFor(
    `document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(key)}`,
    `administration ${key} tab`,
    30000,
  );
  await sleep(400);
}

/**
 * One read of whatever the shown tab painted, taken from the live nodes only.
 *
 * Every field is reported with the attributes the product put on it - the placeholder is the
 * printed range, data-admin-limit-outside is the out-of-range mark - so the assertions judge the
 * paint rather than a table this harness carries beside the product.
 */
const paintedState = `(() => {
  const host = document.querySelector("[data-administration-page]");
  const body = host?.querySelector("[data-admin-body]");
  const form = host?.querySelector("[data-admin-preferences-form]");
  const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
  const limits = (group) => [...(host?.querySelectorAll('[data-admin-limit="' + group + '"]') ?? [])]
    .map((f) => ({
      key: f.dataset.adminLimitKey,
      name: f.name,
      value: f.value,
      placeholder: f.getAttribute("placeholder"),
      disabled: f.disabled,
      outside: f.dataset.adminLimitOutside === "true",
    }));
  const select = (attr) => {
    const node = host?.querySelector("select[" + attr + "]");
    return node ? {
      value: node.value,
      disabled: node.disabled,
      options: [...node.options].map((o) => o.value),
      labels: [...node.options].map((o) => o.textContent.replace(/\\s+/g, " ").trim()),
    } : null;
  };
  const abbrev = [...(host?.querySelectorAll("[data-admin-abbreviation]") ?? [])].map((f) => ({
    key: f.dataset.adminAbbreviation,
    name: f.name,
    value: f.value,
    maxlength: f.getAttribute("maxlength"),
    disabled: f.disabled,
  }));
  const calendar = host?.querySelector("[data-admin-use-assigned-calendar]");
  const factor = host?.querySelector("[data-admin-ev-performance-factor]");
  const fieldset = host?.querySelector("[data-admin-earned-value-section]");
  return {
    activeTab: body?.dataset.adminActiveTab ?? null,
    idLengths: limits("id-lengths"),
    timePeriods: limits("time-periods"),
    abbreviations: abbrev,
    useAssignedCalendar: calendar
      ? { checked: calendar.checked, disabled: calendar.disabled }
      : null,
    earnedSection: fieldset ? {
      legend: text(fieldset.querySelector("legend")),
      controls: fieldset.querySelectorAll("input,select").length,
    } : null,
    evPerformance: select("data-admin-ev-performance-technique"),
    evEtc: select("data-admin-ev-etc-technique"),
    evMode: select("data-admin-ev-calculation-mode"),
    evFactor: factor ? { value: factor.value, maxlength: factor.getAttribute("maxlength"), disabled: factor.disabled } : null,
    idHint: text(host?.querySelector("[data-admin-id-lengths-hint]")),
    timeHint: text(host?.querySelector("[data-admin-time-periods-hint]")),
    abbrevHint: text(host?.querySelector("[data-admin-abbreviation-hint]")),
    evHint: text(host?.querySelector("[data-admin-earned-value-hint]")),
    meta: text(form?.querySelector("[data-admin-preferences-meta]")),
    save: Boolean(form?.querySelector('button[type="submit"]')),
    notice: text(document.querySelector("[data-admin-notice]")),
    tabButtons: [...(host?.querySelectorAll("[data-admin-tab]") ?? [])].map((b) => b.dataset.adminTab),
  };
})()`;

/** The stored row as the server answers it, read on the page's own session. */
async function readPreferencesRow(page) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(PREFS_URL)}, { credentials: "same-origin" });
    const body = await response.json().catch(() => null);
    return {
      status: response.status,
      contract: body?.contract_version ?? null,
      revision: body?.revision ?? null,
      updatedBy: body?.updated_by ?? null,
      idLengths: body?.id_lengths ?? null,
      timePeriods: body?.time_periods ?? null,
      earnedValue: body?.earned_value ?? null,
      earnedValueLabels: body?.earned_value_labels ?? null,
      summarizePeriods: body?.summarize_periods ?? null,
      dataLimits: body?.data_limits ?? null,
      keys: body ? Object.keys(body) : [],
    };
  })()`, { awaitPromise: true });
}

/**
 * Submit whichever Administration tab is showing and return the notices it painted.
 *
 * Measured on this family (ADM-004d, D:\\Temp\\row84\\cs-1.log): the save paints its notice and the
 * next repaint replaces the whole window, so an observer armed before the submit is the observation.
 * Waiting on the node races the remount and loses.
 */
async function saveAdminPreferences(page) {
  const armed = await page.evaluate(`(() => {
    if (!document.querySelector("[data-administration-page]")) return false;
    window.__apNotices = [];
    const read = () => {
      const node = document.querySelector("[data-admin-notice]");
      const text = (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (text && window.__apNotices[window.__apNotices.length - 1] !== text) window.__apNotices.push(text);
    };
    read();
    window.__apObserver = new MutationObserver(read);
    window.__apObserver.observe(document.body, { childList: true, subtree: true });
    return true;
  })()`);
  assert(armed, "the Administration window is missing");
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector('[data-administration-page] [data-admin-preferences-form]');
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  assert(submitted, "the shown tab's preferences form is missing");
  await page.waitFor(
    `/saved|not saved/i.test((window.__apNotices ?? []).join(" | "))`,
    "preferences save notice",
    25000,
  );
  await page.waitFor(`(() => {
    const body = document.querySelector('[data-administration-page] [data-admin-body]');
    return Boolean(body) && Boolean(body.querySelector('[data-admin-preferences-form]'));
  })()`, "remounted preferences form", 30000);
  await sleep(1200);
  return page.evaluate(`(() => {
    window.__apObserver?.disconnect();
    return {
      notices: window.__apNotices ?? [],
      activeTab: document.querySelector('[data-administration-page] [data-admin-body]')?.dataset.adminActiveTab ?? null,
    };
  })()`);
}

/**
 * A write the dialog will not make on its own: the same route, a revision the row no longer holds.
 *
 * The body is the read row fed back with only the guard changed, so the refusal can only be about
 * the guard - nothing else in the payload differs from a state the server has already accepted.
 */
async function stalePreferencesPut(page, revision) {
  return page.evaluate(`(async (expected) => {
    const read = await fetch(${JSON.stringify(PREFS_URL)}, { credentials: "same-origin" });
    const row = await read.json();
    const derived = ["revision", "contract_version", "updated_by", "updated_at",
      "earned_value_labels", "summarize_periods_modes", "online_help_enabled",
      "industry_terminology", "industry_startup_window", "industry_labels"];
    const body = {};
    for (const key of Object.keys(row)) if (!derived.includes(key)) body[key] = row[key];
    body.expected_revision = expected;
    const response = await fetch(${JSON.stringify(PREFS_URL)}, {
      method: "PUT",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    const text = await response.text();
    let json = null;
    try { json = JSON.parse(text); } catch { json = null; }
    return {
      status: response.status,
      code: json?.code ?? null,
      kind: json?.details?.kind ?? null,
      keys: json ? Object.keys(json).slice(0, 8) : [],
      body: text.slice(0, 160),
    };
  })(${JSON.stringify(revision)})`, { awaitPromise: true });
}

/**
 * A write the dialog cannot make on its own: the same route, an abbreviation over CUBI's bound.
 *
 * The browser path never produces this request - workspace-administration.ts:8338 slices the draft to
 * ADMIN_TIME_PERIOD_ABBREVIATION_MAX before the payload is built - so asking the route directly is
 * the only way to learn whether the store trims the value or refuses it. The body is the read row
 * fed back with one field lengthened and the row's own revision, so the answer can only be about
 * that field.
 */
async function overLongAbbreviationPut(page, value, revision) {
  return page.evaluate(`(async (payload) => {
    const read = await fetch(${JSON.stringify(PREFS_URL)}, { credentials: "same-origin" });
    const row = await read.json();
    const derived = ["revision", "contract_version", "updated_by", "updated_at",
      "earned_value_labels", "summarize_periods_modes", "online_help_enabled",
      "industry_terminology", "industry_startup_window", "industry_labels"];
    const body = {};
    for (const key of Object.keys(row)) if (!derived.includes(key)) body[key] = row[key];
    body.time_periods = { ...(body.time_periods ?? {}), abbreviation_week: payload.value };
    body.expected_revision = payload.revision;
    const response = await fetch(${JSON.stringify(PREFS_URL)}, {
      method: "PUT",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    const text = await response.text();
    let json = null;
    try { json = JSON.parse(text); } catch { json = null; }
    return {
      status: response.status,
      code: json?.code ?? null,
      kind: json?.details?.kind ?? null,
      limit: json?.details?.limit ?? null,
      typedLength: payload.value.length,
      body: text.slice(0, 160),
    };
  })(${JSON.stringify({ value, revision })})`, { awaitPromise: true });
}

async function main() {
  let witness = null;
  let chrome = null;
  let threw = null;
  let report = null;
  const root = baseUrl?.replace(/\/$/, "") ?? null;

  try {
    witness = await ensurePreview(root, log);
    const origin = witness.baseUrl;
    await waitForHttp(`${origin}/preview/health`, 20000);

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push({
        text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception",
        scenario: active,
      });
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push({
        text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "),
        scenario: active,
      });
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const target = params.request?.url ?? "";
      const method = params.request?.method ?? "";
      if (!target.includes("/api/")) return;
      if (target.includes(PREFS_PATH)) {
        if (method === "GET") preferenceReads.push({ method, url: target });
        else preferenceWrites.push({ method, url: target, scenario: active });
      } else if (["POST", "PUT", "PATCH", "DELETE"].includes(method)
        && /\/api\/projects\/[^/]+\/(open|close)$/.test(target)) {
        sessionWrites.push({ method, url: target });
      } else if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
        otherWrites.push({ method, url: target });
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (!target.includes("/api/")) return;
      if (params.response.status >= 400) {
        apiFailures.push({ url: target, status: params.response.status, scenario: active });
      }
    });

    report = {
      contract: "cubi-admin-preferences-three-tabs-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "parity ledger 4/8/28 family - ADM-004k's residual: the ID Lengths, Time Periods and Earned Value surfaces no browser had painted and submitted",
      clauses: [
        "the ID Lengths tab paints six ceilings in their printed order at 1-40, the Time Periods tab paints its four factors at 1-24/1-168/1-744/1-8784 with the mode checkbox and five abbreviation fields, and the Earned Value section paints its three selects and PF field inside the Preferences form",
        "one ceiling typed in the browser reaches the stored row, the tab reads it back after a reload, and the five siblings of the same tab keep their values because the client sends the group",
        "a factor and an abbreviation typed together land in one write, thirteen typed characters stay in the box, store as the draft's twelve-character slice, and the same thirteen sent straight to the route are refused at 400 instead of trimmed; the checkbox state the tab prints is the state the row holds",
        "the three Earned Value sections reach the row and the server answers with the printed labels of ch. 14 p. 57 for the choices stored",
        "a number outside the printed range is refused by the served route, the notice names the field, the box is marked, and the stored row and its revision do not move",
        "one row carries all three surfaces under one guard: a stale write is refused as a conflict and the dialog's next save succeeds on the reloaded revision",
      ],
      project: PROJECT,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      preferenceWrites,
      preferenceReads,
      sessionWrites,
      otherWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "the admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 90000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1200);
    // Every label asserted below is the client's English half; the workspace starts in Persian.
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);
    await sleep(1500);

    const rowBefore = await readPreferencesRow(page);
    assert(rowBefore.status === 200, `preferences read failed: ${rowBefore.status}`);
    let revision = rowBefore.revision;

    await scenario("01", "the three surfaces paint their printed fields, ranges and pages, and reading writes nothing", async () => {
      await openAdministration(page);
      await openAdminTab(page, "id-lengths");
      const ids = await page.evaluate(paintedState);
      assert(ids.activeTab === "id-lengths", `active tab: ${ids.activeTab}`);
      assert(ids.save === true, "the admin persona has no Save control");
      assert(JSON.stringify(ids.idLengths.map((f) => f.key)) === JSON.stringify(ID_LENGTH_FIELDS),
        `the six ceilings are painted in the printed order: ${JSON.stringify(ids.idLengths.map((f) => f.key))}`);
      for (const field of ids.idLengths) {
        assert(field.placeholder === "1-40", `${field.key} placeholder: ${field.placeholder}`);
        assert(field.value === "40", `${field.key} should hold the shipped 40 on a fresh preview: ${JSON.stringify(field)}`);
        assert(field.disabled === false && field.outside === false, `${field.key} state: ${JSON.stringify(field)}`);
      }
      assert(/p\. 87 bounds every field of this tab from 1 to 40/.test(ids.idHint), `id-lengths hint: ${ids.idHint.slice(0, 200)}`);
      assert(/^Revision \d+$/.test(ids.meta), `meta: ${ids.meta}`);
      await capture(page, "01-id-lengths-tab");

      await openAdminTab(page, "time-periods");
      const times = await page.evaluate(paintedState);
      assert(times.activeTab === "time-periods", `active tab: ${times.activeTab}`);
      assert(JSON.stringify(times.timePeriods.map((f) => f.key)) === JSON.stringify(TIME_PERIOD_FACTORS.map(([k]) => k)),
        `the four factors are painted in the printed order: ${JSON.stringify(times.timePeriods.map((f) => f.key))}`);
      for (const [key, range, value] of TIME_PERIOD_FACTORS) {
        const field = times.timePeriods.find((f) => f.key === key);
        assert(field, `${key} is not painted`);
        assert(field.placeholder === range, `${key} placeholder: ${field.placeholder} expected ${range}`);
        assert(field.value === String(value), `${key} default: ${field.value} expected ${value}`);
      }
      assert(JSON.stringify(times.abbreviations.map((f) => f.key)) === JSON.stringify(ABBREVIATION_KEYS),
        `five abbreviation fields: ${JSON.stringify(times.abbreviations.map((f) => f.key))}`);
      for (const field of times.abbreviations) {
        assert(field.maxlength === "12", `${field.key} maxlength: ${field.maxlength}`);
      }
      assert(times.useAssignedCalendar?.checked === true, `the shipped mode is marked: ${JSON.stringify(times.useAssignedCalendar)}`);
      assert(/p\. 173 prints both modes/.test(times.timeHint), `time-periods hint: ${times.timeHint.slice(0, 200)}`);
      assert(/the twelve-character guard on these five fields is CUBI's own storage limit, not a printed one/.test(times.abbrevHint),
        `abbreviation hint: ${times.abbrevHint.slice(0, 240)}`);
      await capture(page, "01-time-periods-tab");

      await openAdminTab(page, "preferences");
      const earned = await page.evaluate(paintedState);
      assert(earned.activeTab === "preferences", `active tab: ${earned.activeTab}`);
      assert(earned.earnedSection !== null, "the Earned Value fieldset is not painted in the Preferences form");
      assert(/Earned Value/i.test(earned.earnedSection.legend), `legend: ${earned.earnedSection.legend}`);
      assert(earned.tabButtons.includes("id-lengths") && earned.tabButtons.includes("time-periods")
        && !earned.tabButtons.includes("earned-value"),
        `the dialog's tab buttons: ${JSON.stringify(earned.tabButtons)}`);
      assert(earned.evPerformance?.options.length === 5, `five performance techniques: ${JSON.stringify(earned.evPerformance?.options)}`);
      assert(earned.evEtc?.options.length === 5 && earned.evEtc.options.includes("USER_PF"),
        `five ETC techniques including PF =: ${JSON.stringify(earned.evEtc?.options)}`);
      assert(earned.evMode?.options.length === 3, `three calculation modes: ${JSON.stringify(earned.evMode?.options)}`);
      assert(earned.evFactor !== null, "the PF field is not painted");
      assert(/ch\. 14 p\. 57/.test(earned.evHint), `earned-value hint names its page: ${earned.evHint.slice(0, 200)}`);
      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      assert(puts === 0, `reading the tabs wrote the preferences row: ${JSON.stringify(preferenceWrites)}`);
      await capture(page, "01-earned-value-section");
      return {
        idLengthFields: ids.idLengths.map((f) => `${f.key}=${f.value}/${f.placeholder}`),
        timePeriodFactors: times.timePeriods.map((f) => `${f.key}=${f.value}/${f.placeholder}`),
        abbreviationFields: times.abbreviations.map((f) => `${f.key}="${f.value}" max=${f.maxlength}`),
        useAssignedCalendar: times.useAssignedCalendar.checked,
        earnedControls: earned.earnedSection.controls,
        earnedTabButtonAbsent: !earned.tabButtons.includes("earned-value"),
        tabButtons: earned.tabButtons,
        meta: earned.meta,
        storedRevision: rowBefore.revision,
        storedContract: rowBefore.contract,
        storedKeys: rowBefore.keys.length,
        preferencesReads: preferenceReads.length,
        preferencesPuts: puts,
      };
    });

    await scenario("02", "one ID ceiling typed in the browser reaches the row, survives a reload, and leaves its five siblings alone", async () => {
      await openAdminTab(page, "id-lengths");
      await page.setInput('[data-administration-page] input[data-admin-limit-key="activityId"]', "7");
      await sleep(400);
      const shown = await page.evaluate(paintedState);
      const painted = shown.idLengths.find((f) => f.key === "activityId");
      assert(painted?.value === "7", `the draft lost the typing: ${JSON.stringify(painted)}`);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((t) => /Preferences saved/i.test(t)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      const afterSave = await readPreferencesRow(page);
      assert(afterSave.revision === revision + 1, `revision moved ${revision} -> ${afterSave.revision}`);
      assert(afterSave.idLengths?.activity_id === 7, `stored activity_id: ${JSON.stringify(afterSave.idLengths)}`);
      const untouched = ID_LENGTH_FIELDS.filter((k) => k !== "activityId")
        .map((k) => k.replace(/([A-Z])/g, "_$1").toLowerCase());
      assert(untouched.every((key) => afterSave.idLengths?.[key] === 40),
        `the whole-group send lost a sibling: ${JSON.stringify(afterSave.idLengths)}`);
      revision = afterSave.revision;

      // The reload half of the cycle: a fresh document, the tab opened again by hand, the ceiling
      // read from the row it was written to. The activity grid is the reload's own readiness mark -
      // the Administration window is not expected to reopen by itself, and scenario 02 says so.
      await page.reload(`#cp-activity-grid tbody tr[data-activity-id]`, "workspace after reload");
      await sleep(1500);
      const windowGone = await page.evaluate(
        `Boolean(document.querySelector("[data-administration-page] [data-admin-body]"))`,
      );
      await openAdministration(page);
      await openAdminTab(page, "id-lengths");
      const repainted = await page.evaluate(paintedState);
      const readBack = repainted.idLengths.find((f) => f.key === "activityId");
      assert(readBack?.value === "7", `after reload the field paints ${JSON.stringify(readBack)}`);
      assert(readBack?.outside === false, `a value inside the printed range is marked: ${JSON.stringify(readBack)}`);
      assert(repainted.meta === `Revision ${revision}`, `painted revision: ${repainted.meta}`);
      await capture(page, "02-activity-id-after-reload");
      return {
        typed: "activityId 40 -> 7",
        notices: saved.notices,
        revisionAfter: afterSave.revision,
        storedActivityId: afterSave.idLengths?.activity_id,
        siblingsHeld: untouched.map((key) => `${key}=${afterSave.idLengths?.[key]}`),
        repaintedAfterReload: `${readBack.key}=${readBack.value}`,
        reloadedFromScratch: windowGone === false,
        paintedMeta: repainted.meta,
        updatedBy: afterSave.updatedBy,
      };
    });

    await scenario("03", "a factor, an abbreviation and a thirteen-character attempt round-trip through the Time Periods tab", async () => {
      await openAdminTab(page, "time-periods");
      await page.setInput('[data-administration-page] input[data-admin-limit-key="hoursPerWeek"]', "35");
      await page.setInput('[data-administration-page] [data-admin-abbreviation="abbreviationDay"]', "dd");
      // A scripted value bypasses the maxlength attribute on purpose: what has to bound it is the
      // draft's own slice and the store's guard, so the witness tests the guard rather than the attribute.
      await page.setInput('[data-administration-page] [data-admin-abbreviation="abbreviationWeek"]', OVER_LONG_ABBREVIATION);
      const beforeSave = await page.evaluate(paintedState);
      const week = beforeSave.abbreviations.find((f) => f.key === "abbreviationWeek");
      assert(week?.value === OVER_LONG_ABBREVIATION,
        `the typed box should still hold all thirteen until a Save: ${JSON.stringify(week)}`);
      assert(week?.maxlength === "12", `the box lost its printed guard attribute: ${week?.maxlength}`);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((t) => /Preferences saved/i.test(t)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      const afterSave = await readPreferencesRow(page);
      assert(afterSave.revision === revision + 1, `revision moved ${revision} -> ${afterSave.revision}`);
      assert(afterSave.timePeriods?.hours_per_week === 35, `stored hours_per_week: ${JSON.stringify(afterSave.timePeriods)}`);
      assert(afterSave.timePeriods?.abbreviation_day === "dd", `stored abbreviation_day: ${afterSave.timePeriods?.abbreviation_day}`);
      assert(afterSave.timePeriods?.abbreviation_week === TRIMMED_ABBREVIATION,
        `thirteen typed characters store as the draft's twelve-character slice: ${JSON.stringify(afterSave.timePeriods?.abbreviation_week)}`);
      assert(afterSave.timePeriods?.hours_per_day === 8 && afterSave.timePeriods?.hours_per_month === 160
        && afterSave.timePeriods?.hours_per_year === 2080,
        `the merge over defaults reset an untouched factor: ${JSON.stringify(afterSave.timePeriods)}`);
      assert(afterSave.timePeriods?.use_assigned_calendar_hours === true,
        `the untouched checkbox moved: ${JSON.stringify(afterSave.timePeriods)}`);
      revision = afterSave.revision;
      await openAdminTab(page, "preferences");
      await openAdminTab(page, "time-periods");
      const repainted = await page.evaluate(paintedState);
      assert(repainted.timePeriods.find((f) => f.key === "hoursPerWeek")?.value === "35",
        `after leaving and returning the factor paints ${JSON.stringify(repainted.timePeriods)}`);
      assert(repainted.abbreviations.find((f) => f.key === "abbreviationDay")?.value === "dd",
        "the abbreviation did not survive the tab switch");
      assert(repainted.abbreviations.find((f) => f.key === "abbreviationWeek")?.value === TRIMMED_ABBREVIATION,
        "the trimmed abbreviation did not survive the tab switch");
      assert(repainted.useAssignedCalendar?.checked === true, "the repaint unmarked the stored mode");
      // The third layer: the box holds thirteen, the draft stored twelve, and the route itself is
      // never asked the thirteen. Asked directly, it refuses them - so the twelve is a guard CUBI
      // enforces on the server too, and the client's silent slice is what keeps a browser user from
      // ever seeing that refusal. p. 173 prints no length for these fields, so both halves are CUBI's.
      const overLong = await overLongAbbreviationPut(page, OVER_LONG_ABBREVIATION, revision);
      assert(overLong.status === 400, `a thirteen-character abbreviation answered ${JSON.stringify(overLong)}`);
      assert(overLong.code === "ADMIN_TIME_PERIOD_ABBREVIATION_TOO_LONG", `over-long code: ${JSON.stringify(overLong)}`);
      assert(overLong.kind === "abbreviation_week" && overLong.limit === 12,
        `the refusal does not name the field and its bound: ${JSON.stringify(overLong)}`);
      const afterRefusal = await readPreferencesRow(page);
      assert(afterRefusal.revision === revision, `the refused write moved the row to ${afterRefusal.revision}`);
      assert(afterRefusal.timePeriods?.abbreviation_week === TRIMMED_ABBREVIATION,
        `the refused write trimmed instead of refusing: ${JSON.stringify(afterRefusal.timePeriods)}`);
      await capture(page, "03-time-periods-after-roundtrip");
      return {
        typed: ["hoursPerWeek 40 -> 35", 'abbreviationDay "d" -> "dd"',
          `abbreviationWeek ${OVER_LONG_ABBREVIATION.length} characters typed`],
        storedHours: TIME_PERIOD_FACTORS.map(([k, , ]) => `${k}=${afterSave.timePeriods?.[k.replace(/([A-Z])/g, "_$1").toLowerCase()]}`),
        storedAbbreviations: ABBREVIATION_KEYS.map((k) => `${k}="${afterSave.timePeriods?.[k.replace(/([A-Z])/g, "_$1").toLowerCase()]}"`),
        weekLength: afterSave.timePeriods?.abbreviation_week?.length,
        boxHeldBeforeSave: `${week?.value.length} characters, maxlength ${week?.maxlength}`,
        routeRefusal: { status: overLong.status, code: overLong.code, kind: overLong.kind, limit: overLong.limit },
        rowAfterRefusal: `${afterRefusal.timePeriods?.abbreviation_week} at revision ${afterRefusal.revision}`,
        useAssignedCalendar: afterSave.timePeriods?.use_assigned_calendar_hours,
        revisionAfter: afterSave.revision,
        repainted: repainted.timePeriods.map((f) => `${f.key}=${f.value}`),
      };
    });

    await scenario("04", "the three Earned Value sections reach the row and the server answers with the printed labels", async () => {
      await openAdminTab(page, "preferences");
      const painted = await page.evaluate(paintedState);
      assert(painted.earnedSection !== null, "the Earned Value fieldset vanished from the Preferences tab");
      await page.setSelect('[data-administration-page] select[data-admin-ev-performance-technique]', "WBS_MILESTONE");
      await page.setSelect('[data-administration-page] select[data-admin-ev-etc-technique]', "USER_PF");
      await page.setInput('[data-administration-page] [data-admin-ev-performance-factor]', "1.5");
      await page.setSelect('[data-administration-page] select[data-admin-ev-calculation-mode]', "PLANNED_VALUES_CURRENT_DATES");
      await sleep(400);
      const drafted = await page.evaluate(paintedState);
      assert(drafted.evFactor?.value === "1.5", `the PF field lost the typing: ${JSON.stringify(drafted.evFactor)}`);
      // p. 57 gives the factor to "PF =" alone, so the note must not be the no-factor refusal once
      // one is typed - the sentence the tab shows is the one for the stored choice.
      assert(!/is chosen with no factor typed/.test(drafted.evHint),
        `the tab still claims a missing factor: ${drafted.evHint.slice(0, 220)}`);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((t) => /Preferences saved/i.test(t)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      const afterSave = await readPreferencesRow(page);
      assert(afterSave.revision === revision + 1, `revision moved ${revision} -> ${afterSave.revision}`);
      assert(afterSave.earnedValue?.performance_technique === "WBS_MILESTONE", `stored technique: ${JSON.stringify(afterSave.earnedValue)}`);
      assert(afterSave.earnedValue?.etc_technique === "USER_PF", `stored ETC technique: ${JSON.stringify(afterSave.earnedValue)}`);
      assert(String(afterSave.earnedValue?.performance_factor) === "1.5", `stored PF: ${JSON.stringify(afterSave.earnedValue?.performance_factor)}`);
      assert(afterSave.earnedValue?.calculation_mode === "PLANNED_VALUES_CURRENT_DATES", `stored mode: ${JSON.stringify(afterSave.earnedValue)}`);
      assert(afterSave.earnedValueLabels?.etc_technique === "PF =",
        `the server's own label for the stored choice: ${JSON.stringify(afterSave.earnedValueLabels)}`);
      // Earned Value merges over the stored row, so the summarization section of the same tab is
      // untouched by a payload that never names it - the asymmetry the ceilings do not have.
      assert(afterSave.summarizePeriods !== null, "the summarization section vanished from the row");
      assert(JSON.stringify(afterSave.summarizePeriods) === JSON.stringify(rowBefore.summarizePeriods),
        `a body naming only earned_value rewrote summarize_periods: ${JSON.stringify(afterSave.summarizePeriods)} vs ${JSON.stringify(rowBefore.summarizePeriods)}`);
      revision = afterSave.revision;
      await openAdminTab(page, "id-lengths");
      await openAdminTab(page, "preferences");
      const repainted = await page.evaluate(paintedState);
      assert(repainted.evPerformance?.value === "WBS_MILESTONE" && repainted.evEtc?.value === "USER_PF",
        `after a tab switch the selects paint ${JSON.stringify({ p: repainted.evPerformance?.value, e: repainted.evEtc?.value })}`);
      assert(repainted.evFactor?.value === "1.5", `the PF field repaints ${JSON.stringify(repainted.evFactor)}`);
      assert(/Use WBS Milestones/.test(repainted.evHint) || /planned value/i.test(repainted.evHint),
        `the note does not restate the stored choices: ${repainted.evHint.slice(0, 220)}`);
      await capture(page, "04-earned-value-after-roundtrip");
      return {
        paintedDefaults: {
          performance: painted.evPerformance?.value,
          etc: painted.evEtc?.value,
          mode: painted.evMode?.value,
          factor: painted.evFactor?.value,
        },
        stored: afterSave.earnedValue,
        labels: afterSave.earnedValueLabels,
        summarizePeriodsHeld: afterSave.summarizePeriods,
        revisionAfter: afterSave.revision,
        repaintedAfterTabSwitch: {
          performance: repainted.evPerformance?.value,
          etc: repainted.evEtc?.value,
          mode: repainted.evMode?.value,
          factor: repainted.evFactor?.value,
        },
        hint: repainted.evHint.slice(0, 200),
      };
    });

    await scenario("05", "a number outside the printed range is refused by the served route, marks its box, and writes nothing", async () => {
      await openAdminTab(page, "id-lengths");
      await page.setInput('[data-administration-page] input[data-admin-limit-key="projectId"]', "41");
      await sleep(300);
      const idRefusal = await saveAdminPreferences(page);
      const idNotice = idRefusal.notices.find((t) => /not saved/i.test(t)) ?? "";
      assert(/ADMIN_ID_LENGTH_OUT_OF_RANGE/.test(idNotice), `id-length refusal: ${idNotice.slice(0, 200)}`);
      assert(/Project ID maximum characters/.test(idNotice),
        `the refusal should name the field it refused: ${idNotice.slice(0, 200)}`);
      const afterIdRefusal = await readPreferencesRow(page);
      assert(afterIdRefusal.revision === revision, `a refusal moved the revision to ${afterIdRefusal.revision}`);
      assert(afterIdRefusal.idLengths?.project_id === 40, `a refusal stored 41: ${JSON.stringify(afterIdRefusal.idLengths)}`);
      const marked = await page.evaluate(paintedState);
      const projectId = marked.idLengths.find((f) => f.key === "projectId");
      assert(projectId?.value === "41" && projectId?.outside === true,
        `the refused box is not shown as typed and marked: ${JSON.stringify(projectId)}`);
      assert(marked.meta === `Revision ${revision}`, `the painted guard moved: ${marked.meta}`);
      await capture(page, "05-id-length-refusal-marked");

      await page.setInput('[data-administration-page] input[data-admin-limit-key="projectId"]', "40");
      await sleep(300);
      await openAdminTab(page, "time-periods");
      await page.setInput('[data-administration-page] input[data-admin-limit-key="hoursPerDay"]', "99");
      await sleep(300);
      const hoursRefusal = await saveAdminPreferences(page);
      const hoursNotice = hoursRefusal.notices.find((t) => /not saved/i.test(t)) ?? "";
      assert(/ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE/.test(hoursNotice), `hours refusal: ${hoursNotice.slice(0, 200)}`);
      assert(/Hours\/Day/.test(hoursNotice), `the hours refusal should name its factor: ${hoursNotice.slice(0, 200)}`);
      const afterHoursRefusal = await readPreferencesRow(page);
      assert(afterHoursRefusal.revision === revision, `a refusal moved the revision to ${afterHoursRefusal.revision}`);
      assert(afterHoursRefusal.timePeriods?.hours_per_day === 8, `a refusal stored 99: ${JSON.stringify(afterHoursRefusal.timePeriods)}`);
      const hoursMarked = await page.evaluate(paintedState);
      const perDay = hoursMarked.timePeriods.find((f) => f.key === "hoursPerDay");
      assert(perDay?.value === "99" && perDay?.outside === true, `the refused factor is not marked: ${JSON.stringify(perDay)}`);
      assert(perDay?.placeholder === "1-24", `the printed range vanished from the refused box: ${perDay?.placeholder}`);
      // Put the draft back on the stored number so the next scenario's save is a clean write.
      await page.setInput('[data-administration-page] input[data-admin-limit-key="hoursPerDay"]', "8");
      await sleep(300);
      await capture(page, "05-time-period-refusal-marked");
      return {
        idNotice: idNotice.slice(0, 180),
        idStoredProjectId: afterIdRefusal.idLengths?.project_id,
        idPaintedProjectId: projectId?.value,
        idBoxMarked: projectId?.outside,
        hoursNotice: hoursNotice.slice(0, 180),
        hoursStoredPerDay: afterHoursRefusal.timePeriods?.hours_per_day,
        hoursPaintedPerDay: perDay?.value,
        hoursBoxMarked: perDay?.outside,
        revisionUnchanged: afterHoursRefusal.revision,
        paintedMeta: hoursMarked.meta,
      };
    });

    await scenario("06", "one row, one guard: a stale write conflicts, the dialog saves on the reloaded revision, and nothing else was written", async () => {
      const stale = await stalePreferencesPut(page, Math.max(0, revision - 2));
      assert(stale.status === 409, `a stale write answered ${stale.status} ${JSON.stringify(stale)}`);
      assert(stale.code === "ADMIN_PREFERENCES_REVISION_CONFLICT", `stale write code: ${JSON.stringify(stale)}`);
      const afterConflict = await readPreferencesRow(page);
      assert(afterConflict.revision === revision, `the refused write moved the row to ${afterConflict.revision}`);
      assert(afterConflict.idLengths?.activity_id === 7, `the refused write rewrote the ceiling: ${JSON.stringify(afterConflict.idLengths)}`);
      assert(afterConflict.timePeriods?.abbreviation_week === TRIMMED_ABBREVIATION,
        `the refused write reset the trimmed abbreviation: ${JSON.stringify(afterConflict.timePeriods)}`);

      await openAdministration(page);
      await openAdminTab(page, "id-lengths");
      await page.setInput('[data-administration-page] input[data-admin-limit-key="roleId"]', "12");
      await sleep(400);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((t) => /Preferences saved/i.test(t)), `no saved notice after the conflict: ${JSON.stringify(saved.notices)}`);
      const finalRow = await readPreferencesRow(page);
      assert(finalRow.revision === revision + 1, `revision moved ${revision} -> ${finalRow.revision}`);
      assert(finalRow.idLengths?.role_id === 12, `stored role_id: ${JSON.stringify(finalRow.idLengths)}`);
      assert(finalRow.idLengths?.activity_id === 7 && finalRow.timePeriods?.hours_per_week === 35
        && finalRow.earnedValue?.performance_factor === "1.5",
        `the last write reset an earlier tab: ${JSON.stringify({ i: finalRow.idLengths, t: finalRow.timePeriods, e: finalRow.earnedValue })}`);
      revision = finalRow.revision;
      await openAdminTab(page, "time-periods");
      const finalPaint = await page.evaluate(paintedState);
      assert(finalPaint.meta === `Revision ${revision}`, `the dialog still shows ${finalPaint.meta}`);
      await capture(page, "06-row-after-the-witness");

      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      const gets = preferenceReads.length;
      assert(puts === 8, `expected eight preferences PUTs (one save in 02, a save and the over-length probe in 03, one save in 04, two refusals in 05, the stale probe and the final save in 06), saw ${puts}: ${JSON.stringify(preferenceWrites)}`);
      assert(preferenceWrites.filter((entry) => entry.scenario === "03").length === 2,
        `the over-length probe is not on the wire: ${JSON.stringify(preferenceWrites.map((e) => `${e.scenario}/${e.method}`))}`);
      assert(gets >= 6, `the row was read back only ${gets} times`);
      assert(otherWrites.length === 0, `something else was written: ${JSON.stringify(otherWrites)}`);
      assert(sessionWrites.every((entry) => /\/(open|close)$/.test(entry.url)),
        `unexpected session writes: ${JSON.stringify(sessionWrites)}`);
      assert(sessionWrites.length >= 1, "the workspace never opened the project");
      const stringExceptions = exceptions.map((entry) => entry.text ?? String(entry));
      assert(stringExceptions.length === 0, `page exceptions: ${JSON.stringify(stringExceptions).slice(0, 400)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors).slice(0, 400)}`);
      return {
        staleProbe: `${stale.status} ${stale.code}`,
        revisionAfterConflict: afterConflict.revision,
        revisionAfterDialogSave: finalRow.revision,
        storedAtTheEnd: {
          activity_id: finalRow.idLengths?.activity_id,
          project_id: finalRow.idLengths?.project_id,
          role_id: finalRow.idLengths?.role_id,
          hours_per_day: finalRow.timePeriods?.hours_per_day,
          hours_per_week: finalRow.timePeriods?.hours_per_week,
          abbreviation_day: finalRow.timePeriods?.abbreviation_day,
          abbreviation_week: finalRow.timePeriods?.abbreviation_week,
          etc_technique: finalRow.earnedValue?.etc_technique,
          performance_factor: finalRow.earnedValue?.performance_factor,
        },
        preferencesPuts: puts,
        preferencesReads: gets,
        otherWrites: 0,
        sessionWrites: sessionWrites.map((entry) => `${entry.method} ${entry.url.replace(/^.*\/api\//, "api/")}`),
        exceptions: 0,
        consoleErrors: 0,
        paintedMeta: finalPaint.meta,
      };
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way CB-58 pins it: a preview stopped after the artifact is
    // serialised can keep the runner's port while the stamp certifies only the survivors.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // A leg that threw never records itself, and stampWitnessReport would certify the surviving
      // legs as passed. The CI verdict step reads that as GREEN, so an aborted run is recorded as
      // its missing legs failing instead - the contract is six named scenarios.
      for (const id of SCENARIO_IDS) {
        if (scenarios.some((entry) => entry.id === id)) continue;
        scenarios.push({
          id,
          name: `${id} did not complete`,
          at: new Date().toISOString(),
          status: "failed",
          reason: String(threw?.message ?? threw ?? "the run stopped before this scenario").slice(0, 300),
        });
      }
      // Three 400s and one 409 are the witness's own assertions, not noise. Attribution consumes them
      // against the scenario that asked for them (witness-boot.mjs:140-185) and leaves the judged field
      // holding only what it could not explain, which is what the CI gate reads
      // (docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs:106-109). So the judged field must
      // not be re-assigned after the call: the local green run booked exactly that mistake, and CI
      // refused its own artifact `apiFailures=4` on a walk that had claimed all four.
      const attribution = attributeWitnessNoise(report, "apiFailures", [
        { scenario: "03", urlPath: PREFS_PATH, status: 400, count: 1, reason: "the over-length abbreviation scenario 03 sends straight to the route to show the guard refuses rather than trims" },
        { scenario: "05", urlPath: PREFS_PATH, status: 400, count: 2, reason: "the ID-length and hours refusals scenario 05 asserts in the notice and on the box" },
        { scenario: "06", urlPath: PREFS_PATH, status: 409, count: 1, reason: "the stale-revision conflict scenario 06 asserts before its dialog save" },
      ]);
      report.noiseAttribution = attribution;
      assert(attribution.unclaimed === 0 && attribution.unusedClaims === 0,
        `noise the walk cannot account for: ${JSON.stringify(attribution)}`);
      assert(report.apiFailures.length === 0,
        `the judged apiFailures field must shrink to the unexplained set, it holds ${report.apiFailures.length}`);
      report.scenarios = scenarios;
      report.screenshots = screenshots;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.preferenceWrites = preferenceWrites;
      report.preferenceReads = preferenceReads;
      report.sessionWrites = sessionWrites;
      report.otherWrites = otherWrites;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
      log(`noise: ${JSON.stringify(attribution)}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }
  if (threw) {
    log(`FAILED: ${threw?.stack ?? threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
