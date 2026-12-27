#!/usr/bin/env node
/**
 * TOOLS-006 witness — the four top-down procedures Help v26 Ch. 11 prints, driven in the served app
 * over the real routes (corpus register pp. 450-452, printed "Page 27 of 31" to "Page 29 of 31").
 *
 * What is claimed here is behaviour, not markup:
 *   S0 Help makes assignments inside the estimated element the precondition ("remaining labor/nonlabor
 *      units are updated for activities ... within the estimation scope", printed "Page 27 of 31"); the
 *      preview project ships none, so the witness creates its scope with POST /p6/resources and
 *      POST /p6/resource-assignments and reads the numbers back from those routes before asserting;
 *   S1 step 1 of all three procedures — "Choose Tools, Top Down Estimation." — opens the window, and
 *      the window carries Ch. 14's named fields plus the privilege Ch. 11 prints for its writes;
 *   S2 steps 2-4 — estimate labor, Browse the WBS, Select it — paint the server's own read-outs
 *      (Total Activities, elements in scope, eligible, Current Units), and the Resource browse lists
 *      exactly the options the route answers;
 *   S3 steps 5-7 — Prior Experience, Estimated Units, Apply adjustment — answer Adjusted Units with
 *      Help's own arithmetic: 400 units at 50% is 600;
 *   S4 the precondition the section prints first — "you must first assign estimation weights to WBS
 *      elements and activities" — stores, reads back from the register, and moves into the
 *      distribution's weight columns;
 *   S5 step 8 — Save As — puts the estimate on the history register with its assumptions and notes
 *      "without applying it": the units the estimate describes are exactly what they were before;
 *   S6 step 9 — Apply — asks once and writes nothing, then writes remaining units on the second
 *      click, leaves the activities it excludes alone, and reports no cost write;
 *   S7 the function-point procedure — Calculate raises Data and Transactions, Characteristics raises
 *      the System Characteristics with their Value Description, and UFP, TDI, VAF and Estimated Units
 *      all arrive from the server;
 *   S8 the fourth procedure — History, select the estimate, Apply — replays the stored numbers
 *      against live data: the receipt's total is that estimate's own adjusted units, and the register
 *      records the replay;
 *   S9 "You must select material resources individually because their units of measure may differ" —
 *      the Resource field reaches the material resource, the class follows it, the read-out is that
 *      resource's own units, and the labor estimate left them untouched;
 *   S10 the same surfaces in the page's Persian captions;
 *   S11 the privilege note on printed "Page 29 of 31" decides the write: a read-only session sees the
 *      window with no Apply, and the route itself refuses both apply paths.
 *
 * Everything runs in real Chrome against the local full-stack preview over the real WSGI routes. No
 * response is mocked and no fixture is injected; the WBS element, the resource and the activities are
 * whatever the preview project holds, discovered through the same routes the page calls.
 * Unless CUBI_PREVIEW_URL points at an already-running preview, the harness starts its own preview
 * process on a free port over a disposable SQLite file outside the repository.
 *
 * Captures land in the gitignored e2e/artifacts tree and are copied to CUBI_T6_OUT (system temp by
 * default) with a digest per PNG: two identical images across different DOM states mean a capture
 * that never painted. Nothing from this run is committed.
 *
 * Usage:
 *   node e2e/top-down-estimation-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4311 node e2e/top-down-estimation-v26.mjs
 */

import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, startManagedRuntime, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { stampWitnessReport } from "./witness-boot.mjs";

const PROJECT = "preview-rps-01";
const API = `/api/projects/${PROJECT}`;
const NS = `${API}/p6/top-down-estimation`;
const CONTRACT = "p6-top-down-estimation.v1";
const PRIVILEGE = "project.add_edit_activities_except_relationships";
/** Ch. 11 estimates an element whose activities carry assignments; the preview's Civil works branch is the one this run uses. */
const SCOPE_WBS = "WBS-RPS-CIVIL";
const LABOR_RESOURCE = "RPS-CIVIL-CREW";
const UNITS = "400";
const ADJUSTMENT = "50";
const ADJUSTED = "600.00";

const root = "[data-top-down-estimation-dialog]";
const tdBody = `${root} [data-td-body]`;
const tdFooter = `${root} [data-td-footer]`;
const fpDialog = `${root} [data-td-fp-dialog]`;
const dtDialog = `${fpDialog} [data-td-dt-dialog]`;
const scDialog = `${fpDialog} [data-td-sc-dialog]`;
const saveDialog = `${root} [data-td-save-dialog]`;
const historyDialog = `${root} [data-td-history-dialog]`;

/**
 * The platform's authorization refusals, in the order Ch. 8's precedence can produce them for a
 * write: the assigned profile's own code, the coarse role answer, the module gate, the platform
 * owner's fallback. Same set the remote-exchange witness accepts for its refusal leg.
 */
const REFUSAL_CODES = ["PRIVILEGE_DENIED", "TOP_DOWN_WRITE_NOT_AUTHORIZED", "MODULE_ACCESS_DENIED", "AUTHORIZATION_DENIED"];

const scratch = process.env.CUBI_T6_OUT
  || join(process.env.LOCALAPPDATA || "/tmp", "tools006", "witness");
const outDir = join(artifactsDir, "top-down-estimation-v26");
mkdirSync(outDir, { recursive: true });
mkdirSync(scratch, { recursive: true });
for (const stale of [join(outDir, "failure.png"), join(scratch, "failure.png")]) {
  if (existsSync(stale)) rmSync(stale);
}

const stamp = Date.now().toString(36).toUpperCase();
const SAVED_NAME = `T6-SAVED-${stamp}`;
const MATERIAL_RESOURCE = `T6-MAT-${stamp}`;
const ASSIGN_LABOR_1 = `T6-ASL1-${stamp}`;
const ASSIGN_LABOR_2 = `T6-ASL2-${stamp}`;
const ASSIGN_MATERIAL = `T6-ASM-${stamp}`;
const ASSUMPTIONS = "Similar plant, learned productivity";
const NOTES = `Witness ${stamp}`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const notes = [];
const digests = [];

/** The WBS elements the browse offered, and what S0 put inside the estimated scope. */
let wbsShortlist = [];
let chosenWbs = SCOPE_WBS;
const scopeData = { labor: [], material: null, materialAssignment: null, completed: null, unassigned: null };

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

/**
 * A marker that exists but was never painted proves nothing, so every assertion below first scrolls
 * the node into view and then demands a real box inside the viewport.
 */
async function painted(page, selector) {
  return page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll(${JSON.stringify(selector)})];
    if (!nodes.length) return { count: 0, boxes: [] };
    nodes[0].scrollIntoView({ block: "center", inline: "nearest" });
    const boxes = nodes.map((node) => {
      const box = node.getBoundingClientRect();
      return {
        x: Math.round(box.x), y: Math.round(box.y),
        w: Math.round(box.width), h: Math.round(box.height),
        visible: box.width > 0 && box.height > 0 && box.bottom > 0 && box.top < window.innerHeight,
      };
    });
    return { count: nodes.length, boxes, viewport: { w: window.innerWidth, h: window.innerHeight } };
  })()`);
}

function assertPainted(state, label) {
  assert(state.count > 0, `${label}: no node matched`);
  assert(
    state.boxes.every((box) => box.visible),
    `${label}: a matched node was not painted ${JSON.stringify(state.boxes)} in ${JSON.stringify(state.viewport)}`,
  );
  return state.boxes[0];
}

async function setLanguage(page, locale) {
  // The shared pin drives select[data-workspace-language] and fails loudly when the product refuses
  // the locale, so a scenario can never pass on whatever language the previous run left behind.
  await pinWorkspaceLanguage(page, locale);
  await sleep(900);
}

async function capture(page, name) {
  const file = `top-down-estimation-v26/${name}.png`;
  await page.screenshot(file);
  const source = join(artifactsDir, file);
  const bytes = readFileSync(source);
  const md5 = createHash("md5").update(bytes).digest("hex");
  copyFileSync(source, join(scratch, `${name}.png`));
  digests.push({ file: `${name}.png`, md5, bytes: bytes.length });
  return { file, md5 };
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json" },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

/** The dialog row, read over HTTP rather than remembered from a click. */
async function dialogRow(page, wbsId = null, resourceId = null) {
  const query = new URLSearchParams();
  if (wbsId) query.set("wbs_id", wbsId);
  if (resourceId) query.set("resource_id", resourceId);
  const tail = query.toString();
  const result = await api(page, "GET", tail ? `${NS}?${tail}` : NS);
  assert(result.status === 200, `dialog row read answered ${result.status}: ${JSON.stringify(result.body)}`);
  return result.body;
}

async function catalogue(page) {
  const result = await api(page, "GET", `${NS}/catalogue`);
  assert(result.status === 200, `catalogue read answered ${result.status}`);
  return result.body;
}

async function historyRows(page) {
  const result = await api(page, "GET", `${NS}/history?limit=200`);
  assert(result.status === 200, `history read answered ${result.status}`);
  return result.body?.estimates ?? [];
}

async function weightRegister(page) {
  const result = await api(page, "GET", `${NS}/weights`);
  assert(result.status === 200, `weights read answered ${result.status}`);
  return result.body?.weights ?? [];
}

/** The estimate the controls describe, posted as the window itself would post it. */
async function planRead(page, extra = {}) {
  const controls_ = { method: "prior_experience", resource_class: "labor", wbs_id: chosenWbs, units: UNITS, adjustment_percent: ADJUSTMENT, ...extra };
  const result = await api(page, "POST", `${NS}/plan`, controls_);
  assert(result.status === 200, `plan read answered ${result.status}: ${JSON.stringify(result.body)}`);
  return result.body;
}

/**
 * The two read-outs exactly as the module composes them from a route row (its show() prints "—" for an
 * absent value and the units line carries the per-class breakdown), so a comparison against the page
 * is a parity check on the number, not on formatting luck.
 */
function serverReadouts(row) {
  const showValue = (value) => (value === null || value === undefined || value === "" ? "—" : String(value));
  const byClass = Object.entries(row?.units_by_class ?? {});
  return {
    total: `Total Activities: ${showValue(row?.selected_wbs?.total_activities ?? null)} · elements in scope: ${showValue(
      row?.selected_wbs?.elements_in_scope ?? null,
    )} · eligible: ${showValue(row?.eligible_activities ?? null)}`,
    units: `Current Units: ${showValue(row?.current_units ?? null)}${byClass.length === 0
      ? ""
      : ` · by class: ${byClass.map(([key, value]) => `${key} ${value}`).join(" / ")}`}`,
  };
}

/** The controls the window currently holds, as the page itself reports them. */
async function controls(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(root)});
    const body = dialog?.querySelector(${JSON.stringify(tdBody)});
    if (!body) return null;
    const text = (selector) => (body.querySelector(selector)?.textContent ?? "").trim();
    const chrome = (selector) => (dialog.querySelector(selector)?.textContent ?? "").trim();
    const box = (selector) => body.querySelector(selector)?.value ?? null;
    const button = (selector) => {
      const node = dialog.querySelector(selector);
      return node ? { disabled: node.disabled, label: (node.textContent ?? "").trim(), title: node.title ?? "" } : null;
    };
    const receipt = body.querySelector("[data-td-receipt]");
    return {
      tab: body.dataset.tdActiveTab ?? null,
      canWrite: body.dataset.canWrite ?? null,
      confirming: body.dataset.confirming ?? null,
      method: body.dataset.method ?? null,
      resourceClass: body.dataset.class ?? null,
      wbs: body.dataset.wbs ?? null,
      resource: body.dataset.resource ?? null,
      heading: chrome("[data-td-heading]"),
      contract: chrome("[data-td-contract]"),
      privilege: dialog.querySelector("[data-td-privilege]")?.dataset.tdPrivilege ?? null,
      methods: chrome("[data-td-methods]"),
      wbsField: box("[data-td-wbs]"),
      resourceField: box("[data-td-resource]"),
      totalActivities: text("[data-td-total-activities]"),
      currentUnits: text("[data-td-current-units]"),
      adjusted: text("[data-td-adjusted]"),
      unitsAnswer: text("[data-td-units-answer]"),
      planTotals: text("[data-td-plan-totals]"),
      planPrompt: body.querySelector("[data-td-plan]") ? (body.querySelector("[data-td-plan]").textContent ?? "").trim() : null,
      materialNote: text("[data-td-material-note]") || null,
      planRows: [...body.querySelectorAll("[data-td-plan-row]")].map((row) => ({
        assignment_id: row.dataset.tdPlanRow,
        activity_id: row.dataset.tdActivity,
        cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim()),
      })),
      excluded: [...body.querySelectorAll("[data-td-excluded-row]")].map((row) => ({
        activity_id: row.dataset.tdExcludedRow,
        reason: row.dataset.tdReason,
        cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim()),
      })),
      notice: chrome("[data-td-notice]"),
      noticeState: dialog.querySelector("[data-td-notice]")?.dataset.state ?? null,
      applyButton: button('[data-td-action="apply"]'),
      saveButton: button('[data-td-action="save-as"]'),
      historyButton: button('[data-td-action="history"]'),
      receipt: receipt
        ? {
            id: receipt.dataset.tdReceipt,
            fromHistory: receipt.dataset.fromHistory,
            counts: (receipt.querySelector("[data-td-receipt-counts]")?.textContent ?? "").trim(),
            ids: (receipt.querySelector("[data-td-receipt-ids]")?.textContent ?? "").trim(),
          }
        : null,
    };
  })()`);
}

async function settle(page, label, timeout = 30000) {
  await page.waitFor(
    `(() => {
      const dialog = document.querySelector(${JSON.stringify(root)});
      const body = dialog?.querySelector(${JSON.stringify(tdBody)});
      if (!body) return false;
      if (body.querySelector("[data-td-planning]")) return false;
      const text = dialog.textContent ?? "";
      return !text.includes("Reading the project's WBS") && !text.includes("Reading the weights register");
    })()`,
    label,
    timeout,
  );
  await sleep(350);
}

/**
 * Waits for the distribution to paint, and reports the window's own state if it never does.
 *
 * The plan area has three other outcomes — it is still reading, it is waiting for a field, or the
 * client refused the answer — and a witness that only says "timed out" hides which one happened.
 */
async function waitPlan(page, label) {
  const probe = `(() => {
    const dialog = document.querySelector(${JSON.stringify(root)});
    const body = dialog?.querySelector(${JSON.stringify(tdBody)});
    if (!body) return { at: "no body" };
    const field = (selector) => body.querySelector(selector)?.value ?? "";
    return {
      planning: Boolean(body.querySelector("[data-td-planning]")),
      table: Boolean(body.querySelector("[data-td-plan-table]")),
      placeholder: (body.querySelector("[data-td-plan]")?.textContent ?? "").trim().slice(0, 140),
      notice: (dialog.querySelector("[data-td-notice]")?.textContent ?? "").trim().slice(0, 220),
      wbs: field("[data-td-wbs]"),
      units: field("[data-td-units]"),
      method: [...body.querySelectorAll("[data-td-method]")].find((r) => r.checked)?.value ?? "",
      resourceClass: [...body.querySelectorAll("[data-td-class]")].find((r) => r.checked)?.value ?? "",
    };
  })()`;
  const deadline = Date.now() + 30000;
  let state = null;
  while (Date.now() < deadline) {
    state = await page.evaluate(probe);
    if (state?.table) return state;
    await sleep(250);
  }
  assert(false, `the distribution never arrived for ${label}: ${JSON.stringify(state)}`);
}

/** Press a control the way the operator does: it has to exist, be enabled, and be clicked. */async function press(page, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return "missing";
    if (node.disabled) return "disabled";
    node.scrollIntoView({ block: "center", inline: "nearest" });
    node.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `the ${label} control is not usable: ${clicked} for ${selector}`);
  await sleep(350);
}

/** Set an input the way an operator leaves it: value first, then the change event the page listens for. */
async function typeInto(page, selector, value) {
  const filled = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return "missing";
    if (node.disabled) return "disabled";
    node.scrollIntoView({ block: "center", inline: "nearest" });
    node.value = ${JSON.stringify(String(value))};
    if (node.value !== ${JSON.stringify(String(value))}) return "refused";
    node.dispatchEvent(new Event("input", { bubbles: true }));
    node.dispatchEvent(new Event("change", { bubbles: true }));
    return "changed";
  })()`);
  assert(filled === "changed", `the field ${selector} would not take "${value}": ${filled}`);
  await sleep(300);
}

/**
 * The Function Point dialog locks its fields while a derivation is in flight, and typing a run of
 * System Characteristics values answers only the last of them, so an answer is read or typed once
 * the dialog is idle again. A dialog that never unlocks is the real finding, and is reported with
 * the dialog's own field states.
 */
async function waitFpIdle(page, label, timeout = 30000) {
  const until = Date.now() + timeout;
  let probe = null;
  for (;;) {
    probe = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(fpDialog)});
      const fields = [...(dialog?.querySelectorAll("[data-td-fp-ufp], [data-td-fp-tdi], [data-td-fp-productivity], [data-td-fp-calculate]") ?? [])];
      return {
        present: Boolean(dialog),
        fields: fields.length,
        locked: fields.filter((node) => node.disabled).length,
        ufp: dialog?.querySelector("[data-td-fp-ufp]")?.value ?? "",
        tdi: dialog?.querySelector("[data-td-fp-tdi]")?.value ?? "",
      };
    })()`);
    if (probe.present && probe.fields > 0 && probe.locked === 0) return probe;
    if (Date.now() >= until) break;
    await sleep(200);
  }
  assert(false, `${label}: the Function Point dialog stayed locked: ${JSON.stringify(probe)}`);
}

async function checkRadio(page, selector) {
  const done = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return "missing";
    if (node.disabled) return "disabled";
    node.checked = true;
    node.dispatchEvent(new Event("change", { bubbles: true }));
    return "changed";
  })()`);
  assert(done === "changed", `the radio ${selector} refused the click: ${done}`);
  await sleep(300);
}

async function openTopDownWindow(page) {
  await page.evaluate(`(() => {
    document.querySelector(${JSON.stringify(root)})?.remove();
  })()`);
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no tools trigger";
    trigger.click();
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    return popup && !popup.hidden ? "popup open" : "popup stayed hidden";
  })()`);
  assert(opened === "popup open", `the Tools menu did not open: ${opened}`);
  const item = assertPainted(
    await painted(page, '[data-desktop-command="tools.top-down-estimation"]'),
    "Tools > Top Down Estimation row",
  );
  const label = await page.evaluate(`(() => {
    const node = document.querySelector('[data-desktop-command="tools.top-down-estimation"]');
    return { text: (node?.textContent ?? "").trim(), disabled: Boolean(node?.disabled), title: node?.title ?? "" };
  })()`);
  assert(!label.disabled, `the Tools row is disabled for this project: ${JSON.stringify(label)}`);
  await page.evaluate(`(() => {
    document.querySelector('[data-desktop-command="tools.top-down-estimation"]').click();
  })()`);
  await page.waitForSelector(`${root}[open]`, "Top Down Estimation window", 20000);
  await settle(page, "top-down window settled");
  return { item, label };
}

async function closeTopDownWindow(page) {
  await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(root)});
    if (!dialog) return;
    dialog.querySelector(${JSON.stringify(`${tdFooter} [data-td-action="close-dialog"]`)})?.click();
    dialog.remove();
  })()`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(root)})?.open`, "top-down window closed", 15000);
  await sleep(250);
}

/** Ch. 11 step 3: "click the Browse button to select the WBS element ... Click Select." */
async function readWbsBrowse(page) {
  await press(page, `${root} [data-td-action="browse-wbs"]`, "WBS Browse");
  await page.waitForSelector(`${root} table[data-td-wbs-browse]`, "WBS browse list", 20000);
  const box = assertPainted(await painted(page, `${root} table[data-td-wbs-browse]`), "WBS browse table");
  const rows = await page.evaluate(`(() => {
    return [...document.querySelectorAll(${JSON.stringify(`${root} [data-td-wbs-row]`)})].map((row) => ({
      wbs_id: row.dataset.tdWbsRow,
      cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim()),
    }));
  })()`);
  assert(rows.length > 0, `the WBS browse list is empty: ${JSON.stringify(rows)}`);
  const numeric = (value) => Number((value ?? "").replace(/[^0-9.]/g, "")) || 0;
  wbsShortlist = rows
    .map((row) => ({ ...row, code: row.cells[0], name: row.cells[1], activities: numeric(row.cells[2]), root: /root/.test(row.cells[1]) }))
    .sort((a, b) => (a.root === b.root ? b.activities - a.activities : a.root ? 1 : -1));
  return { box, rows };
}

async function selectWbs(page, candidate) {
  await press(
    page,
    `${root} [data-td-action="select-wbs"][data-td-wbs-id="${candidate.wbs_id}"]`,
    `Select ${candidate.code}`,
  );
  await page.waitFor(
    `document.querySelector(${JSON.stringify(tdBody)})?.dataset.wbs === ${JSON.stringify(candidate.wbs_id)}`,
    "the selected WBS element reached the controls",
    20000,
  );
  await settle(page, `row re-read after selecting ${candidate.code}`);
  chosenWbs = candidate.wbs_id;
}

async function loginAs(page, baseUrl, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(`(async () => { await fetch("/preview/logout", { method: "POST", redirect: "manual" }); })()`, { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);
  await setLanguage(page, "en");
}

function pngDigests() {
  if (!existsSync(outDir)) return [];
  return readdirSync(outDir)
    .filter((name) => name.endsWith(".png"))
    .sort()
    .map((name) => {
      const bytes = readFileSync(join(outDir, name));
      return { file: name, md5: createHash("md5").update(bytes).digest("hex"), bytes: bytes.length };
    });
}

async function main() {
  let runtime = null;
  let baseUrl = process.env.CUBI_PREVIEW_URL?.trim() || null;
  if (baseUrl) {
    log(`using the preview already running at ${baseUrl}`);
  } else {
    log("starting a disposable full-stack preview for this witness");
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
    log(`preview up at ${baseUrl} over ${runtime.database}`);
  }
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);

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
    contract: "cubi-tools006-top-down-estimation.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA || null,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    savedEstimateName: SAVED_NAME,
    estimate: { units: UNITS, adjustment_percent: ADJUSTMENT, adjusted_units: ADJUSTED },
    health,
    isolation: {
      database: health.database,
      production: health.production,
      demo_data: health.demo_data,
      read_only: health.read_only,
      mode: health.mode,
      note: runtime
        ? "the harness started this preview itself: a disposable SQLite file in the system temp directory, its path recorded from /preview/health; the shared .preview database and production are never opened"
        : "CUBI_PREVIEW_URL was supplied, so the report records the database /preview/health names for this run",
    },
    scenarios,
    screenshots: digests,
    notes,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Network.enable", {});
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, baseUrl, "Project administrator");

    const catalog = await catalogue(page);
    const firstRow = await dialogRow(page);
    report.catalogue = {
      contract_version: catalog?.contract_version ?? null,
      resource_classes: (catalog?.resource_classes ?? []).map((entry) => entry.key),
      methods: catalog?.methods ?? null,
      system_characteristics: (catalog?.system_characteristics ?? []).length,
      function_point_element_types: (catalog?.function_point_element_types ?? []).map((entry) => entry.key),
      complexity_levels: catalog?.complexity_levels ?? null,
      rule_keys: Object.keys(catalog?.rules ?? {}),
    };
    report.initialRow = {
      contract_version: firstRow?.contract_version ?? null,
      wbs_options: (firstRow?.wbs_options ?? []).length,
      resource_options: (firstRow?.resource_options ?? []).length,
      methods: firstRow?.methods ?? null,
      privilege: firstRow?.privilege ?? null,
      current_units: firstRow?.current_units ?? null,
    };
    assert(
      firstRow?.contract_version === CONTRACT,
      `the namespace answers contract ${JSON.stringify(firstRow?.contract_version)}, not ${CONTRACT}`,
    );
    assert(
      firstRow?.privilege?.key === PRIVILEGE,
      `the row names privilege ${JSON.stringify(firstRow?.privilege?.key)}: ${JSON.stringify(firstRow?.privilege)}`,
    );
    assert((firstRow?.wbs_options ?? []).length > 0, "the preview project carries no WBS element to estimate");

    await scenario("S0", "Help's precondition — assignments inside the estimated element — arrives through the product's own write routes", async () => {
      const activityRead = await api(page, "GET", `${API}/p6/activities`);
      assert(activityRead.status === 200, `the activities read answered ${activityRead.status}`);
      const activities = (activityRead.body?.activities ?? []).map((entry) => entry.activity ?? entry);
      const inScope = activities.filter((row) => row.wbs_id === SCOPE_WBS);
      assert(inScope.length >= 3, `${SCOPE_WBS} holds only ${inScope.length} activities: ${JSON.stringify(inScope.map((row) => row.activity_id))}`);
      scopeData.completed = (inScope.find((row) => /completed/i.test(String(row.status ?? "")))?.activity_id) ?? null;
      assert(scopeData.completed, `${SCOPE_WBS} holds no Completed activity, so Help's exclusion rule could not be witnessed`);
      const open = inScope.filter((row) => /not started|in progress/i.test(String(row.status ?? "")));
      assert(open.length >= 3, `${SCOPE_WBS} holds only ${open.length} not-started or in-progress activities`);
      const [first, second, third] = open;
      scopeData.labor = [first.activity_id, second.activity_id];
      scopeData.unassigned = third.activity_id;
      const materialActivity = open[3] ?? third;
      scopeData.material = materialActivity.activity_id;
      const madeResource = await api(page, "POST", `${API}/p6/resources`, {
        contract_version: "p6-resource-api.v1",
        resource_id: MATERIAL_RESOURCE,
        name: `Witness Material ${stamp}`,
        resource_type: "material",
        unit_of_measure: "m3",
      });
      assert(madeResource.status === 200, `the material resource create answered ${madeResource.status}: ${JSON.stringify(madeResource.body)}`);
      const writes = [
        [ASSIGN_LABOR_1, first.activity_id, LABOR_RESOURCE, "160", "crew"],
        [ASSIGN_LABOR_2, second.activity_id, LABOR_RESOURCE, "80", "crew"],
        [ASSIGN_MATERIAL, materialActivity.activity_id, MATERIAL_RESOURCE, "40", "m3"],
      ];
      for (const [assignmentId, activityId, resourceId, units, unit] of writes) {
        const made = await api(page, "POST", `${API}/p6/resource-assignments`, {
          contract_version: "p6-resource-write-api.v1",
          assignment_id: assignmentId,
          activity_id: activityId,
          resource_id: resourceId,
          units,
          actual_units: "0",
          remaining_units: units,
          unit,
        });
        assert(made.status === 200, `${assignmentId} create answered ${made.status}: ${JSON.stringify(made.body)}`);
      }
      scopeData.materialAssignment = ASSIGN_MATERIAL;
      const listed = await api(page, "GET", `${API}/p6/resource-assignments`);
      assert(listed.status === 200, `the assignments read answered ${listed.status}`);
      const assignments = (listed.body?.assignments ?? []).map((entry) => entry.assignment ?? entry);
      for (const [assignmentId] of writes) {
        assert(
          assignments.some((row) => row.assignment_id === assignmentId),
          `${assignmentId} is absent from the assignments route: ${JSON.stringify(assignments.map((row) => row.assignment_id))}`,
        );
      }
      const row = await dialogRow(page, SCOPE_WBS);
      assert(
        Number(row.eligible_activities) >= 3,
        `the scope element reports ${row.eligible_activities} eligible activities after the writes`,
      );
      assert(
        row.units_by_class?.labor === "240.00" && row.units_by_class?.material === "40.00",
        `the per-class units are ${JSON.stringify(row.units_by_class)}`,
      );
      assert(
        (row.resource_options ?? []).some((entry) => entry.resource_id === MATERIAL_RESOURCE && entry.resource_type === "material"),
        `the dialog's resource options omit the material resource: ${JSON.stringify(row.resource_options)}`,
      );
      // "Before you can perform top-down estimations, you must first assign estimation weights to WBS
      // elements and activities" (Ch. 11, printed "Page 27 of 31") is the route's rule, not only the
      // pane's: an unweighted scope is refused by name before anything is stored.
      const refused = await api(page, "POST", `${NS}/plan`, {
        method: "prior_experience",
        resource_class: "labor",
        wbs_id: SCOPE_WBS,
        units: UNITS,
      });
      assert(
        refused.status === 409 && refused.body?.code === "ESTIMATION_WEIGHT_MISSING",
        `an unweighted scope was not refused: ${refused.status} ${JSON.stringify(refused.body).slice(0, 240)}`,
      );
      const refusedIds = (refused.body?.details?.ids ?? []).map(String);
      assert(
        refusedIds.includes(first.activity_id) && refusedIds.includes(second.activity_id),
        `the refusal does not name the unweighted activities: ${JSON.stringify(refused.body?.details)}`,
      );
      assert(
        String(refused.body?.details?.help ?? "").includes("you must first assign estimation weights"),
        `the refusal quotes nothing of Ch. 11: ${JSON.stringify(refused.body?.details?.help)}`,
      );
      const weightStore = await api(page, "PUT", `${NS}/weights`, {
        weights: [
          { scope_kind: "wbs", scope_id: SCOPE_WBS, weight: "2" },
          { scope_kind: "activity", scope_id: first.activity_id, weight: "1" },
          { scope_kind: "activity", scope_id: second.activity_id, weight: "2" },
          { scope_kind: "activity", scope_id: materialActivity.activity_id, weight: "1" },
        ],
      });
      assert(
        weightStore.status === 200,
        `the weights store answered ${weightStore.status}: ${JSON.stringify(weightStore.body).slice(0, 240)}`,
      );
      const weighted = await weightRegister(page);
      assert(
        weighted.some((entry) => entry.scope_kind === "wbs" && entry.scope_id === SCOPE_WBS),
        `the register holds no weight for ${SCOPE_WBS}: ${JSON.stringify(weighted.map((entry) => [entry.scope_kind, entry.scope_id]))}`,
      );
      const plan = await planRead(page);
      assert(
        plan.plan.rows.length === 2 && plan.plan.total_units === ADJUSTED,
        `the labor distribution is ${JSON.stringify(plan.plan.rows.map((entry) => [entry.activity_id, entry.remaining_units_before]))} for total ${plan.plan.total_units}`,
      );
      report.setup = {
        wbs_id: SCOPE_WBS,
        material_resource: MATERIAL_RESOURCE,
        assignments: writes.map(([id, activityId, resourceId, units, unit]) => ({ id, activity_id: activityId, resource_id: resourceId, units, unit })),
        completed_activity: scopeData.completed,
        unassigned_activity: scopeData.unassigned,
        unweighted_plan_refusal: { status: refused.status, code: refused.body?.code, ids: refusedIds },
        weights_stored: [
          [SCOPE_WBS, "2"],
          [first.activity_id, "1"],
          [second.activity_id, "2"],
          [materialActivity.activity_id, "1"],
        ].map(([id, weight]) => `${id}=${weight}`),
        note: "Ch. 11 estimates an element whose activities carry assignments; the shipped preview project has none, so the witness creates its scope with POST /p6/resources and POST /p6/resource-assignments on the disposable preview database this harness started. Nothing here edits a fixture, and the numbers the scenarios assert are the ones the routes answer afterwards.",
      };
      return {
        activities: inScope.map((entry) => `${entry.activity_id}:${entry.status}`),
        eligible: row.eligible_activities,
        units_by_class: row.units_by_class,
        plan_rows: plan.plan.rows.map((entry) => `${entry.activity_id} ${entry.remaining_units_before}`),
      };
    });

    await scenario("S1", "Tools > Top Down Estimation opens the window Ch. 11 step 1 names, with Ch. 14's fields", async () => {
      const { item, label } = await openTopDownWindow(page);
      const state = await controls(page);
      assert(state !== null, "the window mounted no [data-td-body]");
      assert(state.heading === "Top Down Estimation", `heading is "${state.heading}"`);
      assert(state.contract === CONTRACT, `contract span is "${state.contract}"`);
      assert(state.privilege === PRIVILEGE, `the window names privilege ${JSON.stringify(state.privilege)}`);
      assert(
        state.methods.includes("prior_experience") && state.methods.includes("function_point"),
        `the method list is "${state.methods}"`,
      );
      const legends = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(tdBody)});
        return [...body.querySelectorAll("fieldset")].map((set) => ({
          group: set.dataset.tdGroup ?? null,
          legend: (set.querySelector("legend")?.textContent ?? "").trim(),
          height: Math.round(set.getBoundingClientRect().height),
        }));
      })()`);
      assert(
        legends.map((entry) => entry.group).join(",") === "units,activities,method",
        `the window's fieldsets are ${JSON.stringify(legends)}`,
      );
      assert(
        legends.every((entry) => entry.height > 0 && entry.legend.length > 0),
        `a fieldset is unpainted or unnamed: ${JSON.stringify(legends)}`,
      );
      const classes = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(tdBody)});
        return [...body.querySelectorAll("[data-td-class]")].map((input) => ({
          value: input.value,
          label: (input.closest("label")?.textContent ?? "").trim(),
          checked: input.checked,
        }));
      })()`);
      assert(
        classes.some((entry) => entry.value === "labor" && entry.label.includes("Estimate Labor")),
        `Ch. 14's Estimate Labor checkbox is missing: ${JSON.stringify(classes)}`,
      );
      assert(
        classes.some((entry) => entry.value === "nonlabor" && entry.label.includes("Estimate Nonlabor")),
        `Ch. 14's Estimate Nonlabor checkbox is missing: ${JSON.stringify(classes)}`,
      );
      assert(
        typeof state.planPrompt === "string" && state.planPrompt.includes("reads the distribution"),
        `the plan area states nothing about the read: ${JSON.stringify(state.planPrompt)}`,
      );
      const headingBox = assertPainted(await painted(page, `${root} [data-td-heading]`), "window heading");
      await capture(page, "S1-tools-menu-opens-the-window");
      return { item, menu_label: label.text, legends, classes, headingBox, plan_prompt: state.planPrompt };
    });

    await scenario("S2", "steps 2-4: estimate labor, browse the WBS, select it — the read-outs are the server's", async () => {
      await checkRadio(page, `${root} [data-td-class][value="labor"]`);
      await page.waitFor(
        `document.querySelector(${JSON.stringify(tdBody)})?.dataset.class === "labor"`,
        "the labor class reached the controls",
        15000,
      );
      await settle(page, "row re-read for the labor class");
      const { box: browseBox, rows } = await readWbsBrowse(page);
      assert(wbsShortlist.some((entry) => !entry.root && entry.activities > 0), `no non-root WBS element lists activities: ${JSON.stringify(rows)}`);
      const picked = wbsShortlist.find((entry) => entry.wbs_id === SCOPE_WBS) ?? null;
      assert(picked, `the browse does not offer the scope element ${SCOPE_WBS}: ${JSON.stringify(rows.map((row) => row.cells))}`);
      assert(!picked.root, `${SCOPE_WBS} was offered as the root element: ${JSON.stringify(picked)}`);
      assert(picked.activities >= 3, `${SCOPE_WBS} lists ${picked.activities} activities in the browse`);
      await selectWbs(page, picked);
      const state = await controls(page);
      const serverRow = await dialogRow(page, picked.wbs_id);
      const readouts = serverReadouts(serverRow);
      assert(
        state.totalActivities === readouts.total,
        `the activities read-out is not the server's:\n  page    ${state.totalActivities}\n  server  ${readouts.total}`,
      );
      assert(
        state.currentUnits === readouts.units,
        `the units read-out is not the server's:\n  page    ${state.currentUnits}\n  server  ${readouts.units}`,
      );
      assert(
        (state.wbsField ?? "").includes(picked.code),
        `the WBS field does not print the selected element's code: ${JSON.stringify(state.wbsField)} vs ${picked.code}`,
      );
      const wbsBox = assertPainted(await painted(page, `${root} [data-td-wbs]`), "WBS field");
      await capture(page, "S2-selected-wbs-read-outs");

      await press(page, `${root} [data-td-action="browse-resource"]`, "Resource Browse");
      await page.waitForSelector(`${root} [data-td-resource-row]`, "Resource browse list", 20000);
      const resourceRows = await page.evaluate(`(() => {
        return [...document.querySelectorAll(${JSON.stringify(`${root} [data-td-resource-row]`)})].map((row) => ({
          resource_id: row.dataset.tdResourceRow,
          type: row.dataset.tdResourceType,
          unit: (row.querySelectorAll("td")[2]?.textContent ?? "").trim(),
        }));
      })()`);
      const resourceBox = assertPainted(await painted(page, `${root} table[data-td-resource-browse]`), "Resource browse table");
      assert(
        resourceRows.length === (serverRow.resource_options ?? []).length,
        `the browse lists ${resourceRows.length} resources but the route answers ${(serverRow.resource_options ?? []).length}`,
      );
      const byServer = new Map((serverRow.resource_options ?? []).map((entry) => [entry.resource_id, entry.resource_type]));
      assert(
        resourceRows.every((row) => byServer.get(row.resource_id) === row.type),
        `the browse types differ from the route's: ${JSON.stringify(resourceRows)}`,
      );
      // Close the browse again: S2's scope stays the whole element, which is what steps 5-7 estimate.
      await press(page, `${root} [data-td-action="browse-resource"]`, "Resource Browse (close)");
      return {
        chosen: picked,
        browse_rows: rows.length,
        browseBox,
        resourceBox,
        wbsBox,
        printed: { total: state.totalActivities, units: state.currentUnits },
        server: readouts,
        resources: resourceRows.map((row) => `${row.resource_id}:${row.type}:${row.unit}`),
        materials: resourceRows.filter((row) => row.type === "material").map((row) => row.resource_id),
      };
    });

    await scenario("S3", `steps 5-7: Prior Experience, ${UNITS} units, ${ADJUSTMENT}% adjustment answers ${ADJUSTED}`, async () => {
      await checkRadio(page, `${root} [data-td-method][value="prior_experience"]`);
      await typeInto(page, `${root} [data-td-units]`, UNITS);
      await waitPlan(page, `${UNITS} units in ${chosenWbs}`);
      await settle(page, `plan for ${UNITS} units`);
      const plain = await controls(page);
      assert(plain.planRows.length > 0, `the plan writes nothing for ${UNITS} units in ${chosenWbs}`);
      assert(
        plain.planTotals.includes(`Total Units: ${UNITS}.00`),
        `the unadjusted total is not the typed estimate: "${plain.planTotals}"`,
      );
      // Help, printed "Page 27 of 31": the update covers activities "that are not started or are in
      // progress"; "Completed activities, that is activities with remaining units equal to zero, are
      // not affected by top-down estimation." The distribution says so row by row.
      const excludedReasons = new Map(plain.excluded.map((row) => [row.activity_id, row.reason]));
      assert(
        excludedReasons.get(scopeData.completed) === "completed",
        `the Completed activity ${scopeData.completed} is not excluded as Help prints: ${JSON.stringify([...excludedReasons])}`,
      );
      assert(
        excludedReasons.get(scopeData.unassigned) === "no_assignments",
        `the activity with no assignment ${scopeData.unassigned} is not excluded: ${JSON.stringify([...excludedReasons])}`,
      );
      assert(
        plain.planRows.map((row) => row.activity_id).sort().join(",") === [...scopeData.labor].sort().join(","),
        `the distribution covers ${JSON.stringify(plain.planRows.map((row) => row.activity_id))}, the scope holds ${JSON.stringify(scopeData.labor)}`,
      );
      const planBox = assertPainted(await painted(page, `${root} [data-td-plan-table]`), "distribution table");
      await capture(page, "S3-distribution-for-400-units");

      await page.evaluate(`(() => {
        const box = document.querySelector(${JSON.stringify(`${root} [data-td-adjust]`)});
        box.checked = true;
        box.dispatchEvent(new Event("change", { bubbles: true }));
      })()`);
      await sleep(300);
      await typeInto(page, `${root} [data-td-adjustment]`, ADJUSTMENT);
      await page.waitFor(
        `(() => {
          const node = document.querySelector(${JSON.stringify(`${root} [data-td-adjusted]`)});
          return /${ADJUSTED}/.test(node?.textContent ?? "");
        })()`,
        `Adjusted Units answered ${ADJUSTED}`,
        30000,
      );
      await settle(page, "plan for the adjusted estimate");
      const adjusted = await controls(page);
      assert(
        adjusted.adjusted.includes("Adjusted Units") && adjusted.adjusted.includes(ADJUSTED),
        `the Adjusted Units field is "${adjusted.adjusted}"`,
      );
      assert(
        adjusted.planTotals.includes(`Total Units: ${ADJUSTED}`),
        `the server distributed something other than ${ADJUSTED}: "${adjusted.planTotals}"`,
      );
      const adjustedBox = assertPainted(await painted(page, `${root} [data-td-adjusted]`), "Adjusted Units read-out");
      await capture(page, "S3-adjustment-50-answers-600");
      const serverPlan = await planRead(page);
      assert(
        serverPlan.plan.total_units === ADJUSTED && serverPlan.estimate.adjusted_units === ADJUSTED,
        `the route's own answer differs: ${JSON.stringify({ total: serverPlan.plan.total_units, adjusted: serverPlan.estimate.adjusted_units })}`,
      );
      return {
        plain_totals: plain.planTotals,
        plain_rows: plain.planRows.length,
        adjusted_field: adjusted.adjusted,
        plan_totals: adjusted.planTotals,
        planBox,
        adjustedBox,
        server_total: serverPlan.plan.total_units,
        excluded: plain.excluded.map((row) => `${row.activity_id}:${row.reason}`),
      };
    });

    await scenario("S4", "the weights precondition stores, reads back, and moves into the distribution", async () => {
      // The window paints one pane at a time, so the activities to weight are taken from the
      // distribution while the Estimate pane is still the active one.
      const scope = await controls(page);
      const activityIds = [...new Set(scope.planRows.map((row) => row.activity_id))].slice(0, 2);
      assert(
        activityIds.length >= 1,
        `the distribution names no activity to weight: ${JSON.stringify({ tab: scope.tab, wbs: scope.wbs, rows: scope.planRows.map((row) => row.activity_id), prompt: scope.planPrompt, notice: scope.notice })}`,
      );
      await press(page, `${root} [data-td-tab="weights"]`, "Estimated Weights tab");
      await page.waitForSelector(`${root} [data-td-weights-table]`, "weights table", 20000);
      await settle(page, "weights pane");
      const weightsBox = assertPainted(await painted(page, `${root} [data-td-weights-table]`), "weights table");
      const weightInputSelector = `${root} [data-td-weight-input]`;
      const countedSelector = `${root} [data-td-weights-counted]`;
      const noticeSelector = `${root} [data-td-notice]`;
      const readPaneWeights = () => page.evaluate(`(() => {
        const selector = ${JSON.stringify(weightInputSelector)};
        return [...document.querySelectorAll(selector)].map((node) => [
          node.dataset.tdWeightKind + ":" + node.dataset.tdWeightId, node.value,
        ]);
      })()`);
      const readCounted = () => page.evaluate(`(() => {
        const node = document.querySelector(${JSON.stringify(countedSelector)});
        return ((node && node.textContent) || "").trim();
      })()`);
      const countedNumbers = (text) => (text.match(/\d+/g) ?? []).map(Number);
      // The sentence's two numbers are the register's composition, so the witness reads them back
      // against the weights route rather than a wording it invented.
      const waitCounted = async (rows, label) => {
        const want = [
          rows.filter((row) => row.scope_kind === "wbs").length,
          rows.filter((row) => row.scope_kind === "activity").length,
        ];
        const deadline = Date.now() + 25000;
        let text = "";
        while (Date.now() < deadline) {
          text = await readCounted();
          const got = countedNumbers(text);
          if (got.length === 2 && got[0] === want[0] && got[1] === want[1]) return text;
          await sleep(250);
        }
        assert(false, `the pane's counts never followed the register ${JSON.stringify(want)} (${label}): "${text}"`);
      };
      // The sentence the pane prints is the register's composition and the register is the route's
      // answer, so the witness reads one against the other at each step rather than against a
      // display format it invented.
      const before = await weightRegister(page);
      const countedBefore = await waitCounted(before, "on arrival at the weights pane");
      // Ch.11's precondition means every activity this distribution names already carries a weight,
      // so growth is proven on a WBS element the register does not hold yet: the pane lists every
      // element the row offers, weighted or not, and an element outside the chosen distribution
      // cannot alter the split the scenarios after this one read.
      const paneKeys = (await readPaneWeights()).map((entry) => entry[0]);
      const storedKeys = new Set(before.map((row) => `${row.scope_kind}:${row.scope_id}`));
      // The painted distribution row shows the two weight columns but not the element it belongs
      // to, so the elements this estimate reads are taken from the plan the route answers.
      const planRows = await planRead(page).then((body) => body.plan.rows);
      const touched = new Set([scope.wbs, ...planRows.map((row) => row.wbs_id)]);
      const spareCandidates = paneKeys.filter(
        (key) => key.startsWith("wbs:") && !storedKeys.has(key) && !touched.has(key.slice("wbs:".length)),
      );
      assert(
        spareCandidates.length > 0,
        `the weights pane offers no unweighted element outside the chosen distribution: ${JSON.stringify({ paneKeys, storedKeys: [...storedKeys], touched: [...touched] })}`,
      );
      const spareId = spareCandidates[spareCandidates.length - 1].slice("wbs:".length);
      const typed = [];
      for (const [index, id] of activityIds.entries()) {
        const weight = String(3 + index * 2);
        await typeInto(
          page,
          `${root} [data-td-weight-input][data-td-weight-kind="activity"][data-td-weight-id="${id}"]`,
          weight,
        );
        typed.push(["activity", id, weight]);
      }
      await typeInto(page, `${root} [data-td-weight-input][data-td-weight-kind="wbs"][data-td-weight-id="${scope.wbs}"]`, "7");
      typed.push(["wbs", scope.wbs, "7"]);
      await typeInto(page, `${root} [data-td-weight-input][data-td-weight-kind="wbs"][data-td-weight-id="${spareId}"]`, "5");
      typed.push(["wbs", spareId, "5"]);
      await press(page, `${tdFooter} [data-td-action="store-weights"]`, "Store Weights");
      await page.waitFor(
        `(() => {
          const node = document.querySelector(${JSON.stringify(noticeSelector)});
          return node?.dataset.state === "ok" || node?.dataset.state === "error";
        })()`,
        "store weights notice",
        30000,
      );
      const notice = await page.evaluate(`(() => {
        const node = document.querySelector(${JSON.stringify(noticeSelector)});
        return { state: node?.dataset.state ?? null, text: ((node && node.textContent) || "").trim() };
      })()`);
      assert(notice.state === "ok", `storing weights reported ${JSON.stringify(notice)}`);
      const after = await weightRegister(page);
      const register = new Map(after.map((row) => [`${row.scope_kind}:${row.scope_id}`, row.weight]));
      // A weight is a relative quantity, so the service keeps the number that was entered rather
      // than a display format the window invents; the witness compares the values, not the strings.
      for (const [kind, id, weight] of typed) {
        const stored = register.get(`${kind}:${id}`);
        assert(
          stored !== undefined && Number(stored) === Number(weight),
          `the register did not keep ${kind}:${id}=${weight}: ${JSON.stringify([...register.entries()])}`,
        );
      }
      const paintedWeights = await readPaneWeights();
      const paintedMap = new Map(paintedWeights);
      for (const [key, value] of register) {
        assert(
          paintedMap.get(key) !== undefined && Number(paintedMap.get(key)) === Number(value),
          `the pane shows ${JSON.stringify([...paintedMap.entries()])} for the register's ${JSON.stringify([...register.entries()])}`,
        );
      }
      const countedAfter = await waitCounted(after, "after storing weights");
      const beforeWbs = countedNumbers(countedBefore)[0];
      assert(
        countedNumbers(countedAfter)[0] === beforeWbs + 1,
        `storing ${spareId} did not join the pane's counts: ${JSON.stringify({ counted_before: countedBefore, counted_after: countedAfter })}`,
      );
      // The same pane forgets a weight through its own Remove button, so the shrink is witnessed
      // from the product surface as well as the growth.
      await press(
        page,
        `${root} [data-td-action="forget-weight"][data-td-weight-kind="wbs"][data-td-weight-id="${spareId}"]`,
        `Remove weight ${spareId}`,
      );
      let remaining = await weightRegister(page);
      const forgottenAt = Date.now() + 15000;
      while (
        Date.now() < forgottenAt
        && remaining.some((row) => row.scope_kind === "wbs" && row.scope_id === spareId)
      ) {
        await sleep(250);
        remaining = await weightRegister(page);
      }
      assert(
        !remaining.some((row) => row.scope_kind === "wbs" && row.scope_id === spareId),
        `the window removed ${spareId} but the register still holds it: ${JSON.stringify(remaining.map((row) => `${row.scope_kind}:${row.scope_id}`))}`,
      );
      const countedSpared = await waitCounted(remaining, `after removing ${spareId}`);
      assert(
        countedNumbers(countedSpared)[0] === beforeWbs,
        `the pane still counts ${JSON.stringify(countedNumbers(countedSpared))} after ${spareId} left a register of ${beforeWbs} elements: "${countedSpared}"`,
      );
      const removal = await page.evaluate(`(() => {
        const node = document.querySelector(${JSON.stringify(noticeSelector)});
        return { state: node?.dataset.state ?? null, text: ((node && node.textContent) || "").trim() };
      })()`);
      assert(
        removal.state === "ok" && removal.text.includes(spareId),
        `removing ${spareId} reported ${JSON.stringify(removal)}`,
      );
      await capture(page, "S4-weights-stored");

      await press(page, `${root} [data-td-tab="estimate"]`, "Top Down Estimation tab");
      await page.waitForSelector(`${root} [data-td-plan-table]`, "distribution after the weights store", 25000);
      await settle(page, "plan re-read with the stored weights");
      const weighted = await controls(page);
      const wbsText = register.get(`wbs:${scope.wbs}`);
      const wbsColumn = weighted.planRows.map((row) => row.cells[6]);
      assert(
        wbsColumn.length > 0 && wbsColumn.every((value) => value === wbsText),
        `the distribution does not carry the stored WBS weight "${wbsText}": ${JSON.stringify(wbsColumn)}`,
      );
      const activityColumn = weighted.planRows.map((row) => [row.activity_id, row.cells[5]]);
      for (const [activityId, shown] of activityColumn) {
        assert(
          shown === register.get(`activity:${activityId}`),
          `the distribution prints ${activityId} weight "${shown}" but the register holds "${register.get(`activity:${activityId}`)}": ${JSON.stringify(activityColumn)}`,
        );
      }
      await capture(page, "S4-weights-carried-into-the-distribution");
      return {
        weightsBox,
        before: before.map((row) => `${row.scope_kind}:${row.scope_id}=${row.weight}`),
        spare_weight: spareId,
        after: after.map((row) => `${row.scope_kind}:${row.scope_id}=${row.weight}`),
        remaining: remaining.map((row) => `${row.scope_kind}:${row.scope_id}=${row.weight}`),
        counted_before: countedBefore,
        counted_after: countedAfter,
        counted_after_removal: countedSpared,
        totals: weighted.planTotals,
        weight_columns: weighted.planRows.map((row) => `${row.activity_id} ${row.cells[5]}/${row.cells[6]}`),
      };
    });

    await scenario("S5", "step 8: Save As stores the estimate without touching a single activity", async () => {
      const rowBefore = await dialogRow(page, chosenWbs);
      const planBefore = await planRead(page);
      const historyBefore = await historyRows(page);
      await press(page, `${tdFooter} [data-td-action="save-as"]`, "Save As");
      await page.waitForSelector(`${saveDialog}`, "Save As dialog", 20000);
      const echo = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${saveDialog} [data-td-save-echo]`)}))?.textContent?.trim() ?? "")()`);
      assert(
        echo.includes("prior_experience") && echo.includes(String(chosenWbs)),
        `the dialog's echo does not name the estimate it will store: "${echo}"`,
      );
      await typeInto(page, `${saveDialog} [data-td-save-name]`, SAVED_NAME);
      await typeInto(page, `${saveDialog} [data-td-save-assumptions]`, ASSUMPTIONS);
      await typeInto(page, `${saveDialog} [data-td-save-notes]`, NOTES);
      const nameBox = assertPainted(await painted(page, `${saveDialog} [data-td-save-name]`), "Estimate Name field");
      await press(page, `${saveDialog} [data-td-save-action="save"]`, "Save");
      await page.waitFor(
        `(() => {
          const node = document.querySelector(${JSON.stringify(`${root} [data-td-notice]`)});
          return /Saved as/.test(node?.textContent ?? "");
        })()`,
        "the window confirms the save",
        30000,
      );
      const savedNotice = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${root} [data-td-notice]`)}))?.textContent?.trim() ?? "")()`);
      const historyAfter = await historyRows(page);
      const saved = historyAfter.find((row) => row.name === SAVED_NAME) ?? null;
      assert(saved, `the register does not list "${SAVED_NAME}": ${JSON.stringify(historyAfter.map((row) => row.name))}`);
      assert(saved.apply_count === 0, `a saved-only estimate records apply_count ${saved.apply_count}`);
      assert(saved.applied_at === null, `a saved-only estimate records applied_at ${saved.applied_at}`);
      assert(saved.method === "prior_experience", `the stored method is ${saved.method}`);
      assert(saved.adjusted_units === ADJUSTED, `the stored adjusted units are ${saved.adjusted_units}`);
      const rowAfter = await dialogRow(page, chosenWbs);
      assert(
        rowAfter.current_units === rowBefore.current_units,
        `saving moved units: ${rowBefore.current_units} -> ${rowAfter.current_units}`,
      );
      const planAfter = await planRead(page);
      assert(
        JSON.stringify(planAfter.plan.rows.map((row) => row.remaining_units_before))
          === JSON.stringify(planBefore.plan.rows.map((row) => row.remaining_units_before)),
        "the saved estimate changed the units it describes",
      );
      assert(historyAfter.length - historyBefore.length === 1, `the save wrote ${historyAfter.length - historyBefore.length} register rows`);
      await capture(page, "S5-saved-without-applying");
      return {
        nameBox,
        echo,
        notice: savedNotice,
        saved: {
          id: saved.estimation_id,
          name: saved.name,
          apply_count: saved.apply_count,
          assumptions: saved.assumptions,
          notes: saved.notes,
          adjusted_units: saved.adjusted_units,
        },
        units_before: rowBefore.current_units,
        units_after: rowAfter.current_units,
        history_delta: historyAfter.length - historyBefore.length,
      };
    });

    await scenario("S6", "step 9: Apply asks first and writes nothing, then writes remaining units only", async () => {
      const planBefore = await planRead(page);
      const historyBefore = await historyRows(page);
      const unitsBefore = (await dialogRow(page, chosenWbs)).current_units;
      const applyButton = assertPainted(await painted(page, `${tdFooter} [data-td-action="apply"]`), "Apply button");
      const scope = await controls(page);
      assert(scope.applyButton && !scope.applyButton.disabled, "Apply is refused while the controls describe a plan");
      await press(page, `${tdFooter} [data-td-action="apply"]`, "Apply (first click)");
      await page.waitForSelector(`${root} [data-td-confirm]`, "the confirmation Ch. 11 step 9 prints", 20000);
      const confirming = await controls(page);
      assert(confirming.confirming === "true", `the window did not enter the confirming state: ${JSON.stringify(confirming.confirming)}`);
      const confirmBox = assertPainted(await painted(page, `${root} [data-td-confirm]`), "confirmation panel");
      const confirmText = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${root} [data-td-confirm]`)}))?.textContent?.trim() ?? "")()`);
      await capture(page, "S6-apply-asks-first");
      const historyDuring = await historyRows(page);
      assert(
        historyDuring.length === historyBefore.length,
        `the first Apply click already wrote: ${historyBefore.length} -> ${historyDuring.length} register rows`,
      );
      const unitsDuring = (await dialogRow(page, chosenWbs)).current_units;
      assert(unitsDuring === unitsBefore, `the first Apply click moved units: ${unitsBefore} -> ${unitsDuring}`);
      assert(confirming.receipt === null, "the first Apply click painted a receipt");
      const labelDuring = confirming.applyButton?.label ?? "";
      assert(/Yes/i.test(labelDuring), `the second click is not labelled as the confirmation step: "${labelDuring}"`);
      await press(page, `${tdFooter} [data-td-action="apply"]`, "Apply (confirmation)");
      await page.waitFor(
        `Boolean(document.querySelector(${JSON.stringify(`${tdBody} [data-td-receipt]`)}))`,
        "the apply receipt",
        40000,
      );
      await settle(page, "state after the apply");
      const after = await controls(page);
      assert(after.receipt, "no receipt was painted after the confirmed apply");
      assert(
        after.receipt.counts.includes(`Total Units: ${ADJUSTED}`),
        `the receipt counts are ${JSON.stringify(after.receipt.counts)}`,
      );
      const receiptBox = assertPainted(await painted(page, `${tdBody} [data-td-receipt]`), "apply receipt");
      await capture(page, "S6-applied-receipt");

      const historyAfter = await historyRows(page);
      const applied = historyAfter.find((row) => row.estimation_id === after.receipt.id) ?? null;
      assert(applied, `the apply left no register row: ${JSON.stringify(historyAfter.map((row) => row.estimation_id))}`);
      assert(applied.apply_count >= 1, `the applied row records apply_count ${applied.apply_count}`);
      assert(typeof applied.applied_at === "string" && applied.applied_at.length > 0, "the applied row records no applied_at");

      const planAfter = await planRead(page);
      const promisedAfter = new Map(planBefore.plan.rows.map((row) => [row.assignment_id, row.remaining_units_after]));
      const missed = planAfter.plan.rows.filter(
        (row) => promisedAfter.has(row.assignment_id) && row.remaining_units_before !== promisedAfter.get(row.assignment_id),
      );
      assert(
        missed.length === 0,
        `the write did not land where the plan promised: ${JSON.stringify(missed.map((row) => [row.assignment_id, promisedAfter.get(row.assignment_id), row.remaining_units_before]))}`,
      );
      const liveTotal = planAfter.plan.rows
        .reduce((total, row) => total + Number(row.remaining_units_before), 0)
        .toFixed(2);
      assert(
        liveTotal === planAfter.plan.total_units,
        `the live units no longer total the estimate: ${liveTotal} vs ${planAfter.plan.total_units}`,
      );
      const excludedBefore = new Map(planBefore.plan.excluded.map((row) => [row.activity_id, row.remaining_units]));
      const movedExcluded = planAfter.plan.excluded.filter(
        (row) => excludedBefore.has(row.activity_id) && excludedBefore.get(row.activity_id) !== row.remaining_units,
      );
      assert(movedExcluded.length === 0, `an excluded activity's units moved: ${JSON.stringify(movedExcluded)}`);
      assert(
        planBefore.plan.cost_written === false && planAfter.plan.cost_written === false,
        `the plan reports a cost write: ${planBefore.plan.cost_written}/${planAfter.plan.cost_written}`,
      );
      return {
        applyButton,
        confirm_text: confirmText,
        confirmBox,
        label_during_confirm: labelDuring,
        units_before: unitsBefore,
        units_during_confirm: unitsDuring,
        receipt: after.receipt,
        receiptBox,
        applied: {
          id: applied.estimation_id,
          apply_count: applied.apply_count,
          applied_at: applied.applied_at,
          adjusted_units: applied.adjusted_units,
        },
        live_total_after: liveTotal,
        excluded: planAfter.plan.excluded.map((row) => `${row.activity_id}:${row.remaining_units}:${row.reason}`),
      };
    });

    await scenario("S7", "the function-point procedure answers UFP, TDI and Estimated Units from the server", async () => {
      const fpRadio = await page.evaluate(`(() => {
        const node = document.querySelector(${JSON.stringify(`${root} [data-td-method][value="function_point"]`)});
        return node ? { disabled: node.disabled, checked: node.checked } : null;
      })()`);
      assert(fpRadio && !fpRadio.disabled, `the Function Point method is unavailable: ${JSON.stringify(fpRadio)}`);
      await checkRadio(page, `${root} [data-td-method][value="function_point"]`);
      await page.waitFor(
        `document.querySelector(${JSON.stringify(tdBody)})?.dataset.method === "function_point"`,
        "the method reached the controls",
        15000,
      );
      await settle(page, "function-point scope");
      const unitsField = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(tdBody)});
        return {
          answer: (body.querySelector("[data-td-units-answer]")?.textContent ?? "").trim(),
          input: Boolean(body.querySelector("[data-td-units]")),
        };
      })()`);
      assert(
        !unitsField.input && unitsField.answer.includes("Estimated Units"),
        `the Function Point method still prints the units box: ${JSON.stringify(unitsField)}`,
      );
      await press(page, `${root} [data-td-action="function-points"]`, "Function Points");
      await page.waitForSelector(`${fpDialog}`, "Function Point Estimation dialog", 20000);
      const fpProbe = `(() => {
        const boxes = [...document.querySelectorAll(${JSON.stringify(fpDialog)})];
        return boxes.map((node) => ({
          open: node.open,
          heading: ((node.querySelector("[data-td-fp-heading]") || {}).textContent || "").trim(),
          fields: node.querySelectorAll("[data-td-fp-ufp]").length,
          html: (node.innerHTML || "").slice(0, 160),
        }));
      })()`;
      const paintedAt = Date.now() + 20000;
      let fpPaint = [];
      while (Date.now() < paintedAt) {
        fpPaint = await page.evaluate(fpProbe);
        if (fpPaint.some((box) => box.heading.length > 0)) break;
        await sleep(250);
      }
      const fpHeading = (fpPaint.find((box) => box.heading.length > 0) ?? { heading: "" }).heading;
      assert(
        fpHeading === "Function Point Estimation",
        `the dialog heading is "${fpHeading}" for ${JSON.stringify(fpPaint)}`,
      );
      const fpBox = assertPainted(await painted(page, `${fpDialog} [data-td-fp-ufp]`), "UFP field");
      await capture(page, "S7-function-point-estimation-dialog");

      // steps 5-7: Calculate raises Data and Transactions; the counts arrive, Close returns the UFP.
      await press(page, `${fpDialog} [data-td-fp-action="calculate"]`, "Calculate (UFP)");
      await page.waitForSelector(`${dtDialog}`, "Data and Transactions dialog", 20000);
      const dtBox = assertPainted(await painted(page, `${dtDialog} [data-td-dt-table]`), "Data and Transactions table");
      const elements = await page.evaluate(`(() => {
        return [...document.querySelectorAll(${JSON.stringify(`${dtDialog} [data-td-dt-row]`)})].map((row) => row.dataset.tdDtRow);
      })()`);
      assert(
        elements.length === report.catalogue.function_point_element_types.length && elements.length > 0,
        `the dialog lists ${elements.length} elements, the catalogue answers ${report.catalogue.function_point_element_types.length}`,
      );
      for (const [index, key] of elements.entries()) {
        await typeInto(page, `${dtDialog} [data-td-element="${key}"][data-td-level="average"]`, String(2 + index));
      }
      await capture(page, "S7-data-and-transactions-counts");
      await press(page, `${dtDialog} [data-td-dt-action="close"]`, "Data and Transactions Close");
      await waitFpIdle(page, "the UFP derivation from the counts");
      const ufp = await page.evaluate(`(() => document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-ufp]`)}).value)()`);
      const sources = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-sources]`)}))?.textContent?.trim() ?? "")()`);
      assert(Number(ufp) > 0, `the calculated UFP is ${JSON.stringify(ufp)}`);
      assert(/calculated/i.test(sources), `the dialog does not name the UFP's source: "${sources}"`);

      // Ch.11 types the productivity only at step 11, so Calculate has to answer with the field
      // still empty: the dialog shows no error and leaves Estimated Units blank rather than
      // inventing a multiplier the reviewer never entered.
      const earlyNotice = await page.evaluate(`(() => {
        const node = document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-notice]`)});
        return node === null ? null : { state: node.dataset.state ?? "", text: (node.textContent || "").trim() };
      })()`);
      assert(
        earlyNotice === null || earlyNotice.state !== "error",
        `Calculate refused before step 11 was typed: ${JSON.stringify(earlyNotice)}`,
      );
      const unitsEarly = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-units]`)}))?.textContent?.trim() ?? "")()`);
      assert(
        unitsEarly.includes("—"),
        `the dialog stated Estimated Units before the productivity was typed: ${JSON.stringify(unitsEarly)}`,
      );
      await capture(page, "S7-ufp-calculated-from-counts");

      // steps 8-10: Characteristics raises the system characteristics, each with a 0-5 value.
      await press(page, `${fpDialog} [data-td-fp-action="characteristics"]`, "Characteristics");
      await page.waitForSelector(`${scDialog}`, "System Characteristics dialog", 20000);
      const characteristicRows = await page.evaluate(`(() => {
        return [...document.querySelectorAll(${JSON.stringify(`${scDialog} [data-td-sc-row]`)})].map((row) => row.dataset.tdScRow);
      })()`);
      assert(
        characteristicRows.length === report.catalogue.system_characteristics,
        `the dialog lists ${characteristicRows.length} characteristics, the catalogue answers ${report.catalogue.system_characteristics}`,
      );
      const scBox = assertPainted(await painted(page, `${scDialog} [data-td-sc-table]`), "System Characteristics table");
      for (const [index, name] of characteristicRows.entries()) {
        await checkRadio(page, `${scDialog} [data-td-sc-value][data-td-characteristic="${name}"][value="${(index % 5) + 1}"]`);
      }
      const valueDescription = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${scDialog} [data-td-sc-value-description]`)}))?.textContent?.trim() ?? "")()`);
      assert(
        valueDescription.startsWith("Value Description:") && valueDescription.length > "Value Description:".length + 1,
        `selecting a value printed no Value Description: ${JSON.stringify(valueDescription)}`,
      );
      const counted = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${scDialog} [data-td-sc-counted]`)}))?.textContent?.trim() ?? "")()`);
      assert(counted === `${characteristicRows.length} / ${characteristicRows.length}`, `the pane counts ${JSON.stringify(counted)} picks`);
      await capture(page, "S7-system-characteristics-picked");
      await press(page, `${scDialog} [data-td-sc-action="close"]`, "System Characteristics Close");
      await waitFpIdle(page, "the TDI derivation from the characteristics");
      const tdi = await page.evaluate(`(() => document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-tdi]`)}).value)()`);
      assert(Number(tdi) >= 1 && Number(tdi) <= 70, `fourteen 0-5 values cannot total ${tdi}`);

      // step 11: the average productivity; the dialog then answers Estimated Units.
      await typeInto(page, `${fpDialog} [data-td-fp-productivity]`, "12");
      await press(page, `${fpDialog} [data-td-fp-action="calculate"]`, "Calculate (with productivity)");
      await page.waitForSelector(`${dtDialog}`, "Data and Transactions dialog again", 20000);
      await press(page, `${dtDialog} [data-td-dt-action="close"]`, "Data and Transactions Close");
      await page.waitFor(
        `(() => {
          const node = document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-units]`)});
          return Boolean(node) && Number((node.textContent.match(/-?\\d+(\\.\\d+)?/g) ?? []).pop() ?? 0) > 0;
        })()`,
        "the dialog answers Estimated Units",
        30000,
      );
      const finalCount = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-final]`)}))?.textContent?.trim() ?? "")()`);
      const unitsAnswer = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${fpDialog} [data-td-fp-units]`)}))?.textContent?.trim() ?? "")()`);
      assert(/VAF/.test(finalCount), `the final adjusted count line is "${finalCount}"`);
      const fpUnits = Number((unitsAnswer.match(/-?\d+(\.\d+)?/g) ?? []).pop() ?? 0);
      assert(fpUnits > 0, `the dialog answers no Estimated Units: "${unitsAnswer}"`);
      await capture(page, "S7-function-point-totals");

      await press(page, `${fpDialog} [data-td-fp-action="accept"]`, "OK (accept the function-point values)");
      await page.waitFor(
        `(() => {
          const node = document.querySelector(${JSON.stringify(`${tdBody} [data-td-units-answer]`)});
          return Boolean(node) && !/:\\s*—/.test(node.textContent ?? "");
        })()`,
        "the window shows the server's Estimated Units",
        30000,
      );
      await settle(page, "function-point plan");
      const accepted = await controls(page);
      assert(
        accepted.notice.includes("Function Point values") && accepted.notice.includes(`UFP ${ufp}`),
        `the window's confirmation of the accepted values is "${accepted.notice}"`,
      );
      assert(
        accepted.adjusted.includes("final adjusted FP count") && /VAF/.test(accepted.adjusted),
        `the adjusted line omits the function-point extras: "${accepted.adjusted}"`,
      );
      const windowUnits = Number((accepted.unitsAnswer.match(/-?\d+(\.\d+)?/g) ?? []).pop() ?? 0);
      assert(
        windowUnits === fpUnits,
        `the window prints ${windowUnits} Estimated Units while the dialog answered ${fpUnits}`,
      );
      const fpPlanBox = assertPainted(await painted(page, `${root} [data-td-plan-table]`), "function-point distribution");
      await capture(page, "S7-function-point-units-answered-by-server");
      return {
        fpHeading,
        fpBox,
        dt_elements: elements,
        dtBox,
        scBox,
        ufp,
        ufp_sources: sources,
        tdi,
        characteristics: characteristicRows.length,
        value_description: valueDescription,
        counted,
        final_count: finalCount,
        dialog_units: unitsAnswer,
        window_answer: accepted.unitsAnswer,
        adjusted_line: accepted.adjusted,
        totals: accepted.planTotals,
        fpPlanBox,
      };
    });

    await scenario("S8", "the fourth procedure: History, select the estimate, Apply replays its stored numbers", async () => {
      await press(page, `${tdFooter} [data-td-action="history"]`, "History");
      await page.waitForSelector(`${historyDialog}[open]`, "Estimation History dialog", 20000);
      await page.waitFor(
        `document.querySelectorAll(${JSON.stringify(`${historyDialog} [data-td-history-row]`)}).length > 0`,
        "the history list",
        30000,
      );
      const list = await page.evaluate(`(() => {
        return [...document.querySelectorAll(${JSON.stringify(`${historyDialog} [data-td-history-row]`)})].map((row) => ({
          estimation_id: row.dataset.tdHistoryRow,
          selected: row.dataset.tdSelected,
          cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim()),
        }));
      })()`);
      const savedRow = list.find((row) => row.cells[0] === SAVED_NAME) ?? null;
      assert(savedRow, `the saved estimate is not listed: ${JSON.stringify(list.map((row) => row.cells[0]))}`);
      const dates = list.map((row) => row.cells[4]);
      assert(
        JSON.stringify(dates) === JSON.stringify([...dates].sort().reverse()),
        `the list is not newest-first: ${JSON.stringify(dates)}`,
      );
      const historyBox = assertPainted(await painted(page, `${historyDialog} [data-td-history-list]`), "history list");
      const countLabel = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-count]`)}))?.textContent?.trim() ?? "")()`);
      await capture(page, "S8-history-lists-the-register");

      await press(
        page,
        `${historyDialog} [data-td-history-action="open"][data-td-estimation-id="${savedRow.estimation_id}"]`,
        `open ${SAVED_NAME}`,
      );
      await page.waitFor(
        `(() => {
          const row = document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-row="${savedRow.estimation_id}"]`)});
          return row?.dataset.tdSelected === "true";
        })()`,
        "the selected estimate is marked",
        20000,
      );
      const general = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-tab-body]`)});
        return [...body.querySelectorAll("dt")].map((dt) => [dt.textContent.trim(), (dt.nextElementSibling?.textContent ?? "").trim()]);
      })()`);
      assert(
        general.some(([key, value]) => key === "Estimate Name" && value === SAVED_NAME),
        `the General tab omits the name: ${JSON.stringify(general)}`,
      );
      const generalBox = assertPainted(await painted(page, `${historyDialog} [data-td-history-general]`), "General tab");
      await capture(page, "S8-general-tab");
      await press(page, `${historyDialog} [data-td-history-tab="detail"]`, "Detail tab");
      await page.waitFor(
        `Boolean(document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-detail]`)}))`,
        "the Detail tab body",
        15000,
      );
      const detail = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-tab-body]`)});
        return {
          pairs: [...body.querySelectorAll("dt")].map((dt) => [dt.textContent.trim(), (dt.nextElementSibling?.textContent ?? "").trim()]),
          fpEmpty: (body.querySelector("[data-td-history-fp-empty]")?.textContent ?? "").trim() || null,
          plan: (body.querySelector("[data-td-history-plan]")?.textContent ?? "").trim() || null,
        };
      })()`);
      assert(
        detail.pairs.some(([key, value]) => key === "Adjusted Units" && value === ADJUSTED),
        `the Detail tab does not store the adjusted estimate: ${JSON.stringify(detail.pairs)}`,
      );
      assert(
        detail.fpEmpty !== null && detail.fpEmpty.includes("Prior Experience"),
        `a prior-experience estimate shows no blank-section notice: ${JSON.stringify(detail.fpEmpty)}`,
      );
      assert(
        detail.plan !== null && detail.plan.includes("Stored distribution"),
        `the stored distribution is absent: ${JSON.stringify(detail.plan)}`,
      );
      await press(page, `${historyDialog} [data-td-history-tab="assumptions"]`, "Assumptions and Notes tab");
      await page.waitFor(
        `Boolean(document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-assumptions]`)}))`,
        "the Assumptions tab body",
        15000,
      );
      const notesTab = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-tab-body]`)});
        return {
          assumptions: (body.querySelector("[data-td-history-assumptions]")?.textContent ?? "").trim(),
          notes: (body.querySelector("[data-td-history-notes-text]")?.textContent ?? "").trim(),
        };
      })()`);
      assert(
        notesTab.assumptions === ASSUMPTIONS && notesTab.notes === NOTES,
        `the Notes tab lost what Save As typed: ${JSON.stringify(notesTab)}`,
      );
      await capture(page, "S8-assumptions-and-notes");

      const wbsOfSaved = savedRow.cells[2];
      const unitsBefore = (await dialogRow(page, wbsOfSaved)).current_units;
      await press(page, `${historyDialog} [data-td-history-apply]`, "History Apply (first click)");
      await page.waitForSelector(`${historyDialog} [data-td-history-confirm]`, "History's confirmation step", 20000);
      const confirmBox = assertPainted(await painted(page, `${historyDialog} [data-td-history-confirm]`), "History confirmation");
      await capture(page, "S8-history-asks-first");
      const wroteEarly = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-receipt]`)})))()`);
      assert(!wroteEarly, "History's first click already wrote");
      const historyMid = await historyRows(page);
      assert(
        (historyMid.find((row) => row.estimation_id === savedRow.estimation_id)?.apply_count ?? -1) === 0,
        "History's first click incremented the register",
      );
      await press(page, `${historyDialog} [data-td-history-apply]`, "History Apply (confirmation)");
      await page.waitFor(
        `Boolean(document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-receipt]`)}))`,
        "the history apply receipt",
        40000,
      );
      const receipt = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-receipt]`)}))?.textContent?.trim() ?? "")()`);
      const notice = await page.evaluate(`(() => (document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-notice]`)}))?.textContent?.trim() ?? "")()`);
      const receiptBox = assertPainted(await painted(page, `${historyDialog} [data-td-history-receipt]`), "history receipt");
      assert(
        receipt.includes(`Total Units: ${ADJUSTED}`),
        `the replayed total is not the stored one: "${receipt}"`,
      );
      assert(/Applied: \d+/.test(notice), `the dialog reports no write count: "${notice}"`);
      await capture(page, "S8-history-applied");
      const historyAfter = await historyRows(page);
      const replayed = historyAfter.find((row) => row.estimation_id === savedRow.estimation_id) ?? null;
      assert(replayed?.apply_count === 1, `the replay left apply_count ${JSON.stringify(replayed?.apply_count)}`);
      assert(typeof replayed?.applied_at === "string" && replayed.applied_at.length > 0, "the replay left no applied_at");
      const unitsAfter = (await dialogRow(page, wbsOfSaved)).current_units;
      await press(page, `${historyDialog} [data-td-history-action="close"]`, "History Close");
      await page.waitFor(`!document.querySelector(${JSON.stringify(historyDialog)})?.open`, "history dialog closed", 15000);
      return {
        historyBox,
        count_label: countLabel,
        rows: list.map((row) => row.cells),
        general,
        generalBox,
        confirmBox,
        detail: detail.pairs,
        stored_plan: detail.plan,
        notes_tab: notesTab,
        receipt,
        notice,
        receiptBox,
        apply_count_after: replayed?.apply_count,
        applied_at: replayed?.applied_at,
        units_before: unitsBefore,
        units_after: unitsAfter,
      };
    });

    await scenario("S9", "Ch. 11's material rule: the Resource field reaches a material resource individually and its units follow the route", async () => {
      const row = await dialogRow(page, chosenWbs);
      const pick = (row.resource_options ?? []).find((entry) => entry.resource_id === MATERIAL_RESOURCE) ?? null;
      assert(
        pick && pick.resource_type === "material" && pick.unit_of_measure === "m3",
        `the material resource S0 created is absent from the dialog's options: ${JSON.stringify(row.resource_options)}`,
      );
      // The estimate must not have touched the material assignment: Ch. 11 updates "remaining
      // labor/nonlabor units", so the material bucket still holds the 40 units it was created with.
      assert(
        row.units_by_class?.material === "40.00",
        `the labor estimate moved material units: ${JSON.stringify(row.units_by_class)}`,
      );
      // A fresh window: the Resource field has no "clear" row, so the labor scope is restored by remounting.
      await closeTopDownWindow(page);
      await openTopDownWindow(page);
      await readWbsBrowse(page);
      const candidate = wbsShortlist.find((entry) => entry.wbs_id === chosenWbs) ?? null;
      assert(candidate, `the reopened browse no longer offers ${chosenWbs}`);
      await selectWbs(page, candidate);
      // Ch. 14 prints two radios and Ch. 11 reaches material through the Resource field; the window
      // offers the catalogue's material class and says which route it took there.
      const classRadios = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(tdBody)});
        return [...body.querySelectorAll("[data-td-class]")].map((input) => ({
          value: input.value,
          label: (input.closest("label")?.textContent ?? "").trim(),
        }));
      })()`);
      assert(
        classRadios.some((entry) => entry.value === "material" && entry.label.length > 0),
        `the window offers no material class although the catalogue names one: ${JSON.stringify(classRadios)}`,
      );
      await checkRadio(page, `${root} [data-td-class][value="material"]`);
      await page.waitFor(
        `document.querySelector(${JSON.stringify(tdBody)})?.dataset.class === "material"`,
        "the material class reached the controls",
        15000,
      );
      const beforeResource = await controls(page);
      const earlyNote = assertPainted(
        await painted(page, `${root} [data-td-material-note]`),
        "the material notice Ch. 11's sentence explains",
      );
      assert(
        beforeResource.materialNote !== null && beforeResource.materialNote.includes("material resource has to be selected here"),
        `the material notice is not the declared one: ${JSON.stringify(beforeResource.materialNote)}`,
      );
      await press(page, `${root} [data-td-action="browse-resource"]`, "Resource Browse");
      await page.waitForSelector(`${root} [data-td-resource-row]`, "Resource browse list", 20000);
      await press(page, `${root} [data-td-action="select-resource"][data-td-resource-id="${pick.resource_id}"]`, `Select ${pick.name}`);
      await page.waitFor(
        `document.querySelector(${JSON.stringify(tdBody)})?.dataset.resource === ${JSON.stringify(pick.resource_id)}`,
        "the material resource reached the controls",
        15000,
      );
      await settle(page, "row re-read for the material resource");
      const state = await controls(page);
      const materialRow = await dialogRow(page, candidate.wbs_id, pick.resource_id);
      assert(
        state.resourceClass === "material",
        `selecting a material resource left the class at ${state.resourceClass}`,
      );
      assert(
        state.currentUnits === serverReadouts(materialRow).units,
        `the material read-out is not the route's:\n  page    ${state.currentUnits}\n  server  ${serverReadouts(materialRow).units}`,
      );
      assert(
        materialRow.current_units === "40.00",
        `the material resource's own units are ${materialRow.current_units}, not the 40.00 it was assigned`,
      );
      assert(
        state.resourceField.includes(pick.name),
        `the Resource field does not name the chosen material: ${JSON.stringify(state.resourceField)}`,
      );
      const unitsByClass = materialRow.units_by_class ?? {};
      assert(
        Object.keys(unitsByClass).length >= 3 && unitsByClass.material === "40.00",
        `the route answers no material units: ${JSON.stringify(unitsByClass)}`,
      );
      const noteBox = assertPainted(await painted(page, `${root} [data-td-material-note]`), "material note");
      await capture(page, "S9-material-resource-selected-individually");
      await closeTopDownWindow(page);
      return {
        resource: pick.resource_id,
        unit_of_measure: pick.unit_of_measure,
        class_radios: classRadios.map((entry) => `${entry.value}:${entry.label}`),
        note: beforeResource.materialNote,
        noteBox,
        earlyNote,
        printed: state.currentUnits,
        server_units: materialRow.current_units,
        server_readout: serverReadouts(materialRow).units,
        eligible: materialRow.eligible_activities,
        units_by_class: unitsByClass,
      };
    });

    await scenario("S10", "the same window and History in the page's Persian captions", async () => {
      await setLanguage(page, "fa");
      await openTopDownWindow(page);
      const state = await controls(page);
      assert(state.heading === "تخمین بالا به پایین", `Persian heading is "${state.heading}"`);
      // Ch. 11 lists the units row as a labelled field inside the method group, not as a fourth
      // fieldset legend, so its caption is read off the control the window actually paints — the
      // typed box's label in Prior Experience, the read-out line in Function Point.
      const legends = await page.evaluate(`(() => {
        const body = document.querySelector(${JSON.stringify(tdBody)});
        const caption = body.querySelector("[data-td-units]")?.closest("label")
          ?? body.querySelector("[data-td-units-answer]");
        const units = (caption?.firstChild?.nodeValue ?? "").replace(/:$/, "").trim();
        return [...body.querySelectorAll("legend")].map((node) => (node.textContent ?? "").trim())
          .concat(units ? [units] : []);
      })()`);
      assert(
        legends.includes("واحدهای منبع برای تخمین") && legends.includes("واحدهای تخمینی"),
        `the Persian legends are ${JSON.stringify(legends)}`,
      );
      const footerLabels = await page.evaluate(`(() => {
        const footer = document.querySelector(${JSON.stringify(tdFooter)});
        return [...footer.querySelectorAll("button")].map((button) => (button.textContent ?? "").trim());
      })()`);
      assert(
        footerLabels.includes("تاریخچه") && footerLabels.includes("ذخیره به‌عنوان"),
        `the Persian footer omits History or Save As: ${JSON.stringify(footerLabels)}`,
      );
      const direction = await page.evaluate(`(() => ({
        html: document.documentElement.dir,
        dialogWidth: Math.round(document.querySelector(${JSON.stringify(root)})?.getBoundingClientRect().width ?? 0),
      }))()`);
      assert(direction.dialogWidth > 0, `the Persian window painted nothing: ${JSON.stringify(direction)}`);
      const headingBox = assertPainted(await painted(page, `${root} [data-td-heading]`), "Persian heading");
      await capture(page, "S10-persian-window");
      await press(page, `${tdFooter} [data-td-action="history"]`, "History (Persian)");
      await page.waitForSelector(`${historyDialog}[open]`, "Persian Estimation History dialog", 20000);
      // The register arrives asynchronously, and the dialog shows its empty-state message while that
      // read is in flight, so the captions are only read once a row is actually listed (as S8 does).
      await page.waitFor(
        `document.querySelectorAll(${JSON.stringify(`${historyDialog} [data-td-history-row]`)}).length > 0`,
        "the Persian history list",
        30000,
      );
      const faHistory = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(historyDialog)});
        return {
          heading: (dialog.querySelector("[data-td-history-heading]")?.textContent ?? "").trim(),
          headers: [...dialog.querySelectorAll("thead th")].map((cell) => (cell.textContent ?? "").trim()),
          tabs: [...dialog.querySelectorAll("[data-td-history-tab]")].map((button) => (button.textContent ?? "").trim()),
        };
      })()`);
      assert(faHistory.heading === "تاریخچهٔ تخمین", `Persian history heading is "${faHistory.heading}"`);
      assert(
        faHistory.headers.includes("نام تخمین") && faHistory.headers.includes("ثبت"),
        `the Persian history headers are ${JSON.stringify(faHistory.headers)}`,
      );
      assert(
        faHistory.tabs.includes("فرض‌ها و یادداشت‌ها"),
        `the Persian history tabs are ${JSON.stringify(faHistory.tabs)}`,
      );
      const faListBox = assertPainted(await painted(page, `${historyDialog} [data-td-history-list]`), "Persian history list");
      await capture(page, "S10-persian-history");
      await press(page, `${historyDialog} [data-td-history-action="close"]`, "History Close (Persian)");
      await page.waitFor(`!document.querySelector(${JSON.stringify(historyDialog)})?.open`, "Persian history closed", 15000);
      await closeTopDownWindow(page);
      await setLanguage(page, "en");
      return { heading: state.heading, legends, footerLabels, fa_history: faHistory, direction, headingBox, faListBox };
    });

    const savedId = (await historyRows(page)).find((row) => row.name === SAVED_NAME)?.estimation_id ?? null;
    report.savedEstimationId = savedId;
    const refusalWbs = chosenWbs ?? (await dialogRow(page)).wbs_options?.[0]?.wbs_id ?? null;

    await scenario("S11", "the privilege Ch. 11 prints decides the write, not the client", async () => {
      await loginAs(page, baseUrl, "Viewer");
      await openTopDownWindow(page);
      const state = await controls(page);
      assert(state.canWrite === "false", `a read-only session reports canWrite ${JSON.stringify(state.canWrite)}`);
      assert(state.applyButton?.disabled === true, "Apply is clickable for a read-only session");
      assert(state.saveButton?.disabled === true, "Save As is clickable for a read-only session");
      assert(
        state.historyButton && !state.historyButton.disabled,
        `a reader is not offered History at all: ${JSON.stringify(state.historyButton)}`,
      );
      assert(state.applyButton.title.length > 0, `the disabled Apply names no reason: ${JSON.stringify(state.applyButton)}`);
      const applyBox = assertPainted(await painted(page, `${tdFooter} [data-td-action="apply"]`), "disabled Apply button");
      await capture(page, "S11-read-only-offers-no-apply");
      const historyBefore = await historyRows(page);
      const refusal = await api(page, "POST", `${NS}/apply`, {
        method: "prior_experience",
        resource_class: "labor",
        wbs_id: refusalWbs,
        units: UNITS,
        adjustment_percent: ADJUSTMENT,
        confirm: "yes",
      });
      assert(refusal.status === 403, `the apply route answered ${refusal.status} for a read-only profile`);
      // Ch. 8's precedence decides which refusal an unprofiled account gets: a session that carries a
      // security profile is answered by the privilege's own PRIVILEGE_DENIED (pinned in the route
      // tests against a real gate decision), while the preview's Viewer has no profile, so the coarse
      // role bridge answers it. Either way the refusal is the server's authorization family, and it
      // names this contract — which is what Ch. 11's note is about.
      assert(
        REFUSAL_CODES.includes(refusal.body?.code),
        `the apply refusal is not an authorization code: ${JSON.stringify(refusal.body)}`,
      );
      assert(
        refusal.body?.contract_version === "p6-top-down-estimation.v1",
        `the refusal did not come from this family's routes: ${JSON.stringify(refusal.body)}`,
      );
      const savedRefusal = await api(page, "POST", `${NS}/history/${savedId}/apply`, { confirm: "yes" });
      assert(savedRefusal.status === 403, `the history apply answered ${savedRefusal.status} for a read-only profile`);
      assert(
        REFUSAL_CODES.includes(savedRefusal.body?.code),
        `the history refusal is not an authorization code: ${JSON.stringify(savedRefusal.body)}`,
      );
      const historyAfter = await historyRows(page);
      assert(
        historyAfter.length === historyBefore.length,
        `a refused write left rows behind: ${historyBefore.length} -> ${historyAfter.length}`,
      );
      const untouched = historyAfter.find((row) => row.estimation_id === savedId) ?? null;
      assert(
        untouched?.apply_count === 1,
        `the refused replay changed apply_count to ${JSON.stringify(untouched?.apply_count)}`,
      );
      const readerHistory = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${tdFooter} [data-td-action="history"]`)});
        button?.click();
        return Boolean(button);
      })()`);
      assert(readerHistory, "the read-only window lost its History button");
      await page.waitForSelector(`${historyDialog}[open]`, "read-only History dialog", 20000);
      await sleep(700);
      const readerApplyDisabled = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-apply]`)});
        return button ? { disabled: button.disabled, label: (button.textContent ?? "").trim() } : null;
      })()`);
      assert(readerApplyDisabled?.disabled === true, `History offers a reader an enabled Apply: ${JSON.stringify(readerApplyDisabled)}`);
      await capture(page, "S11-read-only-history-offers-no-apply");
      await page.evaluate(`(() => {
        document.querySelector(${JSON.stringify(`${historyDialog} [data-td-history-action="close"]`)})?.click();
      })()`);
      await closeTopDownWindow(page);
      return {
        can_write: state.canWrite,
        apply: state.applyButton,
        save: state.saveButton,
        applyBox,
        apply_refusal: { status: refusal.status, code: refusal.body?.code },
        history_refusal: { status: savedRefusal.status, code: savedRefusal.body?.code },
        register_rows: historyAfter.length,
        reader_history_apply: readerApplyDisabled,
      };
    });

    report.result = "pass";
  } catch (error) {
    report.result = "fail";
    report.fatal = String(error && error.stack ? error.stack : error);
    // A crash between scenarios (setup, teardown, a route the walk never reached) is still a named failure in
    // the list the shared stamp derives the verdict from; recording it only in `fatal` leaves the counters at
    // 0/0 over a run that threw, which the witness guard reads as an artifact that can certify a walk it never
    // completed.
    if (!scenarios.some((row) => row.status !== "pass")) {
      record("td-run", "the top-down walk reaches its teardown without throwing", "fail", { error: report.fatal });
    }
    try {
      await page.screenshot("top-down-estimation-v26/failure.png");
      copyFileSync(join(outDir, "failure.png"), join(scratch, "failure.png"));
    } catch {
      notes.push("the failure screenshot could not be taken");
    }
    log(`\nFAILED: ${report.fatal}`);
  }

  report.finishedAt = new Date().toISOString();
  report.pngDigests = pngDigests();
  // One predicate decides both the artifact's gate field and this process's exit code. The shared stamp
  // writes the top-level `status`/`passed`/`failed` fields that
  // docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs certifies an artifact from; before this call
  // the report carried only `result`, so CI run 50529272887 refused an artifact whose twelve scenarios had
  // all passed (problems=[status_absent]) even though witness_exit=0. `failed` is applied after the stamp
  // because an exception, a console error or a fatal in the harness's own teardown must not be able to
  // leave a "passed" field in a report the run is about to exit non-zero on.
  const failed =
    report.result !== "pass" ||
    scenarios.some((row) => row.status !== "pass") ||
    exceptions.length > 0 ||
    consoleErrors.length > 0 ||
    apiFailures.length > 0;
  stampWitnessReport(report, scenarios);
  if (failed) report.status = "failed";
  const reportFile = join(scratch, "witness-report.json");
  writeFileSync(reportFile, JSON.stringify(report, null, 2));
  writeFileSync(join(outDir, "witness-report.json"), JSON.stringify(report, null, 2));
  log(`\nwrote ${reportFile}`);
  log(
    `result=${report.result} status=${report.status} passed=${report.passed} failed=${report.failed} ` +
      `database=${report.isolation.database} production=${report.isolation.production}`,
  );
  // Each capture is listed with the digest of the bytes on disk, so two runs that produced the same
  // PNG for different DOM states are visible in the log instead of only inside the artifact.
  for (const png of report.pngDigests) log(`md5 ${png.md5} ${png.bytes} top-down-estimation-v26/${png.file}`);
  await page.cdp.send("Browser.close").catch(() => {});
  if (runtime) {
    try {
      const stopped = await runtime.stop();
      notes.push(`preview_stopped=${JSON.stringify(stopped ?? true)}`);
    } catch (error) {
      notes.push(`preview_stop_reported=${String(error)}`);
    }
  }
  log(
    `scenarios=${scenarios.length} pass=${scenarios.filter((row) => row.status === "pass").length} ` +
      `exceptions=${exceptions.length} consoleErrors=${consoleErrors.length} apiFailures=${apiFailures.length}`,
  );
  log(`witness_exit=${failed ? 1 : 0}`);
  process.exit(failed ? 1 : 0);
}

main().catch((error) => {
  log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
  log("witness_exit=1");
  process.exit(1);
});
