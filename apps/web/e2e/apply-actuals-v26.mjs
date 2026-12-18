#!/usr/bin/env node
/**
 * CB-41 functional witness: Tools > Apply Actuals, driven in a real browser over the
 * p6-apply-actuals.v1 contract.
 *
 * Help authority (G57535-02, docs/reference/help/engineering-v26/pages.txt):
 *   * "Apply Actuals dialog box" — pages.txt:28706-28719 (printed "Page 12 of 187"; the block
 *     sits after the "Page 11 of 187" footer at :28674). It names five controls: Project(s) to be
 *     updated (Project ID, Project Name, Current Data Date, Project Planned Start date), A new data
 *     date is used when actuals are applied, New Data Date (Browse, or arrows over timesheet end
 *     dates), When actuals are applied from timesheets calculate activity remaining durations, Apply.
 *   * The procedure and the one switch — Ch.6, printed "Page 16 of 61" ("for all activities and
 *     resource assignments for the periods between the current data date and the new data date",
 *     each project listed with its own data date and planned start) and "Page 17 of 61" (the switch
 *     deciding Fixed Units / Fixed Units-Time only versus every duration type).
 *   * The write is privilege-gated — Admin > Project "Apply Actuals option", G57530-01 read out of
 *     the committed text at chunk 489 (footer "Page 35 of 49"), surfaced in this build as
 *     project.apply_actuals (Ch.12 printed p.489 of that manual).
 *   * Help's multi-project apply runs through the job service — Ch.11 printed "Page 14 of 31". That
 *     is Enterprise scope, and it is the first of the two reasons this unit's verdict stays PARTIAL.
 *
 * What this file proves in the browser, and what it deliberately does not:
 *   proves   — all five Help controls are painted and carry the server's own values; the dialog
 *              lists each openable project with its own data date and planned start; the arrows walk
 *              only the period ends the row offered; a date the row did not offer is declared, not
 *              silently accepted; Plan writes nothing; the first Apply never writes (confirm-before-
 *              write); exactly one POST /run per selected project; the moved data date and the run's
 *              receipt are server truth re-read after the write; a refused project keeps its own row
 *              and names its own code; closing leaves no second window behind.
 *   declares — the five caption/shape divergences D1-D5 recorded in
 *              docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv row 125, and the seeded
 *              financial period this run creates through the shipped Admin > Financial Periods
 *              contract so that D1's arrows have real period ends to step over. The seed is a write
 *              through a public route, named in the artefact, and deleted again unless the register
 *              refuses (a period that now carries actuals must survive: G57530-01 p.24).
 *
 * Sibling harnesses: global-change-v26.mjs (CB-40), monitor-thresholds-v26.mjs (CB-39).
 * Contract string in the artefact: cubi-apply-actuals-v26.v1
 */
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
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
const COMMAND = "tools.apply-actuals";
const CONTRACT = "p6-apply-actuals.v1";
const repoRoot = join(import.meta.dirname, "..", "..", "..");
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "cb41";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "apply-actuals-v26");
const evidenceDir = join(repoRoot, "docs", "workspace", "evidence", `apply-actuals-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const BASE = `/api/projects/${encodeURIComponent(PROJECT)}/p6/apply-actuals`;
const PERIODS = `/api/projects/${encodeURIComponent(PROJECT)}/p6/financial-periods`;

// Help's own words, so a caption that drifts back toward the reference product is visible here.
const HELP_WORDS = ["Browse", "Project Planned Start date", "Project(s) to be updated"];
// The five divergences the verdict row declares; each is asserted against the painted window.
const DIVERGENCES = [
  { id: "D1", token: 'data-apply-action="step-date"', why: "arrows over the row's own period ends, no Browse dialog (pages.txt:28706-28719, workspace-apply-actuals.ts:474-476)" },
  { id: "D2", token: "<th>Planned Start</th>", why: "width-bounded column caption instead of Help's \"Project Planned Start date\" (:510)" },
  { id: "D3", token: 'data-apply-tab="projects"', why: "the project list is the Projects tab, not a section caption (:494, table at :552)" },
  { id: "D4", token: "Data date", why: "one select captioned \"Data date\" carries Help's \"A new data date is used when actuals are applied\" choice, keeping both of Help's wordings as its option labels (:469-471)" },
  { id: "D5", token: "Use the following rules for recalculating progress", why: "Help's two rules sit under CUBI's own group caption, which is not Help's text (:465-467)" },
];
const CEILING_MARKERS = ["Engineering scope only", "one project run", "applied once"];

const STAMP = new Date().toISOString().replace(/[-:TZ.]/g, "").slice(0, 12).toUpperCase();
const PERIOD_ID = `E2E-AA-${STAMP}`;
/** Every period this run creates. The cleanup has to remove all of them, not only the last. */
const seededIds = [];
// Five Help controls, five declared divergences, and the write path: fifteen scenarios is the census
// this witness owes. A short run is a failed run, not a cheaper one.
const EXPECTED_SCENARIOS = 15;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const apiReads = [];
const scenarios = [];
const screenshots = [];
const screenshotDigests = {};
let appsWebStatusAtCapture = [];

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
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}

const DIALOG = "dialog[data-apply-actuals-dialog]";
/** Selectors are composed in Node, never by string addition inside the page (CB-39's vacuity rule). */
const sel = (...parts) => `${DIALOG} ${parts.join(" ")}`;
const attr = (name, value) => `[${name}="${value}"]`;

/** Runs in the page so the request carries the preview session, like every sibling harness. */
async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json" },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    const text = await response.text();
    let parsed = null;
    try { parsed = JSON.parse(text); } catch { parsed = text.slice(0, 200); }
    return { status: response.status, body: parsed };
  })()`, { awaitPromise: true });
}

/** The dialog row as the server holds it — the second opinion, never the source of an assertion. */
async function serverRow(page, project = PROJECT) {
  const path = `/api/projects/${encodeURIComponent(project)}/p6/apply-actuals`;
  const result = await api(page, "GET", path);
  assert(result.status === 200, `row read ${project} -> ${JSON.stringify(result).slice(0, 200)}`);
  assert(result.body?.contract_version === CONTRACT, `row contract -> ${result.body?.contract_version}`);
  return result.body;
}
async function serverCatalogue(page) {
  const result = await api(page, "GET", `${BASE}/catalogue`);
  assert(result.status === 200, `catalogue read -> ${JSON.stringify(result).slice(0, 200)}`);
  assert(result.body?.contract_version === CONTRACT, `catalogue contract -> ${result.body?.contract_version}`);
  return result.body;
}
async function serverRuns(page) {
  const result = await api(page, "GET", `${BASE}/runs?limit=20`);
  assert(result.status === 200, `runs read -> ${JSON.stringify(result).slice(0, 200)}`);
  return result.body;
}

/**
 * Everything asserted below is read off the painted window; the HTTP layer is only ever the second
 * opinion. Field names come from the shipped markup's own data-* hooks.
 */
async function probe(page) {
  return page.evaluate(`(() => {
    const dialogs = [...document.querySelectorAll("dialog[data-apply-actuals-dialog]")];
    if (dialogs.length === 0) return { present: false, open: false, dialogs: 0 };
    const dialog = dialogs[0];
    if (!dialog.open) return { present: true, open: false, dialogs: dialogs.length };
    const host = dialog.querySelector("[data-apply-actuals-host]");
    const body = dialog.querySelector("[data-apply-body]");
    const toolbar = dialog.querySelector("[data-apply-toolbar]");
    const text = (el) => (el ? (el.textContent || "").replace(/\\s+/g, " ").trim() : null);
    const list = (root, selector) => [...root.querySelectorAll(selector)];
    const buttons = list(dialog, "[data-apply-action]").map((el) => ({
      action: el.dataset.applyAction,
      step: el.dataset.step ?? null,
      label: text(el) || el.getAttribute("aria-label") || "",
      disabled: Boolean(el.disabled),
    }));
    const optionValues = (el) => (el ? [...el.options].map((option) => option.value) : []);
    const modeSelect = dialog.querySelector("[data-apply-mode]");
    const dateModeSelect = dialog.querySelector("[data-apply-date-mode]");
    const dateInput = dialog.querySelector("[data-apply-date]");
    const group = dialog.querySelector("[data-apply-new-date]");
    const head = dialog.querySelector("#cp-apply-actuals-heading");
    return {
      present: true,
      open: true,
      dialogs: dialogs.length,
      dir: dialog.getAttribute("dir") ?? "",
      heading: text(head),
      wholeText: text(dialog),
      activeTab: body?.dataset.applyActiveTab ?? null,
      active: body?.dataset.applyActive ?? null,
      canApply: body?.dataset.canApply ?? null,
      confirming: body?.dataset.confirming ?? null,
      toolbarButtons: buttons.filter((entry) => entry.action !== "close-dialog"),
      closeLabel: buttons.find((entry) => entry.action === "close-dialog")?.label ?? null,
      groupLabels: toolbar ? [...toolbar.querySelectorAll("label")].map((label) => text(label.firstChild) || text(label)) : [],
      modeValue: modeSelect ? modeSelect.value : null,
      modeOptions: optionValues(modeSelect),
      dateModeValue: dateModeSelect ? dateModeSelect.value : null,
      dateModeOptions: optionValues(dateModeSelect),
      dateModeLabels: dateModeSelect ? [...dateModeSelect.options].map((option) => text(option)) : [],
      newDateValue: dateInput ? dateInput.value : null,
      groupAria: list(dialog, "[data-apply-new-date] [aria-label]").map((el) => el.getAttribute("aria-label")),
      groupLive: group ? list(group, "button").map((b) => ({ step: b.dataset.step ?? null, disabled: Boolean(b.disabled) })) : [],
      planTitle: dialog.querySelector("[data-apply-action='plan']")?.getAttribute("title") ?? null,
      noPeriods: text(dialog.querySelector("[data-apply-no-periods]")),
      unoffered: text(dialog.querySelector("[data-apply-unoffered-date]")),
      tabs: list(dialog, "[data-apply-tab]").map((tab) => ({ key: tab.dataset.applyTab, label: text(tab), selected: tab.getAttribute("aria-selected") })),
      headers: list(dialog, "[data-apply-projects] thead th").map((th) => text(th)),
      projects: list(dialog, "[data-apply-row]").map((row) => ({
        id: row.dataset.applyRow,
        unreadable: row.dataset.unreadable ?? null,
        isActive: row.dataset.active ?? null,
        candidates: row.dataset.candidates ?? null,
        selected: Boolean(row.querySelector("[data-apply-select]")?.checked),
        cells: [...row.children].map((cell) => text(cell)),
        hasRowDate: Boolean(row.querySelector("[data-apply-row-date]")),
        rowDate: row.querySelector("[data-apply-row-date]")?.value ?? null,
        unofferedMark: row.querySelector("[data-apply-row-unoffered]") ? text(row.querySelector("[data-apply-row-unoffered]")) : null,
        refusalMark: row.querySelector("[data-apply-row-refusal]") ? text(row.querySelector("[data-apply-row-refusal]")) : null,
      })),
      scope: text(dialog.querySelector("[data-apply-scope]")),
      settingsMissing: text(dialog.querySelector("[data-apply-settings-missing]")),
      planEmpty: text(dialog.querySelector("[data-apply-plan-empty]")),
      planHead: text(dialog.querySelector("[data-apply-plan-head]")),
      planTotals: text(dialog.querySelector("[data-apply-plan-totals]")),
      planLimitations: text(dialog.querySelector("[data-apply-plan-limitations]")),
      refused: text(dialog.querySelector("[data-apply-refused]")),
      planRows: list(dialog, "[data-apply-plan-row]").map((row) => ({
        id: row.dataset.applyPlanRow,
        changed: row.dataset.changed ?? null,
        cells: [...row.children].map((cell) => text(cell)),
      })),
      runsCount: text(dialog.querySelector("[data-apply-runs-count]")),
      runs: list(dialog, "[data-apply-run]").map((row) => ({
        id: row.dataset.applyRun,
        cells: [...row.children].map((cell) => text(cell)),
      })),
      receipt: (() => {
        const el = dialog.querySelector("[data-apply-receipt]");
        return el ? { id: el.dataset.applyReceipt, text: text(el), paragraphs: list(el, "p").map((p) => text(p)) } : null;
      })(),
      receiptList: text(dialog.querySelector("[data-apply-receipts]")),
      notice: (() => {
        const el = dialog.querySelector("[data-apply-notice]");
        return el ? { text: text(el), state: el.dataset.state ?? null } : null;
      })(),
    };
  })()`);
}

async function settle(page, check = () => true, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await probe(page);
    if (last.open && check(last)) return last;
    await sleep(120);
  }
  // After a stall the state's scalars are the whole diagnosis, and wholeText is the longest field in it.
  // Witness run 50223346688 timed out on a date wait whose newDateValue this truncation had already cut away,
  // so the artifact could say the dialog was open but not what the arrows had painted. The values the predicate
  // reads lead now; the text is a footnote at a fixed budget.
  // The notice leads now: run 50240939429 stalled on a refusal whose whole diagnosis sat in
  // notice.text, and the 900-char budget cut it away exactly as the comment above predicts for
  // wholeText. No assertion changed - the failure message is what got readable.
  const { wholeText: stallText, notice: stallNotice, ...stallState } = last ?? {};
  throw new Error(`SETTLE_TIMEOUT: notice=${JSON.stringify(stallNotice ?? null)} state=${JSON.stringify(stallState).slice(0, 900)} | text ${String(stallText ?? "").replace(/\s+/g, " ").slice(0, 240)}`);
}

/** Opens the window the way a click on its Tools entry does. */
async function openWindow(page) {
  const route = await page.evaluate(`(() => {
    const visible = (el) => el && el.getClientRects().length > 0;
    const bound = [...document.querySelectorAll("[data-desktop-command]")].filter((el) => el.dataset.desktopCommand === ${JSON.stringify(COMMAND)});
    const rail = bound.find((el) => el.matches("[data-tool-rail-button]") && visible(el));
    const shown = bound.find((el) => visible(el));
    const target = rail ?? shown ?? bound[0];
    if (!target) return "no element bound to the command";
    if (target.hasAttribute("disabled") || target.getAttribute("aria-disabled") === "true") return "bound element is disabled";
    target.click();
    return rail ? "rail" : shown ? "visible menu item" : "menu item";
  })()`);
  assert(!route.startsWith("no ") && !route.startsWith("bound"),
    `${COMMAND}: ${route} — a stale apps/dist bundle shows exactly this face; run npm run build in apps/web`);
  await page.waitForSelector(`${DIALOG}[open]`, "apply actuals window open", 15000);
  return route;
}

async function closeWindow(page) {
  await press(page, "close-dialog");
  await sleep(400);
}

/** Presses one of the window's own action buttons; refuses to press a disabled one silently. */
async function press(page, action) {
  return pressAt(page, sel(attr("data-apply-action", action)), action);
}
/** Same, for a button only identifiable by a second attribute (a direction, a run id). */
async function pressAt(page, target, label) {
  // page.realClick dispatches CDP mouse events at the centre of the bounding rect and never asks what the
  // browser would paint there. A control inside the dialog's scroll container keeps a rect after its pixels
  // have been scrolled away, so the press lands on whatever covers the coordinate and the module simply never
  // sees it: witness run 50355457092 stalled scenario 10 for twenty seconds on exactly that, with
  // data-confirming still "true", no exception, no console error and no write. Scroll the control back into
  // the dialog first, then refuse to click a control the browser would not hit-test, and name the element that
  // is in the way so a red run says where the click actually went.
  const hit = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(target)});
    if (!b) return { state: "missing" };
    if (b.disabled) return { state: "disabled" };
    b.scrollIntoView({ block: "nearest", inline: "nearest" });
    const r = b.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return { state: "zero-box" };
    const x = Math.round(r.left + r.width / 2);
    const y = Math.round(r.top + r.height / 2);
    const top = document.elementFromPoint(x, y);
    const named = (el) => el.tagName.toLowerCase() + (el.dataset?.applyAction ? "[a=" + el.dataset.applyAction + "]" : "") +
      (el.dataset?.applyTab ? "[t=" + el.dataset.applyTab + "]" : "") + (el.className ? "." + String(el.className).split(" ")[0] : "");
    // An ancestor answering elementFromPoint is the clipped case, not a pass: the dialog itself reports back
    // when the control has been scrolled out of its frame, and a click there goes nowhere.
    const hittable = top === b || Boolean(top && b.contains(top));
    if (hittable) return { state: "live" };
    const box = document.querySelector("dialog[data-apply-actuals-dialog] [data-apply-body]");
    return {
      state: "covered",
      at: x + "," + y,
      over: top ? named(top) : "none",
      scroll: box ? box.scrollLeft + "/" + box.scrollTop + " of " + box.scrollWidth + "x" + box.scrollHeight : "n/a",
    };
  })()`);
  const where = hit.at ? ` (elementFromPoint ${hit.at} -> ${hit.over}, body scroll ${hit.scroll})` : "";
  assert(hit.state === "live", `the ${label} control is ${hit.state}${where}`);
  await page.realClick(target);
  await sleep(300);
  return target;
}

async function switchTab(page, tab) {
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(sel(attr("data-apply-tab", tab)))}).click(); return true; })()`);
  await sleep(320);
  const state = await probe(page);
  assert(state.activeTab === tab, `the ${tab} tab did not become the active tab (painted ${state.activeTab})`);
}

/** Tick a project's checkbox the way a click does, so the module's change handler runs. */
async function tickRow(page, projectId, wanted) {
  const target = sel(attr("data-apply-select", projectId));
  const before = await page.evaluate(`(() => {
    const box = document.querySelector(${JSON.stringify(target)});
    if (!box) return "missing";
    if (box.checked === ${JSON.stringify(wanted)}) return "already";
    return "needs";
  })()`);
  if (before === "needs") {
    // pressAt, not page.realClick: the Select column is the leftmost thing in a table wider than the dialog, so
    // a focus() on a row's date input can scroll it out of the frame, and a CDP click on a scrolled-away rect
    // hits the dialog's own background. Same rule as every other press in this harness.
    await pressAt(page, target, `${projectId} checkbox`);
    await sleep(300);
  }
  assert(before !== "missing", `no checkbox row for ${projectId}`);
  // The call has to be invoked: Runtime.evaluate hands an un-invoked arrow back as a function object, which is
  // truthy, stringifies as "[object Object]" and made this check fail for every project the loop touched.
  const after = await page.evaluate(`(() => document.querySelector(${JSON.stringify(target)})?.checked ?? null)()`);
  assert(after === wanted, `${projectId} checkbox is ${after}, wanted ${wanted}`);
}

/** Put a project back in the active slot the way an operator does, by naming it in its own row. */
async function focusRow(page, projectId) {
  const now = await page.evaluate(`(() => document.querySelector(${JSON.stringify(sel("[data-apply-body]"))})?.dataset.applyActive ?? null)()`);
  if (now === projectId) return;
  await pressAt(page, sel(`${attr("data-apply-action", "focus-project")}${attr("data-project", projectId)}`), `focus ${projectId}`);
  await settle(page, (state) => state.active === projectId);
}

async function setDate(page, value) {
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(sel("[data-apply-date]"))});
    if (!input) return "missing";
    input.focus();
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value;
  })()`);
  assert(typed === String(value), `typing a new data date produced ${typed}`);
  await sleep(280);
}

/** Sets one row's own New Data Date cell, which is Help's per-project column. */
async function setRowDate(page, projectId, value) {
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(sel(attr("data-apply-row-date", projectId)))});
    if (!input) return "missing";
    input.focus();
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value;
  })()`);
  assert(typed === String(value), `setting ${projectId}'s row date produced ${typed}`);
  await sleep(280);
}

/** Creates one financial period through the shipped Admin > Financial Periods contract. */
async function seedPeriod(page, period, periodId = PERIOD_ID) {
  if (!seededIds.includes(periodId)) seededIds.push(periodId);
  const result = await api(page, "POST", PERIODS, {
    period_id: periodId,
    name: `E2E Apply Actuals ${STAMP}`,
    start_date: period.start_date,
    end_date: period.end_date,
    status: "OPEN",
  });
  return result;
}
async function deletePeriod(page, periodId = PERIOD_ID) {
  return api(page, "DELETE", `${PERIODS}/${encodeURIComponent(periodId)}`);
}

async function capture(page, name) {
  // Two different states must not yield one byte-identical frame: wait for committed animation
  // frames, then record a digest so a duplicated frame is visible in the artefact.
  await Promise.race([
    page.evaluate("new Promise((resolve) => { let left = 3; const tick = () => { if (--left <= 0) return resolve(\"frames\"); requestAnimationFrame(tick); }; requestAnimationFrame(tick); })", { awaitPromise: true }),
    sleep(1500),
  ]);
  const file = `apply-actuals-v26/${name}.png`;
  await page.screenshot(file);
  const written = join(artifactsDir, file);
  const digest = createHash("sha256").update(readFileSync(written)).digest("hex").slice(0, 16);
  copyFileSync(written, join(evidenceDir, `${name}.png`));
  screenshots.push({ name, file: written, digest });
  screenshotDigests[name] = digest;
}

const planPosts = () => apiWrites.filter((entry) => /\/p6\/apply-actuals\/plan$/.test(entry.url));
// Not BASE-scoped: the dialog posts one run per selected project, and scenario 11 ticks two of them. Counting
// only the active project's path made the second write invisible here, so the settle waited sixty seconds for a
// count that could never arrive (witness run 50359466936) while the receipt line named both projects. The module's
// own unit test reads project ids out of the path for exactly this reason.
const runPosts = () => apiWrites.filter((entry) => /\/p6\/apply-actuals\/run$/.test(entry.url));
const rowReads = () => apiReads.filter((entry) => entry.url.includes("/p6/apply-actuals"));

/** The date the arrows may land on: the row's own period candidates, forward of its data date. */
function candidatesOf(row) {
  return (row?.period_candidates ?? []).filter((value) => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value));
}
function nextIsoDate(iso, days) {
  const base = new Date(`${iso}T00:00:00Z`);
  base.setUTCDate(base.getUTCDate() + days);
  return base.toISOString().slice(0, 10);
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
    const url = (params.request.url ?? "").replace(baseUrl, "");
    // Every project's apply-actuals path, not just the active one: the dialog reads and writes each selected
    // project on its own path, and a capture filter pinned to BASE hides the siblings from the whole report.
    if (method === "GET" && url.includes("/p6/apply-actuals")) apiReads.push({ method, url });
    if (!["POST", "PUT", "PATCH", "DELETE"].includes(method)) return;
    apiWrites.push({ method, url, postData: params.request.postData ?? null });
  });

  const report = {
    contract: "cubi-apply-actuals-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    help: {
      dialog: "docs/reference/help/engineering-v26/pages.txt:28706-28719 (printed p.12 of 187), G57535-02 Ch.14 \"Apply Actuals dialog box\", five controls",
      procedure: "G57535-02 Ch.6, printed pp.16-17 of 61 (periods between the current and the new data date; the duration-type switch)",
      jobService: "G57535-02 Ch.11, printed p.14 of 31 (Help schedules one apply across a server; this deployment runs one POST /run per project) - Enterprise scope",
      privilege: "G57530-01 chunk 489 (footer p.35 of 49) Admin > Project \"Apply Actuals option\"; surfaced as project.apply_actuals, Ch.12 printed p.489",
    },
    project: PROJECT,
    command: COMMAND,
    apiContract: CONTRACT,
    helpWordsForbidden: HELP_WORDS,
    divergences: DIVERGENCES,
    ceilings: CEILING_MARKERS,
    periodSeed: null,
  };
  function writeReport() {
    report.scenarios = scenarios;
    report.screenshots = screenshots;
    report.screenshotDigests = screenshotDigests;
    report.duplicateFrames = screenshots.length - new Set(Object.values(screenshotDigests)).size;
    report.exceptions = exceptions;
    report.consoleErrors = consoleErrors;
    report.apiFailures = apiFailures;
    report.rowReads = rowReads().map((entry) => entry.url);
    report.planPosts = planPosts().map((entry) => entry.method + " " + entry.url);
    report.runPosts = runPosts().map((entry) => `${entry.method} ${entry.url} ${String(entry.postData ?? "").slice(0, 160)}`);
    report.periodWrites = apiWrites.filter((entry) => entry.url.startsWith(PERIODS)).map((entry) => `${entry.method} ${entry.url}`);
    report.appsWebStatusAtCapture = appsWebStatusAtCapture;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "apply-actuals-v26.json"), json);
    writeFileSync(join(evidenceDir, "apply-actuals-v26.json"), json);
  }

  let painted = null;
  let seeded = false;
  let seedDetail = null;
  let seedEnd = null;
  let appliedDate = null;
  let appliedRunId = null;
  let refusalCode = null;

  try {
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
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await pinWorkspaceLanguage(page, "en");

    await scenario("1", "the Tools entry opens the window onto its own read, painting all five of Help's Ch.14 controls", async () => {
      const route = await openWindow(page);
      painted = await settle(page, (state) => state.projects.length > 0 || state.noPeriods !== null);
      assert(painted.dialogs === 1, `exactly one window may exist, painted ${painted.dialogs}`);
      assert(painted.heading === "Apply Actuals", `heading is ${painted.heading}`);
      assert(painted.canApply === "true", `the planner's Admin > Project Apply Actuals box is painted as ${painted.canApply}`);
      // Help's five, in the order the chapter lists them.
      const projectTable = painted.projects.length > 0;
      const choiceControl = painted.dateModeValue !== null && painted.dateModeOptions.length === 2;
      const newDateControl = painted.groupLive.length === 2 && painted.newDateValue !== null;
      const ruleControl = painted.modeValue !== null && painted.modeOptions.length === 2;
      const applyButton = painted.toolbarButtons.some((entry) => entry.action === "apply");
      assert(projectTable && choiceControl && newDateControl && ruleControl && applyButton,
        `Help's five controls -> project_table=${projectTable} date_choice=${choiceControl} new_data_date=${newDateControl} rules=${ruleControl} apply=${applyButton}`);
      assert(painted.tabs.map((tab) => tab.key).join(",") === "projects,plan,runs", `tabs -> ${JSON.stringify(painted.tabs)}`);
      return { route, controls: 5, tabs: painted.tabs.map((tab) => tab.label), projects: painted.projects.length };
    });
    await capture(page, "01-projects-tab-five-controls");

    await scenario("2", "the project table carries Help's own columns for each project, and the caption divergences D2/D3/D4/D5 are painted", async () => {
      painted = await settle(page);
      const headerText = painted.headers.join(" | ");
      for (const wanted of ["Project ID", "Project Name", "Current Data Date", "Planned Start", "New Data Date", "Last run"]) {
        assert(headerText.includes(wanted), `Help's column set missing "${wanted}" -> ${headerText}`);
      }
      // D2/D3/D4/D5 as painted, and Help's captions as absent.
      assert(headerText.includes("Planned Start") && !headerText.includes("Project Planned Start date"), `D2 -> ${headerText}`);
      assert(painted.tabs.some((tab) => tab.key === "projects"), "D3: the project list is not reachable as a tab");
      assert(painted.groupLabels.some((label) => label.includes("Data date")), `D4: the choice caption -> ${JSON.stringify(painted.groupLabels)}`);
      assert(painted.groupLabels.some((label) => label.includes("Use the following rules for recalculating progress")),
        `D5: the group caption -> ${JSON.stringify(painted.groupLabels)}`);
      assert(painted.dateModeLabels.every((label) => /data date/i.test(label)), `D4 keeps Help's wordings as option labels -> ${JSON.stringify(painted.dateModeLabels)}`);
      for (const word of HELP_WORDS) {
        assert(!painted.wholeText.includes(word), `Help's caption "${word}" must not be painted; the divergence is declared, not silently renamed`);
      }
      const row = painted.projects.find((entry) => entry.id === PROJECT);
      assert(row, `${PROJECT} is not listed among the session's projects -> ${JSON.stringify(painted.projects.map((e) => e.id))}`);
      assert(row.unreadable === null, `${PROJECT}'s row is unreadable (${row.cells[0]}), so nothing below this can be applied`);
      assert(/^\d+$/.test(String(row.candidates)), `the row declares its candidate count, painted ${row.candidates}`);
      const readable = painted.projects.filter((entry) => entry.unreadable === null);
      assert(readable.length >= 1, "no readable project row was painted");
      for (const entry of readable) {
        assert(entry.cells.length === 7, `Help's row shape is seven cells for ${entry.id}, painted ${entry.cells.length} -> ${JSON.stringify(entry.cells)}`);
      }
      return { headers: painted.headers, row: { id: row.id, candidates: row.candidates, cells: row.cells }, readable: readable.length, unreadable: painted.projects.length - readable.length, divergences: ["D2", "D3", "D4", "D5"] };
    });
    await capture(page, "02-project-rows-help-columns");

    await scenario("3", "the vocabularies are the server's own: the row read, the catalogue read, and both selects offer exactly what the contract answers", async () => {
      const catalogue = await serverCatalogue(page);
      painted = await settle(page);
      assert(catalogue.recalculate_modes.slice().sort().join(",") === painted.modeOptions.slice().sort().join(","),
        `recalculate options ${JSON.stringify(painted.modeOptions)} != catalogue ${JSON.stringify(catalogue.recalculate_modes)}`);
      assert(catalogue.data_date_modes.slice().sort().join(",") === painted.dateModeOptions.slice().sort().join(","),
        `data-date options ${JSON.stringify(painted.dateModeOptions)} != catalogue ${JSON.stringify(catalogue.data_date_modes)}`);
      assert(painted.planTitle !== null && /Admin > Project/.test(painted.planTitle) && /Apply Actuals/.test(painted.planTitle),
        `the Plan control must name the privilege gate in its own title -> ${painted.planTitle}`);
      // The row is this project's record on the same route, and the route selects it by name:
      // src/construction_pm/http/apply_actuals_routes.py:208-209 reads ?project_name= and answers
      // service.row(scope, project_name=name). Run 50202109715 shows the dialog issuing exactly that
      // read, so demanding the bare path was asking for a URL the contract does not define. The predicate
      // stays narrow - the bare path or a project_name filter, never ${BASE}/catalogue or ${BASE}/runs -
      // so a window that only read its vocabularies still fails here.
      const rowRoute = (url) => url === BASE || url.startsWith(`${BASE}?project_name=`);
      assert(rowReads().some((entry) => rowRoute(entry.url)), `the window must read its row from ${BASE} (bare or ?project_name=) -> ${JSON.stringify(rowReads().map((e) => e.url))}`);
      assert(rowReads().some((entry) => entry.url === `${BASE}/catalogue`), "the window must read the catalogue it offers");
      report.catalogue = {
        recalculate_modes: catalogue.recalculate_modes,
        data_date_modes: catalogue.data_date_modes,
        progress_bases: catalogue.progress_bases,
        limitations: catalogue.limitations,
        duration_type_branches: catalogue.duration_type_branches,
        immutability: catalogue.immutability,
      };
      return { mode_options: painted.modeOptions, date_mode_options: painted.dateModeOptions, plan_title: painted.planTitle };
    });

    await scenario("4", "the ceiling face of D1: with no period end after the data date the arrows are disabled and the dialog says so", async () => {
      const row = await serverRow(page);
      painted = await settle(page);
      const serverCandidates = candidatesOf(row);
      const arrowCount = painted.groupLive.length;
      const allDisabled = painted.groupLive.every((entry) => entry.disabled);
      if (serverCandidates.length === 0) {
        assert(allDisabled, `no candidates offered, yet an arrow is live -> ${JSON.stringify(painted.groupLive)}`);
        assert(painted.noPeriods !== null, "the dialog must declare that the project has no period end after its data date");
        assert(/no period end/i.test(painted.noPeriods), `ceiling wording -> ${painted.noPeriods}`);
        return { face: "no-periods", server_candidates: serverCandidates.length, arrows: arrowCount, disabled: allDisabled };
      }
      assert(!allDisabled, `the row offers ${serverCandidates.length} period ends, yet both arrows are disabled`);
      return { face: "periods-offered", server_candidates: serverCandidates.length, arrows: arrowCount };
    });

    await scenario("5", "D1: a seeded period end gives the arrows something real to walk, and a date the row did not offer is declared rather than accepted", async () => {
      const before = await serverRow(page);
      assert(before.current_data_date !== null, `${PROJECT} carries no current data date, so no window can be applied -> ${JSON.stringify(before).slice(0, 200)}`);
      const from = before.current_data_date;
      // Seed beyond every period the project already holds: G57530-01 p.56 forbids overlap, so a
      // date chosen only against the data date could 409 on a fixture this line does not own.
      const existing = await api(page, "GET", PERIODS);
      assert(existing.status === 200, `period read -> ${JSON.stringify(existing).slice(0, 200)}`);
      const periods = Array.isArray(existing.body?.financial_periods) ? existing.body.financial_periods : [];
      const ends = periods.map((entry) => entry?.end_date).filter((value) => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value));
      const lastEnd = ends.concat([from]).sort().slice(-1)[0];
      // Two ends, not one. With a single offered date the back arrow sits on its own boundary and the shipped
      // step holds that value rather than inventing an earlier one (apps/web/src/workspace-apply-actuals.ts:120-121
      // and the sort at src/construction_pm/apply_actuals.py:880-891), which is what witness run 50223346688 read as
      // a dead control. Non-overlapping on purpose: G57530-01 p.56 refuses an overlap.
      const start = nextIsoDate(lastEnd, 1);
      const midEnd = nextIsoDate(lastEnd, 8);
      const end = nextIsoDate(lastEnd, 15);
      seedEnd = end;
      const firstPeriodId = `${PERIOD_ID}-A`;
      const first = await seedPeriod(page, { start_date: start, end_date: midEnd }, firstPeriodId);
      const result = await seedPeriod(page, { start_date: nextIsoDate(midEnd, 1), end_date: end });
      seedDetail = { status: result.status, first_status: first.status, period_id: PERIOD_ID, first_period_id: firstPeriodId, start_date: start, mid_end: midEnd, end_date: end, existing_periods: periods.length, body: result.body };
      report.periodSeed = seedDetail;
      assert(first.status === 200 && result.status === 200, `seeding two period ends over the shipped contract -> ${JSON.stringify([first, result]).slice(0, 240)}`);
      seeded = true;
      await press(page, "reload");
      painted = await settle(page, (state) => Number(state.projects.find((entry) => entry.id === PROJECT)?.candidates ?? "0") >= 1);
      const row = painted.projects.find((entry) => entry.id === PROJECT);
      const after = await serverRow(page);
      const offered = candidatesOf(after);
      assert(Number(row.candidates) === offered.length, `the row paints ${row.candidates} candidates, the server offers ${JSON.stringify(offered)}`);
      assert(offered.includes(end), `the seeded end ${end} is not among ${JSON.stringify(offered)}`);
      assert(painted.groupLive.every((entry) => !entry.disabled), `arrows must be live once a period end exists -> ${JSON.stringify(painted.groupLive)}`);
      // Help's arrows land on the offered ends only: forward reaches the last one, back retreats.
      for (let i = 0; i < offered.length + 1; i += 1) {
        await pressAt(page, sel('[data-apply-action="step-date"][data-step="1"]'), "Next period end");
        painted = await settle(page);
        if (painted.newDateValue === offered[offered.length - 1]) break;
      }
      assert(painted.newDateValue === end, `stepping forward landed on ${painted.newDateValue}, expected the last offered end ${end}`);
      assert(offered.includes(painted.newDateValue), `the arrows painted a date the server never offered: ${painted.newDateValue}`);
      // The ends the arrows may land on, in the order the server sorts them. apply_actuals.py:880-891 returns
      // sorted(set(...)) filtered to ends after the data date, so the row's own list is already chronological and
      // every press has one right neighbour to land on. Asserting the order keeps a server-side change visible.
      const forward = offered.filter((value) => value > from);
      assert(JSON.stringify(forward) === JSON.stringify([...forward].sort()),
        `the row offers its period ends out of the date order apply_actuals.py:880-891 sorts: ${JSON.stringify(offered)}`);
      assert(forward.length >= 2, `two seeded ends leave only ${JSON.stringify(forward)} forward of the data date ${from}, so a retreat has nowhere to land`);
      assert(forward[forward.length - 1] === end && forward[forward.length - 2] === midEnd,
        `the last two offered ends are ${JSON.stringify(forward.slice(-2))}, expected ${JSON.stringify([midEnd, end])}`);
      // Walk back to the first offered end one press at a time, each press naming the neighbour it must reach.
      const steppedBack = forward[forward.length - 2];
      let cursor = forward.length - 1;
      while (cursor > 0) {
        const expect = forward[cursor - 1];
        const held = painted.newDateValue;
        await pressAt(page, sel('[data-apply-action="step-date"][data-step="-1"]'), `Previous period end toward ${expect}`);
        painted = await settle(page, (state) => state.newDateValue === expect);
        assert(painted.newDateValue === expect,
          `Previous from ${held} painted ${painted.newDateValue}, expected the offered ${expect} -> ${JSON.stringify(forward)}`);
        cursor -= 1;
      }
      // At the first offered end the arrow holds that date instead of inventing an earlier one, and the hold must
      // not cost a request: the arrows move the window's own state, the write belongs to Apply.
      const writesBefore = apiWrites.length;
      await pressAt(page, sel('[data-apply-action="step-date"][data-step="-1"]'), "Previous period end at the boundary");
      await sleep(420);
      const boundary = await probe(page);
      assert(boundary.newDateValue === forward[0],
        `a press below the first offered end moved to ${boundary.newDateValue} instead of holding ${forward[0]}`);
      assert(offered.includes(boundary.newDateValue), `the boundary hold left offered ground: ${boundary.newDateValue}`);
      assert(apiWrites.length === writesBefore,
        `walking the arrows issued ${apiWrites.length - writesBefore} write(s): ${JSON.stringify(apiWrites.slice(writesBefore).map((entry) => [entry.method, entry.url]))}`);
      // A hand-typed date that is not a period end must be declared, in the group and on the row.
      const invented = nextIsoDate(end, 11);
      await setDate(page, invented);
      painted = await settle(page, (state) => state.unoffered !== null);
      assert(painted.newDateValue === invented, `the typed date was overwritten with ${painted.newDateValue}`);
      assert(/not one of this project's period ends/i.test(painted.unoffered), `group notice -> ${painted.unoffered}`);
      const marked = painted.projects.find((entry) => entry.id === PROJECT);
      assert(marked.unofferedMark !== null, "the row itself must carry the not-a-period-end mark");
      assert(/not a period end/i.test(marked.unofferedMark), `row mark -> ${marked.unofferedMark}`);
      // ...and the arrows walk back onto offered ground from there, which is the whole point of D1.
      await pressAt(page, sel('[data-apply-action="step-date"][data-step="-1"]'), "Previous period end after an invented date");
      painted = await settle(page, (state) => offered.includes(state.newDateValue));
      return {
        seeded_from: from,
        seeded_period: { start_date: start, end_date: end },
        offered,
        stepped_back: steppedBack,
        forward_offered: forward,
        boundary_held: boundary.newDateValue,
        arrow_writes: apiWrites.length - writesBefore,
        invented_declared: invented,
        back_on_offered_ground: painted.newDateValue,
        browse_dialog: false,
      };
    });
    await capture(page, "05-arrows-walk-offered-period-ends");

    await scenario("6", "D4: the own/shared choice is one select that really changes what the rows carry", async () => {
      const offered = candidatesOf(await serverRow(page));
      assert(offered.length > 0, `no period end is offered, so the date choice cannot be witnessed -> ${JSON.stringify(offered)}`);
      const target = offered[offered.length - 1];
      await setDate(page, target);
      painted = await settle(page, (state) => state.newDateValue === target);
      assert(painted.dateModeValue === "per_project", `the dialog opens on each project's own date, painted ${painted.dateModeValue}`);
      // Which project the header field drives is state, not a constant: the row date slots are keyed by it
      // (apps/web/src/workspace-apply-actuals.ts:215-217), so the repair-back claim below names it from the paint.
      const activeAtStart = painted.active;
      assert(activeAtStart !== null, "the register does not name the row its header field is driving");
      const perRow = painted.projects.filter((entry) => entry.unreadable === null).map((entry) => entry.hasRowDate);
      assert(perRow.length > 0 && perRow.every((value) => value === true), `per-project mode must paint a date input per readable row -> ${JSON.stringify(perRow)}`);
      await page.setSelect(sel("[data-apply-date-mode]"), "shared");
      await sleep(320);
      painted = await settle(page, (state) => state.dateModeValue === "shared");
      const retired = painted.projects.filter((entry) => entry.unreadable === null).map((entry) => entry.hasRowDate);
      assert(retired.every((value) => value === false), `shared mode must retire the per-row inputs -> ${JSON.stringify(retired)}`);
      // Witness run 50229704668 stopped here on two claims the shipped code does not make. Flipping the mode
      // does not carry the per-project date across: the shared slot is its own state, seeded once when it is
      // empty (apps/web/src/workspace-apply-actuals.ts:758-761), and while the mode is shared the header field
      // writes that slot rather than a project's (:765-770). And a row whose own cycle lacks the shared date
      // declares it: the cell paints the date and then the shipped "not a period end" note (:516-517, :531),
      // so demanding the bare date asked the product to hide a per-project truth it is built to announce.
      // The rows did agree on one date, which is Help's claim; the assertion now goes to the value the control
      // that owns it holds, and each row is answered from its own route.
      const sharedSeed = painted.newDateValue;
      assert(sharedSeed !== null, "shared mode paints no date, so there is nothing for the rows to agree on");
      const seededCells = painted.projects.filter((entry) => entry.unreadable === null).map((entry) => entry.cells[5]);
      assert(seededCells.every((value) => value.startsWith(sharedSeed)),
        `the flip to shared leaves a row off the one shared date ${sharedSeed} -> ${JSON.stringify(seededCells)}`);
      await setDate(page, target);
      painted = await settle(page, (state) => state.newDateValue === target);
      const readable = painted.projects.filter((entry) => entry.unreadable === null);
      assert(readable.length > 1, `the register paints ${readable.length} readable row(s), so a shared date has nothing to be shared across`);
      // The shared date is now the header's own value in shared mode, and every row is held to the read of its
      // own record: the candidate count it paints, the text of its date cell, and whether it carries the note.
      const own = new Map();
      for (const entry of readable) {
        const fresh = candidatesOf(await serverRow(page, entry.id));
        own.set(entry.id, fresh);
        assert(Number(entry.candidates) === fresh.length,
          `row ${entry.id} paints ${entry.candidates} candidates, its own read offers ${JSON.stringify(fresh)}`);
      }
      assert((own.get(PROJECT) ?? []).includes(target),
        `${target} came from ${PROJECT}'s read, which no longer offers it -> ${JSON.stringify(own.get(PROJECT))}`);
      const annotated = readable.filter((entry) => entry.unofferedMark !== null).map((entry) => entry.id);
      const expectedNotes = readable.filter((entry) => !(own.get(entry.id) ?? []).includes(target)).map((entry) => entry.id);
      assert(JSON.stringify(annotated) === JSON.stringify(expectedNotes),
        `the shared date is flagged on ${JSON.stringify(annotated)}; the rows whose own read lacks ${target} are ${JSON.stringify(expectedNotes)}`);
      assert(annotated.length < readable.length,
        `every row is annotated for ${target} although ${PROJECT} offers it -> ${JSON.stringify(annotated)}`);
      for (const entry of readable) {
        const wanted = (own.get(entry.id) ?? []).includes(target) ? target : `${target} not a period end`;
        assert(entry.cells[5] === wanted,
          `row ${entry.id} carries ${JSON.stringify(entry.cells[5])}, expected ${JSON.stringify(wanted)} on its own read ${JSON.stringify(own.get(entry.id))}`);
      }
      await page.setSelect(sel("[data-apply-date-mode]"), "per_project");
      await sleep(320);
      painted = await settle(page, (state) => state.dateModeValue === "per_project" && state.projects.every((entry) => entry.unreadable !== null || entry.hasRowDate));
      // Coming back has to hand each row its own slot, not the shared date it was displaying. The project the
      // header was driven on keeps that date; the others return to the first end their own route offers, which
      // is what the register seeds them with at apps/web/src/workspace-apply-actuals.ts:260.
      const back = painted.projects.filter((entry) => entry.unreadable === null);
      assert(back.length === readable.length, `returning to per-project mode lost rows: ${back.length} of ${readable.length}`);
      for (const entry of back) {
        const wanted = entry.id === activeAtStart ? target : ((own.get(entry.id) ?? [])[0] ?? "");
        assert(entry.rowDate === wanted,
          `row ${entry.id} came back on ${JSON.stringify(entry.rowDate)} instead of its own ${JSON.stringify(wanted)} -> ${JSON.stringify(own.get(entry.id))}`);
      }
      return {
        per_row_inputs: perRow.filter(Boolean).length,
        shared_slot_on_flip: sharedSeed,
        shared_shown: target,
        rows: readable.length,
        annotated_rows: annotated,
        active_at_start: activeAtStart,
      };
    });

    await scenario("7", "D5: both of Help's recalculate rules are offered and the choice reaches the request body", async () => {
      painted = await settle(page);
      assert(painted.modeOptions.slice().sort().join(",") === "always,by_duration_type", `rules offered -> ${JSON.stringify(painted.modeOptions)}`);
      const chosen = painted.modeOptions.includes("always") ? "always" : "by_duration_type";
      await page.setSelect(sel("[data-apply-mode]"), chosen);
      await sleep(300);
      painted = await settle(page, (state) => state.modeValue === chosen);
      // The plan request must carry the chosen rule, which is the only way the switch is real.
      const row = await serverRow(page);
      const plan = await api(page, "POST", `${BASE}/plan`, {
        new_data_date: painted.newDateValue,
        recalculate_mode: chosen,
        data_date_mode: "per_project",
        expected_settings_revision: row.settings_revision,
      });
      assert(plan.status === 200, `direct plan -> ${JSON.stringify(plan).slice(0, 240)}`);
      assert(plan.body.recalculate_mode === chosen, `the server honoured ${plan.body.recalculate_mode}, not ${chosen}`);
      assert(plan.body.contract_version === CONTRACT, `plan contract -> ${plan.body.contract_version}`);
      report.plan_probe = { recalculate_mode: plan.body.recalculate_mode, writes: plan.body.writes, totals: plan.body.totals, limitations: plan.body.limitations };
      return { mode: chosen, server_honoured: plan.body.recalculate_mode };
    });

    await scenario("8", "Plan is a preview: it paints Help's before/after rows and writes no actuals", async () => {
      await switchTab(page, "projects");
      const plansBefore = planPosts().length;
      const runsBefore = runPosts().length;
      await press(page, "plan");
      painted = await settle(page, (state) => state.activeTab === "plan" && (state.planHead !== null || state.planEmpty !== null));
      assert(planPosts().length === plansBefore + 1, `one POST /plan for the button press, recorded ${planPosts().length - plansBefore}`);
      assert(runPosts().length === runsBefore, `plan must not run: ${runPosts().length - runsBefore} POST /run`);
      assert(painted.planHead !== null, `the plan tab must name the project and its new data date -> ${JSON.stringify(painted).slice(0, 300)}`);
      assert(painted.planHead.includes(PROJECT), `plan head -> ${painted.planHead}`);
      assert(/\d{4}-\d{2}-\d{2}/.test(painted.planHead), `the plan head must show the date being applied -> ${painted.planHead}`);
      for (const token of ["rows with actuals in window", "changed", "started", "finished", "units", "cost", "writes"]) {
        assert(painted.planTotals.includes(token), `totals line missing "${token}" -> ${painted.planTotals}`);
      }
      for (const entry of painted.planRows) {
        assert(entry.changed === "true" || entry.changed === "false", `plan row ${entry.id} does not declare a change -> ${entry.changed}`);
        assert(entry.cells.length === 10, `Help's before/after shape is ten cells, painted ${entry.cells.length}`);
      }
      report.plan_view = { head: painted.planHead, totals: painted.planTotals, rows: painted.planRows.length, limitations: painted.planLimitations };
      return { plan_rows: painted.planRows.length, totals: painted.planTotals, limitations: painted.planLimitations };
    });
    await capture(page, "08-plan-preview-writes-nothing");

    await scenario("9", "no silent write: Apply is inert with nothing selected, and names the problem when a selection has no date", async () => {
      await switchTab(page, "projects");
      // A tab switch repaints the whole body: the probe held from scenario 8 was taken on the plan tab, where no
      // [data-apply-row] exists, so the un-tick loop below iterated an empty list and the settle then waited
      // twenty seconds for a selection nobody had cleared. Rows are read from a fresh projects-tab probe now.
      painted = await settle(page, (state) => state.activeTab === "projects" && state.projects.length > 0);
      for (const entry of painted.projects.filter((row) => row.unreadable === null)) {
        await tickRow(page, entry.id, false);
      }
      painted = await settle(page, (state) => state.projects.every((entry) => !entry.selected));
      const inert = await page.evaluate(`(() => {
        const b = document.querySelector(${JSON.stringify(sel(attr("data-apply-action", "apply")))});
        return b ? { found: true, disabled: Boolean(b.disabled) } : { found: false };
      })()`);
      assert(inert.found, "the Apply control is not painted");
      assert(inert.disabled, "Apply must be inert while no project is selected (Help's step names the projects before the button)");
      assert(runPosts().length === 0, `writes already happened before any selection: ${runPosts().length} POST /run`);
      // Now a selection with no new data date: the control is live, and the module must refuse in words.
      await tickRow(page, PROJECT, true);
      await setRowDate(page, PROJECT, "");
      painted = await settle(page, (state) => state.projects.find((entry) => entry.id === PROJECT)?.rowDate === "");
      const runsBefore = runPosts().length;
      await press(page, "apply");
      painted = await settle(page, (state) => state.notice !== null);
      assert(runPosts().length === runsBefore, `a selection without a date ran ${runPosts().length - runsBefore} times`);
      assert(painted.confirming === "false", `a dateless selection must not arm the confirmation, painted ${painted.confirming}`);
      assert(/Nothing is selected with a new data date/i.test(painted.notice.text), `notice -> ${painted.notice.text}`);
      // Restore the date so the next scenario starts from Help's normal shape.
      const offered = candidatesOf(await serverRow(page));
      await setRowDate(page, PROJECT, offered[offered.length - 1] ?? "");
      await settle(page, (state) => state.projects.find((entry) => entry.id === PROJECT)?.rowDate === (offered[offered.length - 1] ?? ""));
      return { apply_disabled_without_selection: true, notice: painted.notice.text, run_posts: runPosts().length };
    });

    await scenario("10", "the first Apply arms the confirmation instead of writing, and Cancel leaves the register untouched", async () => {
      await tickRow(page, PROJECT, true);
      painted = await settle(page, (state) => state.projects.find((entry) => entry.id === PROJECT)?.selected === true);
      const runsBefore = runPosts().length;
      await press(page, "apply");
      painted = await settle(page, (state) => state.confirming === "true");
      assert(runPosts().length === runsBefore, "the first press wrote despite the confirmation step");
      const confirmButton = painted.toolbarButtons.find((entry) => entry.action === "apply");
      assert(/Confirm apply actuals/i.test(confirmButton.label), `the armed Apply is labelled "${confirmButton.label}"`);
      assert(painted.toolbarButtons.some((entry) => entry.action === "cancel-confirm"), "the armed state must offer a way out");
      await capture(page, "10-confirm-before-write");
      await press(page, "cancel-confirm");
      painted = await settle(page, (state) => state.confirming === "false");
      assert(runPosts().length === runsBefore, "cancel-confirm still wrote");
      return { armed_label: confirmButton.label, run_posts_after_cancel: runPosts().length };
    });

    await scenario("11", "apply writes once per selected project and names every receipt it banked", async () => {
      const rows = painted.projects.filter((entry) => entry.unreadable === null && entry.rowDate);
      const others = rows.filter((entry) => entry.id !== PROJECT).map((entry) => entry.id);
      // PROJECT is ticked last so it stays the active row: the group's date is then its own date.
      const targets = others.slice(0, 1).concat([PROJECT]);
      assert(targets.includes(PROJECT), `${PROJECT} must be one of the applied rows -> ${JSON.stringify(targets)}`);
      for (const id of rows.map((entry) => entry.id)) await tickRow(page, id, targets.includes(id));
      painted = await settle(page, (state) => state.projects.filter((entry) => entry.selected).length === targets.length);
      // The module's change handler moves state.active to whichever checkbox was clicked last, and the sibling is
      // clicked after PROJECT's row is already ticked. Everything below - the runs tab in scenario 13, the arrows -
      // reads the active project, so it is named back the way an operator would name it.
      await focusRow(page, PROJECT);
      const own = painted.projects.find((entry) => entry.id === PROJECT);
      appliedDate = own.rowDate ?? own.cells[5];
      assert(appliedDate !== null, `${PROJECT} carries no new data date to apply`);
      const runsBefore = runPosts().length;
      await press(page, "apply");
      await settle(page, (state) => state.confirming === "true");
      await press(page, "apply");
      await settle(page, () => runPostsSince(runsBefore) === targets.length, 60000);
      painted = await settle(page, (state) => state.receiptList !== null && state.confirming === "false", 30000);
      const ran = runPostsSince(runsBefore);
      assert(ran === targets.length, `one POST /run per project: ${ran} runs for ${targets.length} selected projects`);
      assert(painted.notice !== null && /Actuals applied|Applied with refusals/i.test(painted.notice.text), `apply notice -> ${JSON.stringify(painted.notice)}`);
      assert(painted.notice.text.includes(`${PROJECT}:`) && painted.notice.text.includes(appliedDate),
        `the notice must name the moved project and the date it moved to -> ${painted.notice.text}`);
      assert(painted.receiptList !== null && painted.receiptList.includes(PROJECT), `the receipt strip must name ${PROJECT} -> ${painted.receiptList}`);
      const receiptsFor = targets.filter((id) => (painted.receiptList ?? "").includes(id));
      const refusalMarks = Object.fromEntries(targets
        .map((id) => [id, painted.projects.find((entry) => entry.id === id)?.refusalMark ?? null])
        .filter(([, mark]) => mark !== null));
      assert(Object.keys(refusalMarks).every((id) => id !== PROJECT), `${PROJECT} was refused despite the seeded window -> ${JSON.stringify(refusalMarks)}`);
      return {
        selected: targets,
        run_posts: ran,
        receipts: painted.receiptList,
        receipted: receiptsFor,
        refusals: refusalMarks,
        notice: painted.notice.text,
        applied_date: appliedDate,
      };
    });
    await capture(page, "11-one-run-per-project");

    await scenario("12", "the moved data date is server truth, re-read into the row after the write", async () => {
      await press(page, "reload");
      painted = await settle(page, (state) => state.projects.some((entry) => entry.cells[3] !== "—"));
      const serverSide = await serverRow(page);
      const row = painted.projects.find((entry) => entry.id === PROJECT);
      assert(row.cells[3].includes(serverSide.current_data_date), `the row shows ${row.cells[3]} while the server holds ${serverSide.current_data_date}`);
      assert(serverSide.current_data_date === appliedDate, `the server's data date is ${serverSide.current_data_date}, the applied window said ${appliedDate}`);
      const runs = await serverRuns(page);
      assert(runs.count >= 1, `the register holds ${runs.count} runs after the apply`);
      report.register_after_apply = { current_data_date: serverSide.current_data_date, runs_count: runs.count, last_run: runs.runs[0] ?? null };
      return { painted_data_date: row.cells[3], server_data_date: serverSide.current_data_date, register_runs: runs.count };
    });

    await scenario("13", "the register tab lists the run and the receipt answers with its content hash", async () => {
      await switchTab(page, "runs");
      painted = await settle(page, (state) => state.runs.length > 0);
      assert(painted.runsCount.includes(PROJECT), `the runs count names its project -> ${painted.runsCount}`);
      const first = painted.runs[0];
      assert(first.cells.length === 8, `a run row is eight cells, painted ${first.cells.length} -> ${JSON.stringify(first.cells)}`);
      assert(/^\d{4}-\d{2}-\d{2}/.test(first.cells[3]), `the run row must show the date it moved to -> ${first.cells[3]}`);
      assert(/[0-9a-f]{16}/.test(first.cells[7]), `the run row must show the stored digest -> ${first.cells[7]}`);
      await pressAt(page, sel(`${attr("data-apply-action", "open-run")}${attr("data-run-id", first.id)}`), `open run ${first.id}`);
      painted = await settle(page, (state) => state.receipt !== null && state.receipt.id === first.id);
      const hash = (painted.receipt.paragraphs.join(" ").match(/\b[0-9a-f]{64}\b/) ?? [null])[0];
      assert(hash, `the receipt must carry the 64-hex content hash -> ${painted.receipt.text}`);
      // Help's p.93 rule is that the register says a run is immutable, and the dialog states it in the server's own
      // words: workspace-apply-actuals.ts:650 paints state.catalogue.immutability and reaches for
      // say("A run is never edited: …") only when that read failed. Run 50361821497 stopped here on /is never edited/
      // - the fallback copy - while the window had read its catalogue clean in scenario 3 and was showing
      // "apply_actuals_runs has no update and no delete; a period is applied once, and a corrected run is a new run"
      // (src/construction_pm/apply_actuals_api.py:221). The unit test pins the same rule from the other side:
      // workspace-apply-actuals.test.ts:565, "the catalogue's own immutability sentence, not a paraphrase".
      // Asking for the server's sentence is stricter than the paraphrase regex, not looser: a dialog that painted
      // the fallback while its catalogue read had succeeded now fails here, and the line must still be painted.
      const catalogueOnDuty = await serverCatalogue(page);
      assert(catalogueOnDuty.immutability && painted.wholeText.includes(catalogueOnDuty.immutability),
        `the register must paint the catalogue's immutability line ${JSON.stringify(catalogueOnDuty.immutability)} -> ${painted.wholeText.slice(-260)}`);
      appliedRunId = first.id;
      report.receipt = { run_id: first.id, content_sha256: hash, lines: painted.receipt.paragraphs };
      return { run_id: first.id, digest: hash.slice(0, 16), cells: first.cells };
    });
    await capture(page, "13-register-receipt-content-hash");

    await scenario("14", "a period is applied once: the repeat attempt is refused by name, on a row that stays listed", async () => {
      await switchTab(page, "projects");
      // Same stale-probe rule as scenario 9: the last painted state was the receipt on the runs tab, which carries
      // no project rows, so the single-target selection below would have been left to whatever the previous
      // scenario happened to leave ticked.
      painted = await settle(page, (state) => state.activeTab === "projects" && state.projects.length > 0);
      // One target only, so the answer under test is the repeat and not a mixed batch.
      for (const entry of painted.projects.filter((row) => row.unreadable === null)) {
        await tickRow(page, entry.id, entry.id === PROJECT);
      }
      painted = await settle(page, (state) => state.projects.filter((row) => row.selected).length === 1);
      const rowBefore = painted.projects.find((entry) => entry.id === PROJECT);
      const runsBefore = runPosts().length;
      await press(page, "apply");
      await settle(page, (state) => state.confirming === "true");
      await press(page, "apply");
      await settle(page, () => runPostsSince(runsBefore) === 1, 60000);
      painted = await settle(page, (state) => state.confirming === "false" && (state.notice !== null || state.projects.some((row) => row.refusalMark !== null)), 30000);
      const row = painted.projects.find((entry) => entry.id === PROJECT);
      assert(row, `${PROJECT} vanished from the table after a refused attempt`);
      assert(row.cells[0] === rowBefore.cells[0], `the row must keep its identity, was ${rowBefore.cells[0]} now ${row.cells[0]}`);
      assert(row.refusalMark !== null, `a refused project must name itself on its own row -> ${JSON.stringify(row).slice(0, 260)}`);
      assert(/last attempt refused/i.test(row.refusalMark), `the refusal must say what it is -> ${row.refusalMark}`);
      const code = (row.refusalMark.match(/\bAPPLY_ACTUALS_[A-Z0-9_]+\b/) ?? [null])[0];
      assert(code !== null, `the refusal must carry the server's code, not prose -> ${row.refusalMark}`);
      assert(painted.notice !== null && painted.notice.text.includes(PROJECT) && painted.notice.text.includes(code),
        `the notice must name the refused project with the same code -> ${JSON.stringify(painted.notice)}`);
      const second = await serverRuns(page);
      refusalCode = code;
      report.repeat_attempt = { code, runs_now: second.count, newest_run: second.runs[0]?.run_id ?? null, data_date_still: row.cells[3] };
      return { row_still_listed: true, refusal_code: code, runs_now: second.count, data_date: row.cells[3], notice: painted.notice.text };
    });
    await capture(page, "14-refusal-named-on-its-own-row");

    await scenario("15", "closing the window leaves no second instance, and reopening re-reads from the server", async () => {
      await closeWindow(page);
      const gone = await page.evaluate(`(() => document.querySelectorAll("dialog[data-apply-actuals-dialog]").length)()`);
      assert(gone === 0, `a closed window must be removed from the DOM, found ${gone}`);
      const route = await openWindow(page);
      const fresh = await settle(page, (state) => state.projects.length > 0);
      assert(fresh.dialogs === 1, `reopen painted ${fresh.dialogs} windows`);
      assert(fresh.receiptList === null, "a reopened window must not carry the previous run's receipt strip");
      const serverSide = await serverRow(page);
      const row = fresh.projects.find((entry) => entry.id === PROJECT);
      assert(row.cells[3].includes(serverSide.current_data_date), `reopened row ${row.cells[3]} != server ${serverSide.current_data_date}`);
      return { route, projects: fresh.projects.length, data_date: serverSide.current_data_date };
    });
    await capture(page, "15-reopened-window-reads-afresh");
  } finally {
    // Best-effort cleanup outside the scenario list: the seeded period goes back unless the
    // register refuses, which is Help's own p.24 rule and is recorded rather than hidden.
    if (seeded) {
      const gone = [];
      for (const periodId of seededIds) {
        const result = await deletePeriod(page, periodId).catch((error) => ({ status: -1, body: String(error) }));
        gone.push({ period_id: periodId, status: result.status, body: result.body });
      }
      report.periodCleanup = gone;
    }
    report.finishedAt = new Date().toISOString();
    report.outcome = { appliedDate, appliedRunId, refusalCode, seedEnd, seeded, seed: seedDetail };
    // The instrument checks itself: a scenario that asserted nothing would otherwise be indistinguishable
    // from one that proved Help's behaviour, and a missing scenario would quietly shrink the witness.
    const thin = scenarios.filter((entry) => entry.status === "pass" && Object.keys(entry).length <= 4).map((entry) => entry.id);
    report.instrument = {
      scenarios: scenarios.length,
      expected: EXPECTED_SCENARIOS,
      pass: scenarios.filter((entry) => entry.status === "pass").length,
      fail: scenarios.filter((entry) => entry.status === "fail").length,
      detail_free: thin,
    };
    const incomplete = scenarios.length !== EXPECTED_SCENARIOS || thin.length > 0;
    report.status = scenarios.some((entry) => entry.status === "fail") || incomplete ? "failed" : "passed";
    writeReport();
    log(`\nEvidence: ${join(evidenceDir, "apply-actuals-v26.json")}`);
    log(`status ${report.status} passed ${report.passed} failed ${report.failed} scenarios ${report.instrument.scenarios}/${report.instrument.expected} detailFree ${report.instrument.detail_free.length} rowReads ${rowReads().length} planPosts ${planPosts().length} runPosts ${runPosts().length} periodWrites ${report.periodWrites.length} exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} 5xx ${apiFailures.length} dirty ${appsWebStatusAtCapture.length} duplicateFrames ${screenshots.length - new Set(Object.values(screenshotDigests)).size}`);
    await page.cdp.close?.();
    chrome.child?.kill?.();
    if (runtime) await runtime.stop();
  }

  return report;
}

/** POST /run count since a recorded baseline; painted state cannot carry this, the transport can. */
function runPostsSince(baseline) {
  return runPosts().length - baseline;
}

main()
  .then((result) => {
    if (result && result.status !== "passed") process.exitCode = 1;
  })
  .catch((error) => {
    const message = error instanceof Error ? error.stack ?? error.message : String(error);
    process.stderr.write(`${message}\n`);
    const json = JSON.stringify(
      {
        contract: "cubi-apply-actuals-v26.v1",
        status: "harness-error",
        error: message.split("\n").slice(0, 4).join(" | "),
        // The workflow gates the artifact on gitHead being the commit it dispatched. A run that dies in
        // the driver used to lose that field, which left the failure unattributable: run 50202109715
        // carried testedCodeSha but no gitHead, so the pin step went red beside the harness step.
        gitHead: gitHead(),
        testedCodeSha,
        capturedAt: new Date().toISOString(),
        scenarios,
        screenshots,
        exceptions,
        consoleErrors,
        apiFailures,
        // The same reason as gitHead: these are what make an errored artifact diagnosable instead of
        // a one-line stack that the next run has to guess at.
        rowReads: rowReads().map((entry) => entry.url),
        periodWrites: apiWrites.filter((entry) => entry.url.startsWith(PERIODS)).map((entry) => `${entry.method} ${entry.url}`),
        duplicateFrames: screenshots.length - new Set(Object.values(screenshotDigests)).size,
        appsWebStatusAtCapture,
        planPosts: planPosts().map((entry) => entry.url),
        runPosts: runPosts().map((entry) => entry.url),
      },
      null,
      2,
    );
    try {
      writeFileSync(join(outDir, "apply-actuals-v26.json"), json);
      writeFileSync(join(evidenceDir, "apply-actuals-v26.json"), json);
    } catch {
      process.stderr.write(json);
    }
    process.exitCode = 1;
  });
