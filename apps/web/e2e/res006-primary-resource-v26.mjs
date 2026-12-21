#!/usr/bin/env node
/**
 * Browser E2E witness for matrix row RES-006.
 *
 * Proves against the real preview runtime, through the real Activity Details and
 * Activities-window surfaces, that:
 *   - the activity editor's Primary Resource control is a register picker, not free
 *     text (Ch. 5 "Associate a primary resource with an activity", printed pages 25-26
 *     of 68 / PDF 219-220: "Display Activity Details, then click the General tab." on 25,
 *     "In the Primary Resource field, click" and "Choose a resource, then click Select."
 *     on 26; Ch. 14 printed page 153 of 187 / PDF 674: "Resource ID: Lists the ID of
 *     each resource in your organization.");
 *   - choosing one PATCHes the activity, bumps its record revision, and the value
 *     survives a reload of the editor;
 *   - the Details General tab shows the resource name the stored id resolves to, and
 *     the Activities table shows both registry columns once they are in the layout;
 *   - clearing the choice removes the reference symmetrically, so the field returns to
 *     "Not available" rather than keeping a stale value;
 *   - an id the register does not have is refused by the served route and leaves the
 *     stored reference untouched;
 *   - the new field renders in fa/RTL at 1280x720 without page overflow;
 *   - the run issues no unexpected exception, console error or 5xx.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4189 node e2e/res006-primary-resource-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "res006-primary-resource-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  "line3-res006-primary-resource-2026-12-11",
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
// Two register entries the witness owns, created through the resource register's own
// POST route when the seeded project does not already hold them. Fixed ids keep the
// run repeatable against one preview database.
const PRIMARY_RESOURCE_ID = "RES006PRIM";
const SECOND_RESOURCE_ID = "RES006SECOND";
const PRIMARY_RESOURCE_NAME = "RES-006 foreman";
const SECOND_RESOURCE_NAME = "RES-006 crew lead";
const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const designedConsoleErrors = [];
const apiFailures = [];
const apiWrites = [];
// Wall-clock of the last successful workspace control-room read, taken from the
// browser's own network traffic. A write's repaint is only observable through it.
let lastWorkspaceReadAt = 0;
// The repaint after a save is not one request: the client also re-reads the field
// registry and the layouts. Idling is measured against the last successful API *read*,
// and request ids are filed by method because responseReceived has no method of its own.
let lastClientReadAt = 0;
const requestMethods = new Map();

const log = (message) => process.stdout.write(`${message}\n`);

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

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
  const file = `res006-primary-resource-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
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

function api(page, method, path, body) {
  return page.evaluate(
    `(async () => {
      const response = await fetch(${JSON.stringify(path)}, {
        method: ${JSON.stringify(method)},
        headers: { "content-type": "application/json" },
        body: ${body === undefined ? "undefined" : JSON.stringify(JSON.stringify(body))},
      });
      let payload = null;
      try { payload = await response.json(); } catch (error) { payload = null; }
      return { status: response.status, payload };
    })()`,
    { awaitPromise: true },
  );
}

function editorState(page, activityId) {
  return page.evaluate(`(() => {
    const form = document.querySelector('[data-activity-update-form=' + JSON.stringify(${JSON.stringify(activityId)}) + ']');
    if (!form) return null;
    const control = form.querySelector("select[name='primary_resource_id']");
    const textTwin = form.querySelector("input[name='primary_resource_id']");
    const label = [...form.querySelectorAll("label")].find((node) => node.querySelector("select[name='primary_resource_id']"));
    return {
      isSelect: Boolean(control),
      isFreeText: Boolean(textTwin),
      labelText: label ? label.textContent.replace(/\\s+/g, " ").trim() : null,
      value: control ? control.value : null,
      options: control ? [...control.options].map((option) => ({ value: option.value, label: option.textContent.trim() })) : [],
      notice: form.querySelector("[data-activity-resource-notice]")?.textContent?.trim() ?? null,
      visible: form.getClientRects().length > 0,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    };
  })()`);
}

async function openEditor(page, activityId) {
  await page.click(`[data-activity-edit="${activityId}"]`);
  await page.waitFor(
    `Boolean(document.querySelector('[data-activity-update-form=' + JSON.stringify(${JSON.stringify(activityId)}) + '] select[name="primary_resource_id"]'))`,
    "inline activity editor with the Primary Resource picker",
    20000,
  );
  // A repaint that lands after the click replaces the window body and takes the fresh
  // form with it, which shows up here as a form that never appeared. Waiting for the
  // editor to survive a beat turns that into a named failure instead of a timeout.
  await sleep(350);
  const survived = await page.evaluate(
    `Boolean(document.querySelector('[data-activity-update-form=${JSON.stringify(activityId)}] select[name="primary_resource_id"]'))`,
  );
  assert(survived, `the editor opened and was then replaced by the client's repaint on ${activityId} (knownGap post-save-repaint-race)`);
}

async function pickPrimaryResource(page, activityId, resourceId) {
  await page.setSelect(`[data-activity-update-form="${activityId}"] select[name='primary_resource_id']`, resourceId);
}

async function submitEditor(page, activityId) {
  const savedAt = Date.now();
  await page.evaluate(`(() => {
    const form = document.querySelector('[data-activity-update-form="${activityId}"]');
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  await page.waitFor(`!document.querySelector('[data-activity-update-form="${activityId}"]')`, "editor to close", 15000);
  // The save handler removes the form first and only then re-reads the workspace, and
  // that re-read repaints the window body. An editor opened before the repaint lands is
  // replaced by it, so the witness waits for the read it triggered (recorded from the
  // network by the response listener) instead of guessing at a sleep.
  const deadline = Date.now() + 25000;
  while (lastWorkspaceReadAt < savedAt && Date.now() < deadline) await sleep(200);
  assert(lastWorkspaceReadAt >= savedAt, `no workspace re-read followed the save on ${activityId}`);
  // Idle means the save's whole read chain has *finished*: 900 ms without a single
  // successful API read leaves nothing that could still repaint the window body.
  while (Date.now() - lastClientReadAt < 900 && Date.now() < deadline) await sleep(100);
  assert(Date.now() - lastClientReadAt >= 900, `the client was still reading the API 25s after the save on ${activityId}`);
  await page.waitFor(
    `Boolean(document.querySelector('[data-activity-edit="${activityId}"]'))`,
    "repainted edit affordance for the saved activity",
    20000,
  );
}

async function editorError(page, activityId) {
  return page.evaluate(`(() => {
    const form = document.querySelector('[data-activity-update-form="${activityId}"]');
    return form?.querySelector("[data-activity-error]")?.textContent?.trim() ?? null;
  })()`);
}

function detailField(page, label) {
  return page.evaluate(`(() => {
    const tab = document.querySelector('#cp-details [data-detail-tab="general"]');
    tab?.click();
    const panel = document.querySelector('#cp-details [data-detail-panel="general"]');
    if (!panel) return { panel: false };
    const field = [...panel.querySelectorAll(".cp-detail-field")].find((node) =>
      node.querySelector(".cp-detail-label")?.textContent.trim() === ${JSON.stringify(label)});
    if (!field) return { panel: true, field: false };
    const value = field.querySelector(".cp-detail-value");
    return { panel: true, field: true, value: value?.textContent?.trim() ?? "", isEmpty: value?.classList.contains("is-empty") === true };
  })()`);
}

async function selectActivityRow(page, activityId) {
  await page.click(`#cp-activity-grid [data-activity-id="${activityId}"]`);
  await page.waitFor(
    `Boolean(document.querySelector('#cp-details [data-detail-panel="general"] .cp-detail-field'))`,
    "Details General fields",
    15000,
  );
  await sleep(600);
}

/**
 * The inline editor removes its form before the workspace re-read resolves, so a
 * write's effect on the table and the Details pane is polled rather than assumed.
 * The predicate is the stored state arriving in the DOM without a reload; if the
 * client never repaints, this times out and the scenario fails on its merits.
 */
async function waitForPane(page, expression, label, timeoutMs = 20000) {
  await page.waitFor(expression, label, timeoutMs);
  await sleep(400);
}

const detailsPrimaryResourceCleared = `(() => {
  const panel = document.querySelector('#cp-details [data-detail-panel="general"]');
  const field = panel && [...panel.querySelectorAll(".cp-detail-field")].find((node) =>
    node.querySelector(".cp-detail-label")?.textContent.trim() === "Primary Resource");
  if (!field) return false;
  const value = field.querySelector(".cp-detail-value");
  const text = (value?.textContent ?? "").trim();
  return text === "" || text === "Not available" || value?.classList.contains("is-empty") === true;
})()`;

const tablePrimaryResourceCleared = (activityId) => `(() => {
  const headers = [...document.querySelectorAll("#cp-activity-grid thead th")].map((node) => node.textContent.replace(/\\s+/g, " ").trim());
  const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="${activityId}"]');
  if (!row) return false;
  const values = [...row.children].map((node) => node.textContent.replace(/\\s+/g, " ").trim());
  const at = headers.indexOf("Primary Resource ID");
  return at >= 0 && (values[at] === "" || values[at] === "—");
})()`;

let CURRENT_ACTIVITY = "";

async function main() {
  /* CI runs this harness with CUBI_PREVIEW_URL unset and never starts a server of its own, so the
     target has to be resolved through the shared boot helper: attach when the environment names a
     preview, otherwise boot a managed one on a free port with its own temp database. */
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
    const text = (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ");
    // A register-missing write is a designed refusal the editor surfaces inline.
    if (text.includes("PRIMARY_RESOURCE") || text.includes("Activity update failed")) designedConsoleErrors.push(text);
    else consoleErrors.push(text);
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
    // responseReceived carries no request method, so requestWillBeSent files it by id.
    const method = requestMethods.get(params.requestId) ?? "";
    requestMethods.delete(params.requestId);
    if (url.includes("/api/") && method === "GET" && params.response.status < 400) {
      lastClientReadAt = Date.now();
    }
    if (url.includes("/workspace/control-room/read") && params.response.status >= 200 && params.response.status < 400) {
      lastWorkspaceReadAt = Date.now();
    }
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    requestMethods.set(params.requestId, params.request.method);
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (params.request.method === "GET" || params.request.method === "OPTIONS") return;
    if (!params.request.url.includes("/api/")) return;
    apiWrites.push({ method: params.request.method, url: params.request.url, body: params.request.postData ?? null });
  });

  const report = {
    contract: "cubi-res006-primary-resource-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    project: PROJECT,
    capturedAt: new Date().toISOString(),
    knownGaps: [
      {
        id: "post-save-repaint-race",
        detail: "apps/web/src/main.ts removes the inline editor synchronously and awaits the workspace re-read afterwards, so an activity editor opened while that re-read is in flight is replaced when it lands. This predates RES-006 and applies to every field the editor writes; the witness waits for the re-read it triggered before reopening, and scenario 04 caught it live on a repeat run against the same database.",
        owner: "pre-existing, not RES-006",
      },
    ],
    helpTopics: [
      "https://docs.oracle.com/cd/G48902_01/client_help/en_US/assigning_resources_and_roles_to_activities.htm",
      "https://docs.oracle.com/cd/G48902_01/client_help/en_US/select_primary_resource_dlg.htm",
    ],
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    designedConsoleErrors,
    apiFailures,
    writes: apiWrites.map((entry) => ({ method: entry.method, url: entry.url })),
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "res006-primary-resource-v26.json"), json);
    writeFileSync(join(evidenceDir, "res006-primary-resource-v26.json"), json);
  }

  try {
    await setViewport(page, 1440, 900);
    // The preview's own demo role picker signs the run in as the project
    // administrator; /app?view=live is handed to it as the post-login target so the
    // workspace shell, not the workbench, paints the Activities window.
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const clickAdminPersona = () =>
      page.evaluate(`(() => {
        const button = document.querySelector('form.persona button[name="role"][value="admin"]');
        if (!button) return false;
        button.click();
        return true;
      })()`);
    assert(await clickAdminPersona(), "the admin persona button is missing from the preview login");
    // With no remembered project this browser profile lands on the chooser, whose
    // buttons carry data-project-id.
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 40000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
    await sleep(1500);
    // The scenarios read English field labels, so the shell is put in en first; the
    // fa/RTL leg switches it back at the end.
    const hasLanguageSwitch = await page.evaluate('Boolean(document.querySelector("[data-workspace-language]"))');
    if (hasLanguageSwitch) await setLanguage(page, "en");

    // Seed: make sure the project's resource register holds the two entries the
    // witness picks. Both writes go through the register route the Resources window
    // uses, never a direct table write.
    async function registerEntries() {
      const read = await api(page, "GET", `/api/projects/${PROJECT}/p6/resources`);
      assert(read.status === 200, `resource register read ${read.status}`);
      return (read.payload?.resources ?? []).map((item) => item.resource ?? item);
    }
    async function ensureResource(resourceId, name) {
      const existing = (await registerEntries()).find((entry) => entry.resource_id === resourceId);
      if (existing) return existing;
      const created = await api(page, "POST", `/api/projects/${PROJECT}/p6/resources`, {
        contract_version: "p6-resource-api.v1",
        resource_id: resourceId,
        name,
      });
      assert(created.status === 200, `resource seed ${resourceId} ${created.status} ${JSON.stringify(created.payload?.code ?? null)}`);
      return (created.payload?.resource ?? { resource_id: resourceId, name });
    }
    const seededPrimary = await ensureResource(PRIMARY_RESOURCE_ID, PRIMARY_RESOURCE_NAME);
    const seededSecond = await ensureResource(SECOND_RESOURCE_ID, SECOND_RESOURCE_NAME);
    report.resourceSeed = {
      primary: { resource_id: seededPrimary.resource_id, name: seededPrimary.name },
      second: { resource_id: seededSecond.resource_id, name: seededSecond.name },
    };
    // The editor builds its picker from the dictionary loaded at boot, so the page is
    // re-opened to pick the freshly registered resources up.
    await page.navigate(`${baseUrl}/app?view=live&project=${PROJECT}`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace reload", `${baseUrl}/app?view=live&project=${PROJECT}`);
    await sleep(1200);
    if (hasLanguageSwitch) await setLanguage(page, "en");

    CURRENT_ACTIVITY = await page.evaluate(`document.querySelector("#cp-activity-grid tbody tr[data-activity-id]")?.getAttribute("data-activity-id") ?? ""`);
    assert(CURRENT_ACTIVITY, "the Activities table rendered no rows");
    report.activityId = CURRENT_ACTIVITY;

    const entries = await registerEntries();
    assert(entries.length >= 2, `the project register holds ${entries.length} resources`);
    const chosen = entries.find((entry) => entry.resource_id === PRIMARY_RESOURCE_ID) ?? entries[0];
    const other = entries.find((entry) => entry.resource_id === SECOND_RESOURCE_ID) ?? entries[1];
    report.chosenResource = { resource_id: chosen.resource_id, name: chosen.name };
    report.otherResource = { resource_id: other?.resource_id ?? null, name: other?.name ?? null };

    let revisionAfterSet = null;

    await scenario("01", "The table opens without a Primary Resource column, so the row is not assumed to be visible", async () => {
      const headers = await page.evaluate(`[...document.querySelectorAll("#cp-activity-grid thead th")].map((node) => node.textContent.replace(/\\s+/g, " ").trim())`);
      // The claim is only worth making against a saved layout that still holds the
      // default columns, which is what a freshly seeded preview database gives. Adding
      // the pair in scenario 06 persists into that layout, so a repeat run against the
      // same file would open with the columns already there and this assertion is the
      // thing that says so instead of quietly passing.
      const already = headers.filter((header) => header === "Primary Resource" || header === "Primary Resource ID");
      assert(!already.length, `the table already carries ${JSON.stringify(already)}; run this witness against a fresh preview database`);
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      const activity = stored.payload?.activity ?? {};
      assert("primary_resource_id" in activity, "the served activity carries no primary_resource_id key");
      await capture(page, "01-grid-without-column-en-1440");
      return { headers: headers.length, primary_resource_id: activity.primary_resource_id, record_revision: activity.record_revision };
    });

    await scenario("02", "The editor's Primary Resource control is a register picker, never free text", async () => {
      await openEditor(page, CURRENT_ACTIVITY);
      const state = await editorState(page, CURRENT_ACTIVITY);
      assert(state, "the inline editor is missing");
      assert(state.visible, "the editor is not visible");
      assert(state.isSelect && !state.isFreeText, "the Primary Resource control is not a select");
      const registerIds = new Set(entries.map((entry) => entry.resource_id));
      const optionIds = state.options.filter((option) => option.value).map((option) => option.value);
      assert(optionIds.length >= 1, `the picker offers ${optionIds.length} resources`);
      assert(optionIds.every((id) => registerIds.has(id)), "the picker offers an id the register does not hold");
      assert(state.options.some((option) => option.value === "" ), "the picker has no clear choice");
      assert(state.options.some((option) => /\(.*\)/.test(option.label)), "the picker labels are not the register's name (id) pairs");
      await capture(page, "02-editor-picker-open-en-1440");
      return {
        label: state.labelText,
        options: optionIds.length,
        selected: state.value,
        notice: state.notice,
        overflow: state.overflow,
      };
    });

    await scenario("03", "Choosing a register resource PATCHes the activity and bumps its stored revision", async () => {
      const before = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      const baseRevision = before.payload.activity.record_revision;
      const patchesBefore = apiWrites.filter((entry) => entry.method === "PATCH" && entry.url.includes("/p6/activities/")).length;
      await pickPrimaryResource(page, CURRENT_ACTIVITY, chosen.resource_id);
      // Captured before the save because that is the state this scenario is about: the
      // picker holding the register entry the activity is about to point at. After the
      // submit the form is removed and the frame is the plain grid again, which is
      // indistinguishable from scenario 01.
      await capture(page, "03-chosen-in-editor-en-1440");
      await submitEditor(page, CURRENT_ACTIVITY);
      const patches = apiWrites.filter((entry) => entry.method === "PATCH" && entry.url.includes("/p6/activities/"));
      assert(patches.length === patchesBefore + 1, `editor save issued ${patches.length - patchesBefore} PATCHes`);
      const sent = JSON.parse(patches[patches.length - 1].body ?? "{}");
      assert(sent.primary_resource_id === chosen.resource_id, `PATCH carried ${JSON.stringify(sent.primary_resource_id)}`);
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      const activity = stored.payload.activity;
      revisionAfterSet = activity.record_revision;
      assert(activity.primary_resource_id === chosen.resource_id, `stored ${activity.primary_resource_id}`);
      assert(activity.record_revision === baseRevision + 1, `revision ${baseRevision} -> ${activity.record_revision}`);
      return { resource: chosen.resource_id, revision: activity.record_revision, patchCount: patches.length };
    });

    await scenario("04", "Reopening the editor preselects the stored reference", async () => {
      await openEditor(page, CURRENT_ACTIVITY);
      const state = await editorState(page, CURRENT_ACTIVITY);
      assert(state.value === chosen.resource_id, `prefilled ${JSON.stringify(state.value)}`);
      const selectedLabel = state.options.find((option) => option.value === chosen.resource_id)?.label ?? "";
      assert(selectedLabel.includes(chosen.name), `selected option label ${selectedLabel} lacks the register name`);
      await capture(page, "04-editor-prefilled-en-1440");
      return { value: state.value, selectedLabel };
    });

    await scenario("05", "The Details General tab shows the name the stored id resolves to", async () => {
      await page.evaluate(`document.querySelector('[data-activity-update-form="${CURRENT_ACTIVITY}"]')?.remove()`);
      await sleep(200);
      await selectActivityRow(page, CURRENT_ACTIVITY);
      const found = await detailField(page, "Primary Resource");
      assert(found.panel, "the Details General panel is missing");
      assert(found.field, "the Details General tab has no Primary Resource field");
      assert(found.value === chosen.name, `Details shows ${JSON.stringify(found.value)}, not ${JSON.stringify(chosen.name)}`);
      assert(found.isEmpty === false, "the Details value is marked unavailable");
      await capture(page, "05-details-general-name-en-1440");
      return { value: found.value, isEmpty: found.isEmpty };
    });

    await scenario("06", "Adding both registry columns makes the reference visible in the table", async () => {
      // The Columns dialog lists only fields the saved layout lacks, so this leg has to
      // meet the default layout. Scenario 01 already proved both columns are absent
      // there; arriving here with them already present would say nothing about whether
      // the catalogue offers the pair, so the run fails instead of passing quietly.
      const wanted = [
        { fieldId: "activity.primary_resource", header: "Primary Resource" },
        { fieldId: "activity.primary_resource_id", header: "Primary Resource ID" },
      ];
      const headersBefore = await page.evaluate(`[...document.querySelectorAll("#cp-activity-grid thead th")].map((node) => node.textContent.replace(/\\s+/g, " ").trim())`);
      const missing = wanted.filter((entry) => !headersBefore.includes(entry.header));
      assert(missing.length === wanted.length, "the saved layout already carries one of the Primary Resource columns; run this witness against a fresh preview database");
      let added = [];
      await page.click("[data-columns-open]");
      await page.waitFor(
        `(() => { const ids = [...document.querySelectorAll("[data-columns-available-id]")].map((node) => node.getAttribute("data-columns-available-id")); return ${JSON.stringify(missing.map((entry) => entry.fieldId))}.every((id) => ids.includes(id)); })()`,
        "columns dialog offering both Primary Resource fields",
        20000,
      );
      const catalogue = await page.evaluate(`[...document.querySelectorAll("[data-columns-available-id]")].length`);
      report.columnsCatalogueOffers = catalogue;
      for (const entry of missing) {
        await page.click(`[data-columns-available-id="${entry.fieldId}"]`);
        await sleep(150);
        await page.click('[data-columns-action="add"]');
        await sleep(250);
      }
      await page.click("[data-columns-apply]");
      added = missing.map((entry) => entry.fieldId);
      await page.waitFor(
        `(() => { const headers = [...document.querySelectorAll("#cp-activity-grid thead th")].map((node) => node.textContent.trim()); return headers.includes("Primary Resource") && headers.includes("Primary Resource ID"); })()`,
        "grid header with both Primary Resource columns",
        20000,
      );
      await sleep(700);
      const headers = await page.evaluate(`[...document.querySelectorAll("#cp-activity-grid thead th")].map((node) => node.textContent.replace(/\\s+/g, " ").trim())`);
      const nameAt = headers.indexOf("Primary Resource");
      const idAt = headers.indexOf("Primary Resource ID");
      // The target row may sit outside the rendered window of a long table; scroll to it.
      await page.evaluate(`document.querySelector('#cp-activity-grid [data-activity-id="${CURRENT_ACTIVITY}"]')?.scrollIntoView({ block: "center" })`);
      await sleep(600);
      const cells = await page.evaluate(`(() => {
        const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="${CURRENT_ACTIVITY}"]');
        if (!row) return null;
        const values = [...row.children].map((node) => node.textContent.replace(/\\s+/g, " ").trim());
        return { name: values[${nameAt}], id: values[${idAt}] };
      })()`);
      assert(cells, `row ${CURRENT_ACTIVITY} is not rendered in the table`);
      assert(cells.name === chosen.name, `table name cell ${JSON.stringify(cells.name)}`);
      assert(cells.id === chosen.resource_id, `table id cell ${JSON.stringify(cells.id)}`);
      await capture(page, "06-table-columns-en-1440");
      return { nameAt, idAt, name: cells.name, id: cells.id, addedFromDialog: added };
    });

    await scenario("07", "The served route refuses an id the register does not have, leaving the stored value", async () => {
      const current = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      const activity = current.payload.activity;
      const refusal = await api(page, "PATCH", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`, {
        contract_version: "p6-activity-master-api.v1",
        expected_revision: activity.record_revision,
        name: activity.name,
        duration_value: activity.duration_value,
        duration_unit: activity.duration_unit,
        wbs_id: activity.wbs_id,
        duration_type: activity.duration_type,
        primary_resource_id: "RES-006-NOT-IN-REGISTER",
      });
      assert(refusal.status === 400, `unknown-id PATCH ${refusal.status}`);
      assert(refusal.payload?.code === "P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND", `code ${refusal.payload?.code}`);
      const after = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      assert(after.payload.activity.primary_resource_id === chosen.resource_id, "the refusal changed the stored reference");
      assert(after.payload.activity.record_revision === activity.record_revision, "the refusal bumped the revision");
      return { status: refusal.status, code: refusal.payload.code, stored: after.payload.activity.primary_resource_id };
    });

    await scenario("08", "An omitted key preserves the reference and a re-point follows the register", async () => {
      const before = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      const activity = before.payload.activity;
      const omitted = await api(page, "PATCH", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`, {
        contract_version: "p6-activity-master-api.v1",
        expected_revision: activity.record_revision,
        name: activity.name,
        duration_value: activity.duration_value,
        duration_unit: activity.duration_unit,
        wbs_id: activity.wbs_id,
        duration_type: activity.duration_type,
      });
      assert(omitted.status === 200, `key-omitted PATCH ${omitted.status}`);
      const kept = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      assert(kept.payload.activity.primary_resource_id === chosen.resource_id, "omitting the key dropped the reference");
      if (!other?.resource_id) return { kept: kept.payload.activity.primary_resource_id, repointed: null };
      await openEditor(page, CURRENT_ACTIVITY);
      await pickPrimaryResource(page, CURRENT_ACTIVITY, other.resource_id);
      await submitEditor(page, CURRENT_ACTIVITY);
      const repointed = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      assert(repointed.payload.activity.primary_resource_id === other.resource_id, `re-point stored ${repointed.payload.activity.primary_resource_id}`);
      return { kept: kept.payload.activity.primary_resource_id, repointed: repointed.payload.activity.primary_resource_id };
    });

    await scenario("09", "Clearing the picker empties the field in the API, the table and the Details pane", async () => {
      await openEditor(page, CURRENT_ACTIVITY);
      await pickPrimaryResource(page, CURRENT_ACTIVITY, "");
      await submitEditor(page, CURRENT_ACTIVITY);
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/p6/activities/${CURRENT_ACTIVITY}`);
      assert(!stored.payload.activity.primary_resource_id, `stored ${JSON.stringify(stored.payload.activity.primary_resource_id)}`);
      const before = Number(stored.payload.activity.record_revision);
      assert(before > 1, `revision did not move on the clear: ${before}`);
      await selectActivityRow(page, CURRENT_ACTIVITY);
      // The write is stored (asserted above); this waits for the client's own
      // re-read to repaint both surfaces without a reload.
      await waitForPane(page, detailsPrimaryResourceCleared, "Details General to drop the cleared reference");
      const details = await detailField(page, "Primary Resource");
      assert(details.value === "Not available" || details.isEmpty, `Details after clear: ${JSON.stringify(details)}`);
      await waitForPane(page, tablePrimaryResourceCleared(CURRENT_ACTIVITY), "table Primary Resource ID cell to empty");
      const cells = await page.evaluate(`(() => {
        const headers = [...document.querySelectorAll("#cp-activity-grid thead th")].map((node) => node.textContent.replace(/\\s+/g, " ").trim());
        const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="${CURRENT_ACTIVITY}"]');
        if (!row) return null;
        const values = [...row.children].map((node) => node.textContent.replace(/\\s+/g, " ").trim());
        const nameAt = headers.indexOf("Primary Resource");
        const idAt = headers.indexOf("Primary Resource ID");
        return { nameAt, idAt, name: values[nameAt] ?? null, id: values[idAt] ?? null };
      })()`);
      assert(cells, `row ${CURRENT_ACTIVITY} vanished after the clear`);
      assert(cells.nameAt >= 0 && cells.idAt >= 0, `columns left the layout after the clear: ${JSON.stringify(cells)}`);
      assert(!cells.id || cells.id === "—", `table id cell still holds ${JSON.stringify(cells.id)}`);
      await capture(page, "09-cleared-en-1440");
      return { stored: stored.payload.activity.primary_resource_id, details: details.value, cells };
    });

    await scenario("10", "The field renders in fa/RTL with the register's own labels", async () => {
      await setViewport(page, 1280, 720);
      await setLanguage(page, "fa");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "fa activity rows", 20000);
      await sleep(900);
      await openEditor(page, CURRENT_ACTIVITY);
      const state = await editorState(page, CURRENT_ACTIVITY);
      assert(state.isSelect, "the fa editor lost the Primary Resource picker");
      assert((state.labelText ?? "").includes("منبع اصلی"), `fa label ${JSON.stringify(state.labelText)}`);
      assert(state.options.some((option) => option.label.includes("بدون منبع اصلی")), "the fa picker lost its clear choice");
      assert(state.overflow <= 0, `fa editor overflows the page by ${state.overflow}px`);
      await capture(page, "10-editor-fa-1280");
      await page.evaluate(`document.querySelector('[data-activity-update-form="${CURRENT_ACTIVITY}"]')?.remove()`);
      await setLanguage(page, "en");
      await setViewport(page, 1440, 900);
      return { label: state.labelText, options: state.options.length, overflow: state.overflow, viewport: "1280x720" };
    });

    await scenario("11", "The run produced no unexpected exception, console error or 5xx", async () => {
      assert(exceptions.length === 0, `page exceptions: ${exceptions.slice(0, 2).join(" | ")}`);
      assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 2).join(" | ")}`);
      assert(apiFailures.length === 0, `5xx responses: ${JSON.stringify(apiFailures.slice(0, 2))}`);
      return { exceptions: exceptions.length, consoleErrors: consoleErrors.length, apiFailures: apiFailures.length };
    });

    writeReport();
    log(`\n${report.passed}/${scenarios.length} scenarios passed; artifacts in ${evidenceDir}`);
  } catch (error) {
    log(`FAILED: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
    try {
      await capture(page, "99-failure");
    } catch (captureError) {
      log(`screenshot after failure failed: ${captureError}`);
    }
  } finally {
    writeReport();
    try { page.cdp.close(); } catch {}
    try { chrome.child?.kill("SIGKILL"); } catch {}
    if (witness) await witness.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\n${scenarios.length - failed}/${scenarios.length} scenarios passed`);
  if (failed > 0 || scenarios.length === 0) process.exitCode = 1;
}

void main();
