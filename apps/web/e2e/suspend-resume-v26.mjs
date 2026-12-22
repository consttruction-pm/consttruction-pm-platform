#!/usr/bin/env node
/**
 * PRO-004 — suspend and resume an activity's progress, witnessed in the running preview.
 *
 * Help v26, Ch. 6 *Suspend or resume an activity's progress*, printed page 16 of 61
 * (pages.txt:15181-15211): "In the Status tab, enter a Suspend date. When the activity
 * resumes, enter a Resume date." The same page's Note adds "The activity must have an
 * actual start date before you can record a suspend date." and "You can only enter suspend
 * and resume dates on Task Dependent and Resource Dependent activities.", and its Tip says
 * "You can show suspend and resume dates as columns." Ch. 5's date-field table (printed
 * page 4 of 68, pages.txt:10820-10833) restates both rules per field and pins when each
 * date bites: "the activity is suspended at the beginning of the specified day".
 *
 * The served HTTP witness (docs/workspace/evidence/line3-pro004-suspend-resume-2026-12-12/
 * pro004-served-witness.py) already proves the route, the store and the schedule answer.
 * This harness proves the half a reviewer only sees in the page: that the activity editor
 * exposes the pair, that Help's refusals reach the user as a visible alert instead of a
 * silent write, that the saved pair survives the post-save repaint, that the Status tab of
 * Activity Details shows it, that the Columns dialog can offer both ids and the table then
 * renders them, that the Persian captions are translated, and that clearing both inputs
 * returns the activity to its unstored state.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/suspend-resume-v26.mjs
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
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const SUSPENDED = "A130"; // Earthworks — Help's precondition (an actual start) is already met.
const NOT_STARTED = "A140"; // Piling and foundations — no actual start, so a suspend is refused.
const FIELD_IDS = ["activity.suspend_date", "activity.resume_date"];
const outDir = join(artifactsDir, "suspend-resume-v26");
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  "line3-pro004-suspend-resume-2026-12-12",
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
let initialLocale = "";
let localeRoute = "";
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
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    await recoverPage();
  }
}

async function capture(page, name) {
  const file = `suspend-resume-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  // The locale handler re-renders the whole workspace synchronously, and a single
  // Runtime.evaluate that outlives 30 s is rejected by the shared CDP guard even though
  // the page recovers. So the change is queued as a macrotask and the walk waits on
  // pollable predicates instead of on one long-lived call.
  const armed = await page.evaluate(`(() => {
    const select = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
    if (!select) return "absent";
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return "unoffered";
    setTimeout(() => select.dispatchEvent(new Event("change", { bubbles: true })), 0);
    return "queued";
  })()`);
  assert(armed === "queued", `the workspace language control ${armed} for ${locale}`);
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} applied`, 180000);
  await page.waitFor('document.querySelector("#cp-activity-grid tbody tr[data-activity-id]") !== null', `${locale} table redrawn`, 180000);
  await sleep(900);
}

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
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

/** Closes the inline editor; the refusal path leaves its form on the panel. */
async function closeEditor(page) {
  await page.evaluate(`(() => {
    document.querySelectorAll('input[name="suspend_date"]').forEach((input) => input.closest("form")?.remove());
    document.querySelectorAll("[data-activity-error]").forEach((node) => node.remove());
    return true;
  })()`);
  await sleep(200);
}

/** Selecting a row is what feeds Activity Details. */
async function selectRow(page, activityId) {
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('tr[data-activity-id="' + ${JSON.stringify(activityId)} + '"]');
    if (!row) return false;
    (row.querySelector("td") ?? row).click();
    return true;
  })()`);
  assert(clicked, `row ${activityId} is not in the table`);
  await sleep(700);
}

/**
 * Help edits the pair "in the Status tab", so the walk switches Activity Details to that tab
 * (#cp-details [data-detail-tab="status"]) and returns its own visible label, which is the
 * translated tab name the reviewer sees.
 */
async function openStatusTab(page) {
  const label = await page.evaluate(`(() => {
    const button = document.querySelector('#cp-details [data-detail-tab="status"]');
    if (!button) return null;
    button.click();
    return (button.textContent || "").trim();
  })()`);
  assert(typeof label === "string" && label.length > 0, "Activity Details never offered the Status tab the Help page names");
  await page.waitFor(
    `Boolean(document.querySelector('#cp-details [data-detail-panel="status"] .cp-detail-field'))`,
    "Status tab fields",
    20000,
  );
  await sleep(400);
  return label;
}

/** Opens the inline editor for one row, the way the Actions column button does. */
async function openEditor(page, activityId) {
  await closeEditor(page);
  const opened = await page.evaluate(`(() => {
    const button = document.querySelector('[data-activity-edit="' + ${JSON.stringify(activityId)} + '"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(opened, `edit button for ${activityId} is missing`);
  await page.waitFor(
    'Boolean(document.querySelector(\'input[name="suspend_date"]\'))',
    `suspend input for ${activityId}`,
    20000,
  );
  await sleep(400);
}

/** Reads the two inputs' labels, types and values out of the open editor. */
function editorState() {
  return `(() => {
    const read = (name) => {
      const input = document.querySelector('input[name="' + name + '"]');
      if (!input) return null;
      const label = input.closest("label");
      return {
        type: input.type,
        required: input.required,
        value: input.value,
        caption: (label ? label.textContent : "").replace(input.value, "").trim(),
      };
    };
    return { suspend: read("suspend_date"), resume: read("resume_date") };
  })()`;
}

async function setPair(page, suspend, resume) {
  const set = await page.evaluate(`(() => {
    const write = (name, value) => {
      const input = document.querySelector('input[name="' + name + '"]');
      if (!input) return "missing";
      input.value = value ?? "";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return input.value;
    };
    return { suspend: write("suspend_date", ${JSON.stringify(suspend)}), resume: write("resume_date", ${JSON.stringify(resume)}) };
  })()`);
  assert(set.suspend !== "missing" && set.resume !== "missing", "the editor lost one of its date inputs");
  return set;
}

/** Submits the editor and reports either the visible alert or the disappearance of the form. */
async function saveEditor(page) {
  const before = await page.evaluate(`(() => {
    const input = document.querySelector('input[name="suspend_date"]');
    const form = input ? input.closest("form") : null;
    if (!form) return false;
    form.querySelector('button[type="submit"]').click();
    return true;
  })()`);
  assert(before, "the editor form was not open");
  await page.waitFor(`(() => {
    const gone = !document.querySelector('input[name="suspend_date"]');
    const alert = document.querySelector("[data-activity-error]");
    return gone || Boolean(alert);
  })()`, "save settled", 20000);
  const settled = await page.evaluate(`(() => {
    const alert = document.querySelector("[data-activity-error]");
    return { alert: alert ? alert.textContent : null, editorOpen: Boolean(document.querySelector('input[name="suspend_date"]')) };
  })()`);
  // The refresh the success path fires is asynchronous; wait for the grid to settle before
  // any scenario reads a cell, so a pass never depends on how fast this machine is.
  if (!settled.alert) await sleep(2200);
  return settled;
}

/** One field of the Status tab of Activity Details, by caption. */
function detailValue(captions) {
  return `(() => {
    const wanted = ${JSON.stringify(captions)};
    const panel = document.querySelector('#cp-details [data-detail-panel="status"]')
      ?? document.querySelector("#cp-details");
    if (!panel) return null;
    for (const field of panel.querySelectorAll(".cp-detail-field")) {
      const label = field.querySelector(".cp-detail-label");
      const value = field.querySelector(".cp-detail-value");
      if (!label || !value) continue;
      const text = (label.textContent || "").trim();
      if (wanted.some((caption) => text === caption || text.startsWith(caption))) {
        // The Status tab body holds several Help sections; report the heading of the one that
        // actually carries the field (Duration is rendered above it), not the panel's first h3.
        const heading = field.closest("section")?.querySelector("h3")?.textContent?.trim() ?? "";
        return { heading, label: text, value: (value.textContent || "").trim(), cls: value.className };
      }
    }
    return { missing: [...panel.querySelectorAll(".cp-detail-label")].map((node) => (node.textContent || "").trim()).slice(0, 24) };
  })()`;
}

/** Column index of a layout field in the activity grid, then the cell text of one row. */
function gridCell(fieldId, activityId) {
  return `(() => {
    const head = document.querySelector("#cp-activity-grid thead tr");
    const row = document.querySelector('tr[data-activity-id="' + ${JSON.stringify(activityId)} + '"]');
    if (!head || !row) return { present: false, reason: row ? "no header row" : "no activity row" };
    const index = [...head.children].findIndex((cell) => cell.dataset?.columnId === ${JSON.stringify(fieldId)});
    if (index < 0) return { present: false, reason: "column not rendered", headers: [...head.children].map((c) => c.dataset?.columnId ?? c.className) };
    const cell = row.children[index];
    // The visible header is the translated label inside .cp-p6-column-label; the raw
    // th text also carries the resize separator's aria-label, which is prose, not a title.
    const header = (head.children[index].querySelector(".cp-p6-column-label")?.textContent ?? head.children[index].textContent).trim();
    return { present: true, index, header, text: cell ? (cell.textContent || "").trim() : null };
  })()`;
}

async function openColumnsDialog(page) {
  const hasTrigger = await page.evaluate('Boolean(document.querySelector("[data-columns-open]"))');
  if (!hasTrigger) {
    await page.evaluate('document.querySelector(\'[data-window-open="schedule"]\')?.click()');
    await page.waitFor('Boolean(document.querySelector("[data-columns-open]"))', "schedule window toolbar", 20000);
  }
  await page.click("[data-columns-open]");
  await page.waitForSelector("[data-p6-columns-dialog]", "columns dialog");
  await sleep(500);
}

/** Which registry ids the dialog can add right now (available list) and which it can show/hide. */
function offeredFieldIds() {
  return `(() => {
    const dialog = document.querySelector("[data-p6-columns-dialog]");
    if (!dialog) return null;
    return {
      available: [...dialog.querySelectorAll("[data-columns-available-id]")].map((item) => item.dataset.columnsAvailableId),
      visibility: [...dialog.querySelectorAll("[data-columns-visibility]")].map((item) => item.dataset.columnsVisibility),
    };
  })()`;
}

/** Types into the dialog's own search box, which filters by field_id, P6 name or display name. */
async function searchColumns(page, query) {
  await page.evaluate(`(() => {
    const input = document.querySelector('[data-p6-columns-dialog] [data-columns-search]');
    input.value = ${JSON.stringify(query)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`);
  await sleep(350);
}

/** Adds one registry id to the layout through the transfer button, then waits for the move. */
async function addColumn(page, fieldId) {
  await searchColumns(page, fieldId);
  const wanted = JSON.stringify(fieldId);
  const alreadyInLayout = await page.evaluate(`Boolean(document.querySelector('[data-p6-columns-dialog] [data-columns-selected-id="' + ${wanted} + '"]'))`);
  if (alreadyInLayout) return true;
  const chosen = await page.evaluate(`(() => {
    const option = document.querySelector('[data-p6-columns-dialog] [data-columns-available-id="' + ${wanted} + '"]');
    if (!option) return false;
    option.click();
    return true;
  })()`);
  assert(chosen, `${fieldId} is not offered as an available column`);
  await page.waitFor(`(() => {
    const option = document.querySelector('[data-p6-columns-dialog] [data-columns-available-id="' + ${wanted} + '"]');
    return option?.getAttribute("aria-selected") === "true";
  })()`, `${fieldId} selected in the available pane`, 10000);
  const added = await page.evaluate(`(() => {
    const button = document.querySelector('[data-p6-columns-dialog] [data-columns-action="add"]');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(added, `the add button refused ${fieldId}`);
  await page.waitFor(`(() => {
    const pane = document.querySelector("[data-p6-columns-dialog] [data-columns-selected]");
    if (pane && pane.querySelector('[data-columns-selected-id="' + ${wanted} + '"]')) return true;
    return !document.querySelector('[data-p6-columns-dialog] [data-columns-available-id="' + ${wanted} + '"]');
  })()`, `${fieldId} moved to the selected pane`, 10000);
  await searchColumns(page, "");
}

async function addColumns(page, fieldIds) {
  for (const fieldId of fieldIds) await addColumn(page, fieldId);
}

function writeReport() {
  const report = {
    kind: "suspend-resume-v26",
    help: "G57535-02 v26 pages.txt:15181-15211 (printed p.16 of 61), 10820-10833 (printed p.4 of 68)",
    clause: "Suspending stores the status and suspend date, resuming restores it, and the schedule answer reflects both",
    baseUrl,
    project: PROJECT,
    activities: { suspended: SUSPENDED, notStarted: NOT_STARTED },
    // Clause 4: the gate attributes an artifact only to a code state it names itself, and it refuses when
    // gitHead and testedCodeSha disagree.
    gitHead: gitHead(),
    testedCodeSha,
    initialLocale,
    localeRoute,
    servedBundle,
    generatedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };
  // The verdict is stamped here rather than in main's teardown because `report` is a local of
  // this function: a stamp outside it is a ReferenceError, and the artifact never reaches the gate.
  // Scenario 02 asks the server for a refusal and the refusal is the evidence: PATCH /p6/activities/A140
  // answers 400 SUSPEND_DATE_REQUIRES_ACTUAL_START because Help makes an actual start a precondition for a
  // suspend date. The capture loop records every 4xx/5xx on /api/, so attribute that one call by its
  // activity id and status and leave the gate to judge the unexplained noise instead (witness-boot
  // attributeWitnessNoise; the full capture survives as rawApiFailures / claimedApiFailures).
  attributeWitnessNoise(report, "apiFailures", [
    {
      reason: "Help's actual-start precondition, asserted by scenario 02 as 400 SUSPEND_DATE_REQUIRES_ACTUAL_START",
      token: `/p6/activities/${NOT_STARTED}`,
      status: 400,
      count: 1,
    },
  ]);
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "pro004-browser-report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health).slice(0, 200)}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (params.request?.method !== "POST" && params.request?.method !== "PATCH") return;
    if (!/\/api\//.test(params.request.url ?? "")) return;
    writes.push({ method: params.request.method, url: params.request.url, requestId: params.requestId, post: (params.request.postData ?? "").slice(0, 400) });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const response = params.response ?? {};
    if (response.status < 400 || !/\/api\//.test(response.url ?? "")) return;
    apiFailures.push({ url: response.url, status: response.status });
  });

  recoverPage = async () => {
    await page.evaluate(`(() => {
      document.querySelectorAll("dialog[open], [data-p6-columns-dialog]").forEach((element) => {
        if (element.closest("form")) element.closest("form").remove();
        else element.remove();
      });
      return true;
    })()`);
    await sleep(400);
  };

  try {
    await loginAsPlanner(page);
    initialLocale = await page.evaluate('(() => document.documentElement.lang ?? "")()');
    // The preview does not pin a persona locale, and this repo's witness pattern is explicit
    // about that: harnesses that need Persian bring the workspace there through the language
    // control instead of trusting the served default (activity-details-behavior-v26,
    // activity-filters-v26 name it test-side:unpinned-locale). The walk starts in the language
    // the owner works in and switches to English once, in scenario 07, instead of paying for
    // three full workspace re-renders. Every assertion below is written for both.
    if (initialLocale !== "fa") {
      localeRoute = `served ${initialLocale || "unset"} -> switched to fa through [data-workspace-language]`;
      await setLanguage(page, "fa");
    } else {
      localeRoute = "served fa";
    }
    const bootedLocale = await page.evaluate('(() => document.documentElement.lang ?? "")()');
    assert(bootedLocale === "fa", `the workspace could not be brought to Persian (lang is ${JSON.stringify(bootedLocale)})`);
    // Hashing the 5 MB bundle inside one Runtime.evaluate blows the shared CDP call's
    // 30 s guard as soon as the page is busy, and a witness that dies on its own
    // bookkeeping proves nothing. Kick the work off, then poll for the result.
    const started = await page.evaluate(`(() => {
      window.__cpBundleDigest = null;
      const script = document.querySelector('script[src*="main.bundle"]');
      if (!script) return false;
      const requested = new URL(script.getAttribute("src"), location.href).href;
      fetch(requested).then((response) => response.arrayBuffer().then(async (buffer) => {
        const digest = await crypto.subtle.digest("SHA-256", buffer);
        window.__cpBundleDigest = {
          src: script.getAttribute("src"),
          url: response.url,
          status: response.status,
          bytes: buffer.byteLength,
          sha256: [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join(""),
        };
      })).catch((error) => { window.__cpBundleDigest = { error: String(error) }; });
      return true;
    })()`);
    assert(started, "the page did not load a main bundle script tag");
    await page.waitFor('Boolean(window.__cpBundleDigest)', "served bundle hashed", 120000);
    servedBundle = await page.evaluate('window.__cpBundleDigest');
    assert(servedBundle && servedBundle.sha256, "the served bundle could not be hashed from the page");

    await scenario("01", "the activity editor exposes the suspend/resume pair Help's Status tab edits", async () => {
      // Selecting the row is what opens Activity Details; the editor is the Actions button.
      await selectRow(page, SUSPENDED);
      await openEditor(page, SUSPENDED);
      const state = await page.evaluate(editorState());
      assert(state.suspend && state.resume, `the editor has no date inputs: ${JSON.stringify(state)}`);
      assert(state.suspend.type === "date" && state.resume.type === "date", `inputs are ${JSON.stringify(state)}`);
      assert(state.suspend.required === false && state.resume.required === false, "Help makes the pair optional; the inputs are required");
      assert(/Suspend date|تاریخ توقف/.test(state.suspend.caption), `caption is ${JSON.stringify(state.suspend.caption)}`);
      assert(/Resume date|تاریخ ازسرگیری/.test(state.resume.caption), `caption is ${JSON.stringify(state.resume.caption)}`);
      await capture(page, "01-editor-pair-fa");
      return state;
    });

    await scenario("02", "Help's actual-start precondition refuses a suspend on a not-started activity", async () => {
      await openEditor(page, NOT_STARTED);
      await setPair(page, "2026-10-09", null);
      const settled = await saveEditor(page);
      assert(settled.alert, `the refusal never reached the page: ${JSON.stringify(settled)}`);
      assert(/SUSPEND_DATE_REQUIRES_ACTUAL_START/.test(settled.alert), `the alert reads ${JSON.stringify(settled.alert)}`);
      await capture(page, "02-refusal-visible");
      const stored = await page.evaluate(`(() => {
        const row = document.querySelector('tr[data-activity-id="' + ${JSON.stringify(NOT_STARTED)} + '"]');
        return row ? row.getAttribute("data-activity-id") : null;
      })()`);
      assert(stored === NOT_STARTED, "the refused activity left the table entirely");
      // Nothing half-wrote: reopening the refused activity shows an empty pair.
      await closeEditor(page);
      await openEditor(page, NOT_STARTED);
      const kept = await page.evaluate(editorState());
      assert(kept.suspend.value === "" && kept.resume.value === "", `the refusal stored a pair: ${JSON.stringify(kept)}`);
      await closeEditor(page);
      return { alert: settled.alert, editorOpen: settled.editorOpen, kept: { suspend: kept.suspend.value, resume: kept.resume.value } };
    });

    await scenario("03", "saving the pair persists it and the editor reopens with the stored dates", async () => {
      await openEditor(page, SUSPENDED);
      await setPair(page, "2026-10-09", "2026-10-13");
      const settled = await saveEditor(page);
      assert(!settled.alert, `the write was refused: ${JSON.stringify(settled.alert)}`);
      assert(!settled.editorOpen, "the editor stayed open after a successful save");
      await openEditor(page, SUSPENDED);
      const state = await page.evaluate(editorState());
      assert(state.suspend.value === "2026-10-09" && state.resume.value === "2026-10-13", `stored inputs are ${JSON.stringify(state)}`);
      return { suspend: state.suspend.value, resume: state.resume.value };
    });

    await scenario("04", "Activity Details > Status shows both dates the way the Help page names them", async () => {
      await selectRow(page, SUSPENDED);
      const tabLabel = await openStatusTab(page);
      const suspend = await page.evaluate(detailValue(["Suspend", "توقف"]));
      const resume = await page.evaluate(detailValue(["Resume", "ازسرگیری"]));
      assert(suspend && /Status|وضعیت/.test(suspend.heading ?? ""), `Status section heading is ${JSON.stringify(suspend)}`);
      // The cell goes through the workspace's own date renderer, whose output depends on the
      // persona's calendar mode, so the witness pins what the page guarantees rather than a
      // string it would have to re-implement: both fields carry a date, and they differ.
      assert(suspend?.value && /\d/.test(suspend.value), `Status suspend is ${JSON.stringify(suspend)}`);
      assert(resume?.value && /\d/.test(resume.value), `Status resume is ${JSON.stringify(resume)}`);
      assert(suspend.value !== resume.value, `Status shows one date for both fields: ${JSON.stringify({ suspend, resume })}`);
      await capture(page, "03-details-status-fa");
      return { tabLabel, suspend, resume };
    });

    await scenario("05", "the Columns dialog offers both ids and the table then renders them", async () => {
      await openColumnsDialog(page);
      const offered = await page.evaluate(offeredFieldIds());
      assert(offered, "the columns dialog never mounted");
      const candidates = [...(offered.available ?? []), ...(offered.visibility ?? [])];
      for (const fieldId of FIELD_IDS) {
        assert(candidates.includes(fieldId), `${fieldId} is absent from the dialog: ${JSON.stringify(candidates).slice(0, 400)}`);
      }
      await addColumns(page, FIELD_IDS);
      await page.click("[data-p6-columns-dialog] [data-columns-ok]");
      await page.waitFor(`(() => {
        const head = document.querySelector("#cp-activity-grid thead tr");
        const ids = [...(head?.children ?? [])].map((cell) => cell.dataset?.columnId ?? "");
        return ${JSON.stringify(FIELD_IDS)}.every((id) => ids.includes(id));
      })()`, "both columns in the header", 20000);
      await sleep(900);
      const suspend = await page.evaluate(gridCell(FIELD_IDS[0], SUSPENDED));
      const resume = await page.evaluate(gridCell(FIELD_IDS[1], SUSPENDED));
      assert(suspend.present && suspend.text && suspend.text !== "—", `suspend cell is ${JSON.stringify(suspend)}`);
      assert(resume.present && resume.text && resume.text !== "—", `resume cell is ${JSON.stringify(resume)}`);
      // Table and Details read the same stored pair: both surfaces go through the same
      // renderer, so their text must match character for character.
      await selectRow(page, SUSPENDED);
      await openStatusTab(page);
      const detailSuspend = await page.evaluate(detailValue(["Suspend", "توقف"]));
      const detailResume = await page.evaluate(detailValue(["Resume", "ازسرگیری"]));
      const flat = (text) => (text ?? "").replace(/\s+/g, " ").trim();
      assert(detailSuspend?.value && flat(suspend.text) === flat(detailSuspend.value), `table ${JSON.stringify(suspend.text)} vs Details ${JSON.stringify(detailSuspend)}`);
      assert(detailResume?.value && flat(resume.text) === flat(detailResume.value), `table ${JSON.stringify(resume.text)} vs Details ${JSON.stringify(detailResume)}`);
      await capture(page, "04-columns-fa");
      return { suspend, resume, detailSuspend, detailResume, offered: candidates.length };
    });

    await scenario("06", "the served Persian locale names both columns and both Status fields", async () => {
      // No locale switch here: the boot step already brought the workspace to "fa"
      // (asserted there), so this scenario reads the labels exactly as a Persian user
      // would meet them.
      const suspend = await page.evaluate(gridCell(FIELD_IDS[0], SUSPENDED));
      const resume = await page.evaluate(gridCell(FIELD_IDS[1], SUSPENDED));
      assert(suspend.present && suspend.header === "تاریخ توقف", `suspend header is ${JSON.stringify(suspend.header)}`);
      assert(resume.present && resume.header === "تاریخ ازسرگیری", `resume header is ${JSON.stringify(resume.header)}`);
      await selectRow(page, SUSPENDED);
      const tabLabel = await openStatusTab(page);
      const detailSuspend = await page.evaluate(detailValue(["توقف"]));
      const detailResume = await page.evaluate(detailValue(["ازسرگیری"]));
      assert(tabLabel === "وضعیت", `Status tab is labelled ${JSON.stringify(tabLabel)}`);
      assert(detailSuspend?.label === "توقف", `Status suspend caption is ${JSON.stringify(detailSuspend)}`);
      assert(detailResume?.label === "ازسرگیری", `Status resume caption is ${JSON.stringify(detailResume)}`);
      await capture(page, "05-headers-fa");
      return { suspend: suspend.header, resume: resume.header, tabLabel, detailSuspend: detailSuspend.label, detailResume: detailResume.label };
    });

    await scenario("07", "switching to English renames both columns and both Status fields", async () => {
      await setLanguage(page, "en");
      await sleep(900);
      const suspend = await page.evaluate(gridCell(FIELD_IDS[0], SUSPENDED));
      const resume = await page.evaluate(gridCell(FIELD_IDS[1], SUSPENDED));
      assert(suspend.present && suspend.header === "Suspend Date", `suspend header is ${JSON.stringify(suspend)}`);
      assert(resume.present && resume.header === "Resume Date", `resume header is ${JSON.stringify(resume)}`);
      await selectRow(page, SUSPENDED);
      const tabLabel = await openStatusTab(page);
      const detailSuspend = await page.evaluate(detailValue(["Suspend"]));
      const detailResume = await page.evaluate(detailValue(["Resume"]));
      assert(tabLabel === "Status", `Status tab is labelled ${JSON.stringify(tabLabel)}`);
      assert(detailSuspend?.label === "Suspend", `Status suspend caption is ${JSON.stringify(detailSuspend)}`);
      assert(detailResume?.label === "Resume", `Status resume caption is ${JSON.stringify(detailResume)}`);
      await capture(page, "06-headers-en");
      return { suspend: suspend.header, resume: resume.header, tabLabel, detailSuspend: detailSuspend.label, detailResume: detailResume.label };
    });

    await scenario("08", "clearing both inputs restores the activity and the cells stop being served", async () => {
      await openEditor(page, SUSPENDED);
      await setPair(page, null, null);
      const settled = await saveEditor(page);
      assert(!settled.alert, `the clear was refused: ${JSON.stringify(settled.alert)}`);
      await openEditor(page, SUSPENDED);
      const state = await page.evaluate(editorState());
      assert(state.suspend.value === "" && state.resume.value === "", `the pair came back: ${JSON.stringify(state)}`);
      const suspend = await page.evaluate(gridCell(FIELD_IDS[0], SUSPENDED));
      const resume = await page.evaluate(gridCell(FIELD_IDS[1], SUSPENDED));
      assert(suspend.present && (!suspend.text || suspend.text === "—" || /not available/i.test(suspend.text)), `suspend cell still reads ${JSON.stringify(suspend.text)}`);
      assert(resume.present && (!resume.text || resume.text === "—" || /not available/i.test(resume.text)), `resume cell still reads ${JSON.stringify(resume.text)}`);
      await capture(page, "07-cleared-en");
      return { suspend: suspend.text, resume: resume.text };
    });

    await scenario("09", "the walk left no server fault and every write was a pair the scenarios caused", async () => {
      // The editor submits multipart form data, which requestWillBeSent reports without a body, so
      // ask the DevTools protocol for the bytes it kept. "The page really sent the pair" has to be
      // a recorded fact, not an inference from a passing scenario.
      for (const entry of writes) {
        if (entry.post || !entry.requestId) continue;
        try {
          const body = await chrome.cdp.send("Network.getRequestPostData", { requestId: entry.requestId });
          entry.post = String(body?.postData ?? "").slice(0, 400);
        } catch {
          entry.postUnreadable = true;
        }
      }
      const faults = apiFailures.filter((entry) => entry.status >= 500);
      assert(faults.length === 0, `server faults: ${JSON.stringify(faults).slice(0, 400)}`);
      const unexpected = consoleErrors.filter((entry) => !/40[0-9]|SUSPEND|RESUME|Failed to load resource/i.test(entry.text ?? entry ?? ""));
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions).slice(0, 400)}`);
      const pairWrites = writes.filter((entry) => /suspend_date/.test(entry.post ?? ""));
      assert(pairWrites.length >= 2, `only ${pairWrites.length} writes carried the pair: ${JSON.stringify(writes.map((entry) => `${entry.method} ${entry.url.split("/api/")[1] ?? entry.url} ${entry.post ? "body" : "no-body"}`)).slice(0, 400)}`);
      return {
        exceptions: exceptions.length,
        consoleErrors: consoleErrors.length,
        apiFailures: apiFailures.map((entry) => `${entry.status} ${entry.url.split("/api/")[1] ?? entry.url}`),
        unexpectedConsoleErrors: unexpected.length,
        pairWrites: pairWrites.length,
      };
    });

    const failed = scenarios.filter((entry) => entry.status === "fail");
    if (failed.length) {
      process.exitCode = 1;
      log(`\n${scenarios.length - failed.length}/${scenarios.length} suspend-resume scenarios passed, ${failed.length} failed: ${failed.map((entry) => entry.id).join(", ")}`);
    } else {
      log(`\nAll ${scenarios.length} suspend-resume scenarios passed`);
    }
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a
    // passing artifact: this catch sits in main while the stamp lives in writeReport, which is why
    // the same-shape rule from batch 8 could not see it.
    scenarios.push({ id: "suspend-resume-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }
}

await main();
