#!/usr/bin/env node
/**
 * RES-007 D4 — the future-bucket interval as a stored user preference, witnessed in the running preview.
 *
 * Help v26, Manually Planning Future Period Assignments > Future period bucket planning, printed
 * page 54 of 68 (G57535-02 pages.txt corpus 13618-13640, PDF 248-249): "your user preference setting
 * for 'Interval for time-distributed resource calculations' (User Preferences, Resource Analysis tab)
 * determines the minimum timescale interval in which you can enter or edit data ... if you display
 * daily timescale intervals, the buckets are not editable." The reference keeps that interval on the
 * user, and `src/construction_pm/resources/future_periods.py:90-92` says the same for CUBI: the unset
 * interval is the finest one and "the rule refuses nothing until a preference is" stored.
 *
 * assignments-v26.mjs already witnesses the rule itself (scenario 17 refuses an hour bucket under a
 * week interval) but only against the interval the request carried. This harness witnesses the half
 * that unit could not: that the interval is *stored* per user on Edit > User Preferences > Resource
 * Analysis, that the open grid adopts it without a reload, that a reopened window and a reloaded page
 * seed from it again, and that the bucket write the page makes carries it. It reads the same page
 * surfaces assignments-v26.mjs uses (`[data-assignment-panel='spreadsheet']`, `[data-bucket-refusal]`,
 * `[data-assignment-period-form]`) and imports nothing but the line-5-owned boot helpers, which it
 * does not modify.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/res007-interval-preference-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const ID_PREF = `AS-R7P-${stamp}-A`;
const RESOURCE = "RPS-CIVIL-CREW";
const ROLE = "RPS-ROLE-CIVIL";
const INTERVAL_FIELD = '[data-preference-tab="resource-analysis"]';
const prefsDialog = "dialog[data-desktop-dialog=user-preferences]";
const outDir = join(artifactsDir, "res007-interval-preference-v26");
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  `res007-interval-preference-v26-${new Date().toISOString().slice(0, 10)}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
const scenarios = [];
const screenshots = [];
let servedBundle = null;
let recoverPage = async () => {};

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
    await recoverPage();
  }
}

async function capture(page, name) {
  const file = `res007-interval-preference-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/** The page surfaces the interval touches, read in one pass so a scenario asserts on one repaint. */
const gridState = `(() => {
  const panel = document.querySelector("[data-assignment-panel='spreadsheet']");
  const refusal = document.querySelector("[data-bucket-refusal]");
  const form = document.querySelector("[data-assignment-period-form]");
  const rows = [...document.querySelectorAll("[data-assignment-period-row]")];
  return {
    panel: panel ? { interval: panel.dataset.bucketInterval ?? null, timescale: panel.dataset.bucketTimescale ?? null } : null,
    refusal: refusal ? { code: refusal.dataset.code ?? null, text: (refusal.textContent || "").trim() } : null,
    form: form ? {
      interval: form.querySelector('select[name="period-interval"]')?.value ?? null,
      timescale: form.querySelector('select[name="period-timescale"]')?.value ?? null,
      unitsDisabled: form.querySelector('input[name="period-units"]')?.disabled ?? null,
      submitDisabled: form.querySelector('button[type="submit"]')?.disabled ?? null,
    } : null,
    rows: rows.map((row) => ({
      start: row.dataset.periodStart,
      locked: row.dataset.bucketEditable === "false",
      editDisabled: row.querySelector("[data-assignment-action='period-edit']")?.disabled ?? null,
      deleteDisabled: row.querySelector("[data-assignment-action='period-delete']")?.disabled ?? null,
    })),
    notice: document.querySelector("[data-assignment-period-notice]")?.textContent?.trim() ?? null,
    selectedId: document.querySelector('[data-assignment-row][aria-selected="true"]')?.dataset.assignmentId ?? null,
    rowsOnRegister: rows.length,
  };
})()`;

/** The open preferences dialog's Resource Analysis tab, as the user sees it. */
const preferenceTab = `(() => {
  const dialog = document.querySelector(${JSON.stringify(prefsDialog)});
  const tab = dialog ? dialog.querySelector(${JSON.stringify(INTERVAL_FIELD)}) : null;
  if (!tab) return null;
  const select = tab.querySelector('select[name="resourceAnalysis.interval"]');
  return {
    legend: tab.querySelector("legend")?.textContent?.trim() ?? null,
    label: tab.querySelector("label span")?.textContent?.trim() ?? null,
    options: select ? [...select.querySelectorAll("option")].map((option) => option.value) : [],
    selected: select ? [...select.querySelectorAll("option")].filter((option) => option.selected).map((option) => option.value) : [],
    value: select?.value ?? null,
    note: tab.querySelector(".cp-dialog-note")?.textContent?.trim() ?? null,
  };
})()`;

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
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
    const host = document.querySelector("[data-assignments-page]");
    if (!host || !host.querySelector("[data-assignment-action='new']")) return false;
    if (host.querySelector(".cp-register-table-wrap")) return true;
    const empty = host.querySelector(":scope > .cp-calendar-empty");
    return Boolean(empty && !/Reading resource assignments/.test(empty.textContent || ""));
  })()`, "assignment register");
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

async function setPreference(page, controlSelector, value) {
  const changed = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(prefsDialog)});
    const control = dialog ? dialog.querySelector(${JSON.stringify(controlSelector)}) : null;
    if (!control) return false;
    control.value = ${JSON.stringify(String(value))};
    if (control.value !== ${JSON.stringify(String(value))}) return false;
    control.dispatchEvent(new Event("change", { bubbles: true }));
    control.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `preferences control ${controlSelector} did not accept ${value}`);
  await sleep(200);
}

async function applyPreferences(page) {
  await page.click(`${prefsDialog} [data-dialog-ok]`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(prefsDialog)})?.open`, "preferences dialog closed", 10000);
  await sleep(600);
}

async function createAssignment(page, spec) {
  await page.click('[data-assignment-action="new"]');
  await page.waitForSelector("[data-assignment-form]", "assignment create form");
  await sleep(200);
  const activities = await page.evaluate(`(() => {
    const select = document.querySelector('[data-assignment-form] select[name="activity-id"]');
    return select ? [...select.querySelectorAll("option")].map((option) => option.value).filter(Boolean) : [];
  })()`);
  assert(activities.length > 0, "the assignment form offers no real activity");
  const activityId = activities[0];
  await page.setInput('[data-assignment-form] input[name="assignment-id"]', spec.assignmentId);
  await page.setSelect('[data-assignment-form] select[name="activity-id"]', activityId);
  await page.setSelect('[data-assignment-form] select[name="resource-id"]', RESOURCE);
  await page.setInput('[data-assignment-form] input[name="role-id"]', ROLE);
  await page.setInput('[data-assignment-form] input[name="units"]', "8");
  await page.setInput('[data-assignment-form] input[name="unit"]', "hour");
  await page.setInput('[data-assignment-form] input[name="planned-cost"]', "1200.50");
  await page.setInput('[data-assignment-form] input[name="currency"]', "USD");
  await page.click('[data-assignment-form] button[type="submit"]');
  await page.waitFor(`document.querySelector('[data-assignment-notice][data-state="ok"]') !== null`, `create notice for ${spec.assignmentId}`);
  await page.waitForSelector(`[data-assignment-row][data-assignment-id="${spec.assignmentId}"]`, "created assignment row");
  await sleep(300);
  return { assignmentId: spec.assignmentId, activityId };
}

/** Waits for the panel to report the interval it is being read at, without clicking anything. */
async function waitForPanelInterval(page, interval) {
  await page.waitFor(
    `document.querySelector("[data-assignment-panel='spreadsheet']")?.dataset.bucketInterval === ${JSON.stringify(interval)}`,
    `panel reads the ${interval} interval`,
    20000,
  );
  await sleep(250);
}

function writeReport() {
  const report = {
    contract: "cubi-res007-interval-preference-v26.v1",
    help: "G57535-02 v26 pages.txt corpus 13618-13640 (printed p.54 of 68, PDF 248-249)",
    clause: "The interval that decides which future buckets are editable is the stored user preference, not a per-request value",
    baseUrl,
    project: PROJECT,
    assignment: ID_PREF,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    servedBundle,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };
  // The capture loop records every 4xx/5xx on /api/, and scenario 06 deliberately reads all three
  // layout scopes: the preview project has a stored project-scope layout and never a user or global
  // one, so those two probes answer 404 P6_LAYOUT_NOT_FOUND, which the scenario asserts as its own
  // fact. Attribute exactly those two paths and no others, so the gate still judges every remaining
  // failure on the walk (witness-boot attributeWitnessNoise; the full capture survives as
  // rawApiFailures / claimedApiFailures / unclaimedApiFailures).
  const attribution = attributeWitnessNoise(report, "apiFailures", [
    {
      reason: "scenario 06 probes the user layout scope, which this preview project has never stored",
      urlPath: `/api/projects/${PROJECT}/p6/layouts/user/activity`,
      status: 404,
      count: 1,
    },
    {
      reason: "scenario 06 probes the global layout scope, which this preview project has never stored",
      urlPath: `/api/projects/${PROJECT}/p6/layouts/global/activity`,
      status: 404,
      count: 1,
    },
  ]);
  log(`api noise: attributed=${attribution.claimed} unclaimed=${attribution.unclaimed} unusedClaims=${attribution.unusedClaims}`);
  // WB-01: the stamp and the write each get their own line. The shared instrument matches the stamp as an
  // anchored whole line (apps/web/e2e/witness-boot.test.mjs:531), so collapsing it in front of the write read as
  // an unstamped artifact even though the stamp already ran first. The rule is untouched; only the line break moved.
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "res007-interval-preference-report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health).slice(0, 200)}`);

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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const request = params.request ?? {};
    if (!["POST", "PUT", "PATCH"].includes(request.method)) return;
    if (!/\/api\//.test(request.url ?? "")) return;
    writes.push({ method: request.method, url: request.url, requestId: params.requestId, post: (request.postData ?? "").slice(0, 500) });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const response = params.response ?? {};
    if (response.status < 400 || !/\/api\//.test(response.url ?? "")) return;
    apiFailures.push({ url: response.url, status: response.status });
  });

  recoverPage = async () => {
    await page.evaluate(`(() => {
      document.querySelectorAll("dialog[open]").forEach((element) => { try { element.close(); } catch { element.removeAttribute("open"); } });
      return true;
    })()`);
    await sleep(300);
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAsPlanner(page);
    await openMenu(page, "assignments", "[data-assignments-page] [data-assignment-action='new']", "assignments window");
    await waitForRegister(page);
    const created = await createAssignment(page, { assignmentId: ID_PREF });
    await selectAssignment(page, ID_PREF);
    await selectTab(page, "spreadsheet", "[data-assignment-period-row], [data-assignment-period-form]");

    const started = await page.evaluate(`(() => {
      window.__cpBundleDigest = null;
      const script = document.querySelector('script[src*="main.bundle"]');
      if (!script) return false;
      const requested = new URL(script.getAttribute("src"), location.href).href;
      fetch(requested).then((response) => response.arrayBuffer().then(async (buffer) => {
        const digest = await crypto.subtle.digest("SHA-256", buffer);
        window.__cpBundleDigest = {
          src: script.getAttribute("src"),
          bytes: buffer.byteLength,
          sha256: [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join(""),
        };
      })).catch((error) => { window.__cpBundleDigest = { error: String(error) }; });
      return true;
    })()`);
    assert(started, "the page did not load a main bundle script tag");
    await page.waitFor('Boolean(window.__cpBundleDigest)', "served bundle hashed", 120000);
    servedBundle = await page.evaluate('window.__cpBundleDigest');
    assert(servedBundle?.sha256, "the served bundle could not be hashed from the page");

    await scenario("01", "the grid opens at the finest bucket while no interval preference is stored", async () => {
      // Help's rule is a floor, and the unset state is the finest word (future_periods.py:90-92),
      // so a fresh user must be able to enter an hour bucket. This is the before-picture: the same
      // panel that scenario 02 reads as "week" after one dialog apply.
      const state = await page.evaluate(gridState);
      assert(state.panel?.interval === "hour", `the unset preference opens the panel at ${JSON.stringify(state.panel)}`);
      assert(state.refusal === null, `a finest-interval panel already refuses: ${JSON.stringify(state.refusal)}`);
      assert(state.form?.submitDisabled === false, "the bucket form is closed at the unset interval");
      await capture(page, "01-unset-hour");
      return { panel: state.panel, form: state.form, created };
    });

    await scenario("02", "Edit > User Preferences carries the Resource Analysis interval Help names", async () => {
      await openPreferences(page);
      const tab = await page.evaluate(preferenceTab);
      assert(tab, `the preferences dialog renders no ${INTERVAL_FIELD} tab`);
      assert(/Interval for time-distributed resource calculations|بازهٔ محاسبات منابع زمان‌توزیع/.test(tab.label ?? ""), `field caption is ${JSON.stringify(tab.label)}`);
      assert(
        JSON.stringify(tab.options) === JSON.stringify(["hour", "day", "week", "month", "quarter", "financial_period", "year"]),
        `the tab offers ${JSON.stringify(tab.options)}`,
      );
      assert(tab.selected?.length === 1 && tab.value === "hour", `the stored value is not selected: ${JSON.stringify(tab)}`);
      await capture(page, "02-preference-tab");
      return tab;
    });

    await scenario("03", "choosing Week re-arms the open grid without a reload", async () => {
      await openPreferences(page);
      await setPreference(page, 'select[name="resourceAnalysis.interval"]', "week");
      await applyPreferences(page);
      // Nothing is clicked between OK and this read: the window the user was looking at has to
      // carry the preference itself (apps/web/src/workspace-assignments.ts refresher), which is the
      // half a reload would hide.
      await waitForPanelInterval(page, "week");
      const state = await page.evaluate(gridState);
      assert(state.selectedId === ID_PREF, `the apply dropped the selection: ${state.selectedId}`);
      assert(state.form?.interval === "week", `the form's interval control reads ${JSON.stringify(state.form)}`);
      await capture(page, "03-applied-week");
      return { panel: state.panel, form: state.form, selectedId: state.selectedId };
    });

    await scenario("04", "the stored interval really is the floor: a finer bucket is refused", async () => {
      const before = await page.evaluate(gridState);
      assert(before.panel?.interval === "week", `the panel left the stored interval: ${JSON.stringify(before.panel)}`);
      await page.setSelect('[data-assignment-period-form] select[name="period-timescale"]', "day");
      await page.waitFor(
        'document.querySelector("[data-bucket-refusal]")?.dataset.code === "BUCKET_INTERVAL_NOT_EDITABLE"',
        "the interval refusal",
        15000,
      );
      const state = await page.evaluate(gridState);
      assert(state.refusal?.code === "BUCKET_INTERVAL_NOT_EDITABLE", `refusal is ${JSON.stringify(state.refusal)}`);
      assert(/finer than the week interval are not editable|ریزتر از بازهٔ هفته/.test(state.refusal.text ?? ""), `refusal wording ${JSON.stringify(state.refusal.text)}`);
      assert(state.form?.unitsDisabled === true && state.form?.submitDisabled === true, `the form stayed open: ${JSON.stringify(state.form)}`);
      await capture(page, "04-week-refuses-day");
      await page.setSelect('[data-assignment-period-form] select[name="period-timescale"]', "week");
      await page.waitFor('document.querySelector("[data-bucket-refusal]") === null', "the refusal clears at the stored interval", 15000);
      return { refusal: state.refusal, cleared: (await page.evaluate(gridState)).refusal };
    });

    await scenario("05", "the bucket write the page makes carries the stored interval", async () => {
      await selectAssignment(page, ID_PREF);
      await selectTab(page, "spreadsheet", '[data-assignment-period-form]');
      await page.setInput('[data-assignment-period-form] input[name="period-start"]', "2027-03-01");
      await page.setInput('[data-assignment-period-form] input[name="period-units"]', "5");
      await page.setInput('[data-assignment-period-form] input[name="period-cost"]', "400.25");
      await page.click('[data-assignment-period-form] button[type="submit"]');
      await page.waitFor('document.querySelector(\'[data-assignment-period-row][data-period-start="2027-03-01"]\') !== null', "stored week bucket", 20000);
      await sleep(300);
      for (const entry of writes) {
        if (entry.post || !entry.requestId) continue;
        try {
          const body = await chrome.cdp.send("Network.getRequestPostData", { requestId: entry.requestId });
          entry.post = String(body?.postData ?? "").slice(0, 500);
        } catch {
          entry.postUnreadable = true;
        }
      }
      const plan = writes.filter((entry) => /\/resource-assignment-periods\/plan/.test(entry.url)).at(-1);
      assert(plan, `no plan write was recorded: ${JSON.stringify(writes.map((entry) => `${entry.method} ${entry.url.split("/p6/")[1] ?? entry.url}`))}`);
      const payload = JSON.parse(plan.post || "{}");
      assert(payload.interval === "week", `the page sent interval ${JSON.stringify(payload.interval)} for the stored week preference`);
      assert(payload.timescale === "week", `the page sent timescale ${JSON.stringify(payload.timescale)}`);
      const state = await page.evaluate(gridState);
      assert(state.rows.some((row) => row.start === "2027-03-01" && !row.locked), `the stored week bucket is not editable later: ${JSON.stringify(state.rows)}`);
      await capture(page, "05-write-carries-interval");
      return { payload, rows: state.rows.map((row) => [row.start, row.locked]) };
    });

    await scenario("06", "the stored interval survives a reload and the reopened window", async () => {
      // GET /p6/layouts/{scope}/activity answers one LayoutDefinition (p6-api.ts:40-53), and the
      // preferences ride its metadata.presentation, so the stored word is read where it persists.
      const stored = await page.evaluate(`(async () => {
        const scopes = ["user", "project", "global"];
        const reads = await Promise.all(scopes.map((scope) =>
          fetch(\`/api/projects/${PROJECT}/p6/layouts/\${scope}/activity\`)
            .then(async (response) => {
              const body = await response.json().catch(() => null);
              return {
                scope,
                status: response.status,
                code: body?.code ?? null,
                body: response.status < 400 ? body : null,
              };
            })
            .catch(() => ({ scope, status: 0, code: null, body: null }))));
        const found = [];
        for (const read of reads) {
          const interval = read.body?.metadata?.presentation?.resourceAnalysis?.interval;
          if (interval) found.push({ scope: read.scope, interval, revision: read.body?.revision ?? null });
        }
        return { found, reads: reads.map((read) => ({ scope: read.scope, status: read.status, code: read.code })) };
      })()`, { awaitPromise: true });
      assert(stored.found.some((entry) => entry.interval === "week"), `the service never stored the interval: ${JSON.stringify(stored)}`);
      // A scope with no stored layout answers 404 P6_LAYOUT_NOT_FOUND (routes :10766), which is the
      // state this preview project really has for user and global. Naming it here is what lets
      // writeReport attribute those two captures: any other 404 body, or a 5xx, fails the scenario
      // instead of being absorbed as noise.
      for (const read of stored.reads) {
        if (read.status === 404) assert(read.code === "P6_LAYOUT_NOT_FOUND", `scope ${read.scope} answered 404 ${read.code}, not an absent layout`);
        else assert(read.status === 200, `scope ${read.scope} answered ${read.status} ${read.code}: ${JSON.stringify(stored.reads)}`);
      }

      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await sleep(900);
      await openMenu(page, "assignments", "[data-assignments-page] [data-assignment-action='new']", "assignments window after reload");
      await waitForRegister(page);
      await selectAssignment(page, ID_PREF);
      await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      await waitForPanelInterval(page, "week");
      const state = await page.evaluate(gridState);
      assert(state.panel?.interval === "week", `the reopened grid fell back to ${JSON.stringify(state.panel)}`);
      assert(state.rows.some((row) => row.start === "2027-03-01" && !row.locked), `the stored bucket did not come back: ${JSON.stringify(state.rows)}`);
      await capture(page, "06-after-reload");
      return { stored, panel: state.panel, rows: state.rows.map((row) => row.start) };
    });

    await scenario("07", "the preference is Persian, and restoring hour lifts the floor again", async () => {
      const select = await page.evaluate('document.querySelector("select[data-workspace-language]")?.value ?? document.querySelector("[data-workspace-language]")?.value ?? ""');
      if (select !== "fa") {
        const armed = await page.evaluate(`(() => {
          const control = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
          if (!control) return "absent";
          control.value = "fa";
          if (control.value !== "fa") return "unoffered";
          setTimeout(() => control.dispatchEvent(new Event("change", { bubbles: true })), 0);
          return "queued";
        })()`);
        assert(armed === "queued", `the language control ${armed}`);
        await page.waitFor('document.documentElement.lang === "fa"', "Persian applied", 180000);
        await sleep(900);
        await openMenu(page, "assignments", "[data-assignments-page] [data-assignment-action='new']", "assignments window in Persian");
        await waitForRegister(page);
        await selectAssignment(page, ID_PREF);
        await selectTab(page, "spreadsheet", "[data-assignment-period-row]");
      }
      const faState = await page.evaluate(gridState);
      assert(faState.panel?.interval === "week", `the Persian grid lost the stored interval: ${JSON.stringify(faState.panel)}`);
      await openPreferences(page);
      const tab = await page.evaluate(preferenceTab);
      assert(tab, `the reloaded preferences dialog renders no ${INTERVAL_FIELD} tab`);
      assert(/تحلیل منابع/.test(tab?.legend ?? ""), `the tab legend is ${JSON.stringify(tab?.legend)}`);
      assert(/بازهٔ محاسبات منابع زمان‌توزیع/.test(tab?.label ?? ""), `the field caption is ${JSON.stringify(tab?.label)}`);
      assert(/BUCKET_INTERVAL_NOT_EDITABLE/.test(tab?.note ?? ""), `the note does not name the refusal: ${JSON.stringify(tab?.note)?.slice(0, 160)}`);
      assert(tab?.value === "week", `the stored value is not selected in Persian: ${JSON.stringify(tab?.value)}`);
      await capture(page, "07-fa-tab");

      await setPreference(page, 'select[name="resourceAnalysis.interval"]', "hour");
      await applyPreferences(page);
      await waitForPanelInterval(page, "hour");
      const back = await page.evaluate(gridState);
      assert(back.panel?.interval === "hour", `restoring hour did not reach the grid: ${JSON.stringify(back.panel)}`);
      assert(back.refusal === null, `the refusal outlived the interval: ${JSON.stringify(back.refusal)}`);
      assert(back.rows.every((row) => !row.locked), `a row stayed locked after the floor lifted: ${JSON.stringify(back.rows)}`);
      await capture(page, "08-restored-hour");
      return { legend: tab.legend, label: tab.label, value: tab.value, restored: back.panel };
    });

    await scenario("08", "the walk left no page fault and every write was one it caused", async () => {
      const faults = apiFailures.filter((entry) => entry.status >= 500);
      assert(faults.length === 0, `server faults: ${JSON.stringify(faults).slice(0, 300)}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions).slice(0, 400)}`);
      const unexpected = consoleErrors.filter((entry) => !/40[0-9]|Failed to load resource|BUCKET_INTERVAL_NOT_EDITABLE/i.test(entry.text ?? entry ?? ""));
      assert(unexpected.length === 0, `console errors: ${JSON.stringify(unexpected).slice(0, 400)}`);
      const layoutWrites = writes.filter((entry) => /\/p6\/layouts\//.test(entry.url));
      assert(layoutWrites.length >= 2, `the preference applies never reached the layout register: ${JSON.stringify(layoutWrites.map((entry) => entry.url))}`);
      const bucketWrites = writes.filter((entry) => /resource-assignment-periods/.test(entry.url));
      assert(bucketWrites.length >= 1, `no bucket write was recorded: ${JSON.stringify(writes.map((entry) => entry.url)).slice(0, 300)}`);
      return {
        exceptions: exceptions.length,
        consoleErrors: consoleErrors.length,
        apiFailures: apiFailures.map((entry) => `${entry.status} ${entry.url.split("/api/")[1] ?? entry.url}`),
        layoutWrites: layoutWrites.length,
        bucketWrites: bucketWrites.length,
        writes: writes.length,
      };
    });

    const failed = scenarios.filter((entry) => entry.status === "fail");
    if (failed.length) {
      process.exitCode = 1;
      log(`\n${scenarios.length - failed.length}/${scenarios.length} res007-interval scenarios passed, ${failed.length} failed: ${failed.map((entry) => entry.id).join(", ")}`);
    } else {
      log(`\nAll ${scenarios.length} res007-interval scenarios passed`);
    }
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    scenarios.push({ id: "res007-interval-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }
}

await main();
